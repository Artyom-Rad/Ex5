"""The map for virtual objects: place them while the car drives.

The simulator knows where its car is. For the real car the user first clicks on the place where
it stands, and again if the program has lost it.

The window runs in the main thread. The threads of the drive never touch it. It looks at the
newest picture and at the world several times a second, as the replay window does.
"""

from __future__ import annotations

import math
import time
import tkinter as tk
from functools import partial
from typing import Callable, Optional

import cv2
import numpy as np

import ar_icons as icons
import config
from ar_icons import IconButton
from ar_view import stripes_of
from car_model import CAR_FRONT, CAR_REAR
from object_detection import LAMPS, ObjectKind
from track import Track
from virtual_world import (Fault, Leaving, Sides, Verdict, new_crosswalk,
                           new_light)

# All ways to divide 1 to 4 people between the sides. The mirror button gives the others.
SPLITS = {1: ((1, 0),), 2: ((2, 0), (1, 1)), 3: ((3, 0), (2, 1)), 4: ((4, 0), (3, 1), (2, 2))}
FAULT_ICONS = {
    Fault.STUCK_GREEN: partial(icons.stuck_icon, ("", "", "green")),
    Fault.STUCK_YELLOW: partial(icons.stuck_icon, ("", "yellow", "")),
    Fault.STUCK_RED: partial(icons.stuck_icon, ("red", "", "")),
    Fault.OFF: icons.off_icon, Fault.NO_YELLOW: icons.no_yellow_icon,
}
LEAVING_ICONS = {Leaving.STAY: icons.stay_icon, Leaving.AFTER_PASSING: icons.after_passing_icon,
                 Leaving.AFTER_TIME: icons.after_time_icon}
LEAVING_TIPS = {Leaving.STAY: "Stays", Leaving.AFTER_PASSING: "Disappears after the car",
                Leaving.AFTER_TIME: f"Disappears {config.DISAPPEAR_AFTER:g} s after it was seen"}
GHOST_COLORS = {Verdict.ALLOWED: "#00b050", Verdict.LATE: "#ff9000", Verdict.REFUSED: "#e00000"}
FORBIDDEN_COLOR, ZONE_COLOR, CAR_COLOR = "#e00000", "#ff9000", "#ffc800"
STOP_LINE_COLOR, LIGHT_COLOR, LINE_COLOR = "#e64600", "#0a1ee6", "#222222"
GRAB_DISTANCE = 6.0  # an object this close to the mouse is meant, in cm
TRACK_DISTANCE = 18.0  # farther from the track than this there is no ghost, in cm
WHERE_IS_THE_CAR = "The place of the car is not known. Click on the map where its front stands."
DRAG_PIXELS = 5  # a shorter movement with the button down is a click
MENU_ICON_SIZE = 32
MENU_DISTANCE = 45  # from the middle of the lane, so that both lights of a pair stay visible


class BoardMap:
    """Draws lane coordinates on a canvas."""

    def __init__(self, canvas: tk.Canvas, track: Track, lane):
        margin = config.AR_MAP_MARGIN
        self.scale = min(config.AR_MAP_SIZE[0] / (track.length + 2 * margin),
                         config.AR_MAP_SIZE[1] / (track.width + 2 * margin))
        self.canvas = canvas
        self._lane = lane
        size = (round(track.length * self.scale), round(track.width * self.scale))
        border = round(margin * self.scale)
        canvas.configure(width=size[0] + 2 * border, height=size[1] + 2 * border)
        board = cv2.resize(track.draw(), size, interpolation=cv2.INTER_AREA)
        self._board = photo_of(board)  # Tk does not keep a picture alive by itself
        canvas.create_image(border, border, image=self._board, anchor="nw")
        self._border = border

    def pixels(self, points) -> list:
        return (np.asarray(points, dtype=float) * self.scale + self._border).ravel().tolist()

    def board_point(self, x: float, y: float) -> np.ndarray:
        """The inverse of pixels, for one point."""
        return (np.array([x, y], dtype=float) - self._border) / self.scale

    def polygon(self, points, **options) -> None:
        self.canvas.create_polygon(self.pixels(points), tags="moving", **options)

    def line(self, points, **options) -> None:
        self.canvas.create_line(self.pixels(points), tags="moving", **options)

    def dot(self, point, radius: float, **options) -> None:
        x, y = self.pixels(point)
        self.canvas.create_oval(x - radius, y - radius, x + radius, y + radius, tags="moving",
                                **options)

    def lane_part(self, start: float, length: float, color: str) -> None:
        """Color the lane from one distance on."""
        places = [self._lane.at(start + step)
                  for step in np.linspace(0, length, max(2, round(length / 2)))]
        left = [place.point(0.0, place.edge(-1)) for place in places]
        right = [place.point(0.0, place.edge(1)) for place in places]
        self.polygon(left + right[::-1], fill=color, stipple="gray50", outline="")

    def object(self, thing, color: str = "") -> None:
        """Draw an object. A color makes it a ghost that also shows the space it takes."""
        if color:
            self.lane_part(thing.distance - thing.to_line, thing.to_line + thing.to_end, color)
        line = thing.line_place
        self.line([line.point(0.0, line.edge(side)) for side in (-1, 1)],
                  fill=STOP_LINE_COLOR, width=3)
        if thing.kind is ObjectKind.LIGHT:
            for foot in thing.feet():
                self._light(thing, foot, color)
            return
        half = config.CROSSWALK_DEPTH / 2
        for left, right in stripes_of(thing):
            corners = np.array([(-half, left), (half, left), (half, right), (-half, right)])
            self.polygon(thing.place.points(corners), fill=icons.STRIPES, outline="")
        for person in thing.people:
            self.dot(thing.foot_of(person), 4, fill=icons.PEOPLE, outline="white")

    def _light(self, light, foot: np.ndarray, color: str) -> None:
        """A bar across the driving direction, with the lamps that are on."""
        across = np.array([-math.sin(light.place.heading), math.cos(light.place.heading)])
        half = config.LIGHT_HEAD_WIDTH / 2
        self.line([foot - half * across, foot + half * across], width=9,
                  fill=color or LIGHT_COLOR, capstyle="round")
        lit = [icons.LAMP_NAMES[name] for name, is_on
               in zip(("red", "yellow", "green"), LAMPS[light.color]) if is_on]
        for index, lamp in enumerate(lit or [icons.LAMP_NAMES[""]]):
            offset = 2.4 * (index - (len(lit or [0]) - 1) / 2)
            self.dot(foot + offset * across, 4, fill=lamp, outline="black")

    def warning(self, thing) -> None:
        """A triangle on an object that needs help, or on a ghost that may not work there."""
        x, y = self.pixels(thing.place.middle)
        self.canvas.create_polygon(x, y - 11, x + 11, y + 8, x - 11, y + 8, fill="#ffe000",
                                   outline="black", width=2, tags="moving")
        self.canvas.create_line(x, y - 4, x, y + 2, width=3, tags="moving")
        self.canvas.create_oval(x - 1, y + 4, x + 1, y + 6, fill="black", tags="moving")

    def car(self, car) -> None:
        half = config.CAR_BODY_WIDTH / 2
        corners = car.to_board([(CAR_REAR, -half), (CAR_FRONT, -half), (CAR_FRONT, half),
                                (CAR_REAR, half)])
        self.polygon(corners, fill=CAR_COLOR, outline="black")
        self.line(corners[1:3], fill="red", width=3)


def photo_of(picture: np.ndarray) -> tk.PhotoImage:
    return tk.PhotoImage(data=cv2.imencode(".ppm", picture)[1].tobytes(), format="ppm")


class ArWindow:
    """The buttons, the map and the picture of the camera."""

    def __init__(self, root: tk.Misc, track: Track, car,
                 look: Callable[[], tuple], on_stop: Callable[[], None]):
        """car is an ArSimulator or a LocatedCar.

        look() returns the newest picture, or None, and a line of text about the car.
        """
        self.wanted = None  # the object that the next click places
        self.dragged = None  # the number of the object that moves with the mouse
        self.selected = None  # the number of the object whose menu is open
        self.error = None
        self._root, self._world, self._car = root, car.world, car
        self._look = look
        self._on_stop = on_stop
        self._is_open = True
        self._next_refresh = None  # the timer of the next look at the run
        self._pressed = None  # (number, x, y) while the mouse button is down on an object
        self._mouse = None  # board point in cm, or None outside the map
        self._is_mirrored = False
        self._photo = None
        self._asks_since = None  # when the place of the car was lost
        root.title("Virtual traffic (any key stops)")
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.stop)
        root.report_callback_exception = self._fail
        root.bind("<Key>", lambda _event: self.stop())

        frame = tk.Frame(root, padx=8, pady=8)
        frame.grid()
        self.tools = self._tool_buttons(frame)
        self.choices = tk.Frame(frame, height=52)
        self.choices.grid(row=1, columnspan=2, sticky="w", pady=4)
        self.canvas = tk.Canvas(frame, highlightthickness=0, cursor="crosshair")
        self.canvas.grid(row=2, column=0, sticky="n")
        self.map = BoardMap(self.canvas, track, self._world.lane)
        self.camera = tk.Label(frame, borderwidth=0)
        self.camera.grid(row=2, column=1, padx=(8, 0), sticky="n")
        self.status = tk.Label(frame, anchor="w")
        self.status.grid(row=3, columnspan=2, sticky="w")
        self.menu = tk.Frame(self.canvas, relief="solid", borderwidth=1)
        self._menu_item = self.canvas.create_window(0, 0, window=self.menu, state="hidden")
        for event, handler in (("<Motion>", self._on_motion), ("<B1-Motion>", self._on_drag),
                               ("<Button-1>", self._on_press),
                               ("<ButtonRelease-1>", self._on_release),
                               ("<Button-3>", lambda _event: self.cancel()),
                               ("<Leave>", self._on_leave)):
            self.canvas.bind(event, handler)
        self._refresh()

    # The buttons

    def _tool_buttons(self, parent) -> dict:
        row = tk.Frame(parent)
        row.grid(row=0, columnspan=2, sticky="w")
        tools = {
            "green light": (icons.GREEN_LIGHT_ICON, "Light, starts green",
                            partial(self.choose_light, True)),
            "red light": (icons.RED_LIGHT_ICON, "Light, starts red",
                          partial(self.choose_light, False)),
            "crosswalk": (icons.crosswalk_icon, "Crosswalk", self.choose_crosswalk),
            "pedestrians": (partial(icons.people_icon, 2), "Pedestrians", self.choose_people),
            "delete all": (icons.delete_all_icon, "Delete all", self.delete_all),
            "stop": (icons.stop_icon, "Stop the run", self.stop),
        }
        buttons = {}
        for column, (name, (draw, tooltip, command)) in enumerate(tools.items()):
            buttons[name] = IconButton(row, draw, tooltip, command)
            buttons[name].grid(row=0, column=column, padx=2)
        return buttons

    def choose_light(self, starts_green: bool, sides: Sides = Sides.BOTH) -> None:
        self._begin("green light" if starts_green else "red light")
        self.wanted = new_light(starts_green, sides)
        names = {Sides.LEFT: "Left side", Sides.BOTH: "Both sides", Sides.RIGHT: "Right side"}
        self._offer([(partial(icons.sides_icon, side.value), name,
                      partial(self.choose_light, starts_green, side), side is sides)
                     for side, name in names.items()])

    def choose_crosswalk(self) -> None:
        self._begin("crosswalk")
        self.wanted = new_crosswalk()

    def choose_people(self) -> None:
        """First question: how many?"""
        self._begin("pedestrians")
        self._is_mirrored = False
        self._offer([(partial(icons.people_icon, count), f"{count}",
                      partial(self.choose_order, count), False) for count in SPLITS])

    def choose_order(self, count: int) -> None:
        """Second question: together or one by one? One person needs no answer."""
        if count == 1:
            self.choose_split(count, True)
            return
        self._offer([(icons.together_icon, "Together",
                      partial(self.choose_split, count, True), False),
                     (icons.one_by_one_icon, "One by one",
                      partial(self.choose_split, count, False), False)])

    def choose_split(self, count: int, walks_together: bool,
                     split: Optional[tuple] = None) -> None:
        """Last question: how many on each side? The ghost appears after the answer."""
        shown = [pair[::-1] if self._is_mirrored else pair for pair in SPLITS[count]]
        offers = [(partial(icons.split_icon, *pair), f"{pair[0]} left, {pair[1]} right",
                   partial(self.choose_split, count, walks_together, pair), pair == split)
                  for pair in shown]
        self._offer(offers + [(icons.mirror_icon, "Swap the sides",
                               partial(self._mirror, count, walks_together, split), False)])
        self.wanted = new_crosswalk(*split, walks_together) if split else None

    def _mirror(self, count: int, walks_together: bool, split: Optional[tuple]) -> None:
        self._is_mirrored = not self._is_mirrored
        self.choose_split(count, walks_together, split[::-1] if split else None)

    def _begin(self, tool: str) -> None:
        self.cancel()
        self.tools[tool].choose(True)

    def _offer(self, offers: list) -> None:
        """Show (icon, tooltip, command, is chosen) buttons below the tools."""
        for button in self.choices.winfo_children():
            button.destroy()
        for column, (draw, tooltip, command, is_chosen) in enumerate(offers):
            button = IconButton(self.choices, draw, tooltip, command)
            button.choose(is_chosen)
            button.grid(row=0, column=column, padx=2)

    def cancel(self) -> None:
        """Put away the ghost, the questions and the menu."""
        self.wanted = self.dragged = self._pressed = None
        self._offer([])
        self._close_menu()
        for button in self.tools.values():
            button.choose(False)

    def delete_all(self) -> None:
        self.cancel()
        self._world.delete_all()

    def stop(self) -> None:
        """End the run. The files are saved after the window has closed."""
        if self._is_open:
            self._is_open = False
            if self._next_refresh is not None:
                self._root.after_cancel(self._next_refresh)
            self._on_stop()

    def _fail(self, _kind, error, _trace) -> None:
        """Tk would only print an error and go on without an answer to the user."""
        self.error = error
        self.stop()

    # The menu of one object

    def open_menu(self, number: int) -> None:
        self._close_menu()
        thing = self._world.find(number)
        if thing is None:
            return
        self.selected = number
        offers = [(icons.trash_icon, "Delete", partial(self._world.delete, number), False)]
        if thing.kind is ObjectKind.LIGHT:
            offers.append((icons.repair_icon, "Works", partial(
                self._world.set_fault, number, Fault.NONE), thing.fault is Fault.NONE))
            # A light that starts red never goes from green to red.
            offers += [(draw, fault.value.capitalize(),
                        partial(self._world.set_fault, number, fault), thing.fault is fault)
                       for fault, draw in FAULT_ICONS.items()
                       if thing.starts_green or fault is not Fault.NO_YELLOW]
        else:
            offers += [(draw, LEAVING_TIPS[leaving],
                        partial(self._world.set_leaving, number, leaving),
                        thing.leaving is leaving) for leaving, draw in LEAVING_ICONS.items()]
        for column, (draw, tooltip, command, is_chosen) in enumerate(offers):
            button = IconButton(self.menu, draw, tooltip, partial(self._answer, command),
                                MENU_ICON_SIZE)
            button.choose(is_chosen)
            button.grid(row=0, column=column, padx=1, pady=1)
        self._place_menu(thing, len(offers) * (MENU_ICON_SIZE + 6))

    def _place_menu(self, thing, width: int) -> None:
        """Beside the object, but always completely on the map."""
        x, y = self.map.pixels(thing.place.middle)
        height = MENU_ICON_SIZE + 8
        x = min(max(x, width / 2), int(self.canvas.cget("width")) - width / 2)
        y = y + MENU_DISTANCE + height / 2
        if y + height / 2 > int(self.canvas.cget("height")):
            y -= 2 * MENU_DISTANCE + height
        self.canvas.coords(self._menu_item, x, y)
        self.canvas.itemconfigure(self._menu_item, state="normal")

    def _answer(self, command: Callable) -> None:
        self._close_menu()
        command()

    def _close_menu(self) -> None:
        self.selected = None
        self.canvas.itemconfigure(self._menu_item, state="hidden")
        for button in self.menu.winfo_children():
            button.destroy()

    # The mouse

    def _on_motion(self, event) -> None:
        self._mouse = self.map.board_point(event.x, event.y)

    def _on_leave(self, _event) -> None:
        self._mouse = None

    def _on_press(self, event) -> None:
        self._on_motion(event)
        self._close_menu()
        distance = self._mouse_distance()
        if self._car.needs_start:
            # The window asks only now and then, so the user may not have read the question yet.
            is_read = (self._asks_since is not None and time.perf_counter() - self._asks_since
                       > config.AR_PAUSE_BEFORE_START)
            if distance is not None and is_read:
                self._car.start_at(distance)
            return
        if self.wanted is not None:
            if distance is not None and self._world.place(self.wanted, distance).is_allowed:
                self.cancel()
            return
        thing = self._object_at_mouse()
        self._pressed = None if thing is None else (thing.number, event.x, event.y)

    def _on_drag(self, event) -> None:
        self._on_motion(event)
        if self._pressed is not None and self.dragged is None:
            number, x, y = self._pressed
            if math.hypot(event.x - x, event.y - y) >= DRAG_PIXELS:
                self.dragged = number

    def _on_release(self, event) -> None:
        self._on_motion(event)
        pressed, dragged = self._pressed, self.dragged
        self._pressed = self.dragged = None
        if dragged is not None:
            distance = self._mouse_distance()
            if distance is not None:
                self._world.move(dragged, distance)
        elif pressed is not None:
            self.open_menu(pressed[0])

    def _mouse_distance(self) -> Optional[float]:
        """Where on the lane the mouse points to, or None if it is far from the track."""
        if self._mouse is None:
            return None
        lane = self._world.lane
        distance = lane.distance_of(self._mouse)
        is_close = math.dist(lane.at(distance).middle, self._mouse) <= TRACK_DISTANCE
        return distance if is_close else None

    def _object_at_mouse(self):
        """The object under the mouse, or None."""
        def gap(thing) -> float:
            places = [thing.place.middle]
            places += (thing.feet() if thing.kind is ObjectKind.LIGHT
                       else [thing.foot_of(person) for person in thing.people])
            return min(math.dist(place, self._mouse) for place in places)

        nearest = min(self._world.objects, key=gap, default=None)
        return nearest if nearest is not None and gap(nearest) <= GRAB_DISTANCE else None

    # Drawing

    def _refresh(self) -> None:
        if not self._car.needs_start:
            self._asks_since = None
        elif self._asks_since is None:
            self._asks_since = time.perf_counter()
            self.cancel()
        # Asked first, because the run can also end by itself or with Ctrl+C.
        view = self._look()
        if view is None:
            self.stop()
        if not self._is_open:
            return
        picture, text = view
        if picture is not None:
            self._photo = photo_of(picture)
            self.camera.configure(image=self._photo)
        self.status.configure(text=self._draw_map() or text)
        self._next_refresh = self._root.after(config.AR_REFRESH_MS, self._refresh)

    def _draw_map(self) -> str:
        """Draw everything that can move. Returns what the user should know, or nothing."""
        self.canvas.delete("moving")
        objects = self._world.objects
        moving = self.wanted or next(
            (thing for thing in objects if thing.number == self.dragged), None)
        if moving is None:
            self.dragged = None  # it disappeared while it was held
        elif moving.kind is ObjectKind.LIGHT:
            for thing in objects:
                if thing.kind is ObjectKind.LIGHT and thing.number != self.dragged:
                    self.map.lane_part(thing.distance - config.LIGHT_GAP_MIN,
                                       2 * config.LIGHT_GAP_MIN, FORBIDDEN_COLOR)
        state = self._car.state
        if state is not None:
            self.map.lane_part(self._world.front, self._car.braking_zone, ZONE_COLOR)
        for thing in objects:
            if thing.number != self.dragged:
                self.map.object(thing)
                if thing.is_overdue:
                    self.map.warning(thing)
        if state is not None:
            self.map.car(state)
        distance, reason = self._mouse_distance(), ""
        if self._car.needs_start:
            if distance is not None:
                self.map.car(self._world.lane.car_with_front_at(distance))
            return WHERE_IS_THE_CAR
        if moving is not None and distance is not None:
            ghost, check = self._world.preview(moving, distance, moving=self.dragged)
            self.map.object(ghost, GHOST_COLORS[check.verdict])
            if check.is_hidden and check.is_allowed:
                x, y = self.map.pixels(ghost.place.middle)
                icons.eye_shape(self.canvas, x, y - 26, tags="moving")
            if check.is_rushed:
                self.map.warning(ghost)
            reason = check.reason
            if reason:
                reason = f"{'Careful' if check.is_allowed else 'Refused'}: {reason}"
        if self.selected is not None and self._world.find(self.selected) is None:
            self._close_menu()
        return reason


def show_ar_window(track: Track, car, look: Callable[[], tuple]) -> None:
    """Open the window, and return when the run is over."""
    root = tk.Tk()
    window = ArWindow(root, track, car, look, on_stop=root.quit)
    try:
        root.mainloop()
    finally:
        root.destroy()
    if window.error is not None:
        raise window.error
