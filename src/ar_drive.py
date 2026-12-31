"""Connects the virtual world with the simulated car.

    simulator -> picture -> draw the objects -> find them again -> controller
        ^                        ^                                     |
        |                   virtual world  <- what the car has seen ---+

The arrow from the world goes only into the picture. The controller tells the world what it saw,
and gets nothing back.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass, replace

import config
from ar_view import draw_objects
from car_model import CarState
from commands import Command
from controller import Controller
from detection import Detection
from frames import Frame
from object_detection import ObjectDetector
from simulator import Simulator
from track import Track
from virtual_world import VirtualWorld


@dataclass(frozen=True)
class Scene:
    """Where everything was when a picture was taken."""

    captured_at: float
    car: CarState
    objects: tuple


class ArSimulator(Simulator):
    """A simulator with a virtual world that remembers the scene of each picture."""

    def __init__(self, track: Track, start_distance: float = 0.0, clock=time.perf_counter,
                 random_seed: int = config.AR_SEED):
        super().__init__(track, start_distance, clock)
        self.world = VirtualWorld(track, self.state, self._time, random_seed)
        self._scenes = deque(maxlen=config.AR_SCENES_KEPT)
        self._scenes_lock = threading.Lock()

    def take_picture(self):
        """The picture without the objects. They are drawn in when it arrives."""
        self.note_scene()
        return super().take_picture()

    def note_scene(self) -> None:
        """Move the world to the time of the simulator, and remember how it looks."""
        objects = self.world.advance_to(self._time, self.state)
        with self._scenes_lock:
            self._scenes.append(Scene(self._time, self.state, objects))

    def scene_at(self, captured_at: float) -> Scene:
        """The scene of an earlier picture. The newest one would hide the video delay."""
        with self._scenes_lock:
            return min(self._scenes, key=lambda scene: abs(scene.captured_at - captured_at))


class ArDrive:
    """The two places where the pipeline of a normal drive is extended."""

    def __init__(self, simulator: ArSimulator, controller: Controller,
                 record=lambda frame: None):
        """record(frame) gets every augmented picture."""
        self._simulator = simulator
        self._controller = controller
        self._record = record
        self._object_detector = ObjectDetector()

    def add_objects(self, frame: Frame, detection: Detection) -> tuple:
        """The frame with the objects in its picture, and the detection with what was found.

        The lines were already searched in the original picture, so that the stripes of a
        crosswalk can never be taken for lines of the track.
        """
        scene = self._simulator.scene_at(frame.captured_at)
        seen = replace(frame, image=draw_objects(frame.image, scene.car, scene.objects))
        self._record(seen)
        return seen, replace(detection, objects=self._object_detector.detect(seen.image))

    def decide(self, detection: Detection, captured_at: float, now: float) -> Command:
        """The command of the controller, unchanged. The world hears what the car has seen."""
        command = self._controller.decide(detection, captured_at, now)
        car = self._simulator.scene_at(captured_at).car
        for kind, place in self._controller.traffic.newly_seen:
            self._simulator.world.note_seen(kind, car.to_board([place])[0])
        for decision in self._controller.traffic.decisions:
            self._simulator.world.note_decision(decision.name, car.to_board([decision.place])[0])
        return command
