# plugin.video.novaflix/resources/lib/gui/home.py
"""Home view of the app window: rotating hero (Trending, else another row) + Continue Watching, Trending, Popular shows
and Popular movies rows. Rows load in the background, each on its own."""

import time

from resources.lib.gui import actions, cards, fill, ids, items, lists
from resources.lib.kodi import log, ui

ROWS = (("continue", ids.HOME_ROWS[0]), ("trending", ids.HOME_ROWS[1]),
        ("popular_tv", ids.HOME_ROWS[2]), ("popular_movies", ids.HOME_ROWS[3]))
REMOTE_ROWS = ("trending", "popular_tv", "popular_movies")  # also the order in which the hero takes its titles
HERO_COUNT = 5
HERO_SECONDS = 10


class HomeView:
    def __init__(self, app):
        self.app = app
        self.pages = {}
        self.failed = set()
        self.featured = []
        self.hero_index = 0
        self.hero_since = 0.0
        self.hero_row = None    # the row the hero's titles come from
        self.no_key = False
        self.continue_final = False
        self.refreshes = 0      # of the Continue Watching row
        self.place = fill.Place()
        self.logos = {}

    def load(self):
        w = self.app.window
        self.pages, self.failed = {}, set()
        self.hero_row, self.no_key = None, False
        self.place = fill.Place()
        self.app.checks.reset()
        w.setProperty("offline", "")
        w.setProperty("featured", ui.string(30234))
        w.setProperty("play_label", ui.string(30235))
        w.setProperty("info_label", ui.string(30236))
        for n, (key, control_id) in enumerate(ROWS):
            w.getControl(control_id).reset()
            w.setProperty(f"row{n}_title", ui.string(lists.TITLES[key]))
            w.setProperty(f"row{n}_status", "")
        self._load_continue()
        self.app.loader.start({key: (lambda key=key: lists.home_row(key)) for key in REMOTE_ROWS}, self._deliver)

    def _deliver(self, key, page, error):
        if key == "continue:local":
            if error is None and not self.continue_final:
                self._fill_continue(page)
            return
        n, control_id = next((n, c) for n, (k, c) in enumerate(ROWS) if k == key)
        w = self.app.window
        if error:
            missing = isinstance(error, lists.TmdbKeyMissing)
            if missing:
                self.no_key = True
            else:
                log.warning(f"home row {key}: {type(error).__name__}: {error}")
            w.setProperty(f"row{n}_status", ui.string(30423 if missing else 30241))
            if key in REMOTE_ROWS:
                self.failed.add(key)
                self._feature()
            if missing:
                self.app.report(error)  # asked once per window (App.report)
            return
        w.setProperty(f"row{n}_status", "")
        if key == "continue":
            self.continue_final = True
            self._fill_continue(page)
        else:
            self.pages[control_id] = page
            w.getControl(control_id).addItems(items.to_listitems(page.cards))
            self._feature()

    def _feature(self):
        """The hero's titles: Trending's, or without those the next row's. When no row can give any: Retry."""
        w = self.app.window
        for key in REMOTE_ROWS:
            page = self.pages.get(dict(ROWS)[key])
            if page is None and key not in self.failed:
                return  # still on its way
            if page is None or not page.titles:
                continue
            if key != self.hero_row:
                self.hero_row = key
                self.featured = page.titles[:HERO_COUNT]
                w.setProperty("hero_count", str(len(self.featured)))
                self.show_hero(0)
                featured = list(self.featured)
                self.app.loader.start({"hero_logos": lambda: lists.hero_logos(featured)}, self._logos)
            return
        if self.failed:
            w.setProperty("offline", ui.string(30423 if self.no_key else 30242))
            w.setProperty("retry_label", ui.string(30243))
            w.setFocusId(ids.HOME_RETRY)

    def show_hero(self, index, now=None):
        data = cards.title_hero(self.featured[index], ui.string)
        w = self.app.window
        for key in ("title", "alt", "plot", "meta", "art", "year", "rating", "genres", "kind"):
            w.setProperty(f"hero_{key}", data[key])
        w.setProperty("hero_dark", "true" if data["dark"] else "")
        w.setProperty("hero_logo", self.logos.get(self.featured[index].tmdb_id, ""))
        w.setProperty("hero_index", str(index))
        self.hero_index = index
        self.hero_since = time.monotonic() if now is None else now

    def tick(self, now=None):
        now = time.monotonic() if now is None else now
        if len(self.featured) < 2 or fill.focus_id(self.app.window) in ids.HERO_FOCUS:
            return
        if now - self.hero_since >= HERO_SECONDS:
            self.show_hero((self.hero_index + 1) % len(self.featured), now)

    def step(self, direction):
        """The dots: the next or previous featured title; Left on the first one opens the menu."""
        if not self.featured:
            return
        if direction < 0 and self.hero_index == 0:
            self.app.window.setFocusId(ids.SIDEBAR)
            return
        self.show_hero((self.hero_index + direction) % len(self.featured))

    def focus(self):
        """From the menu to the page: the hero, or Retry while nothing could be loaded."""
        w = self.app.window
        w.setFocusId(ids.HOME_RETRY if w.getProperty("offline") else ids.HERO_PLAY)
        return True

    def selected(self, control_id):
        page = self.pages.get(control_id)
        if not page:
            return None
        position = self.app.window.getControl(control_id).getSelectedPosition()
        return page.cards[position] if 0 <= position < len(page.cards) else None

    def on_click(self, control_id):
        if control_id in ids.HERO_FOCUS and self.app.window.getProperty("offline"):
            return  # the hero is hidden
        if control_id == ids.HERO_PLAY and self.featured:
            title = self.featured[self.hero_index]
            # A show may need TMDB (next episode): off the GUI thread, failures reported.
            self.app.loader.start({"hero_play": lambda: actions.play_title(title)}, self._played)
        elif control_id == ids.HERO_INFO and self.featured:
            title = self.featured[self.hero_index]
            self.app.run(("title", title.media_type, title.tmdb_id))
        else:
            card = self.selected(control_id)
            if card:
                self.app.run(card.action)

    def refresh_continue(self):
        """Saved data at once after playback or marks, then the full row (next episodes) in the background."""
        self._load_continue()

    def _load_continue(self):
        self.continue_final = False
        self.refreshes += 1
        this = self.refreshes

        def deliver(key, page, error):
            if this == self.refreshes:  # an older, slower answer must not replace a newer one
                self._deliver(key, page, error)
        self.app.loader.start({key: (lambda key=key: lists.home_row(key)) for key in ("continue:local", "continue")},
                              deliver)

    def _logos(self, name, logos, error):
        if error or not self.featured:
            return  # the hero keeps its text titles
        self.logos = logos
        self.app.window.setProperty("hero_logo", logos.get(self.featured[self.hero_index].tmdb_id, ""))

    def _played(self, name, result, error):
        if error:
            self.app.report(error)

    def _fill_continue(self, page):
        """The row again: the same cards change in place, others fill it in one go. The owner stays on the same title's card,
        else at the same position."""
        control_id = ROWS[0][1]
        w, old = self.app.window, self.pages.get(control_id)
        self.app.checks.fill_in(page.cards)
        if old and items.update(w, control_id, old.cards, page.cards):
            self.pages[control_id] = page
            self.app.checks.watch(control_id, page.cards)
            return
        entries = items.to_listitems(page.cards)  # built first: the row must not stand empty meanwhile
        position = self.place.position(w.getControl(control_id))
        if old:
            card = old.cards[position] if position < len(old.cards) else None
            position = fill.same_card(page.cards, card, position)
        self.pages[control_id] = page
        focused = self.place.refill(w, control_id, entries, position)
        if focused and not page.cards:
            self.focus()  # the row is gone
        self.app.checks.watch(control_id, page.cards)  # next-episode availability, in the background
