"""The dashboard's /learn trainer and /check page, in a real browser against `next start`: they send nothing.

Needs a production build (`cd dashboard && npm run build`) and Playwright's Chromium; skipped otherwise.
"""

import os
import shutil
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest

DASHBOARD = Path(__file__).resolve().parent.parent / "dashboard"
pytestmark = pytest.mark.skipif(not (DASHBOARD / ".next" / "BUILD_ID").is_file() or not shutil.which("npx"),
                                reason="needs a dashboard production build and node")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def server():
    pytest.importorskip("playwright")
    port = free_port()
    env = {**os.environ, "SUPABASE_URL": "", "SUPABASE_ANON_KEY": "", "NODE_ENV": "production"}
    proc = subprocess.Popen(["npx", "next", "start", "-p", str(port), "-H", "127.0.0.1"], cwd=DASHBOARD, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(f"{base}/learn", timeout=2)
                break
            except OSError:
                time.sleep(0.5)
        else:
            pytest.skip("next start did not come up")
        yield base
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_learn_has_a_no_connect_policy(server):
    with urllib.request.urlopen(f"{server}/learn") as r:
        csp = r.headers["Content-Security-Policy"]
        html = r.read().decode()
    assert "connect-src 'none'" in csp and "form-action 'none'" in csp
    assert "Under 18? Do this with a parent, guardian or teacher." in html


def test_a_full_round_makes_no_requests(server):
    from playwright.sync_api import sync_playwright

    launch = {"headless": True}
    if os.environ.get("SHINEEYE_CHROMIUM_PATH"):
        launch["executable_path"] = os.environ["SHINEEYE_CHROMIUM_PATH"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**launch)
        try:
            page = browser.new_page()
            requests = []
            page.on("request", lambda req: requests.append(req.url))
            page.goto(f"{server}/learn", wait_until="networkidle")
            loaded = list(requests)
            assert all(u.startswith(server) for u in loaded), loaded  # nothing third-party, even to load
            requests.clear()
            page.get_by_role("button", name="Polling staff").click()
            for i in range(5):
                page.get_by_role("button", name="Fake", exact=True).click()
                page.get_by_role("button", name="See my score" if i == 4 else "Next question").click()
            assert page.get_by_role("heading", name="You got").count() == 1 or "You got" in page.content()
            page.wait_for_timeout(500)
            assert requests == [], requests
            best = page.evaluate("() => window.localStorage.getItem('shineeye-learn-best')")
            assert best and "polling_staff" in best
        finally:
            browser.close()


def test_check_page_scores_in_the_browser_without_requests(server):
    from playwright.sync_api import sync_playwright

    with urllib.request.urlopen(f"{server}/check") as r:
        assert "connect-src 'none'" in r.headers["Content-Security-Policy"]
        assert "Under 18? Do this with a parent, guardian or teacher." in r.read().decode()
    launch = {"headless": True}
    if os.environ.get("SHINEEYE_CHROMIUM_PATH"):
        launch["executable_path"] = os.environ["SHINEEYE_CHROMIUM_PATH"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**launch)
        try:
            page = browser.new_page()
            requests = []
            page.on("request", lambda req: requests.append(req.url))
            page.goto(f"{server}/check", wait_until="networkidle")
            requests.clear()
            box = page.get_by_label("Paste a link")
            box.fill("Pay now: https://inecnigeria.org.verify-ng.xyz/pay and see cvr.inecnigeria.org or example.com")
            page.get_by_role("button", name="Check", exact=True).click()
            page.wait_for_timeout(300)
            text = page.locator(".checker").inner_text()
            assert "Dangerous: likely a fake INEC website" in text
            assert "Official INEC website" in text
            assert "No warning signs found. That does not mean it is safe." in text
            assert page.url.endswith("/check")  # the form never submitted
            # Only the page's own static files may load (a font used by the result); nothing carries the text.
            assert all(u.startswith(f"{server}/_next/static/") for u in requests), requests
            assert not any(word in u for u in requests for word in ("verify-ng", "inecnigeria", "example.com", "pay"))
        finally:
            browser.close()
