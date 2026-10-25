# shineeye-hunter

A Python 3.11+ command-line tool that watches the [certstream](https://certstream.calidog.io)
Certificate Transparency feed for new TLS certificates and flags domains that
look like they impersonate Nigeria's Independent National Electoral Commission (INEC).
Phishing sites for PVC collection, CVR registration and ad-hoc staff recruitment
usually get a certificate within minutes of going live, so CT logs are an early
warning system.

No API keys are needed.

## Install

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt        # runtime deps: rapidfuzz, websockets, rich
pip install -e .                       # optional: installs the `shineeye-hunter` command
```

Without `pip install -e .`, use `python -m shineeye_hunter` wherever this README says `shineeye-hunter`.

## Usage

```bash
shineeye-hunter                         # stream certstream, print a live coloured feed, save hits
shineeye-hunter --test                  # score built-in fake/real domains, print a pass/fail table
shineeye-hunter --score inec-pvc.xyz inecnigeria.org   # score specific domains
shineeye-hunter --input domains.txt     # score a file of domains (one per line, '-' for stdin)
```

| Option | Default | Meaning |
| --- | --- | --- |
| `--url` | `wss://certstream.calidog.io` | certstream websocket. Point it at a self-hosted [certstream-server-go](https://github.com/d-Rickyy-b/certstream-server-go) if the public one is down. The full and domains-only feeds both work. |
| `--db` | `shineeye_hits.db` | SQLite file for hits |
| `--min-score` | `40` | Minimum score to save and print |
| `--show-repeats` | off | Also print domains already in the database |

`--test` exits with code 1 if any case fails, so it can run in CI.

The live feed reconnects automatically with exponential backoff (1s up to 60s).
Duplicate domains from certificate renewals are skipped in memory.

## Scoring

Each domain gets a 0–100 score: the sum of the signals below, capped at 100.
Domains scoring **40 or more** are flagged.

| Signal | Points |
| --- | --- |
| Label starts with `inec` (`inecnigeria`, `inec-pvc`, `inecc`) | +40 |
| Homoglyph/typo of `inec` at the start of a label: `1nec`, `lnec`, `!nec`, `in3c`, `iinec`, plus Unicode lookalikes such as Cyrillic `і` (punycode is decoded first) | +35 |
| `inec` in the middle of a word: +25 alongside election words, otherwise +10, because ordinary words like `onlinecasino` and `marinecorps` contain it | +10 / +25 |
| One-letter typo of `inec` (`imec`, `unec`) alongside election words | +25 |
| Unicode homoglyphs anywhere (IDN) | +10 |
| Election words: `pvc`, `cvr`, `voter`, `register`/`registration`, `adhoc`, `recruitment`, `portal`, `nigeria`, `election`, `irev`. Long words are matched fuzzily, so `recriutment` counts | +10 each, max +30 |
| Suspicious TLD: `.xyz .online .top .site .live .click` and similar cheap TLDs | +15 |
| Free hosting subdomain: blogspot, netlify, vercel, github.io, pages.dev, firebase, wix, weebly… | +15 |
| Levenshtein distance 1 / 2 / 3 to `inecnigeria.org`, `cvr.inecnigeria.org` or `inecelectionresults.ng` | +35 / +30 / +20 |
| Official domain copied into a foreign hostname (`pvc-inecnigeria-org.blogspot.com`, `inecnigeria.org.evil.com`) | +25 |

**Whitelist (score 0):** `inecnigeria.org`, `inec.gov.ng`, `inecelectionresults.ng`
and their subdomains. Matching is suffix-exact, so `inecnigeria.org.evil.com` is
*not* whitelisted. Edit `WHITELIST` in `shineeye_hunter/scorer.py` to add more.

**Known-bad list (score 100):** some phishing domains contain no INEC wording at
all (for example `gvly.xyz`), so no lexical rule can catch them. These go in
`KNOWN_BAD` in `scorer.py`, and any domain that is one of them or a subdomain of one scores 100.

## Database

```sql
CREATE TABLE hits (
    domain     TEXT PRIMARY KEY,
    score      INTEGER NOT NULL,
    reasons    TEXT NOT NULL,   -- JSON array of strings
    first_seen TEXT NOT NULL    -- ISO-8601 UTC
);
```

When a domain is seen again, its `first_seen` stays the same. Its score and
reasons change only if the new score is higher.

```bash
sqlite3 shineeye_hits.db "SELECT score, domain, first_seen FROM hits ORDER BY score DESC LIMIT 20"
```

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests cover the scorer (including every `--test` case), the SQLite store,
certstream message parsing, and a websocket round trip against a local fake
certstream server.

## Layout

```
shineeye_hunter/
  scorer.py   scoring rules, whitelist, known-bad list
  stream.py   certstream websocket client + message parsing
  db.py       SQLite hit store
  cli.py      argparse entry point, live feed, --test table
tests/
```
