"""The real car with virtual objects, tested with a recorded video or the simulator. Nothing is sent."""

import csv
import time
from dataclasses import replace

import numpy as np
import pytest

import ar_window
import config
from ar_drive import LocatedCar
from commands import STOP, Command
from controller import Controller, DrivingState
from detection import LineDetector
from frames import Frame
from localizer import Localizer
from located_loop import LocatedLoop
from test_main import parse
from track import load_track
from virtual_world import new_crosswalk, new_light

RACE = config.OUTPUT_FOLDER.parent / "races" / "race2_long_white_board" / "original.mp4"
NOTHING = LineDetector().detect(np.full((360, 640, 3), 200, np.uint8))


class Link:
    def __init__(self):
        self.sent = []

    def send(self, command):
        self.sent.append(command)

    def stop(self):
        self.sent.append(STOP)


@pytest.fixture
def loop():
    loop = LocatedLoop("white", 20.0).run(0.2)
    loop.car.start_at(loop.true_world.front)
    return loop.run(1.0)


@pytest.mark.integration
def test_unsure_place_stops_the_car_and_keeps_the_objects(loop, monkeypatch):
    """TC-LOC-006: While the place is unsure the car stands, and no object disappears silently"""
    # An empty crosswalk, because the car does not stop for it.
    assert loop.world.place(new_crosswalk(), loop.world.front + 70).is_allowed
    loop.run(0.5)
    assert loop.steps[-1].speed > 20
    monkeypatch.setattr(config, "PLACE_SPREAD_MAX", 0.0)
    loop.run(1.0)
    assert loop.controller.state is DrivingState.WAIT and loop.steps[-1].speed < 1
    assert len(loop.car.scene_at(loop.steps[-1].moment).objects) == 1  # it is still drawn
    assert not loop.car.needs_start
    loop.run(config.PLACE_LOST_TIME)
    assert loop.car.needs_start
    # Only a new click helps now, also if the lines fit again: somebody may have lifted the car.
    monkeypatch.setattr(config, "PLACE_SPREAD_MAX", 3.0)
    loop.run(1.0)
    assert loop.steps[-1].speed < 1 and loop.car.needs_start
    loop.car.start_at(loop.true_world.front)
    loop.run(1.5)
    assert loop.steps[-1].speed > 20 and not loop.car.needs_start
    names = [name for name in loop.event_names() if name.startswith("place ")]
    assert names == ["place found", "place lost", "place found"]


def test_short_doubt_needs_no_click(loop, monkeypatch):
    monkeypatch.setattr(config, "PLACE_SPREAD_MAX", 0.0)
    loop.run(0.5)
    monkeypatch.setattr(config, "PLACE_SPREAD_MAX", 3.0)
    loop.run(1.5)
    assert loop.steps[-1].speed > 20 and not loop.car.needs_start


@pytest.mark.integration
def test_car_that_was_moved_by_hand_forgets_its_old_lines():
    """TC-LOC-008: A car that is put back elsewhere does not steer by lines from its old place"""
    loop = LocatedLoop("5", 20.0).run(1.0)
    lane = loop.true_world.lane
    # Somebody puts it into the lane at another part of the board, which has another direction.
    place = lane.car_with_front_at(130.0)
    loop.simulator._state = place
    loop.true_world.put_car(place)
    loop.run(2.0)
    loop.car.start_at(130.0)
    start = len(loop.steps)
    loop.run(3.0)
    assert loop.steps[-1].speed > 20
    assert max(step.wheels_outside for step in loop.steps[start:]) <= 2


def test_lines_are_forgotten_while_the_place_is_unknown():
    """In front of a red light they are kept. But an unknown car may be lifted meanwhile."""
    lane = LineDetector().detect(LocatedLoop("white", 20.0).simulator.take_picture())
    for is_known, are_kept in ((True, True), (False, False)):
        controller = Controller()
        controller.traffic.must_stop = lambda *_arguments: True
        controller.traffic._tracks = ["an object"]
        controller.traffic.note = lambda *_arguments: None
        for number in range(100):
            seen = lane if number < 10 else NOTHING
            controller.decide(replace(seen, is_place_known=is_known), number / 30, number / 30)
        assert bool(controller._map._borders) is are_kept


def test_car_sees_a_red_light_before_it_starts():
    """The light in front of a car that is put back counts before the car may drive."""
    loop = LocatedLoop("white", 40.0).run(0.2)
    front = loop.true_world.front
    assert loop.world.place(new_light(False), front + 15.0 + 1.5).is_allowed
    loop.car.start_at(front)
    loop.run(1.5)
    assert loop.controller.state is DrivingState.WAIT and loop.steps[-1].speed < 1
    assert loop.true_world.front - front < 1.5  # it may roll a little closer, but not over the line
    assert loop.event_names().count("place found") == 1


def test_objects_are_drawn_as_they_were_at_the_capture(loop):
    """An object that was placed after a picture was taken must not be in it."""
    before = loop.now
    assert loop.world.place(new_light(False), loop.world.front + 60).is_allowed
    loop.car._history.append((loop.now + 0.01, loop.world.objects))
    assert loop.car._objects_at(before) == ()
    assert len(loop.car._objects_at(before + 0.02)) == 1


def test_object_behind_a_car_that_was_moved_is_not_passed(loop):
    world = loop.world
    assert world.place(new_light(True), world.front + 60).is_allowed
    loop.step()
    world.put_car(world.lane.car_with_front_at(world.front + 100))
    assert len(world.objects) == 1 and "passed" not in loop.event_names()


def test_time_goes_on_without_a_place():
    car = LocatedCar(Localizer(load_track("white")), Link(), clock=lambda: 5.0)
    assert car.world.place(new_light(False), 25.0).is_allowed  # close to where a lap begins
    for number in range(100):
        car._clock = lambda number=number: 5.0 + number / 30
        car.scene_of(Frame(number, None, 5.0 + number / 30, 0.0), NOTHING)
    # The red light does not take the unknown car for one that stands in front of it.
    assert [event.name for event in car.world.events] == ["placed"]


def test_commands_go_to_the_link_and_only_changes_to_the_localizer():
    link = Link()
    car = LocatedCar(Localizer(load_track("white")), link)
    for command in (Command(50, 20), Command(50, 20), Command(60, 20)):
        car.send(command)
    car.stop()
    assert link.sent == [Command(50, 20), Command(50, 20), Command(60, 20), STOP]
    assert car._localizer._new_commands.qsize() == 2


def test_dry_run_does_not_believe_its_own_commands():
    """The car in a recording, or one that is pushed by hand, does not follow them."""
    link = Link()
    car = LocatedCar(Localizer(load_track("white")), link, follows_commands=False)
    car.send(Command(50, 20))
    assert link.sent == [Command(50, 20)]
    assert car._localizer._new_commands.empty()


def test_large_pictures_are_shrunk_before_drawing(loop):
    frame = Frame(1, np.full((720, 1280, 3), 200, np.uint8), loop.now, loop.now)
    seen, detection = loop._drive.add_objects(frame, NOTHING)
    assert seen.image.shape == (config.FRAME_HEIGHT, config.FRAME_WIDTH, 3)


# --- The command line ----------------------------------------------------------------------

@pytest.mark.parametrize("options, message", [
    (("--ar",), "--board"), (("--board", "white"), "--ar"), (("--ar", "--board", "white", "--no-window"), "--no-window")])
def test_missing_options_are_explained(monkeypatch, options, message):
    arguments = parse(monkeypatch, "drive", *options)
    with pytest.raises(ValueError, match=message):
        arguments.run(arguments)


def test_drive_with_objects_is_a_dry_run_without_send(monkeypatch):
    assert not parse(monkeypatch, "drive", "--ar", "--board", "white").send


@pytest.mark.integration
def test_drive_with_objects_on_a_recorded_race(monkeypatch, tmp_path, capsys):
    """TC-LOC-007: drive --ar works on the video of a race, finds the car and sends nothing"""
    monkeypatch.setattr(config, "OUTPUT_FOLDER", tmp_path)
    seen = []

    def use_the_window(track, car, look):
        """Takes the place of the user: show the start, place a crosswalk's light, and wait."""
        assert car.needs_start
        car.start_at(49.0 + 5.4)
        end = time.perf_counter() + 6
        while time.perf_counter() < end:
            picture, text = look()
            seen.append(car.state)
            time.sleep(0.1)
        assert picture.shape == (config.FRAME_HEIGHT, config.FRAME_WIDTH, 3)
        assert car.world.place(new_light(True), car.world.front + 60).is_allowed
        time.sleep(1)

    monkeypatch.setattr(ar_window, "show_ar_window", use_the_window)
    arguments = parse(monkeypatch, "drive", "--ar", "--board", "white", "--video", str(RACE))
    arguments.run(arguments)
    assert "Dry run: nothing is sent to the car" in capsys.readouterr().out
    folder = next(tmp_path.iterdir())
    assert "Packets sent to the car: no" in (folder / "summary.txt").read_text(encoding="utf-8")
    with open(folder / "events.csv", newline="") as file:
        assert "placed" in {row["event"] for row in csv.DictReader(file)}
    # The car of the race drove away from its start in these 6 seconds.
    places = [state for state in seen if state is not None]
    assert max(abs(place.position_x - places[0].position_x) for place in places) > 50


def test_recorded_car_is_taken_for_standing_while_the_video_waits():
    """If it were taken for a driving one, the program would learn that it is very slow."""
    car = LocatedCar(Localizer(load_track("white")), Link(), clock=lambda: 1.0,
                     follows_commands=False, recorded_command=Command(50, 20))
    assert car._localizer._new_commands.empty()
    car.start_at(60.0)
    car.scene_of(Frame(1, None, 1.0, 1.0), NOTHING)
    assert car._localizer._command == Command(50, 20)
    car._clock = lambda: 1.0 + config.PLACE_LOST_TIME + 0.1
    car.scene_of(Frame(2, None, 1.1, 1.1), NOTHING)
    assert car.needs_start
    car.scene_of(Frame(3, None, 1.2, 1.2), NOTHING)
    assert car._localizer._command == STOP
