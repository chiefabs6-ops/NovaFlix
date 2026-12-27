"""Animations on Full: a new page's first cards arrive column by column, and Explore's entries unfold in the menu
(planning/decisions.md DEC-074). With Calm both are simply there."""

import os
import xml.etree.ElementTree as ET

import pytest
import xbmcaddon
import xbmcgui

from resources.lib.gui import app as app_mod, ids, lists, loader, motion, wave
from resources.lib.gui.cards import Card
from resources.lib.kodi import ui
from tools import gen_layouts

LEFT, RIGHT, DOWN, SELECT, BACK = 1, 2, 4, 7, 92
XML = os.path.join(gen_layouts.LAYOUTS, "novaflix-app.xml")
FIRST_SCREEN = ["s1"] + [str(n) for n in range(2, 9)] + [str(n) for n in range(1, 9)] + [""] * 4   # whole columns, two rows


def cards(n, start=0, **more):
    return [Card(label=f"T{i}", action=("title", "tv", i), **more) for i in range(start, start + n)]


@pytest.fixture
def found():
    """What a search finds: [films, shows]."""
    return [12, 10]


@pytest.fixture
def open_app(monkeypatch, found):
    chips = [Card(label="Genre", label2="Any", kind="chip", action=("chip", "trending", "", "genre"), state="default")]
    monkeypatch.setattr(lists, "home_row", lambda key: lists.Page(key, []))
    monkeypatch.setattr(lists, "load", lambda key, page=1, *a, **k: lists.Page(
        key, cards(20, 20 * (page - 1)), page < 2, chips=chips if key.startswith("trending") else []))
    monkeypatch.setattr(lists, "search_results", lambda q: (cards(found[0]), cards(found[1], 100)))
    monkeypatch.setattr(lists, "genre_pictures", lambda tiles: {})
    monkeypatch.setattr(lists, "more_like_this", lambda m, i: lists.RelatedPage("More like this", [("Films", cards(3)), ("More", cards(12, 50))]))

    def run():
        window = app_mod.AppWindow("novaflix-app.xml", "", "Default", "1080i")
        window.app = app_mod.App(window, loader.Loader(spawn=loader.inline))
        motion.mark(window)
        window.onInit()
        return window.app
    return run


def on():
    return bool(ui.get_window_property(motion.MOVES_PROPERTY))


def turns(a, control_id=ids.GRID):
    """The turn of each card with the mark of Kodi's Home window (gui/motion.py begin)."""
    mark = ui.get_window_property(motion.MOVES_PROPERTY)
    return [item.properties.get(wave.WAVE, "") if mark and item.properties.get(motion.MOVES) == mark else ""
            for item in a.window.getControl(control_id).items]


# -- cards in columns ------------------------------------------------------------------------------------

@pytest.mark.parametrize("key", ["trending", "popular_tv", "mylist", "continue", "genre:movie:28"])
def test_a_list_opens_column_by_column(open_app, key):
    a = open_app()
    a.open_grid(key)
    assert on() and turns(a) == FIRST_SCREEN
    assert a.window.focus_id == ids.GRID and a.window.getControl(ids.GRID).getSelectedPosition() == 0


def test_tiles_arrive_in_four_columns(open_app):
    a = open_app()
    a.open_grid("genres")
    assert turns(a, ids.GRID_TILES) == ["s1", "2", "3", "4"] + ["1", "2", "3", "4"] * 4


def test_a_chip_brings_a_new_list_and_keeps_the_focus(open_app):
    """A panel draws the focused look only while it has the focus, so the first card comes with its column."""
    a = open_app()
    a.open_grid("trending")
    a.on_action(xbmcgui.Action(RIGHT))
    assert not on()
    a.grid.chip_focus = "genre"
    a.grid.load("trending:genre=18")
    assert turns(a) == ["1"] + FIRST_SCREEN[1:] and a.window.focus_id in ids.GRID_CHIP_BUTTONS


def test_the_next_page_of_a_list_and_a_refresh_do_not_play_it_again(open_app):
    a = open_app()
    a.open_grid("mylist")
    a.on_action(xbmcgui.Action(DOWN))
    a.grid.page = 2
    a.grid._deliver("2:mylist", (lists.Page("My List", cards(20, 20)), 2), None)
    assert a.window.getControl(ids.GRID).size() == 40 and not on()
    a.grid.refresh()
    assert not on()


def test_back_to_a_list_has_no_wave(open_app):
    a = open_app()
    a.open_grid("trending")
    a.open_grid("more:tv:1")
    a.back()
    assert a.view == "grid" and not on()


def test_the_same_page_read_again_has_no_wave(open_app, monkeypatch):
    from resources.lib.gui import actions
    monkeypatch.setattr(actions, "add_magnet", lambda: None)
    a = open_app()
    a.open_grid("torbox")
    a.on_action(xbmcgui.Action(DOWN))
    a.run(("magnet",))
    assert not on()


@pytest.mark.parametrize("found,films,shows", [([12, 10], 9, 9), ([0, 3], 0, 3)])
def test_search_results_arrive_column_by_column(open_app, films, shows):
    a = open_app()
    a.open_grid("search:x")

    def row(n, size):
        return (["s1"] + [str(k) for k in range(2, 9)] + ["8"])[:n] + [""] * (size - n)
    assert turns(a, ids.SEARCH_FILMS) == row(films, films and 12) and turns(a, ids.SEARCH_SHOWS) == row(shows, 10 if films else 3)


def test_more_like_this_arrives_row_by_row_in_columns(open_app):
    a = open_app()
    a.open_grid("more:tv:1")
    assert turns(a, ids.RELATED_ROWS[0]) == ["s1", "2", "3"]
    assert turns(a, ids.RELATED_ROWS[1]) == FIRST_SCREEN[:8] + ["8"] + [""] * 3


@pytest.mark.parametrize("action", [LEFT, RIGHT, DOWN, BACK, 117])
def test_every_key_ends_it(open_app, action):
    a = open_app()
    a.open_grid("trending")
    a.window.onAction(xbmcgui.Action(action))
    assert not on()


def test_the_press_that_opened_the_page_does_not_end_it(open_app):
    a = open_app()
    a.open_grid("trending")
    a.window.onAction(xbmcgui.Action(SELECT))   # Kodi sends the key after its click
    assert on()


def test_it_ends_by_itself_and_when_the_window_comes_back(open_app, monkeypatch):
    a = open_app()
    a.open_grid("trending")
    a.tick()
    assert on()
    later = wave.time.monotonic() + wave.WAVE_S
    monkeypatch.setattr(wave.time, "monotonic", lambda: later)
    a.tick()
    assert not on()
    a.open_grid("popular_tv")
    a.window.onInit()   # a title page or a video closed
    assert not on()


@pytest.mark.parametrize("key", ["trending", "genres", "search:x", "more:tv:1"])
def test_calm_has_no_wave(open_app, key):
    xbmcaddon.settings["animations"] = 1
    a = open_app()
    a.open_grid(key)
    assert not on()


# -- Explore ---------------------------------------------------------------------------------------------

EXPLORE = len(app_mod.SIDEBAR)
OPENED = [""] * EXPLORE + ["open"] + [str(n) for n in range(1, len(app_mod.EXPLORE_ITEMS) + 1)]


def press_explore(a):
    a.window.setFocusId(ids.SIDEBAR)
    a.window.getControl(ids.SIDEBAR).selectItem(EXPLORE)
    a.window.onClick(ids.SIDEBAR)
    a.window.onAction(xbmcgui.Action(SELECT))


def test_explore_unfolds_and_closes_at_once(open_app):
    a = open_app()
    press_explore(a)
    assert turns(a, ids.SIDEBAR) == OPENED
    assert a.window.getControl(ids.SIDEBAR).getSelectedPosition() == EXPLORE and a.window.focus_id == ids.SIDEBAR
    press_explore(a)
    assert turns(a, ids.SIDEBAR) == [""] * (EXPLORE + 1)


def test_another_page_fills_the_open_menu_without_unfolding(open_app):
    a = open_app()
    press_explore(a)
    a.open_grid("more:tv:1")
    assert len(turns(a, ids.SIDEBAR)) == len(OPENED) and set(turns(a, ids.SIDEBAR)) == {""}


def test_calm_explore_is_simply_open(open_app):
    xbmcaddon.settings["animations"] = 1
    a = open_app()
    press_explore(a)
    assert len(turns(a, ids.SIDEBAR)) == len(OPENED) and set(turns(a, ids.SIDEBAR)) == {""}


def test_a_changed_setting_counts_at_once(open_app, monkeypatch):
    from resources.lib.gui import actions
    a = open_app()
    monkeypatch.setattr(actions, "open_settings", lambda: xbmcaddon.settings.__setitem__("animations", 1))
    a.run(("settings",))
    a.open_grid("trending")
    assert not on()


# -- the layouts -----------------------------------------------------------------------------------------

def moves(control_id, look):
    root = ET.parse(XML).getroot()
    [control] = [c for c in root.iter("control") if c.get("id") == str(control_id)]
    return [(a.get("condition"), [(e.get("type"), e.get("start"), e.get("end"), int(e.get("delay") or 0)) for e in a.findall("effect")])
            for layout in control.findall(look) for a in layout.iter("animation") if "Property(wave)" in (a.get("condition") or "")]


def turn(name):
    return f"String.IsEqual(ListItem.Property(wave),{name}) + {gen_layouts.MOVES_NOW}"


@pytest.mark.parametrize("control_id,columns,step,layouts", [
    (ids.GRID, 8, 60, 1), (ids.GRID_TILES, 4, 84, 2), (ids.SEARCH_FILMS, 8, 60, 1), (ids.SEARCH_SHOWS, 8, 60, 1),
    *[(row, 8, 60, 1) for row in ids.RELATED_ROWS]])
def test_each_column_has_its_delay(control_id, columns, step, layouts):
    wanted = [(turn(n + 1), [("fade", "0", "100", n * step), ("slide", "0,24", "0,0", n * step)]) for n in range(columns)]
    assert moves(control_id, "itemlayout") == wanted * layouts
    assert moves(control_id, "focusedlayout") == [(turn("s1"), wanted[0][1])] * layouts


def test_home_rows_have_no_columns():
    assert [m for row in ids.HOME_ROWS for look in ("itemlayout", "focusedlayout") for m in moves(row, look)] == []


def test_explores_entries_come_down_one_after_another_and_the_arrow_turns():
    assert moves(ids.SIDEBAR, "itemlayout") == [
        (turn(n + 1), [("fade", "0", "100", 30 + 28 * n), ("slide", "0,-22", "0,0", 30 + 28 * n)]) for n in range(7)]
    assert moves(ids.SIDEBAR, "focusedlayout") == [(turn("open"), [("rotate", "180", "0", 0)])]
