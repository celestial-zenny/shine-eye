"""End to end: scan synthetic phishing pages from two kits and group them.

Pages are served from tests/fixtures/kits by a local server, so nothing
leaves the machine. Kit A has three sites with different lures (PVC,
ad-hoc recruitment, CVR); kit B is a different operator's page.
"""

import json

import pytest

pytest.importorskip("playwright")
pytest.importorskip("mmh3")

from shineeye_hunter.campaigns import FingerprintStore, cluster, record
from shineeye_hunter.cli import main
from shineeye_hunter.clone import capture

KIT_A = ["a1_pvc", "a2_recruit", "a3_cvr"]
KIT_B = ["b1_grant"]


@pytest.fixture(scope="module")
def scanned_db(browser_ok, tmp_path_factory):
    db = tmp_path_factory.mktemp("campaigns") / "hits.db"
    for name in KIT_A + KIT_B:
        record(capture(f"{browser_ok}/kits/{name}.html"), db)
    return db


def page_name(fingerprint):
    return fingerprint.final_url.rsplit("/", 1)[-1].removesuffix(".html")


def test_kit_a_sites_form_one_campaign_and_kit_b_stays_out(scanned_db):
    store = FingerprintStore(scanned_db)
    fps = store.all()
    store.close()

    campaigns = cluster(fps)
    assert len(campaigns) == 1
    (campaign,) = campaigns
    assert sorted(page_name(m) for m in campaign.members) == sorted(KIT_A)
    assert campaign.confidence >= 80

    reasons = " | ".join(campaign.reasons)
    assert "same favicon" in reasons and "script" in reasons and "HTML structure" in reasons

    singles = [c for c in cluster(fps, include_singletons=True) if len(c.members) == 1]
    assert [page_name(c.members[0]) for c in singles] == KIT_B


def test_kit_fingerprint_contents(scanned_db):
    store = FingerprintStore(scanned_db)
    by_name = {page_name(f): f for f in store.all()}
    store.close()
    a1, a3, b1 = by_name["a1_pvc"], by_name["a3_cvr"], by_name["b1_grant"]
    assert a1.favicon_hash == a3.favicon_hash != b1.favicon_hash
    assert a1.script_hashes == a3.script_hashes
    assert not set(a1.script_hashes) & set(b1.script_hashes)
    assert a1.form_fields == ["bvn", "full_name", "nin", "phone"]
    assert a1.form_actions == ["/api/v1/collect"]
    assert a1.html_hash != a3.html_hash  # a3 adds a list, so it matches by similarity


def test_scan_cli_reports_campaign(browser_ok, tmp_path, capsys):
    db = str(tmp_path / "hits.db")
    shots = tmp_path / "screenshots"
    for name in KIT_A[:2]:
        assert main(["scan", f"{browser_ok}/kits/{name}.html", "--embedder", "thumbnail", "--allow-private",
                     "--references", str(tmp_path), "--db", db, "--screenshots", str(shots), "--json"]) == 0
        out = json.loads(capsys.readouterr().out)
    assert out["campaign"]["sites"] == 2
    assert out["campaign"]["id"] == "C1"
    # Each stored site keeps its screenshot for `shineeye sync`.
    assert sorted(p.name for p in shots.iterdir()) == ["1.png", "2.png"]
    assert (shots / "2.png").read_bytes().startswith(b"\x89PNG")

    assert main(["scan", f"{browser_ok}/kits/b1_grant.html", "--embedder", "thumbnail", "--allow-private",
                 "--references", str(tmp_path), "--db", db, "--screenshots", str(shots), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["campaign"] is None


def test_scan_no_save_stores_nothing(browser_ok, tmp_path, capsys):
    db = tmp_path / "hits.db"
    assert main(["scan", f"{browser_ok}/kits/a1_pvc.html", "--embedder", "thumbnail", "--allow-private",
                 "--references", str(tmp_path), "--db", str(db), "--screenshots", str(tmp_path / "shots"),
                 "--no-save", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["fingerprint_id"] is None
    assert not db.exists()
    assert not (tmp_path / "shots").exists()
