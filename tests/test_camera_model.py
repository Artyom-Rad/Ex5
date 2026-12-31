import numpy as np
import pytest

import config
from camera_model import CameraModel

WIDTH, HEIGHT = 160, 90


@pytest.mark.parametrize("camera_model", [
    CameraModel(),
    CameraModel(height=5.0, pitch=-10.0, field_of_view=90.0, forward=0.0),
    CameraModel(pitch=8.0),
])
def test_pixels_of_seen_ground_are_the_same_pixels(camera_model):
    forward, right, no_ground = camera_model.ground_seen_by_pixels(WIDTH, HEIGHT, 200.0)
    rows, columns = np.nonzero(~no_ground)
    points = np.column_stack([forward[rows, columns], right[rows, columns]])
    pixels = camera_model.pixels_of_ground(points, WIDTH, HEIGHT)
    assert len(points) > WIDTH * HEIGHT / 5
    assert pixels == pytest.approx(np.column_stack([columns, rows]), abs=1e-6)


def test_ground_of_projected_points_is_the_same_ground():
    """The other direction, at the pixels nearest to the projected points."""
    camera_model = CameraModel()
    width, height = 1280, 720
    points = np.array([(9.0, 0.0), (10.0, -5.0), (15.0, 8.0), (20.0, 2.0)])
    pixels = np.round(camera_model.pixels_of_ground(points, width, height)).astype(int)
    forward, right, no_ground = camera_model.ground_seen_by_pixels(width, height, 200.0)
    columns, rows = pixels.T
    assert not no_ground[rows, columns].any()
    seen = np.column_stack([forward[rows, columns], right[rows, columns]])
    assert seen == pytest.approx(points, abs=0.15)


def test_one_point_gives_one_pixel():
    pixels = CameraModel().pixels_of_ground((10.0, 0.0), 640, 360)
    assert pixels.shape == (1, 2)
    assert pixels[0, 0] == pytest.approx((640 - 1) / 2)


def test_right_of_the_car_is_right_in_the_picture():
    left_pixel, right_pixel = CameraModel().pixels_of_ground([(12.0, -4.0), (12.0, 4.0)], 640, 360)
    assert left_pixel[0] < right_pixel[0]


def test_points_beyond_the_view_distance_are_not_ground():
    forward, right, no_ground = CameraModel().ground_seen_by_pixels(WIDTH, HEIGHT, 30.0)
    assert (forward[~no_ground] - config.CAMERA_FORWARD).max() < 30.0 * 1.01
    assert no_ground[0].all()


def test_points_of_wrong_shape_are_rejected():
    with pytest.raises(ValueError):
        CameraModel().pixels_of_ground([1.0, 2.0, 3.0], 640, 360)


def test_camera_matches_the_picture_of_the_a4_sheet():
    """Row 233 is 20 cm ahead of the front wheels, and the horizon is at row 192."""
    camera_model = CameraModel()
    forward = camera_model.ground_seen_by_pixels(640, 360, 200.0)[0]
    assert forward[233, 320] - config.WHEELBASE == pytest.approx(20.0, abs=0.5)
    assert camera_model.pixels_of_ground((1e6, 0.0), 640, 360)[0, 1] == pytest.approx(192, abs=0.5)
    # The near edge of the sheet is 21 cm wide. Its right corner is hidden in the picture.
    left, right = camera_model.pixels_of_ground([(24.0, -10.5), (24.0, 10.5)], 640, 360)
    assert right[0] - left[0] == pytest.approx(272, abs=20)


@pytest.mark.parametrize("camera_model", [
    CameraModel(),
    CameraModel(height=5.0, pitch=-10.0, field_of_view=90.0, forward=0.0),
    CameraModel(pitch=8.0),
])
def test_pixels_of_the_directions_of_pixels_are_the_same_pixels(camera_model):
    sideways, up = camera_model.directions_of_pixels(WIDTH, HEIGHT)
    assert sideways.shape == up.shape == (HEIGHT, WIDTH)
    pixels = camera_model.pixels_of_directions(sideways.ravel(), up.ravel(), WIDTH, HEIGHT)
    columns, rows = np.meshgrid(np.arange(WIDTH), np.arange(HEIGHT))
    assert pixels == pytest.approx(np.column_stack([columns.ravel(), rows.ravel()]), abs=1e-6)


def test_signs_of_the_directions():
    sideways, up = CameraModel().directions_of_pixels(WIDTH, HEIGHT)
    assert sideways[HEIGHT // 2, 0] < 0 < sideways[HEIGHT // 2, -1]
    assert up[-1, WIDTH // 2] < 0 < up[0, WIDTH // 2]


def test_level_direction_straight_ahead_is_on_the_horizon():
    camera_model = CameraModel()
    pixel = camera_model.pixels_of_directions(np.array([0.0]), np.array([0.0]), 640, 360)[0]
    horizon = camera_model.pixels_of_ground((1e9, 0.0), 640, 360)[0]
    assert pixel == pytest.approx(horizon, abs=1e-3)


@pytest.mark.parametrize("camera_model", [CameraModel(), CameraModel(pitch=8.0)])
def test_ground_of_a_pixel_is_the_inverse_of_the_pixel_of_the_ground(camera_model):
    points = np.array([(9.0, 0.0), (10.0, -5.0), (25.0, 8.0), (60.0, -20.0)])
    pixels = camera_model.pixels_of_ground(points, 640, 360)
    for point, (column, row) in zip(points, pixels):
        seen = camera_model.ground_of_pixel(column, row, 640, 360)
        assert seen == pytest.approx(point, abs=1e-6)


def test_a_pixel_above_the_horizon_shows_no_ground():
    camera_model = CameraModel()
    assert camera_model.ground_of_pixel(320, 0, 640, 360) is None
    assert camera_model.ground_of_pixel(320, 150, 640, 360) is None
    assert camera_model.ground_of_pixel(320, 300, 640, 360) is not None


def test_points_on_the_ground_are_the_same_as_ground_points():
    camera_model = CameraModel()
    points = np.array([(9.0, 0.0), (15.0, -6.0), (40.0, 12.0)])
    with_height = np.column_stack([points, np.zeros(len(points))])
    assert camera_model.pixels_of_points(with_height, 640, 360) == pytest.approx(
        camera_model.pixels_of_ground(points, 640, 360))


def test_higher_points_are_higher_in_the_picture():
    camera_model = CameraModel()
    pixels = camera_model.pixels_of_points(
        [(30.0, 4.0, up) for up in (0.0, 2.0, config.CAMERA_HEIGHT, 7.0, 11.5)], 640, 360)
    assert (np.diff(pixels[:, 1]) < 0).all()
    assert pixels[2, 1] == pytest.approx(
        camera_model.pixels_of_ground((1e9, 4.0), 640, 360)[0, 1], abs=1.0)
