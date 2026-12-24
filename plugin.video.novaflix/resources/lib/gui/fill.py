# plugin.video.novaflix/resources/lib/gui/fill.py
"""Filling a list again without losing the owner's place.

Kodi carries out setFocusId, reset, addItems and selectItem at its next frames, in that order. So right after a fill the
list still tells the old place, and a frame can come between the emptying and the new cards: an empty list cannot hold
focus, and Kodi then gives it to the window's default control, even a hidden one."""


def focus_id(window):
    """The control with focus, or 0: Kodi raises when nothing has it."""
    try:
        return window.getFocusId()
    except RuntimeError:
        return 0


def same_card(cards, old, position):
    """Where the card `old` is among `cards`: the same title (its label and action may have changed), else `position`."""
    who = old.action[1:3] if old is not None else ()
    return next((n for n, card in enumerate(cards) if who and card.action[1:3] == who), position)


class Place:
    """The selected card of one list, over its refills."""

    def __init__(self):
        self._asked = None   # the position the last fill asked for, until a key is pressed
        self._before = -1    # the position the list told at that moment

    def moved(self):
        """A key was pressed: from now on the list itself knows."""
        self._asked = None

    def position(self, control):
        now = control.getSelectedPosition()
        if self._asked is not None and now in (self._before, 0, -1):
            return self._asked   # Kodi has not carried out the last fill yet
        return max(now, 0)

    def refill(self, window, control_id, entries, position):
        """Put `entries` (ready ListItems: build them first) into the list and select `position`. Focus stays on the list
        when it was there; True when it was."""
        control = window.getControl(control_id)
        focused = focus_id(window) == control_id
        self._before = control.getSelectedPosition()
        self._asked = max(0, min(position, len(entries) - 1))
        control.reset()
        control.addItems(entries)
        if entries:
            control.selectItem(self._asked)
            if focused:
                window.setFocusId(control_id)
        return focused

    def extend(self, window, control_id, entries):
        """More cards at the end. Kodi's addItems binds the whole list again and selects the first card; the owner's card
        is selected again at once, so the list stays where it was. Returns its position."""
        control = window.getControl(control_id)
        position = self.position(control)
        if entries:
            self._before, self._asked = control.getSelectedPosition(), position
            control.addItems(entries)
            if position > 0:
                control.selectItem(position)
        return position
