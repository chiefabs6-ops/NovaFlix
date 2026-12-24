# tests/test_gui_dialogs.py
"""M12: styled popups keep the exact contracts of the Kodi dialogs they replace."""

import pytest
import xbmcaddon
import xbmcgui

from resources.lib.gui import dialogs, ids
from resources.lib.kodi import ui


@pytest.fixture(autouse=True)
def look_on():
    xbmcaddon.settings["novaflix_look"] = True


def click(control_id):
    return lambda window: window.onClick(control_id)


def back(window):
    window.onAction(xbmcgui.Action(92))


def choose(position):
    def run(window):
        list_id = ids.SOURCES_LIST if ids.SOURCES_LIST in window.controls else ids.MENU_LIST
        window.getControl(list_id).selectItem(position)
        window.onClick(list_id)
    return run


def test_confirm_yes_no_and_back():
    xbmcgui.modal_scripts.extend([click(ids.CONFIRM_YES), click(ids.CONFIRM_NO), back])
    assert ui.confirm("TorBox", "Download it?") is True
    assert ui.confirm("TorBox", "Download it?") is False
    assert ui.confirm("TorBox", "Download it?") is None  # Back: no answer given
    window = xbmcgui.xml_dialogs[-1]
    assert window.xml_file == "novaflix-confirm.xml" and window.properties["message"] == "Download it?"


def test_source_dialog_returns_position_like_kodi():
    rows = [("[A] Show - 01", "1080p · Ready to play"), ("Check more sources (4 not checked)", "")]
    xbmcgui.modal_scripts.append(choose(1))
    assert ui.select_details("Frieren — Episode 1", rows) == 1
    window = xbmcgui.xml_dialogs[-1]
    listed = window.getControl(ids.SOURCES_LIST).items
    assert [i.properties["status"] for i in listed] == ["ready", "action"]
    assert listed[0].properties["note"] == "Ready to play"
    assert window.properties["heading"] == "Frieren — Episode 1"


def test_source_dialog_back_is_cancel():
    xbmcgui.modal_scripts.append(back)
    assert ui.select_details("x", [("a", "b")]) == -1


def test_menu_and_resume_choice():
    xbmcgui.modal_scripts.extend([choose(1), choose(0), choose(1), back])
    assert dialogs.menu("Frieren", ["Mark as watched", "Choose a different source"]) == 1
    assert dialogs.resume_choice(754) is True
    assert dialogs.resume_choice(754) is False
    assert dialogs.resume_choice(754) is None
    labels = [i.getLabel() for i in xbmcgui.xml_dialogs[-1].getControl(ids.MENU_LIST).items]
    assert labels == ["Resume from 12:34", "From start"]


def test_progress_contract():
    progress = ui.Progress("Downloading", "Starting")
    progress.update(42, "42% downloaded")
    window = xbmcgui.xml_dialogs[-1]
    assert window.xml_file == "novaflix-progress.xml" and window.shown
    assert window.getControl(ids.PROGRESS_BAR).percent == 42 and window.properties["message"] == "42% downloaded"
    assert progress.cancelled() is False
    window.onClick(ids.PROGRESS_CANCEL)
    assert progress.cancelled() is True and progress.wait(1) is True
    progress.close()
    assert window.closed


def test_look_off_keeps_kodi_dialogs():
    xbmcaddon.settings["novaflix_look"] = False
    xbmcgui.select_answers.append(0)
    assert ui.select_details("x", [("a", "b")]) == 0
    assert ui.confirm("h", "m") is True  # Kodi fake yesno default
    assert not any(d.xml_file.startswith("novaflix-confirm") for d in xbmcgui.xml_dialogs)


def test_source_dialog_focuses_the_requested_row():
    # The quality tabs sit above the list in their own row; the first source is selected so OK plays it.
    import json
    ui.set_window_property("novaflix.source_tabs", json.dumps([{"title": "Quality", "chips": ["All 2", "4K 1", "1080p 1"],
                                                                "open": 0, "wide": False}]))
    rows = [("Quality: All (2) — 4K / UHD 1 · 1080p 1", ""), ("[A] Movie 1080p", "1080p · Ready to play"),
            ("[B] Movie 720p", "720p · Ready to play")]
    xbmcgui.modal_scripts.append(back)
    ui.select_details("Movie", rows, focus=2)
    window = xbmcgui.xml_dialogs[-1]
    assert [i.getLabel() for i in window.getControl(ids.SOURCES_LIST).items] == ["[A] Movie 1080p", "[B] Movie 720p"]
    assert window.getControl(ids.SOURCES_LIST).getSelectedPosition() == 1 and window.getFocusId() == ids.SOURCES_LIST
    assert [i.getLabel() for i in window.getControl(ids.SOURCES_QUALITY).items] == ["All 2", "4K 1", "1080p 1"]
    assert window.properties["tab_quality_title"] == "Quality" and window.properties["has_lang"] == ""


def test_source_dialog_best_pick_headings_and_chip_clicks():
    import json
    ui.set_window_property("novaflix.source_tabs", json.dumps([{"title": "Quality", "chips": ["All 3", "4K 1", "1080p 2"],
                                                                "open": 0, "wide": False}]))
    rows = [("Quality", ""), ("A 2160p", "2160p · Ready to play"), ("B 1080p", "1080p · Ready to play"),
            ("C 1080p", "1080p · Needs downloading"), ("Order: Best quality", "")]
    extras = [{}, {"layout": "best", "chips": ["4K", "HDR", "7.0 GB"], "details": "HDR · 7.0 GB"},
              {"layout": "first", "heading": "1080p · 2", "details": "2.6 GB"}, {"details": "2.4 GB"}, {}]

    def look(w):
        assert w.getFocusId() == ids.SOURCES_BEST
        best = w.getControl(ids.SOURCES_BEST).items[0]
        assert best.getLabel() == "A 2160p" and best.properties["chip1"] == "HDR"
        listed = w.getControl(ids.SOURCES_LIST).items
        assert [(i.getLabel(), i.properties["kind"]) for i in listed] == [
            ("1080p · 2", "heading"), ("B 1080p", "source"), ("C 1080p", "source"), ("Order: Best quality", "source")]
        w.getControl(ids.SOURCES_LIST).selectItem(0)
        w.onClick(ids.SOURCES_LIST)  # a heading does nothing
        assert not w.closed
        w.getControl(ids.SOURCES_LIST).selectItem(2)
        w.onClick(ids.SOURCES_LIST)
    xbmcgui.modal_scripts.append(look)
    assert ui.select_details("Movie", rows, focus=1, extras=extras) == 3  # "C 1080p" is row 3

    def best(w):
        w.onClick(ids.SOURCES_BEST)
    xbmcgui.modal_scripts.append(best)
    assert ui.select_details("Movie", rows, focus=1, extras=extras) == 1

    def chip(w):
        w.getControl(ids.SOURCES_QUALITY).selectItem(2)
        w.onClick(ids.SOURCES_QUALITY)
    xbmcgui.modal_scripts.append(chip)
    assert ui.select_details("Movie", rows, focus=1, extras=extras) == 0
    assert ui.get_window_property("novaflix.source_chip") == "2"


def test_source_dialog_shows_the_title_being_played():
    ui.set_window_property("novaflix.source_art", "b.jpg")
    ui.set_window_property("novaflix.source_title", "Charade")
    xbmcgui.modal_scripts.append(back)
    ui.select_details("Charade · Sources", [("Charade 2160p", "Ready to play")])
    window = xbmcgui.xml_dialogs[-1]
    assert (window.properties["art"], window.properties["title"]) == ("b.jpg", "Charade")
    assert window.getControl(ids.SOURCES_LIST).items[0].properties["badge"] == "4K"


def test_confirm_uses_given_labels():
    xbmcgui.modal_scripts.append(click(ids.CONFIRM_YES))
    assert ui.confirm("TorBox", "Download it?", yes="Download and play", no="Not now", note="58 GB") is True
    props = xbmcgui.xml_dialogs[-1].properties
    assert (props["yes"], props["no"], props["note"], props["single"]) == ("Download and play", "Not now", "58 GB", "")


def test_confirm_defaults_to_yes_and_no():
    xbmcgui.modal_scripts.append(back)
    ui.confirm("TorBox", "Download it?")
    props = xbmcgui.xml_dialogs[-1].properties
    assert (props["yes"], props["no"], props["note"]) == ("Yes", "No", "")


def test_message_hides_no_button():
    xbmcgui.modal_scripts.append(click(ids.CONFIRM_YES))
    ui.ok("Charade · Sources", "No sources left after your filters (6 hidden).")
    window = xbmcgui.xml_dialogs[-1]
    assert window.xml_file == "novaflix-confirm.xml"
    assert (window.properties["single"], window.properties["yes"]) == ("true", "OK")


def test_select_uses_styled_menu():
    xbmcgui.modal_scripts.append(choose(1))
    assert ui.select("Which file should play?", ["E03.mkv", "E04.mkv"]) == 1
    assert xbmcgui.xml_dialogs[-1].xml_file == "novaflix-menu.xml"


def test_progress_stats_skip_missing_values():
    progress = ui.Progress("Charade", "Downloading on TorBox...")
    progress.update(42, "42% downloaded", {"speed": "18.4 MB/s"})
    props = xbmcgui.xml_dialogs[-1].properties
    assert props["stat_speed"] == "18.4 MB/s"
    assert (props["stat_left"], props["stat_size"], props["stat_seeders"]) == ("", "", "")
    assert props["percent"] == "42%"
    progress.update(50, "50% downloaded")  # the old call shape still works
    progress.close()


def test_look_off_ok_and_select_stay_kodi():
    xbmcaddon.settings["novaflix_look"] = False
    xbmcgui.select_answers.append(1)
    assert ui.select("h", ["a", "b"]) == 1
    ui.ok("h", "m")
    assert not any(d.xml_file in ("novaflix-confirm.xml", "novaflix-menu.xml") for d in xbmcgui.xml_dialogs)


def test_tab_chips_are_chosen_on_their_own_row():
    import json
    ui.set_window_property("novaflix.source_tabs", json.dumps(
        [{"title": "Quality", "chips": ["All 3", "4K 1", "1080p 2"], "open": 0}]))

    def script(window):
        chips = window.getControl(ids.SOURCES_QUALITY).items
        assert [c.properties["open"] for c in chips] == ["true", "", ""] and chips[2].getLabel() == "1080p 2"
        window.getControl(ids.SOURCES_QUALITY).selectItem(1)
        window.onClick(ids.SOURCES_QUALITY)
    xbmcgui.modal_scripts.append(script)
    assert ui.select_details("x", [("Quality: All (3) — 4K / UHD 1 · 1080p 2", ""), ("a 2160p", "Ready to play")]) == 0
    assert ui.get_window_property("novaflix.source_chip") == "1"


def test_language_chips_have_their_own_wide_row():
    import json
    ui.set_window_property("novaflix.source_tabs", json.dumps(
        [{"title": "Language", "chips": ["English 77", "Polish 10"], "open": 0, "wide": True},
         {"title": "Quality", "chips": ["All 3", "4K 1"], "open": 0}]))
    xbmcgui.modal_scripts.append(back)
    ui.select_details("x", [("Language: English (77) — Polish 10", ""), ("Quality: All (3) — 4K / UHD 1", ""),
                            ("a 2160p", "Ready to play")])
    w = xbmcgui.xml_dialogs[-1]
    assert [c.getLabel() for c in w.getControl(ids.SOURCES_LANGUAGES).items] == ["English 77", "Polish 10"]
    assert [c.getLabel() for c in w.getControl(ids.SOURCES_QUALITY).items] == ["All 3", "4K 1"]
    assert (w.properties["has_lang"], w.properties["has_quality"]) == ("true", "true")


def test_moving_onto_a_group_heading_steps_over_it():
    rows = [("A 1080p", "1080p · Ready to play"), ("B 720p", "720p · Ready to play")]
    extras = [{"layout": "first", "heading": "1080p · 1"}, {"layout": "first", "heading": "720p · 1"}]

    def script(w):
        listed = w.getControl(ids.SOURCES_LIST)
        listed.selectItem(2)  # Kodi has moved Down onto the "720p · 1" heading
        w.onAction(xbmcgui.Action(ids.ACTION_MOVE_DOWN))
        assert listed.getSelectedPosition() == 3
        listed.selectItem(2)  # and Up onto it from "B 720p"
        w.onAction(xbmcgui.Action(ids.ACTION_MOVE_UP))
        assert listed.getSelectedPosition() == 1
        w.onAction(xbmcgui.Action(92))
    xbmcgui.modal_scripts.append(script)
    assert ui.select_details("x", rows, extras=extras) == -1


def test_up_never_stops_on_the_first_heading_without_a_best_pick():
    """The heading shows no focus: Up from the first row goes to the tabs, or stays on the row."""
    rows = [("a.mkv", "1080p · Needs downloading"), ("b.mkv", "720p · Needs downloading")]
    extras = [{"heading": "1080p · 1"}, {"heading": "720p · 1"}]
    seen = []

    def walk(window):
        listed = window.getControl(ids.SOURCES_LIST)
        window.setFocusId(ids.SOURCES_LIST)
        listed.selectItem(0)                      # Kodi has moved the selection to the heading by now
        window.onAction(xbmcgui.Action(ids.ACTION_MOVE_UP))
        seen.append((listed.getSelectedPosition(), window.getFocusId()))
        back(window)
    xbmcgui.modal_scripts.append(walk)
    ui.select_details("Film", rows, extras=extras)
    assert seen == [(1, ids.SOURCES_LIST)]
