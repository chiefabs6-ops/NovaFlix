# plugin.video.novaflix/resources/lib/gui/card_moves.py
"""The cards of one list that move after a video (Animations on Full): what they carry for it, and until when. The title page's
episodes and Home's Continue Watching; the moves themselves are drawn by tools/gen_layouts.py wide_card."""

import time

from resources.lib.gui import motion, wave

_clock = time.monotonic
SHOWN_S = 0.1   # Kodi draws the cards of a refilled list a frame later (gui/fill.py); by then they are there


class CardMoves:
    def __init__(self, window, control_id, names, seconds):
        """names: every property that makes a card of this list move. seconds: a move is over by then."""
        self._window, self._control_id = window, control_id
        self._names, self._seconds = names, seconds
        self._mark = None       # of the cards that move now (gui/motion.py)
        self._over_at = 0.0

    @property
    def running(self):
        return self._mark is not None

    @property
    def due(self):
        """They have had their time: end() them."""
        return self._mark is not None and _clock() >= self._over_at

    def on_new(self, entries, moves):
        """Cards on their way into the list. moves: {position: {property: value}}."""
        for n, properties in moves.items():
            for name, value in properties.items():
                entries[n].setProperty(name, value)
        self._start([entries[n] for n in moves])

    def on_shown(self, moves):
        """Cards that are there. What an earlier move left on them goes: with the new mark it would play again."""
        moving = []
        for n, properties in moves.items():
            card = wave.shown_card(self._window, self._control_id, n)
            for name in self._names:
                card.setProperty(name, properties.get(name, ""))
            moving.append(card)
        self._start(moving)

    def _start(self, entries):
        if entries:
            self._mark, self._over_at = motion.begin(entries), _clock() + self._seconds

    def end_once_shown(self):
        """The list was filled again: the old cards keep their mark until the new ones are drawn. Without it one that has faded
        away shows for a frame more (seen in Kodi, 2026-12-27)."""
        self._over_at = _clock() + SHOWN_S

    def end(self):
        """The cards are simply there: moving through the row never plays it again."""
        mark, self._mark = self._mark, None
        if mark is not None:
            motion.end(mark)
