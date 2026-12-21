import httpx
"""`shineeye sync`: what leaves the machine, and how it lands in Supabase (offline).

Supabase is faked in memory behind ``httpx.MockTransport``; it understands the
few PostgREST and Storage calls sync makes (upsert, delete by sync_id, list,
upload), so tests check the end state of the dashboard tables.
"""

import hashlib
import io
import json
import sqlite3
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

import pytest

httpx = pytest.importorskip("httpx")
pytest.importorskip("yaml")

from shineeye_hunter import sync_cli
from shineeye_hunter.campaigns import Fingerprint, FingerprintStore
from shineeye_hunter.cli import main
from shineeye_hunter.db import DayStats, HitStore
from shineeye_hunter.scorer import score_domain
from shineeye_hunter.sync import SupabaseClient, SupabaseError, collect, public_url, run_sync
from shineeye_hunter.takedown.cases import CaseStore

KEY = "service-key-for-tests-0123456789"
REVIEWER, NOTE = "Reviewer Person", "private review note"
SENDER_HASH = "a1b2c3d4e5f6sender"
KIT_TAGS = ["html", "head", "title", "body"] + ["div", "p", "span", "a"] * 6 + ["form", "input", "input"]


class FakeSupabase:
    def __init__(self, fail_on: str | None = None):
        self.tables: dict[str, dict] = {}
        self.files: dict[str, bytes] = {}
        self.requests: list[httpx.Request] = []
        self.fail_on = fail_on

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        assert request.headers["apikey"] == KEY and request.headers["authorization"] == f"Bearer {KEY}"
        path, query = request.url.path, parse_qs(urlsplit(str(request.url)).query)
        if self.fail_on and self.fail_on in f"{request.method} {path}":
            return httpx.Response(500, text="boom")
        if path.startswith("/rest/v1/"):
            table = self.tables.setdefault(path.removeprefix("/rest/v1/"), {})
            if request.method == "POST" and "on_conflict" in query:
                cols = query["on_conflict"][0].split(",")
                for row in json.loads(request.content):
                    k = row[cols[0]] if len(cols) == 1 else tuple(row[c] for c in cols)
                    table[k] = {**table.get(k, {}), **row}
                return httpx.Response(201)
            if request.method == "POST":
                row = json.loads(request.content)
                table[row["id"]] = row
                return httpx.Response(201)
            if request.method == "GET":
                rows = list(table.values())
                for col, vals in query.items():
                    if vals[0] == "is.null":
                        rows = [r for r in rows if r.get(col) is None]
                return httpx.Response(200, json=rows)
            if request.method == "PATCH":
                match = {col: vals[0].removeprefix("eq.") for col, vals in query.items()}
                for r in table.values():
                    if all(str(r.get(c)) == v for c, v in match.items()):
                        r.update(json.loads(request.content))
                return httpx.Response(204)
            if request.method == "DELETE" and "sync_id" in query:
                keep = query["sync_id"][0].removeprefix("neq.")
                for k in [k for k, r in table.items() if r["sync_id"] != keep]:
                    del table[k]
                return httpx.Response(204)
            if request.method == "DELETE":
                match = {col: vals[0].removeprefix("eq.") for col, vals in query.items()}
                for k in [k for k, r in table.items() if all(str(r.get(c)) == v for c, v in match.items())]:
                    del table[k]
                return httpx.Response(204)
        if path == "/storage/v1/object/list/evidence":
            prefix = json.loads(request.content)["prefix"] + "/"
            return httpx.Response(200, json=[{"name": p.removeprefix(prefix)} for p in self.files if p.startswith(prefix)])
        if path.startswith("/storage/v1/object/evidence/"):
            assert request.headers["x-upsert"] == "true"
            self.files[path.removeprefix("/storage/v1/object/evidence/")] = request.content
            return httpx.Response(200, json={})
        raise AssertionError(f"unexpected {request.method} {path}")

    def client(self) -> SupabaseClient:
        return SupabaseClient("https://example.supabase.co", KEY, transport=httpx.MockTransport(self.handler))

    def uploads(self) -> int:
        return sum(r.url.path.startswith("/storage/v1/object/evidence/") for r in self.requests)


def png(color=(0, 102, 51), size=(1280, 2000)) -> bytes:
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "PNG")
    return out.getvalue()


def fp(host, risk=76, favicon=None, tags=None, official=False, url=None, scanned="2026-12-01T10:00:00+00:00"):
    return Fingerprint(
        url=url or f"https://{host}/verify", final_url=url or f"https://{host}/verify", host=host,
        title=f"{host} title", html_tags=tags or ["html", "body", "p"], html_hash=hashlib.sha256(host.encode()).hexdigest()[:16],
        script_hashes=[], style_hashes=[], favicon_hash=favicon, form_fields=["bvn", "nin"],
        form_actions=["/collect"], official=official, risk_score=risk, scanned_at=scanned,
    )


@pytest.fixture
def world(tmp_path):
    """A database with every kind of site sync must handle."""
    db = tmp_path / "hits.db"
    hits = HitStore(db)
    for domain, seen in [("inec-pvc-verify.xyz", "2026-11-30T09:00:00+00:00"),
                         ("inecc-adhoc-recruitment.top", "2026-12-02T08:00:00+00:00"),
                         ("inec-rejected.site", "2026-12-02T09:00:00+00:00")]:
        hits.save(score_domain(domain), datetime.fromisoformat(seen))
    hits.close()

    store = FingerprintStore(db)
    ids = {
        "official": store.save(fp("inecnigeria.org", risk=0, official=True, favicon=999)),
        "kit_a": store.save(fp("inec-pvc-verify.xyz", favicon=12345, url="https://inec-pvc-verify.xyz/v/08031234567?ref=abc#x")),
        "kit_b": store.save(fp("pvc-check-portal.online", risk=30, favicon=12345, scanned="2026-12-03T10:00:00+00:00")),
        "down": store.save(fp("inecc-adhoc-recruitment.top", risk=90)),
        "rejected": store.save(fp("inec-rejected.site", risk=60)),
        "low": store.save(fp("harmless.example", risk=10)),
        "copies_official": store.save(fp("inec-copy.xyz", favicon=999)),
        "copies_official_2": store.save(fp("inec-copy2.xyz", favicon=999)),
    }
    store.close()

    pack_dir = tmp_path / "packs" / f"SE-{ids['down']:04d}-202612011200_inecc-adhoc-recruitment.top"
    pack_dir.mkdir(parents=True)
    pdf = pack_dir / "pack.pdf"
    pdf.write_bytes(b"%PDF-1.7 evidence pack")
    (pack_dir / "screenshot.png").write_bytes(png((200, 0, 0)))

    cases = CaseStore(db)
    for reviewer in (REVIEWER, "R2"):  # two-person rule
        cases.review(ids["kit_a"], True, reviewer, NOTE)
        cases.review(ids["down"], True, reviewer, NOTE)
    cases.set_pack(ids["down"], str(pdf), hashlib.sha256(pdf.read_bytes()).hexdigest())
    cases.set_status(ids["down"], "down")
    cases.review(ids["rejected"], False, REVIEWER, "not a fake: " + NOTE)
    cases.close()

    shots = tmp_path / "screenshots"
    shots.mkdir()
    (shots / f"{ids['kit_a']}.png").write_bytes(png())

    # The WhatsApp bot's privacy-safe tables sometimes share a file; sync must never read them.
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE bot_senders (day TEXT, sender_hash TEXT)")
    conn.execute("INSERT INTO bot_senders VALUES ('2026-12-01', ?)", (SENDER_HASH,))
    conn.commit()
    conn.close()
    return {"db": db, "shots": shots, "ids": ids, "pdf": pdf, "tmp": tmp_path}


def snap_of(world, **kwargs):
    return collect(world["db"], screenshots=world["shots"], **kwargs)


def test_public_url_drops_query_and_masks_numbers():
    assert public_url("HTTPS://user:pw@Inec-PVC.xyz:8443/v/08031234567/x?nin=12345678901#top") == \
        "https://inec-pvc.xyz:8443/v/[number]/x"
    assert public_url("http://fake.site") == "http://fake.site/"
    assert public_url("https://fake.site/form2026") == "https://fake.site/form2026"  # short numbers stay


def test_collect_includes_the_right_sites(world):
    ids = world["ids"]
    snap = snap_of(world)
    sites = {s["id"]: s for s in snap.sites}
    assert ids["official"] not in sites            # official INEC pages are never listed
    assert ids["rejected"] not in sites            # a reviewer said it is not a fake
    assert ids["low"] not in sites                 # low risk, unreviewed, in no campaign
    assert ids["kit_b"] in sites                   # low risk, but shares a kit with a confirmed fake
    assert sites[ids["kit_a"]]["status"] == "confirmed"
    assert sites[ids["down"]]["status"] == "down"
    assert sites[ids["kit_b"]]["status"] == "flagged"
    assert sites[ids["kit_a"]]["url"] == "https://inec-pvc-verify.xyz/v/[number]"


def test_collect_campaigns_ignore_values_copied_from_inec(world):
    ids = world["ids"]
    snap = snap_of(world)
    assert [c["id"] for c in snap.campaigns] == [f"C{ids['kit_a']}"]
    campaign = snap.campaigns[0]
    assert campaign["site_count"] == 2 and campaign["confidence"] == 75  # favicon 40 + fields 20 + action 15
    assert any("same favicon" in r for r in campaign["reasons"])
    assert campaign["links"][0]["signals"][0] == "same favicon (mmh3 12345)"
    sites = {s["id"]: s for s in snap.sites}
    assert sites[ids["kit_b"]]["campaign_id"] == campaign["id"]
    assert sites[ids["down"]]["campaign_id"] is None
    assert sites[ids["copies_official"]]["campaign_id"] is None  # shares only INEC's own favicon


def test_collect_domains(world):
    snap = snap_of(world)
    domains = {d["domain"]: d for d in snap.domains}
    assert "inec-rejected.site" not in domains     # dropped with its rejected site
    assert "inecnigeria.org" not in domains
    assert domains["inec-pvc-verify.xyz"]["source"] == "certstream"
    assert domains["inec-pvc-verify.xyz"]["status"] == "confirmed"
    assert domains["inec-pvc-verify.xyz"]["risk_score"] == 76
    assert domains["inecc-adhoc-recruitment.top"]["status"] == "down"
    assert domains["pvc-check-portal.online"]["source"] == "scan"
    assert domains["pvc-check-portal.online"]["domain_score"] == score_domain("pvc-check-portal.online").score
    firsts = [d["first_seen"] for d in snap.domains]
    assert firsts == sorted(firsts, reverse=True)


def test_snapshot_holds_nothing_about_people(world):
    snap = snap_of(world)
    text = json.dumps(snap.tables())
    for private in (REVIEWER, NOTE, SENDER_HASH, "08031234567", "ref=abc", "reviewer", "note"):
        assert private not in text


def test_collect_files(world):
    ids = world["ids"]
    snap = snap_of(world)
    sites = {s["id"]: s for s in snap.sites}
    down, kit_a = sites[ids["down"]], sites[ids["kit_a"]]
    pdf_sha = hashlib.sha256(world["pdf"].read_bytes()).hexdigest()
    assert down["pack_sha256"] == pdf_sha and down["pack_path"] == f"packs/{pdf_sha[:32]}.pdf"
    assert down["pack_id"] == f"SE-{ids['down']:04d}-202612011200"
    assert kit_a["pack_path"] is None
    assert kit_a["screenshot_path"].startswith("screenshots/") and kit_a["thumbnail_path"].endswith("-thumb.webp")
    assert down["screenshot_sha256"] != kit_a["screenshot_sha256"]   # pack screenshot preferred
    thumb = next(u for u in snap.uploads if u.path == kit_a["thumbnail_path"])
    from PIL import Image

    with Image.open(io.BytesIO(thumb.data)) as img:
        assert img.size == (640, 400)
    assert len(thumb.data) < 20_000
    assert sites[ids["kit_b"]]["screenshot_path"] is None


def test_changed_pack_is_not_uploaded(world):
    world["pdf"].write_bytes(b"%PDF-1.7 edited after the build")
    snap = snap_of(world)
    down = next(s for s in snap.sites if s["id"] == world["ids"]["down"])
    assert down["pack_path"] is None
    assert any("changed since it was built" in w for w in snap.warnings)
    assert not any(u.content_type == "application/pdf" for u in snap.uploads)


def test_missing_db_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        collect(tmp_path / "nope.db")


def test_registry_must_be_whitelisted(world, tmp_path):
    registry = tmp_path / "links.yaml"
    registry.write_text("domains:\n  - name: Fake\n    domain: inec-portal.xyz\n    url: https://inec-portal.xyz\n"
                        "    include_subdomains: false\n    kind: portal\n    purpose: test\n"
                        "    source_url: https://inecnigeria.org/\n    verified_on: 2026-12-21\n")
    with pytest.raises(ValueError, match="WHITELIST"):
        snap_of(world, registry=registry)
    rows = snap_of(world).official_links
    assert {"inecnigeria.org", "cvr.inecnigeria.org", "pres.inecnigeria.org"} <= {r["domain"] for r in rows}
    assert "inec.gov.ng" not in {r["domain"] for r in rows}  # email domain: not listed as a site
    assert all(r["last_checked"] is None or len(r["last_checked"]) == 10 for r in rows)


def test_run_sync_mirrors_and_prunes(world):
    fake = FakeSupabase()
    now = datetime(2026, 12, 4, tzinfo=timezone.utc)
    report = run_sync(snap_of(world), fake.client(), sync_id="run1", now=now)
    assert report["sites"] == len(fake.tables["sites"]) == 5
    assert set(fake.tables) >= {"campaigns", "sites", "domains", "official_links", "sync_runs"}
    assert all(r["sync_id"] == "run1" for r in fake.tables["sites"].values())
    assert fake.tables["sync_runs"]["run1"]["counts"]["taken_down"] == 1
    first_uploads = fake.uploads()
    assert first_uploads == report["files_uploaded"] == 5  # 2 screenshots, 2 thumbnails, 1 PDF

    # Campaign rows are written before the sites that point at them.
    writes = [r.url.path for r in fake.requests if r.method == "POST" and r.url.path.startswith("/rest/v1/")]
    assert writes.index("/rest/v1/campaigns") < writes.index("/rest/v1/sites")

    # A reviewer rejects kit_b: the next sync removes it, its domain and the campaign.
    cases = CaseStore(world["db"])
    cases.review(world["ids"]["kit_b"], False, REVIEWER)
    cases.close()
    report = run_sync(snap_of(world), fake.client(), sync_id="run2", now=now)
    assert world["ids"]["kit_b"] not in fake.tables["sites"]
    assert "pvc-check-portal.online" not in fake.tables["domains"]
    assert fake.tables["campaigns"] == {}
    assert report["files_uploaded"] == 0 and fake.uploads() == first_uploads  # unchanged files are not re-sent


def test_failed_write_deletes_nothing(world):
    fake = FakeSupabase()
    run_sync(snap_of(world), fake.client(), sync_id="run1")
    before = {t: dict(rows) for t, rows in fake.tables.items()}
    fake.fail_on = "POST /rest/v1/domains"
    seen = len(fake.requests)
    with pytest.raises(SupabaseError, match="upsert into domains failed: HTTP 500") as err:
        run_sync(snap_of(world), fake.client(), sync_id="run2")
    assert KEY not in str(err.value)
    assert not any(r.method == "DELETE" for r in fake.requests[seen:])
    assert set(fake.tables["domains"]) == set(before["domains"])


def test_client_requires_https():
    with pytest.raises(ValueError):
        SupabaseClient("http://example.supabase.co", KEY)


@pytest.fixture
def cli_fake(monkeypatch):
    fake = FakeSupabase()
    monkeypatch.setattr(sync_cli, "make_client", lambda url, key: fake.client())
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", KEY)
    return fake


def test_cli_sync(world, cli_fake, capsys):
    assert main(["sync", "--db", str(world["db"]), "--screenshots", str(world["shots"])]) == 0
    out = capsys.readouterr().out
    assert "synced:" in out and "1 confirmed fakes" not in out and "2 confirmed fakes" in out
    assert KEY not in out
    assert len(cli_fake.tables["sites"]) == 5


def test_cli_needs_env_vars(world, cli_fake, monkeypatch, capsys):
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY")
    assert main(["sync", "--db", str(world["db"])]) == 2
    assert "SUPABASE_SERVICE_ROLE_KEY" in capsys.readouterr().out
    assert cli_fake.requests == []


def test_cli_refuses_to_empty_the_dashboard(tmp_path, cli_fake, capsys):
    db = tmp_path / "empty.db"
    HitStore(db).close()
    assert main(["sync", "--db", str(db)]) == 2
    assert "--allow-empty" in capsys.readouterr().out
    assert cli_fake.requests == []
    assert main(["sync", "--db", str(db), "--allow-empty"]) == 0
    assert cli_fake.tables.get("sites", {}) == {}


def test_cli_dry_run_contacts_nothing(world, cli_fake, monkeypatch, capsys):
    monkeypatch.delenv("SUPABASE_URL")
    assert main(["sync", "--db", str(world["db"]), "--screenshots", str(world["shots"]), "--dry-run", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert len(data["sites"]) == 5 and len(data["files"]) == 5
    assert cli_fake.requests == []


def test_cli_reports_http_errors(world, cli_fake, capsys):
    cli_fake.fail_on = "POST /rest/v1/sites"
    assert main(["sync", "--db", str(world["db"]), "--no-files"]) == 1
    out = capsys.readouterr().out
    assert "Nothing was deleted" in out and KEY not in out


def test_new_style_keys_go_only_in_apikey_header():
    from shineeye_hunter.sync.supabase import SupabaseClient
    seen = {}

    def handler(request):
        seen.update(request.headers)
        return httpx.Response(200, json=[])

    client = SupabaseClient("https://x.supabase.co", "sb_secret_abc", transport=httpx.MockTransport(handler))
    client.http.get("/rest/v1/sites")
    assert seen["apikey"] == "sb_secret_abc"
    assert "authorization" not in seen


def test_legacy_jwt_keys_also_go_in_authorization():
    from shineeye_hunter.sync.supabase import SupabaseClient
    seen = {}

    def handler(request):
        seen.update(request.headers)
        return httpx.Response(200, json=[])

    client = SupabaseClient("https://x.supabase.co", "eyJlegacy", transport=httpx.MockTransport(handler))
    client.http.get("/rest/v1/sites")
    assert seen["authorization"] == "Bearer eyJlegacy"


def add_day_stats(db, checked=3, top=31):
    store = HitStore(db)
    stats = DayStats(store.conn)
    at = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
    for i in range(checked):
        stats.add(top if i == 0 else 1, at)
    stats.flush()
    store.close()


def test_cli_sends_hunter_totals_with_the_sync(world, cli_fake, capsys):
    add_day_stats(world["db"])
    assert main(["sync", "--db", str(world["db"]), "--no-files"]) == 0
    assert cli_fake.tables["hunter_daily"] == {
        "2026-12-18": {"day": "2026-12-18", "checked": 3, "top_score": 31, "last_seen": "2026-12-18T12:00:00+00:00"}}
    assert "sync_id" not in cli_fake.tables["hunter_daily"]["2026-12-18"]  # never pruned


def test_cli_sends_only_totals_while_nothing_is_flagged(tmp_path, cli_fake, capsys):
    db = tmp_path / "quiet.db"
    add_day_stats(db)
    assert main(["sync", "--db", str(db)]) == 0
    assert "left as is" in capsys.readouterr().out
    assert {t for t, rows in cli_fake.tables.items() if rows} == {"hunter_daily"}  # flagged data untouched


def test_missing_stats_table_does_not_fail_the_sync(world, cli_fake, capsys):
    add_day_stats(world["db"])
    cli_fake.fail_on = "POST /rest/v1/hunter_daily"
    assert main(["sync", "--db", str(world["db"]), "--no-files"]) == 0
    out = capsys.readouterr().out
    assert "synced:" in out and "hunter totals not sent" in out and KEY not in out
    assert len(cli_fake.tables["sites"]) == 5


def flag(db, *domains):
    store = HitStore(db)
    for d in domains:
        store.save(score_domain(d))
    store.close()


def test_dismissed_hits_are_left_off_the_dashboard(tmp_path, cli_fake, capsys):
    db = tmp_path / "hits.db"
    flag(db, "inec-pvc-portal.xyz", "lnecnigeria.org", "xn--nec-pvc-qog.com")
    assert main(["sync", "--db", str(db)]) == 0
    assert len(cli_fake.tables["domains"]) == 3

    assert main(["hits", "dismiss", "LNECNIGERIA.org.", "xn--nec-pvc-qog.com", "--db", str(db),
                 "--reviewer", REVIEWER, "--note", NOTE]) == 0
    assert "dismissed lnecnigeria.org" in capsys.readouterr().out
    snap = collect(db)
    assert [d["domain"] for d in snap.domains] == ["inec-pvc-portal.xyz"] and snap.dismissed == 2
    assert REVIEWER not in json.dumps(snap.tables()) and NOTE not in json.dumps(snap.tables())

    assert main(["sync", "--db", str(db)]) == 0
    assert set(cli_fake.tables["domains"]) == {"inec-pvc-portal.xyz"}

    # Dismissing the last one empties the list instead of tripping the wrong-database guard.
    assert main(["hits", "dismiss", "inec-pvc-portal.xyz", "--db", str(db), "--reviewer", "R", "--note", "n"]) == 0
    assert main(["sync", "--db", str(db)]) == 0
    assert cli_fake.tables["domains"] == {}

    assert main(["hits", "restore", "inec-pvc-portal.xyz", "--db", str(db)]) == 0
    assert main(["sync", "--db", str(db)]) == 0
    assert set(cli_fake.tables["domains"]) == {"inec-pvc-portal.xyz"}


def test_hits_list_and_dismiss_messages(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("SHINEEYE_DB", raising=False)
    db = tmp_path / "shineeye_hits.db"
    flag(db, "inec-pvc-portal.xyz", "ftp.portál-inicio-lóginmx.com")
    capsys.readouterr()
    assert main(["hits", "list", "--json", "--db", str(db)]) == 0
    rows = json.loads(capsys.readouterr().out)
    accented = next(r for r in rows if not r["domain"].isascii())
    assert accented["ascii"] == "ftp.xn--portl-inicio-lginmx-tub20b.com"

    # The xn-- form typed in a terminal dismisses the stored Unicode address.
    assert main(["hits", "dismiss", accented["ascii"], "--db", str(db), "--reviewer", "R", "--note", "not INEC"]) == 0
    assert main(["hits", "dismiss", "never-flagged.com", "--db", str(db), "--reviewer", "R", "--note", "n"]) == 0
    assert "has not been flagged" in capsys.readouterr().out
    assert main(["hits", "list", "--json", "--db", str(db)]) == 0
    assert [r["domain"] for r in json.loads(capsys.readouterr().out)] == ["inec-pvc-portal.xyz"]
    assert main(["hits", "list", "--all", "--json", "--db", str(db)]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 2

    assert main(["hits", "restore", "nothing.com", "--db", str(db)]) == 1
    assert main(["hits", "dismiss", "a.com", "--db", str(db), "--reviewer", " ", "--note", "n"]) == 2
    assert main(["hits", "list", "--db", str(tmp_path / "missing.db")]) == 2

    # In the Docker image the database is found through $SHINEEYE_DATA.
    monkeypatch.setenv("SHINEEYE_DATA", str(tmp_path))
    capsys.readouterr()
    assert main(["hits", "list"]) == 0
    assert "inec-pvc-portal" in capsys.readouterr().out


def test_dismissing_from_another_machine(tmp_path, cli_fake, capsys, monkeypatch):
    # The hunter's machine: three flagged addresses, synced to the dashboard.
    hunter_db = tmp_path / "hunter.db"
    flag(hunter_db, "inec-pvc-portal.xyz", "lnecnigeria.org", "xn--nec-pvc-qog.com")
    assert main(["sync", "--db", str(hunter_db)]) == 0
    assert len(cli_fake.tables["domains"]) == 3

    # A laptop with no copy of the hunter's database lists and dismisses from the dashboard.
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SHINEEYE_DB", raising=False)
    monkeypatch.delenv("SHINEEYE_DATA", raising=False)
    capsys.readouterr()
    assert main(["hits", "list", "--remote", "--json"]) == 0
    assert {r["domain"] for r in json.loads(capsys.readouterr().out)} == set(cli_fake.tables["domains"])
    assert main(["hits", "dismiss", "--remote", "LNECNIGERIA.org", "xn--nec-pvc-qog.com",
                 "--reviewer", REVIEWER, "--note", NOTE]) == 0
    assert set(cli_fake.tables["domains"]) == {"inec-pvc-portal.xyz"}  # gone from the dashboard at once
    assert len(cli_fake.tables["dismissals"]) == 2 and "lnecnigeria.org" in cli_fake.tables["dismissals"]
    sent = json.dumps(cli_fake.tables["dismissals"], ensure_ascii=False)
    assert REVIEWER not in sent and NOTE not in sent  # name and note stay on the laptop
    assert (tmp_path / "shineeye_hits.db").is_file()

    # The hunter's next sync doesn't put them back, though its own database never heard of the dismissal.
    assert main(["sync", "--db", str(hunter_db)]) == 0
    assert set(cli_fake.tables["domains"]) == {"inec-pvc-portal.xyz"}
    assert "2 dismissed left out" in capsys.readouterr().out

    # Restoring brings one back at the next sync.
    assert main(["hits", "restore", "--remote", "lnecnigeria.org", "never.com"]) == 1
    assert main(["sync", "--db", str(hunter_db)]) == 0
    assert set(cli_fake.tables["domains"]) == {"inec-pvc-portal.xyz", "lnecnigeria.org"}


def test_remote_dismissal_of_every_address_empties_the_list(tmp_path, cli_fake, capsys):
    db = tmp_path / "hunter.db"
    flag(db, "inec-pvc-portal.xyz")
    assert main(["sync", "--db", str(db)]) == 0
    assert main(["hits", "dismiss", "--remote", "inec-pvc-portal.xyz", "--db", str(tmp_path / "laptop.db"),
                 "--reviewer", "R", "--note", "n"]) == 0
    assert main(["sync", "--db", str(db)]) == 0
    assert cli_fake.tables["domains"] == {}


def test_sync_goes_on_without_the_dismissals_table(world, cli_fake, capsys):
    cli_fake.fail_on = "GET /rest/v1/dismissals"
    assert main(["sync", "--db", str(world["db"]), "--no-files"]) == 0
    out = capsys.readouterr().out
    assert "could not read dismissals" in out and "synced:" in out and KEY not in out


def test_remote_needs_the_service_key(cli_fake, monkeypatch, capsys):
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY")
    assert main(["hits", "list", "--remote"]) == 2
    assert "SUPABASE_SERVICE_ROLE_KEY" in capsys.readouterr().out
    assert cli_fake.requests == []


def test_review_page_actions_are_applied_by_the_sync_and_ledgered(world, cli_fake, capsys):
    from shineeye_hunter.ledger import Ledger, verify

    site = world["ids"]["kit_b"]
    official = next(f.id for f in FingerprintStore(world["db"]).all() if f.official)
    cli_fake.tables["review_actions"] = {
        1: {"id": 1, "site_id": site, "action": "confirm", "reviewer": "R5", "applied_at": None},
        2: {"id": 2, "site_id": site, "action": "confirm", "reviewer": "R5", "applied_at": None},  # same person again
        3: {"id": 3, "site_id": 9999, "action": "confirm", "reviewer": "R6", "applied_at": None},
        4: {"id": 4, "site_id": official, "action": "confirm", "reviewer": "R6", "applied_at": None},
    }
    assert main(["sync", "--db", str(world["db"]), "--screenshots", str(world["shots"])]) == 0
    actions = cli_fake.tables["review_actions"]
    assert [actions[i]["result"] for i in (1, 3, 4)] == ["applied", "unknown site", "official INEC domain: never confirmed"]
    assert "already confirmed" in actions[2]["result"]
    assert all(a["applied_at"] for a in actions.values())
    row = cli_fake.tables["sites"][site]
    assert row["status"] == "flagged" and row["confirmations"] == 1  # 1 of 2: not public yet

    cli_fake.tables["review_actions"][5] = {"id": 5, "site_id": site, "action": "confirm", "reviewer": "R6",
                                            "applied_at": None}
    assert main(["sync", "--db", str(world["db"]), "--screenshots", str(world["shots"])]) == 0
    row = cli_fake.tables["sites"][site]
    assert row["status"] == "confirmed" and row["confirmations"] == 2
    ledger = Ledger.open(world["db"])
    confirms = [e for e in ledger.entries() if e.kind == "review_confirm" and e.subject == f"site:{site}"]
    assert [json.loads(e.payload)["reviewer"] for e in confirms] == ["R5", "R6"]
    assert verify(ledger.entries()) == []
    # Nothing is applied twice.
    assert main(["sync", "--db", str(world["db"]), "--screenshots", str(world["shots"])]) == 0
    assert len([e for e in Ledger.open(world["db"]).entries() if e.kind == "review_confirm"]) == len(
        [e for e in ledger.entries() if e.kind == "review_confirm"])
