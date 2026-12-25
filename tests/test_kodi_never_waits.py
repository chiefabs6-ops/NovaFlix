"""Owner, 2026-12-24 (first seen in the sister add-on): Back pressed quickly after Play froze Kodi. Kodi's whole screen waited for the plugin call, the Back
made it kill the script, and the script needed the same screen. """

import json
import os
import re
import threading
import time

import pytest
import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin

from resources.lib import router
from resources.lib.gui import app as app_mod, dialogs, ids, lists, loader
from resources.lib.kodi import handover, ui

BASE = "plugin://plugin.video.novaflix/"
LIB = os.path.join(os.path.dirname(__file__), "..", "plugin.video.novaflix", "resources", "lib")
BACK = xbmcgui.Action(92)
WATCH = BASE + "watch?type=tv&id=1&s=1&e=2"
URL = "https://store.example/file.mkv?token=SECRET-TOKEN-1"


def test_no_window_of_novaflix_uses_playmedia():
    """Only the long-press menu of Kodi's own lists names it, and that call is answered at once."""
    found = []
    for folder, _, names in os.walk(LIB):
        for name in names:
            if name.endswith(".py"):
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    found += [name for line in f if re.search(r"executebuiltin\(.*PlayMedia", line)]
    assert found == []


@pytest.mark.parametrize("route", sorted(router.PLAYABLE))
def test_a_kodi_list_is_answered_before_anything_else_happens(monkeypatch, route):
    seen = []
    module, name = router.ROUTES[route].split(":")
    monkeypatch.setattr(__import__(module, fromlist=[name]), name,
                        lambda request: seen.append((request.handle, [(h, ok) for h, ok, _ in xbmcplugin.resolved])))
    router.dispatch([BASE + route, "5", "?type=tv&id=1&s=1&e=1"])
    assert seen == [(-1, [(5, False)])] and len(xbmcplugin.resolved) == 1


OPEN, CLOSE = "ActivateWindow(busydialognocancel)", "Dialog.Close(busydialognocancel)"


def test_play_starts_once_behind_a_spinner(monkeypatch):
    clock(monkeypatch, 100.0)
    ui.run_plugin(WATCH)
    clock(monkeypatch, 103.0)
    ui.run_plugin(WATCH)    # Back closed Kodi's spinner, then OK again: it is still starting
    assert xbmc.builtins_executed == [OPEN, f"RunPlugin({WATCH})"]
    ui.window_opens()
    ui.window_opens()                         # nothing left to close
    assert xbmc.builtins_executed[2:] == [CLOSE]


def test_the_service_ends_a_spinner_nobody_ends(monkeypatch):
    clock(monkeypatch, 100.0)
    ui.run_plugin(WATCH)
    ui.end_lost_spinner()
    assert CLOSE not in xbmc.builtins_executed
    clock(monkeypatch, 100.0 + ui.STARTING_S)
    ui.end_lost_spinner()
    assert xbmc.builtins_executed[-1] == CLOSE
    ui.run_plugin(WATCH)
    assert xbmc.builtins_executed[-1].startswith("RunPlugin(")


# -- Kodi's own lists -----------------------------------------------------------------------------------------------------

def test_play_from_here_searches_one_episode_only(monkeypatch):
    """Kodi goes on to the next item as soon as one is answered: only the first of them may open a search."""
    from resources.lib.views import watch
    started, waiting = [], []

    def choose(request):
        started.append(request.params["e"])
        for ep in waiting[:]:                 # Kodi starts the others while this one waits for the owner
            waiting.remove(ep)
            router.dispatch([BASE + "watch", ep, f"?type=tv&id=1&s=1&e={ep}"])
    monkeypatch.setattr(watch, "choose", choose)
    waiting += ["4", "5", "6"]
    router.dispatch([BASE + "watch", "3", "?type=tv&id=1&s=1&e=3"])
    assert started == ["3"] and [(h, ok) for h, ok, _ in xbmcplugin.resolved] == [(n, False) for n in (3, 4, 5, 6)]
    router.dispatch([BASE + "watch", "7", "?type=tv&id=1&s=1&e=7"])   # the first one is over: this is a new choice
    assert started == ["3", "7"]


def test_a_route_that_was_killed_does_not_block_the_next(monkeypatch):
    from resources.lib.router import Request
    clock(monkeypatch, 100.0)
    assert ui.begin_play_route(Request(-1, "watch"))
    clock(monkeypatch, 101.0)
    assert not ui.begin_play_route(Request(-1, "watch"))
    clock(monkeypatch, 101.0 + ui.ONE_ROUTE_S)
    assert ui.begin_play_route(Request(-1, "watch"))


class Stopped:
    def __init__(self, aborted):
        self.aborted = aborted

    def waitForAbort(self, seconds):
        assert 0.2 <= seconds <= 0.5
        return self.aborted


@pytest.mark.parametrize("aborted", [True, False])
def test_a_route_kodi_is_stopping_opens_no_window(monkeypatch, aborted):
    """Back before the answer: Kodi's screen stands still until the script has ended."""
    from resources.lib.views import watch
    started = []
    monkeypatch.setattr(watch, "choose", lambda request: started.append(1))
    router.dispatch([BASE + "watch", "5", "?type=tv&id=1&s=1&e=1"], Stopped(aborted))
    assert started == ([] if aborted else [1]) and xbmcplugin.resolved[-1][:2] == (5, False)
    assert not ui.is_starting() and ui._ROUTE not in xbmcgui.window_properties


def test_a_stopped_call_leaves_the_running_route_alone(monkeypatch):
    """"Play from here", then Back: it stops the next item's call, not the search of the first one."""
    clock(monkeypatch, 100.0)
    assert ui.begin_play_route(router.Request(3, "watch"), Stopped(False))
    clock(monkeypatch, 101.0)
    assert not ui.begin_play_route(router.Request(4, "watch"), Stopped(True))
    assert ui.is_starting()
    clock(monkeypatch, 102.0)
    assert not ui.begin_play_route(router.Request(5, "watch"), Stopped(False))


def test_a_view_that_does_not_load_ends_its_route(monkeypatch):
    monkeypatch.setitem(router.ROUTES, "watch", "resources.lib.views.no_such_view:choose")
    ui.run_plugin(WATCH)
    router.dispatch([BASE + "watch", "-1", "?type=tv&id=1&s=1&e=1"])
    assert not ui.is_starting() and ui._ROUTE not in xbmcgui.window_properties


def test_the_script_listens_for_a_stop_before_its_slow_imports():
    with open(os.path.join(LIB, "..", "..", "default.py"), encoding="utf-8") as f:
        text = f.read()
    assert text.index("xbmc.Monitor()") < text.index("from resources.lib")


def test_kodi_says_when_its_own_list_asked_to_resume():
    assert router.parse([BASE + "watch", "5", "?type=tv&id=1&s=1&e=2", "resume:true"]).resume
    assert not router.parse([BASE + "watch", "5", "?type=tv&id=1&s=1&e=2", "resume:false"]).resume
    assert not router.parse([BASE + "watch", "5", "?type=tv&id=1&s=1&e=2"]).resume


@pytest.mark.parametrize("params,resume,start", [
    ({}, True, 600), ({}, False, 0), ({"resume": "120"}, True, 120), ({"resume": "120"}, False, 120)])
def test_resume_from_a_kodi_list_starts_at_the_saved_position(params, resume, start):
    from resources.lib.kodi import paths
    from resources.lib.storage.watching import WatchHistory
    from resources.lib.views.play import resume_of
    WatchHistory(paths.profile_dir()).save_position("tv", 1, 1, 2, 600, 1400)
    assert resume_of(router.Request(-1, "watch", params, resume), {"type": "tv", "id": 1, "season": 1, "episode": 2}) == start


def test_a_torbox_file_resumes_where_kodi_saved_it():
    ui.play(URL, {}, {}, BASE + "rd/play?torrent=1&file=2", kodi_resumes=True)
    assert xbmc.Player.played[-1][1].properties["StartOffset"] == "-0.001"
    assert int(float("-0.001") * 1000) == -1   # Kodi's STARTOFFSET_RESUME
    ui.play(URL, {}, {}, BASE + "rd/play?torrent=1&file=2")
    assert "StartOffset" not in xbmc.Player.played[-1][1].properties


def test_the_spinner_goes_when_the_route_fails(monkeypatch):
    from resources.lib.views import watch
    monkeypatch.setattr(watch, "choose", lambda request: 1 / 0)
    ui.run_plugin(WATCH)
    router.dispatch([BASE + "watch", "-1", "?type=tv&id=1&s=1&e=2"])
    assert xbmc.builtins_executed[-1] == CLOSE and xbmcplugin.resolved == [] and not ui.is_starting()


# -- the stream's address -----------------------------------------------------------------------------------------------

def test_the_stream_is_played_through_a_short_call_and_its_address_is_never_readable():
    ui.play(URL, {"Title": "E2", "Episode": 2}, {"poster": "p.jpg"}, WATCH)
    address, item = xbmc.Player.played[-1]
    assert address.startswith(BASE + "play/ready?key=") and item.properties["original_listitem_url"] == WATCH
    readable = json.dumps([address, item.properties, item.path if hasattr(item, "path") else "", xbmcgui.window_properties])
    assert "SECRET" not in readable and "store.example" not in readable
    router.dispatch([BASE + "play/ready", "9", "?" + address.split("?", 1)[1]])
    handle, ok, stream = xbmcplugin.resolved[-1]
    assert (handle, ok, stream.path) == (9, True, URL)
    assert handover.PROPERTY not in xbmcgui.window_properties
    router.dispatch([BASE + "play/ready", "9", "?" + address.split("?", 1)[1]])  # once only
    assert xbmcplugin.resolved[-1][:2] == (9, False)


@pytest.mark.parametrize("key", ["", "zz", "00" * 16])
def test_a_wrong_key_plays_nothing(key):
    handover.put({"url": URL})
    assert handover.take(key) is None


def test_the_newer_of_two_streams_is_played():
    older, newer = handover.put({"url": "a"}), handover.put({"url": "b"})
    assert handover.take(older) is None and handover.take(newer) == {"url": "b"}


# -- Back pressed twice quickly --------------------------------------------------------------------------------------------

@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(lists, "home_row", lambda key: lists.Page(key, []))
    window = app_mod.AppWindow("novaflix-app.xml", "", "Default", "1080i")
    window.app = app_mod.App(window, loader.Loader(spawn=loader.inline))
    window.onInit()
    window.setFocusId(ids.HERO_PLAY)
    return window.app


def clock(monkeypatch, at):
    monkeypatch.setattr(ui.time, "monotonic", lambda: at)


def test_the_second_back_for_a_popup_does_not_close_novaflix(app, monkeypatch):
    clock(monkeypatch, 100.0)
    xbmcgui.modal_scripts.append(lambda w: w.onAction(BACK))
    dialogs.menu("x", ["a"])
    clock(monkeypatch, 100.3)
    app.window.onAction(BACK)
    assert not app.window.closed
    clock(monkeypatch, 101.0)
    app.window.onAction(BACK)
    assert app.window.closed


def test_back_while_a_route_starts_does_not_close_novaflix(app, monkeypatch):
    clock(monkeypatch, 100.0)
    ui.run_plugin(WATCH)
    for later in (100.2, 104.0, 112.0):      # the stick can take a while to start it
        clock(monkeypatch, later)
        app.window.onAction(BACK)
    assert not app.window.closed
    clock(monkeypatch, 100.0 + ui.STARTING_S)
    app.window.onAction(BACK)
    assert app.window.closed


def test_a_short_hold_never_shortens_a_longer_one(monkeypatch):
    clock(monkeypatch, 100.0)
    ui.hold_back(ui.OPENING_S)
    ui.hold_back(0.1)
    clock(monkeypatch, 101.9)
    assert ui.back_is_held()


def test_back_after_a_choice_counts_at_once(app, monkeypatch):
    clock(monkeypatch, 100.0)
    xbmcgui.modal_scripts.append(lambda w: w.onClick(ids.MENU_LIST))
    dialogs.menu("x", ["a"])
    app.window.onAction(BACK)
    assert app.window.closed


def test_back_while_the_video_opens_does_not_close_novaflix(app, monkeypatch):
    clock(monkeypatch, 100.0)
    ui.play(URL, {}, {}, WATCH)
    clock(monkeypatch, 101.5)
    app.window.onAction(BACK)
    assert not app.window.closed


def test_a_clock_that_started_again_holds_nothing(app, monkeypatch):
    clock(monkeypatch, 90000.0)
    ui.hold_back(ui.OPENING_S)
    clock(monkeypatch, 5.0)
    app.window.onAction(BACK)
    assert app.window.closed


# -- Finding sources stays up until the list is ---------------------------------------------------------------------------

ROWS = [("Show.S01E01.mkv", "1080p · Ready to play")]


def test_the_search_window_closes_once_the_list_is_up():
    xbmcaddon.settings["novaflix_look"] = True
    progress = dialogs.Progress("h", "m", steps=True)
    seen = []
    xbmcgui.modal_scripts.append(lambda w: (seen.append(progress._window.closed), w.onAction(BACK)))
    assert not progress._window.closed
    dialogs.pick_source("x", ROWS, behind=progress)
    assert seen == [True]


def test_back_while_the_list_loads_closes_the_list_too():
    xbmcaddon.settings["novaflix_look"] = True
    progress = dialogs.Progress("h", "m", steps=True)
    progress._window.cancelled = True      # the press reached the search window, which was still in front
    xbmcgui.modal_scripts.append(lambda w: None)
    assert dialogs.pick_source("x", ROWS, behind=progress) == -1
    assert xbmcgui.xml_dialogs[-1].closed


# -- a script ends with its window ------------------------------------------------------------------------------------------

def test_idle_workers_end_and_new_work_starts_new_ones(monkeypatch):
    """Kodi keeps a script alive until its last thread has ended, and froze on closing while NovaFlix was open."""
    monkeypatch.setattr(loader, "IDLE_S", 0.05)
    pool, done = loader._Pool(3), []
    for _ in range(2):
        for n in range(20):
            pool.submit(lambda n=n: done.append(threading.current_thread()))
        workers = list(pool._threads)
        for worker in workers:
            worker.join(3)
        assert workers and not any(w.is_alive() for w in workers) and pool._threads == []
    assert len(done) == 40


def test_no_job_is_lost_between_the_last_wait_and_the_end(monkeypatch):
    monkeypatch.setattr(loader, "IDLE_S", 0.001)
    pool, done = loader._Pool(2), []
    for n in range(300):
        pool.submit(lambda n=n: done.append(n))
        if n % 7 == 0:
            time.sleep(0.002)
    end = time.monotonic() + 3
    while len(done) < 300 and time.monotonic() < end:
        time.sleep(0.01)
    assert sorted(done) == list(range(300))


# -- Cancel while sources are searched --------------------------------------------------------------------------------------

def _press_while_waiting(monkeypatch, control_id):
    """Kodi hands a window's presses over only while the script waits in Kodi: the first waitForAbort delivers one."""
    pressed = []

    def wait(self, timeout=0):
        window = next((w for w in xbmcgui.xml_dialogs if w.xml_file == "novaflix-progress.xml"), None)
        if window is not None and not pressed and getattr(window, "searching", False):
            pressed.append(1)
            window.onClick(control_id)
        return False
    monkeypatch.setattr(xbmc.Monitor, "waitForAbort", wait)


@pytest.mark.parametrize("control_id,stopped", [(ids.PROGRESS_CANCEL, "cancelled"), (ids.PROGRESS_FOUND, "found")])
def test_cancel_and_show_whats_found_work_while_sources_are_searched(monkeypatch, control_id, stopped):
    from resources.lib import media
    from resources.lib.sources import discovery
    xbmcaddon.settings["novaflix_look"] = True
    _press_while_waiting(monkeypatch, control_id)
    hold = threading.Event()
    monkeypatch.setattr(discovery, "from_torrentio", lambda *a: hold.wait(5) and ("ok", []))
    progress = dialogs.Progress("h", "m", steps=True)
    progress._window.searching = True
    wanted = discovery.for_title(media.Title("movie", 9, "Film", imdb_id="tt1"))
    started = time.monotonic()
    discovery.discover(wanted, discovery.Settings(), None, cancelled=progress.cancelled, stop=progress.found_early)
    hold.set()
    assert time.monotonic() - started < 2
    assert progress.cancelled() == (stopped == "cancelled") and progress.found_early() == (stopped == "found")


def test_a_cancelled_search_shows_no_message_and_is_not_saved(monkeypatch):
    from resources.lib import media
    from resources.lib.metadata.library import Library
    from resources.lib.sources import discovery
    from resources.lib.storage.cache import Cache
    from resources.lib.kodi import paths
    from resources.lib.views import watch
    xbmcaddon.settings["novaflix_look"] = True
    title = media.Title("movie", 9, "Film", imdb_id="tt1")
    monkeypatch.setattr(Library, "title", lambda *a: title)

    def search(*a, **k):
        next(w for w in xbmcgui.xml_dialogs if w.xml_file == "novaflix-progress.xml").onClick(ids.PROGRESS_CANCEL)
        return {"rdcloud": "empty", "torrentio": "failed"}, []
    monkeypatch.setattr(discovery, "discover", search)
    router.dispatch([BASE + "watch", "-1", "?type=movie&id=9"])
    assert xbmcgui.notifications == [] and [w.xml_file for w in xbmcgui.xml_dialogs] == ["novaflix-progress.xml"]
    assert Cache(paths.profile_dir()).get(watch._cache_key(title, None, None)) is None


# -- Back is no answer --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("answer,left", [(None, True), (True, True), (False, False)])
def test_only_remove_removes_a_download(monkeypatch, answer, left):
    """Owner, 2026-12-24: Back on "keep the download or remove it?" removed it."""
    from resources.lib.views import play

    class Resolver:
        removed, kept = [], []
        progress = staticmethod(lambda t: ("downloading", 10, None, None, {}))
        remove = staticmethod(lambda t: Resolver.removed.append(t))
        keep = staticmethod(lambda t: Resolver.kept.append(t))
    candidate = type("C", (), {"size_bytes": None})()
    xbmcgui.yesno_answers.append(answer)
    assert play.download_and_wait(Resolver, "7", candidate, None, "x", wait=lambda n: True) == play.STOP
    assert (Resolver.removed == []) is left


def test_back_on_no_progress_removes_nothing(monkeypatch):
    from resources.lib.views import play
    removed = []
    resolver = type("R", (), {"progress": lambda s, t: ("downloading", 10, None, None, {}),
                              "remove": lambda s, t: removed.append(t)})()
    times = iter(range(0, 100000, 700))
    monkeypatch.setattr(play, "_clock", lambda: next(times))
    candidate = type("C", (), {"size_bytes": None})()
    xbmcgui.select_answers.append(-1)
    assert play.download_and_wait(resolver, "7", candidate, None, "x", wait=lambda n: False) == play.BACK and removed == []
