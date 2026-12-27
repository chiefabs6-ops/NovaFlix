"""The big animations (owner, 2026-12-24): opening the add-on, a show page, a video, and finishing a show.

They play only with Settings, General, Animations on Full. The layouts ask Window.Property(motion): an animation there needs
the condition FULL, and must end in the plain picture, so that Calm (and a property that never came) shows the same page.
Rules for the Fire TV stick: one large picture moves at a time, nothing waits for an animation, any key ends it."""

import time

from resources.lib import brand
from resources.lib.kodi import ui

SETTING = "animations"
FULL_VALUE = 0          # settings.xml: 0 Full, 1 Calm
PROPERTY = "motion"
MOVES = "moves"                       # a ListItem's: the mark of the move it belongs to
MOVES_PROPERTY = f"{brand.PREFIX}.moves"   # Kodi's Home window: the mark of the move that plays now


def full():
    return ui.addon().getSettingInt(SETTING) == FULL_VALUE


def mark(window):
    """Tell a window's layout whether its big animations play. Call it before the window opens. Returns full()."""
    on = full()
    window.setProperty(PROPERTY, "full" if on else "")
    return on


def begin(entries):
    """These ListItems move once they are drawn (their layouts' animations: tools/layout_parts.py moves_now). Call it before
    they go into their list. A mark on them and on Kodi's Home window: end() takes away only the window's, because a card
    that is on the screen must not be written to (Kodi reads it at that moment, without a lock)."""
    mark = str(time.monotonic_ns())
    for entry in entries:
        entry.setProperty(MOVES, mark)
    ui.set_window_property(MOVES_PROPERTY, mark)
    return mark


def end(mark):
    """Those cards are simply there."""
    if ui.get_window_property(MOVES_PROPERTY) == mark:
        ui.clear_window_property(MOVES_PROPERTY)
