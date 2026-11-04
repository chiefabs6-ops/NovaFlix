"""Search screen (board 6): search bar, From phone, recent searches, Films and Shows rows."""

import pytest
import xbmcaddon
import xbmcgui

from helpers import FakeNet, fixture
from resources.lib.gui import app as app_mod, ids, lists, loader
from resources.lib.kodi import paths
from resources.lib.storage import searches

TOKEN = "eyJTESTTOKEN0000000000.eyJTESTPAYLOAD000000000.TESTSIGNATURE000000000"


@pytest.fixture
def app(monkeypatch):
    xbmcaddon.settings["tmdb_token"] = TOKEN
    (FakeNet().route("/3/genre/movie/list", fixture("tmdb/genre_movie.json"))
     .route("/3/genre/tv/list", fixture("tmdb/genre_tv.json"))
     .route("/3/search/multi", fixture("tmdb/search_multi_dune.json")))
    monkeypatch.setattr(lists, "home_row", lambda key: lists.Page(key, []))
    window = app_mod.AppWindow("novaflix-app.xml", "", "Default", "1080i")
    a = app_mod.App(window, loader.Loader(spawn=loader.inline))
    window.app = a
    window.onInit()
    return a


def labels(a, control_id):
    return [i.getLabel() for i in a.window.getControl(control_id).items]


def dune_split():
    results = fixture("tmdb/search_multi_dune.json")["results"]
    films = [r for r in results if r.get("media_type") == "movie"]
    shows = [r for r in results if r.get("media_type") == "tv"]
    return films, shows


def test_search_without_a_query_shows_the_bar_and_recent_searches(app):
    searches.remember(paths.profile_dir(), "severance")
    app.open_grid("search")
    w = app.window
    assert app.view == "search" and w.properties["view"] == "search"
    assert w.properties["search_query"] == "" and w.properties["search_placeholder"] == "Search films and shows"
    assert labels(app, ids.SEARCH_RECENT) == ["severance"]
    assert labels(app, ids.SEARCH_FILMS) == [] and labels(app, ids.SEARCH_SHOWS) == []
    assert w.properties["search_films_title"] == "" and w.getFocusId() == ids.SEARCH_BAR


def test_bar_searches_and_splits_films_and_shows(app):
    app.open_grid("search")
    xbmcgui.input_answers.append("dune")
    app.window.onClick(ids.SEARCH_BAR)
    films, shows = dune_split()
    w = app.window
    assert app.stack == ["search:dune"] and w.properties["search_query"] == "dune"
    assert labels(app, ids.SEARCH_FILMS) == [r["title"] for r in films]
    assert labels(app, ids.SEARCH_SHOWS) == [r["name"] for r in shows]
    assert w.properties["search_films_title"] == f"Films · {len(films)}"
    assert w.properties["search_shows_title"] == (f"Shows · {len(shows)}" if shows else "")
    assert searches.recent(paths.profile_dir())[0] == "dune" and w.getFocusId() == ids.SEARCH_FILMS


def test_recent_chip_runs_that_search_in_place(app):
    searches.remember(paths.profile_dir(), "dune")
    app.open_grid("search")
    app.window.getControl(ids.SEARCH_RECENT).selectItem(0)
    app.window.onClick(ids.SEARCH_RECENT)
    assert app.stack == ["search:dune"] and app.window.properties["search_query"] == "dune"
    app.window.onAction(xbmcgui.Action(92))
    assert app.view == "home"


def test_result_opens_the_title_page(app, monkeypatch):
    opened = []
    from resources.lib.gui import title
    monkeypatch.setattr(title, "open_title", lambda mt, i: opened.append((mt, i)))
    app.open_grid("search:dune")
    app.window.getControl(ids.SEARCH_FILMS).selectItem(0)
    app.window.onClick(ids.SEARCH_FILMS)
    films, _ = dune_split()
    assert opened == [("movie", films[0]["id"])]


def test_unpair_shows_only_with_a_paired_phone(app):
    from resources.lib.net import phone_keyboard
    app.open_grid("search")
    assert app.window.properties["search_paired"] == ""
    phone_keyboard.start(paths.profile_dir(), "127.0.0.1", pair=True)
    phone_keyboard.stop()
    app.open_grid("search")
    assert app.window.properties["search_paired"] == "true"


def test_nothing_found_says_so(app, monkeypatch):
    monkeypatch.setattr(lists, "search_results", lambda q: ([], []))
    app.open_grid("search:zzz")
    assert app.window.properties["search_empty"] == "No results for zzz"


def test_phone_search_opens_the_search_screen(app, monkeypatch):
    monkeypatch.setattr(app_mod.actions, "search_phone", lambda: "dune")
    app.open_grid("search")
    app.window.onClick(ids.SEARCH_PHONE)
    assert app.view == "search" and app.stack == ["search:dune"]
