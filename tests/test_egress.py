"""The scanner's egress guard: pages from strangers cannot reach private addresses (SSRF).

Two local servers stand in for the internet: an "attacker" page on 127.0.0.1,
which the tests treat as public, and an "internal service" on 127.0.0.2 (cloud
metadata, an admin panel...), which must never receive a request.
"""

import http.server
import socket
import threading

import pytest

pytest.importorskip("numpy", reason="scanner packages not installed (pip install -r requirements-clone.txt)")

from shineeye_hunter.clone.egress import EgressGuard, is_public_ip, one_shot

INTERNAL_HITS: list[str] = []


class Internal(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        INTERNAL_HITS.append(self.path)
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"<title>internal secret</title>SECRET")

    def log_message(self, *args):
        pass


def _serve(handler, host):
    server = http.server.ThreadingHTTPServer((host, 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.fixture(scope="module")
def sites():
    try:
        internal = _serve(Internal, "127.0.0.2")
    except OSError:
        pytest.skip("127.0.0.2 is not usable here")
    ip_port = internal.server_address[1]
    page = f"""<!doctype html><html><head><title>Lure</title>
<link rel="icon" href="http://internal.test:{ip_port}/favicon.ico"></head><body><h1>INEC PVC portal</h1>
<img src="http://internal.test:{ip_port}/img.png"><img src="http://127.0.0.2:{ip_port}/literal.png">
<iframe src="http://internal.test:{ip_port}/frame"></iframe>
<script>fetch('http://internal.test:{ip_port}/fetch').catch(() => {{}});
try {{ new WebSocket('ws://internal.test:{ip_port}/ws'); }} catch (e) {{}}</script></body></html>"""

    class Attacker(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", f"http://internal.test:{ip_port}/latest/meta-data/")
                self.end_headers()
                return
            if self.path == "/redirect-ip":
                self.send_response(302)
                self.send_header("Location", f"http://127.0.0.2:{ip_port}/latest/meta-data/")
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(page.encode())

        def log_message(self, *args):
            pass

    attacker = _serve(Attacker, "127.0.0.1")
    yield {"attacker": attacker.server_address[1], "internal": ip_port}
    attacker.shutdown()
    internal.shutdown()


def resolve(host, port, *args, **kwargs):
    ip = {"lure.test": "127.0.0.1", "internal.test": "127.0.0.2"}.get(host, host)
    return socket.getaddrinfo(ip, port, *args, **kwargs)


def guard() -> EgressGuard:
    return EgressGuard(resolve=resolve, allow=lambda ip: ip == "127.0.0.1")


@pytest.fixture
def chromium(sites, browser_ok):
    INTERNAL_HITS.clear()
    yield
    assert INTERNAL_HITS == [], f"the internal service was reached: {INTERNAL_HITS}"


def test_is_public_ip():
    for addr in ("93.184.216.34", "2606:4700::1111"):
        assert is_public_ip(addr)
    for addr in ("127.0.0.1", "10.0.0.5", "172.16.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1",
                 "0.0.0.0", "::1", "fe80::1", "fd00::1", "::ffff:127.0.0.1", "::ffff:169.254.169.254", "224.0.0.1"):
        assert not is_public_ip(addr), addr


def test_one_shot_drops_proxy_headers_and_closes():
    rest = (b"Host: a.test\r\nProxy-Connection: keep-alive\r\nConnection: keep-alive\r\n"
            b"Proxy-Authorization: x\r\nAccept: */*\r\n\r\n")
    out = one_shot(rest)
    assert b"Proxy-" not in out and b"keep-alive" not in out
    assert out.endswith(b"Connection: close\r\n\r\n") and b"Host: a.test" in out


def test_guard_refuses_private_and_unresolvable_hosts():
    g = EgressGuard(resolve=resolve)
    with pytest.raises(Exception):
        g.checked_address("internal.test", 80)
    with pytest.raises(Exception):
        g.checked_address("does-not-exist.invalid", 443)
    mixed = lambda host, port, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port)),
                                      (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.1", port))]
    with pytest.raises(Exception):
        EgressGuard(resolve=mixed).checked_address("rebind.test", 80)  # one private address is enough to refuse
    assert len(g.refused) == 2 and all("(" in r for r in g.refused)


def test_page_cannot_load_anything_from_private_addresses(chromium, sites):
    from shineeye_hunter.clone.capture import capture

    g = guard()
    page = capture(f"http://lure.test:{sites['attacker']}/", timeout=15, egress=g)
    assert page.title == "Lure"
    refused_hosts = {r.split(" ")[0] for r in page.refused_connections}
    assert refused_hosts == {f"internal.test:{sites['internal']}", f"127.0.0.2:{sites['internal']}"}
    assert page.favicon_url is None or "internal" not in page.favicon_url


@pytest.mark.parametrize("path", ["/redirect", "/redirect-ip"])
def test_redirect_to_a_private_address_fails_the_capture(chromium, sites, path):
    from shineeye_hunter.clone.capture import CaptureError, capture

    with pytest.raises(CaptureError, match="non-public"):
        capture(f"http://lure.test:{sites['attacker']}{path}", timeout=15, egress=guard())


def test_direct_loopback_link_is_refused_with_the_default_rule(chromium, sites):
    from shineeye_hunter.clone.capture import CaptureError, capture

    for url in (f"http://127.0.0.2:{sites['internal']}/", f"http://localhost:{sites['attacker']}/"):
        with pytest.raises(CaptureError, match="non-public"):
            capture(url, timeout=15, public_only=True)


def test_bot_scan_of_a_link_that_redirects_inside(chromium, sites, tmp_path):
    pytest.importorskip("yaml")
    from shineeye_hunter.bot.checker import Checker, PageScanner
    from shineeye_hunter.bot.store import BotStore

    def looks_public(host, port):  # the bot's pre-check would refuse 127.0.0.1; pretend it is public
        return [(None, None, None, "", ("93.184.216.34", 0))]

    refs = tmp_path / "refs"
    refs.mkdir()
    scanner = PageScanner("thumbnail", references=refs, resolve=looks_public,
                          egress_allow=lambda ip: ip == "127.0.0.1")
    checker = Checker(scanner=scanner, store=BotStore(tmp_path / "bot.db"))
    link = checker.check(f"Check http://127.0.0.1:{sites['attacker']}/redirect-ip").links[0]
    assert link.scan is None and "non-public" in link.note
