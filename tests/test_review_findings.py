"""Findings of the review of 2026-12-24: races between Kodi's player, the service and the open pages."""

import pytest
import xbmc
import xbmcaddon
import xbmcgui

from resources.lib.gui import ids, lists, title as title_view
from resources.lib.gui.cards import Card
from resources.lib.kodi import paths, ui
from resources.lib.sources import availability
from resources.lib.storage.watching import WatchHistory
from test_gui_place import app, home_row, numbers, page, settle, tmdb, watch  # noqa: F401 (fixtures)
from test_player_events import announce, fails_to_open  # noqa: F401
from test_player_monitor import LENGTH, NEXT_URL, mon, play_to, start, up_next  # noqa: F401

BACK = xbmcgui.Action(92)


def test_another_source_goes_on_at_the_same_place(mon, announce):
    """Resume at 25:00, Kodi could not play it, another source: it started at 0:00 and the saved place was lost."""
    from resources.lib import router
    from resources.lib.views import play
    announce(resume_s=1500)
    xbmcgui.yesno_answers.append(True)
    fails_to_open(mon)
    base, query = xbmc.builtins_executed[-1][len("RunPlugin("):-1].split("?")
    request = router.parse([base, "-1", "?" + query])
    assert play.resume_of(request, {"type": "tv", "id": 1396, "season": 1, "episode": 3}) == 1500


@pytest.mark.parametrize("press", [lambda d: d.onClick(9001), lambda d: d.onAction(BACK)], ids=["Cancel", "Back"])
def test_a_closed_up_next_never_plays_when_the_file_ends_at_once(mon, press):
    dialog = up_next(mon)
    press(dialog)
    xbmc.Player.playing = False
    mon.onPlayBackEnded()            # before the next tick
    mon.tick(6)
    assert NEXT_URL not in xbmc.builtins_executed


def _video(target, during=lambda: None):
    xbmc.cond_visibility["Player.HasVideo"] = True
    target.tick()
    settle(target)
    during()
    xbmc.cond_visibility["Player.HasVideo"] = False
    target.tick()                    # the page looks before the service has saved


@pytest.mark.parametrize("saved_sources", [False, True])
def test_the_season_moves_on_though_the_service_saves_a_moment_later(page, monkeypatch, saved_sources):
    tmdb()
    watch(1, numbers(1)[:-1])
    if saved_sources:
        monkeypatch.setattr(availability, "cached_episodes", lambda *a: {1: availability.Availability("available")})
    p = page()
    _video(p)
    watch(1, numbers(1)[-1:])
    settle(p)
    ui.say_saved()
    p.tick()
    settle(p)
    assert p.window.properties["play_label"] == "Play S2 E1"


def test_a_season_seen_before_stays_open_after_a_rewatch(page):
    tmdb()
    watch(1, numbers(1))
    watch(2, numbers(2))
    p = page()
    season = p.window.properties["season_label"]
    _video(p)
    ui.say_saved()
    p.tick()
    settle(p)
    assert p.window.properties["season_label"] == season


def test_the_service_says_when_it_has_saved(mon):
    start(mon)
    play_to(mon, 700, 0)
    before = ui.last_saved()
    mon.onPlayBackStopped()
    assert ui.last_saved() != before and WatchHistory(paths.profile_dir()).states("tv", 1396)[(1, 7)][0] == 700


def test_continue_watching_is_read_again_once_saved(app, monkeypatch):
    place = {"text": "old"}
    monkeypatch.setattr(lists, "home_row", lambda key: lists.Page("c", [
        Card(label=place["text"], action=("watch", "tv", 1, 1, 1, 0))]) if key.startswith("continue") else home_row(key))
    _video(app)
    settle(app)
    place["text"] = "new"
    ui.say_saved()
    app.tick()
    settle(app)
    assert app.kodi.lists[ids.HOME_ROWS[0]].items[0].getLabel() == "new"


def test_a_double_ok_opens_one_resume_popup(page):
    tmdb()
    WatchHistory(paths.profile_dir()).save_position("tv", 1396, 1, 1, 300, 2800)
    p, asked = page(), []

    def first(window):
        asked.append(window)
        p.window.onClick(ids.SHOW_EPISODES)     # the second press waited
        p.window.onAction(BACK)
    xbmcgui.modal_scripts.extend([first, asked.append])
    p.kodi.ok(ids.SHOW_EPISODES, 0)
    assert len(asked) == 1 and not p.window.closed


def test_back_that_waited_under_a_title_page_does_not_close_novaflix(app, monkeypatch):
    monkeypatch.setattr(title_view, "open_title", lambda *a: app.window.onAction(BACK))
    app.kodi.ok(ids.HOME_ROWS[1], 2)
    assert not app.closed


def test_a_film_that_failed_is_tried_again_without_season(mon, announce):
    announce(type="movie", id=9, season=0, episode=0, resume_s=60)
    xbmcgui.yesno_answers.append(True)
    fails_to_open(mon)
    assert xbmc.builtins_executed[-1] == "RunPlugin(plugin://plugin.video.novaflix/watch?type=movie&id=9&resume=60)"


# -- Up next stays Polish (owner, 2026-12-24) -------------------------------------------------------------------------------

def test_up_next_after_a_polish_source_asks_for_polish(mon):
    start(mon, audio="pl")
    play_to(mon, LENGTH - 80, 0)
    xbmcgui.xml_dialogs[-1].onClick(9000)
    mon.onPlayBackStopped()
    mon.tick(1)
    assert xbmc.builtins_executed[-1] == NEXT_URL.replace("&auto=1", "&lang=pl&auto=1")


EN, PL = "c" * 40, "d" * 40


@pytest.mark.parametrize("polish,ready,plays,opens", [
    (True, (EN, PL), PL, None), (True, (EN,), None, "Polish"), (False, (EN,), None, "English")],
    ids=["ready", "not ready", "no Polish"])
def test_what_up_next_does_with_polish(monkeypatch, polish, ready, plays, opens):
    import xbmcaddon
    import test_torbox
    import test_watch
    from resources.lib import router
    from resources.lib.views import play
    xbmcaddon.settings.update(torbox_api_key=test_torbox.KEY, tmdb_token=test_watch.TOKEN, torrentio_enabled=True)
    streams = [test_watch.stream(EN, "Dune.2021.2160p.WEB-DL.x265-GRP", "Dune.2021.2160p.mkv")]
    if polish:
        streams.append(test_watch.stream(PL, "Dune.2021.Lektor.PL.1080p.WEB-DL", "Dune.2021.PL.1080p.mkv"))
    test_watch.Net(test_torbox.FakeTorBox(cached=ready), streams)
    chosen = []
    monkeypatch.setattr(play, "resolve_choice", lambda resolver, c, *a: chosen.append(c.info_hash) or play.STOP)
    router.dispatch(["plugin://plugin.video.novaflix/watch", "-1", "?type=movie&id=438631&lang=pl&auto=1"])
    assert chosen == ([plays] if plays else [])
    assert bool(xbmcgui.select_calls) is bool(opens)
    if polish and opens:
        assert "Polish" in xbmcgui.select_calls[0][0]
    elif opens:
        assert "Polish" not in xbmcgui.select_calls[0][0]


# -- TorBox: what is NovaFlix's own, and what is not ---------------------------------------------------------------------------

class Account:
    """One TorBox account over the real client: `data` is what mylist answers."""

    def __init__(self, data):
        import json
        from resources.lib.net import http
        self.data, self.deleted = data, []

        def answer(method, url, headers, body, timeout, context):
            if "createtorrent" in url:
                return 200, {}, json.dumps({"success": True, "data": {"torrent_id": 7}}).encode()
            if "requestdl" in url:
                return 200, {}, json.dumps({"success": True, "data": "https://store.example/f.mkv"}).encode()
            if "id=" in url and "mylist" in url:
                return 200, {}, json.dumps({"success": True, "data": TORRENT}).encode()
            return 200, {}, json.dumps({"success": True, "data": self.data}).encode()
        http.set_transport(answer)


HASH = "a" * 40
TORRENT = {"id": 7, "hash": HASH, "name": "Film.2020.1080p", "download_finished": True, "download_present": True,
           "files": [{"id": 0, "name": "Film.2020.1080p.mkv", "size": 9}]}


def _resolver():
    from resources.lib.debrid.resolver import Resolver
    from resources.lib.debrid.torbox import TorBox
    from resources.lib.storage.added import AddedTorrents
    added = AddedTorrents(paths.profile_dir())
    return Resolver(TorBox("TORBOXKEY000000000001"), added), added


def _wanted():
    from resources.lib import media
    from resources.lib.sources import discovery
    return discovery.for_title(media.Title("movie", 9, "Film", year=2020, imdb_id="tt1"))


@pytest.mark.parametrize("data,ours", [([], True), (None, False), ({}, False)], ids=["empty", "null", "odd"])
def test_without_a_list_of_the_account_nothing_is_taken_for_our_own(data, ours):
    """TorBox can answer an add with the torrent it already has: the owner's would be removed after playing."""
    from resources.lib.models import Candidate
    Account(data)
    resolver, added = _resolver()
    resolver.resolve(Candidate("torrentio", "Film.2020", info_hash=HASH), _wanted())
    assert added.is_ours("7") is ours


@pytest.mark.parametrize("own,kept,cleaned", [(True, False, True), (True, True, False), (False, False, False)],
                         ids=["ours", "ours and kept", "the owner's"])
def test_our_own_leftover_goes_when_it_is_played_from_the_account(own, kept, cleaned):
    """Back on "keep or remove?" leaves the download; once it plays, it is cleaned up like any other (DEC-019)."""
    import json
    from resources.lib import router
    from resources.lib.models import Candidate
    from resources.lib.views import play
    Account([TORRENT])
    resolver, added = _resolver()
    if own:
        added.remember("7", HASH)
    if kept:
        added.keep("7")
    resolver.resolve(Candidate("rdcloud", "Film.2020", info_hash=HASH, rd_torrent_id="7", rd_file_id=0), _wanted())
    play.hand_off(router.Request(-1, "watch"), resolver, {"type": "movie", "id": 9, "season": 0, "episode": 0})
    announced = json.loads(ui.get_window_property("novaflix.playing"))
    assert ("cleanup_torrent" in announced) is cleaned


def test_a_magnet_the_owner_adds_is_never_ours(monkeypatch):
    import xbmcaddon
    from resources.lib import router
    xbmcaddon.settings["torbox_api_key"] = "TORBOXKEY000000000001"
    Account([])
    _, added = _resolver()
    added.remember("7", HASH)        # from an earlier try
    xbmcgui.input_answers.append(f"magnet:?xt=urn:btih:{HASH}")
    router.dispatch(["plugin://plugin.video.novaflix/rd/add_magnet", "-1", ""])
    assert not added.is_ours("7")


def test_a_search_with_a_provider_down_is_kept_for_five_minutes_only(monkeypatch):
    from resources.lib.sources import discovery
    from resources.lib.storage.cache import Cache
    from resources.lib.views import watch as watch_view
    kept = []
    monkeypatch.setattr(Cache, "set", lambda self, key, value, ttl: kept.append(ttl))
    wanted, cache = _wanted(), Cache(paths.profile_dir())
    for outcomes in ({"rdcloud": "ok", "torrentio": "ok"}, {"rdcloud": "empty", "torrentio": "failed"},
                     {"rdcloud": "failed", "torrentio": "failed"}):
        monkeypatch.setattr(discovery, "discover", lambda *a, outcomes=outcomes, **k: (outcomes, []))
        watch_view.discover_and_save(wanted, wanted.show, None, None, discovery.Settings(), cache, lambda: False)
    assert kept == [3600, 300]


# -- history -------------------------------------------------------------------------------------------------------------------

def _shows(monkeypatch):
    import xbmcaddon
    from resources.lib import media
    from resources.lib.metadata.library import Library
    xbmcaddon.settings["tmdb_token"] = "TESTTOKEN"
    show = media.Title("tv", 5, "Show", date="2020-01-01", seasons=[media.SeasonRef(1, air_date="2020-01-01")],
                       last_aired=(1, 6, "2020-01-06"))
    monkeypatch.setattr(Library, "title", lambda *a: show)
    monkeypatch.setattr(Library, "cached_title", lambda *a: show)
    monkeypatch.setattr(Library, "_season", lambda *a: [
        media.Episode(5, 1, n, air_date=f"2020-01-0{n}") for n in range(1, 7)])
    history = WatchHistory(paths.profile_dir())
    history.remember_title(show)
    return show, history


def test_a_quick_look_at_an_old_episode_changes_nothing(monkeypatch):
    _, history = _shows(monkeypatch)
    history.mark("tv", 5, 1, 1, True)
    history.save_position("tv", 5, 1, 2, 1200, 3000)
    history.save_position("tv", 5, 1, 1, 5, 3000)      # E1 again for 5 seconds
    assert lists.load("continue").cards[0].action == ("watch", "tv", 5, 1, 2, 1200)


def test_after_a_rewatch_the_started_episode_goes_on_where_it_was(monkeypatch):
    from resources.lib.gui import actions
    show, history = _shows(monkeypatch)
    history.save_position("tv", 5, 1, 2, 1200, 3000)
    history.save_position("tv", 5, 1, 1, 2950, 3000)   # E1 seen to its end after that
    card = lists.load("continue").cards[0]
    assert card.action == ("watch", "tv", 5, 1, 2, 1200) and (card.position, card.duration) == (1200, 3000)
    actions.play_title(show)
    assert xbmc.builtins_executed[-1].endswith("watch?type=tv&id=5&s=1&e=2&resume=1200)")


def test_two_processes_make_a_new_history_file_at_once(tmp_path):
    import threading
    from resources.lib.storage import db
    problems = []
    for n in range(8):
        folder = tmp_path / str(n)
        folder.mkdir()
        start_together = threading.Barrier(4)

        def open_it(folder=str(folder), gate=start_together):
            gate.wait()
            try:
                db.open_user_db(folder).close()
            except Exception as exc:  # noqa: BLE001 - reported below
                problems.append(repr(exc))
        threads = [threading.Thread(target=open_it) for _ in range(4)]
        [t.start() for t in threads]
        [t.join(10) for t in threads]
    assert problems == []


def test_a_guess_from_the_account_is_listed_but_never_the_best_pick():
    from resources.lib.models import Candidate
    from resources.lib.sources import ranking
    from resources.lib.views import sources
    guess = Candidate("rdcloud", "Show.S01E01.1080p", file_name="Show.S01E01.1080p.mkv", match="best_guess", status="ready")
    sure = Candidate("torrentio", "Show.S01E01.720p", info_hash=HASH, file_name="Show.S01E01.720p.mkv")
    for listed, best in (([(guess, "ready")], None), ([(guess, "ready"), (sure, "ready")], sure)):
        ranking.build([c for c, _ in listed], ranking.Filters(), False)
        rows, extras = sources.best_and_groups(listed, ranking.BEST, sources.ALL_TIERS)
        assert len(rows) == len(listed)
        assert [c for (c, _), extra in zip(rows, extras) if extra.get("layout") == "best"] == ([best] if best else [])


def test_a_junk_file_name_is_listed_last_and_never_the_best_pick():
    """Avengers: Doomsday, 2026-12-25: "readme.mkv" with 460 seeders was the best pick (owner: never pick those)."""
    from resources.lib.models import Candidate
    from resources.lib.sources import ranking
    from resources.lib.views import sources
    junk = Candidate("torrentio", "Avengers.Doomsday.2026.1080p.WEB-DL.H264", info_hash=HASH, file_name="readme.mkv",
                     resolution="1080p", size_bytes=1_410_000_000, seeders=460)
    film = Candidate("torrentio", "Avengers Doomsday (2026) (1080P)", info_hash="b" * 40, resolution="1080p",
                     file_name="Avengers Doomsday (2026) (1080P).mkv", size_bytes=2_900_000_000, seeders=3)
    for candidates, best in (([junk, film], film), ([junk], None)):
        shown = ranking.build(candidates, ranking.Filters(), False, titles=["Avengers: Doomsday"], year=2026).shown
        rows, extras = sources.best_and_groups([(c, "ready") for c in shown], ranking.BEST, sources.ALL_TIERS)
        assert rows[-1][0] is junk and len(rows) == len(candidates)
        assert [c for (c, _), extra in zip(rows, extras) if extra.get("layout") == "best"] == ([best] if best else [])
        assert "Looks like spam" in sources.details_line(junk, "ready")


def test_ready_spam_stays_below_a_real_source_that_needs_downloading():
    from resources.lib.models import Candidate
    from resources.lib.sources import precheck, ranking
    from resources.lib.storage.cache import Cache
    from resources.lib.views import sources
    junk = Candidate("torrentio", "Avengers", info_hash=HASH, file_name="readme.mkv")
    film = Candidate("torrentio", "Avengers Doomsday (2026)", info_hash="b" * 40, file_name="Avengers Doomsday (2026).mkv")
    cache = Cache(paths.profile_dir())
    cache.set(precheck.cache_key(HASH), precheck.READY, 60)
    cache.set(precheck.cache_key("b" * 40), precheck.DOWNLOAD, 60)
    shown = ranking.build([junk, film], ranking.Filters(), False, titles=["Avengers: Doomsday"], year=2026).shown
    listed, _, _ = sources._arrange(shown, cache)
    rows, _ = sources.best_and_groups(listed, ranking.BEST, sources.ALL_TIERS)
    assert [c for c, _ in rows] == [film, junk]


def test_a_source_cleaned_up_after_playing_plays_again():
    """The saved list still holds the account row: the torrent is added again, like any other source."""
    from resources.lib.debrid import resolver as resolver_mod
    from resources.lib.models import Candidate
    from resources.lib.net import http
    Account([])
    answer = http._transport

    def gone(method, url, headers, body, timeout, context):
        if "mylist" in url and "id=99" in url:
            return 404, {}, b"{}"
        return answer(method, url, headers, body, timeout, context)
    http.set_transport(gone)
    resolver, added = _resolver()
    row = Candidate("rdcloud", "Film.2020", info_hash=HASH, file_name="Film.2020.1080p.mkv", rd_torrent_id="99", rd_file_id=3)
    url, _ = resolver.resolve(row, _wanted())
    assert url == "https://store.example/f.mkv" and resolver.torrent_id == "7" and added.is_ours("7")
    row.info_hash = None
    with pytest.raises(resolver_mod.BadSource):
        resolver.resolve(row, _wanted())


@pytest.mark.parametrize("listed_file,match", [("Wiedzmin.The.Witcher.S01E05.PL.mkv", "exact"), (None, "exact"),
                                               ("Other.S01E05.mkv", "best_guess")])
def test_a_guess_that_torrentio_confirms_is_certain(listed_file, match):
    from resources.lib.models import Candidate
    from resources.lib.sources import ranking
    guess = Candidate("rdcloud", "Pack", info_hash=HASH, file_name="Pack/Wiedzmin.The.Witcher.S01E05.PL.mkv",
                      match="best_guess", rd_torrent_id="1", rd_file_id=1)
    ranking.dedupe([guess, Candidate("torrentio", "Pack", info_hash=HASH, file_name=listed_file)])
    assert guess.match == match


# -- seen in a real Kodi 21.3 (2026-12-25) -------------------------------------------------------------------------------------

def test_show_whats_found_gets_the_focus_once_kodi_has_drawn_it(monkeypatch):
    """A button that has just appeared cannot take focus before Kodi's next frame: nothing had the focus, OK did nothing."""
    from resources.lib.gui import dialogs
    progress = dialogs.Progress("Dune", "Finding sources", steps=True)
    window, drawn, asked = progress._window, [False], []

    def frame(self, timeout=0):
        drawn[0] = bool(window.properties.get("found_label"))
        return False

    def focus(control_id):
        asked.append(control_id)
        window.focus_id = control_id if control_id != ids.PROGRESS_FOUND or drawn[0] else None
    monkeypatch.setattr(xbmc.Monitor, "waitForAbort", frame)
    monkeypatch.setattr(window, "setFocusId", focus)
    progress.set_found(0, 25)
    assert window.getFocusId() == ids.PROGRESS_FOUND
    progress.set_found(0, 90)       # more found: the focus is the owner's now
    assert asked == [ids.PROGRESS_FOUND]


@pytest.mark.parametrize("playing,stays", [(True, True), (False, False)], ids=["Back in the video", "video over"])
def test_a_double_back_out_of_a_video_keeps_novaflix_open(app, monkeypatch, playing, stays):
    xbmc.cond_visibility["Player.HasVideo"] = playing   # the service stops it a moment after the first Back
    app.window.onInit()                                 # Home is back on screen
    app.window.onAction(BACK)
    assert app.closed is not stays


def test_torbox_is_asked_once_for_all_language_tabs(monkeypatch):
    import xbmcaddon
    import test_torbox
    import test_watch
    from resources.lib import router
    xbmcaddon.settings.update(torbox_api_key=test_torbox.KEY, tmdb_token=test_watch.TOKEN, torrentio_enabled=True)
    net = test_watch.Net(test_torbox.FakeTorBox(cached=(EN, PL)), [
        test_watch.stream(EN, "Dune.2021.2160p.WEB-DL.x265-GRP", "Dune.2021.2160p.mkv"),
        test_watch.stream(PL, "Dune.2021.Lektor.PL.1080p.WEB-DL", "Dune.2021.PL.1080p.mkv")])
    xbmcgui.select_answers.extend([0, -1, -1])          # the Polish tab, back, leave
    router.dispatch(["plugin://plugin.video.novaflix/watch", "-1", "?type=movie&id=438631"])
    assert [h.split(" · ")[1] for h, _ in xbmcgui.select_calls] == ["English", "Polish", "English"]
    assert net.count("checkcached") == 1 and len(xbmcgui.progress_dialogs) == 1


def _drawn_after(monkeypatch, frames, press=lambda window, frame: None):
    """A progress window whose found button takes focus only after `frames` waits; press(window, n) runs in wait n."""
    from resources.lib.gui import dialogs
    progress = dialogs.Progress("Dune", "Finding sources", steps=True)
    window, count, asked = progress._window, [0], []

    def wait(self, timeout=0):
        count[0] += 1
        press(window, count[0])
        return False

    def focus(control_id):
        asked.append(control_id)
        window.focus_id = control_id if control_id != ids.PROGRESS_FOUND or count[0] >= frames else None
    monkeypatch.setattr(xbmc.Monitor, "waitForAbort", wait)
    monkeypatch.setattr(window, "setFocusId", focus)
    return progress, window, asked


def test_the_found_button_is_asked_again_until_kodi_gives_it_the_focus(monkeypatch):
    progress, window, asked = _drawn_after(monkeypatch, 3)
    progress.set_found(0, 25)
    assert window.getFocusId() == ids.PROGRESS_FOUND and len(asked) > 1


def test_the_found_button_takes_no_focus_when_the_window_is_about_to_close(monkeypatch):
    progress, _, asked = _drawn_after(monkeypatch, 1)
    progress.set_found(3, 25, False)
    assert asked == []


def test_the_found_button_does_not_take_the_focus_back_from_cancel(monkeypatch):
    """The owner went to Cancel in the moment the button got the focus: OK then meant "Show what's found"."""
    def press(window, frame):
        if frame == 2:
            window.focus_id = ids.PROGRESS_CANCEL
            window.onAction(xbmcgui.Action(ids.ACTION_MOVE_LEFT))
    progress, window, asked = _drawn_after(monkeypatch, 1, press)
    progress.set_found(0, 25)
    assert window.getFocusId() == ids.PROGRESS_CANCEL and asked == [ids.PROGRESS_FOUND]


def test_the_found_button_leaves_a_cancelled_window_alone(monkeypatch):
    progress, window, asked = _drawn_after(monkeypatch, 9, lambda w, n: w.onAction(BACK) if n == 2 else None)
    progress.set_found(0, 25)
    assert window.cancelled and asked == [ids.PROGRESS_FOUND]


def test_a_double_back_out_of_a_video_keeps_the_title_page_open():
    from test_title_page import open_page, tmdb as answers
    answers()
    page_open = open_page("movie", 438631)
    xbmc.cond_visibility["Player.HasVideo"] = True
    page_open.window.onInit()                           # the title page is back on screen
    page_open.window.onAction(BACK)
    assert not page_open.window.closed


def test_a_double_back_is_held_when_the_service_stops_the_video_first(mon):
    """The service can stop the video before the page is back: Player.HasVideo is over by then."""
    start(mon)
    xbmc.cond_visibility["Window.IsVisible(fullscreenvideo)"] = True
    mon.tick(1)
    xbmc.cond_visibility["Window.IsVisible(fullscreenvideo)"] = False
    assert not ui.back_is_held()
    mon.tick(2)
    assert ui.back_is_held()


def _two_tabs(monkeypatch, english, polish, fails=True):
    """Dune with this many English and Polish sources; TorBox has them all, but answers only the
    first question until a list is open."""
    import test_torbox
    import test_watch
    import xbmcaddon
    from resources.lib.net import http
    en, pl = [f"{n:040x}" for n in range(1, english + 1)], [f"{n:040x}" for n in range(1001, 1001 + polish)]
    xbmcaddon.settings.update(torbox_api_key=test_torbox.KEY, tmdb_token=test_watch.TOKEN, torrentio_enabled=True)
    fake = test_torbox.FakeTorBox(cached=en + pl)
    streams = [test_watch.stream(h, f"Dune.2021.2160p.WEB-DL.x265-G{n}", f"Dune.2021.2160p.G{n}.mkv") for n, h in enumerate(en)]
    streams += [test_watch.stream(h, f"Dune.2021.Lektor.PL.1080p.WEB-DL-P{n}", f"Dune.2021.PL.1080p.P{n}.mkv")
                for n, h in enumerate(pl)]
    test_watch.Net(fake, streams)
    answer, checks = http._transport, []

    def second_fails(method, url, *rest):
        if "checkcached" in url:
            checks.append(url)
            if fails and len(checks) > 1 and not xbmcgui.select_calls:
                return 500, {}, b"{}"
        return answer(method, url, *rest)
    http.set_transport(second_fails)
    return checks


def _rows(call):
    return [row[1].rsplit(" · ", 1)[-1] for row in xbmcgui.select_calls[call][1] if isinstance(row, tuple) and row[1]]


def test_a_failed_check_of_the_other_tab_leaves_the_open_one_alone(monkeypatch):
    """50 English and 15 Polish: TorBox is asked in two goes, and the second one, Polish only, failed. All English
    ones were "Not checked" for it."""
    from resources.lib import router
    checks = _two_tabs(monkeypatch, 50, 15)
    xbmcgui.select_answers.extend([0, -1, -1])          # the Polish tab, back, leave
    router.dispatch(["plugin://plugin.video.novaflix/watch", "-1", "?type=movie&id=438631"])
    assert set(_rows(0)) == {"Ready to play"} and not xbmcgui.notifications
    assert set(_rows(1)) == {"Ready to play"}           # the Polish tab asks for its own again
    asked_first, asked_last = (url.count("%2C") + 1 for url in (checks[0], checks[-1]))
    assert (asked_first, asked_last) == (50, 15) and len(xbmcgui.progress_dialogs) == 2


def test_what_torbox_answered_before_it_failed_is_kept(monkeypatch):
    from resources.lib import router
    _two_tabs(monkeypatch, 70, 0)
    xbmcgui.select_answers.append(-1)
    router.dispatch(["plugin://plugin.video.novaflix/watch", "-1", "?type=movie&id=438631"])
    rows = _rows(0)
    assert rows.count("Ready to play") == 50 and rows.count("Not checked yet") == 20 and xbmcgui.notifications


@pytest.mark.parametrize("button,asked", [(ids.PROGRESS_CANCEL, 1), (ids.PROGRESS_FOUND, 4)], ids=["Cancel", "Show"])
def test_a_button_pressed_between_two_questions_to_torbox(monkeypatch, button, asked):
    """The Matrix, 431 sources on the stick: Cancel closed the window only after TorBox had answered for all (7.5 s).
    "Show what's found" does wait for them: without all answers there is no best pick."""
    from resources.lib import router
    from resources.lib.net import http
    checks, lists_opened = _two_tabs(monkeypatch, 200, 0, fails=False), []
    answer = http._transport

    def press(method, url, *rest):
        if "checkcached" in url:
            window = next(w for w in reversed(xbmcgui.xml_dialogs) if w.xml_file == "novaflix-progress.xml")
            window.onClick(button)
        return answer(method, url, *rest)
    http.set_transport(press)
    xbmcaddon.settings["novaflix_look"] = True
    monkeypatch.setattr(ui, "select_details", lambda *a, **k: lists_opened.append(a) or -1)
    router.dispatch(["plugin://plugin.video.novaflix/watch", "-1", "?type=movie&id=438631"])
    assert len(checks) == asked and len(lists_opened) == (button == ids.PROGRESS_FOUND) and not xbmcgui.notifications
