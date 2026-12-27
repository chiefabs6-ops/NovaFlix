# tools/layout_parts.py
"""The small parts every layout is made of, and the moves of the animations. They know no colours and no names of an
add-on: those are given to them (tools/gen_layouts.py)."""

import math


def neg(cond):
    """The opposite condition, without a double "!!" (cond is one term)."""
    return cond[1:] if cond.startswith("!") else "!" + cond


def _visible(cond):
    return f"<visible>{cond}</visible>" if cond else ""


def img(left, top, width, height, texture, diffuse=None, border=None, visible=None, extra=""):
    attrs = (f' border="{border}"' if border is not None else "") + (f' colordiffuse="{diffuse}"' if diffuse else "")
    return (f'<control type="image"><left>{left}</left><top>{top}</top><width>{width}</width><height>{height}</height>'
            f'<texture{attrs}>{texture}</texture>{extra}{_visible(visible)}</control>')


def lbl(left, top, width, height, font, color, label, visible=None, align=None, aligny="center", extra=""):
    parts = [f'<control type="label"><left>{left}</left><top>{top}</top><width>{width}</width><height>{height}</height>',
             f"<font>{font}</font><textcolor>{color}</textcolor>"]
    if align:
        parts.append(f"<align>{align}</align>")
    if aligny:
        parts.append(f"<aligny>{aligny}</aligny>")
    parts.append(f"<label>{label}</label>{extra}{_visible(visible)}</control>")
    return "".join(parts)


def lines(*parts):
    return "\n".join(p for p in parts if p)


def group(left, top, width, height, children, visible=None, extra="", control_id=None):
    gid = f' id="{control_id}"' if control_id else ""
    return lines(f'<control type="group"{gid}><left>{left}</left><top>{top}</top><width>{width}</width>'
                 f'<height>{height}</height>{extra}{_visible(visible)}', children, "</control>")


# -- moves -------------------------------------------------------------------------------------------------

def one_move(kind, *effects, condition="", reversible=True):
    """Several effects as ONE <animation>. Kodi starts only the first animation of a kind (WindowOpen, Visible, Hidden ...) on
    a control, so a fade and a slide in two tags would only fade. Conditional ones all run. Two more of Kodi's ways (21.3
    source): a WindowOpen animation with a delay keeps its control hidden until the delay is over, and a window closes only
    when its running WindowOpen animations have played back, unless reversible is off."""
    when = f' condition="{condition}"' if condition else ""
    back = "" if reversible else ' reversible="false"'
    return f'<animation type="{kind}"{when}{back}>' + "".join(f"<effect {e}/>" for e in effects) + "</animation>"


# List cards that move now: gui/motion.py begin() puts the same mark on the cards and on Kodi's Home window; end() takes the
# window's away. A condition in a list card may ask only the card itself or a window by its name: Kodi asks a plain
# Window.Property and Container(id) of whatever is on top, also a dialog that is still fading out, so the card would first
# be there and move later (seen on 2026-12-25). It stands last: most cards are out before it.
def moves_now(prefix):
    return f"String.IsEqual(ListItem.Property(moves),Window(home).Property({prefix}.moves))"


# Cards in waves (owner, 2026-12-25): a new page's first cards arrive column by column. gui/wave.py Wave gives each of them
# its turn, its column (ListItem.Property(wave)).
# Kodi makes a card's focused and plain look apart, each when it is first drawn, and its animation plays then. So the card a
# list opens on has its own turn ("s1") in the focused look only: a key that leaves it plays nothing again.
WAVE_STEP, WAVE_TIME, WAVE_TURNS = 60, 300, 8   # ms; 7 * 60 + 300 = 720


def wave_card(content, width, height, focused, moving, turns=WAVE_TURNS, selected_turns=1, step=WAVE_STEP, rise=24, time=WAVE_TIME,
              start=0, visible=None):
    """A card's own group for the wave: one animation per turn (the delay cannot be an infolabel). turns: the columns on the
    screen; selected_turns: how far along the card can stand that its list opens on (gui/wave.py turn). moving: moves_now(). The first starts
    after `start` ms, `rise` px lower (negative: higher)."""
    turns = [(f"s{n + 1}" if focused else n + 1, start + n * step) for n in range(selected_turns if focused else turns)]
    moves = "".join(one_move(
        "Conditional", f'type="fade" start="0" end="100" time="{time}" delay="{delay}" tween="cubic" easing="out"',
        f'type="slide" start="0,{rise}" end="0,0" time="{time}" delay="{delay}" tween="cubic" easing="out"',
        condition=f"String.IsEqual(ListItem.Property(wave),{turn}) + {moving}", reversible=False) for turn, delay in turns)
    return group(0, 0, width, height, content, extra=moves, visible=visible)


def pop(cx, cy, when):
    """An icon jumps up and settles (owner, 2026-12-27: the heart and the star): 60 -> 140 -> 95 -> 100 % in 0.32 s."""
    zoom = f'type="zoom" center="{cx},{cy}"'
    return one_move("Conditional", f'{zoom} start="60" end="140" time="145" delay="0" tween="cubic" easing="out"',
                    f'{zoom} start="100" end="68" time="95" delay="145" tween="cubic" easing="inout"',
                    f'{zoom} start="100" end="105" time="80" delay="240"', condition=when, reversible=False)


def sparks(cx, cy, near, when, accent, ink):
    """Around an icon that pops: a ring opens and eight dots fly out from near px, gone within 0.53 s. The group shows only
    while `when` holds: without its animation it would stand there. The row around it needs room (pill_row)."""
    def flying(delay, time, *moves):
        rise = time // 4
        return one_move("Conditional", f'type="fade" start="0" end="100" time="{rise}" delay="{delay}"',
                        f'type="fade" start="100" end="0" time="{time - rise}" delay="{delay + rise}"', *moves,
                        condition=when, reversible=False)
    ring = img(cx - 39, cy - 39, 78, 78, "av-pill78-ring.png", accent, border=39, extra=flying(
        40, 380, f'type="zoom" start="40" end="{155 if near > 40 else 125}" center="{cx},{cy}" time="380" delay="40" '
                 'tween="cubic" easing="out"'))
    dots = []
    for n in range(8):
        x, y = math.cos(math.pi * (n / 4 + 0.125)), math.sin(math.pi * (n / 4 + 0.125))
        start, end = (f"{round(x * r)},{round(y * r)}" for r in (near / 2, near + 30))
        dots.append(img(cx - 5, cy - 5, 10, 10, "av-dot.png", accent if n % 2 else ink, extra=flying(
            70, 460, f'type="slide" start="{start}" end="{end}" time="460" delay="70" tween="cubic" easing="out"')))
    return group(0, 0, 2 * cx, 2 * cy, lines(ring, *dots), visible=when)


STAMP = 112   # px; its picture is av-circle116.png


def stamp(width, height, when, disc, tick, picture="av-i-check.png"):
    """A big tick lands in the middle of a card: the episode has just been watched. disc, tick: their colours."""
    x, y = width // 2, height // 2
    center = f'center="{x},{y}"'
    return group(0, 0, width, height, lines(
        img(x - STAMP // 2, y - STAMP // 2, STAMP, STAMP, "av-circle116.png", disc),
        img(x - 32, y - 32, 64, 64, picture, tick)),
        extra=one_move("Conditional", 'type="fade" start="0" end="100" delay="60" time="90"',
                       f'type="zoom" start="240" end="100" {center} delay="60" time="300" tween="back" easing="out"',
                       f'type="rotate" start="18" end="0" {center} delay="60" time="300" tween="cubic" easing="out"',
                       condition=when, reversible=False))


def bar_runs(left, top, delay, time, moving):
    """A progress bar's fill runs on from where it was: one zoom for each ListItem.Property(bar_from), 0 to 95 (gui/cards.py
    BAR_STEP; the start of a zoom cannot be an infolabel)."""
    return "".join(one_move("Conditional", f'type="zoom" start="{step},100" end="100,100" center="{left},{top}" delay="{delay}" '
                            f'time="{time}" tween="cubic" easing="out"', reversible=False,
                            condition=f"String.IsEqual(ListItem.Property(bar_from),{step}) + {moving}") for step in range(0, 100, 5))
