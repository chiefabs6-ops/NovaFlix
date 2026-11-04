# plugin.video.novaflix/resources/lib/gui/dialogs.py
"""Styled popups (M12) with the same contracts as the Kodi dialogs they replace:
confirm -> bool, pick_source/menu -> index or -1, Progress -> cancelled/update/wait/close."""

import json

import xbmc
import xbmcgui

from resources.lib.gui import cards, ids, items
from resources.lib.kodi import ui


def _path():
    return ui.addon().getAddonInfo("path")


class _Modal(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.result = None

    def onAction(self, action):
        if action.getId() in ids.ACTION_BACK:
            self.close()


class _ConfirmWindow(_Modal):
    def onInit(self):
        self.setFocusId(ids.CONFIRM_YES)

    def onClick(self, control_id):
        if control_id in (ids.CONFIRM_YES, ids.CONFIRM_NO):
            self.result = control_id == ids.CONFIRM_YES
            self.close()


def confirm(heading, message, yes=None, no=None, note=""):
    """yes / no labels default to Yes and No; note is a smaller grey line under the message."""
    window = _ConfirmWindow("novaflix-confirm.xml", _path(), "Default", "1080i")
    window.setProperty("heading", heading)
    window.setProperty("message", message)
    window.setProperty("note", note or "")
    window.setProperty("yes", yes or ui.string(30252))
    window.setProperty("no", no or ui.string(30253))
    window.setProperty("single", "")
    window.doModal()
    return bool(window.result)


def message(heading, text, note=""):
    """The confirm panel with one OK button (replaces Kodi's OK box)."""
    window = _ConfirmWindow("novaflix-confirm.xml", _path(), "Default", "1080i")
    window.setProperty("heading", heading)
    window.setProperty("message", text)
    window.setProperty("note", note or "")
    window.setProperty("yes", ui.string(30503))
    window.setProperty("no", "")
    window.setProperty("single", "true")
    window.doModal()


class _ListWindow(_Modal):
    list_id = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.entries = []
        self.focus = 0

    def onInit(self):
        control = self.getControl(self.list_id)
        control.reset()
        control.addItems(self.entries)
        if 0 < self.focus < len(self.entries):
            control.selectItem(self.focus)
        self.setFocusId(self.list_id)

    def onClick(self, control_id):
        if control_id == self.list_id:
            self.result = self.getControl(self.list_id).getSelectedPosition()
            self.close()


class _SourcesWindow(_ListWindow):
    """Tab rows (language, quality) hold one chip per tab: Left / Right move between them, OK opens one."""
    list_id = ids.SOURCES_LIST

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.tabs = []      # [{"title", "chips", "open"}] for the first rows
        self.cursor = []    # the chip each tab row's cursor is on

    def onAction(self, action):
        action_id = action.getId()
        position = self.getControl(self.list_id).getSelectedPosition()
        if action_id in (ids.ACTION_MOVE_LEFT, ids.ACTION_MOVE_RIGHT) and 0 <= position < len(self.tabs):
            step = 1 if action_id == ids.ACTION_MOVE_RIGHT else -1
            last = len(self.tabs[position]["chips"]) - 1
            self.cursor[position] = max(0, min(last, self.cursor[position] + step))
            self.entries[position].setProperty("chip_focus", str(self.cursor[position]))
            return
        super().onAction(action)

    def onClick(self, control_id):
        position = self.getControl(self.list_id).getSelectedPosition()
        if control_id == self.list_id and 0 <= position < len(self.tabs):
            ui.set_window_property("novaflix.source_chip", str(self.cursor[position]))
        super().onClick(control_id)


class _MenuWindow(_ListWindow):
    list_id = ids.MENU_LIST


def pick_source(heading, rows, focus=0, extras=None):
    window = _SourcesWindow("novaflix-sources.xml", _path(), "Default", "1080i")
    window.setProperty("heading", heading)
    # the title being played, set by views/watch.py while its source list is open
    window.setProperty("art", ui.get_window_property("novaflix.source_art"))
    window.setProperty("title", ui.get_window_property("novaflix.source_title"))
    for key in ("meta", "count", "sub"):  # header counts from views/sources.py, details from views/watch.py
        window.setProperty(key, ui.get_window_property(f"novaflix.source_{key}"))
    rows_cards = [cards.source_row(a, b, ui.string) for a, b in rows]
    try:  # the tab rows' chips, set by views/sources.py for the rows on top
        tabs = json.loads(ui.get_window_property("novaflix.source_tabs") or "[]")
    except ValueError:
        tabs = []
    tabs = tabs[:len(rows_cards)]
    for card, tab in zip(rows_cards, tabs):
        card.kind, card.label, card.chips = "tabs", tab["title"], tuple(tab["chips"])
    for card, extra in zip(rows_cards, extras or []):
        if extra.get("details"):
            card.details = extra["details"]
        card.layout, card.heading = extra.get("layout", ""), extra.get("heading", "")
        if card.layout == "best":
            card.chips = tuple(extra.get("chips", ()))
    window.entries = items.to_listitems(rows_cards)
    for item, card in zip(window.entries, rows_cards):
        if card.layout == "best":
            item.setProperty("best_label", ui.string(30551))
            item.setProperty("ready_label", ui.string(30193))
    window.tabs, window.cursor = tabs, [tab["open"] for tab in tabs]
    for item, tab in zip(window.entries, tabs):
        item.setProperty("chip_open", str(tab["open"]))
        item.setProperty("chip_focus", str(tab["open"]))
        item.setProperty("chip_wide", "true" if tab.get("wide") else "")
    window.focus = focus
    window.doModal()
    return -1 if window.result is None else window.result


def menu(heading, options):
    window = _MenuWindow("novaflix-menu.xml", _path(), "Default", "1080i")
    window.setProperty("heading", heading)
    window.entries = [xbmcgui.ListItem(label=o, offscreen=True) for o in options]
    window.doModal()
    return -1 if window.result is None else window.result


def resume_choice(position_s):
    choice = menu("", [ui.string(30250) % cards.clock(position_s), ui.string(30251)])
    return {0: True, 1: False}.get(choice)


STAT_KEYS = ("speed", "seeders", "size", "left")


class _ProgressWindow(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cancelled = False
        self.found_early = False

    def onInit(self):
        self.setFocusId(ids.PROGRESS_CANCEL)

    def onClick(self, control_id):
        if control_id == ids.PROGRESS_CANCEL:
            self.cancelled = True
        elif control_id == ids.PROGRESS_FOUND:
            self.found_early = True

    def onAction(self, action):
        if action.getId() in ids.ACTION_BACK:
            self.cancelled = True


class Progress:
    """Same interface as ui._KodiProgress."""

    def __init__(self, heading, message):
        self._window = _ProgressWindow("novaflix-progress.xml", _path(), "Default", "1080i")
        self._window.setProperty("heading", heading)
        self._window.setProperty("message", message)
        self._window.setProperty("cancel", ui.string(30260))
        # the title being played (views/watch.py), for the picture beside the title
        self._window.setProperty("art", ui.get_window_property("novaflix.source_art"))
        self._window.setProperty("title", ui.get_window_property("novaflix.source_title"))
        self._window.setProperty("percent", "")
        self._window.setProperty("mode", "")
        self._window.setProperty("found_label", "")
        self._window.setProperty("steps_title", ui.string(30561))
        self._steps = []
        for key in STAT_KEYS:
            self._window.setProperty(f"stat_{key}", "")
        self._window.show()
        self._monitor = xbmc.Monitor()

    def cancelled(self):
        return self._window.cancelled

    def found_early(self):
        """True once "Show what's found" was pressed: stop waiting, keep what was found."""
        return self._window.found_early

    def step(self, key, name, state, result):
        """Board 7: one row of the finding-sources list ("busy" or "done"); rows keep the order they came in."""
        w = self._window
        if key not in self._steps:
            self._steps.append(key)
        n = self._steps.index(key)
        w.setProperty("mode", "steps")
        w.setProperty(f"step{n}_name", name)
        w.setProperty(f"step{n}_state", state)
        w.setProperty(f"step{n}_result", result)
        w.setProperty(f"step{n}_tone", "ok" if key == "cache" and state == "done" else "")
        done = sum(1 for i in range(len(self._steps)) if w.getProperty(f"step{i}_state") == "done")
        w.getControl(ids.PROGRESS_BAR).setPercent(int(100 * done / max(len(self._steps), 1)))

    def set_found(self, ready, found):
        """The "Show what's found" button: how many are ready (when known), else how many were found."""
        if ready:
            label = ui.string(30552) % ready
        elif found:
            label = ui.string(30553) % found
        else:
            label = ""
        first = label and not self._window.getProperty("found_label")
        self._window.setProperty("found_label", label)
        if first:
            self._window.setFocusId(ids.PROGRESS_FOUND)  # the quick way on is the one to press

    def update(self, percent, message, stats=None):
        """stats: optional strings speed, seeders, size, left (a missing one hides)."""
        percent = max(0, min(int(percent), 100))
        self._window.getControl(ids.PROGRESS_BAR).setPercent(percent)
        self._window.setProperty("message", message)
        self._window.setProperty("percent", f"{percent}%")
        for key in STAT_KEYS:
            self._window.setProperty(f"stat_{key}", (stats or {}).get(key) or "")

    def wait(self, seconds):
        for _ in range(int(seconds * 4)):
            if self._window.cancelled or self._monitor.waitForAbort(0.25):
                return True
        return self._window.cancelled

    def close(self):
        self._window.close()
