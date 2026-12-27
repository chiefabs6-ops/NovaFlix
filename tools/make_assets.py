# tools/make_assets.py
"""Generate NovaFlix UI images (M12). Developer machine only; the add-on never imports Pillow.

Usage:  .venv\\Scripts\\python tools\\make_assets.py
Colours here are the single source for the PNGs (XML tints white shapes with colordiffuse).
Icons: Material Symbols Rounded (Apache-2.0), downloaded once into tools/.cache.
"""

import os
import urllib.request

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MEDIA = os.path.join(ROOT, "plugin.video.novaflix", "resources", "skins", "Default", "media")
CACHE = os.path.join(ROOT, "tools", ".cache")
LOGO_SOURCE = os.path.join(ROOT, "tools", "source_art", "novaflix-logo-source.png")
FONT_BASE = "https://raw.githubusercontent.com/google/material-design-icons/master/"
FONT_FILE = "variablefont/MaterialSymbolsRounded%5BFILL,GRAD,opsz,wght%5D"
LICENSE_URL = FONT_BASE + "LICENSE"

# Cinematic UI (0.4.0, owner 2026-10-23): near-black ground, cyan the one accent; no purple or blue.
BG = (5, 7, 10)
CYAN = (0, 166, 214)
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)

ICONS = ["home", "search", "play_circle", "format_list_bulleted", "star", "schedule", "calendar_month",
         "trending_up", "local_fire_department", "auto_awesome", "grid_view", "inventory_2", "settings",
         "play_arrow", "info", "check_circle", "favorite", "chevron_right", "history", "add_link", "folder", "movie",
         "explore", "expand_more", "expand_less",
         "visibility", "bookmark", "pause_circle", "cancel", "smartphone"]


def save(img, name):
    img.save(os.path.join(MEDIA, name), optimize=True)


AA = 4  # shapes are drawn this many times larger, then scaled down: smooth edges on the TV


def smooth(size, draw):
    """An anti-aliased image: draw(ImageDraw, scale) paints at AA x size; the result is scaled down."""
    big = Image.new("RGBA", (size[0] * AA, size[1] * AA), (0, 0, 0, 0))
    draw(ImageDraw.Draw(big), AA)
    return big.resize(size, Image.LANCZOS)


def rounded(size, radius, fill=WHITE + (255,)):
    return smooth(size, lambda d, k: d.rounded_rectangle((0, 0, size[0] * k - 1, size[1] * k - 1), radius * k, fill=fill))


def outline(size, radius, width):
    return smooth(size, lambda d, k: d.rounded_rectangle((0, 0, size[0] * k - 1, size[1] * k - 1), radius * k,
                                                        outline=WHITE + (255,), width=width * k))


def stops(size, horizontal, colour, points):
    """A one-colour fade whose alpha runs piecewise-linearly through (position 0..1, alpha 0..1) points."""
    w, h = size
    length = w if horizontal else h
    alphas = []
    for i in range(length):
        t = i / (length - 1)
        for (p0, a0), (p1, a1) in zip(points, points[1:]):
            if p0 <= t <= p1:
                alphas.append(a0 + (a1 - a0) * ((t - p0) / (p1 - p0) if p1 > p0 else 0))
                break
        else:
            alphas.append(points[-1][1] if t > points[-1][0] else points[0][1])
    img = Image.new("RGBA", size)
    px = img.load()
    for x in range(w):
        for y in range(h):
            px[x, y] = colour + (round(255 * alphas[x if horizontal else y]),)
    return img


def vignette():
    """Darkens the edges of a hero picture; clear around (78 %, 30 %). Drawn small, scaled by Kodi."""
    w, h = 480, 270
    cx, cy = 0.78 * w, 0.30 * h
    img = Image.new("RGBA", (w, h))
    px = img.load()
    for x in range(w):
        for y in range(h):
            d = (((x - cx) / (1.2 * w)) ** 2 + ((y - cy) / (0.9 * h)) ** 2) ** 0.5 / 0.5
            if d <= 0.35:
                a = 0.0
            elif d <= 0.75:
                a = 0.55 * (d - 0.35) / 0.40
            else:
                a = min(0.85, 0.55 + 0.30 * (d - 0.75) / 0.25)
            px[x, y] = BG + (round(255 * a),)
    return img


def spotlight(size, colour, reach, points):
    """stops() from the middle outwards: reach is the ellipse (share of width, share of height) where the last point is."""
    w, h = size
    img = Image.new("RGBA", size)
    px = img.load()
    for y in range(h):
        for x in range(w):
            t = min(1.0, (((x - (w - 1) / 2) / (w * reach[0])) ** 2 + ((y - (h - 1) / 2) / (h * reach[1])) ** 2) ** 0.5)
            for (p0, a0), (p1, a1) in zip(points, points[1:]):
                if p0 <= t <= p1:
                    px[x, y] = colour + (int(255 * (a0 + (a1 - a0) * (t - p0) / (p1 - p0)) + 0.5),)
                    break
    return img


def fetch(url, name):
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, name)
    if not os.path.exists(path):
        urllib.request.urlretrieve(url, path)
    return path


def icon_font():
    font_path = fetch(FONT_BASE + FONT_FILE + ".ttf", "MaterialSymbolsRounded.ttf")
    codepoints_path = fetch(FONT_BASE + FONT_FILE + ".codepoints", "MaterialSymbolsRounded.codepoints")
    codepoints = {}
    with open(codepoints_path, encoding="utf-8") as f:
        for line in f:
            name, code = line.split()
            codepoints[name] = chr(int(code, 16))
    font = ImageFont.truetype(font_path, 52)
    font.set_variation_by_axes([0, 0, 48, 400])  # FILL, GRAD, opsz, wght
    return font, codepoints


def icons():
    font, codepoints = icon_font()
    for name in ICONS:
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        ImageDraw.Draw(img).text((32, 32), codepoints[name], font=font, fill=WHITE + (255,), anchor="mm")
        save(img, f"av-icon-{name}.png")
    licence = urllib.request.urlopen(LICENSE_URL).read().decode("utf-8")
    with open(os.path.join(MEDIA, "LICENSE-material-symbols.txt"), "w", encoding="utf-8") as f:
        f.write("Icons av-icon-*.png are rendered from Material Symbols Rounded by Google.\n\n" + licence)


LOGO_INSIDE = (50, 65, 1203, 1187)  # ~8 px outside the neon frame's glow (frame: x 58-1195, y 73-1179)
LOGO_RADIUS = 150                   # the frame's rounded corners; the drawn checkerboard outside goes


def _backdrop(image):
    """Mask of the drawn grey checkerboard reachable from the edges (the source PNG has no
    transparency). Grey = low saturation and light; the neon glow is saturated, so it stops there."""
    rgb = image.convert("RGB")
    w, h = rgb.size
    px = rgb.load()
    mask = Image.new("L", (w, h), 0)
    out = mask.load()

    def grey(xy):
        r, g, b = px[xy]
        return max(r, g, b) - min(r, g, b) < 28 and min(r, g, b) > 140

    stack = [(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for y in range(h) for x in (0, w - 1)]
    while stack:
        x, y = stack.pop()
        if out[x, y] or not grey((x, y)):
            continue
        out[x, y] = 255
        stack.extend(n for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)) if 0 <= n[0] < w and 0 <= n[1] < h)
    return mask


def logo():
    """Owner: keep the neon frame, drop the background outside it. Everything outside the
    frame's rounded shape and the padding to a square are transparent."""
    inside = Image.open(LOGO_SOURCE).convert("RGBA").crop(LOGO_INSIDE)
    w, h = inside.size
    alpha = rounded((w, h), LOGO_RADIUS).getchannel("A")
    alpha.paste(0, mask=_backdrop(inside))
    inside.putalpha(alpha)
    side = max(w, h)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.alpha_composite(inside, ((side - w) // 2, (side - h) // 2))
    square.resize((280, 280), Image.LANCZOS).save(os.path.join(MEDIA, "av-logo.png"), optimize=True)
    icon = square.resize((512, 512), Image.LANCZOS)
    # New file name: Kodi caches icons by path, so the new logo shows without waiting a day.
    for addon in ("plugin.video.novaflix", "script.novaflix", "repository.novaflix"):
        icon.save(os.path.join(ROOT, addon, "novaflix-icon.png"), optimize=True)


def fanart():
    """1920x1080 add-on background: the ground with one soft cyan glow bottom right.
    Drawn small and scaled up, so the glow stays smooth."""
    small = Image.new("RGB", (192, 108), BG)
    layer = Image.new("L", small.size, 0)
    ImageDraw.Draw(layer).ellipse((100, 50, 250, 160), fill=60)
    small = Image.composite(Image.new("RGB", small.size, CYAN), small, layer.filter(ImageFilter.GaussianBlur(28)))
    image = small.resize((1920, 1080), Image.BICUBIC)
    for addon in ("plugin.video.novaflix", "script.novaflix", "repository.novaflix"):
        image.save(os.path.join(ROOT, addon, "fanart.png"), optimize=True)


def animations():
    """What the animations shared with AniVerse need (tools/layout_parts.py, tools/motion_screens.py)."""
    def tick(d, k):
        points = [(14 * k, 33 * k), (26 * k, 45 * k), (50 * k, 20 * k)]
        d.line(points, fill=WHITE + (255,), width=6 * k, joint="curve")
        for x, y in (points[0], points[-1]):
            d.ellipse((x - 3 * k, y - 3 * k, x + 3 * k, y + 3 * k), fill=WHITE + (255,))
    save(smooth((64, 64), tick), "av-i-check.png")

    def plus(d, k):
        for box in ((29, 13, 35, 51), (13, 29, 51, 35)):
            d.rounded_rectangle([v * k for v in box], 3 * k, fill=WHITE + (255,))
    save(smooth((64, 64), plus), "av-i-plus.png")
    save(smooth((116, 116), lambda d, k: d.ellipse((0, 0, 116 * k - 1, 116 * k - 1), fill=WHITE + (255,))), "av-circle116.png")
    save(rounded((64, 64), 14), "av-r14.png")
    save(spotlight((480, 270), BG, (.75, .62), [(0, .85), (.45, .6), (1, .2)]), "av-shade-start.png")
    save(stops((8, 32), False, WHITE, [(0, 0), (.3, .12), (.5, .6), (.7, .12), (1, 0)]), "av-line-glow.png")


def main():
    os.makedirs(MEDIA, exist_ok=True)
    save(Image.new("RGBA", (8, 8), WHITE + (255,)), "av-white.png")
    # Cinematic UI
    save(rounded((64, 64), 10), "av-r10.png")
    save(outline((64, 64), 10, 3), "av-r10-ring.png")
    save(rounded((132, 66), 33), "av-pill66.png")
    save(outline((132, 66), 33, 3), "av-pill66-ring.png")
    save(outline((156, 78), 39, 3), "av-pill78-ring.png")
    save(rounded((88, 44), 22), "av-pill44.png")  # tab chips: a pill drawn at their own height
    save(outline((108, 54), 27, 3), "av-pill54-ring.png")  # focus ring 5 px outside a 44 px chip
    save(rounded((112, 56), 28), "av-pill56.png")  # Genres: Films / Shows tabs
    save(rounded((104, 52), 26), "av-pill52.png")  # Explore chips and My List tabs
    save(outline((124, 62), 31, 3), "av-pill62-ring.png")  # focus ring 5 px outside a 52 px chip
    save(rounded((84, 42), 21), "av-pill42.png")  # Search: recent searches
    # Explore chips (buttons sized to their words): a 52 px pill inset 5 px; on focus white with a 3 px cyan ring
    for name, kind in (("av-chip.png", "fill"), ("av-chip-focus.png", "focus"), ("av-chip-line.png", "line")):
        def chip(d, k, kind=kind):
            box = (5 * k, 5 * k, 119 * k - 1, 57 * k - 1)
            if kind == "line":
                d.rounded_rectangle(box, 26 * k, outline=WHITE + (255,), width=2 * k)
            else:
                d.rounded_rectangle(box, 26 * k, fill=WHITE + (255,))
            if kind == "focus":
                d.rounded_rectangle((0, 0, 124 * k - 1, 62 * k - 1), 31 * k, outline=CYAN + (255,), width=3 * k)
        save(smooth((124, 62), chip), name)
    save(outline((104, 52), 26, 3), "av-pill52-ring.png")  # focus ring 5 px outside a 42 px chip
    save(stops((8, 512), False, BG, [(0, .6), (.45, .85), (1, 1)]), "av-shade-search.png")
    save(stops((1160, 8), True, BG, [(0, 0), (.12, .85), (.3, 1), (1, 1)]), "av-shade-panel.png")  # source list
    # Search bar and its buttons, 72 px high: the fill inset 6 px, on focus a 3 px cyan ring at the edge
    for name, fill in (("searchbar", (30, 38, 48, 230)), ("btn84", WHITE + (36,))):
        for focused in (False, True):
            def paint(d, k, fill=fill, focused=focused):
                d.rounded_rectangle((6 * k, 6 * k, 162 * k - 1, 78 * k - 1), 36 * k, fill=fill)
                if focused:
                    d.rounded_rectangle((0, 0, 168 * k - 1, 84 * k - 1), 42 * k, outline=CYAN + (255,), width=3 * k)
            save(smooth((168, 84), paint), f"av-{name}{'-focus' if focused else ''}.png")
    save(rounded((64, 32), 16), "av-pill32.png")  # small badges on posters  # focus ring 6 px outside a 66 px pill
    save(rounded((96, 96), 22), "av-r22.png")
    save(rounded((32, 6), 3), "av-bar.png")
    save(stops((1920, 8), True, BG, [(0, .92), (.28, .70), (.58, 0), (1, 0)]), "av-shade-hero.png")
    save(stops((8, 512), False, BG, [(0, 0), (.38, 0), (.58, .60), (.78, 1), (1, 1)]), "av-shade-bottom.png")
    save(stops((8, 256), False, BLACK, [(0, 0), (.28, 0), (.52, .20), (1, .85)]), "av-shade-card.png")
    save(stops((1920, 8), True, BG, [(0, .98), (.26, .97), (.40, .80), (.64, 0), (1, 0)]), "av-shade-menu.png")
    save(vignette(), "av-vignette.png")
    # Masks drawn at the card's own size, so the 10 px corners stay round (diffuse textures do not take a border)
    save(rounded((420, 236), 10), "av-mask-wide10.png")
    save(rounded((200, 300), 10), "av-mask-poster10.png")
    # Pill buttons for rows of buttons in a grouplist (the ring cannot be a separate image there):
    # the fill inset 6 px, and on focus a 3 px cyan ring at the edge with a 3 px gap.
    for name, fill in (("primary", WHITE + (255,)), ("secondary", WHITE + (36,))):
        for focused in (False, True):
            def paint(d, k, fill=fill, focused=focused):
                d.rounded_rectangle((6 * k, 6 * k, 150 * k - 1, 72 * k - 1), 33 * k, fill=fill)
                if focused:
                    d.rounded_rectangle((0, 0, 156 * k - 1, 78 * k - 1), 39 * k, outline=CYAN + (255,), width=3 * k)
            tex = smooth((156, 78), paint)
            save(tex, f"av-btn-{name}{'-focus' if focused else ''}.png")
    spinner = smooth((64, 64), lambda d, k: d.arc((6 * k, 6 * k, 58 * k - 1, 58 * k - 1), 300, 210,
                                                  fill=WHITE + (255,), width=5 * k))
    save(spinner, "av-spinner.png")
    dot = smooth((16, 16), lambda d, k: d.ellipse((0, 0, 16 * k - 1, 16 * k - 1), fill=WHITE + (255,)))
    save(dot, "av-dot.png")
    circle = smooth((92, 92), lambda d, k: d.ellipse((0, 0, 92 * k - 1, 92 * k - 1), fill=WHITE + (255,)))
    save(circle, "av-circle92.png")  # the source list's play circle, at its own size
    # Up next countdown (board 4): a grey track and a cyan arc filled i/20 clockwise from 12 o'clock
    for i in range(21):
        def ring(d, k, i=i):
            box = (2 * k, 2 * k, 42 * k - 1, 42 * k - 1)
            d.ellipse(box, outline=(211, 216, 223, 255), width=4 * k)
            if i == 20:
                d.ellipse(box, outline=CYAN + (255,), width=4 * k)
            elif i:
                d.arc(box, -90, -90 + 18 * i, fill=CYAN + (255,), width=4 * k)
        save(smooth((44, 44), ring), f"av-ring-{i:02d}.png")
    animations()
    icons()
    logo()
    fanart()
    print(f"assets written to {MEDIA}")


if __name__ == "__main__":
    main()
