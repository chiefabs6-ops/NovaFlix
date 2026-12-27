"""After a video, a mark or a closed page a row shows the same cards with a few other words. They are written on the cards that
are there: new list items load their pictures again, and the row blinked (owner, 2026-12-27)."""

import os
import re

import pytest
import xbmcgui

from resources.lib.gui import app as app_mod, ids, items, lists, loader, wave
from resources.lib.gui.cards import Card
from resources.lib.kodi import paths
from resources.lib.sources import availability as av
from resources.lib.storage.watching import WatchHistory
from test_title_page import episodes, open_page, pick_season, tmdb

ROW = ids.HOME_ROWS[0]


@pytest.fixture
def written(monkeypatch):
    """(control, index) of every shown card that was changed."""
    calls, real = [], wave.shown_card
    monkeypatch.setattr(wave, "shown_card", lambda window, control, n: calls.append((control, n)) or real(window, control, n))
    return calls


# -- the title page --------------------------------------------------------------------------------------

def test_a_watched_episode_changes_its_card_in_place():
    tmdb()
    p = open_page("tv", 1396)
    before, control = list(episodes(p)), p.window.getControl(ids.SHOW_EPISODES)
    control.selectItem(2)
    WatchHistory(paths.profile_dir()).save_position("tv", 1396, 1, 1, 3000, 3000)
    WatchHistory(paths.profile_dir()).save_position("tv", 1396, 1, 2, 300, 3000)
    p.refresh()
    assert episodes(p) == before and control.getSelectedPosition() == 2
    first, second = before[:2]
    assert (first.properties["watched"], first.properties["tag"], first.properties["played"]) == ("true", "", "")
    assert (second.properties["watched"], second.properties["played"]) == ("", "10")


def test_the_same_page_again_writes_nothing(written):
    tmdb()
    p = open_page("tv", 1396)
    written.clear()
    p.refresh()
    assert written == []


def test_another_season_fills_the_row():
    tmdb()
    p = open_page("tv", 1396)
    before = list(episodes(p))
    pick_season(p, 1)
    assert not set(map(id, before)) & set(map(id, episodes(p)))


def test_a_film_shows_how_far_it_was_watched():
    tmdb()
    p = open_page("movie", 438631)
    before = list(episodes(p))
    WatchHistory(paths.profile_dir()).save_position("movie", 438631, 0, 0, 4000, 8000)
    p.refresh()
    assert episodes(p) == before and before[0].properties["played"] == "50"


# -- Home ------------------------------------------------------------------------------------------------

def card(n, **more):
    return Card(**{"label": f"Show {n}", "label2": "S2 E4 · Available", "wide": f"w{n}.jpg", "avail": "available",
                   "action": ("watch", "tv", n, 2, 4, 0), **more})


@pytest.fixture
def home(monkeypatch):
    rows = {"now": [card(1), card(2)]}
    monkeypatch.setattr(lists, "home_row", lambda key: lists.Page("Continue Watching", list(rows["now"]))
                        if key.startswith("continue") else lists.Page(key, []))
    window = app_mod.AppWindow("novaflix-app.xml", "", "Default", "1080i")
    window.app = app_mod.App(window, loader.Loader(spawn=loader.inline))
    window.onInit()

    def again(*cards):
        rows["now"] = list(cards)
        window.app.home.refresh_continue()
        return window.getControl(ROW).items
    again.app = window.app
    again.first = list(window.getControl(ROW).items)
    return again


def test_the_same_cards_leave_the_row_alone(home, written):
    assert home(card(1), card(2)) == home.first and written == []


def test_the_next_episode_is_written_on_the_card(home):
    shown = home(card(1, label2="S2 E5 · Available", action=("watch", "tv", 1, 2, 5, 0)), card(2))
    assert shown == home.first and shown[0].getLabel2() == "S2 E5 · Available"
    assert home.app.home.selected(ROW).action == ("watch", "tv", 1, 2, 5, 0)


def test_a_half_watched_episode_moves_its_bar_in_place(home):
    shown = home(card(1, position=600.0, duration=2400.0), card(2))
    assert shown == home.first and [i.properties["played"] for i in shown] == ["25", ""]


@pytest.mark.parametrize("cards", [(card(2), card(1)), (card(1),), (card(1), card(2, wide="new.jpg"))])
def test_other_cards_fill_the_row(home, cards):
    shown = home(*cards)
    assert [i.getLabel() for i in shown] == [c.label for c in cards] and not set(map(id, shown)) & set(map(id, home.first))


def test_what_this_page_found_out_is_not_checked_again(home, monkeypatch, written):
    """The saved row says "Checking..." once more: the answer found a moment ago stays, without a flicker."""
    asked = []
    monkeypatch.setattr(av, "check", lambda *key: asked.append(key) or av.Availability(av.AVAILABLE))

    def waiting():
        return card(1, label2="S2 E4 · Checking...", avail="checking", check=("tv", 1, 2, 4))
    home(waiting(), card(2))
    written.clear()
    shown = home(waiting(), card(2))
    assert asked == [("tv", 1, 2, 4)] and written == [] and "Checking" not in shown[0].getLabel2()


# -- the rule itself -------------------------------------------------------------------------------------

@pytest.fixture
def grid():
    window = xbmcgui.WindowXML("novaflix-app.xml", "", "Default", "1080i")

    def fill(cards):
        window.getControl(400).reset()
        window.getControl(400).addItems(items.to_listitems(cards))
        return window
    return fill


def test_many_changes_fill_the_list_again(grid):
    """Each word on a shown card waits for Kodi's lock: too many would make a Fire TV stick stutter."""
    old = [card(n) for n in range(60)]
    few = [card(n, watched=n < items.IN_PLACE_MAX) for n in range(60)]
    many = [card(n, watched=n <= items.IN_PLACE_MAX) for n in range(60)]
    assert items.update(grid(old), 400, old, few) and not items.update(grid(old), 400, old, many)


def test_a_list_that_is_not_what_it_was_is_filled_again(grid):
    old = [card(1), card(2)]
    window = grid(old)
    window.getControl(400).reset()   # Kodi or another page emptied it
    assert not items.update(window, 400, old, old) and not items.update(grid([]), 400, [], [])


def test_the_bars_read_what_can_be_changed_in_place():
    """ListItem.PercentPlayed only changes with a new list item."""
    layouts = os.path.join(os.path.dirname(__file__), "..", "plugin.video.novaflix", "resources", "skins", "Default", "1080i")
    for name in os.listdir(layouts):
        text = open(os.path.join(layouts, name), encoding="utf-8").read()
        assert "PercentPlayed" not in text, name
    assert re.search(r"<info>ListItem\.Property\(played\)</info>", open(os.path.join(layouts, "novaflix-show.xml"), encoding="utf-8").read())


def test_my_list_changes_in_place_after_a_title_page(home, monkeypatch):
    page = {"cards": [card(1, kind_label="Show"), card(2, kind_label="Show")]}
    monkeypatch.setattr(lists, "load", lambda key, page_no=1: lists.Page("My List", list(page["cards"])))
    a = home.app
    a.open_grid("mylist")
    control = a.window.getControl(ids.GRID)
    before = list(control.items)
    page["cards"] = [card(1, kind_label="Show", tag="new", tag_label="New"), card(2, kind_label="Show")]
    a.grid.refresh()
    assert control.items == before and before[0].properties["tag"] == "new" and a.grid.cards[0].tag == "new"
