# plugin.video.novaflix/resources/lib/gui/search.py
"""Search view of the app window (board 6): a search bar with From phone beside it, recent searches as
chips, and the results split into a Films row and a Shows row. Results load in the background."""

from resources.lib.gui import cards, ids, items, lists
from resources.lib.kodi import paths, ui
from resources.lib.storage import searches


class SearchView:
    def __init__(self, app):
        self.app = app
        self.query = ""
        self.recent, self.films, self.shows = [], [], []

    def load(self, query):
        from resources.lib.net import phone_keyboard
        self.query = query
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
        control = self.app.window.getControl(ids.SEARCH_RECENT)
        control.reset()
        control.addItems(items.to_listitems(self.recent))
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
        for control_id, row, prop, string_id in ((ids.SEARCH_FILMS, self.films, "search_films_title", 30542),
                                                 (ids.SEARCH_SHOWS, self.shows, "search_shows_title", 30543)):
            control = w.getControl(control_id)
            control.reset()
            control.addItems(items.to_listitems(row))
            w.setProperty(prop, ui.string(string_id) % len(row) if row else "")
        if not self.films and not self.shows:
            w.setProperty("search_empty", ui.string(30545) % self.query)
        self._fill_recent()
        if self.films:
            w.setFocusId(ids.SEARCH_FILMS)
        elif self.shows:
            w.setFocusId(ids.SEARCH_SHOWS)

    def focus(self):
        w = self.app.window
        w.setFocusId(ids.SEARCH_FILMS if self.films else ids.SEARCH_SHOWS if self.shows else ids.SEARCH_BAR)

    def selected(self, control_id):
        """The focused result card (long-press menu)."""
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
                self.load(self.query)
        else:
            row = {ids.SEARCH_RECENT: self.recent, ids.SEARCH_FILMS: self.films, ids.SEARCH_SHOWS: self.shows}[control_id]
            card = self._selected(control_id, row)
            if card:
                self.app.run(card.action)
