"""When the car has to stop, decided from objects at known places. No pictures."""

import ast
import math
from pathlib import Path

import numpy as np
import pytest

import config
from car_model import CarState
from object_detection import LightColor, ObjectKind, SeenObject
from traffic_rules import CAR_FRONT, LanePath, TrafficRules

SRC = Path(__file__).resolve().parent.parent / "src"
FRAME = 1 / config.FRAME_RATE
RED, YELLOW, GREEN = LightColor.RED, LightColor.YELLOW, LightColor.GREEN
RED_YELLOW, OFF = LightColor.RED_YELLOW, LightColor.OFF
SPEED = 33.0
BRAKING = SPEED * config.SLOW_DOWN_TIME


class Road:
    """A straight lane along x. The car sees what a test tells, and does not move by itself."""

    def __init__(self, speed=SPEED):
        self.rules = TrafficRules()
        self.front, self.speed, self.now = 0.0, speed, 0.0
        self.decisions = []

    def light(self, line, color, sides=(-1, 1), beside=8.0):
        """A light whose stop line is this far along the road."""
        return [(ObjectKind.LIGHT, line + config.LIGHT_STOP_DISTANCE, beside * side, color)
                for side in sides]

    def crosswalk(self, line, people=(), middle_aside=0.0):
        """people are the places beside the middle of the lane."""
        middle = line + config.CROSSWALK_STOP_DISTANCE + config.CROSSWALK_DEPTH / 2
        return [(ObjectKind.CROSSWALK, middle, middle_aside, None)] + [
            (ObjectKind.PERSON, middle, aside, None) for aside in people]

    def look(self, things, frames=1):
        """Show the objects in some frames. Returns the decision of the last one."""
        for _frame in range(frames):
            car = CarState(self.front - CAR_FRONT, 0.0, 0.0, self.speed)
            self.rules.note(tuple(self._seen(car, *thing) for thing in things), car, self.now)
            line = car.to_car(np.column_stack([np.arange(self.front - 2, self.front + 40),
                                               np.zeros(42)]))
            stops = self.rules.must_stop(line, car, car, self.now)
            self.decisions += [decision.name for decision in self.rules.decisions]
            self.now += FRAME
        return stops

    @staticmethod
    def _seen(car, kind, distance, aside, color):
        position = car.to_car([(distance, aside)])[0]
        area = np.empty((0, 2))
        if kind is ObjectKind.CROSSWALK:
            ahead, right = np.meshgrid(np.arange(-3, 3.1, 0.5), np.arange(-4, 4.1, 0.5))
            area = position + np.column_stack([ahead.ravel(), right.ravel()])
        return SeenObject(kind, position, color, area=area,
                          heading=0.0 if kind is ObjectKind.LIGHT else None)


# --- What the table of the rules says -------------------------------------------

CLOSE = BRAKING + 1.0  # the car still can stop, and has to brake now


@pytest.mark.unit
@pytest.mark.parametrize("color, stops", [
    (RED, True), (YELLOW, True), (OFF, True), (RED_YELLOW, True), (GREEN, False)])
def test_color_decides_at_the_line(color, stops):
    """TC-AR-009: The car stops for red, yellow, red and yellow, and a light that is off"""
    road = Road()
    assert road.look(road.light(CLOSE, color), 3) is stops
    assert road.decisions == []


@pytest.mark.parametrize("color", [RED, YELLOW, OFF, RED_YELLOW])
def test_late_light_is_passed_and_logged_once(color):
    road = Road()
    things = road.light(BRAKING - 1.0, color)
    assert not road.look(things, 6)
    road.front += 3.0
    assert not road.look(things, 3)
    assert road.decisions == ["too late"]


def test_light_with_its_line_behind_the_car_is_passed_without_a_log():
    road = Road()
    assert not road.look(road.light(-0.5, RED), 6)
    assert road.decisions == []


def test_car_does_not_brake_far_before_the_line():
    road = Road()
    assert not road.look(road.light(12.0, RED), 5)


@pytest.mark.unit
@pytest.mark.parametrize("asides, stops", [
    ((), False), ((0.0,), True), ((-7.5,), True), ((7.5, -7.5), True)],
    ids=["empty", "on it", "beside it", "on both sides"])
@pytest.mark.parametrize("line", [CLOSE, BRAKING - 1.5, -3.0], ids=["in time", "late", "over"])
def test_people_always_stop_the_car(asides, stops, line):
    """TC-AR-010: Someone on or beside a crosswalk stops the car, also too late. An empty one not"""
    road = Road()
    assert road.look(road.crosswalk(line, asides), 3) is stops


def test_green_light_does_not_help_against_people():
    road = Road()
    group = road.light(CLOSE, GREEN) + road.crosswalk(CLOSE)
    assert not road.look(group, 5)
    assert road.look(group + road.crosswalk(CLOSE, (7.0,))[1:], 3)


def test_people_beside_another_lane_do_not_matter():
    road = Road()
    person = (ObjectKind.PERSON, 12.0, 9.0, None)
    assert not road.look([person], 6)
    other_lane = (ObjectKind.CROSSWALK, 12.0, 20.0, None)
    assert not road.look([person, other_lane], 6)


def test_busy_crosswalk_of_the_next_lane_does_not_stop_the_car():
    """Also not if our lane has an empty one at the same place."""
    road = Road()
    things = road.crosswalk(CLOSE) + road.crosswalk(CLOSE, (13.0, 27.0), middle_aside=20.0)
    assert not road.look(things, 6)
    assert [kind for kind, _place in road.rules.newly_seen] == [ObjectKind.CROSSWALK]


def test_only_objects_on_the_known_line_are_reported():
    """People walk when they are reported, so another part of the track must not count."""
    road = Road()
    road.look(road.crosswalk(55.0, (7.0,)), 5)
    assert road.rules.newly_seen == []
    road.look(road.crosswalk(20.0, (7.0,)), 5)
    assert len(road.rules.newly_seen) == 2


def test_people_in_front_of_the_car_are_reported_without_a_line():
    road = Road()
    things = road.crosswalk(CLOSE, (7.0,))
    car = CarState(-CAR_FRONT, 0.0, 0.0, SPEED)
    for frame in range(3):
        road.rules.note(tuple(road._seen(car, *thing) for thing in things), car, frame * FRAME)
        stops = road.rules.must_stop(None, car, car, frame * FRAME)
    assert stops and len(road.rules.newly_seen) == 2


# --- Pairs ----------------------------------------------------------------------

@pytest.mark.parametrize("one, other, stops", [
    (RED, GREEN, True), (OFF, GREEN, True), (YELLOW, GREEN, True), (GREEN, GREEN, False)])
@pytest.mark.parametrize("side", [-1, 1])
def test_stricter_light_of_a_pair_counts(one, other, stops, side):
    road = Road()
    things = road.light(CLOSE, one, (side,)) + road.light(CLOSE, other, (-side,))
    assert road.look(things, 3) is stops


@pytest.mark.parametrize("side", [-1, 1])
def test_one_visible_light_of_a_pair_is_enough(side):
    road = Road()
    assert road.look(road.light(CLOSE, RED, (side,)), 3)
    road.speed = 0.0
    assert not road.look(road.light(CLOSE, GREEN, (side,)), 3)


# --- Several frames -------------------------------------------------------------

@pytest.mark.unit
def test_object_counts_after_three_frames_and_is_gone_after_five():
    """TC-AR-011: An object counts after 3 frames in a row and is gone after 5 without it"""
    road = Road(speed=0.0)
    red = road.light(1.0, RED)
    assert [road.look(red) for _frame in range(4)] == [False, False, True, True]
    assert [road.look([]) for _frame in range(6)] == [True] * 4 + [False] * 2


def test_two_frames_with_a_gap_are_not_three_in_a_row():
    road = Road()
    red = road.light(CLOSE, RED)
    for _round in range(4):
        assert not road.look(red, 2)
        assert not road.look([], 1)


def test_one_wrong_color_changes_nothing():
    road = Road(speed=0.0)
    road.look(road.light(1.0, RED), 3)
    assert road.look(road.light(1.0, GREEN), 2)
    assert road.look(road.light(1.0, RED), 1)
    assert road.look(road.light(1.0, None), 5)  # the lamps are covered
    assert not road.look(road.light(1.0, GREEN), 3)


def test_light_that_left_the_picture_keeps_its_state():
    road = Road(speed=0.0)
    # So close beside the car that the camera cannot see it any more.
    road.look(road.light(-13.0, RED), 3)
    road.look([], 30)
    assert len(road.rules._tracks) == 2


def test_pair_is_gone_if_its_visible_light_is_gone():
    """The other pole can stand outside the picture, where the car cannot see it disappear."""
    road = Road()
    pair = road.light(CLOSE, RED)
    assert road.look(pair, 3)
    road.speed = 0.0
    left = road.rules._tracks[0]
    left.place = np.array([road.front, -30.0])  # far beside the car
    assert road.look(pair[1:], 10)
    assert not road.look([], 6)
    assert road.rules._tracks == [] and not road.rules.suspects_fault


def test_person_behind_a_closer_one_is_not_forgotten():
    road = Road(speed=0.0)
    crosswalk = road.crosswalk(2.0)
    front, behind = (ObjectKind.PERSON, 8.0, 6.0, None), (ObjectKind.PERSON, 12.0, 8.3, None)
    road.look(crosswalk + [front, behind], 3)
    road.look(crosswalk + [front], 20)
    assert sum(track.kind is ObjectKind.PERSON for track in road.rules._tracks) == 2


def test_waiting_car_goes_on_waiting_a_little_behind_the_line():
    """A small error of the distance must not make a waiting car drive through a red light."""
    road = Road()
    red = road.light(CLOSE, RED)
    assert road.look(red, 3)
    road.front, road.speed = CLOSE + 0.6, 0.0
    assert road.look(red, 10)
    assert not road.look(road.light(CLOSE, GREEN), 3)


def test_pair_on_a_wide_lane_keeps_its_plan():
    """One light may change a frame earlier. The car must not forget that it waits."""
    road = Road()
    assert road.look(road.light(CLOSE, RED, beside=13.0), 3)
    road.front, road.speed = CLOSE + 0.5, 0.0
    for left, right in ((RED, RED_YELLOW), (RED_YELLOW, RED), (RED, RED_YELLOW)):
        things = (road.light(CLOSE, left, (-1,), 13.0) + road.light(CLOSE, right, (1,), 13.0))
        assert road.look(things, 5)


def test_car_that_stopped_too_early_goes_closer():
    road = Road()
    red = road.light(CLOSE, RED)
    assert road.look(red, 3)
    road.front, road.speed = CLOSE - config.TRAFFIC_GO_CLOSER - 1.0, 0.0
    assert not road.look(red, 1)
    road.front = CLOSE - 2.0
    assert road.look(red, 1)


def test_next_light_counts_after_the_first_one():
    road = Road()
    things = road.light(-10.0, GREEN) + road.light(31.0, RED)
    assert not road.look(things, 3)
    road.front = 31.0 - CLOSE
    assert road.look(road.light(31.0, RED), 3)


@pytest.mark.unit
def test_unchanged_light_is_reported_once():
    """TC-AR-012: After 10 s at a light that does not change the car reports it and stays"""
    road = Road()
    red = road.light(CLOSE, RED)
    road.look(red, 3)
    road.speed = 0.0
    assert road.look(red, round(9.8 / FRAME))
    assert not road.rules.suspects_fault and road.decisions == []
    assert road.look(red, round(10 / FRAME))
    assert road.rules.suspects_fault and road.decisions == ["suspected fault"]
    # A new color shows that the light works.
    assert road.look(road.light(CLOSE, RED_YELLOW), 4)
    assert not road.rules.suspects_fault
    assert not road.look(road.light(CLOSE, GREEN), 3)


def seconds_until_it_drives(road, things=()):
    """How long the car stays after nobody is visible any more, up to 20 seconds."""
    for number in range(600):
        if not road.look(list(things)):
            return number * FRAME
    return 20.0


def test_hidden_people_are_waited_for_as_long_as_they_need():
    """Beside a car that stopped too late, they are outside the picture."""
    road = Road()
    assert road.look(road.crosswalk(-6.0, (-7.5, 7.5)), 3)
    road.speed = 0.0
    # At least the time to leave the road, and then for the next one to walk into the picture.
    assert 1.5 < seconds_until_it_drives(road) < 5.0


def test_person_who_leaves_at_the_side_of_the_picture_is_still_there():
    """Only a part of him is visible, so the measured place is wrong, and then he is gone."""
    road = Road(speed=0.0)
    crosswalk = road.crosswalk(1.0)
    assert road.look(crosswalk + [(ObjectKind.PERSON, 9.0, 3.0, None)], 3)
    car = CarState(road.front - CAR_FRONT, 0.0, 0.0, 0.0)
    seen = [road._seen(car, *thing) for thing in crosswalk]
    cut = SeenObject(ObjectKind.PERSON, np.array([16.0, 6.0]), is_cut=True)
    line = np.column_stack([np.arange(0.0, 40.0), np.zeros(40)])
    for _frame in range(5):
        road.rules.note((*seen, cut), car, road.now)
        assert road.rules.must_stop(line, car, car, road.now)
        road.now += FRAME
    person = next(track for track in road.rules._tracks if track.kind is ObjectKind.PERSON)
    assert car.to_car([person.place])[0] == pytest.approx([9.0 + CAR_FRONT, 3.0])
    # He needs more than a second for the rest of the road, and must not be forgotten before.
    assert seconds_until_it_drives(road, crosswalk) > 1.5


def test_car_does_not_get_closer_while_somebody_is_there():
    road = Road()
    assert road.look(road.crosswalk(CLOSE, (3.0,)), 3)
    road.front, road.speed = CLOSE - 12.0, 0.0  # it seems to stand far before the line now
    assert road.look(road.crosswalk(CLOSE, (3.0,)), 10)


def test_person_belongs_to_the_stripes_that_are_close_to_him():
    """In a turn the car may not see the line, and then "beside the line" says nothing."""
    rules, car = TrafficRules(), CarState(0.0, 0.0, 0.0, 0.0)
    ahead, right = np.meshgrid(np.arange(9.0, 13.1, 0.5), np.arange(5.0, 12.1, 0.5))
    area = np.column_stack([ahead.ravel(), right.ravel()])
    seen = (SeenObject(ObjectKind.CROSSWALK, area.mean(axis=0), area=area),
            SeenObject(ObjectKind.PERSON, np.array([16.0, 8.0])))
    known = np.column_stack([np.arange(0.0, 20.0), np.linspace(0.0, 9.0, 20)])
    for frame in range(3):
        rules.note(seen, car, frame * FRAME)
        stops = rules.must_stop(known, car, car, frame * FRAME)
    assert stops
    for frame in range(3, 10):  # the line gets out of sight
        rules.note(seen, car, frame * FRAME)
        assert rules.must_stop(None, car, car, frame * FRAME)


# --- Places ---------------------------------------------------------------------

@pytest.mark.parametrize("radius", [12.0, 16.0, 40.0])
@pytest.mark.parametrize("side", [-1, 1], ids=["left", "right"])
@pytest.mark.parametrize("sides", [(-1, 1), (-1,), (1,)], ids=["pair", "left pole", "right pole"])
def test_distance_to_a_light_in_a_turn(radius, side, sides):
    """The car stands in a turn, 18 cm before a light along the lane."""
    way = CAR_FRONT + 18.0
    heading = side * way / radius
    middle = np.array([radius * math.sin(way / radius),
                       side * radius * (1 - math.cos(way / radius))])
    rules, car = TrafficRules(), CarState(0.0, 0.0, 0.0, 0.0)
    seen = tuple(SeenObject(ObjectKind.LIGHT, middle + 8.0 * pole * np.array(
        [-math.sin(heading), math.cos(heading)]), RED, heading=heading) for pole in sides)
    for frame in range(3):
        rules.note(seen, car, frame * FRAME)
    lights = rules._lights_ahead(LanePath.along(None), car)
    assert len(lights) == 1 and len(lights[0].tracks) == len(sides)
    assert lights[0].distance == pytest.approx(way, abs=2.0)


def test_path_measures_along_a_bent_line():
    angles = np.arange(0, math.pi / 2, 1 / 20)
    line = 20 * np.column_stack([np.sin(angles), 1 - np.cos(angles)])
    path = LanePath.along(line)
    along, aside = path.position_of(np.array([line[15], (-3.0, 2.0)]))
    assert along == pytest.approx([15.0, -3.0], abs=0.4)
    assert aside == pytest.approx([0.0, 2.0], abs=0.4)


def test_path_without_a_line_is_straight():
    along, aside = LanePath.along(None).position_of(np.array([(30.0, 4.0)]))
    assert (along[0], aside[0]) == (30.0, 4.0)


# --- No cheating ----------------------------------------------------------------

def imported_modules(name):
    tree = ast.parse((SRC / f"{name}.py").read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            found.add(node.module)
    return {module for module in found if (SRC / f"{module}.py").exists()}


@pytest.mark.unit
def test_seeing_and_deciding_never_import_the_virtual_world():
    """TC-AR-013: No module that sees or decides imports the virtual world, also not indirectly"""
    reached, waiting = set(), ["detection", "object_detection", "traffic_rules", "controller",
                               "planner", "local_map", "camera_motion"]
    while waiting:
        module = waiting.pop()
        if module not in reached:
            reached.add(module)
            waiting += imported_modules(module)
    assert {"config", "car_model"} <= reached
    assert not reached & {"virtual_world", "ar_view", "ar_drive", "ar_window", "simulator",
                          "localizer"}
