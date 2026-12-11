"""Visual and content clone detection for suspected INEC phishing pages."""

from __future__ import annotations

import os
import re
from pathlib import Path

from shineeye_hunter.clone.analysis import ScanResult, analyse, host_of, load_references
from shineeye_hunter.clone.capture import DEFAULT_TIMEOUT, CaptureError, PageCapture, capture
from shineeye_hunter.clone.embedding import Embedder, get_embedder
from shineeye_hunter.scorer import is_whitelisted

# SHINEEYE_REFERENCES lets a container keep reference screenshots apart from its working directory.
DEFAULT_REFERENCES = Path(os.environ.get("SHINEEYE_REFERENCES") or "references")

__all__ = [
    "CaptureError",
    "DEFAULT_REFERENCES",
    "DEFAULT_TIMEOUT",
    "PageCapture",
    "ScanResult",
    "add_reference",
    "scan_url",
]


def scan_url(
    url: str,
    *,
    references: str | Path = DEFAULT_REFERENCES,
    embedder: Embedder | str = "clip",
    timeout: float = DEFAULT_TIMEOUT,
    screenshot_path: str | Path | None = None,
    db: str | Path | None = None,
    offline_sites: str | Path | None = None,
    public_only: bool = False,
    egress=None,
) -> ScanResult:
    """Scan a URL. With ``db``, also store its kit fingerprint for campaigns.

    ``offline_sites`` serves every request from local files (``shineeye demo``).
    ``public_only`` lets the browser reach public addresses only (links from strangers);
    ``egress`` supplies the ``EgressGuard`` to use (implies public-only).
    """
    if isinstance(embedder, str):
        embedder = get_embedder(embedder)
    page = capture(url, timeout=timeout, offline_sites=offline_sites, public_only=public_only,
                   egress=egress)
    if screenshot_path:
        Path(screenshot_path).write_bytes(page.screenshot)
    result = analyse(page, load_references(references, embedder), embedder)
    if db:
        from shineeye_hunter.campaigns import record

        fp, campaign = record(page, db, result.risk_score)
        result.fingerprint_id = fp.id
        if campaign:
            result.campaign = {
                "id": campaign.id,
                "sites": len(campaign.members),
                "confidence": campaign.confidence,
                "reasons": campaign.reasons,
            }
    return result


def add_reference(
    url: str,
    *,
    references: str | Path = DEFAULT_REFERENCES,
    name: str | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    allow_unofficial: bool = False,
    db: str | Path | None = None,
    offline_sites: str | Path | None = None,
) -> Path:
    """Screenshot a genuine INEC page into the references directory.

    Refuses pages that do not end on an official INEC domain unless
    ``allow_unofficial`` is set: a phishing page saved as a reference would
    make every other copy of it look "similar to INEC" for the wrong reason.

    With ``db``, the page's fingerprint is stored too. Fingerprints of
    official pages tell campaign grouping which favicons, scripts and markup
    belong to INEC itself, so clones that merely copy them are not merged.
    """
    page = capture(url, timeout=timeout, offline_sites=offline_sites)
    if not allow_unofficial and not is_whitelisted(host_of(page.final_url)):
        raise ValueError(
            f"{page.final_url} is not on an official INEC domain; "
            "pass allow_unofficial=True (--force) if this is intended"
        )
    directory = Path(references)
    directory.mkdir(parents=True, exist_ok=True)
    if not name:
        parsed = page.final_url.split("://", 1)[-1]
        name = re.sub(r"[^a-z0-9]+", "_", parsed.lower()).strip("_") or host_of(page.final_url)
    path = directory / f"{name}.png"
    path.write_bytes(page.screenshot)
    if db:
        from shineeye_hunter.campaigns import record

        record(page, db)
    return path
