# plugin.video.novaflix/resources/lib/gui/related.py
"""More like this view of the app window: a movie's collection and TMDB's recommendations as
Home-style rows. Rows are filled from the top, so empty ones are always at the bottom and hidden by the layout."""

from resources.lib.gui import fill, ids, items, lists, wave
from resources.lib.kodi import log, ui


class RelatedView:
    def __init__(self, app):
        self.app = app
        self.key = None
        self.rows = []
        self.row = None      # the row a card was last chosen in
        self.left_at = None  # where() of an earlier visit: the card to come back to

    def where(self):
        """The card the owner chose last, for coming back to this page (App.back); None without one."""
        if self.row is None:
            return None
        position = max(self.app.window.getControl(self.row).getSelectedPosition(), 0)
        return {"key": self.key, "row": self.row, "card": self.selected(self.row), "position": position}

    def load(self, media_type, tmdb_id, left_at=None):
        self.key = f"more:{media_type}:{tmdb_id}"
        self.rows, self.row, self.left_at = [], None, left_at
        w = self.app.window
        for n, control_id in enumerate(ids.RELATED_ROWS):
            w.getControl(control_id).reset()
            w.setProperty(f"rel{n}_title", "")
        for name in ("related_title", "related_notice", "related_status"):
            w.setProperty(name, "")
        w.setProperty("loading", "true")
        self.app.loader.start({self.key: lambda: lists.more_like_this(media_type, int(tmdb_id))}, self._deliver)

    def _deliver(self, key, page, error):
        if key != self.key:
            return
        w = self.app.window
        w.setProperty("loading", "")
        if error:
            log.warning(f"{key}: {type(error).__name__}: {error}")
            w.setProperty("related_status", ui.string(30241))
            w.setFocusId(ids.SIDEBAR)
            return
        w.setProperty("related_title", page.title)
        w.setProperty("related_notice", page.notice)
        w.setProperty("related_status", page.empty)
        self.rows = [row_cards for _, row_cards in page.rows]
        entries = [items.to_listitems(row_cards) for row_cards in self.rows]
        if self.left_at is None:
            self.app.wave.play([row[:wave.ROW + 1] for row in entries], [row[0] for row in entries if row])
        target = ids.RELATED_ROWS[0] if self.rows else ids.SIDEBAR
        for n, (title, row_cards) in enumerate(page.rows):
            control_id, position = ids.RELATED_ROWS[n], 0
            w.setProperty(f"rel{n}_title", title)
            if self.left_at and self.left_at["row"] == control_id:
                target = control_id
                position = fill.same_card(row_cards, self.left_at["card"], self.left_at["position"])
            fill.Place().refill(w, control_id, entries[n], position)
        w.setFocusId(target)

    def focus(self):
        """The row the owner is on or left, else the first. False: no row can take focus (it loads, or found nothing)."""
        shown = ids.RELATED_ROWS[:len(self.rows)]
        if not shown:
            return False
        if fill.focus_id(self.app.window) not in shown:
            self.app.window.setFocusId(self.row if self.row in shown else shown[0])
        return True

    def selected(self, control_id):
        n = ids.RELATED_ROWS.index(control_id)
        if n >= len(self.rows):
            return None
        self.row = control_id
        position = self.app.window.getControl(control_id).getSelectedPosition()
        row = self.rows[n]
        return row[position] if 0 <= position < len(row) else None

    def on_click(self, control_id):
        card = self.selected(control_id)
        if card:
            self.app.run(card.action)
