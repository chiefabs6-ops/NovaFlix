"""Up next rises, and grows (gui/upnext.py, novaflix-upnext.xml; planning/decisions.md DEC-074): when it opens, every way it goes,
what it looks like."""

import os
import xml.etree.ElementTree as ET

import pytest
import xbmc
import xbmcaddon
import xbmcgui

from resources.lib.gui import upnext
from resources.lib.kodi import ui
from resources.lib.playback import monitor as monitor_mod
from test_player_monitor import NEXT_URL, mon, up_next  # noqa: F401 (fixture)

LAYOUTS = os.path.join(os.path.dirname(__file__), "..", "plugin.video.novaflix", "resources", "skins", "Default", "1080i")
ART = "https://img/4.jpg"
BACK, LEFT = xbmcgui.Action(92), xbmcgui.Action(1)
BUSY = "ActivateWindow(busydialognocancel)"
GONE = "Dialog.Close(busydialognocancel,true)"
SPINNER_UP = "Window.IsActive(busydialognocancel)"


@pytest.fixture(autouse=True)
def look(monkeypatch):
    xbmcaddon.settings.update(novaflix_look=True, animations=0)
    monkeypatch.setattr(xbmc.Monitor, "waits_before_abort", 10 ** 6)
    monkeypatch.setattr(monitor_mod.PlaybackMonitor, "_background", lambda self, target, *args: None)


class Kodi:
    """The picture's own thread, run when the test says so; script[n] runs at its n-th wait (every 0.05 s)."""

    def __init__(self, monkeypatch):
        self.now, self.waits, self.script, self.targets = 100.0, 0, {}, []
        outer = self
        monkeypatch.setattr(upnext, "_spawn", self.targets.append)
        monkeypatch.setattr(upnext, "_clock", lambda: outer.now)

        def wait(monitor, seconds=0):
            outer.now += seconds
            outer.waits += 1
            assert outer.waits < 1000, "the picture never went"
            step = outer.script.get(outer.waits)
            return bool(step and step(outer))
        monkeypatch.setattr(xbmc.Monitor, "waitForAbort", wait)

    def run(self, **script):
        """script: at{n}=step."""
        self.script = {int(key[2:]): step for key, step in script.items()}
        began = self.now
        [target] = self.targets
        target()
        return self.now - began


@pytest.fixture
def kodi(monkeypatch):
    return Kodi(monkeypatch)


@pytest.fixture
def offered(mon, monkeypatch):
    """The service with the Up next card over S1 E7: S2 E1 is next."""
    def offer(art=ART, title="Title 1"):
        monkeypatch.setattr(monitor_mod, "_saved_episode", lambda *a: {"art": art or "", "title": title or "", "plot": ""})
        up_next(mon)
        return mon
    return offer


def card():
    return next(d for d in xbmcgui.xml_dialogs if d.xml_file == "novaflix-prompt.xml")


def grown():
    return [d for d in xbmcgui.xml_dialogs if d.xml_file == "novaflix-upnext.xml"]


def window():
    [shown] = grown()
    return shown


def play():
    card().onClick(9000)


def stopped(mon):
    """The next tick of the service after the video closed: the play route starts."""
    def step(kodi):
        mon.onPlayBackStopped()
        mon.tick(1)
    return step


def first_window(kodi):
    ui.window_opens()


def spinner_up(kodi):
    xbmc.cond_visibility[SPINNER_UP] = True


def back(kodi):
    window().onAction(BACK)


def test_play_grows_the_picture_until_the_route_has_a_window(kodi, offered):
    mon = offered()
    play()
    assert xbmc.Player.stops == 1 and not grown()          # the service did not wait: its own thread opens it
    seen = []
    kodi.run(at1=stopped(mon), at3=spinner_up, at5=lambda k: seen.append((window().shown, window().closed)),
             at8=first_window)
    assert seen == [(True, False)] and window().closed
    assert window().properties == {"art": ART, "episode": "S2 E1", "title": "Title 1"}
    assert xbmc.builtins_executed.count(NEXT_URL) == 1
    assert GONE in xbmc.builtins_executed                  # Kodi's spinner would lie on top and keep Back
    assert xbmc.builtins_executed.count(BUSY) == 1         # and nothing brings it back


def test_the_countdown_grows_it_too_and_only_once(kodi, offered):
    mon = offered()
    for now in range(1, monitor_mod.UPNEXT_SHOW_S + 1):
        mon.tick(now)
    assert card().closed and len(kodi.targets) == 1
    play()                                                  # a late second press
    mon._begin_transition("choose", mon.session, NEXT_URL, done=True, grow=(ART, "S2 E1", "Title 1"))
    assert len(kodi.targets) == 1
    kodi.run(at1=stopped(mon), at3=first_window)
    assert len(grown()) == 1 and window().closed


def test_a_file_that_ends_before_the_countdown_grows_it_too(kodi, offered):
    mon = offered()
    xbmc.Player.playing = False
    mon.onPlayBackEnded()
    kodi.run(at1=lambda k: mon.tick(1), at3=first_window)
    assert window().closed and xbmc.builtins_executed.count(NEXT_URL) == 1


def test_an_episode_from_the_polish_tab_grows_too_and_stays_polish(kodi, offered):
    mon = offered()
    mon.session.audio = "pl"
    monitor_mod.PlaybackMonitor._close_prompts(mon)
    mon._offer_next(mon.session, (2, 1), 0)
    [polish] = [d for d in xbmcgui.xml_dialogs if d.xml_file == "novaflix-prompt.xml"][1:]
    polish.onClick(9000)
    kodi.run(at1=stopped(mon), at3=first_window)
    [ran] = [b for b in xbmc.builtins_executed if b.startswith("RunPlugin(")]
    assert "lang=pl" in ran and window().closed


def test_back_closes_it_at_once_and_changes_nothing_else(kodi, offered):
    mon = offered()
    play()
    kodi.run(at1=stopped(mon), at2=spinner_up, at3=lambda k: window().onAction(LEFT), at4=back)
    assert window().closed and kodi.waits == 4
    assert ui.back_is_held()                                # a second quick Back is not for the page
    assert ui.is_starting() and xbmc.builtins_executed[-1] == BUSY     # the route goes on, behind its spinner
    assert xbmc.Player.stops == 1


def test_back_before_the_video_closed_leaves_the_route_to_start(kodi, offered):
    mon = offered()
    play()
    kodi.run(at1=back)
    stopped(mon)(kodi)
    assert window().closed and BUSY in xbmc.builtins_executed and NEXT_URL in xbmc.builtins_executed
    assert len(grown()) == 1


def test_eight_seconds_after_play_it_is_gone(kodi, offered):
    mon = offered()
    play()
    took = kodi.run(at1=stopped(mon), at2=spinner_up)
    assert upnext.LONGEST_S <= took < upnext.LONGEST_S + 0.1 and window().closed
    assert xbmc.builtins_executed[-1] == BUSY               # still getting ready: the spinner is back


def test_a_route_that_ends_as_the_spinner_comes_back_leaves_none(kodi, offered, monkeypatch):
    mon = offered()
    play()
    real = xbmc.executebuiltin

    def late(command, wait=False):
        real(command, wait)
        if command == BUSY and kodi.waits > 2:
            ui.clear_window_property(ui._BUSY)
    monkeypatch.setattr(xbmc, "executebuiltin", late)
    kodi.run(at1=stopped(mon), at2=spinner_up, at4=back)
    assert xbmc.builtins_executed[-2:] == [BUSY, "Dialog.Close(busydialognocancel)"]


@pytest.mark.parametrize("end", [ui.window_opens, ui.end_play_route])
def test_a_route_that_ends_or_fails_takes_it_down(kodi, offered, end):
    mon = offered()
    play()
    kodi.run(at1=stopped(mon), at3=lambda k: end())
    assert window().closed and kodi.waits == 3


def test_a_video_that_does_not_stop_is_not_covered(kodi, offered, monkeypatch):
    monkeypatch.setattr(xbmc.Player, "stop_closes", False)
    mon = offered()
    play()
    took = kodi.run()
    assert upnext.STOP_SEEN_S <= took < upnext.STOP_SEEN_S + 0.1 and window().closed
    assert BUSY not in xbmc.builtins_executed
    assert mon._transition is not None                      # the transition itself goes on as before


def test_the_transition_giving_up_takes_it_down(kodi, offered, monkeypatch):
    monkeypatch.setattr(xbmc.Player, "stop_closes", False)
    mon = offered()
    play()

    def give_up(k):
        mon.tick(1)
        mon.tick(2 + monitor_mod.STOP_WAIT_S)
    kodi.run(at2=give_up)
    assert window().closed and kodi.waits == 2 and mon._transition is None


def test_kodi_closing_takes_it_down(kodi, offered):
    mon = offered()
    play()
    kodi.run(at1=stopped(mon), at2=spinner_up, at3=lambda k: True)
    assert window().closed and kodi.waits == 3
    assert xbmc.builtins_executed[-1] == GONE               # no new spinner while Kodi shuts down


def test_a_window_that_cannot_open_is_only_logged(kodi, offered, monkeypatch):
    offered()
    play()
    monkeypatch.setattr(xbmcgui.WindowXMLDialog, "show", lambda self: (_ for _ in ()).throw(RuntimeError("no skin")))
    kodi.run()
    assert window().closed and any("Up next picture failed" in m for _, m in xbmc.log_records)


@pytest.mark.parametrize("setting,value,art", [("animations", 1, ART), ("novaflix_look", False, ART),
                                               ("animations", 0, None)])
def test_nothing_grows_with_calm_kodis_look_or_no_picture(kodi, offered, setting, value, art):
    xbmcaddon.settings[setting] = value
    mon = offered(art=art)
    play()
    stopped(mon)(kodi)
    assert kodi.targets == [] and NEXT_URL in xbmc.builtins_executed


def test_cancel_and_any_other_key_do_not_grow(kodi, offered):
    mon = offered()
    card().onClick(9001)
    mon.tick(monitor_mod.UPNEXT_SHOW_S + 5)
    assert kodi.targets == [] and xbmc.Player.stops == 0


def test_no_title_shows_the_number_alone(kodi, offered):
    mon = offered(title=None)
    play()
    kodi.run(at1=stopped(mon), at2=first_window)
    assert window().properties["title"] == "" and window().properties["episode"] == "S2 E1"


# -- the layout --------------------------------------------------------------------------------------

def layout(name):
    return ET.parse(os.path.join(LAYOUTS, name)).getroot()


def test_nothing_takes_focus():
    root = layout("novaflix-upnext.xml")
    assert {c.get("type") for c in root.iter("control")} == {"group", "image", "label"}
    assert root.find("defaultcontrol") is None


def test_the_picture_starts_on_the_cards_and_ends_on_the_whole_screen():
    zoomed = next(g for g in layout("novaflix-upnext.xml").iter("control") if g.get("type") == "group")
    zoom = zoomed.find("animation/effect")
    assert (zoom.get("type"), zoom.get("end"), zoom.get("time")) == ("zoom", "100", "450")
    scale, (cx, cy) = float(zoom.get("start")) / 100, map(float, zoom.get("center").split(","))
    start = [cx * (1 - scale), cy * (1 - scale), 1920 * scale, 1080 * scale]

    card_root = layout("novaflix-prompt.xml")
    parents = {child: parent for parent in card_root.iter() for child in parent}
    still = next(c for c in card_root.iter("control") if c.findtext("texture") == "$INFO[Window.Property(art)]")
    place, control = [0, 0], still
    while control.tag == "control":
        place = [place[0] + int(control.findtext("left", "0")), place[1] + int(control.findtext("top", "0"))]
        control = parents[control]
        control = control if control.tag == "control" else parents[control]
    wanted = place + [int(still.findtext("width")), int(still.findtext("height"))]
    assert start == pytest.approx(wanted, abs=1)


# -- the buttons over the video move in (owner, 2026-12-27: idea 4) -----------------------------------

@pytest.mark.parametrize("setting,expected", [(0, "full"), (1, "")])
def test_the_prompt_knows_the_setting_before_it_opens(monkeypatch, setting, expected):
    from resources.lib.kodi import prompt
    xbmcaddon.settings["animations"] = setting
    seen = []
    monkeypatch.setattr(prompt._PromptWindow, "show", lambda self: seen.append(self.getProperty("motion")), raising=False)
    prompt.Prompt("", "Skip intro", lambda: None).show()
    assert seen == [expected]


def test_up_next_rises_and_a_lone_skip_button_does_not():
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-prompt.xml")).getroot()
    opens = [(move, group) for group in root.iter("control") for move in group.findall("animation") if move.get("type") == "WindowOpen"]
    assert [[(e.get("type"), e.get("start"), int(e.get("time"))) for e in move.findall("effect")] for move, _ in opens] == [
        [("fade", "0", 200)], [("fade", "0", 200), ("slide", "0,90", 320)]]
    for move, _ in opens:   # one button only: Skip ending, at the top right
        assert move.get("condition") == "String.IsEqual(Window.Property(motion),full) + !String.IsEmpty(Window.Property(button2))"
    # it does not leave by itself: after Play now its picture grows from the very place where it stands
    assert not [a for a in root.iter("animation") if a.get("type") == "WindowClose"]
    assert {c.get("id") for c in opens[1][1].iter("control") if c.get("id")} == {"9000", "9001", "9002"}
