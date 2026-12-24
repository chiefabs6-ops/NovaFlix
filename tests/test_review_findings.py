"""Findings of the review of 2026-12-24: races between Kodi's player, the service and the open pages."""

import pytest
import xbmc
import xbmcgui

from resources.lib.gui import ids, lists, title as title_view
from resources.lib.gui.cards import Card
from resources.lib.kodi import paths, ui
from resources.lib.sources import availability
from resources.lib.storage.watching import WatchHistory
from test_gui_place import app, home_row, numbers, page, settle, tmdb, watch  # noqa: F401 (fixtures)
from test_player_events import announce, fails_to_open  # noqa: F401
from test_player_monitor import LENGTH, NEXT_URL, mon, play_to, start, up_next  # noqa: F401

BACK = xbmcgui.Action(92)


def test_another_source_goes_on_at_the_same_place(mon, announce):
    """Resume at 25:00, Kodi could not play it, another source: it started at 0:00 and the saved place was lost."""
    from resources.lib import router
    from resources.lib.views import play
    announce(resume_s=1500)
    xbmcgui.yesno_answers.append(True)
    fails_to_open(mon)
    base, query = xbmc.builtins_executed[-1][len("RunPlugin("):-1].split("?")
    request = router.parse([base, "-1", "?" + query])
    assert play.resume_of(request, {"type": "tv", "id": 1396, "season": 1, "episode": 3}) == 1500


@pytest.mark.parametrize("press", [lambda d: d.onClick(9001), lambda d: d.onAction(BACK)], ids=["Cancel", "Back"])
def test_a_closed_up_next_never_plays_when_the_file_ends_at_once(mon, press):
    dialog = up_next(mon)
    press(dialog)
    xbmc.Player.playing = False
    mon.onPlayBackEnded()            # before the next tick
    mon.tick(6)
    assert NEXT_URL not in xbmc.builtins_executed


def _video(target, during=lambda: None):
    xbmc.cond_visibility["Player.HasVideo"] = True
    target.tick()
    settle(target)
    during()
    xbmc.cond_visibility["Player.HasVideo"] = False
    target.tick()                    # the page looks before the service has saved


@pytest.mark.parametrize("saved_sources", [False, True])
def test_the_season_moves_on_though_the_service_saves_a_moment_later(page, monkeypatch, saved_sources):
    tmdb()
    watch(1, numbers(1)[:-1])
    if saved_sources:
        monkeypatch.setattr(availability, "cached_episodes", lambda *a: {1: availability.Availability("available")})
    p = page()
    _video(p)
    watch(1, numbers(1)[-1:])
    settle(p)
    ui.say_saved()
    p.tick()
    settle(p)
    assert p.window.properties["play_label"] == "Play S2 E1"


def test_a_season_seen_before_stays_open_after_a_rewatch(page):
    tmdb()
    watch(1, numbers(1))
    watch(2, numbers(2))
    p = page()
    season = p.window.properties["season_label"]
    _video(p)
    ui.say_saved()
    p.tick()
    settle(p)
    assert p.window.properties["season_label"] == season


def test_the_service_says_when_it_has_saved(mon):
    start(mon)
    play_to(mon, 700, 0)
    before = ui.last_saved()
    mon.onPlayBackStopped()
    assert ui.last_saved() != before and WatchHistory(paths.profile_dir()).states("tv", 1396)[(1, 7)][0] == 700


def test_continue_watching_is_read_again_once_saved(app, monkeypatch):
    place = {"text": "old"}
    monkeypatch.setattr(lists, "home_row", lambda key: lists.Page("c", [
        Card(label=place["text"], action=("watch", "tv", 1, 1, 1, 0))]) if key.startswith("continue") else home_row(key))
    _video(app)
    settle(app)
    place["text"] = "new"
    ui.say_saved()
    app.tick()
    settle(app)
    assert app.kodi.lists[ids.HOME_ROWS[0]].items[0].getLabel() == "new"


def test_a_double_ok_opens_one_resume_popup(page):
    tmdb()
    WatchHistory(paths.profile_dir()).save_position("tv", 1396, 1, 1, 300, 2800)
    p, asked = page(), []

    def first(window):
        asked.append(window)
        p.window.onClick(ids.SHOW_EPISODES)     # the second press waited
        p.window.onAction(BACK)
    xbmcgui.modal_scripts.extend([first, asked.append])
    p.kodi.ok(ids.SHOW_EPISODES, 0)
    assert len(asked) == 1 and not p.window.closed


def test_back_that_waited_under_a_title_page_does_not_close_novaflix(app, monkeypatch):
    monkeypatch.setattr(title_view, "open_title", lambda *a: app.window.onAction(BACK))
    app.kodi.ok(ids.HOME_ROWS[1], 2)
    assert not app.closed


def test_a_film_that_failed_is_tried_again_without_season(mon, announce):
    announce(type="movie", id=9, season=0, episode=0, resume_s=60)
    xbmcgui.yesno_answers.append(True)
    fails_to_open(mon)
    assert xbmc.builtins_executed[-1] == "RunPlugin(plugin://plugin.video.novaflix/watch?type=movie&id=9&resume=60)"


# -- Up next stays Polish (owner, 2026-12-24) -------------------------------------------------------------------------------

def test_up_next_after_a_polish_source_asks_for_polish(mon):
    start(mon, audio="pl")
    play_to(mon, LENGTH - 80, 0)
    xbmcgui.xml_dialogs[-1].onClick(9000)
    mon.onPlayBackStopped()
    mon.tick(1)
    assert xbmc.builtins_executed[-1] == NEXT_URL.replace("&auto=1", "&lang=pl&auto=1")


EN, PL = "c" * 40, "d" * 40


@pytest.mark.parametrize("polish,ready,plays,opens", [
    (True, (EN, PL), PL, None), (True, (EN,), None, "Polish"), (False, (EN,), None, "English")],
    ids=["ready", "not ready", "no Polish"])
def test_what_up_next_does_with_polish(monkeypatch, polish, ready, plays, opens):
    import xbmcaddon
    import test_torbox
    import test_watch
    from resources.lib import router
    from resources.lib.views import play
    xbmcaddon.settings.update(torbox_api_key=test_torbox.KEY, tmdb_token=test_watch.TOKEN, torrentio_enabled=True)
    streams = [test_watch.stream(EN, "Dune.2021.2160p.WEB-DL.x265-GRP", "Dune.2021.2160p.mkv")]
    if polish:
        streams.append(test_watch.stream(PL, "Dune.2021.Lektor.PL.1080p.WEB-DL", "Dune.2021.PL.1080p.mkv"))
    test_watch.Net(test_torbox.FakeTorBox(cached=ready), streams)
    chosen = []
    monkeypatch.setattr(play, "resolve_choice", lambda resolver, c, *a: chosen.append(c.info_hash) or play.STOP)
    router.dispatch(["plugin://plugin.video.novaflix/watch", "-1", "?type=movie&id=438631&lang=pl&auto=1"])
    assert chosen == ([plays] if plays else [])
    assert bool(xbmcgui.select_calls) is bool(opens)
    if polish and opens:
        assert "Polish" in xbmcgui.select_calls[0][0]
    elif opens:
        assert "Polish" not in xbmcgui.select_calls[0][0]
