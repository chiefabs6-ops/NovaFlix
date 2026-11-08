import xbmc

from resources.lib import service_main


def test_service_runs_until_abort_and_logs_lifecycle():
    xbmc.Monitor.waits_before_abort = 2
    service_main.run()
    messages = [msg for _, msg in xbmc.log_records]
    assert any("service started" in m for m in messages)
    assert any("service stopped" in m for m in messages)


def test_log_lines_are_prefixed_with_addon_id():
    xbmc.Monitor.waits_before_abort = 0
    service_main.run()
    assert all(msg.startswith("[plugin.video.novaflix]") for _, msg in xbmc.log_records)


def test_expired_cache_rows_are_purged_once_a_day(monkeypatch):
    from resources.lib.kodi import paths
    from resources.lib.storage import cache as cache_mod
    from resources.lib.storage.cache import Cache
    now = [100_000.0]
    monkeypatch.setattr(cache_mod, "_clock", lambda: now[0])
    monkeypatch.setattr(service_main, "_clock", lambda: now[0])
    store = Cache(paths.profile_dir())
    store.set("old", 1, 10)
    store.set("fresh", 2, 10_000)
    store.close()
    now[0] += 60
    service_main.housekeeping()
    rows = lambda: Cache(paths.profile_dir())._conn.execute("SELECT key FROM kv").fetchall()
    assert ("old",) not in rows() and ("fresh",) in rows()
    purges = []
    monkeypatch.setattr(Cache, "purge_expired", lambda self: purges.append(1) or 0)
    now[0] += 3600
    service_main.housekeeping()
    assert purges == []  # done today already
    now[0] += 24 * 3600
    service_main.housekeeping()
    assert purges == [1]
