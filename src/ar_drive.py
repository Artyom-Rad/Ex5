"""Connects the virtual world with the car, the simulated one or the real one.

    camera -> picture -> draw the objects -> find them again -> controller
        ^                        ^                                     |
        |                   virtual world  <- what the car has seen ---+

The arrow from the world goes only into the picture. The controller tells the world what it saw,
and gets nothing back.

To draw an object at its place, the program has to know where the car is. The simulator knows it.
For the real car the localizer finds it out.
"""

from __future__ import annotations

import queue
import threading
import time
from collections import deque
from dataclasses import dataclass, replace
from typing import Optional

import cv2

import config
from ar_view import draw_objects
from car_model import CAR_FRONT, CarState
from commands import STOP, Command
from controller import Controller
from detection import Detection
from frames import Frame
from localizer import Localizer
from object_detection import ObjectDetector
from simulator import Simulator
from track import Track
from virtual_world import Lane, VirtualWorld, braking_zone


@dataclass(frozen=True)
class Scene:
    """Where everything was when a picture was taken."""

    captured_at: float
    car: CarState
    objects: tuple
    is_place_known: bool = True


class ArSimulator(Simulator):
    """A simulator with a virtual world that remembers the scene of each picture."""

    needs_start = False  # it always knows where the car is
    braking_zone = braking_zone(config.VISION_TIME, config.FRAME_RATE)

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

    def scene_of(self, frame: Frame, _detection: Detection) -> Scene:
        return self.scene_at(frame.captured_at)

    def scene_at(self, captured_at: float) -> Scene:
        """The scene of an earlier picture. The newest one would hide the video delay."""
        with self._scenes_lock:
            return min(self._scenes, key=lambda scene: abs(scene.captured_at - captured_at))


class LocatedCar:
    """The real car with a virtual world. The localizer tells where it is.

    It stands between the pipeline and the link to the car, because the commands say how the car
    moves. The user first has to show on the map where the car stands. If its place is unsure for
    some time, only a new click makes it known again: somebody may have lifted the car.
    """

    braking_zone = braking_zone(config.LOCATED_VISION_TIME, config.LOCATED_FRAME_RATE)

    def __init__(self, localizer: Localizer, link, clock=time.perf_counter,
                 random_seed: int = config.AR_SEED, follows_commands: bool = True,
                 recorded_command: Optional[Command] = None):
        """follows_commands is False in a dry run. The car does not even get them then.

        recorded_command is what the car in a recording probably follows, as soon as it drives.
        """
        self._link = link
        self._clock = clock
        self._localizer = localizer
        self._follows_commands = follows_commands
        self._recorded_command = recorded_command
        self._new_starts = queue.SimpleQueue()  # chosen in the window, for the thread that sees
        self._needs_start = True
        self._sure_pictures = 0  # in a row
        self._unsure_since = None
        self._was_put = False  # the car stands at a new place, and the world must not search it
        self._car = None  # the newest place that was sure
        self._last_command = None
        start = Lane(localizer.track).car_with_front_at(0.0)
        self.world = VirtualWorld(localizer.track, start, clock(), random_seed,
                                  seeing_time=config.LOCATED_SEEING_TIME)
        self._scenes = deque(maxlen=config.AR_SCENES_KEPT)
        self._history = deque(maxlen=config.AR_SCENES_KEPT)  # (time, objects) of the world
        self._lock = threading.Lock()

    @property
    def state(self) -> Optional[CarState]:
        """Where the car probably is, or None before the start is known."""
        return self._car

    @property
    def needs_start(self) -> bool:
        """True if the user has to show where the car stands."""
        return self._needs_start and self._new_starts.empty()

    def start_at(self, distance: float) -> None:
        """The front of the car stands about here, in cm along the lane."""
        self._new_starts.put(distance)

    def send(self, command: Command) -> None:
        self._link.send(command)
        # The link repeats every command many times.
        if command != self._last_command and self._follows_commands:
            self._last_command = command
            self._localizer.add_command(self._clock(), command)

    def stop(self) -> None:
        self._link.stop()

    def scene_of(self, frame: Frame, detection: Detection) -> Scene:
        """Find the car in a new picture, and move the world to the present."""
        while not self._new_starts.empty():
            self._needs_start, self._unsure_since = False, None
            self._localizer.start_at(self._new_starts.get() - CAR_FRONT)
            self._sure_pictures, self._was_put = 0, True
            if self._recorded_command is not None:
                self._localizer.add_command(frame.captured_at, self._recorded_command)
        place = self._localizer.update(detection, frame.captured_at)
        now = self._clock()
        is_sure = self._localizer.is_sure and not self._needs_start
        is_known = self._note_sure(now, is_sure)
        if is_sure:
            self._car = self._localizer.car_at(now)
            if self._was_put:
                self.world.put_car(self._car)
                self._was_put = False
        self._history.append((now, self.world.advance_to(now, self._car if is_sure else None)))
        # Also with an unsure place the objects are drawn, as well as possible.
        scene = Scene(frame.captured_at, place.car if place else CarState(0.0, 0.0, 0.0),
                      self._objects_at(frame.captured_at) if place else (), is_known)
        with self._lock:
            self._scenes.append(scene)
        return scene

    def _note_sure(self, now: float, is_sure: bool) -> bool:
        """Count the sure pictures. Returns whether the place is known, so that the car may drive."""
        was_known = self._sure_pictures >= config.PLACE_SURE_PICTURES
        self._sure_pictures = self._sure_pictures + 1 if is_sure else 0
        is_known = self._sure_pictures >= config.PLACE_SURE_PICTURES
        if is_known != was_known:
            self.world.note_place("place found" if is_known else "place lost")
        if is_sure:
            self._unsure_since = None
        elif self._unsure_since is None:
            self._unsure_since = now
        elif now - self._unsure_since > config.PLACE_LOST_TIME and not self._needs_start:
            self._needs_start = True
            if self._recorded_command is not None:
                self._localizer.add_command(now, STOP)  # the video waits for the user
        return is_known

    def scene_at(self, captured_at: float) -> Scene:
        with self._lock:
            return min(self._scenes, key=lambda scene: abs(scene.captured_at - captured_at))

    def _objects_at(self, moment: float) -> tuple:
        """The objects as they were at an earlier time, or the video delay would be hidden."""
        return next((objects for then, objects in reversed(self._history) if then <= moment), ())


class ArDrive:
    """The two places where the pipeline of a normal drive is extended."""

    def __init__(self, car, controller: Controller, record=lambda frame: None):
        """car is an ArSimulator or a LocatedCar. record(frame) gets every augmented picture."""
        self._car = car
        self._controller = controller
        self._record = record
        self._object_detector = ObjectDetector()

    def add_objects(self, frame: Frame, detection: Detection) -> tuple:
        """The frame with the objects in its picture, and the detection with what was found.

        The lines were already searched in the original picture, so that the stripes of a
        crosswalk can never be taken for lines of the track.
        """
        scene = self._car.scene_of(frame, detection)
        if frame.image.shape[1] > config.FRAME_WIDTH:
            # The camera of the real car sends larger pictures. Drawing on them takes too long.
            size = (config.FRAME_WIDTH, config.FRAME_HEIGHT)
            frame = replace(frame, image=cv2.resize(frame.image, size,
                                                    interpolation=cv2.INTER_AREA))
        seen = replace(frame, image=draw_objects(frame.image, scene.car, scene.objects))
        self._record(seen)
        return seen, replace(detection, objects=self._object_detector.detect(seen.image),
                             is_place_known=scene.is_place_known)

    def decide(self, detection: Detection, captured_at: float, now: float) -> Command:
        """The command of the controller, unchanged. The world hears what the car has seen."""
        command = self._controller.decide(detection, captured_at, now)
        scene = self._car.scene_at(captured_at)
        if not scene.is_place_known:
            return command  # nobody knows what the car has seen there
        for kind, place in self._controller.traffic.newly_seen:
            self._car.world.note_seen(kind, scene.car.to_board([place])[0])
        for decision in self._controller.traffic.decisions:
            self._car.world.note_decision(decision.name,
                                          scene.car.to_board([decision.place])[0])
        return command
