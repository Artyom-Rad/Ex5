"""Finding virtual objects in the camera picture: true places, lamp colors and no false alarms.

The pictures come from the simulated camera, and ar_view draws the objects into them, so the
whole way from a place on the board to a place in the car is checked.
"""

import math
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

import config
from ar_view import draw_objects
from camera_model import CameraModel
from car_model import CarState
from object_detection import LightColor, ObjectDetector, ObjectKind
from simulator import SimulatedCamera
from std_tools import BOARDS
from track import load_track
from virtual_world import (Fault, Lane, LanePlace, Phase, Sides, VirtualWorld,
                           is_light_visible, new_crosswalk, new_light)

COLORS_OF_BOARDS = ("white", "5")  # a white and a pink one
RACES = Path(__file__).resolve().parent.parent / "races"
LAP_STEP = 1.1  # cm, what the car drives from one frame to the next
POINT_ERROR = 1.5  # cm, of a pole or of the feet of a person
CROSSWALK_ERROR = 1.5  # cm, of the middle of the stripes that are seen
RESIZED_ERROR = 2.5  # cm, a picture of half the size has less detail
GAPS = (20, 30, 45)  # cm from the front of the car to an object
HEADING_ERROR = 15.0  # degrees, median of many turned lights
# (phase, fault) that make a light show each color
SHOWING = {
    LightColor.GREEN: (Phase.GREEN, Fault.NONE), LightColor.YELLOW: (Phase.YELLOW, Fault.NONE),
    LightColor.RED: (Phase.RED, Fault.NONE),
    LightColor.RED_YELLOW: (Phase.RED_YELLOW, Fault.NONE),
    LightColor.OFF: (Phase.RED, Fault.OFF),
}


def turning(lane, start):
    """How much the lane turns in the 55 cm that follow, in radians."""
    heading = lane.at(start).heading
    return max(abs(lane.at(start + step).heading - heading) for step in range(5, 56, 5))


def sees_both_lights(world, front):
    """True if a car there completely sees a pair of lights at every tested distance."""
    car = world.lane.car_with_front_at(front)
    for gap in GAPS:
        light = world.preview(new_light(True), front + gap)[0]
        if not all(is_light_visible(car, foot, light.place.heading, CameraModel())
                   for foot in light.feet()):
            return False
    return True


def straight_places(world, count=3):
    """Places with the least turning ahead and a free view, not all at one spot."""
    lane, chosen = world.lane, []
    for start in sorted(range(0, int(lane.length), 5), key=lambda at: turning(lane, at)):
        if (all(abs(lane.ahead(start, other)) >= 10 for other in chosen)
                and sees_both_lights(world, start)):
            chosen.append(start)
        if len(chosen) == count:
            break
    return chosen


def empty_world(track):
    """A world whose lane and placing rules are used without adding anything to it."""
    return VirtualWorld(track, Lane(track).car_with_front_at(0.0))


@pytest.fixture(scope="module")
def detector():
    return ObjectDetector()


@pytest.fixture(scope="module", params=COLORS_OF_BOARDS)
def scene(request):
    """A board with its camera, and the pictures of a car on its straightest parts."""
    track = load_track(request.param)
    world, camera = empty_world(track), SimulatedCamera(track)
    lane, views = world.lane, []
    for place in straight_places(world):
        car = lane.car_with_front_at(place)
        views.append(SimpleNamespace(front=place, car=car, picture=camera.render(car)))
    assert views, "no place with a free view was found"
    return SimpleNamespace(world=world, lane=lane, camera=camera, views=views)


def placed(scene, view, wanted, gap):
    """An object that stands `gap` cm ahead of the front of the car."""
    thing, check = scene.world.preview(wanted, view.front + gap)
    assert check.is_allowed
    return thing


def seen_of(detector, view, objects, kind=None):
    found = detector.detect(draw_objects(view.picture, view.car, tuple(objects)))
    return [thing for thing in found if kind is None or thing.kind is kind]


def nearest_gaps(truth, found):
    """For each true point, how far the nearest found object is."""
    return [min((float(np.linalg.norm(point - thing.position)) for thing in found),
                default=math.inf) for point in truth]


# --- True places --------------------------------------------------------------

@pytest.mark.integration
@pytest.mark.parametrize("gap", GAPS)
def test_light_is_found_at_its_true_place(scene, detector, gap):
    """TC-SEE-001: A drawn light is found at its true place, 20 to 45 cm ahead"""
    for view in scene.views:
        light = placed(scene, view, new_light(True), gap)
        found = seen_of(detector, view, [light], ObjectKind.LIGHT)
        assert len(found) == 2, f"car at {view.front}"
        assert max(nearest_gaps(view.car.to_car(light.feet()), found)) <= POINT_ERROR


@pytest.mark.integration
@pytest.mark.parametrize("gap", [20, 25, 30, 35])
def test_crosswalk_is_found_at_its_true_place(scene, detector, gap):
    """TC-SEE-002: A drawn crosswalk is found at its true middle"""
    # Stripes are searched up to STRIPE_VIEW_FAR, so this range ends before that of lights.
    for view in scene.views:
        crosswalk = placed(scene, view, new_crosswalk(), gap)
        found = seen_of(detector, view, [crosswalk], ObjectKind.CROSSWALK)
        assert len(found) == 1, f"car at {view.front}"
        truth = view.car.to_car([crosswalk.place.middle])
        assert nearest_gaps(truth, found)[0] <= CROSSWALK_ERROR
        assert len(found[0].area) > 0


@pytest.mark.parametrize("front, gap", [(30, 25), (35, 20)])
def test_one_crosswalk_is_one_object(detector, front, gap):
    """Places at which the two halves of one crosswalk must not count as two."""
    track = load_track("white")
    world = empty_world(track)
    car = world.lane.car_with_front_at(front)
    picture = SimulatedCamera(track).render(car)
    crosswalk = world.preview(new_crosswalk(), front + gap)[0]
    found = [thing for thing in detector.detect(draw_objects(picture, car, (crosswalk,)))
             if thing.kind is ObjectKind.CROSSWALK]
    assert len(found) == 1, [np.round(thing.position, 1).tolist() for thing in found]


@pytest.mark.integration
@pytest.mark.parametrize("gap", GAPS)
def test_people_are_found_where_their_feet_are(scene, detector, gap):
    """TC-SEE-003: People on both sides are found where their feet touch the ground"""
    for view in scene.views:
        crosswalk = placed(scene, view, new_crosswalk(1, 1), gap)
        found = seen_of(detector, view, [crosswalk], ObjectKind.PERSON)
        assert len(found) == 2, f"car at {view.front}"
        truth = view.car.to_car([crosswalk.foot_of(person) for person in crosswalk.people])
        assert max(nearest_gaps(truth, found)) <= POINT_ERROR


@pytest.mark.parametrize("sides", [Sides.LEFT, Sides.RIGHT])
def test_single_light_is_one_light(scene, detector, sides):
    view = scene.views[0]
    light = placed(scene, view, new_light(True, sides), 30)
    found = seen_of(detector, view, [light])
    assert [thing.kind for thing in found] == [ObjectKind.LIGHT]
    assert max(nearest_gaps(view.car.to_car(light.feet()), found)) <= POINT_ERROR


@pytest.mark.parametrize("size", [(320, 180), (1280, 720)])
def test_picture_of_another_size(scene, detector, size):
    view = scene.views[0]
    light = placed(scene, view, new_light(True), 30)
    picture = cv2.resize(draw_objects(view.picture, view.car, (light,)), size,
                         interpolation=cv2.INTER_AREA)
    found = [thing for thing in detector.detect(picture) if thing.kind is ObjectKind.LIGHT]
    assert len(found) == 2
    assert max(nearest_gaps(view.car.to_car(light.feet()), found)) <= RESIZED_ERROR


# --- Colors and directions ----------------------------------------------------

@pytest.mark.integration
@pytest.mark.parametrize("color", list(LightColor))
def test_every_color_is_read(scene, detector, color):
    """TC-SEE-004: Every color of a light is read correctly, on both lights of a pair"""
    phase, fault = SHOWING[color]
    for view in scene.views:
        for gap in GAPS:
            light = replace(placed(scene, view, new_light(True), gap), phase=phase, fault=fault)
            assert light.color is color
            found = seen_of(detector, view, [light], ObjectKind.LIGHT)
            assert [thing.color for thing in found] == [color, color], (view.front, gap)


@pytest.mark.integration
def test_back_of_a_light_gives_nothing(scene, detector):
    """TC-SEE-005: A light seen from the opposite lane is not a light"""
    for view in scene.views:
        for gap in GAPS:
            middle = scene.lane.at(view.front + gap)
            light = placed(scene, view, new_light(False), gap)
            # The same place, driven toward from the other end.
            start = scene.lane.at(view.front + gap + gap)
            way = middle.middle - start.middle
            car = CarState(*start.middle.tolist(), math.atan2(way[1], way[0]))
            picture = scene.camera.render(car)
            drawn = draw_objects(picture, car, (light,))
            assert (drawn != picture).any(), "the light has to be in the picture"
            assert [thing for thing in detector.detect(drawn)
                    if thing.kind is ObjectKind.LIGHT] == []


@pytest.mark.integration
def test_turned_light_gives_its_heading(scene, detector):
    """TC-SEE-006: The direction of a turned light is measured with about the right value"""
    lane, camera_model, errors = scene.lane, CameraModel(), []
    for front in range(0, int(lane.length), 5):
        car = lane.car_with_front_at(front)
        picture = None
        for gap in (20, 30):
            light, check = scene.world.preview(new_light(True, Sides.LEFT), front + gap)
            if not check.is_allowed:
                continue
            foot = light.feet()[0]
            turn = math.remainder(light.place.heading - car.heading, math.tau)
            if not (math.radians(20) <= abs(turn) <= math.radians(60)
                    and is_light_visible(car, foot, light.place.heading, camera_model)):
                continue
            picture = scene.camera.render(car) if picture is None else picture
            found = [thing for thing in detector.detect(draw_objects(picture, car, (light,)))
                     if thing.kind is ObjectKind.LIGHT and thing.heading is not None
                     and nearest_gaps(car.to_car([foot]), [thing])[0] <= 2 * POINT_ERROR]
            errors += [abs(math.degrees(math.remainder(thing.heading - turn, math.tau)))
                       for thing in found]
    assert len(errors) >= 10, "too few turned lights were found to judge"
    assert np.median(errors) <= HEADING_ERROR, np.round(sorted(errors))


def standing_at(point):
    """One person at a board point, in the form that draw_objects takes."""
    nowhere = LanePlace(np.asarray(point, dtype=float), 0.0, 0.0, 0.0)
    return SimpleNamespace(kind=ObjectKind.PERSON, place=nowhere, line_place=nowhere,
                           people=(None,),
                           foot_of=lambda person: np.asarray(point, dtype=float))


@pytest.mark.integration
@pytest.mark.parametrize("color", [LightColor.RED, LightColor.YELLOW, LightColor.GREEN,
                                   LightColor.RED_YELLOW])
def test_covered_lamp_never_gives_a_wrong_color(scene, detector, color):
    """TC-SEE-007: A light behind a person has the right color or none, never a wrong one"""
    phase, fault = SHOWING[color]
    view = scene.views[0]
    light = replace(placed(scene, view, new_light(True, Sides.LEFT), 35), phase=phase,
                    fault=fault)
    lens = view.car.to_board([(config.CAMERA_FORWARD, 0.0)])[0]
    line_of_sight = light.feet()[0] - lens
    across = np.array([-line_of_sight[1], line_of_sight[0]]) / np.linalg.norm(line_of_sight)
    wrong, covered = [], 0
    for share in np.linspace(0.3, 0.75, 10):
        for aside in (-0.6, -0.3, 0.0, 0.3, 0.6):
            person = standing_at(lens + share * line_of_sight + aside * across)
            lights = seen_of(detector, view, [light, person], ObjectKind.LIGHT)
            wrong += [(round(float(share), 2), aside, thing.color.value) for thing in lights
                      if thing.color not in (None, color)]
            covered += not lights or any(thing.color is None for thing in lights)
    assert covered > 0, "no person covered a lamp, so nothing was tested"
    assert wrong == []


# --- Things that are no objects -----------------------------------------------

def painted(picture, color, left, top, width, height):
    result = picture.copy()
    cv2.rectangle(result, (left, top), (left + width - 1, top + height - 1), color, -1)
    return result


@pytest.mark.unit
@pytest.mark.parametrize("color, box", [
    (config.LIGHT_HEAD_COLOR, (300, 250, 80, 6)),  # low and wide, no light is so flat
    (config.LIGHT_HEAD_COLOR, (318, 270, 4, 4)),
    (config.LIGHT_HEAD_COLOR, (260, 150, 120, 130)),  # much wider than a light
    (config.PERSON_COLOR, (300, 260, 60, 5)),
    (config.PERSON_COLOR, (318, 270, 3, 3)),
    (config.STRIPE_COLOR, (320, 280, 6, 4)),
])
def test_spot_of_the_wrong_size_is_no_object(scene, detector, color, box):
    """TC-SEE-008: A colored spot of the wrong size is not an object"""
    assert detector.detect(painted(scene.views[0].picture, color, *box)) == ()


@pytest.mark.parametrize("color", [0, 128, 255])
def test_blank_picture_shows_nothing(detector, color):
    picture = np.full((config.FRAME_HEIGHT, config.FRAME_WIDTH, 3), color, np.uint8)
    assert detector.detect(picture) == ()


@pytest.mark.parametrize("color", [config.LIGHT_HEAD_COLOR, config.PERSON_COLOR,
                                   config.STRIPE_COLOR])
def test_color_above_the_horizon_is_no_object(detector, color):
    picture = np.zeros((config.FRAME_HEIGHT, config.FRAME_WIDTH, 3), np.uint8)
    assert detector.detect(painted(picture, color, 300, 40, 20, 60)) == ()


# --- Drawing ------------------------------------------------------------------

@pytest.mark.unit
def test_drawing_leaves_the_original_picture(scene):
    """TC-SEE-009: Drawing works on a copy of the picture"""
    view = scene.views[0]
    original = view.picture.copy()
    objects = (placed(scene, view, new_light(True), 30),
               placed(scene, view, new_crosswalk(2, 2), 30))
    drawn = draw_objects(view.picture, view.car, objects)
    assert drawn is not view.picture
    assert np.array_equal(view.picture, original)
    assert (drawn != original).any()


@pytest.mark.unit
@pytest.mark.parametrize("wanted", [new_light(True), new_crosswalk(2, 2)],
                         ids=["light", "crosswalk"])
def test_nothing_is_drawn_behind_the_car(scene, wanted):
    """TC-SEE-010: Objects behind the car are not drawn"""
    for view in scene.views:
        thing = placed(scene, view, wanted, -30)
        assert (view.car.to_car([thing.place.middle])[0, 0] < 0), "it has to be behind"
        assert np.array_equal(draw_objects(view.picture, view.car, (thing,)), view.picture)


# --- No false alarms ----------------------------------------------------------

def longest_runs(detector, pictures):
    """For each kind, in how many pictures in a row it was found at most."""
    now = dict.fromkeys(ObjectKind, 0)
    longest, count = dict(now), 0
    for picture in pictures:
        count += 1
        kinds = {thing.kind for thing in detector.detect(picture)}
        for kind in ObjectKind:
            now[kind] = now[kind] + 1 if kind in kinds else 0
            longest[kind] = max(longest[kind], now[kind])
    return longest, count


def frames_of(path):
    video = cv2.VideoCapture(str(path))
    try:
        while True:
            is_read, picture = video.read()
            if not is_read:
                return
            yield picture
    finally:
        video.release()


@pytest.mark.integration
@pytest.mark.parametrize("race", ["race1_printed_board", "race2_long_white_board",
                                  "race3_pink_board_5"])
def test_no_lasting_object_in_a_real_race(detector, race):
    """TC-SEE-011: Nothing lasting is found in the videos of the three races"""
    longest, count = longest_runs(detector, frames_of(RACES / race / "original.mp4"))
    assert count > 100, "the video was not read"
    assert max(longest.values()) < config.OBJECT_FRAMES_MIN, longest


@pytest.mark.integration
@pytest.mark.parametrize("board", BOARDS)
def test_no_lasting_object_in_a_simulated_lap(detector, board):
    """TC-SEE-012: Nothing lasting is found in a simulated lap without objects"""
    track = load_track(board)
    lane, camera = Lane(track), SimulatedCamera(track)
    pictures = (camera.render(lane.car_with_front_at(front))
                for front in np.arange(0.0, lane.length, LAP_STEP))
    longest, count = longest_runs(detector, pictures)
    assert count >= lane.length / LAP_STEP
    assert max(longest.values()) < config.OBJECT_FRAMES_MIN, longest
