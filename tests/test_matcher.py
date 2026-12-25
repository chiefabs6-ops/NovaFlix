"""Matcher table. Names follow styles seen in the Torrentio/Nyaa fixtures and
common fansub/scene conventions. Each row: name -> expected parsed fields."""

import pytest

from resources.lib.sources import matcher
from resources.lib.sources.matcher import matches, parse

# (name, expected subset of Release fields)
PARSE_CASES = [
    # --- fansub " - NN" ---------------------------------------------------------
    ("[SubsPlease] Sousou no Frieren - 03 (1080p) [EFCABB43].mkv",
     dict(group="SubsPlease", episode=3, resolution="1080p", season=None, is_batch=False)),
    ("[SubsPlease] Sousou no Frieren S2 - 08 (480p) [0369C951].mkv", dict(season=2, episode=8, resolution="480p")),
    ("[Erai-raws] Kusuriya no Hitorigoto - 24 [1080p][Multiple Subtitle][ABCDEF12].mkv",
     dict(group="Erai-raws", episode=24, resolution="1080p")),
    ("[Feibanyama] Frieren Beyond Journeys End - 03 [IQIYI WebRip 2160p HEVC OPUS Multi-Subs].mkv",
     dict(episode=3, resolution="2160p", codec="HEVC")),
    ("[Salieri] Frieren - Beyond Journey's End - 03 (1080p) (HDR) [Dual Audio].mkv",
     dict(group="Salieri", episode=3, audio="dual", resolution="1080p")),
    ("[ASW] One Piece - 1122 [1080p HEVC][ABCDEF12].mkv", dict(episode=1122, codec="HEVC")),
    ("[Judas] Shingeki no Kyojin - 75v2 [1080p][HEVC x265 10bit][Multi-Subs].mkv", dict(episode=75, version=2)),
    ("[SubsPlease] Dandadan - 12v2 (720p) [11223344].mkv", dict(episode=12, version=2, resolution="720p")),
    ("[Anime Time] Spy x Family - 07 [1080p][HEVC 10bit x265][AAC][Multi Sub].mkv", dict(episode=7)),
    ("[Group] Show Name - 001 [720p].mkv", dict(episode=1)),
    ("[Group] 86 - Eighty Six - 05 [1080p].mkv", dict(episode=5)),
    ("[Group] Mob Psycho 100 - 03 [1080p].mkv", dict(episode=3)),
    ("[Group] Re Zero - 2nd Season - 10 [1080p].mkv", dict(season=2, episode=10)),
    ("[Group] Show (2023) - 04 [1080p].mkv", dict(episode=4)),
    ("[Group] Show - 04 (BD 1080p HEVC FLAC) [ABCD1234].mkv", dict(episode=4, codec="HEVC")),
    ("[Yameii] Frieren: Beyond Journey's End - S02E05 [English Dub] [CR WEB-DL 720p H264 AAC] [03FD5663]",
     dict(season=2, episode=5, audio="dub", resolution="720p", codec="AVC")),
    # --- SxxEyy ---------------------------------------------------------------------
    ("Frieren - Beyond Journey's End - S01E03.mkv", dict(season=1, episode=3)),
    ("Season 1/Frieren Beyond Journey's End - S01E03 - Killing Magic.mkv", dict(season=1, episode=3)),
    ("S01E03-Killing Magic [EFCABB43].mkv", dict(season=1, episode=3)),
    ("Show.Name.S02E11.1080p.WEB-DL.x265-Rapta.mkv", dict(season=2, episode=11, codec="HEVC", group="Rapta")),
    ("Show Name S03 E07 1080p CR WEBRip Dual Audio 10bits x265-Rapta.mkv", dict(season=3, episode=7, audio="dual")),
    ("Show Name S1E9 720p.mkv", dict(season=1, episode=9, resolution="720p")),
    ("Show Name S01E09v2 1080p.mkv", dict(season=1, episode=9, version=2)),
    ("show_name_s01e04_1080p.mkv", dict(season=1, episode=4)),
    ("Show Name - S04E28 - Final [1080p] [Dual Audio].mkv", dict(season=4, episode=28, audio="dual")),
    # --- E / Ep / Episode -------------------------------------------------------------
    ("Frieren- Beyond Journey's End E3 Killing Magic 2160p B-Global WEB-DL x264 [Japanese] (AAC 2.0) MSubs_ToonsHub_.mkv",
     dict(episode=3, resolution="2160p", codec="AVC")),
    ("Show Name EP05 1080p.mkv", dict(episode=5)),
    ("Show Name Ep 12 [720p].mkv", dict(episode=12)),
    ("Show Name Episode 7 [1080p].mkv", dict(episode=7)),
    ("Show Name E10v2.mkv", dict(episode=10, version=2)),
    # --- batches ------------------------------------------------------------------------
    ("[ToonsHub] Frieren: Beyond Journey's End S01 E01-E14 2160p B-Global WEB-DL x264 (Multi-Subs) [Batch - Part 1]",
     dict(season=1, episode_range=(1, 14), is_batch=True)),
    ("[Group] Show - 01-12 [1080p] [Batch]", dict(episode_range=(1, 12), is_batch=True)),
    ("[Group] Show - 01 ~ 24 (BD 1080p)", dict(episode_range=(1, 24), is_batch=True)),
    ("[EMBER] Frieren: Beyond Journey`s End (2023) (Season 1) [BDRip] [1080p Dual Audio HEVC 10 bits DDP] (Sousou no Frieren) (Batch)",
     dict(episode=None, is_batch=True, audio="dual", codec="HEVC")),
    ("Frieren Beyond Journeys End S01 Season 1 1080p CR WEBRip Dual Audio 10bits x265-Rapta",
     dict(season=1, episode=None, is_batch=True, audio="dual")),
    ("[Group] Show Season 2 [1080p] (Complete)", dict(season=2, is_batch=True, episode=None)),
    ("[wham] Sousou no Frieren | Frieren: Beyond Journey's End - S01 (BD 1080p AV1 Opus AAC Dual Audio)",
     dict(season=1, is_batch=True, codec="AV1", audio="dual")),
    ("Show S02E01-E12 1080p WEB", dict(season=2, episode_range=(1, 12))),
    # --- extras ---------------------------------------------------------------------------
    ("[Group] Show - NCOP1 [1080p].mkv", dict(is_extra=True)),
    ("[Group] Show - NCED [1080p].mkv", dict(is_extra=True)),
    ("Extras/Show - Creditless Opening.mkv", dict(is_extra=True)),
    ("[Group] Show - PV1 [1080p].mkv", dict(is_extra=True)),
    ("[Group] Show - OVA [1080p].mkv", dict(is_extra=True)),
    ("[Group] Show - Special 02 [1080p].mkv", dict(is_extra=True)),
    ("[Group] Show - Menu 01.mkv", dict(is_extra=True)),
    # --- dub signals --------------------------------------------------------------------------
    ("[Group] Show - 05 [ENG DUB] [1080p].mkv", dict(episode=5, audio="dub")),
    ("[Group] Show - 05 (Dub) [1080p].mkv", dict(episode=5, audio="dub")),
    ("Show S01E05 1080p Dubbed WEB.mkv", dict(episode=5, audio="dub")),
    ("[Group] Show - 05 [Dual-Audio] [1080p].mkv", dict(episode=5, audio="dual")),
    ("[Group] Show - 05 [Multi-Audio] [1080p].mkv", dict(episode=5, audio=None)),
    ("[Group] Show - 05 [1080p] [Multi-Subs].mkv", dict(episode=5, audio=None)),
    ("[Group] Show - 05 (Subbed) [1080p].mkv", dict(episode=5, audio=None)),
    # --- resolution variants ------------------------------------------------------------
    ("[Group] Show - 05 [4K].mkv", dict(resolution="2160p")),
    ("[Group] Show - 05 [1920x1080].mkv", dict(episode=5)),
    ("[Group] Show - 05 [1080i].mkv", dict(resolution="1080p")),
    ("[Group] Show - 05.mkv", dict(resolution=None, codec=None)),
    # --- traps ---------------------------------------------------------------------------------
    ("[Group] Show (2024) [1080p].mkv", dict(episode=None)),
    ("[Group] Show 10bit [1080p].mkv", dict(episode=None)),
    ("[Group] Show [5.1] [1080p].mkv", dict(episode=None)),
    ("[Group] Steins;Gate 0 - 07 [1080p].mkv", dict(episode=7)),
    ("[Group] Show - 03 [ABCD1234].mkv", dict(episode=3)),
    ("Show 03.mkv", dict(episode=3)),
    ("Sousou no Frieren 03", dict(episode=3)),
]


@pytest.mark.parametrize("name,expected", PARSE_CASES, ids=[c[0][:60] for c in PARSE_CASES])
def test_parse(name, expected):
    rel = parse(name)
    for field, value in expected.items():
        assert getattr(rel, field) == value, f"{field}: {getattr(rel, field)!r} != {value!r}"


# (name, number, absolute, tvdb, expected)
MATCH_CASES = [
    ("[SubsPlease] Sousou no Frieren - 03 (1080p).mkv", 3, None, None, True),
    ("[SubsPlease] Sousou no Frieren - 04 (1080p).mkv", 3, None, None, False),
    ("[SubsPlease] Sousou no Frieren S2 - 08 (480p).mkv", 3, 3, (1, 3), False),
    ("[SubsPlease] Sousou no Frieren S2 - 08 (480p).mkv", 8, 36, (2, 8), True),
    ("Frieren - S01E03.mkv", 3, 3, (1, 3), True),
    ("Frieren - S01E03.mkv", 3, 31, (2, 3), False),     # season 2 entry must not take S1 files
    ("Frieren - S02E03.mkv", 3, 31, (2, 3), True),
    ("Show - 31 [1080p].mkv", 3, 31, (2, 3), True),      # absolute numbering
    ("Show - 03 [1080p].mkv", 3, 31, (2, 3), True),      # per-season numbering
    ("Show S02 - 03 [1080p].mkv", 3, 31, (2, 3), True),
    ("Show S01 - 31 [1080p].mkv", 3, 31, (2, 3), True),  # S1-labelled absolute release
    ("Show S01E14-E26 [1080p]", 3, 17, (1, 17), True),   # batch contains the episode
    ("Show S01E01-E14 [1080p]", 3, 17, (1, 17), False),
    ("Show S02E01-E12 [1080p]", 3, 31, (2, 3), True),
    ("Show S01E01-E12 [1080p]", 3, 31, (2, 3), False),
    ("[Group] Show - 01-12 [1080p]", 5, None, None, True),
    ("[Group] Show - 01-12 [1080p]", 13, None, None, False),
    ("[Group] Show - NCOP1 [1080p].mkv", 1, None, None, False),
    ("[Group] Show (Batch) [1080p]", 3, None, None, None),
    ("Frieren- Beyond Journey's End E3 Killing Magic 2160p.mkv", 3, None, None, True),
    ("Show S1E9 720p.mkv", 9, None, None, True),
    ("Show S1E9 720p.mkv", 9, None, (1, 9), True),
    ("[Group] Show - 12v2 [720p].mkv", 12, None, None, True),
    ("[ASW] One Piece - 1122 [1080p].mkv", 1122, None, None, True),
    ("[ASW] One Piece - 1122 [1080p].mkv", 122, None, None, False),
    ("Sousou no Frieren 03", 3, None, None, True),
    ("Movie Title (2023) [1080p].mkv", 1, None, None, None),
    # Live Frieren S1 lists (2026-10-11): other seasons must not match by number alone.
    ("[Yameii] Frieren - S02E05 [English Dub] [CR WEB-DL 1080p]", 5, 5, (1, 5), False),
    ("[Anime Time] Frieren - S02E10 [1080p][Dual-Audio] [Weekly]", 10, 10, (1, 10), False),
    ("[neoDESU] Frieren [Season 2] [BD 1080p AV1] [Dual Audio]", 5, 5, (1, 5), False),
    ("[Judas] Sousou no Frieren (Season 02) [1080p][Dual-Audio] (Batch)", 5, 5, (1, 5), False),
    ("[9volt] Sousou no Frieren - Season 2 (WEB 1080p) (Batch S02 S2)", 5, 5, (1, 5), False),
    ("[Group] Frieren S01 [BD 1080p] (Batch)", 5, 5, (1, 5), None),
]

# Audio language evidence (DEC-025): English only, never another language's dub.
AUDIO_CASES = [
    ("[Furretar] Sousou no Frieren (Season 1) (Mandarin Chinese + Cantonese Dub) (Matching Soft Subs)", None),
    ("[Anitsu] Sousou no Frieren S01 [BD 1080p x265 Opus] [DUAL JAP PT-BR] [SUB PT-BR ENG]", None),
    ("[Group] Show - 05 [Spanish Dub][1080p]", None),
    ("[Group] Show - 05 [Latino][Dual Audio][1080p]", None),
    ("[DiabloTripleA] Frieren [WEB 1080p HEVC AAC] [Dual Audio-EngSubs] (Batch)", "dual"),
    ("[Anime Time] Frieren (Season 01) [Dual Audio] [BD] [1080p][Eng Sub]", "dual"),
    ("[AUTISM] Frieren (BD Remux) [Dual-Audio, Multi-Audio, Multi-Sub] (English, Filipino, Francais)", "dual"),
    ("[Group] Show - 05 [English + Spanish Dub]", "dub"),
    ("[Yameii] Frieren - S01E05 [English Dub] [CR WEB-DL 1080p]", "dub"),
    ("Frieren.S01E05.DUBBED.1080p.WEB.H264-SKYANiME", "dub"),
]


@pytest.mark.parametrize("name,expected", AUDIO_CASES, ids=[c[0][:45] for c in AUDIO_CASES])
def test_audio_language(name, expected):
    assert parse(name).audio == expected


@pytest.mark.parametrize("name,number,absolute,tvdb,expected", MATCH_CASES, ids=[f"{c[0][:45]}#{c[1]}" for c in MATCH_CASES])
def test_matches(name, number, absolute, tvdb, expected):
    assert matches(parse(name), number, absolute, tvdb) is expected


def test_table_size():
    assert len(PARSE_CASES) + len(MATCH_CASES) >= 100 - 15  # plus provider tests below 100 total


# -- mainstream names (NovaFlix, Plan 3) -------------------------------------------------

def test_double_episode_file_matches_both():
    rel = matcher.parse("Show.Name.S01E01E02.1080p.WEB-DL.mkv")
    assert rel.season == 1 and rel.episode_range == (1, 2)
    assert matcher.matches(rel, 2, None, (1, 2)) is True and matcher.matches(rel, 3, None, (1, 3)) is False


@pytest.mark.parametrize("path", ["Sample/breaking.bad.s02e03.sample.mkv", "Breaking.Bad.S02E03.1080p-sample.mkv",
                                  "Breaking.Bad.S02E03.1080p.WEB/Sample/sample-bb.s02e03.mkv"])
def test_sample_is_extra(path):
    rel = matcher.parse(path)
    assert rel.is_extra and matcher.matches(rel, 3, None, (2, 3)) is False


def test_season_pack_name_is_batch():
    rel = matcher.parse("Breaking.Bad.S02.1080p.BluRay.x265-RARBG")
    assert (rel.season, rel.episode, rel.is_batch) == (2, None, True)


def test_complete_series_range_is_batch():
    rel = matcher.parse("Breaking Bad COMPLETE S01-S05 2160p WEB-DL")
    assert rel.is_batch and rel.episode is None and rel.season is None
    assert matcher.matches(rel, 3, None, (2, 3)) is None  # best guess: the file inside is chosen later


@pytest.mark.parametrize("name,titles", [("Ed.Wood.1994.1080p.BluRay.x264.mkv", ["Ed Wood"]),
                                         ("Trailer.Park.Boys.S01E01.720p.mkv", ["Trailer Park Boys"]),
                                         ("Extras.S01E02.1080p.mkv", ["Extras"]),
                                         ("Show.S01E05.The.Recap.1080p.mkv", ["Show", "The Recap"])])
def test_title_words_are_not_extras(name, titles):
    assert not matcher.parse(name, titles).is_extra and matcher.parse(name).is_extra


def test_pick_file_keeps_files_named_like_extras():
    from resources.lib import media
    from resources.lib.debrid import resolver
    from resources.lib.models import Candidate
    from resources.lib.sources import discovery
    title = media.Title(media_type="movie", tmdb_id=1, title="Ed Wood")
    files = [{"id": 1, "path": "/Ed.Wood.1994.1080p.BluRay.x264.mkv", "bytes": 9},
             {"id": 2, "path": "/Sample/ed.wood.sample.mkv", "bytes": 1}]
    picked = resolver.pick_file(files, Candidate(origin="torrentio", release_name="x"), discovery.for_title(title))
    assert picked == 1


def test_prologue_is_an_extra_unless_it_is_the_title():
    assert parse("The.Odyssey.Prologue.2025.IMAX.2D.4K.ProRes.4444.mov").is_extra
    assert not parse("Prologue.2026.1080p.WEB-DL.mkv", ["Prologue"]).is_extra


# -- episode numbers in mainstream names ----------------------------------------------------------

# (name, titles, season, episode, expected)
EPISODE_CASES = [
    # an episode title that starts with a number is not a range
    ("House - S04E03 - 97 Seconds.mkv", ["House", "97 Seconds"], 4, 3, True),
    ("House - S04E03 - 97 Seconds.mkv", ["House", "Games"], 4, 9, False),
    ("House.S04E03-97.Seconds.mkv", ["House", "Games"], 4, 9, False),
    ("Breaking Bad - S02E09 - 4 Days Out.mkv", ["Breaking Bad", "4 Days Out"], 2, 9, True),
    ("Breaking.Bad.S02E09-4.Days.Out.mkv", ["Breaking Bad"], 2, 9, True),
    ("24 - S01E13 - 12.00 P.M. - 1.00 P.M.mkv", ["24"], 1, 13, True),
    ("24.S01E01-12.00.AM.mkv", ["24"], 1, 3, False),
    ("24 - S01E05 - 4-00 A.M. - 5-00 A.M..mkv", ["24"], 1, 5, True),
    ("Battlestar Galactica (2004) - S01E01 - 33.mkv", ["Battlestar Galactica", "33"], 1, 1, True),
    ("Battlestar Galactica (2004) - S01E01 - 33 (1080p BluRay x265).mkv", ["Battlestar Galactica", "Water"], 1, 2, False),
    ("The X-Files - S03E10 - 731.mkv", ["The X-Files"], 3, 10, True),
    ("The Simpsons - S07E21 - 22 Short Films About Springfield.mkv", ["The Simpsons"], 7, 22, False),
    # several episodes in one file or pack, however they are written
    ("Show.S01E01-E03.1080p.mkv", ["Show"], 1, 2, True), ("Show.S01E01-03.1080p.mkv", ["Show"], 1, 2, True),
    ("Show S01E01 - E03.mkv", ["Show"], 1, 3, True), ("Show S01E01 – E03.mkv", ["Show"], 1, 3, True),
    ("Show.S01E01-E03.1080p.mkv", ["Show"], 1, 4, False), ("Show.S1E9-10.mkv", ["Show"], 1, 10, True),
    ("Show.S01E01.E02.1080p.mkv", ["Show"], 1, 2, True), ("Show.S01E01+E02.1080p.mkv", ["Show"], 1, 2, True),
    ("Show.S01E01-S01E02.1080p.mkv", ["Show"], 1, 2, True), ("Show.S01E01.S01E02.1080p.mkv", ["Show"], 1, 2, True),
    ("Show.S01E01E02E03.1080p.mkv", ["Show"], 1, 3, True), ("Show.S01E01-E02-E03.mkv", ["Show"], 1, 3, True),
    ("Show.S01E01E02E03.1080p.mkv", ["Show"], 1, 4, False), ("Show S01E01 & E02.mkv", ["Show"], 1, 2, True),
    ("Show.S02E01-13.1080p.NF.WEB-DL", ["Show"], 2, 12, True), ("Show.S01E01-S08E22.Complete", ["Show"], 3, 2, None),
    ("Show.S01E05-1080p.mkv", ["Show"], 1, 5, True),
    ("Show S01E05 1080p WEB-DL DDP5 1 H 265-NTb.mkv", ["Show"], 1, 5, True),
    # other spellings
    ("friends.1x02.720p.bluray.mkv", ["Friends"], 1, 2, True),
    ("Friends - [1x02] - The Sonogram.avi", ["Friends"], 1, 2, True),
    ("Friends - 1x02 - The One with the Sonogram.avi", ["Friends"], 1, 3, False),
    ("Friends 1x23-1x24.avi", ["Friends"], 1, 24, True), ("Show.DDP5.1x264.mkv", ["Show"], 1, 2, None),
    ("Breaking Bad s02ep3 720p brrip.mkv", ["Breaking Bad"], 2, 3, True), ("Show.S01.E05.mkv", ["Show"], 1, 5, True),
    ("Show [S01E05] Title [1080p].mkv", ["Show"], 1, 5, True), ("24 Season 3 Episode 5.mkv", ["24"], 3, 5, True),
    ("1923.S01E05.1080p.WEB.h264.mkv", ["1923"], 1, 5, True),
    ("9-1-1.S01E05.Point.of.Origin.mkv", ["9-1-1"], 1, 5, True),
    # the season folder counts
    ("Cosmos/Season 2/Episode 01.mkv", ["Cosmos"], 1, 1, False),
    ("Cosmos/Season 2/Episode 01.mkv", ["Cosmos"], 2, 1, True),
    ("Show/Sezon 2/Show - 05.mkv", ["Show"], 1, 5, False), ("Show S02 1080p/E05 - Title.mkv", ["Show"], 2, 5, True),
    ("Show S01-S05/Season_03/Show - 05.mkv", ["Show"], 3, 5, True),
    ("Show Season 1-5/Show - 05.mkv", ["Show"], 3, 5, True),
    ("Season 1/Show S02E05.mkv", ["Show"], 2, 5, True), ("The 100/Season 1/The 100 - 05.mkv", ["The 100"], 1, 5, True),
    # season 0, and "Special" in an episode's title
    ("Doctor.Who.2005.S00E04.Christmas.Special.The.Runaway.Bride.1080p.mkv", ["Doctor Who"], 0, 4, True),
    ("Sherlock.S00E01.Special.mkv", ["Sherlock"], 0, 1, True),
    ("Doctor Who Specials S00E04.mkv", ["Doctor Who"], 0, 4, True),
    ("Doctor Who/Specials/Doctor Who - 04.mkv", ["Doctor Who"], 0, 4, True),
    ("Doctor Who/Specials/Doctor Who - 04.mkv", ["Doctor Who"], 1, 4, False),
    ("Downton.Abbey.S02E09.Christmas.Special.1080p.BluRay.mkv", ["Downton Abbey"], 2, 9, True),
    # an episode's title is no extra, bonus material is
    ("The.Bear.S01E05.Preview.Night.1080p.mkv", ["The Bear"], 1, 5, True),
    ("Show.S01E05.The.Menu.mkv", ["Show"], 1, 5, True),
    ("Show.S01E01.Prologue.1080p.mkv", ["Show"], 1, 1, True),
    ("Show.S01E05.Free.Sample.mkv", ["Show", "Free Sample"], 1, 5, True),
    ("Show.S01E05.Trailer.1080p.WEB.mkv", ["Show"], 1, 5, False),
    ("Featurettes/Show S01E05 On Set.mkv", ["Show"], 1, 5, False),
]


@pytest.mark.parametrize("name,titles,season,episode,expected", EPISODE_CASES,
                         ids=[f"{c[0][:45]}#{c[2]}x{c[3]}" for c in EPISODE_CASES])
def test_episode_numbers(name, titles, season, episode, expected):
    assert matches(parse(name, titles), episode, None, (season, episode)) is expected


@pytest.mark.parametrize("name,expected", [
    ("Breaking.Bad.S01-S02-S03.1080p", None), ("Show S01 + S02 1080p", None), ("Show Seasons 1-5 Complete", None),
    ("Show Season 1 to 5", None), ("Show S01-05 1080p", None), ("Show S02 Season 2 1080p", 2),
    ("The Complete Series 1080p", None),
    ("Show 2 Temporada [1080p]", 2),
    ("Breaking Bad Season 5 Part 2 1080p", 5), ("Show Series 1-8", None), ("Show Season 1 Disc 3", 1),
    ("Show 4th Season", 4),
    ("Во все тяжкие / Breaking Bad / Сезон: 2 / Серии: 1-13", 2),
])
def test_season_of_a_pack(name, expected):
    rel = parse(name)
    assert rel.season == expected and rel.episode is None


@pytest.mark.parametrize("name,title", [
    ("Aliens.1986.Special.Edition.1080p.BluRay.x265-RARBG.mp4", "Aliens"),
    ("The.Abyss.1989.SPECIAL.EDITION.2160p.UHD.BluRay.x265-SURCODE.mkv", "The Abyss"),
    ("Terminator 2 Judgment Day (1991) Special Edition (1080p BluRay).mkv", "Terminator 2: Judgment Day"),
    ("The.Two.Towers.2002.Special.Extended.Edition.1080p.mkv", "The Two Towers"),
    ("Alien.1979.Special.Collectors.Edition.mkv", "Alien"),
    ("Alien.Special.2-Disc.Edition.mkv", "Alien"), ("Brazil.1985.Limited.Ed.1080p.mkv", "Brazil"),
    ("Aliens (1986) + Extras (1080p BluRay x265 Silence)", "Aliens"),
    ("Bo.Burnham.Inside.2021.Netflix.Special.1080p.mkv", "Inside"),
    ("Ghost.in.the.Shell.1995.1080p.x264-SP.mkv", "Ghost in the Shell"), ("Brazil.1985.1080p.x264-ED.mkv", "Brazil"),
    ("Extras/Extras.S01E02.mkv", "Extras"),
])
def test_editions_are_the_film(name, title):
    assert not parse(name, [title]).is_extra


@pytest.mark.parametrize("name", [
    "Aliens.1986.Trailer.1080p.mkv", "Aliens.1986.sample.mkv", "Aliens/Featurettes/Superior Firepower.mkv",
    "Aliens.1986.Featurette.mkv",
    "Aliens Deleted Scenes.mkv", "Aliens.Special.Edition.Trailer.mkv", "Aliens - Behind the Scenes.mkv",
    "Aliens - The Making of.mkv"])
def test_bonus_material_of_a_film(name):
    assert parse(name, ["Aliens"]).is_extra


@pytest.mark.parametrize("name,resolution,codec", [
    ("Dune.2021.1080p.UHD.BluRay.DDP7.1.x264-GRP.mkv", "1080p", "AVC"),
    ("Movie.4K.Remastered.1080p.BluRay", "1080p", None),
    ("Movie.2021.UHD.BluRay.HEVC", "2160p", "HEVC"), ("Movie [HBO Max 4K to 1080p HEVC]", "1080p", "HEVC"),
    ("Show S01E05 1080p AMZN WEB-DL DDP5 1 H 265-NTb.mkv", "1080p", "HEVC"),
    ("Show S01E05 720p WEB H 264-GRP.mkv", "720p", "AVC")])
def test_resolution_and_codec(name, resolution, codec):
    rel = parse(name)
    assert (rel.resolution, rel.codec) == (resolution, codec)


@pytest.mark.parametrize("title,name", [
    ("Law & Order", "Law.and.Order.S01E05"), ("Law & Order", "Law & Order S01E05"),
    ("Charlotte's Web", "Charlottes.Web.S01E05"),
    ("Charlotte's Web", "Charlotte’s Web S01E05"), ("Amélie", "Amelie S01E05"), ("Amelie", "Amélie S01E05"),
    ("S.W.A.T.", "SWAT.S01E05"), ("Dune: Part Two", "Dune: Part Two S01E05"),
    ("The Italian Job", "Italian.Job.S01E05")])
def test_titles_are_found_as_names_write_them(title, name):
    assert matcher.without_titles(name, title).strip(" .") == "S01E05"
    assert matcher.without_titles("Outlaw & Orderly S01E05", title) == "Outlaw & Orderly S01E05"


# -- season and episode numbers in other languages (Polish first: the owner's files) ----------------------

@pytest.mark.parametrize("name,season,episode", [
    ("Klan odc. 2021.avi", None, 2021), ("Ranczo odc. 05.avi", None, 5), ("Ranczo - odc 05 - Tytuł.avi", None, 5), ("Ranczo Odcinek 5.avi", None, 5),
    ("Ranczo.Sezon.1.Odcinek.5.PL.DVDRip.avi", 1, 5), ("Ranczo_Sezon_1_Odc_05.avi", 1, 5),
    ("Ranczo S01 odc 05.avi", 1, 5),
    ("Ranczo (S01 odc.05).avi", 1, 5), ("Ranczo [odc. 05].avi", None, 5), ("Ranczo s.1 odc.5.avi", 1, 5),
    ("Ranczo odcinek 5 sezon 1.avi", 1, 5), ("Ranczo 1 sezon 5 odcinek.avi", 1, 5), ("Ranczo Seria 1 - 05.avi", 1, 5),
    ("Ranczo Sezon 1/Ranczo odc. 05.avi", 1, 5), ("Ranczo/Seria 1/Odcinek 05.avi", 1, 5),
    ("24 sezon 3 odcinek 5.avi", 3, 5),
    ("Ranczo Sezon 1/05. Ranczo.avi", 1, 5), ("Sezon 2/14 - Tytuł.avi", 2, 14), ("Sezon 2/214 - Tytuł.avi", 2, 14),
    ("Sezon 1/05.avi", 1, 5), ("Season 4/97 Seconds.mkv", 4, None), ("Season 1/24 - Pilot.mkv", 1, None),
    ("Dark Staffel 2 Folge 5.mkv", 2, 5), ("Elite Temporada 3 Capítulo 5.mkv", 3, 5),
    ("Elite [HDTV][Cap.305].avi", 3, 5),
    ("Elite 2ª Temporada Capitulo 05.mkv", 2, 5), ("Lupin Saison 2 Épisode 5.mkv", 2, 5),
    ("Suburra Stagione 2 Puntata 5.mkv", 2, 5),
    ("Suburra Stagione 2 Episodio 5.mkv", 2, 5), ("Most 1. série 5. díl.avi", 1, 5),
    ("Most 1. série/Most díl 05.avi", 1, 5),
    ("Бригада 1 сезон 5 серия.avi", 1, 5), ("Сезон 1/Бригада Серия 05.avi", 1, 5),
    ("Show S02E03 - Episode 13.mkv", 2, 3), ("Ranczo S02E03 Odcinek 13.avi", 2, 3)])  # there it is the title
def test_written_out_numbers(name, season, episode):
    rel = parse(name, ["24"])
    assert (rel.season, rel.episode, rel.episode_range) == (season, episode, None)


@pytest.mark.parametrize("name,season,episodes", [
    ("Ranczo Sezon 1 odc 1-13", 1, (1, 13)), ("Ranczo Odc 5-6.avi", None, (5, 6)),
    ("Ranczo odcinki 1 - 13", None, (1, 13)),
    ("Show Season 5 (Episodes 9-16) 1080p", 5, (9, 16)), ("Elite [Cap.305_306].avi", 3, (5, 6)),
    ("Во все тяжкие / Breaking Bad / Сезон: 2 / Серии: 1-13 из 13", 2, (1, 13)), ("Show S05 (E09-E16)", 5, (9, 16)),
    ("Show 5x13_14.mkv", 5, (13, 14)), ("Show 5x13+14.avi", 5, (13, 14)), ("Show.S05E13_14_720p.mkv", 5, (13, 14)),
    ("Show S05E13&14.mkv", 5, (13, 14)), ("Show S05E13 and E14.mkv", 5, (13, 14)), ("Show.S05E1314.mkv", 5, (13, 14)),
    ("Ranczo sezony 1-10", None, None), ("Ranczo Seria 1-10", None, None), ("Ranczo cały sezon 1", 1, None),
    ("Ranczo Sezon 1 (13 odc.)", 1, None), ("Ranczo 10 sezonów", None, None), ("Show_S01E05_10bit.mkv", 1, None)])
def test_written_out_ranges(name, season, episodes):
    rel = parse(name)
    assert (rel.season, rel.episode_range) == (season, episodes)


def test_a_polish_trailer_is_an_extra():
    assert parse("Ranczo S01E05 zwiastun.avi").is_extra and not parse("Ranczo S01E05 Zwiastun burzy.avi").is_extra
