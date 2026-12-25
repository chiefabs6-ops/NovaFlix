# plugin.video.novaflix/resources/lib/gui/dialogs.py
"""Styled popups (M12) with the same contracts as the Kodi dialogs they replace:
confirm -> bool (None: Back), pick_source/menu -> index or -1, Progress -> cancelled/update/wait/close."""

import json

import xbmc
import xbmcgui

from resources.lib.gui import cards, fill, ids, items
from resources.lib.kodi import ui


def _path():
    return ui.addon().getAddonInfo("path")


class _Modal(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.result = None

    def onAction(self, action):
        if action.getId() in ids.ACTION_BACK:
            ui.hold_back(ui.AFTER_POPUP_S)
            self.close()


class _ConfirmWindow(_Modal):
    def onInit(self):
        self.setFocusId(ids.CONFIRM_YES)

    def onClick(self, control_id):
        if control_id in (ids.CONFIRM_YES, ids.CONFIRM_NO):
            self.result = control_id == ids.CONFIRM_YES
            self.close()


def confirm(heading, message, yes=None, no=None, note=""):
    """True, False, or None for Back (no answer given). yes / no labels default to Yes and No; note is a smaller
    grey line under the message."""
    window = _ConfirmWindow("novaflix-confirm.xml", _path(), "Default", "1080i")
    window.setProperty("heading", heading)
    window.setProperty("message", message)
    window.setProperty("note", note or "")
    window.setProperty("yes", yes or ui.string(30252))
    window.setProperty("no", no or ui.string(30253))
    window.setProperty("single", "")
    window.doModal()
    return window.result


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


class _SourcesWindow(_Modal):
    """Board 3: the language and quality tabs (one chip list each), the best pick, then the other rows with a
    heading on each quality group. The rows are one list of equal rows: Kodi chooses a list's row layout
    without looking at the row, so the tabs and the best pick are controls of their own. Returns the index of
    the row chosen in the rows the caller gave (a tab: its row, with the chip in novaflix.source_chip)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.tab_rows = {}     # chip list id -> (row index, [chip labels], open chip)
        self.best = None       # (row index, ListItem)
        self.entries = []      # ListItems of the list
        self.rows_of = []      # list position -> row index, or None for a heading
        self.focus_row = None
        self.behind = None     # the finding-sources window this list replaces

    def onInit(self):
        behind, self.behind = self.behind, None
        if behind is not None:
            behind.close()
            if behind.pressed_cancel:  # pressed while this list was loading
                self.close()
                return
        for control_id, (_, chips, open_at) in self.tab_rows.items():
            control = self.getControl(control_id)
            control.reset()
            labels = []
            for n, chip in enumerate(chips):
                item = xbmcgui.ListItem(label=chip, offscreen=True)
                item.setProperty("open", "true" if n == open_at else "")
                labels.append(item)
            control.addItems(labels)
            control.selectItem(open_at)
        if self.best is not None:
            control = self.getControl(ids.SOURCES_BEST)
            control.reset()
            control.addItems([self.best[1]])
        control = self.getControl(ids.SOURCES_LIST)
        control.reset()
        control.addItems(self.entries)
        if self.focus_row is not None and self.focus_row in self.rows_of:
            control.selectItem(self.rows_of.index(self.focus_row))
        elif self.rows_of and self.rows_of[0] is None and len(self.rows_of) > 1:
            control.selectItem(1)
        if self.best is not None and (self.focus_row is None or self.focus_row == self.best[0]):
            self.setFocusId(ids.SOURCES_BEST)
        elif self.entries:
            self.setFocusId(ids.SOURCES_LIST)
        elif self.tab_rows:
            self.setFocusId(next(iter(self.tab_rows)))

    def onAction(self, action):
        action_id = action.getId()
        if action_id in ids.ACTION_MOVES and self.getFocusId() == ids.SOURCES_LIST:
            # a heading is not a row to stop on (nothing on it shows the focus): step over it the way the press was going
            control = self.getControl(ids.SOURCES_LIST)
            position = control.getSelectedPosition()
            if 0 <= position < len(self.rows_of) and self.rows_of[position] is None:
                up = action_id in (ids.ACTION_MOVE_UP, ids.ACTION_PAGE_UP)
                control.selectItem(position - 1 if up and position else position + 1)  # a heading has a row under it
                if up and not position:  # the first heading: on to what is above the list, else back to the first row
                    above = ([ids.SOURCES_BEST] if self.best is not None else []) + [
                        c for c in (ids.SOURCES_QUALITY, ids.SOURCES_LANGUAGES) if c in self.tab_rows]
                    if above:
                        self.setFocusId(above[0])
            return
        super().onAction(action)

    def onClick(self, control_id):
        if control_id in self.tab_rows:
            row, _, _ = self.tab_rows[control_id]
            ui.set_window_property("novaflix.source_chip", str(self.getControl(control_id).getSelectedPosition()))
            self.result = row
        elif control_id == ids.SOURCES_BEST and self.best is not None:
            self.result = self.best[0]
        elif control_id == ids.SOURCES_LIST:
            position = self.getControl(ids.SOURCES_LIST).getSelectedPosition()
            if not 0 <= position < len(self.rows_of) or self.rows_of[position] is None:
                return  # a heading
            self.result = self.rows_of[position]
        else:
            return
        self.close()


class _MenuWindow(_ListWindow):
    list_id = ids.MENU_LIST


def pick_source(heading, rows, focus=0, extras=None, behind=None):
    """behind: the Progress window to close once the list is up, so no press can fall through between the two."""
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
    for prop in ("has_lang", "has_quality", "has_best", "tab_lang_title", "tab_quality_title"):
        window.setProperty(prop, "")
    for row, tab in enumerate(tabs):  # the language tabs have long counts: the wide chip list
        kind = "lang" if tab.get("wide") else "quality"
        control_id = ids.SOURCES_LANGUAGES if kind == "lang" else ids.SOURCES_QUALITY
        window.tab_rows[control_id] = (row, list(tab["chips"]), tab["open"])
        window.setProperty(f"has_{kind}", "true")
        window.setProperty(f"tab_{kind}_title", tab["title"])
    extras = list(extras or []) + [{}] * len(rows_cards)
    for row in range(len(tabs), len(rows_cards)):
        card, extra = rows_cards[row], extras[row]
        if extra.get("details"):
            card.details = extra["details"]
        card.layout = extra.get("layout", "")
        if card.layout == "best":
            card.chips = tuple(extra.get("chips", ()))
            item = items.to_listitem(card)
            item.setProperty("best_label", ui.string(30551))
            item.setProperty("ready_label", ui.string(30193))
            window.best = (row, item)
            window.setProperty("has_best", "true")
            continue
        if extra.get("heading"):
            window.entries.append(items.to_listitem(cards.Card(label=extra["heading"], kind="heading")))
            window.rows_of.append(None)
        window.entries.append(items.to_listitem(card))
        window.rows_of.append(row)
    window.focus_row = focus
    window.behind = behind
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
        self.moved = False  # an arrow key was pressed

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
        elif action.getId() in ids.ACTION_MOVES:
            self.moved = True


class Progress:
    """Same interface as ui._KodiProgress."""

    def __init__(self, heading, message, steps=False):
        self._window = _ProgressWindow("novaflix-progress.xml", _path(), "Default", "1080i")
        self._window.setProperty("heading", heading)
        self._window.setProperty("message", message)
        self._window.setProperty("cancel", ui.string(30260))
        # the title being played (views/watch.py), for the picture beside the title
        self._window.setProperty("art", ui.get_window_property("novaflix.source_art"))
        self._window.setProperty("title", ui.get_window_property("novaflix.source_title"))
        self._window.setProperty("percent", "")
        self._window.setProperty("mode", "steps" if steps else "")
        self._window.setProperty("found_label", "")
        self._window.setProperty("steps_title", ui.string(30561))
        self._steps = []
        for key in STAT_KEYS:
            self._window.setProperty(f"stat_{key}", "")
        self._window.show()
        self._monitor = xbmc.Monitor()
        self._keys()  # onInit (focus on Cancel) runs now, not after set_found() has moved the focus

    def _keys(self):
        """Kodi keeps this window's key presses in a queue and runs them only while the script waits in Kodi
        (waitForAbort, sleep, doModal). A search that waits in Python would never see Cancel."""
        self._monitor.waitForAbort(0.01)  # never 0: that waits for ever

    def heading(self, text):
        self._window.setProperty("heading", text)

    @property
    def pressed_cancel(self):
        """cancelled() without letting Kodi run the waiting key presses first."""
        return self._window.cancelled

    def cancelled(self):
        self._keys()
        return self._window.cancelled

    def found_early(self):
        """True once "Show what's found" was pressed: stop waiting, keep what was found."""
        self._keys()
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

    def set_found(self, ready, found, focus=True):
        """The "Show what's found" button: how many are ready (when known), else how many were found. focus: it takes
        the focus when it appears (not when the window is about to close)."""
        if ready:
            label = ui.string(30552) % ready
        elif found:
            label = ui.string(30553) % found
        else:
            label = ""
        first = label and not self._window.getProperty("found_label")
        self._window.setProperty("found_label", label)
        if first and focus:
            self._focus_found()  # the quick way on is the one to press

    def _focus_found(self):
        """Kodi gives focus to a button that has just appeared only after its next frame. Asked sooner it refuses, and
        nothing has the focus any more: OK then did nothing (seen in Kodi 21.3, 2026-12-25). Once the owner has moved
        the focus, or cancelled, it is not taken back."""
        w = self._window
        self._monitor.waitForAbort(0.05)
        w.moved = False
        for _ in range(5):
            w.setFocusId(ids.PROGRESS_FOUND)
            self._monitor.waitForAbort(0.1)
            if w.moved or w.cancelled or fill.focus_id(w) == ids.PROGRESS_FOUND:
                return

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
        if self._window.cancelled:
            ui.hold_back(ui.AFTER_POPUP_S)
        self._window.close()
