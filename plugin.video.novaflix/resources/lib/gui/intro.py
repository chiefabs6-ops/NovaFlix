"""The add-on opens (owner, 2026-12-24): the first time after Kodi started, the logo plays over Home for about 1.5 s
(tools/motion_screens.py, intro) and Home's words and rows rise into place. Home loads underneath as always."""

import xbmcgui

from resources.lib import brand
from resources.lib.gui import motion
from resources.lib.kodi import ui

PROPERTY = "intro"                        # the app window's: "cover" as it opens, "play" while the layout plays it
OPENED_PROPERTY = f"{brand.PREFIX}.opened"   # window 10000: kept until Kodi stops
MOUSE_MOVE = 107                          # a pointer that moved is not a press


def prepare(window, show_id=None):
    """Call it before the app window opens. show_id: started for one show, which opens over Home at once."""
    full = motion.mark(window)
    first = not xbmcgui.Window(10000).getProperty(OPENED_PROPERTY)
    ui.set_window_property(OPENED_PROPERTY, "true")
    window.setProperty(PROPERTY, "cover" if full and first and not show_id else "")


def play(window):
    """The window is on the screen: go. Kodi shows no motion for what was set before that."""
    if window.getProperty(PROPERTY) == "cover":
        window.setProperty(PROPERTY, "play")


def end(window, action_id=None):
    """A key press or click, or the window coming back: the intro is over."""
    if action_id != MOUSE_MOVE:
        window.setProperty(PROPERTY, "")
