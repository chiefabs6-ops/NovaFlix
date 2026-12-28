# plugin.video.novaflix/resources/lib/gui/home.py
"""Home view of the app window: rotating hero (Trending, else another row) + Continue Watching, Trending, Popular shows
and Popular movies rows. Rows load in the background, each on its own."""

import threading
import time

from resources.lib.gui import actions, card_moves, cards, fill, ids, items, lists, motion
from resources.lib.kodi import log, paths, ui
from resources.lib.storage.watching import WatchHistory

ROWS = (("continue", ids.HOME_ROWS[0]), ("trending", ids.HOME_ROWS[1]),
        ("popular_tv", ids.HOME_ROWS[2]), ("popular_movies", ids.HOME_ROWS[3]))
REMOTE_ROWS = ("trending", "popular_tv", "popular_movies")  # also the order in which the hero takes its titles
HERO_COUNT = 5
HERO_SECONDS = 10
TURN_S = 1.2     # the card that was just watched has turned over, or left, by then (1.04 s, tools/gen_layouts.py wide_card)
HOLD_S = 1.5     # so long the row waits for the full answer: the saved one does not know the next episode
MOVES = ("flip", "just_watched", "was_line", "was_avail", "was_tag", "was_tag_label", "bar_from")   # what makes a card move


def _is_watched(card):
    """The history says that what this Continue Watching card offers has been watched."""
    media_type, tmdb_id = card.action[1:3]
    try:
        state = WatchHistory(paths.profile_dir()).states(media_type, tmdb_id).get(cards.offered(card))
    except Exception as exc:  # noqa: BLE001 - then the card leaves without its tick
        log.warning(f"history not read for a card that leaves: {type(exc).__name__}: {exc}")
        return False
    return bool(state and state[2])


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
        # After a video, Animations on Full (gui/cards.py continue_motion)
        self._filling = threading.RLock()   # the loader, the ticker and a key press meet here
        self.moves = card_moves.CardMoves(app.window, ROWS[0][1], MOVES, TURN_S)
        self._before = None     # the row's cards when the video ended, until a move is found or there is none
        self._waiting = None    # the newest row, while cards still move or the full answer is on its way
        self._hold_until = 0.0

    def load(self):
        self.drop_moves()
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
            if key == "continue":
                with self._filling:
                    self._before = None   # no answer that a card could move to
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
        with self._filling:
            due = self.moves.due or (self._waiting is not None and not self.moves.running
                                     and card_moves._clock() >= self._hold_until)
        if due:
            self.settle()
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

    def refresh_continue(self, played=False):
        """Saved data at once after playback or marks, then the full row (next episodes) in the background. played: a video
        has just ended here."""
        self.settle()
        with self._filling:
            page = self.pages.get(ROWS[0][1])
            self._before = page.cards if played and page and self.app.window.getProperty(motion.PROPERTY) else None
        self._load_continue()

    def end_move(self):
        """A key or a click: the card is simply there. A row that waits comes at the next tick, never between the press and
        what it is meant for: Kodi fills a list by messages, and until then its position belongs to the old cards."""
        with self._filling:
            self._before, self._hold_until = None, 0.0
            self.moves.end()

    @property
    def is_moving(self):
        """A card moves, or may move once the answer after a video is there."""
        return self.moves.running or self._waiting is not None or self._before is not None

    def settle(self):
        """The move is over; a row that waited comes now. Not from inside _filling: the loader's lock comes first, as when it
        delivers an answer, so that no availability is written on the cards that are just being replaced."""
        with self._filling:
            if self._waiting is None:
                self._before = None
                self.moves.end()
                return
        with self.app.loader.lock, self._filling:
            page, self._waiting, self._before = self._waiting, None, None
            if page is None:
                self.moves.end()
            else:
                self._put_continue(page, {})
                self.moves.end_once_shown()

    def drop_moves(self):
        """Another screen: nothing moves or waits here any more."""
        with self._filling:
            self._before = self._waiting = None
            self.moves.end()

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
        """An answer: the row changes at once, or the card just watched moves first (Animations on Full)."""
        with self._filling:
            if self.moves.running:
                self._waiting = page   # other cards would end the move
                return
            before, moves, leaves = self._before, {}, {}
            if before is not None:
                moves = cards.continue_motion(before, page.cards)
                if not moves and not self.continue_final:   # the full answer knows more, and comes in a moment
                    if self._waiting is None:
                        self._hold_until = card_moves._clock() + HOLD_S
                    self._waiting = page
                    return
                leaves = {} if moves else cards.continue_leaves(before, page.cards, _is_watched)
            self._before = self._waiting = None
            if leaves:
                self.moves.on_shown(leaves)
                self._waiting = page
            else:
                self._put_continue(page, moves)

    def _put_continue(self, page, moves):
        """The row again: the same cards change in place, others fill it in one go. The owner stays on the same title's card,
        else at the same position."""
        control_id = ROWS[0][1]
        w, old = self.app.window, self.pages.get(control_id)
        self.app.checks.fill_in(page.cards)
        if old and items.update(w, control_id, old.cards, page.cards, first=lambda: self.moves.on_shown(moves)):
            self.pages[control_id] = page
            self.app.checks.watch(control_id, page.cards)
            return
        entries = items.to_listitems(page.cards)  # built first: the row must not stand empty meanwhile
        position = self.place.position(w.getControl(control_id))
        if old:
            card = old.cards[position] if position < len(old.cards) else None
            position = fill.same_card(page.cards, card, position)
        self.pages[control_id] = page
        self.moves.on_new(entries, moves)
        focused = self.place.refill(w, control_id, entries, position)
        if focused and not page.cards:
            self.focus()  # the row is gone
        self.app.checks.watch(control_id, page.cards)  # next-episode availability, in the background
