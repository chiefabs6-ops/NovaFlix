"""Passing a stream from the script that chose it to the short plugin call Kodi plays it through (ui.play).

A stream's address can hold a key. Kodi writes the address of what it plays to its log, and window properties can be
read by other programs, so neither gets it readable: the property holds it scrambled, the plugin address holds only
the one-time key, and the property is gone as soon as it was read."""

import base64
import hashlib
import json
import os

from resources.lib import brand
from resources.lib.kodi import ui

HANDOFF_PROPERTY = f"{brand.PREFIX}.playing"      # the announcement of the video that starts now
PROPERTY = f"{brand.PREFIX}_stream"
UNWANTED = f"{brand.PREFIX}_called_off"   # the announcements (playback/monitor.py) of the last starts the owner called off
REMEMBERED = 5   # a slow one can still be opening while the owner picks the next and calls that off too


def _scramble(data, key):
    stream = b"".join(hashlib.sha256(key + n.to_bytes(4, "big")).digest() for n in range(len(data) // 32 + 1))
    return bytes(a ^ b for a, b in zip(data, stream))


def put(payload):
    """Leave payload (JSON data) for take(); returns the key."""
    key = os.urandom(16)
    ui.set_window_property(PROPERTY, base64.b64encode(_scramble(json.dumps(payload).encode("utf-8"), key)).decode("ascii"))
    return key.hex()


def take(key):
    """What put() left under this key, once; None when it is gone. One left under another key stays: it is newer."""
    waiting = ui.get_window_property(PROPERTY)
    try:
        payload = json.loads(_scramble(base64.b64decode(waiting), bytes.fromhex(key)).decode("utf-8")) if waiting else None
    except ValueError:
        return None
    ui.clear_window_property(PROPERTY)
    return payload


def is_waiting():
    """Kodi has not asked for the stream yet: xbmc.Player().play() only leaves it a message."""
    return bool(ui.get_window_property(PROPERTY))


def start_of(announced):
    """The number of the start this announcement is about ("" for none): ui.play puts it in the address Kodi plays, so the
    service can tell which start a file belongs to."""
    try:
        return str(json.loads(announced or "{}").get("start") or "")
    except (ValueError, AttributeError):
        return ""


def _marks():
    try:
        return json.loads(ui.get_window_property(UNWANTED) or "[]")
    except ValueError:
        return []


def call_off(announced):
    """The owner changed their mind. True: Kodi has not asked for the stream yet and will get none. False: Kodi is opening it.
    Then the service stops it once it plays (called_off); a stop before that would hold Kodi's whole screen until the server
    answers. The mark comes first and play/ready looks at it last, so no start slips through between the two."""
    ui.set_window_property(UNWANTED, json.dumps(([m for m in _marks() if m != announced] + [announced])[-REMEMBERED:]))
    if not is_waiting():
        return False
    ui.clear_window_property(PROPERTY)
    return True


def called_off(announced):
    return bool(announced) and announced in _marks()


def called_off_start(start):
    """The announcement of this called-off start, or None."""
    return next((m for m in _marks() if start and start_of(m) == start), None)
