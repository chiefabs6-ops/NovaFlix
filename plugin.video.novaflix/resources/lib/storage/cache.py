"""Disposable key/value cache in cache.db (DEC-034).

Kept in its own file so "Clear cache" can never touch user.db. If the file
is damaged it is deleted and rebuilt — losing a cache is harmless. A file that is
only locked or cannot be opened is left alone: this Cache then works in memory.
"""

import json
import os
import sqlite3
import time

from resources.lib.kodi import log

CACHE_DB = "cache.db"
_clock = time.time

_SCHEMA = "CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL, expires_at REAL NOT NULL)"


def _damaged(exc):
    """Plain corruption ("malformed", "not a database") is DatabaseError itself; its subclasses
    (locked, cannot open, misuse, constraint) say nothing about the file."""
    return type(exc) is sqlite3.DatabaseError


class Cache:
    def __init__(self, directory):
        self._path = os.path.join(directory, CACHE_DB)
        self._rebuilt = False
        self._in_memory = False
        self._conn = self._open()

    def _open(self):
        try:
            return self._connect(self._path)
        except sqlite3.OperationalError as exc:  # locked or cannot open: never delete
            return self._memory(exc)
        except sqlite3.DatabaseError as exc:
            if not _damaged(exc):
                raise
            return self._recreate()

    def _recreate(self):
        log.warning("cache.db unreadable; recreating it")
        self._rebuilt = True
        try:
            for suffix in ("", "-wal", "-shm"):  # the database first: if it is in use, nothing goes
                if os.path.exists(self._path + suffix):
                    os.remove(self._path + suffix)
            return self._connect(self._path)
        except (OSError, sqlite3.DatabaseError) as exc:  # Windows: open elsewhere
            return self._memory(exc)

    def _memory(self, exc):
        log.warning(f"cache.db not usable ({type(exc).__name__}: {exc}); caching in memory")
        self._in_memory = True
        return self._connect(":memory:")

    def _connect(self, path):
        conn = sqlite3.connect(path, timeout=5, isolation_level=None)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute(_SCHEMA)
        except sqlite3.DatabaseError:
            conn.close()  # Windows cannot delete a file that is still open
            raise
        return conn

    def _run(self, action):
        """action(connection). Damage found now: rebuild once and run it on the empty cache."""
        try:
            return action(self._conn)
        except sqlite3.DatabaseError as exc:
            if not _damaged(exc):
                raise
            self._conn.close()
            self._conn = self._memory(exc) if self._rebuilt else self._recreate()
            return action(self._conn)

    def _write(self, sql, args):
        try:
            self._run(lambda conn: conn.execute(sql, args))
        except sqlite3.OperationalError as exc:
            log.warning(f"cache write skipped: {exc}")

    def get(self, key, default=None):
        try:
            row = self._run(lambda conn: conn.execute(
                "SELECT value, expires_at FROM kv WHERE key = ?", (key,)).fetchone())
        except sqlite3.OperationalError as exc:
            log.warning(f"cache read skipped: {exc}")
            return default
        if row is None or row[1] <= _clock():
            return default
        try:
            return json.loads(row[0])
        except (ValueError, TypeError):  # damage inside one value: only that value is lost
            self.delete(key)
            return default

    def set(self, key, value, ttl):
        self._write("INSERT OR REPLACE INTO kv (key, value, expires_at) VALUES (?, ?, ?)",
                    (key, json.dumps(value), _clock() + ttl))

    def delete(self, key):
        self._write("DELETE FROM kv WHERE key = ?", (key,))

    def purge_expired(self):
        return self._run(lambda conn: conn.execute("DELETE FROM kv WHERE expires_at <= ?", (_clock(),)).rowcount)

    def vacuum(self):
        self._run(lambda conn: conn.execute("VACUUM"))

    def clear(self):
        """Raises sqlite3.Error when the file could not be cleared."""
        self._run(lambda conn: (conn.execute("DELETE FROM kv"), conn.execute("VACUUM")))
        if self._in_memory:  # never say "cleared" when the file was not
            raise sqlite3.OperationalError("cache.db is in use")

    def close(self):
        self._conn.close()
