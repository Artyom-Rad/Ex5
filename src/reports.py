"""Writes the results of a run: CSV files, the overlay video and a summary."""

from __future__ import annotations

import csv
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from commands import STOP, Command
from detection import Detection
from overlay import Overlay
from video_files import open_video, open_video_writer, video_size

PERCENTILES = (50, 95, 99)
FRAME_HEADER = ("time", "frame", "wheel", "speed")


def write_table(path: Path, header: tuple, rows) -> None:
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)


@dataclass(frozen=True)
class FrameReport:
    """What was seen and commanded for one frame of the original video."""

    detection: Optional[Detection]  # None before the first processed frame
    command: Command


def report_frames(recorded: list, results: list, command_changes: list) -> list:
    """One FrameReport for each recorded frame.

    A processed frame has the command that was sent because of it. A frame that vision
    skipped has the newest detection before it, and the command that the car was
    following when the frame arrived.
    """
    result_of = {result.frame_number: result for result in results}
    changes = deque(command_changes)
    detection, command_in_force, frame_reports = None, STOP, []
    for frame in recorded:
        while changes and changes[0][0] <= frame.received_at:
            command_in_force = changes.popleft()[1]
        result = result_of.get(frame.number)
        if result is not None:
            detection = result.detection
        was_commanded = result is not None and result.command is not None
        command = result.command if was_commanded else command_in_force
        frame_reports.append(FrameReport(detection, command))
    return frame_reports


def write_frames(path: Path, recorded: list, frame_reports: list) -> None:
    """One row for each frame of the original video: time, frame, wheel, speed."""
    start = recorded[0].captured_at if recorded else 0.0
    write_table(path, FRAME_HEADER, (
        (f"{frame.captured_at - start:.3f}", frame.number,
         f"{report.command.steering:.1f}", f"{report.command.speed:.1f}")
        for frame, report in zip(recorded, frame_reports)
    ))


def true_frame_rate(recorded: list, expected: float) -> float:
    """The mean rate at which the frames were taken, or the expected one without a time."""
    if len(recorded) < 2 or recorded[-1].captured_at <= recorded[0].captured_at:
        return expected
    return (len(recorded) - 1) / (recorded[-1].captured_at - recorded[0].captured_at)


def write_turns(path: Path, turns: list, start: float) -> None:
    """One row for each turn. start is the time of the first frame, distances are in cm."""
    header = ("turn", "lap", "direction", "degrees", "start_time", "end_time",
              "start_distance_cm", "end_distance_cm", "slowed_by_memory")
    write_table(path, header, (
        (number, turn.lap, turn.direction, f"{abs(turn.degrees):.0f}",
         f"{turn.start_time - start:.3f}", f"{turn.end_time - start:.3f}",
         f"{turn.start_distance:.1f}", f"{turn.end_distance:.1f}",
         "yes" if turn.slowed_by_memory else "no")
        for number, turn in enumerate(turns, start=1)
    ))


def write_events(path: Path, events: list, start: float) -> None:
    """One row for everything that happened to a virtual object. start is the first frame.

    The distance is measured from the front of the car to the stop line. It is negative if the
    line is behind the car, and empty if the event belongs to no object.
    """
    write_table(path, ("time", "event", "object", "distance_cm"), (
        (f"{event.moment - start:.3f}", event.name, event.object_name,
         "" if event.distance is None else f"{event.distance:.1f}")
        for event in events
    ))


def write_timing(path: Path, results: list, start: float) -> None:
    """The run log: when each stage finished with each processed frame, in seconds."""
    header = ("frame", "captured", "received", "processed", "dispatched", "dashed_line")
    write_table(path, header, (
        [result.frame_number]
        + ["" if moment is None else f"{moment - start:.6f}" for moment in (
            result.captured_at, result.received_at, result.processed_at, result.dispatched_at)]
        + [int(result.detection.sees_dashed_line)]
        for result in results
    ))


def write_overlay_video(original_path: Path, overlay_path: Path, frame_reports: list) -> None:
    """Draw on every frame of the original video what was seen and commanded."""
    video = open_video(original_path)
    writer = open_video_writer(overlay_path, video.get(cv2.CAP_PROP_FPS), video_size(video))
    overlay = Overlay()
    try:
        for report in frame_reports:
            has_frame, image = video.read()
            if not has_frame:
                raise OSError(f"{original_path} has fewer frames than were recorded")
            if report.detection is not None:
                image = overlay.draw(image, report.detection, report.command)
            writer.write(image)
    finally:
        video.release()
        writer.release()


def line_visibility(detections: list) -> float:
    """Percentage of the processed frames in which the dashed line was found."""
    if not detections:
        return 0.0
    return 100 * sum(detection.sees_dashed_line for detection in detections) / len(detections)


def percentiles(values: list) -> list:
    """The values that 50, 95 and 99 percent of the list do not exceed."""
    return [float(value) for value in np.percentile(values, PERCENTILES)] if values else []


def latency_lines(results: list, dropped_count: int) -> list:
    """Text lines with the latency of each stage in milliseconds."""
    used = [result for result in results if result.dispatched_at is not None]
    stages = {
        "video link": [result.received_at - result.captured_at for result in used],
        "vision": [result.processed_at - result.received_at for result in used],
        "command": [result.dispatched_at - result.processed_at for result in used],
        "end to end": [result.dispatched_at - result.captured_at for result in used],
    }
    lines = []
    for name, seconds in stages.items():
        values = ", ".join(f"p{percent} {1000 * value:.1f}"
                           for percent, value in zip(PERCENTILES, percentiles(seconds)))
        lines.append(f"Latency {name} (ms): {values}")
    return lines + [
        # Their frames were too old, so the latency above does not include them.
        f"Processed frames without a command: {len(results) - len(used)}",
        f"Dropped frames: {dropped_count}",
    ]
