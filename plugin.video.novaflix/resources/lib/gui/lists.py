# plugin.video.novaflix/resources/lib/gui/lists.py
"""Data for every NovaFlix screen: TMDB titles (metadata/library.py), watch history, My List,
searches and My TorBox. Returns cards only; no Kodi windows here."""

import re
from dataclasses import dataclass, field

from resources.lib import errors, media, router
from resources.lib.gui import cards
from resources.lib.kodi import log, paths, ui
from resources.lib.metadata import browse
from resources.lib.metadata.library import Library
from resources.lib.storage import searches
from resources.lib.storage.mylist import MyList
from resources.lib.storage.watching import WatchHistory

ROW_LIMIT = 20
VIDEO = re.compile(r"\.(mkv|mp4|avi|m4v|webm|ts|mov)$", re.I)
TITLES = {"trending": 30007, "popular_movies": 30410, "popular_tv": 30411, "top_movies": 30412, "top_tv": 30413,
          "airing_today": 30414, "continue": 30001, "mylist": 30415, "genres": 30010, "search": 30002}
LISTS = ("trending", "popular_movies", "popular_tv", "top_movies", "top_tv", "airing_today")
GENRE_GROUPS = ((media.MOVIE, 30416), (media.TV, 30417))


class ServiceMissing(Exception):
    """No TorBox API key yet."""


class TmdbKeyMissing(Exception):
    """No TMDB key yet: nothing can be browsed."""


@dataclass
class Page:
    title: str
    cards: list = field(default_factory=list)
    more: bool = False
    empty: str = ""
    titles: list = field(default_factory=list)   # raw Titles of title lists (the Home hero uses Trending's)
    chips: list = field(default_factory=list)    # Explore lists: Sort / Genre / Year / Rating (/ Reset) chips
    tabs: list = field(default_factory=list)     # My List: All / Films / Shows


@dataclass
class RelatedPage:
    title: str
    rows: list = field(default_factory=list)   # [(row title, [Card])], non-empty rows only
    notice: str = ""
    empty: str = ""


def _library():
    library = Library()
    if not library.has_token:
        raise TmdbKeyMissing()
    return library


def _titles_page(title, titles, more):
    return Page(title, [cards.title_card(t, ui.string) for t in titles], more, ui.string(30039), titles)


def load(key, page=1, chips=True, limit=None):
    text = ui.string
    name, _, arg = key.partition(":")
    if name in browse.LISTS:
        return _browse_page(name, browse.parse(arg), page, chips)
    if name in LISTS:
        titles, more = _library().list(name, page)
        return _titles_page(text(TITLES[name]), titles, more)
    if name == "continue":
        return Page(text(30001), _continue_cards(network=arg != "local", limit=limit), False, text(30226))
    if name == "mylist":  # "mylist", "mylist:movie", "mylist:tv"
        return _my_list(arg)
    if name == "genres":  # "genres" / "genres:movie" for films, "genres:tv" for shows (one tab each)
        media_type = media.TV if arg == media.TV else media.MOVIE
        tiles = [cards.Card(label=genre, kind="genre", action=("grid", f"genre:{media_type}:{genre_id}"))
                 for genre_id, genre in _library().genres(media_type)]
        return Page(text(30010), tiles)
    if name == "genre":
        media_type, _, genre_id = arg.partition(":")
        library = _library()
        names = dict(library.genres(media_type))
        titles, more = library.by_genre(media_type, int(genre_id), page)
        group = dict(GENRE_GROUPS)[media_type]
        return _titles_page(f"{names.get(int(genre_id), '?')} · {text(group)}", titles, more)
    if name == "torbox" and not arg:
        return _service_torrents(text)
    if name == "torbox":
        return _service_files(arg)
    raise KeyError(key)


SORT_STRINGS = {"popular": 30487, "rating": 30488, "newest": 30489, "oldest": 30490, "title": 30491}


def year_label(year):
    return {"this_year": ui.string(30493), "older": ui.string(30494)}.get(year, year)


def search_results(query, pages=2):
    """Board 6: (film cards, show cards) for a search: the first `pages` TMDB pages, split by type."""
    library = _library()
    searches.remember(paths.profile_dir(), query)
    found, more, page = [], True, 1
    while more and page <= pages:
        titles, more = library.search(query, page)
        found.extend(titles)
        page += 1
    seen, films, shows = set(), [], []
    for title in found:
        if title.key in seen:
            continue
        seen.add(title.key)
        (films if title.is_movie else shows).append(cards.title_card(title, ui.string))
    return films, shows


def chip_size(label, value):
    """Width class of a chip from its words (the layouts draw four widths)."""
    n = len(label) + len(value)
    return "s" if n <= 9 else "m" if n <= 14 else "l" if n <= 19 else "xl"


def filter_chips(name, filters, genre_names):
    """Board 5: Sort, Genre, Year and Rating chips with their current choice, and Reset once one is made."""
    text, any_ = ui.string, ui.string(30492)
    encoded = browse.encode(filters)
    parts = [("sort", 30482, text(SORT_STRINGS[browse.sort_of(name, filters)]), filters.sort),
             ("genre", 30483, genre_names.get(filters.genre, any_) if filters.genre else any_, filters.genre),
             ("year", 30484, year_label(filters.year) if filters.year else any_, filters.year),
             ("rating", 30485, text(30495) % filters.rating if filters.rating else any_, filters.rating)]
    out = [cards.Card(label=text(sid), label2=value, kind="chip", action=("chip", name, encoded, part),
                      size=chip_size(text(sid), value), state="set" if chosen else "default")
           for part, sid, value, chosen in parts]
    if filters.active:
        out.append(cards.Card(label=text(30540), kind="chip", action=("chip", name, encoded, "reset"),
                              size="s", state="reset"))
    return out


def _browse_page(name, filters, page, chips=True):
    """A Popular / Top rated list, newest first unless another order is chosen; chips above it on page 1."""
    library = _library()
    titles, more = library.browse(name, filters, page)
    result = _titles_page(ui.string(TITLES[name]), titles, more)
    if page == 1 and chips:
        result.chips = filter_chips(name, filters, dict(library.genres(browse.LISTS[name][0])))
    return result


MY_LIST_TABS = (("", 30541), (media.MOVIE, 30542), (media.TV, 30543))


def _my_list(only):
    """Board 8: My List with All / Films / Shows tabs; titles with a new episode first, tagged."""
    import datetime
    text = ui.string
    saved = MyList(paths.profile_dir()).all()
    counts = {"": len(saved), media.MOVIE: 0, media.TV: 0}
    for t in saved:
        counts[t.media_type] = counts.get(t.media_type, 0) + 1
    tabs = [cards.Card(label=text(sid) % counts[kind], kind="chip", action=("swap", f"mylist:{kind}" if kind else "mylist"),
                       state="set" if kind == only else "default") for kind, sid in MY_LIST_TABS]
    shown = [t for t in saved if not only or t.media_type == only]
    history = WatchHistory(paths.profile_dir())
    started = {(r["media_type"], r["tmdb_id"]): r for r in history.continue_watching()}
    today = datetime.date.today()
    out = []
    for title in _with_details(shown):
        card = cards.title_card(title, text)
        _tag_new(card, title, history, today)
        row = started.get((title.media_type, title.tmdb_id))
        if row and not row["watched"] and row["duration_s"]:
            card.progress = str(int(100 * row["position_s"] / row["duration_s"]))
        else:
            card.progress = "0"
        out.append(card)
    out.sort(key=lambda c: c.tag != "new")  # stable: new episodes first, then the saved order
    return Page(text(30415), out, False, text(30428), tabs=tabs)


def _days(date, today):
    import datetime
    try:
        return (datetime.date.fromisoformat(date) - today).days
    except (TypeError, ValueError):
        return None


def _tag_new(card, title, history, today):
    """NEW: the last aired episode came out this week and is not watched. UPCOMING: the next one airs this week."""
    if title.is_movie:
        return
    last, nxt = title.last_aired, title.next_air
    if last and len(last) > 2:
        ago = _days(last[2], today)
        state = history.states(title.media_type, title.tmdb_id).get((last[0], last[1]))
        if ago is not None and -cards.NEW_DAYS <= ago <= 0 and not (state and state[2]):
            card.tag, card.tag_label = "new", ui.string(cards.TAG_STRINGS["new"])
            card.news = ui.string(30544) % (last[0], last[1])
            return
    if nxt and len(nxt) > 2:
        ahead = _days(nxt[2], today)
        if ahead is not None and 0 < ahead <= cards.NEW_DAYS:
            card.tag, card.tag_label = "upcoming", ui.string(cards.TAG_STRINGS["upcoming"])


def _continue_cards(network, limit=None):
    """Started titles, newest first. A watched episode offers the next aired one (network) or opens
    the title page (saved data only); a caught-up show and a watched movie are left out."""
    import datetime
    from resources.lib.sources import availability
    library = Library()
    online = network and library.has_token
    today = datetime.date.today()
    history = WatchHistory(paths.profile_dir())
    out = []
    for row in history.continue_watching():
        next_ref, upcoming = None, None
        if row["watched"] and row["media_type"] == media.MOVIE:
            continue
        title = _continue_title(library, row, online)
        if row["watched"] and online:
            try:
                if title is None:
                    raise errors.NovaFlixError("no details")
                states = history.states(row["media_type"], row["tmdb_id"])
                next_ref = library.next_episode(title, row["season"], row["episode"],
                                                watched={ref for ref, state in states.items() if state[2]})
            except Exception as exc:  # noqa: BLE001 - one bad title never empties the row
                log.warning(f"continue watching: next of {row['media_type']}:{row['tmdb_id']} unknown: {exc}")
                next_ref = ()  # unknown: open the title page
            else:
                row, next_ref = _started(row, next_ref, states)
                if next_ref is None and row["watched"]:
                    upcoming = _next_air(title, row)
                    if upcoming is None:
                        continue  # caught up
        card = cards.title_continue_card(row, next_ref or None, ui.string, upcoming)
        if title is not None:
            cards.continue_details(card, title, ui.string)
            kind, ref = _continue_kind(row, next_ref, upcoming)
            air = _air_date(library, title, ref) if ref else None
            card.tag = cards.continue_tag(kind, air, today)
            card.tag_label = ui.string(cards.TAG_STRINGS[card.tag]) if card.tag else ""
        if card.check:
            known = availability.cached(*card.check)  # saved result: no search needed
            if known is not None:
                cards.apply_availability(card, known, ui.string)
        out.append(card)
        if limit and len(out) >= limit:
            break  # Home shows a row's first cards only: the rest is never read
    return out


def _started(row, next_ref, states):
    """The episode after a watched one that was started before: go on there, not at its beginning."""
    position, duration, _ = states.get(tuple(next_ref or ()), (0, 0, False))
    if not position:
        return row, next_ref
    return dict(row, season=next_ref[0], episode=next_ref[1], position_s=position, duration_s=duration, watched=False), None


def _continue_title(library, row, online):
    """The title's details: from TMDB (cached for a day) when online, else only what is saved."""
    try:
        if online:
            return library.title(row["media_type"], row["tmdb_id"])
        return library.cached_title(row["media_type"], row["tmdb_id"])
    except Exception as exc:  # noqa: BLE001 - one bad title leaves its card plain, never the whole row
        log.warning(f"continue watching: details of {row['media_type']}:{row['tmdb_id']}: {type(exc).__name__}: {exc}")
        return None


def _continue_kind(row, next_ref, upcoming):
    """(kind for cards.continue_tag, the (season, episode) the card is about or None)."""
    if row["media_type"] == media.MOVIE:
        return "movie", None
    if not row["watched"]:
        return "progress", (row["season"], row["episode"])
    if next_ref:
        return "next", tuple(next_ref)
    return ("upcoming", None) if upcoming else ("", None)


def _air_date(library, title, ref):
    """The episode's air date from the saved season (never the network); None when not saved."""
    try:
        episodes = library.cached_season_episodes(title, ref[0]) or []
    except Exception as exc:  # noqa: BLE001 - costs this card its tag, never the whole row
        log.warning(f"continue watching: season {ref[0]} of {title.key}: {type(exc).__name__}: {exc}")
        return None
    return next((e.air_date for e in episodes if e.number == ref[1]), None)


def _next_air(title, row):
    """(season, episode, air date) of a running show's announced next episode after the watched one, or None."""
    nxt = title.next_air
    if nxt and (nxt[0], nxt[1]) > (row["season"], row["episode"]):
        return nxt
    return None


def _with_details(saved):
    """My List keeps title, poster and year only; the full details (backdrop, plot, rating) come from the
    Library, cached after the first time. A title that cannot be had stays as saved."""
    try:
        library = _library()
    except TmdbKeyMissing:
        return saved
    full = []
    for title in saved:
        try:
            full.append(library.title(title.media_type, title.tmdb_id))
        except Exception as exc:  # noqa: BLE001 - the saved card is still a good card
            log.warning(f"my list details {title.key}: {type(exc).__name__}")
            full.append(title)
    return full


def genre_pictures(tiles):
    """{tile index: backdrop} from the first title with one in each genre's list (cached by the Library).
    A genre that fails is left out: its tile keeps its name on the plain surface."""
    library, pictures = _library(), {}
    for index, tile in enumerate(tiles):
        _, media_type, genre_id = tile.action[1].split(":")
        try:
            titles, _ = library.by_genre(media_type, int(genre_id), 1)
        except Exception as exc:  # noqa: BLE001 - a picture is decoration, never an error
            log.warning(f"genre picture {media_type}:{genre_id}: {type(exc).__name__}")
            continue
        used = set(pictures.values())  # one film tops several genres: give each tile its own picture
        backdrop = next((t.backdrop for t in titles if t.backdrop and t.backdrop not in used), None)
        if backdrop:
            pictures[index] = backdrop
    return pictures


def hero_logos(titles):
    """{tmdb_id: logo url} for the hero titles that have one. A title that fails is left out:
    the hero then shows its name as text."""
    library, logos = _library(), {}
    for title in titles:
        try:
            url = library.logo(title.media_type, title.tmdb_id)
        except Exception as exc:  # noqa: BLE001 - one missing logo never stops the others
            log.warning(f"hero logo {title.key}: {type(exc).__name__}")
            continue
        if url:
            logos[title.tmdb_id] = url
    return logos


def home_row(key):
    page = load(key, chips=False, limit=ROW_LIMIT + 1)  # the chips belong to the grid; one more shows View All
    if not key.startswith("continue"):
        _saved_logos(page.cards)  # Continue Watching cards carry their logo from the title's details already
    if len(page.cards) > ROW_LIMIT or page.more:
        grid_key = "continue" if key == "continue:local" else key
        page.cards = page.cards[:ROW_LIMIT] + [cards.more_card(grid_key, ui.string)]
    return page


def _saved_logos(row):
    """Board 2: Home peek logos for the cards whose details are already saved (no network)."""
    library = Library()
    for card in row:
        if card.logo or not (card.action and card.action[0] in ("title", "watch")):
            continue
        try:
            saved = library.cached_title(card.action[1], card.action[2])
        except Exception as exc:  # noqa: BLE001 - a logo is decoration
            log.warning(f"home logo {card.action[1]}:{card.action[2]}: {type(exc).__name__}")
            continue
        if saved and saved.logo:
            card.logo = saved.logo


def more_like_this(media_type, tmdb_id):
    """Rows for a title's "More like this": its movie collection first, then TMDB's recommendations."""
    library = _library()
    title = library.title(media_type, tmdb_id)
    rows = []
    if title.collection:
        collection = library.collection(title.collection[0])
        if collection.parts:
            rows.append((collection.name, [cards.title_card(t, ui.string) for t in collection.parts]))
    recommended = library.more_like_this(media_type, tmdb_id)
    if recommended:
        rows.append((ui.string(30418), [cards.title_card(t, ui.string) for t in recommended]))
    return RelatedPage(title.title, rows, "", "" if rows else ui.string(30039))


def _client():
    from resources.lib.debrid import service
    client = service.client()
    if client is None:
        raise ServiceMissing()
    return client


def _service_torrents(text):
    from resources.lib.debrid import service
    from resources.lib.debrid.resolver import account_torrents
    client = _client()
    rows = [cards.tile(text(30154), ("magnet",), icon="add_link")]
    for t in account_torrents(client):
        if t.get("status") == "downloaded":
            rows.append(cards.tile(t.get("filename") or "?", ("grid", f"torbox:{t['id']}"), icon="folder"))
    return Page(text(30011) % service.label(), rows)


def _service_files(torrent_id):
    info = _client().torrent_info(torrent_id)
    rows = []
    for f in info.get("files") or []:
        path = (f.get("path") or "").lstrip("/")
        if f.get("selected") and VIDEO.search(path):
            url = router.build_url("rd/play", torrent=info.get("id"), file=f.get("id"))
            rows.append(cards.tile(path.rsplit("/", 1)[-1], ("plugin_play", url), icon="movie"))
    return Page(info.get("filename") or "", rows)
