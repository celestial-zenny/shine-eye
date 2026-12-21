"""Scanner as a separate service: the bot never opens a suspect page itself."""

import socket

import httpx
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from shineeye_hunter.bot.checker import Checker, RemoteScanner, ScanUnavailable
from shineeye_hunter.bot.config import BotConfig
from shineeye_hunter.scanner_service import create_app

SUMMARY = {"clone_score": 71, "risk_score": 88, "reasons": ["+30 INEC wording"]}


def resolver(ip):
    return lambda host, port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))]


def fake_scan(url):
    if "refuse" in url:
        raise ScanUnavailable("host does not resolve to a public address")
    if "crash" in url:
        raise RuntimeError("chromium died")
    return SUMMARY


@pytest.fixture
def client():
    return TestClient(create_app(fake_scan))


def remote(client, ip="93.184.216.34"):
    return RemoteScanner("http://testserver", http=client, resolve=resolver(ip))


def test_health(client):
    assert client.get("/health").json() == {"ok": True}


def test_scan_returns_summary(client):
    resp = client.post("/scan", json={"url": "https://inec-pvc.xyz/"})
    assert resp.status_code == 200 and resp.json() == {"summary": SUMMARY}


def test_refused_scan_is_422_with_reason(client):
    resp = client.post("/scan", json={"url": "https://refuse.example/"})
    assert resp.status_code == 422 and "public address" in resp.json()["detail"]


def test_crash_is_500_without_details(client):
    resp = client.post("/scan", json={"url": "https://crash.example/"})
    assert resp.status_code == 500 and "chromium" not in resp.text


def test_bad_requests_are_rejected(client):
    assert client.post("/scan", json={"url": "x" * 3000}).status_code == 422
    assert client.post("/scan", json={}).status_code == 422
    assert client.get("/docs").status_code == 404  # no API explorer


def test_remote_scanner_end_to_end(client):
    assert remote(client)("https://inec-pvc.xyz/") == SUMMARY


def test_remote_scanner_passes_on_refusals_and_errors(client):
    with pytest.raises(ScanUnavailable, match="public address"):
        remote(client)("https://refuse.example/")
    with pytest.raises(ScanUnavailable, match="HTTP 500"):
        remote(client)("https://crash.example/")


def test_remote_scanner_checks_the_host_before_sending(client):
    calls = []
    transport = httpx.MockTransport(lambda req: calls.append(req) or httpx.Response(200, json={"summary": {}}))
    scanner = RemoteScanner("http://scanner", http=httpx.Client(transport=transport), resolve=resolver("169.254.169.254"))
    with pytest.raises(ScanUnavailable, match="public address"):
        scanner("http://metadata.internal/")
    with pytest.raises(ScanUnavailable, match="http"):
        scanner("file:///etc/passwd")
    assert calls == []


def test_unreachable_scanner_is_a_soft_failure():
    def boom(req):
        raise httpx.ConnectError("refused")

    scanner = RemoteScanner("http://scanner", http=httpx.Client(transport=httpx.MockTransport(boom)),
                            resolve=resolver("93.184.216.34"))
    with pytest.raises(ScanUnavailable, match="unreachable"):
        scanner("https://inec-pvc.xyz/")


def test_checker_uses_remote_summary(client):
    link = Checker(scanner=remote(client)).check_link("https://inec-pvc-portal.xyz/login")
    assert link.scan == SUMMARY and link.risk == 88


def test_bot_picks_remote_scanner_from_env(tmp_path, monkeypatch):
    from shineeye_hunter.bot.service import Bot

    monkeypatch.setenv("SHINEEYE_LIVE_FETCH", "1")  # scans run only with live fetch on
    monkeypatch.setenv("SHINEEYE_SCANNER_URL", "http://shineeye-scanner")
    monkeypatch.setenv("SHINEEYE_HASH_SALT", "s")
    monkeypatch.setenv("SHINEEYE_BOT_DB", str(tmp_path / "b.db"))
    config = BotConfig.from_env()
    assert config.scanner_url == "http://shineeye-scanner" and "scanner=remote" in repr(config)
    bot = Bot(config)
    assert isinstance(bot.checker.scanner, RemoteScanner)
    assert bot.checker.scanner.url == "http://shineeye-scanner/scan"
