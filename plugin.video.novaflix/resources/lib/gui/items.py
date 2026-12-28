# plugin.video.novaflix/resources/lib/gui/items.py
"""Card -> xbmcgui.ListItem for the NovaFlix layouts (M12)."""

import xbmcgui

from resources.lib.gui import cards, wave

IN_PLACE_MAX = 20   # cards changed on the screen in one go: each word waits for Kodi's lock, and the stick would stutter
CHIPS = 6  # tab chips the source drawer draws (All + five qualities)
# card kind -> (room of a line in font sizes, lines) of the names on tiles, as tools/gen_layouts.py draws them
TILE_NAMES = {"tile": (14.2, 3), "genre": (8.2, 2)}


def look(card):
    """(art, properties) of a card's list item; its label and label2 are the card's own."""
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
    properties = {key: getattr(card, key) for key in (
        "note", "status", "kind", "avail", "plot", "year", "rating", "genres", "kind_label", "badge", "details", "meta_line",
        "ep_heading", "ep_title", "avail_text", "size", "state", "progress", "news", "logo", "layout", "heading", "tag",
        "tag_label")}
    # the bar of a wide card; ListItem.PercentPlayed would need a new list item for every change
    played = int(100 * card.position / card.duration) if card.position > 0 and card.duration > 0 else 0
    properties.update(watched="true" if card.watched else "", icon=icon, has_wide="true" if card.wide and not icon else "",
                      chip_wide="", played=str(played) if played else "")
    if card.kind in TILE_NAMES:
        for n, line in enumerate(cards.tile_lines(card.label, *TILE_NAMES[card.kind])):
            properties[f"line{n}"] = line
    for n in range(CHIPS):
        properties[f"chip{n}"] = card.chips[n] if n < len(card.chips) else ""
    return art, properties


def to_listitem(card):
    item = xbmcgui.ListItem(label=card.label, label2=card.label2, offscreen=True)
    art, properties = look(card)
    if art:
        item.setArt(art)
    for key, value in properties.items():
        item.setProperty(key, value)
    return item


def update(window, control_id, shown, page_cards, first=None):
    """Make the list that shows `shown` show `page_cards`, when they are the same cards with a few other words (an episode
    was watched, its availability came): written on the cards that are there. New list items would load their pictures
    again, and the row would blink. False when the list must be filled again, also when many cards change. first: called when it
    can be done, before anything is written."""
    if not page_cards or not len(page_cards) == len(shown) == window.getControl(control_id).size():
        return False
    changes = {}
    for n, (old, new) in enumerate(zip(shown, page_cards)):
        (art, before), (new_art, after) = look(old), look(new)
        if (old.label, art, before.keys()) != (new.label, new_art, after.keys()):
            return False
        found = {key: value for key, value in after.items() if value != before[key]}
        if found or old.label2 != new.label2:
            changes[n] = found
    if len(changes) > IN_PLACE_MAX:
        return False
    if first:
        first()
    for n, found in changes.items():
        item = wave.shown_card(window, control_id, n)
        if shown[n].label2 != page_cards[n].label2:
            item.setLabel2(page_cards[n].label2)
        for key, value in found.items():
            item.setProperty(key, value)
    return True


def to_listitems(page_cards):
    return [to_listitem(c) for c in page_cards]
