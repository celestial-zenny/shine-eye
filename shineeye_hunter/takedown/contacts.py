"""Reporting contacts for a takedown pack (``data/contacts.yaml`` plus lookups)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from shineeye_hunter.takedown.lookup import Hosting, Registration

DEFAULT_CONTACTS = Path(__file__).parent / "data" / "contacts.yaml"


@dataclass
class Contact:
    role: str  # "registrar", "host", "network", "inec", "nigeria", "blocklist"
    name: str
    email: str | None = None
    url: str | None = None
    phone: str | None = None
    note: str | None = None
    verified: bool = False
    source: str = "contacts.yaml"  # or "RDAP"/"WHOIS" for looked-up contacts


def _contact(role: str, entry: dict) -> Contact:
    return Contact(role, str(entry["name"]), entry.get("email"), entry.get("url"), entry.get("phone"),
                   entry.get("note"), bool(entry.get("verified", False)))


def load_contacts(path: str | Path = DEFAULT_CONTACTS) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


def contacts_for(registration: Registration | None, hosting: Hosting, data: dict) -> list[Contact]:
    """Contacts in the order a reviewer should use them."""
    out: list[Contact] = []
    if hosting.free_host:
        entry = (data.get("free_hosts") or {}).get(hosting.free_host)
        if entry:
            out.append(_contact("host", entry))
    if registration and (registration.abuse_email or registration.abuse_phone):
        out.append(Contact("registrar", f"{registration.registrar or 'Registrar'} abuse",
                           email=registration.abuse_email, phone=registration.abuse_phone,
                           verified=True, source=registration.source.upper()))
    seen = set()
    for net in hosting.networks:
        label = f"{net.name or ''} {net.org or ''}".lower()
        for keyword, entry in (data.get("networks") or {}).items():
            if keyword in label and keyword not in seen:
                seen.add(keyword)
                out.append(_contact("network", entry))
        if net.abuse_email and net.abuse_email not in seen:
            seen.add(net.abuse_email)
            out.append(Contact("network", f"{net.org or net.name or net.ip} abuse",
                               email=net.abuse_email, verified=True, source="RDAP"))
    tld = (registration.domain if registration else hosting.host).rsplit(".", 1)[-1]
    for section, role in (("inec", "inec"), ("nigeria", "nigeria"), ("blocklists", "blocklist")):
        for entry in data.get(section) or []:
            if entry.get("tlds") and tld not in entry["tlds"]:
                continue
            out.append(_contact(role, entry))
    return out
