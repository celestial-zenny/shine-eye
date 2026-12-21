"""Reviewer pseudonyms: R1, R2... in everything stored or published; names only in a local file.

The mapping lives in ``reviewers.local.json`` next to the hunter's database. It is never synced, never
committed (.gitignore) and never printed in a pack. A reviewer who already passes a pseudonym (R3) is
used as-is.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

PSEUDONYM = re.compile(r"^R\d+$")


def mapping_file(db: str | Path) -> Path:
    return Path(db).resolve().parent / "reviewers.local.json"


def pseudonym(db: str | Path, reviewer: str) -> str:
    """The reviewer's pseudonym, adding them to the local mapping the first time."""
    name = reviewer.strip()
    if not name:
        raise ValueError("a reviewer is required")
    if PSEUDONYM.match(name):
        return name
    path = mapping_file(db)
    names = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    key = name.casefold()
    if key not in names:
        names[key] = f"R{len(names) + 1}"
        path.write_text(json.dumps(names, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        try:
            path.chmod(0o600)
        except OSError:
            pass
    return names[key]
