"""Player monitor and session timing: history, audio/subtitles, resume, Up next buttons and transitions."""

import json

import pytest
import xbmc
import xbmcaddon
import xbmcgui

from helpers import FakeNet, fixture
from resources.lib.kodi import paths
from resources.lib.playback import monitor as monitor_mod, streams
from resources.lib.playback.session import Session
from resources.lib.storage.watching import WatchHistory

LENGTH = 2800.0
TOKEN = "eyJTESTTOKEN0000000000.eyJTESTPAYLOAD000000000.TESTSIGNATURE000000000"
BB_S1E7 = {"type": "tv", "id": 1396, "season": 1, "episode": 7}
NEXT_URL = "PlayMedia(plugin://plugin.video.novaflix/watch?type=tv&id=1396&s=2&e=1&auto=1)"


# -- session timing -----------------------------------------------------------------

def test_position_saved_every_30_seconds():
    s = Session("tv", 1, 1, 3)
    s.prepare(LENGTH, [], None)
    saves = [t for t in range(0, 125) if ("save",) in s.tick(t, t)]
    assert saves == [30, 60, 90, 120]


def test_up_next_at_ending_start_else_90_seconds_before_end():
    s = Session("tv", 1, 1, 3)
    s.prepare(LENGTH, [{"type": "ed", "start": 2600.0, "end": 2700.0}], (1, 4))
    assert s.upnext_at == 2600.0
    s = Session("tv", 1, 1, 3)
    s.prepare(LENGTH, [], (2, 1))
    assert s.upnext_at == LENGTH - 90
    assert ("upnext", (2, 1)) not in s.tick(LENGTH - 91, 1)
    assert ("upnext", (2, 1)) in s.tick(LENGTH - 89, 2)
    assert ("upnext", (2, 1)) not in s.tick(LENGTH - 80, 3)  # offered once


def test_no_up_next_without_next_episode_or_for_short_clips():
    s = Session("tv", 1, 1, 3)
    s.prepare(LENGTH, [], None)
    assert s.upnext_at is None
    s = Session("tv", 1, 1, 3)
    s.prepare(120, [], (1, 4))
    assert s.upnext_at is None


def test_skip_offered_once_inside_interval_only():
    s = Session("tv", 1, 1, 3)
    op = {"type": "op", "start": 60.0, "end": 150.0}
    s.prepare(LENGTH, [op], None)
    assert s.tick(59, 0) == []
    assert ("skip", op) in s.tick(61, 1)
    assert s.tick(62, 2) == []


# -- audio / subtitles ----------------------------------------------------------------

JPN = {"index": 0, "language": "jpn", "name": "Japanese", "isdefault": True}
ENG = {"index": 1, "language": "eng", "name": "English", "isdefault": False}


def test_pick_audio_prefers_language_and_falls_back_to_kodi():
    assert streams.pick_audio([JPN, ENG], "eng", current=0) == 1
    assert streams.pick_audio([JPN, ENG], "eng", current=1) is None
    assert streams.pick_audio([JPN], "eng", current=0) is None
    assert streams.pick_audio([JPN, ENG], None, current=0) is None


@pytest.mark.parametrize("subs, expected", [
    ([{"index": 0, "language": "eng", "name": "Full Subtitles"},
      {"index": 1, "language": "eng", "name": "Signs & Songs"}], ("on", 1)),
    ([{"index": 0, "language": "eng", "name": "English", "isforced": True}], ("on", 0)),
    ([{"index": 0, "language": "eng", "name": "Full Subtitles"}], ("off", None)),
])
def test_pick_forced_subtitles(subs, expected):
    assert streams.pick_subtitle(subs) == expected


# -- monitor with fake player ------------------------------------------------------------

@pytest.fixture
def mon(monkeypatch):
    monkeypatch.setattr(monitor_mod.PlaybackMonitor, "_background", lambda self, target, *args: target(*args))
    xbmcaddon.settings["tmdb_token"] = TOKEN
    from resources.lib.views import watch
    monkeypatch.setattr(watch, "presearch", lambda title, season, episode, cancelled=None: None)
    xbmc.jsonrpc_results.update({
        "Player.GetActivePlayers": [{"playerid": 1, "type": "video"}],
        "Player.GetProperties": {"audiostreams": [JPN, ENG], "currentaudiostream": JPN,
                                 "subtitles": [{"index": 0, "language": "eng", "name": "Full"},
                                               {"index": 1, "language": "eng", "name": "Forced", "isforced": True}]},
    })
    (FakeNet().route("/3/tv/1396/season/1", fixture("tmdb/tv_1396_season_1.json"))
     .route("/3/tv/1396/season/2", fixture("tmdb/tv_1396_season_2.json"))
     .route("/3/tv/1396", fixture("tmdb/tv_1396.json")))
    return monitor_mod.PlaybackMonitor(paths.profile_dir())


def start(m, payload=None, **extra):
    xbmcgui.Window().setProperty(monitor_mod.HANDOFF_PROPERTY, json.dumps(dict(payload or BB_S1E7, **extra)))
    xbmc.Player.playing, xbmc.Player.total, xbmc.Player.time = True, LENGTH, 0.0
    m.onAVStarted()


def play_to(m, position, now):
    xbmc.Player.time = position
    m.tick(now)


def states():
    return WatchHistory(paths.profile_dir()).states("tv", 1396)


def test_start_sets_english_audio_and_forced_subtitles(mon):
    start(mon)
    calls = dict(xbmc.jsonrpc_calls)
    assert calls["Player.SetAudioStream"] == {"playerid": 1, "stream": 1}
    assert calls["Player.SetSubtitle"] == {"playerid": 1, "subtitle": 1, "enable": True}
    assert monitor_mod.HANDOFF_PROPERTY not in xbmcgui.window_properties


def test_kodi_default_audio_setting_changes_nothing(mon):
    xbmcaddon.settings["audio_language"] = 1
    start(mon)
    assert not any(m.startswith("Player.Set") for m, _ in xbmc.jsonrpc_calls)


def test_old_audio_setting_value_is_kodi_default(mon):
    xbmcaddon.settings["audio_language"] = 2  # "Kodi default" in 0.1.0 (Japanese was option 1)
    start(mon)
    assert not any(m.startswith("Player.Set") for m, _ in xbmc.jsonrpc_calls)


def test_playback_without_handoff_is_ignored(mon):
    xbmc.Player.playing, xbmc.Player.total = True, LENGTH
    mon.onAVStarted()
    assert mon.session is None
    mon.onPlayBackStopped()
    assert states() == {}


def test_progress_saved_during_playback_and_on_stop(mon):
    start(mon)
    play_to(mon, 100, 0)
    play_to(mon, 600, 31)
    assert states() == {(1, 7): (600, LENGTH, False)}
    play_to(mon, 700, 40)
    xbmc.Player.playing = False
    mon.onPlayBackStopped()
    assert states() == {(1, 7): (700, LENGTH, False)}


def test_file_without_english_audio_is_announced(mon):
    xbmc.jsonrpc_results["Player.GetProperties"] = {"audiostreams": [JPN], "currentaudiostream": JPN, "subtitles": []}
    start(mon)
    assert xbmcgui.notifications[-1][1] == "This file has no English audio track"


def test_playback_error_offers_another_source(mon):
    start(mon)
    xbmcgui.yesno_answers.append(True)
    mon.onPlayBackError()
    assert "Choose another source" in xbmcgui.yesno_calls[-1][1]
    assert xbmc.builtins_executed[-1] == "PlayMedia(plugin://plugin.video.novaflix/watch?type=tv&id=1396&s=1&e=7)"


def test_list_refreshes_after_stop_when_showing_novaflix(mon):
    xbmc.info_labels["Container.FolderPath"] = "plugin://plugin.video.novaflix/"
    start(mon)
    play_to(mon, 700, 0)
    mon.onPlayBackStopped()
    assert "Container.Refresh" in xbmc.builtins_executed


def test_resume_position_is_sought_after_start(mon):
    start(mon, resume_s=754)
    assert xbmc.Player.seeks == [754]


def test_resume_too_close_to_the_end_starts_normally(mon):
    start(mon, resume_s=int(LENGTH) - 10)
    assert xbmc.Player.seeks == []


# -- Up next buttons: stop first, then one transition ------------------------------------------

class Key:
    def __init__(self, action_id):
        self.action_id = action_id

    def getId(self):
        return self.action_id


def up_next(m):
    start(m)
    play_to(m, LENGTH - 89, 0)
    return xbmcgui.xml_dialogs[-1]


def test_up_next_has_play_now_and_cancel(mon):
    dialog = up_next(mon)
    assert (dialog.properties["button"], dialog.properties["button2"]) == ("Play now", "Cancel")
    dialog.onAction(Key(2))  # right: to Cancel, the prompt stays
    assert not dialog.closed
    dialog.onAction(Key(92))
    assert dialog.closed


def test_play_now_stops_the_episode_before_playing_the_next(mon):
    xbmc.Player.stop_closes = False  # Kodi closes the player a moment later
    dialog = up_next(mon)
    dialog.onClick(9000)
    assert xbmc.Player.stops == 1 and dialog.closed
    mon.tick(1)
    assert NEXT_URL not in xbmc.builtins_executed
    xbmc.Player.playing = False
    mon.onPlayBackStopped()
    assert states()[(1, 7)][2] is True
    mon.tick(2)
    mon.tick(3)
    assert xbmc.builtins_executed.count(NEXT_URL) == 1


def test_play_now_without_a_stop_event_still_saves_and_continues(mon):
    dialog = up_next(mon)
    dialog.onClick(9000)
    mon.tick(1)
    assert mon.session is None and states()[(1, 7)][2] is True
    assert xbmc.builtins_executed[-1] == NEXT_URL


def test_repeated_presses_run_one_transition(mon):
    dialog = up_next(mon)
    dialog.onClick(9000)
    dialog.onClick(9000)
    dialog.onClick(9001)
    mon._begin_transition("end", Session("tv", 1396, 1, 7))  # a second prompt's press while the first runs
    mon.tick(1)
    assert xbmc.Player.stops == 1 and xbmc.builtins_executed.count(NEXT_URL) == 1
    assert monitor_mod.OPEN_SHOW_PROPERTY not in xbmcgui.window_properties


def test_player_that_will_not_stop_starts_nothing(mon):
    xbmc.Player.stop_closes = False
    dialog = up_next(mon)
    dialog.onClick(9000)
    mon.tick(100)
    mon.tick(100 + monitor_mod.STOP_WAIT_S)
    assert NEXT_URL not in xbmc.builtins_executed
    assert xbmcgui.notifications[-1][1] == "The episode did not stop. Try again."


def test_end_episode_returns_to_the_open_novaflix_window(mon):
    xbmcgui.Window(10000).setProperty(monitor_mod.GUI_PROPERTY, "true")
    up_next(mon)
    session = mon.session
    mon._begin_transition("end", session)  # End episode (no button on Up next since board 4; still a transition)
    assert xbmc.Player.stops == 1 and session.cancelled
    assert xbmcgui.Window(10000).getProperty(monitor_mod.OPEN_SHOW_PROPERTY) == "tv:1396"
    mon.onPlayBackStopped()
    mon.tick(1)
    assert not any("PlayMedia" in b or "RunPlugin" in b for b in xbmc.builtins_executed)
    assert states()[(1, 7)][2] is True


# -- Up next on the credits / last chapter (owner, 2026-10-19) ------------------------------------

def test_up_next_at_a_credits_chapter():
    s = Session("tv", 1, 1, 3)
    s.prepare(LENGTH, [], (1, 4))
    s.chapter(5, 6, "End Credits", 2400)
    assert ("upnext", (1, 4)) in s.tick(2400, 1)


def test_up_next_at_the_last_chapter_near_the_end():
    s = Session("tv", 1, 1, 3)
    s.prepare(LENGTH, [], (1, 4))
    s.chapter(8, 8, "Chapter 8", 2500)
    assert ("upnext", (1, 4)) in s.tick(2500, 1)


def test_last_chapter_far_from_the_end_offers_up_next_ten_minutes_before_the_end():
    s = Session("tv", 1, 1, 3)
    s.prepare(LENGTH, [], (1, 4))
    s.chapter(3, 3, "Chapter 3", 1200)  # 26 minutes left: still the episode itself
    assert s.tick(1200, 1) == [] and s.upnext_at == LENGTH - 600
    assert ("upnext", (1, 4)) in s.tick(LENGTH - 599, 2)


def test_no_chapters_keeps_the_ninety_second_fallback():
    s = Session("tv", 1, 1, 3)
    s.prepare(LENGTH, [], (1, 4))
    assert s.upnext_at == LENGTH - 90


def test_single_chapter_or_no_next_episode_changes_nothing():
    s = Session("tv", 1, 1, 3)
    s.prepare(LENGTH, [], (1, 4))
    s.chapter(1, 1, "", 2700)
    assert s.upnext_at == LENGTH - 90
    s = Session("movie", 1, 0, 0)
    s.prepare(LENGTH, [], None)
    s.chapter(8, 8, "Credits", 2700)
    assert s.upnext_at is None


def test_monitor_offers_up_next_when_kodi_enters_the_credits_chapter(mon):
    start(mon)
    xbmc.info_labels.update({"Player.Chapter": "7", "Player.ChapterCount": "8", "Player.ChapterName": "Credits"})
    play_to(mon, 2450, 0)
    assert xbmcgui.xml_dialogs and xbmcgui.xml_dialogs[-1].properties["text"] == "Next: S2 E1"


def test_up_next_shows_the_saved_next_episode(mon):
    from resources.lib.storage.cache import Cache
    Cache(paths.profile_dir()).set("tmdb:season:1396:2", [
        {"tmdb_id": 1396, "season": 2, "number": 1, "title": "Seven Thirty-Seven", "overview": "Walt and Jesse.",
         "air_date": "2009-03-08", "still": "https://image.tmdb.org/t/p/w300/s.jpg", "runtime_min": 47, "rating": 8.4}],
        3600)
    xbmc.info_labels.update({"Player.Chapter": "7", "Player.ChapterCount": "8", "Player.ChapterName": "Credits"})
    start(mon)
    play_to(mon, 2450, 0)
    props = xbmcgui.xml_dialogs[-1].properties
    assert props["text"] == "Next: S2 E1" and props["title"] == "Seven Thirty-Seven"
    assert props["plot"] == "Walt and Jesse." and props["art"].endswith("/s.jpg")


def test_up_next_without_saved_details_shows_the_number_only(mon, monkeypatch):
    from resources.lib.metadata.library import Library
    monkeypatch.setattr(Library, "cached_season_episodes", lambda self, title, season: None)
    xbmc.info_labels.update({"Player.Chapter": "7", "Player.ChapterCount": "8", "Player.ChapterName": "Credits"})
    start(mon)
    play_to(mon, 2450, 0)
    props = xbmcgui.xml_dialogs[-1].properties
    assert props["text"] == "Next: S2 E1" and (props["title"], props["plot"], props["art"]) == ("", "", "")



# -- Visual ideas, Task 8: Play now / Cancel with a countdown ---------------------------------------

def test_up_next_counts_down_then_plays_by_itself(mon):
    dialog = up_next(mon)  # shown at now 0
    assert (dialog.properties["seconds"], dialog.properties["ring"]) == ("20", "av-ring-00.png")
    assert dialog.getControl(9002).percent == 0  # the bar fills as the time runs out (owner, 2026-11-04)
    play_to(mon, LENGTH - 81, 8)
    assert (dialog.properties["seconds"], dialog.properties["ring"]) == ("12", "av-ring-08.png")
    assert dialog.getControl(9002).percent == 40
    assert xbmc.Player.stops == 0
    play_to(mon, LENGTH - 69, 20)
    assert dialog.closed and xbmc.Player.stops == 1
    mon.tick(21)
    assert xbmc.builtins_executed.count(NEXT_URL) == 1


def test_cancel_hides_up_next_and_nothing_plays(mon):
    dialog = up_next(mon)
    dialog.onClick(9001)
    assert dialog.closed and xbmc.Player.stops == 0
    play_to(mon, LENGTH - 60, 30)
    mon.tick(31)
    assert NEXT_URL not in xbmc.builtins_executed and xbmc.Player.stops == 0


def test_early_up_next_has_no_countdown_and_never_plays_by_itself(mon):
    """Review #1: Up next brought forward to a last chapter minutes before the end must not stop the episode."""
    start(mon)
    mon.session.upnext_at = LENGTH - 500
    play_to(mon, LENGTH - 500, 0)
    dialog = xbmcgui.xml_dialogs[-1]
    assert dialog.properties["button"] == "Play now" and dialog.properties.get("seconds", "") == ""
    play_to(mon, LENGTH - 470, 30)
    mon.tick(31)
    assert xbmc.Player.stops == 0 and NEXT_URL not in xbmc.builtins_executed


# -- Back out of the video stops it (owner, 2026-11-04) -----------------------------------------------

FULLSCREEN = "Window.IsVisible(fullscreenvideo)"


def test_leaving_the_video_with_back_stops_it(mon):
    start(mon)
    xbmc.cond_visibility[FULLSCREEN] = True
    play_to(mon, 600, 0)
    assert xbmc.Player.stops == 0
    xbmc.cond_visibility[FULLSCREEN] = False  # Back: Kodi shows the menus, the video would go on behind them
    play_to(mon, 601, 1)
    assert xbmc.Player.stops == 1


def test_no_stop_before_the_video_was_ever_full_screen(mon):
    start(mon)
    play_to(mon, 5, 0)  # still opening: not full screen yet
    play_to(mon, 6, 1)
    assert xbmc.Player.stops == 0


# -- start-up never loses Up next (AniVerse 2026-11-07 fixes) ---------------------------

def test_duration_not_known_at_start_is_waited_for(mon, monkeypatch):
    # A stream can report 0 s for a moment after it starts; that once meant no Up next at all.
    xbmc.Monitor.waits_before_abort = 100
    totals = iter([0.0, 0.0, LENGTH])
    monkeypatch.setattr(monitor_mod.PlaybackMonitor, "getTotalTime", lambda self: next(totals, LENGTH))
    start(mon)
    assert mon.session.duration == LENGTH and mon.session.upnext_at == LENGTH - 90


def test_failure_while_preparing_still_offers_up_next(mon, monkeypatch):
    def broken(directory, payload):
        raise OSError("db locked")
    monkeypatch.setattr(monitor_mod, "cleanup_after_start", broken)
    start(mon)
    assert mon.session.upnext_at == LENGTH - 90
    assert any("torrent cleanup" in m and "OSError" in m for _, m in xbmc.log_records)


def test_up_next_time_and_reason_are_logged(mon):
    start(mon)
    assert any(f"at {int(LENGTH - 90)} s (90 s before the end" in m for _, m in xbmc.log_records)
    play_to(mon, LENGTH - 89, 0)
    assert any("up next (2, 1) shown at" in m for _, m in xbmc.log_records)


def test_no_up_next_reason_is_logged(mon):
    start(mon, {"type": "movie", "id": 438631})
    assert mon.session.upnext_at is None
    assert any("no Up next (no next episode)" in m for _, m in xbmc.log_records)


def test_credits_chapter_reason_is_kept_for_the_log():
    s = Session("tv", 1, 1, 3)
    s.prepare(LENGTH, [], (1, 4))
    s.chapter(5, 6, "End Credits", 2500.0)
    assert s.upnext_at == 2500.0 and s.upnext_reason == "chapter 'End Credits'"
    s.chapter(6, 6, "Chapter 6", 2600.0)  # a later chapter never moves Up next back
    assert s.upnext_at == 2500.0


# -- Skip intro / ending from the file's chapters (owner, 2026-11-08; as AniVerse) ---------------------------

def test_opening_chapter_offers_skip_intro_once():
    s = Session("tv", 1, 1, 3)
    s.prepare(LENGTH, [], (1, 4))
    assert s.chapter(2, 6, "Opening", 95.0) == [("skip", {"type": "op", "chapter": 2})]
    assert s.chapter(2, 6, "Opening", 100.0) == []  # offered once
    assert s.skip_over({"type": "op", "chapter": 2}, 100.0)
    s.chapter(3, 6, "Chapter 3", 185.0)
    assert not s.skip_over({"type": "op", "chapter": 2}, 185.0)  # left the chapter: the button goes


@pytest.mark.parametrize("name", ["Opening", "OP", "Intro", "Opening Credits", "Title Sequence", "Main Titles"])
def test_opening_chapter_names(name):
    s = Session("tv", 1, 1, 3)
    s.prepare(LENGTH, [], (1, 4))
    assert s.chapter(2, 6, name, 95.0)
    assert s.upnext_at == LENGTH - 90  # an opening never brings Up next forward


@pytest.mark.parametrize("name", ["Prologue", "Chapter 2", "Operation", "Introducing Walter", ""])
def test_other_chapters_offer_nothing(name):
    s = Session("tv", 1, 1, 3)
    s.prepare(LENGTH, [], (1, 4))
    assert s.chapter(2, 6, name, 95.0) == []


def test_credits_chapter_offers_skip_ending_only_without_up_next():
    s = Session("tv", 1, 1, 3)
    s.prepare(LENGTH, [], (1, 4))
    assert s.chapter(7, 8, "End Credits", 2600.0) == [] and s.upnext_at == 2600.0
    film = Session("movie", 1, 0, 0)
    film.prepare(LENGTH, [], None)
    assert film.chapter(7, 8, "End Credits", 2600.0) == [("skip", {"type": "ed", "chapter": 7})]


def test_monitor_skip_intro_from_chapter_jumps_to_the_next_chapter(mon):
    start(mon)
    xbmc.info_labels.update({"Player.Chapter": "2", "Player.ChapterCount": "6", "Player.ChapterName": "Intro"})
    play_to(mon, 95, 0)
    prompt = mon._prompts[-1][0]
    assert prompt._window.getProperty("button") == "Skip intro"
    prompt._window.onClick(9000)
    assert "Action(ChapterOrBigStepForward)" in xbmc.builtins_executed


def test_monitor_chapter_skip_closes_when_the_chapter_ends(mon):
    start(mon)
    xbmc.info_labels.update({"Player.Chapter": "2", "Player.ChapterCount": "6", "Player.ChapterName": "Intro"})
    play_to(mon, 95, 0)
    prompt = mon._prompts[-1][0]
    xbmc.info_labels.update({"Player.Chapter": "3", "Player.ChapterName": "Chapter 3"})
    play_to(mon, 186, 3)
    assert not prompt.is_open
