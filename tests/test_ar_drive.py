"""The simulated car among virtual objects: it sees them in its picture and has to react."""

import csv
import time

import numpy as np
import pytest

import ar_drive
import ar_window
import config
import main
from ar_loop import ArLoop
from controller import Controller, DrivingState
from detection import LineDetector
from frames import Frame
from object_detection import ObjectKind
from pipeline import Pipeline
from test_main import parse
from track import load_track
from video_tools import count_frames
from virtual_world import Fault, Sides, new_crosswalk, new_light

STANDING = 1.0  # cm per second
GAPS = [5.0, 10.0, 15.0, 20.0, 30.0]
SAFE_GAP = 15.0  # from here on the car must always stop before the line
SHIFTS = 5
ON_THE_LINE = -0.1  # cm, for the smoothing of the hand-drawn lane


def stands(loop):
    """True if the car has stopped after it has driven."""
    return (len(loop.steps) > 20 and loop.steps[-1].speed < STANDING
            and loop.steps[-2].speed < STANDING)


def place_ahead(loop, thing, line_ahead):
    """Place an object so that its stop line is this far ahead of the front of the car."""
    assert loop.world.place(thing, loop.world.front + line_ahead + thing.to_line).is_allowed
    return loop.world.objects[-1]


def drive_until_it_stands(thing, line_ahead=20.0, **options):
    loop = ArLoop(**options).run(1.0)
    placed = place_ahead(loop, thing, line_ahead)
    loop.run(4, stands)
    assert stands(loop) and loop.controller.state is DrivingState.WAIT
    return loop, placed


# --- Too close ------------------------------------------------------------------

def appear_in_front(thing, gap, shift):
    """Let an object appear in front of the moving car, at a part of the time of a frame.

    Returns if the car stopped, how far before the line, and after which time it began to brake.
    """
    loop = ArLoop(start_distance=3.0).run(1.1)
    speed = loop.simulator.state.speed
    late = shift / SHIFTS / config.FRAME_RATE
    placed, placed_at = place_ahead(loop, thing, gap + speed * late), loop.steps[-1].moment + late
    loop.run(3, lambda loop: stands(loop) or loop.to_line(placed) < -placed.to_line)
    braking = [step.moment for step in loop.steps
               if step.moment > placed_at and step.command_speed == 0]
    return {"stopped": stands(loop), "to_line": loop.to_line(placed),
            "reaction": braking[0] - placed_at if braking else None,
            "events": loop.event_names()}


@pytest.fixture(scope="module")
def reaction_table():
    """The table of all runs. It is saved when the last test of this module is done."""
    rows = []
    yield rows
    config.OUTPUT_FOLDER.mkdir(exist_ok=True)
    with open(config.OUTPUT_FOLDER / "ar_too_close.csv", "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("object", "line_ahead_cm", "run", "stopped", "to_line_cm", "reaction_s"))
        writer.writerows(rows)


@pytest.mark.integration
@pytest.mark.parametrize("name", ["light", "person"])
@pytest.mark.parametrize("gap", GAPS + [-10.0])
def test_object_appears_close_to_the_car(name, gap, reaction_table):
    """TC-AR-014: The car stops before the line from 15 cm on, and follows the rules below that"""
    if gap < 0 and name == "person":
        pytest.skip("the line of a crosswalk is never that far behind a car that has to stop")
    for shift in range(SHIFTS):
        thing = new_light(False) if name == "light" else new_crosswalk(1, 0)
        run = appear_in_front(thing, gap, shift)
        reaction = "" if run["reaction"] is None else f"{run['reaction']:.2f}"
        reaction_table.append((name, gap, shift + 1, "yes" if run["stopped"] else "no",
                               f"{run['to_line']:.1f}", reaction))
        if gap >= SAFE_GAP:
            assert run["stopped"] and run["to_line"] >= ON_THE_LINE, run
        elif name == "person":
            assert run["stopped"], run  # always, also too late
        elif run["stopped"]:
            assert run["to_line"] >= ON_THE_LINE, run
        # A light whose line is already behind the car is passed without a word.
        if gap < 0:
            assert not run["stopped"] and "too late" not in run["events"]


# --- A whole drive --------------------------------------------------------------

@pytest.mark.integration
def test_drive_past_two_lights_and_people():
    """TC-AR-015: The car stops for a red light, for people and for a light that turns red"""
    loop = ArLoop(reuses_pictures=True)
    world = loop.world
    world.place(new_light(False), 60.0)
    world.place(new_crosswalk(2, 1), 130.0)
    world.place(new_light(True), 200.0)
    loop.run(26, lambda loop: not loop.world.objects)
    assert world.objects == ()
    for name in ("light 1", "crosswalk 2", "light 3"):
        events = loop.event_names(name)
        assert events.count("detected") == events.count("passed") == 1
        assert "started" in events[events.index("stopped"):]
        assert events.index("detected") < events.index("stopped")
        assert events[-1] == "disappeared"
    stops = [event.distance for event in world.events if event.name == "stopped"]
    assert len(stops) == 3 and all(0 <= distance <= 10 for distance in stops)
    assert not {"too late", "suspected fault"} & set(loop.event_names())
    # A stop in the turn must not lead the car out of the lane.
    assert max(step.wheels_outside for step in loop.steps) == 0
    assert world.place(new_light(False), 60.0).is_allowed


@pytest.mark.parametrize("sides", [Sides.LEFT, Sides.RIGHT])
def test_light_on_one_side_is_enough(sides):
    loop, light = drive_until_it_stands(new_light(False, sides))
    assert 0 <= loop.to_line(light) <= config.STANDING_DISTANCE


@pytest.mark.integration
@pytest.mark.parametrize("board, distance", [
    ("1", 116), ("2", 84), ("2", 214), ("4", 72), ("5", 220), ("printed", 202), ("white", 136)])
def test_light_in_a_turn(board, distance):
    """TC-AR-016: The car stops close enough to a red light in a turn that the light changes"""
    loop = ArLoop(board, distance - 45.0, reuses_pictures=True)
    assert loop.world.place(new_light(False), distance).is_allowed
    light = loop.world.objects[0]
    loop.run(6, lambda loop: "color red and yellow" in loop.event_names())
    assert "color red and yellow" in loop.event_names()
    assert -2.0 <= loop.to_line(light) <= config.STANDING_DISTANCE


@pytest.mark.integration
@pytest.mark.parametrize("board, distance", [("white", 56), ("white", 108), ("white", 212),
                                             ("5", 10), ("5", 192)])
def test_green_light_without_a_warning_changes_in_time(board, distance, monkeypatch):
    """TC-AR-023: Where the map shows no warning, the car does not pass a light that is still green"""
    monkeypatch.setattr(config, "GREEN_AFTER_SEEN", (0.5, 0.5))  # the longest possible time
    lap = load_track(board).lap_length
    loop = ArLoop(board, (distance - 90.0) % lap, reuses_pictures=True)
    check = loop.world.place(new_light(True), distance)
    assert check.is_allowed and not check.is_rushed
    loop.run(6, lambda loop: "color red" in loop.event_names()
             or "passed" in loop.event_names("light 1"))
    assert "color red" in loop.event_names()


def test_light_that_is_seen_late_in_a_turn_is_passed():
    loop = ArLoop("5", 246 - 50.0)
    check = loop.world.place(new_light(False), 246)
    assert check.is_allowed and check.is_hidden
    loop.run(4, lambda loop: not loop.world.objects)
    assert loop.event_names("light 1")[-1] == "disappeared"
    assert all(step.command_speed > 0 for step in loop.steps[20:])  # it never brakes


# --- People ---------------------------------------------------------------------

CASES = [(left, count - left) for count in range(1, 5) for left in range(count + 1)]
RUNS = [(left, right, together) for left, right in CASES
        for together in ((True, False) if left + right > 1 else (True,))]


def assert_waits_for_people(loop, seconds=14):
    """The car stands as long as somebody is there, and drives on after that."""
    loop.run(seconds, lambda loop: not any(
        thing.kind is ObjectKind.CROSSWALK for thing in loop.world.objects))
    first_stop = next(index for index, step in enumerate(loop.steps)
                      if index > 20 and step.speed < STANDING)
    after_stop = loop.steps[first_stop:]
    with_people = [step for step in after_stop
                   if any(thing.kind is ObjectKind.CROSSWALK and thing.people
                          for thing in step.objects)]
    assert with_people and max(step.speed for step in with_people) < STANDING
    assert "disappeared" in loop.event_names()


@pytest.mark.integration
@pytest.mark.parametrize("left, right, together", RUNS)
def test_car_never_starts_while_somebody_is_there(left, right, together, monkeypatch):
    """TC-AR-017: In all 14 cases, together and one by one, the car waits until the road is free"""
    monkeypatch.setattr(config, "PERSON_SPEED", 15.0)  # only to make the test shorter
    loop = ArLoop(start_distance=10.0, reuses_pictures=True).run(0.8)
    place_ahead(loop, new_crosswalk(left, right, together), 18.0)
    assert_waits_for_people(loop)


@pytest.mark.integration
@pytest.mark.parametrize("board, distance", [("white", 130), ("white", 290), ("5", 264)])
def test_people_in_a_turn(board, distance):
    """TC-AR-024: In a turn, where a side of the road is hidden, the car waits, but not too long"""
    loop = ArLoop(board, distance - 55.0, reuses_pictures=True)
    assert loop.world.place(new_crosswalk(2, 1, False), distance).is_allowed
    assert_waits_for_people(loop, 18)
    last_seen = max(step.moment for step in loop.steps if any(
        thing.kind is ObjectKind.CROSSWALK and thing.people for thing in step.objects))
    started = next(step.moment for step in loop.steps
                   if step.moment > last_seen and step.speed > STANDING)
    assert started - last_seen < 3.5


def test_car_waits_for_people_at_a_green_light(monkeypatch):
    monkeypatch.setattr(config, "PERSON_SPEED", 10.0)
    loop = ArLoop(start_distance=10.0, reuses_pictures=True).run(0.8)
    light = place_ahead(loop, new_light(True), 25.0)
    loop.world.set_fault(light.number, Fault.STUCK_GREEN)
    assert loop.world.place(new_crosswalk(1, 1, False), light.distance - 7.0).is_allowed
    assert_waits_for_people(loop)


def test_car_waits_for_somebody_who_stops_in_the_middle(monkeypatch):
    loop, _crosswalk = drive_until_it_stands(new_crosswalk(1, 0), reuses_pictures=True)
    loop.run(3, lambda loop: loop.world.objects[0].people[0].walked > 7.0)
    monkeypatch.setattr(config, "PERSON_SPEED", 0.0)
    loop.run(8)
    assert loop.steps[-1].speed < STANDING and loop.world.objects[0].people
    monkeypatch.setattr(config, "PERSON_SPEED", 6.0)
    assert_waits_for_people(loop)


# --- Deleting and faults --------------------------------------------------------

@pytest.mark.integration
@pytest.mark.parametrize("thing", [new_light(False), new_crosswalk(1, 1)], ids=["light", "people"])
@pytest.mark.parametrize("while_braking", [True, False], ids=["braking", "waiting"])
def test_car_drives_on_after_deleting(thing, while_braking):
    """TC-AR-018: The car drives on if its light or its crosswalk is deleted, also while braking"""
    loop = ArLoop(start_distance=10.0, reuses_pictures=True).run(1.0)
    placed = place_ahead(loop, thing, 18.0)
    if while_braking:
        loop.run(2, lambda loop: loop.steps[-1].command_speed == 0 and loop.steps[-1].speed > 5)
        assert loop.steps[-1].speed > 5
    else:
        loop.run(2, stands)
        loop.run(0.5)
        assert stands(loop)
    assert loop.world.delete(placed.number)
    loop.run(1.5)
    assert loop.steps[-1].speed > 25


@pytest.mark.integration
@pytest.mark.parametrize("fault", [Fault.STUCK_RED, Fault.STUCK_YELLOW, Fault.OFF])
@pytest.mark.parametrize("is_repaired", [True, False], ids=["repaired", "deleted"])
def test_car_waits_at_a_broken_light(fault, is_repaired, monkeypatch):
    """TC-AR-019: The car reports a light that does not change, and stays until it is repaired"""
    monkeypatch.setattr(config, "SUSPECTED_FAULT_TIME", 2.0)  # 10 s are tested in TC-AR-012
    loop = ArLoop(start_distance=10.0, reuses_pictures=True).run(1.0)
    light = place_ahead(loop, new_light(True), 25.0)
    loop.world.set_fault(light.number, fault)
    loop.run(5)
    assert stands(loop) and loop.event_names().count("suspected fault") == 1
    assert loop.controller.traffic.suspects_fault
    if is_repaired:
        loop.world.set_fault(light.number, Fault.NONE)
        loop.run(6, lambda loop: loop.steps[-1].speed > 25)
        assert loop.event_names()[-3:] == ["color red and yellow", "color green", "started"]
    else:
        loop.world.delete(light.number)
        loop.run(1.5, lambda loop: loop.steps[-1].speed > 25)
    assert loop.steps[-1].speed > 25
    assert not loop.controller.traffic.suspects_fault


# --- Waiting --------------------------------------------------------------------

@pytest.mark.integration
@pytest.mark.parametrize("board, distance", [("white", 60.0), ("5", 64.0)],
                         ids=["straight", "turn"])
def test_long_wait_does_not_lose_the_lane(board, distance):
    """TC-AR-020: After 30 s at a red light the car drives on inside its lane"""
    loop = ArLoop(board, distance - 40.0)
    assert loop.world.place(new_light(False), distance).is_allowed
    number = loop.world.objects[0].number
    loop.world.set_fault(number, Fault.STUCK_RED)
    loop.run(32)
    assert stands(loop)
    loop.world.delete(number)
    started_from = loop.world.front
    loop.run(3.5)
    assert loop.lane.ahead(started_from, loop.world.front) > 60
    # The turn of board 5 is narrow: the rule of the lane allows two wheels.
    assert max(step.wheels_outside for step in loop.steps) <= (2 if board == "5" else 0)


def test_lines_stay_in_place_during_a_wait():
    loop, _light = drive_until_it_stands(new_light(False))
    loop.world.set_fault(1, Fault.STUCK_RED)
    before = loop.controller._motion.state
    count = len(loop.controller._map._borders)
    loop.run(4)
    after = loop.controller._motion.state
    assert np.hypot(after.position_x - before.position_x,
                    after.position_y - before.position_y) < 0.2
    # The memory neither gets empty nor grows with every frame.
    assert 0 < count <= len(loop.controller._map._borders) <= count + 3
    # After the wait everything is still known, although it is older than the memory.
    loop.world.delete(1)
    loop.run(2, lambda loop: loop.controller.state is not DrivingState.WAIT)
    assert loop.controller.state is DrivingState.FOLLOW
    assert len(loop.controller._map._borders) >= count - 3


# --- No cheating ----------------------------------------------------------------

@pytest.mark.integration
def test_object_that_is_not_drawn_causes_no_reaction(monkeypatch):
    """TC-AR-021: An object that is in the world but not in the picture changes nothing"""
    without = ArLoop().run(3)
    monkeypatch.setattr(ar_drive, "draw_objects", lambda picture, car, objects: picture)
    loop = ArLoop()
    assert loop.world.place(new_light(False), 45.0).is_allowed
    assert loop.world.place(new_crosswalk(2, 2), 75.0).is_allowed
    loop.run(3)
    assert [step.speed for step in loop.steps] == [step.speed for step in without.steps]
    assert loop.world.front == without.world.front
    assert "detected" not in loop.event_names()


def test_objects_are_drawn_as_they_were_at_the_capture():
    """The picture must not show the newest state, or the video delay would be hidden."""
    loop = ArLoop().run(1.0)
    loop.world.place(new_light(False), 80.0)
    earlier = loop.simulator.scene_at(loop.steps[-1].moment)
    assert earlier.objects == ()
    loop.step()
    assert len(loop.simulator.scene_at(loop.steps[-1].moment).objects) == 1
    assert loop.simulator.scene_at(loop.steps[-2].moment) == earlier
    # A picture that arrives late does not show the light that was placed after it was taken.
    nothing = LineDetector().detect(np.zeros_like(loop.simulator.take_picture()))
    kinds = []
    for step in loop.steps[-2:]:
        frame = Frame(1, loop.simulator.take_picture(), step.moment, step.moment + 0.125)
        kinds.append({seen.kind for seen in loop._drive.add_objects(frame, nothing)[1].objects})
    assert kinds == [set(), {ObjectKind.LIGHT}]


# --- The mode ar ----------------------------------------------------------------

def test_finished_frames_keep_no_pictures():
    """The run has no time limit, so everything that is kept adds up."""
    simulator, controller = ar_drive.ArSimulator(load_track("white")), Controller()
    drive = ar_drive.ArDrive(simulator, controller)
    pipeline = Pipeline(simulator, LineDetector().detect, drive.decide, simulator,
                        lambda frame: None, add_objects=drive.add_objects,
                        used_detection=lambda: controller.used_detection.for_report())
    pipeline.start()
    time.sleep(1.5)
    pipeline.stop()
    assert pipeline.error is None and len(pipeline.results) > 5
    for result in pipeline.results:
        assert result.detection.room is None and len(result.detection.border_points) == 0


@pytest.mark.integration
def test_ar_mode_saves_its_files(monkeypatch, tmp_path):
    """TC-AR-022: A run of the mode ar saves the usual files, ar.mp4 and events.csv"""
    monkeypatch.setattr(config, "OUTPUT_FOLDER", tmp_path)

    def use_the_window(track, simulator, look):
        """Takes the place of the user: place a light, wait and close the window."""
        time.sleep(1.0)
        assert simulator.world.place(new_light(False), simulator.world.front + 45).is_allowed
        end = time.perf_counter() + 3
        while time.perf_counter() < end:
            picture, text = look()
            assert "State" in text
            time.sleep(0.05)
        assert picture.shape == (config.FRAME_HEIGHT, config.FRAME_WIDTH, 3)

    monkeypatch.setattr(ar_window, "show_ar_window", use_the_window)
    arguments = parse(monkeypatch, "ar", "--board", "white")
    arguments.run(arguments)
    folder = next(tmp_path.iterdir())
    for name in ("original.mp4", "overlay.mp4", "ar.mp4", "events.csv", "frames.csv", "turns.csv",
                 "timing.csv", "summary.txt", "metadata.json"):
        assert (folder / name).stat().st_size > 0, name
    with open(folder / "events.csv", newline="") as file:
        rows = list(csv.DictReader(file))
    assert list(rows[0]) == ["time", "event", "object", "distance_cm"]
    placed = next(row for row in rows if row["event"] == "placed")
    assert placed["object"] == "light 1" and float(placed["distance_cm"]) > 25
    with open(folder / "timing.csv", newline="") as file:
        processed = len(list(csv.DictReader(file)))
    # The last frame may be drawn and then not be counted, because the run ends.
    assert processed <= count_frames(folder / "ar.mp4") <= processed + 1


def test_error_in_the_window_still_saves_the_run(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "OUTPUT_FOLDER", tmp_path)

    def broken_window(track, simulator, look):
        time.sleep(0.5)
        raise RuntimeError("no screen")

    monkeypatch.setattr(ar_window, "show_ar_window", broken_window)
    arguments = parse(monkeypatch, "ar")
    with pytest.raises(RuntimeError, match="no screen"):
        main.drive_with_objects(arguments)
    assert (next(tmp_path.iterdir()) / "events.csv").exists()
