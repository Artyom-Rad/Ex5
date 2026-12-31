"""Icon buttons for the window of the mode `ar`.

The icons are drawn from simple shapes on a canvas of 40 x 40 units. Emoji and letters would
depend on the fonts of the computer.
"""

from __future__ import annotations

import tkinter as tk
from functools import partial
from typing import Callable

UNITS = 40  # size of an icon in its own coordinates
TOOLTIP_AFTER_MS = 400
BACKGROUND, CHOSEN, BORDER = "#f4f4f4", "#bcdcff", "#909090"
DARK, ROAD, PEOPLE, STRIPES = "#333333", "#c9c9c9", "#be0ae1", "#00a898"
LAMP_NAMES = {"red": "#ff0000", "yellow": "#ffd800", "green": "#00c800", "": "#4a4a4a"}


class IconButton(tk.Canvas):
    """A button with a drawn icon, and a tooltip that appears after a moment."""

    def __init__(self, parent, draw: Callable, tooltip: str, command: Callable, size: int = 44):
        super().__init__(parent, width=size, height=size, background=BACKGROUND,
                         highlightthickness=1, highlightbackground=BORDER, cursor="hand2")
        self.tooltip = tooltip
        self._command = command
        self._waiting = None  # the timer of the tooltip
        self._tip = None
        draw(self)
        self.scale("all", 0, 0, size / UNITS, size / UNITS)
        self.bind("<Button-1>", lambda _event: self.invoke())
        self.bind("<Enter>", lambda _event: self._wait_for_tooltip())
        self.bind("<Leave>", lambda _event: self._hide_tooltip())
        self.bind("<Destroy>", lambda _event: self._hide_tooltip())

    def invoke(self) -> None:
        self._hide_tooltip()
        self._command()

    def choose(self, is_chosen: bool) -> None:
        self.configure(background=CHOSEN if is_chosen else BACKGROUND)

    def _wait_for_tooltip(self) -> None:
        self._hide_tooltip()
        self._waiting = self.after(TOOLTIP_AFTER_MS, self.show_tooltip)

    def show_tooltip(self) -> None:
        self._waiting = None
        self._tip = tk.Toplevel(self)
        self._tip.wm_overrideredirect(True)
        self._tip.wm_geometry(
            f"+{self.winfo_rootx()}+{self.winfo_rooty() + self.winfo_height() + 4}")
        tk.Label(self._tip, text=self.tooltip, background="#ffffe0", relief="solid",
                 borderwidth=1, padx=4).pack()

    def _hide_tooltip(self) -> None:
        if self._waiting is not None:
            self.after_cancel(self._waiting)
        if self._tip is not None:
            self._tip.destroy()
        self._waiting = self._tip = None


def light_icon(lamps: tuple, canvas: tk.Canvas, middle: float = 20) -> None:
    """A traffic light. lamps are the names of the three colors, "" is a lamp that is off."""
    canvas.create_rectangle(middle - 6, 4, middle + 6, 30, fill="#0a1ee6", outline="")
    canvas.create_rectangle(middle - 1.5, 30, middle + 1.5, 38, fill="#0a1ee6", outline="")
    for row, lamp in enumerate(lamps):
        canvas.create_oval(middle - 3.5, 5.5 + 8 * row, middle + 3.5, 12.5 + 8 * row,
                           fill=LAMP_NAMES[lamp], outline="")


def stuck_icon(lamps: tuple, canvas: tk.Canvas) -> None:
    """A light with a lock beside it."""
    light_icon(lamps, canvas, middle=13)
    canvas.create_arc(26, 14, 34, 26, start=0, extent=180, style="arc", width=2, outline=DARK)
    canvas.create_rectangle(24, 20, 36, 30, fill=DARK, outline="")


def off_icon(canvas: tk.Canvas) -> None:
    light_icon(("", "", ""), canvas)
    canvas.create_line(5, 35, 35, 5, width=3, fill="#d00000")


def no_yellow_icon(canvas: tk.Canvas) -> None:
    """Green, and then red at once."""
    light_icon(("", "", "green"), canvas, middle=9)
    light_icon(("red", "", ""), canvas, middle=32)
    canvas.create_line(16, 34, 25, 34, width=2, fill=DARK, arrow="last")


def repair_icon(canvas: tk.Canvas) -> None:
    canvas.create_line(8, 21, 17, 31, 33, 9, width=5, fill="#009a30")


def sides_icon(sides: tuple, canvas: tk.Canvas) -> None:
    """A road with a pole on the left (-1), on the right (1) or on both sides."""
    canvas.create_rectangle(13, 2, 27, 38, fill=ROAD, outline="")
    canvas.create_line(20, 4, 20, 38, dash=(4, 4), fill=DARK)
    for side in sides:
        middle = 20 + 13 * side
        canvas.create_rectangle(middle - 4, 8, middle + 4, 24, fill="#0a1ee6", outline="")
        canvas.create_line(middle, 24, middle, 34, width=2, fill="#0a1ee6")


def crosswalk_icon(canvas: tk.Canvas) -> None:
    canvas.create_rectangle(2, 6, 38, 34, fill=ROAD, outline="")
    for left in range(5, 36, 8):
        canvas.create_rectangle(left, 9, left + 4, 31, fill=STRIPES, outline="")


def person_shape(canvas: tk.Canvas, middle: float, top: float = 8, size: float = 1.0) -> None:
    canvas.create_oval(middle - 3 * size, top, middle + 3 * size, top + 6 * size, fill=PEOPLE,
                       outline="")
    canvas.create_polygon(middle - 4 * size, top + 7 * size, middle + 4 * size, top + 7 * size,
                          middle + 2 * size, top + 22 * size, middle - 2 * size, top + 22 * size,
                          fill=PEOPLE)


def people_icon(count: int, canvas: tk.Canvas) -> None:
    for number in range(count):
        person_shape(canvas, 20 + 9 * (number - (count - 1) / 2))


def together_icon(canvas: tk.Canvas) -> None:
    """Two people and two equal arrows."""
    for middle in (12, 28):
        person_shape(canvas, middle, top=3, size=0.9)
        canvas.create_line(middle - 6, 32, middle + 7, 32, width=2, fill=DARK, arrow="last")


def one_by_one_icon(canvas: tk.Canvas) -> None:
    """Two people, and the second arrow begins where the first one ends."""
    for middle in (12, 28):
        person_shape(canvas, middle, top=1, size=0.9)
    canvas.create_line(4, 28, 19, 28, width=2, fill=DARK, arrow="last")
    canvas.create_line(21, 35, 37, 35, width=2, fill=DARK, arrow="last")


def split_icon(left: int, right: int, canvas: tk.Canvas) -> None:
    """The people on both sides of the road."""
    canvas.create_rectangle(14, 2, 26, 38, fill=ROAD, outline="")
    canvas.create_line(20, 3, 20, 38, dash=(4, 4), fill=DARK)
    for middle, count in ((7, left), (33, right)):
        for row in range(count):
            top = 20 + 9.5 * (row - count / 2)
            canvas.create_oval(middle - 4, top + 0.5, middle + 4, top + 8.5, fill=PEOPLE,
                               outline="")


def mirror_icon(canvas: tk.Canvas) -> None:
    canvas.create_line(20, 4, 20, 36, dash=(3, 3), fill=DARK)
    canvas.create_line(5, 14, 35, 14, width=2, fill=DARK, arrow="last")
    canvas.create_line(35, 26, 5, 26, width=2, fill=DARK, arrow="last")


def trash_icon(canvas: tk.Canvas) -> None:
    canvas.create_polygon(10, 13, 30, 13, 28, 36, 12, 36, fill=DARK)
    canvas.create_line(7, 10, 33, 10, width=3, fill=DARK)
    canvas.create_line(16, 6, 24, 6, width=3, fill=DARK)
    for column in (16, 20, 24):
        canvas.create_line(column, 17, column, 32, width=1, fill="white")


def delete_all_icon(canvas: tk.Canvas) -> None:
    """A trash can with several things above it."""
    canvas.create_polygon(10, 21, 30, 21, 28, 38, 12, 38, fill=DARK)
    canvas.create_line(7, 19, 33, 19, width=3, fill=DARK)
    canvas.create_rectangle(8, 4, 14, 14, fill="#0a1ee6", outline="")
    canvas.create_rectangle(17, 4, 23, 14, fill=STRIPES, outline="")
    canvas.create_oval(26, 4, 34, 13, fill=PEOPLE, outline="")


def stop_icon(canvas: tk.Canvas) -> None:
    canvas.create_polygon(13, 4, 27, 4, 36, 13, 36, 27, 27, 36, 13, 36, 4, 27, 4, 13,
                          fill="#d00000")
    canvas.create_rectangle(13, 13, 27, 27, fill="white", outline="")


def stay_icon(canvas: tk.Canvas) -> None:
    """A pin."""
    canvas.create_oval(11, 4, 29, 22, fill="#d00000", outline="")
    canvas.create_polygon(17, 21, 23, 21, 20, 37, fill=DARK)


def after_passing_icon(canvas: tk.Canvas) -> None:
    """A car that leaves something behind."""
    canvas.create_rectangle(20, 14, 37, 25, fill="#ffb000", outline="")
    canvas.create_line(4, 33, 35, 33, width=2, fill=DARK, arrow="last")
    for column in (4, 9, 14):
        canvas.create_line(column, 11, column, 28, width=2, fill=STRIPES, dash=(2, 3))


def after_time_icon(canvas: tk.Canvas) -> None:
    canvas.create_oval(5, 5, 35, 35, width=3, outline=DARK)
    canvas.create_line(20, 11, 20, 20, 27, 25, width=3, fill=DARK)


def eye_shape(canvas: tk.Canvas, x: float, y: float, **options) -> None:
    """A small crossed-out eye: the car sees this place only late."""
    canvas.create_oval(x - 11, y - 6, x + 11, y + 6, fill="white", outline=DARK, width=2,
                       **options)
    canvas.create_oval(x - 4, y - 4, x + 4, y + 4, fill=DARK, outline="", **options)
    canvas.create_line(x - 10, y + 8, x + 10, y - 8, fill="#d00000", width=2, **options)


GREEN_LIGHT_ICON = partial(light_icon, ("", "", "green"))
RED_LIGHT_ICON = partial(light_icon, ("red", "", ""))
