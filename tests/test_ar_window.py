"""The map window of the mode `ar`. No window is shown, and no real mouse is used."""

import math
import time
import tkinter as tk
from types import SimpleNamespace

import numpy as np
import pytest

import ar_icons
import ar_window
import config
from ar_drive import ArSimulator
from ar_window import (FORBIDDEN_COLOR, GHOST_COLORS, LIGHT_COLOR, ArWindow, BoardMap)
from object_detection import ObjectKind
from std_tools import BOARDS
from track import load_track
from virtual_world import (Fault, Lane, Leaving, Phase, Sides, Verdict, VirtualWorld,
                           new_crosswalk, new_light)

TOOLS = ("green light", "red light", "crosswalk", "pedestrians", "delete all", "stop")
SPLITS_BY_COUNT = {1: [(1, 0)], 2: [(2, 0), (1, 1)], 3: [(3, 0), (2, 1)],
                   4: [(4, 0), (3, 1), (2, 2)]}
FAR_FROM_TRACK = (-500, -500)  # canvas pixels


@pytest.fixture(scope="module")
def shared_root():
    """One Tk for all tests, because making it again and again sometimes fails on Windows."""
    try:
        root = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"no screen for a window: {error}")
    root.withdraw()
    yield root
    root.destroy()


@pytest.fixture
def root(shared_root):
    window = tk.Toplevel(shared_root)
    window.withdraw()
    yield window
    if window.winfo_exists():
        window.destroy()


class HiddenTooltip(tk.Toplevel):
    """A tooltip is a window of its own, which must not appear during the tests."""

    def __init__(self, *arguments, **options):
        super().__init__(*arguments, **options)
        self.withdraw()


@pytest.fixture(autouse=True)
def no_visible_tooltips(monkeypatch):
    monkeypatch.setattr(ar_icons.tk, "Toplevel", HiddenTooltip)


@pytest.fixture(scope="module")
def track():
    # A pink board with bends, so that it has places of every verdict.
    return load_track("5")


@pytest.fixture
def made(root, track):
    """A window on a car that stands, with a look() that the test can change."""
    car = Lane(track).car_with_front_at(20.0)
    world = VirtualWorld(track, car)
    state = SimpleNamespace(view=(np.zeros((90, 160, 3), np.uint8), "speed 0"), stops=0)

    def on_stop():
        state.stops += 1

    # Kept, because a hidden window gets real key events only if it happens to have the focus.
    handlers, bind = {}, root.bind

    def remember(sequence, handler):
        handlers[sequence] = handler
        return bind(sequence, handler)

    root.bind = remember
    simulator = SimpleNamespace(world=world, state=car, needs_start=False, braking_zone=11.5)
    window = ArWindow(root, track, simulator,
                      lambda: state.view, on_stop)
    yield SimpleNamespace(window=window, world=world, car=car, state=state, root=root,
                          handlers=handlers)
    window._is_open = False  # a pending refresh must not draw on a destroyed window


# --- Helpers ------------------------------------------------------------------

def event_at(made, distance):
    """A mouse event on the middle of the lane."""
    x, y = made.window.map.pixels(made.world.lane.at(distance).middle)
    return SimpleNamespace(x=x, y=y)


def click(made, distance):
    made.window._on_press(event_at(made, distance))
    made.window._on_release(event_at(made, distance))


def drag(made, start, end):
    made.window._on_press(event_at(made, start))
    made.window._on_drag(event_at(made, end))
    made.window._on_release(event_at(made, end))


def hover(made, distance):
    made.window._on_motion(event_at(made, distance))
    made.window._draw_map()


def leave(made):
    made.window._on_leave(None)
    made.window._draw_map()


def tooltips(frame):
    return [button.tooltip for button in frame.winfo_children()]


def press(frame, tooltip):
    next(button for button in frame.winfo_children() if button.tooltip == tooltip).invoke()


def chosen(frame):
    return [button.tooltip for button in frame.winfo_children()
            if button.cget("background") == ar_icons.CHOSEN]


def chosen_tools(made):
    return [name for name, button in made.window.tools.items()
            if button.cget("background") == ar_icons.CHOSEN]


def drawn(made, kind, **wanted):
    """Items on the map that change with time, of one type and with these options."""
    canvas = made.window.canvas
    return [item for item in canvas.find_withtag("moving") if canvas.type(item) == kind
            and all(canvas.itemcget(item, name) == value for name, value in wanted.items())]


def light_bars(made, color):
    return [item for item in drawn(made, "line", fill=color)
            if float(made.window.canvas.itemcget(item, "width")) == 9]


def places_ahead(made):
    """The whole lap, beginning a good way ahead of the car."""
    first = made.world.front + 40
    return ((first + step) % made.world.lane.length
            for step in range(0, int(made.world.lane.length), 2))


def place_of(made, verdict, is_hidden=False, wanted=new_light(True)):
    # A place where the car is between the stop line and the light is close to the car.
    if verdict is Verdict.LATE and not is_hidden:
        return made.world.front + 2
    for distance in places_ahead(made):
        check = made.world.preview(wanted, distance)[1]
        if check.verdict is verdict and check.is_hidden is is_hidden:
            return distance
    raise AssertionError(f"no place with the verdict {verdict}")


def two_free_places(made):
    """Two places far from each other at which a light is simply allowed."""
    first = place_of(made, Verdict.ALLOWED)
    for distance in places_ahead(made):
        if (abs(made.world.lane.ahead(first, distance)) >= 80
                and made.world.preview(new_light(True), distance)[1].verdict is Verdict.ALLOWED):
            return first, distance
    raise AssertionError("no second place")


def add(made, wanted, distance):
    assert made.world.place(wanted, distance).is_allowed
    return made.world.objects[-1]


def drive_to(made, front):
    """Move the car of the world forward, step by step."""
    start, lane = made.world.front, made.world.lane
    for step, at in enumerate(np.arange(start, start + lane.ahead(start, front), 2.0)):
        made.world.advance_to(step / 10, lane.car_with_front_at(at))


# --- The buttons --------------------------------------------------------------

@pytest.mark.unit
def test_tool_buttons_have_icons_without_text(made):
    """TC-MAP-001: The six tool buttons are icons without text, each with a tooltip"""
    assert tuple(made.window.tools) == TOOLS
    for button in made.window.tools.values():
        assert button.find_all(), "no icon"
        assert [item for item in button.find_all() if button.type(item) == "text"] == []
        assert button.tooltip


def test_tooltip_appears_after_a_moment_and_goes_away(made):
    button = made.window.tools["crosswalk"]
    button._wait_for_tooltip()
    assert button.winfo_children() == []
    end_time = time.perf_counter() + 5
    while not button.winfo_children():
        assert time.perf_counter() < end_time, "no tooltip"
        made.root.update()
        time.sleep(0.01)
    label = button.winfo_children()[0].winfo_children()[0]
    assert label.cget("text") == "Crosswalk"
    button._hide_tooltip()
    assert button.winfo_children() == []


def test_leaving_before_the_tooltip_cancels_it(made):
    button = made.window.tools["stop"]
    button._wait_for_tooltip()
    button._hide_tooltip()
    time.sleep(ar_icons.TOOLTIP_AFTER_MS / 1000 + 0.1)
    made.root.update()
    assert button.winfo_children() == []


@pytest.mark.unit
@pytest.mark.parametrize("tool, starts_green", [("green light", True), ("red light", False)])
def test_light_offers_three_sides_with_both_chosen(made, tool, starts_green):
    """TC-MAP-002: A light offers left, both and right, and both is the default"""
    made.window.tools[tool].invoke()
    assert tooltips(made.window.choices) == ["Left side", "Both sides", "Right side"]
    assert chosen(made.window.choices) == ["Both sides"]
    assert made.window.wanted.sides is Sides.BOTH
    assert made.window.wanted.starts_green is starts_green
    for tooltip, sides in (("Left side", Sides.LEFT), ("Right side", Sides.RIGHT)):
        press(made.window.choices, tooltip)
        assert made.window.wanted.sides is sides
        assert chosen(made.window.choices) == [tooltip]


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_order_question_is_skipped_for_one_person(made, count):
    made.window.tools["pedestrians"].invoke()
    assert tooltips(made.window.choices) == ["1", "2", "3", "4"]
    press(made.window.choices, str(count))
    if count > 1:
        assert tooltips(made.window.choices) == ["Together", "One by one"]
        press(made.window.choices, "Together")
    assert tooltips(made.window.choices) == [
        f"{left} left, {right} right" for left, right in SPLITS_BY_COUNT[count]
    ] + ["Swap the sides"]
    assert made.window.wanted is None, "no ghost before the last answer"


@pytest.mark.unit
def test_eight_splits_and_the_mirror_give_all_fourteen_cases(made):
    """TC-MAP-003: The 8 splits and the mirror button give all 14 cases"""
    cases, offered = set(), 0
    for count in SPLITS_BY_COUNT:
        made.window.choose_people()
        made.window.choose_split(count, True)
        for mirrored in (False, True):
            splits = [tip for tip in tooltips(made.window.choices) if tip != "Swap the sides"]
            offered += 0 if mirrored else len(splits)
            for tip in splits:
                press(made.window.choices, tip)
                sides = [person.side for person in made.window.wanted.group]
                case = (sides.count(-1), sides.count(1))
                assert f"{case[0]} left, {case[1]} right" == tip
                cases.add(case)
            press(made.window.choices, "Swap the sides")
    assert offered == 8
    assert cases == {(left, count - left) for count in range(1, 5) for left in range(count + 1)}


@pytest.mark.parametrize("order, walks_together", [("Together", True), ("One by one", False)])
def test_mirror_swaps_the_chosen_split(made, order, walks_together):
    made.window.tools["pedestrians"].invoke()
    press(made.window.choices, "3")
    press(made.window.choices, order)
    press(made.window.choices, "2 left, 1 right")
    press(made.window.choices, "Swap the sides")
    assert chosen(made.window.choices) == ["1 left, 2 right"]
    assert sorted(person.side for person in made.window.wanted.group) == [-1, 1, 1]
    assert made.window.wanted.walks_together is walks_together


# --- Placing ------------------------------------------------------------------

@pytest.mark.unit
@pytest.mark.parametrize("tool", ["green light", "red light", "crosswalk"])
def test_click_places_and_puts_the_ghost_away(made, tool):
    """TC-MAP-004: A click places the object and puts the ghost away"""
    made.window.tools[tool].invoke()
    click(made, place_of(made, Verdict.ALLOWED))
    assert len(made.world.objects) == 1
    assert made.window.wanted is None
    assert tooltips(made.window.choices) == []
    assert chosen_tools(made) == []
    assert made.window.selected is None, "placing opens no menu"


@pytest.mark.unit
def test_refused_click_keeps_the_ghost_and_adds_nothing(made):
    """TC-MAP-005: A refused click keeps the ghost and adds nothing"""
    first = place_of(made, Verdict.ALLOWED)
    add(made, new_light(True), first)
    before = made.world.objects
    made.window.tools["green light"].invoke()
    click(made, first + 20)
    assert made.world.objects == before
    assert made.window.wanted is not None
    assert chosen_tools(made) == ["green light"]


def test_click_beside_the_track_places_nothing(made):
    made.window.tools["crosswalk"].invoke()
    made.window._on_press(SimpleNamespace(x=FAR_FROM_TRACK[0], y=FAR_FROM_TRACK[1]))
    assert made.world.objects == () and made.window.wanted is not None


def test_right_button_puts_the_ghost_away(made):
    made.window.tools["crosswalk"].invoke()
    made.window.cancel()
    assert made.window.wanted is None and chosen_tools(made) == []


@pytest.mark.unit
@pytest.mark.parametrize("verdict, is_hidden", [
    (Verdict.ALLOWED, False), (Verdict.LATE, False), (Verdict.LATE, True),
    (Verdict.REFUSED, False)])
def test_ghost_shows_whether_the_place_is_allowed(made, verdict, is_hidden):
    """TC-MAP-006: The ghost is green, orange or red, with an eye for a hidden light"""
    if verdict is Verdict.REFUSED:
        add(made, new_light(True), place_of(made, Verdict.ALLOWED))
        distance = made.world.objects[0].distance + 20
    else:
        distance = place_of(made, verdict, is_hidden)
    before = made.world.objects
    made.window.tools["green light"].invoke()
    hover(made, distance)
    assert len(light_bars(made, GHOST_COLORS[verdict])) == 2
    for other in set(GHOST_COLORS.values()) - {GHOST_COLORS[verdict]}:
        assert light_bars(made, other) == []
    eye = drawn(made, "line", fill="#d00000")
    assert bool(eye) is is_hidden
    assert made.world.objects == before, "a preview changes nothing"


def test_ghost_is_gone_when_the_mouse_leaves(made):
    made.window.tools["green light"].invoke()
    hover(made, place_of(made, Verdict.ALLOWED))
    assert light_bars(made, GHOST_COLORS[Verdict.ALLOWED])
    leave(made)
    assert drawn(made, "line", fill=GHOST_COLORS[Verdict.ALLOWED]) == []


@pytest.mark.unit
def test_forbidden_parts_only_while_a_light_is_placed_or_dragged(made):
    """TC-MAP-007: The forbidden parts show only while a light is placed or dragged"""
    first, second = two_free_places(made)
    add(made, new_light(True), first)
    add(made, new_light(False), second)

    def forbidden():
        made.window._draw_map()
        return len(drawn(made, "polygon", fill=FORBIDDEN_COLOR))

    assert forbidden() == 0
    made.window.tools["crosswalk"].invoke()
    assert forbidden() == 0
    made.window.tools["red light"].invoke()
    assert forbidden() == 2
    made.window.cancel()
    assert forbidden() == 0
    made.window._on_press(event_at(made, first))
    assert forbidden() == 0, "a press alone is no drag"
    made.window._on_drag(event_at(made, first + 10))
    made.window._on_leave(None)
    assert forbidden() == 1, "the place of the dragged light is free"
    made.window._on_release(event_at(made, first))
    assert forbidden() == 0


# --- Dragging -----------------------------------------------------------------

@pytest.mark.unit
def test_dragging_moves_the_object_and_starts_it_again(made):
    """TC-MAP-008: Dragging moves an object and puts it back to its start state"""
    first, second = two_free_places(made)
    light = add(made, new_light(True), first)
    made.world.note_seen(ObjectKind.LIGHT, light.feet()[0])
    made.world.advance_to(1.0, made.car)  # long enough for yellow
    assert made.world.find(light.number).phase is Phase.YELLOW
    drag(made, first, second)
    moved = made.world.find(light.number)
    assert made.world.lane.ahead(second, moved.distance) == pytest.approx(0, abs=1)
    assert moved.phase is Phase.GREEN_UNSEEN and moved.seen_at is None
    assert made.window.dragged is None and made.window.selected is None


def test_drag_to_a_refused_place_changes_nothing(made):
    first, second = two_free_places(made)
    add(made, new_light(True), first)
    add(made, new_light(True), second)
    before = made.world.objects
    drag(made, second, first + 20)
    assert made.world.objects == before


def test_drag_off_the_track_changes_nothing(made):
    first = place_of(made, Verdict.ALLOWED)
    add(made, new_light(True), first)
    before = made.world.objects
    made.window._on_press(event_at(made, first))
    outside = SimpleNamespace(x=FAR_FROM_TRACK[0], y=FAR_FROM_TRACK[1])
    made.window._on_drag(outside)
    made.window._on_release(outside)
    assert made.world.objects == before


# --- The menu -----------------------------------------------------------------

@pytest.mark.unit
@pytest.mark.parametrize("movement", [0, ar_window.DRAG_PIXELS - 2])
def test_short_press_opens_the_menu(made, movement):
    """TC-MAP-009: A short press on an object opens its menu and does not move it"""
    first = place_of(made, Verdict.ALLOWED)
    light = add(made, new_light(True), first)
    before = made.world.objects
    start = event_at(made, first)
    end = SimpleNamespace(x=start.x + movement, y=start.y)
    made.window._on_press(start)
    made.window._on_drag(end)
    made.window._on_release(end)
    assert made.window.selected == light.number
    assert tooltips(made.window.menu)[:2] == ["Delete", "Works"]
    assert made.window.canvas.itemcget(made.window._menu_item, "state") == "normal"
    assert made.world.objects == before


def test_press_on_the_empty_track_closes_the_menu(made):
    light = add(made, new_light(True), place_of(made, Verdict.ALLOWED))
    made.window.open_menu(light.number)
    click(made, light.distance + 60)
    assert made.window.selected is None and tooltips(made.window.menu) == []


@pytest.mark.unit
def test_trash_deletes_and_a_double_click_is_harmless(made):
    """TC-MAP-010: The trash deletes one object, and a double click does no harm"""
    first, second = two_free_places(made)
    light = add(made, new_light(True), first)
    other = add(made, new_light(True), second)
    click(made, first)
    trash = made.window.menu.winfo_children()[0]
    trash.invoke()
    trash.invoke()
    click(made, first)
    assert made.world.objects == (other,)
    assert [event.name for event in made.world.events].count("deleted") == 1
    assert made.window.selected is None and made.window.error is None
    assert made.world.find(light.number) is None


@pytest.mark.parametrize("fault", [fault for fault in Fault if fault is not Fault.NONE])
def test_fault_and_repair_from_the_menu(made, fault):
    light = add(made, new_light(True), place_of(made, Verdict.ALLOWED))
    made.window.open_menu(light.number)
    assert chosen(made.window.menu) == ["Works"]
    press(made.window.menu, fault.value.capitalize())
    assert made.world.find(light.number).fault is fault
    assert made.window.selected is None, "the menu closes after an answer"
    made.window.open_menu(light.number)
    assert chosen(made.window.menu) == [fault.value.capitalize()]
    press(made.window.menu, "Works")
    assert made.world.find(light.number).fault is Fault.NONE


def test_no_yellow_is_not_offered_for_a_light_that_starts_red(made):
    light = add(made, new_light(False), place_of(made, Verdict.ALLOWED))
    made.window.open_menu(light.number)
    offered = tooltips(made.window.menu)
    assert Fault.NO_YELLOW.value.capitalize() not in offered
    assert len(offered) == 2 + len(Fault) - 2  # trash, works and the four other faults


@pytest.mark.parametrize("tooltip, leaving", [
    ("Stays", Leaving.STAY), ("Disappears after the car", Leaving.AFTER_PASSING),
    (f"Disappears {config.DISAPPEAR_AFTER:g} s after it was seen", Leaving.AFTER_TIME)])
def test_leaving_from_the_menu(made, tooltip, leaving):
    crosswalk = add(made, new_crosswalk(1, 1), place_of(made, Verdict.ALLOWED,
                                                        wanted=new_crosswalk()))
    made.window.open_menu(crosswalk.number)
    assert chosen(made.window.menu) == ["Disappears after the car"]
    press(made.window.menu, tooltip)
    assert made.world.find(crosswalk.number).leaving is leaving


def test_menu_of_an_object_that_is_gone_does_not_open(made):
    made.window.open_menu(99)
    assert made.window.selected is None and tooltips(made.window.menu) == []


def test_menu_stays_on_the_map_for_every_place(made):
    width = int(made.window.canvas.cget("width"))
    height = int(made.window.canvas.cget("height"))
    for distance in range(0, int(made.world.lane.length), 10):
        thing = made.world.preview(new_light(True), distance)[0]
        made.window._place_menu(thing, 7 * (ar_window.MENU_ICON_SIZE + 6))
        x, y = made.window.canvas.coords(made.window._menu_item)
        half_width = 7 * (ar_window.MENU_ICON_SIZE + 6) / 2
        half_height = (ar_window.MENU_ICON_SIZE + 8) / 2
        assert half_width <= x <= width - half_width, distance
        assert half_height <= y <= height - half_height, distance


# --- Objects that disappear by themselves -------------------------------------

@pytest.mark.unit
@pytest.mark.parametrize("held", ["dragged", "menu"])
def test_object_that_disappears_while_it_is_held(made, held):
    """TC-MAP-011: An object may disappear while it is dragged or its menu is open"""
    first = place_of(made, Verdict.ALLOWED)
    light = add(made, new_light(True), first)
    made.window._on_press(event_at(made, first))
    if held == "dragged":
        made.window._on_drag(event_at(made, first + 10))
    else:
        made.window._on_release(event_at(made, first))
    made.world.delete(light.number)
    made.window._draw_map()
    assert made.window.dragged is None and made.window.selected is None
    assert tooltips(made.window.menu) == []
    assert made.window.canvas.itemcget(made.window._menu_item, "state") == "hidden"
    made.window._on_release(event_at(made, first + 10))
    made.window._draw_map()
    assert made.world.objects == () and made.window.error is None


def test_delete_all_removes_everything(made):
    first, second = two_free_places(made)
    add(made, new_light(True), first)
    add(made, new_light(False), second)
    made.window.open_menu(made.world.objects[0].number)
    made.window.tools["delete all"].invoke()
    assert made.world.objects == ()
    assert made.window.selected is None and made.window.wanted is None


def test_overdue_object_gets_a_warning_mark(made):
    light = add(made, new_light(True), place_of(made, Verdict.ALLOWED))
    made.world.set_fault(light.number, Fault.STUCK_RED)
    made.window._draw_map()
    assert drawn(made, "polygon", fill="#ffe000") == []
    drive_to(made, light.distance + 20)
    assert made.world.find(light.number).is_overdue
    made.window._draw_map()
    assert len(drawn(made, "polygon", fill="#ffe000")) == 1
    made.window.open_menu(light.number)
    press(made.window.menu, "Delete")
    assert made.world.objects == ()


def test_map_shows_objects_car_and_picture(made):
    first, second = two_free_places(made)
    add(made, new_light(True), first)
    add(made, new_crosswalk(2, 1), second)
    made.window._refresh()
    assert len(light_bars(made, LIGHT_COLOR)) == 2
    assert len(drawn(made, "polygon", fill=ar_icons.STRIPES)) > 0
    assert len(drawn(made, "oval", fill=ar_icons.PEOPLE)) == 3
    assert len(drawn(made, "polygon", fill=ar_window.CAR_COLOR)) == 1
    assert made.window.status.cget("text") == "speed 0"
    assert made.window.camera.cget("image")


@pytest.mark.parametrize("board", BOARDS)
def test_light_beside_the_edge_of_the_board_is_on_the_map(root, board):
    """Both poles of a light, with the whole width of its bar, at every place of the lane."""
    other = load_track(board)
    canvas = tk.Canvas(root)
    world = VirtualWorld(other, Lane(other).car_with_front_at(0.0))
    board_map = BoardMap(canvas, other, world.lane)
    size = np.array([int(canvas.cget("width")), int(canvas.cget("height"))])
    outside = []
    for distance in np.arange(0, world.lane.length, 2.0):
        light = world.preview(new_light(True), float(distance))[0]
        heading = light.place.heading
        across = np.array([-math.sin(heading), math.cos(heading)]) * config.LIGHT_HEAD_WIDTH / 2
        for foot in light.feet():
            pixels = np.reshape(board_map.pixels([foot - across, foot + across]), (-1, 2))
            if (pixels < 0).any() or (pixels > size).any():
                outside.append(float(distance))
    assert outside == []


# --- The end of the run -------------------------------------------------------

def use_key(made):
    made.handlers["<Key>"](SimpleNamespace(keysym="a"))


def use_button(made):
    made.window.tools["stop"].invoke()


def close_window(made):
    made.root.tk.call(made.root.protocol("WM_DELETE_WINDOW"))


@pytest.mark.unit
@pytest.mark.parametrize("way", [use_key, use_button, close_window],
                         ids=["key", "button", "close"])
def test_every_way_of_stopping_calls_on_stop_once(made, way):
    """TC-MAP-012: A key, the stop button and closing the window each stop the run once"""
    way(made)
    assert made.state.stops == 1
    way(made)
    made.window.stop()
    made.window._refresh()
    assert made.state.stops == 1


def test_window_ends_when_there_is_nothing_to_look_at(made):
    made.state.view = None
    made.window._refresh()
    made.window._refresh()
    assert made.state.stops == 1


@pytest.mark.integration
def test_error_in_a_callback_ends_the_window_and_is_raised(monkeypatch, track):
    car = Lane(track).car_with_front_at(20.0)
    simulator = SimpleNamespace(world=VirtualWorld(track, car), state=car, needs_start=False,
                                braking_zone=11.5)
    try:
        hidden = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"no screen for a window: {error}")
    hidden.withdraw()
    monkeypatch.setattr(ar_window.tk, "Tk", lambda: hidden)
    monkeypatch.setattr(tk, "_default_root", hidden)  # pictures belong to the default one
    hidden.after(5000, hidden.quit)  # so that a broken window fails and does not hang
    looks = []

    def look():
        looks.append(None)
        if len(looks) > 1:
            raise RuntimeError("the pipeline failed")
        return None, "start"

    with pytest.raises(RuntimeError, match="the pipeline failed"):
        ar_window.show_ar_window(track, simulator, look)
    assert len(looks) == 2


# --- The place of the real car ---------------------------------------------------------------

def test_first_click_shows_where_the_real_car_stands(shared_root):
    """A car without a known place asks for it. Only then a click places objects."""
    class UnknownCar:
        def __init__(self, simulator):
            self.world, self.state, self.needs_start = simulator.world, None, True
            self.braking_zone = simulator.braking_zone
            self.starts = []

        def start_at(self, distance):
            self.starts.append(distance)
            self.needs_start = False

    root = tk.Toplevel(shared_root)
    root.withdraw()
    track = load_track("white")
    car = UnknownCar(ArSimulator(track))
    window = ArWindow(root, track, car, lambda: (None, "State: wait"), lambda: None)
    try:
        assert window.status.cget("text") == ar_window.WHERE_IS_THE_CAR
        window.choose_crosswalk()
        x, y = window.map.pixels(car.world.lane.at(50.0).middle)
        event = tk.Event()
        event.x, event.y = round(x), round(y)
        window._on_press(event)  # too early: it was meant for an object
        assert car.starts == [] and window.wanted is not None
        window._asks_since -= config.AR_PAUSE_BEFORE_START
        window._on_press(event)
        assert car.starts == [pytest.approx(50.0, abs=0.5)] and car.world.objects == ()
        window._on_press(event)
        assert len(car.world.objects) == 1
    finally:
        window.stop()
        root.destroy()


def test_ghost_of_a_late_green_light_has_a_triangle_and_a_reason(made):
    """The user has to know why the car may pass the light on green."""
    window, lane = made.window, made.world.lane
    near = (made.world.front + 30.0) % lane.length
    for starts_green, has_warning in ((True, True), (False, False)):
        window.choose_light(starts_green)
        x, y = window.map.pixels(lane.at(near).middle)
        window._on_motion(SimpleNamespace(x=x, y=y))
        text = window._draw_map()
        triangles = [item for item in window.canvas.find_withtag("moving")
                     if window.canvas.type(item) == "polygon"
                     and window.canvas.itemcget(item, "fill") == "#ffe000"]
        assert bool(triangles) is has_warning
        assert ("before it changes" in text) is has_warning
        window.cancel()
