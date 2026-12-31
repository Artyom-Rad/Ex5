"""Frame sources for the pipeline: the camera of the car and recorded videos."""

from __future__ import annotations

import ctypes
import math
import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

import cv2

import config
from frames import Frame
from video_files import open_video, video_size


@contextmanager
def _stream_options():
    """While a stream is opened: use UDP, which does not wait for lost data, and no buffer.

    The options must not stay. FFmpeg would lose a frame of the video files we read later.
    """
    _set_ffmpeg_options("rtsp_transport;udp|fflags;nobuffer")
    try:
        yield
    finally:
        _set_ffmpeg_options("")


def _set_ffmpeg_options(options: str) -> None:
    """Set the environment variable that OpenCV reads. An empty text removes it."""
    name = "OPENCV_FFMPEG_CAPTURE_OPTIONS"
    os.environ.pop(name, None)
    if options:
        os.environ[name] = options
    if os.name == "nt":
        # FFmpeg in OpenCV reads the environment through an older Windows library,
        # which does not see changes made by Python.
        ctypes.cdll.msvcrt._putenv(f"{name}={options}".encode())


class CarCamera:
    """The live video stream of the car."""

    def __init__(self, address: str = config.STREAM_ADDRESS):
        with _stream_options():
            self._stream = cv2.VideoCapture(address, cv2.CAP_FFMPEG, [
                cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, config.STREAM_TIMEOUT_MS,
                cv2.CAP_PROP_READ_TIMEOUT_MSEC, config.STREAM_TIMEOUT_MS,
                cv2.CAP_PROP_N_THREADS, 1,  # more threads would each hold back a frame
            ])
        if not self._stream.isOpened():
            raise ConnectionError(
                f"Could not open the video stream {address}. No drive command was sent. Is the "
                "computer on the WiFi network of the car, and is the address correct?")
        self.size = video_size(self._stream)
        slowest, fastest = config.FRAME_RATE_RANGE
        reported_rate = self._stream.get(cv2.CAP_PROP_FPS)
        self.frame_rate = (reported_rate if slowest <= reported_rate <= fastest
                           else config.FRAME_RATE)
        self._frame_count = 0
        self._previous_stream_time = 0.0
        self._smallest_offset = math.inf

    def read(self) -> Optional[Frame]:
        """The next frame, or None if the stream was lost."""
        if not self._stream.grab():
            return None
        arrived_at = time.perf_counter()
        captured_at = arrived_at - config.VIDEO_DELAY - self._extra_delay(arrived_at)
        was_decoded, image = self._stream.retrieve()
        if not was_decoded:
            return None
        self._frame_count += 1
        return Frame(self._frame_count, image, captured_at, time.perf_counter())

    def _extra_delay(self, arrived_at: float) -> float:
        """How much later than usual this frame arrived, by the clock of the stream.

        After a stall, old frames can arrive in a burst. They must not look new.
        """
        stream_time = self._stream.get(cv2.CAP_PROP_POS_MSEC) / 1000
        if stream_time <= self._previous_stream_time:
            return 0.0  # the stream has no usable clock
        self._previous_stream_time = stream_time
        offset = arrived_at - stream_time
        self._smallest_offset = min(self._smallest_offset, offset)
        return offset - self._smallest_offset

    def close(self) -> None:
        self._stream.release()


class RecordedVideo:
    """Plays a video file at its own speed, as if it came from the car."""

    def __init__(self, path: Path):
        self._video = open_video(path)
        self.size = video_size(self._video)
        self.frame_rate = self._video.get(cv2.CAP_PROP_FPS)
        self._frame_count = 0
        self._start = None

    def read(self) -> Optional[Frame]:
        has_frame, image = self._video.read()
        if not has_frame:
            return None
        if self._start is None:
            self._start = time.perf_counter()
        due_at = self._start + self._video.get(cv2.CAP_PROP_POS_MSEC) / 1000
        time.sleep(max(0.0, due_at - time.perf_counter()))
        self._frame_count += 1
        return Frame(self._frame_count, image, due_at, time.perf_counter())

    def close(self) -> None:
        self._video.release()


class WaitingVideo(RecordedVideo):
    """A video that shows a still picture while the program waits for the user.

    With virtual objects the user has to show where the car stands. The car in the video would
    drive away meanwhile.
    """

    def __init__(self, path: Path):
        super().__init__(path)
        self.is_waiting = lambda: False  # replaced when it is known who can tell
        self._shown = None  # the last picture
        self._shown_at = 0.0

    def read(self) -> Optional[Frame]:
        if self._shown is None or not self.is_waiting():
            self._shown = super().read()
        else:
            time.sleep(1 / self.frame_rate)
            now = time.perf_counter()
            self._start += now - self._shown_at  # the rest of the video is due later
            self._frame_count += 1
            self._shown = Frame(self._frame_count, self._shown.image, now, now)
        self._shown_at = time.perf_counter()
        return self._shown
