"""Passing a stream from the script that chose it to the short plugin call Kodi plays it through (ui.play).

A stream's address can hold a key. Kodi writes the address of what it plays to its log, and window properties can be
read by other programs, so neither gets it readable: the property holds it scrambled, the plugin address holds only
the one-time key, and the property is gone as soon as it was read."""

import base64
import hashlib
import json
import os

from resources.lib.kodi import ui

PROPERTY = "novaflix.stream"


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
