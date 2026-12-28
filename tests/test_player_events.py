"""The player monitor with the events Kodi 21 really sends (VideoPlayer.cpp, ApplicationPlayerCallback.cpp, Application.cpp):
started comes before a file is opened; a failed opening shows Kodi's own box and then sends a plain stop; a connection lost
half way is reported exactly like the end of the file. onPlayBackError is never sent to add-ons."""

import json
import threading

import pytest
import xbmc
import xbmcgui

from resources.lib.kodi import handover, paths
from resources.lib.playback import monitor as monitor_mod, streams
from resources.lib.playback.session import Session
from resources.lib.storage.watching import WatchHistory
from test_player_monitor import BB_S1E7, LENGTH, NEXT_URL, mon, play_to, start, states, up_next  # noqa: F401 (fixture)


@pytest.fixture
def announce(mon, monkeypatch):
    """Announce S1 E<episode> with our own torrent T1, `age` seconds ago; removed lists the torrents taken away."""
    from resources.lib.debrid import service
    from resources.lib.storage.added import AddedTorrents
    removed = []

    class Client:
        def delete_torrent(self, torrent_id):
            removed.append(torrent_id)
    monkeypatch.setattr(service, "client", lambda directory=None: Client())
    monkeypatch.setattr(monitor_mod, "_clock", lambda: 5000.0)
    AddedTorrents(paths.profile_dir()).remember("T1", "a" * 40)

    def set_property(age=1, episode=3, **extra):
        xbmcgui.Window().setProperty(monitor_mod.HANDOFF_PROPERTY, json.dumps(
            {**BB_S1E7, "episode": episode, "at": 5000 - age, "cleanup_torrent": "T1", **extra}))
    set_property.removed = removed
    return set_property


def plays(m):
    """Kodi opens a file and it plays."""
    m.onPlayBackStarted()
    xbmc.Player.playing, xbmc.Player.total, xbmc.Player.time = True, LENGTH, 0.0
    m.onAVStarted()


def fails_to_open(m):
    """Kodi could not open the file: its box is open when the stop event comes, until the owner closes it."""
    m.onPlayBackStarted()
    xbmc.cond_visibility[monitor_mod.OK_BOX] = True
    m.onPlayBackStopped()
    m.tick(1)
    asked = len(xbmcgui.yesno_calls) + len(xbmcgui.notifications)
    xbmc.cond_visibility[monitor_mod.OK_BOX] = False
    m.tick(2)
    return asked


# -- a stream that never starts -----------------------------------------------------------------------------------------

def test_stream_that_fails_to_open_offers_another_source(mon, announce):
    announce()
    xbmcgui.yesno_answers.append(True)
    assert fails_to_open(mon) == 0  # never over Kodi's own box
    assert "Choose another source" in xbmcgui.yesno_calls[-1][1]
    assert xbmc.builtins_executed[-1] == "RunPlugin(plugin://plugin.video.novaflix/watch?type=tv&id=1396&s=1&e=3)"
    assert announce.removed == ["T1"]
    mon.tick(3)
    assert len(xbmcgui.yesno_calls) == 1  # asked once
    plays(mon)  # some other video
    assert mon.session is None and states() == {}


def test_torbox_file_that_fails_to_open_asks_nothing(mon, announce):
    announce(type="file", id=0)
    fails_to_open(mon)
    assert xbmcgui.yesno_calls == []


def test_error_box_seen_a_moment_after_the_stop(mon, announce):
    announce()
    mon.onPlayBackStarted()
    mon.onPlayBackStopped()
    mon.tick(1)
    xbmc.cond_visibility[monitor_mod.OK_BOX] = True
    mon.tick(2)
    xbmc.cond_visibility[monitor_mod.OK_BOX] = False
    mon.tick(3)
    assert len(xbmcgui.yesno_calls) == 1


def test_another_video_that_fails_asks_nothing(mon):
    fails_to_open(mon)
    assert xbmcgui.yesno_calls == [] and xbmcgui.notifications == []


def test_stopped_opening_asks_nothing_and_is_not_the_next_video(mon, announce):
    announce(resume_s=900)
    mon.onPlayBackStarted()
    mon.onPlayBackStopped()  # Stop while it was opening
    for now in (1, 2, 3, 4, 5):
        mon.tick(now)
    xbmc.cond_visibility[monitor_mod.OK_BOX] = True  # a later OK box is not about this stream
    mon.tick(6)
    xbmc.cond_visibility[monitor_mod.OK_BOX] = False
    mon.tick(7)
    assert xbmcgui.yesno_calls == [] and announce.removed == []  # a torrent just downloaded stays for the next try
    plays(mon)
    assert mon.session is None and xbmc.Player.seeks == []


def test_another_ok_box_is_not_a_failed_stream(mon, announce):
    announce()
    mon.onPlayBackStarted()
    mon.onPlayBackStopped()
    xbmc.cond_visibility[monitor_mod.OK_BOX] = True
    xbmc.info_labels["Control.GetLabel(1)"] = "Add-on update"
    for now in (1, 2, 3, 4, 5):
        mon.tick(now)
    xbmc.cond_visibility[monitor_mod.OK_BOX] = False
    mon.tick(6)
    assert xbmcgui.yesno_calls == [] and announce.removed == []


# -- one video after or over another ------------------------------------------------------------------------------------

def test_episode_opened_over_another_video_is_tracked(mon, announce):
    plays(mon)
    announce()
    plays(mon)  # inside Kodi's running player: no stop event
    assert mon.session.episode == 3


def test_episode_opened_over_an_episode_saves_the_first(mon, announce):
    start(mon)
    play_to(mon, 700, 0)
    announce(episode=4)
    mon.onPlayBackStarted()
    xbmc.Player.time = 2.0   # the new file's clock, while it opens
    mon.tick(1)
    mon.onAVStarted()
    assert states()[(1, 7)] == (700, LENGTH, False) and mon.session.episode == 4


def test_announcement_nothing_was_opened_for_expires(mon, announce):
    announce(age=monitor_mod.HANDOFF_MAX_AGE_S + 1)
    plays(mon)
    assert mon.session is None and monitor_mod.HANDOFF_PROPERTY not in xbmcgui.window_properties


def test_slow_stream_is_tracked(mon, announce, monkeypatch):
    announce()
    mon.onPlayBackStarted()
    monkeypatch.setattr(monitor_mod, "_clock", lambda: 5300.0)  # five minutes to open
    mon.tick(300)
    mon.onAVStarted()
    assert mon.session.episode == 3


def test_second_pick_waits_for_a_slow_first_stream(mon, announce, monkeypatch):
    now = [5000.0]
    monkeypatch.setattr(monitor_mod, "_clock", lambda: now[0])
    announce(age=0)
    mon.onPlayBackStarted()
    announce(age=0, episode=4)  # picked while the first still opens: Kodi lets it wait
    now[0] += 90
    mon.onAVStarted()
    now[0] += 2
    plays(mon)
    assert mon.session.episode == 4


@pytest.mark.parametrize("failed", [True, False], ids=["failed", "stopped"])
def test_second_pick_dropped_with_the_first_is_forgotten(mon, announce, failed):
    announce()
    mon.onPlayBackStarted()
    announce(episode=4)         # waiting its turn when the first one ends
    xbmc.cond_visibility[monitor_mod.OK_BOX] = failed
    mon.onPlayBackStopped()
    xbmc.cond_visibility[monitor_mod.OK_BOX] = False
    for tick in (1, 2, 5):
        mon.tick(tick)
    plays(mon)                  # another video
    assert mon.session is None


def test_a_slow_clean_up_never_holds_or_moves_the_next_video(monkeypatch):
    import xbmcaddon
    xbmcaddon.settings["audio_language"] = 1
    gate = threading.Event()
    monkeypatch.setattr(monitor_mod, "cleanup_after_start", lambda d, payload: gate.wait(5))
    monkeypatch.setattr(monitor_mod.PlaybackMonitor, "_next_ref", lambda self, session: None)
    m = monitor_mod.PlaybackMonitor(paths.profile_dir())
    try:
        start(m, {"type": "movie", "id": 1, "resume_s": 2000})
        m._threads[1].join(3)
        assert xbmc.Player.seeks == [2000]   # the film jumps to its place while TorBox still answers
        m.onPlayBackStopped()
        start(m, {"type": "movie", "id": 2})
    finally:
        gate.set()
    for thread in m._threads:
        thread.join(3)
    assert xbmc.Player.seeks == [2000]


def test_prepare_of_a_video_that_is_gone_seeks_nothing(mon):
    start(mon)
    late = Session("movie", 9, 0, 0, resume_s=500)
    mon._prepare(late)
    assert xbmc.Player.seeks == []


# -- the stream ends before the film does -------------------------------------------------------------------------------

def test_lost_connection_keeps_the_resume_point(mon):
    start(mon)
    play_to(mon, 1000, 0)
    mon.onPlayBackEnded()
    assert states()[(1, 7)] == (1000, LENGTH, False)


def test_jump_to_the_end_counts_as_watched(mon):
    start(mon)
    play_to(mon, 700, 0)
    mon.onPlayBackSeek(int((LENGTH - 2) * 1000), 0)  # the file ends before the next tick
    mon.onPlayBackEnded()
    assert states()[(1, 7)][2] is True


def test_resume_seek_sets_the_position_at_once(mon):
    start(mon, resume_s=600)
    mon.onPlayBackStopped()  # stopped before the next tick
    assert states()[(1, 7)] == (600, LENGTH, False)


# -- Up next (owner, 2026-12-24) ----------------------------------------------------------------------------------------

def early_up_next(m, at=2300):
    """The credits start 500 s before the end (82 %)."""
    start(m)
    m.session.upnext_at = float(at)
    play_to(m, at, 0)
    return xbmcgui.xml_dialogs[-1]


def test_up_next_marks_the_episode_watched_once_half_has_played(mon):
    early_up_next(mon).onClick(9000)
    mon.onPlayBackStopped()
    mon.tick(1)
    assert states()[(1, 7)][2] is True and xbmc.builtins_executed[-1] == NEXT_URL


def test_up_next_in_the_first_half_does_not_mark(mon):
    early_up_next(mon, 700).onClick(9000)
    mon.onPlayBackStopped()
    assert states()[(1, 7)] == (700, LENGTH, False)


def test_leaving_at_the_credits_keeps_the_90_percent_rule(mon):
    early_up_next(mon)
    mon.onPlayBackStopped()
    assert states()[(1, 7)] == (2300, LENGTH, False)


def test_player_that_would_not_stop_goes_back_to_the_usual_rule(mon):
    xbmc.Player.stop_closes = False
    early_up_next(mon).onClick(9000)
    mon.tick(100)
    mon.tick(100 + monitor_mod.STOP_WAIT_S)
    mon.onPlayBackStopped()
    assert states()[(1, 7)][2] is False


def test_early_up_next_that_was_ignored_comes_back_and_plays_at_the_end(mon):
    early = early_up_next(mon)
    play_to(mon, 2330, 30)
    assert early.closed and xbmc.Player.stops == 0
    play_to(mon, LENGTH - 89, 420)
    again = xbmcgui.xml_dialogs[-1]
    assert again is not early and again.properties["seconds"] == "20"
    play_to(mon, LENGTH - 69, 440)
    mon.tick(441)
    assert xbmc.builtins_executed.count(NEXT_URL) == 1


def test_cancel_on_an_early_up_next_is_for_good(mon):
    early = early_up_next(mon)
    early.onClick(9001)
    play_to(mon, LENGTH - 89, 420)
    play_to(mon, LENGTH - 10, 500)
    assert xbmcgui.xml_dialogs[-1] is early and NEXT_URL not in xbmc.builtins_executed


def test_the_countdown_closed_with_back_does_not_come_back(mon):
    dialog = early_up_next(mon, LENGTH - 150)  # near enough to the end: the countdown runs
    assert dialog.properties["seconds"] == "20"
    dialog.onAction(xbmcgui.Action(92))
    play_to(mon, LENGTH - 80, 70)
    assert xbmcgui.xml_dialogs[-1] is dialog and xbmc.Player.stops == 0


def test_the_file_ends_before_the_countdown(mon):
    up_next(mon)
    play_to(mon, LENGTH - 5, 5)     # the owner jumped ahead
    xbmc.Player.playing = False
    mon.onPlayBackEnded()
    mon.tick(6)
    assert states()[(1, 7)][2] is True and xbmc.builtins_executed.count(NEXT_URL) == 1


# -- chapters -------------------------------------------------------------------------------------------------------------

def test_credits_at_the_start_never_use_up_up_next():
    s = Session("tv", 1, 1, 3)
    s.prepare(LENGTH, [], (1, 4))
    s.chapter(2, 8, "Main Credits", 95.0)
    assert s.upnext_at == LENGTH - 90 and s.tick(96, 1) == []


@pytest.mark.parametrize("name,ending", [
    ("End Credits", True), ("Credits", True), ("Closing Credits", True), ("12. End Credits", True), ("Chapter 12: Credits", True),
    ("Outro", True), ("Ending", True), ("End Titles", True),
    ("Never-Ending Night", False), ("The Ending of Things", False), ("Give Credit Where It Is Due", False)])
def test_which_chapters_are_an_ending(name, ending):
    film = Session("movie", 1, 0, 0)
    film.prepare(LENGTH, [], None)
    assert bool(film.chapter(7, 8, name, 2600.0)) is ending


def test_an_intro_leaves_the_button_for_the_titles():
    s = Session("tv", 1, 1, 3)
    s.prepare(LENGTH, [], (1, 4))
    assert s.chapter(1, 6, "Intro", 1.0) and s.chapter(2, 6, "Main Titles", 200.0)
    assert not s.chapter(3, 6, "Opening", 400.0)


# -- sound ----------------------------------------------------------------------------------------------------------------

POL = {"index": 0, "language": "pol", "name": "Lektor PL", "isdefault": True}
ENG = {"index": 1, "language": "eng", "name": "English", "isdefault": False}


def chosen(tracks, playing, **extra):
    xbmc.jsonrpc_results["Player.GetProperties"] = {"audiostreams": tracks, "currentaudiostream": playing, "subtitles": []}
    return extra


@pytest.mark.parametrize("extra,playing,wanted", [({"audio": "pl"}, POL, None), ({"audio": "pl"}, ENG, 0), ({}, POL, 1)])
def test_a_source_from_the_polish_tab_plays_in_polish(mon, extra, playing, wanted):
    start(mon, **chosen([POL, ENG], playing, **extra))
    assert dict(xbmc.jsonrpc_calls).get("Player.SetAudioStream") == (wanted if wanted is None else
                                                                    {"playerid": 1, "stream": wanted})


def test_missing_polish_sound_is_said(mon):
    start(mon, **chosen([ENG], ENG, audio="pl"))
    assert xbmcgui.notifications[-1][1] == "This file has no Polish audio track"


def test_a_commentary_is_not_english_sound():
    french = {"index": 0, "language": "fre", "name": "French", "isdefault": True}
    talk = {"index": 1, "language": "eng", "name": "Director's Commentary"}
    described = {"index": 2, "language": "eng", "name": "English [Audio Description]"}
    assert streams.pick_audio([french, talk, described], "eng", 0) is None
    assert streams.pick_audio([french, talk, dict(ENG, index=3)], "eng", 0) == 3
    assert not streams.audio_is([french, talk], 1, "eng")
    assert streams.pick_audio([talk], "eng", None) == 1  # nothing else there


# -- My TorBox files --------------------------------------------------------------------------------------------------------

def test_back_stops_a_my_torbox_file(mon, monkeypatch):
    from resources.lib import router
    from resources.lib.views import play
    monkeypatch.setattr(play.Resolver, "resolve", lambda self, *a: ("https://x/file.mkv", "file.mkv"))
    play.play_account_file(router.Request(-1, "rd/play", {"torrent": "1", "file": "0"}), None, "1", "0")
    plays(mon)
    full = "Window.IsVisible(fullscreenvideo)"
    xbmc.cond_visibility[full] = True
    play_to(mon, 600, 0)
    xbmc.cond_visibility[full] = False
    play_to(mon, 601, 1)
    assert xbmc.Player.stops == 1
    mon.onPlayBackStopped()
    assert WatchHistory(paths.profile_dir())._run("SELECT COUNT(*) FROM watch_history") == [(0,)]


# -- two presses on the tile --------------------------------------------------------------------------------------------------

def test_a_second_press_during_a_slow_start_opens_nothing(monkeypatch):
    from resources.lib import router
    from resources.lib.gui import app
    opened = []

    def run(title_key=None):
        opened.append(title_key)
        if len(opened) == 1:
            router.dispatch(["plugin://plugin.video.novaflix/launch", "-1", ""])
    monkeypatch.setattr(app, "run", run)
    router.dispatch(["plugin://plugin.video.novaflix/launch", "-1", ""])
    assert opened == [None]
    router.dispatch(["plugin://plugin.video.novaflix/launch", "-1", ""])  # closed again: a new wish
    assert opened == [None, None]


def test_each_address_has_its_own_qr_picture(monkeypatch):
    import sys
    import types
    from resources.lib.kodi.login_dialog import KodiLoginPresenter
    fake = types.SimpleNamespace(create=lambda url: types.SimpleNamespace(png=lambda path, **k: open(path, "w").close()))
    monkeypatch.setitem(sys.modules, "pyqrcode", fake)
    one, two = KodiLoginPresenter(), KodiLoginPresenter()
    assert one._make_qr("http://a") != two._make_qr("http://b")
    one.close()


# -- a start the owner called off (Back on the start screen, gui/start.py) ------------------------------------------

def test_a_start_the_owner_called_off_is_stopped_once_it_plays(mon, announce):
    announce()
    called_off = xbmcgui.window_properties[monitor_mod.HANDOFF_PROPERTY]
    mon.onPlayBackStarted()
    handover.call_off(called_off)      # Back on the start screen while Kodi opened it
    xbmc.Player.playing = True
    mon.onAVStarted()
    assert xbmc.Player.stops == 1 and mon.session is None and announce.removed == []
    mon.onPlayBackStopped()
    mon.tick(10)
    assert not xbmcgui.xml_dialogs and not xbmcgui.yesno_calls   # and nobody asks for another source
    announce(episode=4)                # the next pick is another start
    plays(mon)
    assert mon.session.episode == 4 and xbmc.Player.stops == 1


def test_a_start_called_off_as_it_began_to_play_is_stopped_at_the_next_tick(mon, announce):
    announce()
    called_off = xbmcgui.window_properties[monitor_mod.HANDOFF_PROPERTY]
    plays(mon)
    handover.call_off(called_off)
    mon.tick(1)
    assert xbmc.Player.stops == 1


def announced():
    return xbmcgui.window_properties.get(monitor_mod.HANDOFF_PROPERTY)


def test_a_called_off_start_is_not_stopped_while_the_next_pick_waits_its_turn(mon, announce):
    """A stop would take the waiting one away too; Kodi replaces the first by itself."""
    announce()
    first = announced()
    mon.onPlayBackStarted()
    handover.call_off(first)
    announce(episode=4)
    xbmc.Player.playing = True
    mon.onAVStarted()
    mon.tick(1)
    assert xbmc.Player.stops == 0 and mon.session is None
    plays(mon)
    mon.tick(2)
    assert mon.session.episode == 4 and xbmc.Player.stops == 0


def test_a_called_off_start_is_stopped_when_the_next_pick_is_called_off_too(mon, announce):
    """The review, 2026-12-24: the second mark erased the first, and episode 3 played on behind the source list."""
    announce()
    first = announced()
    mon.onPlayBackStarted()
    handover.call_off(first)
    announce(episode=4)
    xbmc.Player.playing = True
    mon.onAVStarted()
    handover.call_off(announced())
    xbmcgui.Window().clearProperty(monitor_mod.HANDOFF_PROPERTY)    # as the start screen does
    mon.tick(1)
    assert xbmc.Player.stops == 1 and mon.session is None


def opens(m, start):
    """Kodi opens a file and it plays. start: the number in its address, or another program's address."""
    xbmc.Player.address = f"{monitor_mod.READY}?key=k&start={start}" if isinstance(start, int) else start
    plays(m)


def test_another_programs_video_takes_no_announcement(mon, announce):
    """The review, 2026-12-25: a film opened while a pick waited was taken for that episode, and stopped with it."""
    announce(start=2)
    handover.call_off(announced())
    opens(mon, "smb://films/film.mkv")
    mon.tick(1)
    assert mon.session is None and xbmc.Player.stops == 0


def test_a_my_torbox_file_is_known_by_its_own_number(mon, announce):
    """Only Back is looked after there; a film that waits keeps its announcement."""
    xbmcgui.Window().setProperty(monitor_mod.HANDOFF_PROPERTY, json.dumps({"type": "file", "id": 0, "at": 4999, "start": 7}))
    opens(mon, 7)
    assert mon.session.is_file and not announced()
    announce(start=8)
    opens(mon, 7)
    assert mon.session is None and announced()


def test_each_start_takes_its_own_announcement(mon, announce):
    """Three picks behind a slow server: Kodi opens the second, called off long ago, while the third waits."""
    announce(start=2)
    handover.call_off(announced())
    announce(episode=5, start=3)
    opens(mon, 2)
    mon.tick(1)
    assert mon.session is None and xbmc.Player.stops == 0     # a stop would take the third away too
    opens(mon, 3)
    assert mon.session.episode == 5 and not announced()


def test_a_called_off_start_is_known_without_its_announcement(mon, announce):
    """... and the third was called off before Kodi asked for it, which cleared the only announcement."""
    announce(start=2)
    handover.call_off(announced())
    xbmcgui.Window().clearProperty(monitor_mod.HANDOFF_PROPERTY)
    opens(mon, 2)
    assert xbmc.Player.stops == 1 and mon.session is None


def test_a_start_that_waited_long_is_still_its_own(mon, announce):
    announce(age=monitor_mod.HANDOFF_MAX_AGE_S + 60, start=2)
    opens(mon, 2)
    assert mon.session.episode == 3


def test_a_called_off_start_that_fails_takes_only_a_dropped_pick_with_it(mon, announce):
    for asked in (True, False):
        announce()
        called = announced()
        mon.onPlayBackStarted()
        handover.call_off(called)
        announce(episode=4)
        if not asked:
            handover.put({"url": "x"})      # Kodi has yet to ask for the second pick's stream: it will open it
        mon.onPlayBackStopped()
        mon.tick(20)
        mon.tick(24)
        assert bool(announced()) is not asked and not xbmcgui.xml_dialogs and not xbmcgui.yesno_calls
