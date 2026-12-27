# plugin.video.novaflix/resources/lib/gui/finish.py
"""You finished a show (planning/decisions.md DEC-074): after the last episode there will ever be was watched in NovaFlix, a
full-screen panel. Never after a season or a film, and not for a show that goes on: TMDB must say that it has ended.

The service only leaves a note on the home window (which show, when); the NovaFlix window that is open shows the panel once
the video has closed. A last episode seen before leaves no note."""

import json
import time

import xbmc

from resources.lib import errors, media
from resources.lib.gui import dialogs, ids, motion
from resources.lib.kodi import log, paths, ui
from resources.lib.metadata.library import Library
from resources.lib.playback.monitor import GUI_PROPERTY
from resources.lib.storage.watching import WatchHistory

NOTE_PROPERTY = "novaflix.finished"   # IDs only: {"id": TMDB id, "at": ...}
NOTE_MAX_AGE_S = 60
ANY_POPUP = "System.HasActiveModalDialog"
OVER = {"Ended", "Canceled"}          # TMDB's status of a show with nothing more to come

_clock = time.time


def is_finale(title, season, episode):
    """The last episode of a show that is over."""
    if title.is_movie or title.status not in OVER or title.next_air:
        return False
    if title.last_aired and title.last_aired[0] > 0:
        return (season, episode) == tuple(title.last_aired[:2])
    regular = [s for s in title.seasons if s.number > 0 and s.episode_count]   # what aired last was a special
    last = max(regular, key=lambda s: s.number, default=None)
    return last is not None and (season, episode) == (last.number, last.episode_count)


class FinishWatch:
    """The service's side. tick(session) is given the monitor's session about once a second."""

    def __init__(self, directory=None):
        self._dir = directory or paths.profile_dir()
        self._session = None
        self._finale = False   # this session plays the last episode of a show, for the first time

    def tick(self, session):
        if session is self._session:
            return
        ended, finale = self._session, self._finale
        self._session, self._finale = session, False
        if session is not None:
            ui.clear_window_property(NOTE_PROPERTY)   # something else plays now: no panel after it for the old one
            self._finale = self._new_finale(session)
        elif finale and ui.get_window_property(GUI_PROPERTY) and self._seen(ended):
            ui.set_window_property(NOTE_PROPERTY, json.dumps({"id": ended.tmdb_id, "at": _clock()}))

    def _seen(self, session):
        states = WatchHistory(self._dir).states(session.media_type, session.tmdb_id)
        return states.get((session.season, session.episode), (0, 0, False))[2]

    def _new_finale(self, session):
        """Asked as the episode starts, before the monitor's first save can mark it. Saved data only."""
        if session.is_file or session.media_type != media.TV:
            return False
        title = Library(self._dir).cached_title(media.TV, session.tmdb_id)
        return title is not None and is_finale(title, session.season, session.episode) and not self._seen(session)


def take(showing=None):
    """The show to celebrate now (its TMDB ID, once), or None. The note stays while a video plays, a play route is starting
    or a popup is up. showing: (media type, TMDB ID) of the open title page; a note for another show is dropped."""
    note = ui.get_window_property(NOTE_PROPERTY)
    if not note:
        return None
    try:
        data = json.loads(note)
        tmdb_id, age = int(data["id"]), _clock() - float(data["at"])
    except (ValueError, KeyError, TypeError):
        log.warning("ignoring an unreadable finished-show note")
        ui.clear_window_property(NOTE_PROPERTY)
        return None
    if age > NOTE_MAX_AGE_S or (showing is not None and showing != (media.TV, tmdb_id)):
        ui.clear_window_property(NOTE_PROPERTY)
        return None
    if xbmc.getCondVisibility("Player.HasVideo") or ui.is_starting() or xbmc.getCondVisibility(ANY_POPUP):
        return None
    ui.clear_window_property(NOTE_PROPERTY)
    return tmdb_id


class _FinishWindow(dialogs._Modal):
    def onInit(self):
        self.setProperty("stage", "play" if self.getProperty(motion.PROPERTY) else "still")  # now that it is there
        self.setFocusId(ids.FINISH_MORE if self.getProperty("more") else ids.FINISH_CLOSE)

    def onClick(self, control_id):
        if control_id in (ids.FINISH_MORE, ids.FINISH_CLOSE):
            self.result = control_id == ids.FINISH_MORE
            self.close()


def _length(title):
    """"5 seasons · 62 episodes", what is known of it."""
    seasons = [s for s in title.seasons if s.number > 0]
    episodes = sum(s.episode_count or 0 for s in seasons)
    parts = [(ui.string(30538) if len(seasons) == 1 else ui.string(30431) % len(seasons)) if seasons else None,
             (ui.string(30587) if episodes == 1 else ui.string(30586) % episodes) if episodes else None]
    return " · ".join(p for p in parts if p)


def show(tmdb_id):
    """The panel. True: the owner chose "More like this"."""
    library = Library()
    try:   # both are saved: the show was just played
        title = library.title(media.TV, tmdb_id)
        more = library.more_like_this(media.TV, tmdb_id)
    except errors.NovaFlixError as exc:
        log.warning(f"no finished-show panel: {type(exc).__name__}: {exc}")
        return False
    window = _FinishWindow("novaflix-finish.xml", ui.addon().getAddonInfo("path"), "Default", "1080i")
    motion.mark(window)
    window.setProperty("title", title.title)
    window.setProperty("poster", title.poster or "")
    window.setProperty("episodes", _length(title))
    window.setProperty("more", "true" if more else "")   # as on the title page: no button to an empty page
    window.doModal()
    return bool(window.result)
