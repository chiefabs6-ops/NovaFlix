"""Home, Continue Watching after a video with Animations on Full (planning/decisions.md DEC-074): the card of what was just
watched gets its tick and turns over to the next episode; stopped halfway its bar runs on; a finished film leaves."""

import threading
import xml.etree.ElementTree as ET

import pytest
import xbmc
import xbmcaddon
import xbmcgui

from resources.lib.gui import app as app_mod, card_moves, cards, home, ids, lists, loader, motion
from resources.lib.gui.cards import Card
from resources.lib.kodi import paths, ui
from resources.lib.storage.watching import WatchHistory
from tools import gen_layouts

ROW = ids.HOME_ROWS[0]
LENGTH = 3000.0


def started(show, episode, position, tag="", tag_label=""):
    return Card(label=f"S{show}", label2=f"E{episode} · {int((LENGTH - position) // 60)} min left", position=position, duration=LENGTH,
                action=("watch", "tv", show, 1, episode, int(position)), tag=tag, tag_label=tag_label, wide=f"{show}.jpg", avail="available")


def following(show, episode, line=None):
    return Card(label=f"S{show}", label2=line or f"E{episode} · Available", action=("watch", "tv", show, 1, episode, 0),
                check=("tv", show, 1, episode), tag="next", tag_label="Up next", wide=f"{show}.jpg", avail="available")


def unknown(show):
    """What the saved data alone say after a watched episode."""
    return Card(label=f"S{show}", action=("title", "tv", show), wide=f"{show}.jpg")


def coming(show):
    return Card(label=f"S{show}", label2="S1 E9 airs 2027-01-03", action=("title", "tv", show), avail="upcoming", tag="upcoming",
                tag_label="Upcoming", wide=f"{show}.jpg")


def film(number, position):
    return Card(label=f"F{number}", label2="20 min left", position=position, duration=LENGTH,
                action=("watch", "movie", number, None, None, int(position)), wide=f"f{number}.jpg", avail="available")


TURNS = {"flip": "true", "was_line": "E3 · 5 min left", "was_avail": "available", "was_tag": "", "was_tag_label": "", "bar_from": "90"}


# -- which card moves, and how ------------------------------------------------------------------------

@pytest.mark.parametrize("before,after,expected", [
    ([started(1, 3, 2700), following(2, 5)], [following(1, 4), following(2, 5)], {0: TURNS}),
    ([following(2, 5), started(1, 3, 2700)], [following(1, 4), following(2, 5)], {0: TURNS}),   # it stood second: now first
    ([following(1, 3)], [following(1, 4)], {0: {"flip": "true", "was_line": "E3 · Available", "was_avail": "available",
                                                "was_tag": "next", "was_tag_label": "Up next", "bar_from": "0"}}),
    ([started(1, 3, 2700)], [started(1, 5, 300)], {0: TURNS}),                                  # on with Up next, stopped in E5
    ([started(1, 3, 2700)], [coming(1)], {0: TURNS}),                                           # nothing more for now
    ([started(1, 3, 600)], [started(1, 3, 1200)], {0: {"bar_from": "50"}}),                     # stopped halfway
    ([following(1, 3)], [started(1, 3, 1200)], {0: {"bar_from": "0"}}),
    ([film(7, 600)], [film(7, 1200)], {0: {"bar_from": "50"}}),
    ([started(1, 3, 1200)], [started(1, 3, 600)], {}),                                          # went back
    ([started(1, 3, 1200)], [started(1, 3, 1200)], {}),                                         # under a minute: nothing is saved
    ([following(1, 4)], [following(1, 3)], {}),                                                 # marked unwatched elsewhere
    ([coming(1)], [coming(1)], {}),
    ([unknown(1)], [following(1, 4)], {}),                                                      # it was never known
    ([started(1, 3, 2700)], [unknown(1)], {}),
    ([], [following(1, 4)], {}),
    ([following(1, 3)], [], {}),
    ([following(2, 5), started(1, 3, 2700)], [following(2, 5), following(1, 4)], {}),           # not the one just played
])
def test_which_card_moves(before, after, expected):
    assert cards.continue_motion(before, after) == expected


def test_a_season_counts_before_its_episodes():
    last, first = started(1, 9, 2700), following(1, 1)
    first.check = ("tv", 1, 2, 1)
    assert cards.continue_motion([last], [first])[0]["flip"] == "true"


@pytest.mark.parametrize("before,after,expected", [
    ([film(7, 2400), following(2, 5)], [following(2, 5)], {0: {"just_watched": "true", "bar_from": "80"}}),
    ([following(2, 5), following(1, 9)], [following(2, 5)], {1: {"just_watched": "true", "bar_from": "0"}}),   # the last there is
    ([coming(1)], [], {}),
    ([unknown(1)], [], {}),
    ([film(7, 2400)], [film(7, 2400)], {}),
])
def test_which_card_leaves_with_its_tick(before, after, expected):
    assert cards.continue_leaves(before, after, lambda card: True) == expected
    assert cards.continue_leaves(before, after, lambda card: False) == {}   # only pushed out of a full row


# -- the row ------------------------------------------------------------------------------------------

class Answers:
    """lists.home_row for Continue Watching: what the saved data and TMDB say, changed by the test."""

    def __init__(self, *row):
        self.saved = self.full = list(row)


@pytest.fixture
def answers(monkeypatch):
    rows = Answers(started(1, 3, 2700), following(2, 5))
    monkeypatch.setattr(lists, "home_row", lambda key: lists.Page(key, [
        Card(**c.__dict__) for c in {"continue:local": rows.saved, "continue": rows.full}.get(key, [])]))
    monkeypatch.setattr(lists, "load", lambda key, page=1: lists.Page(key, [Card(label="T", action=("title", "tv", 5))]))
    monkeypatch.setattr(app_mod.AvailabilityChecks, "watch", lambda *a: None)
    return rows


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(card_moves, "_clock", lambda: now[0])
    return now


def make(full=True):
    xbmcaddon.settings[motion.SETTING] = 0 if full else 1
    window = app_mod.AppWindow("novaflix-app.xml", "", "Default", "1080i")
    window.app = app_mod.App(window, loader.Loader(spawn=loader.inline))
    motion.mark(window)
    window.onInit()
    window.setFocusId(ROW)
    return window.app


def row(app):
    return app.window.getControl(ROW).items


def names(app):
    return [item.getLabel() for item in row(app)]


def moving(app):
    mark = ui.get_window_property(motion.MOVES_PROPERTY)
    return {n: {k: item.properties.get(k, "") for k in home.MOVES if item.properties.get(k)} for n, item in enumerate(row(app))
            if mark and item.properties.get(motion.MOVES) == mark}


def turned(old=TURNS):
    return {0: {k: v for k, v in old.items() if v}}


def video(app, answers, saved, full=None, now=[0]):
    xbmc.cond_visibility["Player.HasVideo"] = True
    app.tick()
    answers.saved, answers.full = saved, full if full is not None else saved
    xbmc.cond_visibility["Player.HasVideo"] = False
    now[0] += 1
    ui.set_window_property("novaflix.saved", str(now[0]))
    app.tick()


FINISHED = [following(1, 4), following(2, 5)]


def test_a_finished_episode_turns_the_card_that_is_there(answers, clock):
    app = make()
    before = list(row(app))
    assert moving(app) == {}
    video(app, answers, [unknown(1), following(2, 5)], full=FINISHED)
    assert moving(app) == turned() and row(app) == before
    assert row(app)[0].getLabel2() == "E4 · Available" and row(app)[0].properties["tag"] == "next"
    assert app.window.focus_id == ROW and app.window.getControl(ROW).getSelectedPosition() == 0


def test_nothing_is_read_before_the_service_has_saved(answers, clock, monkeypatch):
    app = make()
    asked = []
    monkeypatch.setattr(app.home, "refresh_continue", lambda played=False: asked.append(played))
    xbmc.cond_visibility["Player.HasVideo"] = True
    app.tick()
    xbmc.cond_visibility["Player.HasVideo"] = False
    app.tick()
    assert asked == []
    ui.set_window_property("novaflix.saved", "now")
    app.tick()
    app.tick()
    assert asked == [True]


def test_the_saved_answer_waits_for_the_full_one(answers, clock):
    """It says only "the show goes on": the card would lose its line for a moment, and then turn from its old look."""
    app = make()
    answers.saved = [unknown(1), following(2, 5)]
    app.home._before, app.home.continue_final = app.home.pages[ROW].cards, False
    app.home._deliver("continue:local", lists.home_row("continue:local"), None)
    assert row(app)[0].getLabel2() == "E3 · 5 min left"
    clock[0] += home.HOLD_S - 0.1
    app.tick()
    assert row(app)[0].getLabel2() == "E3 · 5 min left"
    clock[0] += 0.2   # TMDB is slow today
    app.tick()
    assert row(app)[0].getLabel2() == "" and moving(app) == {}
    answers.full = FINISHED
    app.home._deliver("continue", lists.home_row("continue"), None)
    assert row(app)[0].getLabel2() == "E4 · Available" and moving(app) == {}


def test_the_newest_row_waits_for_the_move(answers, clock):
    app = make()
    half = [started(1, 3, 2850), following(2, 5)]
    video(app, answers, half, full=[started(1, 3, 2850), following(3, 2), following(2, 5)])
    assert moving(app) == {0: {"bar_from": "95"}} and names(app) == ["S1", "S2"]
    clock[0] += home.TURN_S - 0.1
    app.tick()
    assert names(app) == ["S1", "S2"] and moving(app)
    clock[0] += 0.2
    app.tick()
    assert names(app) == ["S1", "S3", "S2"] and moving(app) == {}


def test_another_order_comes_with_new_cards_that_move(answers, clock):
    answers.saved = answers.full = [following(2, 5), started(1, 3, 2700)]
    app = make()
    app.window.getControl(ROW).selectItem(1)
    app.home.place.moved()
    video(app, answers, FINISHED)
    assert names(app) == ["S1", "S2"] and moving(app) == turned()
    assert app.window.getControl(ROW).getSelectedPosition() == 0   # the owner stays on the card of what was watched


def test_a_second_move_has_nothing_left_of_the_first(answers, clock):
    app = make()
    video(app, answers, FINISHED)
    clock[0] += home.TURN_S
    app.tick()
    video(app, answers, [started(1, 4, 1500), following(2, 5)])
    assert moving(app) == {0: {"bar_from": "0"}}


def test_a_finished_film_gets_its_tick_and_then_leaves(answers, clock):
    answers.saved = answers.full = [film(7, 2400), following(2, 5)]
    app = make()
    WatchHistory(paths.profile_dir()).save_position("movie", 7, 0, 0, LENGTH - 5, LENGTH)
    video(app, answers, [following(2, 5)])
    assert moving(app) == {0: {"just_watched": "true", "bar_from": "80"}} and names(app) == ["F7", "S2"]
    clock[0] += home.TURN_S
    app.tick()
    assert names(app) == ["S2"] and moving(app) == {} and app.window.focus_id == ROW


def test_a_card_that_left_does_not_show_again_before_the_row_closes(answers, clock):
    """Its fade ends with the mark, and Kodi draws the new row a frame after it was filled."""
    answers.saved = answers.full = [film(7, 2400), following(2, 5)]
    app = make()
    WatchHistory(paths.profile_dir()).save_position("movie", 7, 0, 0, LENGTH - 5, LENGTH)
    video(app, answers, [following(2, 5)])
    mark = ui.get_window_property(motion.MOVES_PROPERTY)
    clock[0] += home.TURN_S
    app.tick()
    assert names(app) == ["S2"] and ui.get_window_property(motion.MOVES_PROPERTY) == mark
    clock[0] += card_moves.SHOWN_S
    app.tick()
    assert ui.get_window_property(motion.MOVES_PROPERTY) == ""


def test_an_unreadable_history_costs_only_the_tick(answers, clock, monkeypatch):
    answers.saved = answers.full = [film(7, 2400), following(2, 5)]
    app = make()
    monkeypatch.setattr(home.WatchHistory, "states", lambda *a: 1 / 0)
    video(app, answers, [following(2, 5)])
    assert names(app) == ["S2"] and not app.home.is_moving


def test_the_last_card_leaves_and_the_focus_goes_to_the_hero(answers, clock):
    answers.saved = answers.full = [film(7, 2400)]
    app = make()
    WatchHistory(paths.profile_dir()).save_position("movie", 7, 0, 0, LENGTH - 5, LENGTH)
    video(app, answers, [])
    assert app.window.focus_id == ROW and names(app) == ["F7"]
    clock[0] += home.TURN_S
    app.tick()
    assert names(app) == [] and app.window.focus_id != ROW


def test_a_film_that_only_fell_out_of_the_row_does_not_get_a_tick(answers, clock):
    answers.saved = answers.full = [following(2, 5), film(7, 2400)]
    app = make()
    video(app, answers, [following(3, 1), following(2, 5)])
    assert names(app) == ["S3", "S2"] and moving(app) == {}


def held(app, monkeypatch):
    """From now on the loader's jobs wait in this list, as on a slow device."""
    jobs = []
    monkeypatch.setattr(app.loader, "_spawn", jobs.append)
    return jobs


def test_the_finished_panel_waits_for_an_answer_that_is_on_its_way(answers, clock, monkeypatch):
    """The review, 2026-12-27: the panel could open over the card before its tick."""
    from resources.lib.gui import finish
    app = make()
    taken = []
    monkeypatch.setattr(finish, "take", lambda *a: taken.append(moving(app)))
    jobs = held(app, monkeypatch)
    video(app, answers, FINISHED)
    assert app.home.is_moving and taken[1:] == []      # one before the video ended
    for job in jobs:
        job()
    assert moving(app) == turned()
    app.tick()
    assert taken[1:] == []
    clock[0] += home.TURN_S
    app.tick()          # the full answer, which waited, fills the row
    clock[0] += card_moves.SHOWN_S
    app.tick()
    assert taken[1:] == [{}]


def test_the_finished_panel_does_not_wait_for_an_answer_that_failed(answers, clock, monkeypatch):
    app = make()
    jobs = held(app, monkeypatch)
    video(app, answers, FINISHED)
    monkeypatch.setattr(lists, "home_row", lambda key: (_ for _ in ()).throw(OSError("offline")))
    for job in jobs:
        job()
    assert not app.home.is_moving


def test_no_availability_is_written_while_the_waiting_row_comes(answers, clock, monkeypatch):
    """Both answers and the ticker fill the row; an answer in between would land on the card that stood there before."""
    app = make()
    video(app, answers, [started(1, 3, 2850), following(2, 5)], full=[started(1, 3, 2850), following(3, 2), following(2, 5)])
    free = []

    def other_thread():
        got = app.loader.lock.acquire(blocking=False)
        free.append(got)
        if got:
            app.loader.lock.release()
    real = app.home._put_continue

    def put(page, moves):
        worker = threading.Thread(target=other_thread)
        worker.start()
        worker.join()
        real(page, moves)
    monkeypatch.setattr(app.home, "_put_continue", put)
    clock[0] += home.TURN_S
    app.tick()
    assert free == [False] and names(app) == ["S1", "S3", "S2"]


# -- keys, other pages, Calm ----------------------------------------------------------------------------

def test_a_key_ends_it_and_the_newest_row_comes_with_the_next_tick(answers, clock):
    app = make()
    video(app, answers, [started(1, 3, 2850), following(2, 5)], full=[started(1, 3, 2850), following(3, 2), following(2, 5)])
    app.window.onAction(xbmcgui.Action(2))  # Right
    assert len(row(app)) == 2 and moving(app) == {}
    app.tick()
    assert len(row(app)) == 3 and moving(app) == {}


@pytest.mark.parametrize("press", [lambda w: w.onClick(ROW), lambda w: w.onAction(xbmcgui.Action(117))])
def test_a_waiting_row_never_comes_between_the_press_and_its_card(answers, clock, monkeypatch, press):
    """In Kodi a list is filled by messages: right after it the position is still the old one, on other cards."""
    app = make()
    video(app, answers, [started(1, 3, 2850), following(2, 5)], full=[following(3, 2), following(1, 4), following(2, 5)])
    picked = []
    monkeypatch.setattr(app, "run", lambda action: picked.append(action[2]))
    monkeypatch.setattr(app, "_context_menu", lambda: picked.append(app.home.selected(ROW).action[2]))
    press(app.window)
    assert picked == [1] and names(app) == ["S1", "S2"] and moving(app) == {}


def test_a_mark_in_the_menu_does_not_turn_it(answers, clock):
    app = make()
    answers.saved = answers.full = FINISHED
    app._refresh()
    assert row(app)[0].getLabel2() == "E4 · Available" and moving(app) == {}


def test_calm_shows_both_answers_at_once(answers, clock):
    app = make(full=False)
    video(app, answers, FINISHED)
    assert row(app)[0].getLabel2() == "E4 · Available" and moving(app) == {}


def test_a_title_page_on_top_keeps_its_own_move(answers, clock):
    """Both windows see the video end, and there is one mark for what moves."""
    app = make()
    with app.busy():  # a click opened the title page and still runs
        video(app, answers, FINISHED)
    assert row(app)[0].getLabel2() == "E4 · Available" and moving(app) == {}


def test_another_page_forgets_the_move(answers, clock):
    app = make()
    video(app, answers, [started(1, 3, 2850), following(2, 5)], full=FINISHED)
    app.open_grid("trending")
    assert app.view == "grid"
    assert not app.home.moves.running and app.home._waiting is None   # the mark is the arriving grid's now
    app.show_home()
    assert moving(app) == {} and row(app)[0].getLabel2() == "E4 · Available"


def test_a_video_from_a_grid_is_read_once(answers, clock, monkeypatch):
    app = make()
    app.open_grid("trending")
    read = []
    monkeypatch.setattr(app.grid, "refresh", lambda: read.append(1))
    video(app, answers, FINISHED)
    app.tick()
    assert read == [1]


# -- the layout --------------------------------------------------------------------------------------

def looks(control_id, name="novaflix-app.xml"):
    root = ET.parse(f"{gen_layouts.LAYOUTS}/{name}").getroot()
    row_list = next(c for c in root.iter("control") if c.get("id") == str(control_id))
    return [row_list.find(tag) for tag in ("itemlayout", "focusedlayout")]


def test_only_the_continue_row_turns_over():
    for control_id, expected in ((ROW, True), (ids.HOME_ROWS[1], False)):
        for look in looks(control_id):
            assert any("(flip)" in (a.get("condition") or "") for a in look.iter("animation")) is expected
    assert not any("(flip)" in (a.get("condition") or "") for look in looks(510, "novaflix-show.xml") for a in look.iter("animation"))


def test_the_new_face_shows_when_the_old_one_has_turned_away():
    for look in looks(ROW):
        turns = [a for a in look.iter("animation") if any("1,100" in (e.get("start"), e.get("end")) for e in a.findall("effect"))]
        away, back = sorted(turns, key=lambda a: min(int(e.get("delay")) for e in a.findall("effect")))
        assert [(e.get("type"), e.get("start"), e.get("end"), int(e.get("delay")), int(e.get("time")))
                for a in (away, back) for e in a.findall("effect")] == [
            ("zoom", "100,100", "1,100", 620, 180), ("fade", "100", "0", 800, 1),
            ("zoom", "1,100", "100,100", 800, 240), ("fade", "0", "100", 800, 1)]
        rings = [c for c in look.iter("control") if c.findtext("texture") == "av-r10-ring.png"]
        faces = [c for c in look.iter("control") if c.get("type") == "group" and any(a in turns for a in c.findall("animation"))]
        assert len(faces) == 2 and all(any(r in list(face) for face in faces) for r in rings)  # the ring turns with its face


def test_every_move_is_over_in_time_and_asks_for_the_mark():
    for look in looks(ROW):
        moves = [a for a in look.iter("animation") if a.get("reversible") == "false"]
        assert len(moves) > 40
        for a in moves:
            assert "Window." not in a.get("condition") and gen_layouts.MOVES_NOW in a.get("condition")
            assert max(int(e.get("delay") or 0) + int(e.get("time")) for e in a.findall("effect")) <= 1000 * home.TURN_S - 150


@pytest.mark.parametrize("name", ["novaflix-app.xml", "novaflix-show.xml"])
def test_no_progress_bar_leaves_its_ground_to_the_skin(name):
    """Left out, Kodi takes the skin's own: a light bar over the whole width."""
    bars = [c for c in ET.parse(f"{gen_layouts.LAYOUTS}/{name}").getroot().iter("control") if c.get("type") == "progress"]
    assert bars and all(c.findtext("texturebg") for c in bars)
