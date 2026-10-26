"""Registration (RDAP, falling back to WHOIS) and hosting lookups for a suspect domain.

Only data needed for a takedown request is kept: registrar, dates, status,
name servers, IP networks and abuse contacts. Registrant names, addresses
and emails are never copied, even when a registry publishes them.

Lookups go to registries (via rdap.org, which redirects to the
authoritative server) and DNS, never to the suspect site or to INEC.
"""

from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Callable

from shineeye_hunter.scorer import FREE_HOSTS, normalize, split_domain

RDAP_BASE = "https://rdap.org"
WHOIS_IANA = "whois.iana.org"
TIMEOUT = 15.0

# http_get(url) -> parsed JSON (dict), or raises LookupFailed.
HttpGet = Callable[[str], dict]
# whois(server, query) -> raw text, or raises LookupFailed.
Whois = Callable[[str, str], str]


class LookupFailed(RuntimeError):
    pass


@dataclass
class Registration:
    domain: str
    source: str = ""  # "rdap", "whois" or "" when nothing was found
    registrar: str | None = None
    registrar_iana_id: str | None = None
    created: str | None = None
    updated: str | None = None
    expires: str | None = None
    status: list[str] = field(default_factory=list)
    nameservers: list[str] = field(default_factory=list)
    abuse_email: str | None = None
    abuse_phone: str | None = None
    error: str | None = None

    @property
    def age_days(self) -> int | None:
        created = parse_date(self.created)
        if created is None:
            return None
        return (datetime.now(timezone.utc) - created).days


@dataclass
class Network:
    ip: str
    name: str | None = None
    org: str | None = None
    country: str | None = None
    range: str | None = None
    abuse_email: str | None = None
    error: str | None = None


@dataclass
class Hosting:
    host: str
    free_host: str | None  # e.g. "netlify.app" when the site is a free subdomain
    ips: list[str] = field(default_factory=list)
    networks: list[Network] = field(default_factory=list)
    error: str | None = None


def parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def default_http_get(url: str) -> dict:
    import httpx

    try:
        response = httpx.get(url, timeout=TIMEOUT, follow_redirects=True,
                             headers={"Accept": "application/rdap+json, application/json"})
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise LookupFailed(f"{type(exc).__name__}: {exc}") from exc


def default_whois(server: str, query: str) -> str:
    try:
        with socket.create_connection((server, 43), timeout=TIMEOUT) as sock:
            sock.sendall(query.encode("idna") + b"\r\n")
            chunks = []
            while chunk := sock.recv(4096):
                chunks.append(chunk)
    except (OSError, UnicodeError) as exc:
        raise LookupFailed(f"whois {server}: {exc}") from exc
    return b"".join(chunks).decode("utf-8", errors="replace")


# --- RDAP -----------------------------------------------------------------------

def _vcard(entity: dict) -> dict[str, str]:
    """fn, email and tel from an RDAP entity's jCard."""
    out: dict[str, str] = {}
    card = entity.get("vcardArray")
    if not (isinstance(card, list) and len(card) == 2 and isinstance(card[1], list)):
        return out
    for prop in card[1]:
        if isinstance(prop, list) and len(prop) >= 4 and prop[0] in {"fn", "email", "tel"}:
            value = prop[3]
            if isinstance(value, str) and value and prop[0] not in out:
                out[prop[0]] = value.removeprefix("tel:").removeprefix("mailto:")
    return out


def _entities(obj: dict, role: str) -> list[dict]:
    found = []
    for entity in obj.get("entities") or []:
        if not isinstance(entity, dict):
            continue
        if role in (entity.get("roles") or []):
            found.append(entity)
        found += _entities(entity, role)
    return found


def _abuse(obj: dict) -> tuple[str | None, str | None]:
    for entity in _entities(obj, "abuse"):
        card = _vcard(entity)
        if card.get("email") or card.get("tel"):
            return card.get("email"), card.get("tel")
    return None, None


def parse_rdap_domain(domain: str, data: dict) -> Registration:
    reg = Registration(domain, source="rdap")
    registrars = _entities(data, "registrar")
    if registrars:
        registrar = registrars[0]
        reg.registrar = _vcard(registrar).get("fn") or registrar.get("handle")
        for public_id in registrar.get("publicIds") or []:
            if "iana" in str(public_id.get("type", "")).lower():
                reg.registrar_iana_id = str(public_id.get("identifier"))
        reg.abuse_email, reg.abuse_phone = _abuse(registrar)
    if not reg.abuse_email:
        reg.abuse_email, reg.abuse_phone = _abuse(data)
    for event in data.get("events") or []:
        action, date = event.get("eventAction"), event.get("eventDate")
        if action == "registration":
            reg.created = date
        elif action == "expiration":
            reg.expires = date
        elif action == "last changed":
            reg.updated = date
    reg.status = [str(s) for s in data.get("status") or []]
    reg.nameservers = sorted(
        str(ns.get("ldhName", "")).lower() for ns in data.get("nameservers") or [] if ns.get("ldhName")
    )
    return reg


def parse_rdap_ip(ip: str, data: dict) -> Network:
    net = Network(ip, name=data.get("name"), country=data.get("country"))
    if data.get("startAddress") and data.get("endAddress"):
        net.range = f"{data['startAddress']} - {data['endAddress']}"
    for role in ("registrant", "administrative"):
        orgs = _entities(data, role)
        if orgs:
            net.org = _vcard(orgs[0]).get("fn")
            break
    net.abuse_email, _ = _abuse(data)
    return net


# --- WHOIS fallback ---------------------------------------------------------------

_WHOIS_FIELDS = {
    "registrar": r"^\s*(?:registrar|sponsoring registrar|registrar name)\s*:\s*(.+)$",
    "registrar_iana_id": r"^\s*registrar iana id\s*:\s*(\d+)",
    "created": r"^\s*(?:creation date|created|created on|registered on|registration time)\s*:\s*(.+)$",
    "updated": r"^\s*(?:updated date|last updated|last modified|changed)\s*:\s*(.+)$",
    "expires": r"^\s*(?:registry expiry date|registrar registration expiration date|expiry date|expires on|expiration date|paid-till)\s*:\s*(.+)$",
    "abuse_email": r"^\s*registrar abuse contact email\s*:\s*(\S+@\S+)",
    "abuse_phone": r"^\s*registrar abuse contact phone\s*:\s*(\S+)",
}


def parse_whois(domain: str, text: str) -> Registration:
    reg = Registration(domain, source="whois")
    for name, pattern in _WHOIS_FIELDS.items():
        match = re.search(pattern, text, re.I | re.M)
        if match:
            setattr(reg, name, match.group(1).strip())
    reg.status = [m.split()[0] for m in re.findall(r"^\s*(?:domain )?status\s*:\s*(.+)$", text, re.I | re.M)]
    reg.nameservers = sorted({m.strip().lower().rstrip(".") for m in
                              re.findall(r"^\s*(?:name server|nserver)\s*:\s*(\S+)", text, re.I | re.M)})
    return reg


def whois_lookup(domain: str, whois: Whois) -> Registration:
    tld = domain.rsplit(".", 1)[-1]
    refer = re.search(r"^\s*(?:refer|whois)\s*:\s*(\S+)", whois(WHOIS_IANA, tld), re.I | re.M)
    if not refer:
        raise LookupFailed(f"no WHOIS server known for .{tld}")
    return parse_whois(domain, whois(refer.group(1), domain))


# --- public API -------------------------------------------------------------------

def registrable_domain(host: str) -> str:
    return split_domain(normalize(host))[0]


def free_host_of(host: str) -> str | None:
    host = normalize(host)
    return next((fh for fh in sorted(FREE_HOSTS) if host.endswith("." + fh)), None)


def lookup_registration(host: str, http_get: HttpGet = default_http_get,
                        whois: Whois = default_whois) -> Registration:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return Registration(host, error="the site is on a bare IP address; there is no domain to look up")
    except ValueError:
        pass
    domain = registrable_domain(host)
    errors = []
    try:
        return parse_rdap_domain(domain, http_get(f"{RDAP_BASE}/domain/{domain}"))
    except LookupFailed as exc:
        errors.append(f"RDAP: {exc}")
    try:
        return whois_lookup(domain, whois)
    except LookupFailed as exc:
        errors.append(f"WHOIS: {exc}")
    return Registration(domain, error="; ".join(errors))


def lookup_hosting(host: str, http_get: HttpGet = default_http_get,
                   resolve=socket.getaddrinfo, max_ips: int = 3) -> Hosting:
    hosting = Hosting(normalize(host), free_host_of(host))
    try:
        infos = resolve(hosting.host, None)
    except (OSError, UnicodeError) as exc:
        hosting.error = f"DNS: {exc}"
        return hosting
    hosting.ips = sorted({info[4][0] for info in infos})[:max_ips]
    for ip in hosting.ips:
        addr = ipaddress.ip_address(ip.split("%", 1)[0])
        if addr.is_loopback or addr.is_link_local or addr.is_unspecified:
            hosting.networks.append(Network(ip, error="local address; no network owner to look up"))
            continue
        try:
            hosting.networks.append(parse_rdap_ip(ip, http_get(f"{RDAP_BASE}/ip/{ip}")))
        except LookupFailed as exc:
            hosting.networks.append(Network(ip, error=str(exc)))
    return hosting


def as_dict(obj) -> dict:
    data = asdict(obj)
    if isinstance(obj, Registration):
        data["age_days"] = obj.age_days
    return data
