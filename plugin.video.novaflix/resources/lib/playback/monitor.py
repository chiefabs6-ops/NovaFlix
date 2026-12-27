"""The service's player monitor (DEC-047): history, audio/subtitles, skip
button, Up next and playback errors for movies and episodes started from NovaFlix.

Only playback that the plugin announced through the hand-off window property
(IDs only, SEC-15) is tracked; anything else Kodi plays is ignored. The property is
taken when Kodi starts to open the stream, so one that fails or is stopped while
opening never lends its film or episode to the next video.

Kodi's events, from its 21.3 source: onPlayBackStarted comes for every file before it
is opened, onAVStarted once it plays. A file opened over a playing one brings no stop
event for the old one, and one opened while another still opens waits its turn. A stream
that cannot be opened brings onPlayBackStopped, just as Stop does; onPlayBackError is never
sent to add-ons. Only Kodi's own "Playback failed" box tells the two apart. A connection
lost half way brings onPlayBackEnded, just as the end of the file does: only the position
says whether the episode was seen.
Slow work (title details, pre-search) runs in background threads so
Kodi's player callbacks never wait on the network.

Up next buttons (Choose source, End episode) never start anything while the episode
still plays: they stop it, and tick() runs the next step once Kodi's player has closed.
One transition at a time; further presses are ignored until it has run.
"""

import math
import json
import threading
import time
from urllib.parse import parse_qsl, urlsplit

import xbmc

from resources.lib import router
from resources.lib.gui import upnext
from resources.lib.kodi import handover, log, paths, player, ui
from resources.lib.kodi.handover import HANDOFF_PROPERTY
from resources.lib.playback import streams
from resources.lib.playback.session import Session
from resources.lib.storage.watching import WatchHistory

READY = router.build_url("play/ready")   # the address of every stream NovaFlix plays (ui.play)
HANDOFF_MAX_AGE_S = 30    # Kodi starts to open a stream within seconds; older, it is not what opens now
OK_BOX = "Window.IsVisible(okdialog)"
PLAYBACK_FAILED = 16026   # Kodi's own string: the heading of its box for a stream it could not open
ERROR_BOX_WAIT_S = 3      # it opens before the stop event reaches us; without it by then, the owner stopped it
OPEN_SHOW_PROPERTY = "novaflix.open_show"  # End episode: "tv:1396" / "movie:438631", the title page to return to
GUI_PROPERTY = "novaflix.gui"              # set while the NovaFlix window is open (gui/app.py)
SKIP_SHOW_S = 60     # Skip intro / ending stays 1 minute, until pressed, or until its chapter ends
UPNEXT_SHOW_S = 20
FULLSCREEN = "Window.IsVisible(fullscreenvideo)"
AUTOPLAY_WINDOW_S = 180  # Up next counts down and plays by itself only this close to the end (credits, last 90 s)
STOP_WAIT_S = 10       # longest wait for Kodi's player to close before a transition gives up
DURATION_WAIT_S = 10   # longest wait for a stream to report its length after it starts
AUDIO_LANGUAGES = ["eng", None]            # settings: English, Kodi default
AUDIO_NAMES = {"eng": "en", "pol": "pl"}  # for the notice when the file has no such track (media.language_name)
TAB_AUDIO = {"pl": "pol"}                 # picked in the Polish tab: Polish sound (owner, 2026-12-24)

_clock = time.time


def _take_announced(free_since=0.0, start=None):
    """The playback the plugin announced: (payload, Session), or None. Taken: the property is cleared.
    start: the number of the start Kodi opens (PlaybackMonitor._start_opening). Only its own announcement is taken; one that
    waits for a later pick stays, and a start the owner called off is still known by its number. Without it (None) the one
    that waits is taken, unless it is too old to be what Kodi opens now. free_since: when Kodi was done opening the file
    before this one; the wait for that does not count as age."""
    payload = waiting = ui.get_window_property(HANDOFF_PROPERTY)
    if start is not None and (not start or handover.start_of(waiting) != start):
        payload = handover.called_off_start(start)
    if not payload:
        return None
    if payload == waiting:
        ui.clear_window_property(HANDOFF_PROPERTY)
    try:
        data = json.loads(payload)
        session = Session(data["type"], data["id"], data.get("season"), data.get("episode"), data.get("resume_s"),
                          audio=data.get("audio"))
        age = abs(_clock() - max(float(data["at"]), free_since)) if data.get("at") else 0.0
    except (ValueError, KeyError, TypeError):
        log.warning("ignoring unreadable playback hand-off")
        return None
    if start is None and age > HANDOFF_MAX_AGE_S:
        log.info(f"playback of {session.media_type}:{session.tmdb_id} never started")
        return None
    return payload, session


def _error_box():
    """Kodi's "Playback failed" box is open. Another OK box is told apart by its heading; a skin that hides the
    heading gets the benefit of the doubt."""
    if not xbmc.getCondVisibility(OK_BOX):
        return False
    heading = xbmc.getInfoLabel("Control.GetLabel(1)")
    if heading and heading != xbmc.getLocalizedString(PLAYBACK_FAILED):
        log.debug("another OK box is open, not Kodi's playback error")
        return False
    return True


def cleanup_after_start(directory, payload_json):
    """Playback started: remove the torrent NovaFlix added for it, unless kept (DEC-019)."""
    from resources.lib.debrid import service
    from resources.lib.storage.added import AddedTorrents

    try:
        payload = json.loads(payload_json or "{}")
    except ValueError:
        return
    torrent_id = payload.get("cleanup_torrent")
    added = AddedTorrents(directory)
    if not torrent_id or not added.is_ours(torrent_id) or added.is_kept(torrent_id):
        return
    try:
        client = service.client(directory)
        if client is None:
            return
        client.delete_torrent(torrent_id)
        added.forget(torrent_id)
        log.info("removed torrent added for this playback")
    except Exception as exc:
        # Logged only: a cleanup failure is never a playback error (DEC-019).
        log.warning(f"torrent cleanup failed: {type(exc).__name__}: {exc}")


def apply_streams(language):
    """DEC-027 preferred audio, then DEC-026 Signs & Songs subtitles with English audio."""
    if not language:
        return
    data = player.streams() or {}
    audio = data.get("audiostreams") or []
    current = (data.get("currentaudiostream") or {}).get("index")
    log.info(f"audio tracks: {[(s.get('index'), s.get('language'), s.get('name')) for s in audio]}, "
             f"playing {current}")
    chosen = streams.pick_audio(audio, language, current)
    if chosen is not None:
        player.set_audio(chosen)
        current = chosen
    elif not streams.audio_is(audio, current, language):
        # DEC-027 keeps Kodi's track; say so, so another source can be chosen at once.
        from resources.lib import media
        ui.notify("NovaFlix", ui.string(30228) % media.language_name(AUDIO_NAMES[language]))
    if not streams.audio_is(audio, current, "eng"):
        return  # not English audio: Kodi's subtitle choice stays
    mode, index = streams.pick_subtitle(data.get("subtitles") or [])
    if mode == "on":
        player.set_subtitle(index)
    else:
        player.subtitles_off()


def _chapter():
    """(chapter now playing, chapter count, chapter name) from Kodi, or None when the file has no chapters."""
    try:
        current = int(xbmc.getInfoLabel("Player.Chapter") or 0)
        count = int(xbmc.getInfoLabel("Player.ChapterCount") or 0)
    except ValueError:
        return None
    if not current or not count:
        return None
    return current, count, xbmc.getInfoLabel("Player.ChapterName")


def _saved_episode(tmdb_id, season, episode):
    """The next episode's picture, title and plot from the saved season (the title page saved it); no
    network during playback. {} when the season is not saved."""
    from resources.lib import media
    from resources.lib.metadata.library import Library
    try:
        stub = media.Title(media_type=media.TV, tmdb_id=int(tmdb_id), title="")
        found = next((e for e in Library().cached_season_episodes(stub, season) or [] if e.number == episode), None)
    except Exception as exc:  # noqa: BLE001 - details are decoration; Up next still works
        log.warning(f"up next details: {type(exc).__name__}")
        return {}
    if found is None:
        return {}
    from resources.lib.gui import cards
    # the big one: Play now grows it to the whole screen (gui/upnext.py), and by then Kodi has it
    return {"art": found.still_hd or found.still or "", "title": found.title or "", "plot": cards.cut(found.overview, 140)}


def _title_url(session, season, episode, resume_s=None):
    from resources.lib.views import watch
    if session.media_type == "movie":
        season = episode = None
    return watch.watch_url(session.media_type, session.tmdb_id, season, episode, resume_s, session.audio)


def retry_url(session):
    """The source list again for what could not be played, to go on at the same place."""
    return _title_url(session, session.season, session.episode, session.resume_s)


class PlaybackMonitor(xbmc.Player):
    def __init__(self, directory=None):
        super().__init__()
        self._dir = directory or paths.profile_dir()
        self.session = None
        self._payload = None        # what the plugin announced for it
        self._unwanted = False      # what plays was called off by the owner: to be stopped
        self._prompts = []          # [(Prompt, close_at, skip interval or None)]
        self._threads = []
        self._transition = None     # [kind, title page, url, deadline]: waiting for the player to close
        self._grow = None           # Up next's picture, grown over that time (gui/upnext.py)
        self._opening = None        # while Kodi opens a file: what we announced for it, or False (not ours)
        self._opened_at = 0.0       # when Kodi was last done opening a file
        self._unopened = None       # [Session, payload, deadline, failed, waiting]: stopped before it played

    # -- Kodi callbacks ----------------------------------------------------------

    def onPlayBackStarted(self):
        if self.session is not None:
            self._finish()  # opened over the playing one: no stop event comes for that
        self._unopened = None
        self._unwanted = False
        free_since = _clock() if self._opening is not None else self._opened_at
        self._opening = _take_announced(free_since, self._start_opening()) or False

    def _start_opening(self):
        """The number of the start Kodi opens or plays: "" for a video that is not NovaFlix's, None when Kodi does not say
        (it has just stopped)."""
        try:
            address = self.getPlayingItem().getPath()
        except RuntimeError:
            return None
        if not address.startswith(READY):
            return ""
        return dict(parse_qsl(urlsplit(address).query)).get("start", "")

    def onAVStarted(self):
        opening, self._opening = self._opening, None
        self._opened_at = _clock()
        if self.session is not None:
            self._finish()  # switched without a stop event
        if opening is None:            # the service started while the file was being opened
            opening = _take_announced(start=self._start_opening())
        if not opening:
            return
        payload, session = opening
        if handover.called_off(payload):
            log.info("the owner went back while it opened: stopping it")
            self._unwanted = True
            self._stop_unwanted()
            return
        self.session, self._payload = session, payload
        if session.is_file:
            return  # My TorBox file: only Back is looked after (tick)
        self._background(self._clean_up, payload)
        self._background(self._prepare, session)

    def onPlayBackStopped(self):
        opening, self._opening = self._opening, None
        self._unwanted = False
        self._finish()
        if opening:
            payload, session = opening
            waiting = ui.get_window_property(HANDOFF_PROPERTY)
            self._unopened = [session, payload, None, _error_box(), waiting]  # tick() goes on

    def onPlayBackSeek(self, time, seekOffset):  # noqa: N803 - Kodi's argument names; milliseconds
        if self.session is not None:
            self.session.position = time / 1000.0  # a jump to the end can end the file before the next tick

    def _stop_unwanted(self):
        """Not while the owner's next pick waits its turn: a stop would take that away too, and Kodi replaces this one by
        itself."""
        waiting = ui.get_window_property(HANDOFF_PROPERTY)
        if not waiting or handover.called_off(waiting):
            self._unwanted = False
            self.stop()

    def onPlayBackEnded(self):
        self._opening = None
        self._unwanted = False
        session = self.session
        following = next((run for prompt, _, _, run in self._prompts if run and prompt.is_open),
                         None) if session is not None else None
        if following and self._transition is None:
            following()  # the file ended before the countdown did: Up next goes on, as it would have at zero
        self._finish()

    def onPlayBackError(self):  # not sent by Kodi 21 (see above); kept for a version that does
        opening, self._opening = self._opening, None
        session = self._finish()
        if opening:
            self._opening_failed(*reversed(opening))
        elif session:
            self._ask_other_source(session)

    # -- work --------------------------------------------------------------------

    def _check_unopened(self, now):
        """The stream was stopped before it played. With Kodi's "Playback failed" box it could not be opened: once
        the owner has closed that box, offer another source. Without it the owner stopped it: nothing to ask, and
        the torrent stays (perhaps just downloaded) for the next try. Either way Kodi has dropped a file that was
        waiting its turn, so its announcement goes too; one made after the stop is a new pick and stays."""
        session, payload, deadline, failed, waiting = self._unopened
        if handover.called_off(payload):  # nobody waits for it: no question, only the announcement goes
            failed = False
        if not handover.called_off(payload) and _error_box():
            self._unopened[3] = True
        elif failed and xbmc.getCondVisibility(OK_BOX):
            pass  # some other box now: ask when it is gone
        elif failed:
            self._drop(waiting)
            self._opening_failed(session, payload)
        elif deadline is None:
            self._unopened[2] = now + ERROR_BOX_WAIT_S
        elif now >= deadline and not handover.is_waiting():  # else Kodi has yet to ask for the pick that waits
            self._drop(waiting)

    def _drop(self, waiting):
        self._unopened = None
        if waiting and ui.get_window_property(HANDOFF_PROPERTY) == waiting:
            ui.clear_window_property(HANDOFF_PROPERTY)

    def _opening_failed(self, session, payload):
        log.warning(f"the stream of {session.media_type}:{session.tmdb_id} could not be opened")
        self._background(self._clean_up, payload)
        self._ask_other_source(session)

    def _ask_other_source(self, session):
        if not session.is_file and ui.confirm("NovaFlix", ui.string(30220)):
            ui.run_plugin(retry_url(session))

    def _background(self, target, *args):
        thread = threading.Thread(target=target, args=args, daemon=True)
        self._threads.append(thread)
        thread.start()

    def _clean_up(self, payload):
        """On its own thread: TorBox can take its time, and the resume point must not wait for it."""
        try:
            cleanup_after_start(self._dir, payload)
        except Exception as exc:
            log.warning(f"torrent cleanup skipped: {type(exc).__name__}: {exc}")

    def _prepare(self, session):
        """Each step is guarded: one failing step never costs Up next (stick 2026-11-07: some
        episodes showed no Up next at all, with nothing in the log)."""
        try:
            choice = ui.addon().getSettingInt("audio_language")
            apply_streams(TAB_AUDIO.get(session.audio) or (
                AUDIO_LANGUAGES[choice] if 0 <= choice < len(AUDIO_LANGUAGES) else None))
        except Exception as exc:
            log.warning(f"audio/subtitle choice skipped: {type(exc).__name__}: {exc}")
        duration = self._duration()
        if duration is None or session is not self.session:
            return  # stopped before the length was known, or another video plays by now
        try:
            self._prepare_timing(session, duration)
        except Exception:
            log.exception(f"Up next times not set for {session.media_type}:{session.tmdb_id} "
                          f"S{session.season}E{session.episode}")

    def _duration(self):
        """The file's length; streams can report 0 s for a moment after they start. None once stopped."""
        monitor = xbmc.Monitor()
        for _ in range(int(DURATION_WAIT_S / 0.5)):
            try:
                duration = self.getTotalTime()
            except RuntimeError:
                return None
            if duration > 0:
                return duration
            if monitor.waitForAbort(0.5):
                return None
        log.warning(f"length still unknown after {DURATION_WAIT_S} s: no Up next")
        return None

    def _prepare_timing(self, session, duration):
        if 0 < session.resume_s < duration - 30:
            session.position = float(session.resume_s)  # stopped before the next tick, this is where it was
            self.seekTime(session.resume_s)
            log.info(f"resumed at {session.resume_s} s")
        session.prepare(duration, [], self._next_ref(session))  # no skip-intro data for movies and shows yet
        log.info(f"tracking {session.media_type}:{session.tmdb_id} S{session.season}E{session.episode}: "
                 f"{int(duration)} s, " + (
                     f"up next {session.next_episode} at {int(session.upnext_at)} s ({session.upnext_reason})"
                     if session.upnext_at is not None else f"no Up next ({session.upnext_reason})") +
                 f", chapters {xbmc.getInfoLabel('Player.ChapterCount') or 'none'}")

    def _title(self, session):
        from resources.lib.metadata.library import Library
        return Library(self._dir).title(session.media_type, session.tmdb_id)

    def _next_ref(self, session):
        """(season, episode) after this one that has aired, or None (movies, last aired episode)."""
        if session.media_type == "movie":
            return None
        try:
            from resources.lib.metadata.library import Library
            return Library(self._dir).next_episode(self._title(session), session.season, session.episode)
        except Exception as exc:
            log.warning(f"no Up next: title details unavailable ({type(exc).__name__})")
            return None

    def tick(self, now=None):
        """Called about once a second by the service loop."""
        now = time.monotonic() if now is None else now
        if self._transition is not None:
            self._continue_transition(now)
            return
        if self._unwanted:
            self._stop_unwanted()
            return
        session = self.session
        if session is None:
            if self._unopened is not None:
                self._check_unopened(now)
            return
        if handover.called_off(self._payload):  # it began to play in the moment the owner went back
            self.stop()
            return
        try:
            if not self.isPlayingVideo():
                return
            position = self.getTime()
        except RuntimeError:
            return
        # Back out of the video stops it (owner, 2026-11-04): Kodi would keep it playing behind the menus.
        # Only once it has been full screen, so the moments while it opens never stop it.
        if xbmc.getCondVisibility(FULLSCREEN):
            session.seen_fullscreen = True
        elif getattr(session, "seen_fullscreen", False):
            log.info("video left with Back: stopping it")
            session.seen_fullscreen = False
            ui.hold_back(ui.AFTER_POPUP_S)  # a second quick Back was for the video too, not for the page behind it
            self.stop()
            return
        if session.is_file:
            return
        chapter = _chapter()
        events = session.chapter(*chapter, position) if chapter else []
        for event in events + session.tick(position, now):
            if event[0] == "save":
                self._save(session)
            elif event[0] == "skip":
                self._offer_skip(event[1], now)
            elif event[0] == "upnext":
                log.info(f"up next {event[1]} shown at {int(position)} s ({session.upnext_reason})")
                self._offer_next(session, event[1], now)
        self._expire_prompts(session, position, now)

    def _save(self, session, position=None):
        if not session.duration or session.is_file:
            return
        WatchHistory(self._dir).save_position(session.media_type, session.tmdb_id, session.season, session.episode,
                                              session.position if position is None else position, session.duration)

    def _show(self, text, button, action, close_at, interval=None, button2=None, action2=None, details=None,
              on_expire=None):
        """on_expire: run when the prompt's time runs out with it still open (Up next plays by itself)."""
        from resources.lib.kodi.prompt import Prompt
        prompt = Prompt(text, button, action, button2, action2, details=details)
        prompt.show()
        self._prompts.append((prompt, close_at, interval, on_expire))

    def _offer_skip(self, interval, now):
        label = ui.string(30216 if interval["type"] == "op" else 30217)
        if "chapter" in interval:  # from the file's chapters: the next chapter is where it goes on
            action = lambda: xbmc.executebuiltin("Action(ChapterOrBigStepForward)")
        else:
            action = lambda: self.seekTime(interval["end"])
        self._show("", label, action, now + SKIP_SHOW_S, interval)
        log.info(f"skip {interval['type']} offered" + (f" (chapter {interval['chapter']})" if "chapter" in interval else ""))

    def _offer_next(self, session, next_ref, now):
        from resources.lib.views import watch
        season, episode = next_ref

        def presearch():
            watch.presearch(self._title(session), season, episode,
                            cancelled=lambda: session.cancelled or xbmc.Monitor().abortRequested())

        self._background(presearch)  # DEC-030: the sources are ready when Play now is pressed
        url = _title_url(session, season, episode) + "&auto=1"  # the best ready source, no list (board 4)

        details, number = _saved_episode(session.tmdb_id, season, episode), ui.string(30404) % (season, episode)

        def play():
            self._begin_transition("choose", session, url, done=True, grow=(details.get("art"), number, details.get("title")))

        def cancel():
            session.upnext_cancelled = True
        # Brought forward to a long last chapter, Up next only offers: the episode is not over yet.
        near_end = session.duration - session.position <= AUTOPLAY_WINDOW_S
        self._show(ui.string(30407) % number, ui.string(30563), play,
                   now + UPNEXT_SHOW_S, button2=ui.string(30260), action2=cancel,
                   details=details, on_expire=play if near_end else None)
        if near_end:
            session.upnext_cancelled = True  # this was the last call: closed with any key, it stays closed
            self._prompts[-1][0].set_countdown(UPNEXT_SHOW_S, UPNEXT_SHOW_S)

    # -- transitions (Up next buttons) -------------------------------------------

    def _begin_transition(self, kind, session, url=None, done=False, grow=None):
        """Stop the episode first; tick() runs the next step once the player has closed. done: Up next (button or
        countdown), so the episode counts as watched even when its credits start before 90 % (owner, 2026-12-24);
        never in the first half, where a chapter can be named like an ending. grow: (picture, "S1 E2", title) of Up next."""
        if self._transition is not None or session is not self.session:
            log.info(f"{kind}: ignored, a playback transition is already running")
            return
        page = f"{session.media_type}:{session.tmdb_id}"
        if kind == "end":
            session.cancelled = True  # the Up next pre-search stops
            # Set before stopping: the NovaFlix window under the video reads it as soon as the video closes.
            ui.set_window_property(OPEN_SHOW_PROPERTY, page)
        session.done = done and session.duration > 0 and session.position >= session.duration / 2
        self._transition = [kind, page, url, None]  # deadline set by the next tick
        self._close_prompts()
        log.info(f"{kind}: stopping {page} S{session.season}E{session.episode}")
        self._grow = upnext.grow(*grow) if grow else None
        self.stop()

    def _continue_transition(self, now):
        kind, page, url, deadline = self._transition
        if deadline is None:
            deadline = self._transition[3] = now + STOP_WAIT_S
        if self._playing():
            if now < deadline:
                return
            log.warning(f"{kind}: playback did not stop within {STOP_WAIT_S} s; nothing started")
            self._transition = None
            if self._grow is not None:
                self._grow.close()
            if self.session is not None:
                self.session.done = False  # it plays on: the usual rule again
            ui.clear_window_property(OPEN_SHOW_PROPERTY)
            ui.notify("NovaFlix", ui.string(30317), error=True)
            return
        self._transition = None
        if self.session is not None:
            self._finish()  # stopped without a stop event: save and clean up now
        if kind == "choose":
            ui.run_plugin(url)
            if self._grow is not None:
                self._grow.started()
        else:
            self._return_to_show(page)

    def _playing(self):
        try:
            return self.isPlaying()
        except RuntimeError:
            return False

    def _return_to_show(self, page):
        """page: "tv:1396" / "movie:438631", the title page to open."""
        if ui.get_window_property(GUI_PROPERTY):
            return  # the NovaFlix window under the video opens the title page (gui/app.py, gui/title.py)
        ui.clear_window_property(OPEN_SHOW_PROPERTY)
        xbmc.executebuiltin(f"RunPlugin({router.build_url('launch', title=page)})")

    def _expire_prompts(self, session, position, now):
        keep, expired = [], []
        for prompt, close_at, interval, on_expire in self._prompts:
            if not prompt.is_open:
                continue
            if now >= close_at or (interval and not session.skip_over(interval, position)):
                prompt.close()
                if on_expire and now >= close_at:
                    expired.append(on_expire)
                continue
            if on_expire:  # Up next: the countdown on Play now
                prompt.set_countdown(max(0, math.ceil(close_at - now)), UPNEXT_SHOW_S)
            keep.append((prompt, close_at, interval, on_expire))
        self._prompts = keep
        for run in expired:
            run()

    def _close_prompts(self):
        for prompt, *_ in self._prompts:
            prompt.close()
        self._prompts = []

    def _finish(self):
        session, self.session = self.session, None
        self._close_prompts()
        if session is None:
            return None
        self._save(session, session.duration if session.done else None)
        ui.say_saved()
        if player.folder_path().startswith(router.BASE_URL):
            ui.refresh()  # watched marks / resume points in the open list
        return session
