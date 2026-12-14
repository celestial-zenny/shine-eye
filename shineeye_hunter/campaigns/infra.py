"""Hosting and registration facts about a suspect site, for campaign grouping.

Built from the same registry (RDAP/WHOIS) and DNS lookups as a takedown pack.
Only infrastructure is kept: registrar, creation date, name servers, IP
addresses and the network ranges they belong to. Never registrant data, and
the suspect site itself is never contacted.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone


@dataclass
class Infra:
    registrar: str | None = None
    created: str | None = None          # ISO date the domain was registered
    nameservers: list[str] = field(default_factory=list)
    ips: list[str] = field(default_factory=list)
    networks: list[str] = field(default_factory=list)  # IP ranges, e.g. 203.0.113.0/24
    free_host: str | None = None        # e.g. netlify.app: IPs are shared with everyone there
    looked_up_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, text: str) -> "Infra":
        return cls(**json.loads(text))


def parse_date(value: str | None) -> datetime | None:
    """ISO date from RDAP/WHOIS, as an aware datetime; None if missing or unreadable."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def from_lookups(registration, hosting) -> Infra:
    """Infra from takedown.lookup Registration and Hosting results (either may be None)."""
    infra = Infra()
    if registration is not None and not registration.error:
        infra.registrar = registration.registrar
        infra.created = registration.created
        infra.nameservers = sorted({ns.lower().rstrip(".") for ns in registration.nameservers})
    if hosting is not None:
        infra.free_host = hosting.free_host
        infra.ips = list(hosting.ips)
        infra.networks = sorted({n.range for n in hosting.networks if n.range and not n.error})
    return infra


def lookup(host: str, http_get=None, whois=None, resolve=None) -> Infra:
    """Registry and DNS lookups for one host (network access: rdap.org, WHOIS servers, DNS)."""
    from shineeye_hunter.takedown import lookup as lk

    hosting = lk.lookup_hosting(host, http_get or lk.default_http_get, **({"resolve": resolve} if resolve else {}))
    registration = None
    if hosting.free_host is None:
        registration = lk.lookup_registration(host, http_get or lk.default_http_get, whois or lk.default_whois)
    return from_lookups(registration, hosting)
