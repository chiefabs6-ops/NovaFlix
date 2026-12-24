"""Names of the owner's Polish files, and names with two titles, in the TorBox account: found, and never another title."""

import pytest

from resources.lib.sources import ranking, rdcloud
from test_account_files import Account, film, files, found, show, single

SHOWS = {
    "Ranczo": show("Ranczo", 2006), "Friends": show("Friends", 1994), "Breaking Bad": show("Breaking Bad", 2008),
    "Game of Thrones": show("Game of Thrones", 2011), "The Witcher": show("The Witcher", 2019), "CSI": show("CSI", 2000),
    "Na Wspólnej": show("Na Wspólnej", 2003), "Star Trek": show("Star Trek", 1966), "Law & Order": show("Law & Order", 1990),
    "The Walking Dead": show("The Walking Dead", 2010), "House": show("House", 2004), "Dexter": show("Dexter", 2006),
    "Chernobyl": show("Chernobyl", 2019), "Lost": show("Lost", 2004), "Lupin": show("Lupin", 2021), "Vegas": show("Vegas", 2012),
    "The Office": show("The Office", 2005, countries=["US"]), "Power": show("Power", 2014), "NCIS": show("NCIS", 2003),
    "Ojciec Mateusz": show("Father Matthew", 2008, original_title="Ojciec Mateusz"), "Loki": show("Loki", 2021),
    "Money Heist": show("Money Heist", 2017, original_title="La casa de papel"), "Spider-Man": show("Spider-Man", 1994),
}


@pytest.mark.parametrize("title,name", [("Ranczo", name) for name in (
    "Ranczo odc. 05", "Ranczo - odc 05", "Ranczo Odcinek 05", "Ranczo - Sezon 1 - Odc. 05 - Tytuł", "Ranczo (sezon 1) odc. 5",
    "Ranczo_Sezon_1_Odc_05", "Ranczo.Sezon.1.Odcinek.5.PL.DVDRip", "RANCZO.SERIA.1.ODC.05.PL.TVRip.XviD", "Ranczo ODC.5",
    "Ranczo 5. odcinek", "Ranczo [Serial TV] S01E05", "Serial Ranczo sezon 1 odc 5", "Ranczo S01E05 Goście z zaświatów")] + [
    ("Na Wspólnej", "Na Wspólnej odcinek 5"), ("Ojciec Mateusz", "Ojciec Mateusz odc. 5"),
    ("Breaking Bad", "Breaking Bad Napisy PL S01E05"), ("Breaking Bad", "Breaking Bad [Lektor PL] S01E05"),
    ("Breaking Bad", "Breaking Bad Dubbing PL S01E05"), ("Breaking Bad", "Breaking.Bad.Staffel.1.Folge.5.German"),
    ("Breaking Bad", "Breaking Bad Temporada 1 [HDTV][Cap.105]"),
    ("Breaking Bad", "Breaking Bad Saison 1 Épisode 5 VOSTFR"),
    # two titles
    ("The Witcher", "The Witcher (Wiedźmin) S01E05 PL"), ("The Witcher", "Wiedźmin (The Witcher) S01E05"),
    ("The Witcher", "Wiedźmin - The Witcher S01E05"),
    ("Game of Thrones", "Gra o tron / Game of Thrones | S01E05"),
    ("Game of Thrones", "Gra o tron (Game of Thrones) S01E05 PL"),
    ("Money Heist", "Money Heist (La casa de papel) S01E05"),
    ("Friends", "Przyjaciele - Friends (Sezon 1) odc. 5 Lektor PL"),
])
def test_polish_episode_found(title, name):
    assert [(c.file_name, c.match) for c in found(SHOWS[title], single(name), 1, 5)] == [(name + ".mkv", "exact")]


@pytest.mark.parametrize("title,name", [
    ("The Witcher", "Wiedzmin.The.Witcher.S01E05.PL.1080p"),
    ("Game of Thrones", "Gra.o.Tron.Game.of.Thrones.S01E05.PL"),
    ("Game of Thrones", "Juego de Tronos - Game of Thrones S01E05"),
    ("Chernobyl", "Chernobyl (Prypec) S01E05 Lektor PL"),
    ("Game of Thrones", "Game of Thrones - Gra o Tron S01E05 PL"), ("The Witcher", "The Witcher - Wiedźmin S01E05"),
    ("Friends", "Friends - Przyjaciele (Sezon 1) odc. 5 Lektor PL"),
    ("Star Trek", "Star Trek - Następne pokolenie S01E05"),  # really The Next Generation: never sure behind a dash
    ("Loki", "Marvels.Loki.S01E05"), ("Spider-Man", "Marvels.Spider-Man.S01E05")])
def test_most_likely_the_episode_is_a_best_guess(title, name):
    assert [c.match for c in found(SHOWS[title], single(name), 1, 5)] == ["best_guess"]


@pytest.mark.parametrize("title,name", [
    ("Ranczo", "Ranczo odc. 06"), ("Ranczo", "Ranczo Sezon 2 odc. 05"), ("Ranczo", "Ranczo.Wilkowyje.2007.PL"),
    ("Ranczo", "Ranczo Dolly S01E05"), ("Star Trek", "Star Trek - Discovery S01E05"),
    ("Star Trek", "Star Trek (Picard) S01E05"),
    ("Star Trek", "Star Trek - Strange New Worlds S01E05 Lektor PL"),
    ("Law & Order", "Law & Order - Special Victims Unit S01E05"),
    ("Law & Order", "Law & Order - Special Victims Unit S01E05 PL"), ("Law & Order", "Law & Order (SVU) S01E05 PL"),
    ("The Walking Dead", "The Walking Dead - Daryl Dixon S01E05"),
    ("The Walking Dead", "The Walking Dead - Daryl Dixon S01E05 PL"),
    ("The Walking Dead", "Fear.the.Walking.Dead.S01E05.PL"), ("CSI", "CSI - Miami S01E05"),
    ("CSI", "CSI - Miami S01E05 PL"),
    ("NCIS", "NCIS (Sydney) S01E05"), ("NCIS", "NCIS - Los Angeles S01E05 [Lektor PL]"),
    ("House", "Full.House.S01E05.PL"),
    ("House", "House of the Dragon - Ród smoka S01E05 PL"), ("Lost", "Zagubieni w kosmosie - Lost in Space S01E05 PL"),
    ("Power", "Power Book II - Ghost S01E05 PL"), ("Dexter", "Dexter - New Blood S01E05 Napisy PL"),
    ("Lupin", "Lupin.the.Third.S01E05"), ("Lupin", "Lupin the 3rd S01E05"),
    ("The Office", "The Office (Australia) S01E05"),
    ("The Office", "The Office (UK) S01E05 PL"), ("Money Heist", "Money Heist - Berlin S01E05 PL"),
])
def test_another_show_in_a_polish_or_two_title_name(title, name):
    assert files(SHOWS[title], single(name), 1, 5) == []


@pytest.mark.parametrize("title,torrent,path", [
    ("Ranczo", "Ranczo Sezon 1", "Ranczo Sezon 1/Ranczo odc. 05.avi"),
    ("Ranczo", "Ranczo Sezon 1", "Ranczo Sezon 1/05. Ranczo.avi"),
    ("Ranczo", "Ranczo Seria 1", "Ranczo Seria 1/Ranczo 05.avi"),
    ("Ranczo", "Ranczo cały sezon 1", "Ranczo/Ranczo S01E05.avi"),
    ("Ranczo", "Ranczo (serial)", "Ranczo/Ranczo S01E05.avi"),
    ("Ranczo", "Ranczo Sezon 1 odc 1-13", "Ranczo odc 05.avi"),
    ("Ranczo", "Ranczo wszystkie odcinki (1-13)", "Odcinek 5.avi"),
    ("Friends", "Friends sezony 1-10", "Sezon 01/Friends S01E05.mkv"),
    ("Friends", "Friends [Sezony 1-10] [Lektor PL]", "Sezon 01/Friends S01E05.mkv"),
    ("Friends", "Friends - wszystkie sezony (Lektor PL)", "Sezon 1/Friends odc 5.avi"),
    ("Friends", "Przyjaciele - Friends [Sezon 1]", "Przyjaciele - Friends [Sezon 1]/Przyjaciele odc. 05.avi"),
    ("Game of Thrones", "Gra o Tron - Game of Thrones S01-S08 [Lektor PL]", "Sezon 1/Gra o tron S01E05.mkv"),
    ("The Witcher", "Wiedźmin - The Witcher (2019) [Sezon 1] [Lektor PL]", "The Witcher S01E05.mkv"),
    ("Breaking Bad", "Breaking Bad [Napisy PL]", "Breaking Bad S01E05.mkv"),
    ("Breaking Bad", "Breaking Bad complete Serie Deutsch", "Staffel 1/Folge 5.mkv"),
])
def test_polish_packs(title, torrent, path):
    account = Account((torrent, [(path, 1), (path.replace("5", "6"), 1)]))
    assert files(SHOWS[title], account, 1, 5) == [path]


def test_an_episode_without_its_season_is_uncertain_in_a_later_season():
    pack = ("Ranczo komplet", [("Ranczo odc. 05.avi", 1)])
    assert [c.match for c in found(SHOWS["Ranczo"], Account(pack), 1, 5)] == ["exact"]
    assert [c.match for c in found(SHOWS["Ranczo"], Account(pack), 3, 5)] == ["best_guess"]


# -- films -------------------------------------------------------------------------------------

LOTR, PIRATES, FURIOUS = [(n, name + " Collection") for n, name in (
    (119, "The Lord of the Rings"), (295, "Pirates of the Caribbean"), (9485, "The Fast and the Furious"))]
FILMS = {
    "Dune": film("Dune", 2021), "Shawshank": film("The Shawshank Redemption", 1994), "Wicked": film("Wicked", 2024),
    "Cold War": film("Cold War", 2018, original_title="Zimna wojna"), "Kler": film("Clergy", 2018, original_title="Kler"),
    "Heat": film("Heat", 1995), "Die Hard 2": film("Die Hard 2", 1990), "Die Hard 3": film("Die Hard: With a Vengeance", 1995),
    "Ice Age 2": film("Ice Age: The Meltdown", 2006), "It": film("It", 2017), "Alien": film("Alien", 1979),
    "Kill Bill": film("Kill Bill: Vol. 1", 2003), "The Matrix": film("The Matrix", 1999), "Apollo 13": film("Apollo 13", 1995),
    "Force Awakens": film("Star Wars: The Force Awakens", 2015, collection=(10, "Star Wars Collection")),
}


@pytest.mark.parametrize("title,name", [
    ("Dune", "Dune - Diuna (2021) [1080p] [Dubbing PL]"), ("Dune", "Diuna - Dune (2021)"),
    ("Dune", "Diuna (Dune) 2021 PL"),
    ("Dune", "Diuna | Dune (2021) [Lektor PL]"),
    ("Shawshank", "Skazani na Shawshank - The Shawshank Redemption (1994)"),
    ("Shawshank", "The Shawshank Redemption (Skazani na Shawshank) 1994 Lektor PL"),
    ("Cold War", "Cold War (Zimna wojna) 2018"), ("Kler", "Kler 2018 film polski"),
    ("Heat", "Heat.1995.WERSJA.ROZSZERZONA.PL"),
    ("Heat", "Heat cały film lektor pl 1995"), ("Die Hard 2", "Die.Hard.2.Die.Harder.1990.1080p"),
    ("Die Hard 2", "Szklana pułapka 2 - Die Hard 2 (1990) Lektor PL"),
    ("Die Hard 3", "Die.Hard.3.With.a.Vengeance.1995"),
    ("Ice Age 2", "Ice.Age.2.The.Meltdown.2006"), ("Force Awakens", "Star.Wars.Episode.VII.The.Force.Awakens.2015"),
])
def test_film_with_two_titles_or_polish_words(title, name):
    assert [(c.file_name, c.match) for c in found(FILMS[title], single(name))] == [(name + ".mkv", "exact")]


@pytest.mark.parametrize("name", ["Diuna.Dune.2021.PLDUB.1080p", "Dune - Arrakis (2021)"])
def test_film_with_an_unknown_second_title_is_a_best_guess(name):
    assert [c.match for c in found(FILMS["Dune"], single(name))] == ["best_guess"]


@pytest.mark.parametrize("title,name", [
    ("Wicked", "Wicked - For Good (2025) PL"), ("Wicked", "Wicked - Na dobre (2025) Dubbing PL"),
    ("Dune", "Dune - Drifter (2020)"),
    ("Dune", "Diuna Część druga - Dune: Part Two (2024)"), ("Dune", "Dune - Diuna [Dubbing PL]"),
    ("It", "It.Comes.at.Night.2017.PL"),
    ("Alien", "Alien - Covenant (2017) PL"), ("Apollo 13", "Apollo.13.Survival.2024"),
    ("Die Hard 2", "Die.Hard.1988.PL"),
    ("The Matrix", "The Matrix - Reaktywacja (2003) PL"), ("Heat", "Heat Sezon 1 PL"),
])
def test_another_film_in_a_polish_or_two_title_name(title, name):
    assert found(FILMS[title], single(name)) == []


@pytest.mark.parametrize("wanted,torrent", [
    (film("The Lord of the Rings: The Two Towers", 2002, collection=LOTR), "The Lord of the Rings Trilogy (2001-2003) Extended"),
    (film("Pirates of the Caribbean: Dead Man's Chest", 2006, collection=PIRATES), "Pirates.of.the.Caribbean.Pentalogy.2003-2017"),
    (film("Back to the Future Part II", 1989, collection=(264, "Back to the Future Collection")), "Back to the Future Trilogy 1080p"),
    (film("Guardians of the Galaxy Vol. 2", 2017, collection=(1, "Guardians of the Galaxy Collection")), "Guardians of the Galaxy Trilogy"),
    (film("Fast Five", 2011, collection=FURIOUS), "The Fast and the Furious Collection 2001-2021"),
    (film("Dawn of the Planet of the Apes", 2014, collection=(2, "Planet of the Apes (Reboot) Collection")), "Planet of the Apes Collection"),
])
def test_collections_with_the_inside_their_name(wanted, torrent):
    pack = Account((torrent, [(f"{wanted.title.replace(':', '')} ({wanted.year}).mkv", 9), ("Another Film (2003).mkv", 12)]))
    assert files(wanted, pack) == [f"{wanted.title.replace(':', '')} ({wanted.year}).mkv"]


def test_two_volumes_in_one_torrent():
    pack = ("Kill Bill Vol 1 & 2", [("Kill Bill Vol.1.mkv", 8), ("Kill Bill Vol.2.mkv", 9)])
    assert files(FILMS["Kill Bill"], Account(pack)) == ["Kill Bill Vol.1.mkv"]


@pytest.mark.parametrize("one,two", [("Heat CD1.avi", "Heat CD2.avi"), ("CD 1.avi", "CD 2.avi"), ("gor-cd1.avi", "gor-cd2.avi")])
def test_a_film_on_two_discs(one, two):
    got = found(FILMS["Heat"], Account(("Heat (1995)", [(f"Heat (1995)/{two}", 0.8), (f"Heat (1995)/{one}", 0.7)])))
    assert {c.file_name for c in got} == {f"Heat (1995)/{one}", f"Heat (1995)/{two}"}
    assert ranking.build(got, ranking.Filters(), False, year=1995).shown[0].file_name == f"Heat (1995)/{one}"


def test_names_of_other_titles_are_told_apart_at_once():
    title = rdcloud._Title(SHOWS["Breaking Bad"], 1)
    title._read = None  # the slow look; 1000 torrents in an account are common
    assert title.said_by("Some.Other.Show.S01E05.1080p.WEB-DL.x264-GRP").kind == rdcloud.UNKNOWN
