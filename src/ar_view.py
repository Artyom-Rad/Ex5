"""Draws the virtual objects into a camera picture, where the camera would see them.

Lights and people are flat shapes that stand on the ground. A light is turned with its lane, and
a person always faces the camera.
"""

from __future__ import annotations

import math

import cv2
import numpy as np

import config
from camera_model import CameraModel
from car_model import CarState
from object_detection import LAMPS, ObjectKind

SUBPIXEL_BITS = 4  # OpenCV draws with fractions of a pixel in this precision
CIRCLE = np.linspace(0, 2 * math.pi, 16, endpoint=False)
EDGE_PARTS = np.linspace(0, 1, 7)  # the lens bends long straight edges
HEAD_BOTTOM = config.LIGHT_HEIGHT - config.LIGHT_HEAD_HEIGHT


def draw_objects(picture: np.ndarray, car: CarState, objects: tuple,
                 camera_model: CameraModel = CameraModel()) -> np.ndarray:
    """A copy of the picture with the objects, as a car at this place sees them."""
    view = _View(picture.copy(), car, camera_model)
    objects = [thing for thing in objects if view.may_show(thing)]
    for thing in objects:
        if thing.kind is ObjectKind.CROSSWALK:
            _draw_stripes(view, thing)
        _draw_stop_line(view, thing)
    standing = []
    for thing in objects:
        if thing.kind is ObjectKind.LIGHT:
            standing += [(foot, thing) for foot in thing.feet()]
        else:
            standing += [(thing.foot_of(person), None) for person in thing.people]
    # From far to near, so that a close object covers one behind it.
    for foot, light in sorted(standing, key=lambda item: -view.distance_to(item[0])):
        if view.is_ahead(foot):
            _draw_person(view, foot) if light is None else _draw_light(view, foot, light)
    return view.picture


class _View:
    """One picture and the camera that took it."""

    def __init__(self, picture: np.ndarray, car: CarState, camera_model: CameraModel):
        self.picture = picture
        self._car = car
        self._camera_model = camera_model
        self._lens = car.to_board([(camera_model.forward, 0.0)])[0]

    def distance_to(self, point: np.ndarray) -> float:
        return math.dist(point, self._lens)

    def may_show(self, thing) -> bool:
        """False for an object that is too far away, or completely behind the camera."""
        ahead = self._car.to_car([thing.place.middle])[0, 0] - self._camera_model.forward
        return (ahead > -config.LIGHT_STOP_DISTANCE
                and self.distance_to(thing.place.middle) < config.AR_VIEW_DISTANCE)

    def is_ahead(self, point: np.ndarray) -> bool:
        return self._car.to_car([point])[0, 0] > self._camera_model.forward

    def direction_to(self, point: np.ndarray) -> np.ndarray:
        """From the camera to a board point, with the length 1."""
        return (point - self._lens) / self.distance_to(point)

    def fill(self, points: np.ndarray, heights, color: tuple) -> None:
        """Fill the shape between board points at heights above the ground."""
        self._fill_from_car(self._car.to_car(points), heights, color)

    def _fill_from_car(self, on_ground: np.ndarray, heights, color: tuple) -> None:
        height, width = self.picture.shape[:2]
        pixels = self._camera_model.pixels_of_points(
            np.column_stack([on_ground, np.broadcast_to(heights, len(on_ground))]), width, height)
        cv2.fillPoly(self.picture, [np.round(pixels * 2 ** SUBPIXEL_BITS).astype(np.int32)],
                     color, cv2.LINE_AA, SUBPIXEL_BITS)

    def fill_standing(self, foot: np.ndarray, sideways: np.ndarray, shape, color: tuple) -> None:
        """Fill a flat shape of (right, up) points that stands on the ground."""
        right, up = np.asarray(shape, dtype=float).T
        self.fill(foot + right[:, np.newaxis] * sideways, up, color)

    def fill_ground(self, place, corners, color: tuple) -> None:
        """Fill a rectangle on the ground, given by its (ahead, right) corners at a place."""
        corners = np.array(corners, dtype=float)
        edges = [start + (end - start) * EDGE_PARTS[:, np.newaxis]
                 for start, end in zip(corners, np.roll(corners, -1, axis=0))]
        points = self._car.to_car(place.points(np.vstack(edges)))
        # A shape behind the camera would be drawn below the picture. That only costs time.
        if points[:, 0].max() > self._camera_model.forward:
            self._fill_from_car(points, 0.0, color)


def _rectangle(left: float, right: float, bottom: float, top: float) -> list:
    return [(left, bottom), (right, bottom), (right, top), (left, top)]


def _across(direction: np.ndarray) -> np.ndarray:
    """To the right of a direction."""
    return np.array([-direction[1], direction[0]])


def _draw_stop_line(view: _View, thing) -> None:
    half = config.STOP_LINE_WIDTH / 2
    place = thing.line_place
    view.fill_ground(place, _rectangle(-half, half, place.edge(-1), place.edge(1)),
                     config.STOP_LINE_COLOR)


def stripes_of(crosswalk) -> list:
    """The (left, right) sides of each stripe, from the dashed line. They lie along the lane."""
    left = crosswalk.place.edge(-1, -config.STRIPE_INSET)
    right = crosswalk.place.edge(1, -config.STRIPE_INSET)
    # With as many stripes as fit, and one gap less than stripes.
    count = max(1, int((right - left + config.STRIPE_WIDTH) / (2 * config.STRIPE_WIDTH)))
    first = (left + right - (2 * count - 1) * config.STRIPE_WIDTH) / 2
    starts = first + 2 * config.STRIPE_WIDTH * np.arange(count)
    return [(float(start), float(start) + config.STRIPE_WIDTH) for start in starts]


def _draw_stripes(view: _View, crosswalk) -> None:
    half = config.CROSSWALK_DEPTH / 2
    for left, right in stripes_of(crosswalk):
        view.fill_ground(crosswalk.place, _rectangle(-half, half, left, right),
                         config.STRIPE_COLOR)


def _draw_person(view: _View, foot: np.ndarray) -> None:
    sideways = _across(view.direction_to(foot))
    half, height = config.PERSON_WIDTH / 2, config.PERSON_HEIGHT
    head = 0.45 * config.PERSON_WIDTH
    body = [(-0.6 * half, 0.0), (0.6 * half, 0.0), (half, 0.6 * height), (0.7 * half, 0.8 * height),
            (-0.7 * half, 0.8 * height), (-half, 0.6 * height)]
    view.fill_standing(foot, sideways, body, config.PERSON_COLOR)
    view.fill_standing(foot, sideways, np.column_stack(
        [head * np.cos(CIRCLE), height - head + head * np.sin(CIRCLE)]), config.PERSON_COLOR)


def _draw_light(view: _View, foot: np.ndarray, light) -> None:
    heading = light.place.heading
    ahead = np.array([math.cos(heading), math.sin(heading)])
    # The front is seen by whoever drives in the direction of the lane.
    is_front = view.direction_to(foot) @ ahead > 0
    color = config.LIGHT_HEAD_COLOR if is_front else config.LIGHT_BACK_COLOR
    half = config.LIGHT_POLE_WIDTH / 2
    view.fill_standing(foot, _across(view.direction_to(foot)),
                       _rectangle(-half, half, 0.0, HEAD_BOTTOM + 0.2), color)
    half = config.LIGHT_HEAD_WIDTH / 2
    view.fill_standing(foot, _across(ahead),
                       _rectangle(-half, half, HEAD_BOTTOM, config.LIGHT_HEIGHT), color)
    if not is_front:
        return
    for up, lamp_color, is_on in zip(config.LAMP_HEIGHTS, config.LAMP_COLORS, LAMPS[light.color]):
        circle = config.LAMP_RADIUS * np.column_stack([np.cos(CIRCLE), np.sin(CIRCLE)])
        view.fill_standing(foot, _across(ahead), circle + (0.0, up),
                           lamp_color if is_on else config.LAMP_OFF_COLOR)
