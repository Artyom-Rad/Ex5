"""Converts between pixels of the car camera and points on the ground.

Ground points are (forward, right) in centimeters from the middle of the rear
axle. The lens bends straight lines. A ray that is `angle` degrees away from the middle
of the picture reaches the pixel at the distance

    pixels_per_degree * angle * (1 + bend * angle ** 2)

from the middle. `bend` is chosen so that the picture is as wide as the field of view.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

import numpy as np

import config

SMALLEST_RADIUS = 1e-9  # avoids 0 / 0 exactly in the middle of the picture
NEWTON_STEPS = 8  # more than enough for an exact result


@dataclass(frozen=True)
class CameraModel:
    height: float = config.CAMERA_HEIGHT
    pitch: float = config.CAMERA_PITCH
    field_of_view: float = config.CAMERA_FIELD_OF_VIEW
    forward: float = config.CAMERA_FORWARD
    pixels_per_degree: float = config.CAMERA_PIXELS_PER_DEGREE

    @property
    def _bend(self) -> float:
        side = self.field_of_view / 2
        return (config.FRAME_WIDTH / 2 / (self.pixels_per_degree * side) - 1) / side ** 2

    def _radius_of_angle(self, degrees, image_width: int):
        scale = self.pixels_per_degree * image_width / config.FRAME_WIDTH
        return scale * degrees * (1 + self._bend * degrees ** 2)

    def _angle_of_radius(self, radius, image_width: int):
        """The inverse of _radius_of_angle, by Newton's method."""
        scale = self.pixels_per_degree * image_width / config.FRAME_WIDTH
        degrees = radius / scale
        for _step in range(NEWTON_STEPS):
            error = self._radius_of_angle(degrees, image_width) - radius
            degrees = degrees - error / (scale * (1 + 3 * self._bend * degrees ** 2))
        return degrees

    def ground_seen_by_pixels(self, image_width: int, image_height: int, view_distance: float):
        """For each pixel: ground point (forward, right) and whether it sees none.

        Rays that reach the ground beyond the view distance count as none.
        """
        forward, ray_right, down = self._rays_of_pixels(image_width, image_height)
        no_ground = down <= self.height / view_distance
        ray_length = self.height / np.where(no_ground, 1.0, down)
        return self.forward + forward * ray_length, ray_right * ray_length, no_ground

    def directions_of_pixels(self, image_width: int, image_height: int) -> tuple:
        """For each pixel the angle to the right and up from the horizon, in degrees."""
        forward, right, down = self._rays_of_pixels(image_width, image_height)
        return (np.degrees(np.arctan2(right, forward)),
                np.degrees(np.arctan2(-down, np.hypot(forward, right))))

    def _rays_of_pixels(self, image_width: int, image_height: int) -> tuple:
        """The direction (forward, right, down) of each pixel, along the ground."""
        columns, rows = np.meshgrid(np.arange(image_width), np.arange(image_height))
        return self._rays(columns, rows, image_width, image_height)

    def _rays(self, columns, rows, image_width: int, image_height: int) -> tuple:
        from_center_x = columns - (image_width - 1) / 2
        from_center_y = rows - (image_height - 1) / 2
        radius = np.maximum(np.hypot(from_center_x, from_center_y), SMALLEST_RADIUS)
        ray_angle = np.radians(self._angle_of_radius(radius, image_width))

        ray_right = np.sin(ray_angle) * from_center_x / radius
        ray_down = np.sin(ray_angle) * from_center_y / radius
        ray_ahead = np.cos(ray_angle)

        pitch = math.radians(self.pitch)
        forward = ray_ahead * math.cos(pitch) + ray_down * math.sin(pitch)
        down = ray_down * math.cos(pitch) - ray_ahead * math.sin(pitch)
        return forward, ray_right, down

    def ground_of_pixel(self, column: float, row: float, image_width: int,
                        image_height: int) -> Optional[np.ndarray]:
        """The ground point (forward, right) that one pixel shows, or None above the horizon."""
        forward, right, down = self._rays(column, row, image_width, image_height)
        if down <= self.height / config.VIEW_DISTANCE:
            return None
        return np.array([self.forward + forward * self.height / down,
                         right * self.height / down])

    def pixels_of_directions(self, sideways, up, image_width: int,
                             image_height: int) -> np.ndarray:
        """Pixels (column, row) that look in the given directions.

        Both are in degrees. sideways is positive to the right, up is seen from the horizon.
        """
        sideways, up, pitch = np.radians(sideways), np.radians(up), math.radians(self.pitch)
        level = np.cos(up) * np.cos(sideways)
        ahead = level * math.cos(pitch) + np.sin(up) * math.sin(pitch)
        down = level * math.sin(pitch) - np.sin(up) * math.cos(pitch)
        return self._pixels_of_rays(ahead, np.cos(up) * np.sin(sideways), down,
                                    image_width, image_height)

    def pixels_of_ground(self, points, image_width: int, image_height: int) -> np.ndarray:
        """Pixels (column, row) that show ground points in front of the lens."""
        forward, right = np.asarray(points, dtype=float).reshape(-1, 2).T
        return self._pixels_at(forward, right, self.height, image_width, image_height)

    def pixels_of_points(self, points, image_width: int, image_height: int) -> np.ndarray:
        """Pixels that show points (forward, right, up) in cm, up is measured from the ground."""
        forward, right, up = np.asarray(points, dtype=float).reshape(-1, 3).T
        return self._pixels_at(forward, right, self.height - up, image_width, image_height)

    def _pixels_at(self, forward, right, below, image_width: int,
                   image_height: int) -> np.ndarray:
        """below is how far the points are below the lens."""
        forward = forward - self.forward
        pitch = math.radians(self.pitch)
        ahead = forward * math.cos(pitch) - below * math.sin(pitch)
        down = below * math.cos(pitch) + forward * math.sin(pitch)
        return self._pixels_of_rays(ahead, right, down, image_width, image_height)

    def _pixels_of_rays(self, ahead, right, down, image_width: int,
                        image_height: int) -> np.ndarray:
        from_axis = np.maximum(np.hypot(right, down), SMALLEST_RADIUS)
        radius = self._radius_of_angle(np.degrees(np.arctan2(from_axis, ahead)), image_width)
        return np.column_stack([
            (image_width - 1) / 2 + radius * right / from_axis,
            (image_height - 1) / 2 + radius * down / from_axis,
        ])
