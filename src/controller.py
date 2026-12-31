"""Decides steering and speed from what the camera sees.

The planner finds the steering. The controller is in one of five states, which
decide if the car may drive and how fast:

FOLLOW        the dashed line is visible.
FINISH_TURN   the line was lost in a turn: drive on by the remembered lines.
ALIGN         only border lines are visible: drive between them.
STOPPED       nothing to follow: stop.
WAIT          a traffic light or people are ahead, or virtual objects cannot be drawn at their
              place: stop, and drive on after that.

A frame is old when it arrives, and a command needs time to reach the car. So the
plan starts where the car will be when the command takes effect.
"""

from __future__ import annotations

import math
from enum import Enum

import numpy as np

import config
from camera_motion import CameraMotion
from car_model import CarState, MotionEstimate
from commands import STOP, Command
from detection import Detection
from laps import LapTracker
from local_map import LocalMap
from planner import Planner
from traffic_rules import TrafficRules


class DrivingState(Enum):
    FOLLOW = "follow"
    FINISH_TURN = "finish turn"
    ALIGN = "align"
    STOPPED = "stopped"
    WAIT = "wait"


class Controller:
    def __init__(self, turn_speed: float = config.TURN_SPEED,
                 straight_speed: float = config.STRAIGHT_SPEED,
                 map_memory: float = config.MAP_MEMORY):
        self.state = DrivingState.STOPPED
        self.lap_tracker = LapTracker()
        self.traffic = TrafficRules()
        self._lane_state = DrivingState.STOPPED  # the state without objects, so never WAIT
        self._waited = 0.0  # seconds that the car has stood in front of objects
        self._turn_speed = turn_speed
        self._straight_speed = straight_speed
        self._motion = MotionEstimate()
        self._camera_motion = CameraMotion()
        self._steering = config.STEERING_CENTER
        self._map = LocalMap(map_memory)
        self._planner = Planner()
        self._is_line_in_turn = False  # when the dashed line was last seen
        self._line_seen_at = -math.inf
        self._straight_frames = 0
        self._last_time = None
        self._last_captured_at = None
        self._any_line_seen_at = -math.inf
        self.used_detection = None  # the newest one, without false dashes
        self._outside_since = None  # when the car left the lane, None while it is inside
        self._outside_frames = 0  # frames in a row in which it seemed to be outside
        self._lane_frames = 0  # frames in a row that looked like our lane
        self._has_given_up = False  # it did not find back to the lane

    def decide(self, detection: Detection, captured_at: float, now: float) -> Command:
        """The command for a frame that was taken at one time and is handled now."""
        self._add_stop_after_gap(now)
        if (self._last_time is not None
                and captured_at - self._last_captured_at > config.BLIND_TURN_TIME):
            # Nobody knows where the car is after a long gap.
            self._outside_since, self._outside_frames, self._lane_frames = None, 0, 0
        frame_time = 0.0 if self._last_time is None else captured_at - self._last_captured_at
        self._last_time, self._last_captured_at = now, captured_at
        self._motion.advance_to(now)
        self._correct_motion(detection, captured_at)
        self.lap_tracker.update(now, self._motion.state_at(now))
        seen_from = self._motion.state_at(captured_at)
        drive_from = self._motion.advance_to(now + config.COMMAND_DELAY)
        must_wait = self._must_wait(detection, seen_from, drive_from, captured_at)
        # A car with an unknown place may be moved by hand meanwhile, so it must not keep old lines.
        if (must_wait and detection.is_place_known and self.state is DrivingState.WAIT
                and drive_from.speed < config.STANDING_SPEED):
            # Nothing moves, so the car learns nothing new about the lane. Without this break it
            # would forget the lines beside it, because every wait is longer than its memory.
            self._waited += frame_time
            self.used_detection = detection
            command = Command(self._steering, config.SPEED_STOP)
            self._motion.add_command(now, command)
            return command
        # All that follows counts only the time in which the car could move.
        captured_at -= self._waited

        self._map.forget_old(captured_at)
        self._note_lane(detection, seen_from, captured_at)
        if self._lane_frames < config.SURE_FRAMES:
            detection = self._map.without_false_dashes(detection, seen_from)
        else:
            self._map.learn_dash_length(detection, seen_from)
        self.used_detection = detection

        if (detection.sees_dashed_line or detection.sees_borders
                or len(detection.border_pieces)):
            self._any_line_seen_at = captured_at
        is_turning = abs(self._turned_degrees(now, drive_from)) > config.TURNING_DEGREES
        self._lane_state = self._next_state(detection, captured_at, is_turning)
        if self._lane_state is DrivingState.FOLLOW:
            self._is_line_in_turn = is_turning or _bend(detection) > config.TURN_ANGLE
            self._line_seen_at = captured_at
        if not self._has_given_up:
            is_in_lane = self._outside_since is None
            self._map.add(detection, seen_from, captured_at,
                          uses_lane=self._lane_state is DrivingState.ALIGN and is_in_lane)
        # A car that does not know its way is stopped in any case.
        may_wait = must_wait and self._lane_state is not DrivingState.STOPPED
        self.state = DrivingState.WAIT if may_wait else self._lane_state
        speed = self._choose_speed(detection)
        # A stopping car keeps its steering, so that it does not roll out of a turn.
        if self.state not in (DrivingState.STOPPED, DrivingState.WAIT):
            self._steering = self._planner.plan(self._map, drive_from, speed,
                                                self._motion.speed_factor,
                                                self._side_to_finish(now, drive_from))
        command = Command(self._steering, speed)
        self._motion.add_command(now, command)
        return command

    def _must_wait(self, detection: Detection, seen_from: CarState, drive_from: CarState,
                   captured_at: float) -> bool:
        """True if an object in front of the car asks it to stop, or could not be seen."""
        self.traffic.note(detection.objects, seen_from, captured_at)
        if not detection.is_place_known:
            return True
        if not self.traffic.knows_objects:
            return False
        return self.traffic.must_stop(self._map.known_line_from(drive_from), seen_from,
                                      drive_from, captured_at)

    def _correct_motion(self, detection: Detection, captured_at: float) -> None:
        """Replace the estimated movement up to this frame by what the camera saw."""
        speed = self._motion.state_at(captured_at).speed
        measured = self._camera_motion.add(detection.room, detection.motion_points,
                                           captured_at, speed)
        # In a long wait the small errors of the measurements would add up to several cm.
        is_standing = (self.state is DrivingState.WAIT and detection.is_place_known
                       and speed < config.STANDING_SPEED)
        if measured is not None and not is_standing:
            self._motion.correct(measured)

    def _note_lane(self, detection: Detection, seen_from: CarState, captured_at: float) -> None:
        """Keep track of whether the car is in the lane, and give up if it cannot return.

        One frame can be wrong, so several in a row have to agree.
        """
        self._lane_frames = self._lane_frames + 1 if detection.looks_like_lane else 0
        if self._lane_frames >= config.SURE_FRAMES:
            self._outside_frames, self._outside_since = 0, None
            self._has_given_up = False
            return
        is_outside = self._map.is_outside(seen_from)
        if is_outside:
            self._outside_frames += 1
            if self._outside_since is None and self._outside_frames >= config.SURE_FRAMES:
                self._outside_since = captured_at
        elif is_outside is not None:
            self._outside_frames, self._outside_since = 0, None
        if (self._outside_since is not None
                and captured_at - self._outside_since > config.OUTSIDE_TIME_MAX):
            self._has_given_up = True

    def _add_stop_after_gap(self, now: float) -> None:
        """The pipeline stops the car when the newest frame gets too old."""
        if self._last_time is not None:
            stop_time = max(self._last_time, self._last_captured_at + config.FRESHNESS_WINDOW)
            if now > stop_time:
                self._motion.add_command(stop_time, STOP)

    def _choose_speed(self, detection: Detection) -> float:
        # Fast only if the picture shows a straight, the memory of the first lap knows no turn
        # close ahead, and this was so for a few frames in a row. In doubt the car is slow.
        is_straight = detection.reaches_dashed_line and _is_straight_ahead(detection)
        if is_straight and self._remembers_turn_ahead():
            self.lap_tracker.note_memory_use()
            is_straight = False
        self._straight_frames = self._straight_frames + 1 if is_straight else 0
        if self.state in (DrivingState.STOPPED, DrivingState.WAIT):
            return config.SPEED_STOP
        if self._straight_frames >= config.STRAIGHT_FRAMES_MIN:
            return self._straight_speed
        return self._turn_speed

    def _remembers_turn_ahead(self) -> bool:
        """From the second lap on, the track memory can also ask to slow down."""
        distance = self.lap_tracker.distance_to_remembered_turn()
        return distance is not None and distance < config.BRAKING_DISTANCE

    def _turned_degrees(self, now: float, drive_from: CarState) -> float:
        """How far the car has turned in the last moment, positive to the right."""
        earlier = self._motion.state_at(now - config.TURNING_WINDOW)
        return math.degrees(drive_from.heading - earlier.heading)

    def _side_to_finish(self, now: float, drive_from: CarState) -> float:
        """The side of a turn that is finished without the line: -1, 1, or 0 for none."""
        turned = self._turned_degrees(now, drive_from)
        if self._lane_state is DrivingState.FINISH_TURN and abs(turned) > config.TURNING_DEGREES:
            return math.copysign(1.0, turned)
        return 0.0

    def _next_state(self, detection: Detection, captured_at: float,
                    is_turning: bool) -> DrivingState:
        # The order matters: the first rule that fits decides. After giving up the car stays
        # stopped. Then come: a dashed line within reach, no line for too long, finishing a
        # turn, the borders alone, and last a dashed line that is still far away.
        if self._has_given_up:
            return DrivingState.STOPPED
        if detection.reaches_dashed_line:
            return DrivingState.FOLLOW
        if captured_at - self._any_line_seen_at > config.BLIND_TURN_TIME:
            return DrivingState.STOPPED
        was_on_line = self._lane_state in (DrivingState.FOLLOW, DrivingState.FINISH_TURN)
        # The car can also turn by the borders alone, before it ever saw the dashed line.
        if (was_on_line and self._is_line_in_turn
                and captured_at - self._line_seen_at <= config.FINISH_TURN_TIME):
            return DrivingState.FINISH_TURN
        if detection.sees_borders:
            return DrivingState.ALIGN
        if detection.sees_dashed_line:
            return DrivingState.FOLLOW  # the line is far away, but there is nothing else
        if is_turning and self._lane_state is not DrivingState.STOPPED:
            return DrivingState.FINISH_TURN
        return DrivingState.STOPPED


def _direction_degrees(vector: np.ndarray) -> float:
    """Angle of a (forward, right) vector from straight ahead, positive to the right."""
    return math.degrees(math.atan2(vector[1], vector[0]))


def _bend(detection: Detection) -> float:
    """The strongest turn of the visible line away from straight ahead, in degrees."""
    # Measured from dash to dash, because one short dash can be drawn at an odd angle.
    middles = [dash.middle for dash in detection.dashes]
    return max((abs(_direction_degrees(step)) for step in np.diff(middles, axis=0)), default=0.0)


def _is_straight_ahead(detection: Detection) -> bool:
    """True if the track is seen up to the braking distance and does not bend."""
    return (detection.yellow_line[-1, 0] >= config.BRAKING_DISTANCE
            and _bend(detection) < config.TURN_ANGLE)
