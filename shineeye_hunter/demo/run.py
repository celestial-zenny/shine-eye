"""Run the offline demo and print what each stage found."""

from __future__ import annotations

import contextlib
import hashlib
import shutil
import socket
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from shineeye_hunter.demo import FEED, MESSAGES, REFERENCE_URL, SITES

MARKER = ".shineeye-demo"
DB_NAME = "shineeye_demo.db"
REVIEWERS = ("R1", "R2")

# Fabricated hosting addresses, from the IP ranges reserved for documentation (RFC 5737).
DEMO_IPS = {
    "inec-pvc-verify.xyz": "203.0.113.10",
    "inecnigeria-recruitment.online": "203.0.113.10",
    "cvr-inecnigeria.site": "203.0.113.11",
    "inec-voter-grant.top": "198.51.100.7",
    "inecnigeria-portal.xyz": "198.51.100.23",
}


# Flagged feed domains the demo has no page for, and what a reviewer would make of them.
NOT_HOSTED_NOTES: dict[str, str] = {}

# Feed domains that look INEC-related but stay under the flag line, and why.
BELOW_LINE_NOTES = {
    "inec.cr": "a real agency in Costa Rica also called INEC. It used to be flagged (a false alarm); "
               "since 21 Dec a bare 'inec' with no Nigeria or election words scores 30, under the line",
}


class NetworkBlocked(OSError):
    pass


@contextlib.contextmanager
def no_network():
    """Make any internet socket in this Python process fail for the duration.

    Unix sockets and socket pairs (used by asyncio and the Playwright driver's
    pipes) still work; IPv4/IPv6 connections and name lookups do not.
    """
    real_connect, real_connect_ex = socket.socket.connect, socket.socket.connect_ex
    real_getaddrinfo, real_create = socket.getaddrinfo, socket.create_connection

    def guard(sock):
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            raise NetworkBlocked("network access is disabled in the ShineEye demo")

    def connect(sock, *args, **kwargs):
        guard(sock)
        return real_connect(sock, *args, **kwargs)

    def connect_ex(sock, *args, **kwargs):
        guard(sock)
        return real_connect_ex(sock, *args, **kwargs)

    def blocked(*args, **kwargs):
        raise NetworkBlocked("network access is disabled in the ShineEye demo")

    socket.socket.connect, socket.socket.connect_ex = connect, connect_ex
    socket.getaddrinfo, socket.create_connection = blocked, blocked
    try:
        yield
    finally:
        socket.socket.connect, socket.socket.connect_ex = real_connect, real_connect_ex
        socket.getaddrinfo, socket.create_connection = real_getaddrinfo, real_create


# --- fabricated registry answers for the takedown pack ---------------------------

def demo_resolve(host, port):
    ip = DEMO_IPS.get(host)
    if ip is None:
        raise OSError(f"{host}: not a demo host")
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))]


def demo_http_get(url: str) -> dict:
    from shineeye_hunter.takedown.lookup import LookupFailed

    kind, _, key = url.rstrip("/").rpartition("/")
    if kind.endswith("/domain"):
        if key not in DEMO_IPS:
            raise LookupFailed(f"no demo registration for {key}")
        seed = int(hashlib.sha256(key.encode()).hexdigest()[:4], 16)
        day = 1 + seed % 27
        return {
            "objectClassName": "domain", "ldhName": key, "status": ["client transfer prohibited"],
            "events": [{"eventAction": "registration", "eventDate": f"2026-11-{day:02d}T09:00:00Z"},
                       {"eventAction": "expiration", "eventDate": f"2027-11-{day:02d}T23:59:59Z"}],
            "nameservers": [{"ldhName": "NS1.DNS.EXAMPLE"}, {"ldhName": "NS2.DNS.EXAMPLE"}],
            "entities": [{
                "objectClassName": "entity", "roles": ["registrar"], "handle": "9999",
                "publicIds": [{"type": "IANA Registrar ID", "identifier": "9999"}],
                "vcardArray": ["vcard", [["fn", {}, "text", "Example Registrar Ltd (fabricated for the demo)"]]],
                "entities": [{"objectClassName": "entity", "roles": ["abuse"],
                              "vcardArray": ["vcard", [["fn", {}, "text", "Abuse desk"],
                                                       ["email", {}, "text", "abuse@registrar.example"]]]}],
            }],
        }
    if kind.endswith("/ip"):
        net = ".".join(key.split(".")[:3])
        return {
            "objectClassName": "ip network", "handle": f"NET-{net.replace('.', '-')}-0-DEMO",
            "startAddress": f"{net}.0", "endAddress": f"{net}.255", "name": "EXAMPLE-HOSTING-NET",
            "country": "ZZ",
            "entities": [
                {"roles": ["registrant"], "vcardArray": ["vcard", [["fn", {}, "text", "Example Hosting Co (fabricated)"]]]},
                {"roles": ["abuse"], "vcardArray": ["vcard", [["fn", {}, "text", "Abuse"],
                                                              ["email", {}, "text", "abuse@hosting.example"]]]},
            ],
        }
    raise LookupFailed(f"unexpected demo lookup {url}")


def demo_whois(server: str, query: str) -> str:
    from shineeye_hunter.takedown.lookup import LookupFailed

    raise LookupFailed("WHOIS is not used in the demo")


# --- the run ------------------------------------------------------------------------

@dataclass
class DemoResult:
    out: Path
    feed_total: int = 0
    hits: list[dict] = field(default_factory=list)
    scans: list[dict] = field(default_factory=list)
    campaigns: list[dict] = field(default_factory=list)
    bot: list[dict] = field(default_factory=list)
    reviews: list[dict] = field(default_factory=list)
    packs: list[dict] = field(default_factory=list)
    refused: list[dict] = field(default_factory=list)
    blocked_requests: int = 0  # scans whose page tried to send data out

    def as_dict(self) -> dict:
        return {k: (str(v) if isinstance(v, Path) else v) for k, v in self.__dict__.items()}


def prepare_out(out: Path) -> None:
    """Start from an empty directory; only ever delete one this demo made."""
    if out.exists() and any(out.iterdir()):
        if not (out / MARKER).exists():
            raise ValueError(f"{out} is not empty and was not made by `shineeye demo`; choose another --out")
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / MARKER).write_text("made by `shineeye demo`; safe to delete\n")


def hosted(domain: str) -> bool:
    return (SITES / domain / "index.html").is_file()


def run_demo(out: str | Path = "demo_out", embedder: str = "thumbnail", pdf: bool = True, log=print) -> DemoResult:
    out = Path(out)
    prepare_out(out)
    with no_network():
        return _run(out, embedder, pdf, log)


def _run(out: Path, embedder_kind: str, pdf: bool, log) -> DemoResult:
    from shineeye_hunter.bot.checker import Checker, summarize_scan
    from shineeye_hunter.bot.config import BotConfig
    from shineeye_hunter.bot.service import Bot
    from shineeye_hunter.campaigns import FingerprintStore, cluster
    from shineeye_hunter.clone import add_reference, scan_url
    from shineeye_hunter.clone.embedding import get_embedder
    from shineeye_hunter.db import HitStore
    from shineeye_hunter.scorer import FLAG_THRESHOLD, score_domain
    from shineeye_hunter.takedown.cases import CaseStore
    from shineeye_hunter.takedown.pack import PackRefused, build_pack

    db = out / DB_NAME
    refs = out / "references"
    shots = out / "screenshots"
    shots.mkdir()
    result = DemoResult(out)
    embedder = get_embedder(embedder_kind)

    # 1. Hunter: score every domain in the synthetic certificate feed.
    log("1. Hunter: synthetic certificate feed")
    domains = [line.strip() for line in FEED.read_text().splitlines() if line.strip() and not line.startswith("#")]
    result.feed_total = len(domains)
    store = HitStore(db)
    try:
        for domain in domains:
            scored = score_domain(domain)
            if scored.score >= FLAG_THRESHOLD:
                store.save(scored)
                result.hits.append({"domain": domain, "score": scored.score, "reasons": scored.reasons,
                                    "has_page": hosted(domain)})
    finally:
        store.close()
    log(f"   {len(domains)} new certificate domains, {len(result.hits)} flagged (score >= {FLAG_THRESHOLD})")
    for hit in result.hits:
        log(f"   {hit['score']:>3}  {hit['domain']}  ({'; '.join(hit['reasons'])})")
    for domain, note in BELOW_LINE_NOTES.items():
        if domain in domains and domain not in {h["domain"] for h in result.hits}:
            log(f"   {score_domain(domain).score:>3}  {domain}  not flagged: {note}")

    # 2. Reference: screenshot the fabricated "official-style" page for the visual check.
    add_reference(REFERENCE_URL, references=refs, name="demo_reference", allow_unofficial=True, offline_sites=SITES)

    # 3. Scanner: open each flagged domain that has a (fabricated) page.
    log("2. Scanner: clone detection on flagged sites (pages served from local files)")
    for hit in result.hits:
        if not hit["has_page"]:
            continue
        url = f"https://{hit['domain']}/"
        scan = scan_url(url, references=refs, embedder=embedder, db=db, offline_sites=SITES,
                        screenshot_path=shots / f"{hit['domain']}.png")
        entry = {"domain": hit["domain"], "risk_score": scan.risk_score, "verdict": scan.verdict,
                 "clone_score": scan.clone.clone_score, "clone_reasons": scan.clone.reasons,
                 "fingerprint_id": scan.fingerprint_id, "notes": scan.notes}
        result.scans.append(entry)
        result.blocked_requests += sum(1 for n in scan.notes if n.startswith("blocked "))
        log(f"   risk {scan.risk_score:>3} clone {scan.clone.clone_score:>3}  {hit['domain']}: {scan.verdict}")
        for reason in scan.clone.reasons:
            log(f"        {reason}")
        for note in scan.notes:
            if note.startswith("blocked "):
                log(f"        {note} (answered locally with an empty 204)")
    unscanned = [h["domain"] for h in result.hits if not h["has_page"]]
    if unscanned:
        log(f"   not scanned (no demo page; a live run would try): {', '.join(unscanned)}")
        for domain in unscanned:
            if domain in NOT_HOSTED_NOTES:
                log(f"        {domain}: {NOT_HOSTED_NOTES[domain]}")

    # 4. Campaigns: group the scanned sites by shared kit fingerprints.
    log("3. Campaigns: shared phishing-kit fingerprints")
    fps_store = FingerprintStore(db)
    try:
        fps = fps_store.all()
    finally:
        fps_store.close()
    for campaign in cluster(fps):
        entry = {"id": campaign.id, "sites": [m.host for m in campaign.members],
                 "confidence": campaign.confidence, "reasons": campaign.reasons}
        result.campaigns.append(entry)
        log(f"   {campaign.id}: {len(campaign.members)} sites, confidence {campaign.confidence}%: "
            f"{', '.join(entry['sites'])}")
        for reason in campaign.reasons[:4]:
            log(f"        {reason}")

    # 5. WhatsApp bot: the replies a voter would get (text; voice notes need clips or MMS).
    log("4. WhatsApp bot: forwarded messages")

    def scanner(url: str) -> dict:
        return summarize_scan(scan_url(url, references=refs, embedder=embedder, offline_sites=SITES))

    bot = Bot(BotConfig(db=str(out / "shineeye_demo_bot.db"), reply_mode="text"), checker=Checker(scanner=scanner))
    for msg in yaml.safe_load(MESSAGES.read_text(encoding="utf-8")):
        verdict, reply = bot.check(msg["text"])
        result.bot.append({"message": msg["text"], "expected_language": msg["language"],
                           "language": verdict.language, "verdict": verdict.verdict,
                           "reasons": [k for k, _ in verdict.reasons], "reply": reply})
        log(f"   [{verdict.language}] {verdict.verdict:<10} <- {msg['text'][:70]}{'...' if len(msg['text']) > 70 else ''}")
        for line in reply.splitlines():
            if line.strip():
                log(f"        | {line}")

    # 6. Human review, then takedown packs. Unreviewed sites are refused.
    log("5. Takedown: two different reviewers confirm, then the evidence pack is built (nothing is sent)")
    by_host = {s["domain"]: s for s in result.scans}
    cases = CaseStore(db)
    try:
        for host in ("inec-pvc-verify.xyz", "inec-voter-grant.top"):
            if host in by_host:
                for reviewer in REVIEWERS:  # two-person rule: two different reviewers confirm
                    case = cases.review(by_host[host]["fingerprint_id"], True, reviewer,
                                        "Demo: fabricated site, confirmed against the demo reference")
                    log(f"   {reviewer} confirmed {host} ({case.progress})")
                result.reviews.append({"domain": host, "status": case.status, "reviewer": " and ".join(REVIEWERS)})
    finally:
        cases.close()

    def pack_scan(url: str):
        with tempfile.TemporaryDirectory() as tmp:
            shot = Path(tmp) / "shot.png"
            res = scan_url(url, references=refs, embedder=embedder, screenshot_path=shot, offline_sites=SITES)
            return res, shot.read_bytes()

    lookups = {"scan": pack_scan, "http_get": demo_http_get, "whois": demo_whois, "resolve": demo_resolve}
    for review in result.reviews:
        fid = by_host[review["domain"]]["fingerprint_id"]
        pack = build_pack(fid, db, out / "packs", pdf=pdf, **lookups)
        ev = pack.evidence
        entry = {"domain": review["domain"], "directory": str(pack.directory), "pdf": str(pack.pdf) if pack.pdf else None,
                 "pdf_sha256": pack.pdf_sha256, "registrar": ev.registration.registrar if ev.registration else None,
                 "contacts": len(ev.contacts), "screenshot_sha256": ev.screenshot_sha256}
        result.packs.append(entry)
        log(f"   pack for {review['domain']}: {pack.pdf or pack.directory / 'pack.html'}")
    for scan in result.scans:
        if scan["domain"] in {r["domain"] for r in result.reviews}:
            continue
        try:
            build_pack(scan["fingerprint_id"], db, out / "packs", pdf=False, **lookups)
        except PackRefused as exc:
            result.refused.append({"domain": scan["domain"], "reason": str(exc)})
    if result.refused:
        log(f"   refused for {len(result.refused)} unreviewed site(s), e.g. {result.refused[0]['domain']}: "
            "a human must confirm each site first")
    return result
