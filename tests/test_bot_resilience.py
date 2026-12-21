"""Election-week resilience: limits that survive restarts, a full queue, the notice line (offline)."""

import json
import sqlite3
import threading

import pytest

pytest.importorskip("yaml")
pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from shineeye_hunter.bot.app import create_app
from shineeye_hunter.bot.config import BotConfig
from shineeye_hunter.bot.service import Bot
from shineeye_hunter.bot.whatsapp import IncomingMessage

from shineeye_hunter.bot.whatsapp import sign

SECRET = "test-app-secret"


class FakeSender:
    def __init__(self):
        self.sent = []

    def send_text(self, to, body, reply_to=None):
        self.sent.append({"to": to, "body": body, "reply_to": reply_to})


def text_message(body, msg_id="wamid.A1", sender="2348011112222"):
    return {"from": sender, "id": msg_id, "timestamp": "1760000000", "type": "text", "text": {"body": body}}


def payload(*messages):
    value = {"messaging_product": "whatsapp", "metadata": {"phone_number_id": "123"}, "messages": list(messages)}
    return {"object": "whatsapp_business_account", "entry": [{"id": "W", "changes": [{"field": "messages", "value": value}]}]}


def post(client, body):
    raw = json.dumps(body).encode()
    return client.post("/webhook", content=raw, headers={"X-Hub-Signature-256": sign(SECRET, raw),
                                                         "Content-Type": "application/json"})


def config(tmp_path, **kw):
    return BotConfig(app_secret=SECRET, hash_salt=b"salt", db=str(tmp_path / "bot.db"), scan=False,
                     reply_mode="text", **kw)


def test_database_uses_wal(tmp_path):
    Bot(config(tmp_path))
    assert sqlite3.connect(tmp_path / "bot.db").execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_wal_can_be_turned_off(tmp_path, monkeypatch):
    monkeypatch.setenv("SHINEEYE_BOT_WAL", "0")
    Bot(config(tmp_path))
    assert sqlite3.connect(tmp_path / "bot.db").execute("PRAGMA journal_mode").fetchone()[0] == "delete"


def test_rate_limit_survives_a_restart(tmp_path):
    msg = IncomingMessage("m1", "2348011112222", "text", "inec-pvc.xyz")
    first = Bot(config(tmp_path, max_per_hour=2))
    first.respond(msg)
    first.respond(msg)
    restarted = Bot(config(tmp_path, max_per_hour=2))
    assert "try again in an hour" in restarted.respond(msg).text
    other = IncomingMessage("m2", "2348099998888", "text", "inec-pvc.xyz")
    assert "try again" not in restarted.respond(other).text
    rows = sqlite3.connect(tmp_path / "bot.db").execute("SELECT * FROM bot_rate_hits").fetchall()
    assert rows and all("2348" not in str(r) for r in rows)  # hashed senders only


def test_rate_limit_window_slides(tmp_path):
    bot = Bot(config(tmp_path))
    store = bot.store
    assert store.allow_hit("h", 1, 3600, now=1000.0)
    assert not store.allow_hit("h", 1, 3600, now=2000.0)
    assert store.allow_hit("h", 1, 3600, now=4601.0)


def test_redelivery_after_a_restart_is_still_ignored(tmp_path):
    sender = FakeSender()
    cfg = config(tmp_path)
    client = TestClient(create_app(cfg, Bot(cfg, sender=sender)))
    assert post(client, payload(text_message("inec-pvc.xyz", msg_id="wamid.X"))).json()["queued"] == 1
    restarted = TestClient(create_app(cfg, Bot(cfg, sender=sender)))
    assert post(restarted, payload(text_message("inec-pvc.xyz", msg_id="wamid.X"))).json()["queued"] == 0
    assert len(sender.sent) == 1
    ids = [r[0] for r in sqlite3.connect(tmp_path / "bot.db").execute("SELECT id_hash FROM bot_seen_messages")]
    assert ids and "wamid" not in ids[0]


def test_full_queue_gets_a_busy_reply_never_silence(tmp_path):
    entered, release = threading.Event(), threading.Event()

    class SlowSender(FakeSender):
        def send_text(self, to, body, reply_to=None):
            if reply_to == "w1":  # hold the first message "in flight"
                entered.set()
                release.wait(5)
            super().send_text(to, body, reply_to)

    sender = SlowSender()
    cfg = config(tmp_path, max_queue=1)
    client = TestClient(create_app(cfg, Bot(cfg, sender=sender)))
    first = threading.Thread(target=post, args=(client, payload(text_message("inec-pvc.xyz", msg_id="w1"))))
    first.start()
    assert entered.wait(5)
    body = post(client, payload(text_message("inec-pvc.xyz", msg_id="w2"))).json()
    release.set()
    first.join(5)
    assert body == {"status": "ok", "queued": 0, "busy": 1}
    busy = [s for s in sender.sent if "very busy" in s["body"]]
    assert len(busy) == 1 and busy[0]["reply_to"] == "w2"
    assert [s["reply_to"] for s in sender.sent] == ["w2", "w1"]  # the first message was still answered
    # Once the queue has room again, messages are checked as usual.
    assert post(client, payload(text_message("inec-pvc.xyz", msg_id="w3"))).json()["queued"] == 1


def test_notice_goes_under_every_reply(tmp_path):
    sender = FakeSender()
    bot = Bot(config(tmp_path, notice="INEC's CVR portal is closed until Monday."), sender=sender)
    bot.handle(IncomingMessage("m1", "2348011112222", "text", "inec-pvc.xyz"))
    assert sender.sent[-1]["body"].endswith("\n\n📢 INEC's CVR portal is closed until Monday.")
    plain = FakeSender()
    Bot(config(tmp_path), sender=plain).handle(IncomingMessage("m2", "2348011112223", "text", "inec-pvc.xyz"))
    assert "📢" not in plain.sent[-1]["body"]


def test_settings_from_environment(monkeypatch):
    monkeypatch.setenv("SHINEEYE_HASH_SALT", "x")
    assert BotConfig.from_env().max_queue == 200 and BotConfig.from_env().notice == ""
    monkeypatch.setenv("SHINEEYE_BOT_MAX_QUEUE", "5")
    monkeypatch.setenv("SHINEEYE_NOTICE", " a \n b ")
    cfg = BotConfig.from_env()
    assert cfg.max_queue == 5 and cfg.notice == "a b"
