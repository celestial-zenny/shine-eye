"""SHINEEYE_LIVE_FETCH=0 (the default): the bot opens nothing, so it can run during judging safely."""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

from shineeye_hunter.bot.app import create_app
from shineeye_hunter.bot.config import BotConfig
from shineeye_hunter.bot.service import Bot
from shineeye_hunter.demo.run import NetworkBlocked, no_network
from tests.test_bot_webhook import SECRET, FakeSender, payload, post, text_message


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("SHINEEYE_HASH_SALT", "salt")
    monkeypatch.setenv("WHATSAPP_APP_SECRET", SECRET)
    monkeypatch.setenv("SHINEEYE_BOT_DB", str(tmp_path / "bot.db"))
    monkeypatch.setenv("SHINEEYE_BOT_REPLY", "text")
    monkeypatch.setenv("SHINEEYE_BOT_SCAN", "1")  # asks for scans; live fetch off must still win
    for name in ("SHINEEYE_LIVE_FETCH", "WHATSAPP_ACCESS_TOKEN", "WHATSAPP_PHONE_NUMBER_ID"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_live_fetch_is_off_by_default(env):
    config = BotConfig.from_env()
    assert config.live_fetch is False
    assert config.scan is False
    assert config.statements_refresh_hours == 0
    assert "no page is opened" in config.describe_fetch()


def test_live_fetch_on_keeps_scans(env):
    env.setenv("SHINEEYE_LIVE_FETCH", "1")
    config = BotConfig.from_env()
    assert config.live_fetch and config.scan and config.statements_refresh_hours > 0


def test_startup_logs_the_setting_once(env, caplog):
    config = BotConfig.from_env()
    with caplog.at_level(logging.INFO, logger="shineeye_hunter.bot.app"):
        create_app(config, Bot(config, sender=FakeSender()))
    assert sum("SHINEEYE_LIVE_FETCH=0" in r.getMessage() for r in caplog.records) == 1


def test_no_outbound_connection_with_live_fetch_off(env):
    config = BotConfig.from_env()
    sender = FakeSender()
    bot = Bot(config, sender=sender)
    assert bot.checker.scanner is None
    client = TestClient(create_app(config, bot))
    messages = [
        "Apply now for INEC ad-hoc jobs at https://inec-adhoc-portal.example/apply pay N2000 form fee",
        "Check your PVC here: https://inecnigeria.org.verify-ng.example and send your BVN",
        "https://pres.inecnigeria.org",
        "INEC has extended voter registration, forward to 10 groups",
    ]
    with no_network():
        for i, text in enumerate(messages):
            assert post(client, payload(text_message(text, msg_id=f"wamid.L{i}"))).status_code == 200
    assert len(sender.sent) == len(messages)  # every message got its reply, with no socket opened
    with no_network(), pytest.raises(NetworkBlocked):
        import socket
        socket.create_connection(("192.0.2.1", 443), timeout=1)  # the guard really is on


@pytest.mark.parametrize("argv, live_argv", [
    (["takedown", "pack", "999", "--db", "{db}"], ["takedown", "pack", "999", "--db", "{db}", "--live"]),
    (["campaigns", "enrich", "999", "--db", "{db}"], ["campaigns", "enrich", "999", "--db", "{db}", "--live"]),
])
def test_cli_warns_unless_live(tmp_path, capsys, argv, live_argv):
    from shineeye_hunter.cli import main

    db = str(tmp_path / "hits.db")
    with no_network():
        main([a.format(db=db) for a in argv])
    assert "SHINEEYE_LIVE_FETCH=0" in capsys.readouterr().err
    with no_network():
        main([a.format(db=db) for a in live_argv])
    assert "SHINEEYE_LIVE_FETCH=0" not in capsys.readouterr().err


def test_scan_cli_warns_unless_live(capsys):
    from shineeye_hunter.scan_cli import build_parser
    from shineeye_hunter.livefetch import warn_unless_live

    args = build_parser("shineeye").parse_args(["scan", "https://inec-pvc.example"])
    assert args.live is False and warn_unless_live(args.live, "shineeye scan", "the suspect site")
    assert "--live" in capsys.readouterr().err
    assert build_parser("shineeye").parse_args(["scan", "https://x.example", "--live"]).live is True
