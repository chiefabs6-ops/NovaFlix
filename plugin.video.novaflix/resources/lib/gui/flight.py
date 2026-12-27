"""The picked poster flies from its place in a list to its place on the show page and fades into the big picture there
(owner, 2026-12-24). Where a list's cards stand, and where the poster stops, each add-on knows itself (gui/poster_flight.py).

A skin cannot animate from a place known only at run time, so the overlay image (ids.POSTER_FLIGHT) gets its animations from
Python. Nothing waits for it and it takes no focus."""

from resources.lib.gui import ids

MOVE_MS, FADE_DELAY_MS, FADE_MS = 500, 200, 220


def zoomed(left, top, width, height, zoom, lift):
    """A card's rectangle as the focused card is drawn: grown from its centre and lifted."""
    return (left - width * (zoom - 1) / 2, top - height * (zoom - 1) / 2 - lift, width * zoom, height * zoom)


def _animation(effect, condition="true"):
    return ("conditional", f"{effect} condition={condition}")   # Kodi splits it at spaces and "=": neither in a condition


def play(window, place, end):
    """Put the overlay where the card is and let it go. place: {"rect", "picture"}; end: (left, top, height) where it stops. Its last animation leaves it invisible; a window Kodi loads
    again (after a video) has no picture in it."""
    left, top, width, height = (round(v) for v in place["rect"])
    end_left, end_top, end_height = end
    grow = round(end_height * 100 / height)
    move = f"time={MOVE_MS} tween=cubic easing=inout"
    overlay = window.getControl(ids.POSTER_FLIGHT)
    overlay.setPosition(left, top)
    overlay.setWidth(width)
    overlay.setHeight(height)
    # The slide is listed first: the zoom about the card's corner then leaves the corner where the slide takes it.
    overlay.setAnimations([
        _animation(f"effect=slide start=0,0 end={end_left - left},{end_top - top} {move}"),
        _animation(f"effect=zoom start=100 end={grow} center={left},{top} {move}"),
        # It goes when the page comes (its property page_in), however long that takes: a Fire TV stick needed 0.4 s more
        # than the flight, with nothing on the screen.
        _animation(f"effect=fade start=100 end=0 delay={FADE_DELAY_MS} time={FADE_MS}",
                   "!String.IsEmpty(Window.Property(page_in))"),
    ])
    overlay.setImage(place["picture"])   # last: without the animations there must be no picture to stay behind
