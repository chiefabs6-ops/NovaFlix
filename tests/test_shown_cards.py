"""A card on the screen is only changed through wave.shown_card: the page's own ListItems skip Kodi's lock (offscreen=True),
and Kodi could be reading the very text that is replaced. tests/fakes/xbmcgui.py fails every other change, in every test."""

import glob
import os
import re

import pytest
import xbmcgui

from resources.lib.gui import items, wave
from resources.lib.gui.cards import Card

GUI = os.path.join(os.path.dirname(__file__), "..", "plugin.video.novaflix", "resources", "lib", "**", "*.py")


@pytest.fixture
def window():
    window = xbmcgui.WindowXML("novaflix-app.xml", "", "Default", "1080i")
    window.getControl(400).addItems(items.to_listitems([Card(label="A"), Card(label="B")]))
    return window


def test_the_change_lands_on_the_card_in_the_list_and_the_windows_own_list_stays_empty(window):
    card = wave.shown_card(window, 400, 1)
    card.setProperty("watched", "true")
    card.setLabel2("E2")
    card.setArt({"fanart": "f.jpg"})
    first, second = window.getControl(400).items
    assert (second.properties["watched"], second.getLabel2(), second.art) == ("true", "E2", {"fanart": "f.jpg"})
    assert first.properties["watched"] == "" and window.own_list == []


def test_the_lists_own_item_must_not_be_changed_while_it_is_shown(window):
    own = window.getControl(400).getListItem(0)
    for change in (lambda: own.setProperty("watched", "true"), lambda: own.setLabel("x"), lambda: own.setLabel2("x"),
                   lambda: own.setArt({})):
        with pytest.raises(AssertionError):
            change()
    window.getControl(400).reset()
    own.setProperty("watched", "true")  # off the screen it may


def test_a_blank_card_is_asked_for_once_more(window, monkeypatch):
    """Kodi empties the window's own list when a show page or a video comes over it; a list without the card gives a blank one."""
    real, answers = window.getListItem, [xbmcgui.ListItem()]
    monkeypatch.setattr(window, "getListItem", lambda n: answers.pop() if answers else real(n))
    wave.shown_card(window, 400, 0).setProperty("watched", "true")
    assert window.getControl(400).items[0].properties["watched"] == "true" and window.own_list == []


def test_a_card_that_is_gone_leaves_nothing_behind(window):
    with pytest.raises(IndexError):
        wave.shown_card(window, 400, 5)
    assert window.own_list == [] and not wave._own_list.locked()


def test_only_shown_card_asks_a_list_for_its_items():
    found = []
    for path in glob.glob(GUI, recursive=True):
        with open(path, encoding="utf-8") as source:
            found += [(os.path.basename(path), line.strip()) for line in source if re.search(r"= .*getListItem\(|getListItem\(.*\)\.set", line)]
    assert found == [("wave.py", "item = window.getControl(control_id).getListItem(index)"), ("wave.py", "card = window.getListItem(0)")]
