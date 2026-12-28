# plugin.video.novaflix/resources/lib/gui/start_look.py
"""What the video start screen (gui/start.py) shows for a film or an episode."""

SHORT_TITLE = 36     # up to this many letters it is written bigger


def look_of(title, season, episode, name):
    """A film: its title and year. An episode: the show's title, "S1 E4" and its name. The picture is TMDB's big one."""
    if title.is_movie:
        line = str(title.year or "")
    else:
        line = " · ".join(part for part in (f"S{season} E{episode}", name) if part)
    return {"title": title.title, "size": "big" if len(title.title) <= SHORT_TITLE else "", "line": line, "art": title.backdrop,
            "banner": None}
