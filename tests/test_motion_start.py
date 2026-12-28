"""The video start screen (gui/start.py, novaflix-start.xml): "The line" (planning/decisions.md DEC-074)."""

import os
import xml.etree.ElementTree as ET

import pytest
import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin

from resources.lib import media, router
from resources.lib.gui import start, start_look
from resources.lib.kodi import handover, ui
from resources.lib.playback.monitor import HANDOFF_PROPERTY
from resources.lib.views import play

LAYOUT = os.path.join(os.path.dirname(__file__), "..", "plugin.video.novaflix", "resources", "skins", "Default", "1080i",
                      "novaflix-start.xml")
PICTURE = "https://pictures.example/fool.jpg"
FOOL = media.Title(media_type="tv", tmdb_id=6, title="Fool Night", backdrop=PICTURE)
LOOK = start_look.look_of(FOOL, 1, 6, "The night train")
BACK, LEFT = xbmcgui.Action(92), xbmcgui.Action(1)
SPINNER = "ActivateWindow(busydialognocancel)"


@pytest.fixture(autouse=True)
def look(monkeypatch):
    xbmcaddon.settings.update(novaflix_look=True, animations=0)
    monkeypatch.setattr(xbmc.Monitor, "waits_before_abort", 10 ** 6)


ANNOUNCED = '{"type": "tv", "id": 6, "season": 1, "episode": 6, "start": 1}'


class Kodi:
    """Plays the part of Kodi: script[n] runs at the n-th wait of the screen. As the real one, it only takes note of a stream
    to play; asks, opens and shows come one after the other."""

    def __init__(self, monkeypatch, script):
        self.now, self.waits, self.player, self.script = 0.0, 0, None, script
        outer = self

        class Player(start._Player):
            def __init__(self):
                super().__init__()
                outer.player = self

        def wait(monitor, seconds=0):
            outer.now += seconds
            outer.waits += 1
            step = outer.script.get(outer.waits)
            return bool(step and step(outer))
        monkeypatch.setattr(start, "_Player", Player)
        monkeypatch.setattr(xbmc.Monitor, "waitForAbort", wait)
        monkeypatch.setattr(start, "_clock", lambda: outer.now)

    def start(self):
        ui.set_window_property(HANDOFF_PROPERTY, ANNOUNCED)
        ui.play("https://store.example/x.mkv", {}, {}, "plugin://x", announced=ANNOUNCED)
        self.key = xbmc.Player.played[-1][0].partition("key=")[2].partition("&")[0]
        assert xbmc.Player.played[-1][0].endswith("&start=1")   # how the service knows whose video it is

    def play(self, resume_s=0):
        return start.Screen(LOOK).play(self.start, ANNOUNCED, resume_s)


def window():
    return next(d for d in xbmcgui.xml_dialogs if d.xml_file == "novaflix-start.xml")


def asks(kodi):
    play.ready(router.Request(handle=9, path="play/ready", params={"key": kodi.key}))


def opens(kodi):
    asks(kodi)
    kodi.player.onPlayBackStarted()
    xbmc.Player.playing = True


def opens_waiting(kodi):
    """Kodi had the stream already; now it is its turn."""
    kodi.player.onPlayBackStarted()


def shows(kodi):
    if not kodi.player.opening:
        opens(kodi)
    kodi.player.onAVStarted()


def fails(kodi):
    xbmc.Player.playing = False
    kodi.player.onPlayBackStopped()


def back(kodi):
    window().onAction(BACK)


def test_it_stays_until_the_video_shows_then_opens(monkeypatch):
    seen = []
    kodi = Kodi(monkeypatch, {3: shows, 4: lambda k: seen.append((window().properties["stage"], window().closed))})
    assert kodi.play() is True
    assert seen == [("open", False)] and window().closed and xbmc.Player.stops == 0
    assert window().properties == {"title": "Fool Night", "size": "big", "line": "S1 E6 · The night train", "art": PICTURE,
                                   "banner": "", "stage": "open"}


@pytest.mark.parametrize("change", [{"animations": 1}, {"novaflix_look": False}, None])
def test_calm_and_kodis_own_look_keep_the_spinner(change):
    xbmcaddon.settings.update(change or {})
    screen, ran = start.Screen(LOOK if change else None), []
    with screen.loading():
        assert xbmc.builtins_executed == [SPINNER]
    assert screen.play(lambda: ran.append(1), ANNOUNCED) is True and ran == [1]
    assert not xbmcgui.xml_dialogs


def test_back_before_kodi_asked_for_the_stream_means_it_gets_none(monkeypatch):
    """The review, 2026-12-24: the video started behind the source list, and music that played was stopped instead."""
    xbmc.Player.playing = True   # music
    kodi = Kodi(monkeypatch, {2: lambda k: window().onAction(LEFT), 3: back})
    assert kodi.play() is False and window().closed and kodi.waits == 3
    assert ui.back_is_held()   # a second quick Back is not for the page
    asks(kodi)
    assert xbmcplugin.resolved[-1][:2] == (9, False) and xbmc.Player.stops == 0
    assert HANDOFF_PROPERTY not in xbmcgui.window_properties   # and the next video is not this episode


def test_back_in_the_very_moment_kodi_asks(monkeypatch):
    kodi = Kodi(monkeypatch, {})
    kodi.start()
    take = handover.take

    def between(key):
        stream = take(key)
        assert handover.call_off(ANNOUNCED) is False   # the stream is gone already: "Kodi is opening it"
        return stream
    monkeypatch.setattr(handover, "take", between)
    asks(kodi)
    assert xbmcplugin.resolved[-1][:2] == (9, False) and HANDOFF_PROPERTY not in xbmcgui.window_properties


def test_back_while_kodi_opens_it_leaves_the_stop_to_the_service(monkeypatch):
    """A stop now would hold Kodi's whole screen until the server answers."""
    kodi = Kodi(monkeypatch, {3: opens, 6: back})
    assert kodi.play() is False and window().closed and xbmc.Player.stops == 0
    assert handover.called_off(ANNOUNCED) and not handover.called_off(ANNOUNCED.replace("1}", "2}"))


def test_back_as_it_opens_stops_the_video_but_opens_no_list(monkeypatch):
    kodi = Kodi(monkeypatch, {2: shows, 3: back})
    assert kodi.play() is True and xbmc.Player.stops == 1


def test_a_slow_device_keeps_the_screen(monkeypatch):
    """A Fire TV stick can need seconds to ask for the stream and to open it (the review: it closed after 1 s)."""
    def begins(k):
        k.player.onPlayBackStarted()
        xbmc.Player.playing = True
        began.append(k.now)
    began = []
    kodi = Kodi(monkeypatch, {600: asks, 800: begins, 1000: shows})
    assert kodi.play() is True and window().properties["stage"] == "open" and began[0] > 11 and kodi.now > 14


@pytest.mark.parametrize("script,least,most", [
    ({4: opens, 8: fails}, 0.1, 0.5),             # it says that it could not
    ({4: opens, 8: lambda k: setattr(xbmc.Player, "playing", False)}, 1, 2)])   # it says nothing
def test_a_stream_that_does_not_come_leaves_nothing_on_the_screen(monkeypatch, script, least, most):
    kodi = Kodi(monkeypatch, script)
    assert kodi.play() is True   # Kodi and the service tell the owner
    assert window().closed and window().properties["stage"] == "2" and least < kodi.now < most


class Stopped:
    """The Monitor of a call Kodi stops."""

    def waitForAbort(self, seconds):
        return True


def test_a_back_that_reached_kodis_own_spinner_shows_the_list_again(monkeypatch):
    """Kodi drops the start then and stops the call that fetches the stream (seen on the PC, 2026-12-24)."""
    def asks_and_is_stopped(k):
        play.ready(router.Request(handle=9, path="play/ready", params={"key": k.key}, stopped=Stopped()))
    kodi = Kodi(monkeypatch, {10: asks_and_is_stopped})
    assert kodi.play() is False and window().closed and kodi.waits <= 11
    assert xbmcplugin.resolved[-1][:2] == (9, False) and HANDOFF_PROPERTY not in xbmcgui.window_properties


def test_a_stream_kodi_never_asks_for_shows_the_list_again(monkeypatch):
    """A Back on Kodi's spinner while it still prepares the call: that call never runs (the review, 2026-12-25)."""
    kodi = Kodi(monkeypatch, {})
    assert kodi.play() is False and window().closed and 12 < kodi.now < 13
    assert HANDOFF_PROPERTY not in xbmcgui.window_properties and not handover.is_waiting()


def test_a_start_kodi_dropped_without_a_word_shows_the_list_again(monkeypatch):
    kodi = Kodi(monkeypatch, {10: asks})
    assert kodi.play() is False and window().closed and 10 < kodi.now < 11
    assert handover.called_off(ANNOUNCED)   # should it start after all, the service stops it
    assert HANDOFF_PROPERTY not in xbmcgui.window_properties   # and it is not the next video's


def test_a_second_pick_waits_for_a_slow_first_one(monkeypatch):
    """The review, 2026-12-24: Back from a source that hung, another one picked, and that was thrown out after 4 s. Kodi opens
    one stream at a time: the second one begins when the first has answered."""
    xbmc.Player.playing = True                # the first one still opens
    kodi = Kodi(monkeypatch, {10: asks, 1500: lambda k: k.player.onAVStarted(),   # the first one, at last: not ours
                              1600: opens_waiting, 1700: shows})
    assert kodi.play() is True and window().properties["stage"] == "open" and kodi.now > 20
    assert not handover.called_off(ANNOUNCED)


def test_a_spinner_left_by_an_earlier_start_is_closed_first(monkeypatch):
    """Kodi 20 ends itself when a second one opens over it."""
    xbmc.cond_visibility[start.KODI_SPINNER] = True
    kodi, played = Kodi(monkeypatch, {3: lambda k: xbmc.cond_visibility.clear(), 6: shows}), []
    begin = kodi.start
    monkeypatch.setattr(kodi, "start", lambda: (played.append(xbmc.getCondVisibility(start.KODI_SPINNER)), begin()))
    assert kodi.play() is True and played == [False]


def test_the_last_few_called_off_starts_are_remembered():
    first, second = ANNOUNCED, ANNOUNCED.replace("1}", "2}")
    handover.call_off(first)
    handover.call_off(second)
    assert handover.called_off(first) and handover.called_off(second) and not handover.called_off("")
    for n in range(3, 9):
        handover.call_off(ANNOUNCED.replace("1}", f"{n}}}"))
    assert not handover.called_off(first)


def test_it_never_stays_for_ever_and_goes_when_kodi_closes(monkeypatch):
    kodi = Kodi(monkeypatch, {3: opens})
    kodi.play()
    assert window().closed and 60 <= kodi.now < 62
    xbmcgui.xml_dialogs.clear()
    kodi = Kodi(monkeypatch, {5: lambda k: True})
    kodi.play()
    assert window().closed and kodi.waits == 5


def test_kodis_own_spinner_is_closed(monkeypatch):
    def spinner(k):
        xbmc.cond_visibility[start.KODI_SPINNER] = True
    kodi = Kodi(monkeypatch, {2: spinner, 3: shows})
    kodi.play()
    assert "Dialog.Close(busydialog,true)" in xbmc.builtins_executed and SPINNER not in xbmc.builtins_executed


def test_it_opens_at_the_saved_position(monkeypatch):
    def at(seconds, caching=False):
        def step(k):
            xbmc.Player.time, xbmc.cond_visibility["Player.Caching"] = seconds, caching
            seen.append(window().properties["stage"])
        return step
    seen = []
    # it jumps, has no picture there yet, and then plays on
    kodi = Kodi(monkeypatch, {1: shows, 20: at(720.0, True), 30: at(720.0), 40: at(720.1), 50: at(720.5), 51: at(720.6)})
    kodi.play(resume_s=720)
    assert seen == ["2", "2", "2", "2", "open"]
    xbmc.Player.time = 0.0
    xbmcgui.xml_dialogs.clear()
    kodi = Kodi(monkeypatch, {1: shows})
    kodi.play(resume_s=720)   # the jump never comes
    assert window().closed and kodi.now < 8


def test_an_error_closes_the_screen_before_its_message():
    screen = start.Screen(LOOK)
    with pytest.raises(ValueError):
        with screen.loading():
            assert not window().closed and SPINNER not in xbmc.builtins_executed
            raise ValueError
    assert window().closed


@pytest.mark.parametrize("answer", [None, ValueError])
def test_back_while_the_service_is_asked_counts_whatever_it_answers(answer):
    """No "download it?" after a Back."""
    screen = start.Screen(LOOK)
    with pytest.raises(start.CalledOff):
        with screen.loading():
            window().onAction(BACK)
            if answer:
                raise answer
    assert window().closed


def test_an_error_while_kodi_takes_the_stream_is_not_lost(monkeypatch):
    Kodi(monkeypatch, {})

    def breaks():
        raise RuntimeError("no")
    with pytest.raises(RuntimeError):
        start.Screen(LOOK).play(breaks, ANNOUNCED)
    assert window().closed


def test_the_line_moves_on_when_the_service_has_the_stream(monkeypatch):
    kodi = Kodi(monkeypatch, {})
    screen, seen = start.Screen(LOOK), []
    with screen.loading():
        seen.append(window().properties["stage"])
    kodi.script = {kodi.waits + 1: lambda k: seen.append(window().properties["stage"]), kodi.waits + 2: shows}
    screen.play(kodi.start, ANNOUNCED)
    assert seen == ["1", "2"] and len(xbmcgui.xml_dialogs) == 1


def test_what_a_film_and_an_episode_show():
    film = media.Title(media_type="movie", tmdb_id=9, title="Dune: Part Three", year=2026, backdrop=PICTURE)
    assert start_look.look_of(film, None, None, None) == {"title": "Dune: Part Three", "size": "big", "line": "2026", "art": PICTURE,
                                                          "banner": None}
    film.year, film.title, film.backdrop = None, "x" * 37, None
    assert start_look.look_of(film, None, None, None) == {"title": "x" * 37, "size": "", "line": "", "art": None, "banner": None}
    assert start_look.look_of(FOOL, 0, 2, None)["line"] == "S0 E2"


# -- the layout --------------------------------------------------------------------------------------------------------

OPEN = "String.IsEqual(Window.Property(stage),open)"


def controls():
    return list(ET.parse(LAYOUT).getroot().iter("control"))


def moves(condition=""):
    return [a for c in controls() for a in c.findall("animation") if condition in (a.get("condition") or "")]


def test_the_halves_show_one_picture_and_leave_nothing_behind():
    clips = [c for c in controls() if c.get("type") == "grouplist"]
    assert [(c.findtext("top"), c.findtext("height")) for c in clips] == [("0", "540"), ("540", "540")]
    pictures = [c for c in controls() if "Property(art)" in (c.findtext("texture") or "")]
    assert [(c.findtext("top"), c.findtext("height"), c.findtext("aspectratio")) for c in pictures] == [
        ("0", "1080", "scale"), ("-540", "1080", "scale")]
    ends = [int(a.get("end").split(",")[1]) for a in moves(OPEN) if a.get("effect") == "slide"]
    assert len(ends) == 2 and ends[0] < -540 and ends[1] > 540
    # the drift zooms around the line where they meet, so no gap opens there while it loads
    drifts = [(a, e) for a in moves() for e in a.findall("effect") if e.get("time") == "9000"]
    assert len(drifts) == 2 and all(e.get("center") == "960,540" and e.get("end") == "100" for _, e in drifts)
    # Kodi would play it back for as long as it ran before the window goes, and take the keys all that time
    assert all(a.get("reversible") == "false" for a, _ in drifts)


def test_the_screen_is_open_before_the_window_goes():
    ends = [int(a.get("time")) + int(a.get("delay")) for a in moves(OPEN) if a.get("time") != "6000"]
    assert 800 < max(ends) < start.OPENING_S * 1000


def test_the_line_is_full_when_the_video_is_ready():
    steps = [a for a in moves() if a.get("effect") == "zoom" and a.get("condition") and a.get("time") in ("6000", "200")]
    width = 1.0
    for a in steps:
        width *= float(a.get("end").split(",")[0]) / 100
    assert len(steps) == 3 and abs(width - 1) < .01


def test_the_banner_ends_above_the_title():
    banner = next(c for c in controls() if "Property(banner)" in (c.findtext("texture") or ""))
    title = next(c for c in controls() if "Property(title)" in (c.findtext("label") or ""))
    assert int(banner.findtext("top")) + int(banner.findtext("height")) <= int(title.findtext("top"))


def test_nothing_takes_focus_and_the_words_stay_in_their_half():
    assert not [c for c in controls() if c.get("type") in ("button", "list", "edit") or c.get("id")]
    words = [c for c in controls() if c.get("type") == "label"]
    assert len(words) == 2
    for c in words:
        top, height = int(c.findtext("top")), int(c.findtext("height"))
        assert top + height <= 540 or top >= 540


def test_the_line_is_white_only_when_the_video_is_ready():
    found = controls()
    white = [c for c in found if c.get("type") == "image" and c.find("texture").get("colordiffuse") == "FFFFFFFF"]
    [flash] = [g for g in found if g.findtext("visible") == OPEN]
    assert len(white) == 2 and all(c in list(flash) for c in white)
