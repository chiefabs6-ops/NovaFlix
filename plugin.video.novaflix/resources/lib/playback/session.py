"""What the player monitor should do while one NovaFlix movie or episode plays.

Pure timing logic (no Kodi calls) so it can be tested with fake clocks:
- save the position every SAVE_EVERY_S (DEC-028; crash loses <= 30 s),
- offer Skip intro / Skip ending from chapters named like the opening or the credits (no online times yet),
- offer Up next at the ending's start, at a "Credits" chapter or the last chapter near the end
  (Kodi's chapters, see chapter()), or UPNEXT_FALLBACK_S before the end (DEC-030);
  offered earlier than that and not cancelled, it comes back for the last UPNEXT_FALLBACK_S (owner, 2026-12-24);
  when Up next uses the ending's start it replaces the Skip ending button.
"""

import re

SAVE_EVERY_S = 30
UPNEXT_FALLBACK_S = 90
MIN_UPNEXT_DURATION_S = 5 * 60    # no Up next on very short clips
SKIP_LEAD_S = 3                   # don't offer a skip in its last seconds
LAST_CHAPTER_WINDOW_S = 10 * 60   # last chapter: at its start when it begins within this of the end, else this long before the end
# At the start of the name (after "12." or "Chapter 12:"), so "Never-Ending Night" is no ending.
CREDITS = re.compile(r"\b(?:end|closing|final)\s*credits?\b|^\s*(?:chapter\s*)?\d*[\s.:)-]*"
                     r"(?:credits?|ending|outro|end\s*titles?)\b", re.I)
# Chapter names releases use for the opening (owner, 2026-11-08). "Opening Credits" is an opening.
OPENING = re.compile(r"^\s*(?:op|opening|intro|introduction|title\s*sequence|main\s*titles?)\b", re.I)
INTRO = re.compile(r"^\s*(?:intro|introduction)\b", re.I)  # can be a cold open, with the titles still to come
FILE = "file"   # a My TorBox file: no title is known, nothing is saved


class Session:
    """A TMDB movie (season 0, episode 0) or episode. Up next is the (season, episode) the library
    found, which may be in the next season."""

    def __init__(self, media_type, tmdb_id, season, episode, resume_s=0, audio=None):
        self.media_type = media_type
        self.tmdb_id = int(tmdb_id)
        self.season = int(season or 0)
        self.episode = int(episode or 0)
        self.resume_s = int(resume_s or 0)
        self.audio = audio           # "pl": picked in the Polish tab
        self.duration = 0.0
        self.position = 0.0
        self.skips = []              # [{type, start, end}]
        self.next_episode = None     # set when an Up next prompt should be offered
        self.cancelled = False       # End episode pressed: background work for this episode stops
        self.done = False            # Up next ended it: watched, wherever the credits start
        self.upnext_cancelled = False   # Cancel pressed on Up next: it does not come back
        self.upnext_at = None
        self.upnext_reason = "not prepared"   # for the log: where upnext_at came from, or why there is none
        self.current_chapter = None
        self._saved_at = None
        self._offered = set()
        self._last_call = None       # when an early Up next is offered again

    @property
    def is_file(self):
        return self.media_type == FILE

    def prepare(self, duration, skips, next_ref):
        """Called once the duration is known (after onAVStarted). next_ref: (season, episode) or None."""
        self.duration = float(duration or 0)
        self.skips = list(skips or [])
        if not next_ref:
            self.upnext_reason = "no next episode"
        elif self.duration < MIN_UPNEXT_DURATION_S:
            self.upnext_reason = f"clip too short ({int(self.duration)} s)"
        else:
            self.next_episode = tuple(next_ref)
            ending = next((s for s in self.skips if s["type"] == "ed"), None)
            if ending and ending["start"] >= self.duration / 2:
                self.upnext_at = ending["start"]
                self.upnext_reason = "ending times"
                # Up next takes the ending's place on screen; one prompt at a time.
                self.skips = [s for s in self.skips if s is not ending]
            else:
                self.upnext_at = self.duration - UPNEXT_FALLBACK_S
                self.upnext_reason = f"{UPNEXT_FALLBACK_S} s before the end, no ending times"

    def chapter(self, current, count, name, position):
        """Kodi's chapter now playing. Returns [("skip", {"type", "chapter"})] when a button is due.
        - A chapter named like the opening offers Skip intro, which jumps to the next chapter.
        - Owner, 2026-10-19: a chapter named like "Credits", or the last of several chapters when it starts
          within LAST_CHAPTER_WINDOW_S of the end, brings Up next forward. A credits chapter with no Up next
          (a film, the last episode) offers Skip ending."""
        self.current_chapter = current
        name = name or ""
        if OPENING.search(name):
            return self._chapter_skip("op", current, "intro" if INTRO.search(name) else "op")
        # Never in the first half: "Main Credits" there are the opening's.
        credits = 0 < self.duration / 2 <= position and bool(CREDITS.search(name))
        if credits and self.next_episode is None:
            return self._chapter_skip("ed", current, "ed")
        if self.next_episode is None or "upnext" in self._offered or self.upnext_at is None:
            return []
        self._move_upnext(current, count, name, position, credits)
        return []

    def _chapter_skip(self, kind, current, name):
        """name: "intro" is offered apart from "op", so an "Intro" never uses up the button of later titles."""
        if {("skip", name), ("skip", kind)} & self._offered or any(s["type"] == kind for s in self.skips):
            return []
        self._offered.add(("skip", name))
        return [("skip", {"type": kind, "chapter": current})]

    def _move_upnext(self, current, count, name, position, credits):
        last = count >= 2 and current == count
        if credits or (last and self.duration - position <= LAST_CHAPTER_WINDOW_S):
            if position < self.upnext_at:
                self.upnext_at = float(position)
                self.upnext_reason = f"chapter {name!r}" if credits else "last chapter"
        elif last:
            # A long last chapter is still the episode: offer Up next 10 minutes before the end (owner, 2026-10-19).
            if self.duration - LAST_CHAPTER_WINDOW_S < self.upnext_at:
                self.upnext_at = self.duration - LAST_CHAPTER_WINDOW_S
                self.upnext_reason = "long last chapter"

    def tick(self, position, now):
        """Events due at this moment: ("save",), ("skip", interval), ("upnext", episode)."""
        self.position = float(position)
        events = []
        if self._saved_at is None:
            self._saved_at = now
        elif now - self._saved_at >= SAVE_EVERY_S:
            self._saved_at = now
            events.append(("save",))
        for interval in self.skips:
            key = ("skip", interval["type"])
            if key not in self._offered and interval["start"] <= position < interval["end"] - SKIP_LEAD_S:
                self._offered.add(key)
                events.append(("skip", interval))
        if self.upnext_at is not None and "upnext" not in self._offered and position >= self.upnext_at:
            self._offered.add("upnext")
            events.append(("upnext", self.next_episode))
            last_call = self.duration - UPNEXT_FALLBACK_S
            if position < last_call:  # an early offer: it comes back at the end, unless the owner said Cancel
                self._last_call = last_call
        elif self._last_call is not None and position >= self._last_call:
            self._last_call = None
            if not self.upnext_cancelled:
                self.upnext_reason = f"{UPNEXT_FALLBACK_S} s before the end, again"
                events.append(("upnext", self.next_episode))
        return events

    def skip_over(self, interval, position):
        """True while the skip prompt for this interval is still useful."""
        if "chapter" in interval:
            return self.current_chapter == interval["chapter"]
        return interval["start"] <= position < interval["end"] - SKIP_LEAD_S

