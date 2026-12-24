"""Home hero Play and "Search again" (gui/actions.py)."""

import xbmc
import xbmcgui

from resources.lib import media
from resources.lib.gui import actions, ids
from resources.lib.kodi import paths
from resources.lib.metadata.library import Library
from resources.lib.storage.watching import WatchHistory

SHOW = media.Title("tv", 5, "Show", date="2020-01-01", seasons=[media.SeasonRef(1, air_date="2020-01-01")],
                   last_aired=(1, 6, "2020-02-06"))


def history(monkeypatch):
    monkeypatch.setattr(Library, "title", lambda *a: SHOW)
    monkeypatch.setattr(Library, "_season", lambda self, title, season: [
        media.Episode(5, 1, n, air_date="2020-01-0%d" % n) for n in range(1, 7)])
    h = WatchHistory(paths.profile_dir())
    h.remember_title(SHOW)
    return h


def test_play_goes_on_at_the_next_episode_not_seen_yet(monkeypatch):
    h = history(monkeypatch)
    h.mark_many("tv", 5, [(1, 1), (1, 2), (1, 4)])
    h.mark("tv", 5, 1, 3, True)     # ticked last
    actions.play_title(SHOW)
    assert xbmc.builtins_executed[-1].endswith("watch?type=tv&id=5&s=1&e=5)")


def test_search_again_asks_where_to_start(monkeypatch):
    h = history(monkeypatch)
    h.save_position("tv", 5, 1, 2, 600, 3000)
    for answer, url in ((0, "watch?type=tv&id=5&s=1&e=2&resume=600&refresh=1)"), (1, "watch?type=tv&id=5&s=1&e=2&refresh=1)")):
        def choose(window, at=answer):
            window.getControl(ids.MENU_LIST).selectItem(at)
            window.onClick(ids.MENU_LIST)
        xbmcgui.modal_scripts.append(choose)
        actions.search_again("tv", 5, 1, 2)
        assert xbmc.builtins_executed[-1].endswith(url)
        xbmcgui.window_properties.clear()
    ran = len(xbmc.builtins_executed)
    xbmcgui.modal_scripts.append(lambda window: window.onAction(xbmcgui.Action(92)))
    actions.search_again("tv", 5, 1, 2)      # Back: nothing starts
    assert len(xbmc.builtins_executed) == ran
