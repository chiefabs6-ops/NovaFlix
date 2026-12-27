# tools/motion_screens.py
"""The big moves of an add-on that fill the screen: its logo as it opens, the video start screen, Up next's picture and the
panel after a finished show (owner, 2026-12-24 and 25). They know no add-on: colours come in as a Look, words and buttons as
arguments (tools/gen_layouts.py, gen_start.py, gen_prompt.py, gen_finish.py)."""

import collections

try:
    from tools.layout_parts import group, img, lbl, lines, one_move
except ImportError:
    from layout_parts import group, img, lbl, lines, one_move

Look = collections.namedtuple("Look", "ground surface accent ink ink2 ink3 ok track")   # ok: "watched"; track: an empty bar


def _screen(children, extra, visible=None):
    """A whole-screen group, so that a zoom's center is in screen coordinates."""
    return group(0, 0, 1920, 1080, children, extra=extra, visible=visible)


# -- the add-on opens (gui/intro.py) ----------------------------------------------------------------------

INTRO = "!String.IsEmpty(Window.Property(intro))"            # gui/intro.py: the cover is up
INTRO_PLAYS = "String.IsEqual(Window.Property(intro),play)"   # and moves
INTRO_MS = 1400                    # the cover is gone by then
INTRO_RISE, INTRO_STEP = 880, 80   # Home rises as the cover fades: the hero's words first, then each row


def _opening(effect, start, end, time, delay=0, extra='tween="cubic" easing="out"'):
    return one_move("Conditional", f'type="{effect}" start="{start}" end="{end}" time="{time}" delay="{delay}" {extra}',
                    condition=INTRO_PLAYS, reversible=False)


def intro_rise(content, step):
    """One part of Home, 30 px low until its turn. A group of its own, so Home's own animations stay as they are;
    a slide only, so a part is never hidden."""
    return group(0, 0, 1920, 1080, content, extra=_opening("slide", "0,30", "0,0", 300, INTRO_RISE + step * INTRO_STEP))


def intro(look):
    """The cover over Home: the logo lands, a line sweeps under it, the logo sinks back and all of it fades. Nothing here
    takes focus. Dark from the window's first picture; the rest starts when the app says that its window is there."""
    logo = img(820, 360, 280, 280, "av-logo.png", extra=_opening("zoom", 170, 100, 450, extra='tween="cubic" easing="out" center="960,500"'))
    logo = group(0, 0, 1920, 1080, logo, extra=_opening("fade", 0, 100, 350))
    logo = group(0, 0, 1920, 1080, logo, extra=_opening("zoom", 100, 85, 450, 950, 'tween="cubic" easing="in" center="960,500"'))
    line = img(780, 668, 360, 4, "av-white.png", look.accent,
               extra=_opening("zoom", "0,100", "100,100", 450, 350, 'tween="cubic" easing="inout" center="780,670"'))
    return group(0, 0, 1920, 1080, lines(img(0, 0, 1920, 1080, "av-white.png", look.ground),
                                         group(0, 0, 1920, 1080, lines(logo, line), visible=INTRO_PLAYS)),
                 visible=INTRO, extra=_opening("fade", 100, 0, 400, INTRO_MS - 400))


# -- a video starts (gui/start.py) ------------------------------------------------------------------------

HALF = 540
MIDDLE = "960,540"
LINE_X, LINE_W, LINE_H = 346, 1228, 6
BANNER_H = 404                    # 1900 x 400 at the screen's width: it ends above the title
STEP_1, STEP_2 = 45, 85           # how far the line is (%): the service has the stream, Kodi opens it
SLIDE_MS, SLIDE_AT = 650, 220     # the halves, after the line lit up

UP = "!String.IsEmpty(Window.Property(stage))"
OPEN = "String.IsEqual(Window.Property(stage),open)"
KODI_HAS_IT = f"[String.IsEqual(Window.Property(stage),2) | {OPEN}]"
HAS_PICTURE = "!String.IsEmpty(Window.Property(art))"
HAS_BANNER = "!String.IsEmpty(Window.Property(banner))"
SHORT = "String.IsEqual(Window.Property(size),big)"


def _when(condition, effect, start, end, time, delay=0, tween="cubic", easing="out", center=None):
    at = f' center="{center}"' if center else ""
    return (f'<animation effect="{effect}" start="{start}" end="{end}"{at} time="{time}" delay="{delay}" tween="{tween}" '
            f'easing="{easing}" condition="{condition}">Conditional</animation>')


def _picture(name, top, height, visible):
    return (f'<control type="image"><left>0</left><top>{top}</top><width>1920</width><height>{height}</height>'
            f'<texture background="true">$INFO[Window.Property({name})]</texture><aspectratio>scale</aspectratio>'
            f"<fadetime>300</fadetime><visible>{visible}</visible></control>")


def _half(look, top, words, away):
    """Kodi cannot crop a picture, but a grouplist cuts off what is outside it. The two halves of the picture drift as one:
    both zoom around the middle of the screen, where they meet."""
    drift = one_move("WindowOpen", 'type="zoom" start="108" end="100" time="9000" tween="linear" center="960,540"', reversible=False)
    picture = group(0, 0, 1920, HALF, lines(
        img(0, 0, 1920, HALF, "av-white.png", look.ground),
        _picture("art", -top, 1080, HAS_PICTURE),
        img(0, -top, 1920, 1080, "av-shade-start.png", visible=HAS_PICTURE),
        *([] if top else [_picture("banner", 0, BANNER_H, HAS_BANNER),
                          img(0, 0, 1920, BANNER_H + 2, "av-shade-bottom.png", visible=HAS_BANNER)])))
    clip = (f'<control type="grouplist"><left>0</left><top>{top}</top><width>1920</width><height>{HALF}</height>'
            "<orientation>vertical</orientation>")
    return _screen(lines(_screen(lines(clip, picture, "</control>"), drift), words),
                   _when(OPEN, "slide", "0,0", f"0,{away}", SLIDE_MS, SLIDE_AT, easing="inout"))


def _start_rise(delay):
    return one_move("WindowOpen", f'type="fade" start="0" end="100" time="500" delay="{delay}" tween="cubic" easing="out"',
                    f'type="slide" start="0,40" end="0,0" time="500" delay="{delay}" tween="cubic" easing="out"')


def _bar(colour):
    return lines(img(LINE_X, HALF - 16, LINE_W, 32, "av-line-glow.png", colour),
                 img(LINE_X, HALF - LINE_H // 2, LINE_W, LINE_H, "av-white.png", colour))


def _line(look):
    """Three groups, one inside the other, each stretching it further from the middle: quick at first, then creeping on, so
    it never stands still while the owner waits."""
    done = _when(OPEN, "zoom", "100,100", f"{100 * 100 / STEP_2:.1f},100", 200, center=MIDDLE)
    second = _when(KODI_HAS_IT, "zoom", "100,100", f"{100 * STEP_2 / STEP_1:.1f},100", 6000, center=MIDDLE)
    first = _when(UP, "zoom", "0,100", f"{STEP_1},100", 6000, 200, center=MIDDLE)
    bar = _screen(_screen(_screen(_bar(look.accent), first), second), done)
    flash = group(0, 0, 1920, 1080, _bar(look.ink), visible=OPEN,
                  extra='<animation effect="fade" start="0" end="100" time="150" delay="100">Visible</animation>')
    track = img(LINE_X, HALF - LINE_H // 2, LINE_W, LINE_H, "av-white.png", look.track)
    gone = (_when(OPEN, "zoom", "100,100", "160,100", 300, SLIDE_AT, center=MIDDLE)
            + _when(OPEN, "fade", 100, 0, 250, SLIDE_AT + 100))
    return _screen(_screen(lines(track, bar, flash), gone), _start_rise(200))


def start(look):
    """The video start screen, "The line": the picture in an upper and a lower half, the title and a line of words on either
    side of a line that is the loading bar. When the video is ready the line lights up and the halves slide apart along it,
    over the running video. gui/start.py sets the window property "stage": 1 the screen is up, 2 Kodi has the stream, open the
    video shows. Without a big picture there is a narrow banner across the top (blown up it is a blur), or nothing."""
    title = lbl(110, 420, 1700, 84, "font52_title", look.ink, "$INFO[Window.Property(title)]", align="center")
    bigger = (f'<animation effect="zoom" start="130" end="130" time="0" center="960,504" condition="{SHORT}">'
              "Conditional</animation>")
    return lines(
        _half(look, 0, _screen(_screen(title, bigger), _start_rise(100)), -560),
        _half(look, HALF, _screen(lbl(110, 572, 1700, 44, "font13", look.ink2, "$INFO[Window.Property(line)]", align="center"), _start_rise(200)), 560),
        _line(look),
    )


# -- Up next grows (gui/upnext.py) ------------------------------------------------------------------------

EDGE = 96         # the words' distance from the sides
GROW_MS = 450
GROUND_MS = 120   # the video stops at once: the page under it must not show through


def _fade_in(time, delay=0):
    """reversible off: the window closes at once, without playing this back."""
    return one_move("WindowOpen", f'type="fade" start="0" end="100" time="{time}" delay="{delay}"', reversible=False)


def grow(look, small):
    """Up next's picture grows to the whole screen (gui/upnext.py): a dark ground, the picture zooming from its place on the
    card with its dim layer, then the words. small: (left, top, width) of that place. Nothing takes focus."""
    left, top, width = small
    part = width / 1920
    center = f"{round(left / (1 - part))},{round(top / (1 - part))}"   # this point stays put: the picture starts exactly there
    zoom = one_move("WindowOpen", f'type="zoom" start="{100 * part:g}" end="100" center="{center}" time="{GROW_MS}" '
                    'tween="cubic" easing="inout"', reversible=False)
    picture = ('<control type="image"><left>0</left><top>0</top><width>1920</width><height>1080</height>'
               '<texture background="true">$INFO[Window.Property(art)]</texture><aspectratio>scale</aspectratio></control>')
    dim = img(0, 0, 1920, 1080, "av-white.png", "8C" + look.ground[2:], extra=_fade_in(GROW_MS))
    return lines(
        img(0, 0, 1920, 1080, "av-white.png", look.ground, extra=_fade_in(GROUND_MS)),
        group(0, 0, 1920, 1080, lines(picture, dim), extra=zoom),
        group(0, 0, 1920, 1080, lines(
            lbl(EDGE, 820, 1920 - 2 * EDGE, 44, "font30_title", look.accent, "[B]$INFO[Window.Property(episode)][/B]"),
            lbl(EDGE, 872, 1920 - 2 * EDGE, 112, "font52_title", look.ink, "$INFO[Window.Property(title)]"),
        ), extra=_fade_in(200, 250)),
    )


# -- you finished a show (gui/finish.py) ------------------------------------------------------------------

POSTER = PX, PY, PW, PH = 360, 210, 440, 660
TX, TY, TW, TH = 590, 720, 260, 84       # the stamp, over its bottom right corner
TAG_CENTER = f"{TX + TW // 2},{TY + TH // 2}"
TILT = 8                                # the stamp's resting angle
WX, WW = 920, 850                        # the words
STAMP_AT, KNOCK_AT = 500, 850            # ms after the panel opens

PLAYS = "String.IsEqual(Window.Property(stage),play)"
READY = "!String.IsEmpty(Window.Property(stage))"   # nothing shows before it: it would jump to where its motion starts


def _plays(effect, attrs, time, delay=0, tween="cubic", easing="out"):
    return (f'<animation effect="{effect}" {attrs} time="{time}" delay="{delay}" tween="{tween}" easing="{easing}" '
            f'condition="{PLAYS}">Conditional</animation>')


def _finish_rise(delay, distance=30, time=350):
    return (_plays("fade", 'start="0" end="100"', time, delay)
            + _plays("slide", f'start="0,{distance}" end="0,0"', time, delay))


def _tag(look, words):
    rest = (f'<animation effect="rotate" start="{TILT}" end="{TILT}" center="{TAG_CENTER}" time="0" '
            'condition="true">Conditional</animation>')
    landing = (_plays("fade", 'start="0" end="100"', 120, STAMP_AT)
               + _plays("zoom", f'start="260" end="100" center="{TAG_CENTER}"', 500, STAMP_AT, "back")
               + _plays("rotate", f'start="22" end="0" center="{TAG_CENTER}"', 500, STAMP_AT, "back"))
    tag = lines(img(TX, TY, TW, TH, "av-r14.png", look.ok, border=14),
                lbl(TX, TY, TW, TH, "font36_title", look.ground, f"[B]{words}[/B]", align="center"))
    return _screen(_screen(tag, landing), rest)


def _poster(look, tag, poster):
    """Two nested groups for the knock: the outer one pushes it down, the inner one brings it back up."""
    picture = lines(img(PX, PY, PW, PH, "av-r14.png", look.surface, border=14), poster)
    risen = _screen(picture, _finish_rise(0, 80, 450))
    back = _screen(lines(risen, _tag(look, tag)), _plays("slide", 'start="0,0" end="0,-12"', 220, KNOCK_AT + 90, "back"))
    return _screen(back, _plays("slide", 'start="0,0" end="0,12"', 90, KNOCK_AT), READY)


def finish(look, headline, tag, poster, buttons):
    """The "you finished a show" panel: the poster rises in, a green tag lands on it like a stamp, the poster gives a small knock
    and the words slide up one after the other. The window property "stage" says play once the window is there (gui/finish.py),
    or still (Calm): the same panel at once, the tag resting slightly turned. headline, tag: words; poster: the picture at
    POSTER; buttons: what stands in the row under the words."""
    return lines(
        img(0, 0, 1920, 1080, "av-white.png", look.ground),
        _screen(lbl(WX, 310, WW, 44, "font30_title", look.ink2, headline), _finish_rise(150), READY),
        _screen(lbl(WX, 362, WW, 160, "font52_title", look.ink, "$INFO[Window.Property(title)]",
                    extra="<wrapmultiline>true</wrapmultiline>"), _finish_rise(300), READY),
        _screen(lbl(WX, 534, WW, 40, "font13", look.ink3, "$INFO[Window.Property(episodes)]"), _finish_rise(450), READY),
        _screen(lines(
            f'<control type="grouplist"><left>{WX - 6}</left><top>620</top><width>{WW}</width><height>78</height>'
            '<orientation>horizontal</orientation><itemgap>4</itemgap><usecontrolwidth>true</usecontrolwidth>',
            buttons, "</control>"), _finish_rise(600)),
        _poster(look, tag, poster),       # last: the stamp lands on top of everything
    )
