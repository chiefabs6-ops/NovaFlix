"""Thin wrappers over xbmcgui/xbmcplugin/xbmcaddon used by views."""

import contextlib
import time

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin


def addon():
    return xbmcaddon.Addon()


def string(string_id):
    return addon().getLocalizedString(string_id)


def _default_art():
    return {"icon": addon().getAddonInfo("icon"), "fanart": addon().getAddonInfo("fanart")}


def setting(key):
    return addon().getSettingString(key).strip()


def _context(item, context):
    """context: [(label, url)] run in the background, or [(label, url, builtin)] with
    builtin "PlayMedia" (play/resolve the URL) or "Container.Update" (open it as a list)."""
    if context:
        item.addContextMenuItems([(entry[0], f"{entry[2] if len(entry) > 2 else 'RunPlugin'}({entry[1]})")
                                  for entry in context])


def add_item(handle, label, url, is_folder=True, art=None, context=None):
    item = xbmcgui.ListItem(label=label, offscreen=True)
    art = {k: v for k, v in (art or {}).items() if v}
    item.setArt(art or _default_art())
    _context(item, context)
    xbmcplugin.addDirectoryItem(handle, url, item, isFolder=is_folder)


def add_video_item(handle, url, label, info, art, is_folder, playable=False, context=None):
    """info maps an InfoTagVideo setter name (without "set") to a value; empty values are skipped."""
    item = xbmcgui.ListItem(label=label, offscreen=True)
    tag = item.getVideoInfoTag()
    for name, value in info.items():
        if value is None or value == [] or value == "":
            continue
        if name == "Rating":
            tag.setRating(float(value))
        elif name == "ResumePoint":
            tag.setResumePoint(*value)  # (position s, total s)
        else:
            getattr(tag, "set" + name)(value)
    art = {k: v for k, v in art.items() if v}
    item.setArt(art or _default_art())
    if not is_folder:
        item.setProperty("IsPlayable", "true" if playable else "false")
    _context(item, context)
    xbmcplugin.addDirectoryItem(handle, url, item, isFolder=is_folder)


def set_content(handle, content):
    xbmcplugin.setContent(handle, content)


def end_directory(handle, succeeded=True, cache=True):
    if succeeded:
        # Keep the order we built; Kodi labels it "Default" (SORT_METHOD_NONE would show "Date").
        # "%L" shows our label (with badges) instead of the info-tag title.
        xbmcplugin.addSortMethod(handle, xbmcplugin.SORT_METHOD_UNSORTED, labelMask="%L", label2Mask="%D")
    # Failed listings must not be cached, or Kodi keeps showing the error state.
    xbmcplugin.endOfDirectory(handle, succeeded=succeeded, updateListing=False, cacheToDisc=cache and succeeded)


def notify(heading, message, error=False):
    icon = xbmcgui.NOTIFICATION_ERROR if error else xbmcgui.NOTIFICATION_INFO
    xbmcgui.Dialog().notification(heading, message, icon)


def styled():
    """M12: NovaFlix's own screens and popups (setting "NovaFlix look")."""
    return addon().getSettingBool("novaflix_look")


def confirm(heading, message, yes=None, no=None, note=""):
    """True (Yes), False (No) or None (Back: no answer). yes / no: button labels (default Yes / No); note: a
    smaller line under the message."""
    window_opens()
    if styled():
        from resources.lib.gui import dialogs
        return dialogs.confirm(heading, message, yes, no, note)
    text = f"{message}[CR][CR]{note}" if note else message
    # Kodi's yesno box; this call also tells Back (-1) from No. Without a third label there is no third button.
    answer = xbmcgui.Dialog().yesnocustom(heading, text, "", nolabel=no or "", yeslabel=yes or "")
    return {1: True, 0: False}.get(answer)


def ok(heading, message):
    window_opens()
    if styled():
        from resources.lib.gui import dialogs
        dialogs.message(heading, message)
        return
    xbmcgui.Dialog().ok(heading, message)


def select(heading, options):
    """Index of the chosen option, or -1 if cancelled."""
    window_opens()
    if styled():
        from resources.lib.gui import dialogs
        return dialogs.menu(heading, options)
    return xbmcgui.Dialog().select(heading, options)


def menu(heading, options):
    """One-line choice; NovaFlix's own popup with the NovaFlix look. Index of the choice, or -1."""
    window_opens()
    if styled():
        from resources.lib.gui import dialogs
        return dialogs.menu(heading, options)
    return select(heading, options)


def select_details(heading, rows, focus=0, extras=None, behind=None):
    """Two-line select dialog (DEC-021). rows: [(line1, line2)]; focus: the row selected first.
    extras: per row, what NovaFlix's own source list draws beyond the two lines (best pick, group headings).
    behind: the Progress window still open; it closes once the list is up. Returns index or -1."""
    window_opens()
    if styled():
        from resources.lib.gui import dialogs
        return dialogs.pick_source(heading, rows, focus, extras, behind)
    if behind is not None:
        behind.close()
    items = []
    for line1, line2 in rows:
        item = xbmcgui.ListItem(label=line1, label2=line2, offscreen=True)
        items.append(item)
    return xbmcgui.Dialog().select(heading, items, preselect=focus, useDetails=True)


class _KodiProgress:
    """Cancellable progress dialog for slow work such as source discovery."""

    def __init__(self, heading, message):
        self._dialog = xbmcgui.DialogProgress()
        self._dialog.create(heading, message)
        self._monitor = xbmc.Monitor()

    def cancelled(self):
        return self._dialog.iscanceled()

    @property
    def pressed_cancel(self):
        return self._dialog.iscanceled()

    def heading(self, text):
        pass  # Kodi's dialog keeps the heading it was opened with

    def found_early(self):
        return False

    def step(self, key, name, state, result):
        """The Kodi dialog shows the step being worked on as its message."""
        self._dialog.update(0, f"{name} · {result}")

    def set_found(self, ready, found, focus=True):
        pass

    def update(self, percent, message, stats=None):
        if stats:
            message = " · ".join([message] + [stats[k] for k in ("speed", "seeders", "left") if stats.get(k)])
        self._dialog.update(max(0, min(int(percent), 100)), message)

    def wait(self, seconds):
        """Sleep in short steps; True if the owner cancelled or Kodi is closing."""
        for _ in range(int(seconds * 4)):
            if self._dialog.iscanceled() or self._monitor.waitForAbort(0.25):
                return True
        return self._dialog.iscanceled()

    def close(self):
        self._dialog.close()


def Progress(heading, message, steps=False):  # noqa: N802 - keeps the old class-style call sites
    """steps: the finding-sources look from the start (NovaFlix look only)."""
    if styled():
        from resources.lib.gui import dialogs
        progress = dialogs.Progress(heading, message, steps)
    else:
        progress = _KodiProgress(heading, message)
    window_opens()
    return progress


@contextlib.contextmanager
def spinner():
    """Kodi's busy spinner while a slow call runs with no window of ours open: without it nothing is seen to happen."""
    xbmc.executebuiltin("ActivateWindow(busydialognocancel)")
    try:
        yield
    finally:
        xbmc.executebuiltin("Dialog.Close(busydialognocancel)")


def keyboard(heading):
    window_opens()
    return (xbmcgui.Dialog().input(heading) or "").strip()


def refresh():
    xbmc.executebuiltin("Container.Refresh")


def container_update(url):
    xbmc.executebuiltin(f"Container.Update({url})")


# -- playing ----------------------------------------------------------------------------------------------------------
#
# Kodi's whole screen waits for a plugin call it has to resolve (PlayMedia, a playable list item), and a Back in that
# time makes it kill the script. Every NovaFlix popup needs that same screen, so both freeze (sister add-on, owner,
# 2026-12-24: Back quickly after Play; DEC-068). So Kodi never waits for NovaFlix: its own windows start a play route
# with run_plugin, a call from one of Kodi's lists is answered at once (begin_play_route), and the finished stream is
# played through a last short call (play, then views/play.py ready) that opens no window and asks no service.

_BUSY = "novaflix.busy"           # window property: since when a play route is starting behind the spinner
_ROUTE = "novaflix.play_route"    # window property: when the last play route began, while one runs
STARTING_S = 20                   # a route that shows nothing for this long is not coming any more
ONE_ROUTE_S = 4
CANCEL_SEEN_S = 0.3               # a Back that crossed Kodi's answer shows up within this (a few slow frames)


def _since(key):
    """Seconds since the time in this window property (time.monotonic, the same clock in every script), or None."""
    try:
        passed = time.monotonic() - float(get_window_property(key) or "nan")
    except ValueError:
        return None
    return passed if passed >= 0 else None


def is_starting():
    passed = _since(_BUSY)
    return passed is not None and passed < STARTING_S


def _start_spinner():
    set_window_property(_BUSY, str(time.monotonic()))
    xbmc.executebuiltin("ActivateWindow(busydialognocancel)")


def run_plugin(url):
    """Start one of NovaFlix's play routes, behind a spinner until its first window opens. Pressed again before that,
    nothing happens: Back closes Kodi's spinner, but the route goes on."""
    if is_starting():
        return
    _start_spinner()
    xbmc.executebuiltin(f"RunPlugin({url})")


def window_opens():
    """A window of the route is (about to be) up, or the route is over: the spinner goes."""
    if get_window_property(_BUSY):
        clear_window_property(_BUSY)
        hold_back(AFTER_POPUP_S)
        xbmc.executebuiltin("Dialog.Close(busydialognocancel)")


def end_lost_spinner():
    """For the service's tick: a route that never got as far as window_opens()."""
    if get_window_property(_BUSY) and not is_starting():
        window_opens()


def begin_play_route(request, stopped=None):
    """False when another play route has just begun: a second press, or Kodi's "Play from here", which goes on to the
    next item as soon as one is answered. A call from one of Kodi's lists is answered here, at once, so that Kodi does
    not wait: the stream comes through play(). False too when Back came before that answer: Kodi is stopping this script
    (stopped, its Monitor) and waits for it, so it must end without opening a window."""
    passed = _since(_ROUTE)
    set_window_property(_ROUTE, str(time.monotonic()))
    first = passed is None or passed >= ONE_ROUTE_S
    if request.handle >= 0:
        if first:
            _start_spinner()
        resolve_failed(request.handle)
        request.handle = -1
        if stopped is not None and stopped.waitForAbort(CANCEL_SEEN_S):
            if first:            # else the mark and the spinner belong to the route that is running
                end_play_route()
            return False
    return first


def end_play_route():
    window_opens()
    clear_window_property(_ROUTE)


def play(url, info, art, plugin_url, kodi_resumes=False, announced=None):
    """Play the stream. plugin_url: the NovaFlix address Kodi saves its own notes under. kodi_resumes: start where those
    notes say (its own list asked "Resume from ..."), for a file NovaFlix keeps no position of. announced: what the service
    was told about it; its number goes into the address, so the service knows whose video plays (playback/monitor.py), and
    handover.call_off can name it."""
    from resources.lib import router
    from resources.lib.kodi import handover
    key = handover.put({"url": url, "info": info, "art": art, "announced": announced})
    item = xbmcgui.ListItem(offscreen=True)
    item.setProperty("original_listitem_url", plugin_url)
    if kodi_resumes:
        item.setProperty("StartOffset", "-0.001")   # -1 ms: Kodi's own STARTOFFSET_RESUME
    window_opens()
    hold_back(OPENING_S)
    xbmc.Player().play(router.build_url("play/ready", key=key, start=handover.start_of(announced) or None), item)


def resolve(handle, url, info, art):
    """Hand the stream to Kodi for a playable plugin item."""
    item = xbmcgui.ListItem(path=url, offscreen=True)
    tag = item.getVideoInfoTag()
    for name, value in info.items():
        if value not in (None, "", []):
            getattr(tag, "set" + name)(value)
    item.setArt({k: v for k, v in art.items() if v})
    xbmcplugin.setResolvedUrl(handle, True, item)


def resolve_failed(handle):
    if handle >= 0:
        xbmcplugin.setResolvedUrl(handle, False, xbmcgui.ListItem(offscreen=True))


_SAVED = "novaflix.saved"           # window property: when the service last saved what was watched


def say_saved():
    """The service has saved a video that is over: the open NovaFlix pages read it again."""
    set_window_property(_SAVED, str(time.monotonic()))


def last_saved():
    return get_window_property(_SAVED)


_BACK_HELD = "novaflix.back_held"   # window property: until when (time.monotonic, the same clock in every script)
AFTER_POPUP_S = 0.6                 # Back closed a popup
OPENING_S = 2.0                     # a stream was given to the player


def hold_back(seconds):
    """For this long, Back is not for the page under a popup or an opening video: pressed twice quickly, the second
    one was meant for the popup too (on Home it would close NovaFlix). Never shortens a longer hold."""
    set_window_property(_BACK_HELD, str(time.monotonic() + max(seconds, _held_for())))


def _held_for():
    try:
        left = float(get_window_property(_BACK_HELD) or 0) - time.monotonic()
    except ValueError:
        return 0
    return left if 0 < left <= OPENING_S else 0


def left_a_video():
    """A page is back on screen (its onInit). With the video still there the owner has just pressed Back in it, and the
    service stops it in a moment: a second quick Back is not for the page (on Home it closed NovaFlix)."""
    if xbmc.getCondVisibility("Player.HasVideo"):
        hold_back(AFTER_POPUP_S)


def back_is_held():
    return is_starting() or _held_for() > 0


def set_window_property(key, value):
    xbmcgui.Window(10000).setProperty(key, value)


def get_window_property(key):
    return xbmcgui.Window(10000).getProperty(key)


def clear_window_property(key):
    xbmcgui.Window(10000).clearProperty(key)


def open_settings():
    addon().openSettings()
