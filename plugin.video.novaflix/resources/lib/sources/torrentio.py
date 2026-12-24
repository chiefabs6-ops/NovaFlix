"""Stremio-protocol aggregator (Torrentio-compatible), torrent-only (DEC-003).

GET {base}/stream/series/{imdb_id}:{season}:{episode}.json  (movies: /stream/movie/{imdb_id}.json)
No debrid options are configured, so the owner's TorBox key is never sent (SEC-12).
Stream "title" lines (fixtures tests/fixtures/torrentio): 1 release name, 2 file name (packs),
3 "👤 seeders 💾 size ⚙️ site", 4 languages (flags; a "Subs" line lists subtitles).
"""

import re

from resources.lib.models import Candidate
from resources.lib.sources import matcher

DEFAULT_BASE = "https://torrentio.strem.fun"
# Flag emoji on Torrentio's languages line -> language code. Unknown flags are ignored.
FLAGS = {
    "🇬🇧": "en", "🇺🇸": "en", "🇵🇱": "pl", "🇷🇺": "ru", "🇺🇦": "uk", "🇮🇹": "it", "🇪🇸": "es", "🇲🇽": "es",
    "🇫🇷": "fr", "🇩🇪": "de", "🇵🇹": "pt", "🇧🇷": "pt", "🇮🇳": "hi", "🇯🇵": "ja", "🇰🇷": "ko", "🇨🇳": "zh",
    "🇹🇷": "tr", "🇳🇱": "nl", "🇭🇺": "hu", "🇨🇿": "cs", "🇸🇪": "sv", "🇩🇰": "da", "🇳🇴": "no", "🇫🇮": "fi", "🇮🇸": "is",
    "🇬🇷": "el", "🇷🇴": "ro", "🇧🇬": "bg", "🇭🇷": "hr", "🇷🇸": "sr", "🇸🇰": "sk", "🇸🇮": "sl", "🇱🇹": "lt", "🇱🇻": "lv",
    "🇪🇪": "et", "🇹🇭": "th", "🇻🇳": "vi", "🇮🇩": "id", "🇲🇾": "ms", "🇵🇭": "tl", "🇹🇼": "zh", "🇭🇰": "zh", "🇮🇱": "he",
    "🇸🇦": "ar", "🇮🇷": "fa",
}
_FLAG = re.compile("[🇦-🇿]{2}")
_UNITS = {"B": 1, "KB": 1e3, "MB": 1e6, "GB": 1e9, "TB": 1e12,
          "KIB": 1024, "MIB": 1024 ** 2, "GIB": 1024 ** 3, "TIB": 1024 ** 4}


def parse_size(text):
    m = re.search(r"([\d.]+)\s*([KMGT]i?B|B)\b", text or "", re.I)
    if not m:
        return None
    return int(float(m.group(1)) * _UNITS[m.group(2).upper()])


def imdb_url(base, imdb_id, season, episode, is_movie):
    """Stream list for a TMDB title by its IMDb id (NovaFlix movies and episodes)."""
    base = (base or DEFAULT_BASE).rstrip("/")
    if is_movie:
        return f"{base}/stream/movie/{imdb_id}.json"
    return f"{base}/stream/series/{imdb_id}:{int(season)}:{int(episode)}.json"


def flag_languages(text):
    """Language codes for the flags in Torrentio's languages line, in order, without repeats."""
    out = []
    for flag in _FLAG.findall(text or ""):
        code = FLAGS.get(flag)
        if code and code not in out:
            out.append(code)
    return out


def _audio(release, file_name, languages, titles=None):
    """English-dub evidence only (DEC-025).

    Flags alone are NOT evidence: on subtitle-only releases Torrentio lists the
    subtitle languages as flags ("Multi Subs / 🇬🇧 / 🇷🇺 ...", live 2026-10-11).
    Torrentio writes "Dubbed" only when an audio dub is present.
    """
    dubbed = bool(re.search(r"\bdubbed\b", languages, re.I))
    text = matcher.without_titles(f"{release} {file_name or ''}", titles)
    if matcher.other_language_only(text):
        return None  # the 🇬🇧 flag can come from English subtitles ("[SUB PT-BR ENG]")
    if dubbed and "🇬🇧" in languages:
        return "dub"
    stated = matcher.audio_of(text)
    if stated:
        return stated
    if dubbed and re.search(r"dual audio", languages, re.I):
        return "dual"
    return None


def parse_streams(data, number, absolute=None, tvdb=None, is_movie=False, titles=None):
    out = []
    for stream in (data or {}).get("streams") or []:
        info_hash = (stream.get("infoHash") or "").lower()
        if not re.fullmatch(r"[0-9a-f]{40}", info_hash):
            continue
        lines = (stream.get("title") or "").split("\n")
        release = lines[0].strip() if lines else ""
        hints = stream.get("behaviorHints") or {}
        path = lines[1].strip() if len(lines) > 1 and "👤" not in lines[1] else None
        file_name = hints.get("filename") or path
        stats_index = next((i for i, l in enumerate(lines) if "👤" in l or "💾" in l), None)
        stats = lines[stats_index] if stats_index is not None else ""
        # Languages follow the stats line; file names (which may contain "/") come before it.
        languages = " ".join(lines[stats_index + 1:]) if stats_index is not None else ""

        # The line in the title carries the folders too: "Season 2/Episode 01.mkv".
        in_folder = path if path and file_name and path.endswith(file_name) else file_name
        file_rel = matcher.parse(in_folder or release, titles)
        pack_rel = matcher.parse(release, titles)
        if is_movie:
            verdict = not file_rel.is_extra  # the film itself, never its extras
        else:
            verdict = matcher.matches(file_rel, number, absolute, tvdb)
        if verdict is False:
            continue  # aggregator offered a file for a different episode

        seeders = re.search(r"👤\s*(\d+)", stats)
        site = re.search(r"⚙️\s*(\S+)", stats)
        resolution_hint = (stream.get("name") or "").split("\n")[-1]
        out.append(Candidate(
            origin="torrentio",
            release_name=release or (file_name or "?"),
            info_hash=info_hash,
            file_name=file_name,
            file_idx=stream.get("fileIdx") if isinstance(stream.get("fileIdx"), int) else None,
            size_bytes=parse_size(stats),
            seeders=int(seeders.group(1)) if seeders else None,
            site=site.group(1) if site else None,
            resolution=file_rel.resolution or pack_rel.resolution or matcher.parse(resolution_hint).resolution,
            codec=file_rel.codec or pack_rel.codec,
            release_group=pack_rel.group or file_rel.group,
            audio=_audio(release, file_name, languages, titles),
            # A "Subs" line lists subtitle languages: its flags say nothing about the audio.
            languages=[] if re.search(r"\bsubs?\b", languages, re.I) else flag_languages(languages),
            match="exact" if verdict else "best_guess",
        ))
    return out
