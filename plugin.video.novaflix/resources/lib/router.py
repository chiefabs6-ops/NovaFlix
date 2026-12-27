"""Maps plugin:// URLs to view functions.

Routes are stored as "module:function" strings and imported on demand, so
opening one menu does not import every view (keeps Fire TV startup fast).
"""

import importlib
import time
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlencode, urlsplit

from resources.lib import errors
from resources.lib.kodi import log, paths, ui
from resources.lib.net import http

PLUGIN_ID = "plugin.video.novaflix"
BASE_URL = f"plugin://{PLUGIN_ID}/"

ROUTES = {
    "": "resources.lib.views.home:root",
    "settings": "resources.lib.views.home:open_settings",
    "launch": "resources.lib.views.home:launch",
    "clear_cache": "resources.lib.views.maintenance:clear_cache",
    "watch": "resources.lib.views.watch:choose",
    "play/ready": "resources.lib.views.play:ready",       # the last step of ui.play
    "rd/cloud": "resources.lib.views.sources:cloud",      # My TorBox
    "rd/torrent": "resources.lib.views.sources:torrent",
    "rd/play": "resources.lib.views.sources:rd_play",
    "rd/add_magnet": "resources.lib.views.sources:add_magnet",
}


# Kodi waits for setResolvedUrl on these: they are answered at once (ui.begin_play_route), before anything else.
PLAYABLE = {"watch", "rd/play"}


@dataclass
class Request:
    handle: int
    path: str
    params: dict = field(default_factory=dict)
    resume: bool = False    # Kodi's own list asked "Resume from ..." and the owner said yes
    stopped: object = None  # an xbmc.Monitor made when the script began (default.py)


def build_url(path, **params):
    url = BASE_URL + path.strip("/")
    if params:
        url += "?" + urlencode({k: v for k, v in params.items() if v is not None})
    return url


def parse(argv):
    """Turn Kodi's sys.argv (url, handle, query) into a Request."""
    path = urlsplit(argv[0]).path.strip("/")
    query = argv[2][1:] if len(argv) > 2 and argv[2].startswith("?") else ""
    return Request(handle=int(argv[1]), path=path, params=dict(parse_qsl(query)),
                   resume=len(argv) > 3 and argv[3] == "resume:true")


def setup():
    """Per-call setup shared by plugin calls and the service. With
    reuselanguageinvoker the interpreter (and module state) outlives a call,
    so anything read from settings is read again here."""
    log.reset_debug_flag()
    http.configure(ca_file=paths.ca_file(), version=ui.addon().getAddonInfo("version"))


def dispatch(argv, stopped=None):
    """stopped: an xbmc.Monitor made when the script began (default.py)."""
    started = time.monotonic()
    try:
        _dispatch(argv, stopped)
    finally:
        # Path only; query strings may hold search text and never reach the log.
        log.debug(f"route /{urlsplit(argv[0]).path.strip('/')} took {int((time.monotonic() - started) * 1000)} ms")


def _dispatch(argv, stopped=None):
    setup()
    request = parse(argv)
    request.stopped = stopped
    target = ROUTES.get(request.path)
    if target is None:
        log.warning(f"unknown route: {request.path}")
        ui.end_directory(request.handle, succeeded=False)
        return
    module_name, func_name = target.split(":")
    playable = request.path in PLAYABLE
    if playable and not ui.begin_play_route(request, stopped):
        log.info("play route ends: cancelled, or another one has just begun")
        return
    try:
        getattr(importlib.import_module(module_name), func_name)(request)
    except Exception as exc:
        if playable:
            ui.window_opens()
        elif request.handle >= 0:
            ui.end_directory(request.handle, succeeded=False)
        report_error(exc, request.path or "home")
    finally:
        if playable:
            ui.end_play_route()


def report_error(exc, where):
    """DEC-035: show any error the same way, from a plugin view or an NovaFlix window.
    Call from inside an `except` block."""
    if isinstance(exc, errors.AuthError):
        # Expired/revoked login is never shown as "no results".
        log.warning(f"{where}: {exc}")
        if "TMDB" in str(exc):  # metadata/tmdb.py: key missing or rejected
            if ui.confirm("TMDB", ui.string(30440)):
                ui.open_settings()
        elif ui.confirm("TorBox", ui.string(30229)):  # API key rejected
            ui.open_settings()
    elif isinstance(exc, errors.AccountError):
        log.warning(f"{where}: {exc}")
        from resources.lib.debrid import service
        name = service.label()
        ui.ok(name, ui.string(30136) % (name, str(exc).replace(f"{name}: ", "")))
    elif isinstance(exc, errors.SchemaTooNew):
        log.warning(f"{where}: {exc}")
        ui.ok("NovaFlix", ui.string(30575))
    elif isinstance(exc, errors.RateLimited):
        log.warning(f"{where}: rate limited")
        ui.notify("NovaFlix", ui.string(30023), error=True)
    elif isinstance(exc, errors.NetworkError):
        # No answer at all: the only case that is about the internet connection.
        log.warning(f"{where}: {exc}")
        ui.notify("NovaFlix", ui.string(30022), error=True)
    elif isinstance(exc, errors.HttpError):
        # The service answered with an error (includes ServiceUnavailable); the internet works
        # (stick 2026-11-07: a TorBox 404 was shown as "check your internet connection").
        log.warning(f"{where}: {exc}")
        ui.notify("NovaFlix", ui.string(30574) % exc.status, error=True)
    else:
        # Last-resort guard: log redacted traceback, tell the user, never hang Kodi.
        log.exception(f"{where} failed")
        ui.notify("NovaFlix", ui.string(30021), error=True)
