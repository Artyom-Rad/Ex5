"""Remembers the lines around the car for a short time.

The camera sees only what is ahead. In a narrow turn the lines beside the car are
already outside the picture, but the wheels can still cross them. So the lines of
the last frames are kept, in the coordinates of the estimated motion.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import replace
from typing import Optional

import cv2
import numpy as np

import config
from car_model import CarState
from detection import Dash, Detection


CAR_MIDDLE = np.array([config.WHEELBASE / 2, 0.0])


class LocalMap:
    def __init__(self, memory: float = config.MAP_MEMORY):
        """memory is in seconds. With 0 the map holds only the newest frame."""
        self._memory = memory
        self._borders = deque()  # (time, points) of each frame
        self._sure_borders = deque()  # the same, only points that were close to the car
        # Pieces of a border that looked like dashes, with the time of the border they continue.
        self._pieces = []
        self._line = np.empty((0, 2))  # the middle of the lane, in driving order
        self._line_seen_at = -math.inf
        # In cm, from frames that surely showed our lane. They belong to the board, so they
        # are not forgotten with time.
        self._dash_lengths = deque(maxlen=config.MAP_DASHES_COMPARED)
        self._learned_from = None  # where the car was then
        self._usual_dash = self._longest_dash = None  # in cm, None until enough are known

    def forget_old(self, captured_at: float) -> None:
        """Forget what was seen too long before this frame. Also needed before the first use."""
        for borders in (self._borders, self._sure_borders):
            while borders and captured_at - borders[0][0] >= self._memory:
                borders.popleft()
        self._pieces = [(moment, points) for moment, points in self._pieces
                        if captured_at - moment < self._memory]
        if captured_at - self._line_seen_at >= self._memory:
            self._line = np.empty((0, 2))

    def learn_dash_length(self, detection: Detection, seen_from: CarState) -> None:
        """Remember how long the dashes of this board are, from a frame that shows our lane."""
        place = np.array([seen_from.position_x, seen_from.position_y])
        # A slow or standing car would count the same few dashes again and again.
        if (self._learned_from is not None
                and math.dist(place, self._learned_from) < config.MAP_LEARN_STEP):
            return
        self._learned_from = place
        self._dash_lengths.extend(
            math.dist(dash.near, dash.far) for dash in detection.dashes
            if not dash.is_cut and np.linalg.norm(dash.middle) < config.MAP_SURE_DISTANCE)
        if len(self._dash_lengths) >= config.MAP_DASHES_MIN:
            self._usual_dash, long_dash = np.percentile(self._dash_lengths, (50, 90))
            self._longest_dash = config.MAP_DASH_TOO_LONG * long_dash

    def _is_too_long(self, dash: Dash) -> bool:
        """True for a piece close to the car that is longer than the dashes of this board.

        Far away true dashes run together.
        """
        return (self._longest_dash is not None
                and np.linalg.norm(dash.middle) < config.MAP_SURE_DISTANCE
                and math.dist(dash.near, dash.far) > self._longest_dash)

    def _row_behind_border(self, dashes: list, borders: np.ndarray) -> list:
        """The dashes that are our line although a border lies in between, or none.

        A car that left the lane sees its line behind the border that it crossed. Behind
        two borders it would be another part of the track. The edge of the board also looks
        like a row, but its pieces have other lengths than the dashes of this board.
        """
        if (self._usual_dash is None or any(self._is_too_long(dash) for dash in dashes)
                or np.linalg.norm(dashes[0].near) > config.REACHED_DISTANCE
                or _count_crossed(CAR_MIDDLE, dashes[0].middle, borders) > 1):
            return []
        row = []
        for dash in dashes:
            if (min(_gap(point, borders) for point in (dash.near, dash.middle, dash.far))
                    < config.MAP_DASH_TO_BORDER
                    or (row and _crosses(row[-1].middle, dash.middle, borders))):
                break
            row.append(dash)
        lengths = [math.dist(dash.near, dash.far)
                   for dash in row[:config.MAP_ROW_DASHES] if not dash.is_cut]
        is_regular = (len(row) >= config.MAP_ROW_DASHES
                      and len(lengths) >= config.MAP_ROW_DASHES - 1
                      and min(lengths) >= config.MAP_ROW_SHORTEST * self._usual_dash)
        return row if is_regular else []

    def without_false_dashes(self, detection: Detection, seen_from: CarState) -> Detection:
        """The detection without dashes that cannot belong to our lane.

        A piece of a border, the edge of the board, or a drawing in its corner can look
        like a dash. The remembered lines show that it lies on a border or behind one, and
        the other dashes of the board show that it is too long.
        """
        known = [*self._sure_borders, *self._pieces]
        borders = _seen_from(seen_from, known)
        if not detection.dashes or not len(borders):
            return detection
        # A dash is reached from the nearest point of the line, or from a car in the lane.
        # From a car on a border nothing lies in between, also not on the wrong side.
        line = seen_from.to_car(self._line) if len(self._line) else self._line
        is_in_lane = (not self.is_outside(seen_from)
                      and _gap(CAR_MIDDLE, borders) >= config.MAP_CAR_TO_BORDER)
        car_in_lane = [CAR_MIDDLE] if is_in_lane or not len(line) else []
        spaced_line = _evenly_spaced(line)
        moments = np.repeat([moment for moment, points in known],
                            [len(points) for moment, points in known])
        dashes, pieces = [], []
        for dash in detection.dashes:
            if _is_border_piece(dash, borders, spaced_line):
                # A border that breaks into pieces goes on from piece to piece, so this one
                # helps to recognize the next. It is forgotten together with the border that
                # it continues. With a time of its own, a true dash that was taken for a
                # piece would prove itself to be one in every new frame.
                moment = moments[np.linalg.norm(borders - dash.middle, axis=1).argmin()]
                piece = _points_between(dash.near, dash.far)
                pieces.append(piece)
                self._pieces.append((moment, seen_from.to_board(piece)))
                borders = np.vstack([borders, piece])
                moments = np.append(moments, np.full(len(piece), moment))
            elif self._is_too_long(dash):
                # The dashes behind it were only found by following it. It is not remembered
                # as a border, because a true dash can be longer than all others.
                pieces.append(_points_between(dash.near, dash.far))
                break
            elif (_gap(dash.middle, borders) >= config.MAP_DASH_TO_BORDER
                  and any(not _crosses(start, dash.middle, borders)
                          for start in _nearest(line, dash.middle) + car_in_lane)):
                dashes.append(dash)
        if not is_in_lane and not pieces and len(dashes) < len(detection.dashes):
            dashes = self._row_behind_border(detection.dashes, borders) or dashes
        if len(dashes) == len(detection.dashes):
            return detection
        return replace(detection.with_dashes(dashes),
                       border_pieces=np.vstack([np.empty((0, 2)), *pieces]))

    def is_outside(self, car: CarState) -> Optional[bool]:
        """True if a remembered border lies between the car and the remembered line.

        None if the line is unknown or too far away to tell.
        """
        borders = _seen_from(car, [*self._sure_borders, *self._pieces])
        if not len(borders) or not len(self._line):
            return None
        line = car.to_car(self._line)
        gaps = np.linalg.norm(line - CAR_MIDDLE, axis=1)
        nearest = int(np.argmin(gaps))
        if gaps[nearest] > config.MAP_LANE_REACH:
            return None
        return _crosses(CAR_MIDDLE, line[nearest], borders)

    def add(self, detection: Detection, seen_from: CarState, captured_at: float,
            uses_lane: bool = True) -> None:
        """Add what one frame shows. seen_from is where the car was at that time.

        uses_lane is False while a turn is finished: the camera then sees mostly the
        outer border, and the middle of the lane cannot be trusted.
        """
        self.forget_old(captured_at)
        if len(detection.border_points):
            points = detection.border_points[::config.MAP_POINT_STEP]
            self._borders.append((captured_at, seen_from.to_board(points)))
            is_close = np.linalg.norm(points, axis=1) < config.MAP_SURE_DISTANCE
            self._sure_borders.append((captured_at, seen_from.to_board(points[is_close])))

        # A line that is still far away is used only if there is nothing else.
        if detection.reaches_dashed_line or (detection.dashes and not detection.sees_borders):
            ends = [end for dash in detection.dashes for end in (dash.near, dash.far)]
            seen = seen_from.to_board(ends)
        elif detection.lane and uses_lane:
            # Without dashes the middle between the borders takes their place.
            centers = self._centers_in_lane(detection, seen_from)
            if not centers:
                return
            seen = seen_from.to_board(centers)
        else:
            return
        self._line = _replace_part(self._line, seen) if len(self._line) > 1 else seen
        self._line_seen_at = captured_at

    def _centers_in_lane(self, detection: Detection, seen_from: CarState) -> list:
        """The middle of the lane, as far as no remembered border lies in between.

        With one visible border, its wrong side can look like the lane.
        """
        centers = [place.center for place in detection.lane]
        borders = _seen_from(seen_from, [*self._sure_borders, *self._pieces])
        if not len(borders) or not len(self._line):
            return centers
        line = seen_from.to_car(self._line)
        before = line[np.argmin(np.linalg.norm(line - centers[0], axis=1))]
        for index, center in enumerate(centers):
            if _crosses(before, center, borders):
                return centers[:index]
            before = center
        return centers

    def borders_from(self, car: CarState) -> np.ndarray:
        """All remembered border points, as (forward, right) from the car."""
        return _seen_from(car, [*self._borders, *self._pieces])

    def known_line_from(self, car: CarState) -> Optional[np.ndarray]:
        """The remembered line from beside the car to its last point, or None without one."""
        line = _evenly_spaced(self._line)
        if len(line) < config.MAP_LINE_POINTS_MIN:
            return None
        from_car = car.to_car(line)
        return from_car[max(0, int(np.argmin(np.linalg.norm(from_car, axis=1))) - 2):]

    def line_from(self, car: CarState,
                  borders: Optional[np.ndarray] = None) -> Optional[np.ndarray]:
        """The line ahead of the car with a point for each cm, or None if it is unknown.

        Behind its last point the line goes on with about the same bend and between the
        borders, because the camera often sees only the beginning of a turn. The part
        that is far behind the car is forgotten here. borders can be given if borders_from was
        already called, because it is slow.
        """
        line = _evenly_spaced(self._line)
        if len(line) < config.MAP_LINE_POINTS_MIN:
            return None
        from_car = car.to_car(line)
        nearest = int(np.argmin(np.linalg.norm(from_car, axis=1)))
        if nearest > config.MAP_LINE_BEHIND:
            self._line = line[nearest - config.MAP_LINE_BEHIND:]
        if borders is None:
            borders = self.borders_from(car)
        return np.vstack([from_car[max(0, nearest - 2):], _continuation(from_car, borders)])


def _seen_from(car: CarState, borders) -> np.ndarray:
    if not borders:
        return np.empty((0, 2))
    return car.to_car(np.vstack([points for moment, points in borders]))


def _gap(point: np.ndarray, borders: np.ndarray) -> float:
    """The distance from a point to the nearest border."""
    return float(np.linalg.norm(borders - point, axis=1).min())


def _is_border_piece(dash: Dash, borders: np.ndarray, line: np.ndarray) -> bool:
    """True if a dash close to the car touches a border, or goes on where a border ends.

    A dash that continues the remembered line is a true one. Far away this cannot be told,
    because true dashes run together with a border there.
    """
    if (np.linalg.norm(dash.near) > config.REACHED_DISTANCE
            or (len(line) and _gap(dash.middle, line) <= config.MAP_JOIN_DISTANCE)):
        return False
    if min(_gap(point, borders)
           for point in (dash.near, dash.middle, dash.far)) < config.MAP_DASH_TO_BORDER:
        return True
    near = min((dash.near, dash.far), key=lambda point: _gap(point, borders))
    end = _nearest(borders, near)[0]
    if math.dist(end, near) > config.MAP_BORDER_GAP_MAX:
        return False
    steps = end - borders
    gaps = np.linalg.norm(steps, axis=1)
    is_before = (gaps > config.BORDER_END_SKIPPED) & (gaps < config.BORDER_END_LENGTH)
    if not is_before.any():
        return False
    # In the middle of a border the points on both sides cancel each other.
    direction = (steps[is_before] / gaps[is_before, np.newaxis]).mean(axis=0)
    strength = np.linalg.norm(direction)
    if strength <= config.BORDER_END_ONE_SIDED:
        return False
    onward = dash.middle - end
    ahead = onward @ direction / strength
    # A true dash beside a bent border is also ahead of its end, but farther to the side.
    aside = abs(onward[0] * direction[1] - onward[1] * direction[0]) / strength
    return bool(aside <= config.MAP_BORDER_SIDE_MAX
                and aside <= ahead * math.tan(math.radians(config.BORDER_PIECE_ANGLE)))


def _points_between(start: np.ndarray, end: np.ndarray) -> np.ndarray:
    """Points on the way between two points, as dense as the pixels of a border."""
    count = 2 + int(math.dist(start, end) * config.GROUND_PIXELS_PER_CM)
    return np.linspace(start, end, count)


def _nearest(line: np.ndarray, point: np.ndarray) -> list:
    """The point of the line that is nearest to a point, or nothing without a line."""
    if not len(line):
        return []
    return [line[np.argmin(np.linalg.norm(line - point, axis=1))]]


def _crosses(start: np.ndarray, end: np.ndarray, borders: np.ndarray) -> bool:
    """True if a border point lies on the way between two points."""
    way = end - start
    shares = np.clip((borders - start) @ way / max(way @ way, 1e-9), 0.0, 1.0)
    gaps = np.linalg.norm(start + shares[:, np.newaxis] * way - borders, axis=1)
    return bool(gaps.min() < config.MAP_CROSSING_DISTANCE)


def _count_crossed(start: np.ndarray, end: np.ndarray, borders: np.ndarray) -> int:
    """How many border lines lie on the way between two points."""
    way = np.linspace(start, end, 2 + int(2 * math.dist(start, end)))
    gaps = np.linalg.norm(way[:, np.newaxis] - borders, axis=2).min(axis=1)
    is_on_border = gaps < config.MAP_CROSSING_DISTANCE
    return int(is_on_border[0]) + int((is_on_border[1:] & ~is_on_border[:-1]).sum())


def _replace_part(line: np.ndarray, seen: np.ndarray) -> np.ndarray:
    """The remembered line, with the new points in place of the part they cover."""
    first = int(np.argmin(np.linalg.norm(line - seen[0], axis=1)))
    to_end = np.linalg.norm(line - seen[-1], axis=1)
    last = int(np.argmin(to_end))
    # The rest is kept only if the new points really end on the old line.
    joins = last >= first and to_end[last] < config.MAP_JOIN_DISTANCE
    rest = line[last + 1:] if joins else np.empty((0, 2))
    if len(rest) and len(seen) > 1 and _turns_away(seen, rest):
        rest = np.empty((0, 2))
    return np.vstack([line[:first], seen, rest])


def _turns_away(seen: np.ndarray, rest: np.ndarray) -> bool:
    """True if the old rest does not go on like the new points.

    A false dash can have bent the old line, and then a true one shows it.
    """
    # One short dash can be drawn at an odd angle, so more points are used if there are any.
    count = config.MAP_REST_POINTS
    ahead = seen[-1] - seen[-count:][0]
    onward = rest[:count][-1] - seen[-1]
    angle = math.atan2(ahead[0] * onward[1] - ahead[1] * onward[0], ahead @ onward)
    return abs(angle) > math.radians(config.MAP_REST_ANGLE)


def _evenly_spaced(line: np.ndarray) -> np.ndarray:
    """The same line with a point for each cm."""
    if len(line) < 2:
        return line
    steps = np.linalg.norm(np.diff(line, axis=0), axis=1)
    # Points that are almost the same would give the line a wild direction.
    is_new = np.append(True, steps > 0.2)
    line = line[is_new]
    distances = np.append(0.0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1)))
    wanted = np.arange(0.0, distances[-1], 1.0)
    return np.column_stack([np.interp(wanted, distances, line[:, axis]) for axis in (0, 1)])


def _continuation(line: np.ndarray, borders: np.ndarray) -> np.ndarray:
    """An arc that continues an evenly spaced line and stays between the borders."""
    steps = np.diff(line, axis=0)
    headings = np.unwrap(np.arctan2(steps[:, 1], steps[:, 0]))
    count = min(config.MAP_BEND_LENGTH, len(headings) - 1)
    limit = 1 / config.MAP_BEND_RADIUS_MIN
    line_bend = np.clip((headings[-1] - headings[-1 - count]) / count, -limit, limit)
    line_heading = headings[-3:].mean()
    if not len(borders):
        return _arcs(line[-1], np.array([line_heading]), np.array([line_bend]))[0]

    bends, turns = np.meshgrid(
        np.append(np.linspace(-limit, limit, config.MAP_ARC_BENDS), line_bend),
        np.linspace(-config.MAP_ARC_TURN, config.MAP_ARC_TURN, config.MAP_ARC_TURNS))
    bends, turns = bends.ravel(), turns.ravel()
    arcs = _arcs(line[-1], line_heading + turns, bends)
    distances = _distance_to_borders(arcs, borders, line[-1])
    # Behind a border there is a lot of free space, but it is not our lane.
    has_crossed = np.logical_or.accumulate(distances < config.MAP_CROSSING_DISTANCE, axis=1)
    too_close = np.maximum(0.0, config.MAP_ARC_CLEARANCE - np.where(has_crossed, 0.0, distances))
    cost = ((too_close ** 2).mean(axis=1)
            + config.MAP_ARC_BEND_WEIGHT * (bends - line_bend) ** 2
            + config.MAP_ARC_TURN_WEIGHT * turns ** 2)
    return arcs[np.argmin(cost)]


def _arcs(start: np.ndarray, headings: np.ndarray, bends: np.ndarray) -> np.ndarray:
    """One arc for each heading and bend, with a point for each cm."""
    ahead = (headings[:, np.newaxis]
             + bends[:, np.newaxis] * np.arange(1, config.MAP_CONTINUATION + 1))
    return start + np.cumsum(np.stack([np.cos(ahead), np.sin(ahead)], axis=2), axis=1)


def _distance_to_borders(points: np.ndarray, borders: np.ndarray, middle: np.ndarray):
    """The distance of each point to the nearest border, looked up in a small picture."""
    half, scale = config.MAP_ARC_VIEW, config.MAP_ARC_PIXELS_PER_CM
    size = 2 * half * scale
    picture = np.full((size, size), 255, np.uint8)
    pixels = np.round((borders - middle + half) * scale).astype(int)
    pixels = pixels[((pixels >= 0) & (pixels < size)).all(axis=1)]
    picture[pixels[:, 1], pixels[:, 0]] = 0
    if not len(pixels):
        return np.full(points.shape[:2], np.inf)
    distances = cv2.distanceTransform(picture, cv2.DIST_L2, 5) / scale
    places = np.round((points - middle + half) * scale).astype(int)
    return distances[places[..., 1], places[..., 0]]
