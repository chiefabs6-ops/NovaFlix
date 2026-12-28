"""Background service: housekeeping plus the player monitor (DEC-047)."""

import time

from resources.lib import router
from resources.lib.gui.finish import FinishWatch
from resources.lib.kodi import log, paths, system, ui
from resources.lib.playback.monitor import PlaybackMonitor, cleanup_after_start  # noqa: F401
from resources.lib.storage.cache import Cache

HOUSEKEEPING_EVERY_S = 60
PURGE_EVERY_S = 24 * 3600
PURGE_MARK = "housekeeping:cache_purged"
VACUUM_AFTER_ROWS = 200   # a purge that freed this many rows is worth giving the space back

_clock = time.time
TICK_S = 1  # player monitor resolution (skip button, Up next, 30 s saves)


def housekeeping():
    """Cheap checks run every minute; network work only when something is due."""
    log.reset_debug_flag()  # pick up a changed "Debug logging" setting
    purge_cache(paths.profile_dir())


def purge_cache(directory):
    """Once a day: drop expired cache.db rows (nothing else ever did), VACUUM after a big one."""
    store = Cache(directory)
    try:
        if store.get(PURGE_MARK) is not None:
            return
        freed = store.purge_expired()
        if freed >= VACUUM_AFTER_ROWS:
            store.vacuum()
        store.set(PURGE_MARK, _clock(), PURGE_EVERY_S)
        log.info(f"cache purge: {freed} expired rows removed")
    except Exception as exc:  # a cache problem never stops the service
        log.warning(f"cache purge skipped: {type(exc).__name__}: {exc}")
    finally:
        store.close()


def run():
    router.setup()
    log.info("service started")
    player, finished = PlaybackMonitor(), FinishWatch()
    monitor = system.monitor()
    next_housekeeping = 0
    while True:
        now = time.monotonic()
        if now >= next_housekeeping:
            next_housekeeping = now + HOUSEKEEPING_EVERY_S
            try:
                housekeeping()
            except Exception:
                log.exception("service housekeeping failed")
        try:
            ui.end_lost_spinner()
            player.tick(now)
        except Exception:
            log.exception("player monitor failed")
        try:
            finished.tick(player.session)
        except Exception:
            log.exception("finished-show note failed")
        if monitor.waitForAbort(TICK_S):
            break
    log.info("service stopped")
