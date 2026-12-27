# plugin.video.novaflix/resources/lib/gui/app.py
"""NovaFlix app window: sidebar + Home, Grid and More like this views, the screen stack and Back.
Everything it shows comes from gui/lists.py; everything it does goes through gui/actions.py."""

import contextlib
import copy

import xbmcgui

from resources.lib import errors, media
from resources.lib.gui import actions, card_moves, dialogs, fill, finish, ids, intro, items, lists, motion, wave
from resources.lib.gui.checks import AvailabilityChecks
from resources.lib.gui.home import HomeView
from resources.lib.gui.related import RelatedView
from resources.lib.gui.loader import Loader, PlaybackWatch, Ticker, report
from resources.lib.kodi import log, ui
from resources.lib.storage.mylist import MyList
from resources.lib.kodi import paths

# Four main entries, then a collapsible Explore group. Settings is its own button (ids.SIDEBAR_SETTINGS)
# at the bottom; My TorBox sits in the Settings menu.
SIDEBAR = [
    (30244, "home", ("home",)),
    (30002, "search", ("grid", "search")),
    (30001, "play_circle", ("grid", "continue")),
    (30415, "bookmark", ("grid", "mylist")),
]
EXPLORE = (30290, "explore", ("explore",))
EXPLORE_ITEMS = [
    (30007, "trending_up", ("grid", "trending")),
    (30410, "movie", ("grid", "popular_movies")),
    (30411, "local_fire_department", ("grid", "popular_tv")),
    (30412, "star", ("grid", "top_movies")),
    (30413, "auto_awesome", ("grid", "top_tv")),
    (30414, "calendar_month", ("grid", "airing_today")),
    (30010, "grid_view", ("grid", "genres")),
]
EXPLORE_KEYS = {target[1] for _, _, target in EXPLORE_ITEMS} | {"genre"}
# The view each control belongs to. While a list loads, Kodi gives the focus to the window's default control, the Play
# button of Home, even though it is hidden: a press there must do nothing. The menu works on every view.
VIEW_OF = {**dict.fromkeys((*ids.HERO_FOCUS, ids.HOME_RETRY, *ids.HOME_ROWS), "home"),
           **dict.fromkeys((*ids.GRIDS, ids.GRID_EMPTY_ACTION, ids.GENRE_TAB_FILMS, ids.GENRE_TAB_SHOWS, ids.GRID_TABS,
                            *ids.GRID_CHIP_BUTTONS, ids.GRID_CHIP_RESET), "grid"),
           **dict.fromkeys(ids.SEARCH_CONTROLS, "search"), **dict.fromkeys(ids.RELATED_ROWS, "related")}
# The keys that end cards arriving in a wave. Not Select: Kodi sends its action after the click, which may have opened the next list.
WAVE_ENDS = ids.ACTION_MOVES | ids.ACTION_BACK | ids.ACTION_CONTEXT
GRID_DOWN = {ids.GRID: 2, ids.GRID_TILES: 5}   # rows on the screen (tools/gen_layouts.py grid)
GRID_MORE_ROWS = 2  # the next page loads from this many rows before the end
EMPTY_OFFERS = {"continue", "mylist"}  # empty personal lists offer "Browse Trending Now"
EMPTY_ICONS = {"continue": "av-icon-play_circle.png", "mylist": "av-icon-bookmark.png"}


def tiles_page(key):
    """Pages of tiles (Genres, My TorBox and its folders) use the full-height grid without the title peek."""
    return key.partition(":")[0] in ("genres", "torbox")


def genre_tab(key):
    """"movie" or "tv" on a Genres page (its open tab), else ""."""
    name, _, arg = key.partition(":")
    if name != "genres":
        return ""
    return media.TV if arg == media.TV else media.MOVIE


@contextlib.contextmanager
def _reported(where):
    """Kodi callbacks (onClick, onAction): any error is shown the usual way (DEC-035) instead of a raw
    Kodi traceback with nothing on screen."""
    from resources.lib import router
    try:
        yield
    except Exception as exc:
        router.report_error(exc, where)


class AppWindow(xbmcgui.WindowXML):
    app = None

    def onInit(self):
        with self.app.busy():
            self.app.on_init()

    def onAction(self, action):
        with self.app.busy(), _reported("app window"):
            self.app.on_action(action)

    def onClick(self, control_id):
        with self.app.busy(), _reported("app window"):
            self.app.on_click(control_id)


def chip_label(chip):
    """"Genre  Action": the part in grey, the choice in bold (a choice made) or plain ("Any", the default order)."""
    value = f"[B]{chip.label2}[/B]" if chip.state == "set" else chip.label2
    return f"[COLOR FF8F98A4]{chip.label}[/COLOR]  {value}"


def _more_cards(shown, cards):
    """`cards` without the titles listed already: TMDB pages can overlap when the ranking moves between requests."""
    seen = {c.action for c in shown if c.action and c.action[0] == "title"}
    return [c for c in cards if not (c.action and c.action[0] == "title" and c.action in seen)]


def _load_pages(key, page_no, wanted):
    """(page, its number) of a list. With more cards `wanted` than it has (back to a card further down) the next pages are
    added to it; one that cannot be had is left for scrolling on."""
    page = lists.load(key, page_no)
    while page.more and len(page.cards) < wanted:
        try:
            following = lists.load(key, page_no + 1)
        except Exception as exc:  # noqa: BLE001 - the pages before it are still the list
            log.warning(f"{key} page {page_no + 1}: {type(exc).__name__}: {exc}")
            break
        new = _more_cards(page.cards, following.cards)
        if not new:
            break
        page_no += 1
        page.cards, page.more = page.cards + new, following.more
    return page, page_no


class GridView:
    def __init__(self, app):
        self.app = app
        self.cid = ids.GRID
        self.key = None
        self.cards = []
        self.page = 1
        self.more = False
        self.loading = False
        self.chips = []
        self.chip_focus = None  # the chip part to keep focus on after a chip changed the list
        self.tabs = []
        self.tab_focus = False  # a tab changed the list: focus stays on the tabs
        self.place = fill.Place()
        self.left_at = None     # where() of an earlier visit: the card to come back to
        self.arrives = False    # a page just opened: its first cards arrive in a wave
        self.refreshes = 0

    def where(self):
        """The card the owner is on, for coming back to this list (App.back); None while there are no cards."""
        if not self.cards:
            return None
        position = self.place.position(self.app.window.getControl(self.cid))
        return {"key": self.key, "card": self.selected(), "position": position}

    def load(self, key, left_at=None, wave=True):
        """wave: False when the same page is read again: its cards do not arrive a second time."""
        self.app.loader.cancel()  # a reload (chip, tab, magnet) drops the older list's late results
        self.key, self.cards, self.page, self.more = key, [], 1, False
        self.left_at = left_at
        self.arrives = wave and left_at is None
        self.place = fill.Place()
        self.app.checks.reset()
        w = self.app.window
        self.cid = ids.GRID_TILES if tiles_page(key) else ids.GRID  # tile pages: the full-height grid
        w.setProperty("grid_panel", "tiles" if self.cid == ids.GRID_TILES else "")
        for control_id in ids.GRIDS:
            w.getControl(control_id).reset()
        w.getControl(ids.GRID_TABS).reset()
        self.chips, self.tabs = [], []
        for prop in ("grid_title", "grid_empty", "grid_empty_hint", "grid_empty_action", "grid_empty_icon", "grid_peek",
                     "grid_chips", "grid_tabs"):
            w.setProperty(prop, "")
        w.setProperty("grid_genre_tab", genre_tab(key))
        self._fetch(1, wanted=left_at["position"] + 1 if left_at else 0)

    def _fetch(self, page_no, wanted=0):
        self.loading = True
        self.app.window.setProperty("loading", "true")
        key = self.key
        self.app.loader.start({f"{page_no}:{key}": lambda: _load_pages(key, page_no, wanted)}, self._deliver)

    def _deliver(self, name, result, error):
        page_no, _, key = name.partition(":")
        if key != self.key or int(page_no) != self.page:
            return  # another list, or a page of this list from before it was reloaded
        self.loading = False
        self.app.window.setProperty("loading", "")
        if error and self.cards:  # a later page failed: say so, keep the list (scrolling on tries again)
            self.page -= 1
            self.app.report(error)
            return
        if error:
            self.app.report(error)
            if self.app.view == "grid" and self.key == key:  # else the missing key was added just now and Home is open
                self.app.back()
            return
        page, self.page = result
        if self.cards:
            new = _more_cards(self.cards, page.cards)
            self.cards.extend(new)
            self.more = page.more
            self.app.wave.end()  # Kodi makes every card anew
            position = self.place.extend(self.app.window, self.cid, items.to_listitems(new))
            self.app.checks.follow_grid(self.cid, self.cards, position)
            return
        self._show(page, self.left_at, self.arrives)
        self._focus_opened()
        if genre_tab(key) and page.cards:
            tiles = list(page.cards)
            self.app.loader.start({f"pictures:{key}": lambda: lists.genre_pictures(tiles)}, self._pictures)

    def _show(self, page, left_at, arrives=False):
        """A list's cards with its title, chips and tabs; the card of left_at (where()) selected, else the first.
        arrives: the first screen's cards come column by column (Animations on Full)."""
        w = self.app.window
        position = fill.same_card(page.cards, left_at["card"], left_at["position"]) if left_at else 0
        in_place = items.update(w, self.cid, self.cards, page.cards)
        entries = [] if in_place else items.to_listitems(page.cards)  # built first: the list must not stand empty meanwhile
        self.cards, self.more = list(page.cards), page.more
        w.setProperty("grid_title", page.title)
        if not in_place:
            self.app.wave.end()
            if arrives:
                across = ids.GRID_COLUMNS[self.cid]
                rows = [entries[n * across:(n + 1) * across] for n in range(GRID_DOWN[self.cid])]
                # a grid draws the focused look only with the focus, and that stays on the chip or tab that changed the list
                stays = (page.chips and self.chip_focus) or (page.tabs and self.tab_focus)
                self.app.wave.play(rows, [] if stays else entries[:1])
            self.place.refill(w, self.cid, entries, position)
        self.app.checks.follow_grid(self.cid, self.cards, min(position, len(self.cards) - 1))  # next-episode availability
        # the focused-title peek above the grid, only on pages of films and shows
        w.setProperty("grid_peek", "true" if any(c.kind_label for c in page.cards) else "")
        self._fill_chips(page.chips)
        self._fill_tabs(page.tabs)
        self._fill_empty(page)

    def _focus_opened(self):
        """The list is there: focus stays on the chip or tab that changed it, else it goes to the cards."""
        w = self.app.window
        if self.chips and self.chip_focus:
            parts = [c.action[3] for c in self.chips]
            at = parts.index(self.chip_focus) if self.chip_focus in parts else 0
            w.setFocusId(ids.GRID_CHIP_RESET if parts[at] == "reset" else ids.GRID_CHIP_BUTTONS[at])
            self.chip_focus = None
        elif self.tabs and self.tab_focus:
            w.setFocusId(ids.GRID_TABS)
            self.tab_focus = False
        else:
            self.focus()

    def focus(self):
        """The cards, else what an empty page offers. False: nothing here can take focus (it loads, or is empty: Kodi
        refuses an empty container)."""
        w = self.app.window
        if self.cards:
            w.setFocusId(self.cid)
        elif w.getProperty("grid_empty_action"):
            w.setFocusId(ids.GRID_EMPTY_ACTION)
        elif self.chips:
            w.setFocusId(ids.GRID_CHIP_BUTTONS[0])  # nothing matches the choices: change them
        else:
            return False
        return True

    def _pictures(self, name, pictures, error):
        if error or name.partition(":")[2] != self.key:
            return  # the tiles keep their names on the plain surface
        control = self.app.window.getControl(self.cid)
        for index, url in pictures.items():
            if index < control.size():
                wave.shown_card(self.app.window, self.cid, index).setArt({"fanart": url, "thumb": url})

    def switch_genres(self, media_type):
        """Films / Shows tab: the other genre list in place (Back still leaves Genres)."""
        key = f"genres:{media_type}"
        if key != self.key:
            self.app.stack[-1:] = [key]
            self.load(key)

    def _fill_empty(self, page):
        """"Nothing here yet", the page's own sentence, and for the personal lists a way to find something."""
        w, name, empty = self.app.window, self.key.partition(":")[0], not page.cards
        w.setProperty("grid_empty", ui.string(30256) if empty else "")
        w.setProperty("grid_empty_hint", (page.empty or "") if empty else "")
        w.setProperty("grid_empty_icon", EMPTY_ICONS.get(name, "av-icon-search.png") if empty else "")
        w.setProperty("grid_empty_action", ui.string(30500) if empty and name in EMPTY_OFFERS else "")

    def maybe_more(self):
        if not self.more or self.loading:
            return
        position = self.place.position(self.app.window.getControl(self.cid))
        if position >= len(self.cards) - GRID_MORE_ROWS * ids.GRID_COLUMNS[self.cid]:
            self.page += 1
            self._fetch(self.page)

    def selected(self):
        position = self.place.position(self.app.window.getControl(self.cid))
        return self.cards[position] if 0 <= position < len(self.cards) else None

    def _fill_chips(self, chips):
        """Board 5: the chips above an Explore grid; after a chip changed the list, focus stays on that chip."""
        w = self.app.window
        self.chips = list(chips)
        w.setProperty("grid_chips", "true" if chips else "")
        choices = [c for c in self.chips if c.state != "reset"]
        for n in range(len(ids.GRID_CHIP_BUTTONS)):
            w.setProperty(f"chip{n}_label", chip_label(choices[n]) if n < len(choices) else "")
        w.setProperty("grid_reset", "true" if any(c.state == "reset" for c in self.chips) else "")
        w.setProperty("grid_reset_label", next((c.label for c in self.chips if c.state == "reset"), ""))
        if not chips:
            self.chip_focus = None

    def _fill_tabs(self, tabs):
        """Board 8: All / Films / Shows above My List, the open one selected."""
        w = self.app.window
        self.tabs = list(tabs)
        w.setProperty("grid_tabs", "true" if tabs else "")
        if tabs:
            fill.Place().refill(w, ids.GRID_TABS, items.to_listitems(self.tabs),
                                next((n for n, t in enumerate(self.tabs) if t.state == "set"), 0))

    def selected_tab(self):
        position = self.app.window.getControl(ids.GRID_TABS).getSelectedPosition()
        return self.tabs[position] if 0 <= position < len(self.tabs) else None

    def chip_for(self, control_id):
        if control_id == ids.GRID_CHIP_RESET:
            return next((c for c in self.chips if c.state == "reset"), None)
        choices = [c for c in self.chips if c.state != "reset"]
        n = ids.GRID_CHIP_BUTTONS.index(control_id)
        return choices[n] if n < len(choices) else None

    def refresh(self):
        """Continue Watching or My List again, after a title page, a mark or a video. The list on screen stays until the
        new one is there, and stays when that fails."""
        if self.key.partition(":")[0] not in ("continue", "mylist"):
            return
        if self.loading and not self.cards:  # still opening, perhaps with what was saved before
            self.load(self.key, self.left_at, self.arrives)
            return
        self.refreshes += 1
        key = self.key
        self.app.loader.start({f"{self.refreshes}:{key}": lambda: lists.load(key, 1)}, self._refreshed)

    def _refreshed(self, name, page, error):
        if name != f"{self.refreshes}:{self.key}":
            return  # a newer refresh is on its way
        if error:
            self.app.report(error)
            return
        focused = fill.focus_id(self.app.window) in (self.cid, ids.GRID_EMPTY_ACTION)
        self.app.checks.reset()  # an episode that could not be checked is tried again
        self._show(page, self.where())
        if focused:
            self.focus()  # the last card is gone, or the first one is there


class App:
    def __init__(self, window, loader=None, title_key=None):
        self.window = window
        self.open_title = title_key  # started by End episode with no NovaFlix window open
        self.loader = loader or Loader()
        self.marks = copy.copy(self.loader)  # the same threads, but never cancelled: marks outlive the page
        self.stack = []
        self.places = {}  # stack depth -> where the owner was on the page left there
        self.view = None
        self.home = HomeView(self)
        self.grid = GridView(self)
        self.related = RelatedView(self)
        from resources.lib.gui.search import SearchView
        self.search = SearchView(self)
        self.checks = AvailabilityChecks(self)
        self.wave = wave.Wave(window)
        self.watch = PlaybackWatch()
        self.explore_open = False
        self.closed = False
        self._busy = 0  # > 0 while a key press or click is handled (and any dialog it opened)
        self.key_asked = False  # the TMDB key question is asked once per window
        self.sidebar = []   # (label string, icon, target, kind) of the rows the sidebar list shows now
        self._started = False

    # -- lifecycle ---------------------------------------------------------------

    def on_init(self):
        if self._started:  # Kodi calls onInit again after the title page or fullscreen video
            ui.left_a_video()
            intro.end(self.window)
            self.wave.end()
            if self.view in ("grid", "related", "search"):
                self.focus_view()
            key = actions.take_open_show()  # End episode pressed during the video
            if key:
                self.run(("title",) + key)
            return
        self._started = True
        intro.play(self.window)
        self.show_home()
        if self.open_title:
            key, self.open_title = self.open_title, None
            self.run(("title",) + key)

    def _fill_sidebar(self, position=None, unfold=False):
        """unfold: Explore was just opened, its entries come down one after another (Animations on Full)."""
        self.sidebar = [entry + ("main",) for entry in SIDEBAR] + [EXPLORE + ("explore",)]
        if self.explore_open:
            self.sidebar += [entry + ("sub",) for entry in EXPLORE_ITEMS]
        current = self.window.getProperty("current")
        entries = []
        for string_id, icon, target, kind in self.sidebar:
            key = target[1] if target[0] == "grid" else target[0]
            item = xbmcgui.ListItem(label=ui.string(string_id), offscreen=True)
            item.setProperty("icon", f"av-icon-{icon}.png")
            item.setProperty("target", key)
            item.setProperty("kind", kind)
            # Kodi conditions cannot compare two infolabels ($INFO inside a condition fails to parse),
            # so the entry for the screen shown now is marked here.
            item.setProperty("active", "true" if key == current else "")
            entries.append(item)
        if unfold and self.window.getProperty(motion.PROPERTY):
            moving = entries[len(SIDEBAR):]
            for n, item in enumerate(moving):
                item.setProperty(wave.WAVE, str(n) if n else "open")
            self.wave.take(motion.begin(moving))
        self.window.setProperty("explore_open", "true" if self.explore_open else "")
        self.window.setProperty("settings_label", ui.string(30012))
        if position is None:
            position = self.window.getControl(ids.SIDEBAR).getSelectedPosition()
        fill.Place().refill(self.window, ids.SIDEBAR, entries, position)

    def toggle_explore(self):
        self.explore_open = not self.explore_open
        self.wave.end()
        self._fill_sidebar(len(SIDEBAR), unfold=self.explore_open)  # focus stays on Explore

    def close(self):
        self.closed = True
        self.loader.cancel()
        self.window.close()

    @contextlib.contextmanager
    def busy(self):
        self._busy += 1
        try:
            yield
        finally:
            self._busy -= 1

    def tick(self, now=None):
        self.wave.tick()
        if self.view == "home":
            self.home.tick(now)
        if self.watch.over(bool(self.window.getProperty(motion.PROPERTY)), card_moves._clock()):
            self._refresh(played=not self._busy)  # a title page on top plays its own move
        if not self._busy:  # a dialog or the title page on top takes the phone's search itself
            finished = None if self.home.is_moving else finish.take()   # the tick on the card comes first
            if finished:
                with self.busy():
                    if finish.show(finished):
                        self.run(("more", media.TV, finished))
            text = actions.phone_search()
            if text:
                self._show_search(text)

    # -- navigation ----------------------------------------------------------------

    def _set_view(self, view, current):
        self.loader.cancel()  # results for the screen being left must not land on the new one
        self.wave.end()
        self.home.drop_moves()
        self.window.setProperty("loading", "")  # nor does it take its "Loading" away any more
        self.view = view
        self.window.setProperty("view", view)
        self.window.setProperty("current", current)
        self.window.setProperty("current_group", "explore" if current in EXPLORE_KEYS else "")
        self._fill_sidebar()  # moves the active mark

    def show_home(self):
        self.stack.clear()
        self._set_view("home", "home")
        self.window.setFocusId(ids.HERO_PLAY)  # before loading: an offline result moves focus to Retry
        self.home.load()

    def open_grid(self, key):
        if self.stack:
            self.places[len(self.stack)] = self._shown().where()
        self.stack.append(key)
        self._open(key)

    def _open(self, key, left_at=None):
        """left_at: where the owner was on this page before (coming back to it)."""
        if left_at and left_at["key"] != key:
            left_at = None
        name, _, arg = key.partition(":")
        if name == "search":
            self._set_view("search", "search")
            self.search.load(arg, left_at)
        elif name == "more":
            media_type, _, tmdb_id = arg.partition(":")
            self._set_view("related", "related")
            self.related.load(media_type, tmdb_id, left_at)
        else:
            self._set_view("grid", name)
            self.grid.chip_focus, self.grid.tab_focus = None, False  # of a page left before its list was there
            self.grid.load(key, left_at)

    def back(self):
        if self.view not in ("grid", "related", "search"):
            self.close()
            return
        if self.stack:
            self.stack.pop()
        if self.stack:
            self._open(self.stack[-1], self.places.pop(len(self.stack), None))
        else:
            self.show_home()

    def _shown(self):
        return {"grid": self.grid, "related": self.related, "search": self.search}.get(self.view, self.home)

    def focus_view(self):
        """Focus the shown view, as Right from the menu does. False: nothing on it can take focus (it loads, or is empty).
        Kodi moves the focus a frame later, so asking the window right away tells nothing."""
        return self._shown().focus()

    def _refresh(self, played=False):
        if self.view == "home":
            self.home.refresh_continue(played)
        elif self.view == "grid":
            self.grid.refresh()

    # -- input -----------------------------------------------------------------------

    def on_action(self, action):
        if self._busy > 1:
            return  # a press that waited until a page or popup had opened on top
        action_id, focus = action.getId(), fill.focus_id(self.window)
        intro.end(self.window, action_id)  # and the press does its normal job
        if action_id in WAVE_ENDS:
            self.wave.end()  # and the press does its normal job
            self.home.end_move()
        if action_id != ids.ACTION_SELECT:
            self.home.place.moved()
            self.grid.place.moved()
        if action_id in ids.ACTION_BACK and ui.back_is_held():
            return  # meant for the popup that just closed, or a video is about to open
        if action_id in ids.ACTION_BACK:
            # Back closes the open menu first, unless the view has nothing to focus: then Back leaves it
            if focus not in (ids.SIDEBAR, ids.SIDEBAR_SETTINGS) or not self.focus_view():
                self.back()
        elif action_id in ids.ACTION_CONTEXT:
            self._context_menu()
        elif VIEW_OF.get(focus) != self.view:
            return  # the menu, or a control of a page that is not open
        elif action_id in (ids.ACTION_MOVE_LEFT, ids.ACTION_MOVE_RIGHT) and focus == ids.HERO_DOTS:
            self.home.step(1 if action_id == ids.ACTION_MOVE_RIGHT else -1)
        elif action_id in ids.ACTION_MOVES and focus in ids.GRIDS:
            cid = self.grid.cid
            self.checks.follow_grid(cid, self.grid.cards, self.window.getControl(cid).getSelectedPosition())
            if action_id in (ids.ACTION_MOVE_RIGHT, ids.ACTION_MOVE_DOWN, ids.ACTION_PAGE_DOWN):
                self.grid.maybe_more()

    def on_click(self, control_id):
        intro.end(self.window)
        if VIEW_OF.get(control_id, self.view) != self.view or self._busy > 1:
            return  # a hidden control, or a second press that waited until a page or popup had opened on top
        self.wave.end()
        self.home.end_move()
        if control_id == ids.SIDEBAR:
            position = self.window.getControl(ids.SIDEBAR).getSelectedPosition()
            if 0 <= position < len(self.sidebar):
                target = self.sidebar[position][2]
                if target[0] == "explore":
                    self.toggle_explore()
                    return
                if target[0] == "grid":
                    self.stack.clear()  # a sidebar choice starts a new trail; Back returns Home
                self.run(target)
        elif control_id == ids.SIDEBAR_SETTINGS:
            self.settings_menu()
        elif control_id in (ids.HERO_PLAY, ids.HERO_INFO) or control_id in ids.HOME_ROWS:
            self.home.on_click(control_id)
        elif control_id in ids.RELATED_ROWS:
            self.related.on_click(control_id)
        elif control_id == ids.HOME_RETRY:
            self.show_home()  # focus to the hero: the Retry button hides
        elif control_id == ids.GRID_EMPTY_ACTION:
            if self.window.getProperty("grid_empty_action"):  # it keeps the focus while it is hidden
                self.open_grid("trending")
        elif control_id in (ids.GENRE_TAB_FILMS, ids.GENRE_TAB_SHOWS):
            self.grid.switch_genres(media.MOVIE if control_id == ids.GENRE_TAB_FILMS else media.TV)
        elif control_id in ids.GRIDS:
            card = self.grid.selected()
            if card:
                self.run(card.action)
        elif control_id in ids.SEARCH_CONTROLS:
            self.search.on_click(control_id)
        elif control_id == ids.GRID_TABS:
            tab = self.grid.selected_tab()
            if tab:
                self.run(tab.action)
        elif control_id in ids.GRID_CHIP_BUTTONS or control_id == ids.GRID_CHIP_RESET:
            chip = self.grid.chip_for(control_id)
            if chip:
                self.run(chip.action)

    def run(self, action):
        kind = action[0] if action else "noop"
        if kind == "home":
            self.show_home()
        elif kind == "grid":
            self.open_grid(action[1])
        elif kind == "more":
            self.open_grid(f"more:{action[1]}:{action[2]}")
        elif kind == "settings":
            actions.open_settings()
            motion.mark(self.window)  # Animations may have changed; other windows ask when they open
        elif kind == "title":
            from resources.lib.gui import poster_flight, title
            place = poster_flight.from_app(self, action[1], action[2])   # the card picked, if there is one
            result = title.open_title(action[1], action[2], **({"flight": place} if place else {}))
            if result:
                self.run(result)
            else:
                self._refresh()  # My List or watched marks may have changed
        elif kind == "watch":
            actions.watch(*action[1:])
        elif kind == "search":  # next episode not available / not checked: search the providers again
            actions.search_again(*action[1:])
        elif kind == "search_new":
            text = actions.search_keyboard()
            if text:
                self._show_search(text)
        elif kind == "search_phone":
            text = actions.search_phone()
            if text:
                self._show_search(text)
            elif self.view == "search":
                self.search.load(self.search.query, wave=False)  # Unpair appears once a phone is paired
        elif kind == "phone_unpair":
            if actions.unpair_phone():
                self.grid.load(self.grid.key, wave=False)
        elif kind == "magnet":
            actions.add_magnet()
            self.grid.load(self.grid.key, wave=False)
        elif kind == "plugin_play":
            actions.play_url(action[1])
        elif kind == "swap":  # another tab or search on the same screen: it replaces it, so Back still leaves it
            if self.stack:
                self.stack[-1] = action[1]
            else:
                self.stack.append(action[1])
            if action[1].partition(":")[0] == "search":
                self._open(action[1])
            else:
                self.grid.tab_focus = True
                self.grid.load(action[1])
        elif kind == "chip":
            try:
                key = actions.choose_filter_part(action[1], action[2], action[3])
            except errors.NovaFlixError as exc:
                self.report(exc)
                return
            if key:
                if self.stack:
                    self.stack[-1] = key  # the same list with other choices: Back still leaves it
                self.grid.chip_focus = action[3]
                self.grid.load(key)

    def _show_search(self, text):
        """A search's results: in place on the Search screen, else the Search screen opened with them."""
        if self.view == "search":
            self.run(("swap", f"search:{text}"))
        else:
            self.open_grid(f"search:{text}")

    def settings_menu(self):
        """Settings: the add-on settings, plus My TorBox."""
        from resources.lib.debrid import service
        choice = dialogs.menu(ui.string(30012), [ui.string(30293), ui.string(30011) % service.label()])
        if choice == 0:
            self.run(("settings",))
        elif choice == 1:
            self.stack.clear()  # like a sidebar choice: Back from the cloud list returns Home
            self.run(("grid", "torbox"))

    def report(self, error):
        if isinstance(error, lists.TmdbKeyMissing):
            if self.key_asked:
                return
            self.key_asked = True
            if ui.confirm("TMDB", ui.string(30423)):
                ui.open_settings()
                from resources.lib.metadata.library import Library
                if Library().has_token:  # the key was added: browse at once
                    self.key_asked = False
                    self.show_home()
        elif isinstance(error, lists.ServiceMissing):
            from resources.lib.views import sources
            sources._setup_service(None)
        else:
            report(error, "NovaFlix window")

    def _marked(self, name, result, error):
        if self.closed:
            if error:
                log.warning(f"{name}: {type(error).__name__}: {error}")
            return
        if error:
            self.report(error)
        self._refresh()

    def _focused_card(self):
        focus = fill.focus_id(self.window)
        if VIEW_OF.get(focus) != self.view:
            return None
        if focus in ids.GRIDS:
            return self.grid.selected()
        if focus in ids.HOME_ROWS:
            return self.home.selected(focus)
        if focus in ids.RELATED_ROWS:
            return self.related.selected(focus)
        if focus in (ids.SEARCH_FILMS, ids.SEARCH_SHOWS):
            return self.search.selected(focus)
        return None

    def _context_menu(self):
        card = self._focused_card()
        # Title cards open the title page; Continue Watching cards play (media_type, tmdb_id come next).
        if not card or not card.action or card.action[0] not in ("title", "watch", "search"):
            return
        media_type, tmdb_id = card.action[1], card.action[2]
        on_list = MyList(paths.profile_dir()).contains(media_type, tmdb_id)
        options = [("mylist", ui.string(30433 if on_list else 30432)), ("watched", ui.string(30434)),
                   ("unwatched", ui.string(30435)), ("more", ui.string(30418))]
        choice = dialogs.menu(card.label, [label for _, label in options])
        if not 0 <= choice < len(options):
            return
        key = options[choice][0]
        try:
            if key == "mylist":
                from resources.lib.metadata.library import Library
                title = Library().cached_title(media_type, tmdb_id) or media.Title(
                    media_type=media_type, tmdb_id=tmdb_id, title=card.label, poster=card.poster)
                actions.toggle_my_list(title)
            elif key == "watched":
                # A long show is one TMDB call per season: never on the GUI thread.
                self.marks.start({f"mark:{media_type}:{tmdb_id}": lambda: actions.mark_title(media_type, tmdb_id, True)},
                                 self._marked)
                return
            elif key == "unwatched":
                actions.mark_title(media_type, tmdb_id, False)
            elif key == "more":
                self.run(("more", media_type, tmdb_id))
                return
        except errors.NovaFlixError as exc:
            self.report(exc)
        self._refresh()


def run(title_key=None):
    """Open the NovaFlix window; title_key "tv:1396" (End episode, nothing open) opens that title page."""
    from resources.lib.playback.monitor import GUI_PROPERTY
    window = AppWindow("novaflix-app.xml", ui.addon().getAddonInfo("path"), "Default", "1080i")
    app = App(window, title_key=actions.parse_title_key(title_key) if title_key else None)
    window.app = app
    intro.prepare(window, title_key)
    ticker = Ticker(app.tick)
    ticker.start()
    ui.set_window_property(GUI_PROPERTY, "true")  # End episode: this window opens the title page
    actions.start_phone_keyboard()
    try:
        window.doModal()
    finally:
        from resources.lib.net import phone_keyboard
        phone_keyboard.stop()  # the phone's page works only while NovaFlix is open
        ui.clear_window_property(GUI_PROPERTY)
        ticker.stop()
        app.closed = True
        app.loader.cancel()
