"""Changing a card that is on the screen, and the cards of a new page arriving in a wave."""

import threading
import time

from resources.lib.gui import motion

WAVE = "wave"   # a ListItem's: turn() (tools/layout_parts.py wave_card)
ROW = 8         # posters in a row of the screen
WAVE_S = 1.0    # the wave is over (720 ms) before this; the next tick after it ends it

_own_list = threading.Lock()


def shown_card(window, control_id, index):
    """A card of a list on the screen, to change it. Never change what control.getListItem() returns: that is the page's own
    ListItem, made with offscreen=True (a page makes many at once), so it skips Kodi's lock, and Kodi could be reading the
    very text that is being replaced. WindowXML.getListItem() is Kodi's way to a second handle on the same card, one that
    waits for the lock. So the card passes through the window's own list, which our windows do not show (they name no
    <views>). removeItem, not clearList: that also drops the card's drawn look. (Kodi 20 and 21 source, 2026-12-25.)"""
    item = window.getControl(control_id).getListItem(index)
    with _own_list:
        for _ in range(2):
            window.addItem(item)
            try:
                card = window.getListItem(0)
            finally:
                window.removeItem(0)
            if card.getLabel() == item.getLabel():
                break
            # Kodi emptied the window's list in between (a show page or a video came over the window) and gave a blank card
    return card


def turn(column, focused=False):
    """A card's turn in a wave: its column, from 1; "s3" for the card its list draws in the focused look. Kodi makes the two
    looks apart, so with one name a key that leaves the card would play it again."""
    return f"{'s' if focused else ''}{min(column, ROW)}"


def columns(count, position, on_screen=4):
    """{index: turn} for a list that Kodi scrolls to `position`, whose card is drawn in the focused look: on_screen whole
    cards and the edge of the next one. Kodi scrolls only as far as it must, so the card then stands last."""
    first = max(0, position - on_screen + 1)
    return {n: turn(n - first + 1, n == position) for n in range(first, min(count, first + on_screen + 1))}


class Wave:
    """The first screen's cards arrive column by column (Animations on Full; owner, 2026-12-25). One per window."""

    def __init__(self, window):
        self.window = window
        self.mark = None    # gui/motion.py begin()
        self.since = 0.0

    def play(self, rows, selected):
        """rows: the ListItems of each row on the screen; selected: those that get the focused look at once. Call it
        before they go into their lists. A row's ninth card (only its edge shows) comes with the eighth."""
        self.end()
        if not self.window.getProperty(motion.PROPERTY) or not any(rows):
            return
        for row in rows:
            for n, item in enumerate(row):
                item.setProperty(WAVE, turn(n + 1, any(item is s for s in selected)))
        self.since = time.monotonic()
        self.mark = motion.begin([item for row in rows for item in row])

    def take(self, mark):
        """Something else moves under this mark (the menu): end it as a wave."""
        self.end()
        self.mark, self.since = mark, time.monotonic()

    def end(self):
        """Every card is simply there."""
        mark, self.mark = self.mark, None
        if mark is not None:
            motion.end(mark)

    def tick(self):
        if self.mark is not None and time.monotonic() - self.since >= WAVE_S:
            self.end()
