"""Command line of the project. Run with --help to see the options."""

from __future__ import annotations

import argparse
import json
import platform
import time
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Callable, Optional, Union

import cv2
import numpy as np

import config
import reports
from ar_drive import ArDrive, ArSimulator
from benchmark import FixedStepRun, SimulatedClock, drive_in_fixed_steps, run_benchmark
from car_link import CarLink, DryRunLink, UdpLink
from controller import Controller
from detection import LineDetector
from latency_test import INSTRUCTIONS, Screen, describe, measure_latency
from manual import drive_manually
from overlay import Overlay
from pipeline import Pipeline
from recorder import VideoRecorder
from shutdown import stop_request
from simulator import Simulator, draw_car_on_board
from sources import CarCamera, RecordedVideo
from steering_test import find_steering_ends
from track import Track, available_tracks, load_track
from video_files import (VideoResult, change_frame_rate, check_shape, frame_rate_of, open_video,
                         open_video_writer, read_frames, video_size)

SIMULATOR_WINDOW = "Simulator: board and car camera (any key stops)"
CAMERA_WINDOW = "Car camera (ANY KEY STOPS THE CAR)"
NO_KEY = -1


def parse_arguments() -> argparse.Namespace:
    """One sub-command for each mode. Each stores the function that runs it in `run`."""
    # Without abbreviations, so that only the full --send can send.
    parser = argparse.ArgumentParser(description="Autonomous track car", allow_abbrev=False)
    modes = parser.add_subparsers(dest="mode", required=True, parser_class=partial(
        argparse.ArgumentParser, allow_abbrev=False))

    simulate_mode = modes.add_parser(
        "simulate", help="drive the simulated car by what its camera sees")
    simulate_mode.add_argument("--board", choices=available_tracks(), default="2")
    simulate_mode.add_argument("--seconds", type=duration_value, default=30.0)
    add_speed_options(simulate_mode)
    simulate_mode.add_argument("--no-window", action="store_true")
    simulate_mode.add_argument(
        "--fixed-step", action="store_true",
        help="use a simulated clock, so that equal runs give equal commands (no window)")
    simulate_mode.set_defaults(run=simulate)

    ar_mode = modes.add_parser(
        "ar", help="place virtual traffic lights and pedestrians in front of the simulated car")
    ar_mode.add_argument("--board", choices=available_tracks(), default="white")
    ar_mode.set_defaults(run=drive_with_objects)

    drive_mode = modes.add_parser(
        "drive", help="drive the real car by its camera (dry run unless --send is given)")
    add_link_options(drive_mode)
    drive_mode.add_argument("--seconds", type=duration_value, default=config.RACE_SECONDS)
    add_speed_options(drive_mode, config.SPEED_LIMIT)
    drive_mode.add_argument("--no-window", action="store_true")
    drive_mode.set_defaults(run=drive_car)

    manual_mode = modes.add_parser(
        "manual", help="drive the real car with the keyboard (dry run unless --send is given)")
    add_link_options(manual_mode)
    manual_mode.set_defaults(run=drive_by_hand)

    steering_mode = modes.add_parser(
        "steering-test", help="find how far the wheels can turn, with the motor off "
                              "(dry run unless --send is given)")
    steering_mode.add_argument("--send", action="store_true",
                               help="really send the packets to the car")
    steering_mode.set_defaults(run=run_steering_test)

    latency_mode = modes.add_parser(
        "latency-test", help="measure how late the video of the car is, with the motor off "
                             "(the wheels turn only if --send is given)")
    latency_mode.add_argument("--send", action="store_true",
                              help="really send the packets to the car")
    latency_mode.set_defaults(run=run_latency_test, video=None)

    video_mode = modes.add_parser(
        "video", help="find the lines in video files and save the overlay and the commands")
    video_mode.add_argument("files", nargs="*", type=Path,
                            help="without a file, a window opens with a button to upload one")
    video_mode.set_defaults(run=process_videos)

    benchmark_mode = modes.add_parser(
        "benchmark", help="measure driving on all boards and detection on all videos")
    benchmark_mode.add_argument("--seconds", type=duration_value, default=config.RACE_SECONDS,
                                help="simulated driving time on each board")
    benchmark_mode.set_defaults(run=benchmark)
    return parser.parse_args()


def add_speed_options(mode: argparse.ArgumentParser, limit: float = config.SPEED_MAX) -> None:
    """The two speeds, from 0 to 100. For the real car the limit is SPEED_LIMIT."""
    speed_type = partial(speed_value, limit=limit)
    mode.add_argument("--turn-speed", type=speed_type, default=min(config.TURN_SPEED, limit),
                      help=f"speed command in turns, 0 to {limit:g}")
    mode.add_argument("--straight-speed", type=speed_type,
                      default=min(config.STRAIGHT_SPEED, limit),
                      help=f"speed command on straights, 0 to {limit:g}")


def add_link_options(mode: argparse.ArgumentParser) -> None:
    """Only one of the two is allowed, so a run with a recorded video can never send."""
    source = mode.add_mutually_exclusive_group()
    source.add_argument("--send", action="store_true",
                        help="really send the packets to the car")
    source.add_argument("--video", type=Path,
                        help="use a video file instead of the car camera, dry run only")


def speed_value(text: str, limit: float = config.SPEED_MAX) -> float:
    speed = float(text)
    if not config.SPEED_STOP <= speed <= limit:
        hint = "" if limit == config.SPEED_MAX else " (SPEED_LIMIT in src/config.py)"
        raise argparse.ArgumentTypeError(f"the speed must be from 0 to {limit:g}{hint}")
    return speed


def duration_value(text: str) -> float:
    seconds = float(text)
    if not 0 < seconds < float("inf"):
        raise argparse.ArgumentTypeError("the time must be more than 0 seconds")
    return seconds


def create_run_folder(run_name: str) -> Path:
    """Made before the run starts, so that a problem shows up early."""
    folder = config.OUTPUT_FOLDER / f"{datetime.now():%Y%m%d_%H%M%S}_{run_name}"
    folder.mkdir(parents=True)
    return folder


def save_metadata(run_folder: Path, arguments: argparse.Namespace, frame_rate: float) -> None:
    """Save the settings of a run, before it starts, so that it can be understood later."""
    settings = {name: value if isinstance(value, (bool, int, float, str)) else str(value)
                for name, value in vars(arguments).items()
                if name != "run" and value is not None}
    settings.update({
        "camera_frame_rate": frame_rate,
        "video_delay": config.VIDEO_DELAY,
        "command_delay": config.COMMAND_DELAY,
        "speed_limit": config.SPEED_LIMIT,
        "python": platform.python_version(),
        "opencv": cv2.__version__,
        "numpy": np.__version__,
    })
    if arguments.mode in ("simulate", "ar"):
        settings["noise_seed"] = config.NOISE_SEED
    (run_folder / "metadata.json").write_text(json.dumps(settings, indent=2) + "\n",
                                              encoding="utf-8")


def show(window_name: str, picture: np.ndarray) -> bool:
    """Show a picture. False if the user pressed any key or closed the window.

    Any key, because Q alone would fail with Caps Lock or a Hebrew keyboard layout.
    """
    cv2.imshow(window_name, picture)
    key_pressed = cv2.waitKey(30) != NO_KEY
    window_closed = cv2.getWindowProperty(window_name, cv2.WND_PROP_VISIBLE) < 1
    return not (key_pressed or window_closed)


def warm_up() -> None:
    """Handle some simulated frames, so that the first real decisions are not late.

    Called before the video is opened, so that no frames wait meanwhile.
    """
    picture = Simulator(load_track("1")).take_picture()
    detector, controller, overlay = LineDetector(), Controller(), Overlay()
    for number in range(config.WARM_UP_FRAMES):
        captured_at = number / config.FRAME_RATE
        detection = detector.detect(picture)
        command = controller.decide(detection, captured_at, captured_at + config.VIDEO_DELAY)
        overlay.draw(picture, detection, command)


def simulate(arguments: argparse.Namespace) -> None:
    """Drive the simulated car, with the same pipeline as the real one."""
    track = load_track(arguments.board)
    if arguments.fixed_step:
        simulate_in_fixed_steps(arguments, track)
        return
    warm_up()
    simulator = Simulator(track)
    board = track.draw()

    def show_board_and_camera(camera_picture: np.ndarray) -> bool:
        height = config.FRAME_HEIGHT
        width = round(height * track.length / track.width)
        top_view = cv2.resize(draw_car_on_board(board, simulator.state), (width, height),
                              interpolation=cv2.INTER_AREA)
        return show(SIMULATOR_WINDOW, np.hstack([top_view, camera_picture]))

    run_autonomously(arguments, f"board_{track.name}", simulator, config.FRAME_RATE, simulator,
                     show_board_and_camera, lambda: simulator_lines(simulator))


def simulator_lines(simulator: Simulator) -> list:
    return [f"Times the car left the lane: {simulator.left_lane_count}",
            f"Full laps inside the lane: {simulator.lap_count}"]


def simulate_in_fixed_steps(arguments: argparse.Namespace, track: Track) -> None:
    """The computer has as much time as it needs, so this says nothing about its speed."""
    clock, run = SimulatedClock(), FixedStepRun()
    simulator = Simulator(track, clock=clock)
    controller = Controller(arguments.turn_speed, arguments.straight_speed)
    run_folder = create_run_folder(f"board_{track.name}")
    save_metadata(run_folder, arguments, config.FRAME_RATE)
    recorder = VideoRecorder(run_folder / "original.mp4", config.FRAME_RATE)
    with stop_request() as stop_requested:
        try:
            drive_in_fixed_steps(run, simulator, clock, controller, recorder.add,
                                 arguments.seconds, stop_requested)
        except Exception as error:
            run.error = error  # so that summary.txt tells why the run ended
            raise
        finally:
            save_run(run_folder, recorder, run, controller, simulator_lines(simulator),
                     is_simulated=True)


def drive_with_objects(arguments: argparse.Namespace) -> None:
    """Drive the simulated car among virtual objects that the user places on a map."""
    # Imported here for the same reason as the replay window.
    from ar_window import show_ar_window
    warm_up()
    track = load_track(arguments.board)
    run_folder = create_run_folder(f"ar_{track.name}")
    save_metadata(run_folder, arguments, config.FRAME_RATE)
    simulator, controller = ArSimulator(track), Controller()
    detector, overlay = LineDetector(), Overlay()
    recorder = VideoRecorder(run_folder / "original.mp4", config.FRAME_RATE)
    ar_recorder = VideoRecorder(run_folder / "ar.mp4", config.FRAME_RATE)
    drive = ArDrive(simulator, controller, ar_recorder.add)
    pipeline = Pipeline(simulator, detector.detect, drive.decide, simulator, recorder.add,
                        used_detection=lambda: controller.used_detection.for_report(),
                        add_objects=drive.add_objects)

    with stop_request() as stop_requested:
        def look() -> Optional[tuple]:
            """The newest picture and a line of text, or None if the run is over."""
            if stop_requested.is_set() or not pipeline.is_running:
                return None
            text = ("Suspected fault: the light does not change"
                    if controller.traffic.suspects_fault else f"State: {controller.state.value}")
            if pipeline.newest_view is None:
                return None, text
            frame, detection = pipeline.newest_view
            return overlay.draw(frame.image, detection, pipeline.last_command), text

        pipeline.start()
        try:
            show_ar_window(track, simulator, look)
        finally:
            pipeline.stop()
            try:
                save_objects(run_folder, ar_recorder, recorder, simulator)
            finally:
                save_run(run_folder, recorder, pipeline, controller, simulator_lines(simulator),
                         is_simulated=True)
    if pipeline.error is not None:
        raise pipeline.error


def save_objects(run_folder: Path, ar_recorder: VideoRecorder, recorder: VideoRecorder,
                 simulator: ArSimulator) -> None:
    """Save what happened to the virtual objects, and the pictures in which the car saw them."""
    run_start = recorder.frames[0].captured_at if recorder.frames else 0.0
    try:
        reports.write_events(run_folder / "events.csv", simulator.world.events, run_start)
    finally:
        ar_recorder.close()
    correct_frame_rate(run_folder / "ar.mp4", ar_recorder.frames)


def drive_car(arguments: argparse.Namespace) -> None:
    """Drive the real car by its camera. Without --send the packets are only printed."""
    warm_up()
    source, link = open_source_and_link(arguments)
    try:
        check_shape(source.size)
        print("Any key in the video window, or Ctrl+C here, stops the car")
        run_autonomously(arguments, "car", source, source.frame_rate, link,
                         lambda camera_picture: show(CAMERA_WINDOW, camera_picture),
                         lambda: [f"Packets sent to the car: {'yes' if arguments.send else 'no'}"])
    finally:
        link.close()
        source.close()


def drive_by_hand(arguments: argparse.Namespace) -> None:
    source, link = open_source_and_link(arguments)
    try:
        with stop_request() as stop_requested:
            drive_manually(source, link, stop_requested)
    finally:
        link.close()
        source.close()


def run_steering_test(arguments: argparse.Namespace) -> None:
    link: CarLink = UdpLink() if arguments.send else DryRunLink()
    print("Sending to the car" if arguments.send else "Dry run: nothing is sent to the car")
    try:
        find_steering_ends(link)
    except KeyboardInterrupt:
        print("Stopped by the user")
    finally:
        link.close()


def run_latency_test(arguments: argparse.Namespace) -> None:
    print(INSTRUCTIONS)
    source, link = open_source_and_link(arguments)
    screen = Screen()
    try:
        with stop_request() as stop_requested:
            delays = measure_latency(source, link, screen, stop_requested)
    finally:
        screen.close()
        link.close()
        source.close()
    print(describe(delays, config.FLASH_COUNT))


def open_source_and_link(arguments: argparse.Namespace) -> tuple:
    """The source comes first: without a picture nothing may be sent."""
    source = RecordedVideo(arguments.video) if arguments.video else CarCamera()
    link: CarLink = UdpLink() if arguments.send else DryRunLink()
    print(f"Video: {source.size[0]}x{source.size[1]}, {source.frame_rate:.1f} frames per second")
    print("Sending to the car" if arguments.send else "Dry run: nothing is sent to the car")
    return source, link


def run_autonomously(arguments: argparse.Namespace, run_name: str, source, frame_rate: float,
                     car, show_picture, result_lines) -> None:
    """Drive until the time is over, the source ends or the user quits. Then save."""
    run_folder = create_run_folder(run_name)
    save_metadata(run_folder, arguments, frame_rate)
    detector, overlay = LineDetector(), Overlay()
    is_recorded = isinstance(source, RecordedVideo)
    controller = Controller(arguments.turn_speed, arguments.straight_speed,
                            config.RECORDED_VIDEO_MEMORY if is_recorded else config.MAP_MEMORY)
    recorder = VideoRecorder(run_folder / "original.mp4", frame_rate)
    pipeline = Pipeline(source, detector.detect, controller.decide, car, recorder.add,
                        used_detection=lambda: controller.used_detection)
    end_time = time.perf_counter() + arguments.seconds

    with stop_request() as stop_requested:
        pipeline.start()
        try:
            keep_going = True
            while (keep_going and pipeline.is_running and not stop_requested.is_set()
                   and time.perf_counter() < end_time):
                if arguments.no_window or pipeline.newest_view is None:
                    time.sleep(config.WAIT_TIMEOUT)
                else:
                    frame, detection = pipeline.newest_view
                    image = cv2.resize(frame.image, (config.FRAME_WIDTH, config.FRAME_HEIGHT))
                    keep_going = show_picture(
                        overlay.draw(image, detection, pipeline.last_command))
        finally:
            pipeline.stop()
            try:
                # An OpenCV without windows cannot even close them.
                if not arguments.no_window:
                    cv2.destroyAllWindows()
            finally:
                save_run(run_folder, recorder, pipeline, controller, result_lines(),
                         is_simulated=isinstance(source, Simulator))
    if pipeline.error is not None:
        raise pipeline.error


def save_run(run_folder: Path, recorder: VideoRecorder, pipeline: Union[Pipeline, FixedStepRun],
             controller: Controller, more_lines: list, *, is_simulated: bool) -> None:
    """Save the files of a run. Tables and videos do not depend on each other."""
    print("Saving, please wait")
    frame_reports = reports.report_frames(
        recorder.frames, pipeline.results, pipeline.command_changes)
    try:
        save_tables(run_folder, recorder, pipeline, controller, frame_reports, more_lines)
    finally:
        recorder.close()
    # A slow computer takes fewer pictures in the simulator. The video of the real car is
    # never written again, because that costs some quality.
    try:
        if is_simulated:
            correct_frame_rate(run_folder / "original.mp4", recorder.frames)
    finally:
        if recorder.frames:
            reports.write_overlay_video(run_folder / "original.mp4", run_folder / "overlay.mp4",
                                        frame_reports)
    print(f"Saved in {run_folder}")


def correct_frame_rate(path: Path, frames: list) -> None:
    """Let a video play at the rate at which its frames were really taken."""
    true_rate = reports.true_frame_rate(frames, config.FRAME_RATE)
    if abs(true_rate / config.FRAME_RATE - 1) > config.FRAME_RATE_ERROR_MAX:
        change_frame_rate(path, true_rate)


def save_tables(run_folder: Path, recorder: VideoRecorder,
                pipeline: Union[Pipeline, FixedStepRun], controller: Controller,
                frame_reports: list, more_lines: list) -> None:
    """Save the CSV files and the summary. Their times start at the first recorded frame."""
    turns = controller.lap_tracker.turns
    run_start = recorder.frames[0].captured_at if recorder.frames else 0.0
    reports.write_timing(run_folder / "timing.csv", pipeline.results, run_start)
    reports.write_frames(run_folder / "frames.csv", recorder.frames, frame_reports)
    reports.write_turns(run_folder / "turns.csv", turns, run_start)

    visibility = reports.line_visibility([result.detection for result in pipeline.results])
    summary = "\n".join([
        f"Frames recorded: {len(recorder.frames)}",
        f"Frames processed: {len(pipeline.results)}",
        f"Line visibility: {visibility:.1f}%",
        *reports.latency_lines(pipeline.results, pipeline.dropped_count),
        f"Turns: {len(turns)}",
        f"Laps estimated from the motion: {controller.lap_tracker.lap_count}",
        *more_lines,
        f"Error: {pipeline.error or 'none'}",
    ])
    (run_folder / "summary.txt").write_text(summary + "\n", encoding="utf-8")
    print(summary)


def process_videos(arguments: argparse.Namespace) -> None:
    """Process the given files, or open a window to choose them one by one."""
    if not arguments.files:
        # Imported here, because some Python installations for Linux come without tkinter,
        # and only this window needs it.
        from replay_window import show_replay_window
        show_replay_window(process_uploaded_video)
        return
    names = [path.stem for path in arguments.files]
    if len(set(names)) < len(names):
        raise ValueError("Two videos have the same name, so their results would collide")
    run_folder = create_run_folder("videos")
    for path in arguments.files:
        print(process_video(path, run_folder).describe())


def process_uploaded_video(path: Path, on_progress: Callable[[int, int], None]) -> VideoResult:
    """Process one video that was chosen in the window, in a run folder of its own."""
    open_video(path).release()  # a file that cannot be used must not leave an empty folder
    return process_video(path, create_run_folder("videos"), on_progress)


def process_video(source_path: Path, run_folder: Path,
                  on_progress: Callable[[int, int], None] = lambda done, total: None
                  ) -> VideoResult:
    """Save the video with the lines and the commands that we would send.

    The car in a recorded video does not follow these commands, so every plan uses only
    the lines in the newest frame. on_progress gets the number of finished frames and the
    number of all frames, which is 0 if the file does not tell it.
    """
    video = open_video(source_path)
    overlay_path = run_folder / f"{source_path.stem}_overlay.mp4"
    controller = Controller(min(config.TURN_SPEED, config.SPEED_LIMIT),
                            min(config.STRAIGHT_SPEED, config.SPEED_LIMIT),
                            config.RECORDED_VIDEO_MEMORY)
    detector, overlay = LineDetector(), Overlay()
    detections, rows = [], []
    try:
        frame_total = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
        writer = open_video_writer(overlay_path, frame_rate_of(video), video_size(video))
        try:
            for frame_time, image in read_frames(video):
                detection = detector.detect(image)
                command = controller.decide(detection, frame_time, frame_time)
                writer.write(overlay.draw(image, detection, command))
                detections.append(detection)
                rows.append((f"{frame_time:.3f}", len(rows) + 1,
                             f"{command.steering:.1f}", f"{command.speed:.1f}"))
                on_progress(len(rows), frame_total)
        finally:
            writer.release()
    finally:
        video.release()
        reports.write_table(run_folder / f"{source_path.stem}_frames.csv",
                            reports.FRAME_HEADER, rows)
    if not rows:
        raise ValueError(f"The video {source_path} has no frames")
    borders = 100 * sum(detection.sees_borders for detection in detections) / len(detections)
    return VideoResult(source_path.name, len(rows), reports.line_visibility(detections), borders,
                       overlay_path)


def benchmark(arguments: argparse.Namespace) -> None:
    """Measure every board, and every video in videos/."""
    run_folder = create_run_folder("benchmark")
    videos = sorted(config.VIDEOS_FOLDER.glob("*.mp4"))
    if not videos:
        print(f"Warning: no videos in {config.VIDEOS_FOLDER}, only the boards are measured")
    run_benchmark(available_tracks(), videos, arguments.seconds, run_folder / "benchmark.csv")
    print(f"Saved in {run_folder}")


if __name__ == "__main__":
    parsed_arguments = parse_arguments()
    parsed_arguments.run(parsed_arguments)
