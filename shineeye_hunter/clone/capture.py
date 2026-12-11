"""Load a page in headless Chromium and capture what the analysers need.

The browser never interacts with the page: nothing is clicked or typed.
Every non-GET request (form posts, XHR/fetch POSTs, beacons) is answered
locally with an empty 204 and never reaches the server, and so is any
top-level navigation after the page has loaded (a script submitting a GET
form, say). Answering with 204 rather than aborting matters: an aborted
navigation replaces the page with Chromium's error page, and the scan would
screenshot that instead of the clone.

For kit fingerprints, the capture also keeps the HTML, hashes of the scripts
and stylesheets the page loaded, and the favicon. If the page didn't load
its favicon, the capture fetches it with a plain GET, at most three tries.

Offline mode (``offline_sites``, used by ``shineeye demo`` and tests): every
request, whatever its host, is answered from files in
``offline_sites/<host>/<path>`` (404 if missing), the favicon is read from the
same files, and Chromium is started with every host name resolving to nothing.
No request can leave the machine.

Public-only mode (``public_only``, used by the WhatsApp bot for links people
forward): Chromium's only way out is a local egress guard
(``clone/egress.py``) that resolves every host itself and refuses private,
loopback, link-local and other non-public addresses, then connects to the
address it checked. Redirects, sub-resources, WebSockets and DNS rebinding
cannot reach internal systems. WebRTC is kept from sending UDP around it.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import mimetypes
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

DEFAULT_TIMEOUT = 15.0
VIEWPORT = {"width": 1280, "height": 800}
MAX_TEXT_CHARS = 20_000
MAX_RESOURCE_BYTES = 2_000_000  # larger scripts/stylesheets are not hashed
MAX_FAVICON_BYTES = 256_000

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
  const fieldNames = [...document.querySelectorAll('input, select, textarea')]
    .map(el => el.getAttribute('name') || el.id || '').filter(Boolean);
  const inlineScripts = [...document.querySelectorAll('script:not([src])')].map(el => el.textContent || '');
  const inlineStyles = [...document.querySelectorAll('style')].map(el => el.textContent || '');
  return {images, icons, inputs, forms, fieldNames, inlineScripts, inlineStyles};
}
"""


class CaptureError(RuntimeError):
    pass


@dataclass
class Resource:
    kind: str  # "script" or "stylesheet"
    url: str
    sha256: str
    size: int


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
    # Kit-fingerprint inputs (see shineeye_hunter.campaigns).
    html: str = ""
    resources: list[Resource] = field(default_factory=list)  # external JS/CSS, hashed
    inline_scripts: list[str] = field(default_factory=list)
    inline_styles: list[str] = field(default_factory=list)
    field_names: list[str] = field(default_factory=list)
    favicon: bytes | None = None
    favicon_url: str | None = None
    refused_connections: list[str] = field(default_factory=list)  # "host:port (reason)", public-only mode


def normalize_url(url: str) -> str:
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    return url


# Chromium flag that makes every host name fail to resolve: nothing can connect out.
NO_DNS_ARG = "--host-resolver-rules=MAP * ~NOTFOUND"
# With the egress guard: loopback goes through the proxy too (Chromium bypasses it by
# default), and WebRTC may not send UDP that skips the proxy.
PUBLIC_ONLY_ARGS = ["--proxy-bypass-list=<-loopback>",
                    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"]


def offline_file(root: str | Path, url: str) -> tuple[int, bytes, str]:
    """(status, body, content type) for ``url`` from ``root/<host>/<path>``.

    ``/`` and paths ending in ``/`` mean ``index.html``. Anything outside the
    host's own directory, or missing, is a 404.
    """
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    path = unquote(parts.path or "/")
    if path.endswith("/"):
        path += "index.html"
    root = Path(root).resolve()
    base = (root / host).resolve()
    target = (base / path.lstrip("/")).resolve()
    if host and base.parent == root and target.is_relative_to(base) and target.is_file():
        kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        return 200, target.read_bytes(), kind
    return 404, b"", "text/plain"


def capture(url: str, timeout: float = DEFAULT_TIMEOUT, offline_sites: str | Path | None = None,
            public_only: bool = False, egress=None) -> PageCapture:
    """Open ``url`` and capture a full-page screenshot, text and DOM features.

    ``timeout`` (seconds) bounds navigation plus the wait for the network to
    settle. If the page is still loading when it runs out, whatever has
    rendered is captured and ``load_timed_out`` is set.

    With ``offline_sites`` the page and everything it loads come from that
    directory (see the module docstring); nothing goes out on the network.

    With ``public_only`` every connection goes through an egress guard that only
    lets public addresses through (see the module docstring). ``egress`` lets a
    test supply its own ``EgressGuard``.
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
        elif offline_sites is not None:
            status, body, kind = offline_file(offline_sites, request.url)
            route.fulfill(status=status, body=body, content_type=kind)
        else:
            route.continue_()

    with contextlib.ExitStack() as stack, sync_playwright() as pw:
        launch_args = {"headless": True}
        if offline_sites is not None:
            launch_args["args"] = [NO_DNS_ARG]
        elif public_only or egress is not None:
            if egress is None:
                from shineeye_hunter.clone.egress import EgressGuard

                egress = EgressGuard()
            stack.enter_context(egress)
            launch_args["proxy"] = {"server": egress.url}
            launch_args["args"] = list(PUBLIC_ONLY_ARGS)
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
            responses = []
            page.on("response", lambda response: responses.append(response))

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
                html = page.content()
            except PlaywrightError as exc:
                raise CaptureError(f"could not capture {url}: {exc.message}") from exc
            if egress is not None and _refused_page(final_url, egress.refused):
                raise CaptureError(f"refused to load {url}: it leads to a non-public address")
            resources = _hash_resources(responses, PlaywrightError)
            favicon_url, favicon = _fetch_favicon(page, final_url, dom["icons"], responses, PlaywrightError,
                                                  offline_sites)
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
        html=html,
        resources=resources,
        inline_scripts=dom["inlineScripts"],
        inline_styles=dom["inlineStyles"],
        field_names=dom["fieldNames"],
        favicon=favicon,
        favicon_url=favicon_url,
        refused_connections=list(egress.refused) if egress is not None else [],
    )


def _refused_page(final_url: str, refused: list[str]) -> bool:
    """True if the page itself (after redirects) was one the egress guard refused."""
    parts = urlsplit(final_url)
    if not parts.hostname:
        return False
    port = parts.port or (443 if parts.scheme in ("https", "wss") else 80)
    host = parts.hostname.strip("[]")
    return any(entry.startswith(f"{host}:{port} ") for entry in refused)


def _hash_resources(responses, error_type) -> list[Resource]:
    """SHA-256 of every script and stylesheet the page loaded."""
    resources = []
    seen = set()
    for resp in responses:
        kind = resp.request.resource_type
        if kind not in ("script", "stylesheet") or resp.status != 200 or resp.url in seen:
            continue
        seen.add(resp.url)
        try:
            body = resp.body()
        except error_type:
            continue
        if len(body) <= MAX_RESOURCE_BYTES:
            resources.append(Resource(kind, resp.url, hashlib.sha256(body).hexdigest(), len(body)))
    return resources


def _fetch_favicon(page, base_url: str, icon_hrefs: list[str], responses, error_type, offline_sites=None):
    """Favicon bytes: declared icons first, then /favicon.ico.

    Uses bytes the page already loaded when possible; otherwise makes one
    plain GET, which sends nothing beyond the URL. Offline, it reads the file
    instead (page.request does not go through the page's request routing).
    """
    candidates = [urljoin(base_url, href) for href in icon_hrefs if href]
    candidates.append(urljoin(base_url, "/favicon.ico"))
    loaded = {resp.url: resp for resp in responses if resp.status == 200}
    # At most three tries, so a site with many broken icon links can't stall the scan.
    for icon_url in list(dict.fromkeys(candidates))[:3]:
        if icon_url.startswith("data:"):
            try:
                header, payload = icon_url.split(",", 1)
                data = base64.b64decode(payload) if ";base64" in header else payload.encode()
            except ValueError:
                continue
        else:
            try:
                if icon_url in loaded:
                    data = loaded[icon_url].body()
                elif offline_sites is not None:
                    status, data, _ = offline_file(offline_sites, icon_url)
                    if status != 200:
                        continue
                else:
                    resp = page.request.get(icon_url, timeout=5000, max_redirects=3)
                    if not resp.ok:
                        continue
                    data = resp.body()
            except error_type:
                continue
        if data and len(data) <= MAX_FAVICON_BYTES:
            return icon_url, data
    return None, None
