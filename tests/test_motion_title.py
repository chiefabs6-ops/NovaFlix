"""The title page with Animations on Full (planning/decisions.md DEC-074): back from a video the bar of that episode runs on, the
tick lands and UP NEXT moves on; the same after marking by hand; another season arrives card by card; My List pops."""

import xml.etree.ElementTree as ET

import pytest
import xbmc
import xbmcaddon
import xbmcgui

from resources.lib.gui import card_moves, ids, loader, motion, title as title_view, wave
from resources.lib.kodi import paths, ui
from resources.lib.sources import availability as av
from resources.lib.storage.watching import WatchHistory
from test_title_page import choose_in_menu, episodes, pick_season, tmdb
from tools import gen_layouts

SKIN = gen_layouts.LAYOUTS + "/novaflix-show.xml"
LENGTH = 3000.0


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(card_moves, "_clock", lambda: now[0])
    return now


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(av, "check", lambda *a: av.Availability(av.AVAILABLE))
    monkeypatch.setattr(title_view, "_pause", lambda s: None)


def make(full=True, ident=("tv", 1396)):
    tmdb()
    window = title_view.TitleWindow("novaflix-show.xml", "", "Default", "1080i")
    page = title_view.TitlePage(window, *ident, loader.Loader(spawn=loader.inline))
    window.page = page
    xbmcaddon.settings[motion.SETTING] = 0 if full else 1
    motion.mark(window)
    window.onInit()
    return page


def moving(page):
    """{card index: its motion properties} of the cards with the mark of Kodi's Home window."""
    mark = ui.get_window_property(motion.MOVES_PROPERTY)
    found = {n: {k: item.properties.get(k) for k in title_view.MOVES if item.properties.get(k)} for n, item in enumerate(episodes(page))
             if mark and item.properties.get(motion.MOVES) == mark}
    return {n: props for n, props in found.items() if props}


def save(number, position, season=1, ident=("tv", 1396)):
    WatchHistory(paths.profile_dir()).save_position(*ident, season, number, position, LENGTH)


def begin(page):
    xbmc.cond_visibility["Player.HasVideo"] = True
    page.tick()


def close(page):
    """Kodi closes the video; the service has not saved yet."""
    xbmc.cond_visibility["Player.HasVideo"] = False
    page.tick()


def saved(page, now=[0]):
    """The service has saved and says so."""
    now[0] += 1
    ui.set_window_property("novaflix.saved", str(now[0]))
    page.tick()


def video(page, *numbers, position=LENGTH - 5, **more):
    begin(page)
    close(page)
    for number in numbers:
        save(number, position, **more)
    saved(page)


WATCHED_E1 = {0: {"bar_from": "0", "just_watched": "true", "was_tag": "next", "was_tag_label": "Up next"}, 1: {"tag_moves": "true"}}


# -- when it plays ---------------------------------------------------------------------------------------

def test_a_watched_episode_is_stamped_on_the_card_that_is_there(clock):
    page = make()
    before = list(episodes(page))
    video(page, 1)
    assert moving(page) == WATCHED_E1 and episodes(page) == before
    assert before[0].properties["watched"] == "true" and before[1].properties["tag"] == "next"


def test_nothing_changes_until_the_service_has_saved(clock):
    """Kodi closes the video first. What the history says then can be some seconds old: the bar would jump back and run again."""
    page = make()
    begin(page)
    save(1, 900)      # the service saves now and then while it plays
    close(page)
    assert moving(page) == {} and episodes(page)[0].properties["played"] == ""
    save(1, LENGTH - 5)
    saved(page)
    assert moving(page) == WATCHED_E1


def test_a_service_that_says_nothing_is_not_waited_for_long(clock):
    page = make()
    begin(page)
    save(1, 900)
    close(page)
    clock[0] += loader.SAVED_WAIT_S
    page.tick()
    assert moving(page) == {0: {"bar_from": "0"}} and episodes(page)[0].properties["played"] == "30"


def test_closed_and_saved_seen_together_play_it_too(clock):
    page = make()
    begin(page)
    save(1, LENGTH - 5)
    xbmc.cond_visibility["Player.HasVideo"] = False
    saved(page)
    assert moving(page) == WATCHED_E1


def test_the_bar_runs_on_from_where_it_was(clock):
    save(1, 600)
    page = make()
    video(page, 1, position=1200)
    assert moving(page) == {0: {"bar_from": "50"}} and episodes(page)[0].properties["played"] == "40"
    clock[0] += title_view.MOTION_S
    page.tick()
    video(page, 1)
    assert moving(page)[0]["bar_from"] == "40" and moving(page)[0]["just_watched"] == "true"


def test_only_the_episode_just_played_moves(clock):
    page = make()
    video(page, 1, 2)
    assert set(moving(page)) == {0, 1, 2} and "just_watched" not in moving(page)[0]
    assert moving(page)[1]["just_watched"] == "true" and moving(page)[2] == {"tag_moves": "true"}


def test_a_film_gets_its_tick(clock):
    page = make(ident=("movie", 438631))
    begin(page)
    close(page)
    WatchHistory(paths.profile_dir()).save_position("movie", 438631, 0, 0, LENGTH - 5, LENGTH)
    saved(page)
    assert moving(page) == {0: {"bar_from": "0", "just_watched": "true"}}


def test_marking_by_hand_plays_the_tick(clock):
    page = make()
    choose_in_menu(0)
    page._episode_menu()
    assert moving(page) == WATCHED_E1
    page.window.getControl(ids.SHOW_EPISODES).selectItem(1)
    page.place.moved()
    choose_in_menu(0)
    page._episode_menu()                       # the next one while the first still moves
    assert set(moving(page)) == {1, 2} and moving(page)[1]["just_watched"] == "true" and "tag_moves" not in moving(page)[1]


# -- when it does not ------------------------------------------------------------------------------------

def test_opening_and_reading_again_play_nothing(clock):
    save(1, LENGTH - 5)
    page = make()
    page.tick()
    page.refresh()
    assert moving(page) == {}


def test_marking_as_unwatched_plays_nothing(clock):
    save(1, LENGTH - 5)
    page = make()
    page.window.getControl(ids.SHOW_EPISODES).selectItem(0)
    page.place.moved()
    choose_in_menu(0)
    page._episode_menu()
    assert episodes(page)[0].properties["watched"] == "" and moving(page) == {}


def test_calm_shows_it_at_once_and_does_not_wait(clock):
    page = make(full=False)
    begin(page)
    save(1, LENGTH - 5)
    close(page)
    assert episodes(page)[0].properties["watched"] == "true" and moving(page) == {} and page._before is None


# -- once ------------------------------------------------------------------------------------------------

def test_it_is_over_after_about_a_second_or_with_any_key(clock):
    page = make()
    video(page, 1)
    page.tick()
    assert moving(page) == WATCHED_E1
    clock[0] += title_view.MOTION_S
    page.tick()
    assert moving(page) == {}
    video(page, 2)
    assert moving(page)[1]["just_watched"] == "true" and 0 not in moving(page)
    page.window.onAction(xbmcgui.Action(2))
    assert moving(page) == {}


def test_words_may_change_while_it_moves_but_new_cards_wait(clock):
    page = make()
    video(page, 1)
    page.avail[(1, 2)] = av.Availability(av.UNAVAILABLE)
    page.refresh()
    assert moving(page) == WATCHED_E1 and episodes(page)[1].properties["avail"] == av.UNAVAILABLE
    before = list(episodes(page))
    page.data["episodes"][2].still = "https://image.tmdb.org/t/p/w500/new.jpg"   # another picture: a new card
    page.refresh()
    assert episodes(page) == before and moving(page) == WATCHED_E1
    clock[0] += title_view.MOTION_S
    page.tick()
    assert episodes(page) != before and moving(page) == {}


def test_a_page_closed_while_cards_move_leaves_no_mark(clock, monkeypatch):
    def modal(window):
        window.onInit()
        video(window.page, 1)
        assert moving(window.page) == WATCHED_E1
    tmdb()
    monkeypatch.setattr(title_view.TitleWindow, "doModal", modal)
    title_view.open_title("tv", 1396, loader.Loader(spawn=loader.inline), start_ticker=False)
    assert ui.get_window_property(motion.MOVES_PROPERTY) == ""


# -- another season --------------------------------------------------------------------------------------

def test_another_season_arrives_card_by_card(clock):
    page = make()
    pick_season(page, 1)
    assert [moving(page).get(n, {}).get(wave.WAVE) for n in range(6)] == ["s1", "2", "3", "4", "5", None]
    assert page.window.properties["leaving"] == "" and page.window.properties["season_label"] == "Season 2"


def test_the_old_row_fades_before_the_new_one_comes(clock, monkeypatch):
    page = make()
    seen = []
    monkeypatch.setattr(title_view, "_pause", lambda s: seen.append((s, page.window.properties["leaving"], page.data["season"])))
    pick_season(page, 1)
    assert seen == [(title_view.LEAVE_S, "true", 1), (card_moves.SHOWN_S / 2, "true", 2)]   # it stays faded until the new one is drawn


def test_a_season_no_longer_wanted_leaves_the_row_as_it_was(clock, monkeypatch):
    page = make()
    before = list(episodes(page))
    monkeypatch.setattr(title_view, "_pause", lambda s: setattr(page, "season_asked", 1))   # Season 1 picked again meanwhile
    pick_season(page, 1)
    assert episodes(page) == before and page.window.properties["leaving"] == "" and page.data["season"] == 1


def test_calm_changes_the_season_at_once(clock, monkeypatch):
    page = make(full=False)
    monkeypatch.setattr(title_view, "_pause", lambda s: 1 / 0)
    pick_season(page, 1)
    assert moving(page) == {} and page.window.properties["season_label"] == "Season 2"


def test_after_the_last_episode_the_tick_lands_before_the_next_season_comes(clock):
    page = make()
    numbers = [e.number for e in page.data["episodes"]]
    for number in numbers[:-1]:
        save(number, LENGTH - 5)
    page.refresh()
    video(page, numbers[-1])
    assert page.data["season"] == 1 and moving(page)[len(numbers) - 1]["just_watched"] == "true"
    clock[0] += title_view.MOTION_S
    page.tick()
    assert page.data["season"] == 2 and moving(page)[0] == {wave.WAVE: "s1"}


# -- My List ---------------------------------------------------------------------------------------------

def props(page):
    return [page.window.properties.get(name, "") for name in ("favourited", "list_pop")]


def test_my_list_pops_only_when_a_title_is_added(clock):
    page = make()
    assert props(page) == ["", ""]
    page.window.onClick(ids.SHOW_FAVOURITE)
    assert props(page) == ["true", "true"]
    page.window.onClick(ids.SHOW_FAVOURITE)
    assert props(page) == ["", ""]


def test_a_title_on_the_list_and_calm_do_not_pop(clock):
    make().window.onClick(ids.SHOW_FAVOURITE)
    assert props(make()) == ["true", ""]
    page = make(full=False)
    page.window.onClick(ids.SHOW_FAVOURITE)
    page.window.onClick(ids.SHOW_FAVOURITE)
    assert props(page) == ["true", ""]


# -- the layout ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("look", ["itemlayout", "focusedlayout"])
def test_every_move_asks_for_the_mark_and_is_over_in_time(look):
    root = ET.parse(SKIN).getroot()
    [row] = [c for c in root.iter("control") if c.get("id") == "510"]
    moves = [a for a in row.find(look).iter("animation") if a.get("reversible") == "false"]
    assert len(moves) > 20
    for a in moves:
        assert gen_layouts.MOVES_NOW in a.get("condition")
        assert max(int(e.get("delay") or 0) + int(e.get("time")) for e in a.findall("effect")) <= 1000 * title_view.MOTION_S - 200


def test_the_row_fades_out_before_another_season():
    root = ET.parse(SKIN).getroot()
    [fade] = [a for a in root.iter("animation") if "leaving" in (a.get("condition") or "")]
    [effect] = fade.findall("effect")
    assert int(effect.get("time")) <= 1000 * title_view.LEAVE_S and fade.get("reversible") == "false"
    assert gen_layouts.MOTION_FULL in fade.get("condition")


def test_the_sparks_show_only_while_they_fly():
    root = ET.parse(SKIN).getroot()
    shown = "!String.IsEmpty(Window.Property(list_pop))"
    [flying] = [g for g in root.iter("control") if g.get("type") == "group" and g.findtext("visible") == shown]
    assert len(flying.findall("control")) == 9 and all(a.get("condition") == shown for a in flying.iter("animation"))
