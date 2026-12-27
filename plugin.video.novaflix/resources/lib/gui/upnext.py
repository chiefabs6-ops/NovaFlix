"""Up next grows (owner, 2026-12-25): Play on the card, or its countdown, and the next episode's picture grows from its place
in the card to the whole screen, darkened, with the episode's number and title. It stays while the video closes and the add-on
gets ready, until the first window of the play route is up. With Calm, Kodi's own look or no picture there is nothing.

It never holds anything up: the service opens it and goes on; a thread of its own looks after it (Kodi runs a window's key
presses in the thread that made it, so Back closes it at once). The route's windows are dialogs opened after it, so they and
every popup lie on top; stopping the video under an open dialog is fine (Kodi's PreviousWindow does not ask about dialogs:
20.5 and 21.3 source). Kodi's spinner of ui.run_plugin would lie on top and keep Back to itself: it goes while the picture is
up, and comes back when the picture goes before the route has shown anything."""

import threading
import time

import xbmc
import xbmcgui

from resources.lib import brand
from resources.lib.gui import ids, motion
from resources.lib.kodi import log, ui

SPINNER = "busydialognocancel"
STEP_S = 0.05
LONGEST_S = 8        # never longer than this after Play, whatever happens
STOP_SEEN_S = 3      # the video normally closes within a second; one that does not must not stay covered

_clock = time.monotonic


def _spawn(target):
    threading.Thread(target=target).start()  # not a daemon: Kodi waits for it to close its window (it ends on abort)


class _Window(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cancelled = False

    def onAction(self, action):
        if action.getId() in ids.ACTION_BACK:
            self.cancelled = True


class Grow:
    def __init__(self, art, episode, title):
        self._look = {"art": art, "episode": episode, "title": title or ""}
        self._started = threading.Event()   # the play route was asked for
        self._over = threading.Event()      # nothing comes: go
        self._began = _clock()
        _spawn(self._run)

    def started(self):
        self._started.set()

    def close(self):
        self._over.set()

    def _run(self):
        monitor, window, self._took_spinner, aborted = xbmc.Monitor(), None, False, False
        try:
            window = _Window(f"{brand.PREFIX}-upnext.xml", ui.addon().getAddonInfo("path"), "Default", "1080i")
            for key, value in self._look.items():
                window.setProperty(key, value)
            window.show()
            while not aborted and self._stays(window):
                aborted = monitor.waitForAbort(STEP_S)
        except Exception:
            log.exception("Up next picture failed")
        finally:
            if window is not None:
                self._shut(window, aborted)

    def _stays(self, window):
        passed = _clock() - self._began
        if window.cancelled or self._over.is_set() or passed >= LONGEST_S:
            return False
        if not self._started.is_set():
            return passed < STOP_SEEN_S or not xbmc.Player().isPlaying()
        if not ui.is_starting():
            return False        # the route's first window is up, or the route is over
        if xbmc.getCondVisibility(f"Window.IsActive({SPINNER})"):
            xbmc.executebuiltin(f"Dialog.Close({SPINNER},true)")
            self._took_spinner = True
        return True

    def _shut(self, window, aborted):
        if window.cancelled:
            ui.hold_back(ui.AFTER_POPUP_S)  # a second quick Back is not for the page
        window.close()
        if self._took_spinner and not aborted and ui.is_starting():
            xbmc.executebuiltin(f"ActivateWindow({SPINNER})")
            if not ui.is_starting():  # the route's window came in this very moment: nobody else would close this one
                xbmc.executebuiltin(f"Dialog.Close({SPINNER})")


def grow(art, episode, title):
    """The growing picture, or None where there is none. episode: the line above the title ("Episode 7")."""
    if not (art and ui.styled() and motion.full()):
        return None
    return Grow(art, episode, title)
