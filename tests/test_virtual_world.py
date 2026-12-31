"""The virtual objects themselves: placing, colors, people and disappearing. No pictures."""

import math

import numpy as np
import pytest

import config
from ar_view import stripes_of
from car_model import CarState
from object_detection import LightColor, ObjectKind
from track import load_track
from virtual_world import (CAR_FRONT, CAR_REAR, Fault, Lane, Leaving, Phase, Sides, Verdict,
                           VirtualWorld, changing_distance, new_crosswalk, new_light)

BOARDS = ["1", "2", "4", "5", "printed", "white"]
STEP = 1 / 30
SPEED = 33.0


class Drive:
    """Moves a car along the lane without any picture."""

    def __init__(self, front=20.0, board="white", seed=1):
        self.lane = Lane(load_track(board))
        self.front, self.now = front, 0.0
        self.world = VirtualWorld(load_track(board), self.car(0.0), random_seed=seed)
        self.stand(0.5)

    def car(self, speed):
        place = self.lane.car_with_front_at(self.front)
        return CarState(place.position_x, place.position_y, place.heading, speed)

    def stand(self, seconds):
        return self.go(0.0, seconds)

    def go(self, distance, seconds=None):
        """Drive a distance at normal speed, or in the given time."""
        seconds = abs(distance) / SPEED if seconds is None else seconds
        count = max(1, round(seconds / STEP))
        for _step in range(count):
            self.front += distance / count
            self.now += STEP
            self.world.advance_to(self.now, self.car(abs(distance) / seconds if distance else 0.0))
        return self

    def light(self):
        return next(thing for thing in self.world.objects if thing.kind is ObjectKind.LIGHT)

    def crosswalk(self):
        return next(thing for thing in self.world.objects
                    if thing.kind is ObjectKind.CROSSWALK)

    def see(self, thing=None):
        """What the car reports when it sees an object, or somebody on a crosswalk."""
        thing = thing or self.world.objects[0]
        if thing.kind is ObjectKind.LIGHT:
            self.world.note_seen(ObjectKind.LIGHT, thing.feet()[0])
            return
        self.world.note_seen(ObjectKind.CROSSWALK, thing.place.middle)
        for person in thing.people:
            self.world.note_seen(ObjectKind.PERSON, thing.foot_of(person))

    def colors(self, seconds):
        """(color, how long it was shown) of the light, in order."""
        shown = []
        for _step in range(round(seconds / STEP)):
            color = self.light().color
            if not shown or shown[-1][0] is not color:
                shown.append([color, 0.0])
            shown[-1][1] += STEP
            self.stand(STEP)
        return shown

    def names(self):
        return [event.name for event in self.world.events]


@pytest.fixture
def drive():
    return Drive()


# --- The lane -------------------------------------------------------------------

@pytest.mark.parametrize("board", BOARDS)
def test_lane_places_agree_with_the_board(board):
    track = load_track(board)
    lane = Lane(track)
    for distance in np.arange(0.0, lane.length, 7.0):
        place = lane.at(distance)
        assert lane.ahead(distance, lane.distance_of(place.middle)) == pytest.approx(0, abs=0.3)
        for side in (-1, 1):
            assert track.contains([place.point(0.0, place.edge(side, -0.3))])
            assert not track.contains([place.point(0.0, place.edge(side, 0.3))])


def test_distance_ahead_works_across_the_start_of_the_lap(drive):
    lap = drive.lane.length
    assert drive.lane.ahead(lap - 5, 10) == pytest.approx(15)
    assert drive.lane.ahead(10, lap - 5) == pytest.approx(-15)


def test_car_places_have_their_front_where_they_should(drive):
    car = drive.lane.car_with_front_at(60.0)
    front, rear = car.to_board([(CAR_FRONT, 0), (CAR_REAR, 0)])
    assert drive.lane.distance_of(front) == pytest.approx(60, abs=0.3)
    assert drive.lane.distance_of(rear) == pytest.approx(60 - config.CAR_LENGTH, abs=0.5)


# --- Placing --------------------------------------------------------------------

@pytest.mark.unit
@pytest.mark.parametrize("sides", list(Sides))
@pytest.mark.parametrize("first, second, is_allowed", [
    (60.0, 99.9, False), (60.0, 100.0, True), (60.0, 20.1, False), (60.0, 20.0, True),
    (30.0, 30.0 - 39.9, False), (30.0, 30.0 - 40.0, True)],
    ids=["behind", "just behind", "before", "just before", "lap start", "just over the start"])
def test_two_lights_need_a_distance(first, second, is_allowed, sides):
    """TC-AR-001: Two lights are at least 40 cm apart, on both sides and across the lap start"""
    world = Drive(front=200.0).world
    assert world.place(new_light(True, Sides.LEFT), first).is_allowed
    before = world.objects
    assert world.place(new_light(False, sides), second).is_allowed is is_allowed
    assert len(world.objects) == (2 if is_allowed else 1)
    if not is_allowed:
        assert world.objects == before
        assert world.events[-1].name == "refused"


@pytest.mark.unit
def test_dragging_follows_the_same_rule():
    """TC-AR-002: Dragging a light into a forbidden part changes nothing, elsewhere it restarts"""
    drive = Drive(front=200.0)
    world = drive.world
    for distance in (60.0, 120.0):
        world.place(new_light(True), distance)
    drive.see(world.objects[1])
    before = world.objects
    assert before[1].phase is Phase.GREEN_SEEN
    assert not world.move(before[1].number, 99.9).is_allowed
    assert world.objects == before
    # Its own old place is free, so a short way is allowed too.
    assert world.move(before[1].number, 110.0).is_allowed
    moved = world.find(before[1].number)
    assert moved.distance == pytest.approx(110) and moved.phase is Phase.GREEN_UNSEEN
    assert world.objects[0] == before[0]


def test_forbidden_part_is_free_after_deleting(drive):
    drive.world.place(new_light(True), 100.0)
    assert not drive.world.place(new_light(True), 110.0).is_allowed
    drive.world.delete(drive.light().number)
    assert drive.world.place(new_light(True), 110.0).is_allowed


def test_poles_stand_beside_the_border(drive):
    drive.world.place(new_light(True), 60.0)
    light = drive.light()
    for side, foot in zip((-1, 1), light.feet()):
        offset = foot - light.place.middle
        assert np.linalg.norm(offset) == pytest.approx(
            abs(light.place.edge(side)) + config.LIGHT_BESIDE_BORDER)
    assert len(new_light(True, Sides.LEFT).sides.value) == 1
    assert drive.lane.ahead(light.distance - light.to_line, 45.0) == pytest.approx(0)


def test_light_that_is_never_visible_is_refused():
    refused, hidden = [], []
    world = Drive(board="2").world
    for distance in np.arange(0.0, world.lane.length, 4.0):
        for sides in (Sides.LEFT, Sides.BOTH):
            check = world.preview(new_light(True, sides), distance)[1]
            if not check.is_allowed:
                refused.append(distance)
                assert "see" in check.reason
            elif check.is_hidden:
                hidden.append(distance)
                assert check.verdict is Verdict.LATE
    assert refused and hidden
    # On the first straight everything is visible.
    assert not any(distance < 50 and distance > 20 for distance in refused + hidden)


def test_place_between_line_and_light_is_allowed_with_a_warning(drive):
    assert drive.world.preview(new_light(False), 20.0 + 14.0)[1].verdict is Verdict.LATE
    assert drive.world.preview(new_light(False), 20.0 + 16.0)[1].verdict is Verdict.ALLOWED
    assert drive.world.place(new_light(False), 20.0 + 14.0).is_allowed


def test_green_light_close_to_the_car_gets_a_warning(drive):
    """It changes only after the car has seen it, and the car would be past the line by then."""
    needed = changing_distance(config.SEEING_TIME)
    assert 35 < needed < 50
    for line, is_rushed in ((needed - 1, True), (needed + 1, False), (-1.0, True)):
        green = drive.world.preview(new_light(True), 20.0 + line + 15.0)[1]
        assert green.is_allowed and green.is_rushed is is_rushed
        assert (green.verdict is Verdict.LATE) is is_rushed
        # A light that starts red waits for the car.
        assert not drive.world.preview(new_light(False), 20.0 + line + 15.0)[1].is_rushed


def test_green_light_behind_a_bend_gets_a_warning():
    """Also far away from the car, because the car sees it only late."""
    world = Drive(front=60.0).world
    assert world.preview(new_light(True), 186.0)[1].is_rushed
    assert not world.preview(new_light(True), 212.0)[1].is_rushed


def test_stuck_green_light_needs_no_warning(drive):
    drive.world.place(new_light(True), 100.0)
    drive.world.set_fault(drive.light().number, Fault.STUCK_GREEN)
    light = drive.light()
    assert not drive.world.preview(light, 50.0, moving=light.number)[1].is_rushed


def test_crosswalk_snaps_to_a_light_and_shares_its_line(drive):
    drive.world.place(new_light(True), 100.0)
    assert drive.world.place(new_crosswalk(), 90.0).is_allowed
    light, crosswalk = drive.light(), drive.crosswalk()
    assert light.distance - light.to_line == pytest.approx(crosswalk.distance - crosswalk.to_line)
    assert light.line_place.middle == pytest.approx(crosswalk.line_place.middle)


def test_light_snaps_to_a_crosswalk_too(drive):
    drive.world.place(new_crosswalk(), 90.0)
    assert drive.world.place(new_light(True), 99.0).is_allowed
    light, crosswalk = drive.light(), drive.crosswalk()
    assert light.distance - light.to_line == pytest.approx(crosswalk.distance - crosswalk.to_line)


@pytest.mark.parametrize("distance, is_allowed", [
    (100.0 - 13.0, False), (100.0 + 2.0, False), (100.0 + 8.1, True), (100.0 - 18.1, True)])
def test_other_overlaps_are_refused(drive, distance, is_allowed):
    drive.world.place(new_light(True), 100.0)
    assert drive.world.place(new_crosswalk(), distance).is_allowed is is_allowed


def test_two_crosswalks_do_not_overlap(drive):
    drive.world.place(new_crosswalk(), 100.0)
    assert not drive.world.place(new_crosswalk(), 110.9).is_allowed
    assert drive.world.place(new_crosswalk(), 111.1).is_allowed


def test_people_join_a_crosswalk_that_is_there(drive):
    drive.world.place(new_crosswalk(), 100.0)
    number = drive.crosswalk().number
    assert drive.world.place(new_crosswalk(2, 1), 101.0).is_allowed
    assert len(drive.world.objects) == 1
    assert drive.crosswalk().number == number and len(drive.crosswalk().people) == 3
    assert drive.crosswalk().distance == 100.0
    # There is room for one group only.
    assert not drive.world.place(new_crosswalk(1, 0), 101.0).is_allowed


def test_people_join_a_crosswalk_at_a_light(drive):
    drive.world.place(new_light(True), 100.0)
    drive.world.place(new_crosswalk(), 93.0)
    assert drive.world.place(new_crosswalk(1, 1), 92.0).is_allowed
    assert len(drive.world.objects) == 2 and len(drive.crosswalk().people) == 2


@pytest.mark.parametrize("board", BOARDS)
def test_stripes_stay_inside_the_lane(board):
    track = load_track(board)
    world = Drive(board=board, front=20.0).world
    for distance in np.arange(0.0, world.lane.length, 9.0):
        crosswalk = world.preview(new_crosswalk(), distance)[0]
        stripes = stripes_of(crosswalk)
        assert len(stripes) >= 2
        for left, right in stripes:
            assert right - left == pytest.approx(config.STRIPE_WIDTH)
            assert track.contains([crosswalk.place.point(0.0, left),
                                   crosswalk.place.point(0.0, right)])


# --- Light: colors --------------------------------------------------------------

@pytest.mark.unit
def test_green_light_changes_after_the_car_has_seen_it():
    """TC-AR-003: A light that starts green turns yellow, red, red and yellow, and green"""
    delays = set()
    for seed in range(5):
        drive = Drive(seed=seed)
        drive.world.place(new_light(True), 80.0)
        drive.stand(3.0)
        assert drive.light().color is LightColor.GREEN  # nobody has seen it yet
        drive.see()
        shown = drive.colors(6.0)
        assert [color for color, _seconds in shown] == [
            LightColor.GREEN, LightColor.YELLOW, LightColor.RED, LightColor.RED_YELLOW,
            LightColor.GREEN]
        times = [seconds for _color, seconds in shown]
        assert 0.1 - STEP <= times[0] <= 0.5 + STEP
        assert times[1:4] == pytest.approx([1.0, 2.0, 1.0], abs=1.5 * STEP)
        delays.add(round(times[0], 2))
    assert len(delays) > 1


@pytest.mark.unit
@pytest.mark.parametrize("before_line", [0.0, 5.0, 9.8])
def test_red_light_changes_after_the_car_stands(before_line):
    """TC-AR-004: A light that starts red waits until the car stands up to 10 cm before its line"""
    drive = Drive(front=20.0)
    drive.world.place(new_light(False), 20.0 + 40.0 + 15.0)
    drive.see()
    drive.go(40.0 - before_line)
    assert drive.light().color is LightColor.RED
    shown = drive.colors(4.0)
    assert [color for color, _seconds in shown] == [
        LightColor.RED, LightColor.RED_YELLOW, LightColor.GREEN]
    # It takes some time until a slow car counts as a standing one.
    assert shown[0][1] == pytest.approx(config.STANDING_TIME + 2.0, abs=3 * STEP)
    assert shown[1][1] == pytest.approx(1.0, abs=1.5 * STEP)


def test_red_light_does_not_wait_for_a_car_that_stands_far_away(drive):
    drive.world.place(new_light(False), 20.0 + 10.5 + 15.0)
    drive.stand(5.0)
    assert drive.light().phase is Phase.RED_UNTIL_STOP


def test_rolling_car_does_not_count_as_standing(drive):
    drive.world.place(new_light(False), 20.0 + 9.0 + 15.0)
    drive.go(3.0, seconds=2.5)  # 1.2 cm per second
    assert drive.light().phase is Phase.RED_UNTIL_STOP


@pytest.mark.unit
@pytest.mark.parametrize("sides", list(Sides))
def test_light_disappears_behind_the_rear_of_the_car(sides):
    """TC-AR-005: A light disappears when the rear has passed it, and its place is free again"""
    drive = Drive(front=20.0)
    drive.world.place(new_light(True, sides), 60.0)
    drive.go(40.0 + config.CAR_LENGTH - 1.0)
    assert len(drive.world.objects) == 1  # the front has passed it, the rear has not
    drive.go(2.0)
    assert drive.world.objects == ()
    assert drive.names()[-2:] == ["passed", "disappeared"]
    assert drive.world.place(new_light(True, sides), 60.0).is_allowed
    drive.go(5.0)
    assert len(drive.world.objects) == 1  # it was placed behind the car and waits for the next lap


def test_light_placed_behind_the_car_is_passed_one_lap_later(drive):
    drive.world.place(new_light(True), 10.0)
    drive.go(drive.lane.length - 15.0, seconds=6.0)
    assert len(drive.world.objects) == 1
    drive.go(15.0)
    assert drive.world.objects == ()


# --- Light: faults --------------------------------------------------------------

STUCK = [(Fault.STUCK_GREEN, LightColor.GREEN), (Fault.STUCK_YELLOW, LightColor.YELLOW),
         (Fault.STUCK_RED, LightColor.RED), (Fault.OFF, LightColor.OFF)]


@pytest.mark.unit
@pytest.mark.parametrize("fault, color", STUCK)
@pytest.mark.parametrize("starts_green", [True, False])
def test_stuck_light_stays_until_it_is_repaired(fault, color, starts_green):
    """TC-AR-006: A stuck light keeps its color, also behind the car, until it is repaired"""
    drive = Drive(front=20.0)
    drive.world.place(new_light(starts_green), 45.0)
    number = drive.light().number
    drive.world.set_fault(number, fault)
    drive.see()
    assert drive.colors(5.0) == [[color, pytest.approx(5.0)]]
    drive.world.set_fault(number, Fault.NONE)
    colors = [shown for shown, _seconds in drive.colors(5.5)]
    assert colors[-1] is LightColor.GREEN
    if color is LightColor.GREEN:
        drive.see()  # it works again, so it changes for a car that sees it
        assert [shown for shown, _seconds in drive.colors(1.0)][-1] is LightColor.YELLOW
    else:
        assert colors == [LightColor.RED, LightColor.RED_YELLOW, LightColor.GREEN]
    # Stuck again, and then the car drives past it.
    drive.world.set_fault(number, fault)
    drive.go(40.0)
    assert drive.light().is_overdue
    assert "passed" in drive.names() and "disappeared" not in drive.names()
    assert drive.world.delete(number)
    assert drive.world.objects == ()


def test_light_without_yellow_goes_from_green_to_red(drive):
    drive.world.place(new_light(True), 80.0)
    drive.world.set_fault(drive.light().number, Fault.NO_YELLOW)
    drive.see()
    assert [color for color, _seconds in drive.colors(5.0)] == [
        LightColor.GREEN, LightColor.RED, LightColor.RED_YELLOW, LightColor.GREEN]


# --- Deleting -------------------------------------------------------------------

@pytest.mark.unit
def test_deleting_changes_no_other_object(drive):
    """TC-AR-007: Deleting removes one object only, a pair and a crosswalk with people as a whole"""
    world = drive.world
    world.place(new_light(True), 80.0)
    world.place(new_crosswalk(2, 2), 73.0)
    world.place(new_light(False), 150.0)
    pair, crosswalk, other = world.objects
    assert len(pair.feet()) == 2
    assert world.delete(crosswalk.number)
    assert world.objects == (pair, other)
    assert not world.delete(crosswalk.number)  # a double click
    assert world.objects == (pair, other)
    assert world.delete(pair.number)
    assert world.objects == (other,)
    assert world.place(new_light(True), 80.0).is_allowed  # at once at the same spot
    assert len({thing.number for thing in world.objects}) == 2
    world.delete_all()
    assert world.objects == ()
    assert drive.names().count("deleted") == 4


def test_deleting_what_has_just_disappeared_is_harmless(drive):
    drive.world.place(new_light(True), 40.0)
    number = drive.light().number
    drive.go(40.0)
    assert not drive.world.delete(number)
    drive.world.set_fault(number, Fault.OFF)
    drive.world.set_leaving(number, Leaving.STAY)
    assert not drive.world.move(number, 100.0).is_allowed
    assert drive.world.objects == ()


# --- People ---------------------------------------------------------------------

CASES = [(left, count - left) for count in range(1, 5) for left in range(count + 1)]


@pytest.mark.unit
@pytest.mark.parametrize("walks_together", [True, False], ids=["together", "one by one"])
@pytest.mark.parametrize("left, right", CASES)
def test_people_cross_the_road(left, right, walks_together):
    """TC-AR-008: In all 14 cases people wait until they are seen, cross, and disappear at once"""
    drive = Drive()
    drive.world.place(new_crosswalk(left, right, walks_together), 60.0)
    crosswalk = drive.crosswalk()
    order = [person.side for person in crosswalk.people]
    assert (order.count(-1), order.count(1)) == (left, right)
    drive.world.note_seen(ObjectKind.CROSSWALK, crosswalk.place.middle)
    drive.stand(1.0)
    assert not any(person.is_walking for person in drive.crosswalk().people)
    drive.see()
    walkers, gone_from = [], []
    for _step in range(round(20 / STEP)):
        people = drive.crosswalk().people
        if not people:
            break
        walkers.append(sum(person.is_walking for person in people))
        for person in people:
            offset = drive.crosswalk().foot_of(person) - crosswalk.place.middle
            aside = offset @ (-math.sin(crosswalk.place.heading), math.cos(crosswalk.place.heading))
            if not person.is_walking:  # at the edge of the road, on his own side
                assert aside == pytest.approx(
                    crosswalk.place.edge(person.side, config.PERSON_BESIDE_BORDER))
        gone_from.append(len(people))
        drive.stand(STEP)
    assert drive.crosswalk().people == ()
    count, way = left + right, crosswalk.way / config.PERSON_SPEED
    assert max(walkers) == (count if walks_together else 1)
    rounds = 1 if walks_together else count
    assert len(gone_from) * STEP == pytest.approx(rounds * way, abs=(rounds + 2) * STEP)


@pytest.mark.parametrize("left, right, order", [
    (3, 1, [-1, 1, -1, -1]), (1, 2, [1, -1, 1]), (2, 2, [-1, 1, -1, 1]), (0, 3, [1, 1, 1])])
def test_sides_alternate_and_the_larger_group_begins(left, right, order):
    assert [person.side for person in new_crosswalk(left, right, False).people] == order


@pytest.mark.parametrize("leaving, is_left, people_left", [
    (Leaving.STAY, True, 2), (Leaving.AFTER_PASSING, False, 0)])
def test_crosswalk_after_the_car_has_passed(drive, leaving, is_left, people_left):
    drive.world.place(new_crosswalk(1, 1), 60.0)
    drive.world.set_leaving(drive.crosswalk().number, leaving)
    drive.see()
    drive.stand(4.0)
    drive.go(60.0)
    assert bool(drive.world.objects) is is_left
    if is_left:
        assert len(drive.crosswalk().people) == people_left  # they wait for the next lap
        assert drive.crosswalk().seen_at is None


@pytest.mark.parametrize("is_chosen_first", [True, False])
def test_crosswalk_can_disappear_some_time_after_it_was_seen(drive, is_chosen_first):
    """The time begins when the car sees it, and not when the user chooses the option."""
    drive.world.place(new_crosswalk(2, 2, False), 60.0)
    number = drive.crosswalk().number
    drive.stand(config.DISAPPEAR_AFTER + 1)
    if is_chosen_first:
        drive.world.set_leaving(number, Leaving.AFTER_TIME)
        drive.stand(config.DISAPPEAR_AFTER + 1)
    drive.see()
    drive.stand(2.0)
    if not is_chosen_first:
        drive.world.set_leaving(number, Leaving.AFTER_TIME)
    drive.stand(config.DISAPPEAR_AFTER - 2.2)
    assert drive.world.objects
    drive.stand(0.4)
    assert drive.world.objects == ()


# --- What the world hears -------------------------------------------------------

def test_wrong_reports_change_nothing(drive):
    drive.world.place(new_light(True), 80.0)
    before = drive.world.objects
    drive.world.note_seen(ObjectKind.LIGHT, np.array([-50.0, -50.0]))
    drive.world.note_seen(ObjectKind.PERSON, drive.light().feet()[0])
    drive.world.note_seen(ObjectKind.CROSSWALK, drive.light().feet()[0])
    drive.world.note_decision("too late", np.array([-50.0, -50.0]))
    assert drive.world.objects == before
    assert drive.world.events[-1].object_name == ""


def test_old_objects_are_not_changed_by_the_world(drive):
    """A picture is drawn from the objects of an earlier moment."""
    drive.world.place(new_crosswalk(1, 0), 60.0)
    drive.see()
    earlier = drive.world.objects
    walked = earlier[0].people[0].walked
    drive.stand(1.0)
    assert earlier[0].people[0].walked == walked
    assert drive.crosswalk().people[0].walked > walked


def test_stop_without_an_object_has_no_name(drive):
    drive.world.place(new_light(False), 150.0)
    drive.go(20.0).stand(1.0)
    assert (drive.world.events[-1].name, drive.world.events[-1].object_name) == ("stopped", "")


def test_object_half_a_lap_away_is_not_passed(drive):
    drive.world.place(new_light(True), drive.world.front - 7.0 + drive.lane.length / 2 - 0.3)
    drive.go(-1.0, 0.5)
    drive.go(1.0, 0.5)
    drive.go(-1.0, 0.5)
    assert len(drive.world.objects) == 1


def test_events_have_the_distance_to_the_line(drive):
    drive.world.place(new_light(False), 20.0 + 30.0 + 15.0)
    placed = drive.world.events[-1]
    assert (placed.name, placed.object_name) == ("placed", "light 1")
    assert placed.distance == pytest.approx(30.0, abs=0.3)
    drive.go(28.0).stand(1.0)
    stopped = drive.world.events[-1]
    assert (stopped.name, stopped.object_name) == ("stopped", "light 1")
    assert stopped.distance == pytest.approx(2.0, abs=0.3)
