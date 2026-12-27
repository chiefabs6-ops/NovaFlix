"""Source list and playback for TMDB movies and episodes (Plan 3): plugin route `watch`.

Params: type (movie | tv), id (TMDB id), s / e (TMDB season / episode; not for movies),
resume (seconds), lang (the language tab to open, "pl"), refresh=1 (search again instead of using saved sources).
Releases are found by IMDb id (Torrentio) and listed in an English and a Polish tab that never
mix (sources/language.py), the owner picks (DEC-004) and TorBox plays it through the shared resolver.
"""

from resources.lib import errors, media, router
from resources.lib.debrid import service
from resources.lib.debrid.resolver import Resolver
from resources.lib.gui import start, start_look
from resources.lib.kodi import log, paths, ui
from resources.lib.metadata.library import Library
from resources.lib.models import Candidate
from resources.lib.sources import discovery, language, matcher
from resources.lib.storage.added import AddedTorrents
from resources.lib.storage.cache import Cache
from resources.lib.storage.watching import WatchHistory
from resources.lib.views import play, sources

CANDIDATE_TTL = sources.CANDIDATE_TTL
PARTIAL_TTL = 5 * 60   # a provider did not answer: good enough for a second look, searched again soon


def watch_url(media_type, tmdb_id, season=None, episode=None, resume=None, lang=None):
    return router.build_url("watch", type=media_type, id=tmdb_id, s=season, e=episode,
                            resume=int(resume) if resume else None, lang=lang)


def _cache_key(title, season, episode):
    # The matcher's version: a list judged by an older matcher is searched again.
    return f"sources:t{matcher.VERSION}:{title.key}:{season or 0}:{episode or 0}"


def _heading(title, season, episode):
    return title.title if title.is_movie else f"{title.title} — {ui.string(30404) % (season, episode)}"


def discover_and_save(wanted, title, season, episode, found_settings, cache, cancelled, on_done=None,
                      stop=lambda: False):
    """Search the providers and save the result where the source list and availability read it."""
    outcomes, candidates = discovery.discover(wanted, found_settings, service.client(), cancelled=cancelled,
                                              on_done=on_done, stop=stop)
    # Don't cache an all-failed result, nor one cut short (Cancel, "Show what's found"): next open should search again.
    found = outcomes.values()
    if any(v in ("ok", "empty") for v in found) and "stopped" not in found and not cancelled():
        cache.set(_cache_key(title, season, episode),
                  {"candidates": [c.to_dict() for c in candidates], "outcomes": outcomes},
                  PARTIAL_TTL if "failed" in found else CANDIDATE_TTL)
    return outcomes, candidates


def step_result(outcome, count):
    """Board 7: what a provider's row says once it answered."""
    if outcome == "ok":
        return ui.string(30556) % count
    return ui.string({"empty": 30562, "skipped": 30559, "stopped": 30564}.get(outcome, 30560))


def _find(wanted, title, season, episode, found_settings, refresh, window):
    """(candidates, outcomes), or None when the owner cancelled. window (sources._OpenWindow) stays open, so the
    source list's TorBox cache check carries on in it (board 7); with Kodi's own look its progress is opened here, and
    only for a search. The caller closes it."""
    cache = Cache(paths.profile_dir())
    cached = None if refresh else cache.get(_cache_key(title, season, episode))
    if cached is not None:
        return [Candidate.from_dict(c) for c in cached["candidates"]], cached["outcomes"]
    if window.progress is None:
        window.progress = ui.Progress(_heading(title, season, episode).replace(" — ", " · "), ui.string(30146),
                                      steps=True)
    progress = window.progress
    names = {"torrentio": "Torrentio", "rdcloud": ui.string(30554) % service.label()}
    for key in (["torrentio"] if found_settings.torrentio_enabled else []) + ["rdcloud"]:
        progress.step(key, names[key], "busy", ui.string(30558))
    found = [0]

    def on_done(name, outcome, count):
        found[0] += count
        progress.step(name, names.get(name, name), "done", step_result(outcome, count))
        progress.set_found(0, found[0])
    outcomes, candidates = discover_and_save(wanted, title, season, episode, found_settings, cache,
                                             progress.cancelled, on_done, progress.found_early)
    return None if progress.cancelled() else (candidates, outcomes)


def presearch(title, season, episode, cancelled=lambda: False):
    """Up next: fill the source cache for an episode without any UI, so its list opens at once.
    Runs in the service; failures are only logged."""
    try:
        if not title.imdb_id:
            return
        cache = Cache(paths.profile_dir())
        if cache.get(_cache_key(title, season, episode)) is not None:
            return
        _, found_settings = sources._settings()
        # The episode's name, as in _choose: without it "The Special" is taken for an extra and dropped.
        name = _episode_name(Library(), title, season, episode)
        _, candidates = discover_and_save(discovery.for_title(title, season, episode, name), title, season, episode,
                                          found_settings, cache, cancelled)
        log.info(f"pre-searched {title.key} S{season}E{episode}: {len(candidates)} sources")
    except Exception as exc:
        log.warning(f"pre-search failed: {type(exc).__name__}: {exc}")


def choose(request):
    """Movie or episode selected: find releases, let the owner pick (DEC-004), then play. The finding-sources window
    opens first, so there is something to see and to cancel from the start."""
    window = sources._OpenWindow(ui.Progress("", ui.string(30146), steps=True) if ui.styled() else None)
    try:
        _choose(request, window)
    finally:
        window.close()


def _number(value):
    return int(value) if value not in (None, "") else None


def source_meta(title, season, episode, found):
    """Board 3: "S1 E2 · Episode title · 48 min" under the title in the source list (what is known)."""
    parts = [f"S{season} E{episode}", found.title if found else None,
             ui.string(30258) % found.runtime_min if found and found.runtime_min else None]
    return " · ".join(p for p in parts if p)


def _choose(request, window):
    params = request.params
    media_type, tmdb_id = params["type"], int(params["id"])
    season, episode = _number(params.get("s")), _number(params.get("e"))
    library = Library()
    title = library.title(media_type, tmdb_id)
    heading_base = _heading(title, season, episode)
    if window.progress is not None:
        window.progress.heading(heading_base.replace(" — ", " · "))
    if not title.imdb_id:
        window.close()
        ui.ok(heading_base, ui.string(30405))
        return False
    episode_name = None if title.is_movie else _episode_name(library, title, season, episode)
    wanted = discovery.for_title(title, season, episode, episode_name)
    filters, found_settings = sources._settings()
    found = _find(wanted, title, season, episode, found_settings, params.get("refresh") == "1", window)
    if found is None:  # cancelled: no list
        return False
    candidates, outcomes = found
    sources._report(outcomes)
    tabs, hidden = language.tabs(candidates, title=wanted.titles)
    kept = tabs[language.ENGLISH]
    note = ui.string(30403) % hidden if hidden else None
    row_note = None
    if candidates and not any(tabs.values()):
        # Not in English or Polish anywhere: list them all and say so plainly (owner, 2026-10-19).
        kept, tabs, row_note = candidates, None, ui.string(30409)
        spoken = _release_language(title, candidates, wanted.titles)
        note = ui.string(30408) % spoken if spoken else ui.string(30441)
    history = WatchHistory(paths.profile_dir())
    last_group, last_resolution = history.last_choice(media_type, tmdb_id)
    ui.set_window_property("novaflix.source_title", title.title)  # the source drawer names what is played
    ui.set_window_property("novaflix.source_art", title.backdrop or "")
    from resources.lib.gui import cards
    if title.is_movie:
        meta = cards.title_meta_line(title, ui.string)
    else:
        saved = library.cached_season_episodes(title, season) or []
        meta = source_meta(title, season, episode, next((e for e in saved if e.number == episode), None))
    ui.set_window_property("novaflix.source_meta", meta)
    try:
        return sources.pick_source(
            request, service.client(), wanted, kept, filters, False, last_group, last_resolution, heading_base,
            lambda rd, picked, tab: _play(request, rd, library, title, season, episode, wanted, picked, heading_base,
                                          tab), note,
            row_note, tabs, window=window, auto=params.get("auto") == "1", prefer=params.get("lang"))
    finally:
        ui.clear_window_property("novaflix.source_title")
        for key in ("art", "meta", "count", "sub"):
            ui.clear_window_property(f"novaflix.source_{key}")


def _release_language(title, candidates, titles):
    """The title's original language, or the most common language the releases state."""
    if title.original_language and title.original_language != "en":
        return media.language_name(title.original_language)
    counts = {}
    for c in candidates:
        for code in language.languages_of(c, titles) - {"en", language.MULTI}:
            counts[code] = counts.get(code, 0) + 1
    return media.language_name(max(counts, key=counts.get)) if counts else ""


def _episode_name(library, title, season, episode):
    try:
        return next((e.title for e in library.episodes(title, season) if e.number == episode), None)
    except errors.NovaFlixError:
        return None


def _play(request, rd, library, title, season, episode, wanted, candidate, heading, tab=None):
    """tab: the language tab the source was picked in."""
    name = None if title.is_movie else _episode_name(library, title, season, episode)
    screen = start.Screen(start_look.look_of(title, season, episode, name))
    try:
        return _start(screen, request, rd, title, season, episode, name, wanted, candidate, heading, tab)
    finally:
        screen.close()


def _start(screen, request, rd, title, season, episode, name, wanted, candidate, heading, tab):
    """The chosen source, from TorBox to Kodi, under the start screen (gui/start.py)."""
    resolver = Resolver(rd, AddedTorrents(paths.profile_dir()))
    result = play.resolve_choice(resolver, candidate, wanted, heading, screen)
    if result in (play.STOP, play.BACK):
        return result
    url, filename = result
    handoff = {"type": title.media_type, "id": title.tmdb_id, "season": season or 0, "episode": episode or 0}
    if tab == language.POLISH:
        handoff["audio"] = tab  # the file can have English sound too: the owner chose Polish (owner, 2026-12-24)
    announced, resume = play.hand_off(request, resolver, handoff)
    history = WatchHistory(paths.profile_dir())
    history.remember_choice(title.media_type, title.tmdb_id, candidate)  # DEC-024
    history.remember_title(title)                                       # Continue Watching
    log.info(f"playing {title.key} S{season or 0}E{episode or 0} via {candidate.origin}")
    if title.is_movie:
        info = {"Title": title.title, "Year": title.year, "MediaType": "movie"}
    else:
        info = {"Title": name or filename or title.title,
                "TvShowTitle": title.title, "Season": season, "Episode": episode, "MediaType": "episode"}
    began = screen.play(lambda: ui.play(url, info, {"poster": title.poster, "thumb": title.poster, "fanart": title.backdrop},
                                        watch_url(title.media_type, title.tmdb_id, season, episode), announced=announced),
                        announced, resume)
    return play.PLAYED if began else play.BACK
