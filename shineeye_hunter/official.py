"""The official INEC domains, loaded from ``data/official_domains.yaml`` (the only list).

The scorer whitelist, the bot registry and the browser extension's rules are all built from this file.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

OFFICIAL_DOMAINS_FILE = Path(__file__).parent / "data" / "official_domains.yaml"
KINDS = ("website", "portal", "download", "email", "newsletter")
SAFE_KINDS = frozenset({"website", "portal", "download"})
REQUIRED = ("domain", "name", "url", "include_subdomains", "kind", "purpose", "source_url", "verified_on")


@dataclass(frozen=True)
class OfficialDomain:
    domain: str
    name: str
    url: str
    include_subdomains: bool
    kind: str
    purpose: str
    source_url: str
    verified_on: str
    reply_note: str | None = None

    @property
    def safe(self) -> bool:
        """The bot may answer SAFE for this domain."""
        return self.kind in SAFE_KINDS

    def covers(self, host: str) -> bool:
        return host == self.domain or (self.include_subdomains and host.endswith("." + self.domain))


def parse(data: dict) -> tuple[OfficialDomain, ...]:
    entries = []
    for raw in (data or {}).get("domains") or []:
        missing = [k for k in REQUIRED if raw.get(k) in (None, "")]
        if missing:
            raise ValueError(f"official domain {raw.get('domain')!r} is missing {', '.join(missing)}")
        kind = str(raw["kind"])
        if kind not in KINDS:
            raise ValueError(f"official domain {raw['domain']}: kind must be one of {', '.join(KINDS)}")
        source = str(raw["source_url"])
        if not (source.startswith("https://inecnigeria.org/") or source == "https://inecnigeria.org"):
            raise ValueError(f"official domain {raw['domain']}: source_url must be an inecnigeria.org page")
        verified = raw["verified_on"]
        verified = verified.isoformat() if isinstance(verified, dt.date) else str(verified)
        dt.date.fromisoformat(verified)
        domain = str(raw["domain"]).strip().lower()
        if domain != domain.strip(".") or "/" in domain or ":" in domain:
            raise ValueError(f"official domain {domain!r}: a bare host name only")
        entries.append(OfficialDomain(
            domain=domain, name=str(raw["name"]), url=str(raw["url"]),
            include_subdomains=bool(raw["include_subdomains"]), kind=kind, purpose=str(raw["purpose"]),
            source_url=source, verified_on=verified,
            reply_note=str(raw["reply_note"]) if raw.get("reply_note") else None,
        ))
    if len({e.domain for e in entries}) != len(entries):
        raise ValueError("official_domains.yaml lists a domain twice")
    return tuple(entries)


def load(path: str | Path = OFFICIAL_DOMAINS_FILE) -> tuple[OfficialDomain, ...]:
    return parse(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def official_domains() -> tuple[OfficialDomain, ...]:
    return load()


def whitelist() -> frozenset[str]:
    """Every official domain: the hunter scores these 0 and never flags them."""
    return frozenset(e.domain for e in official_domains())
