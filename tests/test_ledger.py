"""The tamper-evident evidence ledger (offline)."""

from __future__ import annotations

import json
import sqlite3

import pytest

from shineeye_hunter.ledger import (
    Checkpoint, Ledger, generate_key, key_id_of, load_checkpoint_files, load_public_keys, load_signing_key, public_raw,
    verify,
)
from shineeye_hunter.ledger.hooks import reconcile_dismissals, record_registry


def keypair():
    private, public, key_id = generate_key()
    key = load_signing_key(private)
    return key, {key_id: public_raw(key)}


@pytest.fixture
def ledger(tmp_path):
    led = Ledger.open(tmp_path / "hits.db")
    for i, kind in enumerate(["flag", "flag", "dismiss", "review_confirm", "pack_created"]):
        led.append(kind, f"inec-fake-{i}.example", {"n": i})
    yield led
    led.close()


def test_a_clean_chain_verifies(ledger):
    key, keys = keypair()
    ledger.checkpoint(key)
    assert verify(ledger.entries(), ledger.checkpoints(), keys) == []
    assert ledger.entries()[0].prev_hash == "0" * 64


def test_editing_an_entry_is_detected(ledger):
    ledger.conn.execute("UPDATE ledger SET subject = 'something-else.example' WHERE seq = 2")
    assert any("entry 2" in p and "edited" in p for p in verify(ledger.entries()))


def test_editing_a_payload_is_detected(ledger):
    ledger.conn.execute("UPDATE ledger SET payload = '{\"n\":99}' WHERE seq = 3")
    assert any("payload" in p for p in verify(ledger.entries()))


def test_recomputing_one_hash_still_breaks_the_next_link(ledger):
    e = ledger.entries()[1]
    from shineeye_hunter.ledger import entry_hash
    fields = {**e.hashed_fields(), "subject": "forged.example"}
    ledger.conn.execute("UPDATE ledger SET subject = ?, entry_hash = ? WHERE seq = 2", ("forged.example", entry_hash(fields)))
    assert any("entry 3" in p and "prev_hash" in p for p in verify(ledger.entries()))


def test_deleting_an_entry_is_detected(ledger):
    ledger.conn.execute("DELETE FROM ledger WHERE seq = 3")
    assert verify(ledger.entries())


def test_reordering_entries_is_detected(ledger):
    entries = ledger.entries()
    entries[1], entries[2] = entries[2], entries[1]
    assert verify(entries)


def test_inserting_an_entry_is_detected(ledger):
    entries = ledger.entries()
    fake = entries[1].__class__(**{**entries[1].__dict__, "seq": 99})
    assert verify(entries[:2] + [fake] + entries[2:])


def test_a_bad_signature_fails(ledger):
    key, keys = keypair()
    cp = ledger.checkpoint(key)
    forged = Checkpoint(cp.seq, cp.entry_hash, cp.ts, cp.key_id, cp.signature[:-4] + "AAA=")
    assert any("signature" in p for p in verify(ledger.entries(), [forged], keys))
    other_key, _ = keypair()
    assert any("signature" in p for p in verify(ledger.entries(), [cp], {cp.key_id: public_raw(other_key)}))


def test_a_checkpoint_that_disagrees_with_the_chain_fails(ledger):
    key, keys = keypair()
    cp = ledger.checkpoint(key)
    ledger.conn.execute("UPDATE ledger SET entry_hash = ? WHERE seq = ?", ("f" * 64, cp.seq))
    assert any("differs from the signed one" in p for p in verify(ledger.entries(), [cp], keys))


def test_old_key_still_verifies_after_rotation(ledger, tmp_path):
    old_key, old = keypair()
    first = ledger.checkpoint(old_key)
    ledger.append("flag", "later.example", {})
    new_key, new = keypair()
    second = ledger.checkpoint(new_key)
    assert first.key_id != second.key_id
    keydir = tmp_path / "keys"
    keydir.mkdir()
    import base64
    for kid, raw in {**old, **new}.items():
        (keydir / f"{kid}.pub").write_text(base64.b64encode(raw).decode())
    assert verify(ledger.entries(), ledger.checkpoints(), load_public_keys(keydir)) == []


def test_checkpoint_files_from_git_verify(ledger, tmp_path):
    key, keys = keypair()
    cp = ledger.checkpoint(key)
    (tmp_path / "2026-12-21.json").write_text(json.dumps({**cp.to_dict(), "public_key": "x"}))
    files = load_checkpoint_files(tmp_path)
    assert files == [cp]
    assert verify(ledger.entries(), files, keys) == []


def test_checkpoint_is_not_repeated_for_the_same_head(ledger):
    key, _ = keypair()
    first = ledger.checkpoint(key)
    assert ledger.checkpoint_if_due(key) is None  # less than 6 hours later


def test_export_holds_no_payload_or_names(tmp_path):
    from shineeye_hunter.db import Dismissals, HitStore
    from shineeye_hunter.scorer import score_domain
    from shineeye_hunter.takedown.cases import CaseStore

    db = tmp_path / "hits.db"
    HitStore(db).save(score_domain("inec-pvc-portal.xyz"))
    Dismissals(sqlite3.connect(db)).dismiss("inec-pvc-portal.xyz", "Ada Reviewer", "a private note about it")
    CaseStore(db).review(1, True, "Bola Reviewer", "another private note")
    led = Ledger.open(db)
    kinds = [e.kind for e in led.entries()]
    assert kinds == ["flag", "dismiss", "review_confirm"]
    text = json.dumps([e.public() for e in led.entries()]) + "".join(e.payload for e in led.entries())
    for secret in ("Ada", "Bola", "private note"):
        assert secret not in text
    assert '"reviewer":"R1"' in led.entries()[1].payload and '"reviewer":"R2"' in led.entries()[2].payload
    assert (tmp_path / "reviewers.local.json").exists()  # the names stay in this local file only


def test_state_changes_are_ledgered(tmp_path):
    from shineeye_hunter.db import Dismissals
    from shineeye_hunter.takedown.cases import CaseStore

    db = tmp_path / "hits.db"
    d = Dismissals(sqlite3.connect(db))
    d.dismiss("a.example", "R1", "n")
    d.restore("a.example")
    cases = CaseStore(db)
    cases.review(4, True, "R1")
    cases.review(4, True, "R2")
    cases.set_pack(4, "packs/x.pdf", "ab" * 32)
    cases.set_status(4, "reported")
    cases.review(5, False, "R2")
    entries = Ledger.open(db).entries()
    assert [(e.kind, e.subject) for e in entries] == [
        ("dismiss", "a.example"), ("restore", "a.example"), ("review_confirm", "site:4"),
        ("review_confirm", "site:4"), ("pack_created", "site:4"), ("takedown_status", "site:4"), ("review_reject", "site:5")]
    assert verify(entries) == []


def test_remote_dismissals_are_ledgered_once(tmp_path):
    ledger = Ledger.open(tmp_path / "hits.db")
    assert reconcile_dismissals(ledger, {"x.example", "y.example"}) == 2
    assert reconcile_dismissals(ledger, {"x.example", "y.example"}) == 0  # idempotent
    assert reconcile_dismissals(ledger, {"x.example"}) == 1  # y restored elsewhere
    assert verify(ledger.entries()) == []


def test_registry_changes_are_ledgered_once(ledger):
    rows = [{"domain": "inecnigeria.org"}]
    assert record_registry(ledger, rows) is True
    assert record_registry(ledger, rows) is False
    assert record_registry(ledger, rows + [{"domain": "pres.inecnigeria.org"}]) is True


def test_cli_verify_and_tamper(tmp_path, capsys, monkeypatch):
    from shineeye_hunter.cli import main

    db = tmp_path / "hits.db"
    led = Ledger.open(db)
    led.append("flag", "inec-fake.example", {"score": 60})
    led.close()
    private, public, key_id = generate_key()
    keys = tmp_path / "keys"
    keys.mkdir()
    (keys / f"{key_id}.pub").write_text(public)
    monkeypatch.setenv("SHINEEYE_LEDGER_SIGNING_KEY", private)
    assert main(["ledger", "checkpoint", "--db", str(db)]) == 0
    assert main(["ledger", "verify", "--db", str(db), "--keys", str(keys)]) == 0
    assert "ledger verifies" in capsys.readouterr().out
    sqlite3.connect(db).execute("UPDATE ledger SET subject = 'x' WHERE seq = 1").connection.commit()
    assert main(["ledger", "verify", "--db", str(db), "--keys", str(keys)]) == 1
    capsys.readouterr()
    assert main(["ledger", "export", "--db", str(db)]) == 0
    exported = json.loads(capsys.readouterr().out)
    assert exported and all("payload" not in e and "payload_sha256" in e for e in exported)


def test_keygen_writes_private_key_with_mode_600(tmp_path):
    from shineeye_hunter.cli import main

    out, keys = tmp_path / "ledger.key", tmp_path / "keys"
    assert main(["ledger", "keygen", "--private-out", str(out), "--keys", str(keys)]) == 0
    assert oct(out.stat().st_mode & 0o777) == "0o600"
    pub = next(keys.glob("*.pub"))
    assert key_id_of(public_raw(load_signing_key(out.read_text()))) == pub.stem
    assert main(["ledger", "keygen", "--private-out", str(out), "--keys", str(keys)]) == 2  # never overwrites


def test_sync_publishes_checkpoints_idempotently(ledger):
    from shineeye_hunter.sync.supabase import push_checkpoints

    class Fake:
        def __init__(self):
            self.tables = {}

        def upsert(self, table, rows):
            for r in rows:
                self.tables.setdefault(table, {})[r["seq"]] = {**self.tables.get(table, {}).get(r["seq"], {}), **r}

    key, keys = keypair()
    ledger.checkpoint(key)
    fake = Fake()
    import base64
    pub = {k: base64.b64encode(v).decode() for k, v in keys.items()}
    push_checkpoints(fake, ledger.checkpoints(), pub)
    first = json.dumps(fake.tables, sort_keys=True)
    push_checkpoints(fake, ledger.checkpoints(), pub)
    assert json.dumps(fake.tables, sort_keys=True) == first
    push_checkpoints(fake, ledger.checkpoints(), {})  # a rotated-away key keeps its stored public key
    assert all(r["public_key"] for r in fake.tables["ledger_checkpoints"].values())
