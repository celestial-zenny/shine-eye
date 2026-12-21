"""Takedown evidence packs: lookups, review gate, contacts, HTML/PDF, CLI (offline).

RDAP and WHOIS answers come from synthetic fixtures in tests/fixtures/rdap/;
no registry or suspect site is contacted.
"""

import hashlib
import json
from pathlib import Path

import pytest

pytest.importorskip("yaml")

from shineeye_hunter.campaigns import Fingerprint, FingerprintStore
from shineeye_hunter.cli import main
from shineeye_hunter.takedown import lookup
from shineeye_hunter.takedown.cases import CaseStore
from shineeye_hunter.takedown.contacts import contacts_for, load_contacts
from shineeye_hunter.takedown.pack import (PackRefused, build_pack, defang_url, gather, html_to_pdf,
                                           render_html, write_pack)

RDAP = Path(__file__).parent / "fixtures" / "rdap"
DOMAIN_JSON = json.loads((RDAP / "domain_inec-pvc-verify.xyz.json").read_text())
IP_JSON = json.loads((RDAP / "ip_203.0.113.10.json").read_text())
WHOIS_NG = (RDAP / "whois_ng.txt").read_text()
PERSONAL = ("Private Person Name", "scammer-personal@mail.example")
PNG = bytes.fromhex("89504e470d0a1a0a") + b"fake screenshot bytes"


def http_get(url):
    if "/domain/" in url:
        return DOMAIN_JSON
    if "/ip/" in url:
        return IP_JSON
    raise AssertionError(url)


def http_down(url):
    raise lookup.LookupFailed("ConnectError: offline")


def whois(server, query):
    if server == lookup.WHOIS_IANA:
        return "domain: NG\nrefer: whois.nic.net.ng\n"
    assert server == "whois.nic.net.ng"
    return WHOIS_NG


def resolve(host, port):
    return [(0, 0, 0, "", ("203.0.113.10", 0))]


def make_fp(host="inec-pvc-verify.xyz", title="INEC PVC Verification", official=False, risk=76, tags=None):
    return Fingerprint(
        url=f"https://{host}/verify", final_url=f"https://{host}/verify", host=host, title=title,
        html_tags=tags or ["html", "head", "title", "body", "form", "input", "input"], html_hash="80f53e3cff48f919",
        script_hashes=["7277ad14192321ee"], style_hashes=["6d382bebcf5b048a"], favicon_hash=2121333528,
        form_fields=["bvn", "nin"], form_actions=["/api/v1/collect"], official=official, risk_score=risk,
    )


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "hits.db"
    store = FingerprintStore(path)
    store.save(make_fp())                                        # 1
    store.save(make_fp("inec-adhoc.netlify.app"))                # 2, same kit -> campaign
    official = make_fp("cvr.inecnigeria.org", official=True, tags=["section"] * 40)
    official.html_hash, official.favicon_hash = "0fficial", 1
    official.script_hashes, official.style_hashes = ["0fficial-js"], ["0fficial-css"]
    store.save(official)                                         # 3, official INEC page
    store.save(make_fp("inec-portal.com.ng", tags=["div"] * 30))  # 4
    store.close()
    return path


def confirm(db, site_id, reviewers=("R1", "R2")):
    cases = CaseStore(db)
    for reviewer in reviewers:  # two-person rule
        cases.review(site_id, True, reviewer, "PVC lure")
    cases.close()


def fake_scan(url):
    class Result:
        def as_dict(self):
            return {"final_url": url, "risk_score": 81, "clone_reasons": ["+15 asks for BVN, NIN"], "notes": []}
    return Result(), PNG


GATHER = {"http_get": http_get, "whois": whois, "resolve": resolve, "scan": fake_scan}


# --- lookups ------------------------------------------------------------------

def test_parse_rdap_domain():
    reg = lookup.parse_rdap_domain("inec-pvc-verify.xyz", DOMAIN_JSON)
    assert reg.registrar == "Example Registrar Ltd (synthetic)"
    assert reg.registrar_iana_id == "9999"
    assert reg.created == "2026-10-01T09:12:44Z" and reg.expires.startswith("2027-10-01")
    assert reg.abuse_email == "abuse@registrar.example" and reg.abuse_phone == "+1.5555550100"
    assert reg.nameservers == ["ns1.example-dns.net", "ns2.example-dns.net"]
    assert "server hold" in reg.status
    assert not any(p in json.dumps(lookup.as_dict(reg)) for p in PERSONAL)


def test_parse_rdap_ip():
    net = lookup.parse_rdap_ip("203.0.113.10", IP_JSON)
    assert net.org == "Example Hosting Co (synthetic)" and net.name == "EXAMPLE-HOSTING-NET"
    assert net.abuse_email == "abuse@hosting.example"
    assert net.range == "203.0.113.0 - 203.0.113.255"


def test_registration_falls_back_to_whois():
    reg = lookup.lookup_registration("www.inec-portal.com.ng", http_down, whois)
    assert reg.source == "whois" and reg.domain == "inec-portal.com.ng"
    assert reg.registrar == "Example NG Registrar (synthetic)"
    assert reg.created == "2026-10-09T07:30:00Z"
    assert reg.abuse_email == "abuse@ng-registrar.example"
    assert reg.nameservers == ["ns1.ng-dns.example", "ns2.ng-dns.example"]
    assert not any(p in json.dumps(lookup.as_dict(reg)) for p in PERSONAL)


def test_registration_reports_both_failures():
    def whois_down(server, query):
        raise lookup.LookupFailed("whois: timed out")

    reg = lookup.lookup_registration("inec-pvc-verify.xyz", http_down, whois_down)
    assert reg.registrar is None
    assert "RDAP" in reg.error and "WHOIS" in reg.error


def test_registration_of_bare_ip():
    assert "bare IP" in lookup.lookup_registration("203.0.113.10", http_get, whois).error


def test_hosting():
    hosting = lookup.lookup_hosting("inec-adhoc.netlify.app", http_get, resolve)
    assert hosting.free_host == "netlify.app"
    assert hosting.ips == ["203.0.113.10"] and hosting.networks[0].abuse_email == "abuse@hosting.example"


def test_hosting_dns_failure_and_loopback():
    def nxdomain(host, port):
        raise OSError("Name or service not known")

    assert "DNS" in lookup.lookup_hosting("gone.xyz", http_get, nxdomain).error
    local = lookup.lookup_hosting("x.xyz", http_down, lambda h, p: [(0, 0, 0, "", ("127.0.0.1", 0))])
    assert "local address" in local.networks[0].error


def test_domain_age():
    reg = lookup.Registration("x.xyz", created="2000-01-01T00:00:00Z")
    assert reg.age_days > 9000
    assert lookup.Registration("x.xyz", created="garbage").age_days is None


# --- contacts -----------------------------------------------------------------

def test_contacts_order_and_sources():
    reg = lookup.parse_rdap_domain("inec-pvc-verify.xyz", DOMAIN_JSON)
    hosting = lookup.lookup_hosting("inec-pvc-verify.xyz", http_get, resolve)
    contacts = contacts_for(reg, hosting, load_contacts())
    assert [c.role for c in contacts[:2]] == ["registrar", "network"]
    assert contacts[0].email == "abuse@registrar.example" and contacts[0].source == "RDAP"
    assert any(c.role == "inec" for c in contacts)
    assert not any("NiRA" in c.name for c in contacts)  # .ng only


def test_contacts_free_host_and_ng():
    hosting = lookup.lookup_hosting("inec-adhoc.netlify.app", http_get, resolve)
    assert contacts_for(None, hosting, load_contacts())[0].name == "Netlify abuse"
    reg = lookup.lookup_registration("inec-portal.com.ng", http_down, whois)
    assert any("NiRA" in c.name for c in contacts_for(reg, hosting, load_contacts()))


def test_network_keyword_contact():
    hosting = lookup.Hosting("x.xyz", None, ["104.16.0.1"], [lookup.Network("104.16.0.1", name="CLOUDFLARENET")])
    assert any(c.name == "Cloudflare abuse" for c in contacts_for(None, hosting, load_contacts()))


def test_listed_contacts_start_unverified():
    data = load_contacts()
    entries = [e for k in ("inec", "nigeria", "blocklists") for e in data[k]] + list(data["free_hosts"].values())
    assert entries and not any(e.get("verified") for e in entries)


# --- review gate ----------------------------------------------------------------

def test_unreviewed_site_is_refused(db):
    with pytest.raises(PackRefused, match="not reviewed"):
        gather(1, db, **GATHER)


def test_rejected_site_is_refused(db):
    cases = CaseStore(db)
    cases.review(1, False, "Nerissa", "real NGO page")
    cases.close()
    with pytest.raises(PackRefused, match="rejected"):
        gather(1, db, **GATHER)


def test_official_site_is_always_refused(db):
    confirm(db, 3)
    for draft in (False, True):
        with pytest.raises(PackRefused, match="official INEC"):
            gather(3, db, draft=draft, **GATHER)


def test_unknown_site(db):
    with pytest.raises(PackRefused, match="no scanned site"):
        gather(99, db, **GATHER)


def test_draft_of_unreviewed_site(db):
    ev = gather(1, db, draft=True, **GATHER)
    assert ev.draft
    assert "DRAFT: NOT REVIEWED" in render_html(ev)


def test_confirmed_site_is_not_draft_even_with_flag(db):
    confirm(db, 1)
    ev = gather(1, db, draft=True, **GATHER)
    assert not ev.draft


def test_case_rules(db):
    cases = CaseStore(db)
    with pytest.raises(ValueError, match="reviewer"):
        cases.review(1, True, "  ")
    with pytest.raises(ValueError, match="not been confirmed"):
        cases.set_status(1, "reported")
    cases.review(1, False, "R1")
    with pytest.raises(ValueError, match="not been confirmed"):
        cases.set_status(1, "down")
    cases.review(1, True, "R1")
    cases.review(1, True, "R2")
    assert cases.set_status(1, "reported").status == "reported"
    assert cases.set_status(1, "down", "registrar suspended it").note == "registrar suspended it"
    cases.close()


# --- evidence -------------------------------------------------------------------

def test_gather_confirmed(db):
    confirm(db, 1)
    ev = gather(1, db, **GATHER)
    assert ev.pack_id.startswith("SE-0001-")
    assert ev.case.reviewer == "R2" and ev.case.confirmed_by == ("R1", "R2")
    assert ev.campaign is not None and {m.host for m in ev.campaign.members} >= {"inec-adhoc.netlify.app"}
    assert ev.registration.registrar == "Example Registrar Ltd (synthetic)"
    assert ev.screenshot == PNG and ev.scan["risk_score"] == 81
    assert ev.domain_score >= 40
    saved = next(f for f in FingerprintStore(db).all() if f.id == 1).infra
    assert saved.registrar == "Example Registrar Ltd (synthetic)" and saved.ips  # reused for campaigns


def test_free_host_skips_registrar_lookup(db):
    confirm(db, 2)
    ev = gather(2, db, **GATHER)
    assert ev.registration is None
    assert "free hosting" in render_html(ev)


def test_scan_failure_is_noted(db):
    confirm(db, 1)

    def broken(url):
        raise RuntimeError("site is down")

    ev = gather(1, db, **{**GATHER, "scan": broken})
    assert ev.screenshot is None and "site is down" in ev.scan_error
    assert "No fresh screenshot" in render_html(ev)


def test_html_escapes_page_content(tmp_path):
    db = tmp_path / "h.db"
    store = FingerprintStore(db)
    store.save(make_fp(title="<script>alert(1)</script><img src=http://evil.example/x>"))
    store.close()
    confirm(db, 1)
    html = render_html(gather(1, db, **GATHER))
    assert "<script>alert" not in html and "<img src=http://evil" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_pack_leaves_out_registrant_data(db):
    confirm(db, 1)
    ev = gather(1, db, **GATHER)
    assert not any(p in render_html(ev) or p in json.dumps(ev.as_dict()) for p in PERSONAL)


def test_urls_are_defanged():
    assert defang_url("https://inec-pvc.xyz/a.b") == "hxxps://inec-pvc[.]xyz/a.b"
    assert defang_url("inec-pvc.xyz") == "inec-pvc[.]xyz"


def test_write_pack_html(db, tmp_path):
    confirm(db, 1)
    result = write_pack(gather(1, db, **GATHER), tmp_path / "packs", pdf=False)
    assert (result.directory / "pack.html").exists()
    meta = json.loads(result.json.read_text())
    assert meta["screenshot"]["sha256"] == hashlib.sha256(PNG).hexdigest()
    assert result.screenshot.read_bytes() == PNG
    assert meta["review"]["reviewer"] == "R2"


# --- PDF (needs headless Chromium) ----------------------------------------------

@pytest.fixture
def chromium(browser_ok):
    return browser_ok


def test_build_pack_pdf(db, tmp_path, chromium):
    confirm(db, 1)
    result = build_pack(1, db, tmp_path / "packs", **GATHER)
    data = result.pdf.read_bytes()
    assert data.startswith(b"%PDF") and hashlib.sha256(data).hexdigest() == result.pdf_sha256
    case = CaseStore(db).get(1)
    assert case.pack_path == str(result.pdf) and case.pack_sha256 == result.pdf_sha256


def test_draft_pdf_is_named_draft_and_not_recorded(db, tmp_path, chromium):
    result = build_pack(1, db, tmp_path / "packs", draft=True, **GATHER)
    assert result.pdf.name == "DRAFT_pack.pdf"
    assert CaseStore(db).get(1) is None


def test_pdf_renderer_makes_no_requests(chromium, fixture_server):
    base, received = fixture_server
    html_to_pdf(f"<img src='{base}/harvest-from-pdf.png'><script>fetch('{base}/harvest-js')</script>")
    assert not any("harvest" in r for r in received)


# --- CLI ------------------------------------------------------------------------

def test_cli_flow(db, tmp_path, capsys):
    assert main(["takedown", "list", "--db", str(db)]) == 0
    out = capsys.readouterr().out
    assert "inec-pvc-verify.xyz" in out and "unreviewed" in out and "cvr.inecnigeria.org" not in out

    assert main(["takedown", "pack", "1", "--db", str(db), "--no-capture", "--html",
                 "--out", str(tmp_path / "p")]) == 1
    assert "not reviewed" in capsys.readouterr().out

    assert main(["takedown", "review", "1", "--confirm", "--reviewer", "R1", "--db", str(db)]) == 0
    assert main(["takedown", "mark", "1", "reported", "--db", str(db)]) == 1  # 1 of 2
    assert main(["takedown", "review", "1", "--confirm", "--reviewer", "R1", "--db", str(db)]) == 1  # same person
    assert main(["takedown", "review", "1", "--confirm", "--reviewer", "R2", "--db", str(db)]) == 0
    assert main(["takedown", "review", "3", "--confirm", "--reviewer", "R1", "--db", str(db)]) == 1
    assert main(["takedown", "mark", "4", "reported", "--db", str(db)]) == 1
    assert main(["takedown", "mark", "1", "reported", "--db", str(db)]) == 0
    capsys.readouterr()

    assert main(["takedown", "list", "--json", "--db", str(db)]) == 0
    rows = {r["id"]: r for r in json.loads(capsys.readouterr().out)}
    assert rows[1]["status"] == "reported" and rows[1]["campaign"] == "C1"
    assert rows[4]["status"] == "unreviewed"


def test_two_person_rule(db):
    cases = CaseStore(db)
    first = cases.review(1, True, "R1")
    assert first.status == "pending" and first.progress == "1 of 2"
    with pytest.raises(ValueError, match="already confirmed"):
        cases.review(1, True, "R1")
    with pytest.raises(PackRefused, match="1 of 2"):
        gather(1, db, **GATHER)
    assert gather(1, db, draft=True, **GATHER).draft  # a draft copy is still allowed
    second = cases.review(1, True, "R2")
    assert second.status == "confirmed" and second.confirmed_by == ("R1", "R2")
    assert not gather(1, db, **GATHER).draft
    # Any single reviewer can reject; confirming starts again from zero.
    assert cases.review(1, False, "R3").status == "rejected"
    assert cases.review(1, True, "R1").progress == "1 of 2"
    cases.close()


def test_one_person_confirmations_from_before_the_rule_go_back_to_pending(db):
    import sqlite3

    conn = sqlite3.connect(db)
    CaseStore(db).close()
    conn.execute("INSERT INTO takedown_cases VALUES (1, 'confirmed', 'R1', '', '2026-12-20T10:00:00+00:00', "
                 "'2026-12-20T10:00:00+00:00', NULL, NULL)")
    conn.execute("INSERT INTO takedown_cases VALUES (2, 'reported', 'R1', '', '2026-12-20T10:00:00+00:00', "
                 "'2026-12-20T10:00:00+00:00', NULL, NULL)")
    conn.commit()
    cases = CaseStore(db)
    assert cases.get(1).progress == "1 of 2" and cases.get(2).status == "reported"
    assert cases.review(1, True, "R2").status == "confirmed"
    cases.close()
    CaseStore(db).close()  # idempotent
