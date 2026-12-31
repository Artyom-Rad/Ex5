"""How the car moves. Used by the simulator, and to estimate where the car is.

The car follows the bicycle model: each axle is treated as one wheel in its
middle. A fast car slides a little, so its turns get wider, as measured. No flipping.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import astuple, dataclass

import numpy as np

import config
from camera_motion import MeasuredMotion
from commands import (STOP, Command, degrees_from_steering, largest_wheel_degrees,
                      speed_kept_in_turn, tightest_radius)


# The two ends of the car, forward from the middle of the rear axle, in cm.
CAR_FRONT = (config.WHEELBASE + config.CAR_LENGTH) / 2
CAR_REAR = (config.WHEELBASE - config.CAR_LENGTH) / 2


@dataclass(frozen=True)
class CarState:
    """Position of the middle of the rear axle, heading in radians and speed."""

    position_x: float
    position_y: float
    heading: float
    speed: float = 0.0

    def to_board(self, points) -> np.ndarray:
        """Convert (forward, right) points around the rear axle to board points."""
        forward, right = np.asarray(points, dtype=float).T
        cosine, sine = math.cos(self.heading), math.sin(self.heading)
        return np.column_stack([
            self.position_x + forward * cosine - right * sine,
            self.position_y + forward * sine + right * cosine,
        ])

    def to_car(self, points) -> np.ndarray:
        """Convert board points to (forward, right) points. The inverse of to_board."""
        offsets = np.asarray(points, dtype=float) - (self.position_x, self.position_y)
        cosine, sine = math.cos(self.heading), math.sin(self.heading)
        return np.column_stack([
            offsets[:, 0] * cosine + offsets[:, 1] * sine,
            offsets[:, 1] * cosine - offsets[:, 0] * sine,
        ])

    def wheel_points(self) -> np.ndarray:
        """Outer edges of the four wheels on the board."""
        half_front = config.FRONT_TRACK_WIDTH / 2
        half_rear = config.REAR_TRACK_WIDTH / 2
        return self.to_board([
            (config.WHEELBASE, -half_front), (config.WHEELBASE, half_front),
            (0.0, -half_rear), (0.0, half_rear),
        ])


def wheel_angle(steering: float) -> float:
    """Front wheel angle in radians, limited to the turning radius of each side."""
    requested = degrees_from_steering(steering)
    limited = min(max(requested, -largest_wheel_degrees(True)), largest_wheel_degrees(False))
    return math.radians(limited)


def real_speed(speed_command: float) -> float:
    """Speed in cm per second that the car reaches with a speed command."""
    return float(np.interp(speed_command, *zip(*config.REAL_SPEEDS)))


def next_speed(speed, target_speed, duration: float):
    """The speed after a short time. The car brakes faster than it speeds up."""
    response_time = np.where(target_speed > speed, config.SPEED_UP_TIME, config.SLOW_DOWN_TIME)
    return target_speed + (speed - target_speed) * np.exp(-duration / response_time)


def turn_per_cm(steering: float, speed: float) -> float:
    """Change of heading in radians for each cm, positive to the right."""
    angle = wheel_angle(steering)
    is_left = angle < 0
    # A turn with less than full steering gets wider by the same factor as a full one.
    grip = tightest_radius(is_left) / tightest_radius(is_left, speed)
    return grip * math.tan(angle) / config.WHEELBASE


def move_car(state: CarState, command: Command, duration: float,
             speed_factor: float = 1.0) -> CarState:
    """State of the car after driving with one command for a short time.

    speed_factor says how much faster the car is than the measured speeds in the config.
    """
    angle = wheel_angle(command.steering)
    share = angle / math.radians(largest_wheel_degrees(angle < 0))
    target_speed = speed_factor * real_speed(command.speed) * float(speed_kept_in_turn(share))
    speed = float(next_speed(state.speed, target_speed, duration))
    turn = turn_per_cm(command.steering, speed) * speed * duration
    middle_heading = state.heading + turn / 2
    return CarState(
        state.position_x + speed * duration * math.cos(middle_heading),
        state.position_y + speed * duration * math.sin(middle_heading),
        state.heading + turn,
        speed,
    )


def _state_between(first: CarState, second: CarState, share: float) -> CarState:
    """share is 0 at the first state and 1 at the second."""
    return CarState(*(start + (end - start) * share
                      for start, end in zip(astuple(first), astuple(second))))


def _is_similar(speed: float, other_speed: float) -> bool:
    """True if a car could have changed between the two speeds in a short time."""
    lowest, highest = config.SPEED_JUMP_RANGE
    # Slow speeds are measured too roughly to compare them by a factor.
    return (lowest * other_speed <= speed <= highest * other_speed
            or max(speed, other_speed) < config.SPEED_FACTOR_FROM)


class MotionEstimate:
    """Estimates the movement of the car from its commands and from its camera.

    The commands tell at once what the car will do, but not exactly. The camera tells
    what the car really did, but only after the video delay. So a measured movement
    replaces the estimated one, and the commands sent since then are applied again.
    """

    def __init__(self):
        self.state = CarState(0.0, 0.0, 0.0)
        # The real speed compared with the speed that belongs to the command.
        self.speed_factor = 1.0
        self._measured_speed = 0.0  # the last one that was believed
        self._jump_count = 0  # similar speeds in a row that were not believed
        self._jump_speed = 0.0  # the last one of them
        self._time = None
        self._commands = deque([(-math.inf, STOP)])  # time of arrival at the car, command
        self._history = deque(maxlen=config.MOTION_HISTORY_LENGTH)

    def add_command(self, sent_at: float, command: Command) -> None:
        self._commands.append((sent_at + config.COMMAND_DELAY, command))

    def advance_to(self, end_time: float) -> CarState:
        """The estimated state at a time that is not before the last call."""
        if self._time is None:
            self._time = end_time
        while self._time < end_time:
            step = min(config.MOTION_STEP, end_time - self._time)
            self.state = move_car(self.state, self._command_at(self._time), step,
                                  self.speed_factor)
            self._time += step
            self._history.append((self._time, self.state))
        self._forget_old_commands()
        return self.state

    def state_at(self, past_time: float) -> CarState:
        """The estimated state at an earlier time, or the oldest one still known."""
        later = None
        for moment, state in reversed(self._history):
            if moment <= past_time:
                if later is None or moment == past_time:
                    return state
                return _state_between(state, later[1],
                                      (past_time - moment) / (later[0] - moment))
            later = moment, state
        return self._history[0][1] if self._history else self.state

    def correct(self, measured: MeasuredMotion) -> None:
        """Use a movement that the camera has measured, and estimate again from there."""
        if not self._history or measured.start_time < self._history[0][0]:
            return
        present = self._time
        before, estimated = self.state_at(measured.start_time), self.state_at(measured.end_time)
        speed = estimated.speed
        if measured.speed is not None:
            speed = self._corrected_speed(estimated.speed, measured)
        distance = (before.speed + speed) / 2 * (measured.end_time - measured.start_time)
        direction = before.heading + measured.turn / 2
        self.state = CarState(before.position_x + distance * math.cos(direction),
                              before.position_y + distance * math.sin(direction),
                              before.heading + measured.turn, speed)
        while self._history and self._history[-1][0] > measured.start_time:
            self._history.pop()
        self._history.append((measured.start_time, before))
        self._history.append((measured.end_time, self.state))
        self._time = measured.end_time
        self.advance_to(present)

    def _corrected_speed(self, estimated_speed: float, measured: MeasuredMotion) -> float:
        """Go a part of the way to the measured speed, because one measurement is noisy."""
        # Compared at the time of the measurement, because the car may be speeding up.
        speed_then = self.state_at(measured.speed_time).speed
        if not (_is_similar(measured.speed, speed_then)
                or _is_similar(measured.speed, self._measured_speed)):
            self._jump_count = (self._jump_count + 1
                                if _is_similar(measured.speed, self._jump_speed) else 1)
            self._jump_speed = measured.speed
            if self._jump_count <= config.SPEED_JUMPS_MAX:
                return estimated_speed
        self._jump_count = 0
        self._measured_speed = measured.speed
        error = measured.speed - speed_then
        if speed_then > config.SPEED_FACTOR_FROM:
            factor = self.speed_factor * (1 + config.SPEED_FACTOR_GAIN * error / speed_then)
            self.speed_factor = min(max(factor, config.SPEED_FACTOR_MIN), config.SPEED_FACTOR_MAX)
        return max(0.0, estimated_speed + config.SPEED_GAIN * error)

    def _command_at(self, moment: float) -> Command:
        """The command that the car was following at a time."""
        return next(command for arrival, command in reversed(self._commands)
                    if arrival <= moment)

    def _forget_old_commands(self) -> None:
        """Keep the commands that are still needed for estimating again."""
        oldest_time = self._history[0][0] if self._history else self._time
        while len(self._commands) > 1 and self._commands[1][0] <= oldest_time:
            self._commands.popleft()
