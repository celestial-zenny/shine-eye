"""The signed official list and the official-domain certificate watch. Offline."""

import base64
import json
import sqlite3

import pytest

pytest.importorskip("cryptography")

from shineeye_hunter import registry, registry_cli
from shineeye_hunter.db import HitStore
from shineeye_hunter.ledger import Ledger, generate_key
from shineeye_hunter.official_watch import OfficialCertWatch, official_parent
from shineeye_hunter.stream import extract_domains


def test_published_list_matches_the_yaml():
    assert registry.PUBLIC_JSON.read_bytes() == registry.render(), "run: shineeye registry build"


def test_committed_signature_still_matches_the_list():
    if not registry.PUBLIC_SIG.exists():
        pytest.skip("registry.json is not signed yet (HANDOVER: C2)")
    ok, why = registry.verify(registry.PUBLIC_JSON.read_bytes(), registry.PUBLIC_SIG.read_bytes(), registry.trusted_keys())
    assert ok, f"{why}: the list changed after it was signed; run shineeye registry sign"


def test_bundled_copies_agree():
    # The extension, the dashboard's /check copy and /registry.json all carry the same official names.
    from pathlib import Path

    root = Path(registry.__file__).resolve().parents[1]
    published = {d["domain"] for d in json.loads(registry.render())["domains"]}
    for path in (root / "extension" / "rules.js", root / "dashboard" / "lib" / "linkcheck" / "rules.js"):
        text = path.read_text()
        whitelist = json.loads(text[text.index("{"):text.rindex("}") + 1])["whitelist"]
        assert set(whitelist) == published, path


def test_no_timestamp_so_the_same_list_gives_the_same_bytes():
    assert registry.render() == registry.render()
    assert "updated" not in json.loads(registry.render())


def _key():
    private_b64, public_b64, key_id = generate_key()
    return registry.load_signing_key(private_b64), {key_id: base64.b64decode(public_b64)}, key_id


def test_sign_and_verify_and_tampering():
    key, keys, key_id = _key()
    data = registry.render()
    sig = registry.sign(data, key)
    assert registry.verify(data, sig, keys) == (True, f"signed by key {key_id}")
    tampered = data.replace(b"inecnigeria.org", b"inecnigeria.org.evil.example", 1)
    assert registry.verify(tampered, sig, keys)[0] is False
    other_key, other_keys, _ = _key()
    assert registry.verify(data, sig, other_keys)[0] is False  # unknown key
    forged = json.loads(sig)
    forged["sha256"] = __import__("hashlib").sha256(tampered).hexdigest()
    assert registry.verify(tampered, json.dumps(forged).encode(), keys)[0] is False
    assert registry.verify(data, b"not json", keys)[0] is False


def test_verify_command_on_a_file(tmp_path, monkeypatch):
    key, keys, _ = _key()
    monkeypatch.setattr(registry, "trusted_keys", lambda: keys)
    path = tmp_path / "registry.json"
    path.write_bytes(registry.render())
    assert registry_cli.main(["verify", str(path)]) == 1  # unsigned
    (tmp_path / "registry.json.sig").write_bytes(registry.sign(registry.render(), key))
    assert registry_cli.main(["verify", str(path)]) == 0
    doc = json.loads(registry.render())
    doc["domains"].append({"domain": "inec-portal.example"})
    path.write_text(json.dumps(doc))
    assert registry_cli.main(["verify", str(path)]) == 1


def test_verify_never_connects_to_inec(monkeypatch):
    class NoNetwork:
        def get(self, url):
            raise AssertionError("must not connect")

    for url in ("https://inecnigeria.org/registry.json", "https://cvr.inecnigeria.org/registry.json",
                "https://inec.gov.ng/x", "http://dashboard.example/registry.json"):
        assert registry_cli.main(["verify", url], http=NoNetwork()) == 2


def test_verify_over_https_with_a_fake_server(monkeypatch):
    key, keys, _ = _key()
    monkeypatch.setattr(registry, "trusted_keys", lambda: keys)
    data = registry.render()

    class Resp:
        def __init__(self, content, status=200):
            self.content, self.status_code = content, status

        def raise_for_status(self):
            pass

    class Server:
        def get(self, url):
            return Resp(registry.sign(data, key)) if url.endswith(".sig") else Resp(data)

    assert registry_cli.main(["verify", "https://dashboard.example/registry.json"], http=Server()) == 0


def test_sign_command_needs_a_trusted_key(tmp_path, monkeypatch):
    private_b64, _, _ = generate_key()
    monkeypatch.setattr(registry, "PUBLIC_JSON", tmp_path / "registry.json")
    monkeypatch.setattr(registry, "PUBLIC_SIG", tmp_path / "registry.json.sig")
    monkeypatch.delenv(registry.SIGNING_KEY_ENV, raising=False)
    assert registry_cli.main(["sign"]) == 2
    monkeypatch.setenv(registry.SIGNING_KEY_ENV, private_b64)
    assert registry_cli.main(["sign"]) == 2  # its public half is not in registry/keys
    monkeypatch.setattr(registry, "REGISTRY_KEYS", tmp_path / "keys")
    out = tmp_path / "private.key"
    assert registry_cli.main(["keygen", "--private-out", str(out)]) == 0
    assert oct(out.stat().st_mode & 0o777) == "0o600"
    monkeypatch.setenv(registry.SIGNING_KEY_ENV, out.read_text().strip())
    assert registry_cli.main(["sign"]) == 0
    assert registry.verify((tmp_path / "registry.json").read_bytes(), (tmp_path / "registry.json.sig").read_bytes(),
                           registry.trusted_keys())[0]


# --- official-domain certificate watch ----------------------------------------------------------

def test_stream_keeps_the_issuer():
    message = json.dumps({"message_type": "certificate_update", "data": {"leaf_cert": {
        "all_domains": ["cvr.inecnigeria.org", "www.example.com"],
        "issuer": {"O": "Example CA", "CN": "R1", "aggregated": "/O=Example CA/CN=R1"}}}})
    domains = extract_domains(message)
    assert domains == ["cvr.inecnigeria.org", "www.example.com"] and domains[0].issuer == "Example CA"
    lite = extract_domains(json.dumps({"message_type": "dns_entries", "data": ["inecnigeria.org"]}))
    assert lite == ["inecnigeria.org"] and lite[0].issuer is None


def test_watch_alerts_on_new_names_and_issuer_changes_and_ledgers_them(tmp_path):
    db = tmp_path / "hits.db"
    store = HitStore(db)
    watch = OfficialCertWatch(store.conn, ledger_db=db)
    assert watch.observe("cvr.inecnigeria.org", "Example CA") is None  # listed: recorded quietly
    assert watch.observe("cvr.inecnigeria.org", "Example CA") is None  # renewal
    new = watch.observe("newservice.inecnigeria.org", "Example CA")
    assert new["kind"] == "new_name"
    changed = watch.observe("cvr.inecnigeria.org", "Another CA")
    assert changed["kind"] == "issuer_changed" and changed["previous_issuer"] == "Example CA"
    assert watch.observe("cvr.inecnigeria.org", None) is None  # domains-only feed: no issuer, no alert
    assert watch.observe("inecnigeria.org.verify-ng.example", "x") is None  # a lookalike is the hunter's job
    assert [a["kind"] for a in watch.alerts()] == ["issuer_changed", "new_name"]
    ledger = Ledger.open(db)
    kinds = [r[0] for r in ledger.conn.execute("SELECT kind FROM ledger ORDER BY seq")]
    assert kinds == ["official_cert_seen"] * 3


def test_official_parent():
    assert official_parent("*.inecnigeria.org") == "inecnigeria.org"
    assert official_parent("a.b.inec.gov.ng") == "inec.gov.ng"
    assert official_parent("inecnigeria.org.evil.example") is None
    assert official_parent("notinecnigeria.org") is None


def test_hunter_records_official_certs_without_connecting(tmp_path, monkeypatch):
    import socket

    from shineeye_hunter.cli import main

    def no_network(*a, **k):
        raise AssertionError("the watch must never resolve or connect")

    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    feed = tmp_path / "feed.txt"
    feed.write_text("cvr.inecnigeria.org\nfresh.inecnigeria.org\ninec-pvc-portal.xyz\n")
    db = tmp_path / "hits.db"
    assert main(["--input", str(feed), "--db", str(db)]) in (0, None)
    with sqlite3.connect(db) as conn:
        names = [r[0] for r in conn.execute("SELECT name FROM official_certs ORDER BY name")]
        alerts = [r[0] for r in conn.execute("SELECT name FROM official_cert_alerts")]
    assert names == ["cvr.inecnigeria.org", "fresh.inecnigeria.org"] and alerts == ["fresh.inecnigeria.org"]


def test_sync_sends_alerts_to_the_review_table(tmp_path, monkeypatch):
    import sys
    from pathlib import Path

    from shineeye_hunter import sync_cli
    from shineeye_hunter.cli import main
    from shineeye_hunter.scorer import score_domain

    sys.path.insert(0, str(Path(__file__).parent))
    from test_sync import KEY, FakeSupabase

    db = tmp_path / "hits.db"
    store = HitStore(db)
    store.save(score_domain("inec-pvc-portal.xyz"))
    OfficialCertWatch(store.conn).observe("newservice.inecnigeria.org", "Example CA", at="2026-12-21T10:00:00+00:00")
    store.close()
    fake = FakeSupabase()
    monkeypatch.setattr(sync_cli, "make_client", lambda url, key: fake.client())
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", KEY)
    monkeypatch.delenv("SHINEEYE_BOT_DB", raising=False)
    assert main(["sync", "--db", str(db), "--no-files"]) == 0
    (row,) = fake.tables["official_cert_alerts"].values()
    assert row["name"] == "newservice.inecnigeria.org" and row["kind"] == "new_name"
    assert "newservice.inecnigeria.org" not in json.dumps(fake.tables.get("domains", {}))  # never public
