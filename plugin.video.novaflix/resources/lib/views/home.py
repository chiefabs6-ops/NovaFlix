"""Plugin root and the Video add-ons tile: both open the NovaFlix window."""

import time

from resources.lib.kodi import log, ui

_OPENING = "novaflix.opening"   # window property: since when NovaFlix is opening
OPENS_S = 10                    # a second press within this is the same wish (a slow start on the stick)


def root(request):
    # NovaFlix draws its own screens; Kodi's list for this call ends empty.
    ui.end_directory(request.handle, succeeded=False, cache=False)
    _open_app()


def launch(request):
    """Started by the script.novaflix tile through RunPlugin: no Kodi folder screen, no directory to end.
    title=<type:id>: End episode with no NovaFlix window open (playback/monitor.py) opens that title page."""
    _open_app(request.params.get("title"))


def _open_app(title_key=None):
    since = ui.get_window_property(_OPENING)
    if since and 0 <= time.monotonic() - float(since) < OPENS_S:
        log.info("NovaFlix is opening already")
        return
    mine = str(time.monotonic())
    ui.set_window_property(_OPENING, mine)
    try:
        from resources.lib.gui import app
        app.run(title_key)
    except Exception:
        log.exception("NovaFlix window failed")
        ui.notify("NovaFlix", ui.string(30021), error=True)
    finally:
        if ui.get_window_property(_OPENING) == mine:
            ui.clear_window_property(_OPENING)


def open_settings(request):
    ui.open_settings()
