"""Files in the owner's TorBox account are of the wanted title itself, never of a longer one that contains it."""

import pytest

from resources.lib import media
from resources.lib.models import Candidate
from resources.lib.sources import discovery, ranking, rdcloud


def show(title, year, seasons=(), **extra):
    return media.Title("tv", 1, title, year=year, imdb_id="tt1", seasons=[
        media.SeasonRef(number, air_date=f"{aired}-01-01") for number, aired in seasons], **extra)


def film(title, year, **extra):
    return media.Title("movie", 1, title, year=year, imdb_id="tt1", **extra)


class Account:
    """packs: (torrent name, [(path, GB)]). Counts the torrents looked into."""

    def __init__(self, *packs):
        self.packs, self.asked = packs, []

    def torrents(self, limit=100, offset=0):
        return [{"id": str(i), "status": "downloaded", "filename": name, "hash": "%040x" % (i + 1)}
                for i, (name, _) in enumerate(self.packs)][offset:offset + limit]

    def torrent_info(self, torrent_id):
        name, files = self.packs[int(torrent_id)]
        self.asked.append(name)
        return {"id": torrent_id, "filename": name, "hash": "%040x" % (int(torrent_id) + 1),
                "files": [{"id": n, "path": path, "bytes": int(gb * 1e9), "selected": 1}
                          for n, (path, gb) in enumerate(files)]}


def found(title, account, season=None, episode=None, name=None):
    outcome, candidates = discovery.from_rdcloud(discovery.for_title(title, season, episode, name), account)
    assert outcome == discovery.OK
    return candidates


def files(title, account, season=None, episode=None, name=None):
    return [c.file_name for c in found(title, account, season, episode, name)]


def single(name):
    return Account((name, [(name + ".mkv", 3)]))


SHOWS = {
    "House": show("House", 2004), "Lost": show("Lost", 2004), "Dexter": show("Dexter", 2006),
    "The Walking Dead": show("The Walking Dead", 2010), "Dark": show("Dark", 2017), "Power": show("Power", 2014),
    "You": show("You", 2018), "24": show("24", 2001), "1923": show("1923", 2022), "9-1-1": show("9-1-1", 2018),
    "Law & Order": show("Law & Order", 1990), "Pokémon": show("Pokémon", 1997), "FBI": show("FBI", 2018),
    "Grey's Anatomy": show("Grey's Anatomy", 2005), "Dark Matter": show("Dark Matter", 2015),
    "Marvel's Agents of S.H.I.E.L.D.": show("Marvel's Agents of S.H.I.E.L.D.", 2013), "Cosmos": show("Cosmos", 1980),
    "Breaking Bad": show("Breaking Bad", 2008), "The Office": show("The Office", 2005),
    "Planet Earth": show("Planet Earth", 2006), "Andor": show("Andor", 2022),
    "Money Heist": show("Money Heist", 2017, original_title="La casa de papel"),
}


@pytest.mark.parametrize("title,name", [
    ("House", "House.S01E05.1080p.WEB.H264-GRP"), ("House", "House.M.D.S01E05.720p.BluRay"),
    ("House", "House MD - 1x05"),
    ("House", "www.UIndex.org    -    House.S01E05.1080p.BluRay"),
    ("House", "[ www.Torrenting.com ] - House.S01E05.HDTV"),
    ("House", "[TorrentCouch.com].House.S01E05.720p"), ("House", "House (2004) - S01E05 - Damned If You Do"),
    ("House", "house_s01e05_720p"), ("House", "Dr.House.S01E05.Lektor.PL.1080p"),
    ("House", "House.2004.S01E05.GERMAN.DL"),
    ("Lost", "Lost.S01E05.White.Rabbit.1080p"), ("Dexter", "Dexter.UNCUT.S01E05.1080p"),
    ("The Walking Dead", "Walking.Dead.S01E05.720p"), ("The Walking Dead", "The.Walking.Dead.S01E05.EXTENDED"),
    ("Dark", "Dark.S01E05.GERMAN.1080p.NF.WEB-DL"), ("Dark", "Dark.MULTi.S01E05.1080p"),
    ("You", "You.S01E05.1080p.NF.WEB-DL"), ("24", "24.S01E05.720p"), ("24", "24 - S01E05 - 4-00 A.M. - 5-00 A.M."),
    ("1923", "1923.S01E05.1080p.WEB"), ("9-1-1", "9-1-1.S01E05"), ("9-1-1", "911.S01E05.720p"),
    ("Law & Order", "Law.and.Order.S01E05"), ("Law & Order", "Law & Order - S01E05"),
    ("Pokémon", "Pokemon.S01E05.1080p"),
    ("Grey's Anatomy", "Greys.Anatomy.S01E05"), ("Grey's Anatomy", "Grey’s Anatomy S01E05"),
    ("Marvel's Agents of S.H.I.E.L.D.", "Marvels.Agents.of.SHIELD.S01E05"),
    ("Marvel's Agents of S.H.I.E.L.D.", "Marvels.Agents.of.S.H.I.E.L.D.S01E05"),
    ("Dark Matter", "Dark.Matter.2015.S01E05"), ("The Office", "The.Office.US.S01E05.720p"),
    ("The Office", "The Office (US) (2005) - S01E05"), ("Money Heist", "La.Casa.de.Papel.S01E05.SPANISH"),
    ("Money Heist", "Money.Heist.Part.1.S01E05"), ("Planet Earth", "BBC.Planet.Earth.S01E05"),
    ("Andor", "Star.Wars.Andor.S01E05"),
    ("Breaking Bad", "Во все тяжкие | Breaking Bad | S01E05"),
])
def test_account_episode_found(title, name):
    assert files(SHOWS[title], single(name), 1, 5) == [name + ".mkv"]


@pytest.mark.parametrize("title,name", [
    ("House", "House.of.the.Dragon.S01E05.1080p.WEB.H264-X"), ("House", "House.of.Cards.S01E05"),
    ("House", "Full.House.S01E05"), ("House", "Lost.S01E05.House.of.the.Rising.Sun.1080p"),
    ("Lost", "Lost.in.Space.2018.S01E05.1080p.WEB"), ("Lost", "Lost.Girl.S01E05"),
    ("The Walking Dead", "Fear.the.Walking.Dead.S01E05.1080p.WEB"),
    ("The Walking Dead", "fear-the-walking-dead-s01e05"),
    ("The Walking Dead", "The.Walking.Dead.Daryl.Dixon.S01E05"), ("Dexter", "Dexter.Original.Sin.S01E05.1080p.WEB"),
    ("Dexter", "Dexter.New.Blood.S01E05"), ("Dark", "Dark.Matter.2024.S01E05.1080p.WEB"), ("Dark", "Dark.Web.S01E05"),
    ("Dark", "His.Dark.Materials.S01E05"), ("Power", "The.Lord.of.the.Rings.The.Rings.of.Power.S01E05.2160p.WEB"),
    ("Power", "Power.Book.II.Ghost.S01E05"), ("You", "You.Me.Her.S01E05"), ("You", "You're.the.Worst.S01E05"),
    ("24", "24.Legacy.S01E05"), ("9-1-1", "9-1-1.Lone.Star.S01E05"), ("Law & Order", "Law.and.Order.SVU.S01E05"),
    ("FBI", "FBI.International.S01E05"), ("Planet Earth", "Planet.Earth.II.S01E05"),
    ("Dark Matter", "Dark.Matter.2024.S01E05"),  # the show of the same name from another year
    ("Cosmos", "Cosmos.2014.S01E05"), ("The Office", "The.Office.2001.S01E05"),
])
def test_account_episode_of_another_show(title, name):
    assert files(SHOWS[title], single(name), 1, 5) == []


def test_right_torrent_stays_and_is_the_best_pick():
    # Before: House of the Dragon from the account was on top of the list, and Up next played it.
    wrong = found(SHOWS["House"], single("House.of.the.Dragon.S01E05.1080p.WEB"), 1, 5)
    right = Candidate("torrentio", "House.S01E05.1080p.BluRay-Y", info_hash="b" * 40)
    assert [c.release_name for c in ranking.build([right] + wrong, ranking.Filters(), False, titles=["House"]).shown] == [
        "House.S01E05.1080p.BluRay-Y"]


def test_season_year_in_a_shows_name():
    breaking_bad = show("Breaking Bad", 2008, seasons=[(1, 2008), (2, 2009), (3, 2010)])
    assert files(breaking_bad, single("Breaking.Bad.2010.S03E05"), 3, 5)
    assert not files(breaking_bad, single("Breaking.Bad.2010.S01E05"), 1, 5)
    assert files(breaking_bad, single("Breaking Bad (2008-2013) S03E05"), 3, 5)


# -- files in packs --------------------------------------------------------------------------

def test_files_without_a_title_go_by_folder_and_torrent():
    pack = ("Cosmos (1980) Complete", [("Cosmos (1980) Complete/Season 1/Episode 05.mkv", 1),
                                       ("Cosmos (1980) Complete/Season 2/Episode 05.mkv", 2)])
    assert files(SHOWS["Cosmos"], Account(pack), 1, 5) == ["Cosmos (1980) Complete/Season 1/Episode 05.mkv"]
    assert files(SHOWS["Cosmos"], Account(pack), 2, 5) == ["Cosmos (1980) Complete/Season 2/Episode 05.mkv"]
    # The season stands only in the torrent's name; short names of a scene group are fine.
    pack = ("Breaking.Bad.S02.1080p.BluRay-GRP", [("bb.105.mkv", 1), ("E05 - Breakage.mkv", 2),
    ("grp-bb.s02e06.mkv", 1)])
    assert files(SHOWS["Breaking Bad"], Account(pack), 1, 5) == []
    assert files(SHOWS["Breaking Bad"], Account(pack), 2, 5) == ["E05 - Breakage.mkv"]
    assert files(SHOWS["Breaking Bad"], Account(pack), 2, 6) == ["grp-bb.s02e06.mkv"]


def test_an_episode_title_with_the_shows_name_is_no_other_show():
    pack = ("House S02 1080p", [("House S02 1080p/S02E16 - House Divided.mkv", 1)])
    assert files(SHOWS["House"], Account(pack), 2, 16) == ["House S02 1080p/S02E16 - House Divided.mkv"]


def test_pack_of_several_shows():
    pack = ("Dexter + Dexter New Blood Complete", [("Dexter/Dexter.S01E05.mkv", 2),
    ("New Blood/Dexter.New.Blood.S01E05.mkv", 3),
                                                   ("Other/S01E05.mkv", 4)])
    assert files(SHOWS["Dexter"], Account(pack), 1, 5) == ["Dexter/Dexter.S01E05.mkv"]


def test_specials_in_the_account():
    who = show("Doctor Who", 2005, seasons=[(1, 2005), (0, 2005)])
    name = "Doctor.Who.2005.S00E04.Christmas.Special.The.Runaway.Bride.1080p"
    assert files(who, single(name), 0, 4) == [name + ".mkv"]
    pack = ("Doctor Who (2005) Complete", [("Specials/Doctor Who - 04.mkv", 1), ("Season 1/Doctor Who - 04.mkv", 1)])
    assert files(who, Account(pack), 0, 4) == ["Specials/Doctor Who - 04.mkv"]
    assert files(who, Account(pack), 1, 4) == ["Season 1/Doctor Who - 04.mkv"]


# -- which torrents are looked into ------------------------------------------------------------

def test_single_episode_torrents_do_not_use_up_the_limit():
    account = Account(*[(f"Show.Name.S{s:02d}E{n:02d}.1080p.WEB", [(f"Show.Name.S{s:02d}E{n:02d}.1080p.WEB.mkv", 1)])
                        for s in (1, 2) for n in range(1, 25)])
    assert files(show("Show Name", 2020), account, 2, 23) == ["Show.Name.S02E23.1080p.WEB.mkv"]
    assert account.asked == ["Show.Name.S02E23.1080p.WEB"]  # one request, not one for each of them


def test_the_episode_first_then_packs_and_never_more_than_the_limit():
    packs = [(f"Show Name S01 1080p v{n}", [("Show Name S01E05.mkv", 1)]) for n in range(20)]
    account = Account(*packs, ("Show.Name.S01E05.720p", [("Show.Name.S01E05.720p.mkv", 1)]))
    assert files(show("Show Name", 2020), account, 1, 5)[0] == "Show.Name.S01E05.720p.mkv"
    assert len(account.asked) == rdcloud.MAX_INSPECT


def test_half_a_season():
    pack = ("Breaking Bad Season 5 Part 2 1080p", [("Breaking.Bad.S05E09.mkv", 1), ("Breaking.Bad.S05E10.mkv", 1)])
    assert files(SHOWS["Breaking Bad"], Account(pack), 5, 9) == ["Breaking.Bad.S05E09.mkv"]


def test_other_seasons_are_not_looked_into():
    account = Account(*[(f"Friends S{s:02d} 1080p BluRay", [(f"Friends.S{s:02d}E05.mkv", 1)]) for s in range(1, 11)],
                      ("Friends S01-S10 Complete", [(f"Season {s}/Friends - {s}x05.avi", 1) for s in range(1, 11)]))
    assert files(show("Friends", 1994), account, 9, 5) == ["Friends.S09E05.mkv", "Season 9/Friends - 9x05.avi"]
    assert account.asked == ["Friends S09 1080p BluRay", "Friends S01-S10 Complete"]


# -- films ---------------------------------------------------------------------------------------

STAR_WARS, ALIEN = (10, "Star Wars Collection"), (8091, "Alien Collection")
FILMS = {
    "Wicked": film("Wicked", 2024), "The Hunger Games": film("The Hunger Games", 2012), "Dune": film("Dune", 2021),
    "Part II": film("Back to the Future Part II", 1989), "Back to the Future": film("Back to the Future", 1985),
    "The Matrix": film("The Matrix", 1999, collection=(2344, "The Matrix Collection")), "Fargo": film("Fargo", 1996),
    "Amélie": film("Amélie", 2001, original_title="Le Fabuleux Destin d'Amélie Poulain"), "Unknown": film("Unknown", 2011),
    "Aliens": film("Aliens", 1986, collection=ALIEN), "Star Wars": film("Star Wars", 1977, collection=STAR_WARS),
    "Empire": film("The Empire Strikes Back", 1980, collection=STAR_WARS), "Blade Runner": film("Blade Runner", 1982),
    "2012": film("2012", 2009), "John Wick 2": film("John Wick: Chapter 2", 2017), "It": film("It", 2017),
    "500": film("(500) Days of Summer", 2009), "Toy Story": film("Toy Story", 1995),
}


@pytest.mark.parametrize("title,name", [
    ("Wicked", "Wicked.2024.1080p.WEB-DL"), ("Wicked", "Wicked.Part.I.2024.2160p"),
    ("Dune", "Dune.Part.One.2021.2160p"),
    ("Dune", "[ Torrent911.com ] Dune.2021.4K.MULTi.VFF"), ("The Hunger Games", "The Hunger Games (2012) [1080p]"),
    ("Part II", "Back.to.the.Future.Part.II.1989.1080p"), ("Part II", "Back to the Future 2 (1989)"),
    ("The Matrix", "1999 - The Matrix"), ("The Matrix", "The.Matrix.1999.REMASTERED.1080p"),
    ("Amélie", "Amelie.2001.FRENCH.1080p"), ("Amélie", "Le Fabuleux Destin d'Amelie Poulain (2001)"),
    ("Aliens", "Aliens.1986.Special.Edition.1080p.BluRay"), ("Aliens", "Aliens.Special.Edition.1986.1080p"),
    ("Aliens", "Aliens (1986) + Extras (1080p BluRay x265 Silence)"),
    ("Star Wars", "Star.Wars.Episode.IV.A.New.Hope.1977"),
    ("Empire", "Star.Wars.Episode.V.The.Empire.Strikes.Back.1980"),
    ("Blade Runner", "Blade.Runner.1982.Final.Cut.2007"),
    ("2012", "2012.2009.1080p.BluRay"), ("John Wick 2", "John.Wick.2.2017"), ("500", "(500).Days.of.Summer.2009.1080p"),
])
def test_account_film_found(title, name):
    got = found(FILMS[title], single(name))
    assert [(c.file_name, c.match) for c in got] == [(name + ".mkv", "exact")]


@pytest.mark.parametrize("title,name", [
    ("Wicked", "Wicked.For.Good.2025.1080p.WEB-DL"), ("Wicked", "Wicked.Part.Two.2025.1080p"),
    ("The Hunger Games", "The.Hunger.Games.Catching.Fire.2013.1080p.BluRay"),
    ("Part II", "Back.to.the.Future.Part.III.1990.1080p.BluRay"),
    ("Back to the Future", "Back.to.the.Future.Part.II.1989"),
    ("Back to the Future", "Back to the Future 2"), ("Dune", "Dune.1984.1080p.BluRay"), ("Dune", "Dune.Part.Two.2024"),
    ("The Matrix", "The.Matrix.Resurrections.2021.1080p"), ("Fargo", "Fargo.S01E01.1080p"),
    ("Unknown", "A.Complete.Unknown.2024.1080p"), ("Aliens", "Cowboys.and.Aliens.2011"), ("Aliens", "Alien.1979.1080p"),
    ("Star Wars", "Star Wars Episode V The Empire Strikes Back"), ("Blade Runner", "Blade.Runner.2049.2017.1080p"),
    ("It", "It.Comes.at.Night.2017.1080p"), ("It", "It.1990.720p"), ("Toy Story", "Toy.Story.3.2010"),
])
def test_account_film_of_another_title_or_year(title, name):
    assert found(FILMS[title], single(name)) == []


def test_a_film_without_any_year_is_a_best_guess():
    assert [c.match for c in found(FILMS["Dune"], single("DUNE [4K UHDremux][2160p][HDR10]"))] == ["best_guess"]
    # The torrent's year counts for the file in it.
    assert found(FILMS["Dune"], Account(("Dune 1984 1080p", [("Dune 1984 1080p/Dune.mkv", 9)]))) == []
    assert [c.match for c in found(FILMS["Dune"], Account(("Dune 2021 1080p", [("Dune 2021 1080p/Dune.mkv", 9)])))] == ["exact"]


MATRIX_PACK = ("The Matrix Collection 1999-2021 1080p BluRay", [
    ("The.Matrix.1999.1080p.mkv", 8), ("The.Matrix.Reloaded.2003.1080p.mkv", 9),
    ("The.Matrix.Resurrections.2021.1080p.mkv", 12)])


def test_a_film_in_a_collection_goes_by_its_own_name():
    # Before: the biggest film of the pack, and the right torrent was dropped as its duplicate.
    got = found(FILMS["The Matrix"], Account(MATRIX_PACK))
    assert [c.file_name for c in got] == ["The.Matrix.1999.1080p.mkv"]
    right = Candidate("torrentio", MATRIX_PACK[0], info_hash=got[0].info_hash, file_name="The.Matrix.1999.1080p.mkv")
    other = Candidate("torrentio", MATRIX_PACK[0], info_hash=got[0].info_hash, file_name="The.Matrix.1999.2160p.mkv")
    assert [(c.origin, c.file_name) for c in ranking.dedupe([right, other] + got)] == [
        ("rdcloud", "The.Matrix.1999.1080p.mkv"), ("torrentio", "The.Matrix.1999.2160p.mkv")]


def test_a_film_that_cannot_be_told_in_a_collection_is_left_out():
    assert found(FILMS["The Matrix"], Account(("The Matrix Trilogy", [("disc1.mkv", 8), ("disc2.mkv", 20)]))) == []
    # no word says it is a pack: the files do
    assert found(FILMS["The Matrix"], Account(("The Matrix", [("m1.mkv", 8),
    ("The.Matrix.Reloaded.2003.mkv", 9)]))) == []
    in_folders = ("The Matrix Trilogy", [("The Matrix (1999)/movie.mkv", 8),
    ("The Matrix Reloaded (2003)/movie.mkv", 9)])
    assert files(FILMS["The Matrix"], Account(in_folders)) == ["The Matrix (1999)/movie.mkv"]


def test_a_pack_named_after_the_films_collection():
    pack = ("Alien Anthology 1979-1997 2160p", [("Alien.1979.mkv", 9), ("Aliens.1986.mkv", 8), ("Alien.3.1992.mkv", 7)])
    assert files(FILMS["Aliens"], Account(pack)) == ["Aliens.1986.mkv"]
    assert files(film("Alien³", 1992, collection=ALIEN), Account(pack)) == ["Alien.3.1992.mkv"]


def test_the_film_and_not_its_extras():
    pack = ("Dune.2021.2160p.UHD.BluRay-CEBRAY", [("cebray-dune.part.one.2021.2160p.mkv", 40),
    ("making of dune.mkv", 3),
                                                  ("Featurettes/Sandworms.mkv", 1), ("Sample/sample.mkv", 0.1)])
    assert files(FILMS["Dune"], Account(pack)) == ["cebray-dune.part.one.2021.2160p.mkv"]
    cuts = ("Blade Runner (1982)", [("Blade Runner (1982) Final Cut.mkv", 20),
    ("Blade Runner (1982) Workprint.mkv", 12),
                                    ("Blade Runner (1982) Trailer.mkv", 0.2), ("Blade Runner (1982) Interview.mkv", 1)])
    assert files(FILMS["Blade Runner"], Account(cuts)) == ["Blade Runner (1982) Final Cut.mkv",
    "Blade Runner (1982) Workprint.mkv"]


@pytest.mark.parametrize("name,countries,ours", [
    ("The.Office.UK.S01E01.DVDRip.XviD", ["US"], False), ("The.Office.US.S01E01.1080p.WEB-DL", ["US"], True),
    ("The.Office.S01E01.1080p.WEB-DL", ["US"], True), ("The.Office.UK.S01E01.DVDRip.XviD", ["GB"], True),
    ("The.Office.UK.S01E01.DVDRip.XviD", [], True)])   # an older saved title does not know its country
def test_a_country_tells_two_shows_of_one_name_apart(name, countries, ours):
    show = media.Title("tv", 1, "The Office", year=2005, countries=countries)
    torrents = [{"id": "1", "filename": name, "status": "downloaded"}]
    assert bool(rdcloud.matching_torrents(torrents, show, 1, None, (1, 1))) is ours


def test_the_film_is_found_in_a_pack_of_several():
    from resources.lib.debrid import resolver
    from resources.lib.models import Candidate
    from resources.lib.sources import discovery
    files = [{"id": n, "path": f"Pack/{name}", "bytes": size} for n, (name, size) in enumerate([
        ("The.Matrix.1999.1080p.mkv", 8), ("The.Matrix.Reloaded.2003.1080p.mkv", 9), ("The.Matrix.Resurrections.2021.mkv", 12)])]
    wanted = discovery.for_title(media.Title("movie", 603, "The Matrix", year=1999, imdb_id="tt1"))
    assert resolver.pick_file(files, Candidate("torrentio", "The Matrix Collection"), wanted) == 0
