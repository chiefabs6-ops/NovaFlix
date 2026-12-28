"""Turns the owner's chosen source into a playable URL (DEC-019, DEC-020).

Hash sources: reuse a matching torrent already in the account, else
addMagnet -> wait for the file list -> select only the episode file -> info.
  downloaded                        -> unrestrict -> URL
  queued/downloading/...            -> NotReady (the view asks to download)
  magnet_error/error/virus/dead     -> delete our torrent -> BadSource
Account sources: the file is already downloaded -> unrestrict.

Never switches to another source on its own (DEC-004).
"""

import re
import time

from resources.lib import errors
from resources.lib.kodi import log
from resources.lib.sources import matcher, rdcloud

READY = "downloaded"
IN_PROGRESS = {"queued", "downloading", "compressing", "uploading"}
BROKEN = {"magnet_error", "error", "virus", "dead"}
_BROKEN_TEXT = {"magnet_error": "could not read this torrent", "error": "could not download this torrent",
                "virus": "flagged this torrent as unsafe", "dead": "found nobody sharing this torrent"}


def _broken(rd, status):
    return BadSource(f"{_svc(rd)} {_BROKEN_TEXT.get(status, 'cannot use this torrent')}")
CONVERSION_TIMEOUT_S = 30
CONVERSION_POLL_S = 2
ACCOUNT_PAGE, ACCOUNT_PAGES = 100, 20   # torrents per request, and at most this many requests
NOT_LISTED_S = 10   # TorBox answers 404 for a torrent it created a moment ago (stick 2026-11-07); wait this long

_sleep = time.sleep
_clock = time.monotonic


class BadSource(errors.NovaFlixError):
    """This source cannot be played; the owner picks another."""


BLOCKED_CODES = {35}  # infringing_file


def _blocked(exc):
    """RD refuses some torrents with HTTP 451 / error_code 35 (seen live 2026-10-11 on addMagnet)."""
    code = (exc.payload or {}).get("error_code") if isinstance(exc.payload, dict) else None
    return exc.status == 451 or code in BLOCKED_CODES


class NotReady(errors.NovaFlixError):
    """TorBox has to download it first. file_id: the file to play once it has."""

    def __init__(self, torrent_id, info, file_id=None):
        super().__init__("not downloaded yet")
        self.torrent_id = torrent_id
        self.info = info
        self.file_id = file_id


class AmbiguousFile(errors.NovaFlixError):
    """More than one file could be the episode: the owner chooses (files = [(id, path)])."""

    def __init__(self, torrent_id, files):
        super().__init__("episode file is ambiguous")
        self.torrent_id = torrent_id
        self.files = files


def _basename(path):
    return re.split(r"[\\/]", path or "")[-1].lower()


def pick_file(files, candidate, wanted):
    """File id for the episode, or raise AmbiguousFile/BadSource. Never a guess by Torrentio's file index: the order
    of TorBox's ids (they start at 0) is not documented, and the next file would play."""
    titles = getattr(wanted, "titles", None) if wanted is not None else None
    videos = [f for f in files if matcher.is_video(f.get("path", "")) and not matcher.parse(f["path"], titles).is_extra]
    if not videos:
        raise BadSource("no video files in this torrent")
    if candidate.file_name:
        target = _basename(candidate.file_name)
        exact = [f for f in videos if _basename(f["path"]) == target]
        if len(exact) == 1:
            return exact[0]["id"]
    if len(videos) == 1:
        return videos[0]["id"]
    if wanted.is_movie:
        ours = rdcloud.named_as(wanted.show, [f["path"] for f in videos])  # a pack of several films
        videos = [f for f in videos if f["path"] in ours] or videos
        return max(videos, key=lambda f: f.get("bytes") or 0)["id"]
    hits = [f for f in videos
            if matcher.matches(matcher.parse(f["path"], titles), wanted.number, wanted.absolute, wanted.tvdb)]
    if len(hits) == 1:
        return hits[0]["id"]
    raise AmbiguousFile(None, [(f["id"], f["path"].lstrip("/")) for f in (hits or videos)])


def _svc(rd):
    """Name of the playback service for messages ("TorBox")."""
    return getattr(rd, "name", "TorBox")


def link_for_file(info, file_id):
    """links[] follow the selected files in id order."""
    selected = sorted(f["id"] for f in info.get("files") or [] if f.get("selected"))
    links = info.get("links") or []
    if file_id not in selected or selected.index(file_id) >= len(links):
        raise BadSource("no stream link for this file")
    return links[selected.index(file_id)]


def unrestrict(rd, link):
    try:
        data = rd.unrestrict(link)
    except errors.AccountError as exc:
        if exc.code == 35:
            raise BadSource(f"{_svc(rd)} blocked this file") from None
        raise
    except errors.HttpError as exc:
        code = (exc.payload or {}).get("error_code") if isinstance(exc.payload, dict) else None
        if _blocked(exc):
            raise BadSource(f"{_svc(rd)} has blocked this file") from None
        if code in (16, 17, 18, 19, 24):
            raise BadSource(f"{_svc(rd)} cannot stream this file (code {code})") from None
        raise
    url = data.get("download")
    if not url:
        raise BadSource(f"{_svc(rd)} returned no stream URL")
    return url, data.get("filename")


def _wait_for_files(rd, torrent_id):
    started = _clock()
    deadline = started + CONVERSION_TIMEOUT_S
    while True:
        try:
            info = rd.torrent_info(torrent_id)
        except errors.HttpError as exc:
            # Live 2026-11-07: createtorrent at 22:09:10, mylist?id=... 404 at 22:09:11 (not listed yet).
            if exc.status != 404 or _clock() > started + NOT_LISTED_S:
                raise
            log.info(f"{_svc(rd)} has not listed the torrent yet; asking again")
            _sleep(CONVERSION_POLL_S)
            continue
        status = info.get("status")
        if status in BROKEN:
            raise _broken(rd, status)
        if status != "magnet_conversion":
            return info
        if _clock() > deadline:
            raise BadSource(f"{_svc(rd)} could not read this torrent (no peers)")
        _sleep(CONVERSION_POLL_S)


def account_torrents(rd):
    """Every torrent of the account, one page after the other. One missed here would be added again, and taken for
    NovaFlix's own."""
    seen = set()
    for page in range(ACCOUNT_PAGES):
        found = rd.torrents(limit=ACCOUNT_PAGE, offset=page * ACCOUNT_PAGE)
        new = [t for t in found if t["id"] not in seen]  # one added meanwhile moves the others a place on
        yield from new
        seen.update(t["id"] for t in new)
        if len(found) < ACCOUNT_PAGE or not new:
            return
    log.warning(f"{_svc(rd)} account has more than {ACCOUNT_PAGE * ACCOUNT_PAGES} torrents; the rest is not read")


class Resolver:
    def __init__(self, rd, added_store):
        """added_store: records torrents this add-on added (only those may be auto-removed, DEC-019)."""
        self.rd = rd
        self.added = added_store
        self.torrent_id = None  # the torrent used by the last resolve (hash sources)
        self._just_added = None  # the torrent this resolver put into the account itself
        self._wanted = False     # the owner said yes to downloading it

    def _discard(self, torrent_id, kept_too=False):
        """Remove a torrent NovaFlix added. One the owner chose to keep goes only when they say so (kept_too)."""
        if torrent_id and self.added.is_ours(torrent_id) and (kept_too or not self.added.is_kept(torrent_id)):
            try:
                self.rd.delete_torrent(torrent_id)
            except errors.NovaFlixError as exc:
                log.warning(f"could not remove torrent: {exc}")
                if getattr(exc, "status", None) != 404:
                    return  # still there: it stays NovaFlix's own, so it can be removed after playing
            self.added.forget(torrent_id)

    def _in_account(self, info_hash):
        """(id of the account's working torrent with this hash or None, whether one added now is NovaFlix's own).
        It is not when the owner already had that hash, even as a torrent that failed: TorBox can answer with the
        one it has. Nor when TorBox gave no list at all: then nobody knows."""
        ours, count = True, 0
        for t in account_torrents(self.rd):
            count += 1
            if (t.get("hash") or "").lower() != info_hash:
                continue
            if t.get("status") not in BROKEN:
                return t["id"], False
            ours = ours and self.added.is_ours(t["id"])
        listed = not getattr(self.rd, "no_list", False)
        return None, ours and listed and count < ACCOUNT_PAGE * ACCOUNT_PAGES

    def resolve(self, candidate, wanted, chosen_file_id=None, torrent_id=None):
        """Stream URL for the candidate. May raise NotReady, AmbiguousFile, BadSource."""
        if candidate.origin == "rdcloud":
            try:
                info = self.rd.torrent_info(candidate.rd_torrent_id)
            except errors.HttpError as exc:
                if exc.status != 404:
                    raise
                if not candidate.info_hash:
                    raise BadSource(f"{_svc(self.rd)} no longer has this torrent") from None
                # Gone since the list was saved (perhaps cleaned up after playing): added again below, like any source.
                log.info(f"{_svc(self.rd)} no longer has this torrent; adding it again")
            else:
                self.torrent_id = candidate.rd_torrent_id  # one of NovaFlix's own goes once it plays, like any other
                return unrestrict(self.rd, link_for_file(info, candidate.rd_file_id))

        if not torrent_id:
            torrent_id, ours = self._in_account(candidate.info_hash)
        if not torrent_id:
            try:
                torrent_id = self.rd.add_magnet(f"magnet:?xt=urn:btih:{candidate.info_hash}")
            except errors.HttpError as exc:
                if _blocked(exc):
                    raise BadSource(f"{_svc(self.rd)} has blocked this torrent") from None
                raise
            if not torrent_id:
                raise BadSource(f"{_svc(self.rd)} did not accept the torrent")
            if ours:
                self.added.remember(torrent_id, candidate.info_hash)
                self._just_added = torrent_id
        self.torrent_id = torrent_id
        try:
            info = _wait_for_files(self.rd, torrent_id)
            if info.get("status") == "waiting_files_selection":
                try:
                    file_id = (chosen_file_id if chosen_file_id is not None  # TorBox's first file is number 0
                               else pick_file(info.get("files") or [], candidate, wanted))
                except AmbiguousFile as exc:
                    exc.torrent_id = torrent_id
                    raise
                try:
                    self.rd.select_files(torrent_id, [file_id])
                except errors.HttpError as exc:
                    if _blocked(exc):
                        raise BadSource(f"{_svc(self.rd)} has blocked this torrent") from None
                    raise
                info = self.rd.torrent_info(torrent_id)
            else:
                file_id = (chosen_file_id if chosen_file_id is not None
                           else self._file_in_existing(info, candidate, wanted))
            status = info.get("status")
            if status in BROKEN:
                raise _broken(self.rd, status)
            if status != READY:
                raise NotReady(torrent_id, info, file_id)
            return unrestrict(self.rd, link_for_file(info, file_id))
        except (NotReady, AmbiguousFile):
            raise  # the owner is asked first
        except BadSource:
            self._discard(torrent_id)
            raise
        except Exception:
            self.give_up(torrent_id)  # TorBox did not answer: what was added for this source is not left behind
            raise

    def _file_in_existing(self, info, candidate, wanted):
        selected = [f for f in info.get("files") or [] if f.get("selected")]
        try:
            return pick_file(selected, candidate, wanted)
        except AmbiguousFile as exc:
            exc.torrent_id = info.get("id")
            raise

    def progress(self, torrent_id):
        """(status, percent, speed_bytes, seeders) for the download dialog."""
        info = self.rd.torrent_info(torrent_id)
        status = info.get("status")
        if status in BROKEN:
            self._discard(torrent_id)
            raise _broken(self.rd, status)
        return status, info.get("progress") or 0, info.get("speed"), info.get("seeders"), info

    def finish(self, torrent_id, candidate, wanted, info, file_id=None):
        """The stream of a torrent that has just finished downloading. file_id: the file found, or chosen by the
        owner, before the download."""
        try:
            if file_id is None or all(f.get("id") != file_id for f in info.get("files") or []):
                file_id = self._file_in_existing(info, candidate, wanted)
            return unrestrict(self.rd, link_for_file(info, file_id))
        except BadSource:
            self._discard(torrent_id)
            raise

    def give_up(self, torrent_id):
        """This source is not used after all (No to the download, Back out of the file choice, no answer from the
        service): a torrent added for it a moment ago goes, one that was there before stays."""
        if torrent_id and str(torrent_id) == str(self._just_added):
            self._discard(torrent_id)

    def download_wanted(self):
        """The owner said yes to downloading it: from now on it is theirs, and leave() does not touch it."""
        self._wanted = True

    def leave(self):
        """Back while the source was being started: a torrent added for this very start goes again."""
        if not self._wanted:
            self.give_up(self._just_added)

    def remove(self, torrent_id):
        """The owner pressed Remove."""
        self._discard(torrent_id, kept_too=True)

    def keep(self, torrent_id):
        self.added.keep(torrent_id)


