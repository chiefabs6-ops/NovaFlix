"""Screen data for TV shows and movies (Plan 4, Task 3): TMDB lists, Continue Watching, My List,
genres, search, More like this and My TorBox."""

import copy

import pytest
import xbmcaddon

from helpers import FakeNet, fixture
from resources.lib import media
from resources.lib.gui import lists
from resources.lib.kodi import paths
from resources.lib.storage import searches
from resources.lib.storage.mylist import MyList
from resources.lib.storage.watching import WatchHistory

TOKEN = "eyJTESTTOKEN0000000000.eyJTESTPAYLOAD000000000.TESTSIGNATURE000000000"


@pytest.fixture(autouse=True)
def tmdb_key():
    xbmcaddon.settings["tmdb_token"] = TOKEN


def net():
    return (FakeNet().route("/3/genre/movie/list", fixture("tmdb/genre_movie.json"))
            .route("/3/genre/tv/list", fixture("tmdb/genre_tv.json"))
            .route("/3/trending/all/week", fixture("tmdb/trending_all_week.json"))
            .route("/3/movie/popular", fixture("tmdb/movie_popular.json"))
            .route("/3/tv/popular", fixture("tmdb/tv_popular.json"))
            .route("/3/movie/top_rated", fixture("tmdb/movie_top_rated.json"))
            .route("/3/tv/top_rated", fixture("tmdb/tv_top_rated.json"))
            .route("/3/tv/airing_today", fixture("tmdb/tv_airing_today.json"))
            .route("/3/discover/movie", fixture("tmdb/discover_movie_28.json"))
            .route("/3/search/multi", fixture("tmdb/search_multi_dune.json"))
            .route("/3/tv/1396/season/1", fixture("tmdb/tv_1396_season_1.json"))
            .route("/3/tv/1396/season/2", fixture("tmdb/tv_1396_season_2.json"))
            .route("/3/tv/1396", fixture("tmdb/tv_1396.json"))
            .route("/3/movie/438631", fixture("tmdb/movie_438631.json"))
            .route("/3/collection/", fixture("tmdb/collection.json")))


@pytest.mark.parametrize("key,path,kind", [("trending", "tmdb/trending_all_week.json", None),
                                           ("popular_movies", "tmdb/movie_popular.json", "movie"),
                                           ("popular_tv", "tmdb/tv_popular.json", "tv"),
                                           ("top_movies", "tmdb/movie_top_rated.json", "movie"),
                                           ("top_tv", "tmdb/tv_top_rated.json", "tv"),
                                           ("airing_today", "tmdb/tv_airing_today.json", "tv")])
def test_list_pages_hold_title_cards(key, path, kind):
    n = net()
    if kind:  # Popular / Top rated lists come from /discover, newest first
        n.routes.insert(0, (f"/3/discover/{kind}", None, fixture(path), 200))
    raw = fixture(path)
    page = lists.load(key)
    first = raw["results"][0]
    titles = [c for c in page.cards if c.action[0] == "title"]
    assert titles[0].action == ("title", kind or first["media_type"], first["id"])
    assert page.more == (raw["page"] < raw["total_pages"]) and page.titles[0].tmdb_id == first["id"]
    assert page.title


def test_home_row_caps_at_twenty_with_view_all(monkeypatch):
    from resources.lib.metadata.library import Library
    many = [media.Title(media_type="tv", tmdb_id=i, title=f"T{i}") for i in range(1, 31)]
    monkeypatch.setattr(Library, "browse", lambda self, name, filters, page=1: (many, True))
    row = lists.home_row("popular_tv")
    assert len(row.cards) == 21 and row.cards[-1].kind == "more" and row.cards[-1].action == ("grid", "popular_tv")


def test_genres_page_per_media_type():
    net()
    movie_genres = sorted(fixture("tmdb/genre_movie.json")["genres"], key=lambda g: g["name"])
    tv_genres = sorted(fixture("tmdb/genre_tv.json")["genres"], key=lambda g: g["name"])
    films, shows = lists.load("genres"), lists.load("genres:tv")
    assert len(films.cards) == len(movie_genres) and len(shows.cards) == len(tv_genres)
    assert films.cards[0].action == ("grid", f"genre:movie:{movie_genres[0]['id']}")
    assert shows.cards[0].action == ("grid", f"genre:tv:{tv_genres[0]['id']}")
    assert lists.load("genres:movie").cards[0].action == films.cards[0].action
    assert {c.kind for c in films.cards} == {"genre"}
    n = net()
    genre = lists.load("genre:movie:28")
    url = next(url for _, url, _ in n.calls if "/3/discover/movie" in url)
    assert "with_genres=28" in url and "sort_by=primary_release_date.desc" in url  # newest first
    assert genre.title == "Action · Movies" and genre.cards and genre.cards[0].action[0] == "title"


class _Shelf:
    def __init__(self, fail=()):
        self.fail = fail

    def by_genre(self, media_type, genre_id, page=1):
        if genre_id in self.fail:
            raise OSError("offline")
        return [media.Title(media_type=media_type, tmdb_id=1, title="No art"),
                media.Title(media_type=media_type, tmdb_id=2, title="Art", backdrop=f"b{genre_id}.jpg")], False


def test_genre_pictures_map_first_backdrop(monkeypatch):
    monkeypatch.setattr(lists, "_library", lambda: _Shelf())
    tiles = [lists.cards.Card(label="Action", kind="genre", action=("grid", "genre:movie:28")),
             lists.cards.Card(label="Drama", kind="genre", action=("grid", "genre:movie:18"))]
    assert lists.genre_pictures(tiles) == {0: "b28.jpg", 1: "b18.jpg"}


def test_genre_pictures_failure_keeps_tiles(monkeypatch):
    monkeypatch.setattr(lists, "_library", lambda: _Shelf(fail=(28,)))
    tiles = [lists.cards.Card(label="Action", kind="genre", action=("grid", "genre:movie:28")),
             lists.cards.Card(label="Drama", kind="genre", action=("grid", "genre:tv:18"))]
    assert lists.genre_pictures(tiles) == {1: "b18.jpg"}


def test_search_results_split_by_type_and_remember_text():
    net()
    films, shows = lists.search_results("dune")
    assert films and all(c.action[1] == "movie" for c in films) and all(c.action[1] == "tv" for c in shows)
    assert films[0].meta_line and searches.recent(paths.profile_dir()) == ["dune"]


def test_my_list_cards_and_empty_text():
    assert lists.load("mylist").empty and not lists.load("mylist").cards
    MyList(paths.profile_dir()).add(media.title_from(fixture("tmdb/tv_1396.json"), media.TV))
    assert lists.load("mylist").cards[0].action == ("title", "tv", 1396)


def _history(started=None, watched=None):
    h = WatchHistory(paths.profile_dir())
    h.remember_title(media.title_from(fixture("tmdb/tv_1396.json"), media.TV))
    if started:
        h.save_position("tv", 1396, *started, 600, 2800)
    if watched:
        h.save_position("tv", 1396, *watched, 2790, 2800)
    return h


def test_continue_started_episode_resumes():
    _history(started=(2, 3))
    FakeNet()  # local data only
    card = lists.load("continue:local").cards[0]
    assert card.action == ("watch", "tv", 1396, 2, 3, 600) and card.label2.startswith("Resume S2 E3")


def test_continue_watched_episode_offers_next_across_season():
    net()
    _history(watched=(1, 7))
    card = lists.load("continue").cards[0]
    assert card.action == ("watch", "tv", 1396, 2, 1, 0) and card.label2 == "S2 E1 · Checking..."
    assert (card.avail, card.check) == ("checking", ("tv", 1396, 2, 1))


def test_continue_local_without_saved_next_opens_title_page():
    _history(watched=(1, 7))
    FakeNet()  # any network call would raise
    card = lists.load("continue:local").cards[0]
    assert card.action == ("title", "tv", 1396)


def test_continue_caught_up_and_watched_movie_are_left_out():
    tv = copy.deepcopy(fixture("tmdb/tv_1396.json"))
    tv["seasons"] = [s for s in tv["seasons"] if s["season_number"] in (0, 1, 2)]
    FakeNet().route("/3/tv/1396/season/2", fixture("tmdb/tv_1396_season_2.json")).route("/3/tv/1396", tv)
    last = len(fixture("tmdb/tv_1396_season_2.json")["episodes"])
    _history(watched=(2, last))
    h = WatchHistory(paths.profile_dir())
    h.remember_title(media.title_from(fixture("tmdb/movie_438631.json"), media.MOVIE))
    h.save_position("movie", 438631, 0, 0, 9000, 9100)
    assert lists.load("continue").cards == []


def test_more_like_this_rows():
    net()
    dune = lists.more_like_this("movie", 438631)
    collection = fixture("tmdb/collection.json")
    assert [title for title, _ in dune.rows] == [f"{collection['name']}", "More like this"]
    assert dune.rows[0][1][0].action[0] == "title"
    bb = lists.more_like_this("tv", 1396)
    assert [title for title, _ in bb.rows] == ["More like this"] and bb.title == "Breaking Bad"


def test_missing_tmdb_key_raises():
    xbmcaddon.settings["tmdb_token"] = ""
    FakeNet()
    with pytest.raises(lists.TmdbKeyMissing):
        lists.load("trending")


def test_torbox_without_key_raises():
    xbmcaddon.settings["torbox_api_key"] = ""
    with pytest.raises(lists.ServiceMissing):
        lists.load("torbox")



# -- availability (availability plan, Task 3) ------------------------------------------------------------

def test_continue_started_episode_is_available_at_once():
    _history(started=(2, 3))
    FakeNet()
    assert lists.load("continue:local").cards[0].avail == "available"


def test_continue_running_show_shows_next_air_date():
    import datetime
    # the recorded next air date has passed by now: move it (and that episode in the season) a week ahead
    raw = copy.deepcopy(fixture("tmdb/tv_456.json"))
    last, nxt = raw["last_episode_to_air"], raw["next_episode_to_air"]
    soon = (datetime.date.today() + datetime.timedelta(days=7)).isoformat()
    nxt["air_date"] = soon
    season = copy.deepcopy(fixture(f"tmdb/tv_456_season_{last['season_number']}.json"))
    for ep in season["episodes"]:
        if (ep.get("season_number"), ep["episode_number"]) == (nxt["season_number"], nxt["episode_number"]) or (
                ep.get("air_date") or "") > last.get("air_date", ""):
            ep["air_date"] = soon
    FakeNet().route(f"/3/tv/456/season/{last['season_number']}", season).route("/3/tv/456", raw)
    h = WatchHistory(paths.profile_dir())
    h.remember_title(media.title_from(raw, media.TV))
    h.save_position("tv", 456, last["season_number"], last["episode_number"], 1300, 1320)
    card = lists.load("continue").cards[0]
    assert card.avail == "upcoming" and card.action == ("title", "tv", 456)
    assert card.label2.startswith(f"S{nxt['season_number']} E{nxt['episode_number']} · Airs ")


def test_continue_uses_saved_availability(monkeypatch):
    from resources.lib.sources import availability as av
    monkeypatch.setattr(av, "cached", lambda m, i, s, e, directory=None: av.Availability(av.AVAILABLE))
    net()
    _history(watched=(1, 7))
    card = lists.load("continue").cards[0]
    assert card.avail == "available" and card.label2 == "S2 E1 · Available"


def chip_rows(page):
    return [(c.label, c.label2, c.state) for c in page.chips]


def test_browse_page_has_chips_not_a_tile():
    n = net()
    page = lists.load("popular_movies")
    assert all(c.action[0] != "filter" for c in page.cards) and page.cards[0].action[0] == "title"
    assert chip_rows(page) == [("Sort", "Newest first", "default"), ("Genre", "Any", "default"),
                               ("Year", "Any", "default"), ("Rating", "Any", "default")]
    assert [c.action for c in page.chips][0] == ("chip", "popular_movies", "", "sort")
    url = next(url for _, url, _ in n.calls if "/3/discover/movie" in url)
    assert "sort_by=primary_release_date.desc" in url and "primary_release_date.lte=" in url  # newest released first
    assert page.title == "Popular movies"
    assert lists.load("popular_movies", 2).chips == []  # first page only


def test_chips_show_the_choices_made_and_reset():
    n = net()
    page = lists.load("popular_movies:sort=popular;genre=28;year=2020s;rating=7")
    url = next(url for _, url, _ in n.calls if "/3/discover/movie" in url)
    for part in ("sort_by=popularity.desc", "with_genres=28", "primary_release_date.gte=2020-01-01",
                 "vote_average.gte=7"):
        assert part in url
    assert page.title == "Popular movies"
    assert chip_rows(page) == [("Sort", "Most popular", "set"), ("Genre", "Action", "set"), ("Year", "2020s", "set"),
                               ("Rating", "Rated 7+", "set"), ("Reset", "", "reset")]
    assert page.chips[-1].action == ("chip", "popular_movies", "sort=popular;genre=28;year=2020s;rating=7", "reset")


def test_chip_size_class():
    assert [lists.chip_size(label, value) for label, value in
            (("Year", "Any"), ("Genre", "Comedy"), ("Sort", "Newest first"), ("Genre", "Science Fiction"),
             ("Reset", ""))] == ["s", "m", "l", "xl", "s"]


def test_grid_cards_carry_one_line_details():
    net()
    card = lists.load("popular_movies").cards[0]
    assert card.meta_line.startswith("★ ") or card.meta_line[:4].isdigit()


def test_home_rows_have_no_filter_tile():
    net()
    assert all(c.action[0] != "filter" for c in lists.home_row("popular_movies").cards)


def test_genre_pictures_do_not_repeat(monkeypatch):
    class Same:
        def by_genre(self, media_type, genre_id, page=1):
            return [media.Title(media_type=media_type, tmdb_id=1, title="A", backdrop="same.jpg"),
                    media.Title(media_type=media_type, tmdb_id=2, title="B", backdrop=f"b{genre_id}.jpg")], False
    monkeypatch.setattr(lists, "_library", lambda: Same())
    tiles = [lists.cards.Card(label=n, kind="genre", action=("grid", f"genre:movie:{i}")) for i, n in ((28, "A"), (12, "B"))]
    assert lists.genre_pictures(tiles) == {0: "same.jpg", 1: "b12.jpg"}


def test_my_list_cards_carry_the_title_details(monkeypatch):
    MyList(paths.profile_dir()).add(media.Title(media_type="movie", tmdb_id=1, title="A", poster="p1.jpg"))
    MyList(paths.profile_dir()).add(media.Title(media_type="movie", tmdb_id=2, title="B", poster="p2.jpg"))

    class Shelf:
        has_token = True

        def title(self, media_type, tmdb_id):
            if tmdb_id == 2:
                raise OSError("offline")
            return media.Title(media_type=media_type, tmdb_id=tmdb_id, title="A", poster="p1.jpg",
                               backdrop="b1.jpg", overview="Plot.", rating=7.5, genres=["Drama"])
    monkeypatch.setattr(lists, "_library", lambda: Shelf())
    cards = {c.label: c for c in lists.load("mylist").cards}
    assert cards["A"].wide == "b1.jpg" and cards["A"].plot == "Plot." and cards["A"].rating == "★ 7.5"
    assert cards["B"].poster == "p2.jpg" and cards["B"].wide is None  # offline: the saved card


# -- Visual ideas, Task 3: My List tabs and tags ---------------------------------------------------

def _shelf(monkeypatch, titles):
    """My List with these full titles saved (oldest first); details come from them, no network."""
    for t in titles:
        MyList(paths.profile_dir()).add(media.Title(media_type=t.media_type, tmdb_id=t.tmdb_id, title=t.title))
    by_key = {(t.media_type, t.tmdb_id): t for t in titles}

    class Shelf:
        has_token = True

        def title(self, media_type, tmdb_id):
            return by_key[(media_type, int(tmdb_id))]
    monkeypatch.setattr(lists, "_library", lambda: Shelf())


def _day(n):
    import datetime
    return (datetime.date.today() + datetime.timedelta(days=n)).isoformat()


def test_my_list_tabs_counts_and_filter(monkeypatch):
    titles = [media.Title(media_type="movie", tmdb_id=i, title=f"F{i}") for i in (1, 2)]
    titles += [media.Title(media_type="tv", tmdb_id=i, title=f"S{i}") for i in (3, 4, 5)]
    _shelf(monkeypatch, titles)
    page = lists.load("mylist")
    assert [(t.label, t.state) for t in page.tabs] == [("All · 5", "set"), ("Films · 2", "default"),
                                                      ("Shows · 3", "default")]
    assert [t.action for t in page.tabs] == [("swap", "mylist"), ("swap", "mylist:movie"), ("swap", "mylist:tv")]
    shows = lists.load("mylist:tv")
    assert {c.label for c in shows.cards} == {"S3", "S4", "S5"}
    assert [t.state for t in shows.tabs] == ["default", "default", "set"]


def test_my_list_new_episode_first_and_tagged(monkeypatch):
    film = media.Title(media_type="movie", tmdb_id=1, title="Film")
    soon = media.Title(media_type="tv", tmdb_id=2, title="Soon", next_air=(3, 1, _day(3)), last_aired=(2, 8, _day(-60)))
    fresh = media.Title(media_type="tv", tmdb_id=3, title="Fresh", last_aired=(2, 5, _day(-3)))
    seen = media.Title(media_type="tv", tmdb_id=4, title="Seen", last_aired=(1, 2, _day(-1)))
    _shelf(monkeypatch, [film, soon, fresh, seen])
    h = WatchHistory(paths.profile_dir())
    for t in (film, seen):
        h.remember_title(t)
    h.save_position("tv", 4, 1, 2, 2790, 2800)  # the new episode is already watched
    h.save_position("movie", 1, 0, 0, 600, 1000)
    cards = lists.load("mylist").cards
    assert cards[0].label == "Fresh" and (cards[0].tag, cards[0].news) == ("new", "New episode · S2 E5")
    by = {c.label: c for c in cards}
    assert by["Soon"].tag == "upcoming" and by["Soon"].tag_label == "Upcoming"
    assert by["Seen"].tag == "" and by["Film"].tag == ""
    assert by["Film"].progress == "60" and by["Fresh"].progress == "0"


# -- Visual ideas, Task 4: Continue Watching carries the peek's details ---------------------------

def test_continue_card_has_peek_details():
    net()
    _history(started=(1, 2))
    card = lists.load("continue").cards[0]
    raw = fixture("tmdb/tv_1396.json")
    assert card.plot and card.meta_line.startswith("★ ") and " · 5 seasons · " in card.meta_line
    assert card.backdrop.endswith(raw["backdrop_path"]) and card.tag == ""


def test_home_row_cards_take_saved_logos(monkeypatch):
    from resources.lib.metadata.library import Library
    many = [media.Title(media_type="tv", tmdb_id=i, title=f"T{i}") for i in (1, 2)]
    monkeypatch.setattr(Library, "browse", lambda self, name, filters, page=1: (many, False))
    monkeypatch.setattr(Library, "cached_title", lambda self, mt, i: media.Title(media_type=mt, tmdb_id=i, title="x",
                                                                                 logo="L1.png") if i == 1 else None)
    row = lists.home_row("popular_tv")
    assert [c.logo for c in row.cards] == ["L1.png", ""]



def test_home_continue_row_reads_only_what_it_shows(monkeypatch):
    """Review #5: Home's row stops after ROW_LIMIT + 1 titles; a bad title is left out, not the whole row."""
    rows = [dict(media_type="movie", tmdb_id=i, title=f"F{i}", poster=None, backdrop=None, year=None, season=0,
                 episode=0, position_s=10, duration_s=100, watched=False, updated_at=i) for i in range(1, 40)]
    monkeypatch.setattr(WatchHistory, "continue_watching", lambda self, limit=50: rows)
    asked = []

    def cached(self, mt, i):
        asked.append(i)
        if i == 2:
            raise ValueError("bad json")
        return None
    from resources.lib.metadata.library import Library
    monkeypatch.setattr(Library, "cached_title", cached)
    row = lists.home_row("continue:local")
    assert len(asked) <= lists.ROW_LIMIT + 2 and len(row.cards) == lists.ROW_LIMIT + 1  # 20 cards + View All


def test_continue_watching_offers_the_next_unwatched_episode(monkeypatch):
    from resources.lib.storage import watching
    clock = iter(float(n) for n in range(1, 100))
    monkeypatch.setattr(watching, "_clock", lambda: next(clock))
    net()
    h = WatchHistory(paths.profile_dir())
    h.remember_title(media.Title(media_type="tv", tmdb_id=1396, title="BB"))
    for e in (1, 2, 4, 5):
        h.save_position("tv", 1396, 1, e, 2700, 2800)
    h.mark("tv", 1396, 1, 3, True)  # the missed one, marked by hand
    assert lists.load("continue").cards[0].action[3:5] == (1, 6)


@pytest.mark.parametrize("broken", [RuntimeError("boom"), (200, b"<html>Log in to the Wi-Fi</html>")])
def test_one_broken_title_never_empties_continue_watching(broken):
    import json
    from resources.lib.net import http
    show = json.dumps(fixture("tmdb/tv_1396.json")).encode()

    def transport(method, url, *rest):
        if "/season/" not in url:
            return 200, {}, show
        if isinstance(broken, BaseException):
            raise broken
        return broken[0], {}, broken[1]

    http.set_transport(transport)
    h = WatchHistory(paths.profile_dir())
    h.remember_title(media.Title(media_type="tv", tmdb_id=1396, title="BB"))
    h.save_position("tv", 1396, 1, 1, 2700, 2800)
    h.remember_title(media.Title(media_type="movie", tmdb_id=5, title="Film"))
    h.save_position("movie", 5, 0, 0, 600, 9000)
    assert len(lists.load("continue").cards) == 2


def test_my_torbox_file_is_labelled_with_its_own_name(monkeypatch):
    class Client:
        def torrent_info(self, torrent_id):
            return {"id": 1, "filename": "Show.S01", "files": [
                {"id": 0, "selected": 1, "path": "/A very long release folder name/Show.S01E01.mkv"}]}

    monkeypatch.setattr(lists, "_client", Client)
    assert [c.label for c in lists.load("torbox:1").cards] == ["Show.S01E01.mkv"]


def test_a_saved_season_that_cannot_be_read_costs_only_its_air_date(monkeypatch):
    from resources.lib.metadata.library import Library

    def broken(self, title, season):
        raise TypeError("saved by a newer version")

    net()
    monkeypatch.setattr(Library, "cached_season_episodes", broken)
    h = WatchHistory(paths.profile_dir())
    h.remember_title(media.Title(media_type="tv", tmdb_id=1396, title="BB"))
    h.save_position("tv", 1396, 1, 1, 600, 2800)
    assert len(lists.load("continue").cards) == 1


def test_my_torbox_lists_the_whole_account(monkeypatch):
    class Client:
        name = "TorBox"

        def torrents(self, limit=100, offset=0):
            every = [{"id": str(n), "filename": f"Film {n}", "status": "downloaded"} for n in range(230)]
            return every[offset:offset + limit]
    monkeypatch.setattr(lists, "_client", lambda: Client())
    assert len(lists.load("torbox").cards) == 1 + 230   # "Add a magnet" first
