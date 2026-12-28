"""NovaFlix opens (planning/decisions.md DEC-074): the logo plays over Home once per Kodi run, only with Animations on Full."""

import os
import xml.etree.ElementTree as ET

import pytest
import xbmcaddon
import xbmcgui

from resources.lib.gui import app as app_mod, ids, intro, lists, loader

XML = os.path.join(os.path.dirname(__file__), "..", "plugin.video.novaflix", "resources", "skins", "Default", "1080i",
                   "novaflix-app.xml")
BACK = 92


@pytest.fixture
def started(monkeypatch):
    """app_mod.run() as Kodi runs it; returns what the window's intro property said when it opened."""
    monkeypatch.setattr(lists, "home_row", lambda key: lists.Page(key, []))
    monkeypatch.setattr(app_mod, "Loader", lambda: loader.Loader(spawn=loader.inline))
    monkeypatch.setattr(app_mod.App, "run", lambda self, action: None)  # no title page

    def run(title_key=None):
        seen = []
        xbmcgui.modal_scripts.append(lambda w: seen.append((w.getProperty(intro.PROPERTY), w.getProperty("motion"))))
        app_mod.run(title_key)
        return seen[0]
    return run


def test_it_plays_the_first_time_only(started):
    assert started() == ("play", "full")
    assert started() == ("", "full")


def test_not_with_calm(started):
    xbmcaddon.settings["animations"] = 1
    assert started() == ("", "")


def test_not_when_started_for_one_title(started):
    assert started("tv:1396")[0] == ""
    assert started()[0] == ""  # NovaFlix has been opened already


def open_app(monkeypatch):
    monkeypatch.setattr(lists, "home_row", lambda key: lists.Page(key, []))
    window = app_mod.AppWindow("novaflix-app.xml", "", "Default", "1080i")
    window.app = app_mod.App(window, loader.Loader(spawn=loader.inline))
    intro.prepare(window)
    assert window.getProperty(intro.PROPERTY) == "cover"
    window.onInit()
    assert window.getProperty(intro.PROPERTY) == "play"  # loading Home does not end it
    return window


def test_a_key_press_ends_it_and_still_does_its_job(monkeypatch):
    window = open_app(monkeypatch)
    window.onAction(xbmcgui.Action(BACK))
    assert window.getProperty(intro.PROPERTY) == "" and window.closed


def test_a_click_ends_it(monkeypatch):
    window = open_app(monkeypatch)
    window.onClick(ids.HERO_DOTS)
    assert window.getProperty(intro.PROPERTY) == ""


def test_a_moving_pointer_does_not_end_it(monkeypatch):
    window = open_app(monkeypatch)
    window.onAction(xbmcgui.Action(intro.MOUSE_MOVE))
    assert window.getProperty(intro.PROPERTY) == "play"


def test_coming_back_to_the_window_does_not_play_it_again(monkeypatch):
    window = open_app(monkeypatch)
    window.onInit()
    assert window.getProperty(intro.PROPERTY) == ""


def controls():
    return list(ET.parse(XML).getroot().find("controls"))


def cover():
    return controls()[-1]


PLAYS = "String.IsEqual(Window.Property(intro),play)"


def effects(control):
    """(effect, the animation around it) of every animation in the control."""
    return [(e, a) for a in control.iter("animation") for e in a.findall("effect")]


def ends(effect):
    return int(effect.get("time")) + int(effect.get("delay", "0"))


def test_the_cover_is_last_and_has_nothing_that_can_take_focus():
    assert cover().findtext("visible") == "!String.IsEmpty(Window.Property(intro))"
    assert {c.get("type") for c in cover().iter("control")} == {"group", "image"}
    assert not any(c.get("id") for c in cover().iter("control"))


def test_the_cover_is_there_from_the_first_picture_and_gone_by_itself():
    """Kodi hides a control until the delay of its WindowOpen animation is over (seen on the PC, 2026-12-24: the cover came
    when it should have gone), so these wait for the property instead."""
    found = effects(cover())
    assert found and all(a.get("type") == "Conditional" and a.get("condition") == PLAYS and ends(e) <= 1500 for e, a in found)
    [out] = cover().findall("animation")
    assert out.find("effect").get("end") == "0"
    # ended early, everything is at its own place at once: Kodi would play the motion back otherwise
    assert all(a.get("reversible") == "false" for _, a in found)


def test_the_logo_waits_for_its_motion():
    [around] = [g for g in cover().iter("control") if g.findtext("visible") == PLAYS]
    assert "av-logo.png" in [t.text for t in around.iter("texture")]


def test_home_only_moves_while_the_intro_plays():
    """Its rise is a slide in groups of its own, one after the other; nothing else of Home knows about the intro."""
    rises = []
    for top in controls()[:-1]:
        for effect, animation in effects(top):
            if "Property(intro)" in (animation.get("condition") or ""):
                assert animation.get("condition") == PLAYS and effect.get("type") == "slide"
                assert effect.get("end") == "0,0" and ends(effect) <= 1500
                rises.append(int(effect.get("delay")))
    assert len(rises) == 5 and [b - a for a, b in zip(rises, rises[1:])] == [80] * 4


def test_the_window_does_not_fade_in_under_the_logo():
    """A window that fades in is see-through as a whole: Home shone through the cover (seen in Kodi, 2026-12-27)."""
    [opens] = [a for a in ET.parse(XML).getroot().findall("animation") if a.text == "WindowOpen"]
    assert opens.get("condition") == "String.IsEmpty(Window.Property(intro))"
