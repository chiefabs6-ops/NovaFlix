# plugin.video.novaflix/resources/lib/gui/loader.py
"""Background loading for the NovaFlix windows (M12): jobs run in threads so Kodi's GUI
never waits on the network; results of a cancelled generation are dropped."""

import queue
import threading

import xbmc

from resources.lib.kodi import log, ui

POOL_SIZE = 4         # page and title loads: a few at once is plenty, and the stick has little to spare
BACKGROUND_SIZE = 2   # availability checks: never ahead of what the owner asked for
IDLE_S = 1.0          # a worker with nothing to do for this long ends; the next job starts a new one


class _Pool:
    """A few threads fed from a queue, started when there is work and ended when there is none. A worker must never
    wait for ever: Kodi keeps a script alive until all its threads have ended, so NovaFlix stayed in memory after every
    close and Kodi froze when it was shut down."""

    def __init__(self, size):
        self._size = size
        self._queue = queue.Queue()
        self._threads = []
        self._lock = threading.Lock()

    def submit(self, fn):
        with self._lock:
            self._queue.put(fn)
            if len(self._threads) < self._size:
                worker = threading.Thread(target=self._work, daemon=True)
                self._threads.append(worker)
                worker.start()

    def _work(self):
        while True:
            try:
                fn = self._queue.get(timeout=IDLE_S)
            except queue.Empty:
                with self._lock:  # submit() puts under this lock too: no job can slip in unseen
                    if self._queue.empty():
                        self._threads.remove(threading.current_thread())
                        return
                continue
            try:
                fn()
            except Exception as exc:  # Loader._run reports its own errors; this is a last guard
                log.warning(f"background job failed: {type(exc).__name__}: {exc}")


_main = _Pool(POOL_SIZE)
_background = _Pool(BACKGROUND_SIZE)


def _thread(fn):
    _main.submit(fn)


def _own_thread(fn):
    """A thread of its own, for loops that run as long as a window is open (Ticker): one on the pool
    would hold a worker for good, and two open windows would leave page loads half the pool."""
    threading.Thread(target=fn, daemon=True).start()


def inline(fn):
    fn()


class Loader:
    def __init__(self, spawn=None):
        self._spawn = spawn or _thread
        self._generation = 0
        # Held while an answer is delivered; deliver() may start new loads (e.g. error -> back -> Home). Who fills a list from
        # another thread takes it too, or an answer writes on the cards that are just being replaced.
        self.lock = threading.RLock()

    def start(self, jobs, deliver, background=False):
        """background: work the owner did not ask for directly (availability checks); it runs on its own
        small pool so a screen's own load never queues behind it."""
        generation = self._generation
        spawn = _background.submit if background and self._spawn is _thread else self._spawn
        for name, job in jobs.items():
            spawn(lambda name=name, job=job: self._run(generation, name, job, deliver))

    def _run(self, generation, name, job, deliver):
        if generation != self._generation:
            return  # cancelled while it waited its turn: never run
        try:
            result, error = job(), None
        except Exception as exc:  # delivered to the screen, which reports it
            result, error = None, exc
        with self.lock:
            if generation == self._generation:
                deliver(name, result, error)

    def cancel(self):
        with self.lock:
            self._generation += 1


class Ticker:
    """Calls fn about once per interval until stopped or Kodi closes."""

    def __init__(self, fn, interval=1.0):
        self._fn = fn
        self._interval = interval
        self._stopped = False

    def start(self):
        _own_thread(self._loop)

    def _loop(self):
        monitor = xbmc.Monitor()
        while not self._stopped and not monitor.waitForAbort(self._interval):
            try:
                self._fn()
            except Exception:
                log.exception("screen ticker failed")

    def stop(self):
        self._stopped = True


SAVED_WAIT_S = 3.0    # longest wait for the service to save what was watched


class PlaybackWatch:
    """ended() is True right after video playback stops, and once more when the service has saved what was watched:
    Kodi closes the player first and tells the service a moment later."""

    def __init__(self):
        self.playing = False
        self.saved = False   # the last ended() came with the service's word that it has saved
        self._saved = ui.last_saved()
        self._wait_until = 0.0   # over(): > 0 between the end of a video and the service's word

    def ended(self):
        was, self.playing = self.playing, bool(xbmc.getCondVisibility("Player.HasVideo"))
        if self.playing:
            return False
        before, self._saved = self._saved, ui.last_saved()
        self.saved = before != self._saved
        return was or self.saved

    def over(self, wait, now):
        """ended(), and with wait only once: when the service has saved what was watched, or SAVED_WAIT_S after a video of which
        it says nothing. A move plays on what it has saved; before that the history can be some seconds old."""
        ended = self.ended()
        if self.playing:
            self._wait_until = 0.0
        elif ended and wait and not self.saved:
            self._wait_until, ended = now + SAVED_WAIT_S, False
        elif self._wait_until and now >= self._wait_until:
            ended = True
        if ended:
            self._wait_until = 0.0
        return ended


def report(error, where):
    from resources.lib import router
    try:
        raise error
    except Exception as exc:  # report_error needs an active exception for tracebacks
        router.report_error(exc, where)
