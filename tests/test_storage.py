import os
import sqlite3

import pytest

from resources.lib import errors
from resources.lib.storage import cache, db, migrations

USER_TABLES = {"history", "show_prefs", "favourites", "search_history", "added_torrents"}


def table_names(conn):
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def test_user_db_is_created_with_all_tables(tmp_path):
    conn = db.open_user_db(str(tmp_path))
    assert USER_TABLES <= table_names(conn)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == len(migrations.USER_MIGRATIONS)


def test_user_db_uses_wal_and_normal_sync(tmp_path):
    conn = db.open_user_db(str(tmp_path))
    assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    assert conn.execute("PRAGMA synchronous").fetchone()[0] == 1  # NORMAL


def test_reopening_keeps_data(tmp_path):
    conn = db.open_user_db(str(tmp_path))
    conn.execute("INSERT INTO favourites (anilist_id, title, poster, added_at) VALUES (1, 'A', '', 0)")
    conn.commit()
    conn.close()
    conn = db.open_user_db(str(tmp_path))
    assert conn.execute("SELECT COUNT(*) FROM favourites").fetchone()[0] == 1


def test_migrations_apply_in_order_from_older_version(tmp_path, monkeypatch):
    path = os.path.join(str(tmp_path), "user.db")
    first = migrations.USER_MIGRATIONS[:1]
    monkeypatch.setattr(migrations, "USER_MIGRATIONS", first)
    db.open_user_db(str(tmp_path)).close()
    monkeypatch.setattr(migrations, "USER_MIGRATIONS", first + ["CREATE TABLE extra (x INTEGER);"])
    conn = db.open_user_db(str(tmp_path))
    assert "extra" in table_names(conn)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
    assert os.path.exists(path)


def test_newer_schema_is_refused_and_left_untouched(tmp_path):
    conn = db.open_user_db(str(tmp_path))
    conn.execute(f"PRAGMA user_version = {len(migrations.USER_MIGRATIONS) + 5}")
    conn.commit()
    conn.close()
    with pytest.raises(errors.SchemaTooNew):
        db.open_user_db(str(tmp_path))
    raw = sqlite3.connect(os.path.join(str(tmp_path), "user.db"))
    assert raw.execute("PRAGMA user_version").fetchone()[0] == len(migrations.USER_MIGRATIONS) + 5


def test_failed_migration_rolls_back(tmp_path, monkeypatch):
    monkeypatch.setattr(migrations, "USER_MIGRATIONS", ["CREATE TABLE a (x INTEGER);", "CREATE TABLE b (; broken"])
    with pytest.raises(sqlite3.Error):
        db.open_user_db(str(tmp_path))
    conn = sqlite3.connect(os.path.join(str(tmp_path), "user.db"))
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
    assert "b" not in table_names(conn)


class Clock:
    now = 1000.0


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "_clock", lambda: Clock.now)
    Clock.now = 1000.0
    return cache.Cache(str(tmp_path))


def test_cache_round_trip_json(store):
    store.set("k", {"a": [1, 2]}, ttl=60)
    assert store.get("k") == {"a": [1, 2]}


def test_cache_miss_returns_default(store):
    assert store.get("missing") is None
    assert store.get("missing", default=[]) == []


def test_cache_entry_expires(store):
    store.set("k", 1, ttl=60)
    Clock.now += 61
    assert store.get("k") is None


def test_cache_purge_removes_only_expired(store):
    store.set("old", 1, ttl=10)
    store.set("new", 2, ttl=1000)
    Clock.now += 11
    assert store.purge_expired() == 1
    assert store.get("new") == 2


def test_clear_cache_leaves_user_db(tmp_path, store):
    conn = db.open_user_db(str(tmp_path))
    conn.execute("INSERT INTO history (anilist_id, episode, position_s, duration_s, watched, updated_at) VALUES (1, 1, 10, 100, 0, 0)")
    conn.commit()
    store.set("k", 1, ttl=60)
    store.clear()
    assert store.get("k") is None
    assert conn.execute("SELECT COUNT(*) FROM history").fetchone()[0] == 1


def test_corrupt_cache_file_is_recreated(tmp_path):
    with open(os.path.join(str(tmp_path), "cache.db"), "wb") as f:
        f.write(b"this is not a database" * 100)
    store = cache.Cache(str(tmp_path))
    store.set("k", 1, ttl=60)
    assert store.get("k") == 1


# -- damaged, busy and concurrent files -------------------------------------------------------------

def _damage(directory):
    """A cache.db that opens fine but is broken past its first page."""
    store = cache.Cache(directory)
    store._conn.execute("BEGIN")
    for n in range(1000):
        store.set(f"k{n}", "x" * 200, 10_000)
    store._conn.execute("COMMIT")
    store._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    page = store._conn.execute("PRAGMA page_size").fetchone()[0]
    store.close()
    path = os.path.join(directory, cache.CACHE_DB)
    size = os.path.getsize(path)
    with open(path, "r+b") as f:
        f.seek(page)
        f.write(b"\x5a" * (size - page))


@pytest.mark.parametrize("first", ["get", "set", "clear", "purge_expired"])
def test_damage_found_later_rebuilds_the_cache(tmp_path, first):
    _damage(str(tmp_path))
    store = cache.Cache(str(tmp_path))
    {"get": lambda: store.get("k5"), "set": lambda: store.set("k5", 1, 60), "clear": store.clear,
     "purge_expired": store.purge_expired}[first]()
    store.set("new", 1, 60)
    store.close()
    assert cache.Cache(str(tmp_path)).get("new") == 1


def _no_wait(monkeypatch):
    connect = sqlite3.connect
    monkeypatch.setattr(cache.sqlite3, "connect", lambda *a, **k: connect(*a, **dict(k, timeout=0)))
    return connect


def test_locked_cache_is_never_deleted(tmp_path, monkeypatch):
    store = cache.Cache(str(tmp_path))
    store.set("kept", 1, ttl=600)
    store.close()
    connect = _no_wait(monkeypatch)
    other = connect(os.path.join(str(tmp_path), "cache.db"))
    other.execute("PRAGMA locking_mode=EXCLUSIVE")
    other.execute("UPDATE kv SET value = value")
    removed = []
    monkeypatch.setattr(cache.os, "remove", removed.append)
    store = cache.Cache(str(tmp_path))
    store.set("k", 1, ttl=60)
    assert store.get("k") == 1 and removed == []  # works in memory
    with pytest.raises(sqlite3.Error):
        store.clear()  # never says "cleared" when the file was not
    other.close()


def test_busy_cache_keeps_a_good_answer_and_refuses_clear(tmp_path, monkeypatch):
    connect = _no_wait(monkeypatch)
    store = cache.Cache(str(tmp_path))
    other = connect(os.path.join(str(tmp_path), "cache.db"), isolation_level=None)
    other.execute("BEGIN IMMEDIATE")
    store.set("k", 1, ttl=60)  # skipped, never raised
    store.delete("k")
    with pytest.raises(sqlite3.Error):
        store.clear()
    other.close()


def test_one_damaged_value_costs_only_that_value(store):
    store.set("good", 1, ttl=60)
    store.set("bad", 2, ttl=60)
    store._conn.execute("UPDATE kv SET value = '{half' WHERE key = 'bad'")
    assert store.get("bad") is None and store.get("good") == 1


def test_two_processes_upgrading_at_once_both_succeed(tmp_path):
    path = os.path.join(str(tmp_path), "user.db")
    first, second = db.connect(path), db.connect(path)
    steps = ["CREATE TABLE a (x)", "CREATE TABLE b (x)"]

    class Late:
        """The other process upgrades between our look at the version and our write."""
        ran = False

        def execute(self, sql, *args):
            if sql.startswith("BEGIN") and not self.ran:
                self.ran = True
                db._migrate(first, steps)
            return second.execute(sql, *args)

    db._migrate(Late(), steps)
    assert {"a", "b"} <= table_names(second)
