# tests/test_gui_place.py
"""Focus and place on the screens, with Kodi's own timing: setFocusId, reset, addItems and selectItem are carried out a
frame later, an empty list cannot hold focus, and Kodi then gives it to the window's default control, even a hidden one."""

import copy
import time

import pytest
import xbmc
import xbmcaddon
import xbmcgui

from helpers import FakeNet, fixture
from resources.lib import errors, media
from resources.lib.gui import actions, app as app_mod, fill, ids, lists, loader, title as title_view
from resources.lib.gui.cards import Card
from resources.lib.kodi import paths
from resources.lib.metadata.library import Library
from resources.lib.sources import availability
from resources.lib.storage.watching import WatchHistory

BACK, LEFT, RIGHT, UP, DOWN, OK, HOLD_OK = (xbmcgui.Action(n) for n in (92, 1, 2, 3, 4, 7, 117))
TOKEN = "eyJTESTTOKEN0000000000.eyJTESTPAYLOAD000000000.TESTSIGNATURE000000000"


class Later:
    """Loader threads that have not answered yet: jobs wait until run()."""

    def __init__(self):
        self.jobs = []

    def __call__(self, fn):
        self.jobs.append(fn)

    def run(self):
        while self.jobs:
            self.jobs.pop(0)()


class KodiList:
    """xbmcgui.ControlList: the script's own copy (size, getListItem) changes at once, the list on screen a frame later."""

    def __init__(self, kodi):
        self.kodi, self.own, self.items, self.selected = kodi, [], [], 0

    def reset(self):
        self.own = []
        self.kodi.queue.append((self._show, []))

    def addItems(self, items):
        self.own = self.own + list(items)
        self.kodi.queue.append((self._show, self.own))

    def _show(self, items):
        self.items, self.selected = items, 0

    def selectItem(self, index):
        self.kodi.queue.append((self._select, index))

    def _select(self, index):
        if 0 <= index < len(self.items):
            self.selected = index

    def getSelectedPosition(self):
        return self.selected if self.items else -1

    def size(self):
        return len(self.own)

    def getListItem(self, index):
        return self.own[index]


class Kodi:
    """The screen side of one window. frame() carries out what the script asked for."""

    def __init__(self, window, default, list_ids):
        self.window, self.default, self.queue = window, default, []
        self.lists = {control_id: KodiList(self) for control_id in list_ids}
        window.controls.update(self.lists)
        window.setFocusId = lambda control_id: self.queue.append((self.focus, control_id))

    def focus(self, control_id):
        if control_id not in self.lists or self.lists[control_id].items:  # Kodi refuses an empty list
            self.window.focus_id = control_id

    def frame(self, slow=False):
        """slow: Kodi draws after every single step, the worst that can happen."""
        while self.queue:
            step, value = self.queue.pop(0)
            step(value)
            if slow or not self.queue:
                focused = self.lists.get(self.window.focus_id)
                if focused is not None and not focused.items:
                    self.window.focus_id = self.default

    def press(self, action, focus=None, move=None):
        """A key: Kodi moves first, then tells the script."""
        self.frame()
        if focus is not None:
            self.window.focus_id = focus
        if move is not None:
            self.lists[self.window.focus_id].selected = move
        self.window.onAction(action)
        self.frame()

    def ok(self, focus, at=None):
        self.frame()
        self.window.focus_id = focus
        if at is not None:
            self.lists[focus].selected = at
        self.window.onClick(focus)
        self.window.onAction(OK)  # Kodi sends the key press after the click
        self.frame()


APP_LISTS = (ids.SIDEBAR, *ids.HOME_ROWS, *ids.GRIDS, ids.GRID_TABS, ids.SEARCH_RECENT, ids.SEARCH_FILMS, ids.SEARCH_SHOWS,
             *ids.RELATED_ROWS)


def film(n):
    return media.Title(media_type="movie", tmdb_id=n, title=f"Film {n}", overview="Plot.", backdrop=f"b{n}.jpg")


def continuing(*numbers):
    return lists.Page("Continue Watching", [Card(label=f"C{n}", action=("watch", "tv", n, 1, 1, 0)) for n in numbers])


def home_row(key):
    if key.startswith("continue"):
        return continuing(*range(8))
    return lists.Page(key, [Card(label=f"{key} {n}", action=("title", "movie", n)) for n in range(20)], False, "",
                      [film(n) for n in range(6)])


def titles(page_no, more, size=20):
    start = (page_no - 1) * size
    return lists.Page("Titles", [Card(label=f"S{n}", action=("title", "movie", n)) for n in range(start, start + size)], more)


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(lists, "home_row", lambda key: home_row(key))
    monkeypatch.setattr(lists, "hero_logos", lambda t: {})
    monkeypatch.setattr(lists, "genre_pictures", lambda t: {})
    calls = []

    def load(key, page_no=1):
        calls.append((key, page_no))
        return titles(page_no, more=page_no < 9)
    monkeypatch.setattr(lists, "load", load)
    window = app_mod.AppWindow("novaflix-app.xml", "", "Default", "1080i")
    kodi, later = Kodi(window, ids.HERO_PLAY, APP_LISTS), Later()
    a = app_mod.App(window, loader.Loader(spawn=later))
    window.app, a.kodi, a.later, a.calls = a, kodi, later, calls
    window.onInit()
    settle(a)
    return a


def settle(a, slow=False):
    """Everything asked for has arrived and is on screen."""
    while a.later.jobs or a.kodi.queue:
        a.later.run()
        a.kodi.frame(slow)


def opened(a, key):
    a.open_grid(key)
    settle(a)
    return a.kodi.lists[a.grid.cid]


def menu_answer(choice):
    xbmcgui.modal_scripts.append(lambda w: (w.getControl(ids.MENU_LIST).selectItem(choice), w.onClick(ids.MENU_LIST)))


# -- presses on what is not there (10) -----------------------------------------------------------------------------

def test_ok_while_a_list_loads_does_nothing(app, monkeypatch):
    monkeypatch.setattr(actions, "play_title", lambda title: pytest.fail("the hidden Home film was started"))
    opened(app, "popular_movies")
    app.kodi.press(DOWN, ids.GRID, 3)
    app.run(("grid", "genre:movie:28"))      # its list still loads: the emptied one lost the focus
    app.kodi.frame()
    assert app.window.focus_id == ids.HERO_PLAY
    app.kodi.ok(ids.HERO_PLAY)
    app.kodi.press(DOWN)
    settle(app)
    assert app.view == "grid" and app.stack == ["popular_movies", "genre:movie:28"]
    assert app.window.focus_id == ids.GRID


@pytest.mark.parametrize("control_id", [ids.HERO_INFO, ids.HOME_ROWS[1], ids.RELATED_ROWS[0], ids.SEARCH_BAR])
def test_controls_of_other_pages_do_nothing(app, monkeypatch, control_id):
    opened(app, "trending")
    monkeypatch.setattr(app, "run", lambda action: pytest.fail(f"ran {action}"))
    monkeypatch.setattr(actions, "search_keyboard", lambda: pytest.fail("keyboard"))
    app.window.onClick(control_id)


def test_a_second_ok_that_waited_under_the_title_page_is_dropped(app, monkeypatch):
    """Kodi runs a waiting press as soon as the title page waits in Kodi: it opened the page twice."""
    pages = []

    def open_title(media_type, tmdb_id):
        pages.append(tmdb_id)
        if len(pages) == 1:
            app.window.onClick(ids.GRID)
    monkeypatch.setattr(title_view, "open_title", open_title)
    opened(app, "trending")
    app.kodi.ok(ids.GRID, 4)
    assert pages == [4]


def test_ok_on_the_offer_of_an_empty_list_twice_opens_one_list(app, monkeypatch):
    monkeypatch.setattr(lists, "load", lambda key, page_no=1: titles(1, False, 0 if key == "mylist" else 20))
    opened(app, "mylist")
    assert app.window.focus_id == ids.GRID_EMPTY_ACTION
    app.window.onClick(ids.GRID_EMPTY_ACTION)
    app.window.onClick(ids.GRID_EMPTY_ACTION)
    assert app.stack == ["mylist", "trending"]


# -- lists go on (11) ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("column", range(8))
def test_a_list_goes_on_in_every_column(app, column):
    grid = opened(app, "popular_movies")
    app.window.focus_id = ids.GRID
    grid.selected = column
    for _ in range(25):
        rows_end = (len(grid.items) - 1) // 8
        at = min(grid.selected + 8, len(grid.items) - 1) if grid.selected // 8 < rows_end else grid.selected
        app.kodi.press(DOWN, move=at)
        settle(app)
    assert len(app.grid.cards) == 180 and not app.grid.more


# -- coming back to a list (26) ------------------------------------------------------------------------------------

@pytest.mark.parametrize("slow", [False, True])
def test_back_to_a_list_comes_back_to_the_same_card(app, monkeypatch, slow):
    monkeypatch.setattr(lists, "more_like_this", lambda t, i: lists.RelatedPage("x", [("r", [Card(label="q")])]))
    grid = opened(app, "popular_movies")
    app.window.focus_id = ids.GRID
    for at in (17, 33, 47):
        app.kodi.press(DOWN, move=at)
        settle(app)
    app.run(("more", "movie", 47))
    settle(app)
    app.calls.clear()
    app.kodi.press(BACK)
    settle(app, slow)
    assert app.view == "grid" and app.window.focus_id == ids.GRID
    assert grid.items[grid.selected].getLabel() == "S47"
    assert app.calls == [("popular_movies", n) for n in (1, 2, 3)] and app.grid.page == 3
    app.kodi.press(DOWN, move=55)
    settle(app)
    assert app.calls[-1] == ("popular_movies", 4) and len(grid.items) == 80 and grid.selected == 55
    app.kodi.press(BACK)
    settle(app)
    grid = opened(app, "popular_movies")     # from the menu again: from the start
    assert grid.selected == 0


def test_back_to_a_list_whose_later_page_fails_shows_what_there_is(app, monkeypatch):
    grid = opened(app, "popular_movies")
    app.window.focus_id = ids.GRID
    for at in (17, 33):
        app.kodi.press(DOWN, move=at)
        settle(app)
    app.run(("grid", "genre:movie:28"))
    settle(app)

    def load(key, page_no=1):
        if page_no > 1:
            raise errors.NetworkError("down")
        return titles(1, True)
    monkeypatch.setattr(lists, "load", load)
    app.kodi.press(BACK)
    settle(app)
    assert app.view == "grid" and len(grid.items) == 20 and grid.selected == 19
    assert app.grid.page == 1 and app.grid.more and app.window.focus_id == ids.GRID


def test_back_to_genres_and_to_more_like_this_and_to_a_search(app, monkeypatch):
    rows = [(f"Row {r}", [Card(label=f"R{r}-{n}", action=("title", "movie", 100 * r + n)) for n in range(6)]) for r in (1, 2)]
    monkeypatch.setattr(lists, "more_like_this", lambda t, i: lists.RelatedPage("x", copy.deepcopy(rows)))
    monkeypatch.setattr(lists, "search_results", lambda q: ([Card(label="F", action=("title", "movie", 1))],
                                                            [Card(label=f"T{n}", action=("title", "tv", n)) for n in range(5)]))
    monkeypatch.setattr(title_view, "open_title", lambda t, i: ("more", t, i))
    app.open_grid("search:x")
    settle(app)
    app.kodi.ok(ids.SEARCH_SHOWS, 3)
    settle(app)
    app.kodi.ok(ids.RELATED_ROWS[1], 4)
    settle(app)
    assert len(app.stack) == 3
    app.kodi.press(BACK)
    settle(app)
    assert app.window.focus_id == ids.RELATED_ROWS[1] and app.kodi.lists[ids.RELATED_ROWS[1]].selected == 4
    app.kodi.press(BACK)
    settle(app)
    assert app.view == "search" and app.window.focus_id == ids.SEARCH_SHOWS
    assert app.kodi.lists[ids.SEARCH_SHOWS].selected == 3
    tiles = opened(app, "genres")
    app.kodi.press(DOWN, ids.GRID_TILES, 9)
    app.run(("grid", "genre:movie:9"))
    settle(app)
    app.kodi.press(BACK)
    settle(app)
    assert app.window.focus_id == ids.GRID_TILES and tiles.selected == 9


def test_back_to_shows_after_a_title(app, monkeypatch):
    monkeypatch.setattr(lists, "search_results", lambda q: ([Card(label="F")], [Card(label="S1"), Card(label="S2")]))
    app.open_grid("search:x")
    settle(app)
    assert app.window.focus_id == ids.SEARCH_FILMS
    app.kodi.press(DOWN, ids.SEARCH_SHOWS, 1)
    app.window.onInit()                      # the title page closed; Kodi restored the focus itself
    app.kodi.frame()
    assert app.window.focus_id == ids.SEARCH_SHOWS


# -- lists refreshed in place (26, 36) -----------------------------------------------------------------------------

@pytest.mark.parametrize("slow", [False, True])
def test_continue_watching_keeps_focus_and_title(app, monkeypatch, slow):
    row = app.kodi.lists[ids.HOME_ROWS[0]]
    app.kodi.press(RIGHT, ids.HOME_ROWS[0], 5)
    monkeypatch.setattr(lists, "home_row", lambda key: continuing(5, 0, 1, 2, 3, 4, 6, 7))
    app._refresh()                           # C5 was played: it is the first now
    settle(app, slow)
    assert app.window.focus_id == ids.HOME_ROWS[0] and row.items[row.selected].getLabel() == "C5"
    app.kodi.press(RIGHT, move=3)
    monkeypatch.setattr(lists, "home_row", lambda key: continuing(5, 0, 1, 3, 4, 6, 7))
    app._refresh()                           # C2 is watched to its end: the next card takes its place
    settle(app, slow)
    assert app.window.focus_id == ids.HOME_ROWS[0] and row.items[row.selected].getLabel() == "C3"


def test_two_fills_within_one_frame_keep_the_place(app, monkeypatch):
    """The saved cards and the full row arrive before Kodi has carried out the first fill."""
    row = app.kodi.lists[ids.HOME_ROWS[0]]
    app.kodi.press(RIGHT, ids.HOME_ROWS[0], 6)
    monkeypatch.setattr(lists, "home_row", lambda key: continuing(6, 0, 1, 2, 3, 4, 5, 7))
    app._refresh()
    app.later.run()
    app.kodi.frame()
    assert row.items[row.selected].getLabel() == "C6" and row.selected == 0


def test_a_row_without_focus_does_not_take_it(app):
    app.kodi.press(DOWN, ids.HOME_ROWS[2], 4)
    app._refresh()
    settle(app)
    assert app.window.focus_id == ids.HOME_ROWS[2]


def test_the_last_continue_card_gone_moves_focus_to_the_hero(app, monkeypatch):
    app.kodi.press(RIGHT, ids.HOME_ROWS[0], 0)
    monkeypatch.setattr(lists, "home_row", lambda key: lists.Page("Continue Watching", []))
    app._refresh()
    settle(app)
    assert app.window.focus_id == ids.HERO_PLAY


def test_an_older_slower_answer_does_not_replace_a_newer_one(app, monkeypatch):
    app._refresh()
    older, app.later.jobs = app.later.jobs, []
    monkeypatch.setattr(lists, "home_row", lambda key: continuing(1, 2))
    app._refresh()
    settle(app)
    monkeypatch.setattr(lists, "home_row", home_row)
    for job in older:
        job()
    settle(app)
    assert [i.getLabel() for i in app.kodi.lists[ids.HOME_ROWS[0]].items] == ["C1", "C2"]


@pytest.mark.parametrize("slow", [False, True])
def test_my_list_keeps_focus_and_card_after_a_title(app, monkeypatch, slow):
    monkeypatch.setattr(title_view, "open_title", lambda t, i: None)
    monkeypatch.setattr(lists, "load", lambda key, page_no=1: titles(1, False))
    grid = opened(app, "mylist")
    left = titles(1, False)
    del left.cards[2]                        # another title was removed: the card moves up
    monkeypatch.setattr(lists, "load", lambda key, page_no=1: left)
    app.kodi.ok(ids.GRID, 7)
    assert grid.items and app.window.properties["loading"] == ""  # the list on screen stays until the new one is there
    settle(app, slow)
    assert app.window.focus_id == ids.GRID and grid.items[grid.selected].getLabel() == "S7" and grid.selected == 6


def test_my_list_emptied_offers_trending_and_filled_again_takes_focus(app, monkeypatch):
    monkeypatch.setattr(lists, "load", lambda key, page_no=1: titles(1, False, 1))
    opened(app, "mylist")
    monkeypatch.setattr(lists, "load", lambda key, page_no=1: titles(1, False, 0))
    app._refresh()
    settle(app)
    assert app.window.properties["grid_empty_action"] and app.window.focus_id == ids.GRID_EMPTY_ACTION
    monkeypatch.setattr(lists, "load", lambda key, page_no=1: titles(1, False, 3))
    app._refresh()
    settle(app)
    assert app.window.properties["grid_empty"] == "" and app.window.focus_id == ids.GRID


def test_an_error_while_my_list_refreshes_keeps_the_page(app, monkeypatch):
    monkeypatch.setattr(lists, "load", lambda key, page_no=1: titles(1, False))
    grid = opened(app, "mylist")

    def down(key, page_no=1):
        raise errors.NetworkError("down")
    monkeypatch.setattr(lists, "load", down)
    app.kodi.press(RIGHT, ids.GRID, 4)
    app._refresh()
    settle(app)
    assert app.view == "grid" and len(grid.items) == 20 and grid.selected == 4 and app.window.focus_id == ids.GRID
    assert "internet" in xbmcgui.notifications[-1][1]


def test_explore_opens_in_place_with_focus_on_it(app):
    app.kodi.ok(ids.SIDEBAR, 4)
    settle(app, slow=True)
    assert app.window.focus_id == ids.SIDEBAR and app.kodi.lists[ids.SIDEBAR].selected == 4


# -- Back in the menu, Retry (26, 36) ------------------------------------------------------------------------------

def test_back_in_the_menu_goes_to_the_page_and_the_next_back_leaves(app):
    app.kodi.press(BACK, ids.SIDEBAR)
    assert not app.window.closed and app.window.focus_id == ids.HERO_PLAY
    opened(app, "trending")
    app.kodi.press(BACK, ids.SIDEBAR_SETTINGS)
    assert app.view == "grid" and app.window.focus_id == ids.GRID
    app.kodi.press(BACK)
    assert app.view == "home" and not app.window.closed
    app.kodi.press(BACK)
    assert app.window.closed


def test_filters_that_match_nothing_can_be_changed_from_the_menu(app, monkeypatch):
    chip = Card(label="Sort", label2="Newest first", action=("chip", "popular_movies", "", "sort"))
    monkeypatch.setattr(lists, "load", lambda key, page_no=1: lists.Page("Popular movies", [], False, "Nothing.", chips=[chip]))
    opened(app, "popular_movies")
    app.kodi.press(BACK, ids.SIDEBAR)
    assert app.view == "grid" and app.window.focus_id == ids.GRID_CHIP_BUTTONS[0]


def test_more_like_this_does_not_open_the_menu_while_it_loads(app, monkeypatch):
    monkeypatch.setattr(lists, "more_like_this", lambda t, i: lists.RelatedPage("x", [("r", [Card(label="q")])]))
    opened(app, "trending")
    app.run(("more", "movie", 1))
    app.window.onInit()                      # of the page under the title page, delivered after it closed
    app.kodi.frame()
    assert app.window.focus_id != ids.SIDEBAR
    settle(app)
    assert app.window.focus_id == ids.RELATED_ROWS[0]


def down(key):
    if key.startswith("continue"):
        return lists.Page("Continue Watching", [])
    raise errors.NetworkError("down")


def test_retry_moves_focus_to_the_hero(app, monkeypatch):
    monkeypatch.setattr(lists, "home_row", down)
    app.show_home()
    settle(app)
    assert app.window.focus_id == ids.HOME_RETRY and app.window.properties["offline"]
    monkeypatch.setattr(lists, "home_row", home_row)
    app.kodi.ok(ids.HOME_RETRY)
    settle(app)
    assert app.window.properties["offline"] == "" and app.window.focus_id == ids.HERO_PLAY
    assert len(app.kodi.lists[ids.HOME_ROWS[1]].items) == 20


# -- loading states (27) -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("key", ["trending", "more:movie:1", "search:x"])
def test_back_while_a_page_loads_leaves_no_loading_behind(app, monkeypatch, key):
    monkeypatch.setattr(lists, "more_like_this", lambda t, i: lists.RelatedPage("x"))
    monkeypatch.setattr(lists, "search_results", lambda q: ([], []))
    app.open_grid(key)
    assert app.window.properties["loading"] == "true"
    app.kodi.press(BACK)
    settle(app)
    assert app.view == "home" and app.window.properties["loading"] == ""


@pytest.mark.parametrize("order", [("trending", "popular_tv", "popular_movies"), ("popular_movies", "popular_tv", "trending")])
def test_hero_takes_another_row_when_trending_fails(app, order):
    app.home.load()
    app.later.jobs.clear()
    app.window.setProperty("hero_title", "")
    for key in order:
        failed = key == "trending"
        page = None if failed else lists.Page(key, [], False, "", [film(50 if key == "popular_tv" else 90)])
        app.home._deliver(key, page, errors.NetworkError("down") if failed else None)
    assert app.window.properties["hero_title"] == "Film 50" and app.window.properties["offline"] == ""


@pytest.mark.parametrize("error", [errors.NetworkError("down"), lists.TmdbKeyMissing()])
def test_home_offers_retry_when_no_row_has_a_title(app, monkeypatch, error):
    def row(key):
        if key.startswith("continue"):
            return continuing(1)
        raise error
    xbmcgui.yesno_answers.append(False)
    monkeypatch.setattr(lists, "home_row", row)
    app.show_home()
    settle(app)
    assert app.window.properties["offline"] and app.window.focus_id == ids.HOME_RETRY
    app.kodi.ok(ids.HERO_PLAY)               # hidden behind the Retry page, titles of an earlier visit or not
    assert xbmc.builtins_executed == []


# -- the long-press menu (34) --------------------------------------------------------------------------------------

@pytest.mark.parametrize("leave", ["page", "window"])
def test_mark_as_watched_is_not_lost_when_the_owner_leaves_at_once(app, leave):
    opened(app, "trending")
    menu_answer(1)
    app.kodi.press(HOLD_OK, ids.GRID, 6)
    if leave == "page":
        app.kodi.press(BACK)
    else:
        app.close()
    settle(app)
    assert WatchHistory(paths.profile_dir()).states("movie", 6)[(0, 0)][2] is True


def test_adding_the_missing_key_from_a_list_does_not_close_novaflix(app, monkeypatch):
    def missing(key, page_no=1):
        raise lists.TmdbKeyMissing()
    from resources.lib.kodi import ui
    monkeypatch.setattr(lists, "load", missing)
    monkeypatch.setattr(ui, "open_settings", lambda: xbmcaddon.settings.update(tmdb_token=TOKEN))
    app.open_grid("trending")
    settle(app)
    assert app.view == "home" and not app.window.closed


# -- title page ----------------------------------------------------------------------------------------------------

def tmdb(tv=None, season_2=None):
    xbmcaddon.settings["tmdb_token"] = TOKEN
    return (FakeNet().route("/3/tv/1396/season/1", fixture("tmdb/tv_1396_season_1.json"))
            .route("/3/tv/1396/season/2", season_2 or fixture("tmdb/tv_1396_season_2.json"))
            .route("/3/tv/1396/season/", {"episodes": []})
            .route("/3/tv/1396", tv or fixture("tmdb/tv_1396.json")))


def numbers(season):
    return [e["episode_number"] for e in fixture(f"tmdb/tv_1396_season_{season}.json")["episodes"]]


def watch(season, episodes):
    WatchHistory(paths.profile_dir()).mark_many("tv", 1396, [(season, n) for n in episodes])


@pytest.fixture
def page(monkeypatch):
    monkeypatch.setattr(availability, "check", lambda *a: availability.Availability(availability.AVAILABLE))

    def build():
        window = title_view.TitleWindow("novaflix-show.xml", "", "Default", "1080i")
        kodi, later = Kodi(window, ids.SHOW_PLAY, (ids.SHOW_SEASON, ids.SHOW_EPISODES)), Later()
        p = title_view.TitlePage(window, "tv", 1396, loader.Loader(spawn=later))
        window.page, p.kodi, p.later = p, kodi, later
        window.onInit()
        settle(p)
        return p
    return build


def test_a_finished_season_opens_on_the_next_one(page):
    tmdb()
    watch(1, numbers(1))
    p = page()
    assert (p.window.properties["season_label"], p.window.properties["play_label"]) == ("Season 2", "Play S2 E1")
    assert p.kodi.lists[ids.SHOW_SEASON].selected == 1
    watch(2, numbers(2))                     # everything there is has been watched: as before, its last season
    p = page()
    assert (p.window.properties["season_label"], p.window.properties["play_label"]) == ("Season 2", "Play S2 E1")


def test_a_finished_season_stays_open_while_the_next_has_not_aired(page):
    later = copy.deepcopy(fixture("tmdb/tv_1396_season_2.json"))
    for episode in later["episodes"]:
        episode["air_date"] = "2099-01-01"
    tmdb(season_2=later)
    watch(1, numbers(1))
    assert page().window.properties["season_label"] == "Season 1"


def test_a_next_season_that_cannot_be_read_does_not_close_the_page(page):
    tmdb()
    watch(1, numbers(1))
    net = tmdb()
    net.routes = [r for r in net.routes if r[0] != "/3/tv/1396/season/2"]
    net.routes.insert(0, ("/3/tv/1396/season/2", None, OSError("down"), 200))
    p = page()
    assert not p.window.closed and p.window.properties["season_label"] == "Season 1"


def test_the_last_episode_seen_moves_the_open_page_on(page):
    tmdb()
    watch(1, numbers(1)[:-1])
    p = page()
    assert p.window.properties["play_label"] == f"Play S1 E{numbers(1)[-1]}"
    xbmc.cond_visibility["Player.HasVideo"] = True
    p.tick()
    watch(1, numbers(1)[-1:])
    xbmc.cond_visibility["Player.HasVideo"] = False
    p.tick()
    settle(p)
    assert p.window.properties["play_label"] == "Play S2 E1" and p.kodi.lists[ids.SHOW_SEASON].selected == 1
    xbmc.cond_visibility["Player.HasVideo"] = True
    p.tick()
    xbmc.cond_visibility["Player.HasVideo"] = False
    p.kodi.ok(ids.SHOW_SEASON, 0)            # back to the finished season to see an episode again: it stays
    settle(p)
    p.tick()
    settle(p)
    assert p.window.properties["season_label"] == "Season 1"


def test_the_row_opens_at_the_episode_play_starts_and_keeps_the_owners_place(page):
    tmdb()
    watch(1, numbers(1)[:4])
    p = page()
    row = p.kodi.lists[ids.SHOW_EPISODES]
    assert p.window.properties["play_label"] == "Play S1 E5" and row.selected == 4
    p.refresh()
    p.refresh()                              # twice before Kodi has carried out the first
    settle(p)
    assert row.selected == 4
    p.kodi.press(RIGHT, ids.SHOW_EPISODES, 1)
    menu_answer(0)
    p.kodi.press(HOLD_OK)                    # marked: the row is filled again
    settle(p)
    assert row.selected == 1 and p.window.focus_id == ids.SHOW_EPISODES


def test_the_row_never_stands_empty_while_its_cards_are_built(page, monkeypatch):
    tmdb()
    p = page()
    p.kodi.press(RIGHT, ids.SHOW_EPISODES, 3)
    real = title_view.items.to_listitems

    def build(cards):
        p.kodi.frame()                       # a slow stick draws meanwhile
        assert p.kodi.lists[ids.SHOW_EPISODES].items
        return real(cards)
    monkeypatch.setattr(title_view.items, "to_listitems", build)
    p.refresh()
    p.kodi.frame(slow=True)
    assert p.window.focus_id == ids.SHOW_EPISODES and p.kodi.lists[ids.SHOW_EPISODES].selected == 3


def test_a_new_season_opens_at_its_own_card(page):
    tmdb()
    watch(2, numbers(2)[:2])
    time.sleep(0.02)
    WatchHistory(paths.profile_dir()).save_position("tv", 1396, 1, 1, 300, 2800)
    p = page()
    row, tabs = p.kodi.lists[ids.SHOW_EPISODES], p.kodi.lists[ids.SHOW_SEASON]
    p.kodi.press(RIGHT, ids.SHOW_EPISODES, 5)
    p.kodi.ok(ids.SHOW_SEASON, 1)
    settle(p, slow=True)
    assert p.window.properties["play_label"] == "Play S2 E3" and row.selected == 2
    assert p.window.focus_id == ids.SHOW_SEASON and tabs.selected == 1
    assert [i.properties["current"] for i in tabs.items[:3]] == ["", "true", ""]


@pytest.mark.parametrize("last,season", [(2, "Season 3"), (0, "Season 1")])
def test_the_last_of_two_quick_season_picks_wins(page, last, season):
    tmdb()
    p = page()
    p.kodi.ok(ids.SHOW_SEASON, 1)
    p.kodi.ok(ids.SHOW_SEASON, last)
    for job in reversed(p.later.jobs[:]):    # the first pick answers last
        job()
    p.later.jobs.clear()
    settle(p)
    assert p.window.properties["season_label"] == season and p.window.properties["loading"] == ""


def test_no_focus_at_all_is_no_error():
    class Window:
        def getFocusId(self):
            raise RuntimeError("No control in this window has focus")
    assert fill.focus_id(Window()) == 0
