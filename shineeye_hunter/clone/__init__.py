"""Visual and content clone detection for suspected INEC phishing pages."""

from __future__ import annotations

import re
from pathlib import Path

from shineeye_hunter.clone.analysis import ScanResult, analyse, host_of, load_references
from shineeye_hunter.clone.capture import DEFAULT_TIMEOUT, CaptureError, PageCapture, capture
from shineeye_hunter.clone.embedding import Embedder, get_embedder
from shineeye_hunter.scorer import is_whitelisted

DEFAULT_REFERENCES = Path("references")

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
) -> ScanResult:
    if isinstance(embedder, str):
        embedder = get_embedder(embedder)
    page = capture(url, timeout=timeout)
    if screenshot_path:
        Path(screenshot_path).write_bytes(page.screenshot)
    return analyse(page, load_references(references, embedder), embedder)


def add_reference(
    url: str,
    *,
    references: str | Path = DEFAULT_REFERENCES,
    name: str | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    allow_unofficial: bool = False,
) -> Path:
    """Screenshot a genuine INEC page into the references directory.

    Refuses pages that do not end on an official INEC domain unless
    ``allow_unofficial`` is set: a phishing page saved as a reference would
    make every other copy of it look "similar to INEC" for the wrong reason.
    """
    page = capture(url, timeout=timeout)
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
    return path
