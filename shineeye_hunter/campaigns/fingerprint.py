"""Phishing-kit fingerprints built from a page capture.

A fingerprint keeps only what identifies the *kit*, not the page's wording:

* HTML structure: the sequence of start tags, with all text and attributes
  dropped, plus a hash of it. Two sites built from one kit keep the same
  skeleton even when the lure text changes.
* Script and stylesheet hashes: SHA-256 of external files and of inline
  blocks (whitespace-normalised). Files from public CDNs and tiny inline
  snippets are skipped, because unrelated sites share them.
* Favicon hash: Shodan-style MurmurHash3 of the base64-encoded favicon
  (``mmh3.hash(base64.encodebytes(data))``), so values can be searched on
  Shodan as ``http.favicon.hash:<value>``.
* Form field names and form action paths.
* Page title.

No personal data is involved: fingerprints describe the suspect site only.
"""

from __future__ import annotations

import base64
import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urlsplit

from shineeye_hunter.campaigns.infra import Infra
from shineeye_hunter.scorer import is_whitelisted

# Library hosts whose files show up on unrelated sites.
CDN_HOSTS = (
    "cdnjs.cloudflare.com", "cdn.jsdelivr.net", "unpkg.com", "code.jquery.com",
    "ajax.googleapis.com", "fonts.googleapis.com", "fonts.gstatic.com",
    "www.gstatic.com", "stackpath.bootstrapcdn.com", "maxcdn.bootstrapcdn.com",
    "cdn.tailwindcss.com", "use.fontawesome.com", "kit.fontawesome.com",
    "www.googletagmanager.com", "www.google-analytics.com", "connect.facebook.net",
)
MIN_INLINE_CHARS = 64  # shorter inline JS/CSS is too generic to identify a kit

_WS = re.compile(r"\s+")


@dataclass
class Fingerprint:
    url: str
    final_url: str
    host: str
    title: str
    html_tags: list[str]
    html_hash: str
    script_hashes: list[str]
    style_hashes: list[str]
    favicon_hash: int | None
    form_fields: list[str]
    form_actions: list[str]
    official: bool = False
    risk_score: int | None = None
    scanned_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    infra: Infra | None = None  # hosting/registration, once looked up (campaigns enrich or a pack)
    id: int | None = None


class _TagCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[str] = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag.lower())

    def handle_startendtag(self, tag, attrs):
        self.tags.append(tag.lower())


def html_structure(html: str) -> list[str]:
    """Start tags in document order; text, comments and attributes dropped."""
    parser = _TagCollector()
    parser.feed(html or "")
    parser.close()
    return parser.tags


def short_hash(data: str | bytes) -> str:
    if isinstance(data, str):
        data = data.encode()
    return hashlib.sha256(data).hexdigest()[:16]


def favicon_hash(data: bytes) -> int:
    """Shodan's favicon hash."""
    import mmh3

    return mmh3.hash(base64.encodebytes(data))


def _is_cdn(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return any(host == cdn or host.endswith("." + cdn) for cdn in CDN_HOSTS)


def _inline_hashes(blocks: list[str]) -> set[str]:
    hashes = set()
    for block in blocks:
        normalised = _WS.sub(" ", block).strip()
        if len(normalised) >= MIN_INLINE_CHARS:
            hashes.add(short_hash(normalised))
    return hashes


def _action_path(action: str) -> str:
    if not action.strip():
        return ""  # posts back to itself: says nothing about the kit
    if action.strip().lower().startswith("javascript:"):
        return "javascript:"
    return urlsplit(action.strip()).path or "/"


def fingerprint_capture(capture, risk_score: int | None = None) -> Fingerprint:
    """Build a fingerprint from a ``clone.capture.PageCapture``."""
    tags = html_structure(capture.html)
    scripts = {r.sha256[:16] for r in capture.resources if r.kind == "script" and not _is_cdn(r.url)}
    styles = {r.sha256[:16] for r in capture.resources if r.kind == "stylesheet" and not _is_cdn(r.url)}
    scripts |= _inline_hashes(capture.inline_scripts)
    styles |= _inline_hashes(capture.inline_styles)
    host = (urlsplit(capture.final_url).hostname or "").lower()
    return Fingerprint(
        url=capture.url,
        final_url=capture.final_url,
        host=host,
        title=_WS.sub(" ", capture.title or "").strip(),
        html_tags=tags,
        html_hash=short_hash(" ".join(tags)),
        script_hashes=sorted(scripts),
        style_hashes=sorted(styles),
        favicon_hash=favicon_hash(capture.favicon) if capture.favicon else None,
        form_fields=sorted({n.strip().lower() for n in capture.field_names if n.strip()}),
        form_actions=sorted({p for a in capture.forms if (p := _action_path(a))}),
        official=bool(host) and is_whitelisted(host),
        risk_score=risk_score,
    )
