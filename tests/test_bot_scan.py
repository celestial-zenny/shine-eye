"""The bot's page scan path against local fixtures in headless Chromium (offline)."""

import pytest

pytest.importorskip("yaml")
pytest.importorskip("playwright")
pytest.importorskip("PIL")

from shineeye_hunter.bot.checker import Checker, PageScanner
from shineeye_hunter.bot.store import BotStore


def public(host, port):
    # The fixture server is on 127.0.0.1, which the scanner refuses; pretend
    # it is public so the scan itself can be exercised.
    return [(None, None, None, "", ("93.184.216.34", 0))]


@pytest.fixture
def scanner(tmp_path, browser_ok):
    refs = tmp_path / "refs"
    refs.mkdir()
    # The browser's egress guard does its own lookups: allow only the fixture server.
    return PageScanner("thumbnail", references=refs, resolve=public, egress_allow=lambda ip: ip == "127.0.0.1")


def test_bot_scans_fake_inec_page(browser_ok, scanner, tmp_path):
    checker = Checker(scanner=scanner, store=BotStore(tmp_path / "bot.db"))
    verdict = checker.check(f"Verify your PVC here {browser_ok}/fake_inec.html")
    link = verdict.links[0]
    assert link.scan is not None, link.note
    assert link.scan["asks_for"], link.scan
    assert verdict.verdict in {"SUSPICIOUS", "DANGEROUS"}
    keys = [k for k, _ in verdict.reasons]
    assert "asks_personal_data" in keys or "clone_page" in keys


def test_bot_scan_of_unrelated_page(browser_ok, scanner, tmp_path):
    checker = Checker(scanner=scanner, store=BotStore(tmp_path / "bot.db"))
    verdict = checker.check(f"{browser_ok}/unrelated.html")
    assert verdict.links[0].scan is not None
    assert verdict.verdict == "NO_SIGNS"


def test_real_resolver_blocks_loopback(browser_ok, tmp_path):
    checker = Checker(scanner=PageScanner("thumbnail"), store=BotStore(tmp_path / "bot.db"))
    link = checker.check(f"{browser_ok}/fake_inec.html").links[0]
    assert link.scan is None and "public" in link.note
