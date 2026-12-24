"""English-only release filter (Plan 3, Task 3) and the English / Polish source list tabs."""

import pytest

from helpers import fixture
from resources.lib.models import Candidate
from resources.lib.sources import language, torrentio


def cand(name, languages=(), file_name=None):
    return Candidate(origin="torrentio", release_name=name, file_name=file_name, info_hash="a" * 40,
                     languages=list(languages))


@pytest.mark.parametrize("name,languages,kept", [
    ("Breaking Bad / Сезон: 2 MVO (LostFilm) + Original", ["en", "ru"], True),  # Russian voice-over plus the original
    ("Breaking Bad Full 1080p PT-BR", ["pt"], False),
    ("Breaking.Bad.S02E03.1080p.WEB.h264-GRP", [], True),                     # no language evidence at all
    ("Breaking.Bad.S02E01-13.1080p.NF.WEB-DL.ITA-ENG.DDP5.1", [], True),
    ("Film.2021.1080p.ITA.AC3", [], False),
    ("Dune.2021.4K.MULTi.VFF.2160p.HDR.WEB", [], True),
    ("[SUB ITA] Show S01E01 1080p", [], True),                                 # subtitles say nothing about audio
    ("Breaking Bad (S02)(2009)(1080p)( EN 5.1+SPA 2.0)", [], True),
    ("Film.2021.PL.1080p.WEB-DL", [], False),
])
def test_english_only(name, languages, kept):
    assert language.allowed(cand(name, languages)) is kept


def test_polish_can_be_added_later():
    polish = cand("Film.2021.PL.1080p.WEB-DL")
    assert language.allowed(polish, ("en", "pl")) and not language.allowed(polish, ("en",))
    assert language.allowed(cand("Film 2021 Lektor PL 1080p"), ("en", "pl"))
    assert language.allowed(cand("x", ["pl"]), ("en", "pl"))


def test_file_name_counts_as_evidence():
    assert not language.allowed(cand("Show S01 1080p", file_name="Show.S01E03.ITA.mkv"))


def test_split_counts_hidden():
    kept, hidden = language.split([cand("A.1080p", []), cand("B PT-BR", ["pt"]), cand("C", ["en", "ru"])])
    assert [c.release_name for c in kept] == ["A.1080p", "C"] and hidden == 1


def test_recorded_breaking_bad_list():
    found = torrentio.parse_streams(fixture("torrentio/series_tt0903747_2_3.json"), 3, None, (2, 3), False)
    kept, hidden = language.split(found)
    assert kept and hidden
    assert all("en" in c.languages or not c.languages or language.MULTI in language.languages_of(c)
               or "en" in language.languages_of(c) for c in kept)
    assert not any(c.languages == ["pt"] for c in kept)


@pytest.mark.parametrize("name", ["Cast.Away.2000.1080p.BluRay.x264", "The.Italian.Job.2003.1080p.BluRay",
                                  "Spanish.Prisoner.1997.1080p"])
def test_language_words_in_titles_are_not_audio(name):
    # Words of the film's own title are never audio evidence.
    assert language.allowed(cand(name), title="The Italian Job" if "Italian" in name else
                            "The Spanish Prisoner" if "Spanish" in name else "Cast Away")


# -- review fixes ------------------------------------------------------------------------

def test_episode_name_words_are_not_audio():
    seinfeld = cand("Seinfeld.S02E11.1080p.WEB-DL", file_name="Seinfeld.S02E11.The.Chinese.Restaurant.1080p.WEB-DL.mkv")
    assert language.allowed(seinfeld, title=["Seinfeld", "The Chinese Restaurant"])
    friends = cand("Friends.S01E05.1080p", file_name="Friends.S01E05.The.One.with.the.East.German.Laundry.Detergent.mkv")
    assert language.allowed(friends, title=["Friends", "The One with the East German Laundry Detergent"])


@pytest.mark.parametrize("name", ["Movie.2021.1080p.WEB.H264-GER", "Movie.2021.1080p.WEB.x264-HUN",
                                  "Some.Movie.Spa.Weekend.2020.1080p", "Show.S01E02.Ita.Story.1080p"])
def test_group_tags_and_title_case_words_are_not_audio(name):
    assert language.allowed(cand(name))


# -- language tabs -----------------------------------------------------------------------

@pytest.mark.parametrize("name,languages,tabs", [
    ("Dune.2021.1080p.BluRay.x264-GRP", [], {"en"}),                          # no evidence: English
    ("Inception (2010) [PL] [BRRip] [XviD] [Lektor PL]", ["pl"], {"pl"}),
    ("Film.2021.PL.1080p.WEB-DL", [], {"pl"}),
    ("Film.2021.Dubbing.PL.Napisy.PL.1080p", [], {"pl"}),
    ("Oppenheimer.2023.Eng.Fre.Ger.Ita.Spa.Cze.Pol.2160p.BluRay.Remux-SGF", [], {"en", "pl"}),
    ("Film.2021.1080p.WEB-DL.Napisy.PL", [], {"en"}),                         # Polish subtitles only
    ("Film.2021.1080p.WEB-DL.PLSUBBED", [], {"en"}),
    ("Film.2021.1080p.ITA.AC3", [], set()),
    ("Dune.2021.4K.MULTi.VFF.2160p.HDR.WEB", [], {"en"}),                     # MULTi without Polish stated
    # VisionQuest, live 2026-10-20: an English-only WEB-DL whose flag line lists its subtitle tracks.
    ("VisionQuest S01E01 No Strings 2160p DSNP WEB-DL DDP5 1 Atmos DV HDR H 265-FLUX",
     ["en", "ja", "it", "pt", "es", "ko", "zh", "fr", "de", "nl", "pl", "cs", "hu", "tr"], {"en"}),
    ("VisionQuest.S01E01-E01.MULTi.2160p.DSNP.WEB-DL.DV.HDR.H.265.DDP5.1.Atmos-K83", ["en", "pl"], {"en", "pl"}),
    ("VisionQuest (2026) [S01E01-02] PLDUB.480p.DSNP.WEB-DL.H.264.DDP5.1-K83", [], {"pl"}),
])
def test_language_tabs(name, languages, tabs):
    c = cand(name, languages)
    assert {t for t in language.TABS if language.in_tab(c, t)} == tabs


def test_tabs_count_releases_in_no_tab():
    en, pl, both, ita = cand("A.1080p"), cand("B PL", ["pl"]), cand("C", ["en", "pl"]), cand("D.ITA")
    found, hidden = language.tabs([en, pl, both, ita])
    assert found == {"en": [en, both], "pl": [pl, both]} and hidden == 1


# -- more languages (Torrentio flags and words) ----------------------------------------------

def stream(name, flags):
    raw = {"streams": [{"infoHash": "a" * 40, "title": f"{name}\n👤 5 💾 2 GB ⚙️ 1337x\n{flags}"}]}
    return torrentio.parse_streams(raw, 1, None, None, True, ["Film"])[0]


def tabs_of(c, title="Film"):
    return {t for t in language.TABS if language.in_tab(c, t, title)}


@pytest.mark.parametrize("flag", "🇸🇪 🇩🇰 🇳🇴 🇫🇮 🇬🇷 🇷🇴 🇧🇬 🇹🇭 🇳🇱 🇻🇳 🇮🇩 🇮🇱 🇭🇷 🇷🇸 🇸🇰 🇸🇮 🇱🇹 🇱🇻 🇪🇪 🇸🇦 🇮🇷 🇲🇾 🇹🇼".split())
def test_flag_of_another_language_is_not_english(flag):
    assert tabs_of(stream("Film 2021 1080p WEB-DL", flag)) == set()
    assert tabs_of(stream("Film 2021 1080p WEB-DL", f"🇬🇧 / {flag}")) == {"en"}


@pytest.mark.parametrize("name", [
    "Film.2021.SWEDiSH.1080p.BluRay.x264", "Film.2021.DANiSH.1080p.WEB", "Film.2021.NORWEGiAN.1080p.WEB",
    "Film.2021.FiNNiSH.1080p",
    "Film.2021.GREEK.1080p.WEB-DL", "Film.2021.ROMANiAN.720p", "Film.2021.RoDubbed.720p", "Film 2021 BG AUDIO 1080p",
    "Film.2021.THAI.1080p.WEB-DL", "Film.2021.DUTCH.1080p.WEB-DL", "Film 2021 NL Gesproken 1080p",
    "Film.2021.VIETNAMESE.1080p",
    "Film.2021.iNDONESiAN.1080p", "Film.2021.HebDub.1080p", "Film.2021.CROATiAN.1080p", "Film.2021.SERBiAN.1080p",
    "Film.2021.SLOVAK.1080p", "Film 2021 CZ dabing 1080p", "Film.2021.SLOVENiAN.1080p", "Film.2021.LiTHUANiAN.1080p",
    "Film.2021.LATViAN.1080p", "Film.2021.ESTONiAN.1080p", "Film.2021.iTA.1080p.BluRay.x264", "Film 2021 1080p Lat",
    "Film 2021 1080p Türkçe Dublaj", "Film.2021.KOREAN.1080p.WEB", "Film 2021 Hindi Dubbed 1080p ESub"])
def test_words_of_other_languages(name):
    assert tabs_of(cand(name)) == set()


@pytest.mark.parametrize("name", [
    "Film 2021 1080p Dubbing Polski", "Film 2021 [1080p] [Polski dubbing]", "Film 2021 1080p Lektor",
    "Film.2021.POLSKi.LEKTOR.1080p",
    "Film.2021.PLDUB.1080p", "Film 2021 Dubbing PL 1080p", "Film.2021.POLiSH.1080p.WEB"])
def test_polish_dubbing_goes_to_the_polish_tab(name):
    assert tabs_of(cand(name)) == {"pl"}


@pytest.mark.parametrize("name,languages", [  # the flags come from the subtitles
    ("Film.2021.VOSTFR.1080p.WEB", ["fr"]), ("Film.2021.NORDiC.1080p.WEB.H264", ["sv", "da", "no", "fi"]),
    ("Film.2021.SWESUB.1080p.WEB", ["sv"]), ("Film.2021.DKSUBS.1080p", ["da"]), ("Film.2021.NL.SUBS.1080p", ["nl"]),
    ("Film.2021.1080p.BluRay.SUB.ITA.x264", ["it"]), ("Film.2021.1080p.BluRay.ENG.SUB.ITA.x264", ["en", "it"]),
    ("Film 2021 1080p Multi-Subtitles", []), ("Film.2021.1080p.WEB.Multi.Subtitles.ITA", ["it"]),
    ("Film 2021 Napisy PL 1080p", ["pl"]), ("Film 2021 Polskie napisy 1080p", ["pl"]),
    ("Film.2021.PLSUB.1080p", ["pl"])])
def test_subtitles_say_nothing_about_audio(name, languages):
    assert tabs_of(cand(name, languages)) == {"en"}


@pytest.mark.parametrize("name,languages,tabs", [
    ("Film.2021.SWEDiSH.NORDiC.1080p", ["sv", "da", "no", "fi"], set()),    # Swedish audio is stated
    ("Film.2021.KOREAN.1080p.EngSub", ["en", "ko"], set()),                 # English subtitles only
    ("Film 2021 1080p Eng Subs Hindi Dubbed", ["en", "hi"], set()),
    ("Film [BluRay 1080p][AC3 5.1 Castellano-English-Subs]", ["en", "es"], {"en"}),  # two audio languages and subtitles
    ("Фильм / Film [2021 WEB-DL 1080p] Dub + MVO + Sub (Rus)", ["ru"], set()),
    ("Фильм / Film [2021 WEB-DL 1080p] MVO + Original + Sub (Rus Eng)", ["en", "ru"], {"en"}),
    ("Film.2021.MULTi.VFF.1080p", ["fr"], {"en"}), ("Film.2021.MULTi.1080p", ["sv"], {"en"}),
    ("Film.2021.1080p.WEB-DL.ITA-ENG", [], {"en"}), ("Film.2021.1080p.WEB-DL.PL-ENG", [], {"en", "pl"}),
    ("Film.2021.1080p.WEB.x264-DUTCH", [], {"en"}), ("Film.2021.1080p.WEB-DL.x264-GRP", [], {"en"}),
])
def test_mixed_statements(name, languages, tabs):
    assert tabs_of(cand(name, languages)) == tabs


@pytest.mark.parametrize("name,title", [
    ("The.Danish.Girl.2015.1080p.BluRay", "The Danish Girl"),
    ("Swedish.Dicks.S01E02.1080p", ["Swedish Dicks", "Wounded"]),
    ("My.Big.Fat.Greek.Wedding.2002.1080p", "My Big Fat Greek Wedding"),
    ("Thai.Cave.Rescue.S01E01.1080p", "Thai Cave Rescue"),
    ("Dutch.1991.1080p", "Dutch"), ("The.Good.the.Bad.the.Weird.2008", "The Good, the Bad, the Weird"),
    ("Greek.S01E05.1080p", ["Greek"]), ("Polski.Film.2021.1080p", "Polski Film"),
    ("Kurdish & Finnish 2021 1080p", "Kurdish and Finnish")])
def test_new_language_words_in_titles_are_not_audio(name, title):
    assert tabs_of(cand(name), title) == {"en"}


@pytest.mark.parametrize("name,tabs", [
    ("Film 2021 z polskim dubbingiem 1080p", {"pl"}), ("Film 2021 z polskim lektorem", {"pl"}),
    ("Film 2021 wersja polska", {"pl"}),
    ("Film 2021 z polskimi napisami 1080p", {"en"}), ("Film 2021 z napisami PL", {"en"})])
def test_polish_sentences(name, tabs):
    assert tabs_of(cand(name)) == tabs
