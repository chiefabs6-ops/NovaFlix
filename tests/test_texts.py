"""The words on screen are about films and shows (NovaFlix is not the anime add-on it was forked from)."""

import os
import re

import pytest

from helpers import fixture  # noqa: F401 - puts the add-on on the path like the other tests

PO = os.path.join(os.path.dirname(__file__), "..", "plugin.video.novaflix", "resources", "language",
                  "resource.language.en_gb", "strings.po")
with open(PO, encoding="utf-8") as f:
    TEXTS = {int(i): t for i, t in re.findall(r'msgctxt "#(\d+)"\nmsgid "(.*)"', f.read())}


def test_search_is_for_films_and_shows():
    assert TEXTS[30032] == "Search films and shows"
    assert not [t for t in TEXTS.values() if "anime" in t.lower()]


@pytest.mark.parametrize("string_id", [
    30140,  # source row: the release picked last time
    30150,  # no sources
    30189,  # which file of the torrent
    30220,  # playback failed
    30226,  # empty Continue Watching
])
def test_texts_shown_for_films_say_nothing_about_episodes(string_id):
    assert "episode" not in TEXTS[string_id].lower()


@pytest.mark.parametrize("string_id,banned", [
    (30105, "favourite"), (30111, "favourite"), (30111, "show details"), (30233, "neon"),
    (30215, "signs"),
])
def test_settings_texts_describe_novaflix(string_id, banned):
    assert banned not in TEXTS[string_id].lower()
