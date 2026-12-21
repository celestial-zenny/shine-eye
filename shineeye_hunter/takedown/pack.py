"""Build a takedown evidence pack: one PDF (plus JSON and screenshot) per confirmed fake.

The pack is rendered from our own HTML in headless Chromium with JavaScript
off and every network request aborted. Everything taken from the suspect site
(title, URLs, field names) is HTML-escaped, so a page cannot inject content
into its own takedown pack. Nothing is sent anywhere: a reviewer reads the
pack and files the reports by hand.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html import escape
from pathlib import Path

from shineeye_hunter.campaigns import Campaign, Fingerprint, FingerprintStore, campaign_of
from shineeye_hunter.campaigns.infra import from_lookups
from shineeye_hunter.scorer import is_whitelisted, score_domain
from shineeye_hunter.takedown import lookup
from shineeye_hunter.takedown.cases import PACKABLE, Case, CaseStore
from shineeye_hunter.takedown.contacts import Contact, contacts_for, load_contacts

STYLESHEET = Path(__file__).parent / "data" / "pack.css"
DEFAULT_OUT = Path("packs")
ROLE_LABELS = {"registrar": "Registrar", "host": "Hosting service", "network": "Network",
               "inec": "INEC", "nigeria": "Nigeria", "blocklist": "Blocklist"}


LOGO_SVG = (
    "<svg class='mast-logo' viewBox='0 0 64 64' aria-hidden='true'>"
    "<path d='M32 3 L57 11.5 V30 C57 45.5 46.5 56 32 61 C17.5 56 7 45.5 7 30 V11.5 Z' fill='#0F7A58'/>"
    "<path d='M13.5 33 C19.5 22.5 44.5 22.5 50.5 33 C44.5 43.5 19.5 43.5 13.5 33 Z' fill='#fff'/>"
    "<circle cx='32' cy='33' r='8' fill='#0B6E4F'/><circle cx='32' cy='33' r='3.6' fill='#0A1A12'/>"
    "<circle cx='34.8' cy='30.2' r='1.7' fill='#fff'/>"
    "<path d='M46 6.5 l1.3 3.2 3.2 1.3 -3.2 1.3 -1.3 3.2 -1.3 -3.2 -3.2 -1.3 3.2 -1.3 Z' fill='#F2B705'/></svg>"
)


class PackRefused(ValueError):
    pass


@dataclass
class Evidence:
    pack_id: str
    generated_at: str
    draft: bool
    fingerprint: Fingerprint
    case: Case | None
    campaign: Campaign | None = None
    scan: dict | None = None  # ScanResult.as_dict() from a fresh capture
    scan_error: str | None = None
    screenshot: bytes | None = None
    captured_at: str | None = None
    domain_score: int = 0
    domain_reasons: list[str] = field(default_factory=list)
    registration: lookup.Registration | None = None
    hosting: lookup.Hosting | None = None
    contacts: list[Contact] = field(default_factory=list)
    ledger_head: dict | None = None        # {"seq", "entry_hash"} when the pack was built
    ledger_checkpoint: dict | None = None  # the newest signed checkpoint then

    @property
    def screenshot_sha256(self) -> str | None:
        return hashlib.sha256(self.screenshot).hexdigest() if self.screenshot else None

    def as_dict(self) -> dict:
        fp = self.fingerprint
        return {
            "pack_id": self.pack_id,
            "generated_at": self.generated_at,
            "draft": self.draft,
            "ledger": {"head": self.ledger_head, "checkpoint": self.ledger_checkpoint},
            "review": None if self.case is None else {
                "status": self.case.status, "reviewer": self.case.reviewer,
                "note": self.case.note, "reviewed_at": self.case.reviewed_at,
            },
            "site": {"fingerprint_id": fp.id, "url": fp.url, "final_url": fp.final_url, "host": fp.host,
                     "title": fp.title, "first_scanned_at": fp.scanned_at, "risk_score": fp.risk_score},
            "domain_score": self.domain_score,
            "domain_reasons": self.domain_reasons,
            "scan": self.scan,
            "scan_error": self.scan_error,
            "screenshot": {"captured_at": self.captured_at, "sha256": self.screenshot_sha256},
            "fingerprint": {
                "html_hash": fp.html_hash, "html_tags": len(fp.html_tags), "favicon_mmh3": fp.favicon_hash,
                "script_sha256": fp.script_hashes, "stylesheet_sha256": fp.style_hashes,
                "form_fields": fp.form_fields, "form_actions": fp.form_actions,
            },
            "campaign": None if self.campaign is None else {
                "id": self.campaign.id, "confidence": self.campaign.confidence, "reasons": self.campaign.reasons,
                "sites": [{"fingerprint_id": m.id, "host": m.host, "final_url": m.final_url}
                          for m in self.campaign.members],
            },
            "registration": lookup.as_dict(self.registration) if self.registration else None,
            "hosting": lookup.as_dict(self.hosting) if self.hosting else None,
            "contacts": [c.__dict__ for c in self.contacts],
        }


@dataclass
class PackResult:
    directory: Path
    pdf: Path | None
    json: Path
    screenshot: Path | None
    pdf_sha256: str | None
    evidence: Evidence


# --- gathering ------------------------------------------------------------------

def defang_url(url: str) -> str:
    """hxxps://inec-pvc[.]xyz/apply: readable, not clickable."""
    scheme, sep, rest = url.partition("://")
    if not sep:
        scheme, rest = "", url
    host, slash, path = rest.partition("/")
    out = host.replace(".", "[.]") + slash + path
    return f"{scheme.replace('http', 'hxxp')}://{out}" if scheme else out


def gather(
    fingerprint_id: int,
    db: str | Path,
    *,
    draft: bool = False,
    capture: bool = True,
    scan=None,
    http_get: lookup.HttpGet = lookup.default_http_get,
    whois: lookup.Whois = lookup.default_whois,
    resolve=None,
    contacts_data: dict | None = None,
    now: datetime | None = None,
) -> Evidence:
    """Collect everything a pack holds. ``scan(url) -> (ScanResult, screenshot bytes)``."""
    store = FingerprintStore(db)
    cases = CaseStore(db)
    try:
        fps = store.all()
        case = cases.get(fingerprint_id)
        head, checkpoint = cases.ledger.head(), cases.ledger.latest_checkpoint()
    finally:
        store.close()
        cases.close()
    ledger_head = {"seq": head.seq, "entry_hash": head.entry_hash} if head else None
    ledger_checkpoint = checkpoint.to_dict() if checkpoint else None
    fp = next((f for f in fps if f.id == fingerprint_id), None)
    if fp is None:
        raise PackRefused(f"no scanned site #{fingerprint_id}; see `shineeye takedown list`")
    if fp.official or is_whitelisted(fp.host):
        raise PackRefused(f"{fp.host} is an official INEC domain; ShineEye never requests its takedown")
    if not draft and (case is None or case.status not in PACKABLE):
        state = ("rejected by a reviewer" if case and case.status == "rejected"
                 else f"confirmed by {case.progress} reviewers" if case and case.status == "pending"
                 else "not reviewed yet")
        raise PackRefused(
            f"site #{fingerprint_id} is {state}. Two different team members must confirm it first "
            f"(`shineeye takedown review {fingerprint_id} --confirm --reviewer R1`, then R2), "
            "or pass --draft for a review copy that must not be sent"
        )

    now = now or datetime.now(timezone.utc)
    evidence = Evidence(
        pack_id=f"SE-{fp.id:04d}-{now:%Y%m%d%H%M}",
        generated_at=now.isoformat(timespec="seconds"),
        draft=draft and (case is None or case.status not in PACKABLE),
        fingerprint=fp,
        case=case,
        campaign=campaign_of(fps, fp.id),
        ledger_head=ledger_head,
        ledger_checkpoint=ledger_checkpoint,
    )
    domain = score_domain(fp.host)
    evidence.domain_score, evidence.domain_reasons = domain.score, domain.reasons

    if capture and scan is not None:
        try:
            result, shot = scan(fp.final_url)
            evidence.scan, evidence.screenshot = result.as_dict(), shot
            evidence.captured_at = now.isoformat(timespec="seconds")
        except Exception as exc:  # site down, browser missing...: the pack notes it
            evidence.scan_error = f"{type(exc).__name__}: {exc}"
    elif capture:
        evidence.scan_error = "page scanning is not installed"
    else:
        evidence.scan_error = "fresh capture skipped (--no-capture)"

    kwargs = {"resolve": resolve} if resolve else {}
    evidence.hosting = lookup.lookup_hosting(fp.host, http_get, **kwargs)
    if evidence.hosting.free_host is None:
        evidence.registration = lookup.lookup_registration(fp.host, http_get, whois)
    store = FingerprintStore(db)
    try:  # the same lookups feed campaign grouping (hosting and registrar signals)
        store.save_infra(fp.id, from_lookups(evidence.registration, evidence.hosting))
    finally:
        store.close()
    evidence.contacts = contacts_for(evidence.registration, evidence.hosting,
                                     contacts_data if contacts_data is not None else load_contacts())
    return evidence


def default_scanner(embedder: str = "clip", references=None, db=None, public_only: bool = True):
    """A scan function that also saves the screenshot, for gather().

    ``public_only`` (default) keeps the browser away from private addresses: the
    suspect site is attacker-controlled and may redirect to internal systems.
    """
    from shineeye_hunter.clone import DEFAULT_REFERENCES, scan_url

    def scan(url: str):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            shot = Path(tmp) / "shot.png"
            result = scan_url(url, references=references or DEFAULT_REFERENCES, embedder=embedder,
                              screenshot_path=shot, db=db, public_only=public_only)
            return result, shot.read_bytes()

    return scan


# --- HTML -------------------------------------------------------------------------

def _e(value) -> str:
    return escape("" if value is None else str(value))


def _rows(pairs: list[tuple[str, object]]) -> str:
    body = "".join(f"<tr><th>{_e(k)}</th><td>{v if isinstance(v, Markup) else _e(v) or '-'}</td></tr>"
                   for k, v in pairs)
    return f"<table class='kv'>{body}</table>"


class Markup(str):
    """Already-escaped HTML."""


def _list(items, empty="-") -> Markup:
    items = [i for i in items if i not in (None, "")]
    if not items:
        return Markup(_e(empty))
    return Markup("<ul>" + "".join(f"<li>{_e(i)}</li>" for i in items) + "</ul>")


def _code_list(items, empty="none") -> Markup:
    items = list(items)
    if not items:
        return Markup(_e(empty))
    return Markup("<br>".join(f"<code>{_e(i)}</code>" for i in items))


def render_html(ev: Evidence) -> str:
    fp = ev.fingerprint
    scan = ev.scan or {}
    reg, hosting = ev.registration, ev.hosting
    parts: list[str] = []

    if ev.draft:
        parts.append("<div class='banner draft'>DRAFT: NOT REVIEWED. Do not send. "
                     "A team member must confirm this site before any takedown request.</div>")
    elif ev.case:
        parts.append(f"<div class='banner ok'>Confirmed as a fake by {_e(ev.case.reviewer)} on "
                     f"{_e(ev.case.reviewed_at[:10])}. Status: {_e(ev.case.status)}.</div>")

    parts.insert(0, "<header class='masthead'>" + LOGO_SVG +
                 "<div><div class='mast-name'>Shine<span>Eye</span></div>"
                 "<div class='mast-sub'>Election impersonation monitoring &middot; Nigeria</div></div>"
                 f"<div class='mast-id'>Pack {_e(ev.pack_id)}</div></header>")
    parts.append(f"<h1>Takedown evidence pack</h1><p class='sub'><strong>{_e(defang_url(fp.host))}</strong> "
                 f"&middot; generated {_e(ev.generated_at)} UTC</p>")

    risk = scan.get("risk_score", fp.risk_score)
    age = reg.age_days if reg is not None else None
    others = (len(ev.campaign.members) - 1) if ev.campaign is not None and getattr(ev.campaign, "members", None) else 0
    asks = ", ".join(f.upper() if len(f) <= 3 else f for f in fp.form_fields) if fp.form_fields else "nothing"
    glance = [
        ("Risk score", f"{risk}/100" if risk is not None else "n/a", "danger" if (risk or 0) >= 60 else "warn"),
        ("Domain age", f"{age} days" if age is not None else ("free host" if reg is None else "unknown"),
         "danger" if age is not None and age <= 90 else "plain"),
        ("Same kit as", f"{others} other site{'s' if others != 1 else ''}", "warn" if others else "plain"),
        ("Page asks for", asks, "danger" if fp.form_fields else "plain"),
    ]
    parts.append("<div class='glance'>" + "".join(
        f"<div class='g g-{tone}'><div class='g-v'>{_e(value)}</div><div class='g-l'>{_e(label)}</div></div>"
        for label, value, tone in glance) + "</div>")
    parts.append("<h2>1. Summary</h2>" + _rows([
        ("Reported URL", defang_url(fp.url)),
        ("Final URL", defang_url(scan.get("final_url") or fp.final_url)),
        ("Page title", fp.title),
        ("Risk score", f"{risk} / 100" if risk is not None else None),
        ("Why", Markup(_list(
            ev.domain_reasons + list(scan.get("clone_reasons") or [])
        ))),
        ("First scanned", fp.scanned_at[:19].replace("T", " ") + " UTC"),
        ("Reviewer note", ev.case.note if ev.case else None),
    ]) + "<p class='small'>URLs are defanged (hxxp, [.]) so they cannot be clicked by accident. "
         "Exact values are in pack.json.</p>")

    parts.append("<h2>2. Screenshot</h2>")
    if ev.screenshot:
        data = base64.b64encode(ev.screenshot).decode("ascii")
        parts.append(f"<img class='shot' alt='screenshot' src='data:image/png;base64,{data}'>")
        parts.append(_rows([("Captured", f"{ev.captured_at} UTC"), ("SHA-256", ev.screenshot_sha256)]))
    else:
        parts.append(f"<p>No fresh screenshot: {_e(ev.scan_error)}</p>")
    if scan.get("notes"):
        parts.append(_rows([("Capture notes", Markup(_list(scan["notes"])))]))

    if reg is not None:
        rows = [("Domain", reg.domain), ("Source", reg.source.upper() or None),
                ("Registrar", reg.registrar), ("Registrar IANA ID", reg.registrar_iana_id),
                ("Registered", reg.created),
                ("Domain age", f"{reg.age_days} days" if reg.age_days is not None else None),
                ("Last changed", reg.updated), ("Expires", reg.expires),
                ("Status", Markup(_list(reg.status))), ("Name servers", Markup(_list(reg.nameservers))),
                ("Registrar abuse", " / ".join(x for x in (reg.abuse_email, reg.abuse_phone) if x) or None)]
        if reg.error:
            rows.append(("Lookup error", reg.error))
        parts.append("<h2>3. Domain registration</h2>" + _rows(rows) +
                     "<p class='small'>Registrant personal details are deliberately left out.</p>")
    else:
        parts.append(f"<h2>3. Domain registration</h2><p>{_e(fp.host)} is a subdomain of the free hosting "
                     f"service {_e(hosting.free_host)}. The hosting service, not a registrar, removes it.</p>")

    host_rows = [("Host", hosting.host), ("Free hosting service", hosting.free_host),
                 ("IP addresses", Markup(_list(hosting.ips)))]
    for net in hosting.networks:
        detail = ", ".join(x for x in (net.org, net.name, net.country, net.range) if x) or net.error
        host_rows.append((f"Network for {net.ip}", detail))
        if net.abuse_email:
            host_rows.append((f"Network abuse for {net.ip}", net.abuse_email))
    if hosting.error:
        host_rows.append(("Lookup error", hosting.error))
    parts.append("<h2>4. Hosting</h2>" + _rows(host_rows))

    parts.append("<h2>5. Phishing-kit fingerprint</h2>" + _rows([
        ("HTML structure hash", Markup(f"<code>{_e(fp.html_hash)}</code> ({len(fp.html_tags)} tags)")),
        ("Favicon hash (mmh3)", Markup(f"<code>{_e(fp.favicon_hash)}</code> &middot; Shodan: "
                                        f"<code>http.favicon.hash:{_e(fp.favicon_hash)}</code>")
         if fp.favicon_hash is not None else None),
        ("Script SHA-256", _code_list(fp.script_hashes)),
        ("Stylesheet SHA-256", _code_list(fp.style_hashes)),
        ("Form fields", ", ".join(fp.form_fields) or None),
        ("Form actions", ", ".join(fp.form_actions) or None),
    ]))

    if ev.campaign:
        c = ev.campaign
        rows = "".join(f"<tr><td>#{_e(m.id)}</td><td>{_e(defang_url(m.final_url))}</td>"
                       f"<td>{_e(m.risk_score)}</td></tr>" for m in c.members)
        parts.append(f"<h2>6. Campaign {_e(c.id)}</h2><p>This site shares a phishing kit with "
                     f"{len(c.members) - 1} other site(s) (confidence {_e(c.confidence)}).</p>"
                     f"{_list(c.reasons)}<table class='grid'><tr><th>Site</th><th>URL</th><th>Risk</th></tr>"
                     f"{rows}</table>")
    else:
        parts.append("<h2>6. Campaign</h2><p>No other scanned site shares this site's kit.</p>")

    contact_rows = "".join(
        f"<tr><td>{_e(ROLE_LABELS.get(c.role, c.role))}</td><td>{_e(c.name)}</td>"
        f"<td>{_e(' / '.join(x for x in (c.email, c.phone, c.url) if x))}"
        f"{'' if not c.note else '<br><span class=small>' + _e(c.note) + '</span>'}</td>"
        f"<td>{'from ' + _e(c.source) if c.source != 'contacts.yaml' else ('verified' if c.verified else '<b>check before use</b>')}</td></tr>"
        for c in ev.contacts
    )
    parts.append("<h2>7. Where to report</h2><table class='grid contacts'><tr><th>Role</th><th>Who</th>"
                 f"<th>Contact</th><th>Checked</th></tr>{contact_rows}</table>")

    parts.append("<h2>8. How this evidence was collected</h2><ul class='small'>"
                 "<li>The page was loaded in headless Chromium by ShineEye. No form was submitted and nothing "
                 "was typed or clicked; every non-GET request was answered inside the browser with an empty "
                 "204, so no data reached the site.</li>"
                 "<li>Registration data comes from RDAP (rdap.org) or WHOIS; hosting data from DNS and RDAP. "
                 "These sources can be incomplete or out of date.</li>"
                 "<li>Scores are automatic and explainable, not proof. A team member reviewed the site before "
                 "this pack was produced.</li>"
                 "<li>No data about people who reported or checked this link is included.</li></ul>")

    if ev.ledger_head:
        cp = ev.ledger_checkpoint
        parts.append("<h2>9. Evidence ledger</h2>" + _rows([
            ("Ledger head when built", f"entry {ev.ledger_head['seq']}, SHA-256 {ev.ledger_head['entry_hash']}"),
            ("Latest signed checkpoint", f"entry {cp['seq']}, {cp['entry_hash']}, key {cp['key_id']}, {cp['ts']} UTC"
             if cp else "none yet"),
        ]) + "<p class='small'>This pack's own ledger entry (kind <code>pack_created</code>) is written right after "
             "it is built, so it comes after the head above and holds this PDF's SHA-256. To check it: compute the "
             "PDF's SHA-256, find the entry with that value, and verify the chain and the next signed checkpoint "
             "with <code>shineeye ledger verify</code> (steps on the dashboard's /verify page).</p>")

    css = STYLESHEET.read_text(encoding="utf-8")
    return (f"<!doctype html><html><head><meta charset='utf-8'><title>{_e(ev.pack_id)}</title>"
            f"<style>{css}</style></head><body>{''.join(parts)}</body></html>")


# --- PDF and files -----------------------------------------------------------------

def html_to_pdf(html: str, footer: str = "") -> bytes:
    """Render trusted HTML to A4 PDF with JavaScript off and the network cut."""
    from playwright.sync_api import sync_playwright

    launch = {"headless": True}
    if os.environ.get("SHINEEYE_CHROMIUM_PATH"):
        launch["executable_path"] = os.environ["SHINEEYE_CHROMIUM_PATH"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**launch)
        try:
            context = browser.new_context(java_script_enabled=False, offline=True)
            page = context.new_page()
            page.route("**/*", lambda route: route.abort())
            page.set_content(html, wait_until="load")
            return page.pdf(
                format="A4", print_background=True,
                margin={"top": "16mm", "bottom": "18mm", "left": "14mm", "right": "14mm"},
                display_header_footer=True, header_template="<span></span>",
                footer_template=(f"<div style='font-size:8px;width:100%;text-align:center;color:#666'>"
                                 f"{escape(footer)} &middot; page <span class='pageNumber'></span> of "
                                 f"<span class='totalPages'></span></div>"),
            )
        finally:
            browser.close()


def write_pack(ev: Evidence, out_dir: str | Path = DEFAULT_OUT, pdf: bool = True) -> PackResult:
    directory = Path(out_dir) / f"{ev.pack_id}_{ev.fingerprint.host}"
    directory.mkdir(parents=True, exist_ok=True)
    shot_path = None
    if ev.screenshot:
        shot_path = directory / "screenshot.png"
        shot_path.write_bytes(ev.screenshot)
    pdf_path = pdf_hash = None
    if pdf:
        data = html_to_pdf(render_html(ev), footer=f"ShineEye {ev.pack_id}{' DRAFT' if ev.draft else ''}")
        pdf_path = directory / ("DRAFT_pack.pdf" if ev.draft else "pack.pdf")
        pdf_path.write_bytes(data)
        pdf_hash = hashlib.sha256(data).hexdigest()
    else:
        (directory / "pack.html").write_text(render_html(ev), encoding="utf-8")
    meta = ev.as_dict()
    meta["files"] = {"pdf": pdf_path.name if pdf_path else None, "pdf_sha256": pdf_hash,
                     "screenshot": shot_path.name if shot_path else None}
    json_path = directory / "pack.json"
    json_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return PackResult(directory, pdf_path, json_path, shot_path, pdf_hash, ev)


def build_pack(fingerprint_id: int, db: str | Path, out_dir: str | Path = DEFAULT_OUT, *,
               pdf: bool = True, **gather_kwargs) -> PackResult:
    ev = gather(fingerprint_id, db, **gather_kwargs)
    result = write_pack(ev, out_dir, pdf=pdf)
    if not ev.draft and result.pdf:
        cases = CaseStore(db)
        try:
            cases.set_pack(fingerprint_id, str(result.pdf), result.pdf_sha256)
        finally:
            cases.close()
    return result
