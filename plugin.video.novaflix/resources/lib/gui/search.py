# plugin.video.novaflix/resources/lib/gui/search.py
"""Search view of the app window (board 6): a search bar with From phone beside it, recent searches as
chips, and the results split into a Films row and a Shows row. Results load in the background."""

from resources.lib.gui import cards, fill, ids, items, lists, wave
from resources.lib.kodi import paths, ui
from resources.lib.storage import searches


class SearchView:
    def __init__(self, app):
        self.app = app
        self.query = ""
        self.recent, self.films, self.shows = [], [], []
        self.row = None      # the results row a card was last chosen in
        self.left_at = None  # where() of an earlier visit: the card to come back to
        self.arrives = False

    def where(self):
        """The result the owner chose last, for coming back to this search (App.back); None without one."""
        if self.row is None:
            return None
        position = max(self.app.window.getControl(self.row).getSelectedPosition(), 0)
        return {"key": f"search:{self.query}", "row": self.row, "card": self.selected(self.row), "position": position}

    def load(self, query, left_at=None, wave=True):
        """wave: False when the same results come back (pairing a phone)."""
        from resources.lib.net import phone_keyboard
        self.query = query
        self.row, self.left_at = None, left_at
        self.arrives = wave and left_at is None
        w = self.app.window
        w.setProperty("search_query", query)
        w.setProperty("search_placeholder", ui.string(30546))
        w.setProperty("search_hint", ui.string(30547))
        w.setProperty("search_recent_label", ui.string(30548))
        w.setProperty("search_phone_label", ui.string(30318))
        w.setProperty("search_unpair_label", ui.string(30324))
        w.setProperty("search_paired", "true" if phone_keyboard.load_pairing(paths.profile_dir()) else "")
        for prop in ("search_films_title", "search_shows_title", "search_empty"):
            w.setProperty(prop, "")
        self.films, self.shows = [], []
        for control_id in (ids.SEARCH_FILMS, ids.SEARCH_SHOWS):
            w.getControl(control_id).reset()
        self._fill_recent()
        w.setFocusId(ids.SEARCH_BAR)
        if query:
            w.setProperty("loading", "true")
            self.app.loader.start({f"search:{query}": lambda: lists.search_results(query)}, self._deliver)

    def _fill_recent(self):
        """Recent searches as chips (the one shown now left out once it is remembered)."""
        recent = [q for q in searches.recent(paths.profile_dir()) if q != self.query]
        self.recent = [cards.Card(label=q, kind="chip", action=("swap", f"search:{q}"),
                                  size=lists.chip_size(q, "")) for q in recent]
        w = self.app.window
        fill.Place().refill(w, ids.SEARCH_RECENT, items.to_listitems(self.recent),
                            w.getControl(ids.SEARCH_RECENT).getSelectedPosition())
        self.app.window.setProperty("search_has_recent", "true" if self.recent else "")

    def _deliver(self, name, result, error):
        if name != f"search:{self.query}":
            return
        w = self.app.window
        w.setProperty("loading", "")
        if error:
            self.app.report(error)
            return
        self.films, self.shows = result
        target = ids.SEARCH_FILMS if self.films else ids.SEARCH_SHOWS if self.shows else None
        entries = [items.to_listitems(row) for row in (self.films, self.shows)]
        if self.arrives:
            self.app.wave.play([row[:wave.ROW + 1] for row in entries], [row[0] for row in entries if row])
        for control_id, row, shown, prop, string_id in (
                (ids.SEARCH_FILMS, self.films, entries[0], "search_films_title", 30542),
                (ids.SEARCH_SHOWS, self.shows, entries[1], "search_shows_title", 30543)):
            position = 0
            if row and self.left_at and self.left_at["row"] == control_id:
                target = control_id
                position = fill.same_card(row, self.left_at["card"], self.left_at["position"])
            fill.Place().refill(w, control_id, shown, position)
            w.setProperty(prop, ui.string(string_id) % len(row) if row else "")
        if not self.films and not self.shows:
            w.setProperty("search_empty", ui.string(30545) % self.query)
        self._fill_recent()
        if target:
            w.setFocusId(target)

    def focus(self):
        """The results row the owner is on or left, else the first, else the search bar."""
        w = self.app.window
        shown = [c for c, row in ((ids.SEARCH_FILMS, self.films), (ids.SEARCH_SHOWS, self.shows)) if row]
        if not shown:
            w.setFocusId(ids.SEARCH_BAR)
        elif fill.focus_id(w) not in shown:
            w.setFocusId(self.row if self.row in shown else shown[0])
        return True

    def selected(self, control_id):
        """The focused result card (long-press menu)."""
        self.row = control_id
        return self._selected(control_id, self.films if control_id == ids.SEARCH_FILMS else self.shows)

    def _selected(self, control_id, row):
        position = self.app.window.getControl(control_id).getSelectedPosition()
        return row[position] if 0 <= position < len(row) else None

    def on_click(self, control_id):
        from resources.lib.gui import actions
        if control_id == ids.SEARCH_BAR:
            text = actions.search_keyboard()
            if text:
                self.app.run(("swap", f"search:{text}"))
        elif control_id == ids.SEARCH_PHONE:
            self.app.run(("search_phone",))
        elif control_id == ids.SEARCH_UNPAIR:
            if actions.unpair_phone():
                self.load(self.query, wave=False)
        else:
            card = (self._selected(control_id, self.recent) if control_id == ids.SEARCH_RECENT
                    else self.selected(control_id))
            if card:
                self.app.run(card.action)
