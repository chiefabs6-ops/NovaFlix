"""The video start screen (owner, 2026-12-24, "The line"): the show's picture and title from the moment a source is picked
until the video's first picture; then the line in the middle, its loading bar, lights up and the screen opens along it. With
Calm, or Kodi's own look, there is only the spinner.

Kodi switches to full-screen video under an open dialog (it forces that window: 20.5 and 21.3 source), so the video already
runs behind it. The screen belongs to the script that started the play route, which stays until the video shows, the
stream fails or Back is pressed: Back goes back to the source list. Kodi only takes note of a stream to play; its plugin call
(views/play.py ready) fetches it later, up to seconds later on a Fire TV stick, and then Kodi opens it. Meanwhile Kodi shows its
own spinner over a dark layer and gives it the keys; the screen closes it (Kodi goes on opening), so Back comes here."""

import contextlib
import time

import xbmc
import xbmcgui

from resources.lib import brand
from resources.lib.gui import ids, motion
from resources.lib.kodi import handover, log, ui

KODI_SPINNER = "Window.IsActive(busydialog)"
STEP_S = 0.05
WATCH_S = 0.015      # until Kodi's spinner is closed: a Back on it is Kodi's, and while the stream opens Kodi just ignores it
ASKED_S = 12         # longest wait for Kodi to ask for the stream; a Back on its spinner can end that call before it began
OPENS_S = 10         # ... and then to begin opening it, with nothing else playing or opening; if not, Kodi has dropped the start
FAILED_S = 1.0       # it was opening and nothing plays any more for this long: it could not be opened
LONGEST_S = 60       # never stay longer than this, whatever Kodi says
SEEK_S = 6.0         # longest wait for the service to jump to the saved position, and for the picture there
SEEK_NEAR_S = 10
MOVES_S = 0.4        # it plays there: right after the jump a Fire TV stick has no picture yet (a white band, 2026-12-25)
OPENING_S = 1.0      # tools/motion_screens.py: 870 ms, and a slow frame

_clock = time.monotonic


class _Window(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cancelled = False

    def onAction(self, action):
        if action.getId() in ids.ACTION_BACK:
            self.cancelled = True


class _Player(xbmc.Player):
    """Hears from Kodi how the opening goes. Made before the stream is given to Kodi: what it hears is about that one, also
    when another video still plays."""

    def __init__(self):
        super().__init__()
        self.opening = self.shows = self.over = False

    def onPlayBackStarted(self):  # noqa: N802 - Kodi's names; this one comes before a file is opened
        self.opening, self.over = True, False

    def onAVStarted(self):  # noqa: N802
        self.shows = self.opening  # else it is the one before, which opened slowly

    def onPlayBackStopped(self):  # noqa: N802 - also for a stream that cannot be opened
        self.over = self.opening

    onPlayBackEnded = onPlayBackError = onPlayBackStopped  # noqa: N815


class CalledOff(Exception):
    """Back was pressed while the source was being started."""


class Screen:
    """with loading(): what the debrid service has to do first; then play(). look: what the screen shows,
    words under title, line, art or banner (picture addresses) and size ("big": a short title); an add-on makes it in its
    gui/start_look.py. Without it the spinner and nothing else."""

    def __init__(self, look=None):
        self._look = look if look and ui.styled() and motion.full() else None
        self._window = None
        self._dropped = False   # Kodi does not ask for the stream, or has it and does not open it
        self._monitor = xbmc.Monitor()

    def _open(self):
        if self._look is None or self._window is not None:
            return
        window = _Window(f"{brand.PREFIX}-start.xml", ui.addon().getAddonInfo("path"), "Default", "1080i")
        for key, value in self._look.items():
            window.setProperty(key, value or "")
        window.setProperty("stage", "")
        window.show()
        window.setProperty("stage", "1")  # once it is up: Kodi skips the motion of what is set before
        self._window = window
        ui.window_opens()

    @contextlib.contextmanager
    def loading(self):
        """Raises CalledOff after a Back, whatever the work itself ended with. A message or a question that follows an error
        must not open under the screen, so an error closes it."""
        self._open()
        try:
            with contextlib.nullcontext() if self._window else ui.spinner():
                yield
        except Exception as exc:
            called_off = self._cancelled()
            self.close()
            if called_off:
                raise CalledOff from exc
            raise
        if self._cancelled():
            self.close()
            raise CalledOff

    def _cancelled(self):
        """Back was pressed. Kodi runs a window's waiting key presses only while the script waits in Kodi."""
        if self._window is None:
            return False
        self._monitor.waitForAbort(0.01)  # never 0: that waits for ever
        return self._window.cancelled

    def play(self, start, announced, resume_s=0):
        """Run start (ui.play) and stay until the video shows. False: Back was pressed before that; the video does not start,
        or the service stops it. announced: what the service was told about it. resume_s: the service jumps there first
        (playback/monitor.py), so the screen opens after that."""
        self._open()
        if self._window is None:
            start()
            return True
        try:
            self._window.setProperty("stage", "2")
            self._close_kodi_spinner()
            player = _Player()
            start()
            shows = self._until_it_shows(player, announced)
            if shows is None:
                log.info("Back while the video was starting")
                if (handover.call_off(announced) or self._dropped) and ui.get_window_property(handover.HANDOFF_PROPERTY) == announced:
                    ui.clear_window_property(handover.HANDOFF_PROPERTY)  # it is not the next video's
                return False
            if shows:
                self._catch_up(player, resume_s)
                self._window.setProperty("stage", "open")
                self._monitor.waitForAbort(OPENING_S)
                if self._window.cancelled:
                    player.stop()
            return True
        finally:
            self.close()

    def _close_kodi_spinner(self):
        """One of an earlier start can be left under the source list. Kodi 20 ends itself when a second one opens over it."""
        until = _clock() + 1.0
        while xbmc.getCondVisibility(KODI_SPINNER) and _clock() < until:
            xbmc.executebuiltin("Dialog.Close(busydialog,true)")
            if self._monitor.waitForAbort(STEP_S):
                return

    def _until_it_shows(self, player, announced):
        """True: the video shows. False: it does not come (the service tells the owner). None: Back."""
        began, asked_at, silent_since, spinner_closed = _clock(), None, None, False
        while not player.shows:
            if self._monitor.waitForAbort(STEP_S if player.opening and spinner_closed else WATCH_S):
                return False
            now = _clock()
            if xbmc.getCondVisibility(KODI_SPINNER):
                xbmc.executebuiltin("Dialog.Close(busydialog,true)")
                spinner_closed = player.opening
            if self._window.cancelled:
                return True if player.shows else None
            if handover.called_off(announced):  # a Back that reached Kodi's own spinner (views/play.py ready)
                return None
            if player.opening:
                silent_since = None if player.isPlaying() else silent_since or now
                failed = player.over or (silent_since is not None and now - silent_since > FAILED_S)
            elif handover.is_waiting():
                failed = False
                if now - began > ASKED_S and not player.isPlaying():
                    self._dropped = True
                    return None
            else:
                # Kodi opens one stream at a time: while an earlier, slow one still opens, this one waits its turn.
                asked_at, failed = None if player.isPlaying() else asked_at or now, False
                if asked_at is not None and now - asked_at > OPENS_S:
                    self._dropped = True
                    return None
            if failed or now - began > LONGEST_S:
                log.info("the video did not start")
                return False
        return True

    def _catch_up(self, player, resume_s):
        until, there = _clock() + SEEK_S, None
        while resume_s > 0 and _clock() < until and not self._window.cancelled:
            try:
                position = player.getTime()
            except RuntimeError:  # stopped meanwhile
                return
            if position < resume_s - SEEK_NEAR_S or xbmc.getCondVisibility("Player.Caching"):
                there = None
            elif there is None:
                there = position
            elif position - there >= MOVES_S:
                return
            if self._monitor.waitForAbort(STEP_S):
                return

    def close(self):
        window, self._window = self._window, None
        if window is not None:
            if window.cancelled:
                ui.hold_back(ui.AFTER_POPUP_S)
            window.close()
