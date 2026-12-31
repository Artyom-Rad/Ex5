"""Decides from the seen objects if the car has to stop.

Objects are remembered where the car saw them, in the coordinates of the estimated motion, as the
local map does with the lines. So their distance is known at the time when a command takes effect,
and also after they have left the picture.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

import config
from camera_model import CameraModel
from car_model import CAR_FRONT, CAR_REAR, CarState
from object_detection import LightColor, ObjectKind, SeenObject

# If the two lights of a pair show different colors, the first one in this list counts.
STRICTEST_FIRST = (LightColor.RED, LightColor.OFF, LightColor.RED_YELLOW, LightColor.YELLOW,
                   LightColor.GREEN)
HEIGHTS = {ObjectKind.LIGHT: config.LIGHT_HEIGHT, ObjectKind.PERSON: config.PERSON_HEIGHT}
WIDTHS = {ObjectKind.LIGHT: config.LIGHT_HEAD_WIDTH, ObjectKind.PERSON: config.PERSON_WIDTH}


@dataclass(eq=False)
class KnownObject:
    """One object over several frames."""

    kind: ObjectKind
    place: np.ndarray  # in the coordinates of the estimated motion
    seen_at: float
    area: np.ndarray  # of a crosswalk, in the same coordinates
    frames: int = 1  # in a row in which it was seen, up to the number that is needed
    missing: int = 0  # frames in a row in which it should have been visible
    is_visible: bool = True  # in the newest frame
    is_leaving: bool = False  # the side of the picture cut him when he was last seen
    is_ours: bool = False  # a crosswalk that lay on our lane in the newest frame
    heading: Optional[float] = None  # of the lane at a light, in the same coordinates
    color: Optional[LightColor] = None  # the newest one that lasted some frames
    new_color: Optional[LightColor] = None
    new_color_frames: int = 0
    color_since: float = math.inf
    partner: Optional["KnownObject"] = field(default=None, repr=False)  # the other light of a pair

    @property
    def is_lost(self) -> bool:
        """True if it was missing for too long in places where it should have been visible."""
        return self.missing >= (config.OBJECT_FRAMES_LOST if self.counts else 1)

    @property
    def counts(self) -> bool:
        return self.frames >= config.OBJECT_FRAMES_MIN

    def note_heading(self, heading: Optional[float], car_heading: float) -> None:
        """Go a part of the way to the new direction, because one measurement is noisy."""
        if heading is None:
            return
        measured = car_heading + heading
        if self.heading is None:
            self.heading = measured
        self.heading += config.TRAFFIC_HEADING_GAIN * _wrapped(measured - self.heading)

    def note_color(self, color: Optional[LightColor], captured_at: float) -> None:
        """One wrong picture must not change the color, so a new one has to last."""
        if color is None or color is self.color:
            self.new_color_frames = 0
            return
        self.new_color_frames = self.new_color_frames + 1 if color is self.new_color else 1
        self.new_color = color
        if self.new_color_frames >= config.OBJECT_FRAMES_MIN:
            self.color, self.color_since, self.new_color_frames = color, captured_at, 0


@dataclass(frozen=True)
class Decision:
    """Something worth logging that was decided about a light."""

    name: str
    place: np.ndarray  # of the light, as (forward, right) at the capture of the frame


@dataclass
class LightPlan:
    """What the car has decided about the next light, until it has passed it."""

    place: np.ndarray
    is_stopping: bool = False  # the car brakes for it or waits at its line
    is_too_late: bool = False
    waits_since: float = math.inf
    is_suspected: bool = False  # it does not change


@dataclass(frozen=True)
class LanePath:
    """The dashed line ahead of the car, as (forward, right) points."""

    points: np.ndarray = field(default_factory=lambda: np.array([[0.0, 0.0], [1.0, 0.0]]))

    @staticmethod
    def along(line: Optional[np.ndarray]) -> "LanePath":
        """A smoother line, because dashes are drawn at odd angles. Without a line: straight."""
        if line is None or len(line) < 2:
            return LanePath()
        half = config.TRAFFIC_LINE_SMOOTHING // 2
        # Both ends go on straight, so that they do not move toward the middle.
        before = line[0] + (line[0] - line[1]) * np.arange(half, 0, -1)[:, np.newaxis]
        after = line[-1] + (line[-1] - line[-2]) * np.arange(1, half + 1)[:, np.newaxis]
        padded = np.vstack([before, line, after])
        kernel = np.full(2 * half + 1, 1 / (2 * half + 1))
        return LanePath(np.column_stack([np.convolve(padded[:, axis], kernel, "valid")
                                         for axis in (0, 1)]))

    def position_of(self, points: np.ndarray) -> tuple:
        """How far along the line and how far to its right each point is, in cm."""
        starts, steps = self.points[:-1], np.diff(self.points, axis=0)
        lengths = np.maximum(np.linalg.norm(steps, axis=1), 1e-9)
        directions = steps / lengths[:, np.newaxis]
        before = np.append(0.0, np.cumsum(lengths))[:-1]
        offsets = np.asarray(points, dtype=float).reshape(-1, 1, 2) - starts
        along = (offsets * directions).sum(axis=2)
        lowest, highest = np.zeros(len(starts)), lengths.copy()
        lowest[0], highest[-1] = -np.inf, np.inf  # the line goes on straight at both ends
        inside = np.clip(along, lowest, highest)
        gaps = np.linalg.norm(offsets - inside[:, :, np.newaxis] * directions, axis=2)
        nearest = gaps.argmin(axis=1)
        rows = np.arange(len(offsets))
        offset, direction = offsets[rows, nearest], directions[nearest]
        aside = offset[:, 1] * direction[:, 0] - offset[:, 0] * direction[:, 1]
        return before[nearest] + inside[rows, nearest], aside

    def gap_to(self, point: np.ndarray) -> float:
        """The distance from a point to the known part of the line."""
        return float(np.linalg.norm(self.points - point, axis=1).min())

    @property
    def length(self) -> float:
        return float(np.linalg.norm(np.diff(self.points, axis=0), axis=1).sum())

    def direction_at(self, distance: float) -> float:
        """The direction of the line in radians, positive to the right."""
        index = int(np.clip(distance, 0, len(self.points) - 2))  # one point for each cm
        step = self.points[index + 1] - self.points[index]
        return math.atan2(step[1], step[0])


@dataclass(frozen=True)
class LightAhead:
    """One light, or the two lights of a pair, and the way to it along the lane."""

    distance: float  # from the rear axle, in cm
    tracks: tuple


@dataclass(frozen=True)
class CrosswalkAhead:
    """A crosswalk of our lane."""

    start: float  # in cm along the line
    area: np.ndarray  # points on its stripes, as (forward, right) from the car
    track: KnownObject


@dataclass(frozen=True)
class PersonAhead:
    """Somebody on or beside a crosswalk of our lane, in cm along the line."""

    distance: float
    crosswalk_start: float
    track: KnownObject
    # If he is outside the picture, in seconds: the way to the edge of the road, if he is about to
    # leave it, and the way into the picture, if he is about to cross. Infinite if his whole way
    # is outside.
    leaves_after: float
    appears_after: float


def _way_to(middle: np.ndarray, heading: float) -> Optional[float]:
    """How long the lane is from the car to its middle at a light, where it has this heading.

    A smooth curve that begins straight ahead and ends in a known direction is longer than the
    direct way by a part that depends only on its two angles to this direct way. So the car
    does not need to see the lane up to there. None if no lane bends that much.

    Where the 30 comes from: beside the direct way, the simplest smooth curve with the slopes a at
    its start and -b at its end is a cubic one. The mean of its squared slope is
    (2a² + 2b² + ab) / 15, and a way with a small slope s is longer by the share s² / 2.
    """
    direct = float(np.linalg.norm(middle))
    if middle[0] <= 0:
        return -direct  # it is behind the car
    start = math.atan2(middle[1], middle[0])
    end = _wrapped(heading - start)
    if max(abs(start), abs(end)) > math.radians(config.TRAFFIC_BEND_MAX):
        return None
    return direct * (1 + (2 * start ** 2 + 2 * end ** 2 + start * end) / 30)


def _way_to_single(foot: np.ndarray, heading: float, path: LanePath) -> Optional[float]:
    """The way to a light without a partner. The car does not know on which side it stands."""
    beside = config.TYPICAL_LANE_WIDTH / 2 + config.LIGHT_BESIDE_BORDER
    middles = [foot + side * beside * _to_right(heading) for side in (-1, 1)]

    def unevenness(middle: np.ndarray) -> float:
        # A lane bends evenly, so both ends of the way have about the same angle.
        start = math.atan2(middle[1], middle[0])
        return abs(start - _wrapped(heading - start))

    # If the known line goes past the light, it shows the side.
    is_near = [path.gap_to(middle) <= config.TRAFFIC_NEAR_LINE for middle in middles]
    if is_near[0] != is_near[1]:
        return _way_to(middles[is_near.index(True)], heading)
    return _way_to(min(middles, key=unevenness), heading)


def _is_pair(foot: np.ndarray, other: np.ndarray, heading: float) -> bool:
    """True if two lights stand beside the same place of a lane with this heading."""
    step = other - foot
    aside = abs(step @ _to_right(heading))
    ahead = abs(step @ (math.cos(heading), math.sin(heading)))
    narrowest, widest = config.TRAFFIC_PAIR_WIDTHS
    return narrowest <= aside <= widest and ahead <= config.TRAFFIC_PAIR_ERROR * aside


def _way_to_pair(foot: np.ndarray, other: np.ndarray, heading: float) -> Optional[float]:
    """The way to the place between two lights. The lane crosses the step from one to the other."""
    step = (other - foot) * math.copysign(1.0, (other - foot) @ _to_right(heading))
    return _way_to((foot + other) / 2, math.atan2(-step[0], step[1]))


def _to_right(heading: float) -> np.ndarray:
    return np.array([-math.sin(heading), math.cos(heading)])


def _wrapped(angle: float) -> float:
    return (angle + math.pi) % (2 * math.pi) - math.pi


def _time_to_clear(people: list) -> float:
    """How long nobody has to be seen until people outside the picture must have crossed."""
    appears_after = max(person.appears_after for person in people)
    if appears_after == math.inf:
        return config.PERSON_APPEAR_TIME + config.PERSON_BLIND_TIME * min(
            len(people), config.PEOPLE_MAX)
    return (config.PERSON_APPEAR_TIME + max(person.leaves_after for person in people)
            + appears_after)


class TrafficRules:
    def __init__(self, camera_model: CameraModel = CameraModel()):
        self.decisions = []  # made in the newest frame
        self.newly_seen = []  # (kind, place at the capture) of what the car sees in its own lane
        self._camera_model = camera_model
        self._tracks = []
        self._light = None  # the LightPlan of the next light
        self._person_seen_at = -math.inf
        self._waits_for_people = False

    @property
    def knows_objects(self) -> bool:
        return bool(self._tracks)

    @property
    def suspects_fault(self) -> bool:
        """True while the car waits at a light that does not change."""
        plan = self._light  # read once, because the window asks this from another thread
        return plan is not None and plan.is_suspected

    def note(self, seen: tuple, seen_from: CarState, captured_at: float) -> None:
        """Compare the objects in a new frame with the ones that are remembered."""
        self.decisions, self.newly_seen = [], []
        unmatched = list(seen)
        # A confirmed object chooses first, so that a false one cannot take its place.
        for track in sorted(self._tracks, key=lambda track: -track.frames):
            match = self._match(track, unmatched, seen_from)
            if match is not None:
                unmatched = [thing for thing in unmatched if thing is not match]
                self._renew(track, match, seen_from, captured_at)
        hiding = [thing for thing in seen if thing.kind is not ObjectKind.CROSSWALK]
        for track in self._tracks:
            if track.seen_at == captured_at:
                continue
            track.is_visible = False
            # Somebody who walked out of the picture at the side is not where he was last measured.
            if not track.counts or (not track.is_leaving and self._should_be_visible(
                    track, seen_from, hiding)):
                track.missing += 1
        # A pair is one object. If one light is gone, the other one is too, also if it stood
        # outside the picture.
        self._tracks = [track for track in self._tracks if not track.is_lost
                        and not (track.partner is not None and track.partner.is_lost
                                 and not track.is_visible)]
        if not self._tracks:
            self._light = None  # the light that the car waited for was deleted
        for thing in unmatched:
            track = KnownObject(thing.kind, seen_from.to_board([thing.position])[0],
                                captured_at, seen_from.to_board(thing.area))
            track.note_heading(thing.heading, seen_from.heading)
            track.note_color(thing.color, captured_at)
            self._tracks.append(track)

    def must_stop(self, line: Optional[np.ndarray], seen_from: CarState, drive_from: CarState,
                  captured_at: float) -> bool:
        """True if the car has to brake now, or has to go on waiting.

        line is the dashed line as it lies from drive_from, where the car will be when the
        command takes effect.
        """
        path = LanePath.along(line)
        ends = path.position_of(np.array([(CAR_REAR, 0.0), (CAR_FRONT, 0.0)]))[0]
        front = float(ends[1])
        self._forget_passed(path, float(ends[0]), drive_from)
        braking = drive_from.speed * config.SLOW_DOWN_TIME
        lights = self._lights_ahead(path, drive_from)
        crosswalks = self._crosswalks(path, drive_from)
        people = self._people(path, drive_from, crosswalks)
        self._note_seen(path, lights, crosswalks, people, seen_from)
        # Both are always asked, because each remembers what it has decided.
        stops_for_light = self._stops_for_light(lights, braking, seen_from, captured_at)
        stops_for_people = self._stops_for_people(people, front, braking, captured_at)
        return bool(stops_for_light or stops_for_people)

    def _note_seen(self, path: LanePath, lights: list, crosswalks: list, people: list,
                   seen_from: CarState) -> None:
        """Remember what the car sees in its own lane, for whoever listens."""
        found = [track for light in lights for track in light.tracks]
        # Farther than the known line, a crosswalk straight ahead can belong to another part. But
        # people in front of a waiting car must always be reported, or they would never walk.
        reach = max(path.length, config.LOOK_AHEAD_LIMIT)
        found += [place.track for place in crosswalks if place.start <= reach]
        found += [person.track for person in people if person.distance <= reach]
        self.newly_seen = [(track.kind, seen_from.to_car([track.place])[0])
                           for track in found if track.is_visible]

    # Remembering objects

    def _match(self, track: KnownObject, seen: list, seen_from: CarState) -> Optional[SeenObject]:
        """The seen object that is closest to where the remembered one is expected."""
        same_kind = [thing for thing in seen if thing.kind is track.kind]
        if not same_kind:
            return None
        expected = seen_from.to_car([track.place])[0]
        nearest = min(same_kind, key=lambda thing: math.dist(thing.position, expected))
        # A far object moves more, because one pixel is a longer way there.
        reach = max(config.OBJECT_MOVE_MAX,
                    config.OBJECT_HEIGHT_ERROR * float(np.linalg.norm(expected)))
        return nearest if math.dist(nearest.position, expected) <= reach else None

    def _renew(self, track: KnownObject, thing: SeenObject, seen_from: CarState,
               captured_at: float) -> None:
        track.seen_at, track.is_visible, track.missing = captured_at, True, 0
        track.frames = min(track.frames + 1, config.OBJECT_FRAMES_MIN)
        track.is_leaving = thing.is_cut
        track.note_color(thing.color, captured_at)
        track.note_heading(thing.heading, seen_from.heading)
        # Close to the car the near stripes are already below the picture. Then the crosswalk
        # stays where it was seen before, and so does a person who is cut by the picture.
        is_measured = not thing.is_cut and (
            thing.kind is not ObjectKind.CROSSWALK
            or thing.area[:, 0].min() > config.CROSSWALK_NEAREST)
        if is_measured:
            track.place = seen_from.to_board([thing.position])[0]
            track.area = seen_from.to_board(thing.area)

    def _should_be_visible(self, track: KnownObject, seen_from: CarState, seen: list) -> bool:
        """False if an object is outside the picture, or behind another one."""
        expected = seen_from.to_car([track.place])[0]
        if track.kind is ObjectKind.CROSSWALK:
            is_inside = self._are_in_picture(np.column_stack(
                [seen_from.to_car(track.area), np.zeros(len(track.area))]))
        else:
            is_inside = self._is_in_picture(expected, track.kind)
        return is_inside and not any(self._hides(thing, expected) for thing in seen)

    def _is_in_picture(self, foot: np.ndarray, kind: ObjectKind) -> bool:
        """True if the camera sees a whole light or person."""
        half = WIDTHS[kind] / 2
        return self._are_in_picture(np.array([
            (foot[0], foot[1] + side, up) for side in (-half, half)
            for up in (0.0, HEIGHTS[kind])]))

    def _shows_body(self, foot: np.ndarray) -> bool:
        """True if the camera sees the middle of a person. Close to the car his feet are hidden."""
        half = config.PERSON_WIDTH / 2
        return self._are_in_picture(np.array([
            (foot[0], foot[1] + side, config.PERSON_HEIGHT / 2) for side in (-half, half)]))

    def _are_in_picture(self, points: np.ndarray) -> bool:
        """True if all these (forward, right, up) points are inside the picture."""
        size = np.array([config.FRAME_WIDTH, config.FRAME_HEIGHT])
        pixels = self._camera_model.pixels_of_points(points, *size)
        margin = config.OBJECT_PICTURE_MARGIN
        return bool((points[:, 0] > self._camera_model.forward).all()
                    and (pixels >= margin).all() and (pixels < size - margin).all())

    def _hides(self, thing: SeenObject, expected: np.ndarray) -> bool:
        """True if a seen object stands between the car and a place."""
        lens = np.array([self._camera_model.forward, 0.0])
        to_thing, to_place = thing.position - lens, expected - lens
        if np.linalg.norm(to_thing) >= np.linalg.norm(to_place) - config.PERSON_WIDTH:
            return False
        # How far the line of sight passes beside the closer object.
        aside = to_thing[0] * to_place[1] - to_thing[1] * to_place[0]
        return bool(abs(aside) / np.linalg.norm(to_place) < 2 * config.PERSON_WIDTH)

    def _forget_passed(self, path: LanePath, rear: float, drive_from: CarState) -> None:
        """Forget what is behind the car, because it is not visible and does not matter."""
        if self._tracks:
            along = path.position_of(drive_from.to_car([track.place for track in self._tracks]))[0]
            self._tracks = [track for track, distance in zip(self._tracks, along)
                            if distance > rear - config.CROSSWALK_DEPTH / 2]

    # Lights

    def _lights_ahead(self, path: LanePath, drive_from: CarState) -> list:
        """The lights that are not behind the car, the nearest one first."""
        waiting = [track for track in self._tracks
                   if track.kind is ObjectKind.LIGHT and track.counts and track.color is not None]
        found = []
        while waiting:
            track = waiting.pop(0)
            foot, heading = self._look_from(drive_from, track, path)
            distance, tracks = _way_to_single(foot, heading, path), (track,)
            for other in waiting:
                other_foot, other_heading = self._look_from(drive_from, other, path)
                # A light at the edge of the picture may have a wrong direction, so one is enough.
                fitting = [one for one in (heading, other_heading)
                           if _is_pair(foot, other_foot, one)]
                if fitting:
                    waiting.remove(other)
                    distance = _way_to_pair(foot, other_foot, fitting[0])
                    tracks = (track, other)
                    track.partner, other.partner = other, track
                    break
            if distance is not None:
                found.append(LightAhead(distance, tracks))
        return sorted(found, key=lambda light: light.distance)

    def _look_from(self, drive_from: CarState, track: KnownObject, path: LanePath) -> tuple:
        """The place of a light and the direction of its lane, both from the car.

        On a straight the known line tells it better than the width of the light, which hardly
        changes with a small turn. Behind a bend that the car does not see yet, both disagree.
        """
        foot = drive_from.to_car([track.place])[0]
        of_line = path.direction_at(float(path.position_of(foot)[0][0]))
        if track.heading is None:
            return foot, of_line
        heading = _wrapped(track.heading - drive_from.heading)
        is_same = abs(_wrapped(heading - of_line)) < math.radians(config.TRAFFIC_TURN_MIN)
        return foot, (of_line if is_same else heading)

    def _stops_for_light(self, lights: list, braking: float, seen_from: CarState,
                         captured_at: float) -> bool:
        # A light counts until the rear of the car has passed it.
        light = next((light for light in lights if light.distance > CAR_REAR), None)
        if light is None:
            self._light = None
            return False
        # A light that left the picture may have changed. If its partner is visible, that counts.
        seen = [track for track in light.tracks if track.is_visible] or light.tracks
        strictest = min(seen, key=lambda track: STRICTEST_FIRST.index(track.color))
        plan = self._plan_for(light)
        if strictest.color is LightColor.GREEN:
            plan.is_stopping, plan.is_suspected, plan.waits_since = False, False, math.inf
            return False
        place = seen_from.to_car([strictest.place])[0]
        to_line = light.distance - config.LIGHT_STOP_DISTANCE - CAR_FRONT
        if plan.is_stopping:
            # Behind a bend the car can find out only while it stands that it is not there yet.
            stands = braking < config.TRAFFIC_STOP_ERROR
            plan.is_stopping = not (stands and to_line > config.TRAFFIC_GO_CLOSER)
            if plan.is_stopping:
                self._suspect_fault(plan, strictest, place, captured_at)
        else:
            self._begin_to_stop(plan, to_line, braking, place, captured_at)
        return plan.is_stopping

    def _plan_for(self, light: LightAhead) -> LightPlan:
        """The plan for a light, a new one if it is another light than before."""
        places = [track.place for track in light.tracks]
        if self._light is None or min(math.dist(self._light.place, place) for place in places
                                      ) > config.LIGHT_GAP_MIN / 4:
            self._light = LightPlan(places[0])
        self._light.place = min(places, key=lambda place: math.dist(self._light.place, place))
        return self._light

    def _begin_to_stop(self, plan: LightPlan, to_line: float, braking: float, place: np.ndarray,
                       captured_at: float) -> None:
        """Brake if the line is close, or note that it is too late."""
        if plan.is_too_late or to_line < 0:
            return  # the line is behind the car, so it drives on
        is_moving = braking > config.TRAFFIC_STOP_ERROR
        if is_moving and to_line < braking + config.TRAFFIC_STOP_ERROR:
            plan.is_too_late = True
            self.decisions.append(Decision("too late", place))
        elif to_line <= braking + config.TRAFFIC_STOP_RESERVE:
            plan.is_stopping, plan.waits_since = True, captured_at

    def _suspect_fault(self, plan: LightPlan, light: KnownObject, place: np.ndarray,
                       captured_at: float) -> None:
        unchanged_since = max(plan.waits_since, light.color_since)
        is_suspected = captured_at - unchanged_since >= config.SUSPECTED_FAULT_TIME
        if is_suspected and not plan.is_suspected:
            self.decisions.append(Decision("suspected fault", place))
        plan.is_suspected = is_suspected

    # People

    def _crosswalks(self, path: LanePath, drive_from: CarState) -> list:
        """Every crosswalk that lies on our lane."""
        found = []
        for track in self._tracks:
            if track.kind is ObjectKind.CROSSWALK and track.counts:
                area = drive_from.to_car(track.area)
                along, aside = path.position_of(area)
                is_ours = np.abs(aside) < config.TRAFFIC_ROAD_HALF
                # In a turn the line can get out of sight while the car waits. The crosswalk in
                # front of it is still the same one then.
                if not is_ours.any() and self._waits_for_people and track.is_ours:
                    is_ours[:] = True
                track.is_ours = bool(is_ours.any())
                if track.is_ours:
                    found.append(CrosswalkAhead(float(along[is_ours].min()), area, track))
        return found

    def _people(self, path: LanePath, drive_from: CarState, crosswalks: list) -> list:
        """Everybody who is on our road or waits beside one of our crosswalks."""
        found = []
        for track in self._tracks:
            if track.kind is not ObjectKind.PERSON or not track.counts:
                continue
            foot = drive_from.to_car([track.place])[0]
            along, aside = path.position_of(foot)
            distance, beside = float(along[0]), float(aside[0])
            # Measured from the stripes and not along the line, which the car may not see.
            own = next((place for place in crosswalks if np.linalg.norm(
                place.area - foot, axis=1).min() <= config.TRAFFIC_WAITING_REACH), None)
            if own is not None:
                start, middle = own.start, own.area.mean(axis=0)
            elif abs(beside) <= config.TRAFFIC_ROAD_HALF:
                start = distance - config.CROSSWALK_DEPTH / 2  # he hides the stripes
                middle = foot - beside * _to_right(path.direction_at(distance))
            else:
                continue
            # Without a known line there, nobody knows how much of the road he has behind him.
            walked = abs(beside) if distance <= path.length else 0.0
            leaves_after = max(0.0, config.PERSON_ROAD_HALF - walked) / config.EXPECTED_PERSON_SPEED
            found.append(PersonAhead(distance, start, track, leaves_after,
                                     self._time_to_appear(foot, middle)))
        return found

    def _time_to_appear(self, foot: np.ndarray, middle: np.ndarray) -> float:
        """When the camera of a standing car sees somebody who crosses the road from this side."""
        for share in np.linspace(0.0, 2.0, 40):  # 1 is the middle, and 2 is the other side
            if self._shows_body(foot + share * (middle - foot)):
                return float(share) * math.dist(foot, middle) / config.EXPECTED_PERSON_SPEED
        return math.inf

    def _stops_for_people(self, people: list, front: float, braking: float,
                          captured_at: float) -> bool:
        """True if somebody is on or beside a crosswalk of our lane, and the car gets close."""
        if any(person.track.is_visible for person in people):
            self._person_seen_at = captured_at
        elif (people and braking < config.TRAFFIC_STOP_ERROR
              and captured_at - self._person_seen_at > _time_to_clear(people)):
            # The car stands close or at an angle, and one side of the crosswalk is outside the
            # picture. By now the last one there has left the road. The next one walks as soon as
            # the one before has arrived, so he would be visible. So they have all crossed.
            gone = [person.track for person in people]
            self._tracks = [track for track in self._tracks if track not in gone]
            people = []
        # Whoever is beside the car or behind it is not in its way.
        starts = [person.crosswalk_start for person in people
                  if person.distance + config.PERSON_WIDTH >= front]
        to_line = min(starts, default=math.inf) - config.CROSSWALK_STOP_DISTANCE - front
        # A car that has stopped for people does not move before the last one is gone, also not to
        # get closer to the line.
        self._waits_for_people = bool(starts) and (
            self._waits_for_people or to_line <= braking + config.TRAFFIC_STOP_RESERVE)
        return self._waits_for_people
