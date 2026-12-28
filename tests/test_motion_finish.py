"""You finished a show (planning/decisions.md DEC-074): when the panel comes, what it does, and how it moves."""

import json
import xml.etree.ElementTree as ET

import pytest
import xbmc
import xbmcaddon
import xbmcgui

from resources.lib import errors, media
from resources.lib.gui import app as app_mod, finish, ids, lists, loader, title as title_view
from resources.lib.kodi import paths, ui
from resources.lib.metadata.library import Library
from resources.lib.playback import monitor as monitor_mod
from resources.lib.storage.watching import WatchHistory
from tools import gen_layouts

LAYOUT = gen_layouts.LAYOUTS + "/novaflix-finish.xml"
LENGTH = 3000.0
SHOW = 1396


def ended(**changes):
    seasons = [media.SeasonRef(1, episode_count=7), media.SeasonRef(2, episode_count=13), media.SeasonRef(0, episode_count=9)]
    return media.Title(**{"media_type": "tv", "tmdb_id": SHOW, "title": "Breaking Bad", "poster": "p.jpg", "status": "Ended",
                          "seasons": seasons, "last_aired": (2, 13, "2013-09-29"), **changes})


@pytest.fixture
def saved(monkeypatch):
    """What NovaFlix has saved about the show; the test may change it."""
    data = {"title": ended(), "more": [ended(tmdb_id=8)]}

    def title(self, media_type, tmdb_id):
        if data["title"] is None:
            raise errors.NetworkError("offline")
        return data["title"]
    monkeypatch.setattr(Library, "title", title)
    monkeypatch.setattr(Library, "cached_title", lambda self, *who: data["title"])
    monkeypatch.setattr(Library, "more_like_this", lambda self, *who: data["more"])
    return data


@pytest.fixture
def play(monkeypatch, saved):
    """One episode as the service sees it: the monitor plays it to `seconds`, then the video closes."""
    monkeypatch.setattr(monitor_mod.PlaybackMonitor, "_background", lambda self, target, *args: None)
    mon, watch = monitor_mod.PlaybackMonitor(paths.profile_dir()), finish.FinishWatch()
    ui.set_window_property(monitor_mod.GUI_PROPERTY, "true")

    def run(season=2, episode=13, seconds=LENGTH - 5, **announced):
        ui.set_window_property(monitor_mod.HANDOFF_PROPERTY,
                               json.dumps({"type": "tv", "id": SHOW, "season": season, "episode": episode, **announced}))
        mon.onPlayBackStarted()
        mon.onAVStarted()
        mon.session.prepare(LENGTH, [], None)
        watch.tick(mon.session)
        mon.onPlayBackSeek(seconds * 1000, 0)
        mon.onPlayBackStopped()
        watch.tick(mon.session)
    run.monitor, run.watch = mon, watch
    return run


def noted():
    return xbmcgui.window_properties.get(finish.NOTE_PROPERTY)


def leave_note(tmdb_id=SHOW, age=0):
    ui.set_window_property(finish.NOTE_PROPERTY, json.dumps({"id": tmdb_id, "at": finish._clock() - age}))


def panels():
    return [w for w in xbmcgui.xml_dialogs if w.xml_file == "novaflix-finish.xml"]


# -- the service's note ------------------------------------------------------------------------------

def test_the_last_episode_watched_to_the_end_leaves_a_note_with_ids_only(play):
    play()
    assert set(json.loads(noted())) == {"id", "at"} and finish.take() == SHOW


@pytest.mark.parametrize("how", [{"seconds": LENGTH / 2}, {"episode": 12}, {"season": 1, "episode": 7}, {"season": 0, "episode": 9}])
def test_no_note_half_watched_or_not_the_last_episode_of_all(play, how):
    play(**how)
    assert noted() is None


@pytest.mark.parametrize("changes,expected", [
    ({"status": "Canceled"}, True),
    ({"status": "Returning Series"}, False),                        # between two seasons
    ({"status": None}, False),
    ({"next_air": (3, 1, "2027-02-01")}, False),
    ({"last_aired": (0, 4, "2019-10-11")}, True),                   # what aired last was a special
    ({"last_aired": None}, True),
    ({"last_aired": None, "seasons": []}, False),
    ({"last_aired": (2, 14, "2013-10-06")}, False),
])
def test_only_a_show_that_is_over(play, saved, changes, expected):
    saved["title"] = ended(**changes)
    play()
    assert bool(noted()) is expected


def test_no_note_for_a_film_a_file_or_a_show_nothing_is_saved_of(play, saved):
    play(type="movie", id=9, season=0, episode=0)
    play(type="file", id=0)
    saved["title"] = None
    play()
    assert noted() is None


def test_no_note_for_a_rewatch(play):
    WatchHistory(paths.profile_dir()).mark("tv", SHOW, 2, 13, True)
    play()
    assert noted() is None


def test_a_mark_without_playing_leaves_no_note(play):
    WatchHistory(paths.profile_dir()).mark("tv", SHOW, 2, 13, True)
    play.watch.tick(None)
    assert noted() is None


def test_no_note_without_a_novaflix_window(play):
    ui.clear_window_property(monitor_mod.GUI_PROPERTY)
    play()
    assert noted() is None


def test_another_episode_starting_drops_the_note(play):
    play()
    play(episode=3, seconds=10)
    assert noted() is None


def test_the_service_runs_the_watch(monkeypatch):
    from resources.lib import service_main
    seen = []
    monkeypatch.setattr(finish.FinishWatch, "tick", lambda self, session: seen.append(session))
    monkeypatch.setattr(service_main, "housekeeping", lambda: None)
    service_main.run()
    assert seen == [None]


# -- the window's side -------------------------------------------------------------------------------

def test_an_old_or_unreadable_note_is_dropped():
    leave_note(age=finish.NOTE_MAX_AGE_S + 1)
    assert finish.take() is None and noted() is None
    ui.set_window_property(finish.NOTE_PROPERTY, "{")
    assert finish.take() is None and noted() is None


def test_a_note_for_another_show_is_dropped_on_a_title_page():
    leave_note(8)
    assert finish.take(("tv", SHOW)) is None and noted() is None
    leave_note(8)
    assert finish.take(("movie", 8)) is None and noted() is None


@pytest.mark.parametrize("busy", ["video", "popup", "starting"])
def test_the_note_waits_for_video_popup_and_play_route(busy):
    leave_note()
    if busy == "starting":
        ui._start_spinner()
    else:
        xbmc.cond_visibility["Player.HasVideo" if busy == "video" else finish.ANY_POPUP] = True
    assert finish.take() is None and noted()
    xbmc.cond_visibility.clear()
    ui.clear_window_property(ui._BUSY)
    assert finish.take() == SHOW and finish.take() is None   # once


@pytest.fixture
def app(monkeypatch, saved):
    monkeypatch.setattr(lists, "home_row", lambda key: lists.Page(key, []))
    monkeypatch.setattr(lists, "more_like_this", lambda *a: (_ for _ in ()).throw(OSError("offline")))
    window = app_mod.AppWindow("novaflix-app.xml", "", "Default", "1080i")
    a = app_mod.App(window, loader.Loader(spawn=loader.inline))
    window.app = a
    window.onInit()
    return a


def press(control_id):
    xbmcgui.modal_scripts.append(lambda w: w.onClick(control_id))


def test_the_app_shows_it_once_and_more_like_this_opens_that_page(app):
    leave_note()
    press(ids.FINISH_MORE)
    app.tick()
    app.tick()
    [panel] = panels()
    assert panel.properties == {"motion": "full", "title": "Breaking Bad", "poster": "p.jpg", "episodes": "2 seasons · 20 episodes",
                                "more": "true", "stage": "play"}
    assert app.view == "related" and app.stack == [f"more:tv:{SHOW}"]


@pytest.mark.parametrize("how", ["back", "close"])
def test_back_and_close_only_close_the_panel(app, how):
    leave_note()
    if how == "back":
        xbmcgui.modal_scripts.append(lambda w: w.onAction(xbmcgui.Action(92)))
    else:
        press(ids.FINISH_CLOSE)
    app.tick()
    assert panels()[0].closed and app.view == "home" and app.stack == []
    assert ui.back_is_held() is (how == "back")


def test_the_app_leaves_it_alone_while_something_is_on_top(app):
    leave_note()
    with app.busy():
        app.tick()
    assert not panels() and noted()


def test_the_tick_on_homes_card_comes_first(app, monkeypatch):
    leave_note()
    app.home.moves._start([xbmcgui.ListItem("card")])
    app.home.moves._over_at = float("inf")
    app.tick()
    assert not panels() and noted()
    app.home.moves.end()
    app.tick()
    assert len(panels()) == 1


def title_page():
    window = title_view.TitleWindow("novaflix-show.xml", "", "Default", "1080i")
    window.page = title_view.TitlePage(window, "tv", SHOW, loader.Loader(spawn=loader.inline))
    return window.page


@pytest.mark.parametrize("button,result", [(ids.FINISH_MORE, ("more", "tv", SHOW)), (ids.FINISH_CLOSE, None)])
def test_the_title_page_shows_it(saved, button, result):
    leave_note()
    page = title_page()
    press(button)
    page.tick()
    assert len(panels()) == 1 and page.result == result and page.window.closed is bool(result)


def test_the_tick_on_the_title_page_comes_first(saved):
    leave_note()
    page = title_page()
    page._before = ({}, {})          # the video has closed, the service has yet to say that it has saved
    page.tick()
    page._before = None
    page.moves._start([xbmcgui.ListItem("card")])
    page.moves._over_at = float("inf")
    page.tick()
    assert not panels() and noted()


@pytest.mark.parametrize("more,button", [([1], ids.FINISH_MORE), ([], ids.FINISH_CLOSE)])
def test_no_more_like_this_when_there_is_none(saved, more, button):
    saved["more"] = more
    finish.show(SHOW)
    assert panels()[0].focus_id == button and bool(panels()[0].properties["more"]) is bool(more)


def test_what_is_known_of_its_length(saved):
    for seasons, words in (([media.SeasonRef(1, episode_count=1)], "1 season · 1 episode"), ([media.SeasonRef(1)], "1 season"), ([], "")):
        saved["title"] = ended(seasons=seasons)
        finish.show(SHOW)
        assert panels()[-1].properties["episodes"] == words


def test_no_panel_when_the_show_cannot_be_read(saved):
    saved["title"] = None
    assert finish.show(SHOW) is False and not panels()


# -- the motion --------------------------------------------------------------------------------------

PLAYS = "String.IsEqual(Window.Property(stage),play)"


def animations():
    return list(ET.parse(LAYOUT).getroot().iter("animation"))


@pytest.mark.parametrize("setting,stage", [(0, "play"), (1, "still")])
def test_calm_has_no_big_motion(saved, setting, stage):
    """The motion starts once the window is there: Kodi shows none for what was set before that."""
    xbmcaddon.settings["animations"] = setting
    before = []
    xbmcgui.modal_scripts.append(lambda w: before.append(w.properties["stage"]))
    finish.show(SHOW)
    assert before == [stage]
    for a in animations():
        if a.text in ("WindowOpen", "WindowClose", "Focus"):
            continue                                      # the window's own short fade, a button's focus
        if a.get("time") == "0" and a.get("start") == a.get("end"):
            continue                                      # the tag's resting angle: it does not move
        assert a.get("condition") == PLAYS and a.text == "Conditional", ET.tostring(a)


def test_every_animation_is_over_within_1500_ms():
    assert animations()
    for a in animations():
        assert int(a.get("time", 0)) + int(a.get("delay", 0)) < 1500
