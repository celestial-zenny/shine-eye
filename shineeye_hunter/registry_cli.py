"""`shineeye registry build | keygen | sign | verify`: the signed official list."""

from __future__ import annotations

import argparse
import base64
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

from rich.console import Console

from shineeye_hunter import registry
from shineeye_hunter.ledger import _ed25519, key_id_of, public_raw

MAX_BYTES = 1_000_000


def build_parser(prog: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=f"{prog} registry", description="the signed official INEC list")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("build", help="write dashboard/public/registry.json from official_domains.yaml")
    k = sub.add_parser("keygen", help="new signing key: private key to a file (mode 600), public key to registry/keys")
    k.add_argument("--private-out", required=True, metavar="FILE")
    sub.add_parser("sign", help=f"sign registry.json with ${registry.SIGNING_KEY_ENV} (writes registry.json.sig)")
    v = sub.add_parser("verify", help="check a published list (URL or file) and its .sig against registry/keys")
    v.add_argument("source", help="https://<dashboard>/registry.json, or a local registry.json")
    return parser


def fetch(url: str, http=None) -> tuple[bytes, bytes | None]:
    """The list and its signature from a URL. Never an INEC host: this checks our copy, not INEC."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" and host not in ("localhost", "127.0.0.1"):
        raise ValueError("use an https:// address")
    if any(d.covers(host) or host == d.domain or host.endswith("." + d.domain) for d in registry.official_domains()):
        raise ValueError("that is an INEC address: ShineEye never connects to INEC's systems")
    if http is None:
        import httpx

        http = httpx.Client(timeout=15, follow_redirects=False, headers={"User-Agent": "shineeye-registry-verify"})
    response = http.get(url)
    response.raise_for_status()
    data = response.content[:MAX_BYTES + 1]
    if len(data) > MAX_BYTES:
        raise ValueError("the list is too large")
    sig = http.get(url + ".sig")
    return data, (sig.content[:4096] if sig.status_code == 200 else None)


def main(argv: list[str], prog: str = "shineeye", http=None) -> int:
    args = build_parser(prog).parse_args(argv)
    console = Console()
    if args.action == "build":
        registry.PUBLIC_JSON.write_bytes(registry.render())
        console.print(f"wrote {registry.PUBLIC_JSON}")
        if registry.PUBLIC_SIG.exists():
            ok, _ = registry.verify(registry.render(), registry.PUBLIC_SIG.read_bytes(), registry.trusted_keys())
            if not ok:
                console.print("[yellow]registry.json.sig no longer matches: run shineeye registry sign[/]")
        return 0
    if args.action == "keygen":
        serialization, Ed25519PrivateKey, _ = _ed25519()
        key = Ed25519PrivateKey.generate()
        raw = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
        out = Path(args.private_out)
        fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(base64.b64encode(raw).decode() + "\n")
        pub = public_raw(key)
        registry.REGISTRY_KEYS.mkdir(parents=True, exist_ok=True)
        (registry.REGISTRY_KEYS / f"{key_id_of(pub)}.pub").write_text(base64.b64encode(pub).decode() + "\n")
        console.print(f"private key written to {out} (keep it off the repo); public key "
                      f"registry/keys/{key_id_of(pub)}.pub (commit it)")
        return 0
    if args.action == "sign":
        text = os.environ.get(registry.SIGNING_KEY_ENV, "").strip()
        if not text:
            console.print(f"[bold red]error:[/] set {registry.SIGNING_KEY_ENV} first: read -rs {registry.SIGNING_KEY_ENV}; "
                          f"export {registry.SIGNING_KEY_ENV}")
            return 2
        try:
            key = registry.load_signing_key(text)
        except ValueError as exc:
            console.print(f"[bold red]error:[/] {exc}")
            return 2
        if key_id_of(public_raw(key)) not in registry.trusted_keys():
            console.print("[bold red]error:[/] this key's public half is not in registry/keys; run keygen or add it")
            return 2
        data = registry.render()
        registry.PUBLIC_JSON.write_bytes(data)
        registry.PUBLIC_SIG.write_bytes(registry.sign(data, key))
        console.print(f"wrote {registry.PUBLIC_JSON} and {registry.PUBLIC_SIG.name}; commit both")
        return 0
    # verify
    try:
        if args.source.startswith(("https://", "http://")):
            data, sig = fetch(args.source, http)
        else:
            path = Path(args.source)
            data = path.read_bytes()
            sig_path = path.with_name(path.name + ".sig")
            sig = sig_path.read_bytes() if sig_path.exists() else None
    except Exception as exc:
        console.print(f"[bold red]error:[/] could not read the list ({exc})")
        return 2
    status = 0
    if sig is None:
        console.print("[yellow]no signature found (registry.json.sig): the list is unsigned[/]")
        status = 1
    else:
        ok, why = registry.verify(data, sig, registry.trusted_keys())
        console.print(f"[green]signature OK[/]: {why}" if ok else f"[bold red]signature FAILED[/]: {why}")
        status = 0 if ok else 1
    differences = registry.compare(data)
    for line in differences:
        console.print(f"[yellow]{line}[/]")
    if not differences:
        console.print("the domains match this copy of ShineEye")
    return status if not differences else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
