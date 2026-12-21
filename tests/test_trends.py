"""What people are checking: counts only, and nothing under 10 ever published (offline)."""

import json

import pytest

pytest.importorskip("yaml")

from shineeye_hunter.bot import trends
from shineeye_hunter.bot.config import BotConfig
from shineeye_hunter.bot.service import Bot, trends_path
from shineeye_hunter.bot.whatsapp import IncomingMessage

SCAM = "INEC grant: pay N2,000 processing fee and send your BVN to claim N50,000. Forward to 10 groups!"


def bot(tmp_path):
    return Bot(BotConfig(db=str(tmp_path / "bot.db"), hash_salt=b"s", scan=False, reply_mode="text"))


def test_a_checked_scam_counts_its_categories_and_nothing_else(tmp_path):
    b = bot(tmp_path)
    b.respond(IncomingMessage("m1", "2348011112222", "text", SCAM))
    rows = b.store.trend_rows()
    cats = {key for _, kind, key, _ in rows if kind == "category"}
    assert {"asks_for_money", "asks_for_personal_data"} <= cats
    raw = b""
    for f in tmp_path.iterdir():
        raw += f.read_bytes()
    for private in (b"processing fee", b"N50,000", b"2348011112222", b"Forward to 10"):
        assert private not in raw


def test_weekly_counts_under_ten_are_never_published():
    rows = [("2026-12-14", "category", "asks_for_money", 9), ("2026-12-15", "category", "asks_for_money", 1),
            ("2026-12-21", "category", "asks_for_money", 9), ("2026-12-21", "verdict", "DANGEROUS", 3)]
    out = {(r["week"], r["key"]): r["count"] for r in trends.weekly(rows)}
    assert out == {("2026-12-14", "asks_for_money"): 10, ("2026-12-21", "asks_for_money"): None,
                   ("2026-12-21", "DANGEROUS"): None}


def test_the_file_is_checked_again_when_read(tmp_path):
    path = tmp_path / "trends.json"
    path.write_text(json.dumps({"rows": [
        {"week": "2026-12-14", "kind": "category", "key": "asks_for_money", "count": 3},     # tampered: under 10
        {"week": "2026-12-14", "kind": "category", "key": "whatever", "count": 50},          # unknown category
        {"week": "not a date", "kind": "verdict", "key": "SAFE", "count": 50},
        {"week": "2026-12-14", "kind": "verdict", "key": "SAFE", "count": 50}]}))
    assert trends.read(path) == [{"week": "2026-12-14", "kind": "category", "key": "asks_for_money", "count": None},
                                 {"week": "2026-12-14", "kind": "verdict", "key": "SAFE", "count": 50}]
    assert trends.read(tmp_path / "missing.json") == []


def test_bot_writes_the_publishable_file(tmp_path):
    b = bot(tmp_path)
    for i in range(12):
        b.respond(IncomingMessage(f"m{i}", f"23480{i:08d}", "text", SCAM))
    b._trends_written = float("-inf")
    b.respond(IncomingMessage("last", "2348099999999", "text", "hello"))
    rows = json.loads(trends_path(b.config.db).read_text())["rows"]
    money = [r for r in rows if r["key"] == "asks_for_money"]
    assert money and money[0]["count"] == 12
    assert all(r["count"] is None or r["count"] >= 10 for r in rows)


def test_sync_publishes_only_the_file_never_the_bot_database(tmp_path, monkeypatch, capsys):
    from shineeye_hunter.cli import main
    from shineeye_hunter.db import HitStore
    from shineeye_hunter.scorer import score_domain
    from shineeye_hunter import sync_cli

    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).parent))
    from test_sync import KEY, FakeSupabase

    db = tmp_path / "hits.db"
    HitStore(db).save(score_domain("inec-pvc-portal.xyz"))
    bot_dir = tmp_path / "bot"
    bot_dir.mkdir()
    (bot_dir / "shineeye_bot.db").write_bytes(b"not a database: the sync must not open it")
    trends.write_atomically(bot_dir / "trends.json", [
        {"week": "2026-12-14", "kind": "category", "key": "asks_for_money", "count": 14},
        {"week": "2026-12-14", "kind": "category", "key": "fake_portal_link", "count": None}])
    fake = FakeSupabase()
    monkeypatch.setattr(sync_cli, "make_client", lambda url, key: fake.client())
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", KEY)
    monkeypatch.setenv("SHINEEYE_BOT_DB", str(bot_dir / "shineeye_bot.db"))
    assert main(["sync", "--db", str(db), "--no-files"]) == 0
    sent = list(fake.tables["check_trends"].values())
    assert sorted((r["key"], r["count"]) for r in sent) == [("asks_for_money", 14), ("fake_portal_link", None)]
    assert "2 weekly count(s) published" in capsys.readouterr().out


def test_privacy_metrics_find_no_text_or_number(tmp_path):
    import importlib.util
    from pathlib import Path

    script = Path(__file__).parent.parent / "eval" / "privacy_metrics.py"
    spec = importlib.util.spec_from_file_location("privacy_metrics", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    out = tmp_path / "pm.md"
    assert module.main(["--out", str(out)]) == 0
    text = out.read_text()
    assert "found in the database files: **none**" in text and "(k): **10**" in text
