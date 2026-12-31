"""The simulated car in the role of the real one: the program has to find out where it is."""

import numpy as np

import config
from ar_drive import ArDrive, LocatedCar
from ar_loop import PROCESSING_TIME, ArLoop, ArStep
from frames import Frame
from localizer import Localizer


class LocatedLoop(ArLoop):
    """Like ArLoop, but the objects are drawn where the localizer believes that the car is.

    A picture is handled only after the video delay, because the program does not know anything
    about it before. The true world of the simulator stays empty and only follows the car.
    """

    def __init__(self, board="white", start_distance=0.0, seed=1):
        super().__init__(board, start_distance, seed)
        self.true_world = self.simulator.world
        self.car = LocatedCar(Localizer(self.simulator.track, seed), self.simulator,
                              lambda: self.now, seed)
        self.world = self.car.world
        self.errors = []  # of the place in cm, for each picture in which it was known
        self._drive = ArDrive(self.car, self.controller, self._keep)
        self._on_the_way = []  # (time of arrival, frame, true place of the car)

    def step(self):
        captured_at = self._number / config.FRAME_RATE
        self._number += 1
        self._handle_until(captured_at)
        self.now = captured_at
        self.simulator.advance_to(captured_at)
        frame = Frame(self._number, self.simulator.take_picture(), captured_at, captured_at)
        car = self.simulator.state
        self._on_the_way.append((captured_at + config.VIDEO_DELAY, frame, car))
        self.steps.append(ArStep(
            captured_at, self.true_world.front, car.speed, self.controller.state,
            self.simulator._command.speed, self.world.objects,
            sum(not self.simulator.track.contains(wheel[np.newaxis])
                for wheel in car.wheel_points())))
        return self.steps[-1]

    def to_line(self, thing):
        """With the true place of the car, not with the believed one."""
        return self.lane.ahead(self.true_world.front, thing.distance) - thing.to_line

    def _handle_until(self, moment):
        while self._on_the_way and self._on_the_way[0][0] + PROCESSING_TIME <= moment:
            arrived_at, frame, true = self._on_the_way.pop(0)
            self.now = arrived_at
            detection = self._drive.add_objects(frame, self._detector.detect(frame.image))[1]
            if detection.is_place_known:
                place = self.car.scene_at(frame.captured_at).car
                self.errors.append(float(np.hypot(place.position_x - true.position_x,
                                                  place.position_y - true.position_y)))
            self.now = arrived_at + PROCESSING_TIME
            self.car.send(self._drive.decide(detection, frame.captured_at, self.now))
