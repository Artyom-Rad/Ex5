"""Finding the car on the board: in the simulator, where the truth is known, and in the races."""

import csv

import numpy as np
import pytest

import config
from commands import Command
from controller import DrivingState
from detection import LineDetector
from localizer import BoardLines, Localizer
from located_loop import LocatedLoop
from simulator import SimulatedCamera
from track import load_track
from video_files import open_video, read_frames
from virtual_world import CAR_FRONT, Lane, new_crosswalk, new_light

RACES = config.OUTPUT_FOLDER.parent / "races"
# Folder, board, where the car stood at the beginning in cm, and laps on the video of the phone.
RECORDED = [("race1_printed_board", "printed", 12.0, 6), ("race2_long_white_board", "white", 49.0, 5),
            ("race3_pink_board_5", "5", 20.0, 5)]


def drive(board, start, click_error, seconds):
    """Drive after a click that shows the start with some error."""
    loop = LocatedLoop(board, start).run(0.2)
    loop.car.start_at(loop.true_world.front + click_error)
    return loop.run(seconds)


# --- The board as pictures -------------------------------------------------------------

@pytest.mark.parametrize("board", ["white", "5"])
def test_board_lines_know_the_distances(board):
    track = load_track(board)
    lines, lane = BoardLines(track), Lane(track)
    for distance in np.arange(0.0, lane.length, 23.0):
        place = lane.at(distance)
        border = place.point(0.0, place.edge(1))
        assert lines.look_up(lines.to_border, *border) == pytest.approx(0, abs=0.4)
        assert lines.look_up(lines.beside_lane, *border) == pytest.approx(place.right_width, abs=1.3)
        turned = lines.look_up(lines.lane_heading, *place.middle) - place.heading
        assert abs((turned + np.pi) % (2 * np.pi) - np.pi) < 0.5
    middle_of_dash = np.mean(track.dashes[3])
    assert lines.look_up(lines.to_dash, *track.points_at([middle_of_dash])[0]) < 0.4


# --- In the simulator -------------------------------------------------------------------

@pytest.mark.integration
@pytest.mark.parametrize("board, start, click_error", [
    ("white", 20.0, 2.0), ("printed", 20.0, -4.0), ("5", 30.0, 2.0), ("2", 10.0, 4.0)])
def test_place_is_right_while_the_car_drives(board, start, click_error):
    """TC-LOC-001: The place is right within 2 cm, also after a click that was some cm wrong"""
    loop = drive(board, start, click_error, 5.0)
    after_two_seconds = loop.errors[60:]
    assert len(after_two_seconds) > 60 and max(after_two_seconds) < 2.0
    assert np.median(after_two_seconds) < 0.6
    assert loop.steps[-1].speed > 25


@pytest.mark.integration
def test_car_does_not_drive_before_its_place_is_known():
    """TC-LOC-002: Without a click on the map the car waits and asks for it"""
    loop = LocatedLoop("white", 20.0).run(1.0)
    assert loop.car.needs_start and loop.car.state is None
    assert loop.controller.state is DrivingState.WAIT
    assert max(step.speed for step in loop.steps) == 0
    loop.car.start_at(loop.true_world.front)
    assert not loop.car.needs_start
    loop.run(1.0)
    assert loop.steps[-1].speed > 20


@pytest.mark.integration
def test_car_stops_if_it_is_somewhere_else():
    """TC-LOC-003: After a click at a wrong place the car stops at the next turn at the latest"""
    loop = LocatedLoop("5", 20.0).run(0.2)
    loop.car.start_at(110.0)  # on the short side of the board, and the car is on the long one
    loop.run(4.0)
    assert loop.controller.state is DrivingState.WAIT and loop.steps[-1].speed < 1
    loop.run(config.PLACE_LOST_TIME + 0.5)
    assert loop.car.needs_start
    # The right click helps.
    loop.car.start_at(loop.true_world.front)
    loop.run(1.5)
    assert loop.steps[-1].speed > 20 and loop.errors[-1] < 1.0


def test_place_does_not_drift_while_the_car_stands():
    track = load_track("white")
    car = Lane(track).car_with_front_at(60.0)
    camera, detector, localizer = SimulatedCamera(track), LineDetector(), Localizer(track)
    seen = [detector.detect(camera.render(car)) for _picture in range(5)]
    localizer.start_at(60.0 - CAR_FRONT)
    for number in range(900):  # 30 seconds, as in front of a red light
        place = localizer.update(seen[number % 5], number / config.FRAME_RATE)
        assert localizer.is_sure or number < 10
    assert np.hypot(place.car.position_x - car.position_x,
                    place.car.position_y - car.position_y) < 1.0


def test_pictures_without_lines_do_not_make_a_bad_place_good():
    """A lost car that is lifted sees no lines. It must not believe that it is right then."""
    localizer = Localizer(load_track("white"))
    localizer.start_at(20.0)
    nothing = LineDetector().detect(np.full((360, 640, 3), 200, np.uint8))
    for number in range(60):
        localizer.update(nothing, number / config.FRAME_RATE)
        assert not localizer.is_sure


def test_pushed_car_is_followed_by_the_camera_alone():
    """In a dry run the car does not follow the commands. The place is less exact then."""
    loop = LocatedLoop("white", 20.0)
    localizer = Localizer(loop.simulator.track, hears_commands=False)
    detector = LineDetector()
    localizer.start_at(20.0)
    lane = Lane(loop.simulator.track)
    for number in range(120):  # 4 seconds at 15 cm per second
        car = lane.car_with_front_at(20.0 + CAR_FRONT + number * 0.5)
        place = localizer.update(detector.detect(loop.simulator._camera.render(car)), number / 30)
    assert np.hypot(place.car.position_x - car.position_x,
                    place.car.position_y - car.position_y) < 3


def test_commands_of_another_thread_are_used():
    localizer = Localizer(load_track("white"))
    localizer.add_command(0.0, Command(50, 20))
    localizer.start_at(20.0)
    nothing = LineDetector().detect(np.full((360, 640, 3), 200, np.uint8))
    for number in range(30):
        place = localizer.update(nothing, number / config.FRAME_RATE)
    # Without any line it moves by the command alone, and gets less and less sure.
    assert place.car.position_x > Lane(load_track("white")).at(20.0).middle[0] + 10
    assert place.spread > 2.5
    assert not localizer.is_sure


# --- Objects at their places ----------------------------------------------------------------

@pytest.mark.integration
def test_located_car_obeys_a_light_and_people():
    """TC-LOC-004: With the calculated place the car obeys objects as with the true one"""
    loop = drive("white", 30.0, 2.0, 1.0)
    front = loop.true_world.front
    assert loop.world.place(new_light(False), front + 50).is_allowed
    assert loop.world.place(new_crosswalk(1, 1), front + 100).is_allowed
    loop.run(20, lambda loop: not loop.world.objects)
    assert loop.world.objects == ()
    stops = [event for event in loop.world.events if event.name == "stopped" and event.object_name]
    assert [event.object_name for event in stops] == ["light 1", "crosswalk 2"]
    assert all(-2 <= event.distance <= config.STANDING_DISTANCE for event in stops)


# --- The recorded races ------------------------------------------------------------------------

@pytest.mark.integration
@pytest.mark.parametrize("folder, board, start, laps", RECORDED, ids=["race 1", "race 2", "race 3"])
def test_place_in_the_recorded_races(folder, board, start, laps):
    """TC-LOC-005: In the races of the real car the laps are right, and fixed objects stay in place

    The localizer gets the pictures and the commands of the race, at the times of the race. An
    object is drawn at its place on the board. So it stays in place if the lines of the board
    around it lie where the camera sees them.
    """
    track, detector = load_track(board), LineDetector()
    lane, lines = Lane(track), BoardLines(track)
    localizer = Localizer(track)
    localizer.start_at(start)
    marks = np.arange(0.0, lane.length, lane.length / 8)  # eight fixed places around the lap
    progress, last, unsure, gaps = 0.0, start, 0, []
    with open(RACES / folder / "frames.csv", newline="") as file:
        rows = list(csv.DictReader(file))
    with open(RACES / folder / "timing.csv", newline="") as file:
        sent_at = {row["frame"]: row["dispatched"] for row in csv.DictReader(file)}
    video = open_video(RACES / folder / "original.mp4")
    for number, (row, (_time, image)) in enumerate(zip(rows, read_frames(video)), start=1):
        detection = detector.detect(image)
        car = localizer.update(detection, float(row["time"])).car
        if sent_at.get(row["frame"]):
            localizer.add_command(float(sent_at[row["frame"]]),
                                  Command(float(row["wheel"]), float(row["speed"])))
        distance = lane.distance_of((car.position_x, car.position_y))
        progress += lane.ahead(last, distance)
        last = distance
        unsure += not localizer.is_sure
        points = car.to_board(np.vstack([detection.motion_points, (0, 0)])[:-1])
        for mark in marks:
            if 10 < lane.ahead(distance, mark) < 25 and len(points):
                near = points[np.linalg.norm(points - lane.at(mark).middle, axis=1) < 8]
                if len(near) > 20:
                    gaps.append(np.median(np.minimum(
                        lines.look_up(lines.to_border, *near.T),
                        lines.look_up(lines.to_dash, *near.T))))
    video.release()
    print(f"{folder}: {progress / lane.length:.2f} laps, unsure in {unsure} of {number} pictures, "
          f"lines around the objects off by {np.median(gaps):.2f} cm, 95%: "
          f"{np.percentile(gaps, 95):.2f} cm")
    assert int(progress / lane.length) == laps
    assert unsure < 0.05 * number
    assert np.median(gaps) < 1.0 and np.percentile(gaps, 95) < 2.0
