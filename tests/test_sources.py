import socket
import time
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

import config
import sources
from fake_camera import FakeCapture, ffmpeg_options
from sources import CarCamera, RecordedVideo, WaitingVideo
from video_tools import write_video



def open_fake_camera(monkeypatch, **settings):
    capture = FakeCapture(**settings)
    monkeypatch.setattr(cv2, "VideoCapture", capture)
    return CarCamera("rtsp://127.0.0.1/test"), capture


def closed_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def test_stream_that_does_not_open_names_the_address(monkeypatch):
    """FR-001, with the real OpenCV and a port where nothing listens."""
    monkeypatch.setattr(config, "STREAM_TIMEOUT_MS", 1000)
    address = f"rtsp://127.0.0.1:{closed_port()}/x"
    start = time.perf_counter()
    with pytest.raises(ConnectionError) as error:
        CarCamera(address)
    assert address in str(error.value)
    assert "No drive command was sent" in str(error.value)
    assert time.perf_counter() - start < 10


def test_camera_opens_the_given_address_with_small_buffers(monkeypatch):
    camera, capture = open_fake_camera(monkeypatch)
    address, backend, parameters = capture.arguments
    assert address == "rtsp://127.0.0.1/test"
    assert backend == cv2.CAP_FFMPEG
    assert dict(zip(parameters[::2], parameters[1::2])) == {
        cv2.CAP_PROP_OPEN_TIMEOUT_MSEC: config.STREAM_TIMEOUT_MS,
        cv2.CAP_PROP_READ_TIMEOUT_MSEC: config.STREAM_TIMEOUT_MS,
        cv2.CAP_PROP_N_THREADS: 1,
    }
    assert capture.options_at_opening == "rtsp_transport;udp|fflags;nobuffer"
    assert camera.frame_rate == 30.0
    assert camera.size == (640, 360)


def test_stream_options_are_removed_after_opening(monkeypatch):
    open_fake_camera(monkeypatch)
    assert ffmpeg_options() is None


@pytest.mark.parametrize("reported", [90000.0, 0.0, -1.0, 4.9, 121.0, float("nan")])
def test_implausible_frame_rate_is_replaced(monkeypatch, reported):
    camera, _capture = open_fake_camera(monkeypatch, frame_rate=reported)
    assert camera.frame_rate == config.FRAME_RATE


@pytest.mark.parametrize("reported", [5.0, 29.97, 120.0])
def test_plausible_frame_rate_is_kept(monkeypatch, reported):
    camera, _capture = open_fake_camera(monkeypatch, frame_rate=reported)
    assert camera.frame_rate == reported


def read_at(monkeypatch, clock, stream_times, arrival_times):
    """Read frames that have these times of the stream and arrive at these times."""
    camera, _capture = open_fake_camera(
        monkeypatch, images=[np.zeros((360, 640, 3), np.uint8)] * len(stream_times),
        stream_times=[1000 * moment for moment in stream_times])
    monkeypatch.setattr(sources, "time", SimpleNamespace(perf_counter=clock))
    frames = []
    for arrival in arrival_times:
        clock.now = arrival
        frames.append(camera.read())
    return frames


# Three frames on time, then a stall of 2 seconds and five frames in a burst.
STREAM_TIMES = [0.04 * number for number in range(1, 10)]
ARRIVAL_TIMES = [10.04, 10.08, 10.12, 12.16, 12.161, 12.162, 12.163, 12.164, 12.36]


def test_late_frames_of_a_burst_get_old_capture_times(monkeypatch, fake_clock):
    frames = read_at(monkeypatch, fake_clock, STREAM_TIMES, ARRIVAL_TIMES)
    captured = [frame.captured_at for frame in frames[:-1]]
    on_time = [10.0 + moment - config.VIDEO_DELAY for moment in STREAM_TIMES[:-1]]
    assert captured == pytest.approx(on_time)
    # The first frame of the burst is 2 seconds old, so it must not be driven by.
    assert frames[3].received_at - frames[3].captured_at > config.FRESHNESS_WINDOW


def test_stream_without_a_clock_gets_no_extra_delay(monkeypatch, fake_clock):
    frames = read_at(monkeypatch, fake_clock, [0.0] * 9, ARRIVAL_TIMES)
    assert [frame.captured_at for frame in frames] == pytest.approx(
        [arrival - config.VIDEO_DELAY for arrival in ARRIVAL_TIMES])


def test_frames_are_numbered_and_dated_back_by_the_video_delay(monkeypatch):
    camera, _capture = open_fake_camera(monkeypatch)
    for number in (1, 2, 3):
        before = time.perf_counter()
        frame = camera.read()
        after = time.perf_counter()
        assert frame.number == number
        assert before - config.VIDEO_DELAY <= frame.captured_at <= after - config.VIDEO_DELAY
        assert before <= frame.received_at <= after
        assert frame.image.shape == (360, 640, 3)


def test_lost_stream_gives_none(monkeypatch):
    camera, capture = open_fake_camera(monkeypatch, images=[])
    assert camera.read() is None
    camera.close()
    assert capture.released


def test_frame_that_cannot_be_decoded_gives_none(monkeypatch):
    camera, _capture = open_fake_camera(monkeypatch, decodes=False)
    assert camera.read() is None


@pytest.fixture
def video_path(tmp_path):
    """Ten frames at 25 per second, each brighter than the one before."""
    path = tmp_path / "drive.mp4"
    write_video(path, (np.full((90, 160, 3), 20 * number, np.uint8) for number in range(10)))
    return path


def test_recorded_video_plays_at_its_own_speed_and_ends_with_none(video_path):
    video = RecordedVideo(video_path)
    frames = []
    start = time.perf_counter()
    frame = video.read()
    while frame is not None:
        frames.append(frame)
        # The frame is not given before its time.
        assert frame.received_at >= frame.captured_at - 0.002
        frame = video.read()
    duration = time.perf_counter() - start

    assert video.frame_rate == 25.0
    assert video.size == (160, 90)
    assert [frame.number for frame in frames] == list(range(1, 11))
    assert [frame.image.mean() for frame in frames] == pytest.approx(
        [20 * number for number in range(10)], abs=6)
    captured = [frame.captured_at - frames[0].captured_at for frame in frames]
    assert captured == pytest.approx([number / 25 for number in range(10)], abs=0.002)
    assert 0.35 <= duration < 2.0
    assert video.read() is None
    video.close()


def test_slow_reader_gets_every_frame_without_waiting(video_path):
    video = RecordedVideo(video_path)
    video.read()
    time.sleep(0.5)
    start = time.perf_counter()
    numbers = [video.read().number for _frame in range(9)]
    assert numbers == list(range(2, 11))
    assert time.perf_counter() - start < 0.2
    video.close()


def test_missing_video_is_reported(tmp_path):
    with pytest.raises(FileNotFoundError, match="missing.mp4"):
        RecordedVideo(tmp_path / "missing.mp4")


def test_video_of_another_shape_cannot_be_played(tmp_path):
    path = tmp_path / "square.mp4"
    write_video(path, [np.zeros((200, 200, 3), np.uint8)])
    with pytest.raises(ValueError):
        RecordedVideo(path)


def test_opening_the_camera_does_not_change_how_video_files_are_read(monkeypatch,
                                                                     video_path):
    """A drive reads its own recording after the camera was opened."""
    open_fake_camera(monkeypatch)
    monkeypatch.undo()  # the real OpenCV again, the environment stays changed
    video = cv2.VideoCapture(str(video_path))
    frame_count = 0
    while video.read()[0]:
        frame_count += 1
    video.release()
    assert frame_count == 10, f"only {frame_count} of 10 frames could be read"


def test_waiting_video_stands_still_until_it_may_go_on(tmp_path):
    path = tmp_path / "numbers.mp4"
    write_video(path, [np.full((90, 160, 3), 10 * number, np.uint8) for number in range(1, 9)], 25.0)
    source = WaitingVideo(path)
    waiting = [True]
    source.is_waiting = lambda: waiting[0]
    try:
        still = [source.read() for _picture in range(6)]
        assert len({round(frame.image.mean() / 10) for frame in still}) == 1
        assert [frame.number for frame in still] == [1, 2, 3, 4, 5, 6]
        waiting[0] = False
        rest = []
        while (frame := source.read()) is not None:
            rest.append(frame)
    finally:
        source.close()
    assert [round(frame.image.mean() / 10) for frame in rest] == list(range(2, 9))
    assert [frame.number for frame in rest] == list(range(7, 14))
    # The rest plays at its own speed, and not all at once to catch up.
    gaps = np.diff([frame.captured_at for frame in rest])
    assert gaps == pytest.approx(0.04, abs=0.005)
    assert rest[0].captured_at > still[-1].captured_at
