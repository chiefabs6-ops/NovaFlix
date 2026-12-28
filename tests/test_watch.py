"""The `watch` route (Plan 3, Task 6): source list and TorBox playback for TMDB movies and episodes."""

import json

import pytest
import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin

import test_torbox
from helpers import fixture, streamed
from resources.lib import router
from resources.lib.kodi import paths
from resources.lib.net import http
from resources.lib.storage.watching import WatchHistory
from test_torbox import HASH, KEY, STREAM, FakeTorBox

BASE = "plugin://plugin.video.novaflix/"
TOKEN = "eyJTESTTOKEN0000000000.eyJTESTPAYLOAD000000000.TESTSIGNATURE000000000"
EPISODE_FILE = "Breaking.Bad.S02E03.1080p.BluRay.x264-GRP.mkv"
MOVIE_FILE = "Dune.2021.2160p.WEB-DL.x265-GRP.mkv"
OTHER_HASH = "b" * 40


@pytest.fixture(autouse=True)
def settings():
    xbmcaddon.settings.update(torbox_api_key=KEY, tmdb_token=TOKEN, torrentio_enabled=True, nyaa_enabled=True,
                              dub_only=True)


def stream(info_hash, release, file_name, flags=""):
    return {"name": "Torrentio\n1080p", "infoHash": info_hash, "fileIdx": 1,
            "title": f"{release}\n{file_name}\n👤 9 💾 1 GB ⚙️ 1337x" + (f"\n{flags}" if flags else ""),
            "behaviorHints": {"filename": file_name}}


class Net:
    """TMDB + Torrentio answers; TorBox calls go to the FakeTorBox."""

    def __init__(self, torbox, streams, tv=None):
        self.torbox, self.streams, self.calls = torbox, streams, []
        self.tv = tv or fixture("tmdb/tv_1396.json")
        http.set_transport(self)

    def __call__(self, method, url, headers, body, timeout, context):
        self.calls.append(url)
        if "api.torbox.app" in url:
            return self.torbox(method, url, headers, body, timeout, context)
        if "/3/tv/1396/season/2" in url:
            return 200, {}, json.dumps(fixture("tmdb/tv_1396_season_2.json")).encode()
        if "/3/tv/1396" in url:
            return 200, {}, json.dumps(self.tv).encode()
        if "/3/movie/438631" in url:
            return 200, {}, json.dumps(fixture("tmdb/movie_438631.json")).encode()
        if "torrentio.strem.fun" in url:
            return 200, {}, json.dumps({"streams": self.streams}).encode()
        raise AssertionError(f"unexpected {method} {url}")

    def count(self, part):
        return sum(1 for url in self.calls if part in url)


def test_watch_episode_plays_and_hands_off_ids_only(monkeypatch):
    monkeypatch.setattr(test_torbox, "FILE_NAME", EPISODE_FILE)
    Net(FakeTorBox(), [stream(HASH, "Breaking.Bad.S02.1080p.BluRay.x264-GRP", EPISODE_FILE)])
    xbmcgui.select_answers.append(0)
    router.dispatch([BASE + "watch", "5", "?type=tv&id=1396&s=2&e=3"])
    url, item = streamed()
    assert url == STREAM and xbmcplugin.resolved[0][:2] == (5, False)  # Kodi got its answer at once (DEC-068)
    payload = json.loads(xbmcgui.window_properties["novaflix.playing"])
    assert {k: payload[k] for k in ("type", "id", "season", "episode")} == {"type": "tv", "id": 1396, "season": 2,
                                                                           "episode": 3}
    assert set(payload) <= {"type", "id", "season", "episode", "resume_s", "cleanup_torrent", "at", "start"}
    tag = item.getVideoInfoTag().values
    assert (tag["MediaType"], tag["TvShowTitle"], tag["Season"], tag["Episode"]) == ("episode", "Breaking Bad", 2, 3)
    history = WatchHistory(paths.profile_dir())
    assert history.last_choice("tv", 1396) == ("GRP", "1080p")


def test_back_on_the_start_screen_shows_the_source_list_again(monkeypatch):
    """planning/decisions.md DEC-074: the list comes back, and the next pick is a start of its own."""
    from resources.lib.gui import start
    monkeypatch.setattr(test_torbox, "FILE_NAME", EPISODE_FILE)
    Net(FakeTorBox(), [stream(HASH, "Breaking.Bad.S02.1080p.BluRay.x264-GRP", EPISODE_FILE)])
    came, told, looks = [False, True], [], []

    class Screen(start.Screen):
        def __init__(self, look=None):
            super().__init__(look)
            looks.append((look["title"], look["line"].partition(" · ")[0]))

        def play(self, begin, announced, resume_s=0):
            begin()
            told.append(json.loads(announced)["start"])
            return came.pop(0)
    clock = iter(range(1000, 9000))
    monkeypatch.setattr(start, "Screen", Screen)
    monkeypatch.setattr("resources.lib.views.play.time.monotonic", lambda: next(clock))
    xbmcgui.select_answers += [0, 0]
    router.dispatch([BASE + "watch", "5", "?type=tv&id=1396&s=2&e=3"])
    assert came == [] and len(xbmc.Player.played) == 2 and told[0] != told[1]
    assert looks == [("Breaking Bad", "S2 E3")] * 2
    assert xbmc.Player.played[-1][0].endswith(f"&start={told[1]}")   # how the service knows whose video it is


def test_watch_movie_plays(monkeypatch):
    monkeypatch.setattr(test_torbox, "FILE_NAME", MOVIE_FILE)
    Net(FakeTorBox(), [stream(HASH, "Dune.2021.2160p.WEB-DL.x265-GRP", MOVIE_FILE)])
    xbmcgui.select_answers.append(0)
    router.dispatch([BASE + "watch", "5", "?type=movie&id=438631"])
    _, item = streamed()
    assert item.getVideoInfoTag().values["MediaType"] == "movie"
    payload = json.loads(xbmcgui.window_properties["novaflix.playing"])
    assert (payload["type"], payload["id"], payload["season"], payload["episode"]) == ("movie", 438631, 0, 0)


def test_title_without_imdb_id_explains():
    tv = fixture("tmdb/tv_1396.json")
    tv = dict(tv, external_ids={})
    net = Net(FakeTorBox(), [], tv=tv)
    router.dispatch([BASE + "watch", "5", "?type=tv&id=1396&s=2&e=3"])
    assert "no IMDb id" in xbmcgui.ok_calls[-1][1]
    assert not xbmc.Player.played and net.count("torrentio") == 0


def test_other_language_releases_hidden_with_count(monkeypatch):
    monkeypatch.setattr(test_torbox, "FILE_NAME", EPISODE_FILE)
    Net(FakeTorBox(), [stream(HASH, "Breaking.Bad.S02.1080p.BluRay.x264-GRP", EPISODE_FILE),
                       stream(OTHER_HASH, "Breaking Bad Full 1080p PT-BR", "Breaking.Bad.S02E03.1080p.mkv", "🇵🇹")])
    router.dispatch([BASE + "watch", "5", "?type=tv&id=1396&s=2&e=3"])
    heading, rows = xbmcgui.select_calls[-1]
    assert "1 releases in other languages hidden" in heading
    assert not any("PT-BR" in label for label, _ in rows)


def test_non_english_title_lists_original_language_releases():
    tv = dict(fixture("tmdb/tv_1396.json"), original_language="ko")
    Net(FakeTorBox(), [stream(OTHER_HASH, "Show.S02E03.1080p.WEB-DL.KOREAN", "Show.S02E03.1080p.mkv", "🇰🇷")], tv=tv)
    router.dispatch([BASE + "watch", "5", "?type=tv&id=1396&s=2&e=3"])
    heading, rows = xbmcgui.select_calls[-1]
    assert "No English audio track — Korean releases" in heading
    assert rows and "No English audio" in rows[0][1].split(" · ")[-2]  # the status stays last (gui/cards.source_row)
    assert not xbmcgui.ok_calls


def test_english_releases_still_hide_others(monkeypatch):
    monkeypatch.setattr(test_torbox, "FILE_NAME", EPISODE_FILE)
    Net(FakeTorBox(), [stream(HASH, "Breaking.Bad.S02.1080p.BluRay.x264-GRP", EPISODE_FILE),
                       stream(OTHER_HASH, "Breaking Bad Full 1080p PT-BR", "Breaking.Bad.S02E03.1080p.mkv", "🇵🇹")])
    router.dispatch([BASE + "watch", "5", "?type=tv&id=1396&s=2&e=3"])
    heading, rows = xbmcgui.select_calls[-1]
    assert "No English audio" not in heading and len([r for r in rows if r[1]]) == 1


def test_cached_sources_open_without_network():
    net = Net(FakeTorBox(), [stream(HASH, "Breaking.Bad.S02.1080p.BluRay.x264-GRP", EPISODE_FILE)])
    router.dispatch([BASE + "watch", "5", "?type=tv&id=1396&s=2&e=3"])
    router.dispatch([BASE + "watch", "5", "?type=tv&id=1396&s=2&e=3"])
    assert net.count("torrentio") == 1


def test_presearch_fills_cache_silently():
    from resources.lib import media
    from resources.lib.views import watch
    net = Net(FakeTorBox(), [stream(HASH, "Breaking.Bad.S02.1080p.BluRay.x264-GRP", EPISODE_FILE)])
    title = media.title_from(fixture("tmdb/tv_1396.json"), media.TV)
    watch.presearch(title, 2, 3)
    assert net.count("torrentio") == 1 and not xbmcgui.select_calls and not xbmcgui.ok_calls
    router.dispatch([BASE + "watch", "5", "?type=tv&id=1396&s=2&e=3"])
    assert net.count("torrentio") == 1


def test_watch_url():
    from resources.lib.views import watch
    assert watch.watch_url("tv", 1396, 2, 3) == BASE + "watch?type=tv&id=1396&s=2&e=3"
    assert watch.watch_url("movie", 438631, resume=120) == BASE + "watch?type=movie&id=438631&resume=120"


def test_episode_name_is_passed_to_the_language_filter(monkeypatch):
    # "Bit by a Dead Bee": no language words, so check the hook with a spy on language.tabs.
    from resources.lib.sources import language
    seen = {}
    real = language.tabs

    def spy(candidates, title=None):
        seen["title"] = title
        return real(candidates, title)

    monkeypatch.setattr(language, "tabs", spy)
    Net(FakeTorBox(), [stream(HASH, "Breaking.Bad.S02.1080p.BluRay.x264-GRP", EPISODE_FILE)])
    router.dispatch([BASE + "watch", "5", "?type=tv&id=1396&s=2&e=3"])
    episode = fixture("tmdb/tv_1396_season_2.json")["episodes"][2]["name"]
    assert seen["title"] == ["Breaking Bad", episode]


# -- TorBox outcomes through the watch route --------------------------------------------------------

def test_torbox_not_finished_offers_download(monkeypatch):
    monkeypatch.setattr(test_torbox, "FILE_NAME", EPISODE_FILE)
    fake = FakeTorBox(cached=(), finished=False)
    Net(fake, [stream(HASH, "Breaking.Bad.S02.1080p.BluRay.x264-GRP", EPISODE_FILE)])
    xbmcgui.select_answers.extend([0, -1])
    xbmcgui.yesno_answers.append(False)  # decline -> removed, back to list
    router.dispatch([BASE + "watch", "5", "?type=tv&id=1396&s=2&e=3"])
    assert "isn't ready on TorBox yet" in xbmcgui.yesno_calls[-1][1]
    assert fake.torrents == {}


def test_torbox_failed_torrent_is_removed_and_back_to_list(monkeypatch):
    monkeypatch.setattr(test_torbox, "FILE_NAME", EPISODE_FILE)
    fake = FakeTorBox(cached=(), finished=False, failed=True)
    Net(fake, [stream(HASH, "Breaking.Bad.S02.1080p.BluRay.x264-GRP", EPISODE_FILE)])
    xbmcgui.select_answers.extend([0, -1])
    router.dispatch([BASE + "watch", "5", "?type=tv&id=1396&s=2&e=3"])
    assert "TorBox could not download this torrent" in xbmcgui.ok_calls[-1][1]
    assert fake.torrents == {} and not xbmc.Player.played


def test_torbox_without_stream_link_is_a_bad_source(monkeypatch):
    monkeypatch.setattr(test_torbox, "FILE_NAME", EPISODE_FILE)
    Net(FakeTorBox(empty_link=True), [stream(HASH, "Breaking.Bad.S02.1080p.BluRay.x264-GRP", EPISODE_FILE)])
    xbmcgui.select_answers.extend([0, -1])
    router.dispatch([BASE + "watch", "5", "?type=tv&id=1396&s=2&e=3"])
    assert "TorBox returned no stream URL" in xbmcgui.ok_calls[-1][1]
    assert not xbmc.Player.played


def test_unknown_release_language_has_no_name():
    # Safety net: with no original language and no stated release language the heading is the generic one.
    from resources.lib import media
    from resources.lib.views import watch
    title = media.Title(media_type="tv", tmdb_id=1, title="X")
    assert watch._release_language(title, [], ["X"]) == ""


def test_quality_tabs_and_cinema_recordings(monkeypatch):
    uhd, fhd, cam = "c" * 40, "d" * 40, "e" * 40
    xbmcaddon.settings["hide_cam"] = True
    Net(FakeTorBox(cached=(uhd, fhd, cam)), [
        stream(fhd, "Dune.2021.1080p.BluRay.x264-GRP", "Dune.2021.1080p.BluRay.x264-GRP.mkv"),
        stream(uhd, "Dune.2021.2160p.WEB-DL.DV.x265-GRP", "Dune.2021.2160p.WEB-DL.DV.x265-GRP.mkv"),
        stream(cam, "Dune.2021.HDCAM.2160p-GRP", "Dune.2021.HDCAM.2160p-GRP.mkv")])
    # Quality row -> menu: All / 4K / 1080p -> 1080p tab -> back (All again) -> back (leave).
    xbmcgui.select_answers.extend([0, 2, -1, -1])
    router.dispatch([BASE + "watch", "5", "?type=movie&id=438631"])
    (all_heading, all_rows), (_, menu), (tab_heading, tab_rows), (again_heading, _) = xbmcgui.select_calls
    assert "1 cinema recordings hidden" in all_heading
    assert all_rows[0][0] == "Quality: All (2) — 4K / UHD 1 · 1080p 1"
    assert [label for label, _ in all_rows[1:3]] == ["Dune.2021.2160p.WEB-DL.DV.x265-GRP.mkv",
                                                    "Dune.2021.1080p.BluRay.x264-GRP.mkv"]
    assert "WEB-DL · DV" in all_rows[1][1] and all_rows[-1][0] == "Order: Best quality"
    assert not any("HDCAM" in label for label, _ in all_rows)
    assert menu == ["All (2)", "4K / UHD (1)", "1080p (1)"]
    assert tab_heading.endswith("· 1080p") and [r[0] for r in tab_rows][1] == "Dune.2021.1080p.BluRay.x264-GRP.mkv"
    assert len([r for r in tab_rows if r[1]]) == 1
    assert again_heading == all_heading
    assert not xbmc.Player.played


def test_only_cinema_recordings_explains_the_setting():
    cam = "e" * 40
    xbmcaddon.settings["hide_cam"] = True
    Net(FakeTorBox(cached=(cam,)), [stream(cam, "Dune.2021.TELESYNC-GRP", "Dune.2021.TELESYNC-GRP.mkv")])
    router.dispatch([BASE + "watch", "5", "?type=movie&id=438631"])
    assert "Only cinema recordings found (1 hidden)" in xbmcgui.ok_calls[-1][1]
    assert not xbmcgui.select_calls


def test_english_and_polish_tabs_never_mix(monkeypatch):
    english, polish, multi = "c" * 40, "d" * 40, "e" * 40
    Net(FakeTorBox(cached=(english, polish, multi)), [
        stream(english, "Dune.2021.1080p.BluRay.x264-GRP", "Dune.2021.1080p.BluRay.x264-GRP.mkv"),
        stream(polish, "Dune (2021) [PL] [1080p] [Lektor PL]", "Dune.2021.PL.1080p.mkv", "🇵🇱"),
        stream(multi, "Dune.2021.Eng.Pol.2160p.BluRay.Remux-SGF", "Dune.2021.Eng.Pol.2160p.Remux.mkv", "🇬🇧 / 🇵🇱")])
    # Language row -> Polish tab -> back (English again) -> back (leave).
    xbmcgui.select_answers.extend([0, -1, -1])
    router.dispatch([BASE + "watch", "5", "?type=movie&id=438631"])
    (en_heading, en_rows), (pl_heading, pl_rows), (again_heading, _) = xbmcgui.select_calls
    assert en_rows[0][0] == "Language: English (2) — Polish 2"
    assert en_heading.endswith("· English") and "other languages hidden" not in en_heading
    en_files = [label for label, details in en_rows if details]
    assert sorted(en_files) == ["Dune.2021.1080p.BluRay.x264-GRP.mkv", "Dune.2021.Eng.Pol.2160p.Remux.mkv"]
    assert pl_rows[0][0] == "Language: Polish (2) — English 2" and pl_heading.endswith("· Polish")
    pl_files = [label for label, details in pl_rows if details]
    assert sorted(pl_files) == ["Dune.2021.Eng.Pol.2160p.Remux.mkv", "Dune.2021.PL.1080p.mkv"]
    assert again_heading == en_heading
    assert not xbmc.Player.played


def test_only_polish_releases_open_the_polish_tab(monkeypatch):
    monkeypatch.setattr(test_torbox, "FILE_NAME", "Dune.2021.PL.1080p.mkv")
    Net(FakeTorBox(), [stream(HASH, "Dune (2021) [PL] [1080p] [Lektor PL]", "Dune.2021.PL.1080p.mkv", "🇵🇱")])
    router.dispatch([BASE + "watch", "5", "?type=movie&id=438631"])
    heading, rows = xbmcgui.select_calls[-1]
    assert not any(label.startswith("Language:") for label, _ in rows)  # no other language: no row
    assert "No English audio" not in heading and rows[0][0] == "Dune.2021.PL.1080p.mkv"


def test_watch_names_the_title_for_the_source_drawer(monkeypatch):
    monkeypatch.setattr(test_torbox, "FILE_NAME", MOVIE_FILE)
    Net(FakeTorBox(), [stream(HASH, "Dune.2021.2160p.WEB-DL.x265-GRP", MOVIE_FILE)])
    seen = []
    from resources.lib.views import sources
    real = sources.pick_source

    def spy(*args, **kwargs):
        seen.append((xbmcgui.window_properties.get("novaflix.source_title"),
                     xbmcgui.window_properties.get("novaflix.source_art")))
        return real(*args, **kwargs)
    monkeypatch.setattr(sources, "pick_source", spy)
    xbmcgui.select_answers.append(0)
    router.dispatch([BASE + "watch", "5", "?type=movie&id=438631"])
    title = fixture("tmdb/movie_438631.json")["title"]
    assert seen and seen[0][0] == title and seen[0][1].endswith(fixture("tmdb/movie_438631.json")["backdrop_path"])
    assert not xbmcgui.window_properties.get("novaflix.source_title")  # cleared afterwards


def test_source_drawer_counts_and_title_details(monkeypatch):
    monkeypatch.setattr(test_torbox, "FILE_NAME", MOVIE_FILE)
    Net(FakeTorBox(), [stream(HASH, "Dune.2021.2160p.WEB-DL.x265-GRP", MOVIE_FILE)])
    seen = {}

    def script(window):
        seen.update(window.properties)
        window.onClick(601)  # the one source is the best pick
    xbmcaddon.settings["novaflix_look"] = True
    xbmcgui.modal_scripts.append(script)
    router.dispatch([BASE + "watch", "5", "?type=movie&id=438631"])
    assert seen.get("count") == "1 source"
    assert seen.get("sub", "").startswith("Best quality")
    assert seen.get("meta", "").startswith("★ ") and "2021" in seen["meta"]


def test_quality_chip_chosen_on_the_row_needs_no_menu(monkeypatch):
    uhd, fhd = "c" * 40, "d" * 40
    xbmcaddon.settings["novaflix_look"] = True
    Net(FakeTorBox(cached=(uhd, fhd)), [
        stream(fhd, "Dune.2021.1080p.BluRay.x264-GRP", "Dune.2021.1080p.BluRay.x264-GRP.mkv"),
        stream(uhd, "Dune.2021.2160p.WEB-DL.DV.x265-GRP", "Dune.2021.2160p.WEB-DL.DV.x265-GRP.mkv")])
    shown = []

    def pick_1080p(window):
        shown.append([i.getLabel() for i in window.entries])
        window.getControl(603).selectItem(2)  # the Quality chips: All, 4K, 1080p
        window.onClick(603)

    def look_and_leave(window):
        shown.append([i.getLabel() for i in window.entries])
        window.onAction(xbmcgui.Action(92))
    xbmcgui.modal_scripts.extend([pick_1080p, look_and_leave, look_and_leave])
    router.dispatch([BASE + "watch", "5", "?type=movie&id=438631"])
    assert not any(d.xml_file == "novaflix-menu.xml" for d in xbmcgui.xml_dialogs)  # no quality pop-up
    assert "Dune.2021.1080p.BluRay.x264-GRP.mkv" in shown[1]
    assert "Dune.2021.2160p.WEB-DL.DV.x265-GRP.mkv" not in shown[1]


# -- Visual ideas, Task 6: best pick and quality groups --------------------------------------------

def _cand(name, origin="torrentio"):
    from resources.lib.models import Candidate
    from resources.lib.sources import quality
    c = Candidate(origin=origin, release_name=name, file_name=name + ".mkv", size_bytes=10_000_000_000)
    c.quality = quality.parse(name)
    return c


def test_best_pick_is_first_ready_and_groups_have_headings():
    from resources.lib.sources import precheck, ranking
    from resources.lib.views import sources
    uhd_ready, uhd_dl, uhd_ready2 = _cand("A.2160p.WEB"), _cand("B.2160p.WEB"), _cand("C.2160p.WEB")
    fhd1, fhd2 = _cand("D.1080p.WEB"), _cand("E.1080p.WEB")
    R, D = precheck.READY, precheck.DOWNLOAD
    listed = [(fhd1, R), (uhd_dl, D), (uhd_ready, R), (uhd_ready2, R), (fhd2, R)]
    ordered, extras = sources.best_and_groups(listed, ranking.BEST, sources.ALL_TIERS)
    assert [c.release_name[0] for c, _ in ordered] == ["D", "B", "A", "C", "E"]  # best (first ready), then 4K, 1080p
    assert extras[0]["layout"] == "best" and extras[0]["chips"][0] == "1080p"
    assert (extras[1]["layout"], extras[1]["heading"]) == ("first", "4K · 3")
    assert [e.get("layout", "") for e in extras[2:4]] == ["", ""]
    assert (extras[4]["layout"], extras[4]["heading"]) == ("first", "1080p · 1 more")
    assert extras[1]["details"] == "10.0 GB"


def test_no_best_pick_without_a_ready_source_and_no_groups_on_other_orders():
    from resources.lib.sources import precheck, ranking
    from resources.lib.views import sources
    listed = [(_cand("A.2160p.WEB"), precheck.DOWNLOAD), (_cand("B.1080p.WEB"), None)]
    ordered, extras = sources.best_and_groups(listed, ranking.BEST, sources.ALL_TIERS)
    assert [e["layout"] for e in extras] == ["first", "first"] and extras[0]["heading"] == "4K · 1"
    same, flat = sources.best_and_groups(listed, ranking.SIZE, sources.ALL_TIERS)
    assert same == listed and all("layout" not in e for e in flat)
    same, flat = sources.best_and_groups(listed, ranking.BEST, "uhd")
    assert all("layout" not in e for e in flat)


def test_best_pick_skips_files_over_the_auto_pick_cap():
    from resources.lib.sources import precheck, ranking
    from resources.lib.views import sources
    remux, web, unknown = _cand("A.2160p.REMUX"), _cand("B.2160p.WEB"), _cand("C.1080p.WEB")
    remux.size_bytes, web.size_bytes, unknown.size_bytes = 60_000_000_000, 20_000_000_000, None
    R = precheck.READY
    ordered, extras = sources.best_and_groups([(remux, R), (web, R)], ranking.BEST, sources.ALL_TIERS, cap_gb=30)
    assert ordered[0][0] is web and extras[0]["layout"] == "best"
    assert remux in [c for c, _ in ordered]  # still listed, only never the best pick
    ordered, _ = sources.best_and_groups([(remux, R), (unknown, R)], ranking.BEST, sources.ALL_TIERS, cap_gb=30)
    assert ordered[0][0] is unknown  # unknown size is never held back (DEC-023)
    ordered, extras = sources.best_and_groups([(remux, R)], ranking.BEST, sources.ALL_TIERS, cap_gb=30)
    assert extras[0].get("layout") != "best"  # nothing fits: no best pick, so Up next never plays it by itself
    ordered, extras = sources.best_and_groups([(remux, R), (web, R)], ranking.BEST, sources.ALL_TIERS, cap_gb=0)
    assert ordered[0][0] is remux  # 0 = no limit


def test_auto_pick_cap_follows_the_setting_and_the_device(monkeypatch):
    import xbmc
    from resources.lib.views import sources
    monkeypatch.setitem(xbmc.cond_visibility, "System.Platform.Android", True)
    assert sources.auto_pick_cap_gb(0) == 30  # Automatic on Android: the Fire TV Stick case
    assert sources.auto_pick_cap_gb(1) == 0 and sources.auto_pick_cap_gb(4) == 30 and sources.auto_pick_cap_gb(6) == 60
    monkeypatch.setitem(xbmc.cond_visibility, "System.Platform.Android", False)
    assert sources.auto_pick_cap_gb(0) == 0  # Automatic on PC: no limit
    assert sources.auto_pick_cap_gb(99) == 0


def test_styled_list_shows_the_best_pick_and_group_headings(monkeypatch):
    uhd, fhd = "c" * 40, "d" * 40
    xbmcaddon.settings["novaflix_look"] = True
    Net(FakeTorBox(cached=(uhd, fhd)), [
        stream(fhd, "Dune.2021.1080p.BluRay.x264-GRP", "Dune.2021.1080p.BluRay.x264-GRP.mkv"),
        stream(uhd, "Dune.2021.2160p.WEB-DL.DV.x265-GRP", "Dune.2021.2160p.WEB-DL.DV.x265-GRP.mkv")])
    seen = []

    def look(window):
        seen.extend((i.getLabel(), dict(i.properties)) for i in window.getControl(601).items)
        seen.extend((i.getLabel(), dict(i.properties)) for i in window.getControl(600).items)
        window.onAction(xbmcgui.Action(92))
    xbmcgui.modal_scripts.append(look)
    router.dispatch([BASE + "watch", "5", "?type=movie&id=438631"])
    (best_label, best), (heading, _), (second, _) = seen[0], seen[1], seen[2]
    assert best_label.startswith("Dune.2021.2160p") and best["layout"] == "best"
    assert [best[f"chip{n}"] for n in range(3)] == ["4K", "Dolby Vision", "HDR"]
    assert heading == "1080p · 1" and second.startswith("Dune.2021.1080p")
    assert best["best_label"] == "Best pick" and best["ready_label"] == "Ready to play"


def test_source_meta_names_the_episode():
    from resources.lib import media
    from resources.lib.views import watch
    title = media.Title(media_type="tv", tmdb_id=1, title="Show")
    ep = media.Episode(tmdb_id=1, season=1, number=2, title="Theseus", runtime_min=48)
    assert watch.source_meta(title, 1, 2, ep) == "S1 E2 · Theseus · 48 min"
    assert watch.source_meta(title, 1, 3, None) == "S1 E3"


# -- Visual ideas, Task 7: the finding-sources steps ------------------------------------------------

def test_finding_sources_shows_each_step_in_one_window(monkeypatch):
    uhd = "c" * 40
    xbmcaddon.settings["novaflix_look"] = True
    Net(FakeTorBox(cached=(uhd,)), [stream(uhd, "Dune.2021.2160p.WEB-DL.x265-GRP", "Dune.2021.2160p.WEB-DL.x265-GRP.mkv")])
    xbmcgui.modal_scripts.append(lambda w: w.onAction(xbmcgui.Action(92)))
    router.dispatch([BASE + "watch", "5", "?type=movie&id=438631"])
    windows = [d for d in xbmcgui.xml_dialogs if d.xml_file == "novaflix-progress.xml"]
    assert len(windows) == 1
    p = windows[0].properties
    assert p["mode"] == "steps"
    steps = [(p[f"step{n}_name"], p[f"step{n}_state"], p[f"step{n}_result"]) for n in range(3)]
    assert steps == [("Torrentio", "done", "1 found"), ("Your TorBox files", "done", "Nothing found"),
                     ("TorBox cache", "done", "1 ready")]
    assert windows[0].closed


def test_show_whats_found_button_stops_the_wait():
    from resources.lib.gui import dialogs
    xbmcaddon.settings["novaflix_look"] = True
    progress = dialogs.Progress("Dune", "Finding sources")
    progress.set_found(0, 3)
    assert progress._window.properties["found_label"] == "Show what's found · 3 found"
    progress.set_found(2, 3)
    assert progress._window.properties["found_label"] == "Show what's found · 2 ready"
    assert not progress.found_early()
    progress._window.onClick(712)
    assert progress.found_early() and not progress.cancelled()


# -- Visual ideas, Task 8: Up next's Play now plays the best ready source without the list ----------

def test_auto_watch_plays_the_best_ready_source(monkeypatch):
    monkeypatch.setattr(test_torbox, "FILE_NAME", MOVIE_FILE)
    xbmcaddon.settings["novaflix_look"] = True
    Net(FakeTorBox(cached=(HASH,)), [stream(HASH, "Dune.2021.2160p.WEB-DL.x265-GRP", MOVIE_FILE)])
    router.dispatch([BASE + "watch", "5", "?type=movie&id=438631&auto=1"])
    assert not any(d.xml_file == "novaflix-sources.xml" for d in xbmcgui.xml_dialogs)  # no list shown
    assert streamed()[0] == STREAM


def test_auto_watch_without_a_ready_source_shows_the_list(monkeypatch):
    xbmcaddon.settings["novaflix_look"] = True
    Net(FakeTorBox(cached=()), [stream(HASH, "Dune.2021.2160p.WEB-DL.x265-GRP", MOVIE_FILE)])
    xbmcgui.modal_scripts.append(lambda w: w.onAction(xbmcgui.Action(92)))
    router.dispatch([BASE + "watch", "5", "?type=movie&id=438631&auto=1"])
    assert any(d.xml_file == "novaflix-sources.xml" for d in xbmcgui.xml_dialogs)



# -- final review fixes ------------------------------------------------------------------------------

def test_stopped_search_is_not_saved_or_reported_as_a_failure(monkeypatch):
    from resources.lib.storage.cache import Cache
    from resources.lib.views import sources, watch
    from resources.lib.sources import discovery
    monkeypatch.setattr(discovery, "discover", lambda *a, **k: ({"torrentio": "ok", "rdcloud": "stopped"}, []))
    from resources.lib import media
    title = media.Title(media_type="movie", tmdb_id=9, title="X")
    cache = Cache(paths.profile_dir())
    watch.discover_and_save(None, title, None, None, None, cache, lambda: False)
    assert cache.get(watch._cache_key(title, None, None)) is None
    sources._report({"torrentio": "ok", "rdcloud": "stopped"})
    assert not xbmcgui.notifications


def test_show_whats_found_during_the_search_does_not_skip_the_cache_check(monkeypatch):
    from resources.lib.sources import precheck
    from resources.lib.views import sources
    seen = []
    monkeypatch.setattr(precheck, "run", lambda *a, cancelled=None, **k: seen.append(cancelled()))

    class Early:
        def step(self, *a): pass
        def set_found(self, *a): pass
        def update(self, *a, **k): pass
        def cancelled(self): return False
        def found_early(self): return True
        def close(self): pass
    assert sources._precheck(object(), [], None, None, 2, "X", sources._OpenWindow(Early()))
    assert seen == [False]  # pressed while the search ran: the search stopped, the check still runs


def test_saved_sources_still_wait_in_the_new_look(monkeypatch):
    """Owner, 2026-11-04: with the sources saved (no search) the TorBox check still shows the step list."""
    uhd = "c" * 40
    xbmcaddon.settings["novaflix_look"] = True
    Net(FakeTorBox(cached=(uhd,)), [stream(uhd, "Dune.2021.2160p.WEB-DL.x265-GRP", "Dune.2021.2160p.WEB-DL.x265-GRP.mkv")])
    xbmcgui.modal_scripts.extend([lambda w: w.onAction(xbmcgui.Action(92))] * 2)
    router.dispatch([BASE + "watch", "5", "?type=movie&id=438631"])
    xbmcgui.xml_dialogs.clear()
    router.dispatch([BASE + "watch", "5", "?type=movie&id=438631"])  # saved: no search this time
    windows = [d for d in xbmcgui.xml_dialogs if d.xml_file == "novaflix-progress.xml"]
    assert len(windows) == 1 and windows[0].properties["mode"] == "steps"
    assert (windows[0].properties["step0_name"], windows[0].properties["step0_state"]) == ("TorBox cache", "done")


# -- fixes carried over from AniVerse (2026-11-07) ---------------------------------------------------------

def test_saved_source_lists_from_an_older_matcher_are_searched_again(monkeypatch):
    # AniVerse owner, 2026-11-07: a matcher fix did nothing for an hour because the list saved by the old
    # matcher was reused. A matcher change must not reuse lists it would now judge apart.
    from resources.lib import media
    from resources.lib.sources import matcher
    from resources.lib.views import watch
    title = media.Title(media_type=media.TV, tmdb_id=1396, title="Breaking Bad")
    before = watch._cache_key(title, 2, 3)
    monkeypatch.setattr(matcher, "VERSION", matcher.VERSION + 1)
    assert watch._cache_key(title, 2, 3) != before

