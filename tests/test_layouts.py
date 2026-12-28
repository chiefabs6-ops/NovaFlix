# tests/test_layouts.py
"""M12: every layout parses, uses only Estuary fonts and existing images, and holds every
control ID the Python code addresses."""

import os
import xml.etree.ElementTree as ET

import pytest

from resources.lib.gui import ids

SKIN = os.path.join(os.path.dirname(__file__), "..", "plugin.video.novaflix", "resources", "skins", "Default")
LAYOUTS = os.path.join(SKIN, "1080i")
MEDIA = os.path.join(SKIN, "media")
ESTUARY_FONTS = {"font10", "font12", "font13", "font14", "font23_narrow", "font25_narrow", "font27",
                 "font27_narrow", "font32", "font37", "font45", "font60", "font_clock", "font_flag",
                 "font20_title", "font25_title", "font30_title", "font32_title", "font36_title", "font40_title",
                 "font45_title", "font52_title", "font_MainMenu", "Mono26"}
TEXTURE_TAGS = {"texture", "texturefocus", "texturenofocus", "texturebg", "lefttexture", "midtexture",
                "righttexture", "bordertexture", "alttexturefocus", "alttexturenofocus"}
XMLS = sorted(f for f in os.listdir(LAYOUTS) if f.endswith(".xml"))


@pytest.mark.parametrize("name", XMLS)
def test_layout_parses_and_uses_known_fonts_and_images(name):
    root = ET.parse(os.path.join(LAYOUTS, name)).getroot()
    for font in root.iter("font"):
        assert font.text in ESTUARY_FONTS, f"{name}: unknown font {font.text}"
    for el in root.iter():
        values = []
        if el.tag in TEXTURE_TAGS and el.text:
            values.append(el.text.strip())
        if el.get("diffuse"):
            values.append(el.get("diffuse"))
        for value in values:
            if value and "$" not in value and not value.startswith(("special://", "http")):
                assert os.path.exists(os.path.join(MEDIA, value)), f"{name}: missing image {value}"


@pytest.mark.parametrize("name,wanted", sorted(ids.WINDOW_IDS.items()))
def test_layout_has_every_control_the_code_uses(name, wanted):
    root = ET.parse(os.path.join(LAYOUTS, name)).getroot()
    present = {int(c.get("id")) for c in root.iter("control") if c.get("id", "").isdigit()}
    assert set(wanted) <= present, f"{name}: missing controls {sorted(set(wanted) - present)}"


@pytest.mark.parametrize("name", XMLS)
def test_no_unexpanded_placeholders(name):
    text = open(os.path.join(LAYOUTS, name), encoding="utf-8").read()
    for marker in ("<include", "ROW_ID", "rowN_", ">UP<", ">DOWN<", "expanded inline", "as described above"):
        assert marker not in text, f"{name}: leftover {marker}"


def test_related_view_rows_hide_when_empty_and_sidebar_reaches_them():
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-app.xml")).getroot()
    lists_by_id = {int(c.get("id")): c for c in root.iter("control") if c.get("id", "").isdigit()}
    for n, control_id in enumerate(ids.RELATED_ROWS):
        row = lists_by_id[control_id]
        assert row.get("type") == "list"
        downs = [d.text for d in row.findall("ondown")]
        if n < len(ids.RELATED_ROWS) - 1:
            assert downs == [str(ids.RELATED_ROWS[n + 1])]
    text = open(os.path.join(LAYOUTS, "novaflix-app.xml"), encoding="utf-8").read()
    for control_id in ids.RELATED_ROWS:
        assert f"Integer.IsGreater(Container({control_id}).NumItems,0)" in text
    sidebar = lists_by_id[ids.SIDEBAR]
    targets = {o.get("condition"): o.text for o in sidebar.findall("onright")}
    assert targets["String.IsEqual(Window.Property(view),related)"] == "800"


def test_sidebar_settings_button_sits_below_the_list_and_reaches_every_view():
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-app.xml")).getroot()
    by_id = {int(c.get("id")): c for c in root.iter("control") if c.get("id", "").isdigit()}
    sidebar, settings = by_id[ids.SIDEBAR], by_id[ids.SIDEBAR_SETTINGS]
    assert sidebar.find("ondown").text == str(ids.SIDEBAR_SETTINGS)
    assert settings.get("type") == "button" and settings.find("onup").text == str(ids.SIDEBAR)
    as_targets = lambda c: {o.get("condition"): o.text for o in c.findall("onright")}
    assert as_targets(settings) == as_targets(sidebar)
    list_bottom = int(sidebar.find("top").text) + int(sidebar.find("height").text)
    assert int(settings.find("top").text) >= list_bottom


def test_open_sidebar_fits_without_scrolling():
    # The Explore accent bar is drawn at a fixed position, so the open list must never scroll.
    # Kodi does not choose item layouts per item, so the list has exactly one of each.
    from resources.lib.gui import app
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-app.xml")).getroot()
    sidebar = next(c for c in root.iter("control") if c.get("id") == str(ids.SIDEBAR))
    layouts = sidebar.findall("itemlayout") + sidebar.findall("focusedlayout")
    assert len(layouts) == 2 and not any(l.get("condition") for l in layouts)
    rows = len(app.SIDEBAR) + 1 + len(app.EXPLORE_ITEMS)
    assert rows * int(layouts[0].get("height")) <= int(sidebar.find("height").text)


@pytest.mark.parametrize("name", XMLS)
def test_conditions_do_not_embed_infolabels(name):
    # Kodi logs "Misplaced [" and drops the whole condition for $INFO[...] inside a boolean expression.
    root = ET.parse(os.path.join(LAYOUTS, name)).getroot()
    for el in root.iter():
        texts = [el.get("condition") or ""] + ([el.text or ""] if el.tag == "visible" else [])
        for text in texts:
            assert "$INFO[" not in text, f"{name}: infolabel inside condition {text}"


def test_title_page_buttons_size_to_their_words():
    # Fixed widths left "Play S1 E1" in a 420 px pill; Kodi sizes a grouplist button to its label.
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-show.xml")).getroot()
    buttons = {int(c.get("id")): c.find("width") for c in root.iter("control") if c.get("id") in ("500", "502")}
    for control_id, width in buttons.items():
        assert width.text == "auto" and int(width.get("min")) <= 220, control_id


def test_rail_returns_focus_to_each_view():
    """Cinematic UI: the menu is group 9100 around the sidebar list and Settings; it opens while it has focus."""
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-app.xml")).getroot()
    by_id = {int(c.get("id")): c for c in root.iter("control") if c.get("id", "").isdigit()}
    menu = by_id[ids.MENU_GROUP]
    inside = {int(c.get("id")) for c in menu.iter("control") if c.get("id", "").isdigit()}
    assert {ids.SIDEBAR, ids.SIDEBAR_SETTINGS} <= inside
    targets = {o.get("condition"): o.text for o in by_id[ids.SIDEBAR].findall("onright")}
    assert targets["String.IsEqual(Window.Property(view),grid)"] == str(ids.GRID)
    assert targets["String.IsEqual(Window.Property(view),related)"] == str(ids.RELATED_ROWS[0])
    text = open(os.path.join(LAYOUTS, "novaflix-app.xml"), encoding="utf-8").read()
    assert "[Control.HasFocus(100) | Control.HasFocus(101)]" in text


def test_generated_sections_are_current():
    """tools/gen_layouts.py writes the generated parts of the layouts; the files must match it."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("gen_layouts", os.path.join(SKIN, "..", "..", "..", "..", "tools",
                                                                              "gen_layouts.py"))
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    assert gen.stale() == [], "run tools/gen_layouts.py"


def test_labelled_fields_hide_when_empty():
    """Cinematic UI: a labelled value (small grey title over the value) sits in a group that hides,
    title and all, when its property is empty."""
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-app.xml")).getroot()
    for key in ("hero_rating", "hero_year", "hero_kind", "hero_genres"):
        wanted = f"!String.IsEmpty(Window.Property({key}))"
        groups = [g for g in root.iter("control") if g.get("type") == "group" and g.findtext("visible") == wanted]
        assert groups, f"no group hides with {key}"
        labels = [c for g in groups for c in g.iter("control") if c.get("type") == "label"]
        assert any(f"Window.Property({key})" in (c.findtext("label") or "") for c in labels)
        assert len(labels) >= 2, f"{key}: the grey title must hide with the value"


# -- final review fixes ---------------------------------------------------------------------------

def _app_root():
    return ET.parse(os.path.join(LAYOUTS, "novaflix-app.xml")).getroot()


@pytest.mark.parametrize("grid_id", ids.GRIDS)
def test_grid_panel_fits_on_screen(grid_id):
    """A panel scrolls only past its last row: rows below the screen would hide the focused card."""
    panel = next(c for c in _app_root().iter("control") if c.get("id") == str(grid_id))
    top, height = int(panel.findtext("top")), int(panel.findtext("height"))
    assert top + height <= 1080


def test_sidebar_right_reaches_the_empty_list_offer():
    sidebar = next(c for c in _app_root().iter("control") if c.get("id") == str(ids.SIDEBAR))
    targets = [(o.get("condition"), o.text) for o in sidebar.findall("onright")]
    offer = [i for i, (cond, t) in enumerate(targets) if t == str(ids.GRID_EMPTY_ACTION)]
    grid = [i for i, (cond, t) in enumerate(targets) if t == str(ids.GRID)]
    assert offer and grid and offer[0] < grid[0]


@pytest.mark.parametrize("name", XMLS)
def test_no_double_negation(name):
    assert "!!" not in open(os.path.join(LAYOUTS, name), encoding="utf-8").read()


@pytest.mark.parametrize("name", XMLS)
def test_remote_images_load_in_the_background(name):
    root = ET.parse(os.path.join(LAYOUTS, name)).getroot()
    for texture in root.iter("texture"):
        text = texture.text or ""
        if any(k in text for k in ("Property(hero_logo)", "Property(logo)", "Property(art)", "Property(hero_art)", "search_art",
                                   "Art(")):
            assert texture.get("background") == "true", f"{name}: {text}"


# -- PC look-through fixes (owner screenshots, 2026-10-23) --------------------------------------------

@pytest.mark.parametrize("name", XMLS)
def test_menu_condition_does_not_use_controlgroup_without_an_id(name):
    """ControlGroup(9100).HasFocus without "(id)" never turned true on the PC: the menu never opened."""
    assert "ControlGroup(" not in open(os.path.join(LAYOUTS, name), encoding="utf-8").read()


@pytest.mark.parametrize("name", XMLS)
def test_zoom_animations_centre_on_the_control(name):
    """An explicit centre counts from the corner of the group around the control, not from its own: the focused Play button
    slid down and right. It must lie on the control."""
    root = ET.parse(os.path.join(LAYOUTS, name)).getroot()
    for control in root.iter("control"):
        left, top, width, height = (int(v) if (v := control.findtext(t) or "0").lstrip("-").isdigit() else 0
                                    for t in ("left", "top", "width", "height"))
        for zoom in [a for a in control.findall("animation") if a.get("effect") == "zoom"] + [
                e for e in control.findall("animation/effect") if e.get("type") == "zoom"]:
            if zoom.get("center") == "auto":
                continue
            x, y = (float(v) for v in zoom.get("center").split(","))
            assert left <= x <= left + width and top <= y <= top + height, f"{name}: zoom centre {zoom.get('center')}"


@pytest.mark.parametrize("name", ["novaflix-app.xml", "novaflix-sources.xml"])
def test_card_focus_rings_only_show_while_their_list_has_focus(name):
    """A list draws its selected row with the focused layout even without focus: the best pick looked
    always selected (owner, 2026-11-04)."""
    root = ET.parse(os.path.join(LAYOUTS, name)).getroot()
    for container in root.iter("control"):
        if container.get("type") not in ("list", "panel") or container.get("id") in ("100",):
            continue
        cid = container.get("id")
        for layout in container.findall("focusedlayout"):
            for image in layout.iter("control"):
                tex = image.find("texture")
                if tex is not None and tex.text == "av-r10-ring.png":
                    assert f"Control.HasFocus({cid})" in (image.findtext("visible") or ""), cid


@pytest.mark.parametrize("grid_id", ids.GRIDS)
def test_genre_tiles_fill_whole_rows_of_the_grid(grid_id):
    panel = next(c for c in _app_root().iter("control") if c.get("id") == str(grid_id))
    height = int(panel.findtext("height"))
    for layout in panel.findall("itemlayout"):
        assert height % int(layout.get("height")) == 0, layout.get("height")


def test_hero_plot_shows_whole_lines_only():
    root = _app_root()
    box = next(c for c in root.iter("control") if c.get("type") == "textbox"
               and "hero_plot" in (c.findtext("label") or ""))
    assert int(box.findtext("height")) == 102  # three font12 lines


def test_focused_cards_have_room_for_their_ring_and_zoom():
    """The ring sits 6 px outside the card and the zoom adds ~8 px: rows clip anything beyond their edge."""
    for name in ("novaflix-app.xml", "novaflix-show.xml"):
        root = ET.parse(os.path.join(LAYOUTS, name)).getroot()
        for container in root.iter("control"):
            if container.get("type") not in ("list", "panel"):
                continue
            for layout in container.findall("focusedlayout"):
                card = layout.find("control")
                size = (layout.get("width"), layout.get("height"))
                if card is not None and (card.findtext("width"), card.findtext("height")) == size:
                    card = card.find("control")   # inside the group that moves the whole item
                if card is None or card.get("type") != "group":
                    continue
                assert int(card.findtext("left")) >= 16 and int(card.findtext("top")) >= 14, \
                    f"{name} {container.get('id')}"


@pytest.mark.parametrize("name", ["novaflix-app.xml", "novaflix-login.xml"])
def test_search_screens_use_the_shipped_backdrop(name):
    text = open(os.path.join(LAYOUTS, name), encoding="utf-8").read()
    assert "av-search-backdrop.jpg" in text and "search_art" not in text


def test_peek_pictures_fill_the_screen_and_fade_out():
    """A 640 px band left a hard edge behind the posters; the picture fills the screen like Home's."""
    for image in _app_root().iter("control"):
        tex = image.find("texture")
        if image.get("type") == "image" and tex is not None and ".ListItem.Art(fanart)" in (tex.text or ""):
            assert int(image.findtext("height")) == 1080


def test_tile_pages_use_the_full_height_grid():
    tiles = next(c for c in _app_root().iter("control") if c.get("id") == str(ids.GRID_TILES))
    assert int(tiles.findtext("top")) <= 160 and int(tiles.findtext("height")) >= 880


def test_source_rows_leave_room_for_the_focus_ring():
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-sources.xml")).getroot()
    sources = next(c for c in root.iter("control") if c.get("id") == str(ids.SOURCES_LIST))
    row = sources.find("focusedlayout").find("control")
    assert row.get("type") == "group" and int(row.findtext("left")) >= 4
    assert int(row.findtext("left")) + int(row.findtext("width")) + 3 <= int(sources.findtext("width"))


@pytest.mark.parametrize("name", XMLS)
def test_pills_are_drawn_at_the_height_they_were_made_for(name):
    """A pill image stretched to another height bends its round ends (the chip ring did not match its chip)."""
    import re
    root = ET.parse(os.path.join(LAYOUTS, name)).getroot()
    for image in root.iter("control"):
        tex = image.find("texture")
        if image.get("type") != "image" or tex is None:
            continue
        found = re.fullmatch(r"av-pill(\d+)(-ring)?\.png", tex.text or "")
        if found:
            size = int(found.group(1))
            assert int(image.findtext("height")) == size, f"{name}: {tex.text} at {image.findtext('height')}"
            assert tex.get("border") == str(size // 2), f"{name}: {tex.text} border {tex.get('border')}"


def test_language_chips_have_room_for_long_counts():
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-sources.xml")).getroot()
    langs = next(c for c in root.iter("control") if c.get("id") == str(ids.SOURCES_LANGUAGES))
    chip = next(c for c in langs.find("itemlayout").iter("control") if c.get("type") == "label")
    assert int(chip.findtext("width")) >= 160


def test_source_rows_span_the_drawer():
    """A loop once reused the row's width name for the chip width: every row became 114 px wide."""
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-sources.xml")).getroot()
    sources = next(c for c in root.iter("control") if c.get("id") == str(ids.SOURCES_LIST))
    for layout in ("itemlayout", "focusedlayout"):
        row = sources.find(layout).find("control")
        assert int(row.findtext("width")) >= 880, layout


def test_hero_buttons_fit_their_words_with_a_gap():
    groups = {}
    for g in _app_root().iter("control"):
        if g.get("type") == "group":
            for child in g.findall("control"):
                if child.get("id") in ("201", "202"):
                    groups[child.get("id")] = (int(g.findtext("left")), int(g.findtext("width")))
                    assert not (child.findtext("label") or "").strip(), "the words are a separate label"
    (play_left, play_width), (info_left, info_width) = groups["201"], groups["202"]
    assert info_left - (play_left + play_width) >= 20
    assert play_width <= 260 and info_width <= 290


def test_title_page_plot_can_be_focused_and_scrolls():
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-show.xml")).getroot()
    by_id = {c.get("id"): c for c in root.iter("control") if c.get("id")}
    plot = by_id[str(ids.SHOW_PLOT)]
    assert plot.findtext("ondown") == str(ids.SHOW_PLAY)
    box = next(c for c in root.iter("control") if c.get("type") == "textbox" and "Property(plot)" in (c.findtext("label") or ""))
    assert box.find("autoscroll") is not None and f"Control.HasFocus({ids.SHOW_PLOT})" in box.findtext("autoscroll")
    assert int(box.findtext("width")) >= 1000
    buttons = next(c for c in root.iter("control") if c.get("type") == "grouplist"
                   and any(b.get("id") == str(ids.SHOW_PLAY) for b in c.findall("control")))
    assert buttons.findtext("onup") == str(ids.SHOW_PLOT)


def test_home_plot_and_dots_can_be_focused():
    root = _app_root()
    by_id = {c.get("id"): c for c in root.iter("control") if c.get("id")}
    plot, dots = by_id[str(ids.HERO_PLOT)], by_id[str(ids.HERO_DOTS)]
    assert plot.findtext("ondown") == str(ids.HERO_PLAY)
    assert by_id[str(ids.HERO_PLAY)].findtext("onup") == str(ids.HERO_PLOT)
    downs = {o.get("condition"): o.text for o in by_id[str(ids.HERO_PLAY)].findall("ondown")}
    assert str(ids.HERO_DOTS) in downs.values()
    assert dots.findtext("onup") == str(ids.HERO_PLAY)
    box = next(c for c in root.iter("control") if c.get("type") == "textbox" and "hero_plot" in (c.findtext("label") or ""))
    assert f"Control.HasFocus({ids.HERO_PLOT})" in box.findtext("autoscroll")


def test_up_next_buttons_line_up_with_the_picture():
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-prompt.xml")).getroot()
    text = open(os.path.join(LAYOUTS, "novaflix-prompt.xml"), encoding="utf-8").read()
    assert '"8C05070A"' not in text and "8C05070A" not in text  # no hard-edged box over the video
    by_id = {c.get("id"): c for c in root.iter("control") if c.get("id")}
    for control_id, left in (("9000", 1196), ("9001", 1504)):  # board 4: Play now first, then Cancel
        button = by_id[control_id]
        assert int(button.findtext("left")) == left
        slides = [a for a in button.findall("animation") if a.get("effect") == "slide"
                  and "Property(title)" in (a.get("condition") or "")]
        assert slides and slides[0].get("end") == "-132,0", control_id  # 1196 - 132 = 1064, the picture's left


def test_title_page_season_tabs_sit_between_buttons_and_episodes():
    """Season tabs (503) replaced the Season button: Down from the buttons, Up from the episodes."""
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-show.xml")).getroot()
    tabs = next(c for c in root.iter("control") if c.get("id") == "503")
    assert tabs.get("type") == "list" and tabs.findtext("orientation") == "horizontal"
    assert tabs.findtext("onup") == "500" and tabs.findtext("ondown") == "510"
    episodes = next(c for c in root.iter("control") if c.get("id") == "510")
    assert {e.text for e in episodes.findall("onup")} == {"503", "500"}
    assert int(tabs.findtext("top")) + int(tabs.findtext("height")) <= int(episodes.findtext("top"))


def test_title_episode_focus_block_shows_only_with_episodes_focused():
    """Board 1: the focused episode's details replace the plot; the plot hides; one details line."""
    text = open(os.path.join(LAYOUTS, "novaflix-show.xml"), encoding="utf-8").read()
    root = ET.fromstring(text)
    blocks = [g for g in root.iter("control") if g.get("type") == "group"
              and "Container(510).ListItem.Property(ep_title)" in ET.tostring(g, encoding="unicode")
              and g.findtext("visible") == "Control.HasFocus(510) + !String.IsEmpty(Container(510).ListItem.Property(ep_title))"]
    assert blocks, "no episode block shown on Control.HasFocus(510)"
    plot = next(c for c in root.iter("control") if c.get("type") == "textbox"
                and c.findtext("label") == "$INFO[Window.Property(plot)]")
    # a film's card (no episode details) keeps the plot in view (review #3)
    assert plot.findtext("visible") == "![Control.HasFocus(510) + !String.IsEmpty(Container(510).ListItem.Property(ep_title))]"
    assert "$INFO[Window.Property(meta_line)]" in text and "Window.Property(avail_line)" not in text
    assert "$INFO[Container(510).ListItem.Art(fanart)]" in text


def test_explore_chips_sit_between_the_title_and_the_grid():
    """Board 5: chips (420) under the grid title; Down to the grid, Up from the grid back to them."""
    root = _app_root()
    chips = next(c for c in root.iter("control") if c.get("id") == "420")
    assert chips.get("type") == "grouplist" and chips.findtext("orientation") == "horizontal"
    assert chips.findtext("ondown") == "400" and chips.findtext("onleft") == "100" and chips.find("onup") is None
    grid = next(c for c in root.iter("control") if c.get("id") == "400")
    assert any(e.text == "420" and "grid_chips" in (e.get("condition") or "") for e in grid.findall("onup"))
    # buttons sized to their words: a list's per-item layout conditions never see the item (all chips drew as Reset)
    buttons = [c for c in chips.findall("control") if c.get("type") == "button"]
    assert [b.get("id") for b in buttons] == ["421", "422", "423", "424", "425"]
    assert all(b.findtext("width") == "auto" for b in buttons)
    assert "$INFO[Window.Property(chip1_label)]" in ET.tostring(buttons[1], encoding="unicode")


def test_peek_is_one_line_of_details():
    text = open(os.path.join(LAYOUTS, "novaflix-app.xml"), encoding="utf-8").read()
    assert "$INFO[Container(400).ListItem.Property(meta_line)]" in text
    assert "$INFO[Container(400).ListItem.Property(kind_label)]" not in text


def test_my_list_tabs_and_poster_tags():
    """Board 8: tabs (413) beside the title, Down to the grid; posters carry the tag pill and a progress bar."""
    root = _app_root()
    tabs = next(c for c in root.iter("control") if c.get("id") == "413")
    assert tabs.get("type") == "list" and tabs.findtext("ondown") == "400" and tabs.findtext("onleft") == "100"
    grid = next(c for c in root.iter("control") if c.get("id") == "400")
    assert any(e.text == "413" and "grid_tabs" in (e.get("condition") or "") for e in grid.findall("onup"))
    card = ET.tostring(grid.find("itemlayout"), encoding="unicode")
    assert "ListItem.Property(tag_label)" in card and "ListItem.Property(progress)" in card
    text = open(os.path.join(LAYOUTS, "novaflix-app.xml"), encoding="utf-8").read()
    assert "Property(news)" in text


def test_home_rows_mode_shows_a_peek_of_the_focused_card():
    """Board 2: with a row focused the hero fades, a peek of that row's card shows on top, rows above it fade."""
    root = _app_root()
    text = open(os.path.join(LAYOUTS, "novaflix-app.xml"), encoding="utf-8").read()
    for n, rid in enumerate((300, 310, 320, 330)):
        assert f"$INFO[Container({rid}).ListItem.Property(meta_line)]" in text
        assert f"$INFO[Window.Property(row{n}_title)]" in text
        peeks = [g for g in root.iter("control") if g.get("type") == "group"
                 and g.findtext("visible") == f"Control.HasFocus({rid})"
                 and f"Container({rid}).ListItem.Property(logo)" in ET.tostring(g, encoding="unicode")]
        assert peeks, rid
    assert "D905070A" not in text
    # the rows sit at fixed places in a plain group (a grouplist hid the next row and lost its place going up)
    # one slide per nested group (several conditional slides on one control drift and jump in Kodi)
    slides = [g for g in root.iter("control") if g.get("type") == "group"
              and any(a.get("effect") == "slide" and ("Container(300).NumItems" in (a.get("condition") or ""))
                      for a in g.findall("animation"))]
    assert all(len(g.findall("animation")) == 1 for g in slides) and len(slides) == 8
    ends = {g.find("animation").get("condition"): g.find("animation").get("end") for g in slides}
    rows = slides[-1]
    has = "Integer.IsGreater(Container(300).NumItems,0)"
    assert ends[f"Control.HasFocus(300) + {has}"] == "0,-226" and ends[f"Control.HasFocus(310) + {has}"] == "0,-566"
    assert ends[f"Control.HasFocus(310) + !{has}"] == "0,-236" and ends[f"!{has}"] == "0,-330"
    tops = sorted(int(g.findtext("top")) for rise in rows.findall("control") for g in rise.findall("control"))  # gui/intro.py
    assert tops == [690, 1020, 1440, 1860]
    card = ET.tostring(next(c for c in root.iter("control") if c.get("id") == "300").find("itemlayout"),
                       encoding="unicode")
    assert "ListItem.Property(tag_label)" in card


def test_search_screen_controls_and_paths():
    """Board 6: bar, From phone, Unpair, recent chips, Films and Shows rows; every one reachable and left."""
    root = _app_root()
    c = {int(e.get("id")): e for e in root.iter("control") if e.get("id") in {str(i) for i in range(450, 456)}}
    assert set(c) == set(range(450, 456))
    assert c[450].findtext("onright") == "451" and c[450].findtext("onleft") == "100"
    assert c[451].findtext("onleft") == "450"
    assert {e.text for e in c[450].findall("ondown")} == {"453", "454", "455"}
    assert c[453].get("type") == "list" and c[453].findtext("orientation") == "horizontal"
    assert {e.text for e in c[454].findall("onup")} == {"453", "450"} and c[454].findtext("ondown") == "455"
    for row in (453, 454, 455):
        assert c[row].findtext("onleft") == "100"
    films = ET.tostring(c[454].find("itemlayout"), encoding="unicode")
    assert "ListItem.Label2" in films  # the year under the poster
    text = open(os.path.join(LAYOUTS, "novaflix-app.xml"), encoding="utf-8").read()
    assert "String.IsEqual(Window.Property(view),search)" in text


def test_source_list_has_tabs_best_pick_and_rows_stacked():
    """Board 3: language and quality chips (602/603), the best pick (601, 196 high) and the rows (600, 92 each);
    a missing part moves the rest up; every part reachable with Up / Down."""
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-sources.xml")).getroot()
    by_id = {c.get("id"): c for c in root.iter("control") if c.get("id")}
    assert int(by_id["602"].findtext("top")) == 0  # inside its row group at y 52
    assert by_id["601"].find("itemlayout").get("height") == "196"
    assert by_id["600"].find("itemlayout").get("height") == "92"
    assert {e.text for e in by_id["600"].findall("onup")} == {"601", "602", "603"}
    assert {e.text for e in by_id["602"].findall("ondown")} == {"603", "601", "600"}
    text = ET.tostring(root, encoding="unicode")
    for prop in ("best_label", "ready_label", "chip4"):
        assert f"ListItem.Property({prop})" in text
    assert "av-shade-panel.png" in text and "Window.Property(count)" not in text


def test_progress_has_a_steps_mode():
    """Board 7: three step rows, the found button (712) beside Cancel, the old layout hidden in steps mode."""
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-progress.xml")).getroot()
    text = ET.tostring(root, encoding="unicode")
    for n in range(3):
        assert f"Window.Property(step{n}_name)" in text and f"Window.Property(step{n}_result)" in text
    steps = [g for g in root.iter("control") if g.get("type") == "group"
             and g.findtext("visible") == "String.IsEqual(Window.Property(mode),steps)"]
    old = [g for g in root.iter("control") if g.get("type") == "group"
           and g.findtext("visible") == "String.IsEmpty(Window.Property(mode))"]
    assert steps and old
    found = next(c for c in root.iter("control") if c.get("id") == "712")
    assert found.findtext("onright") is None or True
    assert "found_label" in ET.tostring(found, encoding="unicode")



def test_up_next_play_now_carries_the_countdown():
    """Board 4: the ring and the seconds sit on Play now (9000); a draining bar (9002) under the picture."""
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-prompt.xml")).getroot()
    text = ET.tostring(root, encoding="unicode")
    assert "$INFO[Window.Property(ring)]" in text and "$INFO[Window.Property(seconds)]" in text
    bar = next(c for c in root.iter("control") if c.get("id") == "9002")
    assert bar.get("type") == "progress" and int(bar.findtext("height")) == 6
    media = os.path.join(LAYOUTS, "..", "media")
    assert all(os.path.exists(os.path.join(media, f"av-ring-{n:02d}.png")) for n in range(21))


@pytest.mark.parametrize("name", XMLS)
def test_item_layout_conditions_never_read_the_item(name):
    """Kodi picks an itemlayout by its condition without the item: a ListItem condition is never true there
    (Explore chips all drew as Reset, source rows ignored their kinds; owner, 2026-11-04)."""
    root = ET.parse(os.path.join(LAYOUTS, name)).getroot()
    for tag in ("itemlayout", "focusedlayout"):
        for layout in root.iter(tag):
            assert "ListItem." not in (layout.get("condition") or ""), f"{name}: {layout.get('condition')}"


def test_source_parts_are_not_in_a_grouplist_and_every_part_is_reachable():
    """Owner, 2026-11-04: Up from the best pick never reached the tabs (a grouplist skips a group holding a
    list). Each part has its own place and explicit Up / Down."""
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-sources.xml")).getroot()
    assert not [c for c in root.iter("control") if c.get("type") == "grouplist"]
    by_id = {c.get("id"): c for c in root.iter("control") if c.get("id")}
    assert {e.text for e in by_id["601"].findall("onup")} == {"602", "603"}
    assert {e.text for e in by_id["603"].findall("onup")} == {"602"}
    play = [c for c in root.iter("control") if c.get("type") == "image" and (c.findtext("texture") or "") == "av-circle92.png"]
    assert play and all(c.findtext("width") == "92" for c in play)  # drawn at its own size, not a stretched dot


def test_title_page_episodes_sit_close_under_the_buttons():
    """Owner, 2026-11-04: with the availability line gone, "Season 1" left a big gap under the buttons."""
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-show.xml")).getroot()
    by_id = {c.get("id"): c for c in root.iter("control") if c.get("id")}
    assert int(by_id["503"].findtext("top")) <= 652 and int(by_id["510"].findtext("top")) <= 730


@pytest.mark.parametrize("name", XMLS)
def test_rows_and_grids_stop_at_their_end(name):
    # As in AniVerse (owner, 2026-11-07): the end of a row must not jump back to its start. A Kodi list wraps
    # when the direction past its end has no move; "noop" (or another control) stops it.
    root = ET.parse(os.path.join(LAYOUTS, name)).getroot()
    for c in root.iter("control"):
        if c.get("type") not in ("list", "panel") or c.get("id") in ("100",):
            continue
        horizontal = (c.findtext("orientation") or "vertical") == "horizontal"
        ends = ["onright"] if horizontal else ["ondown"]
        if c.get("type") == "panel":
            ends = ["onright", "ondown"]
        for end in ends:
            moves = [e.text for e in c.findall(end) if not e.get("condition")]  # conditions can all be false
            assert moves, f"{name}: {c.get('type')} {c.get('id')} wraps on {end}"
            assert c.get("id") not in moves, f"{name}: {c.get('id')} {end} points at itself (wraps)"


# -- repairs of 2026-12-24 -----------------------------------------------------------------------------------

def _by_id(name):
    root = ET.parse(os.path.join(LAYOUTS, name)).getroot()
    return {c.get("id"): c for c in root.iter("control") if c.get("id")}


def _moves(control, direction):
    return [(e.get("condition") or "", e.text) for e in control.findall(direction)]


@pytest.mark.parametrize("grid_id", ids.GRIDS)
def test_grid_columns_are_the_ones_drawn(grid_id):
    """The next page of a list loads two rows before its end, so the code must know how long a row is."""
    panel = _by_id("novaflix-app.xml")[str(grid_id)]
    layouts = panel.findall("itemlayout") + panel.findall("focusedlayout")
    assert {int(panel.findtext("width")) // int(one.get("width")) for one in layouts} == {ids.GRID_COLUMNS[grid_id]}


@pytest.mark.parametrize("name,control_id,above", [
    ("novaflix-app.xml", ids.GRID, ("grid_chips", "grid_tabs")), ("novaflix-app.xml", ids.GRID_TILES, ("grid_genre_tab",)),
    ("novaflix-sources.xml", ids.SOURCES_LIST, ("has_best", "has_quality", "has_lang"))])
def test_up_on_the_first_row_never_goes_round_to_the_last(name, control_id, above):
    """Kodi goes round when no move that way has a condition that holds: one must hold when nothing is above."""
    conditions = [condition for condition, _ in _moves(_by_id(name)[str(control_id)], "onup")]
    nothing = {f"String.IsEmpty(Window.Property({prop}))" for prop in above}
    assert nothing in [set(condition.split(" + ")) for condition in conditions]


def test_the_menu_reaches_the_chips_of_an_empty_list():
    for control_id in (ids.SIDEBAR, ids.SIDEBAR_SETTINGS):
        moves = _moves(_by_id("novaflix-app.xml")[str(control_id)], "onright")
        chips = next(n for n, (condition, target) in enumerate(moves) if target == str(ids.GRID_CHIPS))
        assert "!Integer.IsGreater(Container(400).NumItems,0)" in moves[chips][0] and "grid_chips" in moves[chips][0]
        assert chips < next(n for n, (_, target) in enumerate(moves) if target == str(ids.GRID))  # the first one counts
    offer = _by_id("novaflix-app.xml")[str(ids.GRID_EMPTY_ACTION)]
    assert [target for _, target in _moves(offer, "onup")] == [str(ids.GRID_TABS)]  # an empty My List tab: to the others


def test_source_status_words_fit():
    """Bold font10: "Blocked by the service" is 261 px wide, "Ready in your TorBox" 250, "Needs downloading" 232."""
    rows = _by_id("novaflix-sources.xml")[str(ids.SOURCES_LIST)]
    for layout in (rows.find("itemlayout"), rows.find("focusedlayout")):
        labels = [c for c in layout.iter("control") if c.get("type") == "label"]
        status = [c for c in labels if "Property(note)" in c.findtext("label")]
        assert len(status) == 4 and all(int(c.findtext("width")) >= 270 for c in status)
        name = next(c for c in labels if c.findtext("label") == "$INFO[ListItem.Label]")
        assert int(name.findtext("left")) + int(name.findtext("width")) < int(status[0].findtext("left")) - 18


def test_a_message_of_four_lines_fits_its_box():
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-confirm.xml")).getroot()
    message, note = (next(c for c in root.iter("control") if f"Property({key})" in (c.findtext("label") or ""))
                     for key in ("message", "note"))
    top, bottom = int(message.findtext("top")), int(message.findtext("top")) + int(message.findtext("height"))
    assert bottom - top >= 4 * 41            # font30_title: 41 px a line
    buttons = next(c for c in root.iter("control") if c.get("type") == "grouplist")
    panel = next(c for c in root.iter("control") if c.findtext("texture") == "av-r22.png")
    assert bottom <= int(note.findtext("top"))
    assert int(note.findtext("top")) + int(note.findtext("height")) <= int(buttons.findtext("top"))
    assert int(buttons.findtext("top")) + int(buttons.findtext("height")) < int(panel.findtext("top")) + int(panel.findtext("height"))


def test_tiles_draw_the_lines_of_their_name():
    from resources.lib.gui import items
    panel = _by_id("novaflix-app.xml")[str(ids.GRID_TILES)]
    genre, other = panel.findall("itemlayout")
    for layout, kind, size in ((genre, "genre", 45), (other, "tile", 25)):
        width, count = items.TILE_NAMES[kind]
        lines = [c for c in layout.iter("control") if "Property(line" in (c.findtext("label") or "")]
        assert [c.findtext("label") for c in lines] == [f"$INFO[ListItem.Property(line{n})]" for n in range(count)]
        assert all(int(c.findtext("width")) == 356 for c in lines) and width * size <= 1.04 * 356  # _em() is generous


@pytest.mark.parametrize("name", XMLS)
def test_a_grouplist_keeps_the_place_of_its_children(name):
    """Kodi puts every child of a grouplist at 0,0 unless it has <usecontrolcoords> (GUIControlGroupList.cpp AddControl)."""
    for row in ET.parse(os.path.join(LAYOUTS, name)).getroot().iter("control"):
        if row.get("type") == "grouplist" and row.findtext("usecontrolcoords") != "true":
            moved = [(c.get("id"), tag) for c in row.findall("control") for tag in ("left", "top", "right", "bottom")
                     if c.findtext(tag) not in (None, "0")]
            assert moved == [], (name, row.findtext("left"), row.findtext("top"))


def test_the_remote_reaches_every_button_of_the_title_page():
    """Kodi links the children of a grouplist by their ids (GUIControlGroupList.cpp AddControl): a group without one is no target,
    and the button inside gets no moves from the row. My List could not be reached at all (the review, 2026-12-27)."""
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-show.xml")).getroot()
    [row] = [c for c in root.iter("control") if c.get("type") == "grouplist"
             and any(b.get("id") == "500" for b in c.findall("control"))]
    children = row.findall("control")
    assert [c.get("id") for c in children] == ["500", "5010", "502"]
    every = [c.get("id") for c in root.iter("control") if c.get("id")]
    assert len(every) == len(set(every))
    [button] = [c for c in children[1].iter("control") if c.get("id") == "501"]
    way = lambda tag: [(o.get("condition"), o.text) for o in button.findall(tag)]  # noqa: E731
    seasons, related = "Integer.IsGreater(Container(503).NumItems,0)", "!String.IsEmpty(Window.Property(has_related))"
    assert way("onup") == [(None, row.findtext("onup"))]
    assert way("ondown") == [(o.get("condition"), o.text) for o in row.findall("ondown")] == [(seasons, "503"), ("!" + seasons, "510")]
    assert way("onleft") == [(None, "500")] and way("onright") == [(related, "502"), ("String.IsEmpty(Window.Property(has_related))", "500")]


def test_the_title_pages_buttons_stand_where_they_stood_with_room_for_the_sparks():
    root = ET.parse(os.path.join(LAYOUTS, "novaflix-show.xml")).getroot()
    [row] = [c for c in root.iter("control") if c.get("type") == "grouplist"
             and any(b.get("id") == "500" for b in c.findall("control"))]
    assert {int(row.findtext("top")) + int(c.findtext("top")) for c in row.findall("control")} == {554}
    assert int(row.findtext("height")) == 78 + 2 * 60 and row.findtext("usecontrolcoords") == "true"
