"""The virtual traffic lights, crosswalks and pedestrians on the board.

The world listens to the car: a light changes after the car has seen it, and people walk after
that. The other direction does not exist. The car learns about an object only from the pixels of
the augmented picture, so the modules that see and decide must never import this one.

Objects are never changed. A new state replaces the old object, so whoever holds the
objects of an earlier moment still has them as they were.
"""

from __future__ import annotations

import itertools
import math
import threading
from dataclasses import dataclass, replace
from enum import Enum
from typing import Optional

import numpy as np

import config
from camera_model import CameraModel
from car_model import CAR_FRONT, CAR_REAR, CarState, real_speed
from object_detection import LightColor, ObjectKind
from track import Track

SAME_PLACE = 1e-6  # cm, for errors of floating point numbers


# --- The lane -------------------------------------------------------------------

@dataclass(frozen=True)
class LanePlace:
    """The lane at one distance along the dashed line, on the board in cm."""

    middle: np.ndarray
    heading: float  # driving direction in radians
    left_width: float  # from the dashed line to each border
    right_width: float

    def point(self, ahead: float, right: float) -> np.ndarray:
        """A board point that lies beside this place."""
        cosine, sine = math.cos(self.heading), math.sin(self.heading)
        return self.middle + (ahead * cosine - right * sine, ahead * sine + right * cosine)

    def points(self, offsets: np.ndarray) -> np.ndarray:
        """The same for many (ahead, right) rows at once, which is faster."""
        cosine, sine = math.cos(self.heading), math.sin(self.heading)
        return self.middle + offsets @ np.array([[cosine, sine], [-sine, cosine]])

    def edge(self, side: int, beside: float = 0.0) -> float:
        """How far a border is to the right. side is -1 for the left one and 1 for the right."""
        return side * ((self.right_width if side > 0 else self.left_width) + beside)


class Lane:
    """The lane of a board, measured once at many places."""

    def __init__(self, track: Track):
        self.length = track.lap_length
        count = round(self.length / config.LANE_SAMPLE_STEP)
        self._distances = np.linspace(0.0, self.length, count + 1)
        self._middles = track.points_at(self._distances)
        half = config.LANE_DIRECTION_LENGTH / 2
        steps = track.points_at(self._distances + half) - track.points_at(self._distances - half)
        self._headings = np.unwrap(np.arctan2(steps[:, 1], steps[:, 0]))
        borders = [_closed(track.inner_border), _closed(track.outer_border)]
        to_right = np.column_stack([-np.sin(self._headings), np.cos(self._headings)])
        self._widths = {
            side: np.array([_distance_to_border(middle, side * direction, borders)
                            for middle, direction in zip(self._middles, to_right)])
            for side in (-1, 1)}

    def at(self, distance: float) -> LanePlace:
        wrapped = distance % self.length
        middle = [np.interp(wrapped, self._distances, self._middles[:, axis]) for axis in (0, 1)]
        heading, left, right = (float(np.interp(wrapped, self._distances, values))
                                for values in (self._headings, self._widths[-1], self._widths[1]))
        return LanePlace(np.array(middle), heading, left, right)

    def ahead(self, start: float, end: float) -> float:
        """How far end is ahead of start on the shorter way around the lap. Negative is behind."""
        half = self.length / 2
        return (end - start + half) % self.length - half

    def distance_of(self, point, near: Optional[float] = None, reach: float = 25.0) -> float:
        """The distance along the lane of the place that is nearest to a board point.

        near limits the search to a part of the lane, because a car that is a little outside can
        be closer to a neighboring part.
        """
        gaps = np.linalg.norm(self._middles - point, axis=1)
        if near is not None:
            half = self.length / 2
            away = np.abs((self._distances - near + half) % self.length - half)
            gaps = np.where(away <= reach, gaps, np.inf)
        index = int(np.argmin(gaps))
        cosine, sine = math.cos(self._headings[index]), math.sin(self._headings[index])
        offset = np.asarray(point) - self._middles[index]
        # Between two samples, but never farther than the next one.
        rest = min(max(offset[0] * cosine + offset[1] * sine, -config.LANE_SAMPLE_STEP),
                   config.LANE_SAMPLE_STEP)
        return float((self._distances[index] + rest) % self.length)

    def car_with_front_at(self, distance: float) -> CarState:
        """A car that stands on the dashed line."""
        rear, front = self.at(distance - CAR_FRONT).middle, self.at(distance).middle
        return CarState(*rear.tolist(), math.atan2(front[1] - rear[1], front[0] - rear[0]))


def _closed(border: np.ndarray) -> np.ndarray:
    return np.vstack([border, border[:1]])


def _distance_to_border(start: np.ndarray, direction: np.ndarray, borders: list) -> float:
    """The distance from a point to the first border in one direction."""
    nearest = math.inf
    for border in borders:
        ends = border - start
        along, aside = ends @ direction, ends @ (-direction[1], direction[0])
        before, after = aside[:-1], aside[1:]
        crosses = (before <= 0) != (after <= 0)
        share = before[crosses] / (before[crosses] - after[crosses])
        hits = along[:-1][crosses] + share * (along[1:][crosses] - along[:-1][crosses])
        nearest = min(nearest, hits[hits > 0].min(initial=math.inf))
    if not math.isfinite(nearest):
        raise ValueError(f"No border beside the dashed line at {start}")
    return nearest


# --- Objects --------------------------------------------------------------------

class Sides(Enum):
    """Where the poles of a light stand. The values are factors for left and right."""

    LEFT = (-1,)
    RIGHT = (1,)
    BOTH = (-1, 1)


class Fault(Enum):
    NONE = "none"
    STUCK_GREEN = "stuck on green"
    STUCK_YELLOW = "stuck on yellow"
    STUCK_RED = "stuck on red"
    OFF = "switched off"
    NO_YELLOW = "no yellow"


class Phase(Enum):
    GREEN_UNSEEN = "green until the car sees it"
    GREEN_SEEN = "green for a moment"
    YELLOW = "yellow"
    RED = "red"
    RED_UNTIL_STOP = "red until the car stands"
    RED_YELLOW = "red and yellow"
    GREEN = "green until the car has passed"


class Leaving(Enum):
    """When a crosswalk with its people disappears."""

    STAY = "stay"
    AFTER_PASSING = "after passing"
    AFTER_TIME = "after some time"


SHOWN_COLORS = {
    Phase.GREEN_UNSEEN: LightColor.GREEN, Phase.GREEN_SEEN: LightColor.GREEN,
    Phase.YELLOW: LightColor.YELLOW, Phase.RED: LightColor.RED,
    Phase.RED_UNTIL_STOP: LightColor.RED, Phase.RED_YELLOW: LightColor.RED_YELLOW,
    Phase.GREEN: LightColor.GREEN,
}
STUCK_COLORS = {
    Fault.STUCK_GREEN: LightColor.GREEN, Fault.STUCK_YELLOW: LightColor.YELLOW,
    Fault.STUCK_RED: LightColor.RED, Fault.OFF: LightColor.OFF,
}
NEXT_PHASES = {Phase.GREEN_SEEN: Phase.YELLOW, Phase.YELLOW: Phase.RED,
               Phase.RED: Phase.RED_YELLOW, Phase.RED_YELLOW: Phase.GREEN}
PHASE_TIMES = {Phase.YELLOW: config.YELLOW_TIME, Phase.RED: config.RED_TIME,
               Phase.RED_YELLOW: config.RED_YELLOW_TIME}


@dataclass(frozen=True)
class VirtualObject:
    """What lights and crosswalks have in common. The world fills in number and places."""

    distance: float = 0.0  # along the lane, in cm
    number: int = 0
    place: Optional[LanePlace] = None
    line_place: Optional[LanePlace] = None  # of the stop line
    was_ahead: bool = False  # the car has not passed it since it came toward it
    is_overdue: bool = False  # the car has passed it, and still it did not disappear
    seen_at: Optional[float] = None  # when the car saw it first, since it was placed or moved

    @property
    def name(self) -> str:
        return f"{self.kind.value} {self.number}"


@dataclass(frozen=True)
class TrafficLight(VirtualObject):
    """One light, or a pair that has one state."""

    starts_green: bool = True
    sides: Sides = Sides.BOTH
    fault: Fault = Fault.NONE
    phase: Phase = Phase.GREEN_UNSEEN
    phase_ends: float = math.inf

    kind = ObjectKind.LIGHT
    to_line = config.LIGHT_STOP_DISTANCE  # from the stop line to the distance of the object
    to_end = 0.0  # from there to the last point that the car has to pass

    @property
    def color(self) -> LightColor:
        return STUCK_COLORS.get(self.fault, SHOWN_COLORS[self.phase])

    @property
    def is_stuck(self) -> bool:
        return self.fault in STUCK_COLORS

    def feet(self) -> list:
        """The board points of the poles."""
        return [self.place.point(0.0, self.place.edge(side, config.LIGHT_BESIDE_BORDER))
                for side in self.sides.value]

    def is_time_over(self, _now: float) -> bool:
        return False

    def after_passing(self) -> Optional["TrafficLight"]:
        """What is left when the car has passed. A stuck light stays until it is repaired."""
        return replace(self, is_overdue=True) if self.is_stuck else None

    def restarted(self) -> "TrafficLight":
        """The same light in its start state, for a new approach of the car."""
        return replace(self, phase=_first_phase(self.starts_green), phase_ends=math.inf,
                       was_ahead=False, is_overdue=False, seen_at=None)


@dataclass(frozen=True)
class Person:
    side: int  # where he starts, -1 is left and 1 is right
    ahead: float = 0.0  # from the middle of the crosswalk, so that people do not cover each other
    walked: float = 0.0
    is_walking: bool = False


@dataclass(frozen=True)
class Crosswalk(VirtualObject):
    people: tuple = ()  # who has not arrived yet, in the order in which they walk
    group: tuple = ()  # everybody, as they stood at the beginning
    walks_together: bool = True
    leaving: Leaving = Leaving.AFTER_PASSING

    kind = ObjectKind.CROSSWALK
    to_line = config.CROSSWALK_DEPTH / 2 + config.CROSSWALK_STOP_DISTANCE
    to_end = config.CROSSWALK_DEPTH / 2

    @property
    def way(self) -> float:
        """How far a person walks to the other side."""
        return (self.place.left_width + self.place.right_width
                + 2 * config.PERSON_BESIDE_BORDER)

    def foot_of(self, person: Person) -> np.ndarray:
        start = self.place.edge(person.side, config.PERSON_BESIDE_BORDER)
        return self.place.point(person.ahead, start - person.side * person.walked)

    def is_time_over(self, now: float) -> bool:
        return (self.leaving is Leaving.AFTER_TIME and self.seen_at is not None
                and now >= self.seen_at + config.DISAPPEAR_AFTER)

    def after_passing(self) -> Optional["Crosswalk"]:
        """What is left when the car has passed. If it stays, its people wait there again."""
        if self.leaving is Leaving.STAY:
            return self.restarted()
        return self if self.leaving is Leaving.AFTER_TIME else None

    def restarted(self) -> "Crosswalk":
        return replace(self, people=self.group, was_ahead=False, is_overdue=False, seen_at=None)


def _first_phase(starts_green: bool) -> Phase:
    return Phase.GREEN_UNSEEN if starts_green else Phase.RED_UNTIL_STOP


def new_light(starts_green: bool, sides: Sides = Sides.BOTH) -> TrafficLight:
    return TrafficLight(starts_green=starts_green, sides=sides, phase=_first_phase(starts_green))


def new_crosswalk(left: int = 0, right: int = 0, walks_together: bool = True) -> Crosswalk:
    """A crosswalk with people who wait on each side, in the order in which they will walk."""
    waiting = {-1: left, 1: right}
    side = 1 if right > left else -1  # the side with more people begins
    order = []
    while any(waiting.values()):
        if not waiting[side]:
            side = -side
        waiting[side] -= 1
        order.append(side)
        side = -side
    room = config.CROSSWALK_DEPTH / max(1, len(order))
    group = tuple(Person(side, (index + 0.5) * room - config.CROSSWALK_DEPTH / 2)
                  for index, side in enumerate(order))
    return Crosswalk(people=group, group=group, walks_together=walks_together)


# --- Placing --------------------------------------------------------------------

class Verdict(Enum):
    ALLOWED = "allowed"
    LATE = "late"  # allowed, but the car may not be able to stop
    REFUSED = "refused"


@dataclass(frozen=True)
class Check:
    """Whether an object may stand at a place."""

    verdict: Verdict
    reason: str = ""
    is_hidden: bool = False  # the car sees the light only late
    is_rushed: bool = False  # the car may pass the green light before it can stop at yellow

    @property
    def is_allowed(self) -> bool:
        return self.verdict is not Verdict.REFUSED


def braking_zone(vision_time: float, frame_rate: float) -> float:
    """How far before the car a stop line comes too late, in cm.

    The car needs some frames to believe what it sees, the picture and the command are on
    their way for some time, and then the car has to brake.
    """
    speed = real_speed(config.STRAIGHT_SPEED)
    waiting = (config.VIDEO_DELAY + vision_time + config.COMMAND_DELAY
               + config.OBJECT_FRAMES_MIN / frame_rate)
    return speed * (waiting + config.SLOW_DOWN_TIME)


def changing_distance(seeing_time: float) -> float:
    """How far before its stop line the car has to see a green light, in cm.

    The light changes only after the car has seen it, and then the car has to see the yellow lamp
    and brake. From closer the car may pass the line while the light is still green.
    """
    longest_green = config.GREEN_AFTER_SEEN[1]
    return (real_speed(config.STRAIGHT_SPEED) * (2 * seeing_time + longest_green
                                                 + config.COMMAND_DELAY + config.SLOW_DOWN_TIME)
            + config.TRAFFIC_STOP_ERROR)


def is_light_visible(car: CarState, foot: np.ndarray, heading: float,
                     camera_model: CameraModel) -> bool:
    """True if the camera sees the whole front of one light."""
    lens = car.to_board([(camera_model.forward, 0.0)])[0]
    direction = (foot - lens) / np.linalg.norm(foot - lens)
    if direction @ (math.cos(heading), math.sin(heading)) < config.LIGHT_FACE_MIN:
        return False
    half = config.LIGHT_HEAD_WIDTH / 2
    sideways = np.array([-math.sin(heading), math.cos(heading)]) * half
    bottom = config.LIGHT_HEIGHT - config.LIGHT_HEAD_HEIGHT
    corners = [(foot, 0.0)] + [(foot + side * sideways, up) for side in (-1, 1)
                               for up in (bottom, config.LIGHT_HEIGHT)]
    on_ground = car.to_car([point for point, _up in corners])
    pixels = camera_model.pixels_of_points(
        np.column_stack([on_ground, [up for _point, up in corners]]),
        config.FRAME_WIDTH, config.FRAME_HEIGHT)
    margin = config.OBJECT_PICTURE_MARGIN
    return bool((on_ground[:, 0] > camera_model.forward).all() and (pixels >= margin).all()
                and (pixels < np.array([config.FRAME_WIDTH, config.FRAME_HEIGHT]) - margin).all())


# --- The world --------------------------------------------------------------------

@dataclass(frozen=True)
class Event:
    """One line of events.csv."""

    moment: float
    name: str
    object_name: str
    distance: Optional[float]  # from the front of the car to the stop line, in cm


class VirtualWorld:
    """All virtual objects. The window and the threads of the drive share it."""

    def __init__(self, track: Track, car: CarState, now: float = 0.0,
                 random_seed: int = config.AR_SEED, camera_model: CameraModel = CameraModel(),
                 seeing_time: float = config.SEEING_TIME):
        self.track = track
        self.lane = Lane(track)
        self.events = []
        self._objects = {}  # by number
        self._numbers = itertools.count(1)
        self._random = np.random.default_rng(random_seed)
        self._camera_model = camera_model
        self._changing_distance = changing_distance(seeing_time)
        self._time = now
        self._front = self.lane.distance_of(car.to_board([(CAR_FRONT, 0.0)])[0])
        self._rear = self.lane.distance_of(car.to_board([(CAR_REAR, 0.0)])[0])
        self._slow_since = -math.inf  # the car stands before the drive begins
        self._stands = True
        self._is_placed = False  # no light changes before the car was somewhere
        self._lock = threading.RLock()

    # What the window and the picture need

    @property
    def objects(self) -> tuple:
        """All objects as they are now. The tuple never changes afterwards."""
        with self._lock:
            return tuple(self._objects.values())

    @property
    def front(self) -> float:
        """How far along the lane the front of the car is."""
        with self._lock:
            return self._front

    def find(self, number: int):
        """The object with a number, or None if it is gone."""
        with self._lock:
            return self._objects.get(number)

    # What the user does

    def preview(self, wanted: VirtualObject, distance: float,
                moving: Optional[int] = None) -> tuple:
        """The object as it would stand there, and whether it may. Changes nothing.

        moving is the number of the object that is being dragged. Its old place is free.
        """
        with self._lock:
            others = [other for other in self._objects.values() if other.number != moving]
            distance, host = self._settle(wanted, distance % self.lane.length, others)
            placed = replace(wanted, distance=distance, place=self.lane.at(distance),
                             line_place=self.lane.at(distance - wanted.to_line))
            if host is not None:
                return placed, Check(Verdict.ALLOWED)
            return placed, self._check(placed, others)

    def place(self, wanted: VirtualObject, distance: float) -> Check:
        """Add an object, or change nothing if it is refused there."""
        with self._lock:
            placed, check = self.preview(wanted, distance)
            if not check.is_allowed:
                self._note("refused", wanted.kind.value, placed)
                return check
            _distance, host = self._settle(wanted, distance % self.lane.length,
                                           list(self._objects.values()))
            number = next(self._numbers) if host is None else host.number
            if host is not None:  # the people join a crosswalk that is already there
                placed = replace(host, people=wanted.people, group=wanted.group,
                                 walks_together=wanted.walks_together, seen_at=None)
            self._objects[number] = replace(placed, number=number)
            self._note("placed", self._objects[number].name, placed)
            return check

    def move(self, number: int, distance: float) -> Check:
        """Move an object and start it again. A refused move changes nothing."""
        with self._lock:
            known = self._objects.get(number)
            if known is None:
                return Check(Verdict.REFUSED, "the object is gone")
            placed, check = self.preview(known, distance, moving=number)
            if check.is_allowed:
                self._objects[number] = placed.restarted()
            self._note("moved" if check.is_allowed else "refused", known.name, placed)
            return check

    def delete(self, number: int) -> bool:
        """False if the object was already gone, such as after a double click."""
        with self._lock:
            known = self._objects.pop(number, None)
            if known is not None:
                self._note("deleted", known.name, known)
            return known is not None

    def delete_all(self) -> None:
        with self._lock:
            for number in list(self._objects):
                self.delete(number)

    def set_fault(self, number: int, fault: Fault) -> None:
        """Break a light, or repair it with Fault.NONE."""
        with self._lock:
            known = self._objects.get(number)
            if known is None or known.fault is fault:
                return
            changed = replace(known, fault=fault)
            if known.is_stuck:
                # It goes on with the color that it showed. A red one then waits until the car
                # stands, so it never turns green for a car that is still coming.
                changed = replace(changed, phase_ends=math.inf, is_overdue=False, seen_at=None,
                                  phase=_first_phase(known.color is LightColor.GREEN))
            self._change_light(known, changed)

    def set_leaving(self, number: int, leaving: Leaving) -> None:
        with self._lock:
            known = self._objects.get(number)
            if known is not None:
                self._objects[number] = replace(known, leaving=leaving)

    # What the car does

    def advance_to(self, now: float, car: Optional[CarState]) -> tuple:
        """Move the world to a time at which the car is at this place. Returns the objects.

        Without a place only the time goes on: nothing is passed, and no light sees a car stop.
        """
        with self._lock:
            duration, self._time = now - self._time, now
            if car is not None:
                self._follow_car(car)
            else:
                self._is_placed = False
            for known in list(self._objects.values()):
                if known.kind is ObjectKind.LIGHT:
                    self._advance_light(known)
                else:
                    self._advance_people(known, duration)
                self._remove_if_done(known.number)
            return self.objects

    def put_car(self, car: CarState) -> None:
        """The car was put somewhere else, so it has passed nothing on the way there."""
        with self._lock:
            self._front, self._rear = (self.lane.distance_of(end) for end in car.to_board(
                [(CAR_FRONT, 0.0), (CAR_REAR, 0.0)]))
            self._objects = {number: replace(known, was_ahead=False)
                             for number, known in self._objects.items()}

    def note_seen(self, kind: ObjectKind, point: np.ndarray) -> None:
        """The car believes that it sees an object of this kind at a board point."""
        with self._lock:
            seen = self._nearest(kind, point)
            if seen is None or seen.seen_at is not None:
                return
            if seen.kind is ObjectKind.LIGHT:
                changed = replace(seen, seen_at=self._time)
                if seen.phase is Phase.GREEN_UNSEEN:
                    delay = float(self._random.uniform(*config.GREEN_AFTER_SEEN))
                    changed = replace(changed, phase=Phase.GREEN_SEEN,
                                      phase_ends=self._time + delay)
            else:
                # People walk only if the car saw them, and not only their crosswalk.
                if seen.people and kind is not ObjectKind.PERSON:
                    return
                changed = replace(seen, seen_at=self._time)
            self._objects[seen.number] = changed
            self._note("detected", seen.name, seen)

    def note_place(self, name: str) -> None:
        """Log that the place of the car was lost or found."""
        with self._lock:
            self._note(name, "", None)

    def note_decision(self, name: str, point: np.ndarray) -> None:
        """Log something that the car decided about a light, such as "too late"."""
        with self._lock:
            light = self._nearest(ObjectKind.LIGHT, point)
            self._note(name, light.name if light else "", light)

    # Inside

    def _settle(self, wanted: VirtualObject, distance: float, others: list) -> tuple:
        """Where an object goes that is held at a distance, and the crosswalk it would join."""
        for other in others:
            if (wanted.kind is ObjectKind.CROSSWALK and wanted.people
                    and other.kind is ObjectKind.CROSSWALK and not other.people
                    and not wanted.number
                    and abs(self.lane.ahead(other.distance, distance)) <= other.to_end):
                return other.distance, other
        for other in others:
            if wanted.kind is not other.kind:
                shared = other.distance + wanted.to_line - other.to_line  # one stop line for both
                if abs(self.lane.ahead(shared, distance)) <= config.GROUP_SNAP:
                    return shared % self.lane.length, None
        return distance, None

    def _check(self, placed: VirtualObject, others: list) -> Check:
        for other in others:
            gap = self.lane.ahead(other.distance, placed.distance)
            if placed.kind is other.kind is ObjectKind.LIGHT:
                if abs(gap) < config.LIGHT_GAP_MIN - SAME_PLACE:
                    return Check(Verdict.REFUSED, "too close to another light")
            elif self._overlaps(placed, other):
                return Check(Verdict.REFUSED, "another object is there")
        to_line = self._to_line(placed)
        is_late = -placed.to_line <= to_line < 0
        if placed.kind is ObjectKind.CROSSWALK:
            return Check(Verdict.LATE if is_late else Verdict.ALLOWED)
        if not self._sees_light(placed, placed.to_line):
            return Check(Verdict.REFUSED, "the car could not see it from the stop line")
        is_hidden = not self._sees_light(placed, config.LIGHT_SEEN_FROM)
        is_rushed = placed.starts_green and not placed.is_stuck and (
            -placed.to_line <= to_line < self._changing_distance
            or not self._sees_light(placed, placed.to_line + self._changing_distance))
        return Check(Verdict.LATE if is_late or is_hidden or is_rushed else Verdict.ALLOWED,
                     "the car may pass it before it changes" if is_rushed else "",
                     is_hidden, is_rushed)

    def _to_line(self, thing: VirtualObject) -> float:
        """How far the front of the car is before the stop line of an object."""
        return self.lane.ahead(self._front, thing.distance) - thing.to_line

    def _overlaps(self, first: VirtualObject, second: VirtualObject) -> bool:
        """True if the parts from the stop line to the end meet, without one shared line."""
        if first.kind is not second.kind:
            lines = self.lane.ahead(second.distance - second.to_line,
                                    first.distance - first.to_line)
            if abs(lines) < SAME_PLACE:
                return False
        gap = self.lane.ahead(second.distance, first.distance)
        return gap - first.to_line < second.to_end and gap + first.to_end > -second.to_line

    def _sees_light(self, light: TrafficLight, before: float) -> bool:
        """True if a car whose front is this far before a light sees one of its poles."""
        car = self.lane.car_with_front_at(light.distance - before)
        return any(is_light_visible(car, foot, light.place.heading, self._camera_model)
                   for foot in light.feet())

    def _follow_car(self, car: CarState) -> None:
        front, rear = car.to_board([(CAR_FRONT, 0.0), (CAR_REAR, 0.0)])
        self._front = self.lane.distance_of(front, near=self._front)
        self._rear = self.lane.distance_of(rear, near=self._rear)
        if car.speed >= config.STANDING_SPEED:
            self._slow_since = None
        elif self._slow_since is None:
            self._slow_since = self._time
        self._is_placed = True
        stands = (self._slow_since is not None
                  and self._time - self._slow_since >= config.STANDING_TIME)
        if stands != self._stands:
            self._stands = stands
            # The car can also stand for another reason, such as old pictures. Then no object is
            # close, and the event has no name.
            close = next((known for known in self._objects.values()
                          if -known.to_line <= self._to_line(known) <= config.STANDING_DISTANCE),
                         None)
            self._note("stopped" if stands else "started", close.name if close else "", close)

    def _advance_light(self, light: TrafficLight) -> None:
        if light.is_stuck:
            return
        changed = light
        to_line = self._to_line(light)
        if (light.phase is Phase.RED_UNTIL_STOP and self._stands and self._is_placed
                and -light.to_line < to_line <= config.STANDING_DISTANCE):
            changed = replace(light, phase=Phase.RED, phase_ends=self._time + config.RED_TIME)
        while changed.phase_ends <= self._time:
            phase = NEXT_PHASES[changed.phase]
            if phase is Phase.YELLOW and changed.fault is Fault.NO_YELLOW:
                phase = Phase.RED
            changed = replace(changed, phase=phase,
                              phase_ends=changed.phase_ends + PHASE_TIMES.get(phase, math.inf))
        if changed is not light:
            self._change_light(light, changed)

    def _change_light(self, light: TrafficLight, changed: TrafficLight) -> None:
        self._objects[light.number] = changed
        if changed.color is not light.color:
            self._note(f"color {changed.color.value}", light.name, changed)

    def _advance_people(self, crosswalk: Crosswalk, duration: float) -> None:
        if not crosswalk.people or crosswalk.seen_at is None:
            return
        people = [replace(person, walked=person.walked + config.PERSON_SPEED * duration)
                  if person.is_walking else person for person in crosswalk.people]
        # Who has arrived is gone at once, or he would look like someone who waits.
        people = [person for person in people if person.walked < crosswalk.way]
        if crosswalk.walks_together:
            people = [replace(person, is_walking=True) for person in people]
        elif people:
            people[0] = replace(people[0], is_walking=True)
        self._objects[crosswalk.number] = replace(crosswalk, people=tuple(people))

    def _remove_if_done(self, number: int) -> None:
        """Note when the car passes an object, and remove what has to disappear."""
        known = self._objects[number]
        ahead = self.lane.ahead(self._rear, known.distance + known.to_end)
        if known.is_time_over(self._time):
            self._disappear(known)
        elif ahead > 0:
            if not known.was_ahead:
                self._objects[number] = replace(known, was_ahead=True)
        elif known.was_ahead and ahead > -self.lane.length / 4:  # and not just half a lap away
            self._note("passed", known.name, known)
            passed = known.after_passing()
            if passed is None:
                self._disappear(known)
            else:
                self._objects[number] = replace(passed, was_ahead=False)

    def _disappear(self, known: VirtualObject) -> None:
        del self._objects[known.number]
        self._note("disappeared", known.name, known)

    def _nearest(self, kind: ObjectKind, point: np.ndarray) -> Optional[VirtualObject]:
        """The object that stands where the car sees one of this kind."""
        gaps = {}
        for known in self._objects.values():
            if known.kind is ObjectKind.LIGHT:
                places = known.feet() if kind is ObjectKind.LIGHT else []
            elif kind is ObjectKind.PERSON:
                places = [known.foot_of(person) for person in known.people]
            else:
                places = [known.place.middle] if kind is ObjectKind.CROSSWALK else []
            for place in places:
                gap = math.dist(place, point)
                gaps[known.number] = min(gap, gaps.get(known.number, math.inf))
        number = min(gaps, key=gaps.get, default=None)
        # Two crosswalks are at least 11 cm apart, and the car measures more exactly than this.
        is_there = number is not None and gaps[number] <= config.CROSSWALK_DEPTH
        return self._objects[number] if is_there else None

    def _note(self, name: str, object_name: str, known: Optional[VirtualObject]) -> None:
        distance = None if known is None else self._to_line(known)
        self.events.append(Event(self._time, name, object_name, distance))
