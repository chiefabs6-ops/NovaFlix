# plugin.video.novaflix/resources/lib/gui/title.py
"""Title page window (Plan 4): backdrop hero, Play/Resume, My List, More like this, season tabs
(TV) and the episode row of the chosen season. A movie has one card: the film.
Episode cards carry a tag: Up next (what Play starts), New (aired this week) and Upcoming (the
season's next announced episode, dimmed, not playable).
Availability (sources/availability.py, the same check as Continue Watching): the Play episode is checked
once per page and shown under the buttons; episodes with a saved result get a dot."""

import contextlib
import datetime
import threading
import time

import xbmc
import xbmcgui

from resources.lib import errors, media
from resources.lib.gui import actions, cards, dialogs, fill, ids, items, motion, wave
from resources.lib.gui.loader import Loader, PlaybackWatch, Ticker, report
from resources.lib.kodi import log, paths, ui
from resources.lib.metadata.library import Library
from resources.lib.sources import availability
from resources.lib.storage.mylist import MyList
from resources.lib.storage.watching import WatchHistory

MOTION_S = 1.2        # a card's moves have this long (tools/gen_layouts.py: under 0.9 s)
LEAVE_S = 0.18        # another season: the old row has faded out by then (tools/gen_layouts.py show, 160 ms)
SAVED_WAIT_S = 3.0    # longest wait for the service to save what was watched
MOVES = ("bar_from", "just_watched", "was_tag", "was_tag_label", "tag_moves", wave.WAVE)   # what makes a card move

_clock = time.monotonic


def _pause(seconds):
    xbmc.Monitor().waitForAbort(seconds)


class TitleWindow(xbmcgui.WindowXML):
    page = None

    def onInit(self):
        self.page.on_init()

    def onAction(self, action):
        from resources.lib.gui.app import _reported
        with self.page.busy() as alone, _reported("title page"):
            if alone:
                self.page.on_action(action)

    def onClick(self, control_id):
        from resources.lib.gui.app import _reported
        with self.page.busy() as alone, _reported("title page"):
            if alone:
                self.page.on_click(control_id)


def season_choices(title):
    """[(number, label)]: seasons 1..N as TMDB lists them, specials last."""
    numbers = sorted({s.number for s in title.seasons})
    ordered = [n for n in numbers if n > 0] + [n for n in numbers if n == 0]
    return [(n, ui.string(30424) % n if n else ui.string(30425)) for n in ordered]


def opening_season(title, directory):
    """The season of the last episode watched or started, else the first season that has aired, else the
    first regular season, else specials (0); None when TMDB lists no seasons at all."""
    numbers = {s.number for s in title.seasons}
    last = WatchHistory(directory).last_watched(title.media_type, title.tmdb_id)
    if last and last[0] > 0 and last[0] in numbers:
        return last[0]
    today = datetime.date.today().isoformat()
    regular = [s for s in title.seasons if s.number > 0]
    aired = [s.number for s in regular if s.air_date and s.air_date <= today]
    if aired:
        return min(aired)
    if regular:
        return regular[0].number
    return 0 if 0 in numbers else None


def unfinished_season(library, title, season, directory):
    """`season`, or when all its aired episodes are watched the next one with something to watch, if that has aired
    (owner, 2026-12-24). A show watched to its end keeps `season`."""
    states = WatchHistory(directory).states(title.media_type, title.tmdb_id)
    at = season
    try:
        while at:  # never on from the specials
            numbers = [e.number for e in library.episodes(title, at)]
            if not all_watched(numbers, {e: state for (s, e), state in states.items() if s == at}):
                return at
            following = library.next_episode(title, at, max(numbers))
            at = following[0] if following and following[0] > at else 0
    except errors.NovaFlixError as exc:
        log.warning(f"next season of {title.media_type}:{title.tmdb_id} unknown: {type(exc).__name__}: {exc}")
    return season


def all_watched(numbers, states):
    """Every one of these episodes is watched; False for none. states: {episode: (position, duration, watched)}"""
    return bool(numbers) and all(n in states and states[n][2] for n in numbers)


def _season_episodes(library, title, season):
    """(aired episodes, the next announced one or None) of a season."""
    aired = library.episodes(title, season)
    shown = {e.number for e in aired}
    today = datetime.date.today().isoformat()
    later = [e for e in library.season_episodes(title, season)
             if e.number not in shown and e.air_date and e.air_date > today]
    return aired, min(later, key=lambda e: e.number) if later else None


class TitlePage:
    def __init__(self, window, media_type, tmdb_id, loader):
        self.window = window
        self.ident = (media_type, int(tmdb_id))
        self.loader = loader
        self.result = None
        self.data = None
        self.cards = []
        self.next = (1, 0)
        self.season_done = False    # all aired episodes of the season shown are watched
        self.done_before = False    # ... and were already when the season was opened or the video began
        self._busy = 0              # > 0 while a key press or click is handled (and any popup it opened)
        self.season_asked = None    # the season tab picked last: only its answer counts
        self.open_tab = 0           # which tab carries the mark of the open season
        self.place = fill.Place()   # of the episode row
        self._refreshing = threading.RLock()  # the loader, the ticker and a key press can refresh at the same time
        self.watch = PlaybackWatch()
        self.closed = False
        # Animations on Full. The row as it was when a video began, until the service has saved; then what a refresh compares
        self._before = self._played = None
        self._wait_until = 0.0      # > 0 between the end of a video and the service's word that it has saved
        self._moves = None          # while cards move: their mark (gui/motion.py)
        self._settle_at = 0.0
        self._row_due = False       # a refresh came while they moved, and it needs new cards
        self._leave_due = False     # the season is done: on to the next when the tick has landed
        self._arriving = False      # another season: its cards arrive one after another
        self._started = False
        self.avail = {}        # (season, episode) -> Availability: saved results and this page's checks
        self.checking = set()  # (season, episode) whose check is running (never started twice)

    @contextlib.contextmanager
    def busy(self):
        """True for the only press being handled; False for one that waited until a popup had opened on top."""
        self._busy += 1
        try:
            yield self._busy == 1
        finally:
            self._busy -= 1

    @property
    def is_movie(self):
        return self.ident[0] == media.MOVIE

    def on_init(self):
        if self._started:  # Kodi calls onInit again when fullscreen video closes
            ui.left_a_video()
            key = actions.take_open_show()  # End episode: this page, or another title's
            if key and key != self.ident:
                self.result = ("title",) + key
                self.window.close()
            return
        self._started = True
        self.window.setProperty("loading", "true")
        self.loader.start({"title": self._fetch}, self._deliver)

    def _fetch(self):
        library = Library()
        title = library.title(*self.ident)
        has_more = bool(title.collection) or bool(library.more_like_this(*self.ident))
        if title.is_movie:
            return {"title": title, "season": None, "episodes": [], "has_more": has_more,
                    "avail": self._saved(title, 0, [0])}
        season = opening_season(title, paths.profile_dir())
        if season:
            season = unfinished_season(library, title, season, paths.profile_dir())
        episodes, upcoming = _season_episodes(library, title, season) if season is not None else ([], None)
        return {"title": title, "season": season, "episodes": episodes, "upcoming": upcoming, "has_more": has_more,
                "avail": self._saved(title, season, [e.number for e in episodes])}

    def _saved(self, title, season, numbers):
        """{(season, episode): Availability} from saved data (loader thread)."""
        if season is None:
            return {}
        found = availability.cached_episodes(title.media_type, title.tmdb_id, season, numbers)
        return {(season, n): result for n, result in found.items()}

    def _deliver(self, name, data, error):
        self.window.setProperty("loading", "")
        if error:
            report(error, "title page")
            self.window.close()
            return
        self.data = data
        self.avail.update(data["avail"])
        self._fill_header()
        self._fill_seasons()
        self.refresh(opening=True)
        self.window.setFocusId(ids.SHOW_PLAY)

    def _fill_header(self):
        title, w = self.data["title"], self.window
        hero = cards.title_hero(title, ui.string)
        for key in ("title", "alt", "plot", "meta", "art"):
            w.setProperty(key, hero[key])
        w.setProperty("dark", "true" if hero["dark"] else "")
        w.setProperty("poster", title.poster or "")
        w.setProperty("logo", title.logo or "")
        # labelled fields (Cinematic UI): each hides, label and all, when empty
        for key in ("year", "rating", "genres", "kind"):
            w.setProperty(key, hero[key])
        if title.is_movie:
            length = ui.string(30258) % title.runtime_min if title.runtime_min else ""
        else:
            seasons = len([s for s in title.seasons if s.number > 0])
            length = ui.string(30431) % seasons if seasons else ""
        w.setProperty("length", length)
        w.setProperty("meta_line", cards.title_meta_line(title, ui.string))
        w.setProperty("length_label", ui.string(30517 if title.is_movie else 30518))
        foreign = title.original_language not in (None, "en")
        w.setProperty("dub", ui.string(30427) % media.language_name(title.original_language) if foreign else "")
        w.setProperty("has_related", "true" if self.data["has_more"] else "")
        w.setProperty("related_label", ui.string(30418))

    def _fill_seasons(self):
        """One tab per season (specials last), the open one marked and selected. No tabs for a movie or a
        show with one season: the row then has its season's name as its title."""
        if self.is_movie or self.data["season"] is None:
            return
        choices = season_choices(self.data["title"])
        if len(choices) < 2:
            return
        control = self.window.getControl(ids.SHOW_SEASON)
        current = next((n for n, (number, _) in enumerate(choices) if number == self.data["season"]), 0)
        before, self.open_tab = self.open_tab, current
        if control.size() == len(choices):  # another season: the tabs stay, with focus and place, the mark moves
            for n, mark in ((before, ""), (current, "true")):
                wave.shown_card(self.window, ids.SHOW_SEASON, n).setProperty("current", mark)
            if fill.focus_id(self.window) != ids.SHOW_SEASON:
                control.selectItem(current)
            return
        tabs = [xbmcgui.ListItem(label=label, offscreen=True) for _, label in choices]
        for n, tab in enumerate(tabs):
            tab.setProperty("current", "true" if n == current else "")
        fill.Place().refill(self.window, ids.SHOW_SEASON, tabs, current)

    def _season_label(self):
        season = self.data["season"]
        if season is None:
            return ""
        return ui.string(30424) % season if season else ui.string(30425)

    def refresh(self, opening=False):
        """Episodes, ticks, progress and button labels; re-run after playback, marks and season changes. The episode row
        keeps its place; opening: it is new, and starts at the episode Play starts."""
        with self._refreshing:
            self._refresh(opening)

    def _refresh(self, opening):
        if not self.data:
            return
        title, season = self.data["title"], self.data["season"]
        states = WatchHistory(paths.profile_dir()).states(*self.ident)
        if self.is_movie:
            state = states.get((0, 0))
            shown = [cards.title_movie_card(title, state, ui.string)]
            position, duration, watched = state or (0.0, 0.0, False)
            resume = int(position) if position and not watched else 0
            self.next = (0, resume)
            label = ui.string(30422) % cards.clock(duration - position) if resume else ui.string(30235)
        else:
            in_season = {e: s for (sn, e), s in states.items() if sn == season}
            shown = [cards.title_episode_card(title, ep, in_season.get(ep.number), ui.string)
                     for ep in self.data["episodes"]]
            numbers = [e.number for e in self.data["episodes"]]
            self.next = cards.next_episode(numbers, in_season)
            self.season_done = all_watched(numbers, in_season)
            today = datetime.date.today()
            for card, ep in zip(shown, self.data["episodes"]):
                card.tag = cards.episode_tag(ep, card.watched, self.next[0], today)
                card.tag_label = ui.string(cards.TAG_STRINGS[card.tag]) if card.tag else ""
            upcoming = self.data.get("upcoming")
            if upcoming is not None:
                shown.append(cards.upcoming_episode_card(title, upcoming, ui.string))
            episode, resume = self.next
            if not self.data["episodes"]:
                label = ui.string(30035)  # nothing to play in this season yet
            elif resume:
                duration = in_season[episode][1]
                label = ui.string(30420) % (season, episode, cards.clock(duration - resume))
            else:
                label = ui.string(30426) % (season, episode)
        for card in shown:
            _, _, card_season, number = card.action
            known = self.avail.get((card_season, number))
            card.avail = known.state if known else ""
            if known and not self.is_movie:
                words = cards.availability_text(known, card_season, number, ui.string, title_page=True)
                card.avail_text = words.split(" · ", 1)[-1]
        self._fill_row(shown, states, opening)
        self.window.setProperty("play_label", label)
        self.window.setProperty("season_label", self._season_label())
        self.window.setProperty("episodes_title", self._season_label())
        self.window.setProperty("no_episodes", "" if shown else ui.string(30035))
        if self.data["episodes"] or self.is_movie:
            self._show_availability((0, 0) if self.is_movie else (season, self.next[0]))
        else:
            self.window.setProperty("avail", "")
            self.window.setProperty("avail_line", "")
        on_list = MyList(paths.profile_dir()).contains(*self.ident)
        self.window.setProperty("favourite_label", ui.string(30433 if on_list else 30432))
        self.window.setProperty("favourited", "true" if on_list else "")

    # -- the row, and what moves in it (Animations on Full) --------------------------------------

    def _fill_row(self, shown, states, opening):
        """The row: the same cards change in place, others fill it. While cards move, only words change."""
        moves = {} if opening else self._motion_of(shown, states)
        if self._moves is not None and not moves and not opening:
            if items.update(self.window, ids.SHOW_EPISODES, self.cards, shown):
                self.cards = shown
            else:
                self._row_due = True   # new cards would end the move
            return
        self._settle()
        self._row_due = False
        if not opening and items.update(self.window, ids.SHOW_EPISODES, self.cards, shown,
                                        first=(lambda: self._move_shown(moves)) if moves else None):
            self.cards = shown
            return
        entries = items.to_listitems(shown)  # built first: the row must not stand empty meanwhile
        if opening:
            position = next((n for n, card in enumerate(shown) if card.action[3] == self.next[0]), 0)
            arriving, self._arriving = self._arriving, False
            if arriving and shown:
                moves = {n: {wave.WAVE: turn} for n, turn in wave.columns(len(shown), position).items()}
        else:
            position = self.place.position(self.window.getControl(ids.SHOW_EPISODES))
        for n, properties in moves.items():
            for name, value in properties.items():
                entries[n].setProperty(name, value)
        if moves:
            self._start_moves([entries[n] for n in moves])
        self.cards = shown
        self.place.refill(self.window, ids.SHOW_EPISODES, entries, position)

    def _move_shown(self, moves):
        """Cards that are there move. What an earlier move left on them goes: with the new mark it would play again."""
        moving = []
        for n, properties in moves.items():
            card = wave.shown_card(self.window, ids.SHOW_EPISODES, n)
            for name in MOVES:
                card.setProperty(name, properties.get(name, ""))
            moving.append(card)
        self._start_moves(moving)

    def _start_moves(self, entries):
        self._moves, self._settle_at = motion.begin(entries), _clock() + MOTION_S

    def _settle(self):
        """The cards are simply there: moving through the row never plays it again."""
        mark, self._moves = self._moves, None
        if mark is not None:
            motion.end(mark)

    def _snapshot(self):
        """(the row as it is shown, what the history says of its episodes), to compare with after a video or a mark."""
        states = WatchHistory(paths.profile_dir()).states(*self.ident)
        return {c.action: cards.shown_state(c) for c in self.cards}, {c.action: states.get(c.action[2:]) for c in self.cards}

    def _motion_of(self, shown, states):
        """The refresh after a video or a mark compares with the row as it was before."""
        played, self._played = self._played, None
        if not played:
            return {}
        before, saved = played
        changed = {c.action for c in shown if states.get(c.action[2:]) != saved.get(c.action)}
        return cards.watched_motion(shown, before, changed)

    def _show_availability(self, key):
        """Status line for the Play episode: saved result at once, else checking until the background
        check answers. A failed check reads "could not check", never "no streams"."""
        season, episode = key
        known = self.avail.get(key)
        if known is None:
            self.window.setProperty("avail", "checking")
            line = ui.string(30442) % key
            self.window.setProperty("avail_line", line.split(" · ", 1)[-1] if self.is_movie else line)
            if key not in self.checking:
                self.checking.add(key)
                self.loader.start({"%d:%d" % key: lambda: availability.check(*self.ident, season, episode)},
                                  self._deliver_availability)
            return
        self.window.setProperty("avail", known.state)
        self.window.setProperty("avail_line", cards.availability_text(known, season, episode, ui.string,
                                                                      title_page=True))

    def _deliver_availability(self, name, result, error):
        key = tuple(int(n) for n in name.split(":"))
        self.checking.discard(key)
        self.avail[key] = result if error is None else availability.Availability(availability.UNKNOWN)
        self.refresh()

    def _reload_availability(self):
        """After playback: the played episode's sources are saved now; read the saved results again."""
        title, season = self.data["title"], self.data["season"]
        numbers = [0] if self.is_movie else [e.number for e in self.data["episodes"]]
        self.loader.start({"avail": lambda: self._saved(title, 0 if self.is_movie else season, numbers)},
                          self._deliver_saved)

    def _deliver_saved(self, name, saved, error):
        if saved:
            self.avail.update(saved)
            self.refresh()

    def on_click(self, control_id):
        if not self.data:
            return
        self._settle()
        media_type, tmdb_id = self.ident
        if control_id == ids.SHOW_PLAY and (self.data["episodes"] or self.is_movie):
            if self.is_movie:
                actions.watch(media_type, tmdb_id, resume_s=self.next[1])
            else:
                actions.watch(media_type, tmdb_id, self.data["season"], *self.next)
        elif control_id == ids.SHOW_FAVOURITE:
            added = actions.toggle_my_list(self.data["title"])
            # Kodi plays the pop when the property comes, so taking away clears it
            self.window.setProperty("list_pop", "true" if added and self.window.getProperty(motion.PROPERTY) else "")
            self.window.setProperty("favourited", "true" if added else "")
            self.refresh()
        elif control_id == ids.SHOW_SEASON and not self.is_movie:
            self._choose_season()
        elif control_id == ids.SHOW_RELATED:
            self.result = ("more", media_type, tmdb_id)
            self.window.close()
        elif control_id == ids.SHOW_EPISODES:
            card = self._selected()
            if card and card.tag == "upcoming":
                ui.notify(self.data["title"].title, ui.string(30537) % self.data["upcoming"].air_date)
            elif card:
                _, _, season, episode = card.action
                actions.title_episode_choice(media_type, tmdb_id, season, episode)

    def _choose_season(self):
        """The season tab picked: its episodes replace the row; the open season's tab moves to its episodes."""
        choices = season_choices(self.data["title"])
        choice = self.window.getControl(ids.SHOW_SEASON).getSelectedPosition()
        if not 0 <= choice < len(choices):
            return
        season = self.season_asked = choices[choice][0]
        if season == self.data["season"]:
            self.window.setProperty("loading", "")  # another season picked just before is not wanted any more
            self.window.setFocusId(ids.SHOW_EPISODES)
            return
        title = self.data["title"]
        self.window.setProperty("loading", "true")
        self.loader.start({str(season): lambda: self._season_data(title, season)}, self._deliver_season)

    def _season_data(self, title, season):
        episodes, upcoming = _season_episodes(Library(), title, season)
        return episodes, upcoming, self._saved(title, season, [e.number for e in episodes])

    def _deliver_season(self, name, data, error):
        if int(name) != self.season_asked:
            return  # another season was picked meanwhile
        self.window.setProperty("loading", "")
        if error:
            self.season_asked = self.data["season"]
            report(error, "season")
            return
        self._change_season(int(name), data, lambda: int(name) == self.season_asked)

    def _change_season(self, season, data, still):
        """The old row fades out, the new one arrives card by card. still(): it is still wanted after that moment."""
        if not self.window.getProperty(motion.PROPERTY):
            self._show_season(season, data)
            return
        self.window.setProperty("leaving", "true")
        try:
            _pause(LEAVE_S)
            if still() and not self.closed:
                self._arriving = True
                self._show_season(season, data)
        finally:
            self.window.setProperty("leaving", "")

    def _show_season(self, season, data):
        episodes, upcoming, saved = data
        self.season_asked = season
        with self._refreshing:
            self.data["season"], self.data["episodes"], self.data["upcoming"] = season, episodes, upcoming
            self.avail.update(saved)
            self._fill_seasons()
            self.refresh(opening=True)
            self.done_before = self.season_done

    def on_action(self, action):
        if action.getId() != ids.ACTION_SELECT:
            self.place.moved()
            self._settle()   # any key ends the move
        if action.getId() in ids.ACTION_BACK:
            if not ui.back_is_held():  # else meant for the popup that just closed, or a video is about to open
                self.window.close()
        elif action.getId() in ids.ACTION_CONTEXT and fill.focus_id(self.window) == ids.SHOW_EPISODES:
            self._episode_menu()

    def _selected(self):
        position = self.place.position(self.window.getControl(ids.SHOW_EPISODES))
        return self.cards[position] if 0 <= position < len(self.cards) else None

    def _episode_menu(self):
        card = self._selected()
        if not card or card.tag == "upcoming":
            return
        _, _, season, episode = card.action
        choice = dialogs.menu(card.label, [ui.string(30222 if card.watched else 30221), ui.string(30230)])
        if choice == 0:
            if not card.watched and self.window.getProperty(motion.PROPERTY):
                self._settle()
                self._played = self._snapshot()   # marking by hand plays the tick too
            WatchHistory(paths.profile_dir()).mark(*self.ident, season, episode, not card.watched)
            self.refresh()
        elif choice == 1:
            actions.search_again(*self.ident, season, episode)

    def tick(self):
        text = actions.phone_search()
        if text:  # the paired phone asked for a search: the results open in the NovaFlix window
            self.result = ("grid", f"search:{text}")
            self.window.close()
            return
        playing, ended = self.watch.playing, self.watch.ended()
        if self.watch.playing and not playing:
            self.done_before = self.season_done
            self._wait_until = 0.0
            self._before = self._snapshot() if self.cards and self.window.getProperty(motion.PROPERTY) else None
        if ended and self._before is not None and not self.watch.saved:
            self._wait_until, ended = _clock() + SAVED_WAIT_S, False   # the tick plays on what the service saves in a moment
        elif self._wait_until and _clock() >= self._wait_until:
            ended = True                                               # it had nothing to say
        if ended:
            self._wait_until = 0.0
            self._played, self._before = self._before, None
            self.refresh()
            if self.data:
                self._reload_availability()
                if self.season_done and not self.done_before and self.data["season"]:  # the specials have no next season
                    self.done_before = self._leave_due = True
        with self._refreshing:
            if self._moves is not None and _clock() >= self._settle_at:
                self._settle()
            if self._row_due and self._moves is None:
                self.refresh()
        if self._leave_due and self._moves is None:
            self._leave_due = False
            self._leave_season()

    def _leave_season(self):
        """The video just seen was the last one missing of this season: on to the next, as the page would open now."""
        title, season = self.data["title"], self.data["season"]

        def job():
            following = unfinished_season(Library(), title, season, paths.profile_dir())
            return None if following == season else (following, self._season_data(title, following))

        def deliver(name, result, error):
            def still():
                return self.data["season"] == season and self.season_asked in (None, season)
            if result and still():
                self._change_season(*result, still)
        self.loader.start({"onward": job}, deliver)


def open_title(media_type, tmdb_id, loader=None, start_ticker=True):
    window = TitleWindow("novaflix-show.xml", ui.addon().getAddonInfo("path"), "Default", "1080i")
    page = TitlePage(window, media_type, tmdb_id, loader or Loader())
    window.page = page
    motion.mark(window)
    ticker = Ticker(page.tick)
    if start_ticker:
        ticker.start()
    try:
        window.doModal()
    finally:
        page.closed = True
        ticker.stop()
        page.loader.cancel()  # a late result must not report after the page is gone
        page._settle()
    return page.result
