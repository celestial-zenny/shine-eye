"""`shineeye demo` runs end to end with no network, and offline capture never lets a request out."""

import socket

import pytest

pytest.importorskip("numpy", reason="scanner packages not installed (pip install -r requirements-clone.txt)")

from shineeye_hunter.clone.capture import offline_file
from shineeye_hunter.demo import SITES
from shineeye_hunter.demo.run import NetworkBlocked, demo_http_get, demo_resolve, no_network, prepare_out


@pytest.fixture(scope="module")
def offline_browser():
    pytest.importorskip("playwright")
    from shineeye_hunter.clone.capture import CaptureError, capture

    try:
        capture("https://reference.shineeye-demo.invalid/", timeout=15, offline_sites=SITES)
    except CaptureError as exc:
        pytest.skip(f"headless Chromium unavailable: {exc}")


def test_offline_file_serves_only_inside_the_host_directory():
    status, body, kind = offline_file(SITES, "https://inec-pvc-verify.xyz/")
    assert status == 200 and b"FABRICATED" in body and kind == "text/html"
    assert offline_file(SITES, "https://inec-pvc-verify.xyz/kit/style.css")[0] == 200
    assert offline_file(SITES, "https://inec-pvc-verify.xyz/missing.js")[0] == 404
    assert offline_file(SITES, "https://inec-pvc-verify.xyz/../inec-voter-grant.top/index.html")[0] == 404
    assert offline_file(SITES, "https://inec-pvc-verify.xyz/%2e%2e/inec-voter-grant.top/index.html")[0] == 404
    assert offline_file(SITES, "https://unknown.example/")[0] == 404
    assert offline_file(SITES, "file:///etc/passwd")[0] == 404


def test_no_network_blocks_internet_sockets_but_not_socketpairs():
    with no_network():
        with pytest.raises(NetworkBlocked):
            socket.create_connection(("192.0.2.1", 80), timeout=1)
        with pytest.raises(NetworkBlocked):
            socket.getaddrinfo("example.com", 443)
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        with pytest.raises(NetworkBlocked):
            s.connect(("192.0.2.1", 80))
        s.close()
        a, b = socket.socketpair()
        a.sendall(b"x")
        assert b.recv(1) == b"x"
        a.close(), b.close()
    assert socket.getaddrinfo is not None and socket.socket.connect.__name__ == "connect"


def test_fabricated_lookups_use_documentation_addresses():
    ip = demo_resolve("inec-pvc-verify.xyz", None)[0][4][0]
    assert ip.startswith(("203.0.113.", "198.51.100."))
    assert "fabricated" in str(demo_http_get("https://rdap.org/domain/inec-pvc-verify.xyz"))
    with pytest.raises(OSError):
        demo_resolve("inecnigeria.org", None)


def test_prepare_out_never_deletes_a_folder_it_did_not_make(tmp_path):
    (tmp_path / "keep.txt").write_text("mine")
    with pytest.raises(ValueError):
        prepare_out(tmp_path)
    assert (tmp_path / "keep.txt").exists()


def test_offline_capture_never_continues_a_request(offline_browser, monkeypatch):
    from playwright.sync_api import Route

    from shineeye_hunter.clone.capture import capture

    def forbidden(self, *args, **kwargs):
        raise AssertionError(f"route.continue_ called for {self.request.url}")

    monkeypatch.setattr(Route, "continue_", forbidden)
    page = capture("https://inec-voter-grant.top/", timeout=15, offline_sites=SITES)
    assert page.title.startswith("INEC Voter Support Grant")
    assert page.blocked_requests == ["POST https://inec-voter-grant.top/api/visit"]
    assert page.favicon and page.favicon_url.endswith("favicon.svg")
    assert [r.url for r in page.resources] == ["https://inec-voter-grant.top/assets/app.js"]


def test_demo_runs_end_to_end_offline(offline_browser, tmp_path, monkeypatch):
    from playwright.sync_api import Route

    from shineeye_hunter.demo.run import run_demo

    monkeypatch.setattr(Route, "continue_", lambda self, *a, **k: pytest.fail("request left the sandbox"))
    result = run_demo(tmp_path / "out", embedder="thumbnail", pdf=False, log=lambda _m: None)

    flagged = {h["domain"] for h in result.hits}
    assert "inec-pvc-verify.xyz" in flagged and "shop.konga.com" not in flagged
    assert not flagged & {"cvr.inecnigeria.org", "www.inecnigeria.org", "inecelectionresults.ng"}
    assert "inec.cr" not in flagged and len(flagged) == 8  # Costa Rica's INEC: below the line since C3
    assert len(result.scans) == 5 and all(s["risk_score"] >= 70 for s in result.scans)
    assert [sorted(c["sites"]) for c in result.campaigns] == [
        ["cvr-inecnigeria.site", "inec-pvc-verify.xyz", "inecnigeria-recruitment.online"]]
    verdicts = [b["verdict"] for b in result.bot]
    assert verdicts == ["DANGEROUS", "DANGEROUS", "DANGEROUS", "SAFE", "NO_SIGNS"]
    assert [b["language"] for b in result.bot] == [b["expected_language"] for b in result.bot]
    assert {p["domain"] for p in result.packs} == {"inec-pvc-verify.xyz", "inec-voter-grant.top"}
    assert len(result.refused) == 3  # unreviewed sites get no pack
    assert result.blocked_requests >= 1
    # Running again replaces its own output.
    again = run_demo(tmp_path / "out", embedder="thumbnail", pdf=False, log=lambda _m: None)
    assert len(again.scans) == 5
