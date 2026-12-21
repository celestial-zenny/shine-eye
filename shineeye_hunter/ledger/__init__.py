"""Tamper-evident evidence ledger.

Every state change ShineEye makes about a website (flagged, dismissed, restored, confirmed or rejected
by a reviewer, packed, reported, taken down, the official list changed, a certificate seen for an
official domain) is appended to the ``ledger`` table in the hunter's SQLite database. Each entry holds
the SHA-256 of the entry before it, so editing, deleting, reordering or inserting an entry breaks the
chain. Every 6 hours, and on demand, the head of the chain is signed with Ed25519 (a checkpoint). The
checkpoints are public (Supabase ``ledger_checkpoints`` and, once a day, ``ledger/checkpoints/`` in git),
so anyone can check later that the chain we show them is the one that existed then.

What goes in an entry is never personal data: ``subject`` is a domain or a site id, reviewers appear as
pseudonyms (R1, R2...), and the payload holds only short machine values (hashes, statuses, scores).
Notes and names stay in their own tables and never enter the ledger.
"""

from __future__ import annotations

import base64
import hashlib
import json
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

KINDS = (
    "flag", "dismiss", "restore", "review_confirm", "review_reject", "pack_created", "takedown_status",
    "registry_change", "official_cert_seen", "checkpoint",
)
GENESIS = "0" * 64
CHECKPOINT_EVERY = timedelta(hours=6)
REPO_KEYS = Path(__file__).resolve().parents[2] / "ledger" / "keys"
SIGNING_KEY_ENV = "SHINEEYE_LEDGER_SIGNING_KEY"

SCHEMA = """
CREATE TABLE IF NOT EXISTS ledger (
    seq             INTEGER PRIMARY KEY,
    ts              TEXT NOT NULL,
    kind            TEXT NOT NULL,
    subject         TEXT NOT NULL,
    payload         TEXT NOT NULL,
    payload_sha256  TEXT NOT NULL,
    prev_hash       TEXT NOT NULL,
    entry_hash      TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS ledger_checkpoints (
    seq         INTEGER PRIMARY KEY,
    entry_hash  TEXT NOT NULL,
    ts          TEXT NOT NULL,
    key_id      TEXT NOT NULL,
    signature   TEXT NOT NULL
);
"""


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class Entry:
    seq: int
    ts: str
    kind: str
    subject: str
    payload: str
    payload_sha256: str
    prev_hash: str
    entry_hash: str

    def hashed_fields(self) -> dict:
        return {"seq": self.seq, "ts": self.ts, "kind": self.kind, "subject": self.subject,
                "payload_sha256": self.payload_sha256, "prev_hash": self.prev_hash}

    def public(self) -> dict:
        """The entry without its payload text: what the reviewer-safe export shows."""
        return {**self.hashed_fields(), "entry_hash": self.entry_hash}


def entry_hash(fields: dict) -> str:
    return sha256(canonical(fields))


@dataclass(frozen=True)
class Checkpoint:
    seq: int
    entry_hash: str
    ts: str
    key_id: str
    signature: str

    def message(self) -> bytes:
        return canonical({"seq": self.seq, "entry_hash": self.entry_hash, "ts": self.ts, "key_id": self.key_id})

    def to_dict(self) -> dict:
        return asdict(self)


# --- keys -------------------------------------------------------------------------------------------

def _ed25519():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

    return serialization, Ed25519PrivateKey, Ed25519PublicKey


def key_id_of(public_raw: bytes) -> str:
    return sha256(public_raw)[:16]


def load_signing_key(text: str):
    """An Ed25519 private key from base64 of its 32 raw bytes (what ``shineeye ledger keygen`` prints)."""
    _, Ed25519PrivateKey, _ = _ed25519()
    raw = base64.b64decode(text.strip(), validate=True)
    if len(raw) != 32:
        raise ValueError("the ledger signing key must be 32 bytes, base64-encoded")
    return Ed25519PrivateKey.from_private_bytes(raw)


def public_raw(private_key) -> bytes:
    serialization, _, _ = _ed25519()
    return private_key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def generate_key() -> tuple[str, str, str]:
    """(private base64, public base64, key_id) for a new key."""
    serialization, Ed25519PrivateKey, _ = _ed25519()
    key = Ed25519PrivateKey.generate()
    raw = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    pub = public_raw(key)
    return base64.b64encode(raw).decode(), base64.b64encode(pub).decode(), key_id_of(pub)


def load_public_keys(directory: str | Path = REPO_KEYS) -> dict[str, bytes]:
    """key_id -> raw public key, from ``<key_id>.pub`` files (base64 of the 32 raw bytes)."""
    keys = {}
    for path in sorted(Path(directory).glob("*.pub")):
        raw = base64.b64decode(path.read_text(encoding="utf-8").strip())
        if key_id_of(raw) != path.stem:
            raise ValueError(f"{path.name}: the file name is not this key's id ({key_id_of(raw)})")
        keys[path.stem] = raw
    return keys


def verify_signature(checkpoint: Checkpoint, keys: dict[str, bytes]) -> bool:
    _, _, Ed25519PublicKey = _ed25519()
    from cryptography.exceptions import InvalidSignature

    raw = keys.get(checkpoint.key_id)
    if raw is None:
        return False
    try:
        Ed25519PublicKey.from_public_bytes(raw).verify(base64.b64decode(checkpoint.signature), checkpoint.message())
        return True
    except (InvalidSignature, ValueError):
        return False


# --- the ledger ---------------------------------------------------------------------------------------

class Ledger:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    @classmethod
    def open(cls, path: str | Path) -> "Ledger":
        return cls(sqlite3.connect(str(path), timeout=30))

    def append(self, kind: str, subject: str, payload: dict | None = None, ts: str | None = None) -> Entry:
        if kind not in KINDS:
            raise ValueError(f"unknown ledger kind {kind!r}")
        text = canonical(payload or {}).decode("utf-8")
        in_tx = self.conn.in_transaction
        if not in_tx:
            self.conn.execute("BEGIN IMMEDIATE")  # one writer at a time: seq and prev_hash stay consistent
        try:
            head = self.conn.execute("SELECT seq, entry_hash FROM ledger ORDER BY seq DESC LIMIT 1").fetchone()
            seq, prev = (head[0] + 1, head[1]) if head else (1, GENESIS)
            fields = {"seq": seq, "ts": ts or utcnow(), "kind": kind, "subject": str(subject),
                      "payload_sha256": sha256(text.encode("utf-8")), "prev_hash": prev}
            entry = Entry(**{**fields, "payload": text, "entry_hash": entry_hash(fields)})
            self.conn.execute("INSERT INTO ledger VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                              (entry.seq, entry.ts, entry.kind, entry.subject, entry.payload, entry.payload_sha256,
                               entry.prev_hash, entry.entry_hash))
            if not in_tx:
                self.conn.commit()
        except BaseException:
            if not in_tx:
                self.conn.rollback()
            raise
        return entry

    def entries(self, since: str | None = None) -> list[Entry]:
        sql, args = "SELECT * FROM ledger", ()
        if since:
            sql, args = sql + " WHERE ts >= ?", (since,)
        return [Entry(*row) for row in self.conn.execute(sql + " ORDER BY seq", args)]

    def head(self) -> Entry | None:
        row = self.conn.execute("SELECT * FROM ledger ORDER BY seq DESC LIMIT 1").fetchone()
        return Entry(*row) if row else None

    def checkpoints(self) -> list[Checkpoint]:
        return [Checkpoint(*row) for row in self.conn.execute("SELECT * FROM ledger_checkpoints ORDER BY seq")]

    def latest_checkpoint(self) -> Checkpoint | None:
        row = self.conn.execute("SELECT * FROM ledger_checkpoints ORDER BY seq DESC LIMIT 1").fetchone()
        return Checkpoint(*row) if row else None

    def checkpoint(self, private_key, ts: str | None = None) -> Checkpoint | None:
        """Sign the head of the chain, store the checkpoint, then ledger it. None if the ledger is empty."""
        head = self.head()
        if head is None:
            return None
        last = self.latest_checkpoint()
        if last and last.seq == head.seq:
            return last
        key_id = key_id_of(public_raw(private_key))
        unsigned = Checkpoint(head.seq, head.entry_hash, ts or utcnow(), key_id, "")
        signature = base64.b64encode(private_key.sign(unsigned.message())).decode()
        cp = Checkpoint(head.seq, head.entry_hash, unsigned.ts, key_id, signature)
        self.conn.execute("INSERT INTO ledger_checkpoints VALUES (?, ?, ?, ?, ?)",
                          (cp.seq, cp.entry_hash, cp.ts, cp.key_id, cp.signature))
        self.conn.commit()
        self.append("checkpoint", f"seq:{cp.seq}", {"entry_hash": cp.entry_hash, "key_id": key_id,
                                                    "signature_sha256": sha256(signature.encode())}, ts=cp.ts)
        return cp

    def checkpoint_if_due(self, private_key, every: timedelta = CHECKPOINT_EVERY) -> Checkpoint | None:
        last = self.latest_checkpoint()
        if last and datetime.fromisoformat(last.ts) + every > datetime.now(timezone.utc):
            return None
        return self.checkpoint(private_key)

    def close(self) -> None:
        self.conn.close()


def verify(entries: list[Entry], checkpoints: list[Checkpoint] = (), keys: dict[str, bytes] | None = None) -> list[str]:
    """Problems with the chain and its checkpoints; empty when everything holds."""
    problems = []
    prev, by_seq = GENESIS, {}
    for i, e in enumerate(entries, start=1):
        if e.seq != i:
            problems.append(f"entry {e.seq}: expected seq {i} (an entry was deleted, inserted or moved)")
        if e.prev_hash != prev:
            problems.append(f"entry {e.seq}: prev_hash does not match the entry before it")
        if sha256(e.payload.encode("utf-8")) != e.payload_sha256:
            problems.append(f"entry {e.seq}: payload does not match payload_sha256 (payload edited)")
        if entry_hash(e.hashed_fields()) != e.entry_hash:
            problems.append(f"entry {e.seq}: entry_hash does not match its fields (entry edited)")
        if e.kind not in KINDS:
            problems.append(f"entry {e.seq}: unknown kind {e.kind!r}")
        prev = e.entry_hash
        by_seq[e.seq] = e
    keys = keys if keys is not None else {}
    for cp in checkpoints:
        if not verify_signature(cp, keys):
            problems.append(f"checkpoint at seq {cp.seq}: signature does not verify with key {cp.key_id}")
        e = by_seq.get(cp.seq)
        if e is None:
            problems.append(f"checkpoint at seq {cp.seq}: no such entry in the chain")
        elif e.entry_hash != cp.entry_hash:
            problems.append(f"checkpoint at seq {cp.seq}: the chain's entry differs from the signed one")
    return problems


def load_checkpoint_files(directory: str | Path) -> list[Checkpoint]:
    """Checkpoints saved as JSON by the daily anchor workflow (ledger/checkpoints/YYYY-MM-DD.json)."""
    found = []
    for path in sorted(Path(directory).glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for row in data if isinstance(data, list) else [data]:
            found.append(Checkpoint(int(row["seq"]), row["entry_hash"], row["ts"], row["key_id"], row["signature"]))
    return found


def signing_key_from_env(environ=None):
    import os

    text = (environ if environ is not None else os.environ).get(SIGNING_KEY_ENV, "").strip()
    return load_signing_key(text) if text else None


def record(db: str | Path, kind: str, subject: str, payload: dict | None = None) -> Entry:
    """Append one entry to the ledger in ``db`` (opens and closes its own connection)."""
    ledger = Ledger.open(db)
    try:
        return ledger.append(kind, subject, payload)
    finally:
        ledger.close()
