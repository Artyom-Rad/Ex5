"""A deterministic drive with virtual objects: no threads, no window and a simulated clock.

It works like ClosedLoop, but what the car has seen reaches the world only at the time at which
the real pipeline would know it.
"""

from collections import deque
from dataclasses import dataclass, replace

import numpy as np

import config
from ar_drive import ArDrive, ArSimulator
from controller import Controller, DrivingState
from detection import LineDetector
from frames import Frame
from track import load_track

PROCESSING_TIME = 0.02  # from the arrival of a frame to the command


@dataclass(frozen=True)
class ArStep:
    """What was true when one frame was taken."""

    moment: float
    front: float  # of the car, along the lane
    speed: float  # the real one, in cm per second
    state: DrivingState
    command_speed: float
    objects: tuple
    wheels_outside: int


class ArLoop:
    def __init__(self, board="white", start_distance=0.0, seed=1, reuses_pictures=False):
        """reuses_pictures saves the time to draw a new board while the car stands. The virtual
        objects are always drawn again.
        """
        self.now = 0.0
        self.simulator = ArSimulator(load_track(board), start_distance, lambda: self.now, seed)
        self.controller = Controller()
        self.world = self.simulator.world
        self.pictures = []  # the augmented ones, if a test asks for them
        self.steps = []
        self.keeps_pictures = False
        self._reuses_pictures = reuses_pictures
        self._last_view = None  # place of the car, picture and detection
        self._drive = ArDrive(self.simulator, self.controller, self._keep)
        self._detector = LineDetector()
        self._waiting = deque()  # (time of the decision, detection, time of the capture)
        self._number = 0

    @property
    def lane(self):
        return self.world.lane

    def step(self):
        captured_at = self._number / config.FRAME_RATE
        self._number += 1
        # First all commands that were decided before this picture.
        while self._waiting and self._waiting[0][0] <= captured_at:
            self._decide(*self._waiting.popleft())
        self.now = captured_at
        self.simulator.advance_to(captured_at)
        image, detection = self._look()
        frame = Frame(self._number, image, captured_at, captured_at)
        detection = self._drive.add_objects(frame, detection)[1]
        self._waiting.append((captured_at + config.VIDEO_DELAY + PROCESSING_TIME, detection,
                              captured_at))
        car = self.simulator.state
        self.steps.append(ArStep(
            captured_at, self.world.front, car.speed, self.controller.state,
            self.simulator._command.speed, self.world.objects,
            sum(not self.simulator.track.contains(wheel[np.newaxis])
                for wheel in car.wheel_points())))
        return self.steps[-1]

    def run(self, seconds, until=lambda loop: False):
        """Drive for a time, or until something is true. Returns the loop."""
        end = self._number + round(seconds * config.FRAME_RATE)
        while self._number < end and not until(self):
            self.step()
        return self

    def event_names(self, object_name=None):
        return [event.name for event in self.world.events
                if object_name in (None, event.object_name)]

    def event(self, name):
        """The first event with a name."""
        return next(event for event in self.world.events if event.name == name)

    def to_line(self, thing):
        """How far the front of the car is before the stop line of an object."""
        return self.lane.ahead(self.world.front, thing.distance) - thing.to_line

    def _look(self):
        car = self.simulator.state
        place = (car.position_x, car.position_y, car.heading)
        if (self._reuses_pictures and self._last_view is not None
                and np.allclose(self._last_view[0], place, atol=1e-3)):
            self.simulator.note_scene()
            return self._last_view[1:]
        image = self.simulator.take_picture()
        self._last_view = (place, image, self._detector.detect(image))
        return self._last_view[1:]

    def _decide(self, decided_at, detection, captured_at):
        self.now = decided_at
        self.simulator.send(self._drive.decide(detection, captured_at, decided_at))

    def _keep(self, frame):
        if self.keeps_pictures:
            self.pictures.append(replace(frame))
