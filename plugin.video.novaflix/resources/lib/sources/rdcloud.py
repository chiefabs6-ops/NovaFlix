"""Movies and episodes already in the owner's TorBox account (DEC-003, path 1).

Lists /torrents, keeps downloaded torrents whose name is one of the wanted title's
names (not a longer title that contains it: "House" is not "House of the Dragon"),
then inspects at most MAX_INSPECT of them with /torrents/info/{id}, the ones that
can hold the episode or film first. A file counts when its own name, its folder or
the torrent says the title, and the year fits. Nothing here adds or deletes.
"""

import re
from dataclasses import dataclass, replace
from typing import Optional

from resources.lib.models import Candidate
from resources.lib.sources import matcher

MAX_INSPECT = 8

SAME, OTHER, UNKNOWN = "same", "other", "unknown"  # UNKNOWN: the name says nothing about the title

_YEAR = re.compile(r"(?:19[2-9]|20[0-4])\d")
_YEARS = re.compile(r"((?:19|20)\d\d)to((?:19|20)\d\d)")   # "1999-2021", as _words writes it
_EPISODE = re.compile(r"s\d{1,2}(?:ep?\d{1,4})*(?:v\d)?|\d{1,2}x\d{2,3}|ep?\d{1,4}(?:ep?\d{1,4})*|ep|episodes?|seasons?|"
                      r"sezony?|saisons?|staffeln?|stagion[ei]|temporadas?|сезоны?|odc(?:inek|inki)?|folgen?|серии")
_TAG = re.compile(matcher.TAG)
_ORDINARY = {"web", "cam", "dual", "sub", "hybrid"}  # technical words that titles use too: "Dark Web S01E05"
_ROMAN = {"ii": "2", "iii": "3", "iv": "4", "vi": "6", "vii": "7", "viii": "8", "ix": "9"}
_NUMBER_WORDS = {"i": "1", "v": "5", "x": "10", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
                 "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10"}
_PART = {"part", "pt", "vol", "volume", "chapter"}
_WRITTEN_OTHERWISE = _PART | set(_ROMAN) | set(_NUMBER_WORDS) | {"and", "the", "episode", "season"}
_NO_LETTERS = re.compile(r"[\W\d_]+")
# A pack of several films.
_COLLECTION = set("collection trilogy quadrilogy tetralogy pentalogy hexalogy duology dilogy anthology saga boxset pack "
                  "movies films filmography".split())
# Words around a title that do not make it another title: countries, editions, networks, languages. The name must
# still go on with an episode, a year or a technical word, or end: "Power Book II Ghost" is not "Power".
_PADDING = _COLLECTION | set(matcher.SUBTITLE_WORDS) | set(
    "us usa uk gb au aus nz ca can ie the complete completed full all entire tv mini miniseries series limited show "
    "original md to box set final last cd1 cd2 cd3 disc1 disc2 "
    "special extended ultimate unrated uncut uncensored remastered restored theatrical directors director collectors "
    "collector anniversary deluxe definitive criterion edition version cut open matte imax 3d sbs hsbs "
    "extras bonus features featurettes specials with incl including plus bbc itv hbo netflix amazon disney max "
    # Polish
    "serial seriale seria caly cala cale komplet kompletny kompletna wszystkie film filmy fabularny napisy lektor "
    "lektorem dubbing dubbingiem polski polska polskim z ai ivo wersja rozszerzona rezyserska kinowa oryginalna "
    # German, Spanish, French, Italian, Czech, Russian
    "serie komplett komplette deutsch untertitel completa completo subtitulos subtitulado vose integrale vostfr vff "
    "sottotitoli stagione titulky dabing kompletni полный сериал фильм".split())
_ORDINAL = re.compile(r"first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|\d{1,3}(?:st|nd|rd|th)")
_AFTER_ORDINAL = {"season", "series", "anniversary", "edition"}  # "The Complete Third Season", not "Lupin the Third"
# A country after a show's name tells two shows of one name apart: "The Office UK" is not the American one.
_COUNTRIES = {"us": "US", "usa": "US", "uk": "GB", "gb": "GB", "au": "AU", "aus": "AU", "nz": "NZ", "ca": "CA", "can": "CA",
              "ie": "IE"}
# In front of a title. "Dr. House" is what "House" is called in many countries.
_FRONT = set("complete bbc itv hbo netflix disney disneys dr marvel marvels serial film".split())
_MARVEL = {"marvel", "marvels"}  # "Marvels Loki", but "Marvels Spider-Man" is not the "Spider-Man" of 1994
# What says that a release is Polish, and what Polish titles look like without their accents ("Gra o tron").
_POLISH = re.compile(r"\b(?:pl(?:dub|sub)?|lektor|dubbing|napisy|polsk[aiu]\w*)\b", re.I)
_POLISH_LETTERS = re.compile("[ąćęłńóśźż]", re.I)
_POLISH_LOOK = re.compile(r"cz|sz|rz|dz|\b[iow]\b|\b(?:na|od|po|nie|sie|dla|ze)\b|(?:eni|ych|owie|osc|scy)\b")
_BESIDE = re.compile(r"(\s-\s|\s/\s|[|()\[\]])")   # what stands between two titles
_ELSEWHERE = set("australia australian canada canadian india indian ireland zealand america american british".split())
_SITE = re.compile(r"^\W*(?:www\.[\w-]+(?:\.[\w-]+)??\.[a-z]{2,6}|"
                   r"[\w-]+\.(?:com|org|net|info|to|me|ws|cc|tv|io|pl|eu|xyz|site))(?=[\s\])_-])[\W_]*", re.I)
_BRACKETS = re.compile(r"^\s*(?:\[[^\]]*\]|\([^)]*\)|\{[^}]*\}|【[^】]*】)[\s._-]*")
_INDEX = re.compile(r"^\s*(?:\(?\d{1,2}\)?(?:[.)]\s|\s?-\s)|0\d[\W_])[\W_]*")   # "01 - ", "2. ", "03.", in front of a film
_DISC = re.compile(r"\b(?:cd|dis[ck]|dvd)[ ._-]?\d\b", re.I)              # half a film: "Heat CD1.avi"
_SCENE_FILE = re.compile(r"[a-z0-9]{2,15}-[^\sA-Z]+")                       # "cebray-dune.part.one.2021": a group in front


def _words(text, numbers=False):
    """The name as plain words: "Grey's" -> greys, "Law & Order" -> law order, "Part Two" -> 2, "Rocky IV" -> rocky 4.
    numbers: "Sezon 1 odc. 05" -> s1 e05 (for shows; "Star Wars Episode 1" is a film)."""
    text = matcher.fold(text).replace("_", " ")
    text = (matcher.plain_numbers(text) if numbers else text).lower()
    text = re.sub(r"\bm[ .]d\b", "md", re.sub(r"(?<=\w)'(?=\w)", "", text))
    text = re.sub(r"\b([xh])[ .](26[45])\b|\b(cd|dis[ck])[ .-]?(\d)\b", r"\1\2\3\4", text)
    text = re.sub(r"\b((?:19|20)\d\d)\s?[-~]\s?((?:19|20)\d\d)\b", r"\1to\2", text)
    text = re.sub(r"\b(part|pt|vol|chapter)(\d{1,2})\b", r"\1 \2", text)
    out = []
    for word in re.findall(r"[^\W_]+", text):
        if word == "and":
            continue
        if out and out[-1] in _PART and (word.isdigit() or word in _ROMAN or word in _NUMBER_WORDS):
            out[-1] = str(int(_NUMBER_WORDS.get(word) or _ROMAN.get(word) or word))
        elif out and out[-1] == "episode" and word in _NUMBER_WORDS:
            out.append(_NUMBER_WORDS[word])  # "Star Wars Episode V"
        else:
            out.append(_ROMAN.get(word, word))
    return out


def _end_of(key, words, start=0):
    """Where the title ends when the words from `start` on are it, joined or not ("9-1-1" and "911"); else None."""
    joined = ""
    for i in range(start, len(words)):
        joined += words[i]
        if joined == key:
            return i + 1
        if not key.startswith(joined):
            return None
    return None


@dataclass(frozen=True)
class _Said:
    """What one name (of a torrent, a folder or a file) says about the title."""
    kind: str
    year: Optional[bool] = None   # its year fits or not; None: it states none
    pack: bool = False            # several films
    sure: bool = True             # False: it names another title too, most likely a translation


class _Title:
    """The wanted title, asked about names."""

    def __init__(self, show, season=None):
        self.is_movie, self.year = show.is_movie, show.year
        self.countries = set(getattr(show, "countries", None) or []) if not show.is_movie else set()
        self.keys, self.clues = [], []
        for title in (show.title, getattr(show, "original_title", None)):
            words = self._words(title or "")
            if words:  # a name without the longest word of a title is not of it: most of an account
                letters = re.findall(r"[^\W\d_]+", matcher.fold(title).lower())
                self.clues.append(max((w for w in letters if w not in _WRITTEN_OTHERWISE), key=len, default=""))
            self.keys.append("".join(words))
            if len(words) > 1 and words[0] in ("the", "a", "an"):
                self.keys.append("".join(words[1:]))  # release names often drop the article
        self.keys = [k for k in dict.fromkeys(self.keys) if k]
        collection = (getattr(show, "collection", None) or (None, None))[1] if show.is_movie else None
        # "The Lord of the Rings Collection" -> lord of rings
        self.collection = [w for w in _words(re.sub(r"\(.*?\)", " ", collection or ""))
                           if w not in _COLLECTION and w != "the"]
        self.last_year = self._last_year(show, season)
        self._known = {}

    def _words(self, text):
        return _words(text, numbers=not self.is_movie)

    @staticmethod
    def _last_year(show, season):
        """The latest year a release of this season can carry; None: unknown."""
        years = {s.number: int(s.air_date[:4]) for s in getattr(show, "seasons", None) or [] if s.air_date and s.number}
        if season and season in years:
            return years[season]
        return show.year if season == 1 else max(years.values(), default=None)

    def _has_a_clue(self, name):
        letters = _NO_LETTERS.sub("", matcher.fold(name).lower())
        return any(clue in letters for clue in self.clues)

    def said_by(self, name):
        if name not in self._known:
            self._known[name] = self._ask(matcher.without_extension(name))
        return self._known[name]

    def _ask(self, name):
        if not self._has_a_clue(name):
            return _Said(UNKNOWN)
        said = [self._read(*reading) for reading in self._readings(name)]
        if any(answer.kind == OTHER for answer in said):
            said.append(self._beside(self._front(name)))
        for kind in (SAME, OTHER):
            for answer in said:
                if answer.kind == kind:
                    return _Said(UNKNOWN) if kind == OTHER and _SCENE_FILE.fullmatch(name) else answer
        return _Said(UNKNOWN)

    @staticmethod
    def _front(name):
        """The name without a site or group in front."""
        for pattern in (_SITE, _BRACKETS, _SITE):
            name = pattern.sub("", name)
        return name

    def _readings(self, name):
        """(words, words of the parts after them, the year must be the film's own) for each way to read the name:
        without a site or group in front, and each title of "Дюна / Dune" or "Amelie AKA ..."."""
        texts, front = [name], self._front(name)
        texts += [front] if front != name else []
        texts += [t for t in [_INDEX.sub("", front)] if t != front]
        for text in texts:
            parts = re.split(r"\s/\s|\||\baka\b", text, flags=re.I)
            for i, part in enumerate(parts):
                yield self._words(part), self._words(" ".join(parts[i + 1:])), False
        if self.is_movie:
            for m in re.finditer(r"\s-\s", front):  # "James Bond 23 - Skyfall (2012)"
                yield self._words(front[m.end():]), [], True
            words = self._words(front)  # "Die Hard 3 With a Vengeance 1995", "Star Wars Episode VII The Force Awakens"
            plain = [w for i, w in enumerate(words) if not i or not (w == "episode" or (w.isdigit() and len(w) < 3))]
            if plain != words:
                yield plain, [], True

    def _starts(self, words):
        """(where the title may start, the year must be the film's own, that is certain)."""
        yield 0, False, True
        if words[:2] == ["star", "wars"]:
            yield 2, False, True  # "Star Wars Andor"
        front = 0
        while front < len(words) and (words[front] in _FRONT or words[front] == "the"):
            front += 1
            if words[front - 1] != "the":
                yield front, False, not _MARVEL & set(words[:front])
        if self.is_movie and words:
            if _YEAR.fullmatch(words[0]):
                yield 1, False, True  # "1999 - The Matrix"
            # "Star Wars Episode V The Empire Strikes Back": the name of its collection is in front
            front = 0
            while self.collection and front < len(words) and (
                    words[front] in self.collection or words[front] in ("the", "episode") or words[front].isdigit()):
                front += 1
                yield front, True, True

    def _read(self, words, later, own_year):
        found = False
        for start, own, sure in self._starts(words):
            for key in self.keys:
                end = _end_of(key, words, start)
                if end is not None:
                    found = True
                    said = self._after(words[end:], words[:start] + later, own or own_year, key)
                    if said.kind == SAME:
                        return said if sure else replace(said, sure=False)
        stop = self._stop(words)
        inside = any(_end_of(key, words[:stop], i) is not None for key in self.keys for i in range(stop))
        return _Said(OTHER if found or inside else UNKNOWN)

    @staticmethod
    def _stop(words):
        """The title belongs before the first number, year or technical word: "S01E05 - House Divided" states none."""
        return next((i for i, w in enumerate(words) if _EPISODE.fullmatch(w) or (
            i and (_YEAR.fullmatch(w) or _YEARS.fullmatch(w) or _TAG.fullmatch(w)))), len(words))

    def _beside(self, name):
        """The title next to its name in another language: "Diuna - Dune (2021)", "The Witcher (Wiedźmin) S01",
        "Gra o tron - Game of Thrones S01". The year of a film must be its own."""
        marked = bool(_POLISH.search(name))
        for key, text, other, place, rest in self._two_titles(name):
            original = "".join(other) in self.keys
            foreign = original or bool(_POLISH_LETTERS.search(text))
            looks_polish = foreign or (marked and bool(_POLISH_LOOK.search(" ".join(other))))
            sure = looks_polish
            if self.is_movie:
                sure = sure or marked
            elif _ELSEWHERE & set(other) or other[0] in _COUNTRIES:
                continue  # "The Office (Australia)"
            elif place == "dash":  # "Star Trek - Discovery"; a Polish "Star Trek - Następne pokolenie" cannot be told
                sure = original
                if not looks_polish:
                    continue
            elif place == "brackets" and not looks_polish and (not marked or len("".join(other)) < 5):
                continue  # "NCIS (Sydney)", "Law & Order (SVU) PL"
            elif place == "none" and not looks_polish:
                continue  # "Fear.the.Walking.Dead.S01E05.PL"
            said = self._after(rest, [], self.is_movie, key)
            if said.kind == SAME:
                return replace(said, sure=sure and place != "none")
        return _Said(OTHER)

    def _two_titles(self, name):
        """(our title, the other one, its words, where it stands, the words after both) for each way to read them."""
        pieces, apart = [], ""
        for i, text in enumerate(_BESIDE.split(name)):
            if i % 2:
                apart += text.strip()
            elif self._words(text):
                pieces.append((apart, text, self._words(text)))
                apart = ""
        for key in self.keys if len(pieces) > 1 else ():
            (_, before, first), (apart, behind, second) = pieces[:2]
            later = [w for _, _, words in pieces[2:] for w in words]
            stop, end = self._stop(second), _end_of(key, second)
            if _end_of(key, first) == len(first) and stop:
                yield key, behind, second[:stop], "dash" if "-" in apart else "brackets", second[stop:] + later
            elif end and self._stop(first) == len(first):
                yield key, before, first, "front", second[end:] + later
        words = self._words(name)  # nothing between them: "Diuna.Dune.2021.PLDUB", "Wiedzmin.The.Witcher.S01E05.PL"
        for start in range(1, min(self._stop(words), 7)) if _POLISH.search(name) else ():
            for key in self.keys:
                end = _end_of(key, words, start)
                if end:
                    yield key, "", words[:start], "none", words[end:]

    def _after(self, rest, others, own_year, key):
        """The title stands in the name: do the words after it leave it the title?"""
        numbers, marker = [], ""
        for i, word in enumerate(rest):
            following = rest[i + 1] if i + 1 < len(rest) else ""
            if _YEAR.fullmatch(word) or _YEARS.fullmatch(word):
                break
            if self.countries and _COUNTRIES.get(word) and _COUNTRIES[word] not in self.countries:
                return _Said(OTHER)
            if _TAG.fullmatch(word):
                if word in _ORDINARY and (_EPISODE.fullmatch(following) or _YEAR.fullmatch(following)):
                    return _Said(OTHER)
                break
            if self.is_movie and word == "episode":  # "Star Wars Episode IV A New Hope 1977"
                own_year = True
                break
            if _EPISODE.fullmatch(word):
                if self.is_movie:
                    return _Said(OTHER)  # a show of that name
                marker = word
                break
            if (word.isdigit() and len(word) <= 2) or (word == "i" and self.is_movie):
                numbers.append(1 if word == "i" else int(word))
            elif _ORDINAL.fullmatch(word):
                if following not in _AFTER_ORDINAL:
                    return _Said(OTHER)
            elif word not in _PADDING:
                if not (self.is_movie and key[-1].isdigit()):
                    return _Said(OTHER)
                own_year = True  # a sequel with its subtitle: "Die Hard 2 Die Harder 1990"
                break
        if not self.is_movie:
            # "Planet Earth II S01E05" is another show; "Money Heist Part 5 S05" and "House - 04" are not
            if len(numbers) == 1 and numbers[0] > 1 and marker:
                if not re.match(rf"s0?{numbers[0]}(?!\d)", marker):
                    return _Said(OTHER)
            return _Said(SAME, self._show_year(rest))
        years = [int(w) for w in rest + others if _YEAR.fullmatch(w)]
        spans = [tuple(map(int, m.groups())) for m in map(_YEARS.fullmatch, rest + others) if m]
        both = bool(numbers) and key[-1].isdigit() and numbers[0] == int(key[-1]) + 1  # "Kill Bill Vol 1 & 2"
        pack = bool(spans or both or len(numbers) > 1 or _COLLECTION & set(rest))
        # "Toy Story 3" is another film, but "Fast and Furious 4 2009" is "Fast & Furious"
        if (numbers and numbers[0] != 1 and not both) or own_year:
            if self.year not in years:
                return _Said(OTHER)
        fits = None
        if self.year and (years or spans):
            fits = any(abs(y - self.year) <= 1 for y in years) or any(a - 1 <= self.year <= b + 1 for a, b in spans)
        return _Said(SAME, fits, pack)

    def _show_year(self, rest):
        """A show's name carries the year it began ("Cosmos 2014 S01"), sometimes the season's."""
        stop = next((i for i, w in enumerate(rest) if _EPISODE.fullmatch(w)), len(rest))
        years = [int(y) for w in rest[:stop] for y in re.findall(r"\d{4}", w)
                 if _YEAR.fullmatch(w) or _YEARS.fullmatch(w)]
        if not years or not self.year:
            return None
        return any(self.year - 1 <= y and (self.last_year is None or y <= self.last_year + 1) for y in years)

    def owns(self, path):
        """Is the file ours? (True or False, by its own name or folder, that is certain). path starts with the
        torrent's name. The file's name decides, then its folders, then the torrent; the closest year must fit."""
        names = [part for part in re.split(r"[\\/]", path) if part][::-1]
        ours, own, sure = False, False, True
        for depth, name in enumerate(names):
            said = self.said_by(name)
            if not ours:
                if said.kind == OTHER or (said.kind == SAME and said.pack and depth):
                    break  # in a pack of films the file must say which one it is
                ours, own, sure = said.kind == SAME, depth < max(len(names) - 1, 1), said.sure
            if said.kind == SAME and said.year is not None:
                return said.year, own, sure
        return ours, own, sure and not self.is_movie  # a film without a year may be a remake

    def may_be_in(self, name):
        """The torrent holds several titles, ours perhaps among them: "Breaking Bad + El Camino", or a pack of the
        film's collection ("Harry Potter Collection"). The files inside tell."""
        other = self.said_by(name).kind == OTHER
        if not (other or self.collection):
            return False
        words = self._words(name)
        if not ("+" in name or (_COLLECTION | {"complete", "komplet"}) & set(words) or any(map(_YEARS.fullmatch, words))):
            return False
        spans = [tuple(map(int, m.groups())) for m in map(_YEARS.fullmatch, words) if m]
        if self.is_movie and self.year and spans and not any(a - 1 <= self.year <= b + 1 for a, b in spans):
            return False
        plain = " ".join(w for w in words if w != "the")
        return other or f" {' '.join(self.collection)} " in f" {plain} "


def named_as(show, paths):
    """The paths whose own file name is this title's, and of its year when it states one."""
    title = _Title(show)
    said = {path: title.said_by(re.split(r"[\\/]", path)[-1]) for path in paths}
    return [path for path in paths if said[path].kind == SAME and said[path].year is not False]


def matching_torrents(torrents, show, number=None, absolute=None, tvdb=None):
    """The downloaded torrents to look into, best first: the ones whose name holds the episode, then packs. A torrent
    that names another episode or season, another title or another year is left out."""
    title = _Title(show, tvdb[0] if tvdb else None)
    hits = []
    for t in torrents:
        if t.get("status") != "downloaded":
            continue
        name = t.get("filename") or t.get("original_filename") or ""
        said = title.said_by(name)
        ours = said.kind == SAME and said.year is not False
        if not ours and not title.may_be_in(name):
            continue
        holds = None
        if number is not None and not show.is_movie:
            rel = matcher.parse(name, show.title)
            holds = matcher.matches(rel, number, absolute, tvdb)
            if holds is False and rel.season is not None and not rel.is_extra:
                continue
        hits.append(({True: 0, None: 1, False: 2}[holds] if ours else 3, t))
    hits.sort(key=lambda hit: hit[0])
    return [t for _, t in hits[:MAX_INSPECT]]


def candidates_from_info(info, number, absolute=None, tvdb=None, is_movie=False, titles=None, show=None):
    """The episode's files, or the film, inside one downloaded torrent. Only selected files have links.
    show: the wanted title; files of another one are left out."""
    torrent = info.get("filename") or ""
    title = _Title(show, tvdb[0] if tvdb else None) if show is not None else None
    pack_rel = matcher.parse(torrent, titles)
    named, unnamed, others = [], [], 0
    for f in info.get("files") or []:
        path = (f.get("path") or "").lstrip("/")
        if not f.get("selected") or not matcher.is_video(path):
            continue
        # The torrent is a folder too: "Show S02" says the season of "Episode 01.mkv" in it.
        full = path if re.split(r"[\\/]", path)[0] == torrent else f"{torrent}/{path}"
        rel = matcher.parse(full, titles)
        if rel.is_extra or (not is_movie and not matcher.matches(rel, number, absolute, tvdb)):
            continue
        ours, own, certain = title.owns(full) if title else (True, False, True)
        if tvdb and rel.season is None and tvdb[0] > 1:
            certain = False  # "Show odc. 5": of which season?
        if not ours:
            others = max(others, f.get("bytes") or 0)
            continue
        (named if own else unnamed).append(Candidate(
            origin="rdcloud",
            release_name=torrent or path,
            info_hash=(info.get("hash") or "").lower() or None,
            file_name=path,
            size_bytes=f.get("bytes"),
            resolution=rel.resolution or pack_rel.resolution,
            codec=rel.codec or pack_rel.codec,
            release_group=pack_rel.group or rel.group,
            audio=rel.audio or pack_rel.audio,
            match="exact" if certain else "best_guess",
            status="ready",
            rd_torrent_id=info.get("id"),
            rd_file_id=f.get("id"),
        ))
    if not is_movie:
        return named + unnamed
    films = sorted(named or unnamed, key=lambda c: c.size_bytes or 0, reverse=True)
    if named:  # the film's cuts and qualities, without the small files (extras)
        return [c for c in films if (c.size_bytes or 0) * 5 >= (films[0].size_bytes or 0)]
    if len(films) > 1 and len({_DISC.sub("", c.file_name.lower()) for c in films}) == 1:
        return sorted(films, key=lambda c: c.file_name)  # "CD1.avi" and "CD2.avi"
    # Files that do not say what they are: the film is the largest, if it stands out from every other video.
    rest = max([c.size_bytes or 0 for c in films[1:]] + [others])
    return films[:1] if films and rest * 2 <= (films[0].size_bytes or 0) else []
