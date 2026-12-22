# ShineEye

ShineEye finds fake INEC websites soon after they go online, and lets voters check a link on
WhatsApp before they trust it. Built for the #AI4Elections Hackathon 2026, Track 4 (electoral
cybersecurity), brief 4C.

Live dashboard on Microsoft Azure: https://shineeye-dashboard.yellowbeach-bbd459ab.southafricanorth.azurecontainerapps.io

Copy on Vercel: https://shine-eye-ng.vercel.app

## Try it in a minute

| What | How |
| --- | --- |
| Take the six-step tour | [`/tour`](https://shineeye-dashboard.yellowbeach-bbd459ab.southafricanorth.azurecontainerapps.io/tour) follows one made-up fake from its certificate to a voter's check. |
| See confirmed fakes, takedowns and campaigns | Open the [dashboard](https://shineeye-dashboard.yellowbeach-bbd459ab.southafricanorth.azurecontainerapps.io). Addresses nobody has confirmed yet are masked (`ine•••.org`). |
| Check a link in your browser | [`/check`](https://shineeye-dashboard.yellowbeach-bbd459ab.southafricanorth.azurecontainerapps.io/check) scores the address on your device and sends nothing. |
| See how often it is wrong | [`/accuracy`](https://shineeye-dashboard.yellowbeach-bbd459ab.southafricanorth.azurecontainerapps.io/accuracy): frozen test results with their margins of error, and live reviewed counts. |
| Verify the evidence chain | [`/verify`](https://shineeye-dashboard.yellowbeach-bbd459ab.southafricanorth.azurecontainerapps.io/verify), or `shineeye ledger verify` on a copy. |
| Run the whole chain offline | `pip install -e . && shineeye demo` (fabricated sites, no network). |
| Ask the bot, offline | `shineeye bot --simulate "Pay N2,500 at inec-pvc-portal.example to collect your PVC" --no-scan` |

The WhatsApp and Telegram bots are built and tested, but not yet connected to a live number or bot
account (see [`docs/HANDOVER.md`](docs/HANDOVER.md)), so try the bot with `--simulate` for now. How we
meet each rule is in [`docs/submission/`](docs/submission/README.md).

## The problem

Scam sites copy INEC to collect PVC details, charge "registration fees" or recruit fake ad-hoc
staff. INEC publishes no list of its official links and no API to check one against, so a voter who
gets `inec-pvc-portal.xyz` in a WhatsApp group has nothing to compare it with. What a new scam site
can't avoid is a TLS certificate: most get one within minutes of going live, and every certificate is
written to public Certificate Transparency logs. ShineEye watches those logs.

## What it does

1. The hunter reads the certificate feed and scores every new domain for INEC lookalikes: brand
   words, swapped letters like `1necnig`, edit distance to the official domains, election words and
   cheap TLDs. Domains scoring 40 or more are saved. `shineeye backfill` runs the same scoring over
   past certificates.
2. The scanner opens a flagged site in a locked-down headless browser, compares its screenshot with
   real INEC pages (CLIP image embeddings) and looks for INEC wording and fields that ask for
   personal data. It never clicks, types or submits anything.
3. Campaigns group sites that were built from the same phishing kit.
4. The WhatsApp bot checks a forwarded link or message, and with Azure AI services turned on, a
   screenshot or a voice note. A message that claims to be an INEC announcement is compared with
   INEC's own press releases, so a changed date or an added fee is caught. It replies in English, Pidgin, Hausa, Yoruba, Igbo, Fulfulde or
   Efik/Ibibio, with a voice note. The English, Hausa, Efik/Ibibio and Igala voice notes were
   recorded by native speakers.
5. Takedown packs collect the evidence a registrar or host needs. A pack is made only after a person
   has reviewed the site.
6. The dashboard shows flagged sites and campaigns, synced from the hunter's database.

`shineeye demo` runs the whole chain offline on made-up sites, so you can try it without touching the
internet (see [below](#try-it-offline-in-one-command-shineeye-demo)).

## How do you know what's official?

INEC publishes no registry, so we keep our own, and keep it small. There is one list,
[`shineeye_hunter/data/official_domains.yaml`](shineeye_hunter/data/official_domains.yaml). The
hunter's whitelist, the bot's SAFE answers and the browser extension's rules are all built from it,
and `tests/test_official_domains.py` fails if any of them drifts.

| Domain | What it is | Bot answer | Named on |
| --- | --- | --- | --- |
| `inecnigeria.org` and its subdomains | INEC's main website | SAFE | [inecnigeria.org](https://inecnigeria.org/) |
| `cvr.inecnigeria.org` | Voter registration (CVR) portal | SAFE | [inecnigeria.org](https://inecnigeria.org/) |
| `pres.inecnigeria.org` | Ad-hoc staff portal (INECPRES) | SAFE, plus "INEC never charges to apply" | [inecnigeria.org/recruitment/inecpres](https://inecnigeria.org/recruitment/inecpres) |
| `inecelectionresults.ng` | Result viewing portal (IReV) | SAFE | [inecnigeria.org](https://inecnigeria.org/) |
| `inecnews.com` | INEC News, INEC's newsletter | No signs found (never flagged or scanned) | [inecnigeria.org](https://inecnigeria.org/) ("News") |
| `inec.gov.ng` | INEC's email domain | No signs found (never flagged or scanned) | [inecnigeria.org/privacy-policy](https://inecnigeria.org/privacy-policy) (`iccc@inec.gov.ng`) |

Each entry was checked on 21 December 2026 by reading the INEC page in the last column. We did not
open the CVR portal, IReV or INECPRES themselves, because we don't touch live INEC systems. Only
websites, portals and app download hosts can get SAFE: nobody should be asked to sign up or pay on
an email or newsletter domain.

Not on the list: `inecpres-app.com`. INEC's 2022 and 2023 INECPRES notices named it as the Android
download host, but on 21 December 2026 those notices redirect to INEC's redesigned homepage and the
current INECPRES page names only `pres.inecnigeria.org`. Until an inecnigeria.org page names it again,
the bot calls it SUSPICIOUS (a lookalike of INEC's name). Adding it is one entry in the YAML.

The list only decides what gets a SAFE answer. Finding fakes doesn't depend on it being complete,
because the hunter looks for what fakes share (INEC branding on a domain INEC doesn't own):

- Only exact hosts on the list are SAFE. `inecnigeria.org.verify-ng.xyz`, punycode lookalikes and
  copies like `pvc-inecnigeria-org.blogspot.com` are scored like any other domain.
- A link that is neither official nor suspicious gets "No signs found" and a tip, never SAFE.
- Official domains are never scanned, and nothing goes to a registrar until a person has reviewed
  the site.

The known gap: if one of these domains lapsed and a scammer registered it, ShineEye would call it
SAFE. An agreement with INEC on the list would close that gap; it is condition 8 of "Conditions for further testing" in
[SAFETY_AND_LIMITATIONS.md](docs/submission/SAFETY_AND_LIMITATIONS.md).

## The hunter: `shineeye-hunter`

A Python 3.11+ command-line tool. It watches the [certstream](https://certstream.calidog.io)
Certificate Transparency feed for new TLS certificates and flags domains that look like they
impersonate INEC. `shineeye scan <url>` takes a flagged domain further, as described in
[Scanning a page](#scanning-a-page-shineeye-scan-url).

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

### Backfill from past certificates: `shineeye backfill`

The live feed only sees certificates issued while it runs. `shineeye backfill` asks
[crt.sh](https://crt.sh), a public search index of the Certificate Transparency logs, for
certificates whose names contain narrow INEC lookalike words (`inecnig`, `inec-`, `inecpvc`, `1necnig`, `pvcportal` and about 20 more; a bare `inec` search times out), scores every name
with the same scorer and saves hits of 40+ with the date the certificate was first logged.
Only crt.sh is contacted: the domains themselves are never opened or looked up.

```bash
shineeye backfill --dry-run            # score and print, save nothing
shineeye backfill --days 365           # save hits from the last year to shineeye_hits.db
shineeye backfill --term inecportal    # your own search word (repeatable)
```

crt.sh is slow and often answers 502 or an empty page; both count as a failed search (never as zero results), each search shows how many names it returned, and failed words are
listed and can be retried. A hit is an automatic score, not a confirmed fake: review it with
`shineeye takedown review` before calling it one.

### Dismissing false positives: `shineeye hits`

The scorer works on the address alone, so it also flags names that only look like INEC's, such as
statistics offices in Spanish-speaking countries, several of which are also called INEC, or words that
contain "nec". A team member reviews each flagged address and dismisses the ones that are not fakes.
The address stays in the local database and can be restored, but `shineeye sync` leaves it off
the dashboard. The reviewer's name and note stay on the machine.

```bash
shineeye hits list                     # flagged addresses waiting for review, newest first
shineeye hits dismiss nectarine-party.example --reviewer R1 --note "birthday page; 'nectarine' contains 'nec'"
shineeye hits restore nectarine-party.example
```

An address with accents is listed with an `xn--` form that can be typed instead. If a page scan of
the address found a site, that site is reviewed with `shineeye takedown review` instead.

From a laptop, add `--remote` to work on the live dashboard instead of a local database. It needs
`SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` in the environment, as `shineeye sync` does. A remote
dismissal takes the address off the dashboard at once and records it in a private `dismissals`
table, which the hunter's sync reads so it doesn't put the address back. Only the address and the
time go to Supabase; the reviewer's name and note are kept in the laptop's own `shineeye_hits.db`.

```bash
read -rs SUPABASE_SERVICE_ROLE_KEY && export SUPABASE_SERVICE_ROLE_KEY SUPABASE_URL=https://<ref>.supabase.co
shineeye hits list --remote
shineeye hits dismiss --remote newsletter.inec.example --reviewer R1 --note "Catalan site, not INEC"
```

The hunter container can also be reached directly, but `az containerapp exec` connections drop
easily and can leave the terminal unresponsive (`stty sane` fixes it):

```bash
az containerapp exec -g "$RG" -n shineeye-hunter --container hunter --command "shineeye hits list"; stty sane
```

## Try it offline in one command: `shineeye demo`

```bash
pip install -r requirements.txt -r requirements-clone.txt -r requirements-bot.txt && playwright install chromium
shineeye demo            # or: python -m shineeye_hunter demo
```

This runs the whole pipeline in about 20 seconds on **fabricated** INEC lookalike sites. It needs
no API key, no model download and no internet:

1. **Hunter:** scores a synthetic certificate feed (`shineeye_hunter/demo/data/cert_feed.txt`,
   22 domains) and flags 8.
2. **Scanner:** opens the 5 flagged domains that have a demo page and runs clone detection. Visual
   similarity is measured against a fabricated reference page, alongside INEC wording, an
   INEC-labelled logo and fields that ask for NIN, BVN, card details or a PIN. One page fires a
   POST as soon as it loads; the scanner answers it locally with an empty 204.
3. **Campaigns:** groups the three sites built from one kit (same HTML structure, favicon, script
   and form fields).
4. **WhatsApp bot:** replies to five forwarded messages in English, Pidgin, Yoruba and Hausa:
   three DANGEROUS (with the page's findings), one SAFE (an official INEC link, never scanned) and
   one NO_SIGNS (an ordinary chat message).
5. **Takedown:** a "Demo reviewer" confirms two sites, and each gets an evidence pack (PDF, JSON
   and screenshot with SHA-256). The pack uses fabricated RDAP answers on documentation IP ranges.
   The three unreviewed sites are refused a pack.

Output goes to `demo_out/`: the SQLite database, screenshots, the reference and the packs.
`--no-pdf` writes HTML packs, and `--json` prints every result.

**Why nothing can leave the machine.** The demo sites live in `shineeye_hunter/demo/sites/<host>/`.
In offline mode (`capture(..., offline_sites=...)`) every browser request for any host is answered
from those files, or with a 404. Chromium is started with every host name unresolvable
(`--host-resolver-rules=MAP * ~NOTFOUND`), and Python's internet sockets and DNS are switched off
for the whole run. `tests/test_demo.py` fails if a request is ever passed through to the network.
The feed also has `inec[.]cr`, Costa Rica's own INEC. It used to be flagged, a real false alarm;
since the C3 precision fixes it scores 30, under the line, and the demo says why. A person still
reviews every site that is flagged.

## Scoring

Each domain gets a 0–100 score: the sum of the signals below, capped at 100.
Domains scoring **40 or more** are flagged.

| Signal | Points |
| --- | --- |
| Label starts with `inec` (`inecnigeria`, `inec-pvc`, `inecc`) | +40 |
| ...but with no election word, Nigeria word (`naija`, `9ja`, `ng`, `abuja`, `lagos`, `kano`), `.ng` ending, cheap ending, free host or watchlist match (`inec.cr`, a company called Inec) | +30 instead, under the line |
| Watchlist: an exact typo, swap or lookalike of an official name (`inec-news.com`, `inecnigerla.org`, `inec.com.ng`, `cvr-inecnigeria.org`): 693 names generated by `shineeye_hunter/watchlist.py`, never looked up | +45 |
| Homoglyph/typo of `inec` at the start of a label: `1nec`, `lnec`, `!nec`, `in3c`, `iinec`, plus Unicode lookalikes such as Cyrillic `і` (punycode is decoded first) | +35 |
| `inec` in the middle of a word: +25 alongside election or Nigeria words, otherwise +10. Nothing when it sits only inside an ordinary word ending in "ine" (`onlinecasino`, `vaccinecentre`, `enginecare`) | 0 / +10 / +25 |
| One-letter typo of `inec` (`imec`, `unec`) alongside election words | +25 |
| Unicode homoglyphs anywhere (IDN) | +10 |
| Election words: `pvc`, `cvr`, `voter`, `register`/`registration`, `adhoc`, `recruitment`, `portal`, `nigeria`, `election`, `irev`. Long words are matched fuzzily, so `recriutment` counts | +10 each, max +30 |
| Suspicious TLD: `.xyz .online .top .site .live .click` and similar cheap TLDs | +15 |
| Free hosting subdomain: blogspot, netlify, vercel, github.io, pages.dev, firebase, wix, weebly… | +15 |
| Levenshtein distance 1 / 2 / 3 to `inecnigeria.org`, `cvr.inecnigeria.org` or `inecelectionresults.ng` | +35 / +30 / +20 |
| Official domain copied into a foreign hostname (`pvc-inecnigeria-org.blogspot.com`, `inecnigeria.org.evil.com`) | +25 |

**Whitelist (score 0):** `inecnigeria.org`, `inec.gov.ng`, `inecelectionresults.ng` (`inec.gov.ng` is not on the bot's registry: the bot never calls it SAFE and never scans it)
and their subdomains. Matching is suffix-exact, so `inecnigeria.org.evil.com` is
*not* whitelisted. Edit `WHITELIST` in `shineeye_hunter/scorer.py` to add more.

**Other countries' government domains (score 0):** anything under another country's government
space, such as `inec.gob.pa` or `inec.go.cr` (statistics offices also called INEC). Only a
government can register there.

**Watchlist report:** `shineeye watchlist report [--db shineeye_hits.db] [--csv list.csv]` shows how
many lookalikes each official name has, and which of them the hunter has already seen in the
certificate feed. It reads the local database only: no DNS, no WHOIS.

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

**No reaching inside (SSRF).** Suspect pages are chosen by attackers, so a page
could redirect to `http://169.254.169.254/` (cloud metadata), `localhost` or
the private network. The browser's only way out is a small local proxy
(`clone/egress.py`). It resolves every host itself, refuses the connection
unless every address is public, and connects to the exact address it checked,
so redirects, images, scripts, fetch/XHR, WebSockets and the favicon are all
covered and DNS rebinding has no second lookup to exploit. Refused connections
are listed in the scan notes, and a page that ends on a refused address fails.
This is on by default for `shineeye scan`, the bot and takedown packs. Pass
`--allow-private` only to scan pages served on your own machine for testing.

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
shineeye campaigns enrich          # hosting and registrar lookups for sites not looked up yet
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
| Same hosting IP address | 20 | |
| Same name servers | 15 | |
| Same registrar, registered ≤ 7 days apart | 15 | |
| Same hosting network (different IP) | 10 | |

The last four come from `shineeye campaigns enrich` or from a takedown pack,
which run the same registry (rdap.org, WHOIS) and DNS lookups; the suspect site
itself is never contacted. They are never strong: big hosts, cheap registrars
and DNS providers are shared by many unrelated sites, so they only add
confidence and reasons to a link that a kit signal already made. IPs and
networks on free hosts (netlify.app and the like) are ignored, and only
registrar, dates, name servers, IPs and network ranges are kept, never
registrant data. Enrich is a manual command: the hackathon has not yet
confirmed whether live registry lookups are allowed.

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

## WhatsApp bot: `shineeye bot`

People forward a link or a message to the ShineEye WhatsApp number (or, optionally, the Telegram
bot) and get a verdict back in English, Nigerian Pidgin, Hausa, Yoruba, Igbo, Fulfulde or
Efik/Ibibio:

```
*🛑 DANGEROUS: likely scam*
• inec-adhoc-recruitment[.]top looks like INEC but is not an official INEC website.
• The message talks about INEC but the link is not an official INEC website.
💡 Don't open the link, pay or forward it. Warn the person who sent it.
_ShineEye is an automatic check and can make mistakes._
```

```bash
pip install -r requirements-bot.txt                     # fastapi, uvicorn, httpx, pyyaml
shineeye bot --simulate "Forward this to 10 groups or your PVC will be cancelled"
shineeye bot --simulate "Abeg pay N2,000 make dem release your PVC" --no-scan --json
shineeye bot --simulate "Pay N2,000 for your PVC" --no-scan --language ff   # reply in Fulfulde
shineeye bot --serve --host 0.0.0.0 --port 8000         # webhook for the WhatsApp Cloud API
shineeye bot --stats                                    # anonymous verdict counts per day
shineeye bot --check-translations                       # missing or broken reply templates
shineeye bot --simulate "Pay N2,000 for your PVC" --no-scan --language ha --voice-out reply.ogg   # hear the voice note
```

`--simulate` prints the exact reply plus a table of every signal behind it.
Links in it are scanned for real unless you pass `--no-scan`.

**Did INEC really say this?** Fake INEC announcements spread every election: "INEC postpones the
election", "PVC collection extended to January", a real notice with a fee added. When a message
names INEC and reads like an announcement, the bot compares it with INEC's own press releases from
[inecnigeria.org/press](https://inecnigeria.org/press):

```
*⚠️ SUSPICIOUS: be careful*
• INEC did publish “DEVOLUTION OF PERMANENT VOTER CARD (PVC) COLLECTION TO REGISTRATION AREAS
  (WARDS) NATIONW…” (6 December 2026), but this message is different: 31 January is not in INEC's
  release. Read the real one: https://inecnigeria.org/press/devolution-of-permanent-voter-card-pvc-collection-to-registration-areas-wards-na
```

| What the bot finds | Verdict |
| --- | --- |
| Same topic as a release, and every date, time and naira amount in the message is in it | ✅ MATCHES_INEC, with the link to the release |
| Same topic, but a date, time or amount is not in the release | ⚠️ SUSPICIOUS: shows what differs and links the real one |
| Nothing like it, and it calls itself a press release, notice, postponement, extension ... | ⚠️ SUSPICIOUS: "I can't find this ... It may be fake, or too new for me to know" |
| Nothing like it, softer wording ("INEC says ...") | a note only, no warning |
| A similar release, or one published as a picture (only its title can be compared) | a note with the link, so people can compare |

```bash
shineeye statements list                 # the releases the bot has
shineeye statements fetch                # re-read inecnigeria.org/press now
shineeye statements check "INEC sets 5th December 2026 for nationwide mock accreditation exercise"
shineeye bot --simulate "BREAKING: INEC has postponed the 2027 presidential election" --no-scan
```

A copy of the releases ships with ShineEye (`shineeye_hunter/bot/data/inec_statements.json`). The
running bot re-reads the press page every 6 hours (`SHINEEYE_STATEMENTS_REFRESH_HOURS`, 0 = never),
reading only the press index and new release pages, two seconds apart, and saves them next to its
database (`SHINEEYE_STATEMENTS_FILE`). `SHINEEYE_STATEMENTS=0` turns the check off. The CVR portal,
IReV and other live INEC systems are never opened.

Limits, said plainly:
- "Not found" does not prove a message is fake. INEC also announces things on its social media
  accounts and at briefings, which the bot does not read. The reply says so.
- 13 of the 25 releases read on 18 December 2026 are published as pictures or PDF attachments. For
  those only the title is compared, so the bot never calls them a match, only "related".
- Only English and Pidgin messages are compared. A Hausa, Yoruba or Igbo message would rarely match
  English releases word for word, so it gets the usual checks only.
- The new reply lines are written in English and Pidgin. In Hausa, Yoruba, Igbo, Fulfulde and
  Efik/Ibibio they go out in English (listed under `untranslated` in `translations.yaml`), with an
  English voice note, until a speaker translates and records them. `shineeye bot --clips-script yo`
  marks them `translate: yes`.
- The matching was tested on the examples in `tests/test_statements.py`, not on real forwarded
  messages, so there is no accuracy figure for it yet.

**Screenshots.** With `AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT` and `AZURE_DOCUMENT_INTELLIGENCE_KEY`
set, the bot reads the text in a forwarded picture (JPEG/PNG, up to 4 MB) with Azure AI Document
Intelligence, asks Azure to delete the picture right away, and checks the caption and the picture's
text together. The reply ends by saying the picture was read and not kept. Times and "today" dates
from the phone's screen are not treated as changed details by the INEC statement check.
`shineeye bot --simulate-image docs/examples/fabricated-scam-screenshot.png --no-scan` does the same
for a local file (that picture is made up). On Azure it is switched on by default (`enableOcr`,
since `Microsoft.CognitiveServices` was registered on 21 December 2026); the key and endpoint come
from Key Vault. It has not yet been run against the real Azure service: the first real run is the
check step in `docs/HANDOVER.md`. See `docs/azure.md` section 6.1.

**Voice notes.** With `AZURE_SPEECH_ENDPOINT` and `AZURE_SPEECH_KEY` set, the bot transcribes a
forwarded voice note (up to 2 MB, about 4 minutes) with Azure AI Speech (LLM Speech: English, Hausa,
Yoruba and Igbo; Pidgin is auto-detected on a best-effort basis), checks the words like a typed
message, and quotes what it heard at the top of the reply so a mis-heard note is easy to spot. Links in
the quote are written as `inec-pvc[.]xyz`. A picked reply language is sent as a locale hint. Bicep:
`enableTranscription`, `speechSku`. Tested only against fakes; accuracy on real Nigerian voice notes is
unmeasured.

**How a message is checked**

1. Up to three links are pulled out of the text, including bare domains
   (`inec-pvc.xyz/apply`) and defanged ones (`inec-pvc[.]xyz`, `hxxps://`).
2. Links on the official list (`shineeye_hunter/data/official_domains.yaml`, website, portal and
   download entries) are **SAFE** and are never loaded, because we don't probe live INEC systems.
3. Every other link gets the domain score and a page scan (`shineeye scan`),
   cached in SQLite by SHA-256 of the URL for 6 hours. The link's risk is the
   scan's risk score, or the domain score if no scan ran: 70+ is dangerous,
   40+ suspicious, the same cut-offs as `shineeye scan`.
4. The text is scored with the rules in `shineeye_hunter/bot/data/scam_rules.yaml`:

   | Rule | Points | Examples |
   | --- | --- | --- |
   | `payment` | 40 | "pay N2,000", "processing fee", "a biya kudin rajista", "sanwo", "kwụọ ụgwọ" |
   | `personal_data` | 40 | "send your BVN", "enter your ATM PIN", "your OTP" |
   | `chain_share` | 30 | "share to 5 groups", "send am give 10 people", "tura zuwa rukuni 5", "fi ranṣẹ́ sí gbogbo" |
   | `cash_reward` | 25 | "INEC grant", "you have won N50,000", "tallafi", "owo ọ̀fẹ́" |
   | `unofficial_link` | 25 | the message names INEC but links to a non-registry site |
   | `fake_portal` | 20 | PVC, CVR, voter registration, ad-hoc recruitment, "katin zaɓe", "káàdì ìdìbò", "kaadị ntuli aka" |
   | `urgency` | 15 | "deadline", "closes in 24 hours", "will be cancelled", "sharp sharp", "gaggawa" |

   Each rule counts once. 30+ is suspicious and 60+ dangerous, so a message
   that just mentions PVC registration (20) gets no warning, while "pay N2,000
   for your PVC" (60) is dangerous. `payment`, `personal_data`, `cash_reward`,
   `chain_share` and `urgency` are skipped when a negation ("never", "no",
   "don't", "kada", "babu", "ma", "enyela"...) comes up to 6 words before the
   match in the same clause, so "never send your BVN" and "there is no N20,000
   grant" count as advice, not a scam. Phrases like "don't worry", "don't
   miss", "no need" and "not a scam" are not negations, so "Don't worry, just
   pay N2,000" is still a scam. A request reported only to condemn it is also
   skipped: an opener before it ("anybody who", "if someone", "anybody wey",
   "duk wanda", "enikeni ti", "onye obula") and a condemnation after it in the
   same sentence ("is a scammer", "na scammer", "dan damfara ne", "onijibiti
   ni", "bu onye aghugho"). So "Anybody wey ask you to pay na scammer" is a
   warning, but "Beware of scammers! Pay N2,000" and "pay N2,000, no be scam"
   are still scams, and "anybody who doesn't send their BVN will lose their
   PVC" is a threat, not advice. A request that a warning only describes is
   skipped too: a scam word and then a reporting verb before it in the same
   clause ("a fake INEC link asking for a form fee", "fraudsters dey ask for
   BVN", "sakon bogi da ke neman kudi"). "But", "so" and "amma" start a new
   clause, and a message that points to the sender's own agent ("send it to
   our agent") is never treated as a description. Matching ignores case, accents and tone marks.
5. The verdict is the worse of the link and text levels: **DANGEROUS**,
   **SUSPICIOUS**, or **SAFE** (all links official and no text warning). When
   nothing is found and no official link is present, the bot says it found
   **no scam signs** but can't confirm the message is from INEC. It never
   calls an unknown link safe.

The reply comes in the language the message is written in, picked by counting
marker words and letters (ẹ ṣ for Yoruba, ụ ị ṅ for Igbo, ɗ ƙ ɓ for Hausa);
English is the default. It gives the two strongest reasons and one tip.

**Picking a language.** Detection is a guess, so people can choose: sending
just `language` (or `harshe`, `ede`, `asusu`) shows the menu, sending a
language name such as `Fulfulde`, `Ibibio` or `Hausa` makes every later reply
come in that language, and `auto` goes back to guessing. The choice is stored
against the same keyed hash as `bot_senders`, never the phone number. Set
`SHINEEYE_HASH_SALT`, or choices are forgotten when the bot restarts.

**Unreviewed languages.** Fulfulde and Efik/Ibibio are rough drafts written
without a native speaker. Until someone checks them, their replies also show
the English verdict on the second line (`english_backup: true` in
`translations.yaml`), so a bad translation can never hide a warning. Adding a
language such as Tiv or Kanuri needs no code: copy the `en:` block in
`translations.yaml`, translate it and run `--check-translations`.
Dangerous domains are written defanged (`inec-pvc[.]xyz`) so they aren't
clickable, and replies are sent with link previews off.

**Recorded voices first.** The voice notes use real Nigerian voices when
they exist: native speakers record each fixed reply sentence once and the bot
stitches the clips. `shineeye bot --clips-script ha` writes the recording
script for Hausa (25 short sentences), the speaker records one file per
sentence on their phone, the files go in `voices/ha/`, and
`shineeye bot --clips-check` shows what is recorded, missing, too long or too
quiet. A reply uses the recordings only when every sentence in it is
recorded; otherwise it falls back to the model voice below, then to text.
See `voices/README.md`.

**Voice-note replies (core feature).** Every reply goes out as a WhatsApp
voice note first, followed by the same reply as text, so people who don't
read well, or don't read the language, can listen to the verdict. English,
Pidgin, Hausa, Yoruba and Igbo all have a voice, and
`shineeye bot --check-translations` fails if any of them loses it. The speech is made on the bot's own server with Meta's open MMS
text-to-speech models (`facebook/mms-tts-<code>`), so the reply, which can
name the domain someone forwarded, is never sent to an outside speech API.
`ffmpeg` encodes it as mono OGG/Opus, the format WhatsApp needs to show a
voice note with a play button. The voice note says the same thing as the text
without emoji or markup, reads `inec-pvc[.]xyz` as "inec-pvc dot xyz" and
spells out BVN, NIN, PVC, PIN and OTP.

| Language | Voice note | Model |
| --- | --- | --- |
| English | yes | `facebook/mms-tts-eng` |
| Nigerian Pidgin | yes | `facebook/mms-tts-pcm` |
| Hausa | yes | `facebook/mms-tts-hau` |
| Yorùbá | yes | `facebook/mms-tts-yor` |
| Igbo | yes | `facebook/mms-tts-ibo` |
| Fulfulde, Efik/Ibibio | text only | kept off while their text is an unreviewed draft, because a voice note can't carry the English backup line |
| Igala | recorded clips only | no written Igala yet: an Igala voice note when every sentence of the reply is recorded (21 of 25 are), English text always. Picked from the language menu |

The voice is set per language by `about.voice` in `translations.yaml`, so
turning one on is a one-line change; listen to a sample with `--voice-out`
first. MMS tokenizers silently drop letters they don't know, so before
speaking, the bot spells each sentence in whichever Unicode form the model's
alphabet covers best (Igbo ị ọ ụ ṅ as single letters, as a letter plus a
combining dot, or as the bare letter if neither is known) and logs how many
letters it still had to skip (a count only, never the text). **None of these machine voices has been checked by a native
speaker yet** (the recorded English, Hausa and Efik/Ibibio clips are native speakers' own voices). MMS voices were trained on Bible readings: they sound robotic,
skip digits (amounts like N2,000 are dropped from the audio but stay in the
text) and may stumble on English words inside Hausa or Yoruba sentences.

`SHINEEYE_BOT_REPLY` picks what goes out:

- `voice+text` (default): the voice note, then the same reply as text. The
  text keeps the English backup line, can be read in a noisy place and by
  deaf users, and shows the defanged domain exactly.
- `voice`: the voice note only, with the text as a fallback when the
  language has no voice or the voice note fails.
- `text`: text only, no speech model loaded.

If the voice packages, the model or ffmpeg are missing, or making or
uploading the audio fails, the person still gets the text reply. Voice
notes are made once per distinct reply and kept in memory only (keyed by a
SHA-256 of the text), never written to disk. Install with
`pip install -r requirements-voice.txt` and `apt install ffmpeg`; each model
is about 145 MB and downloads on first use, after which speech runs with no
network at all.

**Voice licences.** All five voices, Igbo's `facebook/mms-tts-ibo` included,
are Meta MMS text-to-speech models under **CC-BY-NC 4.0**
(Creative Commons Attribution-NonCommercial 4.0): free to use and share for
non-commercial work with credit to Meta's MMS project (Pratap et al., 2023,
"Scaling Speech Technology to 1,000+ Languages"), but not for a paid
service. ShineEye is a non-commercial civic tool, so this fits; a commercial
deployment would need other voices. The code that runs them (`transformers`,
Apache-2.0; `torch`, BSD-3-Clause) is permissive. For Igbo we picked MMS over
newer community models (YarnGPT, Spark-TTS fine-tunes such as 9jaLingo,
smaller Apache-2.0 uploads) because it runs on the same engine as the other
four voices with no new dependency, is a single small model that works on a
CPU, and comes from a documented, published training run; those others are
worth comparing by ear once a native speaker can judge them.

**Editing words.** Reply templates live in
`shineeye_hunter/bot/data/translations.yaml`; scam phrases and language
markers live in `scam_rules.yaml`. Both are commented for non-developers. A
missing line falls back to English, and `shineeye bot --check-translations`
(also a test) lists gaps. **All non-English text and keywords are a first
draft and need a native speaker's review; Fulfulde and Efik/Ibibio most of
all.**

**Connecting WhatsApp.** Create a Meta app with the WhatsApp product, point its
webhook at `https://<your-host>/webhook`, subscribe to `messages`, and set
these environment variables (credentials are read from env vars only):

| Variable | Meaning |
| --- | --- |
| `WHATSAPP_VERIFY_TOKEN` | Any string. Enter the same value in the Meta dashboard for the GET handshake |
| `WHATSAPP_APP_SECRET` | App secret. Every POST must carry a valid `X-Hub-Signature-256`, or it's rejected with 403. With no secret set, all POSTs are rejected |
| `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` | Used to send replies through the Graph API |
| `WHATSAPP_API_VERSION` | Graph API version (default `v21.0`) |
| `SHINEEYE_HASH_SALT` | Secret salt for hashing sender IDs. Without it, a random salt is used per run |
| `SHINEEYE_BOT_DB` | SQLite file (default `shineeye_bot.db`) |
| `SHINEEYE_LIVE_FETCH` | `0` (default): the bot opens no forwarded link, calls no RDAP/WHOIS and does not re-read INEC's press page; it answers from the address score, the text rules, the official list and the saved INEC statements. `1` allows page scans and the press-page refresh. Bicep `liveFetch`, default `false` |
| `SHINEEYE_BOT_SCAN` | `0` turns page scans off (domain score and text rules only). Ignored (always off) while `SHINEEYE_LIVE_FETCH=0` |
| `SHINEEYE_BOT_EMBEDDER` | `clip` (default) or `thumbnail` |
| `SHINEEYE_BOT_MAX_SCANS` | Pages scanned at once (default 2) |
| `SHINEEYE_SCANNER_URL` | Send page scans to a separate `shineeye scanner` service instead of opening pages in the bot process. The scanner needs no secrets, so a malicious page that escaped the browser would find none (on Azure: `separateScanner`) |
| `SHINEEYE_BOT_MAX_PER_HOUR` | Messages per sender per hour (default 30, `0` = unlimited). Kept in the bot's SQLite (WAL), so a restart doesn't reset it; so is the record of message ids already answered |
| `SHINEEYE_BOT_MAX_QUEUE` | Messages worked on at once (default 200). Over it, each new message gets a short text "very busy, send it again in 15 minutes" reply, never silence. Bicep `botMaxQueue` |
| `SHINEEYE_NOTICE` | One line added under every reply, for news INEC published (empty by default). Bicep `botNotice`. See `docs/runbooks/election-week.md` |
| `SHINEEYE_BOT_SENDER_DAYS` | Days to keep per-day hashed sender IDs before keeping only the count (default 30) |
| `SHINEEYE_BOT_LANGUAGE_DAYS` | Days after last use before a picked reply language is forgotten (default 90) |
| `SHINEEYE_BOT_REPLY` | `voice+text` (default), `voice` or `text`; see voice-note replies above |

**Connecting Telegram (optional).** The same bot answers on Telegram at `POST /telegram`, with the same
checks, voice notes, languages and rate limits. Create a bot with @BotFather, then:

```bash
read -rs TELEGRAM_BOT_TOKEN && export TELEGRAM_BOT_TOKEN
export TELEGRAM_WEBHOOK_SECRET=$(openssl rand -hex 32)
shineeye bot --set-telegram-webhook https://<your-host>/telegram   # prints the bot's username, never the token
```

| Variable | Meaning |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | From @BotFather. Empty: no Telegram channel. Bicep `enableTelegram` (default `false`), Key Vault `shineeye-telegram-bot-token` |
| `TELEGRAM_WEBHOOK_SECRET` | Telegram sends it with every update in `X-Telegram-Bot-Api-Secret-Token`; it is compared in constant time and anything else gets 401. Key Vault `shineeye-telegram-webhook-secret` |
| `SHINEEYE_TELEGRAM_USERNAME` | Dashboard only: the bot's username, to show a "Check on Telegram" button. Bicep `telegramUsername` |

Only private chats are answered; groups, edits and other bots are ignored. The chat id is hashed with
the salt (prefixed so it never shares a hash with a phone number), and usernames, names and message
text are never stored. `/start` and `/help` give a privacy and age notice, `/stop` forgets the chosen
language, and the bot never messages anyone first.

The webhook answers 200 straight away and replies from a background task,
because a page scan can take longer than Meta waits before re-delivering. A
message ID that's re-delivered is answered only once. Incoming voice notes and
images without captions get a short "send me text or a link" reply.

**Privacy.** The bot stores no phone numbers and no message text. The phone
number is held in memory only long enough to send the reply. SQLite keeps:

- `bot_scan_cache`: SHA-256 of the URL, a scan summary (scores, final host,
  which fields the page asks for) and the scan time. The URL itself isn't stored.
- `bot_verdicts`: count per day, verdict and reply language.
- `bot_language_choice`: the reply language a sender picked, keyed by the
  same hash as `bot_senders`. Deleted when they send `auto`, or 90 days after
  it was last used (`SHINEEYE_BOT_LANGUAGE_DAYS`).
- `bot_senders`: one HMAC-SHA256 of the sender ID, keyed with
  `SHINEEYE_HASH_SALT` and cut to 16 hex characters, per day, used to count
  unique users. It's keyed because a plain hash of a phone number can be
  reversed by trying every number. After 30 days (`SHINEEYE_BOT_SENDER_DAYS`)
  a day's hashes are replaced by a plain count in `bot_sender_counts`, so
  activity can only be linked across the last 30 days.

Logs contain only the hashed sender, verdict, language and link count. They
never include text, URLs or numbers. The uvicorn access log is off because the
handshake URL carries the verify token. Forwarded links are scanned with the
same no-submit guard as `shineeye scan`, and only if the host resolves to a
public IP address, so a link to `127.0.0.1` or a cloud metadata address can't
make the server load its own internal pages. The browser itself can only reach
the internet through an egress guard (`clone/egress.py`, see `shineeye scan`),
so a public page can't redirect or load resources into the private network either.

**Limits.**
- The rules and thresholds were tuned on examples written for the tests, not
  on real scam messages collected in the wild. Accuracy on real traffic is
  unmeasured. Collect approved samples and measure before quoting numbers.
- Language detection is word counting. Short or mixed-language messages fall
  back to English or pick the language with the most markers. Fulfulde and
  Efik/Ibibio have only a dozen marker words each and no scam phrases of
  their own (English words like PVC, BVN and "processing fee" still match).
  Tiv and Kanuri are not supported yet.
- Shortened links (bit.ly) score low on the domain check. The page scan
  follows the redirect, but without scans only the text rules can flag them.
- Rate limiting and duplicate detection are in memory, per process. Run one
  worker, or move them to a shared store before scaling out.
- The registry holds the four domains in the scorer's whitelist. Their
  `last_checked` fields are empty until someone confirms each on INEC's site.
- Voice notes were built and tested offline with a fake speech engine and a
  real ffmpeg encode. The MMS models themselves haven't been run on a reply
  yet, so nobody has listened to how they sound; do that, with native
  speakers, before the demo. The Igbo model in particular could not be
  downloaded in the build sandbox, so whether its alphabet covers ị ọ ụ ṅ
  is unchecked (the bot falls back to bare letters if not), and MMS voices
  don't mark Igbo tone, so tone-only word pairs may sound alike. Sending was written to Meta's documented
  `/media` upload and `"voice": true` audio message but not yet tried
  against the live Graph API. Synthesis runs on CPU, one reply at a time,
  and adds a second or more to the first reply of each kind.

## "Spot the fake" trainer: `shineeye trainer`

Short real-or-fake practice for four groups: voters, ad-hoc staff applicants, corps members and polling
staff. The 24 lessons in `shineeye_hunter/trainer/data/lessons.yaml` (6 per group) are made up and
reviewed. Each has a scenario, the answer, one or two clues and one habit, in English and Pidgin. A "real"
lesson names only an official INEC address; a "fake" one uses reserved names (`.example`, `.test`) that
lead nowhere. `shineeye trainer check` enforces both, and no party or candidate is ever named.

- **In the chat.** Send `quiz` to the bot (or `/quiz` on Telegram; `quiz staff`, `quiz corps`, `quiz applicant`
  for the other groups) for a 5-question round with Real/Fake buttons. Replying `1` or `2` also works. Feedback
  shows the clues and the habit, then your score. Questions are voiced only from recorded clips
  (`trainer.<id>`), never the speech model. Any other message ends the round and is checked as usual.
- **On the web.** `/learn` runs the same lessons entirely in the browser. Its CSP is `connect-src 'none'`,
  it sends nothing, and it keeps only your best score in `localStorage` (and works without it).
- **On paper.** `shineeye trainer kit --audience polling_staff --out kit.pdf` (`--language pcm`; `.html`
  for the HTML only) prints six cards with tick boxes and the answers at the back.
- **What is kept.** One row per player under the keyed hash: the round's lesson ids, position and score.
  It is deleted when the round ends, and after 24 hours in any case. Counts with no player: rounds started and
  finished per group, answers and right answers per lesson. The bot writes per-lesson results with 10 or more
  answers to `trainer.json` (share right rounded to 10%); `shineeye sync` publishes that file only, to
  `/learn/results`.

```bash
shineeye trainer check                                   # validate the lessons
shineeye trainer export                                  # refresh dashboard/lib/lessons.json after editing them
shineeye bot --simulate quiz --answers 1,2,2,1,2          # play a round in the terminal (throwaway database)
shineeye trainer kit --audience voter --out kit.pdf       # printable kit (needs Chromium)
```

## Signed official list and the official-domain watch: `shineeye registry`

The dashboard serves the official list at `/registry.json`, built from `official_domains.yaml` with no
timestamp (the same list always gives the same bytes). Next to it, `/registry.json.sig` is an Ed25519
signature over those bytes. The signing key is separate from the ledger key; the public keys are in
`registry/keys`. `tests/test_registry.py` fails when the published file differs from the YAML, the
extension or `/check`, or when a committed signature no longer matches. So a changed list can't ship
with a stale signature.

```bash
shineeye registry verify https://<dashboard>/registry.json   # signature and domains; refuses INEC hosts
shineeye registry build                                       # after editing official_domains.yaml
read -rs SHINEEYE_REGISTRY_SIGNING_KEY && export SHINEEYE_REGISTRY_SIGNING_KEY
shineeye registry sign                                        # writes registry.json.sig; commit both
```

This is our list, not INEC's. [`docs/proposals/inec-verify-json.md`](docs/proposals/inec-verify-json.md)
describes a file INEC could publish at `https://inecnigeria.org/.well-known/inec-official.json`.

**Official-domain watch.** The hunter also records every certificate in the public CT feed for a name
under an official INEC domain: the name, the issuer (when the feed gives it; the domains-only feed does
not) and when it was first and last seen. A name that is not on the official list, or a changed issuer,
raises an alert and an `official_cert_seen` ledger entry. `shineeye sync` sends the alerts to the
`/review` page, for reviewers only. ShineEye never resolves, opens or tests these hosts; a reviewer
decides whether to tell INEC (iccc@inec.gov.ng).

## Takedown evidence packs: `shineeye takedown`

When a team member confirms that a flagged site is a fake, ShineEye builds an
evidence pack for the takedown request. Each pack is a PDF, a `pack.json` with
the exact values, and the screenshot. ShineEye never sends a request itself;
a person reads the pack and files the reports.

```bash
pip install -r requirements-takedown.txt     # httpx, pyyaml + the clone extras (Chromium)
shineeye scan https://inec-pvc-verify.xyz    # prints the site id, e.g. #7
shineeye takedown list                       # flagged sites, campaign, review status, pack
shineeye takedown review 7 --confirm --reviewer R1 --note "PVC lure asking for BVN"
shineeye takedown pack 7                     # packs/SE-0007-<time>_<host>/pack.pdf
shineeye takedown pack --all-confirmed       # every confirmed site without a pack
shineeye takedown mark 7 reported            # after reporting; later: mark 7 down
```

**Human review comes first, by two people.** A site is a confirmed fake only after two
different reviewers confirm it (`--reviewer R1`, then `--reviewer R2`); until then `list` shows
"1 of 2". The same reviewer can't confirm twice, and any one reviewer can reject. Reviewers can also
decide on the dashboard's private `/review` page (below). `pack` refuses a site not yet confirmed by two
reviewers,
and a site a reviewer rejected. `--draft` makes a review copy of an unconfirmed
site instead. It is saved as `DRAFT_pack.pdf` with a red "do not send" banner
and isn't recorded against the case. Official INEC domains are always refused,
draft or not. The reviewer's pseudonym (`R1`, `R2`: a name given to `--reviewer` is
turned into one, and the mapping stays in `reviewers.local.json` next to the database), decision, note
and dates are stored in a `takedown_cases` table in the same SQLite file, along with each pack's path and
SHA-256. That table is also the takedown status for the dashboard.

**What a pack contains**

1. Summary: reported and final URL (defanged as `hxxps://inec-pvc[.]xyz`),
   page title, risk score and every scoring reason, and the reviewer's note.
2. A fresh full-page screenshot, taken with the same no-submit guard as
   `shineeye scan`, with its capture time and SHA-256. If the site is down,
   the pack says so.
3. Domain registration from RDAP via rdap.org, falling back to WHOIS: registrar,
   IANA ID, registration date and domain age, expiry, status, name servers,
   and the registrar's abuse email and phone. Registrant names, emails and
   addresses are never copied, even when a registry publishes them. A
   subdomain of a free host (netlify.app, blogspot.com…) skips this, because
   the host removes it, not a registrar.
4. Hosting: IP addresses, the network owner and country, and the network's
   abuse contact from RDAP.
5. The kit fingerprint: HTML structure hash, favicon hash with a ready Shodan
   query, script and stylesheet hashes, form fields and actions.
6. The campaign, with every other site sharing the kit, so one report can
   name them all.
7. Where to report: registrar and network abuse contacts from the lookups,
   the free host's abuse page, and INEC, ngCERT, NiRA (for .ng) and blocklist
   channels from `shineeye_hunter/takedown/data/contacts.yaml`.
8. How the evidence was collected, and its limits.

**Safety of the pack itself.** The PDF is printed from ShineEye's own HTML
in headless Chromium with JavaScript off and every network request aborted. A
test checks that no request leaves the renderer. Text taken from the scam
page, such as its title or field names, is HTML-escaped, so a page can't
inject content into its own pack. Styling is in
`shineeye_hunter/takedown/data/pack.css`. `--html` writes `pack.html` instead
of a PDF, for machines without Chromium.

**Limits.**
- None of the contacts in `contacts.yaml` are verified yet, and each pack
  marks them "check before use". Confirm them on each organisation's own site
  and set `verified: true`. INEC's own takedown contact still has to be found.
- RDAP and WHOIS coverage varies by registry, and some .ng data may only come
  through WHOIS. Lookups that fail are written into the pack, not hidden.
  Live lookups haven't been tested from the development sandbox, because its
  proxy blocks them; the parsers are tested against synthetic RDAP and WHOIS
  fixtures.
- The pack lists the IP addresses at generation time. Fast-flux or
  Cloudflare-fronted sites hide the real host.
- Script and stylesheet hashes in the pack are the shortened values stored for
  campaigns, not full SHA-256 digests.

## Evidence ledger: `shineeye ledger`

Every change of state is written to an append-only `ledger` table in the hunter's SQLite file: a new
flag, a dismissal and its undoing, each review decision, each evidence pack (with its PDF's SHA-256),
each takedown status, and each change to the official list. Each entry holds the SHA-256 of the one
before it, so editing, deleting, reordering or inserting an entry breaks the chain. Reviewers appear
as `R1`, `R2`; no names, notes or phone numbers go into the ledger.

Every 6 hours (and on demand) the hunter signs the newest entry with an Ed25519 key, a *checkpoint*.
`shineeye sync` publishes checkpoints to the dashboard's public `ledger_checkpoints` table, and the
daily `ledger-anchor` GitHub workflow commits the newest one to `ledger/checkpoints/`, so git history
shows what the ledger said on each day. Public keys live in `ledger/keys/`; old keys stay after a
rotation, so old checkpoints still verify. The dashboard's `/verify` page shows the newest checkpoint.

```bash
shineeye ledger verify --db shineeye_hits.db --checkpoints ledger/checkpoints   # chain + signatures
shineeye ledger export --since 2026-12-21 > ledger.json   # entries without payload text
shineeye ledger checkpoint            # sign now (needs SHINEEYE_LEDGER_SIGNING_KEY)
shineeye ledger keygen --private-out ~/shineeye-ledger.key   # new key; public half into ledger/keys/
```

Without a signing key the ledger is still kept and chained, just not signed. Each evidence pack
prints the ledger head and the newest checkpoint in section 9.

What it does not prove: someone with the server and the key could rewrite the whole chain and sign
it again. The daily git anchor limits that to the time since the last anchor.

## Dashboard and `shineeye sync`

The public dashboard in [`dashboard/`](dashboard/README.md) is a Next.js app on Vercel that reads from
Supabase Postgres. It is for INEC, fact-checkers, journalists and judges. Citizens check links through
the WhatsApp bot, and every dashboard page has a "Check a link on WhatsApp" button for that. The one
form on the web, `/check`, scores addresses in the visitor's own browser with the extension's scorer
and sends nothing (CSP `connect-src 'none'`; it never opens the page). Its pages: an overview (totals, newest flagged domains, a
chart of detections per day), campaigns (with member sites, screenshots and kit fingerprints),
takedowns (confirmed fakes, their status and evidence pack PDFs), the official INEC links registry,
`/check` (address check in the browser), `/trends` (what people are checking, counts only), `/tour` (six steps on one made-up address), `/week` (the last 7 days as a picture to post, counts only), `/accuracy`
(frozen test results with their margins of error, and how many live flags reviewers confirmed or dismissed), `/learn` (the "Spot the fake" trainer, which runs
in the browser and sends nothing) and `/verify` (the signed evidence ledger).

`shineeye sync` pushes the local SQLite data there:

```bash
pip install -r requirements-sync.txt   # httpx, pyyaml, pillow
export SUPABASE_URL=https://<project>.supabase.co
export SUPABASE_SERVICE_ROLE_KEY=...   # service key: only ever from the environment
shineeye sync --dry-run                # what would be sent; contacts nothing
shineeye sync --dry-run --json         # the exact rows, for a privacy check
shineeye sync
```

| `sync` option | Default | Meaning |
| --- | --- | --- |
| `--db` | `shineeye_hits.db` | SQLite file |
| `--screenshots DIR` | `screenshots/` | Screenshots kept by `shineeye scan` |
| `--registry` | `shineeye_hunter/data/official_domains.yaml` | Official links to publish (website, portal and download entries) |
| `--min-risk` | `40` | Unreviewed scanned sites below this are left out unless they belong to a campaign |
| `--no-files` | off | Skip screenshot and PDF uploads |
| `--allow-empty` | off | Allow syncing a database with nothing flagged, which empties the dashboard |
| `--trends FILE` | `trends.json` beside `$SHINEEYE_BOT_DB`, if it exists | The bot's weekly counts for `/trends` (counts only, re-checked: under 10 goes out as "fewer than 10") |

What gets published, and what doesn't:

- **Flagged domains** come from the hunter's `hits` table plus the hosts of scanned sites, each with
  its domain score, its best page risk and its status: `flagged` (automatic score only), `confirmed`,
  `reported` or `down`.
- **Sites** are scanned suspect pages with risk 40+, members of a campaign, or reviewed sites. Each
  carries its kit fingerprint, a screenshot and, once confirmed and packed, the evidence pack PDF.
- **Campaigns** are computed exactly as `shineeye campaigns list` computes them.
- **Official links** are the website, portal and download entries of
  `shineeye_hunter/data/official_domains.yaml`.
- Sites a reviewer **rejected** are left out, along with their domain. Official INEC domains are
  never listed as flagged.
- **What people are checking** (`/trends`): weekly counts per scam category and per bot answer. The
  bot writes them to `trends.json` beside its database, with any count under 10 already replaced by
  "fewer than 10"; sync reads only that file, checks the rule again, and the database refuses a number
  under 10. No message, link, number or picture is ever in it. Measured in `eval/privacy_metrics.md`.
- **How accurate** (`/accuracy`): the frozen test results come from `dashboard/lib/accuracy.json`,
  written by `python eval/run_eval.py` with counts and intervals only (no address or message). The live
  part reads the `accuracy_counts` view: confirmed addresses and dismissals, each shown only from 10, and
  a precision with a Wilson interval once 10 or more flags have been reviewed. Rejected sites are not
  synced, so they are not counted as false alarms; the page says so.
- **Nothing about people.** Sync reads only the `hits`, `fingerprints` and `takedown_cases` tables
  and the bot's `trends.json`, never the bot's database (the bot does not store its scans in the hunter database anyway). Reviewer
  names and review notes stay local. URLs lose their query string, fragment and user info, and runs of
  7 or more digits in the path (phone, NIN or BVN numbers in a personalised lure link) become
  `[number]`. The evidence pack PDF itself does name the reviewer who confirmed the site, because it
  is the record a registrar acts on.

`shineeye scan` now keeps each scanned site's screenshot as `screenshots/<site id>.png`. Sync uploads
it, or the fresher screenshot from the site's evidence pack, to the public `evidence` storage bucket,
with a 640×400 WebP thumbnail of the top of the page for slow connections. Files are named by their
SHA-256, so an unchanged file is never uploaded twice. A pack PDF whose hash no longer matches the
one recorded when it was built is not uploaded, and sync prints a warning.

Sync uploads files first, then upserts rows, and deletes rows left over from earlier runs only after
everything else has succeeded. If it fails part-way, nothing is deleted and the next run finishes the
job. Run it after hunting, scanning or reviewing; a cron job every few minutes works too.

Limits: sync mirrors the whole database on every run, which is fine at hackathon scale (thousands of
rows), not at millions. Old files in the storage bucket are not deleted.

### The review page: `/review`

A private page on the dashboard where reviewers confirm, reject and dismiss from any browser. Sign-in
is a one-time code emailed by Supabase Auth to invited accounts only; the session is an httpOnly
cookie for one hour. The dashboard never holds the service key: every request runs with the
reviewer's own token, and row level security (`20261221020000_review.sql`) decides. People in the
`reviewers` table (email, pseudonym, role) read the full hostnames; only a `lead` adds reviewers.
Confirm and reject go into a `review_actions` queue that the hunter's sync applies to its own
database, writing the ledger entries. A suspect page is never a plain link: the reviewer opens a
warning first. The page is not in the sitemap, is blocked in `robots.txt`, sends `noindex` and
`no-store`, and is the only page whose security policy allows a form.

## Running on Azure

The hackathon requires Microsoft Azure. One container image (`Dockerfile`) runs the bot, the
hunter, scans, packs and sync; `infra/main.bicep` deploys the bot and hunter to Azure Container
Apps with Azure Files, Key Vault and Log Analytics. [docs/azure.md](docs/azure.md) walks through
the deployment step by step and covers privacy, monthly cost, and the planned AI Vision and AI
Speech features.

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

The takedown tests use synthetic RDAP and WHOIS fixtures in
`tests/fixtures/rdap/` (including registrant data that must never appear in
a pack), so no registry or site is contacted. They cover the review gate, the
refusal of official domains, drafts, contacts, HTML escaping of page content,
the pack files and hashes, the CLI, and a check that the PDF renderer sends no
requests.

The bot tests post mocked WhatsApp Cloud API payloads to the FastAPI app with
a valid or invalid `X-Hub-Signature-256`, and use a fake sender in place of
the Graph API, so no real API calls are made. They cover the handshake,
duplicate deliveries, status updates, voice notes and image captions, each
scam rule in all five languages, negated warnings, language detection, the
registry, template completeness, the scan cache and its 6-hour expiry, the
public-IP guard, rate limiting, and a check that neither the database nor the
logs contain a phone number or message text. One test runs the bot's real
page scan against the fake INEC fixture in headless Chromium. The voice tests
swap in a fake speech engine (no model download) and cover the voice-then-text
order, the three reply modes (voice+text is the default), Igbo replies using
the Igbo voice, the check that all five core languages have a voice, Igbo
dotted vowels mapped onto a model's alphabet, text fallback when speech or
upload fails, languages without a voice, the audio cache, the Graph API upload and voice
message, and a real ffmpeg OGG/Opus encode when ffmpeg is installed.

The sync tests (`tests/test_sync.py`) build a database with every kind of site (official, rejected,
low-risk, in a campaign, confirmed, taken down with a pack) and run sync against a fake Supabase
behind `httpx.MockTransport` that keeps the rows and files in memory. They check which sites and
domains are published, URL cleaning, that no reviewer name, review note, bot sender hash or query
string leaves the machine, thumbnails, the pack hash check, that rows from earlier runs are pruned
(a site rejected after a sync disappears), that unchanged files are not re-uploaded, that a failed
write deletes nothing, that the key comes only from the environment and never shows up in output,
the guard against emptying the dashboard, and `--dry-run`.
`tests/test_dashboard_schema.py` applies the Supabase migration to a throwaway local PostgreSQL
(skipped if PostgreSQL isn't installed, or when running as root) and checks the views, Lagos-time
day buckets, and that the anon role can read but not write. The dashboard's own helpers have Node
tests: `cd dashboard && npm test`.

## Licence and security

ShineEye is under the [Apache License 2.0](LICENSE). The exceptions are in [NOTICE](NOTICE): the
recorded voices in `voices/` are used with each speaker's written permission and are not
Apache-licensed ([voices/LICENSE](voices/LICENSE)), and Meta's MMS speech models (CC-BY-NC 4.0) are
not included.

To report a vulnerability, see [SECURITY.md](SECURITY.md). Every pull request runs
`.github/workflows/security.yml`: gitleaks over the full history, `pip-audit`, `npm audit` and
CycloneDX SBOMs. Actions are pinned to commit SHAs and Docker images to digests; Dependabot proposes
weekly updates.

## Layout

```
shineeye_hunter/
  scorer.py   scoring rules, whitelist, known-bad list
  stream.py   certstream websocket client + message parsing
  db.py       SQLite hit store
  cli.py      argparse entry point, live feed, --test table
  scan_cli.py `shineeye scan` / `shineeye references add`
  campaigns_cli.py `shineeye campaigns list` / `show`
  takedown_cli.py `shineeye takedown list / review / pack / mark`
  takedown/
    lookup.py   RDAP/WHOIS registration and hosting lookups (no registrant data)
    cases.py    review decisions and takedown status (takedown_cases table)
    contacts.py where to report, from lookups and data/contacts.yaml
    pack.py     evidence gathering, HTML, PDF via Chromium, pack files
    data/       contacts.yaml (team-editable), pack.css (designer-editable)
  ledger_cli.py `shineeye ledger verify / export / checkpoint / keygen`
  ledger/
    __init__.py hash-chained ledger table, Ed25519 checkpoints, verify
    reviewers.py names -> R1, R2 (map kept in reviewers.local.json)
    hooks.py    ledger entries for remote dismissals and official-list changes
  sync_cli.py `shineeye sync`
  demo_cli.py `shineeye demo`
  demo/
    run.py      the offline end-to-end run, network guard, fabricated RDAP answers
    sites/      fabricated lookalike sites, one folder per host, plus the demo reference page
    data/       cert_feed.txt (synthetic certificate feed), messages.yaml (bot messages)
  sync/
    collect.py  SQLite -> public rows and files (privacy filtering, thumbnails, pack hash check)
    supabase.py PostgREST/Storage client and the upload, upsert, prune order
  bot_cli.py  `shineeye bot --simulate / --serve / --stats`
  bot/
    app.py          FastAPI webhook (handshake, signature check, background replies)
    service.py      message in, reply out; rate limit and anonymous counts
    checker.py      links + registry + domain score + cached page scan + text rules -> verdict
    classifier.py   scam rules and reply-language detection
    urls.py         link extraction (bare and defanged domains)
    registry.py     official INEC links
    translations.py reply templates and formatting
    voice.py        voice-note replies: speakable text, MMS text-to-speech, OGG/Opus encode
    store.py        SQLite scan cache, verdict counts, hashed senders
    whatsapp.py     webhook payload parsing, X-Hub-Signature-256, Graph API client (text, voice notes)
    data/           scam_rules.yaml, translations.yaml (team-editable)
  campaigns/
    fingerprint.py  kit fingerprint from a page capture
    store.py        SQLite fingerprints table
    cluster.py      pairwise signals and campaign grouping
  clone/
    capture.py    headless Chromium capture (screenshot, text, DOM features)
    embedding.py  CLIP and thumbnail image embedders
    analysis.py   clone_score signals and the combined risk score
Dockerfile    container image (roles: bot, hunter, sync, any command; see docker/entrypoint.sh)
infra/        Azure Bicep: Container Apps, Files/Blob storage, Key Vault, Log Analytics, registry
docs/         azure.md: deploying to Azure, privacy, costs, planned Azure features
dashboard/    Next.js dashboard (Vercel) and its Supabase migration; see dashboard/README.md
extension/    browser extension: warns before a fake INEC site opens (same score as scorer.py); see extension/README.md
ledger/       public keys and daily-anchored signed checkpoints (see ledger/README.md)
references/   genuine INEC screenshots (add your own)
eval/         frozen synthetic test sets, run_eval.py and results (see eval/README.md)
tests/
  fixtures/   offline HTML pages for the scan tests (kits/: campaign fixtures)
```
