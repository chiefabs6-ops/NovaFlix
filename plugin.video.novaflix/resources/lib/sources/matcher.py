"""Release/file name parsing and episode matching. Pure functions, no Kodi.

Handles the naming styles seen in Torrentio results (fixtures in
tests/fixtures): "[Group] Show - 03 (1080p) [HASH].mkv", "Show S02E05",
"Show S2 - 08", "E3 Title", batches "S01 E01-E14" / "01-12", absolute
numbering, scene-style "...x265-Group", and extras (NCOP/NCED/PV...).
A season folder counts when the file name states none ("Season 2/Episode 01.mkv").
Unknown values stay None; nothing is guessed (DEC-004).
"""

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional, Tuple

# Raise on every change to what matches or to the tags read from names: saved source lists carry it
# (views/watch.py), so lists judged by an older matcher are searched again. 2: first numbered version.
# 3: account files must be of the title itself; "Special Edition"; numbers in episode titles; season folders;
#    every way to write several episodes; more languages.
# 4: "Sezon 1 odc. 05" and other languages' words; two titles in one name; packs of collections with "the".
VERSION = 4

VIDEO_EXTENSIONS = (".mkv", ".mp4", ".avi", ".m4v", ".webm", ".ts", ".mov", ".wmv")

# Pixel heights first: "1080p UHD BluRay" is 1080p.
_RESOLUTIONS = [("2160p", r"2160p"), ("1080p", r"1080[pi]"), ("720p", r"720p"), ("576p", r"576p"), ("480p", r"480p"),
                ("2160p", r"\b4k\b|\buhd\b")]
RESOLUTION_ORDER = {"2160p": 4, "1080p": 3, "720p": 2, "576p": 1, "480p": 0}
_CODECS = [("AV1", r"\bav1\b"), ("HEVC", r"hevc|[xh]\.?265|\b[xh] 265\b"),
           ("AVC", r"\bavc\b|[xh]\.?264|\b[xh] 264\b")]
_ENGLISH_DUB = re.compile(r"english[ ._-]?dub|\beng[ ._-]?dub", re.I)
_ANY_DUB = re.compile(r"\[dub\]|\(dub\)|\bdubbed\b|\bdub\b", re.I)
_DUAL = re.compile(r"dual[ ._-]?audio|\bdual\b", re.I)
_ENGLISH = re.compile(r"\benglish\b|\beng\b", re.I)
# Audio languages other than English/Japanese, as release names write them.
_OTHER_LANGUAGE = re.compile(
    r"\b(?:chinese|mandarin|cantonese|spanish|espa[nñ]ol|latino|castellano|cast|portuguese|portugu[eê]s|"
    r"pt[ -]?br|brazilian|french|fran[cç]ais|vf|german|deutsch|italian|italiano|ita|hindi|tamil|telugu|"
    r"russian|rus|arabic|korean|thai|indonesian|polish|turkish|vietnamese|tagalog|swedish|danish|norwegian|"
    r"finnish|dutch|greek|romanian|bulgarian|czech|slovak|slovenian|hungarian|ukrainian|croatian|serbian|hebrew)\b",
    re.I)
# Languages as release names write them next to "sub": {word: code}.
SUBTITLE_WORDS = {word: code for code, words in {
    "en": "en eng english", "pl": "pl pol polish polskie", "it": "it ita italian italiano",
    "es": "es esp spa spanish latino castellano", "fr": "fr fre fra french", "de": "de ger deu german",
    "pt": "pt ptbr por portuguese", "ru": "ru rus russian", "uk": "ua ukr ukrainian",
    "sv": "se sv swe swedish svensk svenska", "da": "dk da dan danish dansk danske",
    "no": "no nor norwegian norsk norske", "fi": "fi fin finnish suomi", "nl": "nl nld dut dutch",
    "el": "gr el gre greek", "ro": "ro rom rum romanian", "bg": "bg bul bulgarian", "cs": "cz cs cze czech",
    "sk": "sk slk slovak", "sl": "sl slv slovenian", "hu": "hu hun hungarian", "tr": "tr tur turkish",
    "ar": "ar ara arabic", "he": "he heb hebrew", "hi": "hi hin hindi", "ko": "ko kr kor korean",
    "ja": "ja jp jpn jap japanese", "zh": "zh chi chs cht chinese", "th": "th tha thai",
    "vi": "vi vie viet vietnamese", "id": "id ind indo indonesian", "ms": "ms may malay", "hr": "hr cro hrv croatian",
    "sr": "sr ser srp serbian", "et": "et est estonian", "lv": "lv lav latvian", "lt": "lt lit lithuanian",
}.items() for word in words.split()}
_SUB = r"sub(?:s|bed|titles?)?"
_SUB_LANGUAGE = "(?:pt[ -]?br|" + "|".join(sorted(SUBTITLE_WORDS, key=len, reverse=True)) + ")"
# Subtitle mentions say nothing about audio: "[SUB PT-BR ENG]", "Eng Sub", "SWESUB", "Multi-Subs", "VOSTFR".
# In "ENG SUB ITA" the audio is English; in "Castellano-English-Subs" English is an audio language too.
_SUBTITLE_INFO = re.compile(
    rf"\b(?:{_SUB_LANGUAGE}[ ._]?|(?<![a-z]-){_SUB_LANGUAGE}-|[em])(?!sub[ ._]{_SUB_LANGUAGE}\b){_SUB}\b"
    rf"|\b(?:(?:multi(?:ple)?|soft|hard|matching(?: soft)?)[ ._-]?)?{_SUB}\b"
    rf"(?:[ ._:/,+&()-]{{1,3}}{_SUB_LANGUAGE}\b(?![ ._-]?(?:dub|audio)))*"
    r"|\bsub(?:french|ita|eng|spa|esp|ger|pl|nl)\b|\bvost?(?:fr|a|en|e|i)\b", re.I)
# Words of the technical part of a name: a title is over where one of them stands.
TAG = (r"(?:\d{3,4}[pi]|\d{3,4}x\d{3,4}|[48]k|uhd|fhd|hd|sd|web(?:dl|rip|cap)?|blu|bluray|remux|bdremux|bdmv|bd\d*|"
       r"(?:bd|br|dvd|hd|tv|sat|vhs|uhd|cam|hdtv)rip|dvd(?:5|9|r|scr)?|hdtv|pdtv|dsr|hdcam|cam|hdts|telesync|hdtc|"
       r"[xh]26[456]|hevc|avc|av1|vp9|xvid|divx|(?:8|10|12)bits?|hdr(?:10)?(?:plus)?|dv|dovi|sdr|hlg|atmos|truehd|"
       r"dts\w*|e?ac3|ddp?\d*|aac\d*|flac|opus|mp3|multi|dual|dub(?:bed)?|sub(?:s|bed)?|[em]subs?|multisubs?|"
       r"amzn|nf|dsnp|hmax|atvp|hulu|pcok|pmtp|repack\d?|proper|rerip|internal|hybrid)")
_BONUS = (r"Preview|Trailer|Zwiastun|Teaser|Recap|Extras?|Bonus|Featurettes?|Deleted[ ._-]Scenes?|"
          r"Behind[ ._-]the[ ._-]Scenes|Gag[ ._-]Reel")
_EXTRA = re.compile(rf"\b(NC ?OP\d*|NC ?ED\d*|OP\d*|ED\d*|PV\d*|CM\d*|{_BONUS}|Menu|Making[ ._-]of|"
                    r"Specials?[ ._-]{0,3}\d{1,3}|SP ?\d{1,2}|OVA|OAD|ONA|Creditless|Prologue)\b", re.I)
# After "S01E05" stands the episode's own title ("Christmas Special", "The Menu", "Preview Night"): there only
# a word that ends it ("S01E05.Trailer.1080p") makes the file something else.
_EXTRA_AFTER = re.compile(rf"\b(?:(?:{_BONUS})[\s._-]*(?=$|[\[(]|{TAG}\b)|(?:NC ?(?:OP|ED)\d*|Creditless)\b)", re.I)
# "Special Edition", "Extended Collector's Edition", "Limited Ed.": the film itself, whatever its cut.
_EDITION_WORD = (r"(?:special|extended|limited|collector'?s?|ultimate|anniversary|deluxe|definitive|theatrical|"
                 r"director'?s|final|unrated|uncut|remastered|restored|\d{1,3}(?:st|nd|rd|th)|(?:\d|two)[ ._-]dis[ck])")
_EDITION = re.compile(rf"\b{_EDITION_WORD}(?:[ ._-]+{_EDITION_WORD})*[ ._-]+(?:edition|ed|version|cut)\b", re.I)
# "Aliens (1986) + Extras": the film with its extras.
_WITH_EXTRAS = re.compile(r"(?:[+&]|\b(?:and|with|plus|commentary|incl(?:uding|udes)?))[ ._]*"
                          r"(?:extras?|featurettes?|trailers?|bonus(?:[ ._](?:features?|content|disc|material))?)\b", re.I)
# A scene group that looks like one of the short words ("x264-ED").
_SHORT_GROUP = re.compile(r"(?<=[^\s-])-(?:OP|ED|PV|CM|OVA|OAD|ONA)\s*$", re.I)
# Sample clips inside scene releases (the folder or the word in the file name), and folders of bonus material.
_SAMPLE = re.compile(r"\bsample\b|(?:^|[\\/])(?:samples|extras?|featurettes?|trailers?|bonus|interviews?|"
                     r"deleted[ ._-]scenes|behind[ ._-]the[ ._-]scenes)[\\/]", re.I)

# Season and episode numbers written out, in the languages release names use: plain_numbers makes them "S2" and "E5".
_SEASON_WORD = r"(?:sezon|seria|serie|saison|staffel|stagione|temporada|сезон)"
_EPISODES = r"(?:episodes|odcinki|odc|folgen|episodios|capitulos|puntate|серии)"
_WRITTEN = re.compile(
    r"\b(?P<seasons>(?:seasons|sezony|saisons|staffeln|stagioni|temporadas|сезоны)[ .:]{0,3}(?P<first>\d{1,2})"
    r"(?: ?[-~+&,] ?| (?:to|do|and|i|bis) )(?P<last>\d{1,2})\b)"                          # "Sezony 1-10"
    rf"|\b(?:season|series|s(?=\. ?\d{{1,2}}[ .,]+odc)|{_SEASON_WORD})[ .:]{{0,3}}(?P<season>\d{{1,2}})\b"
    rf"|(?<!\d\.)\b(?P<nth2>\d{{1,2}})\.? ?{_SEASON_WORD}[ .,]{{1,3}}(?P<number2>\d{{1,3}})\.? ?(?:odcinek|dil|серия)\b"
    r"(?![ .:]{0,3}\d)"                                                                  # "1. serie 5. dil"
    rf"|(?<!\d\.)\b(?P<nth>\d{{1,2}})(?:(?:st|nd|rd|th)[ .]season|a?[ .]{{1,2}}{_SEASON_WORD})\b(?![ .:]{{0,3}}\d)"
    rf"|\b{_EPISODES}[ .:]{{0,3}}(?P<from>\d{{1,4}}) ?[-~] ?(?P<to>\d{{1,4}})\b"             # "Odcinki 1 - 13"
    r"|\b(?:episod(?:e|io)s?|odc(?:inek|inki)?|folgen?|capitulos?|puntat[ae]|dil|сери[яи])[ .:]{0,3}"
    r"(?P<episode>\d{1,4})(?=v\d|\b)"                                                       # "Odcinek 5", "odc. 05"
    r"|\b(?P<number>\d{1,3})\.? ?(?:odcinek|dil|серия)\b(?![ .:]{0,3}\d)"                   # "5. odcinek", "5 серия"
    r"|\bcap\.? ?(?P<cap>\d{1,2})(?P<of>\d\d)(?:[-_ ]+(?P=cap)(?P<until>\d\d))?\b", re.I)    # Spanish "Cap. 203": S02E03

# "S01E02", "S01.E02", "s01ep02"; without a season "E05", "Ep. 5"
_NUMBERED = re.compile(r"\bS(\d{1,2})[ .]?EP?[ .]?(\d{1,4})(?:v(\d))?(?=E\d|\b)", re.I)
_EPISODE_ONLY = re.compile(r"\b()(?:E[Pp]?\.?\s?|ep?)(\d{1,4})(?:v(\d))?(?=[Ee]\d|\b)")
_BY_X = re.compile(r"(?<!\w)(\d{1,2})x(?!26[456]\b)(\d{2,3})\b", re.I)                    # "1x02", not "5.1x264"
_IN_BRACKETS = re.compile(r"[\[(]\s*((?:S\d{1,2}[ .]?E|\d{1,2}x)\d{2}[^\])]*|E\d{1,4}(?:-E?\d{1,4})?\s*)[\])]", re.I)
_JOINED = re.compile(r"((?:E|\dx)\d{1,3})_(?=\d{1,3}(?![a-z\d]))", re.I)                   # "5x13_14"
# What may follow it in a file of several episodes: "E02", "-E02", " - E02", ".E02", "and E02", "-S01E02". A number
# without its E counts only when it is joined ("-03", "+03"): "S04E03 - 97 Seconds" is episode 3 and its title.
_AND_EPISODE = re.compile(r"[ .]{0,2}(?:[-~+&,]|\band\b)?[ .]{0,2}(?:S(\d{1,2})[ .]?)?EP?[ .]?(\d{1,4})(?:v\d)?(?=E\d|\b)"
                          r"|(?:[-+&]| ?~ ?)(\d{1,4})\b(?![.:-]\d\d\b)", re.I)
MAX_IN_ONE_FILE = 4  # "S04E03-97 Seconds.mkv": no video holds more episodes than this
_SEASON = re.compile(r"\bS(\d{1,2})\b", re.I)
# "S1-5", "S1 to 5": in the name of one video the second number is an episode.
_SEASONS_IN_PACK = re.compile(r"\bS\d{1,2}(?:[-~+&,]|[ .](?:to|and|do|i|&|\+)[ .])\d{1,2}\b", re.I)
_LEADING = re.compile(r"\s*(\d{2,3})(?:\.(?=\D)|\s-\s|\s*$)")                                # "05. Title", "05 - Title", "05"
SEVERAL = "several"
_PART = re.compile(r"\b(?:part|vol(?:ume)?|dis[ck]|dvd|box|set)\W*\d{1,3}\s*$", re.I)  # a pack's "Season 5 Part 2"


@dataclass
class Release:
    name: str
    group: Optional[str] = None
    season: Optional[int] = None
    episode: Optional[int] = None
    episode_range: Optional[Tuple[int, int]] = None
    resolution: Optional[str] = None
    codec: Optional[str] = None
    audio: Optional[str] = None   # "dub" (English dub stated) | "dual" (dual audio) | None
    version: Optional[int] = None
    is_batch: bool = False
    is_extra: bool = False


SUBTITLE_INFO = _SUBTITLE_INFO


_LETTERS = str.maketrans({"ł": "l", "Ł": "L", "ø": "o", "Ø": "O", "đ": "d", "Đ": "D", "ß": "ss", "æ": "ae",
                          "Æ": "AE", "œ": "oe", "Œ": "OE", "ı": "i", "\u2018": "'", "\u2019": "'", "`": "'",
                          "\u2013": "-", "\u2014": "-", "\u00d7": "x"})


def fold(text):
    """The text without accents and typographic signs: "Amélie" -> "Amelie". Case and other scripts stay."""
    text = text or ""
    if text.isascii():
        return text.replace("`", "'")
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if unicodedata.category(c) != "Mn")
    return unicodedata.normalize("NFC", text).translate(_LETTERS)


@lru_cache(maxsize=256)
def _title_pattern(title):
    """The title the way release names write it, or None: dots for spaces, "and" for "&", "Greys" for "Grey's",
    "SWAT" for "S.W.A.T."; a leading article is optional, because release names often drop it."""
    words = re.findall(r"[^\W_]+(?:'[^\W_]+)*|&", fold(title))
    pattern, article, joint, last = "", "", "", ""
    if len(words) > 1 and words[0].lower() in ("the", "a", "an"):
        article = rf"(?:{re.escape(words.pop(0))}[\W_]+)?"
    for word in words:
        if word.lower() in ("&", "and"):
            joint = r"[\W_]{1,4}(?:(?:and|&)[\W_]{1,4})?" if last else ""
            continue
        if last:
            pattern += joint or (r"[\W_]{0,3}" if len(last) == len(word) == 1 else r"[\W_]{1,4}")
        pattern += r"['. _-]?".join(map(re.escape, word.split("'")))
        joint, last = "", word
    return re.compile(rf"(?<![^\W_]){article}{pattern}(?![^\W_])", re.I) if pattern else None


def without_titles(text, titles):
    """The name with the given titles' words removed (and its accents): a movie, show or episode title is never
    a language, an extra ("The Menu", "Ed Wood") or anything else."""
    text = fold(text)
    for title in [titles] if isinstance(titles, str) else titles or []:
        pattern = _title_pattern(title or "")
        if pattern:
            text = pattern.sub(" ", text)
    return text


def without_group(name):
    """The name without a trailing scene group tag ("...H264-GER" -> "...H264"). "ITA-ENG" and "Multi-Subs" are none."""
    name = without_extension(name or "")
    m = re.search(r"([A-Za-z0-9]*)-([A-Za-z0-9]{2,20})\s*$", name)
    if not m or re.fullmatch(_SUB, m.group(2), re.I) or SUBTITLE_WORDS.keys() >= {g.lower() for g in m.groups()}:
        return name
    return name[:m.start(2) - 1]


def without_extension(name):
    lower = name.lower()
    for ext in VIDEO_EXTENSIONS:
        if lower.endswith(ext):
            return name[: -len(ext)]
    return name


def _group(name):
    m = re.match(r"\s*\[([^\]]+)\]", name)
    if m:
        return m.group(1).strip()
    m = re.search(r"-([A-Za-z0-9]{2,20})\s*$", name)  # scene style: "...x265-Rapta"
    if m and not m.group(1).isdigit():
        return m.group(1)
    return None


def _first(patterns, text):
    for value, pattern in patterns:
        if re.search(pattern, text, re.I):
            return value
    return None


def other_language_only(text):
    """True when the name states a non-English audio language and never English
    ("Mandarin Chinese + Cantonese Dub", "[DUAL JAP PT-BR]")."""
    audio_text = _SUBTITLE_INFO.sub(" ", text)
    return bool(_OTHER_LANGUAGE.search(audio_text)) and not _ENGLISH.search(audio_text)


def audio_of(text):
    """"dub" (English dub stated), "dual" (dual/multi audio) or None (DEC-025)."""
    if _ENGLISH_DUB.search(text):
        return "dub"
    if other_language_only(text):
        return None
    if _ANY_DUB.search(text):
        return "dub"
    if _DUAL.search(text):
        return "dual"
    return None


def _plain_number(m):
    g = m.groupdict()
    if g["seasons"]:
        return f"S{g['first']}-S{g['last']}"
    if g["nth2"]:
        return f"S{g['nth2']}E{g['number2']}"
    if g["season"] or g["nth"]:
        return f"S{g['season'] or g['nth']}"
    if g["cap"]:
        return f"S{g['cap']}E{g['of']}" + (f"-E{g['until']}" if g["until"] else "")
    if g["from"]:
        return f"E{g['from']}-E{g['to']}"
    return f"E{g['episode'] or g['number']}"


def plain_numbers(text):
    """"Sezon 1 odc. 05" -> "S1 E05": the text (folded) with written-out season and episode numbers made plain."""
    return _WRITTEN.sub(_plain_number, text)


def parse(name, titles=None):
    """Parse a release or file name. Path components are allowed; the last one wins, its folders only say the season
    when it does not. titles: the movie/show (and episode) titles, whose words never make a file an extra."""
    titles = [titles] if isinstance(titles, str) else list(titles or [])
    *folders, base = re.split(r"[\\/]", name)
    base = without_extension(base)
    rel = Release(name=name, group=_group(base.replace("_", " ")))
    base = _JOINED.sub(r"\1-", fold(base)).replace("_", " ")
    rel.resolution = _first(_RESOLUTIONS, base)
    rel.codec = _first(_CODECS, base)
    rel.audio = audio_of(without_titles(base, titles))
    if not (_NUMBERED.search(base) or _BY_X.search(base)):  # "S02E03 - Episode 13": there it is the episode's title
        base = plain_numbers(base)

    # Remove bracketed tags, CRC hashes, years and technical tokens before numbering.
    core = re.sub(r"\[[^\]]*\]|\{[^}]*\}", " ", _IN_BRACKETS.sub(r" \1 ", _SHORT_GROUP.sub("", base)))
    core = re.sub(r"\((?:19|20)\d\d\)", " ", core)
    core = re.sub(r"\([^)]*(?:p|bit|audio|sub|dub|bd|web|hevc|x26\d|aac|flac|opus|dual|batch)[^)]*\)", " ", core, flags=re.I)
    core = re.sub(r"\b(?:\d{3,4}p|[xh][. ]?26[45]|10[ -]?bits?|8[ -]?bits?|\d\.\d|5\.1|2\.0|aac\d?|ddp?\d?|"
                  r"flac|opus|ac3|eac3|truehd|dts|hdr\d*|av1|hevc|avc|web[ -]?dl|webrip|bdrip|bluray|"
                  r"multi[ -]?subs?|msubs)\b", " ", core, flags=re.I)
    core = re.sub(r"\s+", " ", core).strip()

    is_file = is_video(name)
    before, after, season = core, "", None
    if not _NUMBERED.search(core):
        core = _BY_X.sub(r"S\1E\2", core)
    m = _NUMBERED.search(core) or _EPISODE_ONLY.search(core)
    if m:
        end = _read_episodes(rel, core, m, is_file)
        before, after = core[:m.start()], core[end:]
    if rel.season is None:
        season = _season(core, is_file)
        if season is None:  # only inside brackets: "[Season 2]", "(Batch S02 S2)"
            season = _season(" ".join(re.findall(r"[\[(]([^\])]*)[\])]", base)), is_file)
        if season is None:
            season = _folder_season(folders)
        # Drop the season words so "Season 2" is not read as episode 2.
        core = _SEASON.sub(" ", core)
        rel.season = None if season == SEVERAL else season
        rel.is_batch = rel.is_batch or season == SEVERAL  # "S01-S05": the file inside decides

    if not m and season != SEVERAL:
        _read_number(rel, core if is_file else _PART.sub(" ", core), titles)
    if rel.episode is None and rel.episode_range is None:
        rel.is_batch = rel.is_batch or bool(re.search(r"batch|complete|season|\bS\d{1,2}\b", base, re.I))
    rel.is_extra = (_is_extra(before, after, titles, rel.season) and rel.episode_range is None) or bool(
        _SAMPLE.search(without_titles(name, titles)))
    return rel


def _read_episodes(rel, core, m, is_file):
    """Season (when stated) and episode(s) of "S01E02" and all that belongs to it ("-E03", "E03E04"); where that ends."""
    rel.season, first, digits = int(m.group(1)) if m.group(1) else None, int(m.group(2)), len(m.group(2))
    rel.version = int(m.group(3)) if m.group(3) else None
    last, end = first, m.end()
    if m.group(1) and digits == 4 and first % 100 == first // 100 + 1:
        first, last = first // 100, first % 100  # "S05E1314", but "Klan odc. 2021" is one episode
    while True:
        more = _AND_EPISODE.match(core, end)
        if not more:
            break
        season, number, joined = more.groups()
        if season and int(season) != rel.season:
            rel.season, rel.version = None, None  # "S01E01-S08E22": a pack of several seasons
            return more.end()
        if joined and (not digits <= len(joined) <= digits + 1
                       or (is_file and int(joined) - first >= MAX_IN_ONE_FILE)):
            break  # "S02E09-4 Days Out", "S01E05-2009", "S04E03-97 Seconds"
        if int(number or joined) <= last:
            break
        last, end = int(number or joined), more.end()
        rel.is_batch = rel.is_batch or bool(re.match(r"\s?[-~]", more.group(0)))
    if last > first:
        rel.episode_range, rel.version = (first, last), None
    else:
        rel.episode = first
    return end


def _season(text, is_file):
    """The season a name or a folder states; None: none; SEVERAL: more than one ("S01-S05")."""
    found = {int(m.group(1)) for m in _SEASON.finditer(text)}
    if len(found) > 1 or (not is_file and _SEASONS_IN_PACK.search(text)):
        return SEVERAL
    return found.pop() if found else None


def _folder_season(folders):
    """The season of the closest folder that states one: "Show/Season 2/Episode 01.mkv"."""
    for folder in reversed(folders):
        folder = plain_numbers(fold(folder).replace("_", " "))
        if re.fullmatch(r"\s*specials?\s*", folder, re.I):
            return 0
        season = _season(re.sub(r"\bS(\d{1,2})[ .]?E\d.*", r"S\1", folder, flags=re.I), False)
        if season is not None:
            return None if season == SEVERAL else season
    return None


def _read_number(rel, core, titles):
    """The episode of a name without "S01E02" or "E02": "Show - 03", "Show 03", "03. Title" in a season's folder."""
    title = _title_pattern(titles[0]) if titles and titles[0] else None
    if title and title.match(core):
        core = title.sub(" ", core, count=1)  # "The 100", "Mob Psycho 100": no episode number
    m = re.search(r"\s-\s(\d{1,4})\s?[-~]\s?(\d{1,4})\b", core)
    if m and int(m.group(1)) < int(m.group(2)):
        rel.episode_range, rel.is_batch = (int(m.group(1)), int(m.group(2))), True
        return
    m = _LEADING.match(core) if rel.season else None
    if m and (len(m.group(1)) == 2 or int(m.group(1)) // 100 == rel.season):
        rel.episode = int(m.group(1)) % 100  # "05. Title", "205 - Title"
        return
    m = (re.search(r"\s-\s(\d{1,4})(?:v(\d))?(?=\s|$)", core)
         # Bare trailing number: "Show 03". Avoid 4-digit years.
         or re.search(r"\s(\d{1,3})(?:v\d)?()\s*$", core))
    if m:
        rel.episode = int(m.group(1))
        rel.version = int(m.group(2)) if m.group(2) else None


def _is_extra(before, after, titles, season):
    """Bonus material by its name. before / after: the name around its "S01E02" (all of it is before without one)."""
    before = _WITH_EXTRAS.sub(" ", without_titles(before, titles))
    if season == 0:
        before = re.sub(r"\bspecials?\b", " ", before, flags=re.I)  # what season 0 is made of
    return bool(_EXTRA.search(_EDITION.sub(" ", before)) or _EXTRA_AFTER.search(without_titles(after, titles)))


def matches(rel, number, absolute=None, tvdb=None):
    """True: this release/file is the episode. False: it is another one.
    None: no episode number found (a "best guess" at most).

    number: episode number; absolute: absolute
    number when known; tvdb: (season, episode) from ani.zip when known.
    """
    if rel.is_extra:
        return False
    wanted = {number} | ({absolute} if absolute else set())
    if rel.episode is not None:
        if rel.season is not None and tvdb:
            if (rel.season, rel.episode) == tuple(tvdb):
                return True
            if rel.season != tvdb[0]:
                # Another season's label can still carry an absolute number ("S01 - 31"),
                # but the same number as ours is that season's own episode.
                return bool(absolute) and absolute != number and rel.episode == absolute
        return rel.episode in wanted
    if rel.episode_range is not None:
        low, high = rel.episode_range
        if rel.season is not None and tvdb and rel.season != tvdb[0]:
            return False
        if tvdb and rel.season is not None:
            return low <= tvdb[1] <= high
        return any(low <= n <= high for n in wanted)
    if rel.season is not None and tvdb and rel.season != tvdb[0]:
        return False  # batch of another season
    return None


def is_video(path):
    return path.lower().endswith(VIDEO_EXTENSIONS)
