"""A title page opens (planning/decisions.md DEC-074): with Animations on Full the picked poster flies from its card onto the page
and the page's parts slide up one after the other; with Calm the page is as before."""

import xml.etree.ElementTree as ET

import pytest
import xbmc
import xbmcaddon
import xbmcgui

from resources.lib.gui import cards, flight, ids, loader, poster_flight, title as title_view
from resources.lib.sources import availability as av
from test_title_page import tmdb
from tools import gen_layouts

FULL = gen_layouts.MOTION_FULL
SKIN = gen_layouts.LAYOUTS + "/novaflix-show.xml"
PLACE = {"rect": (400, 524, 208, 312), "picture": "p.jpg"}


class Overlay(xbmcgui.Control):
    """The calls the flight makes, which the fake Control does not have."""

    def setPosition(self, x, y):
        self.position = (x, y)

    def setWidth(self, width):
        self.width = width

    def setHeight(self, height):
        self.height = height

    def setImage(self, filename, useCache=True):
        self.picture = filename

    def setAnimations(self, animations):
        self.animations = animations


@pytest.fixture(autouse=True)
def data(monkeypatch):
    tmdb()
    monkeypatch.setattr(xbmcgui, "Control", Overlay)
    monkeypatch.setattr(av, "check", lambda *a: av.Availability(av.AVAILABLE))


def opened(**kwargs):
    """The title window after open_title ran with the loader on the spot."""
    title_view.open_title("tv", 1396, loader.Loader(spawn=loader.inline), start_ticker=False, **kwargs)
    return xbmcgui.xml_dialogs[-1]


# -- the layout -----------------------------------------------------------------------------------

def test_parts_slide_up_one_after_the_other_within_900_ms():
    moves = [a for a in ET.parse(SKIN).getroot().iter("animation")
             if [(e.get("type"), e.get("start")) for e in a.findall("effect")] == [("fade", "0"), ("slide", "0,40")]]
    assert [{int(e.get("delay")) for e in a.findall("effect")} for a in moves] == [{150}, {220}, {290}, {360}]
    for a in moves:
        assert a.get("condition") == f"{FULL} + !String.IsEmpty(Window.Property(page_in))" and a.get("reversible") == "false"
        assert max(int(e.get("delay")) + int(e.get("time")) for e in a.findall("effect")) < 900


def test_calm_keeps_the_window_animations():
    windows = ET.parse(SKIN).getroot().findall("animation")
    calm = [(a.text, a.get("effect"), a.get("start"), a.get("end"), a.get("time")) for a in windows if a.get("condition") == "!" + FULL]
    assert calm == [("WindowOpen", "fade", "0", "100", "200"), ("WindowClose", "fade", "100", "0", "150")]
    full = [a for a in windows if a.get("condition") == FULL]
    assert len(full) == 2 and len(windows) == 4
    [back] = [a for a in full if a.get("type") == "WindowClose"]   # one animation: Kodi would run only the first of two
    assert [(e.get("type"), e.get("time")) for e in back.findall("effect")] == [("fade", "200"), ("slide", "200")]


def test_the_overlay_is_an_empty_picture():
    """An image cannot take focus; with no texture it draws nothing until Python gives it one."""
    overlay = next(c for c in ET.parse(SKIN).getroot().iter("control") if c.get("id") == str(ids.POSTER_FLIGHT))
    assert overlay.get("type") == "image" and not (overlay.findtext("texture") or "")


def test_the_parts_wait_for_the_whole_page_only_with_full():
    """See-through, not hidden: Kodi gives no focus to a hidden button, and Play gets it as the page comes."""
    root = ET.parse(SKIN).getroot()
    [page] = [c for c in root.find("controls") if any(b.get("id") == "500" for b in c.iter("control"))]
    assert page.findtext("visible") == "!String.IsEmpty(Window.Property(title))"
    [waits] = page.findall("animation")
    assert waits.get("condition") == f"{FULL} + {gen_layouts.neg(gen_layouts.PAGE_IN)}" and waits.get("reversible") == "false"
    assert [(e.get("type"), e.get("end"), e.get("time")) for e in waits.findall("effect")] == [("fade", "0", "0")]


def test_nothing_covers_the_flying_poster():
    parts = list(ET.parse(SKIN).getroot().find("controls"))
    assert parts[-1].get("id") == str(ids.POSTER_FLIGHT)
    [shapes] = [c for c in parts if "(flying)" in (c.findtext("visible") or "")]
    assert "String.IsEmpty(Window.Property(flying))" in shapes.findtext("visible")


# -- the flight ------------------------------------------------------------------------------------

def test_full_flies_from_the_card_and_ends_invisible():
    window = opened(flight=PLACE)
    overlay = window.getControl(ids.POSTER_FLIGHT)
    assert (overlay.position, overlay.width, overlay.height, overlay.picture) == ((400, 524), 208, 312, "p.jpg")
    effects = [text for _, text in overlay.animations]
    assert effects[0].startswith("effect=slide start=0,0 end=-216,-324 ")
    assert effects[1].startswith("effect=zoom start=100 end=212 center=400,524 ")
    effect, condition = effects[2].rsplit(" condition=", 1)   # it goes when the page comes, not before
    assert effect.startswith("effect=fade start=100 end=0 ") and condition == "!String.IsEmpty(Window.Property(page_in))"
    assert flight.MOVE_MS <= 550 and window.focus_id == ids.SHOW_PLAY
    assert [window.properties[n] for n in ("motion", "page_in", "flying")] == ["full", "true", "true"]


def test_a_poster_that_cannot_fly_costs_nothing(monkeypatch):
    monkeypatch.setattr(poster_flight, "play", lambda *a: 1 / 0)
    window = opened(flight=PLACE)
    assert window.properties["page_in"] == "true" and window.properties["flying"] == "" and window.focus_id == ids.SHOW_PLAY


def test_calm_has_no_poster():
    xbmcaddon.settings["animations"] = 1
    window = opened(flight=PLACE)
    assert ids.POSTER_FLIGHT not in window.controls and window.properties["motion"] == "" and "flying" not in window.properties


def test_unknown_place_means_no_poster_but_the_parts_still_slide_up():
    window = opened()
    assert ids.POSTER_FLIGHT not in window.controls and window.properties["page_in"] == "true" and "flying" not in window.properties


def test_once_per_page_not_after_a_video_or_a_refresh(monkeypatch):
    window = title_view.TitleWindow("novaflix-show.xml", "", "Default", "1080i")
    page = title_view.TitlePage(window, "tv", 1396, loader.Loader(spawn=loader.inline))
    window.page, page.flight = page, PLACE
    window.onInit()
    overlay = window.getControl(ids.POSTER_FLIGHT)
    overlay.animations = None
    changed = []
    real = window.setProperty
    monkeypatch.setattr(window, "setProperty", lambda key, value: (changed.append(key) if key == "page_in" else None, real(key, value)))
    window.onInit()      # Kodi again, after the video
    page.refresh()
    assert overlay.animations is None and changed == []


def test_the_page_waits_for_its_data():
    held = []
    window = title_view.TitleWindow("novaflix-show.xml", "", "Default", "1080i")
    window.page = title_view.TitlePage(window, "tv", 1396, loader.Loader(spawn=lambda target, *a: held.append(target)))
    window.onInit()
    assert not window.getProperty("page_in") and window.getProperty("loading") == "true"


@pytest.mark.parametrize("part", ["refresh", "_fill_header", "_fill_seasons"])
def test_a_page_that_cannot_be_filled_does_not_stay_covered(monkeypatch, part):
    def breaks(self, *args, **kwargs):
        raise ValueError("no")
    monkeypatch.setattr(title_view.TitlePage, part, breaks)
    with pytest.raises(ValueError):
        opened()
    assert xbmcgui.xml_dialogs[-1].properties["page_in"] == "true"


# -- where the card is -----------------------------------------------------------------------------

class App:
    """The parts of gui/app.py App that the start place reads."""

    def __init__(self, focus, tmdb_id=7, rows=3, kind="title", films=(1,)):
        self.window = xbmcgui.WindowXML("novaflix-app.xml", "", "Default", "1080i")
        self.window.setFocusId(focus)
        self.card = cards.Card(label="x", poster="p.jpg", action=(kind, "tv", tmdb_id))
        self.related = type("R", (), {"rows": [[]] * rows})()
        self.search = type("S", (), {"films": list(films)})()

    def _focused_card(self):
        return self.card


def cursor(control_id, **values):
    for name, value in values.items():
        xbmc.info_labels[f"Container({control_id}).{name}"] = str(value)


def corner(app):
    """(left, top, width, height) of the unfocused card under the place that was found."""
    left, top, width, height = poster_flight.from_app(app, "tv", 7)["rect"]
    w, h = width / poster_flight.ZOOM, height / poster_flight.ZOOM
    return tuple(round(v) for v in (left + (width - w) / 2, top + (height - h) / 2, w, h))


def placed(root, control_id):
    """Where the layout puts the first card of a list: (left, top, width, height), from the groups around it."""
    parents = {child: parent for parent in root.iter() for child in parent}
    node = next(c for c in root.iter("control") if c.get("id") == str(control_id))
    card = next(c for c in node.find("itemlayout").iter("control") if c.get("type") == "group"
                and c.findtext("left") == str(gen_layouts.PAD) and c.findtext("top") == "16")
    x, y = gen_layouts.PAD, 16
    while node is not None:
        if node.tag == "control":
            x, y = x + int(node.findtext("left") or 0), y + int(node.findtext("top") or 0)
        node = parents.get(node)
    return x, y, int(card.findtext("width")), int(card.findtext("height"))


ROOT = ET.parse(gen_layouts.LAYOUTS + "/novaflix-app.xml").getroot()


@pytest.mark.parametrize("row", [1, 2, 3])
def test_start_is_the_focused_card_of_a_home_row(row):
    cursor(ids.HOME_ROWS[row], Position=2)
    left, top, width, height = placed(ROOT, ids.HOME_ROWS[row])
    title = gen_layouts.ROW_TOPS[row] + gen_layouts.ROW_TITLE_OFFSETS[row]   # with focus it stands at FOCUSED_ROW_TITLE_Y
    assert corner(App(ids.HOME_ROWS[row])) == (left + 2 * 220, top - title + gen_layouts.FOCUSED_ROW_TITLE_Y, width, height)


def test_start_is_the_card_of_a_scrolled_grid_row():
    """The cursor's row on screen, not the card's index in the list."""
    cursor(ids.GRID, Column=5, Row=1)
    left, top, width, height = placed(ROOT, ids.GRID)
    assert corner(App(ids.GRID)) == (left + 5 * 202, top + 306, width, height)


def test_search_shows_stand_in_the_films_place_when_there_are_none():
    for control_id in (ids.SEARCH_FILMS, ids.SEARCH_SHOWS):
        cursor(control_id, Position=1)
        left, top, width, height = placed(ROOT, control_id)
        assert corner(App(control_id)) == (left + 220, top, width, height)
    assert corner(App(ids.SEARCH_SHOWS, films=())) == corner(App(ids.SEARCH_FILMS))


def test_more_like_this_only_knows_its_last_row():
    for control_id in ids.RELATED_ROWS[:3]:
        cursor(control_id, Position=0)
    assert corner(App(820)) == (184, 1080 - 380 + 44 + 16, 200, 300)
    assert poster_flight.from_app(App(810), "tv", 7) is None and poster_flight.from_app(App(800, rows=1), "tv", 7) is None


@pytest.mark.parametrize("app", [
    App(ids.HERO_INFO),                 # a button
    App(300),                           # Continue Watching: not a poster
    App(310, tmdb_id=8),                # another title's card has focus (End episode)
    App(310, kind="watch"),
    App(ids.GRID_TILES),
])
def test_unknown_place(app):
    for control_id in (300, 310, ids.GRID_TILES):
        cursor(control_id, Position=0, Column=0, Row=0)
    assert poster_flight.from_app(app, "tv", 7) is None


def test_no_cursor_no_poster():
    assert poster_flight.from_app(App(310), "tv", 7) is None


def test_the_app_passes_the_place_to_the_title_page(monkeypatch):
    from resources.lib.gui import app as app_mod
    given = []
    monkeypatch.setattr(title_view, "open_title", lambda *a, **k: given.append((a, k)))
    monkeypatch.setattr(poster_flight, "from_app", lambda app, *who: PLACE if who == ("tv", 7) else None)
    app = app_mod.App(xbmcgui.WindowXML("novaflix-app.xml", "", "Default", "1080i"), loader=loader.Loader(spawn=loader.inline))
    monkeypatch.setattr(app, "_refresh", lambda: None)
    app.run(("title", "tv", 7))
    app.run(("title", "tv", 8))
    assert given == [(("tv", 7), {"flight": PLACE}), (("tv", 8), {})]
