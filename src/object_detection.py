"""Finds traffic lights, crosswalks and people in the camera picture, by color and shape.

This is all that the car knows about the virtual world. The distance comes from the point
where an object touches the ground, because the camera shows every ground point at one pixel.
The size in the picture then has to fit the size that the object has at that distance.

All points are (forward, right) in centimeters from the middle of the rear axle.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

import cv2
import numpy as np

import config
from camera_model import CameraModel

SIZE = (config.FRAME_WIDTH, config.FRAME_HEIGHT)
# Possible directions of a light, in radians from the line of sight.
LIGHT_TURNS = np.radians(np.arange(-config.LIGHT_TURN_MAX, config.LIGHT_TURN_MAX + 1,
                                   config.LIGHT_TURN_STEP))


class ObjectKind(Enum):
    LIGHT = "light"
    CROSSWALK = "crosswalk"
    PERSON = "person"


class LightColor(Enum):
    RED = "red"
    YELLOW = "yellow"
    GREEN = "green"
    RED_YELLOW = "red and yellow"
    OFF = "off"


# Which of the lamps (red, yellow, green) are on for each color.
LAMPS = {
    LightColor.RED: (True, False, False), LightColor.YELLOW: (False, True, False),
    LightColor.GREEN: (False, False, True), LightColor.RED_YELLOW: (True, True, False),
    LightColor.OFF: (False, False, False),
}


@dataclass(frozen=True)
class SeenObject:
    """One object in one picture."""

    kind: ObjectKind
    position: np.ndarray  # where it touches the ground, for a crosswalk its middle
    color: Optional[LightColor] = None  # of a light, None if its lamps are covered
    # Driving direction of the lane of a light, in radians from the direction of the car. None if
    # the upper edge of the picture cuts the light.
    heading: Optional[float] = None
    is_cut: bool = False  # the side of the picture cuts a person, so the position is wrong
    area: np.ndarray = field(default_factory=lambda: np.empty((0, 2)))  # points of a crosswalk


class StripeView:
    """The ground close to the car from above, with only the color of the stripes."""

    def __init__(self, camera_model: CameraModel):
        step = 1 / config.STRIPE_CELLS_PER_CM
        self._forward, self._right = np.meshgrid(
            np.arange(config.GROUND_VIEW_NEAR, config.STRIPE_VIEW_FAR, step),
            np.arange(-config.GROUND_VIEW_SIDE, config.GROUND_VIEW_SIDE, step), indexing="ij")
        points = np.column_stack([self._forward.ravel(), self._right.ravel()])
        pixels = camera_model.pixels_of_ground(points, *SIZE).astype(np.float32)
        self._columns = pixels[:, 0].reshape(self._forward.shape)
        self._rows = pixels[:, 1].reshape(self._forward.shape)

    def crosswalks(self, mask: np.ndarray) -> list:
        """The points of each crosswalk. Stripes that are close to each other belong together."""
        ground = cv2.remap(mask, self._columns, self._rows, cv2.INTER_NEAREST)
        size = round(config.STRIPE_WIDTH * config.STRIPE_CELLS_PER_CM) + 1
        joined = cv2.morphologyEx(ground, cv2.MORPH_CLOSE, np.ones((size, size), np.uint8))
        count, labels = cv2.connectedComponents(joined)
        labels[ground == 0] = 0
        areas = []
        for label in range(1, count):
            is_part = labels == label
            if is_part.sum() >= config.STRIPE_AREA_MIN * config.STRIPE_CELLS_PER_CM ** 2:
                areas.append(np.column_stack([self._forward[is_part], self._right[is_part]]))
        return areas


class ObjectDetector:
    def __init__(self, camera_model: CameraModel = CameraModel()):
        self._camera_model = camera_model
        self._stripe_view = StripeView(camera_model)

    def detect(self, picture: np.ndarray) -> tuple:
        """All objects in a picture, also those of other lanes."""
        if picture.shape[1::-1] != SIZE:
            picture = cv2.resize(picture, SIZE, interpolation=cv2.INTER_AREA)
        hsv = cv2.cvtColor(picture, cv2.COLOR_BGR2HSV)
        found = []
        for shape, box, foot in self._standing_shapes(
                cv2.inRange(hsv, *config.LIGHT_HEAD_RANGE), config.LIGHT_DISTANCE_MAX):
            if self._fits(box, foot, config.LIGHT_HEIGHT, config.LIGHT_HEAD_WIDTH):
                found.append(SeenObject(ObjectKind.LIGHT, foot, self._light_color(hsv, foot),
                                        self._light_heading(shape, box, foot)))
        for _shape, box, foot in self._standing_shapes(
                cv2.inRange(hsv, *config.PERSON_RANGE), config.PERSON_DISTANCE_MAX):
            # People who cover each other are one wide shape, so only the height is checked.
            # The feet of a person right in front of the car are below the picture.
            is_close = box[1] + box[3] >= config.FRAME_HEIGHT
            # Of somebody at the side of the picture only a part is visible, so his size and his
            # feet cannot be measured. But he is still there.
            is_cut = box[0] == 0 or box[0] + box[2] >= config.FRAME_WIDTH
            if is_close or is_cut or self._fits(box, foot, config.PERSON_HEIGHT):
                found.append(SeenObject(ObjectKind.PERSON, foot, is_cut=is_cut))
        stripes = cv2.inRange(hsv, *config.STRIPE_RANGE)
        if stripes.any():
            found += [SeenObject(ObjectKind.CROSSWALK, area.mean(axis=0), area=area)
                      for area in self._stripe_view.crosswalks(stripes)]
        return tuple(found)

    def _standing_shapes(self, mask: np.ndarray, reach: float):
        """Yield the mask, (left, top, width, height) and the ground point of each shape."""
        # Searching only the part of the picture with this color is much faster.
        first_column, first_row, all_columns, all_rows = cv2.boundingRect(mask)
        if not all_columns:
            return
        part = mask[first_row:first_row + all_rows, first_column:first_column + all_columns]
        count, labels, stats = cv2.connectedComponentsWithStats(part)[:3]
        for label in range(1, count):
            left, top, width, height, pixels = stats[label].tolist()
            if pixels < config.OBJECT_PIXELS_MIN:
                continue
            shape = labels[top:top + height, left:left + width] == label
            lowest = np.flatnonzero(shape[-1])
            left, top = left + first_column, top + first_row
            foot = self._camera_model.ground_of_pixel(
                left + float(lowest.mean()), top + height - 1, *SIZE)
            if foot is not None and foot[0] - self._camera_model.forward <= reach:
                yield shape, (left, top, width, height), foot

    def _fits(self, box: tuple, foot: np.ndarray, height: float,
              width: Optional[float] = None) -> bool:
        """True if a shape is as high as an object at this place, and not wider than it."""
        left, top, box_width, box_height = box
        expected_top = self._pixels_above(foot, [height])[0, 1]
        # The top of a close object can be above the picture.
        expected = top + box_height - max(0.0, expected_top)
        error = config.OBJECT_HEIGHT_ERROR * expected + config.OBJECT_PIXELS_ERROR
        if abs(box_height - expected) > error:
            return False
        return width is None or box_width <= expected * width / height + error

    def _pixels_above(self, foot: np.ndarray, heights) -> np.ndarray:
        points = [(foot[0], foot[1], up) for up in heights]
        return self._camera_model.pixels_of_points(points, *SIZE)

    def _light_heading(self, shape: np.ndarray, box: tuple, foot: np.ndarray) -> Optional[float]:
        """How a light is turned: many directions are tried, and the one that fits best wins.

        A turned light is narrow, and its closer edge looks higher than the other one.
        """
        left, top = box[:2]
        if top == 0:
            return None
        ray = np.arctan2(foot[1], foot[0] - self._camera_model.forward)
        headings = ray + LIGHT_TURNS
        # The corners of the head for each direction: left and right, at the top and below.
        sides = np.array([-1, 1, -1, 1]) * config.LIGHT_HEAD_WIDTH / 2
        heights = np.array([1, 1, 0, 0]) * config.LIGHT_HEAD_HEIGHT
        heights += config.LIGHT_HEIGHT - config.LIGHT_HEAD_HEIGHT
        forward = foot[0] - np.outer(np.sin(headings), sides)
        right = foot[1] + np.outer(np.cos(headings), sides)
        pixels = self._camera_model.pixels_of_points(np.column_stack(
            [forward.ravel(), right.ravel(), np.tile(heights, len(headings))]), *SIZE)
        expected = _outline(*pixels.reshape(-1, 4, 2).transpose(2, 0, 1))
        rows, columns = np.nonzero(shape)
        seen = _outline(columns[np.newaxis] + left, rows[np.newaxis] + top)
        return float(headings[np.abs(expected - seen).sum(axis=1).argmin()])

    def _light_color(self, hsv: np.ndarray, foot: np.ndarray) -> Optional[LightColor]:
        """Which lamps are on, or None if one of them cannot be seen."""
        lamps = []
        for (column, row), color in zip(self._pixels_above(foot, config.LAMP_HEIGHTS),
                                        config.LAMP_COLORS):
            column, row = round(float(column)), round(float(row))
            if not (0 <= column < SIZE[0] and 0 <= row < SIZE[1]):
                return None
            hue, saturation, brightness = hsv[row, column].tolist()
            is_on = (_is_hue(hue, color)
                     and min(saturation, brightness) >= config.LAMP_BRIGHTNESS_MIN)
            if not is_on and brightness >= config.LAMP_BRIGHTNESS_MIN:
                return None  # something else is in front of the lamp
            lamps.append(is_on)
        return next((color for color, on in LAMPS.items() if on == tuple(lamps)), None)


def _outline(columns: np.ndarray, rows: np.ndarray) -> np.ndarray:
    """How far each row of points reaches to the left, right, top, and to the upper corners.

    The upper left corner has the smallest sum of column and row, and the upper right one has the
    largest difference. So a slanted upper edge changes these two numbers.
    """
    return np.column_stack([columns.min(axis=1), columns.max(axis=1), rows.min(axis=1),
                            (columns + rows).min(axis=1), (columns - rows).max(axis=1)])


def _is_hue(hue: int, bgr: tuple) -> bool:
    """True if a hue is that of a lamp. Red is at both ends of the scale."""
    lamp_hue = int(cv2.cvtColor(np.uint8([[bgr]]), cv2.COLOR_BGR2HSV)[0, 0, 0])
    difference = abs(hue - lamp_hue)
    return min(difference, 180 - difference) <= config.LAMP_HUE_ERROR
