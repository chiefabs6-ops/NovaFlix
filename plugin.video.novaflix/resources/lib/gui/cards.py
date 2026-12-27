# plugin.video.novaflix/resources/lib/gui/cards.py
"""Card models for the NovaFlix screens (M12). Pure: no Kodi imports.

`text` arguments are callables string_id -> str (callers pass ui.string).
Missing data stays missing (DEC-004): no invented titles or art.
"""

import datetime
import re
from dataclasses import dataclass
from typing import Optional

PLOT_MAX = 300
PEEK_PLOT_MAX = 160  # the grid / More like this peek: two lines
AVAIL_TEXT = {"available": 30443, "sub_only": 30444, "unavailable": 30447, "unknown": 30448}
# Title page status line: room for the longer wording; unknown is never shown as "no streams".
TITLE_PAGE_TEXT = dict(AVAIL_TEXT, unavailable=30449, unknown=30450)
PLAYABLE_STATES = ("available", "sub_only")


@dataclass
class Card:
    label: str
    label2: str = ""
    poster: Optional[str] = None
    wide: Optional[str] = None
    position: float = 0.0
    duration: float = 0.0
    watched: bool = False
    note: str = ""
    status: str = ""
    kind: str = "show"
    action: tuple = ()
    avail: str = ""        # availability state shown by the layouts (sources/availability.py)
    check: tuple = ()      # (media_type, tmdb_id, season, episode) whose availability is still to be checked
    # Focused-card details for the peek above grids and More like this rows (Cinematic UI)
    plot: str = ""
    year: str = ""
    rating: str = ""
    genres: str = ""
    kind_label: str = ""
    badge: str = ""        # source rows: quality chip (4K, 1080p, 720p, CAM)
    details: str = ""      # source rows: the details line without the status
    chips: tuple = ()      # tab rows: one label per tab, the open one first
    tag: str = ""          # title page episodes: "next", "new" or "upcoming" (a pill on the card)
    tag_label: str = ""
    backdrop: str = ""     # full-screen picture behind the page while this card has focus (else `wide`)
    meta_line: str = ""    # one line of details: "★ 8.7 · 2026 · 1 season · Drama" / "2026-10-13 · 48 min"
    ep_heading: str = ""   # title page episodes: "S1 · E2"
    ep_title: str = ""
    avail_text: str = ""   # title page episodes: the saved availability in words
    size: str = ""         # chips: width class s / m / l / xl
    state: str = ""        # chips: default / set / reset
    progress: str = ""     # posters: "0"-"100" of a started film or episode (a bar on the card)
    news: str = ""         # My List: "New episode · S2 E5" in front of the details
    logo: str = ""         # Home peek: the title's logo when its details are saved
    layout: str = ""       # source rows: "best" (the best pick) or "first" (first of a quality group, with `heading`)
    heading: str = ""


def clock(seconds):
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def tile(label, action, icon=None):
    return Card(label=label, kind="tile", wide=f"icon:{icon}" if icon else None, action=action)


def _em(char):
    """About how wide a character of the skin's font is, in font sizes (on the generous side)."""
    if char in " .,-'!:;()[]ijltfrI":
        return 0.36
    return 0.94 if char in "MWmw@%&" else 0.7 if char.isupper() else 0.59


def tile_lines(name, width, count):
    """A name over the `count` lines of a tile, `width` font sizes each, cut after a space or one of . _ - /
    (Kodi does not wrap text inside lists). Short ones leave the first lines empty; the last line takes what is left."""
    lines, rest = [], name.strip()
    while len(lines) < count - 1:
        used, cut = 0.0, 0
        for n, char in enumerate(rest):
            used += _em(char)
            if used > width:
                break
            if char in " ._-/":
                cut = n + 1
        else:
            break  # the rest fits
        cut = cut or max(n, 1)
        lines.append(rest[:cut].strip())
        rest = rest[cut:].strip()
    lines.append(rest)
    return ("",) * (count - len(lines)) + tuple(lines)


def more_card(key, text):
    return Card(label=text(30237), kind="more", action=("grid", key))


# CAM first: a cinema recording is what matters, whatever resolution it claims
_BADGES = (("CAM", re.compile(r"\b(hd)?(cam|ts|telesync)\b", re.I)), ("4K", re.compile(r"\b(2160p|4k|uhd)\b", re.I)),
           ("1080p", re.compile(r"\b1080p\b", re.I)), ("720p", re.compile(r"\b720p\b", re.I)))
_EXTENSION = re.compile(r"\.(mkv|mp4|avi|m2ts|ts|wmv|mov)$", re.I)


def quality_badge(line1, line2):
    """The quality chip of a source row: 4K, 1080p, 720p or CAM; "" when the name says none of them."""
    text = f"{_EXTENSION.sub('', line1)} {line2}".replace(".", " ").replace("_", " ")
    return next((badge for badge, pattern in _BADGES if pattern.search(text)), "")


# "Quality: All (37) — 4K / UHD 7 · 1080p 19" (views/sources.py tab rows): the open tab, then the others
_TAB_ROW = re.compile(r"^(?P<title>[^:]+): (?P<open>.+?) \((?P<count>\d+)\) — (?P<rest>.+)$")


_SHORT_TABS = (("4K / UHD", "4K"), ("Other / unknown", "Other"))


def short_tab(chip):
    """Chips are small: the long tab names shortened (the quality picker still shows them in full)."""
    for long_name, short in _SHORT_TABS:
        chip = chip.replace(long_name, short)
    return chip


def source_row(line1, line2, text):
    if not line2:
        tabs = _TAB_ROW.match(line1)
        if tabs:  # drawn as a grey title and one chip per tab, the open one first
            chips = tuple(short_tab(c) for c in (f"{tabs['open']} {tabs['count']}",) + tuple(tabs["rest"].split(" · ")))
            return Card(label=tabs["title"], kind="tabs", status="action", chips=chips)
        return Card(label=line1, kind="source", status="action")
    last = line2.rsplit(" · ", 1)[-1]
    ready_in = text(30144).split("%s")[0]
    if last == text(30193) or last.startswith(ready_in):
        status = "ready"
    elif last == text(30194):
        status = "download"
    elif last == text(30192):
        status = "blocked"
    else:
        status = "unchecked"
    # the status is drawn on the right in its colour, so the details line leaves it out
    details = line2.rsplit(" · ", 1)[0] if status != "unchecked" and " · " in line2 else line2
    return Card(label=line1, label2=line2, kind="source", status=status, note=last, badge=quality_badge(line1, line2),
                details=details)


def next_episode(numbers, states):
    """(episode, resume_s): the lowest started-unwatched episode, else the first unwatched,
    else episode 1 (everything watched: start again)."""
    started = [n for n in numbers if n in states and states[n][0] > 0 and not states[n][2]]
    if started:
        n = min(started)
        return n, int(states[n][0])
    for n in numbers:
        if not (n in states and states[n][2]):
            return n, 0
    return (numbers[0] if numbers else 1), 0


# -- TV shows and movies (TMDB, Plan 4) ------------------------------------------------------------

def cut(text, limit):
    text = (text or "").replace("\n", " ").strip()
    return text if len(text) <= limit else text[:limit - 1].rsplit(" ", 1)[0] + "…"


def rating_text(rating):
    return f"★ {rating:.1f}" if rating else ""


def title_card(title, text=None):
    """A poster card. With `text` it also carries the details the peek above the grid shows."""
    year = str(title.year) if title.year else ""
    card = Card(label=title.title, label2=year, poster=title.poster,
                wide=title.backdrop, action=("title", title.media_type, title.tmdb_id))
    card.plot, card.year, card.rating = cut(title.overview, PEEK_PLOT_MAX), year, rating_text(title.rating)
    card.genres = ", ".join(title.genres[:2])
    if text:
        card.kind_label = text(30429) if title.is_movie else text(30430)
        card.meta_line = title_meta_line(title, text)
    return card


def continue_tag(kind, air_date, today):
    """Board 2: a Continue Watching card's tag. kind: "progress" (an episode started), "next" (the episode after a
    watched one), "upcoming" (announced, not aired) or "movie". New wins over Up next when it aired this week."""
    import datetime
    if kind in ("movie", ""):
        return ""
    if kind == "upcoming":
        return "upcoming"
    try:
        ago = (today - datetime.date.fromisoformat(air_date)).days if air_date else None
    except ValueError:
        ago = None
    if ago is not None and 0 <= ago <= NEW_DAYS:
        return "new"
    return "next" if kind == "next" else ""


def continue_details(card, title, text):
    """The focused card's details for the Home peek: plot, one line of details, the full-screen picture."""
    card.plot = cut(title.overview, PEEK_PLOT_MAX)
    card.meta_line = title_meta_line(title, text)
    card.backdrop = title.backdrop or ""
    card.logo = title.logo or ""
    card.kind_label = text(30429) if title.is_movie else text(30430)


def title_continue_card(row, next_ref, text, upcoming=None):
    """Continue Watching from a WatchHistory row. next_ref: (season, episode) after a watched one,
    or None when not known yet (the card opens the title page). upcoming: (season, episode, air date)
    of a running show's next episode that has not aired. Callers leave out caught-up titles."""
    movie = row["media_type"] == "movie"
    card = Card(label=row["title"], poster=row["poster"], wide=row["backdrop"])
    ident = (row["media_type"], row["tmdb_id"])
    if row["watched"]:
        if next_ref is None and upcoming:
            from resources.lib.sources.availability import UPCOMING, Availability
            card.avail = UPCOMING
            card.label2 = availability_text(Availability(UPCOMING, upcoming[2] or ""), upcoming[0], upcoming[1], text)
            card.action = ("title",) + ident
            return card
        if next_ref is None:
            card.action = ("title",) + ident
            return card
        card.label2 = text(30442) % tuple(next_ref)
        card.avail = "checking"
        card.check = ident + (next_ref[0], next_ref[1])
        card.action = ("watch",) + ident + (next_ref[0], next_ref[1], 0)
        return card
    card.avail = "available"  # the episode or film being watched was playing already
    season, episode = (None, None) if movie else (row["season"], row["episode"])
    position, duration = row["position_s"] or 0.0, row["duration_s"] or 0.0
    if position and duration:
        left = clock(duration - position)
        card.label2 = text(30422) % left if movie else text(30420) % (season, episode, left)
        card.position, card.duration = position, duration
    elif not movie:
        card.label2 = text(30404) % (season, episode)
    card.action = ("watch",) + ident + (season, episode, int(position))
    return card


def title_episode_card(title, episode, state, text):
    name = episode.title or text(30036) % episode.number
    label = f"{episode.number}. {episode.title}" if episode.title else name
    details = " · ".join(d for d in (episode.air_date, text(30258) % episode.runtime_min if episode.runtime_min
                                     else None) if d)
    position, duration, watched = state or (0.0, 0.0, False)
    return Card(label=label, label2=details, wide=episode.still or title.backdrop,
                position=0.0 if watched else position, duration=duration, watched=watched, kind="episode",
                action=("t_episode", title.tmdb_id, episode.season, episode.number),
                plot=episode.overview or "", meta_line=details, ep_heading=f"S{episode.season} · E{episode.number}",
                ep_title=name, backdrop=episode.still_hd or title.backdrop or "")


def runtime_text(minutes, text):
    """"1 h 58 min" from an hour up, else "45 min"."""
    if minutes >= 60:
        return text(30539) % divmod(minutes, 60)
    return text(30258) % minutes


def title_meta_line(title, text):
    """"★ 8.7 · 2026 · 1 season · Sci-Fi & Fantasy, Drama": the parts that are known, one line."""
    seasons = len([s for s in title.seasons if s.number > 0])
    if title.is_movie:
        length = runtime_text(title.runtime_min, text) if title.runtime_min else None
    else:
        length = (text(30538) if seasons == 1 else text(30431) % seasons) if seasons else None
    parts = [rating_text(title.rating) or None, str(title.year) if title.year else None, length,
             ", ".join(title.genres) if title.genres else None]
    return " · ".join(p for p in parts if p)


NEW_DAYS = 7  # an episode that aired this many days ago or less is New
TAG_STRINGS = {"next": 30533, "new": 30534, "upcoming": 30535}


def upcoming_episode_card(title, episode, text):
    """The season's next announced episode: dimmed, tagged Upcoming, with its air date."""
    label = f"{episode.number}. {episode.title}" if episode.title else text(30036) % episode.number
    airs = text(30536) % episode.air_date
    return Card(label=label, label2=airs, wide=episode.still or title.backdrop,
                kind="episode", tag="upcoming", tag_label=text(30535),
                action=("t_episode", title.tmdb_id, episode.season, episode.number),
                plot=episode.overview or "", meta_line=airs, ep_heading=f"S{episode.season} · E{episode.number}",
                ep_title=episode.title or text(30036) % episode.number,
                backdrop=episode.still_hd or title.backdrop or "")


def episode_tag(episode, watched, next_number, today):
    """"next" for the episode Play starts, "new" for an unwatched one aired in the last NEW_DAYS days, else ""."""
    import datetime
    if watched:
        return ""
    if episode.number == next_number:
        return "next"
    if episode.air_date:
        try:
            aired = datetime.date.fromisoformat(episode.air_date)
        except ValueError:
            return ""
        if 0 <= (today - aired).days <= NEW_DAYS:
            return "new"
    return ""


BAR_STEP = 5   # tools/layout_parts.py bar_runs has one zoom for each start of the moving bar


def bar_from(start):
    """Where the moving bar starts, 0.0 to 1.0, as the layouts know it: "0", "5" ... "95"."""
    return str(max(0, min(BAR_STEP * int(round(start * 100 / BAR_STEP)), 100 - BAR_STEP)))


def shown_state(card):
    """What watched_motion() must know of a card later."""
    return card.watched, card.position, card.duration, card.tag, card.tag_label


def watched_motion(cards, before, played):
    """What the title page's cards do after a video: {card index: {property: value}} (tools/gen_layouts.py wide_card). cards:
    the row as it is now; before: {action: shown_state()} when the video began; played: the actions whose saved history
    changed since then. Only the last of those moves (the episode just played)."""
    found = [n for n, card in enumerate(cards) if card.action in played and card.action in before]
    if not found:
        return {}
    at = found[-1]
    card = cards[at]
    watched, position, duration, _, _ = before[card.action]
    if card.watched and not watched:
        out = {at: {"bar_from": bar_from(position / duration if duration else 0.0), "just_watched": "true"}}
    elif not card.watched and card.duration and card.position > position:
        return {at: {"bar_from": bar_from(position / card.position)}}
    else:
        return {}
    held = [n for n, c in enumerate(cards) if c.action in before and before[c.action][3] == "next"]
    holds = [n for n, c in enumerate(cards) if c.tag == "next"]
    if held and held[0] not in holds:
        out.setdefault(held[0], {}).update(was_tag="next", was_tag_label=before[cards[held[0]].action][4])
        if holds:
            out.setdefault(holds[0], {})["tag_moves"] = "true"
    return out


LATER = (10 ** 6, 0)   # an episode that is only announced: behind all the others


def offered(card):
    """(season, episode) a Continue Watching card goes on with, (0, 0) for a film, or None while it is not known."""
    if card.check:
        return tuple(card.check[2:4])
    if card.action[:1] == ("watch",):
        return (card.action[3] or 0, card.action[4] or 0)
    return LATER if card.avail == "upcoming" else None


def continue_motion(before, after):
    """What the first Continue Watching card does after a video: {} or {0: {property: value}} (tools/gen_layouts.py wide_card).
    before, after: the row's cards. What was just played stands first now; another one moved on somewhere else. Its next
    episode is offered: the card turns over, from its old look. Further on in the same episode or film: only the bar runs."""
    if not after:
        return {}
    card = after[0]
    old = next((c for c in before if c.action[1:3] == card.action[1:3]), None)
    was, now = (offered(old) if old else None), offered(card)
    if was is None or now is None:
        return {}
    if now > was:
        start = old.position / old.duration if old.duration else 0.0
        return {0: {"flip": "true", "was_line": old.label2, "was_avail": old.avail, "was_tag": old.tag,
                    "was_tag_label": old.tag_label, "bar_from": bar_from(start)}}
    if now == was and card.duration and card.position > old.position:
        return {0: {"bar_from": bar_from(old.position / card.position)}}
    return {}


def continue_leaves(before, after, watched):
    """The card of the row as it is still shown whose film, or last episode there is, was just watched: it gets its tick and
    leaves. The same answer as continue_motion. watched(card): the history says so now; a card can also be missing because
    the row holds only so many."""
    stay = {card.action[1:3] for card in after}
    for n, card in enumerate(before):
        if card.action[1:3] not in stay and offered(card) not in (None, LATER) and watched(card):
            return {n: {"just_watched": "true", "bar_from": bar_from(card.position / card.duration if card.duration else 0.0)}}
    return {}


def title_movie_card(title, state, text):
    """The film itself as the one card of a movie's page (season 0, episode 0)."""
    position, duration, watched = state or (0.0, 0.0, False)
    details = [str(title.year) if title.year else None,
               text(30258) % title.runtime_min if title.runtime_min else None]
    return Card(label=title.title, label2=" · ".join(d for d in details if d), wide=title.backdrop,
                position=0.0 if watched else position, duration=duration, watched=watched, kind="episode",
                action=("t_episode", title.tmdb_id, 0, 0))


def title_meta(title, text):
    from resources.lib import media
    seasons = len([s for s in title.seasons if s.number > 0])
    parts = [str(title.year) if title.year else None,
             text(30429) if title.is_movie else text(30430),
             text(30431) % seasons if seasons and not title.is_movie else None,
             text(30258) % title.runtime_min if title.is_movie and title.runtime_min else None,
             f"★ {title.rating:.1f}" if title.rating else None,
             media.language_name(title.original_language) if title.original_language not in (None, "en") else None]
    return " · ".join(p for p in parts if p)


def title_hero(title, text=None):
    plot = (title.overview or "").replace("\n", " ").strip()
    if len(plot) > PLOT_MAX:
        plot = plot[:PLOT_MAX - 1].rsplit(" ", 1)[0] + "…"
    alt = title.original_title if title.original_title and title.original_title != title.title else ""
    kind = (text(30429) if title.is_movie else text(30430)) if text else ""
    return {"title": title.title, "alt": alt, "plot": plot, "art": title.backdrop or title.poster or "",
            "dark": not title.backdrop, "meta": title_meta(title, text) if text else "",
            # labelled fields (Cinematic UI): each one hides, label and all, when empty
            "year": str(title.year) if title.year else "", "rating": rating_text(title.rating),
            "genres": ", ".join(title.genres[:2]), "kind": kind}


# -- availability (sources/availability.py) ------------------------------------------------------------

def _day(date):
    """"2026-10-24" -> "Sat 24 Oct"; the text itself when it is not a date."""
    try:
        day = datetime.date.fromisoformat(date)
    except (TypeError, ValueError):
        return date or ""
    return f"{day:%a} {day.day} {day:%b}"


def availability_text(result, season, episode, text, title_page=False):
    """One line for an episode's availability; a movie (season 0, episode 0) has no "S0 E0" prefix."""
    if result.state == "upcoming":
        line = text(30445) % (season, episode, _day(result.air_date)) if result.air_date             else text(30446) % (season, episode)
    else:
        strings = TITLE_PAGE_TEXT if title_page else AVAIL_TEXT
        line = text(strings.get(result.state, strings["unknown"])) % (season, episode)
    if not season and not episode:
        line = line.split(" · ", 1)[-1]
    return line


def apply_availability(card, result, text):
    """Label and action of a card once its next episode's state is known: playable states play,
    upcoming opens the title page, not available / unknown search again."""
    media_type, tmdb_id, season, episode = card.check
    card.avail = result.state
    card.label2 = availability_text(result, season, episode, text)
    if result.state == "upcoming":
        card.action = ("title", media_type, tmdb_id)
    elif result.state in PLAYABLE_STATES:
        if not card.action or card.action[0] != "watch":
            card.action = ("watch", media_type, tmdb_id, season, episode, 0)
    else:
        card.action = ("search", media_type, tmdb_id, season, episode)
    return card
