# tools/gen_layouts.py
"""Writes the generated sections of the NovaFlix layouts (Cinematic UI, 0.4.0).

Kodi add-on skins cannot use <include>, so parts that repeat (the sidebar's row kinds, the
poster and wide item layouts of every row) are written here once and spliced into the XML
between <!-- gen:NAME --> and <!-- /gen:NAME --> markers.

Usage:  .venv\\Scripts\\python tools\\gen_layouts.py
tests/test_layouts.py::test_generated_sections_are_current fails when a file is out of date.
"""

import functools
import os
import re

try:
    from tools import layout_parts as parts, motion_screens
    from tools.layout_parts import STAMP, _visible, group, img, lbl, lines, neg, one_move, pop
except ImportError:
    import layout_parts as parts
    import motion_screens
    from layout_parts import STAMP, _visible, group, img, lbl, lines, neg, one_move, pop

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
LAYOUTS = os.path.join(ROOT, "plugin.video.novaflix", "resources", "skins", "Default", "1080i")

# Colours (plan: Global Constraints)
GROUND, S1, S2, S3 = "FF05070A", "FF0C1015", "FF141A21", "FF1E2630"
INK, INK2, INK3 = "FFFFFFFF", "FFD3D8DF", "FF8F98A4"
CYAN, CYAN_HI, CYAN_INK = "FF00A6D6", "FF35CDF5", "FF001820"
OK, WARN, BAD = "FF3FD28F", "FFF5B04F", "FFFF6B7A"
TRACK, CLEAR = "40FFFFFF", "00FFFFFF"   # the ground of a progress bar; nothing at all
# NovaFlix's look for the big moves it shares with AniVerse (tools/motion_screens.py)
LOOK = motion_screens.Look(ground=GROUND, surface=S2, accent=CYAN, ink=INK, ink2=INK2, ink3=INK3, ok=OK, track="33FFFFFF")
intro_rise = motion_screens.intro_rise
# ... and for its small ones (tools/layout_parts.py)
MOTION_FULL = "String.IsEqual(Window.Property(motion),full)"   # gui/motion.py: the big animations are on
MOVES_NOW = parts.moves_now("novaflix")
wave_card = functools.partial(parts.wave_card, moving=MOVES_NOW)
bar_runs = functools.partial(parts.bar_runs, moving=MOVES_NOW)
sparks = functools.partial(parts.sparks, accent=CYAN_HI, ink=INK)
stamp = functools.partial(parts.stamp, disc=OK, tick=GROUND)

# ControlGroup(9100).HasFocus without an id never turned true on Kodi 21: test the two controls
MENU_OPEN = "[Control.HasFocus(100) | Control.HasFocus(101)]"
VIEW_TARGETS = [  # (condition, control) the sidebar and Settings hand focus to on Right
    ("String.IsEqual(Window.Property(view),home) + String.IsEmpty(Window.Property(offline))", 201),
    ("String.IsEqual(Window.Property(view),home) + !String.IsEmpty(Window.Property(offline))", 340),
    ("String.IsEqual(Window.Property(view),grid) + !String.IsEmpty(Window.Property(grid_empty_action))", 410),
    ("String.IsEqual(Window.Property(view),grid) + !String.IsEmpty(Window.Property(grid_panel))", 401),
    # no title matches the filters: the chips (an empty grid cannot take focus)
    ("String.IsEqual(Window.Property(view),grid) + !String.IsEmpty(Window.Property(grid_chips)) + "
     "!Integer.IsGreater(Container(400).NumItems,0)", 420),
    ("String.IsEqual(Window.Property(view),grid)", 400),
    ("String.IsEqual(Window.Property(view),related)", 800),
    ("String.IsEqual(Window.Property(view),search)", 450),
]


# -- XML helpers -----------------------------------------------------------------------------------

def onright():
    return "".join(f'<onright condition="{cond}">{target}</onright>' for cond, target in VIEW_TARGETS)


# -- sidebar: icon rail that opens into the menu ---------------------------------------------------

def _is(kind):
    return f"String.IsEqual(ListItem.Property(kind),{kind})"


ACTIVE = "!String.IsEmpty(ListItem.Property(active))"
IDLE = "String.IsEmpty(ListItem.Property(active))"
EXPLORE_HERE = "String.IsEqual(Window.Property(current_group),explore)"


def _sidebar_row(focused):
    """One row layout. `focused`: the focusedlayout, which only looks focused while the list has focus."""
    me = "Control.HasFocus(100)" if focused else "false"
    not_me = "!Control.HasFocus(100)" if focused else "true"
    icon = "$INFO[ListItem.Property(icon)]"
    rows = []
    for kind in ("main", "explore"):
        here = ACTIVE if kind == "main" else EXPLORE_HERE
        away = IDLE if kind == "main" else "!" + EXPLORE_HERE
        k = _is(kind)
        rows += [
            # icon: white while focused, cyan for the page shown (menu open) / white (rail), grey otherwise
            img(41, 15, 30, 30, icon, INK, visible=f"{k} + {me}"),
            img(41, 15, 30, 30, icon, CYAN, visible=f"{k} + {not_me} + {here} + {MENU_OPEN}"),
            img(41, 15, 30, 30, icon, INK, visible=f"{k} + {not_me} + {here} + !{MENU_OPEN}"),
            img(41, 15, 30, 30, icon, INK3, visible=f"{k} + {not_me} + {away}"),
            # the rail's mark under the page shown
            img(53, 50, 6, 6, "av-dot.png", CYAN, visible=f"{k} + {here} + !{MENU_OPEN}"),
            # labels, only while the menu is open
            lbl(96, 0, 300, 60, "font30_title", INK, "$INFO[ListItem.Label]", visible=f"{k} + {me}"),
            lbl(96, 0, 300, 60, "font13", INK, "$INFO[ListItem.Label]",
                visible=f"{k} + {not_me} + {here} + {MENU_OPEN}"),
            lbl(96, 0, 300, 60, "font13", INK3, "$INFO[ListItem.Label]",
                visible=f"{k} + {not_me} + {away} + {MENU_OPEN}"),
        ]
    k = _is("sub")
    # Explore was just opened (gui/app.py _fill_sidebar): the arrow turns, the entries come down one after another
    turned = one_move("Conditional", 'type="rotate" start="180" end="0" center="364,30" time="200" tween="cubic" easing="out"',
                      condition=f"String.IsEqual(ListItem.Property(wave),open) + {MOVES_NOW}", reversible=False) if focused else ""
    entries = [
        lbl(110, 0, 290, 60, "font13", INK, "$INFO[ListItem.Label]", visible=f"{k} + {me}"),
        lbl(110, 0, 290, 60, "font12", INK, "$INFO[ListItem.Label]",
            visible=f"{k} + {not_me} + {ACTIVE} + {MENU_OPEN}"),
        lbl(110, 0, 290, 60, "font12", INK3, "$INFO[ListItem.Label]",
            visible=f"{k} + {not_me} + {IDLE} + {MENU_OPEN}"),
    ]
    rows += entries if focused else [wave_card(lines(*entries), 420, 60, False, turns=7, step=28, rise=-22, time=190, start=30)]
    rows += [
        # Explore's open / closed chevron
        img(352, 18, 24, 24, "av-icon-expand_more.png", INK3,
            visible=f"{_is('explore')} + String.IsEmpty(Window.Property(explore_open)) + {MENU_OPEN}"),
        img(352, 18, 24, 24, "av-icon-expand_less.png", INK3,
            visible=f"{_is('explore')} + !String.IsEmpty(Window.Property(explore_open)) + {MENU_OPEN}", extra=turned),
    ]
    if focused:
        rows.insert(0, img(0, 12, 5, 36, "av-white.png", CYAN, visible=me))
    return "\n".join(rows)


def sidebar():
    return lines(
        '<!-- Closed: a 112 px rail of icons over the page. Open (focus in group 9100): a dark fade from the left,',
        '     labels beside the icons, the page dimmed and pushed right (each view group animates on the same',
        '     condition). List 100 rows: main entries, Explore, and Explore\'s lists while it is open. -->',
        img(0, 0, 1920, 1080, "av-shade-menu.png", visible=MENU_OPEN,
            extra='<animation effect="fade" start="0" end="100" time="250">Visible</animation>'
                  '<animation effect="fade" start="100" end="0" time="200">Hidden</animation>'),
        img(30, 40, 52, 52, "av-logo.png", extra="<aspectratio>keep</aspectratio>"),
        lbl(98, 40, 320, 52, "font30_title", INK, "NOVA[COLOR " + CYAN + "]FLIX[/COLOR]", visible=MENU_OPEN,
            extra='<animation effect="fade" start="0" end="100" time="200">Visible</animation>'),
        '<control type="group" id="9100">',
        '<control type="list" id="100">',
        "<left>0</left><top>160</top><width>420</width><height>800</height>",
        '<orientation>vertical</orientation><scrolltime tween="quadratic" easing="out">120</scrolltime>',
        "<ondown>101</ondown>" + onright(),
        '<itemlayout width="420" height="60">',
        _sidebar_row(focused=False),
        "</itemlayout>",
        '<focusedlayout width="420" height="60">',
        _sidebar_row(focused=True),
        "</focusedlayout>",
        "</control>",
        '<!-- Settings, at the bottom (opens the Settings menu: add-on settings, My TorBox) -->',
        '<control type="button" id="101">',
        "<left>0</left><top>990</top><width>420</width><height>60</height>",
        '<texturefocus colordiffuse="00FFFFFF">av-white.png</texturefocus>'
        '<texturenofocus colordiffuse="00FFFFFF">av-white.png</texturenofocus>',
        "<label></label><onup>100</onup>" + onright(),
        "</control>",
        "</control>",
        img(0, 1002, 5, 36, "av-white.png", CYAN, visible="Control.HasFocus(101)"),
        img(41, 1005, 30, 30, "av-icon-settings.png", INK, visible="Control.HasFocus(101)"),
        img(41, 1005, 30, 30, "av-icon-settings.png", INK3, visible="!Control.HasFocus(101)"),
        lbl(96, 990, 300, 60, "font30_title", INK, "$INFO[Window.Property(settings_label)]",
            visible="Control.HasFocus(101)"),
        lbl(96, 990, 300, 60, "font13", INK3, "$INFO[Window.Property(settings_label)]",
            visible=f"!Control.HasFocus(101) + {MENU_OPEN}"),
    )


def menu_push():
    """Added to each view's outer group: the page dims and moves right while the menu is open."""
    return ('<animation type="Conditional" condition="' + MENU_OPEN + '" reversible="true">'
            '<effect type="fade" start="100" end="45" time="250"/>'
            '<effect type="slide" start="0,0" end="40,0" time="250" tween="cubic" easing="out"/></animation>')


# -- shared pieces -------------------------------------------------------------------------------------

X = 184             # content left edge on every app-window view
PAD = 18            # room around a card inside its row for the focus ring and zoom (rows clip)
PULSE = '<animation effect="fade" start="55" end="100" time="900" pulse="true" condition="true">Conditional</animation>'
SPIN = '<animation effect="rotate" end="-360" center="auto" time="900" loop="true" condition="true">Conditional</animation>'


def zoom_when(condition, percent, center):
    return (f'<animation effect="zoom" start="100" end="{percent}" time="150" center="auto" '
            f'condition="{condition}" reversible="true">Conditional</animation>')


def pill_button(control_id, left, top, width, label, primary, nav, icon=None):
    """A 66 px pill. primary: white fill and dark text; else a translucent white fill. Focus: a cyan
    ring and 105 % zoom (both in the group, so they move together). The words are their own label:
    a button's text inset counts on both sides, which made the pills far wider than their words."""
    fill, text = ("FFFFFFFF", GROUND) if primary else ("24FFFFFF", INK)
    parts = [
        img(-6, -6, width + 12, 78, "av-pill78-ring.png", CYAN, border=39, visible=f"Control.HasFocus({control_id})"),
        f'<control type="button" id="{control_id}"><left>0</left><top>0</top><width>{width}</width><height>66</height>'
        f'<texturefocus border="33" colordiffuse="{fill}">av-pill66.png</texturefocus>'
        f'<texturenofocus border="33" colordiffuse="{fill}">av-pill66.png</texturenofocus>'
        f"<label></label>{nav}</control>",
    ]
    if icon:
        parts += [img(28, 18, 30, 30, icon, CYAN if primary else INK),
                  lbl(70, 0, width - 84, 66, "font30_title", text, label)]
    else:
        parts.append(lbl(16, 0, width - 32, 66, "font30_title", text, label, align="center"))
    return group(left, top, width, 66, "\n".join(parts),
                 extra=zoom_when(f"Control.HasFocus({control_id})", 105, "auto"))


def labelled_fields(top, fields, source="Window.Property({})"):
    """Grey titles over values, laid out left to right; a field with no value hides, title and all.
    fields: (title label, property, width). source: the infolabel pattern the property is read from."""
    items = []
    for title, prop, width in fields:
        info = source.format(prop)
        items.append(group(0, 0, width, 64, lines(
            lbl(0, 0, width, 24, "font10", INK3, title, aligny="top"),
            lbl(0, 26, width, 38, "font13", INK2, f"$INFO[{info}]", aligny="top")),
            visible=f"!String.IsEmpty({info})"))
    return lines(f'<control type="grouplist"><left>{X}</left><top>{top}</top><width>1200</width><height>64</height>'
                 '<orientation>horizontal</orientation><itemgap>30</itemgap><usecontrolwidth>true</usecontrolwidth>',
                 "\n".join(items), "</control>")


# -- cards ---------------------------------------------------------------------------------------------

def _wide_art(width, height):
    mask = "av-mask-wide10.png"
    return lines(
        img(0, 0, width, height, "av-r10.png", S2, border=10),
        img(0, 0, width, height, "$INFO[ListItem.Art(thumb)]", visible="!String.IsEmpty(ListItem.Property(has_wide))",
            extra=f'<aspectratio>scale</aspectratio>').replace("<texture>", f'<texture diffuse="{mask}" background="true">'),
        img(0, 0, width, height, "$INFO[ListItem.Art(poster)]", visible="String.IsEmpty(ListItem.Property(has_wide))",
            extra='<aspectratio>scale</aspectratio>').replace("<texture>", f'<texture diffuse="{mask}" background="true">'),
        img(0, 0, width, height, "av-shade-card.png").replace("<texture>", f'<texture diffuse="{mask}">'),
    )


AVAIL_DOTS = (("available", OK), ("upcoming", WARN), ("sub_only", INK2), ("unavailable", BAD),
              ("unknown", INK3), ("checking", INK3))


# (tag, text colour, pill width): small coloured words on the same see-through dark as the watched tick
EPISODE_TAGS = (("next", CYAN_HI, 96), ("new", OK, 58), ("upcoming", INK2, 116))


def tag_pill(left, top, prop="tag", tags=EPISODE_TAGS):
    """The one tag look everywhere: small coloured words on the watched tick's see-through dark. prop: "was_tag" is the one a
    card had before it moves on (gui/cards.py)."""
    out = []
    for tag, ink, tag_w in tags:
        here = f"String.IsEqual(ListItem.Property({prop}),{tag})"
        out += [img(left, top, tag_w, 32, "av-pill32.png", "B305070A", border=16, visible=here),
                lbl(left, top, tag_w, 32, "font_flag", ink,
                    f"[B][UPPERCASE]$INFO[ListItem.Property({prop}_label)][/UPPERCASE][/B]", align="center", visible=here)]
    return out


def card_progress(left, top, width):
    """A started film or episode: a thin cyan bar (ListItem.Property(progress), 0-100)."""
    return (f'<control type="progress"><left>{left}</left><top>{top}</top><width>{width}</width><height>4</height>'
            '<info>ListItem.Property(progress)</info>'
            '<texturebg border="2" colordiffuse="40FFFFFF">av-bar.png</texturebg>'
            f'<midtexture border="2" colordiffuse="{CYAN}">av-bar.png</midtexture>'
            '<visible>Integer.IsGreater(ListItem.Property(progress),0)</visible></control>')


# -- what moves on a card after a video (gui/cards.py watched_motion, continue_motion; Animations on Full) --

ME = "ListItem.Property"
JUST_WATCHED = f"[String.IsEqual({ME}(just_watched),true) + {MOVES_NOW}]"
MOVING_BAR = f"[!String.IsEmpty({ME}(bar_from)) + {MOVES_NOW}]"
TAG_LEFT = f"[!String.IsEmpty({ME}(was_tag)) + {MOVES_NOW}]"
FLIPS = f"[String.IsEqual({ME}(flip),true) + {MOVES_NOW}]"
TAG_COMES = f"[String.IsEqual({ME}(tag_moves),true) + {MOVES_NOW}]"
WATCHED = "String.IsEqual(ListItem.Property(watched),true)"
STARTED = "Integer.IsGreater(ListItem.Property(played),0)"


def _once(when, *effects):
    """One move of a card. Not reversible: the end of the move (MOVES_NOW) leaves the plain card."""
    return one_move("Conditional", *effects, condition=when, reversible=False)


def _fade(start, end, delay, time):
    return f'type="fade" start="{start}" end="{end}" delay="{delay}" time="{time}"'


def played_bar(width, height, visible, ground=True):
    """The bar of a started film or episode. Without its ground: CLEAR, or Kodi fills in the skin's light one."""
    return (f'<control type="progress"><left>20</left><top>{height - 16}</top><width>{width - 40}</width><height>4</height>'
            '<info>ListItem.Property(played)</info>'
            f'<texturebg border="2" colordiffuse="{TRACK if ground else CLEAR}">av-bar.png</texturebg>'
            f'<midtexture border="2" colordiffuse="{CYAN}">av-bar.png</midtexture><visible>{visible}</visible></control>')


def _moving_bar(width, height, visible=MOVING_BAR):
    """The bar from where it was: the fill (the full width once watched, and then it goes) zoomed from bar_from %."""
    fill = group(0, 0, width, height, lines(
        played_bar(width, height, f"!{JUST_WATCHED} + {STARTED}", ground=False),
        img(20, height - 16, width - 40, 4, "av-bar.png", CYAN, border=2, visible=JUST_WATCHED)),
                 extra=bar_runs(20, height - 16, 250, 300))
    return group(0, 0, width, height, lines(img(20, height - 16, width - 40, 4, "av-bar.png", TRACK, border=2), fill),
                 visible=visible, extra=_once(JUST_WATCHED, _fade(100, 0, 640, 200)))


def _watched_tick(width, height):
    """The tick in the corner; and once, when the episode has just been watched, the stamp it comes from."""
    corner = group(0, 0, width, height, lines(
        img(width - 46, 14, 32, 32, "av-dot.png", "B305070A", visible=WATCHED),
        img(width - 42, 18, 24, 24, "av-icon-check_circle.png", OK, visible=WATCHED)), extra=_once(JUST_WATCHED, _fade(0, 100, 680, 60)))
    x, y = width // 2, height // 2
    # The slide is listed first, so the zoom about the middle leaves the middle where the slide takes it: the corner.
    leaves = _once(JUST_WATCHED, f'type="slide" start="0,0" end="{width - 30 - x},{30 - y}" delay="480" time="220" tween="cubic" easing="inout"',
                   f'type="zoom" start="100" end="{32 * 100 // STAMP}" center="{x},{y}" delay="480" time="220" tween="cubic" easing="inout"')
    big = group(0, 0, width, height, group(0, 0, width, height, stamp(width, height, JUST_WATCHED), extra=leaves),
                visible=JUST_WATCHED, extra=_once(JUST_WATCHED, _fade(100, 0, 690, 60)))
    return lines(corner, big)


def _moving_tags(width, height):
    """The card's tag, faded in when UP NEXT arrives here; and the one it had, fading out, when it left."""
    was = tag_pill(14, 14, "was_tag", [t for t in EPISODE_TAGS if t[0] == "next"])
    return [group(0, 0, width, height, lines(*tag_pill(14, 14)), extra=_once(TAG_COMES, _fade(0, 100, 680, 200))),
            group(0, 0, width, height, lines(*was), visible=TAG_LEFT, extra=_once(TAG_LEFT, _fade(100, 0, 600, 150)))]


def _wide_words(width, height, focused, line="ListItem.Label2", avail="avail"):
    """The title, and under it the line with the dot of its availability."""
    return [
        lbl(20, height - 92, width - 40, 40, "font13", INK, "[B]$INFO[ListItem.Label][/B]",
            extra="<scroll>true</scroll>" if focused else ""),
        *[img(20, height - 42, 10, 10, "av-dot.png", colour, visible=f"String.IsEqual({ME}({avail}),{state})")
          for state, colour in AVAIL_DOTS],
        lbl(20, height - 56, width - 40, 36, "font12", INK2, f"$INFO[{line}]", visible=f"String.IsEmpty({ME}({avail}))"),
        lbl(38, height - 56, width - 58, 36, "font12", INK2, f"$INFO[{line}]", visible=f"!String.IsEmpty({ME}({avail}))"),
    ]


def _two_faces(width, height, focused, ring, body):
    """Home's card after a video. The next episode is known: the old face gets its tick and turns away, the new one comes round
    in its place. A flat turn, by width: Kodi sees rotatey from the middle of the screen, and a card at its left edge goes askew.
    A finished film (or a show with nothing more): the tick lands and the card fades away; then the row closes the gap."""
    turn = f'type="zoom" center="{width // 2},{height // 2}" tween="cubic"'
    old = group(0, 0, width, height, lines(
        *ring, _wide_art(width, height), *_wide_words(width, height, focused, f"{ME}(was_line)", "was_avail"),
        *tag_pill(14, 14, "was_tag"),
        img(20, height - 16, width - 40, 4, "av-bar.png", TRACK, border=2),
        group(0, 0, width, height, img(20, height - 16, width - 40, 4, "av-bar.png", CYAN, border=2),
              extra=bar_runs(20, height - 16, 200, 300)),
        stamp(width, height, FLIPS)), visible=FLIPS, extra=_once(
            FLIPS, f'{turn} easing="in" start="100,100" end="1,100" delay="620" time="180"', _fade(100, 0, 800, 1)))
    new = group(0, 0, width, height, lines(*ring, *body), extra=_once(
        FLIPS, f'{turn} easing="out" start="1,100" end="100,100" delay="800" time="240"', _fade(0, 100, 800, 1)))
    tick = group(0, 0, width, height, stamp(width, height, JUST_WATCHED), visible=JUST_WATCHED)
    return group(0, 0, width, height, lines(new, old, tick), extra=_once(JUST_WATCHED, _fade(100, 0, 760, 240)))


def wide_card(width, height, focused, episode=False, cid=None, turns_over=False):
    """Continue Watching / episodes: the picture with its title, details and progress over it. episode: a card of the title
    page, which gets its tick and its bar with a move. turns_over: Home's (_two_faces)."""
    moving_bar = MOVING_BAR if episode else f"[{MOVING_BAR} + {neg(FLIPS)}]"
    body = [
        _wide_art(width, height),
        *_wide_words(width, height, focused),
        played_bar(width, height, f"{STARTED} + {neg(moving_bar)}" if episode or turns_over else STARTED),
    ]
    if episode or turns_over:
        body.append(_moving_bar(width, height, moving_bar))
    if episode:  # an announced episode, not aired yet: dimmed
        body.insert(1, img(0, 0, width, height, "av-white.png", "8C05070A",
                           visible="String.IsEqual(ListItem.Property(tag),upcoming)"
                           ).replace("<texture", '<texture diffuse="av-mask-wide10.png"', 1))
    body += _moving_tags(width, height) if episode else tag_pill(14, 14)  # Up next (cyan), New (green), Upcoming (grey)
    if episode:  # watched episodes: dimmed, with a check
        dim = img(0, 0, width, height, "av-white.png", "8C05070A", visible=WATCHED).replace(
            "<texture", '<texture diffuse="av-mask-wide10.png"', 1)
        body.insert(1, group(0, 0, width, height, dim, extra=_once(JUST_WATCHED, _fade(0, 100, 480, 220))))
        body.append(_watched_tick(width, height))
    ring = [img(-6, -6, width + 12, height + 12, "av-r10-ring.png", INK, border=10,
                visible=f"Control.HasFocus({cid})")] if focused else []
    body = [_two_faces(width, height, focused, ring, body)] if turns_over else ring + body
    if focused:
        return group(PAD, 16, width, height, "\n".join(body), extra=zoom_when(f"Control.HasFocus({cid})", 104, "auto"))
    return group(PAD, 16, width, height, "\n".join(body))


def poster_card(width, height, focused, cid=None):
    """A poster; View All is drawn on a surface."""
    mask = "av-mask-poster10.png"
    more = "String.IsEqual(ListItem.Property(kind),more)"
    body = [
        img(0, 0, width, height, "av-r10.png", S2, border=10),
        lbl(16, 16, width - 32, height - 32, "font12", INK2, "$INFO[ListItem.Label]", aligny="center", align="center",
            visible=f"!{more} + String.IsEmpty(ListItem.Art(poster))", extra="<wrapmultiline>true</wrapmultiline>"),
        img(0, 0, width, height, "$INFO[ListItem.Art(poster)]", visible=f"!{more}",
            extra="<aspectratio>scale</aspectratio>").replace("<texture>", f'<texture diffuse="{mask}" background="true">'),
        img(width // 2 - 32, height // 2 - 70, 64, 64, "av-icon-chevron_right.png", CYAN, visible=more),
        lbl(14, height // 2 + 6, width - 28, 70, "font12", INK, "$INFO[ListItem.Label]", align="center", aligny="top",
            visible=more, extra="<wrapmultiline>true</wrapmultiline>"),
        img(12, 12, 130, 32, "av-pill32.png", "D9000000", border=16, visible="!String.IsEmpty(ListItem.Property(dub))"),
        lbl(12, 12, 130, 32, "font10", INK, "$INFO[ListItem.Property(dub)]", align="center",
            visible="!String.IsEmpty(ListItem.Property(dub))"),
        *tag_pill(10, 10),
        card_progress(12, height - 16, width - 24),
    ]
    if focused:
        body.insert(0, img(-6, -6, width + 12, height + 12, "av-r10-ring.png", INK, border=10,
                           visible=f"Control.HasFocus({cid})"))
        return group(PAD, 16, width, height, "\n".join(body), extra=zoom_when(f"Control.HasFocus({cid})", 104, "auto"))
    return group(PAD, 16, width, height, "\n".join(body))


def card_list(control_id, left, top, width, kind, nav, item_gap=20, wave=False):
    """A horizontal row of `kind` cards ('wide' 420x236: Home's Continue Watching; or 'poster' 200x300). wave: its cards arrive
    one after another when the page opens."""
    cw, ch = (420, 236) if kind == "wide" else (200, 300)
    look = functools.partial(wide_card, turns_over=True) if kind == "wide" else poster_card
    height = ch + 30

    def build(width, card_height, focused, cid):
        card = look(width, card_height, focused, cid=cid)
        return wave_card(card, width + item_gap, height, focused) if wave else card
    return lines(
        f'<control type="list" id="{control_id}"><left>{left}</left><top>{top}</top><width>{width}</width>'
        f'<height>{height}</height><orientation>horizontal</orientation>'
        f'<scrolltime tween="quadratic" easing="out">200</scrolltime>{nav}',
        f'<itemlayout width="{cw + item_gap}" height="{height}">', build(cw, ch, False, cid=control_id), "</itemlayout>",
        f'<focusedlayout width="{cw + item_gap}" height="{height}">', build(cw, ch, True, cid=control_id), "</focusedlayout>",
        "</control>")


# -- Home -----------------------------------------------------------------------------------------------

def _nav(**moves):
    out = []
    for direction, target in moves.items():
        if isinstance(target, list):
            out += [f'<on{direction} condition="{c}">{t}</on{direction}>' for c, t in target]
        else:
            out.append(f"<on{direction}>{target}</on{direction}>")
    return "".join(out)


HAS_CONTINUE = "Integer.IsGreater(Container(300).NumItems,0)"
MANY_HEROES = "Integer.IsGreater(Window.Property(hero_count),1)"
# from the hero buttons: the dots when there are several featured titles, else the first row
HERO_DOWN = [(MANY_HEROES, 204), (f"!{MANY_HEROES} + {HAS_CONTINUE}", 300), (f"!{MANY_HEROES} + !{HAS_CONTINUE}", 310)]
HERO_UP = [(MANY_HEROES, 204), ("!" + MANY_HEROES, 201)]
HAS_HERO_PLOT = "!String.IsEmpty(Window.Property(hero_plot))"
HERO_FOCUS = "[Control.HasFocus(201) | Control.HasFocus(202) | Control.HasFocus(300)]"


def _hero_dots():
    items = []
    for n in range(5):
        here = f"String.IsEqual(Window.Property(hero_index),{n})"
        exists = f"Integer.IsGreater(Window.Property(hero_count),{n})"
        items.append(img(0, 0, 28, 8, "av-bar.png", INK, border=3, visible=f"{here} + {exists}"))
        items.append(img(0, 0, 8, 8, "av-dot.png", "47FFFFFF", visible=f"!{here} + {exists}"))
    focus = "Control.HasFocus(204)"
    rows = [(HAS_CONTINUE, 300), ("!" + HAS_CONTINUE, 310)]
    return lines(
        # focusable: Left / Right step through the featured titles (gui/home.py), Down to the rows
        img(X - 16, 630, 136, 44, "av-pill44.png", S2, border=22, visible=focus),
        img(X - 21, 625, 146, 54, "av-pill54-ring.png", CYAN, border=27, visible=focus),
        f'<control type="button" id="204"><left>{X - 16}</left><top>630</top><width>136</width><height>44</height>'
        '<texturefocus colordiffuse="00FFFFFF">av-white.png</texturefocus>'
        '<texturenofocus colordiffuse="00FFFFFF">av-white.png</texturenofocus>'
        f'<label></label>{_nav(up=201, down=rows, left=204, right=204)}'
        f'<visible>{MANY_HEROES}</visible></control>',
        f'<control type="grouplist"><left>{X}</left><top>648</top><width>400</width><height>8</height>'
        '<orientation>horizontal</orientation><itemgap>8</itemgap><usecontrolwidth>true</usecontrolwidth>',
        "\n".join(items), "</control>")


def _row_title(n, top):
    return lines(lbl(X, top, 1200, 44, "font30_title", INK2, f"$INFO[Window.Property(row{n}_title)]"),
                 lbl(X, top + 44, 1200, 36, "font12", INK3, f"$INFO[Window.Property(row{n}_status)]",
                     visible=f"!String.IsEmpty(Window.Property(row{n}_status))"))


HOME_ROW_IDS = (300, 310, 320, 330)
ROW_TOPS = (690, 1020, 1440, 1860)       # Continue Watching 330 high, poster rows 420
ROW_TITLE_OFFSETS = (6, 16, 16, 16)
FOCUSED_ROW_TITLE_Y = 470


def _rows_slides():
    """One slide per wrapping group, each for one focus state. Several conditional slides on one control do
    not add up in Kodi: the rows drifted and jumped (owner, 2026-11-04). Nested, each group moves on its own and
    the moves add up; only one is on at a time, so going from one row to the next is one smooth glide."""
    out = [f'<animation effect="slide" start="0,0" end="0,-{ROW_TOPS[1] - ROW_TOPS[0]}" time="0" '
           f'condition="!{HAS_CONTINUE}">Conditional</animation>']
    for n, rid in enumerate(HOME_ROW_IDS):
        title_y = ROW_TOPS[n] + ROW_TITLE_OFFSETS[n]
        for has, shift in ((HAS_CONTINUE, 0), ("!" + HAS_CONTINUE, ROW_TOPS[1] - ROW_TOPS[0])):
            if rid == 300 and shift:
                continue  # no Continue Watching row to focus
            dy = FOCUSED_ROW_TITLE_Y - (title_y - shift)
            # linear: one row's slide plays backwards while the next one's plays forwards; with an easing the two
            # curves differ and the rows jerked up then back (owner, 2026-11-04). Linear sums to one even glide.
            out.append(f'<animation effect="slide" start="0,0" end="0,{dy}" time="240" tween="linear" '
                       f'condition="Control.HasFocus({rid}) + {has}" reversible="true">Conditional</animation>')
    return out


def _nested(content, animations):
    """content inside one full-screen group per animation, the first animation outermost."""
    for animation in reversed(animations):
        content = group(0, 0, 1920, 1080, content, extra=animation)
    return content


def _fade_above(rid):
    """A row hides while a row below it has focus (the peek sits where it would be)."""
    below = " | ".join(f"Control.HasFocus({b})" for b in HOME_ROW_IDS if b > rid)
    return (f'<animation effect="fade" start="100" end="0" time="200" condition="{below}" '
            'reversible="true">Conditional</animation>')


def home_peeks():
    """Board 2: per row, the focused card's picture, row name, logo (or name), one line of details and plot."""
    out = []
    for n, rid in enumerate(HOME_ROW_IDS):
        item = f"Container({rid}).ListItem"
        has_logo = f"!String.IsEmpty({item}.Property(logo))"
        out.append(group(0, 0, 1920, 1080, lines(
            img(0, 0, 1920, 1080, f"$INFO[{item}.Art(fanart)]",
                extra="<aspectratio>scale</aspectratio><fadetime>300</fadetime>").replace(
                "<texture>", '<texture background="true">'),
            img(0, 0, 1920, 1080, "av-vignette.png"),
            img(0, 0, 1920, 1080, "av-shade-hero.png"),
            img(0, 0, 1920, 1080, "av-shade-bottom.png"),
            lbl(X, 120, 1000, 36, "font12", CYAN_HI, f"[B]$INFO[Window.Property(row{n}_title)][/B]"),
            img(X, 164, 760, 125, f"$INFO[{item}.Property(logo)]", visible=has_logo,
                extra='<aspectratio align="left" aligny="bottom">keep</aspectratio><fadetime>300</fadetime>').replace(
                "<texture>", '<texture background="true">'),
            lbl(X, 164, 1300, 125, "font52_title", INK, f"$INFO[{item}.Label]", aligny="bottom", visible=neg(has_logo)),
            lbl(X, 300, 1500, 40, "font12", INK2, f"$INFO[{item}.Property(meta_line)]"),
            f'<control type="textbox"><left>{X}</left><top>348</top><width>960</width><height>70</height>'
            f'<font>font12</font><textcolor>{INK2}</textcolor><label>$INFO[{item}.Property(plot)]</label></control>',
        ), visible=f"Control.HasFocus({rid})",
            extra='<animation effect="fade" time="200">VisibleChange</animation>'))
    return out


def home():
    has_art = "!String.IsEmpty(Window.Property(hero_art))"
    logo = "!String.IsEmpty(Window.Property(hero_logo))"
    rows_focus = "[Control.HasFocus(300) | Control.HasFocus(310) | Control.HasFocus(320) | Control.HasFocus(330)]"
    hero = lines(
        lbl(X, 160, 1000, 36, "font12", CYAN_HI, "[B]$INFO[Window.Property(featured)][/B]",
            visible="!String.IsEmpty(Window.Property(hero_title))"),
        img(X, 200, 760, 125, "$INFO[Window.Property(hero_logo)]", visible=logo,
            extra='<aspectratio align="left" aligny="bottom">keep</aspectratio><fadetime>300</fadetime>').replace(
            "<texture>", '<texture background="true">'),
        lbl(X, 200, 1100, 125, "font52_title", INK, "$INFO[Window.Property(hero_title)]", aligny="bottom",
            visible=neg(logo)),
        labelled_fields(345, [("$ADDON[plugin.video.novaflix 30510]", "hero_rating", 110),
                              ("$ADDON[plugin.video.novaflix 30511]", "hero_year", 100),
                              ("$ADDON[plugin.video.novaflix 30512]", "hero_kind", 140),
                              ("$ADDON[plugin.video.novaflix 30513]", "hero_genres", 420)]),
        # the plot: Up from the buttons focuses it and it scrolls through the whole text
        img(X - 16, 414, 932, 122, "av-r10.png", "B3141A21", border=10, visible="Control.HasFocus(203)"),
        img(X - 19, 411, 938, 128, "av-r10-ring.png", CYAN, border=10, visible="Control.HasFocus(203)"),
        f'<control type="button" id="203"><left>{X - 16}</left><top>414</top><width>932</width><height>122</height>'
        '<texturefocus colordiffuse="00FFFFFF">av-white.png</texturefocus>'
        '<texturenofocus colordiffuse="00FFFFFF">av-white.png</texturenofocus>'
        f'<label></label>{_nav(down=201, left=100, right=203)}<visible>{HAS_HERO_PLOT}</visible></control>',
        f'<control type="textbox"><left>{X}</left><top>424</top><width>900</width><height>102</height>'
        f'<font>font12</font><textcolor>{INK2}</textcolor><label>$INFO[Window.Property(hero_plot)]</label>'
        '<autoscroll delay="1500" time="2500" repeat="4000">Control.HasFocus(203)</autoscroll></control>',
        pill_button(201, X, 562, 250, "$INFO[Window.Property(play_label)]", True,
                    _nav(left=100, right=202, up=[(HAS_HERO_PLOT, 203)], down=HERO_DOWN),
                    icon="av-icon-play_arrow.png"),
        pill_button(202, X + 274, 562, 280, "$INFO[Window.Property(info_label)]", False,
                    _nav(left=201, up=[(HAS_HERO_PLOT, 203)], down=HERO_DOWN), icon="av-icon-info.png"),
        _hero_dots(),
    )
    rows = lines(
        intro_rise(group(0, ROW_TOPS[0], 1920, 330, lines(_row_title(0, 6), card_list(
            300, X - PAD, 50, 1920 - X + PAD, "wide", _nav(left=100, up=HERO_UP, down=310))),
                         visible=HAS_CONTINUE, extra=_fade_above(300)), 1),
        intro_rise(group(0, ROW_TOPS[1], 1920, 420, lines(_row_title(1, 16), card_list(
            310, X - PAD, 60, 1920 - X + PAD, "poster",
            _nav(left=100, up=[(HAS_CONTINUE, 300), (f"!{HAS_CONTINUE} + {MANY_HEROES}", 204),
                               (f"!{HAS_CONTINUE} + !{MANY_HEROES}", 201)], down=320))), extra=_fade_above(310)), 2),
        intro_rise(group(0, ROW_TOPS[2], 1920, 420, lines(_row_title(2, 16), card_list(
            320, X - PAD, 60, 1920 - X + PAD, "poster", _nav(left=100, up=310, down=330))), extra=_fade_above(320)), 3),
        intro_rise(group(0, ROW_TOPS[3], 1920, 420, lines(_row_title(3, 16), card_list(
            330, X - PAD, 60, 1920 - X + PAD, "poster", _nav(left=100, up=320)))), 4),
    )
    skeleton = lines(*[img(l, t, w, h, "av-r10.png", S2, border=10, extra=PULSE) for l, t, w, h in (
        (X, 170, 200, 24), (X, 214, 560, 96), (X, 345, 460, 56), (X, 430, 620, 22), (X, 466, 540, 22),
        (X, 562, 250, 66), (X + 268, 562, 270, 66), (X, 702, 420, 236), (X + 440, 702, 420, 236),
        (X + 880, 702, 420, 236), (X + 1320, 702, 420, 236))])
    return lines(
        '<!-- the hero picture stays behind the page; the rows scroll over it, darker once focus leaves the hero -->',
        img(0, 0, 1920, 1080, "$INFO[Window.Property(hero_art)]",
            extra='<aspectratio>scale</aspectratio><fadetime>400</fadetime>').replace(
            "<texture>", '<texture background="true">'),
        img(0, 0, 1920, 1080, "av-white.png", "B305070A", visible="!String.IsEmpty(Window.Property(hero_dark))"),
        img(0, 0, 1920, 1080, "av-vignette.png"),
        img(0, 0, 1920, 1080, "av-shade-hero.png"),
        img(0, 0, 1920, 1080, "av-shade-bottom.png"),
        '<!-- board 2: with a row focused, its focused card shows above the rows -->',
        *home_peeks(),
        intro_rise(group(0, 0, 1920, 690, hero, visible="String.IsEmpty(Window.Property(offline))",
                         extra='<animation effect="fade" start="100" end="0" time="200" '
                               f'condition="{rows_focus}" reversible="true">Conditional</animation>'), 0),
        # The rows at fixed places (a grouplist only draws what fits inside it and keeps its own scroll, which
        # left the next row hidden and the rows out of place on the way back up). Without Continue Watching the
        # rows move up into its place; with a row focused its title lands at y 470 under the peek.
        _nested(rows, _rows_slides()),
        '<!-- first load: the page\'s own shapes, softly pulsing -->',
        group(0, 0, 1920, 1080, skeleton, visible="String.IsEmpty(Window.Property(hero_title)) + "
                                                  "String.IsEmpty(Window.Property(offline))"),
        '<!-- offline -->',
        group(0, 0, 1920, 1080, lines(
            img(902, 300, 116, 116, "av-dot.png", S2),
            img(934, 332, 52, 52, "av-icon-cancel.png", INK3),
            lbl(X, 450, 1920 - 2 * X, 90, "font52_title", INK, "$ADDON[plugin.video.novaflix 30241]", align="center"),
            lbl(X, 548, 1920 - 2 * X, 44, "font13", INK2, "$INFO[Window.Property(offline)]", align="center"),
            pill_button(340, 835, 630, 250, "$INFO[Window.Property(retry_label)]", True, _nav(left=100)),
        ), visible="!String.IsEmpty(Window.Property(offline))"),
    )


# -- Grid -----------------------------------------------------------------------------------------------

def _addon(string_id):
    return f"$ADDON[plugin.video.novaflix {string_id}]"


PEEK_FIELDS = [(_addon(30510), "rating", 110), (_addon(30511), "year", 100), (_addon(30512), "kind_label", 140),
               (_addon(30513), "genres", 420)]


def peek(container, top=150, text_extra=""):
    """The focused card's picture, title, one line of details and two lines of plot above a grid or rows."""
    item = f"Container({container}).ListItem"
    return lines(
        # the whole screen, faded like Home's hero, so no edge shows behind the posters
        img(0, 0, 1920, 1080, f"$INFO[{item}.Art(fanart)]",
            extra='<aspectratio>scale</aspectratio><fadetime>300</fadetime>').replace(
            "<texture>", '<texture background="true">'),
        img(0, 0, 1920, 1080, "av-vignette.png"),
        img(0, 0, 1920, 1080, "av-shade-hero.png"),
        img(0, 0, 1920, 1080, "av-shade-bottom.png"),
        group(0, 0, 1920, 1080, lines(
            lbl(X, top, 1300, 76, "font52_title", INK, f"$INFO[{item}.Label]"),
            lbl(X, top + 80, 1500, 40, "font12", INK2,
                f"$INFO[{item}.Property(news),[COLOR {OK}][B],[/B][/COLOR] · ]$INFO[{item}.Property(meta_line)]"),
            f'<control type="textbox"><left>{X}</left><top>{top + 128}</top><width>1000</width><height>70</height>'
            f'<font>font12</font><textcolor>{INK2}</textcolor><label>$INFO[{item}.Property(plot)]</label></control>',
        ), extra=text_extra),
    )


CHIPS_ON = "!String.IsEmpty(Window.Property(grid_chips))"
TABS_ON = "!String.IsEmpty(Window.Property(grid_tabs))"
OFFER_ON = "!String.IsEmpty(Window.Property(grid_empty_action))"


def _grid_tab(focused):
    """Board 8: one My List tab; the open one white, the focused one ringed."""
    me = "Control.HasFocus(413)" if focused else "false"
    here = "String.IsEqual(ListItem.Property(state),set)"
    parts = [img(0, 0, 190, 52, "av-pill52.png", INK, border=26, visible=here),
             img(0, 0, 190, 52, "av-pill52.png", S3 if focused else S2, border=26, visible="!" + here),
             lbl(0, 0, 190, 52, "font10", GROUND, "[B]$INFO[ListItem.Label][/B]", align="center", visible=here),
             lbl(0, 0, 190, 52, "font10", INK2, "[B]$INFO[ListItem.Label][/B]", align="center", visible="!" + here)]
    if focused:
        parts.insert(0, img(-5, -5, 200, 62, "av-pill62-ring.png", CYAN, border=31, visible=me))
        return group(16, 14, 190, 52, "\n".join(parts), extra=zoom_when(me, 105, "auto"))
    return group(16, 14, 190, 52, "\n".join(parts))


def grid_tabs():
    return lines(
        f'<control type="list" id="413"><left>444</left><top>38</top><width>900</width><height>80</height>',
        f'<orientation>horizontal</orientation>{_nav(down=[(neg(OFFER_ON), 400), (OFFER_ON, 410)], left=100)}',
        '<itemlayout width="202" height="80">', _grid_tab(False), "</itemlayout>",
        '<focusedlayout width="202" height="80">', _grid_tab(True), "</focusedlayout>",
        f"<visible>{TABS_ON}</visible></control>")
def _chip_button(control_id, label, visible, texture="av-chip.png", fill=S2, text=INK):
    """An Explore chip: a button sized to its words, 52 px pill (the texture's fill is inset 5 px for the ring)."""
    return (f'<control type="button" id="{control_id}"><width min="130" max="460">auto</width><height>62</height>'
            '<font>font10</font><align>center</align><aligny>center</aligny><textoffsetx>26</textoffsetx>'
            f'<textcolor>{text}</textcolor><focusedcolor>{GROUND}</focusedcolor>'
            '<texturefocus border="31">av-chip-focus.png</texturefocus>'
            f'<texturenofocus border="31" colordiffuse="{fill}">{texture}</texturenofocus>'
            f'<label>{label}</label>'
            '<animation effect="zoom" start="100" end="105" time="150" center="auto">Focus</animation>'
            f"{_visible(visible)}</control>")


def explore_chips():
    """Board 5: Sort / Genre / Year / Rating chips, each showing its choice, then Reset once one is made."""
    chips = [_chip_button(421 + n, f"$INFO[Window.Property(chip{n}_label)]",
                          f"!String.IsEmpty(Window.Property(chip{n}_label))") for n in range(4)]
    chips.append(_chip_button(425, "[B]$INFO[Window.Property(grid_reset_label)][/B]",
                              "!String.IsEmpty(Window.Property(grid_reset))", texture="av-chip-line.png", fill=INK3,
                              text=INK2))
    return lines(
        f'<control type="grouplist" id="420"><left>{X - 5}</left><top>114</top><width>1640</width><height>62</height>'
        '<orientation>horizontal</orientation><itemgap>2</itemgap><ondown>400</ondown><onleft>100</onleft>',
        *chips,
        f"<visible>{CHIPS_ON}</visible></control>")


def name_lines(count, left, bottom, width, step, height, font, focused):
    """A tile's name over `count` lines that end `bottom` px down (gui/cards.py tile_lines); the last one scrolls."""
    return [lbl(left, bottom - height - step * (count - 1 - n), width, height, font, INK,
                f"$INFO[ListItem.Property(line{n})]",
                extra="<scroll>true</scroll>" if focused and n == count - 1 else "") for n in range(count)]


def genre_card(width, height, focused, cid=None):
    """A genre: a picture from its own list under a left-to-right shade, the name large at the bottom left."""
    mask = "av-mask-wide10.png"
    body = [
        img(0, 0, width, height, "av-r10.png", S2, border=10),
        img(0, 0, width, height, "$INFO[ListItem.Art(thumb)]",
            extra="<aspectratio>scale</aspectratio><fadetime>300</fadetime>").replace(
            "<texture>", f'<texture diffuse="{mask}" background="true">'),
        img(0, 0, width, height, "av-shade-hero.png").replace("<texture>", f'<texture diffuse="{mask}">'),
        *name_lines(2, 22, height - 14, width - 44, 50, 60, "font45_title", focused),
    ]
    return _tile(width, height, body, focused, cid)


def file_card(width, height, focused, cid=None):
    """A My TorBox tile: its icon over the name, with room to tell the episodes of a folder apart."""
    return _tile(width, height, [
        img(0, 0, width, height, "av-r10.png", S2, border=10),
        img(22, 14, 32, 32, "$INFO[ListItem.Property(icon)]", INK2),
        *name_lines(3, 22, height - 10, width - 44, 32, 32, "font12", focused),
    ], focused, cid)


def _tile(width, height, body, focused, cid):
    if focused:
        body = [img(-6, -6, width + 12, height + 12, "av-r10-ring.png", INK, border=10,
                    visible=f"Control.HasFocus({cid})")] + body
        return group(PAD, 16, width, height, "\n".join(body), extra=zoom_when(f"Control.HasFocus({cid})", 104, "auto"))
    return group(PAD, 16, width, height, "\n".join(body))


GENRES_SHOWN = "!String.IsEmpty(Window.Property(grid_genre_tab))"
SEARCH_ART = "av-search-backdrop.jpg"  # the concept's Shinjuku street (CC BY-SA 4.0, media/LICENSE-backdrop.txt)

HAS_RECENT = "!String.IsEmpty(Window.Property(search_has_recent))"
HAS_FILMS = "Integer.IsGreater(Container(454).NumItems,0)"
HAS_SHOWS = "Integer.IsGreater(Container(455).NumItems,0)"


def _recent_chip(width, focused):
    me = "Control.HasFocus(453)" if focused else "false"
    parts = [img(0, 0, width, 42, "av-pill42.png", INK, border=21, visible=me),
             img(0, 0, width, 42, "av-pill42.png", S2, border=21, visible=neg(me)),
             lbl(0, 0, width, 42, "font10", GROUND, "$INFO[ListItem.Label]", align="center", visible=me),
             lbl(0, 0, width, 42, "font10", INK2, "$INFO[ListItem.Label]", align="center", visible=neg(me))]
    if focused:
        parts.insert(0, img(-5, -5, width + 10, 52, "av-pill52-ring.png", CYAN, border=26, visible=me))
    return group(16, 14, width, 42, "\n".join(parts))


def _captioned_poster(width, height, focused, cid):
    """A result: the poster with its title and year under it."""
    card = poster_card(width, height, focused, cid=cid)
    return lines(card,
                 lbl(PAD, 16 + height + 10, width, 30, "font10", INK, "[B]$INFO[ListItem.Label][/B]",
                     extra="<scroll>true</scroll>" if focused else ""),
                 lbl(PAD, 16 + height + 40, width, 28, "font10", INK3, "$INFO[ListItem.Label2]"))


def _results_row(control_id, top, nav):
    return lines(
        f'<control type="list" id="{control_id}"><left>{X - PAD}</left><top>{top}</top><width>{1920 - X + PAD}</width>'
        f'<height>400</height><orientation>horizontal</orientation>'
        f'<scrolltime tween="quadratic" easing="out">200</scrolltime>{nav}',
        '<itemlayout width="220" height="400">', wave_card(_captioned_poster(200, 300, False, control_id), 220, 400, False),
        "</itemlayout>",
        '<focusedlayout width="220" height="400">', wave_card(_captioned_poster(200, 300, True, control_id), 220, 400, True),
        "</focusedlayout>",
        "</control>")


def _bar_button(control_id, left, width, texture, nav, visible=None):
    return (f'<control type="button" id="{control_id}"><left>{left}</left><top>58</top><width>{width}</width>'
            f'<height>84</height><texturefocus border="42">av-{texture}-focus.png</texturefocus>'
            f'<texturenofocus border="42">av-{texture}.png</texturenofocus><label></label>{nav}{_visible(visible)}</control>')


def search_view():
    """Board 6: the search bar with From phone (and Unpair) beside it, recent searches, Films and Shows rows."""
    paired = "!String.IsEmpty(Window.Property(search_paired))"
    has_query = "!String.IsEmpty(Window.Property(search_query))"
    down_from_bar = [(HAS_RECENT, 453), (f"{neg(HAS_RECENT)} + {HAS_FILMS}", 454),
                     (f"{neg(HAS_RECENT)} + !{HAS_FILMS}", 455)]
    # one width for every recent search (a list's per-item layout conditions never see the item)
    chips = ['<itemlayout width="272" height="70">', _recent_chip(260, False), "</itemlayout>",
             '<focusedlayout width="272" height="70">', _recent_chip(260, True), "</focusedlayout>"]
    return lines(
        img(0, 0, 1920, 1080, SEARCH_ART, extra="<aspectratio>scale</aspectratio>"),
        img(0, 0, 1920, 1080, "av-shade-search.png"),
        # the bar
        _bar_button(450, X - 6, 992, "searchbar", _nav(left=100, right=451, down=down_from_bar)),
        img(X + 22, 84, 32, 32, "av-icon-search.png", INK2),
        lbl(X + 72, 64, 700, 72, "font13", INK, "$INFO[Window.Property(search_query)]", visible=has_query),
        lbl(X + 72, 64, 700, 72, "font13", INK3, "$INFO[Window.Property(search_placeholder)]",
            visible=neg(has_query)),
        lbl(X + 600, 64, 340, 72, "font10", INK3, "$INFO[Window.Property(search_hint)]", align="right"),
        # From phone, Unpair
        _bar_button(451, X + 994, 340, "btn84", _nav(left=450, right=[(paired, 452)], down=down_from_bar)),
        img(X + 1024, 86, 28, 28, "av-icon-smartphone.png", INK),
        lbl(X + 1064, 64, 260, 72, "font13", INK, "[B]$INFO[Window.Property(search_phone_label)][/B]"),
        group(0, 0, 1920, 1080, lines(
            _bar_button(452, X + 1342, 300, "btn84", _nav(left=451, down=down_from_bar)),
            lbl(X + 1372, 64, 260, 72, "font13", INK, "[B]$INFO[Window.Property(search_unpair_label)][/B]"),
        ), visible=paired),
        # recent searches
        lbl(X, 162, 100, 42, "font10", INK3, "$INFO[Window.Property(search_recent_label)]", visible=HAS_RECENT),
        f'<control type="list" id="453"><left>{X + 84}</left><top>148</top><width>{1920 - X - 100}</width>'
        '<height>70</height><orientation>horizontal</orientation>'
        + _nav(up=450, left=100, down=[(HAS_FILMS, 454), (f"!{HAS_FILMS}", 455)]),
        *chips,
        "</control>",
        # results
        lbl(X, 240, 1200, 44, "font30_title", INK2, "$INFO[Window.Property(search_films_title)]"),
        _results_row(454, 276, _nav(left=100, up=[(HAS_RECENT, 453), (neg(HAS_RECENT), 450)], down=455)),
        # Shows: under Films, or in its place when no film matched
        group(0, 0, 1920, 1080, lines(
            lbl(X, 694, 1200, 44, "font30_title", INK2, "$INFO[Window.Property(search_shows_title)]"),
            _results_row(455, 730, _nav(left=100, up=[(HAS_FILMS, 454), (f"!{HAS_FILMS} + {HAS_RECENT}", 453),
                                                      (f"!{HAS_FILMS} + {neg(HAS_RECENT)}", 450)])),
        ), extra=f'<animation effect="slide" start="0,0" end="0,-454" time="0" condition="!{HAS_FILMS}">'
                 'Conditional</animation>'),
        lbl(X, 400, 1920 - 2 * X, 60, "font13", INK2, "$INFO[Window.Property(search_empty)]", align="center"),
    )


def backdrop(texture):
    """A full-screen picture under the page's shades (Search page, phone QR screen)."""
    return lines(
        img(0, 0, 1920, 1080, texture, extra="<aspectratio>scale</aspectratio><fadetime>400</fadetime>").replace(
            "<texture>", '<texture background="true">'),
        img(0, 0, 1920, 1080, "av-white.png", "4005070A"),
        img(0, 0, 1920, 1080, "av-vignette.png"),
        img(0, 0, 1920, 1080, "av-shade-hero.png"))


def genre_tabs():
    """Films / Shows at the top right of the Genres page; the open one white."""
    tabs = []
    for control_id, left, string_id, tab, nav in (
            (411, 1460, 30515, "movie", _nav(left=100, right=412, down=401)),
            (412, 1640, 30516, "tv", _nav(left=411, down=401))):
        here = f"String.IsEqual(Window.Property(grid_genre_tab),{tab})"
        tabs.append(group(left, 60, 160, 56, lines(
            img(-5, -5, 170, 66, "av-pill66-ring.png", CYAN, border=33, visible=f"Control.HasFocus({control_id})"),
            img(0, 0, 160, 56, "av-pill56.png", INK, border=28, visible=here),
            img(0, 0, 160, 56, "av-pill56.png", S2, border=28, visible="!" + here),
            f'<control type="button" id="{control_id}"><left>0</left><top>0</top><width>160</width><height>56</height>'
            '<font>font13</font><align>center</align><aligny>center</aligny>'
            f'<textcolor>{INK2}</textcolor><focusedcolor>{INK2}</focusedcolor>'
            '<texturefocus colordiffuse="00FFFFFF">av-white.png</texturefocus>'
            '<texturenofocus colordiffuse="00FFFFFF">av-white.png</texturenofocus>'
            f"<label></label>{nav}</control>",
            lbl(0, 0, 160, 56, "font13", GROUND, f"[B]{_addon(string_id)}[/B]", align="center", visible=here),
            lbl(0, 0, 160, 56, "font13", INK2, f"[B]{_addon(string_id)}[/B]", align="center", visible="!" + here)),
            extra=zoom_when(f"Control.HasFocus({control_id})", 105, "80,28")))
    return group(0, 0, 1920, 140, "\n".join(tabs), visible=GENRES_SHOWN)


def grid():
    peek_on = "!String.IsEmpty(Window.Property(grid_peek))"
    cw, ch = 180, 270
    tiles_on = "!String.IsEmpty(Window.Property(grid_panel))"
    # title pages: two rows of posters under the peek (a panel scrolls only past its last row)
    panel = lines(
        f'<control type="panel" id="400"><left>{X - PAD}</left><top>440</top><width>{1920 - X + PAD}</width><height>612</height>',
        '<orientation>vertical</orientation><scrolltime tween="quadratic" easing="out">200</scrolltime>',
        # with nothing above it, Up on the first row stays there (Kodi would go round to the last card)
        "<onleft>100</onleft>" + _nav(up=[(CHIPS_ON, 420), (TABS_ON, 413), (f"{neg(CHIPS_ON)} + {neg(TABS_ON)}", "noop")]),
        f'<itemlayout width="{cw + 22}" height="{ch + 36}">',
        wave_card(poster_card(cw, ch, False, cid=400), cw + 22, ch + 36, False), "</itemlayout>",
        f'<focusedlayout width="{cw + 22}" height="{ch + 36}">',
        wave_card(poster_card(cw, ch, True, cid=400), cw + 22, ch + 36, True), "</focusedlayout>",
        f"{_visible(neg(tiles_on))}</control>")
    # tile pages (Genres, My TorBox): the full height under the heading, 150 to 1050; four tiles across, five rows
    gw, gh = 400, 152

    def tile(build, focused):
        return wave_card(build(gw, gh, focused, cid=401), gw + 22, 180, focused, turns=4, step=84)
    tiles = lines(
        f'<control type="panel" id="401"><left>{X - PAD}</left><top>150</top><width>{1920 - X + PAD}</width><height>900</height>',
        '<orientation>vertical</orientation><scrolltime tween="quadratic" easing="out">200</scrolltime>',
        "<onleft>100</onleft>" + _nav(up=[(GENRES_SHOWN, 411), (neg(GENRES_SHOWN), "noop")]),
        f'<itemlayout width="{gw + 22}" height="180" condition="{GENRES_SHOWN}">', tile(genre_card, False),
        "</itemlayout>",
        f'<focusedlayout width="{gw + 22}" height="180" condition="{GENRES_SHOWN}">', tile(genre_card, True),
        "</focusedlayout>",
        f'<itemlayout width="{gw + 22}" height="180">', tile(file_card, False), "</itemlayout>",
        f'<focusedlayout width="{gw + 22}" height="180">', tile(file_card, True), "</focusedlayout>",
        f"{_visible(tiles_on)}</control>")
    empty = group(0, 0, 1920, 1080, lines(
        img(902, 330, 116, 116, "av-dot.png", S2),
        img(934, 362, 52, 52, "$INFO[Window.Property(grid_empty_icon)]", INK3),
        lbl(X, 480, 1920 - 2 * X, 90, "font52_title", INK, "$INFO[Window.Property(grid_empty)]", align="center"),
        f'<control type="textbox"><left>480</left><top>578</top><width>960</width><height>80</height>'
        f'<font>font13</font><textcolor>{INK2}</textcolor><align>center</align>'
        '<label>$INFO[Window.Property(grid_empty_hint)]</label></control>',
        group(0, 0, 1920, 1080, pill_button(410, 790, 680, 340, "$INFO[Window.Property(grid_empty_action)]", True,
                                            _nav(left=100, up=[(TABS_ON, 413)])), visible=OFFER_ON),
    ), visible="!String.IsEmpty(Window.Property(grid_empty))")
    skeleton = lines(*[img(X + i * 202, 534, cw, ch, "av-r10.png", S2, border=10, extra=PULSE) for i in range(8)])
    return lines(
        group(0, 0, 1920, 1080, peek(400, text_extra=(
            '<animation effect="slide" start="0,0" end="0,72" time="0" '
            f'condition="{CHIPS_ON}">Conditional</animation>')),
            visible=peek_on + " + Integer.IsGreater(Container(400).NumItems,0)"),
        lbl(X, 46, 1500, 64, "font45_title", INK, "$INFO[Window.Property(grid_title)]"),
        explore_chips(),
        grid_tabs(),
        genre_tabs(),
        panel,
        tiles,
        empty,
        group(0, 0, 1920, 1080, skeleton, visible="!String.IsEmpty(Window.Property(loading)) + "
                                                  "!Integer.IsGreater(Container(400).NumItems,0)"),
    )


def related():
    """More like this: the focused row's title in the peek, a collection row of wide cards, then posters."""
    rows_ids = (800, 810, 820, 830, 840, 850)
    peeks = [group(0, 0, 1920, 1080, peek(rid, top=140), visible=f"Control.HasFocus({rid})") for rid in rows_ids]
    rows = []
    for n, rid in enumerate(rows_ids):
        kind = "wide" if n == 0 else "poster"
        moves = {"left": 100}
        if n > 0:
            moves["up"] = rows_ids[n - 1]
        if n < len(rows_ids) - 1:
            moves["down"] = rows_ids[n + 1]
        rows.append(group(0, 0, 1920, 380, lines(
            lbl(X, 0, 1200, 44, "font30_title", INK2, f"$INFO[Window.Property(rel{n}_title)]"),
            card_list(rid, X - PAD, 44, 1920 - X + PAD, kind, _nav(**moves), wave=True)),
            visible=f"Integer.IsGreater(Container({rid}).NumItems,0)"))
    return lines(
        "\n".join(peeks),
        lbl(X, 52, 1500, 64, "font45_title", INK, "$INFO[Window.Property(related_title)]"),
        lbl(X, 116, 1500, 36, "font12", INK3, "$INFO[Window.Property(related_notice)]"),
        lbl(X, 480, 1920 - 2 * X, 60, "font13", INK2, "$INFO[Window.Property(related_status)]", align="center",
            visible="!String.IsEmpty(Window.Property(related_status))"),
        '<control type="grouplist"><left>0</left><top>500</top><width>1920</width><height>580</height>'
        '<orientation>vertical</orientation><itemgap>0</itemgap><scrolltime tween="quadratic" easing="out">260</scrolltime>',
        "\n".join(rows),
        "</control>",
    )


# -- Title page (novaflix-show.xml) -----------------------------------------------------------------

def row_button(control_id, width, label, primary, visible=None, auto=False):
    """A pill button for a grouplist row: fill and focus ring are one full-colour texture each.
    auto: the pill fits its words (Kodi sizes grouplist buttons), between 200 px and `width`."""
    name = "primary" if primary else "secondary"
    text = GROUND if primary else INK
    size = f'<width min="200" max="{width}">auto</width>' if auto else f"<width>{width}</width>"
    return (f'<control type="button" id="{control_id}">{size}<height>78</height>'
            f'<font>font30_title</font><align>center</align><aligny>center</aligny><textoffsetx>44</textoffsetx>'
            f'<textcolor>{text}</textcolor><focusedcolor>{text}</focusedcolor>'
            f'<texturefocus border="39">av-btn-{name}-focus.png</texturefocus>'
            f'<texturenofocus border="39">av-btn-{name}.png</texturenofocus>'
            f'<label>{label}</label>'
            '<animation effect="zoom" start="100" end="105" time="150" center="auto">Focus</animation>'
            f"{_visible(visible)}</control>")


HAS_SEASONS = "Integer.IsGreater(Container(503).NumItems,0)"
HAS_RELATED = "!String.IsEmpty(Window.Property(has_related))"
ON_LIST = "!String.IsEmpty(Window.Property(favourited))"
LIST_POPS = "!String.IsEmpty(Window.Property(list_pop))"   # gui/title.py: just added, Animations on Full
ROOM = 60           # the sparks around the icon stick out of the row that far, and a grouplist cuts off what sticks out
LIST_GROUP = 5010
LIST_W, LIST_ICON = 338, 28   # the pill with its 6 px for the focus ring; the words are 198 and 142 px wide (font30_title)


def list_button():
    """My List (owner, 2026-12-27): a plus and "Add to My List", or a cyan check and "In My List". The pill keeps its size, so the
    row stands still. A title just added: the check pops with sparks. The group has an id and its button names all four ways:
    Kodi links the children of a grouplist by their ids, and Right on Play would lead to no control."""
    parts_ = []
    for on, words, icon, tint, width in ((False, 30432, "av-i-plus.png", INK, 198), (True, 30583, "av-i-check.png", CYAN_HI, 142)):
        left = (LIST_W - LIST_ICON - 12 - width) // 2
        shown = ON_LIST if on else neg(ON_LIST)
        x, y = left + LIST_ICON // 2, 39
        parts_ += [img(left, y - LIST_ICON // 2, LIST_ICON, LIST_ICON, icon, tint, visible=shown, extra=pop(x, y, LIST_POPS) if on else ""),
                   lbl(left + LIST_ICON + 12, 0, width + 20, 78, "font30_title", INK, _addon(words), visible=shown)]
        if on:
            parts_.append(sparks(x, y, 34, LIST_POPS))
    return (f'<control type="group" id="{LIST_GROUP}"><top>{ROOM}</top><width>{LIST_W}</width><height>78</height>' + zoom_when("Control.HasFocus(501)", 105, "auto")
            + f'<control type="button" id="501"><left>0</left><top>0</top><width>{LIST_W}</width><height>78</height><label></label>'
            '<texturefocus border="39">av-btn-secondary-focus.png</texturefocus>'
            '<texturenofocus border="39">av-btn-secondary.png</texturenofocus>'
            + _nav(up=520, down=[(HAS_SEASONS, 503), ("!" + HAS_SEASONS, 510)], left=500,
                   right=[(HAS_RELATED, 502), (neg(HAS_RELATED), 500)]) + "</control>"
            + lines(*parts_) + "</control>")


def season_tab(focused):
    """One season pill: the open season white, the others dark; the focused one ringed and lifted."""
    here = "String.IsEqual(ListItem.Property(current),true)"
    ring = "Control.HasFocus(503)"
    parts = [img(0, 0, 180, 44, "av-pill44.png", INK, border=22, visible=here),
             img(0, 0, 180, 44, "av-pill44.png", S3 if focused else S2, border=22, visible="!" + here),
             lbl(0, 0, 180, 44, "font12", GROUND, "[B]$INFO[ListItem.Label][/B]", align="center", visible=here),
             lbl(0, 0, 180, 44, "font12", INK2, "[B]$INFO[ListItem.Label][/B]", align="center", visible="!" + here)]
    if focused:
        parts.insert(0, img(-5, -5, 190, 54, "av-pill54-ring.png", CYAN, border=27, visible=ring))
        return group(16, 14, 180, 44, "\n".join(parts), extra=zoom_when(ring, 105, "auto"))
    return group(16, 14, 180, 44, "\n".join(parts))


def season_tabs():
    return lines(
        f'<control type="list" id="503"><left>{X - 16}</left><top>650</top><width>1720</width><height>72</height>'
        '<orientation>horizontal</orientation><onup>500</onup><ondown>510</ondown>'
        '<scrolltime tween="quadratic" easing="out">200</scrolltime>',
        '<itemlayout width="196" height="72">', season_tab(False), "</itemlayout>",
        '<focusedlayout width="196" height="72">', season_tab(True), "</focusedlayout>",
        f"<visible>{HAS_SEASONS}</visible></control>")


TITLE_FIELDS = [(_addon(30510), "rating", 110), (_addon(30511), "year", 100),
                ("$INFO[Window.Property(length_label)]", "length", 170), (_addon(30513), "genres", 420)]


# an episode card has focus (a film's card has no episode details: the plot stays)
EP_FOCUS = "Control.HasFocus(510) + !String.IsEmpty(Container(510).ListItem.Property(ep_title))"
FADE_SWAP = '<animation effect="fade" time="200">VisibleChange</animation>'
EP_ITEM = "Container(510).ListItem"


def episode_focus():
    """Board 1: while an episode card has focus, its number, name, details and plot replace the plot."""
    has_avail = f"!String.IsEmpty({EP_ITEM}.Property(avail_text))"
    dots = [img(0, 0, 10, 36, "av-dot.png", colour,
                visible=f"{has_avail} + String.IsEqual({EP_ITEM}.Property(avail),{state})",
                extra="<aspectratio>keep</aspectratio>") for state, colour in AVAIL_DOTS]
    return group(0, 0, 1920, 1080, lines(
        f'<control type="grouplist"><left>{X}</left><top>384</top><width>1500</width><height>52</height>'
        '<orientation>horizontal</orientation><itemgap>16</itemgap><usecontrolwidth>true</usecontrolwidth>',
        f'<control type="label"><width>auto</width><height>52</height><font>font12</font>'
        f'<textcolor>{CYAN_HI}</textcolor><aligny>bottom</aligny>'
        f'<label>[B]$INFO[{EP_ITEM}.Property(ep_heading)][/B]</label></control>',
        f'<control type="label"><width max="1300">auto</width><height>52</height><font>font36_title</font>'
        f'<textcolor>{INK}</textcolor><aligny>bottom</aligny>'
        f'<label>$INFO[{EP_ITEM}.Property(ep_title)]</label></control>',
        "</control>",
        f'<control type="grouplist"><left>{X}</left><top>440</top><width>1500</width><height>36</height>'
        '<orientation>horizontal</orientation><itemgap>12</itemgap><usecontrolwidth>true</usecontrolwidth>',
        f'<control type="label"><width>auto</width><height>36</height><font>font10</font>'
        f'<textcolor>{INK2}</textcolor><label>$INFO[{EP_ITEM}.Property(meta_line)]</label></control>',
        f'<control type="label"><width>auto</width><height>36</height><font>font10</font>'
        f'<textcolor>{INK3}</textcolor><label>·</label>'
        f'<visible>{has_avail} + !String.IsEmpty({EP_ITEM}.Property(meta_line))</visible></control>',
        "\n".join(dots),
        f'<control type="label"><width>auto</width><height>36</height><font>font10</font>'
        f'<textcolor>{INK2}</textcolor><label>$INFO[{EP_ITEM}.Property(avail_text)]</label>'
        f'<visible>{has_avail}</visible></control>',
        "</control>",
        f'<control type="textbox"><left>{X}</left><top>482</top><width>1000</width><height>68</height>'
        f'<font>font12</font><textcolor>{INK2}</textcolor><label>$INFO[{EP_ITEM}.Property(plot)]</label></control>',
    ), visible=EP_FOCUS, extra=FADE_SWAP)


def episode_card(focused):
    """One card with its turn when another season arrives: four and an edge stand on the screen, the list opens on one of the
    first four (gui/wave.py columns)."""
    return wave_card(wide_card(380, 214, focused, episode=True, cid=510), 400, 250, focused, turns=5, selected_turns=4)


def lowered(button):
    return button.replace("<height>78</height>", f"<top>{ROOM}</top><height>78</height>", 1)


# The page opens, Animations on Full: its parts slide up one after another once it is filled (gui/title.py sets page_in once)
PAGE_IN = "!String.IsEmpty(Window.Property(page_in))"
ARRIVE_DELAYS = {"title": 150, "details": 220, "buttons": 290, "episodes": 360}


def _arrive(part, *children):
    timing = f'delay="{ARRIVE_DELAYS[part]}" time="450" tween="cubic" easing="out"'
    return group(0, 0, 1920, 1080, lines(*children), extra=one_move(
        "Conditional", f'type="fade" start="0" end="100" {timing}', f'type="slide" start="0,40" end="0,0" {timing}',
        condition=f"{MOTION_FULL} + {PAGE_IN}", reversible=False))


def poster_flight():
    """The overlay the picked poster flies in (gui/poster_flight.py gives it its picture, place and animations): empty here, so
    it draws nothing by itself."""
    return ('<control type="image" id="540"><left>0</left><top>0</top><width>1</width><height>1</height>'
            '<texture></texture><aspectratio>scale</aspectratio></control>')


def show():
    logo = "!String.IsEmpty(Window.Property(logo))"
    skeleton = lines(*[img(l, t, w, h, "av-r10.png", S2, border=10, extra=PULSE) for l, t, w, h in (
        (X, 130, 200, 24), (X, 174, 600, 110), (X, 330, 460, 56), (X, 414, 660, 22), (X, 450, 560, 22),
        (X, 560, 300, 66), (X + 320, 560, 260, 66), (X, 760, 380, 214), (X + 400, 760, 380, 214),
        (X + 800, 760, 380, 214), (X + 1200, 760, 380, 214))])
    return lines(
        img(0, 0, 1920, 1080, "av-white.png", GROUND),
        img(0, 0, 1920, 1080, "$INFO[Window.Property(art)]",
            extra="<aspectratio>scale</aspectratio><fadetime>300</fadetime>").replace(
            "<texture>", '<texture background="true">'),
        img(0, 0, 1920, 1080, "av-white.png", "B305070A", visible="!String.IsEmpty(Window.Property(dark))"),
        # board 1: the focused episode's still fills the screen while the episodes have focus
        img(0, 0, 1920, 1080, f"$INFO[{EP_ITEM}.Art(fanart)]", visible=EP_FOCUS,
            extra="<aspectratio>scale</aspectratio><fadetime>300</fadetime>" + FADE_SWAP).replace(
            "<texture>", '<texture background="true">'),
        img(0, 0, 1920, 1080, "av-vignette.png"),
        img(0, 0, 1920, 1080, "av-shade-hero.png"),
        img(0, 0, 1920, 1080, "av-shade-bottom.png"),
        group(0, 0, 1920, 1080, lines(
            _arrive("title", lbl(X, 120, 1500, 36, "font12", CYAN_HI,
                "[B]$INFO[Window.Property(kind)][/B]$INFO[Window.Property(alt),   [COLOR " + INK2 + "],[/COLOR]]"
                "$INFO[Window.Property(dub),   [COLOR " + WARN + "],[/COLOR]]"),
            img(X, 160, 760, 140, "$INFO[Window.Property(logo)]", visible=logo,
                extra='<aspectratio align="left" aligny="bottom">keep</aspectratio><fadetime>300</fadetime>').replace(
                "<texture>", '<texture background="true">'),
            lbl(X, 160, 1300, 140, "font52_title", INK, "$INFO[Window.Property(title)]", aligny="bottom",
                visible=neg(logo))),
            _arrive("details", lbl(X, 316, 1500, 44, "font12", INK2, "$INFO[Window.Property(meta_line)]"),
            # the plot: Up from the buttons focuses it (a highlight and a ring), then it scrolls through
            # the whole text; Down goes back to the buttons
            img(X - 16, 390, 1132, 122, "av-r10.png", "B3141A21", border=10, visible="Control.HasFocus(520)"),
            img(X - 19, 387, 1138, 128, "av-r10-ring.png", CYAN, border=10, visible="Control.HasFocus(520)"),
            f'<control type="button" id="520"><left>{X - 16}</left><top>390</top><width>1132</width><height>122</height>'
            '<texturefocus colordiffuse="00FFFFFF">av-white.png</texturefocus>'
            '<texturenofocus colordiffuse="00FFFFFF">av-white.png</texturenofocus>'
            '<label></label><ondown>500</ondown><onleft>520</onleft><onright>520</onright>'
            '<visible>!String.IsEmpty(Window.Property(plot))</visible></control>',
            f'<control type="textbox"><left>{X}</left><top>400</top><width>1100</width><height>102</height>'
            f'<font>font12</font><textcolor>{INK2}</textcolor><label>$INFO[Window.Property(plot)]</label>'
            '<autoscroll delay="1500" time="2500" repeat="4000">Control.HasFocus(520)</autoscroll>'
            f'<visible>![{EP_FOCUS}]</visible>{FADE_SWAP}</control>',
            episode_focus()),
            # room above and below for My List's sparks; usecontrolcoords, or Kodi puts every button at 0,0
            _arrive("buttons", f'<control type="grouplist"><left>{X - 6}</left><top>{554 - ROOM}</top><width>1650</width><height>{78 + 2 * ROOM}</height>'
            '<orientation>horizontal</orientation><itemgap>8</itemgap><usecontrolcoords>true</usecontrolcoords>'
            + _nav(down=[(HAS_SEASONS, 503), ("!" + HAS_SEASONS, 510)]) + '<onup>520</onup>'
            # board 1: the buttons step back while the seasons or episodes have focus
            '<animation effect="fade" start="100" end="55" time="200" reversible="true" '
            'condition="Control.HasFocus(510) | Control.HasFocus(503)">Conditional</animation>',
            lowered(row_button(500, 520, "$INFO[Window.Property(play_label)]", True, auto=True)),
            list_button(),
            lowered(row_button(502, 400, "$INFO[Window.Property(related_label)]", False, auto=True,
                               visible=HAS_RELATED)),
            "</control>"),
            _arrive("episodes", season_tabs(),
            lbl(X, 666, 1200, 44, "font30_title", INK2, "$INFO[Window.Property(episodes_title)]",
                visible="!" + HAS_SEASONS),
            lbl(X, 738, 1500, 44, "font13", INK3, "$INFO[Window.Property(no_episodes)]"),
            group(0, 0, 1920, 1080, lines(
                f'<control type="list" id="510"><left>{X - PAD}</left><top>726</top><width>{1920 - X + PAD}</width>'
                '<height>250</height><orientation>horizontal</orientation>'
                + _nav(up=[(HAS_SEASONS, 503), ("!" + HAS_SEASONS, 500)]) +
                '<scrolltime tween="quadratic" easing="out">200</scrolltime>',
                '<itemlayout width="400" height="250">', episode_card(False), "</itemlayout>",
                '<focusedlayout width="400" height="250">', episode_card(True), "</focusedlayout>",
                "</control>"), extra=one_move("Conditional", _fade(100, 0, 0, 160), reversible=False,   # gui/title.py _change_season
                                              condition=f"{MOTION_FULL} + !String.IsEmpty(Window.Property(leaving))"))),
        ), visible="!String.IsEmpty(Window.Property(title))",
              # Full: nothing of it shows before all is filled, or the parts would be there and then slide up. Not by <visible>:
              # Play gets the focus at that moment, and Kodi gives none to a control it has not drawn as visible yet.
              extra=one_move("Conditional", _fade(100, 0, 0, 0), condition=f"{MOTION_FULL} + {neg(PAGE_IN)}", reversible=False)),
        # first load: the page's shapes (a flying poster has the dark page for itself); a season switch only shows the spinner
        group(0, 0, 1920, 1080, skeleton,
              visible="String.IsEmpty(Window.Property(title)) + String.IsEmpty(Window.Property(flying))"),
        loading(),
    )


# -- Source picker (novaflix-sources.xml) -----------------------------------------------------------

STATUS_COLOURS = (("ready", OK), ("download", WARN), ("blocked", BAD), ("unchecked", INK3))


ROW_W = 912
STATUS_W = 280  # "Blocked by the service", "Ready in your TorBox"
ACTION = "String.IsEqual(ListItem.Property(status),action)"
HEADING = "String.IsEqual(ListItem.Property(kind),heading)"
HAS_LANG = "!String.IsEmpty(Window.Property(has_lang))"
HAS_QUALITY = "!String.IsEmpty(Window.Property(has_quality))"
HAS_BEST = "!String.IsEmpty(Window.Property(has_best))"


def _chip(control_id, width, focused):
    """One tab chip (board 3): the open tab white; the focused one ringed in cyan."""
    me = f"Control.HasFocus({control_id})" if focused else "false"
    here = "String.IsEqual(ListItem.Property(open),true)"
    parts = [img(0, 0, width, 44, "av-pill44.png", INK, border=22, visible=here),
             img(0, 0, width, 44, "av-pill44.png", S3 if focused else S2, border=22, visible="!" + here),
             lbl(0, 0, width, 44, "font10", GROUND, "[B]$INFO[ListItem.Label][/B]", align="center", visible=here),
             lbl(0, 0, width, 44, "font10", INK2, "[B]$INFO[ListItem.Label][/B]", align="center", visible="!" + here)]
    if focused:
        parts.insert(0, img(-5, -5, width + 10, 54, "av-pill54-ring.png", CYAN, border=27, visible=me))
    return group(5, 9, width, 44, "\n".join(parts))


def _gone(shown, height):
    """A fixed slide up by `height` while the part above (shown when `shown`) is missing."""
    return (f'<animation effect="slide" start="0,0" end="0,-{height}" time="0" condition="{neg(shown)}">'
            "Conditional</animation>")


def _tab_row(control_id, title_prop, chip_w, visible, nav):
    """A tab row: its grey title, then the chips (a list of its own, so Left / Right move between them)."""
    return group(914, 0, ROW_W + 14, 62, lines(
        lbl(6, 0, 150, 62, "font12", INK3, f"$INFO[Window.Property({title_prop})]"),
        f'<control type="list" id="{control_id}"><left>150</left><top>0</top><width>{ROW_W + 14 - 150}</width>'
        f'<height>62</height><orientation>horizontal</orientation>{nav}',
        f'<itemlayout width="{chip_w + 8}" height="62">', _chip(control_id, chip_w, False), "</itemlayout>",
        f'<focusedlayout width="{chip_w + 8}" height="62">', _chip(control_id, chip_w, True), "</focusedlayout>",
        "</control>"), visible=visible)


def _source_body(focused):
    """A row, 84 px: a source (name, details line, its status in colour on the right), an action (plain words)
    or a quality group's heading (grey words, no card)."""
    width, height = ROW_W, 84
    # the list draws its selected row this way even while focus is elsewhere: the ring and the lighter card
    # only while the list itself has focus
    me = "Control.HasFocus(600)" if focused else "false"
    card = [img(0, 0, width, height, "av-r10.png", S2, border=10, visible=neg(me))]
    if focused:
        card += [img(0, 0, width, height, "av-r10.png", S3, border=10, visible=me),
                 img(-3, -3, width + 6, height + 6, "av-r10-ring.png", CYAN, border=10, visible=me)]
    card += [
        lbl(24, 0, width - 48, height, "font12", INK2, "[B]$INFO[ListItem.Label][/B]", visible=f"{ACTION} + {neg(me)}"),
        lbl(24, 0, width - 48, height, "font12", INK, "[B]$INFO[ListItem.Label][/B]", visible=f"{ACTION} + {me}"),
        group(0, 0, width, height, lines(
            lbl(24, 8, width - STATUS_W - 80, 40, "font12", INK, "$INFO[ListItem.Label]",
                extra="<scroll>true</scroll>" if focused else ""),
            lbl(24, 46, width - STATUS_W - 80, 30, "font10", INK3, "$INFO[ListItem.Property(details)]")),
            visible="!" + ACTION),
    ]
    for state, colour in STATUS_COLOURS:
        here = f"!{ACTION} + String.IsEqual(ListItem.Property(status),{state})"
        card += [img(width - STATUS_W - 30, 37, 10, 10, "av-dot.png", colour, visible=here),
                 lbl(width - STATUS_W - 12, 0, STATUS_W, height, "font10", colour, "[B]$INFO[ListItem.Property(note)][/B]",
                     visible=here)]
    return lines(
        group(0, 0, width, height, "\n".join(card), visible="!" + HEADING),
        lbl(0, 30, width, 54, "font12", INK3, "[B]$INFO[ListItem.Label][/B]", aligny="bottom", visible=HEADING))


def _best_row(focused):
    """Board 3: the best pick, 176 px: a white play circle, BEST PICK and Ready to play, the name, its chips."""
    width, height = ROW_W, 176
    body = [img(0, 0, width, height, "av-r10.png", S3, border=10)]
    if focused:  # its one row is always the selected one: the ring only while the best pick has focus
        body.append(img(-3, -3, width + 6, height + 6, "av-r10-ring.png", CYAN, border=10,
                        visible="Control.HasFocus(601)"))
    body += [
        img(28, 42, 92, 92, "av-circle92.png", INK),  # drawn at its own size: a stretched dot was blocky
        img(52, 66, 44, 44, "av-icon-play_arrow.png", GROUND),
        lbl(146, 18, 150, 34, "font10", CYAN_HI, "[B][UPPERCASE]$INFO[ListItem.Property(best_label)][/UPPERCASE][/B]"),
        img(298, 30, 10, 10, "av-dot.png", OK),
        lbl(316, 18, 400, 34, "font10", OK, "[B]$INFO[ListItem.Property(ready_label)][/B]"),
        lbl(146, 54, width - 170, 48, "font13", INK, "[B]$INFO[ListItem.Label][/B]",
            extra="<scroll>true</scroll>" if focused else ""),
    ]
    left = 146
    for n in range(5):
        chip = f"ListItem.Property(chip{n})"
        chip_w = 90 if n == 0 else 150
        shown = f"!String.IsEmpty({chip})"
        if n == 0:  # the resolution: 4K tinted cyan
            is_4k = f"String.IsEqual({chip},4K)"
            body += [img(left, 116, chip_w, 34, "av-r10.png", "3800A6D6", border=10, visible=f"{shown} + {is_4k}"),
                     img(left, 116, chip_w, 34, "av-r10.png", S2, border=10, visible=f"{shown} + !{is_4k}"),
                     lbl(left, 116, chip_w, 34, "font10", CYAN_HI, f"[B]$INFO[{chip}][/B]", align="center",
                         visible=f"{shown} + {is_4k}"),
                     lbl(left, 116, chip_w, 34, "font10", INK2, f"[B]$INFO[{chip}][/B]", align="center",
                         visible=f"{shown} + !{is_4k}")]
        else:
            body += [img(left, 116, chip_w, 34, "av-r10.png", S2, border=10, visible=shown),
                     lbl(left, 116, chip_w, 34, "font10", INK2, f"[B]$INFO[{chip}][/B]", align="center", visible=shown)]
        left += chip_w + 8
    return group(6, 6, width, height, "\n".join(body))


def sources():
    """Board 3: tabs, the best pick and the rows stacked from the top of the right side (a grouplist closes the
    gaps of the parts a list does not have)."""
    # with nothing above the list it still points at the best pick, hidden then: without a move Kodi would go round to
    # the last row
    up_from_list = [(HAS_BEST, 601), (f"{neg(HAS_BEST)} + {HAS_QUALITY}", 603),
                    (f"{neg(HAS_BEST)} + {neg(HAS_QUALITY)} + {HAS_LANG}", 602),
                    (f"{neg(HAS_BEST)} + {neg(HAS_QUALITY)} + {neg(HAS_LANG)}", 601)]
    up_from_best = [(HAS_QUALITY, 603), (f"{neg(HAS_QUALITY)} + {HAS_LANG}", 602)]
    down_from_lang = [(HAS_QUALITY, 603), (f"{neg(HAS_QUALITY)} + {HAS_BEST}", 601),
                      (f"{neg(HAS_QUALITY)} + {neg(HAS_BEST)}", 600)]
    down_from_quality = [(HAS_BEST, 601), (neg(HAS_BEST), 600)]
    return lines(
        img(0, 0, 1920, 1080, "av-white.png", GROUND),
        img(0, 0, 1920, 1080, "$INFO[Window.Property(art)]",
            extra="<aspectratio>scale</aspectratio>").replace("<texture>", '<texture background="true">'),
        img(0, 0, 1920, 1080, "av-white.png", "8C05070A"),
        img(0, 0, 1920, 1080, "av-shade-bottom.png"),
        img(760, 0, 1160, 1080, "av-shade-panel.png",
            extra='<animation effect="fade" start="0" end="100" time="250">WindowOpen</animation>'),
        lbl(120, 756, 700, 40, "font12", CYAN_HI, f"[B]{_addon(30219)}[/B]",
            visible="!String.IsEmpty(Window.Property(title))"),
        lbl(120, 796, 740, 80, "font52_title", INK, "$INFO[Window.Property(title)]",
            visible="!String.IsEmpty(Window.Property(title))"),
        lbl(120, 880, 740, 40, "font12", INK2, "$INFO[Window.Property(meta)]"),
        f'<control type="textbox"><left>120</left><top>760</top><width>740</width><height>200</height>'
        f'<font>font30_title</font><textcolor>{INK}</textcolor><label>$INFO[Window.Property(heading)]</label>'
        '<visible>String.IsEmpty(Window.Property(title))</visible></control>',
        # each part at its own place (a grouplist skipped the tab rows going up); a missing part above moves the
        # rest up, one fixed slide per nested group
        _tab_row(602, "tab_lang_title", 170, HAS_LANG, _nav(down=down_from_lang)).replace(
            "<top>0</top>", "<top>52</top>", 1),
        _nested(_tab_row(603, "tab_quality_title", 114, HAS_QUALITY,
                         _nav(up=[(HAS_LANG, 602)], down=down_from_quality)).replace("<top>0</top>", "<top>118</top>", 1),
                [_gone(HAS_LANG, 66)]),
        _nested(f'<control type="list" id="601"><left>914</left><top>184</top><width>{ROW_W + 14}</width>'
                '<height>196</height><orientation>vertical</orientation><onleft>601</onleft><onright>601</onright>'
                + _nav(up=up_from_best, down=600) +
                f'<itemlayout width="{ROW_W + 14}" height="196">{_best_row(False)}</itemlayout>'
                f'<focusedlayout width="{ROW_W + 14}" height="196">{_best_row(True)}</focusedlayout>'
                f"<visible>{HAS_BEST}</visible></control>", [_gone(HAS_LANG, 66), _gone(HAS_QUALITY, 66)]),
        _nested(f'<control type="list" id="600"><left>914</left><top>384</top><width>{ROW_W + 14}</width>'
                '<height>684</height><orientation>vertical</orientation>'
                '<scrolltime tween="quadratic" easing="out">160</scrolltime>'
                '<onleft>600</onleft><onright>600</onright>' + _nav(up=up_from_list) +
                f'<itemlayout width="{ROW_W + 14}" height="92">' + group(6, 4, ROW_W, 84, _source_body(False))
                + "</itemlayout>"
                f'<focusedlayout width="{ROW_W + 14}" height="92">' + group(6, 4, ROW_W, 84, _source_body(True))
                + "</focusedlayout></control>",
                [_gone(HAS_LANG, 66), _gone(HAS_QUALITY, 66), _gone(HAS_BEST, 200)]),
    )


# -- Dialogs -------------------------------------------------------------------------------------------

def _dialog_panel(top, height):
    """The dimmed screen and one 860 px panel in the middle."""
    return lines(img(0, 0, 1920, 1080, "av-white.png", "CC000000"),
                 img(530, top, 860, height, "av-r22.png", S1, border=22))


def confirm():
    single = "!String.IsEmpty(Window.Property(single))"
    return lines(
        _dialog_panel(330, 440),
        lbl(582, 372, 760, 36, "font12", CYAN_HI, "[B]$INFO[Window.Property(heading)][/B]"),
        f'<control type="textbox"><left>582</left><top>418</top><width>760</width><height>168</height>'
        f'<font>font30_title</font><textcolor>{INK}</textcolor><label>$INFO[Window.Property(message)]</label></control>',
        f'<control type="textbox"><left>582</left><top>592</top><width>760</width><height>60</height>'
        f'<font>font12</font><textcolor>{INK3}</textcolor><label>$INFO[Window.Property(note)]</label></control>',
        '<control type="grouplist"><left>576</left><top>664</top><width>800</width><height>78</height>'
        '<orientation>horizontal</orientation><itemgap>8</itemgap>',
        row_button(700, 420, "$INFO[Window.Property(yes)]", True, auto=True).replace(
            "</label>", "</label><onleft>701</onleft><onright>701</onright>", 1),
        row_button(701, 360, "$INFO[Window.Property(no)]", False, visible=neg(single), auto=True).replace(
            "</label>", "</label><onleft>700</onleft><onright>700</onright>", 1),
        "</control>",
        lbl(0, 1000, 1920, 40, "font12", INK3, _addon(30525), align="center"),
    )


def _menu_row(focused):
    body = [img(0, 3, 760, 60, "av-r10.png", INK if focused else S2, border=10)]
    if focused:
        body = [img(0, 3, 760, 60, "av-r10.png", S2, border=10, visible="!Control.HasFocus(720)"),
                img(0, 3, 760, 60, "av-r10.png", INK, border=10, visible="Control.HasFocus(720)"),
                lbl(26, 3, 708, 60, "font13", GROUND, "[B]$INFO[ListItem.Label][/B]", visible="Control.HasFocus(720)",
                    extra="<scroll>true</scroll>"),
                lbl(26, 3, 708, 60, "font13", INK2, "[B]$INFO[ListItem.Label][/B]", visible="!Control.HasFocus(720)")]
    else:
        body.append(lbl(26, 3, 708, 60, "font13", INK2, "[B]$INFO[ListItem.Label][/B]"))
    return "\n".join(body)


def menu():
    """Hold-OK menu, resume choice, Settings, sort and filters, pick a file, stalled download."""
    return lines(
        _dialog_panel(220, 640),
        f'<control type="textbox"><left>582</left><top>262</top><width>760</width><height>96</height>'
        f'<font>font30_title</font><textcolor>{INK}</textcolor><label>$INFO[Window.Property(heading)]</label></control>',
        '<control type="list" id="720"><left>580</left><top>370</top><width>760</width><height>462</height>'
        '<orientation>vertical</orientation><onleft>720</onleft><onright>720</onright>'
        '<scrolltime tween="quadratic" easing="out">140</scrolltime>',
        '<itemlayout height="66" width="760">', _menu_row(False), "</itemlayout>",
        '<focusedlayout height="66" width="760">', _menu_row(True), "</focusedlayout>",
        "</control>",
        lbl(0, 1000, 1920, 40, "font12", INK3, _addon(30525), align="center"),
    )


def progress():
    art = "!String.IsEmpty(Window.Property(art))"
    stats = []
    for key, string_id, width in (("speed", 30522, 190), ("seeders", 30523, 150), ("size", 30524, 360)):
        info = f"Window.Property(stat_{key})"
        stats.append(group(0, 0, width, 64, lines(
            lbl(0, 0, width, 24, "font10", INK3, _addon(string_id), aligny="top"),
            lbl(0, 26, width, 38, "font12", INK2, f"$INFO[{info}]", aligny="top")), visible=f"!String.IsEmpty({info})"))
    steps_on = "String.IsEqual(Window.Property(mode),steps)"
    rows = []
    for n in range(3):
        top = 404 + n * 68
        name = f"Window.Property(step{n}_name)"
        done = f"String.IsEqual(Window.Property(step{n}_state),done)"
        ok = f"String.IsEqual(Window.Property(step{n}_tone),ok)"
        rows.append(group(0, 0, 1920, 1080, lines(
            img(608, top + 17, 30, 30, "av-icon-check_circle.png", OK, visible=done),
            img(608, top + 17, 30, 30, "av-spinner.png", CYAN, visible=neg(done), extra=SPIN),
            lbl(656, top, 420, 64, "font13", INK, f"$INFO[{name}]"),
            lbl(1012, top, 300, 64, "font12", OK, f"[B]$INFO[Window.Property(step{n}_result)][/B]", align="right",
                visible=ok),
            lbl(1012, top, 300, 64, "font12", INK2, f"[B]$INFO[Window.Property(step{n}_result)][/B]", align="right",
                visible=neg(ok)),
            img(608, top + 64, 704, 1, "av-white.png", S3),
        ), visible=f"!String.IsEmpty({name})"))
    steps = group(0, 0, 1920, 1080, lines(
        img(0, 0, 1920, 1080, "av-white.png", "C705070A"),
        img(560, 250, 800, 520, "av-r22.png", S1, border=22),
        lbl(608, 290, 700, 40, "font12", CYAN_HI, "[B]$INFO[Window.Property(steps_title)][/B]"),
        lbl(608, 330, 704, 56, "font36_title", INK, "$INFO[Window.Property(heading)]"),
        *rows,
    ), visible=steps_on)
    return lines(
        steps,
        group(0, 0, 1920, 1080, _dialog_panel(270, 540), visible="String.IsEmpty(Window.Property(mode))"),
        group(0, 0, 1920, 1080, lines(
        img(582, 318, 220, 124, "$INFO[Window.Property(art)]", visible=art,
            extra="<aspectratio>scale</aspectratio>").replace("<texture>", '<texture diffuse="av-mask-wide10.png" background="true">'),
        group(0, 0, 1920, 1080, lines(
            lbl(830, 330, 512, 64, "font45_title", INK, "$INFO[Window.Property(title)]"),
            lbl(830, 394, 512, 40, "font12", INK2, "$INFO[Window.Property(message)]")), visible=art),
        group(0, 0, 1920, 1080, lines(
            lbl(582, 330, 760, 64, "font45_title", INK, "$INFO[Window.Property(heading)]"),
            lbl(582, 394, 760, 40, "font12", INK2, "$INFO[Window.Property(message)]")), visible=neg(art)),
        lbl(582, 470, 400, 80, "font52_title", INK, "$INFO[Window.Property(percent)]"),
        lbl(940, 486, 402, 50, "font12", INK3, "$INFO[Window.Property(stat_left)]", align="right"),
        '<control type="grouplist"><left>582</left><top>590</top><width>760</width><height>64</height>'
        '<orientation>horizontal</orientation><itemgap>34</itemgap><usecontrolwidth>true</usecontrolwidth>',
        "\n".join(stats), "</control>",
        lbl(0, 1000, 1920, 40, "font12", INK3, _addon(30526), align="center"),
        ), visible="String.IsEmpty(Window.Property(mode))"),
        # one bar and one row of buttons for both looks: in steps mode they sit lower in the smaller panel
        '<control type="progress" id="710"><left>582</left><top>560</top><width>734</width><height>8</height>'
        f'<texturebg border="3" colordiffuse="{S3}">av-bar.png</texturebg>'
        f'<midtexture border="3" colordiffuse="{CYAN}">av-bar.png</midtexture>'
        f'<animation effect="slide" start="0,0" end="26,64" time="0" condition="{steps_on}">Conditional</animation>'
        '</control>',
        '<control type="grouplist"><left>576</left><top>690</top><width>760</width><height>78</height>'
        '<orientation>horizontal</orientation><itemgap>8</itemgap>'
        f'<animation effect="slide" start="0,0" end="26,-6" time="0" condition="{steps_on}">Conditional</animation>',
        row_button(712, 560, "$INFO[Window.Property(found_label)]", True, auto=True,
                   visible=f"{steps_on} + !String.IsEmpty(Window.Property(found_label))"),
        row_button(711, 300, "$INFO[Window.Property(cancel)]", False, auto=True),
        "</control>",
    )


# -- Over the video and the phone QR screen --------------------------------------------------------

def _placed(button_xml, left, top):
    return button_xml.replace("<width>", f"<left>{left}</left><top>{top}</top><width>", 1)


UP_NEXT_PICTURE = 1064, 722, 300   # left, top, width: where it stands on the Up next card


def prompt():
    """Up next (text and two buttons, bottom right over a shade) or a lone Skip pill at the top right."""
    two = "!String.IsEmpty(Window.Property(button2))"
    skip_only = "String.IsEmpty(Window.Property(button2)) + String.IsEmpty(Window.Property(text))"
    # with the saved episode the block is left-aligned: the buttons move under the picture (x 1064)
    under_picture = ('<animation effect="slide" start="0,0" end="-132,0" time="0" '
                     'condition="!String.IsEmpty(Window.Property(title))">Conditional</animation>')
    # board 4: Play now first (with the countdown ring), then Cancel
    skip_up = ('<animation effect="slide" start="0,0" end="0,-858" time="0" condition="'
               + skip_only + '">Conditional</animation>')
    main = _placed(row_button(9000, 296, "$INFO[Window.Property(button)]", True), 1196, 930).replace(
        "</label>", "</label><onright>9001</onright>", 1).replace(
        "</control>", skip_up + under_picture + '</control>', 1)
    second = _placed(row_button(9001, 220, "$INFO[Window.Property(button2)]", False, visible=two), 1504, 930).replace(
        "</label>", "</label><onleft>9000</onleft>", 1).replace("</control>", under_picture + "</control>", 1)
    counting = "!String.IsEmpty(Window.Property(seconds))"
    countdown = group(0, 0, 1920, 1080, lines(
        img(1220, 947, 44, 44, "$INFO[Window.Property(ring)]"),
        lbl(1220, 947, 44, 44, "font10", GROUND, "[B]$INFO[Window.Property(seconds)][/B]", align="center"),
    ), visible=counting, extra=under_picture)
    has_text = "!String.IsEmpty(Window.Property(text))"
    has_title = "!String.IsEmpty(Window.Property(title))"
    has_art = "!String.IsEmpty(Window.Property(art))"
    # Up next with the saved episode (concept 6-up-next): picture, "Next: S1 E2", title, two lines of plot
    details = lambda left, width: lines(  # noqa: E731 - the column sits beside the picture or in its place
        lbl(left, 728, width, 36, "font12", INK3, "$INFO[Window.Property(text)]"),
        lbl(left, 762, width, 60, "font30_title", INK, "[B]$INFO[Window.Property(title)][/B]"),
        f'<control type="textbox"><left>{left}</left><top>822</top><width>{width}</width><height>68</height>'
        f'<font>font12</font><textcolor>{INK2}</textcolor><label>$INFO[Window.Property(plot)]</label></control>')
    # Animations on Full: Up next rises (kodi/prompt.py). It does not leave by itself: after Play now its picture grows from
    # the very place where it stands (novaflix-upnext.xml).
    def opens(*effects):
        return one_move("WindowOpen", _fade(0, 100, 0, 200), *effects, condition=f"{MOTION_FULL} + {two}", reversible=False)
    return lines(
        img(0, 400, 1920, 680, "av-shade-bottom.png", visible=has_text, extra=opens()),
        group(0, 0, 1920, 1080, lines(
            lbl(1064, 672, 760, 40, "font12", CYAN_HI, f"[B]{_addon(30533)}[/B]", visible=has_title),
            group(0, 0, 1920, 1080, lines(
                img(*UP_NEXT_PICTURE, 169, "$INFO[Window.Property(art)]", extra="<aspectratio>scale</aspectratio>").replace(
                    "<texture>", '<texture diffuse="av-mask-wide10.png" background="true">'),
                '<control type="progress" id="9002"><left>1064</left><top>885</top><width>300</width><height>6</height>'
                '<texturebg border="2" colordiffuse="33FFFFFF">av-bar.png</texturebg>'
                f'<midtexture border="2" colordiffuse="{CYAN}">av-bar.png</midtexture>'
                '<visible>!String.IsEmpty(Window.Property(seconds))</visible></control>',
                details(1388, 436)), visible=f"{has_title} + {has_art}"),
            group(0, 0, 1920, 1080, details(1064, 760), visible=f"{has_title} + {neg(has_art)}"),
            # only the number: the line on its own, right-aligned above the buttons
            lbl(1196, 850, 628, 60, "font30_title", INK, "$INFO[Window.Property(text)]", align="right",
                visible=f"{has_text} + {neg(has_title)}"),
            second,
            main,
            countdown,
        ), extra=opens('type="slide" start="0,90" end="0,0" time="320" tween="cubic" easing="out"')),
    )


def login():
    """Phone search: the steps, the address and the QR code on a white card."""
    return lines(
        img(0, 0, 1920, 1080, "av-white.png", GROUND),
        backdrop(SEARCH_ART),
        lbl(X, 150, 900, 40, "font12", CYAN_HI, f"[B]{_addon(30002)}[/B]"),
        lbl(X, 190, 960, 100, "font52_title", INK, "$INFO[Window.Property(heading)]"),
        f'<control type="textbox"><left>{X}</left><top>300</top><width>800</width><height>160</height>'
        f'<font>font13</font><textcolor>{INK2}</textcolor><label>$INFO[Window.Property(text)]</label></control>',
        lbl(X, 478, 800, 30, "font10", INK3, _addon(30527), visible="!String.IsEmpty(Window.Property(url))"),
        lbl(X, 508, 960, 64, "font30_title", INK, "$INFO[Window.Property(url)]"),
        lbl(X, 574, 900, 44, "font13", INK2, "$INFO[Window.Property(code)]"),
        img(X, 645, 12, 12, "av-dot.png", CYAN, visible="!String.IsEmpty(Window.Property(status))"),
        lbl(X + 24, 630, 900, 42, "font12", INK2, "$INFO[Window.Property(status)]"),
        _placed(row_button(9000, 300, _addon(30122), False), X - 6, 700),
        img(1240, 200, 460, 460, "av-r22.png", INK, border=22),
        img(1270, 230, 400, 400, "$INFO[Window.Property(qr)]", extra="<aspectratio>keep</aspectratio>"),
    )


def finished():
    """You finished a show (gui/finish.py): the panel and its moves are tools/motion_screens.py finish()."""
    has_more = "!String.IsEmpty(Window.Property(more))"
    more = row_button(740, 400, _addon(30418), True, visible=has_more, auto=True).replace(
        "</label>", "</label><onleft>741</onleft><onright>741</onright>", 1)
    close = row_button(741, 300, _addon(30588), False, auto=True).replace(
        "</label>", f'</label><onleft condition="{has_more}">740</onleft><onright condition="{has_more}">740</onright>', 1)
    poster = img(*motion_screens.POSTER, "$INFO[Window.Property(poster)]", extra="<aspectratio>scale</aspectratio>").replace(
        "<texture>", '<texture diffuse="av-mask-poster10.png" background="true">')
    return motion_screens.finish(LOOK, _addon(30584), _addon(30585), poster, lines(more, close))


def loading():
    """The small spinner while something loads (grid pages, the next page of a grid)."""
    return group(1600, 990, 280, 60, lines(
        img(0, 17, 26, 26, "av-spinner.png", CYAN, extra=SPIN),
        lbl(40, 0, 240, 60, "font12", INK3, _addon(30514))),
        visible="!String.IsEmpty(Window.Property(loading))")


# -- splicing ----------------------------------------------------------------------------------------

SECTIONS = {
    ("novaflix-app.xml", "sidebar"): sidebar,
    ("novaflix-app.xml", "push-home"): menu_push,
    ("novaflix-app.xml", "home"): home,
    ("novaflix-app.xml", "push-grid"): menu_push,
    ("novaflix-app.xml", "grid"): grid,
    ("novaflix-app.xml", "loading"): loading,
    ("novaflix-app.xml", "intro"): lambda: motion_screens.intro(LOOK),
    ("novaflix-show.xml", "show"): show,
    ("novaflix-show.xml", "poster-flight"): poster_flight,
    ("novaflix-sources.xml", "sources"): sources,
    ("novaflix-confirm.xml", "confirm"): confirm,
    ("novaflix-menu.xml", "menu"): menu,
    ("novaflix-progress.xml", "progress"): progress,
    ("novaflix-prompt.xml", "prompt"): prompt,
    ("novaflix-login.xml", "login"): login,
    ("novaflix-finish.xml", "finish"): finished,
    ("novaflix-start.xml", "start"): lambda: motion_screens.start(LOOK),
    ("novaflix-upnext.xml", "upnext"): lambda: motion_screens.grow(LOOK, UP_NEXT_PICTURE),
    ("novaflix-app.xml", "push-related"): menu_push,
    ("novaflix-app.xml", "related"): related,
    ("novaflix-app.xml", "push-search"): menu_push,
    ("novaflix-app.xml", "search"): search_view,
}


def _pattern(name):
    return re.compile(r"(<!-- gen:%s -->)(.*?)(\n[ \t]*<!-- /gen:%s -->)" % (re.escape(name), re.escape(name)), re.S)


_CONTAINER = re.compile(r'(<control type="(list|panel)" id="(\d+)">)(.*?)(<itemlayout)', re.S)


def stop_at_ends(xml):
    """Rows and grids stop at their end instead of jumping back to the start (as in AniVerse, owner 2026-11-07).
    Kodi wraps a list when the move past its end has no action whose condition holds; an unconditional "noop"
    stops it. The sidebar (100) keeps its own moves."""
    def add(m):
        start, kind, cid, nav, tail = m.groups()
        if cid == "100":
            return m.group(0)
        horizontal = "<orientation>horizontal</orientation>" in nav
        ends = ("onright", "ondown") if kind == "panel" else (("onright",) if horizontal else ("ondown",))
        for end in ends:
            if f"<{end}>" not in nav:  # no unconditional move that way
                nav += f"<{end}>noop</{end}>"
        return start + nav + tail
    return _CONTAINER.sub(add, xml)


def render(path_name):
    path = os.path.join(LAYOUTS, path_name)
    text = open(path, encoding="utf-8").read()
    for (file_name, name), build in SECTIONS.items():
        if file_name != path_name:
            continue
        pattern = _pattern(name)
        if not pattern.search(text):
            raise ValueError(f"{path_name}: no <!-- gen:{name} --> marker")
        text = pattern.sub(lambda m: m.group(1) + "\n" + stop_at_ends(build()) + m.group(3), text, count=1)
    return text


def stale():
    files = sorted({f for f, _ in SECTIONS})
    return [f for f in files if render(f) != open(os.path.join(LAYOUTS, f), encoding="utf-8").read()]


def main():
    for path_name in sorted({f for f, _ in SECTIONS}):
        text = render(path_name)  # read before the file is opened for writing
        with open(os.path.join(LAYOUTS, path_name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    print("layouts written")


if __name__ == "__main__":
    main()
