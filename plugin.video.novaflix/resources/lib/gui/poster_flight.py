# plugin.video.novaflix/resources/lib/gui/poster_flight.py
"""The picked poster grows out of its place in a row towards the left of the title page and fades into the big picture there
(owner, 2026-12-27; Settings, General, Animations on Full). gui/flight.py moves it; here is where NovaFlix's cards stand, from
the list's own cursor and the layouts' sizes (tools/gen_layouts.py). Where the place is not known there is no flying poster."""

import xbmc

from resources.lib.gui import fill, flight, ids

X, CARD_Y = 184, 16               # gen_layouts: content left edge; a card stands so far under the top of its list
ZOOM = 1.04                       # gen_layouts zoom_when: the focused card
PITCH, WIDTH, HEIGHT = 220, 200, 300                              # the posters of a row
HOME_TOP = 470 - 16 + 60          # a focused Home row's title stops at y 470; its list is 60 under the row's own top
GRID_TOP, GRID_PITCH_X, GRID_PITCH_Y, GRID_WIDTH, GRID_HEIGHT = 440, 202, 306, 180, 270
SEARCH_TOPS = {ids.SEARCH_FILMS: 276, ids.SEARCH_SHOWS: 730}
SEARCH_NO_FILMS = -454            # the shows then stand in the films' place
RELATED_LAST_TOP = 1080 - 380 + 44   # the last row always sits at the bottom of the rows' window
END = (X, 200, 660)               # where the poster stops growing: left, top, height


def _cursor(control_id, what):
    """The focused card's place on screen (not its index in a scrolled list), or None."""
    value = xbmc.getInfoLabel(f"Container({control_id}).{what}")
    return int(value) if value.isdigit() else None


def _card_rect(app, control_id):
    """(left, top, width, height) of the focused poster in this list, or None when it is not known."""
    if control_id == ids.GRID:
        column, row = _cursor(control_id, "Column"), _cursor(control_id, "Row")
        if column is None or row is None:
            return None
        return flight.zoomed(X + column * GRID_PITCH_X, GRID_TOP + CARD_Y + row * GRID_PITCH_Y, GRID_WIDTH, GRID_HEIGHT, ZOOM, 0)
    if control_id in ids.HOME_ROWS[1:]:   # not Continue Watching: its cards are not posters
        top = HOME_TOP
    elif control_id in SEARCH_TOPS:
        top = SEARCH_TOPS[control_id] + (SEARCH_NO_FILMS if control_id == ids.SEARCH_SHOWS and not app.search.films else 0)
    elif control_id in ids.RELATED_ROWS[1:] and ids.RELATED_ROWS.index(control_id) == len(app.related.rows) - 1:
        top = RELATED_LAST_TOP            # the others stop higher or lower by the way the owner came; the first has wide cards
    else:
        return None
    position = _cursor(control_id, "Position")
    return None if position is None else flight.zoomed(X + position * PITCH, top + CARD_Y, WIDTH, HEIGHT, ZOOM, 0)


def from_app(app, media_type, tmdb_id):
    """{"rect", "picture"} of the card the owner picked for this title, or None: opened from a button, a menu or a phone, or
    the card with focus is another title's."""
    card = app._focused_card()
    if not card or card.action != ("title", media_type, tmdb_id) or not card.poster:
        return None
    rect = _card_rect(app, fill.focus_id(app.window))
    return {"rect": rect, "picture": card.poster} if rect else None


def play(window, place):
    flight.play(window, place, END)
