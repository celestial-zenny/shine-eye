"""`shineeye ledger verify | export | checkpoint | keygen`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from rich.console import Console

from shineeye_hunter.ledger import (
    REPO_KEYS, SIGNING_KEY_ENV, Ledger, generate_key, load_checkpoint_files, load_public_keys, signing_key_from_env,
    verify,
)

DEFAULT_DB = "shineeye_hits.db"


def build_parser(prog: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=f"{prog} ledger", description="the tamper-evident evidence ledger")
    sub = parser.add_subparsers(dest="action", required=True)
    v = sub.add_parser("verify", help="check the hash chain, the checkpoint signatures, and that they agree")
    v.add_argument("--db", default=DEFAULT_DB)
    v.add_argument("--checkpoints", metavar="DIR", default=None,
                   help="also check checkpoints saved as JSON (e.g. ledger/checkpoints from git)")
    v.add_argument("--keys", metavar="DIR", default=str(REPO_KEYS), help="public keys (default: ledger/keys)")
    e = sub.add_parser("export", help="the entries without their payload text (no personal data), as JSON")
    e.add_argument("--db", default=DEFAULT_DB)
    e.add_argument("--since", metavar="YYYY-MM-DD", default=None)
    c = sub.add_parser("checkpoint", help=f"sign the head of the chain now (key from ${SIGNING_KEY_ENV})")
    c.add_argument("--db", default=DEFAULT_DB)
    k = sub.add_parser("keygen", help="make a new signing key: the private key goes to a file, the public key to ledger/keys")
    k.add_argument("--private-out", required=True, metavar="FILE", help="where to write the private key (mode 600)")
    k.add_argument("--keys", metavar="DIR", default=str(REPO_KEYS))
    return parser


def main(argv: list[str], prog: str = "shineeye") -> int:
    args = build_parser(prog).parse_args(argv)
    console = Console()
    if args.action == "keygen":
        private, public, key_id = generate_key()
        out = Path(args.private_out)
        if out.exists():
            console.print(f"[bold red]error:[/] {out} exists; not overwriting a key")
            return 2
        out.touch(mode=0o600)
        out.write_text(private + "\n", encoding="utf-8")
        Path(args.keys).mkdir(parents=True, exist_ok=True)
        (Path(args.keys) / f"{key_id}.pub").write_text(public + "\n", encoding="utf-8")
        console.print(f"key {key_id}: private key in {out} (keep it off git), public key in {args.keys}/{key_id}.pub")
        return 0
    if not Path(args.db).is_file():
        console.print(f"[bold red]error:[/] no database at {args.db}")
        return 2
    ledger = Ledger.open(args.db)
    try:
        if args.action == "export":
            print(json.dumps([e.public() for e in ledger.entries(args.since)], indent=2, ensure_ascii=False))
            return 0
        if args.action == "checkpoint":
            try:
                key = signing_key_from_env()
            except ValueError as exc:
                console.print(f"[bold red]error:[/] {exc}")
                return 2
            if key is None:
                console.print(f"[bold red]error:[/] set {SIGNING_KEY_ENV} (read -rs, never on the command line)")
                return 2
            cp = ledger.checkpoint(key)
            if cp is None:
                console.print("the ledger is empty; nothing to sign")
                return 1
            console.print(f"checkpoint: seq {cp.seq}, entry {cp.entry_hash[:16]}…, key {cp.key_id}, {cp.ts}")
            return 0
        entries, checkpoints = ledger.entries(), ledger.checkpoints()
        if args.checkpoints:
            checkpoints = checkpoints + load_checkpoint_files(args.checkpoints)
        keys = load_public_keys(args.keys) if Path(args.keys).is_dir() else {}
        problems = verify(entries, checkpoints, keys)
        for p in problems:
            console.print(f"[red]✗[/] {p}")
        if problems:
            console.print(f"[bold red]ledger does NOT verify[/]: {len(problems)} problem(s)")
            return 1
        head = entries[-1].entry_hash[:16] + "…" if entries else "empty"
        console.print(f"[green]✓[/] ledger verifies: {len(entries)} entries (head {head}), "
                      f"{len(checkpoints)} signed checkpoint(s)")
        return 0
    finally:
        ledger.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
