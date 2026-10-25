"""Load a page in headless Chromium and capture what the analysers need.

The browser never interacts with the page: nothing is clicked or typed.
Every non-GET request (form posts, XHR/fetch POSTs, beacons) is answered
locally with an empty 204 and never reaches the server, and so is any
top-level navigation after the page has loaded (a script submitting a GET
form, say). Answering with 204 rather than aborting matters: an aborted
navigation replaces the page with Chromium's error page, and the scan would
screenshot that instead of the clone.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

DEFAULT_TIMEOUT = 15.0
VIEWPORT = {"width": 1280, "height": 800}
MAX_TEXT_CHARS = 20_000

# Pulls the DOM features the clone analyser looks at, in one round trip.
DOM_PROBE = """
() => {
  const attrs = el => [el.getAttribute('src'), el.getAttribute('alt'), el.getAttribute('title'),
                       el.getAttribute('class'), el.getAttribute('id'), el.getAttribute('href'),
                       el.getAttribute('aria-label')].filter(Boolean).join(' ');
  const images = [...document.querySelectorAll('img, svg, picture source, [role=img]')]
    .map(attrs).filter(Boolean);
  const icons = [...document.querySelectorAll('link[rel~="icon"], link[rel="apple-touch-icon"]')]
    .map(el => el.getAttribute('href') || '');
  const inputs = [...document.querySelectorAll('input, select, textarea')].map(el =>
    [el.type, el.name, el.id, el.placeholder, el.getAttribute('autocomplete'),
     el.getAttribute('aria-label')].filter(Boolean).join(' '));
  const forms = [...document.querySelectorAll('form')].map(f => f.getAttribute('action') || '');
  return {images, icons, inputs, forms};
}
"""


class CaptureError(RuntimeError):
    pass


@dataclass
class PageCapture:
    url: str
    final_url: str
    title: str
    text: str
    screenshot: bytes  # full-page PNG
    images: list[str] = field(default_factory=list)  # img/svg attribute strings
    icons: list[str] = field(default_factory=list)  # favicon hrefs
    inputs: list[str] = field(default_factory=list)  # form field descriptors
    forms: list[str] = field(default_factory=list)  # form actions
    blocked_requests: list[str] = field(default_factory=list)
    load_timed_out: bool = False


def normalize_url(url: str) -> str:
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    return url


def capture(url: str, timeout: float = DEFAULT_TIMEOUT) -> PageCapture:
    """Open ``url`` and capture a full-page screenshot, text and DOM features.

    ``timeout`` (seconds) bounds navigation plus the wait for the network to
    settle. If the page is still loading when it runs out, whatever has
    rendered is captured and ``load_timed_out`` is set.
    """
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import TimeoutError as PlaywrightTimeout
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover - depends on install
        raise CaptureError(
            "Playwright is not installed: pip install -r requirements-clone.txt "
            "&& playwright install chromium"
        ) from exc

    url = normalize_url(url)
    deadline = time.monotonic() + timeout
    blocked: list[str] = []
    timed_out = False
    loaded = False

    def remaining_ms() -> float:
        return max(1.0, (deadline - time.monotonic()) * 1000)

    def guard(route) -> None:
        request = route.request
        late_navigation = (
            loaded and request.is_navigation_request() and request.frame.parent_frame is None
        )
        if request.method != "GET" or late_navigation:
            blocked.append(f"{request.method} {request.url}")
            route.fulfill(status=204, body="")
        else:
            route.continue_()

    with sync_playwright() as pw:
        launch_args = {"headless": True}
        if os.environ.get("SHINEEYE_CHROMIUM_PATH"):
            launch_args["executable_path"] = os.environ["SHINEEYE_CHROMIUM_PATH"]
        try:
            browser = pw.chromium.launch(**launch_args)
        except PlaywrightError as exc:
            raise CaptureError(f"could not start Chromium: {exc}") from exc
        try:
            context = browser.new_context(
                viewport=VIEWPORT,
                ignore_https_errors=True,  # phishing kits often have broken TLS
                accept_downloads=False,
                java_script_enabled=True,
                service_workers="block",
            )
            context.set_default_timeout(timeout * 1000)
            context.route("**/*", guard)
            page = context.new_page()
            page.on("dialog", lambda dialog: dialog.dismiss())

            try:
                page.goto(url, wait_until="load", timeout=remaining_ms())
            except PlaywrightTimeout:
                timed_out = True
            except PlaywrightError as exc:
                raise CaptureError(f"could not load {url}: {exc.message}") from exc
            # Redirects while loading are part of the page; after this point a
            # navigation can only be the page acting on its own (auto-submit).
            loaded = True
            if not timed_out:
                try:
                    page.wait_for_load_state("networkidle", timeout=min(3000, remaining_ms()))
                except PlaywrightTimeout:
                    pass

            try:
                screenshot = page.screenshot(full_page=True, type="png", timeout=10_000)
                # Read from the document itself: while a blocked navigation is
                # settling, page.title()/page.url report the pending target.
                title, final_url, text = page.evaluate(
                    "() => [document.title, location.href,"
                    " document.body ? document.body.innerText : '']"
                )
                dom = page.evaluate(DOM_PROBE)
            except PlaywrightError as exc:
                raise CaptureError(f"could not capture {url}: {exc.message}") from exc
        finally:
            browser.close()

    return PageCapture(
        url=url,
        final_url=final_url,
        title=title,
        text=(text or "")[:MAX_TEXT_CHARS],
        screenshot=screenshot,
        images=dom["images"],
        icons=dom["icons"],
        inputs=dom["inputs"],
        forms=dom["forms"],
        blocked_requests=blocked,
        load_timed_out=timed_out,
    )
