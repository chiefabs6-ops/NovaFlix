"""Owner, 2026-12-24 (bugs 7, 12, 14, 15, 16, 30, 32): from the TorBox check of the source list to the stream, and what
stays in the TorBox account."""

import contextlib
import json

import pytest
import xbmc
import xbmcaddon
import xbmcgui

import test_torbox
from helpers import fixture, streamed
from resources.lib import errors, media, router
from resources.lib.debrid import resolver as resolver_mod
from resources.lib.debrid.resolver import BadSource, NotReady, Resolver
from resources.lib.debrid.torbox import TorBox
from resources.lib.gui import start
from resources.lib.kodi import paths, ui
from resources.lib.models import Candidate
from resources.lib.sources import discovery, precheck, quality, ranking
from resources.lib.storage.added import AddedTorrents
from resources.lib.storage.cache import Cache
from resources.lib.views import play, sources, watch
from test_torbox import HASH, KEY, STREAM, FakeTorBox
from test_watch import BASE, EPISODE_FILE, MOVIE_FILE, OTHER_HASH, TOKEN, Net, stream

EPISODE, MOVIE = "?type=tv&id=1396&s=2&e=3", "?type=movie&id=438631"
NOT_CHECKED_TOAST = "TorBox could not check the sources"
BACK = xbmcgui.Action(92)


@pytest.fixture(autouse=True)
def settings():
    xbmcaddon.settings.update(torbox_api_key=KEY, tmdb_token=TOKEN, torrentio_enabled=True)


@pytest.fixture(autouse=True)
def no_wait(monkeypatch):
    clock = iter(range(0, 1_000_000, 3))
    monkeypatch.setattr(resolver_mod, "_sleep", lambda s: None)
    monkeypatch.setattr(resolver_mod, "_clock", lambda: next(clock))
    from resources.lib.gui import dialogs
    monkeypatch.setattr(dialogs.Progress, "wait", lambda self, s: False)
    monkeypatch.setattr(ui._KodiProgress, "wait", lambda self, s: False)


def watch_route(params):
    router.dispatch([BASE + "watch", "5", params])


def episode(name=EPISODE_FILE):
    return [stream(HASH, "Breaking.Bad.S02.1080p.BluRay.x264-GRP", name)]


def movie():
    return [stream(HASH, "Dune.2021.2160p.WEB-DL.x265-GRP", MOVIE_FILE)]


def store():
    return AddedTorrents(paths.profile_dir())


def source_rows(call=-1):
    """The source rows of a list that was shown: the ones with details."""
    return [row for row in xbmcgui.select_calls[call][1] if isinstance(row, tuple) and row[1]]


# -- 7: TorBox cannot check the sources ---------------------------------------------------------------------------------

def test_a_failed_check_lists_every_source_as_not_checked():
    fake = FakeTorBox()
    fake.broken["/torrents/checkcached"] = 500
    Net(fake, episode() + [stream(OTHER_HASH, "Breaking.Bad.S02.720p.WEB-DL-X", "Breaking.Bad.S02E03.720p.WEB-DL-X.mkv")])
    watch_route(EPISODE)
    assert [d.rsplit(" · ", 1)[-1] for _, d in source_rows()] == ["Not checked yet", "Not checked yet"]
    assert any(NOT_CHECKED_TOAST in message for _, message, _ in xbmcgui.notifications)
    assert "No playable" not in xbmcgui.select_calls[-1][0] and not xbmcgui.ok_calls


def test_a_failed_check_has_no_best_pick_and_nothing_plays_by_itself():
    xbmcaddon.settings["novaflix_look"] = True
    fake = FakeTorBox()
    fake.broken["/torrents/checkcached"] = 503
    Net(fake, movie())
    seen = []

    def look(window):
        seen.append((dict(window.properties), [i.getLabel() for i in window.entries]))
        window.onAction(BACK)
    xbmcgui.modal_scripts.append(look)
    watch_route(MOVIE + "&auto=1")
    (properties, labels), = seen
    assert not properties["has_best"] and MOVIE_FILE in labels and not xbmc.Player.played
    assert "ready to play" not in properties["sub"]
    progress = next(w for w in xbmcgui.xml_dialogs if w.xml_file == "novaflix-progress.xml").properties
    assert progress["step2_name"] == "TorBox cache" and progress["step2_result"] == "No answer"


def test_an_answer_that_cannot_be_read_is_a_failed_check():
    fake = FakeTorBox()

    class PageInstead(Net):
        def __call__(self, method, url, *rest):
            return (200, {}, b"<html>") if "checkcached" in url else super().__call__(method, url, *rest)
    PageInstead(fake, episode())
    watch_route(EPISODE)
    assert source_rows()[0][1].endswith("Not checked yet") and NOT_CHECKED_TOAST in xbmcgui.notifications[-1][1]


def test_a_source_that_was_not_checked_can_be_played_and_checked_again(monkeypatch):
    monkeypatch.setattr(test_torbox, "FILE_NAME", EPISODE_FILE)
    fake = FakeTorBox()
    fake.broken["/torrents/checkcached"] = 500
    net = Net(fake, episode())
    real_select = xbmcgui.Dialog.select

    def select(self, heading, options, **kwargs):
        fake.broken.clear()  # TorBox is back while the list is open
        return real_select(self, heading, options, **kwargs)
    monkeypatch.setattr(xbmcgui.Dialog, "select", select)
    xbmcgui.select_answers.extend(["last", 0])  # "Check more sources (1 not checked)", then the source
    watch_route(EPISODE)
    assert xbmcgui.select_calls[0][1][-1][0] == "Check more sources (1 not checked)"
    assert source_rows(1)[0][1].endswith("Ready to play")
    assert streamed()[0] == STREAM and net.count("checkcached") > 1


def test_known_sources_stay_known_when_the_check_fails():
    fake = FakeTorBox()
    fake.broken["/torrents/checkcached"] = 500
    Net(fake, episode() + [stream(OTHER_HASH, "Breaking.Bad.S02.2160p.WEB-DL-X", "Breaking.Bad.S02E03.2160p.WEB-DL-X.mkv")])
    Cache(paths.profile_dir()).set(precheck.cache_key(HASH), precheck.READY, 3600)
    watch_route(EPISODE)
    assert [(name, d.rsplit(" · ", 1)[-1]) for name, d in source_rows()] == [  # by quality: no best pick
        ("Breaking.Bad.S02E03.2160p.WEB-DL-X.mkv", "Not checked yet"), (EPISODE_FILE, "Ready to play")]


def test_a_file_of_the_account_does_not_play_by_itself_when_the_check_fails():
    fake = FakeTorBox()
    fake.broken["/torrents/checkcached"] = 500
    fake.torrents[7] = {"id": 7, "hash": OTHER_HASH, "name": "Dune.2021.1080p.WEB-DL-X", "download_finished": True,
                        "files": [{"id": 1, "name": "Dune.2021.1080p.WEB-DL-X.mkv", "size": 1}]}
    Net(fake, movie())
    watch_route(MOVIE + "&auto=1")
    assert not xbmc.Player.played and len(xbmcgui.select_calls) == 1
    assert sorted(d.rsplit(" · ", 1)[-1] for _, d in source_rows()) == ["Not checked yet", "Ready in your TorBox"]


@pytest.mark.parametrize("look", [True, False])
def test_a_rejected_key_is_named(look):
    xbmcaddon.settings["novaflix_look"] = look
    fake = FakeTorBox()
    fake.broken.update({"/torrents/checkcached": 403, "/torrents/mylist": 403})
    Net(fake, episode())
    xbmcgui.yesno_answers.append(False)
    xbmcgui.modal_scripts.append(lambda w: w.onAction(BACK))
    watch_route(EPISODE)
    said = [m for _, m in xbmcgui.yesno_calls] + [w.properties.get("message", "") for w in xbmcgui.xml_dialogs]
    assert any("did not accept your API key" in m for m in said)
    assert not xbmcgui.select_calls and not any(w.xml_file == "novaflix-sources.xml" for w in xbmcgui.xml_dialogs)


# -- 12: what stays in the account --------------------------------------------------------------------------------------

class Pack:
    """TorBox as the resolver sees it: file ids start at 0, every file counts as selected. states: one per answer, the
    last one repeats; an error in it is raised. there: the account's torrents before."""
    name = "TorBox"

    def __init__(self, *names, states=("downloaded",), there=(), new_id="9"):
        self.names, self.states, self.there, self.new_id = names, list(states), list(there), new_id
        self.deleted, self.magnets, self.fail = [], [], {}

    def torrents(self, limit=100, offset=0):
        return self.there[offset:offset + limit]

    def add_magnet(self, magnet):
        self.magnets.append(magnet)
        return self.new_id

    def torrent_info(self, torrent_id):
        status = self.states.pop(0) if len(self.states) > 1 else self.states[0]
        if isinstance(status, Exception):
            raise status
        files = [{"id": n, "path": f"pack/{name}", "bytes": 1, "selected": 1} for n, name in enumerate(self.names)]
        return {"id": str(torrent_id), "status": status, "files": files, "progress": 50,
                "links": [f"torbox:{torrent_id}:{f['id']}" for f in files] if status == "downloaded" else []}

    def unrestrict(self, link):
        if "unrestrict" in self.fail:
            raise self.fail["unrestrict"]
        return {"download": "https://stream/" + link, "filename": None}

    def delete_torrent(self, torrent_id):
        if "delete" in self.fail:
            raise self.fail["delete"]
        self.deleted.append(torrent_id)


def cand(**k):
    return Candidate("torrentio", "Show Complete", info_hash=HASH, **k)


def show_episode(number=1):
    return discovery.for_title(media.Title("tv", 5, "Show", imdb_id="tt5"), 1, number)


def choose(pack, number=1, **k):
    return play.resolve_choice(Resolver(pack, store()), cand(**k), show_episode(number), "Show")


def in_account(torrent_id, status="downloading", info_hash=HASH):
    return {"id": torrent_id, "hash": info_hash, "status": status, "filename": "pack"}


@pytest.mark.parametrize("answer", [False, None], ids=["Not now", "Back"])
def test_declining_the_download_leaves_a_kept_torrent(answer):
    store().remember("7", HASH)
    store().keep("7")
    pack = Pack("Show.S01E01.mkv", states=("downloading",), there=[in_account("7")])
    xbmcgui.yesno_answers.append(answer)
    assert choose(pack) == play.BACK
    assert pack.deleted == [] and store().is_kept("7") and pack.magnets == []


def test_backing_out_of_the_file_choice_leaves_a_kept_torrent():
    store().remember("7", HASH)
    store().keep("7")
    pack = Pack("Alpha.mkv", "Beta.mkv", there=[in_account("7", "downloaded")])
    assert choose(pack) == play.BACK
    assert pack.deleted == [] and store().is_kept("7")


def test_a_kept_torrent_without_a_stream_stays():
    store().remember("7", HASH)
    store().keep("7")
    pack = Pack("Show.S01E01.mkv", there=[in_account("7", "downloaded")])
    pack.fail["unrestrict"] = BadSource("TorBox returned no stream URL")
    assert choose(pack) == play.BACK and pack.deleted == []


def test_a_download_left_running_is_not_removed_by_the_way():
    """Back on "keep the download or remove it?" removed nothing (owner, 2026-12-24); "Not now" later does not either."""
    store().remember("7", HASH)
    pack = Pack("Show.S01E01.mkv", states=("downloading",), there=[in_account("7")])
    xbmcgui.yesno_answers.append(False)
    assert choose(pack) == play.BACK and pack.deleted == []


@pytest.mark.parametrize("names,states", [(("Show.S01E01.mkv",), ("downloading",)), (("Alpha.mkv", "Beta.mkv"), ("downloaded",))],
                         ids=["Not now", "file choice"])
def test_a_torrent_added_a_moment_ago_goes_when_declined(names, states):
    pack = Pack(*names, states=states)
    xbmcgui.yesno_answers.append(False)
    assert choose(pack) == play.BACK
    assert pack.deleted == ["9"] and not store().is_ours("9")


def test_remove_removes_a_kept_torrent():
    store().remember("7", HASH)
    store().keep("7")
    pack = Pack("Show.S01E01.mkv", states=("downloading",), there=[in_account("7")])
    xbmcgui.yesno_answers.append(False)  # "Remove it"
    assert play.download_and_wait(Resolver(pack, store()), "7", cand(), show_episode(), "x", wait=lambda s: True) == play.STOP
    assert pack.deleted == ["7"] and not store().is_ours("7")


def test_a_torrent_that_could_not_be_removed_stays_known_as_ours():
    pack = Pack("Show.S01E01.mkv", states=("downloading",))
    pack.fail["delete"] = errors.ServiceUnavailable("HTTP 503", 503)
    xbmcgui.yesno_answers.append(False)
    assert choose(pack) == play.BACK and store().is_ours("9")
    store().remember("8", HASH)
    pack.fail["delete"] = errors.HttpError("HTTP 404", 404)  # gone already
    Resolver(pack, store()).remove("8")
    assert not store().is_ours("8")


def test_adding_a_kept_torrent_again_keeps_it():
    store().remember("7", HASH)
    store().keep("7")
    store().remember("7", HASH)
    assert store().is_ours("7") and store().is_kept("7")


def big_account(own=240, size=250):
    fake = FakeTorBox()
    fake.torrents = {n: {"id": n, "hash": f"{n:040x}", "download_finished": True, "files": []} for n in range(size)}
    fake.torrents[own].update(hash=HASH, files=[{"id": 1, "name": f"pack/{EPISODE_FILE}", "size": 1}])
    return fake


def test_the_whole_account_is_read():
    fake = big_account()
    found = [t["id"] for t in resolver_mod.account_torrents(TorBox(KEY))]
    assert found == [str(n) for n in range(250)] and fake.count("/torrents/mylist") == 3


def test_a_list_that_never_ends_is_read_once():
    class Same(Pack):
        asked = 0

        def torrents(self, limit=100, offset=0):
            Same.asked += 1
            return [in_account(str(n), info_hash="b" * 40) for n in range(limit)]
    assert len(list(resolver_mod.account_torrents(Same()))) == 100 and Same.asked == 2


def test_my_torbox_lists_the_whole_account():
    import xbmcplugin
    big_account()
    router.dispatch([BASE + "rd/cloud", "5", ""])
    assert len(xbmcplugin.directory_items) == 251  # and "Add magnet link..."


def test_the_owners_torrent_far_down_the_account_is_never_taken_for_ours():
    fake = big_account()
    res = Resolver(TorBox(KEY), store())
    wanted = discovery.for_title(media.Title("tv", 1396, "Breaking Bad", imdb_id="tt1"), 2, 3)
    assert res.resolve(cand(file_name=EPISODE_FILE), wanted)[0] == STREAM
    assert res.torrent_id == "240" and not store().is_ours("240") and fake.count("/torrents/createtorrent") == 0


def test_the_owners_failed_torrent_is_never_taken_for_ours():
    """It is added again; what TorBox answers for a hash it has (the same torrent or a new one) is not known."""
    pack = Pack("Show.S01E01.mkv", there=[in_account("7", "error")], new_id="7")
    assert choose(pack)[0] == "https://stream/torbox:7:0"
    assert pack.magnets and not store().is_ours("7")


def test_our_own_failed_torrent_stays_ours():
    store().remember("7", HASH)
    choose(Pack("Show.S01E01.mkv", there=[in_account("7", "error")], new_id="8"))
    assert store().is_ours("8")


def test_an_account_too_long_to_read_claims_nothing(monkeypatch):
    monkeypatch.setattr(resolver_mod, "ACCOUNT_PAGES", 2)
    choose(Pack("Show.S01E01.mkv", there=[in_account(str(n), info_hash="b" * 40) for n in range(300)], new_id="250"))
    assert not store().is_ours("250")


# -- 14: the file that plays --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("choice", [0, 1])
def test_the_chosen_file_plays_also_when_it_is_the_first(choice):
    xbmcgui.select_answers.append(choice)
    assert choose(Pack("Alpha.mkv", "Beta.mkv"))[0] == f"https://stream/torbox:9:{choice}"
    assert len(xbmcgui.select_calls) == 1  # asked once


@pytest.mark.parametrize("choice", [0, 1])
def test_the_file_chosen_before_a_download_is_the_file_after_it(choice):
    xbmcgui.select_answers.append(choice)
    xbmcgui.yesno_answers.append(True)
    pack = Pack("Alpha.mkv", "Beta.mkv", states=("downloading",) * 4 + ("downloaded",))
    assert choose(pack)[0] == f"https://stream/torbox:9:{choice}"
    assert len(xbmcgui.select_calls) == 1


def test_other_file_ids_after_the_download_ask_again():
    pack = Pack("Alpha.mkv", "Beta.mkv")
    res = Resolver(pack, store())
    with pytest.raises(resolver_mod.AmbiguousFile):
        res.finish("9", cand(), show_episode(), pack.torrent_info("9"), file_id=77)
    assert pack.deleted == []


def test_a_file_is_never_guessed_by_its_place():
    assert choose(Pack("a.mkv", "b.mkv", "c.mkv"), file_idx=0) == play.BACK  # asked, then Back
    assert xbmcgui.select_calls[-1][1] == ["pack/a.mkv", "pack/b.mkv", "pack/c.mkv"]


# -- 15: errors go back to the source list ------------------------------------------------------------------------------

LOST = errors.NetworkError("GET failed: timed out")
DOWN = errors.ServiceUnavailable("GET returned HTTP 503", 503)
BUSY = errors.RateLimited("GET returned HTTP 429")


def download(*states):
    """The owner agrees to the download; states: what TorBox answers while it runs."""
    xbmcgui.yesno_answers.append(True)
    pack = Pack("Show.S01E01.mkv", states=("downloading",) + states)
    return pack, choose(pack)


@pytest.mark.parametrize("lost", [LOST, DOWN, BUSY])
def test_a_short_loss_of_connection_does_not_end_the_download(lost):
    _, result = download(*[lost] * 5, "downloading", *[lost] * 5, "downloaded")
    assert result[0] == "https://stream/torbox:9:0" and not xbmcgui.notifications and not xbmcgui.ok_calls


@pytest.mark.parametrize("lost,said", [(LOST, "internet connection"), (DOWN, "TorBox could not start this source (HTTP 503)"),
                                       (BUSY, "The service is busy")])
def test_a_long_loss_goes_back_to_the_list_and_leaves_the_download(lost, said):
    pack, result = download(*[lost] * 6, "downloading")
    assert result == play.BACK and pack.deleted == []  # the owner asked for it: picked again, it carries on
    assert said in " ".join(m for _, m in xbmcgui.ok_calls) + " ".join(m for _, m, _ in xbmcgui.notifications)


def test_a_download_that_nobody_shares_goes_back_to_the_list():
    pack, result = download("downloading", "dead")
    assert result == play.BACK and pack.deleted == ["9"]
    assert "found nobody sharing this torrent" in xbmcgui.ok_calls[-1][1]


def test_a_finished_download_without_a_stream_goes_back_to_the_list():
    xbmcgui.yesno_answers.append(True)
    pack = Pack("Show.S01E01.mkv", states=("downloading", "downloaded"))
    pack.unrestrict = lambda link: {}
    assert choose(pack) == play.BACK and pack.deleted == ["9"]
    assert "TorBox returned no stream URL" in xbmcgui.ok_calls[-1][1]


@pytest.mark.parametrize("path,status,said", [
    ("/torrents/requestdl", 500, "TorBox could not start this source (HTTP 500)"),
    ("/torrents/createtorrent", 503, "TorBox could not start this source (HTTP 503)"),
    ("/torrents/requestdl", 404, "TorBox could not start this source (HTTP 404)")])
def test_a_torbox_error_goes_back_to_the_list(monkeypatch, path, status, said):
    monkeypatch.setattr(test_torbox, "FILE_NAME", EPISODE_FILE)
    fake = FakeTorBox()
    fake.broken[path] = status
    Net(fake, episode())
    xbmcgui.select_answers.extend([0, -1])
    watch_route(EPISODE)
    assert said in xbmcgui.ok_calls[-1][1] and len(xbmcgui.select_calls) == 2
    assert fake.torrents == {} and not xbmc.Player.played  # what was added for it is not left behind


@pytest.mark.parametrize("code,said", [("DOWNLOAD_TOO_LARGE", "torrent is larger than your plan allows"),
                                       ("BOZO_TORRENT", "This source can't be played: TorBox error: BOZO_TORRENT")])
def test_a_refused_torrent_goes_back_to_the_list(code, said):
    Net(FakeTorBox(create_error=code), episode())
    xbmcgui.select_answers.extend([0, -1])
    watch_route(EPISODE)
    assert said in xbmcgui.ok_calls[-1][1] and len(xbmcgui.select_calls) == 2


def test_a_torrent_that_is_never_listed_goes_back_to_the_list():
    fake = FakeTorBox(unlisted=999)
    Net(fake, episode())
    xbmcgui.select_answers.extend([0, -1])
    watch_route(EPISODE)
    assert "HTTP 404" in xbmcgui.ok_calls[-1][1] and len(xbmcgui.select_calls) == 2 and fake.torrents == {}


def test_an_account_row_that_is_gone_and_cannot_be_added_again_goes_back_to_the_list():
    Net(FakeTorBox(), [])
    title = media.title_from(fixture("tmdb/tv_1396.json"), media.TV)
    gone = Candidate("rdcloud", "Breaking.Bad.S02", info_hash=None, file_name=EPISODE_FILE, rd_torrent_id="99",
                     rd_file_id=1, status="ready")
    Cache(paths.profile_dir()).set(watch._cache_key(title, 2, 3),
                                   {"candidates": [gone.to_dict()], "outcomes": {"torrentio": "ok"}}, 3600)
    xbmcgui.select_answers.extend([0, -1])
    watch_route(EPISODE)
    assert "TorBox no longer has this torrent" in xbmcgui.ok_calls[-1][1] and len(xbmcgui.select_calls) == 2


def test_a_key_rejected_at_the_choice_is_named():
    fake = FakeTorBox()
    fake.broken["/torrents/createtorrent"] = 401
    Net(fake, episode())
    xbmcgui.select_answers.append(0)
    xbmcgui.yesno_answers.append(False)
    watch_route(EPISODE)
    assert "did not accept your API key" in xbmcgui.yesno_calls[-1][1] and len(xbmcgui.select_calls) == 1


# -- 16: the language the owner chose the source in ------------------------------------------------------------------------

def test_a_source_from_the_polish_tab_plays_in_polish(monkeypatch):
    both = "Dune.2021.Eng.Pol.1080p.BluRay-SGF"
    monkeypatch.setattr(test_torbox, "FILE_NAME", both + ".mkv")
    for tab, audio in (("English", None), ("Polish", "pl")):
        Net(FakeTorBox(), [stream(HASH, both, both + ".mkv", "🇬🇧 / 🇵🇱")])
        xbmcgui.select_answers.extend([1] if tab == "English" else [0, 1])  # row 0: the language tabs
        watch_route(MOVIE)
        assert xbmcgui.select_calls[-1][0].endswith(f"· {tab}")
        payload = json.loads(xbmcgui.window_properties["novaflix.playing"])
        assert payload.get("audio") == audio and ("audio" in payload) == (audio is not None)


def test_a_title_with_polish_releases_only_plays_in_polish(monkeypatch):
    monkeypatch.setattr(test_torbox, "FILE_NAME", "Dune.2021.PL.1080p.mkv")
    Net(FakeTorBox(), [stream(HASH, "Dune (2021) [PL] [1080p] [Lektor PL]", "Dune.2021.PL.1080p.mkv", "🇵🇱")])
    watch_route(MOVIE + "&auto=1")
    assert json.loads(xbmcgui.window_properties["novaflix.playing"])["audio"] == "pl"


# -- 30: the search ahead ------------------------------------------------------------------------------------------------

def test_the_search_ahead_knows_the_episode_name(monkeypatch):
    seen = []
    monkeypatch.setattr(discovery, "discover", lambda wanted, *a, **k: seen.append(wanted) or ({"torrentio": "empty"}, []))
    Net(FakeTorBox(), [])
    watch.presearch(media.title_from(fixture("tmdb/tv_1396.json"), media.TV), 2, 3)
    watch_route(EPISODE + "&refresh=1")
    ahead, normal = seen
    assert ahead.titles == normal.titles == ["Breaking Bad", fixture("tmdb/tv_1396_season_2.json")["episodes"][2]["name"]]


# -- 32: the best pick, and the words of the download question ---------------------------------------------------------------

@pytest.mark.parametrize("name", ["Dune.1984.2160p.BluRay-GRP", "Dune.2021.HDCAM.2160p-GRP", "Dune.2021.2160p.1xBet-GRP"],
                         ids=["another year", "cinema recording", "spam"])
def test_a_doubtful_release_is_never_the_best_pick(name):
    def ready(release):
        c = Candidate("torrentio", release, file_name=release + ".mkv")
        c.quality = quality.of_candidate(c, ["Dune"], 2021)
        return c, precheck.READY
    doubtful, good = ready(name), ready("Dune.2021.720p.WEB-DL-GRP")
    rows, extras = sources.best_and_groups([doubtful, good], ranking.BEST, sources.ALL_TIERS)
    assert rows[0] is good and extras[0]["layout"] == "best" and doubtful in rows
    _, extras = sources.best_and_groups([doubtful], ranking.BEST, sources.ALL_TIERS)
    assert extras[0].get("layout") != "best"  # alone: no best pick, so Up next shows the list


def test_the_download_question_names_the_resolution_of_the_list():
    c = cand(resolution="2160p", file_name="Show.S01E01.1080p.UHD.BluRay.mkv", size_bytes=2_000_000_000)
    c.quality = quality.of_candidate(c, ["Show"])
    pack = Pack("Show.S01E01.1080p.UHD.BluRay.mkv", states=("downloading",))
    xbmcgui.yesno_answers.append(False)
    play.resolve_choice(Resolver(pack, store()), c, show_episode(), "Show")
    assert "1080p · 2.00 GB" in xbmcgui.yesno_calls[-1][1]


class LeftScreen:
    """The start screen (gui/start.py) of an owner who pressed Back while TorBox worked."""

    @contextlib.contextmanager
    def loading(self):
        yield
        raise start.CalledOff


def test_back_while_torbox_works_takes_away_what_was_added_for_it():
    pack = Pack("Show.S01E01.mkv")
    assert play.resolve_choice(Resolver(pack, store()), cand(), show_episode(), "Show", LeftScreen()) == play.BACK
    assert len(pack.deleted) == 1 and not xbmcgui.yesno_calls


def test_back_leaves_a_download_the_owner_said_yes_to():
    pack = Pack("Show.S01E01.mkv", states=("downloading",))
    resolver = Resolver(pack, store())
    with pytest.raises(NotReady):
        resolver.resolve(cand(), show_episode())
    resolver.download_wanted()
    resolver.leave()
    assert pack.deleted == []
    resolver.give_up(resolver.torrent_id)   # Back out of the file choice that follows: as before
    assert len(pack.deleted) == 1


# -- the finding-sources window ------------------------------------------------------------------------------------------------

def _leave(window):
    window.onAction(BACK)


def _way_out(way, monkeypatch, fake):
    """Set up one way out of the source list; returns the route's parameters."""
    from resources.lib.metadata.library import Library
    xbmcgui.modal_scripts.extend([_leave] * 6)
    if way in ("play", "auto", "back to the list"):
        play_it = (lambda w: w.onClick(601))
        xbmcgui.modal_scripts[:0] = [] if way == "auto" else [play_it]
        xbmcgui.select_answers.extend([0, -1])
        if way == "back to the list":
            fake.broken["/torrents/requestdl"] = 500
    elif way == "check fails":
        fake.broken["/torrents/checkcached"] = 500
    elif way == "key rejected":
        fake.broken["/torrents/checkcached"] = 403
    elif way == "tmdb fails":
        def fails(*a):
            raise errors.NetworkError("no answer")
        monkeypatch.setattr(Library, "title", fails)
    elif way == "crash before the list":
        monkeypatch.setattr(sources, "_report", lambda outcomes: 1 / 0)
    elif way == "crash in the list":
        monkeypatch.setattr(sources, "best_and_groups", lambda *a: 1 / 0)
    elif way == "crash while the list opens":
        monkeypatch.setattr(ui, "select_details", lambda *a, **k: 1 / 0)
    elif way == "cancelled":
        real = precheck.run

        def run(*a, **k):
            for w in xbmcgui.xml_dialogs:
                w.onAction(BACK)
            xbmcgui.DialogProgress.cancel_after_checks = 1
            return real(*a, **k)
        monkeypatch.setattr(precheck, "run", run)
    return MOVIE + ("&auto=1" if way == "auto" else "")


@pytest.mark.parametrize("look", [True, False], ids=["NovaFlix look", "Kodi look"])
@pytest.mark.parametrize("way", ["back", "play", "auto", "back to the list", "check fails", "key rejected", "tmdb fails",
                                 "no sources", "crash before the list", "crash in the list", "crash while the list opens",
                                 "cancelled"])
def test_the_finding_sources_window_closes_once_on_every_way_out(monkeypatch, way, look):
    from resources.lib.gui import dialogs
    monkeypatch.setattr(test_torbox, "FILE_NAME", MOVIE_FILE)
    xbmcaddon.settings["novaflix_look"] = look
    closed = []
    kind = dialogs._ProgressWindow if look else xbmcgui.DialogProgress
    real = kind.close
    monkeypatch.setattr(kind, "close", lambda self: (closed.append(self), real(self))[1])
    fake = FakeTorBox()
    Net(fake, [] if way == "no sources" else movie())
    watch_route(_way_out(way, monkeypatch, fake))
    opened = ([w for w in xbmcgui.xml_dialogs if w.xml_file == "novaflix-progress.xml"] if look
              else xbmcgui.progress_dialogs)
    assert len(opened) == (1 if look or way != "tmdb fails" else 0)
    assert closed == opened
    assert bool(xbmc.Player.played) == (way in ("play", "auto"))


def test_back_while_the_list_loads_leaves_it(monkeypatch):
    from resources.lib.gui import dialogs
    xbmcaddon.settings["novaflix_look"] = True
    real = dialogs._ProgressWindow.close

    def close(self):
        self.cancelled = True  # the press reached the finding-sources window, which was still in front
        real(self)
    monkeypatch.setattr(dialogs._ProgressWindow, "close", close)
    Net(FakeTorBox(), movie())
    watch_route(MOVIE)
    lists = [w for w in xbmcgui.xml_dialogs if w.xml_file == "novaflix-sources.xml"]
    assert len(lists) == 1 and lists[0].closed and not lists[0].controls and not xbmc.Player.played
