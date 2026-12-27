"""Playing the owner's chosen source (DEC-004, DEC-019, DEC-020, DEC-024).

Outcomes returned to the source list:
  PLAYED  -> Kodi has the stream URL
  BACK    -> show the source list again (bad source, declined download)
  STOP    -> owner cancelled; leave the list
"""

import json
import time

from resources.lib import errors, router
from resources.lib.debrid.resolver import AmbiguousFile, BadSource, NotReady, Resolver
from resources.lib.debrid import service
from resources.lib.gui import start
from resources.lib.kodi import handover, log, paths, ui
from resources.lib.kodi.handover import HANDOFF_PROPERTY
from resources.lib.storage.added import AddedTorrents
from resources.lib.storage.watching import WatchHistory

PLAYED, BACK, STOP = "played", "back", "stop"
POLL_S = 5                 # ~12 RD calls a minute while downloading (limit 250/min)
STALL_S = 10 * 60          # Q15b: ask after 10 minutes without progress
FAILED_POLLS = 5           # in a row: a short drop of the connection must not end the download

_clock = time.monotonic


def _speed(n):
    if not n:
        return None
    return f"{n / 1e6:.1f} MB/s" if n >= 1e6 else f"{n / 1e3:.0f} KB/s"


def download_stats(percent, speed, seeders, size_bytes):
    """Strings for the numbers under the download bar; a value that is not known is left out."""
    from resources.lib.views.sources import _size
    stats = {}
    if speed:
        stats["speed"] = _speed(speed)
    if seeders is not None:
        stats["seeders"] = str(seeders)
    if size_bytes:
        stats["size"] = ui.string(30520) % (_size(size_bytes * percent / 100) or "0 MB", _size(size_bytes))
        if speed:
            seconds = size_bytes * (100 - percent) / 100 / speed
            stats["left"] = ui.string(30521) if seconds < 60 else ui.string(30519) % round(seconds / 60)
    return stats


def download_and_wait(resolver, torrent_id, candidate, wanted, heading, wait=None, file_id=None):
    """Modal progress until downloaded (Q15c). Returns (url, filename) or an outcome. file_id: the file to play,
    known (or chosen by the owner) before the download."""
    progress = ui.Progress(heading, ui.string(30180) % service.label())
    wait = wait or progress.wait
    last_percent, last_change = -1, _clock()
    failed = 0
    try:
        while True:
            try:
                status, percent, speed, seeders, info = resolver.progress(torrent_id)
            except (errors.NetworkError, errors.ServiceUnavailable, errors.RateLimited) as exc:
                failed += 1
                if failed > FAILED_POLLS:
                    raise
                log.warning(f"download progress unavailable ({type(exc).__name__}), asking again")
            else:  # the window keeps the last numbers while the answers fail
                failed = 0
                if status == "downloaded":
                    return resolver.finish(torrent_id, candidate, wanted, info, file_id)
                if percent != last_percent:
                    last_percent, last_change = percent, _clock()
                progress.update(int(percent), ui.string(30180) % service.label(),
                                download_stats(percent, speed, seeders, candidate.size_bytes))
                if _clock() - last_change > STALL_S:
                    choice = ui.select(ui.string(30183),
                                       [ui.string(30184), ui.string(30185) % service.label(), ui.string(30186)])
                    if choice == 0:
                        last_change = _clock()
                    elif choice == 1:
                        resolver.keep(torrent_id)
                        return STOP
                    else:
                        if choice == 2:  # Back: no choice made, so nothing is removed (owner, 2026-12-24)
                            resolver.remove(torrent_id)
                        return BACK
            if wait(POLL_S):
                # Q15a: ask each time whether to keep the download.
                answer = ui.confirm(heading, ui.string(30506) % service.label(), yes=ui.string(30508),
                                    no=ui.string(30186), note=ui.string(30507) % service.label())
                if answer is None:  # Back: no answer, so nothing is removed (owner, 2026-12-24)
                    return STOP
                if answer:
                    resolver.keep(torrent_id)
                    ui.notify(service.label(), ui.string(30188) % (service.label(), service.label()))
                else:
                    resolver.remove(torrent_id)
                return STOP
    finally:
        progress.close()


def mark_blocked(info_hash):
    """Remember a refusal so the list hides it (same cache as the pre-check, DEC-053)."""
    from resources.lib.sources import precheck
    from resources.lib.storage.cache import Cache
    Cache(paths.profile_dir()).set(precheck.cache_key(info_hash), precheck.BLOCKED, precheck.TTL[precheck.BLOCKED])


def _say_not_started(exc, heading):
    """TorBox answered with an error for this source (seen in the sister add-on: HTTP 500 on createtorrent): the next
    try or another source usually works."""
    why = exc.payload if isinstance(exc.payload, dict) else {}
    log.warning(f"{service.label()} could not start this source: {exc} ({why.get('error')}: {why.get('detail')})")
    if exc.status < 400:  # an answer that says "no" with HTTP 200
        ui.ok(heading, ui.string(30191) % str(exc))
    else:
        ui.ok(heading, ui.string(30577) % (service.label(), exc.status))


def resolve_choice(resolver, candidate, wanted, heading, screen=None):
    """Stream for the chosen source: (url, filename), or BACK / STOP. Asks about ambiguous files
    and downloads; never switches to another source on its own (DEC-004). Whatever goes wrong with one source is
    said and ends in BACK; only a rejected API key (AuthError) leaves the list. screen: what the owner sees meanwhile
    (gui/start.py); Back on it ends in BACK too."""
    screen = screen or start.Screen()
    ui.hold_back(ui.OPENING_S)  # the list has just closed and the spinner is not up yet
    chosen_file, torrent_id = None, None
    waiting = None  # (torrent, file) the owner agreed to download first
    while True:
        try:
            if waiting is not None:
                # In here, because a download can end in a bad source too, or in files the owner has to choose from.
                (download_id, file_id), waiting = waiting, None
                return download_and_wait(resolver, download_id, candidate, wanted, heading, file_id=file_id)
            with screen.loading():
                return resolver.resolve(candidate, wanted, chosen_file, torrent_id)
        except start.CalledOff:
            with ui.spinner():
                resolver.leave()
            return BACK
        except AmbiguousFile as exc:
            index = ui.select(ui.string(30189), [path for _, path in exc.files])
            if index < 0:
                resolver.give_up(exc.torrent_id)
                return BACK
            chosen_file, torrent_id = exc.files[index][0], exc.torrent_id
        except NotReady as exc:
            from resources.lib.views.sources import _size
            resolution = (candidate.quality.resolution if candidate.quality else None) or candidate.resolution
            note = " · ".join(p for p in (resolution, _size(candidate.size_bytes)) if p)
            if not ui.confirm(heading, ui.string(30190) % service.label(), yes=ui.string(30504), no=ui.string(30505),
                              note=note):
                resolver.give_up(exc.torrent_id)
                return BACK
            waiting = (exc.torrent_id, exc.file_id)
            resolver.download_wanted()
        except BadSource as exc:
            log.info(f"source not playable: {exc}")
            if "blocked" in str(exc) and candidate.info_hash:
                mark_blocked(candidate.info_hash)
            ui.ok(heading, ui.string(30191) % str(exc))
            return BACK
        except (errors.AccountError, errors.NetworkError, errors.RateLimited) as exc:
            router.report_error(exc, "play")
            return BACK
        except errors.HttpError as exc:
            _say_not_started(exc, heading)
            return BACK


def hand_off(request, resolver, handoff):
    """Tell the service what plays (IDs only, SEC-15): when, the resume point and the torrent to clean up. Returns (what it
    was told, where it starts in seconds)."""
    added = AddedTorrents(paths.profile_dir())
    ours = resolver.torrent_id
    handoff.update(_when())
    resume = resume_of(request, handoff)
    if resume > 0:
        handoff["resume_s"] = resume  # M12 screens: NovaFlix asks about resuming, the service seeks
    if ours and added.is_ours(ours) and not added.is_kept(ours):
        handoff["cleanup_torrent"] = str(ours)
    announced = json.dumps(handoff)
    ui.set_window_property(HANDOFF_PROPERTY, announced)
    return announced, resume


def _when():
    """at: a stream that never starts is not the next video's. start: tells two starts of one episode apart
    (handover.call_off)."""
    return {"at": int(time.time()), "start": int(time.monotonic() * 1000)}


def resume_of(request, handoff):
    """Where to start: what a NovaFlix window asked for, or the saved position after "Resume from ..." in a Kodi list."""
    if request.resume and not request.params.get("resume"):
        states = WatchHistory(paths.profile_dir()).states(handoff["type"], handoff["id"])
        return int(states.get((handoff["season"], handoff["episode"]), (0, 0, False))[0])
    return int(request.params.get("resume") or 0)


def ready(request):
    """The last step (ui.play): Kodi asks for the stream that was just chosen."""
    stream = handover.take(request.params.get("key", ""))
    announced = (stream or {}).get("announced")
    if announced and request.stopped is not None and request.stopped.waitForAbort(0.02):
        # A Back reached Kodi's own spinner, which the start screen had not closed yet: Kodi drops the start and stops
        # this call. The screen hears of it here.
        handover.call_off(announced)
    if stream is None or handover.called_off(announced):
        if announced and ui.get_window_property(HANDOFF_PROPERTY) == announced:
            ui.clear_window_property(HANDOFF_PROPERTY)
        ui.resolve_failed(request.handle)
    else:
        ui.resolve(request.handle, stream["url"], stream["info"], stream["art"])


def play_account_file(request, rd, torrent_id, file_id):
    """My TorBox file: already downloaded, owner-added -> never removed."""
    from resources.lib.models import Candidate
    candidate = Candidate(origin="rdcloud", release_name="", rd_torrent_id=torrent_id, rd_file_id=int(file_id))
    resolver = Resolver(rd, AddedTorrents(paths.profile_dir()))
    try:
        with ui.spinner():
            url, filename = resolver.resolve(candidate, None)
    except BadSource as exc:
        ui.ok(service.label(), ui.string(30191) % str(exc))
        return
    # No title is known: the service only stops it when the owner backs out of the video (as for films and episodes).
    announced = json.dumps({"type": "file", "id": 0, **_when()})
    ui.set_window_property(HANDOFF_PROPERTY, announced)
    ui.play(url, {"Title": filename, "MediaType": "video"}, {}, router.build_url(request.path, **request.params),
            kodi_resumes=request.resume, announced=announced)
