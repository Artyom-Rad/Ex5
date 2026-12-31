"""Runs capture, vision and control in separate threads.

capture -> newest frame -> vision -> newest result -> control -> car

Each arrow is a slot that holds one item, so a slow stage skips old items
instead of falling behind.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Optional

import config
from commands import STOP, Command
from detection import Detection
from frames import LatestSlot


@dataclass
class VisionResult:
    """What happened to one processed frame. The picture itself is not kept."""

    frame_number: int
    captured_at: float
    received_at: float
    processed_at: float
    detection: Detection
    command: Optional[Command] = None  # sent when this result reached the control stage
    dispatched_at: Optional[float] = None  # empty if the command was not based on it


class Pipeline:
    """Connects a source of frames to a car.

    source.read() returns the next frame, or None when there are no more.
    detect(image) finds the lines in a frame.
    decide(detection, captured_at, now) turns them into a command.
    car.send(command) passes the command to the car, and car.stop() ends the drive.
    record(frame) gets every frame, also those that vision skips.
    used_detection() returns the detection after decide has removed false lines from it.
    add_objects(frame, detection) adds virtual objects to both. Only the mode `ar` uses it.
    """

    def __init__(self, source, detect, decide, car, record,
                 freshness=config.FRESHNESS_WINDOW, used_detection=None, add_objects=None):
        self.results = []  # one VisionResult for each processed frame
        self.captured_count = 0
        self.newest_view = None  # the newest processed frame and its detection
        self.last_command = STOP
        self.command_changes = []  # time and command, whenever a new command was sent
        self.error = None  # set if a stage failed
        self._source = source
        self._detect = detect
        self._decide = decide
        self._car = car
        self._record = record
        self._freshness = freshness
        self._used_detection = used_detection
        self._add_objects = add_objects
        self._frame_slot = LatestSlot()
        self._result_slot = LatestSlot()
        self._stop_event = threading.Event()
        self._threads = [
            threading.Thread(target=self._run_stage, args=(stage,), daemon=True)
            for stage in (self._capture, self._run_vision, self._control)
        ]

    @property
    def dropped_count(self) -> int:
        """Frames that were replaced by a newer one before vision took them."""
        return self._frame_slot.replaced_count

    @property
    def is_running(self) -> bool:
        return not self._stop_event.is_set()

    def start(self) -> None:
        for thread in self._threads:
            thread.start()

    def stop(self) -> None:
        """Stop all stages. The control stage stops the car before it ends."""
        self._stop_event.set()
        for thread in self._threads:
            # A camera that hangs must not hold up the end of the run.
            thread.join(config.THREAD_STOP_TIMEOUT)

    def _run_stage(self, stage) -> None:
        """Run one stage. When it ends or fails, the other stages stop too."""
        try:
            stage()
        except Exception as error:
            self.error = error
        finally:
            self._stop_event.set()

    def _capture(self) -> None:
        # Every frame is recorded, but vision gets only the newest one from the slot.
        while self.is_running:
            frame = self._source.read()
            if frame is None:
                return
            self.captured_count += 1
            self._record(frame)
            self._frame_slot.put(frame)

    def _run_vision(self) -> None:
        # Waits for a frame that was not processed yet, so none is processed twice.
        while self.is_running:
            frame = self._frame_slot.take(config.WAIT_TIMEOUT)
            if frame is not None:
                detection = self._detect(frame.image)
                if self._add_objects is not None:
                    frame, detection = self._add_objects(frame, detection)
                result = VisionResult(frame.number, frame.captured_at, frame.received_at,
                                      time.perf_counter(), detection)
                if self._add_objects is not None:
                    result.detection = detection.for_report()  # this mode has no time limit
                self.newest_view = (frame, detection)
                self.results.append(result)
                self._result_slot.put((result, detection))

    def _control(self) -> None:
        """Send every new decision at once, and repeat it at a fixed rate."""
        newest = None  # the newest vision result, kept until a newer one arrives
        decided = STOP
        next_repeat = time.perf_counter()
        try:
            while self.is_running:
                item = self._result_slot.take(max(0.0, next_repeat - time.perf_counter()))
                result, detection = item or (None, None)
                if result is not None and self._is_fresh(result):
                    newest = result
                    # The command leaves only when the decision is ready.
                    decided = self._decide(detection, result.captured_at,
                                           time.perf_counter() + config.DECISION_TIME)
                    if self._used_detection is not None:
                        result.detection = self._used_detection()
                # Checked after deciding, because deciding also takes time.
                may_drive = newest is not None and self._is_fresh(newest)
                command = decided if may_drive else STOP
                self._car.send(command)
                now = time.perf_counter()
                if command != self.last_command or not self.command_changes:
                    self.command_changes.append((now, command))
                self.last_command = command
                if result is not None:
                    result.command = command
                    result.dispatched_at = now if may_drive else None
                if now >= next_repeat:
                    # After a stall, continue from now instead of catching up.
                    next_repeat = max(next_repeat + 1 / config.COMMAND_REPEAT_RATE, now)
        finally:
            self._car.stop()
            self.last_command = STOP
            self.command_changes.append((time.perf_counter(), STOP))

    def _is_fresh(self, result: VisionResult) -> bool:
        return time.perf_counter() - result.captured_at <= self._freshness
