"""Build the public snapshot the dashboard shows from the local SQLite database.

Only the hunter's ``hits``, the scanner's ``fingerprints`` and the
``takedown_cases`` tables are read; the WhatsApp bot's tables are never
touched. What goes out describes websites only:

* Sites a reviewer rejected are left out, and so is their domain.
* Flagged addresses a reviewer dismissed (`shineeye hits dismiss`) are left out, unless a scan
  of that address found a site, which has its own review.
* Official INEC domains are left out of flagged domains and sites.
* URLs keep scheme, host and path. Query strings, fragments and user info are
  dropped, and runs of 7+ digits in the path (phone, NIN or BVN numbers in a
  personalised lure link) are masked.
* Reviewer names and review notes stay local. The status and dates do not.
* Screenshots and evidence PDFs are named by their SHA-256, so an unchanged
  file is never uploaded twice.
"""

from __future__ import annotations

import hashlib
import io
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from shineeye_hunter.campaigns import FingerprintStore, cluster
from shineeye_hunter.db import canonical_domain, read_day_stats, read_dismissed
from shineeye_hunter.scorer import FLAG_THRESHOLD, is_whitelisted, score_domain
from shineeye_hunter.takedown.cases import CaseStore

DEFAULT_SCREENSHOTS = Path("screenshots")
PUBLIC_STATUSES = ("confirmed", "reported", "down")
STATUS_RANK = {"flagged": 0, "confirmed": 1, "reported": 2, "down": 3}
THUMB_SIZE = (640, 400)  # top 1280x800 of the page, halved

_LONG_NUMBER = re.compile(r"\d{7,}")


@dataclass
class Upload:
    path: str  # object path in the storage bucket
    content_type: str
    data: bytes


@dataclass
class Snapshot:
    domains: list[dict] = field(default_factory=list)
    sites: list[dict] = field(default_factory=list)
    campaigns: list[dict] = field(default_factory=list)
    official_links: list[dict] = field(default_factory=list)
    # Daily totals from the hunter (counts only). Sent apart from the tables above and never pruned.
    hunter_days: list[dict] = field(default_factory=list)
    dismissed: int = 0  # flagged addresses a reviewer dismissed, left out of `domains`
    uploads: list[Upload] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        return {
            "domains": len(self.domains),
            "sites": len(self.sites),
            "campaigns": len(self.campaigns),
            "confirmed": sum(s["status"] in PUBLIC_STATUSES for s in self.sites),
            "taken_down": sum(s["status"] == "down" for s in self.sites),
            "official_links": len(self.official_links),
        }

    def tables(self) -> dict[str, list[dict]]:
        """Rows per table, in the order they must be written (campaigns before sites)."""
        return {"campaigns": self.campaigns, "sites": self.sites, "domains": self.domains,
                "official_links": self.official_links}


def public_url(url: str) -> str:
    """``url`` without query, fragment or user info, and with long numbers masked."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    if parts.port:
        host = f"{host}:{parts.port}"
    path = _LONG_NUMBER.sub("[number]", parts.path) or "/"
    return urlunsplit((parts.scheme.lower() or "https", host, path, "", ""))


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _thumbnail(png: bytes) -> bytes | None:
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        with Image.open(io.BytesIO(png)) as img:
            width = img.width
            top = img.convert("RGB").crop((0, 0, width, min(img.height, width * THUMB_SIZE[1] // THUMB_SIZE[0])))
            top.thumbnail(THUMB_SIZE)
            out = io.BytesIO()
            top.save(out, "WEBP", quality=70)
            return out.getvalue()
    except Exception:  # a broken image file should not stop the sync
        return None


def _screenshot_for(site_id: int, case, screenshots: Path) -> Path | None:
    """Prefer the screenshot in the latest evidence pack, then the one saved by `shineeye scan`."""
    candidates = []
    if case is not None and case.pack_path:
        candidates.append(Path(case.pack_path).parent / "screenshot.png")
    candidates.append(screenshots / f"{site_id}.png")
    return next((p for p in candidates if p.is_file()), None)


def _read_hits(db: Path) -> list[tuple[str, int, list[str], str]]:
    """Hits table, if the hunter has ever run against this database."""
    import json

    conn = sqlite3.connect(str(db))
    try:
        exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'hits'").fetchone()
        if not exists:
            return []
        rows = conn.execute("SELECT domain, score, reasons, first_seen FROM hits").fetchall()
    finally:
        conn.close()
    return [(d.lower(), s, json.loads(r), f) for d, s, r, f in rows]


def _load_registry(path: str | Path | None) -> list[dict]:
    import yaml

    from shineeye_hunter.bot.registry import DEFAULT_REGISTRY

    data = yaml.safe_load(Path(path or DEFAULT_REGISTRY).read_text(encoding="utf-8")) or {}
    rows = []
    for entry in data.get("links") or []:
        domain = str(entry["domain"]).strip().lower()
        if not is_whitelisted(domain):
            raise ValueError(f"official link {domain} is not in the scorer WHITELIST")
        checked = entry.get("last_checked")
        rows.append({
            "domain": domain,
            "name": str(entry["name"]),
            "url": str(entry.get("url") or f"https://{domain}"),
            "include_subdomains": bool(entry.get("include_subdomains", False)),
            "last_checked": str(checked) if checked else None,
        })
    return rows


def collect(db: str | Path, *, screenshots: str | Path = DEFAULT_SCREENSHOTS, registry: str | Path | None = None,
            min_risk: int = FLAG_THRESHOLD, with_files: bool = True) -> Snapshot:
    db = Path(db)
    if not db.is_file():
        raise FileNotFoundError(f"no database at {db}")
    store, cases = FingerprintStore(db), CaseStore(db)
    try:
        fps, by_id = store.all(), cases.all()
    finally:
        store.close()
        cases.close()
    snap = Snapshot(official_links=_load_registry(registry))

    rejected = {i for i, c in by_id.items() if c.status == "rejected"}
    rejected_hosts = {f.host for f in fps if f.id in rejected}
    # Official pages stay in: clustering ignores whatever clones copied from them.
    candidates = [f for f in fps if f.official or (f.id not in rejected and f.host not in rejected_hosts)]
    campaigns = cluster(candidates)
    campaign_of = {m.id: c.id for c in campaigns for m in c.members}

    def public_status(site_id: int) -> str:
        case = by_id.get(site_id)
        return case.status if case and case.status in PUBLIC_STATUSES else "flagged"

    shown = [f for f in candidates
             if not f.official and not is_whitelisted(f.host)
             and ((f.risk_score or 0) >= min_risk or f.id in campaign_of or public_status(f.id) != "flagged")]

    for c in campaigns:
        snap.campaigns.append({
            "id": c.id,
            "confidence": c.confidence,
            "site_count": len(c.members),
            "reasons": c.reasons,
            "links": [{"a": l.a, "b": l.b, "confidence": l.confidence, "signals": [s.label for s in l.signals]}
                      for l in sorted(c.links, key=lambda l: -l.confidence)],
            "first_seen": c.first_seen,
            "last_seen": c.last_seen,
        })

    screenshots = Path(screenshots)
    for f in shown:
        case = by_id.get(f.id)
        status = public_status(f.id)
        row = {
            "id": f.id,
            "host": f.host,
            "url": public_url(f.final_url),
            "title": f.title,
            "risk_score": f.risk_score,
            "scanned_at": f.scanned_at,
            "campaign_id": campaign_of.get(f.id),
            "status": status,
            "confirmed_at": case.reviewed_at if status != "flagged" else None,
            "status_updated_at": case.updated_at if status != "flagged" else None,
            "pack_id": None, "pack_path": None, "pack_sha256": None,
            "screenshot_path": None, "thumbnail_path": None, "screenshot_sha256": None,
            "html_hash": f.html_hash,
            "html_tag_count": len(f.html_tags),
            "script_hashes": f.script_hashes,
            "style_hashes": f.style_hashes,
            "favicon_hash": f.favicon_hash,
            "form_fields": f.form_fields,
            "form_actions": f.form_actions,
        }
        if with_files:
            _attach_files(row, f.id, case, screenshots, snap)
        snap.sites.append(row)

    conn = sqlite3.connect(str(db))
    try:
        snap.hunter_days = read_day_stats(conn)
        dismissed = read_dismissed(conn)
    finally:
        conn.close()
    hits = _read_hits(db)
    snap.dismissed = sum(canonical_domain(d) in dismissed for d, *_ in hits)
    _collect_domains(snap, [h for h in hits if canonical_domain(h[0]) not in dismissed], shown, rejected_hosts)
    snap.sites.sort(key=lambda s: s["id"])
    return snap


def _attach_files(row: dict, site_id: int, case, screenshots: Path, snap: Snapshot) -> None:
    shot = _screenshot_for(site_id, case, screenshots)
    if shot is not None:
        data = shot.read_bytes()
        digest = _sha256(data)
        row["screenshot_sha256"] = digest
        row["screenshot_path"] = f"screenshots/{digest[:32]}.png"
        snap.uploads.append(Upload(row["screenshot_path"], "image/png", data))
        thumb = _thumbnail(data)
        if thumb is not None:
            row["thumbnail_path"] = f"screenshots/{digest[:32]}-thumb.webp"
            snap.uploads.append(Upload(row["thumbnail_path"], "image/webp", thumb))

    if row["status"] != "flagged" and case.pack_path:
        pdf = Path(case.pack_path)
        if not pdf.is_file():
            snap.warnings.append(f"site #{site_id}: evidence pack {pdf} is missing; not uploaded")
            return
        data = pdf.read_bytes()
        digest = _sha256(data)
        if case.pack_sha256 and digest != case.pack_sha256:
            snap.warnings.append(f"site #{site_id}: {pdf} changed since it was built (SHA-256 differs); not uploaded")
            return
        row["pack_id"] = pdf.parent.name.split("_", 1)[0]
        row["pack_sha256"] = digest
        row["pack_path"] = f"packs/{digest[:32]}.pdf"
        snap.uploads.append(Upload(row["pack_path"], "application/pdf", data))


def apply_dismissals(snap: Snapshot, dismissed: set[str]) -> int:
    """Leave out flagged addresses dismissed elsewhere (see `fetch_dismissals`). Returns how many."""
    keep = [d for d in snap.domains if d["source"] != "certstream" or canonical_domain(d["domain"]) not in dismissed]
    removed = len(snap.domains) - len(keep)
    snap.domains = keep
    snap.dismissed += removed
    return removed


def _collect_domains(snap: Snapshot, hits, sites: list, rejected_hosts: set[str]) -> None:
    rows: dict[str, dict] = {}
    for domain, score, reasons, first_seen in hits:
        if is_whitelisted(domain) or domain in rejected_hosts:
            continue
        rows[domain] = {"domain": domain, "domain_score": score, "risk_score": None, "reasons": reasons,
                        "source": "certstream", "status": "flagged", "first_seen": first_seen}
    by_host: dict[str, list[dict]] = {}
    for site in snap.sites:
        by_host.setdefault(site["host"], []).append(site)
    for host, host_sites in by_host.items():
        row = rows.get(host)
        if row is None:
            scored = score_domain(host)
            row = rows[host] = {"domain": host, "domain_score": scored.score, "risk_score": None,
                                "reasons": scored.reasons, "source": "scan", "status": "flagged",
                                "first_seen": min(s["scanned_at"] for s in host_sites)}
        risks = [s["risk_score"] for s in host_sites if s["risk_score"] is not None]
        row["risk_score"] = max(risks) if risks else None
        row["status"] = max((s["status"] for s in host_sites), key=STATUS_RANK.__getitem__)
    snap.domains = sorted(rows.values(), key=lambda r: r["first_seen"], reverse=True)
