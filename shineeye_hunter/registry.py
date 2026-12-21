"""The signed official list: ``/registry.json`` and ``/registry.json.sig`` on the dashboard.

``registry.json`` is built from ``data/official_domains.yaml`` (the one list), with no timestamp, so the
same list always gives the same bytes. ``registry.json.sig`` is an Ed25519 signature over those bytes,
made with a key kept apart from the ledger key (``SHINEEYE_REGISTRY_SIGNING_KEY``; public keys in
``registry/keys``). Anyone can check a copy with ``shineeye registry verify URL``.

This is our list, published by Team ShineEye, not INEC. ``docs/proposals/inec-verify-json.md`` describes
what INEC could publish itself.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

from shineeye_hunter.ledger import _ed25519, key_id_of, load_public_keys, public_raw, sha256
from shineeye_hunter.official import OFFICIAL_DOMAINS_FILE, official_domains

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_JSON = ROOT / "dashboard" / "public" / "registry.json"
PUBLIC_SIG = ROOT / "dashboard" / "public" / "registry.json.sig"
REGISTRY_KEYS = ROOT / "registry" / "keys"
SIGNING_KEY_ENV = "SHINEEYE_REGISTRY_SIGNING_KEY"
REPO = "https://github.com/celestial-zenny/shine-eye"


def document(domains=None) -> dict:
    domains = official_domains() if domains is None else domains
    return {
        "format": "shineeye-official-list/1",
        "publisher": "Team ShineEye (a volunteer project, not INEC)",
        "source": f"{REPO}/blob/main/shineeye_hunter/data/official_domains.yaml",
        "how_to_verify": f"{REPO}/blob/main/registry/README.md",
        "domains": [
            {"domain": d.domain, "name": d.name, "url": d.url, "kind": d.kind,
             "include_subdomains": d.include_subdomains, "named_on": d.source_url, "checked_on": d.verified_on}
            for d in sorted(domains, key=lambda d: d.domain)
        ],
    }


def render(domains=None) -> bytes:
    """The exact bytes served as /registry.json."""
    return (json.dumps(document(domains), indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def load_signing_key(text: str):
    _, Ed25519PrivateKey, _ = _ed25519()
    raw = base64.b64decode(text.strip(), validate=True)
    if len(raw) != 32:
        raise ValueError(f"{SIGNING_KEY_ENV} must be 32 bytes, base64-encoded")
    return Ed25519PrivateKey.from_private_bytes(raw)


def sign(data: bytes, private_key) -> bytes:
    """The bytes served as /registry.json.sig: a small JSON object naming the key and the digest."""
    pub = public_raw(private_key)
    sig = {"alg": "Ed25519", "key_id": key_id_of(pub), "sha256": sha256(data),
           "signature": base64.b64encode(private_key.sign(data)).decode()}
    return (json.dumps(sig, indent=1, sort_keys=True) + "\n").encode("utf-8")


def verify(data: bytes, sig_bytes: bytes, keys: dict[str, bytes]) -> tuple[bool, str]:
    """(ok, why) for registry bytes and a .sig file, against known public keys."""
    from cryptography.exceptions import InvalidSignature

    _, _, Ed25519PublicKey = _ed25519()
    try:
        sig = json.loads(sig_bytes)
        key_id, signature = str(sig["key_id"]), base64.b64decode(sig["signature"], validate=True)
    except (ValueError, KeyError, TypeError):
        return False, "the signature file is not valid"
    if sig.get("alg") != "Ed25519":
        return False, "unknown signature algorithm"
    if sig.get("sha256") != sha256(data):
        return False, "the list does not match the digest in the signature file"
    raw = keys.get(key_id)
    if raw is None:
        return False, f"signed with an unknown key ({key_id}); trusted keys are in registry/keys"
    try:
        Ed25519PublicKey.from_public_bytes(raw).verify(signature, data)
    except (InvalidSignature, ValueError):
        return False, "the signature does not match the list"
    return True, f"signed by key {key_id}"


def compare(data: bytes) -> list[str]:
    """Differences between a downloaded list and the one bundled here (empty when they agree)."""
    try:
        theirs = {d["domain"] for d in json.loads(data)["domains"]}
    except (ValueError, KeyError, TypeError):
        return ["not a ShineEye official list"]
    ours = {d.domain for d in official_domains()}
    return ([f"only in the download: {d}" for d in sorted(theirs - ours)]
            + [f"only in this copy of ShineEye: {d}" for d in sorted(ours - theirs)])


def trusted_keys() -> dict[str, bytes]:
    return load_public_keys(REGISTRY_KEYS)


def yaml_digest() -> str:
    return sha256(Path(OFFICIAL_DOMAINS_FILE).read_bytes())


