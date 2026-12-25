"""Release-language filter (Plan 3): keep releases whose audio can be in a wanted language.

Evidence: Torrentio's flag line (Candidate.languages) and words in the release / file name.
Subtitle mentions are removed first; they say nothing about the audio, and neither does a flag
that comes from one ("VOSTFR", "SWESUB", "NORDiC"). A release with no evidence at all is kept:
most plain English releases carry none. "MULTi", "Dual Audio" count as possibly wanted.

Language tabs: the source list has an English and a Polish tab that never mix languages.
A release with Polish evidence goes to the Polish tab; one with English audio (by the rule
above) goes to the English tab; a multi-language release with both is listed in both.
"""

import re
from functools import lru_cache

from resources.lib.sources import matcher

RELEASE_LANGUAGES = ("en",)
MULTI = "multi"
ENGLISH, POLISH = "en", "pl"
TABS = (ENGLISH, POLISH)  # source list language tabs, the first one opens
MAX_AUDIO_FLAGS = 3       # longer Torrentio flag lines are subtitle tracks (see _polish)

# Short codes ("EN", "PL", "ITA") only in capitals: lower-case they are ordinary words.
NAME_LANGUAGES = {
    "en": re.compile(r"(?i:\beng(?:lish)?\b)|\bEN\b"),
    "pl": re.compile(r"(?i:\b(?:pol(?:ish|ski|ska|skim)?|lektor(?:em)?|dubbing[ ._-]?pl|pl[ ._-]?dub(?:bing|bed)?)\b)|\bPL\b"),
    "ru": re.compile(r"(?i:\brus(?:sian)?\b)"),
    "uk": re.compile(r"(?i:\b(?:ukr|ukrainian)\b)"),
    "it": re.compile(r"(?i:\bital(?:ian|iano)\b)|\b[Ii]TA\b"),
    "es": re.compile(r"(?i:\b(?:spanish|espa[nñ]ol|latino|castellano)\b)|\bSPA\b|\bL(?:at|AT)\b"),
    "fr": re.compile(r"(?i:\b(?:french|fran[cç]ais|truefrench|vff?|vf2|vfq|vfi)\b)|\bFR[EA]\b"),
    "de": re.compile(r"(?i:\b(?:german|deutsch)\b)|\bGER\b"),
    "pt": re.compile(r"(?i:\b(?:portuguese|portugu[eê]s|pt[ -]?br|brazilian|dublado)\b)"),
    "hi": re.compile(r"(?i:\bhindi\b)|\bHIN\b"),
    "ta": re.compile(r"(?i:\btamil\b)"),
    "te": re.compile(r"(?i:\btelugu\b)"),
    "ml": re.compile(r"(?i:\bmalayalam\b)"),
    "kn": re.compile(r"(?i:\bkannada\b)"),
    "bn": re.compile(r"(?i:\b(?:bengali|bangla)\b)"),
    "pa": re.compile(r"(?i:\bpunjabi\b)"),
    "zh": re.compile(r"(?i:\b(?:chinese|mandarin|cantonese)\b)"),
    "ko": re.compile(r"(?i:\bkorean\b)"),
    "ja": re.compile(r"(?i:\bjapanese\b)|\bJPN\b"),
    "tr": re.compile(r"(?i:\b(?:turkish|turkce|dublaj)\b)"),
    "ar": re.compile(r"(?i:\barabic\b)"),
    "fa": re.compile(r"(?i:\b(?:persian|farsi)\b)"),
    "he": re.compile(r"(?i:\b(?:hebrew|heb[ ._-]?dub(?:bed)?)\b)|\bHEB\b"),
    "hu": re.compile(r"(?i:\bhungarian\b)|\bHUN\b"),
    "cs": re.compile(r"(?i:\b(?:czech|(?:cz[ ._-]?)?dabing)\b)|\bCZE?\b"),
    "sk": re.compile(r"(?i:\b(?:slovak(?:ian)?|slovensky|sk[ ._-]?dabing)\b)|\bS[VL]K\b"),
    "sl": re.compile(r"(?i:\b(?:sloven(?:ian|e)|slovenski)\b)"),
    "hr": re.compile(r"(?i:\b(?:croatian|hrvatski)\b)|\bHRV\b"),
    "sr": re.compile(r"(?i:\b(?:serbian|srpski)\b)|\bSR[BP]\b"),
    "sv": re.compile(r"(?i:\b(?:swedish|svenskt?|svenska)\b)|\bSWE\b"),
    "da": re.compile(r"(?i:\b(?:danish|danske?)\b)"),
    "no": re.compile(r"(?i:\b(?:norwegian|norske?)\b)"),
    "fi": re.compile(r"(?i:\b(?:finnish|suomi|suomeksi)\b)"),
    "is": re.compile(r"(?i:\bicelandic\b)"),
    "nl": re.compile(r"(?i:\b(?:dutch|flemish|nederlands(?:e|talig)?|nl[ ._-]?(?:gesproken|audio|dub(?:bed)?))\b)|\bNLD\b"),
    "el": re.compile(r"(?i:\bgreek\b)|\bGRE\b"),
    "ro": re.compile(r"(?i:\b(?:romanian|dublat|ro[ ._-]?dub(?:bed)?)\b)"),
    "bg": re.compile(r"(?i:\b(?:bulgarian|bg[ ._-]?audio)\b)|\bBUL\b"),
    "lt": re.compile(r"(?i:\b(?:lithuanian|lietuviu)\b)"),
    "lv": re.compile(r"(?i:\b(?:latvian|latviski)\b)|\bLAV\b"),
    "et": re.compile(r"(?i:\b(?:estonian|eesti)\b)"),
    "th": re.compile(r"(?i:\bthai\b)|\bTHA\b"),
    "vi": re.compile(r"(?i:\bvietnamese\b)"),
    "id": re.compile(r"(?i:\bindonesian\b)"),
    "ms": re.compile(r"(?i:\bmalay\b)"),
    "tl": re.compile(r"(?i:\b(?:tagalog|filipino)\b)"),
}
_ANY = re.compile("|".join(f"(?:{pattern.pattern})" for pattern in NAME_LANGUAGES.values()))  # most names state none
# Polish subtitles ("Napisy PL", "PLSUB") say nothing about the audio. A "PL" before "napisy"
# is kept: it often belongs to the audio ("Dubbing PL Napisy PL").
_POLISH_SUBTITLES = re.compile(r"(?i:\bnapis(?:y|ami)(?:[ ._-]?(?:pl|pol(?:skie)?))?\b|\bpolski(?:e|mi)[ ._-]?napis(?:y|ami)\b"
                               r"|\bpl[ ._-]?sub(?:s|bed)?\b)")
# "NORDiC": the original audio with subtitles of all these countries.
_NORDIC = re.compile(r"\b(?:nordic|scandinavian)\b", re.I)
NORDIC = {"sv", "da", "no", "fi", "is"}
# "Dub + MVO + Sub (Rus)": the audio's language is not written, only its subtitles' (Russian trackers).
_VOICE_OVER = re.compile(r"\b(?:dub|[mda]vo)\b", re.I)
_MULTI = re.compile(r"\bmulti\b|multi[ ._-]?audio|dual[ ._-]?audio|\bdual\b", re.I)


def _subtitle_languages(text):
    """The languages a name states for its subtitles: "SWESUB", "Sub Ita Eng", "VOSTFR", "NORDiC"."""
    found = set(NORDIC) if _NORDIC.search(text) else set()
    if _POLISH_SUBTITLES.search(text):
        found.add(POLISH)
    for m in matcher.SUBTITLE_INFO.finditer(text):
        words = re.sub(r"pt[ -]br", "ptbr", re.sub(r"sub(?:s\b|bed|titles?)?|vost?", " ", m.group(0).lower()))
        found |= {matcher.SUBTITLE_WORDS[w] for w in re.findall(r"[a-z]+", words) if w in matcher.SUBTITLE_WORDS}
    return found


def _read_name(text, title=None):
    """(audio languages and MULTI, subtitle languages) a release or file name states."""
    return _read(text or "", (title,) if isinstance(title, str) else tuple(title or ()))


@lru_cache(maxsize=1024)   # every tab asks again, and the episodes of a pack share its name (slow on the stick)
def _read(text, title):
    # The scene group tag ("-GER", "-HUN") and the title / episode name ("The.Italian.Job",
    # "The.Chinese.Restaurant") are never audio evidence.
    text = matcher.without_titles(matcher.without_group(text).replace("_", " "), title)
    subtitles = _subtitle_languages(text)
    text = matcher.SUBTITLE_INFO.sub(" ", _POLISH_SUBTITLES.sub(" ", text))
    found = {code for code, pattern in NAME_LANGUAGES.items() if pattern.search(text)} if _ANY.search(text) else set()
    if _MULTI.search(text):
        found.add(MULTI)
    return frozenset(found), frozenset(subtitles)


def _evidence(candidate, title=None):
    """(languages stated in the names, flags that speak of audio)."""
    audio, subtitles = _read_name(candidate.release_name, title)
    more_audio, more_subtitles = _read_name(candidate.file_name, title)
    audio = audio | more_audio
    subtitles = (subtitles | more_subtitles) - audio
    if _VOICE_OVER.search(f"{candidate.release_name} {candidate.file_name or ''}"):
        subtitles = set()
    return audio, [code for code in candidate.languages or [] if code not in subtitles]


def languages_of(candidate, title=None):
    """Language codes (and MULTI) the release states, from its flags and names. `title` is the
    title (or titles: show and episode name); their words are never language evidence."""
    audio, flags = _evidence(candidate, title)
    return audio | set(flags)


def allowed(candidate, wanted=RELEASE_LANGUAGES, title=None):
    found = languages_of(candidate, title)
    return not found or MULTI in found or bool(found & set(wanted))


def split(candidates, wanted=RELEASE_LANGUAGES, title=None):
    """(kept candidates in order, number hidden)."""
    kept = [c for c in candidates if allowed(c, wanted, title)]
    return kept, len(candidates) - len(kept)


def _polish(candidate, title=None):
    """Polish audio: stated in the release / file name, or a 🇵🇱 flag in a short flag line.
    A long flag line ("en ja it pt es ko zh fr de nl pl cs hu tr" on English-only Disney+
    WEB-DLs, live 2026-10-20) lists the subtitle tracks, not the audio."""
    audio, flags = _evidence(candidate, title)
    return POLISH in audio or (POLISH in flags and len(flags) <= MAX_AUDIO_FLAGS)


def in_tab(candidate, tab, title=None):
    """True when the release belongs in that language tab (see the module doc)."""
    if tab == POLISH:
        return _polish(candidate, title)
    return allowed(candidate, (tab,), title)


def tabs(candidates, title=None):
    """({tab: candidates in order} for every tab in TABS, number in no tab)."""
    out = {tab: [c for c in candidates if in_tab(c, tab, title)] for tab in TABS}
    listed = {id(c) for group in out.values() for c in group}
    return out, sum(1 for c in candidates if id(c) not in listed)
