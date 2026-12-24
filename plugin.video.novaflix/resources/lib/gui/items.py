# plugin.video.novaflix/resources/lib/gui/items.py
"""Card -> xbmcgui.ListItem for the NovaFlix layouts (M12)."""

import xbmcgui

from resources.lib.gui import cards

CHIPS = 6  # tab chips the source drawer draws (All + five qualities)
# card kind -> (room of a line in font sizes, lines) of the names on tiles, as tools/gen_layouts.py draws them
TILE_NAMES = {"tile": (14.2, 3), "genre": (8.2, 2)}


def to_listitem(card):
    item = xbmcgui.ListItem(label=card.label, label2=card.label2, offscreen=True)
    art = {}
    if card.poster:
        art.update(poster=card.poster, icon=card.poster)
    icon = ""
    if card.wide and card.wide.startswith("icon:"):
        icon = f"av-icon-{card.wide[5:]}.png"
    elif card.wide:
        art.update(thumb=card.wide, fanart=card.backdrop or card.wide)
    elif card.backdrop:
        art.update(fanart=card.backdrop)
    if art:
        item.setArt(art)
    item.setProperty("watched", "true" if card.watched else "")
    item.setProperty("note", card.note)
    item.setProperty("status", card.status)
    item.setProperty("kind", card.kind)
    item.setProperty("avail", card.avail)
    item.setProperty("icon", icon)
    item.setProperty("has_wide", "true" if card.wide and not icon else "")
    for key in ("plot", "year", "rating", "genres", "kind_label", "badge", "details"):
        item.setProperty(key, getattr(card, key))
    for key in ("meta_line", "ep_heading", "ep_title", "avail_text", "size", "state", "progress", "news", "logo",
                "layout", "heading"):
        item.setProperty(key, getattr(card, key))
    item.setProperty("tag", card.tag)
    item.setProperty("tag_label", card.tag_label)
    item.setProperty("chip_wide", "")
    if card.kind in TILE_NAMES:
        for n, line in enumerate(cards.tile_lines(card.label, *TILE_NAMES[card.kind])):
            item.setProperty(f"line{n}", line)
    for n in range(CHIPS):
        item.setProperty(f"chip{n}", card.chips[n] if n < len(card.chips) else "")
    if card.position > 0 and card.duration > 0:
        item.getVideoInfoTag().setResumePoint(card.position, card.duration)
    return item


def to_listitems(page_cards):
    return [to_listitem(c) for c in page_cards]
