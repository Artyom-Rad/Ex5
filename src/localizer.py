"""Finds the car on a known board, because the real car does not report its position.

This is a particle filter. Several hundred guesses of the place ("particles") move as the car
moves. Each new picture shows borders and dashes, and every guess says where on the board they
would lie then. Guesses that put them on the lines of the board survive, the others die out.
The mean of the guesses is the place, and their spread tells how sure it is.
"""

from __future__ import annotations

import math
import queue
from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np

import config
from camera_motion import CameraMotion, MeasuredMotion
from car_model import CarState, MotionEstimate
from commands import STOP, Command
from detection import Detection
from track import Track

SUBPIXEL_BITS = 4  # OpenCV draws with fractions of a pixel in this precision


@dataclass(frozen=True)
class Place:
    """Where the car probably was when a picture was taken."""

    car: CarState
    spread: float  # the typical distance of a guess from the mean, in cm
    misfit: float  # how badly the lines fit the board, about 0.3 for a good place


class BoardLines:
    """Looks up how far a board point is from the lines, in pictures that are made once."""

    def __init__(self, track: Track):
        self._size = (track.length + 2 * config.PLACE_MARGIN, track.width + 2 * config.PLACE_MARGIN)
        self.to_border = self._distances([(track.inner_border, True), (track.outer_border, True)])
        dashes = [(track.points_at(np.linspace(start, end, max(2, round(end - start) + 1))), False)
                  for start, end in track.dashes]
        # A piece of a border is sometimes taken for a dash, so a dash may also lie on a border.
        self.to_dash = np.minimum(self._distances(dashes),
                                  self.to_border + config.PLACE_FALSE_DASH_COST)
        self.beside_lane, self.lane_heading = self._lane(track)

    def _distances(self, lines: list) -> np.ndarray:
        scale = config.PLACE_PIXELS_PER_CM
        picture = np.full([round(side * scale) for side in self._size[::-1]], 255, np.uint8)
        for points, is_closed in lines:
            pixels = (np.asarray(points) + config.PLACE_MARGIN) * scale * 2 ** SUBPIXEL_BITS
            cv2.polylines(picture, [np.round(pixels).astype(np.int32)], is_closed, 0, 1,
                          cv2.LINE_8, SUBPIXEL_BITS)
        return cv2.distanceTransform(picture, cv2.DIST_L2, 5) / scale

    def _lane(self, track: Track) -> tuple:
        """For each pixel the distance to the dashed line, and the driving direction there.

        Calculated once for each square cm, because it does not have to be exact.
        """
        along = np.arange(0.0, track.lap_length, 1.0)
        middles = track.points_at(along)
        headings = np.array([track.heading_at(distance) for distance in along])
        scale = config.PLACE_PIXELS_PER_CM
        height, width = self.to_border.shape
        rows, columns = np.indices((height // scale + 1, width // scale + 1))
        points = np.column_stack([columns.ravel(), rows.ravel()]) + 0.5 - config.PLACE_MARGIN
        # Compared in parts, because all places at once would need too much memory.
        nearest = np.concatenate([
            np.linalg.norm(part[:, np.newaxis] - middles, axis=2).argmin(axis=1)
            for part in np.array_split(points, 20)])
        gaps = np.linalg.norm(points - middles[nearest], axis=1)
        return tuple(values.reshape(rows.shape).repeat(scale, axis=0).repeat(scale, axis=1)
                     [:height, :width] for values in (gaps, headings[nearest]))

    @staticmethod
    def look_up(picture: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        scale, margin = config.PLACE_PIXELS_PER_CM, config.PLACE_MARGIN
        height, width = picture.shape
        rows = np.clip((y + margin) * scale, 0, height - 1).astype(np.int32)
        columns = np.clip((x + margin) * scale, 0, width - 1).astype(np.int32)
        return picture.take(rows * width + columns)  # much faster than two indexes


class SeenMotion:
    """The motion of a car that is pushed by hand in a dry run, only from the camera.

    The normal estimate would believe that it follows the commands. This one is less exact, and
    loses the place more often.
    """

    def __init__(self):
        self.state = CarState(0.0, 0.0, 0.0, config.PLACE_USUAL_SPEED)
        self._time = None
        self._turn_rate = 0.0  # radians per second

    def follow(self, measured: Optional[MeasuredMotion], captured_at: float) -> CarState:
        """The state at a new picture. Without a measurement the car goes on turning."""
        duration = 0.0 if self._time is None else captured_at - self._time
        self._time = captured_at
        if measured is not None and duration > 0:
            self._turn_rate = measured.turn / duration
        if measured is not None and measured.speed is not None:
            seen, gain = measured.speed, config.PLACE_SEEN_SPEED_GAIN
        else:
            seen, gain = config.PLACE_USUAL_SPEED, config.PLACE_USUAL_SPEED_GAIN
        speed = self.state.speed + gain * (seen - self.state.speed)
        self.state = self._moved(speed, self._turn_rate * duration, duration)
        return self.state

    def state_at(self, moment: float) -> CarState:
        """The state at a time after the last picture."""
        duration = moment - self._time
        return self._moved(self.state.speed, self._turn_rate * duration, duration)

    def _moved(self, speed: float, turn: float, duration: float) -> CarState:
        direction = self.state.heading + turn / 2
        return CarState(self.state.position_x + speed * duration * math.cos(direction),
                        self.state.position_y + speed * duration * math.sin(direction),
                        self.state.heading + turn, speed)


class Localizer:
    """Used by one thread. Only add_command may be called from another one."""

    def __init__(self, track: Track, random_seed: int = config.PLACE_SEED,
                 hears_commands: bool = True):
        """hears_commands is False for a car that is pushed by hand."""
        self.track = track
        self._lines = BoardLines(track)
        self._random = np.random.default_rng(random_seed)
        self._motion = MotionEstimate()
        self._seen_motion = None if hears_commands else SeenMotion()
        self._camera_motion = CameraMotion()
        self._new_commands = queue.SimpleQueue()
        self._command = STOP  # the newest one
        self._guesses = None  # rows of (x, y, heading), None until somebody says where to start
        self._moved_from = None  # the estimated state at the last picture
        self._misfit = config.PLACE_START_MISFIT  # a mean over the last pictures
        self._turned = 0.0  # from the estimated heading to the heading on the board
        self._place = None

    @property
    def is_sure(self) -> bool:
        """False if the guesses are far apart, or if even the best of them do not fit."""
        return (self._place is not None and self._place.spread <= config.PLACE_SPREAD_MAX
                and self._place.misfit <= config.PLACE_MISFIT_MAX)

    def start_at(self, distance: float) -> None:
        """Begin again. The car stands about here on the lane, in cm along the dashed line."""
        count = config.PLACE_GUESSES
        distances = self._random.normal(distance, config.PLACE_START_ERROR, count)
        headings = [self.track.heading_at(one) for one in distances]
        self._guesses = np.column_stack([
            self.track.points_at(distances) + self._random.normal(
                0, config.PLACE_START_BESIDE, (count, 2)),
            headings + self._random.normal(0, config.PLACE_START_TURNED, count)])
        self._misfit, self._place = config.PLACE_START_MISFIT, None

    def add_command(self, sent_at: float, command: Command) -> None:
        self._new_commands.put((sent_at, command))

    def update(self, detection: Detection, captured_at: float) -> Optional[Place]:
        """The place at the time of a new picture, or None before the start is known."""
        moved_to = self._follow_motion(detection, captured_at)
        moved_from, self._moved_from = self._moved_from or moved_to, moved_to
        if self._guesses is None:
            return None
        self._move_guesses(moved_from, moved_to)
        borders, dashes = self._visible_points(detection)
        cost = self._cost_of_lines(borders, dashes)
        # Few points say little. A picture without lines must neither tell the car that its place
        # is right nor that it is wrong.
        evidence = min(1.0, (len(borders) + len(dashes)) / config.PLACE_BORDER_POINTS)
        self._misfit += config.PLACE_MISFIT_GAIN * evidence * (float(cost.min()) - self._misfit)
        cost = evidence * cost + self._cost_of_lane()
        weights = np.exp(-config.PLACE_SHARPNESS * (cost - cost.min()))
        weights /= weights.sum()
        self._place = self._mean(weights, moved_to.speed)
        self._turned = self._place.car.heading - moved_to.heading
        self._choose_again(weights)
        return self._place

    def car_at(self, moment: float) -> CarState:
        """Where the car is at a time after the last picture, by its estimated motion."""
        now = (self._motion.advance_to(moment) if self._seen_motion is None
               else self._seen_motion.state_at(moment))
        seen = self._place.car
        ahead, right = self._moved_from.to_car([(now.position_x, now.position_y)])[0]
        x, y = seen.to_board([(ahead, right)])[0]
        return CarState(float(x), float(y), now.heading + self._turned, now.speed)

    def _follow_motion(self, detection: Detection, captured_at: float) -> CarState:
        """The estimated state at the picture, in the coordinates of the motion estimate."""
        if self._seen_motion is not None:
            measured = self._camera_motion.add(detection.room, detection.motion_points,
                                               captured_at, self._seen_motion.state.speed)
            return self._seen_motion.follow(measured, captured_at)
        while not self._new_commands.empty():
            sent_at, self._command = self._new_commands.get()
            self._motion.add_command(sent_at, self._command)
        self._motion.advance_to(captured_at)
        speed = self._motion.state_at(captured_at).speed
        measured = self._camera_motion.add(detection.room, detection.motion_points, captured_at,
                                           speed)
        # While the car stands, small errors of the measurements would add up to several cm.
        is_standing = (self._command.speed == config.SPEED_STOP
                       and speed < config.STANDING_SPEED)
        if measured is not None and not is_standing:
            self._motion.correct(measured)
        return self._motion.state_at(captured_at)

    def _move_guesses(self, before: CarState, after: CarState) -> None:
        """Move every guess like the car, each with another random error."""
        ahead, right = before.to_car([(after.position_x, after.position_y)])[0]
        turn = after.heading - before.heading
        count = len(self._guesses)
        # The errors below belong to one cm. After a skipped picture the car has moved farther. A
        # standing car has almost no error, or the guesses would drift apart while it waits.
        moved = abs(ahead) + abs(turn) * config.PLACE_CM_FOR_TURN
        share = min(max(moved, config.PLACE_REST), config.PLACE_LONGEST_STEP)
        noise = self._random.normal(0.0, 1.0, (4, count))
        ahead = ahead * (1 + config.PLACE_SPEED_ERROR * noise[0])
        ahead = ahead + share * config.PLACE_AHEAD_ERROR * noise[1]
        right = right + share * config.PLACE_SIDE_ERROR * noise[2]
        heading = self._guesses[:, 2]
        cosine, sine = np.cos(heading), np.sin(heading)
        self._guesses = np.column_stack([
            self._guesses[:, 0] + ahead * cosine - right * sine,
            self._guesses[:, 1] + ahead * sine + right * cosine,
            heading + turn + share * config.PLACE_TURN_ERROR * noise[3]])

    def _visible_points(self, detection: Detection) -> tuple:
        """Some points on the borders and on the dashes that the car sees close by."""
        borders = detection.border_points
        borders = borders[np.linalg.norm(borders, axis=1) < config.PLACE_VIEW]
        if len(borders) > config.PLACE_BORDER_POINTS:
            borders = self._random.choice(borders, config.PLACE_BORDER_POINTS, replace=False)
        shares = np.linspace(0, 1, config.PLACE_DASH_POINTS)[:, np.newaxis]
        dashes = [dash.near + (dash.far - dash.near) * shares for dash in detection.dashes
                  if np.linalg.norm(dash.middle) < config.PLACE_VIEW]
        return borders, np.vstack([np.empty((0, 2)), *dashes])

    def _cost_of_lines(self, borders: np.ndarray, dashes: np.ndarray) -> np.ndarray:
        """How badly the visible points fit the board, for each guess."""
        # 32-bit numbers are exact enough here, and the place has to be ready quickly.
        guesses = self._guesses.astype(np.float32)
        cosine, sine = np.cos(guesses[:, 2:]), np.sin(guesses[:, 2:])
        cost, weight = np.zeros(len(self._guesses)), 0.0
        for points, picture, importance in (
                (borders, self._lines.to_border, 1.0),
                (dashes, self._lines.to_dash, config.PLACE_DASH_IMPORTANCE)):
            if len(points):
                ahead, right = points.astype(np.float32).T
                gaps = self._lines.look_up(
                    picture, guesses[:, :1] + ahead * cosine - right * sine,
                    guesses[:, 1:2] + ahead * sine + right * cosine)
                # A far point is less exact, and one wrong point must not decide.
                error = config.PLACE_ERROR_NEAR + config.PLACE_ERROR_FAR * (ahead ** 2 + right ** 2)
                errors = np.minimum(gaps / error, config.PLACE_ERRORS_MAX)
                cost += importance * (errors ** 2).mean(axis=1)
                weight += importance
        return cost / max(weight, 1.0)

    def _cost_of_lane(self) -> np.ndarray:
        """Small near the dashed line. Another part of the track can look the same."""
        x, y, heading = self._guesses.T
        beside = self._lines.look_up(self._lines.beside_lane, x, y)
        turned = heading - self._lines.look_up(self._lines.lane_heading, x, y)
        turned = np.abs((turned + math.pi) % (2 * math.pi) - math.pi)
        return (config.PLACE_BESIDE_COST * np.maximum(0.0, beside - config.PLACE_BESIDE_FREE) ** 2
                + config.PLACE_TURNED_COST * np.maximum(0.0, turned - config.PLACE_TURNED_FREE) ** 2)

    def _mean(self, weights: np.ndarray, speed: float) -> Place:
        middle = weights @ self._guesses[:, :2]
        heading = math.atan2(weights @ np.sin(self._guesses[:, 2]),
                             weights @ np.cos(self._guesses[:, 2]))
        gaps = ((self._guesses[:, :2] - middle) ** 2).sum(axis=1)
        return Place(CarState(float(middle[0]), float(middle[1]), heading, speed),
                     math.sqrt(weights @ gaps), self._misfit)

    def _choose_again(self, weights: np.ndarray) -> None:
        """Copy good guesses and drop bad ones, if only a few carry most of the weight."""
        count = len(weights)
        if 1 / (weights ** 2).sum() < config.PLACE_USEFUL_SHARE * count:
            marks = (self._random.random() + np.arange(count)) / count
            chosen = np.searchsorted(np.cumsum(weights), marks)
            self._guesses = self._guesses[np.minimum(chosen, count - 1)]
