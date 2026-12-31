"""Finds the dashed line and the border lines in a camera frame.

1. The frame is turned into a view of the ground from above, in centimeters.
2. Pixels that are darker than the board around them are line pixels.
3. Connected line pixels form pieces. Short pieces are dashes, long ones borders.
4. Starting at the car, dashes that continue each other are joined to a chain.

All points are (forward, right) in centimeters from the middle of the rear axle.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from functools import partial
from typing import Callable, Optional

import cv2
import numpy as np

import config
from camera_model import CameraModel
from camera_motion import RoomView, points_for_motion

CAR_FRONT = np.array([config.WHEELBASE / 2 + config.CAR_LENGTH / 2, 0.0])
STRAIGHT_AHEAD = np.array([1.0, 0.0])


@dataclass(frozen=True)
class Dash:
    near: np.ndarray
    far: np.ndarray
    is_cut: bool = False  # part of it is outside the picture

    @property
    def middle(self) -> np.ndarray:
        return (self.near + self.far) / 2

    def lies_across(self, direction: np.ndarray) -> bool:
        """True for a long piece at a large angle, such as part of a start line."""
        length = math.dist(self.near, self.far)
        alignment = (self.far - self.near) @ direction / length
        # The visible part of a cut dash can look wider than long.
        return (not self.is_cut and length > config.CROSSWISE_LENGTH
                and alignment < math.cos(math.radians(config.CROSSWISE_ANGLE)))

    def reversed(self) -> "Dash":
        return Dash(self.far, self.near, self.is_cut)


@dataclass(frozen=True)
class LanePoint:
    """The lane at one place. A border that was not found is None."""

    center: np.ndarray
    left_border: Optional[np.ndarray]
    right_border: Optional[np.ndarray]


@dataclass(frozen=True)
class Detection:
    dashes: list
    yellow_line: np.ndarray  # from the car along the dashes, empty without dashes
    green: Optional[np.ndarray]
    orange: Optional[np.ndarray]
    blue: Optional[np.ndarray]
    red: Optional[np.ndarray]
    lane: list  # one LanePoint for each place where a border was found
    border_ahead: Optional[np.ndarray]  # where a border blocks the way to the line
    # Every border pixel that was seen, as ground points.
    border_points: np.ndarray = field(default_factory=lambda: np.empty((0, 2)))
    # For measuring the motion: line pixels close to the car, and the room above the horizon.
    motion_points: np.ndarray = field(default_factory=lambda: np.empty((0, 2)))
    room: Optional[np.ndarray] = None
    # Points of border pieces that looked like dashes. The local map finds them.
    border_pieces: np.ndarray = field(default_factory=lambda: np.empty((0, 2)))
    # Traffic lights, crosswalks and people. Only drives with virtual objects look for them.
    objects: tuple = ()
    # False if nobody knows where the car is on the board. Objects may be missing in the picture
    # then, or stand at a wrong place, so the car must not drive on.
    is_place_known: bool = True
    # Finds the lane and border_ahead without the dashes. Called only if it is needed.
    walk_between_borders: Callable = lambda: ([], None)

    @property
    def sees_dashed_line(self) -> bool:
        return bool(self.dashes)

    @property
    def reaches_dashed_line(self) -> bool:
        """True if the dashed line begins close enough to steer by it."""
        return (self.sees_dashed_line
                and np.linalg.norm(self.dashes[0].near) <= config.REACHED_DISTANCE)

    @property
    def looks_like_lane(self) -> bool:
        """True if dashes close to the car lie between two borders."""
        narrowest, widest = config.LANE_WIDTHS
        return self.reaches_dashed_line and any(
            narrowest <= math.dist(place.left_border, place.right_border) <= widest
            for place in self.lane
            if place.left_border is not None and place.right_border is not None)

    @property
    def sees_borders(self) -> bool:
        return bool(self.lane) or self.border_ahead is not None

    def for_report(self) -> "Detection":
        """Only what the reports need. The points and pictures would fill the memory of a run
        without a time limit.
        """
        nothing = np.empty((0, 2))
        return replace(self, border_points=nothing, motion_points=nothing, room=None,
                       border_pieces=nothing, objects=(), walk_between_borders=lambda: ([], None))

    def with_dashes(self, dashes: list) -> "Detection":
        """The same picture, if only these dashes belong to our lane."""
        # The lane was measured along the old dashes, so it is not used any more.
        lane, border_ahead = self.walk_between_borders()
        others = replace(self, lane=lane, border_ahead=border_ahead)
        if not dashes:
            return replace(others, dashes=[], yellow_line=np.empty((0, 2)), green=None,
                           orange=None, blue=None, red=None)
        return replace(others, **_dots(dashes))


class GroundView:
    """Turns a frame into a picture of the ground from above."""

    def __init__(self, camera_model: CameraModel):
        step = 1 / config.GROUND_PIXELS_PER_CM
        forward, right = np.meshgrid(
            np.arange(config.GROUND_VIEW_FAR, config.GROUND_VIEW_NEAR, -step),
            np.arange(-config.GROUND_VIEW_SIDE, config.GROUND_VIEW_SIDE, step),
            indexing="ij",
        )
        points = np.column_stack([forward.ravel(), right.ravel()])
        pixels = camera_model.pixels_of_ground(points, config.DETECTION_WIDTH, config.DETECTION_HEIGHT)
        self._frame_columns = pixels[:, 0].reshape(forward.shape).astype(np.float32)
        self._frame_rows = pixels[:, 1].reshape(forward.shape).astype(np.float32)
        outside = (
            (self._frame_columns < 0) | (self._frame_columns > config.DETECTION_WIDTH - 1)
            | (self._frame_rows > config.DETECTION_HEIGHT - 1)
        )
        # The margin removes the dark edge between the picture and the outside.
        outside = cv2.dilate(outside.astype(np.uint8), np.ones((3, 3), np.uint8))
        self.is_visible = outside == 0
        outside[0], outside[-1], outside[:, 0], outside[:, -1] = 1, 1, 1, 1
        self.is_edge = cv2.dilate(outside, np.ones((3, 3), np.uint8)) == 1

    def look(self, frame_image: np.ndarray) -> np.ndarray:
        """The ground from above, from a frame of detection size."""
        return cv2.remap(frame_image, self._frame_columns, self._frame_rows, cv2.INTER_LINEAR)

    def to_ground(self, columns, rows) -> np.ndarray:
        scale = config.GROUND_PIXELS_PER_CM
        return np.column_stack([
            config.GROUND_VIEW_FAR - np.asarray(rows) / scale,
            np.asarray(columns) / scale - config.GROUND_VIEW_SIDE,
        ])

    def values_at(self, mask: np.ndarray, points: np.ndarray) -> np.ndarray:
        """Values of a mask at ground points. Points outside the view give False."""
        scale = config.GROUND_PIXELS_PER_CM
        rows = np.round((config.GROUND_VIEW_FAR - points[:, 0]) * scale).astype(int)
        columns = np.round((points[:, 1] + config.GROUND_VIEW_SIDE) * scale).astype(int)
        height, width = mask.shape
        inside = (rows >= 0) & (rows < height) & (columns >= 0) & (columns < width)
        values = np.zeros(len(points), bool)
        values[inside] = mask[rows[inside], columns[inside]]
        return values


class LineDetector:
    def __init__(self, camera_model: CameraModel = CameraModel()):
        self._view = GroundView(camera_model)
        self._room_view = RoomView(camera_model)

    def detect(self, frame_image: np.ndarray) -> Detection:
        size = (config.DETECTION_WIDTH, config.DETECTION_HEIGHT)
        if frame_image.shape[1::-1] != size:
            frame_image = cv2.resize(frame_image, size, interpolation=cv2.INTER_AREA)
        line_mask = self._find_line_pixels(self._view.look(frame_image))
        rows, columns = np.nonzero(line_mask)
        return replace(self._find_track(line_mask),
                       motion_points=points_for_motion(self._view.to_ground(columns, rows)),
                       room=self._room_view.look(frame_image))

    def _find_track(self, line_mask: np.ndarray) -> Detection:
        # First the pieces are sorted, then the dashes of our lane are joined. The borders are
        # searched beside the dashes, or by walking between the borders if no dash is close.
        candidates, border_mask = self._split_pieces(line_mask)
        dashes = self._join_dashes(candidates, border_mask)
        rows, columns = np.nonzero(border_mask)
        border_points = self._view.to_ground(columns, rows)
        if not dashes:
            lane, border_ahead = self._walk_between_borders(border_mask)
            return Detection([], np.empty((0, 2)), None, None, None, None, lane, border_ahead,
                             border_points)

        walk = partial(self._walk_between_borders, border_mask)
        if np.linalg.norm(dashes[0].near) <= config.REACHED_DISTANCE:
            lane, border_ahead = self._find_lane(_line_of_middles(dashes), border_mask), None
        else:
            lane, border_ahead = walk()
        return Detection(**_dots(dashes), lane=lane, border_ahead=border_ahead,
                         border_points=border_points, walk_between_borders=walk)

    def _find_line_pixels(self, ground: np.ndarray) -> np.ndarray:
        # An odd size keeps the result centered on the same pixel.
        size = 2 * round(config.LINE_SURROUNDINGS * config.GROUND_PIXELS_PER_CM / 2) + 1
        # Closing removes dark shapes narrower than the kernel, so it gives the
        # color that the board would have without the lines.
        board = cv2.morphologyEx(ground, cv2.MORPH_CLOSE, np.ones((size, size), np.uint8))
        # The brightest of blue, green and red is high on white and on pink
        # boards, and low only on dark lines.
        board_brightness = _brightest_color(board)
        typical_brightness = np.percentile(board_brightness[self._view.is_visible],
                                           config.BOARD_PERCENTILE)
        is_dark = _brightest_color(ground) < board_brightness * config.LINE_DARKNESS
        is_on_board = board_brightness > typical_brightness * config.BOARD_BRIGHTNESS
        # Blue ink, such as a start line, absorbs less blue than red.
        kept_light = ground / np.maximum(board, 1).astype(np.float32)
        is_blue = kept_light[:, :, 0] - kept_light[:, :, 2] > config.BLUE_INK
        return (is_dark & is_on_board & ~is_blue & self._view.is_visible).astype(np.uint8)

    def _split_pieces(self, line_mask: np.ndarray):
        """Sort the connected pieces into possible dashes and border lines."""
        count, labels, stats = cv2.connectedComponentsWithStats(line_mask)[:3]
        border_mask = np.zeros(line_mask.shape, bool)
        candidates, border_ends = [], []
        for label in range(1, count):
            left, top, width, height = stats[label, :4]
            window = (slice(top, top + height), slice(left, left + width))
            is_piece = labels[window] == label
            size = math.hypot(width, height) / config.GROUND_PIXELS_PER_CM
            if size >= config.DASH_LENGTH_MIN:
                rows, columns = np.nonzero(is_piece)
                points = self._view.to_ground(columns + left, rows + top)
                is_cut = bool((is_piece & self._view.is_edge[window]).any())
                dash = _as_dash(points, is_cut)
                if dash is not None:
                    candidates.append(dash)
                elif size >= config.BORDER_LENGTH_MIN:
                    border_mask[window] |= is_piece
                    border_ends += _ends_of_border(points)
        return _without_border_pieces(candidates, border_ends), border_mask

    def _join_dashes(self, candidates: list, border_mask: np.ndarray) -> list:
        """The dashes of our lane, in driving order.

        Every dash close to the car, on our side of the borders, is tried as the
        first one. The chain with the best score wins.
        """
        best_chain, best_score = [], -math.inf
        for index, candidate in enumerate(candidates):
            for dash in (candidate, candidate.reversed()):
                cost = _cost_to_continue(CAR_FRONT, STRAIGHT_AHEAD, dash,
                                         config.FIRST_DASH_COST_MAX, config.FIRST_ANGLE_MAX)
                if cost is not None and not self._crosses(CAR_FRONT, dash.near, border_mask):
                    others = candidates[:index] + candidates[index + 1:]
                    chain = self._continue_chain(dash, others, border_mask)
                    score = _score(chain) - cost
                    if score > best_score:
                        best_chain, best_score = chain, score
        return best_chain

    def _continue_chain(self, first: Dash, others: list, border_mask: np.ndarray) -> list:
        chain = [first]
        remaining = list(others)
        ends = np.array([(dash.near, dash.far) for dash in remaining]).reshape(-1, 2, 2)
        # Short dashes are drawn at odd angles, so the direction comes from the
        # step between two dashes. Before the second dash it is only a guess.
        direction = STRAIGHT_AHEAD
        largest_cost, largest_angle = config.SECOND_DASH_COST_MAX, config.FIRST_ANGLE_MAX
        while True:
            last = chain[-1]
            options = []
            # Most dashes are too far away. Measuring all the gaps at once is much faster.
            gaps = np.hypot(*(ends - last.far).transpose(2, 0, 1))
            for index in np.flatnonzero(gaps.min(axis=1, initial=np.inf) <= largest_cost):
                candidate = remaining[index]
                for dash in (candidate, candidate.reversed()):
                    cost = _cost_to_continue(last.far, direction, dash,
                                             largest_cost, largest_angle)
                    if (cost is not None
                            and not dash.lies_across(_unit(dash.middle - last.middle))
                            and not self._crosses(last.far, dash.near, border_mask)):
                        options.append((cost, index, dash))
            if not options:
                return chain
            index, dash = min(options, key=lambda option: option[0])[1:]
            remaining.pop(index)
            ends = np.delete(ends, index, axis=0)
            chain.append(dash)
            direction = _unit(dash.middle - last.middle)
            largest_cost, largest_angle = config.DASH_COST_MAX, config.CHAIN_ANGLE_MAX

    def _crosses(self, start: np.ndarray, end: np.ndarray, border_mask: np.ndarray) -> bool:
        """True if a border line lies between two points."""
        parts = np.linspace(0, 1, 60)[:, np.newaxis]
        return bool(self._view.values_at(border_mask, start + (end - start) * parts).any())

    def _walk_between_borders(self, border_mask: np.ndarray):
        """The lane without the help of dashes, and where a border blocks the way.

        Starting at the car, each step goes to the center between the borders and
        then a little further in the direction of the lane.
        """
        lane, position, direction = [], CAR_FRONT, STRAIGHT_AHEAD
        for _step in range(round(config.LOOK_AHEAD_LIMIT / config.WALK_STEP)):
            to_right = np.array([-direction[1], direction[0]])
            place = _lane_point(self._first_border(position, -to_right, border_mask),
                                self._first_border(position, to_right, border_mask),
                                to_right, config.TYPICAL_LANE_WIDTH / 2)
            if place is not None:
                if lane:
                    # The mean of both directions follows a bend without shaking.
                    direction = _unit(direction + _unit(place.center - lane[-1].center))
                lane.append(place)
                position = place.center
            next_position = position + direction * config.WALK_STEP
            if self._crosses(position, next_position, border_mask):
                return lane, next_position
            position = next_position
        return lane, None

    def _find_lane(self, line: np.ndarray, border_mask: np.ndarray) -> list:
        """Search for the borders to the left and to the right of a line."""
        borders = []
        for start, end in zip(line[:-1], line[1:]):
            ahead = _unit(end - start)
            to_right = np.array([-ahead[1], ahead[0]])
            middle = (start + end) / 2
            borders.append((self._first_border(middle, -to_right, border_mask),
                            self._first_border(middle, to_right, border_mask), to_right))
        widths = [np.linalg.norm(right - left) for left, right, to_right in borders
                  if left is not None and right is not None]
        half_width = (np.median(widths) if widths else config.TYPICAL_LANE_WIDTH) / 2
        places = [_lane_point(left, right, to_right, half_width)
                  for left, right, to_right in borders]
        return [place for place in places if place is not None]

    def _first_border(self, start, side, border_mask: np.ndarray) -> Optional[np.ndarray]:
        distances = np.arange(0.0, config.BORDER_SEARCH_FAR, 0.1)
        path = start + distances[:, np.newaxis] * side
        hits = self._view.values_at(border_mask, path)
        return path[np.argmax(hits)] if hits.any() else None


def _brightest_color(image: np.ndarray) -> np.ndarray:
    """The largest of blue, green and red in each pixel. Faster than numpy does it."""
    blue, green, red = cv2.split(image)
    return cv2.max(cv2.max(blue, green), red)


def _dots(dashes: list) -> dict:
    """The yellow line through the dashes and the four dots on it."""
    yellow_line = _yellow_line(dashes)
    whole_dashes = [dash for dash in dashes
                    if not dash.is_cut and dash.near[0] <= config.LOOK_AHEAD_LIMIT]
    next_dash = whole_dashes[0] if whole_dashes else dashes[0]
    farthest = yellow_line[-1]
    return dict(dashes=dashes, yellow_line=yellow_line, green=yellow_line[0],
                orange=next_dash.near, blue=next_dash.far,
                red=farthest if farthest[0] > config.LOOK_AHEAD_LIMIT else None)


def _as_dash(points: np.ndarray, is_cut: bool) -> Optional[Dash]:
    """The two ends of a piece, or None if its shape does not fit a dash."""
    from_middle = points - points.mean(axis=0)
    # The longest direction of the piece is the main axis of its points.
    axes = np.linalg.eigh(from_middle.T @ from_middle)[1]
    along, across = from_middle @ axes[:, 1], from_middle @ axes[:, 0]
    length = np.ptp(along)
    if not config.DASH_LENGTH_MIN <= length <= config.DASH_LENGTH_MAX:
        return None
    if np.ptp(across) > config.DASH_WIDTH_MAX:
        return None
    margin = 0.2  # average the last 2 mm of each end
    return Dash(points[along <= along.min() + margin].mean(axis=0),
                points[along >= along.max() - margin].mean(axis=0), is_cut)


def _ends_of_border(points: np.ndarray) -> list:
    """The ends of a border as (end, direction in which it would go on).

    The end near the car is left out, because pieces break off only far away.
    """
    ends = []
    forward, right = points.T
    nearest_to_car = points[np.linalg.norm(points, axis=1).argmin()]
    for index in {int(forward.argmax()), int(right.argmin()), int(right.argmax())}:
        end = points[index]
        if math.dist(end, nearest_to_car) < config.BORDER_END_LENGTH:
            continue
        steps = end - points
        gaps = np.linalg.norm(steps, axis=1)
        is_before = (gaps > config.BORDER_END_SKIPPED) & (gaps < config.BORDER_END_LENGTH)
        if not is_before.any():
            continue
        # In the middle of a border the points on both sides cancel each other.
        direction = (steps[is_before] / gaps[is_before, np.newaxis]).mean(axis=0)
        if np.linalg.norm(direction) > config.BORDER_END_ONE_SIDED:
            ends.append((end, _unit(direction)))
    return ends


def _without_border_pieces(candidates: list, border_ends: list) -> list:
    """The possible dashes without small pieces that continue the end of a border."""
    remaining, ends = list(candidates), list(border_ends)
    while ends:
        end, direction = ends.pop()
        pieces = [dash.reversed() if math.dist(dash.far, end) < math.dist(dash.near, end)
                  else dash for dash in remaining]
        matches = [index for index, piece in enumerate(pieces)
                   if _continues_border(piece, end, direction)]
        if matches:
            # Only the nearest one, because the next round starts from its far end.
            nearest = min(matches, key=lambda index: math.dist(pieces[index].near, end))
            piece = pieces[nearest]
            del remaining[nearest]
            # The next piece can continue this one.
            ends.append((piece.far, _unit(_unit(piece.middle - end) + direction)))
    return remaining


def _continues_border(piece: Dash, end: np.ndarray, direction: np.ndarray) -> bool:
    """True for a small piece close behind the end of a border, in its direction."""
    return (math.dist(piece.near, end) <= config.BORDER_GAP_MAX
            and math.dist(piece.near, piece.far) <= config.BORDER_PIECE_MAX
            and _unit(piece.middle - end) @ direction
            >= math.cos(math.radians(config.BORDER_PIECE_ANGLE)))


def _lane_point(left, right, to_right: np.ndarray, half_width: float) -> Optional[LanePoint]:
    """The lane between two borders. One border is enough if the width is known."""
    if left is not None and right is not None:
        return LanePoint((left + right) / 2, left, right)
    if left is not None:
        return LanePoint(left + to_right * half_width, left, None)
    if right is not None:
        return LanePoint(right - to_right * half_width, None, right)
    return None


def _unit(vector: np.ndarray) -> np.ndarray:
    return vector / np.linalg.norm(vector)


def _score(chain: list) -> float:
    """High for a long chain that leads ahead."""
    score = config.DASH_SCORE * min(len(chain), config.SCORED_DASHES_MAX)
    first = chain[0]
    if len(chain) > 1:
        first_step = _unit(chain[1].middle - first.middle)
        score -= config.SIDEWAYS_PENALTY * (1 - first_step @ STRAIGHT_AHEAD)
    else:
        first_step = _unit(first.middle - CAR_FRONT)
    if first.lies_across(first_step):
        score -= config.CROSSWISE_PENALTY
    return score


def _cost_to_continue(position, direction, dash: Dash, largest_cost: float,
                      largest_angle: float) -> Optional[float]:
    """How badly a dash continues a line, or None if it does not continue it.

    The cost is the gap in cm, and it grows with the change of direction. So a
    dash straight ahead may be farther away than a dash to the side.
    """
    gap = math.dist(dash.near, position)
    # Checked first, because it rules out most dashes and this runs very often.
    if gap > largest_cost or gap > math.dist(dash.far, position):
        return None
    alignment = _unit(dash.middle - position) @ direction  # cosine of the angle
    cost = gap * (2 - alignment)
    is_continuation = (cost <= largest_cost
                       and alignment >= math.cos(math.radians(largest_angle)))
    return cost if is_continuation else None


def _line_of_middles(dashes: list) -> np.ndarray:
    if len(dashes) == 1:
        return np.array([dashes[0].near, dashes[0].far])
    return np.array([dash.middle for dash in dashes])


def _yellow_line(dashes: list) -> np.ndarray:
    """A line through the dashes, continued back to the front of the car."""
    points = [end for dash in dashes for end in (dash.near, dash.far)]
    line = _line_of_middles(dashes)
    first_direction = _unit(line[1] - line[0])
    back_to_car = max(0.0, (points[0] - CAR_FRONT) @ first_direction)
    return np.vstack([points[0] - first_direction * back_to_car] + points)
