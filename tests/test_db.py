from datetime import datetime, timedelta, timezone

from shineeye_hunter.db import HitStore
from shineeye_hunter.scorer import ScoreResult


def test_save_and_dedupe(tmp_path):
    store = HitStore(tmp_path / "hits.db")
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)

    assert store.save(ScoreResult("inec-pvc.xyz", 50, ["a"]), t0) is True
    assert store.save(ScoreResult("inec-pvc.xyz", 45, ["b"]), t0 + timedelta(hours=1)) is False
    assert store.all() == [("inec-pvc.xyz", 50, ["a"], t0.isoformat())]

    # Higher score updates score/reasons but keeps first_seen.
    assert store.save(ScoreResult("inec-pvc.xyz", 90, ["c"]), t0 + timedelta(hours=2)) is False
    assert store.all() == [("inec-pvc.xyz", 90, ["c"], t0.isoformat())]
    store.close()


def test_day_stats_are_counted_per_nigerian_day_and_written_in_batches(tmp_path):
    from datetime import datetime, timedelta, timezone

    from shineeye_hunter.db import DayStats, read_day_stats

    store = HitStore(tmp_path / "hits.db")
    stats = DayStats(store.conn, flush_every=60)
    start = datetime(2026, 12, 18, 22, 59, 0, tzinfo=timezone.utc)  # 23:59 in Lagos
    stats.add(12, start)
    stats.add(35, start + timedelta(seconds=30))
    assert read_day_stats(store.conn) == []  # nothing written before a minute has passed
    stats.add(5, start + timedelta(seconds=61))  # 00:00 in Lagos: the next day
    rows = {r["day"]: r for r in read_day_stats(store.conn)}
    assert rows["2026-12-18"]["checked"] == 2 and rows["2026-12-18"]["top_score"] == 35
    assert rows["2026-12-19"] == {"day": "2026-12-19", "checked": 1, "top_score": 5,
                                  "last_seen": "2026-12-18T23:00:01+00:00"}

    # A restarted hunter adds to the day instead of replacing it.
    again = DayStats(store.conn)
    again.add(20, start + timedelta(minutes=5))
    again.flush()
    rows = read_day_stats(store.conn)
    assert rows[0]["day"] == "2026-12-19" and rows[0]["checked"] == 2 and rows[0]["top_score"] == 20
    store.close()


def test_day_stats_hold_no_addresses(tmp_path):
    import sqlite3

    from shineeye_hunter.db import DayStats

    store = HitStore(tmp_path / "hits.db")
    stats = DayStats(store.conn)
    stats.add(10)
    stats.flush()
    columns = [r[1] for r in store.conn.execute("PRAGMA table_info(hunter_days)")]
    assert columns == ["day", "checked", "top_score", "last_seen"]
    store.close()

    from shineeye_hunter.db import read_day_stats

    assert read_day_stats(sqlite3.connect(tmp_path / "never-hunted.db")) == []


def test_hunter_counts_the_live_feed_only(tmp_path, monkeypatch):
    import asyncio

    from shineeye_hunter import cli
    from shineeye_hunter.db import read_day_stats

    async def feed(url, on_status=None):
        for domain in ["example.com", "example.com", "inec-pvc-portal.xyz", "news.ng"]:
            yield domain

    monkeypatch.setattr(cli, "stream_domains", feed)
    db = tmp_path / "hits.db"
    assert cli.main(["--db", str(db)]) == 0
    store = HitStore(db)
    rows = read_day_stats(store.conn)
    assert len(rows) == 1 and rows[0]["checked"] == 3  # the repeated address counts once
    assert rows[0]["top_score"] >= 40
    store.close()

    listed = tmp_path / "list.txt"
    listed.write_text("a.com\nb.com\n")
    other = tmp_path / "file.db"
    assert cli.main(["--db", str(other), "--input", str(listed)]) == 0
    store = HitStore(other)
    assert read_day_stats(store.conn) == []
    store.close()
