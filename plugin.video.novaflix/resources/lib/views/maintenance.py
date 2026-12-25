"""Actions triggered from the settings screen."""

import sqlite3

from resources.lib.kodi import log, paths, ui
from resources.lib.storage import cache


def clear_cache(request):
    if not ui.confirm(ui.string(30110), ui.string(30111)):
        return
    store = cache.Cache(paths.profile_dir())
    try:
        store.clear()
    except sqlite3.Error as exc:
        log.warning(f"cache not cleared: {exc}")
        ui.notify("NovaFlix", ui.string(30578), error=True)
        return
    finally:
        store.close()
    log.info("cache cleared by user")
    ui.notify("NovaFlix", ui.string(30112))
