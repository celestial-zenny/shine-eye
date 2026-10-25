# shineeye-hunter

A Python 3.11+ command-line tool. It watches the [certstream](https://certstream.calidog.io)
Certificate Transparency feed for new TLS certificates and flags domains that
look like they impersonate Nigeria's Independent National Electoral Commission (INEC).
Phishing sites for PVC collection, CVR registration and ad-hoc staff recruitment
usually get a certificate within minutes of going live, so CT logs are an early
warning system.

`shineeye scan <url>` takes a flagged domain further. It screenshots the page
in headless Chromium and compares it with screenshots of real INEC pages using
CLIP image embeddings. It also checks the page for INEC wording, logos and
fields that ask for personal data, then combines all of that with the domain
score into one risk score.

No API keys are needed.

## Install

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt        # runtime deps: rapidfuzz, websockets, rich
pip install -e .                       # optional: installs the `shineeye-hunter` command
```

Without `pip install -e .`, use `python -m shineeye_hunter` wherever this README says `shineeye-hunter` or `shineeye`.

`shineeye scan` (page clone detection) needs some heavier extras:

```bash
pip install -r requirements-clone.txt  # playwright, open_clip_torch, torch, pillow, numpy
playwright install chromium
```

On a machine without a GPU, install the CPU build of torch to save a few GB:
add `--extra-index-url https://download.pytorch.org/whl/cpu`.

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

## Scanning a page: `shineeye scan <url>`

```bash
shineeye scan https://inec-pvc-verify.xyz/
shineeye scan inec-pvc-verify.xyz --json --screenshot shot.png
```

`shineeye` is the same program as `shineeye-hunter`; `scan` and `references`
are its page-scanning subcommands.

`scan` opens the URL in headless Chromium (1280×800 viewport) and takes a
full-page screenshot, along with the page text and the page's images, favicons
and form fields. It then scores how closely the page copies a real INEC page.

**Safety.** The scanner never clicks or types anything. Every non-GET request
(form posts, fetch/XHR POSTs, beacons) is answered inside the browser with an
empty `204` and never reaches the site, and so is any top-level navigation
after the page has loaded (a script submitting a form, say). Navigation,
including redirects, gets a 15-second budget (`--timeout`). If the page is
still loading after that, the scan captures whatever has rendered. HTTPS
certificate errors are ignored, because phishing sites often have broken TLS.

**clone_score (0–100)** is the sum of these signals, capped at 100:

| Signal | Points |
| --- | --- |
| Visual similarity: cosine similarity between the CLIP embedding (open_clip ViT-B-32, `laion2b_s34b_b79k`) of the screenshot and the closest image in `references/`. The full page and the top 1280×800 are both compared and the better match counts. Similarity is scaled linearly between the embedder's "unrelated" and "same page" thresholds | up to 50 |
| INEC wording in the title or text: the full name (20), "INEC" as a word (10), PVC, CVR, ad-hoc recruitment, polling unit, IReV, "Federal Republic of Nigeria" (5 each) | up to 30 |
| An image, SVG or favicon whose src, alt, title, class or id mentions INEC | 20 |
| Form fields asking for BVN or card details (10 each), NIN, PIN or password (5 each) | up to 15 |

**Final risk score** combines the clone score with the domain score of the
requested and final hosts (whichever is worse) as a noisy-OR:
`100 × (1 − (1 − domain/100) × (1 − clone/100))`. Either signal alone can push a
page to high risk, and both together score higher than either one. 70+ is
HIGH, 40+ is MEDIUM and anything lower is LOW. A page that ends on an official
INEC domain gets a clone score of 0. A lookalike domain that redirects there
still keeps its domain score.

**Reference screenshots** live in `references/`. This repo ships none, so add
your own with `shineeye references add <official INEC URL>`. Without references
the visual check is skipped, and the scan says so in its reasons. See
[references/README.md](references/README.md).

| `scan` option | Default | Meaning |
| --- | --- | --- |
| `--references DIR` | `references/` | Reference screenshots |
| `--embedder` | `clip` | `clip` (open_clip ViT-B-32) or `thumbnail`, a lightweight colour-layout comparison that needs no model weights |
| `--timeout` | `15` | Page load budget, in seconds |
| `--screenshot PATH` | – | Save the full-page screenshot |
| `--json` | off | Machine-readable output |
| `--db PATH` | `shineeye_hits.db` | Where the page's kit fingerprint is stored (see Campaigns) |
| `--no-save` | off | Don't store the fingerprint |

The CLIP weights (~600 MB) download from Hugging Face on first use and are
cached afterwards. The CLIP similarity thresholds in
`shineeye_hunter/clone/embedding.py` (0.78 = unrelated, 0.95 = same page) are
starting values, so check them against your own references and a few known
clones. If Chromium is installed somewhere Playwright doesn't expect, set
`SHINEEYE_CHROMIUM_PATH` to its executable.

## Campaigns: grouping sites built from one phishing kit

Scam operators deploy one phishing kit on many domains and change only the
lure: one week "PVC verification", the next "ad-hoc staff recruitment". Every
`shineeye scan` stores a **kit fingerprint** of the page, and `shineeye
campaigns` groups sites whose fingerprints share strong signals. That way one
takedown request can cover a whole operation.

```bash
shineeye campaigns list            # campaigns with 2+ sites (--all adds single sites)
shineeye campaigns show C1         # sites, shared signals and each pairwise link
shineeye campaigns list --json     # machine-readable
```

**What a fingerprint holds.** It's built only from what the scan already
captured and describes the suspect site, never the person checking a link:

- **HTML structure:** the sequence of start tags, with all text and attributes
  removed, plus its hash. A new lure changes the words, not the skeleton.
- **Script and stylesheet hashes:** SHA-256 of each external file and of each
  inline block (whitespace-normalised). Files from public CDNs (cdnjs,
  jsDelivr, Google Fonts…) and inline snippets under 64 characters are skipped,
  because unrelated sites share them.
- **Favicon hash:** Shodan-style MurmurHash3 of the base64-encoded favicon. The
  same value can be searched on Shodan with `http.favicon.hash:<value>` to find
  more hosts running the kit.
- **Form field names, form action paths and the page title.**

The favicon is fetched with a single plain GET when the page didn't already
load it. Nothing is ever submitted.

**How sites are linked.** Each pair of sites is scored on what they share:

| Shared signal | Points | Strong |
| --- | --- | --- |
| Same favicon hash | 40 | yes |
| Same script (external or inline) | 40 | yes |
| Identical HTML structure | 40 | yes |
| HTML structure ≥ 90% similar (both pages 20+ tags) | 30 | yes |
| Same stylesheet | 20 | |
| Same form field names (2+ fields) | 20 | |
| Same form action path | 15 | |
| Same page title | 10 | |

Two sites are linked only if they share at least one **strong** signal. The
link's confidence is the sum of its points, capped at 100. A campaign is a
connected group of linked sites, and its id is `C` plus the lowest fingerprint
id in it. A campaign's confidence is the confidence of its weakest member's
best link, and its reasons list each shared signal with how many sites carry it.

**Copies of INEC itself don't count.** Clones copy the real site's favicon,
scripts and markup, so sharing those shows only that two sites both copied INEC,
not that one operator runs them. Any value that also appears on an official
INEC page is ignored. `shineeye references add` stores the official page's
fingerprint for exactly this purpose, so add references before relying on
campaigns.

**Limits.**
- Grouping is single-linkage: one shared strong signal can chain two kits
  together, so check `campaigns show` before acting on a campaign.
- Generic favicons and scripts, such as a hosting provider's default page, can
  link unrelated sites.
- An operator who re-minifies their files or swaps the favicon per site evades
  the hash signals. The HTML-structure signal still applies.
- Hosting and registrar signals from the roadmap aren't included yet. They
  need WHOIS and IP lookups.
- Every pair of sites is compared, which is fine for thousands of sites but
  not millions.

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

The same file has a `fingerprints` table: one row per scanned final URL, with
the fields listed under Campaigns. Re-scanning a URL refreshes its row and
keeps its id. Campaigns aren't stored; they're computed from the
fingerprints each time.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests cover the scorer (including every `--test` case), the SQLite store,
certstream message parsing, and a websocket round trip against a local fake
certstream server.

They also run offline page scans in headless Chromium against the HTML
fixtures in `tests/fixtures/`, which a local HTTP server serves: an INEC-styled
mock that stands in for a genuine page, a phishing-style clone of it, an
unrelated page, and a page that auto-submits a form. These tests use the
`thumbnail` embedder, and the CLIP test builds ViT-B-32 with random weights,
so nothing is downloaded. Tests that need the clone extras are skipped when
those extras aren't installed.

The campaign tests scan four synthetic phishing pages in `tests/fixtures/kits/`.
Three come from one kit (PVC, ad-hoc recruitment and CVR lures sharing a
script, a stylesheet, a favicon and the same markup, with one page adding an
extra list). The fourth comes from a different kit. The tests check that the
first three form one campaign and the fourth matches nothing. Unit tests cover
each signal on its own, the official-copy rule, and the CLI.

## Layout

```
shineeye_hunter/
  scorer.py   scoring rules, whitelist, known-bad list
  stream.py   certstream websocket client + message parsing
  db.py       SQLite hit store
  cli.py      argparse entry point, live feed, --test table
  scan_cli.py `shineeye scan` / `shineeye references add`
  campaigns_cli.py `shineeye campaigns list` / `show`
  campaigns/
    fingerprint.py  kit fingerprint from a page capture
    store.py        SQLite fingerprints table
    cluster.py      pairwise signals and campaign grouping
  clone/
    capture.py    headless Chromium capture (screenshot, text, DOM features)
    embedding.py  CLIP and thumbnail image embedders
    analysis.py   clone_score signals and the combined risk score
references/   genuine INEC screenshots (add your own)
tests/
  fixtures/   offline HTML pages for the scan tests (kits/: campaign fixtures)
```
