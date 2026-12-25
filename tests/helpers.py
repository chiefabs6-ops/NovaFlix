"""Shared test helpers: fixture loading and a scripted fake network."""

import json
import os

from resources.lib.net import http

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return json.load(f)


class Replies:
    """Answers for one route used in order; the last one repeats. Each answer is (status, body)."""

    def __init__(self, *answers):
        self.answers = list(answers)

    def next(self):
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


class FakeNet:
    """Answers requests by matching URL substrings (and optional body text).

    route("/3/tv/1396", data)
    A value that is an exception instance is raised instead.
    """

    def __init__(self):
        self.routes = []
        self.calls = []
        self.headers = []
        http.set_transport(self)

    def route(self, url_part, response, body_contains=None, status=200):
        self.routes.append((url_part, body_contains, response, status))
        return self

    def __call__(self, method, url, headers, body, timeout, context):
        text = body.decode("utf-8") if body else ""
        self.calls.append((method, url, text))
        self.headers.append(dict(headers))
        for url_part, body_contains, response, status in self.routes:
            if url_part in url and (body_contains is None or body_contains in text):
                if isinstance(response, Replies):
                    status, response = response.next()
                if isinstance(response, BaseException):
                    raise response
                return status, {}, json.dumps(response).encode("utf-8")
        raise AssertionError(f"unexpected request {method} {url} {text[:120]}")

    def count(self, url_part):
        return sum(1 for _, url, _ in self.calls if url_part in url)



def streamed():
    """(address, ListItem) of what Kodi was given to play last: the last step of ui.play, run as Kodi runs it."""
    import xbmc
    import xbmcplugin
    from resources.lib import router
    address = xbmc.Player.played[-1][0]
    route, query = address.split("?", 1)
    router.dispatch([route, "77", "?" + query])
    handle, ok, item = xbmcplugin.resolved.pop()
    assert handle == 77 and ok
    return item.path, item
