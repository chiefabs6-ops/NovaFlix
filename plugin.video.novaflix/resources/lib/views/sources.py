"""The source list (DEC-004, DEC-021..025, DEC-053) used by the watch route, and "My TorBox".

The owner always picks. Unknown details are left out, never guessed.
"""

import json
import re

import xbmc

from resources.lib import errors, media, router
from resources.lib.debrid import service
from resources.lib.debrid.resolver import account_torrents
from resources.lib.kodi import log, paths, ui
from resources.lib.sources import discovery, precheck, quality, ranking
from resources.lib.views import play
from resources.lib.storage.added import AddedTorrents
from resources.lib.storage.cache import Cache

CANDIDATE_TTL = 3600
MIN_RESOLUTIONS = [None, "480p", "720p", "1080p", "2160p"]
# "Largest file to auto-pick" (owner, 2026-11-08): a Fire TV Stick 4K showed a black screen with sound on a
# 4K REMUX (55-74 Mbps) and played a smaller file of the same film. Setting index -> GB; None = Automatic
# (ANDROID_AUTO_CAP_GB on Android, no limit elsewhere); 0 = no limit.
AUTO_PICK_CAPS = [None, 0, 15, 20, 30, 40, 60]
ANDROID_AUTO_CAP_GB = 30
ORIGIN_LABELS = {"rdcloud": "My account", "torrentio": "Torrentio"}


def _size(n):
    if not n:
        return None
    return f"{n / 1e9:.2f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB"


STATUS_STRINGS = {precheck.READY: 30193, precheck.DOWNLOAD: 30194, precheck.BLOCKED: 30192}
TIER_STRINGS = {quality.UHD: 30461, quality.FHD: 30462, quality.HD: 30463, quality.SD: 30464, quality.OTHER: 30465}
SORT_STRINGS = {ranking.BEST: 30467, ranking.RESOLUTION: 30468, ranking.SOURCE: 30469, ranking.HDR: 30470,
                ranking.SIZE: 30471}
ALL_TIERS = "all"
WARNING_COLOR = "FFFF6B7A"  # the skin's "blocked" red, so warnings stand out on the details line


def _warning(text):
    return f"[COLOR {WARNING_COLOR}]{text}[/COLOR]"


def details_line(c, check=None, extra=None):
    """One line of source details; `extra` goes just before the status, which stays last."""
    parts = []
    if c.pinned:
        parts.append(ui.string(30140))
    if c.match == "best_guess":
        parts.append(ui.string(30141))
    q = c.quality or quality.Quality()
    if q.is_cam:
        parts.append(_warning(ui.string(30472)))
    if q.spam:
        parts.append(_warning(ui.string(30477)))
    if q.other_year is not None:
        parts.append(_warning(ui.string(30478) % q.other_year))
    if q.hardsub:
        parts.append(_warning(ui.string(30473) % q.hardsub))
    parts.append(q.resolution or c.resolution)
    parts += quality.summary(q)
    parts += [_size(c.size_bytes), q.video_codec or c.codec]
    parts.append({"dub": ui.string(30142), "dual": ui.string(30143)}.get(c.audio))
    origin = ORIGIN_LABELS.get(c.origin, c.origin)
    parts.append(f"{origin} ({c.site})" if c.site else origin)
    if c.seeders is not None:
        parts.append(f"{c.seeders} seeders")
    parts.append(extra)
    if c.origin == "rdcloud":
        parts.append(ui.string(30144) % service.label())
    else:
        parts.append(ui.string(STATUS_STRINGS.get(check, 30145)))
    return " · ".join(p for p in parts if p)


_STATUS_ORDER = {precheck.READY: 0, precheck.DOWNLOAD: 1}
GROUP_ORDER = (quality.UHD, quality.FHD, quality.HD, quality.SD, quality.OTHER)
GROUP_LABELS = {quality.UHD: "4K", quality.FHD: "1080p", quality.HD: "720p", quality.SD: "SD"}


def _tier(c):
    return c.quality.tier if c.quality else quality.OTHER


def _ready(c, status):
    return status == precheck.READY or c.origin == "rdcloud"


def _row_details(c, resolution=False):
    """Board 3: a source row's second line: its warnings, then (the resolution when the rows are not grouped by
    it) HDR / Atmos / channels / size."""
    q = c.quality or quality.Quality()
    warnings = [_warning(ui.string(30472)) if q.is_cam else None, _warning(ui.string(30477)) if q.spam else None,
                _warning(ui.string(30478) % q.other_year) if q.other_year is not None else None,
                _warning(ui.string(30473) % q.hardsub) if q.hardsub else None]
    parts = quality.chips(q, c.size_bytes, channels=True)
    if not resolution and q.resolution:
        parts = parts[1:]
    return " · ".join(p for p in warnings + parts if p)


def auto_pick_cap_gb(index):
    """The "Largest file to auto-pick" setting as GB; 0 = no limit."""
    cap = AUTO_PICK_CAPS[index] if 0 <= index < len(AUTO_PICK_CAPS) else 0
    if cap is None:
        return ANDROID_AUTO_CAP_GB if xbmc.getCondVisibility("System.Platform.Android") else 0
    return cap


def _fits(c, cap_gb):
    """Unknown sizes always fit (DEC-023: unknown values are never filtered)."""
    return not cap_gb or not c.size_bytes or c.size_bytes <= cap_gb * 1e9


def _can_be_best(c, status, cap_gb):
    """Up next plays the best pick by itself: never a cinema recording, spam or a release of another year, nor an
    account file that is only a guess (its name could be another title's)."""
    guess = c.origin == "rdcloud" and c.match == "best_guess"
    return _ready(c, status) and _fits(c, cap_gb) and not guess and not (c.quality and c.quality.suspect)


def best_and_groups(listed, sort, tier, cap_gb=0, checked=True):
    """Board 3: on the All tab in Best order, the first ready source on top as the best pick, then the rest
    grouped by quality (4K, 1080p, ...) with a heading on each group's first row. (rows, extras per row).
    cap_gb: a ready source larger than this is never the best pick (still listed); 0 = no limit.
    checked: False when TorBox could not say which are ready: then nothing is the best pick."""
    if sort != ranking.BEST or tier != ALL_TIERS:
        return listed, [{"details": _row_details(c, resolution=True)} for c, _ in listed]
    best = next((i for i, (c, status) in enumerate(listed) if checked and _can_be_best(c, status, cap_gb)), None)
    rest = [pair for i, pair in enumerate(listed) if i != best]
    rest.sort(key=lambda pair: GROUP_ORDER.index(_tier(pair[0])))
    rows, extras = [], []
    if best is not None:
        c = listed[best][0]
        rows.append(listed[best])
        extras.append({"layout": "best", "chips": quality.chips(c.quality or quality.Quality(), c.size_bytes),
                       "details": _row_details(c)})
    best_tier = _tier(rows[0][0]) if rows else None
    for n, pair in enumerate(rest):
        c, tier_now = pair[0], _tier(pair[0])
        extra = {"details": _row_details(c)}
        if n == 0 or _tier(rest[n - 1][0]) != tier_now:
            count = sum(1 for other, _ in rest if _tier(other) == tier_now)
            label = GROUP_LABELS.get(tier_now) or ui.string(TIER_STRINGS[quality.OTHER])
            extra.update(layout="first", heading=ui.string(30549 if tier_now == best_tier else 30550) % (label, count))
        rows.append(pair)
        extras.append(extra)
    return rows, extras


def _arrange(shown, cache, ready_first=True, list_unchecked=False):
    """(playable, unchecked, blocked) — playable keeps ranking order, ready before download (spam after both)
    unless the owner picked another order. list_unchecked: the unchecked ones are among the playable too, last."""
    playable, unchecked, blocked = [], [], []
    for c in shown:
        status = precheck.cached_status(cache, c)
        if status == precheck.BLOCKED:
            blocked.append((c, status))
            continue
        if status not in precheck.PLAYABLE:
            unchecked.append((c, status))
            if not list_unchecked:
                continue
        playable.append((c, status))
    if ready_first:
        playable.sort(key=lambda pair: (bool(pair[0].quality and pair[0].quality.spam),
                                        _STATUS_ORDER.get(pair[1], len(_STATUS_ORDER))))
    return playable, unchecked, blocked


class _OpenWindow:
    """The finding-sources window while it is open: it closes once the source list is up in front of it (no press can
    fall through between the two), and before any message. Whoever closes it, it closes once."""

    def __init__(self, progress=None):
        self.progress = progress
        self._closed = None

    def close(self):
        if self.progress is not None:
            self._closed, self.progress = self.progress, None
            self._closed.close()

    @property
    def pressed_cancel(self):
        """Asked by the source list right after it closed this window."""
        return self._closed is not None and self._closed.pressed_cancel


def _precheck(rd, shown, wanted, cache, needed, heading, window, other_tabs=()):
    """The TorBox cache check, as a step of the finding-sources window (board 7): the window of the search
    before it, else one of its own. The window stays open. False when the owner cancelled. When TorBox cannot check
    them the owner is told, and the sources are listed as "Not checked". other_tabs: the sources of the other language
    tabs, asked about in the same go, so that opening those needs no window."""
    if window.progress is None:  # no search before it: a window of its own, in the same step look
        window.progress = ui.Progress(heading.replace(" — ", " · "), ui.string(30195) % service.label(), steps=True)
    progress = window.progress
    progress.step("cache", ui.string(30555) % service.label(), "busy", ui.string(30558))
    pressed_during_search = progress.found_early()  # that press ended the search, not this check
    checked = True

    def stop():
        if hasattr(rd, "cached"):
            return progress.cancelled()  # TorBox answers in seconds: "Show what's found" waits for the whole check
        return progress.cancelled() or (progress.found_early() and not pressed_during_search)
    try:
        precheck.run(rd, shown + list(other_tabs), wanted, cache, needed=needed, cancelled=stop,
                     on_progress=lambda done, ok: progress.update(min(done * 10, 100), ui.string(30196) % (done, ok)))
    except errors.AuthError:
        raise  # the API key was rejected: router.report_error says so
    except errors.NovaFlixError as exc:
        log.warning(f"cache check failed: {exc}")
        checked = not _to_ask(shown, cache, ())  # the other tabs' sources only: this list has its answers
    ready = sum(1 for c in shown if _ready(c, precheck.cached_status(cache, c)))
    progress.step("cache", ui.string(30555) % service.label(), "done",
                  ui.string(30557) % ready if checked else ui.string(30560))
    progress.set_found(ready, len(shown), False)  # the source list is next: no focus to move
    if progress.cancelled():
        return False
    if not checked:
        ui.notify("NovaFlix", ui.string(30576), error=True)
    return True


def _to_ask(shown, cache, asked):
    """The hashes TorBox has not been asked about in this list yet."""
    return {c.info_hash for c in shown if c.origin != "rdcloud" and c.info_hash and c.info_hash not in asked
            and precheck.cached_status(cache, c) is None}


def _settings():
    a = ui.addon()
    min_index = a.getSettingInt("min_resolution")
    excluded = [codec for codec, key in (("HEVC", "exclude_hevc"), ("AV1", "exclude_av1")) if a.getSettingBool(key)]
    filters = ranking.Filters(
        min_resolution=MIN_RESOLUTIONS[min_index] if 0 <= min_index < len(MIN_RESOLUTIONS) else None,
        max_size_gb=float(a.getSettingInt("max_size_gb")),
        excluded_codecs=excluded,
        hide_cam=a.getSettingBool("hide_cam"),
        hide_hardsubs=a.getSettingBool("hide_hardsubs"),
    )
    found = discovery.Settings(
        torrentio_enabled=a.getSettingBool("torrentio_enabled"),
        torrentio_url=ui.setting("torrentio_url") or discovery.torrentio.DEFAULT_BASE,
    )
    return filters, found


def _rd_client():
    """The TorBox client, or None when no key is set."""
    return service.client()


def _setup_service(request):
    """Ask the owner to enter the TorBox API key. Returns None (settings open instead)."""
    if ui.confirm("TorBox", ui.string(30203)):
        ui.open_settings()
    return None


def _report(outcomes):
    names = {"torrentio": "Torrentio", "rdcloud": f"My {service.label()}"}
    failed = [names[k] for k, v in outcomes.items() if v == "failed"]
    if failed:
        ui.notify("NovaFlix", ui.string(30147) % ", ".join(failed), error=True)


def pick_source(request, rd, wanted, candidates, filters, dub_only, last_group, last_resolution, heading_base, play_fn,
                note=None, row_note=None, language_tabs=None, window=None, auto=False, prefer=None):
    """_pick_source with its window: the finding-sources window (_OpenWindow), still open after a search."""
    window = window or _OpenWindow()
    try:
        return _pick_source(request, rd, wanted, candidates, filters, dub_only, last_group, last_resolution,
                            heading_base, play_fn, note, row_note, language_tabs, window, auto, prefer)
    finally:
        window.close()


def _pick_source(request, rd, wanted, candidates, filters, dub_only, last_group, last_resolution, heading_base, play_fn,
                 note, row_note, language_tabs, window, auto, prefer):
    """The source list (DEC-004, DEC-021..025, DEC-053) until the owner plays one or leaves.
    play_fn(rd, picked, language tab or None) -> play.PLAYED | play.BACK | play.STOP. `note` is added to the heading
    (e.g. how many other-language releases were hidden). language_tabs: {language: candidates}
    (sources/language.py); the languages never mix, `candidates` is then unused. auto: play the best pick without the
    list. prefer: the language tab to open first (Up next after a source from the Polish tab); without sources there
    nothing plays by itself, the list opens (owner, 2026-12-24). True when something plays."""
    needed, show_blocked = 2, False  # DEC-053: check until 2 playable
    tier, sort = ALL_TIERS, ranking.BEST  # quality tab and order the owner picked
    cap_gb = auto_pick_cap_gb(ui.addon().getSettingInt("auto_pick_max_gb"))
    cache = Cache(paths.profile_dir())
    asked = set()  # hashes TorBox was asked about: another tab or order of the same sources opens no window
    others = []    # the sources of the other language tabs

    def build(found):
        return ranking.build(found, filters, dub_only, last_group, last_resolution,
                             getattr(wanted, "titles", None), sort, _movie_year(wanted))

    # Language tab: the first one with sources left after the filters, else the first one with any.
    lang = first_lang = None
    if language_tabs:
        lang_counts = {t: len(build(found).shown) for t, found in language_tabs.items()}
        lang = first_lang = next((t for t, n in lang_counts.items() if n),
                                 next((t for t, found in language_tabs.items() if found), None))
        if lang_counts.get(prefer):
            lang = first_lang = prefer
    if prefer and lang != prefer:
        auto = False

    while True:
        if lang is not None:
            candidates = language_tabs[lang]
            in_tabs = {t: build(found).shown for t, found in language_tabs.items()}
            lang_counts = {t: len(found) for t, found in in_tabs.items()}
            others = [c for t, found in in_tabs.items() if t != lang for c in found]
        result = build(candidates)
        if not result.shown:
            window.close()  # nothing to check in it: the finding-sources window goes before any message
        if dub_only and not result.shown and result.hidden_non_dub:
            if ui.confirm(heading_base, ui.string(30149)):
                dub_only = False
                continue
            return False
        if not result.shown:
            if result.hidden_cam and result.hidden_cam == result.hidden_by_filters:
                message = ui.string(30475) % result.hidden_cam
            elif result.hidden_by_filters:
                message = ui.string(30151) % result.hidden_by_filters
            else:
                message = ui.string(30150)
            ui.ok(heading_base, message)
            return False
        # Language tabs: one row on top, only when another language has sources too.
        lang_row = lang is not None and any(n for t, n in lang_counts.items() if t != lang)
        heading = heading_base + (f" · {media.language_name(lang)}" if lang_row else "") + (f" · {note}" if note else "")
        if result.hidden_cam:
            heading += " · " + ui.string(30474) % result.hidden_cam
        if result.hidden_by_filters > result.hidden_cam:
            heading += " · " + ui.string(30152) % (result.hidden_by_filters - result.hidden_cam)
        if rd is not None:
            new = _to_ask(result.shown, cache, asked)
            if new or window.progress is not None:
                also = _to_ask(others, cache, asked)
                if not _precheck(rd, result.shown, wanted, cache, needed, heading_base, window, others):  # DEC-053
                    return False
                asked |= new
                asked |= also - _to_ask(others, cache, asked)  # those without an answer: again when their tab opens
            all_at_once = hasattr(rd, "cached")  # TorBox: one left unchecked means that the check failed
            playable, unchecked, blocked = _arrange(result.shown, cache, ready_first=sort == ranking.BEST,
                                                    list_unchecked=all_at_once)
            checked = not (all_at_once and unchecked)
            ready = sum(1 for c, status in playable if _ready(c, status))
            listed = playable + (blocked if show_blocked else [])
        else:
            listed = [(c, None) for c in result.shown]
            unchecked, blocked, ready, checked = [], [], None, True
        counts = ranking.tier_counts(c for c, _ in listed)
        if tier not in counts:
            tier = ALL_TIERS  # nothing of that quality left (e.g. blocked ones hidden again)
        if tier != ALL_TIERS:
            heading += " · " + ui.string(TIER_STRINGS[tier])
            listed = [(c, status) for c, status in listed if c.quality.tier == tier]
        listed, extras = best_and_groups(listed, sort, tier, cap_gb, checked)
        rows = [(c.file_name or c.release_name, details_line(c, status, row_note)) for c, status in listed]
        # Quality tabs: one row on top, only when the sources are of more than one quality.
        top = [("languages", _languages_label(lang, lang_counts))] if lang_row else []
        top += [("tiers", _tiers_label(tier, counts))] if len(counts) > 1 else []
        actions = []
        if unchecked:
            actions.append(("more", ui.string(30197) % len(unchecked)))
        if blocked and not show_blocked:
            actions.append(("blocked", ui.string(30198) % len(blocked)))
        if dub_only and result.hidden_non_dub:
            actions.append(("all", ui.string(30153) % result.hidden_non_dub))
        if len(listed) > 1:
            actions.append(("sort", ui.string(30466) % ui.string(SORT_STRINGS[sort])))
        if not listed and not actions:
            window.close()
            ui.ok(heading_base, ui.string(30199))
            return False
        if not listed:
            heading = f"{heading_base} · {ui.string(30199)}"
        _drawer_header(len(listed), ready, sort, heading[len(heading_base):])
        tabs = [_language_chips(lang, lang_counts) if kind == "languages" else _tier_chips(tier, counts)
                for kind, _ in top]
        ui.set_window_property("novaflix.source_tabs", json.dumps([{k: t[k] for k in ("title", "chips", "open", "wide")}
                                                                    for t in tabs]))
        ui.clear_window_property("novaflix.source_chip")
        if auto and extras and extras[0].get("layout") == "best":
            choice = len(top)  # Up next's Play now (board 4): the best pick, as if OK was pressed on it
            window.close()
        else:
            choice = ui.select_details(heading, [(label, "") for _, label in top] + rows
                                       + [(label, "") for _, label in actions], focus=len(top) if rows else 0,
                                       extras=[{}] * len(top) + extras + [{}] * len(actions),
                                       behind=window if window.progress is not None else None)
        auto = False  # only once: after a failed play or Back the list shows as usual
        if choice < 0:
            if tier != ALL_TIERS:
                tier = ALL_TIERS  # back from a quality tab: all qualities again
                continue
            if lang != first_lang and lang_counts.get(first_lang):
                lang = first_lang  # back from the other language: the first tab again
                continue
            return False
        chip = ui.get_window_property("novaflix.source_chip")
        ui.clear_window_property("novaflix.source_chip")
        if choice < len(top) and chip.isdigit() and int(chip) < len(tabs[choice]["keys"]):
            # a chip chosen on the row itself (the drawer): open that tab, no menu
            key = tabs[choice]["keys"][int(chip)]
            if top[choice][0] == "languages":
                lang, tier = key, ALL_TIERS
            else:
                tier = key
            continue
        if choice < len(top):
            if top[choice][0] == "languages":
                lang, tier = _next_language(lang, lang_counts), ALL_TIERS
            else:
                tier = _pick_tier(heading_base, tier, counts)
            continue
        choice -= len(top)
        if choice >= len(listed):
            action = actions[choice - len(listed)][0]
            if action == "sort":
                sort = _pick_sort(heading_base, sort)
            elif action == "more":
                needed += 2
                asked.clear()
            elif action == "blocked":
                show_blocked = True
            else:
                dub_only = False
            continue
        picked = listed[choice][0]
        q = picked.quality or quality.Quality()
        log.info(f"source chosen: {picked.origin} {q.resolution or picked.resolution or 'unknown'} "
                 f"tab={q.tier} source={q.source or '-'} score={quality.score(q)} match={picked.match}")
        rd = _connected_client(request)
        if rd is None:
            return False
        outcome = play_fn(rd, picked, lang)
        if outcome == play.PLAYED:
            return True
        if outcome == play.STOP:
            return False
        # BACK: same list again; the owner picks another source (never automatic).


def _tier_chips(tier, counts):
    """The quality tabs as chips for the drawer: All, then each quality with its count."""
    from resources.lib.gui import cards
    keys = [ALL_TIERS] + list(counts)
    chips = [f"{ui.string(30460)} {sum(counts.values())}"]
    chips += [cards.short_tab(f"{ui.string(TIER_STRINGS[t])} {n}") for t, n in counts.items()]
    return {"title": ui.string(30531), "chips": chips, "keys": keys, "open": keys.index(tier) if tier in keys else 0,
            "wide": False}


def _language_chips(lang, counts):
    """The language tabs that have sources, as chips for the drawer."""
    keys = [t for t, n in counts.items() if n]
    chips = [f"{media.language_name(t)} {counts[t]}" for t in keys]
    return {"title": ui.string(30532), "chips": chips, "keys": keys, "open": keys.index(lang) if lang in keys else 0,
            "wide": True}  # few languages, long counts: room for "English 177"


def _drawer_header(shown, ready, sort, extras):
    """The source drawer's header: "23 sources", then "Best quality · 12 ready to play" and the heading's
    notes (other languages hidden, filters). Home-window properties, read by gui/dialogs.pick_source."""
    ui.set_window_property("novaflix.source_count", ui.string(30530) if shown == 1 else ui.string(30528) % shown)
    parts = [ui.string(SORT_STRINGS[sort])] + ([ui.string(30529) % ready] if ready else [])
    ui.set_window_property("novaflix.source_sub", " · ".join(parts) + extras)


def _movie_year(wanted):
    show = getattr(wanted, "show", None)
    return show.year if show is not None and getattr(show, "is_movie", False) else None


def _tiers_label(tier, counts):
    """"Quality: All (23) — 4K / UHD 5 · 1080p 12 · Other / unknown 6": the open tab, then every tab's count."""
    current = ui.string(30460) if tier == ALL_TIERS else ui.string(TIER_STRINGS[tier])
    total = counts.get(tier) if tier != ALL_TIERS else sum(counts.values())
    others = " · ".join(f"{ui.string(TIER_STRINGS[t])} {n}" for t, n in counts.items())
    return ui.string(30476) % (current, total, others)


def _languages_label(lang, counts):
    """"Language: English (23) — Polish 4": the open tab, then the other tabs with sources."""
    others = " · ".join(f"{media.language_name(t)} {n}" for t, n in counts.items() if t != lang and n)
    return ui.string(30479) % (media.language_name(lang), counts[lang], others)


def _next_language(lang, counts):
    """The next language tab with sources, round the end (two tabs: the other one)."""
    order = list(counts)
    after = order[order.index(lang) + 1:] + order[:order.index(lang)]
    return next((t for t in after if counts[t]), lang)


def _pick_tier(heading, tier, counts):
    """The quality tab the owner picks; the current one when they back out."""
    keys = [ALL_TIERS] + list(counts)
    options = [f"{ui.string(30460)} ({sum(counts.values())})"]
    options += [f"{ui.string(TIER_STRINGS[t])} ({n})" for t, n in counts.items()]
    choice = ui.menu(heading, options)
    return keys[choice] if 0 <= choice < len(keys) else tier


def _pick_sort(heading, sort):
    choice = ui.menu(heading, [ui.string(SORT_STRINGS[s]) for s in ranking.SORTS])
    return ranking.SORTS[choice] if 0 <= choice < len(ranking.SORTS) else sort


def _connected_client(request):
    rd = _rd_client()
    if rd is None:
        rd = _setup_service(request)
    return rd


# -- My TorBox ---------------------------------------------------------------------

def _require_rd(request):
    client = _rd_client()
    if client is None:
        ui.end_directory(request.handle, succeeded=False)
        _setup_service(request)
    return client


def cloud(request):
    client = _require_rd(request)
    if client is None:
        return
    ui.add_item(request.handle, ui.string(30154), router.build_url("rd/add_magnet"), is_folder=False)
    for t in account_torrents(client):
        if t.get("status") != "downloaded":
            continue
        label = t.get("filename") or "?"
        size = _size(t.get("bytes"))
        ui.add_item(request.handle, f"{label}  [COLOR FF9E9E9E]{size}[/COLOR]" if size else label,
                    router.build_url("rd/torrent", id=t["id"]))
    ui.end_directory(request.handle, cache=False)


def torrent(request):
    client = _require_rd(request)
    if client is None:
        return
    info = client.torrent_info(request.params["id"])
    for f in info.get("files") or []:
        path = (f.get("path") or "").lstrip("/")
        if not f.get("selected") or not re.search(r"\.(mkv|mp4|avi|m4v|webm|ts|mov)$", path, re.I):
            continue
        ui.add_video_item(request.handle, router.build_url("rd/play", torrent=info.get("id"), file=f.get("id")),
                          path, {"Title": path, "MediaType": "video"}, {}, is_folder=False, playable=True)
    ui.end_directory(request.handle, cache=False)


def rd_play(request):
    rd = _connected_client(request)
    if rd is None:
        return
    play.play_account_file(request, rd, request.params["torrent"], request.params["file"])


def add_magnet(request):
    client = _rd_client()
    if client is None:
        _setup_service(request)
        return
    magnet = ui.keyboard(ui.string(30155))
    if not magnet:
        return
    if not re.match(r"magnet:\?xt=urn:btih:[0-9a-zA-Z]{32,40}", magnet):
        ui.ok(service.label(), ui.string(30156))
        return
    torrent_id = client.add_magnet(magnet)
    if torrent_id:
        client.select_files(torrent_id, "all")
        AddedTorrents(paths.profile_dir()).forget(torrent_id)  # the owner wants it: never NovaFlix's to remove
    log.info(f"magnet added to {service.label()} by owner")
    ui.notify(service.label(), ui.string(30157) % service.label())
    ui.refresh()
