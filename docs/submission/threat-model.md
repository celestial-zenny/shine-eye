# Threat model (STRIDE)

ShineEye is a security tool, so it is a target in its own right. It handles messages forwarded by
voters, opens pages built by criminals, and publishes evidence about them. This document lists what
can go wrong, what the code already does about it, and what risk is **left over**. Every mitigation
below points at code or a test in this repository. "Planned" means not built yet.

Written 11 December 2026 against `main` plus the evaluation and offline demo commits. Reviewed by the
developer only; no outside security review has been done.

## 1. System and trust boundaries

```
 Voter's phone ──► WhatsApp (Meta) ──►[B1]── Bot webhook (Azure Container Apps)
                                                │  links ─►[B2]── Headless Chromium ──► suspect website (internet)
                                                ▼
                                   bot SQLite: hashed counts only
 Certificate Transparency logs ──►[B3]── Hunter ──► hits + fingerprints (SQLite, Azure Files)
                                                │
               Reviewer (team member) ──►[B4]── takedown review ──► evidence pack (PDF) ──► registrar / host (sent by hand)
                                                │
                                   shineeye sync ──►[B5]── Supabase (public read) ──► Dashboard (Vercel, public)
```

| Boundary | What crosses it | Who is on the far side |
| --- | --- | --- |
| B1 | Forwarded messages, sender phone number (from Meta) | Anyone with WhatsApp, including scammers testing the bot |
| B2 | Our browser loads a page the scammer controls | The scammer's server, scripts and redirects |
| B3 | Domain names from public certificate logs | Anyone who can get a certificate, i.e. anyone |
| B4 | A human decision that a site is fake | A team member |
| B5 | Website evidence, published | The public, including the scammers |

**Assets to protect:** voters' identity and the fact that they checked a link (privacy); the
correctness of verdicts (a wrong SAFE can cost someone their BVN); the integrity of evidence packs;
the bot's availability during an election; the team's credentials (WhatsApp token, Supabase service
key, Azure); and INEC's own systems, which ShineEye must never touch.

## 2. STRIDE analysis

Likelihood and impact are the team's judgement: **L**ow, **M**edium, **H**igh.

### Spoofing

| Threat | L / I | Mitigation in place | Residual |
| --- | --- | --- | --- |
| Forged webhook calls pretending to be WhatsApp, to make the bot send messages or fill its counts | M / M | Every call is checked against Meta's `X-Hub-Signature-256` with the app secret. Unsigned or bad calls get 403 (`bot/whatsapp.py`, `tests/test_bot_webhook.py`). The verify token is needed for the handshake. | Low, if the app secret stays secret. |
| Forged calls to `POST /telegram` | M / M | Telegram sends our secret in `X-Telegram-Bot-Api-Secret-Token`; it is compared in constant time and anything else gets 401 before the body is read. No secret set: every call refused (`bot/telegram.py`, `tests/test_telegram.py`). Only private chats are answered. | Low, if the secret stays secret. The bot token sits in every Bot API URL, so httpx's request log is held at WARNING and errors are logged by type only. |
| A scam site pretends to be an official INEC link to get a SAFE verdict | M / H | SAFE only for exact hosts of website, portal and download entries in `shineeye_hunter/data/official_domains.yaml` (one list for the hunter, the bot and the extension), matched after normalisation. Lookalikes, subdomain tricks (`inecnigeria.org.verify-ng.xyz`) and punycode are scored instead (`tests/test_bot.py`, eval set). | The registry is our own list: INEC publishes none. If an official domain lapsed and a scammer registered it, ShineEye would call it SAFE. Each entry cites the inecnigeria.org page that names it (checked 21 Dec 2026). `inecpres-app.com` (INEC's old INECPRES download host) is left out because no current INEC page names it. |
| Someone edits ShineEye's published official list (on the dashboard or a mirror) to add a scam domain | L / H | `/registry.json` is signed with Ed25519 (a key kept apart from the ledger key, never on a server); `shineeye registry verify` checks the signature and compares with the bundled list. CI fails if the file drifts from the YAML or the signature goes stale (`tests/test_registry.py`). | The signature only helps people who check it, and the list is ours, not INEC's (see `docs/proposals/inec-verify-json.md`). |
| A certificate is issued for an INEC name to someone other than INEC (a mis-issued certificate or a taken-over subdomain) | L / H | The hunter records every CT certificate for official names; a name not on the list or a changed issuer alerts reviewers on `/review` and is ledgered (`official_watch.py`). The host is never resolved or opened. | The domains-only feed used on Azure has no issuer, so only new names alert there. Reviewers must tell INEC; ShineEye cannot act. |
| Scammers set up a fake "ShineEye" WhatsApp number or dashboard | M / M | Every reply ends with "ShineEye is an automatic check and can make mistakes". The dashboard's "Check a link on WhatsApp" button will carry the one real number. | Not mitigated technically. Depends on publicising one official number (the dashboard button stays hidden until the bot has one). |

### Tampering

| Threat | L / I | Mitigation in place | Residual |
| --- | --- | --- | --- |
| A phishing page injects content into its own takedown pack (HTML/JS in its title or field names) | M / H | Everything from the page is HTML-escaped. The PDF is printed from our own HTML with JavaScript off and every request aborted (`takedown/pack.py`, `tests/test_takedown.py`). | Low. |
| Someone changes the evidence after it was captured | L / H | The pack records the screenshot's SHA-256 and the PDF's SHA-256. Every flag, review, pack and status change goes into a hash-chained ledger; the newest entry is signed with an Ed25519 key every 6 hours and published, and a daily GitHub workflow commits the newest signature to git (`shineeye_hunter/ledger/`, `tests/test_ledger.py`). | Someone with the server and the signing key could rebuild the chain and re-sign it, but only for entries since the last git anchor (at most a day). |
| Changes to scoring rules, the registry or translations sneak in | L / H | All of them are YAML in the repo, changed by pull request, with CI and secret scanning. | One developer reviews their own changes. |
| A forwarded message is crafted to push the classifier to a wrong verdict | H / M | Rules are simple and published. A message that names INEC but links elsewhere gets extra points. | **Open.** Scammers can avoid the listed phrases. The [evaluation](../../eval/README.md) shows scams with few keywords and no link getting NO_SIGNS. |

### Repudiation

| Threat | L / I | Mitigation in place | Residual |
| --- | --- | --- | --- |
| "Nobody confirmed this site; ShineEye accused us automatically" | M / M | Two different reviewers must confirm a site before it is shown as fake or a pack is built; the same person can't count twice (`takedown/cases.py`, database index on `review_actions`). A pack cannot be built until then (`takedown pack` refuses, `tests/test_takedown.py`). The pack shows which reviewer (by pseudonym) confirmed it and when, and the ledger proves the order of events. Nothing is sent automatically. | Low. |
| A scammer claims the evidence was faked | L / M | Fresh screenshot with capture time and SHA-256, plus registry data with its source (RDAP or WHOIS). | No third-party attestation of capture time. |

### Information disclosure

| Threat | L / I | Mitigation in place | Residual |
| --- | --- | --- | --- |
| Voters' phone numbers or messages leak from our systems | M / H | Never stored or logged. Only an HMAC-SHA256 of the sender (secret salt, 64 bits kept) and daily verdict counts. A test checks the database and logs (`tests/test_bot.py`). | **Meta (WhatsApp) processes every message** under its own terms. That is outside our control and must be said plainly to users. |
| Hashed sender IDs are linked across days | L / M | Keyed hash, so it cannot be reversed without the salt. Salt from Key Vault. | Sender hashes use the same salt every day, so someone holding the database can link one person's activity across up to 30 days. After that a day's hashes are replaced by a plain count, and a picked language is deleted 90 days after last use. |
| **Scanning a forwarded link tells the scammer it was opened.** A link with a per-victim token (`?id=...`) gets a request from our server | M / M | The scanner sends no cookies, never submits forms, and answers every non-GET with an empty 204 inside the browser. Results are cached for 6 h by URL hash, so repeats are not re-fetched. | **Open.** The page GET itself still reaches the scammer, with the full URL. This confirms that *someone* checked that link, though not who. Planned: let users ask for a "domain-only" check that never opens the page. |
| Personal data found on scam pages ends up on the public dashboard | M / M | Sync strips query strings, fragments and runs of 7+ digits from URLs. Registrant data is never collected. Rejected sites and reviewer notes are never published (`sync/collect.py`, `tests/test_sync.py`). | Screenshots of a page could show personal data a scammer typed into it. Low likelihood, but nothing blurs them. |
| Reviewer names are published | M / L | Reviewers are stored, ledgered and printed in packs as pseudonyms (`R1`, `R2`). The name-to-pseudonym map stays in `reviewers.local.json` on the reviewer's machine (`ledger/reviewers.py`, `tests/test_ledger.py`). | Low. Someone who knows who is on the team can guess. |
| Someone signs in to the review page and confirms or dismisses | L / H | Codes go only to invited Supabase Auth accounts; only emails in `reviewers` get any rights, enforced by row level security, not the page (`tests/test_dashboard_schema.py`). A reviewer can only act as their own pseudonym. Confirming needs two reviewers. Every action is ledgered. | A reviewer's email account is the weak point: a stolen mailbox gives one reviewer's rights for an hour. |
| Credentials leak | L / H | Environment variables or Key Vault only, through a managed identity. `BotConfig` hides secrets from `repr`. GitGuardian scans every PR. The dashboard holds only the read-only anon key, server-side. | Laptop compromise of the developer would expose the Supabase service key. |

### Denial of service

| Threat | L / I | Mitigation in place | Residual |
| --- | --- | --- | --- |
| Message floods during an election | M / H | 30 messages per sender per hour and the record of answered message ids are kept in the bot's SQLite (WAL), so restarts don't reset them. Over `SHINEEYE_BOT_MAX_QUEUE` (200) messages in progress, new ones get a short "busy" text reply, never silence. Page scans are off in election week. The webhook answers 200 at once and works in the background. A local load test had no errors at 50 messages a second (`eval/load_test.md`). | One replica only (the limits live in one SQLite file). Meta's own limits and our Azure plan are the real ceiling; not tested beyond our own process. |
| A page built to hang or crash the scanner (endless loading, huge pages) | M / M | Hard timeout (15 s) on every capture. Scripts and stylesheets above 2 MB are not hashed; text is capped at 20,000 characters. Dialogs are dismissed. Downloads and service workers are off. | A memory-hungry page could still crash Chromium; the scan fails and the bot falls back to the domain score. |
| Certificate-feed floods or outage | M / L | Domain-only scoring is cheap; duplicates are skipped. A self-hosted certstream server can replace the public feed. | If the feed is down, new fakes are not seen until it returns. |
| The free Supabase project pauses after a week idle | H / L | A scheduled keep-alive workflow. | The dashboard goes stale if the workflow fails. The bot does not depend on it. |

### Elevation of privilege

| Threat | L / I | Mitigation in place | Residual |
| --- | --- | --- | --- |
| **Server-side request forgery:** a forwarded link to `http://169.254.169.254/` or `http://localhost` makes our scanner load internal pages | M / H | **Fixed 11 Dec.** The browser's only way out is a local egress guard (`clone/egress.py`). It resolves every host itself, refuses the connection unless *every* address is public (loopback, private, link-local such as 169.254.169.254, CGNAT and IPv4-mapped forms included), and then connects to the exact address it checked. That covers the first page, **redirects, sub-resources, fetch/XHR, WebSockets and the favicon**, and leaves no second lookup to rebind. Loopback is forced through the guard, and WebRTC may not send UDP around it. A page that ends on a refused address fails the scan. On by default for the bot, `shineeye scan` and takedown packs; `--allow-private` exists only for local test pages. `tests/test_egress.py` attacks an internal server by redirect, image, iframe, fetch, WebSocket and favicon, and fails on any hit; the same attack without the guard does reach it. | Low. Remaining: a Chromium bug that bypasses its proxy settings, and plain-HTTP requests can still carry the URL to a *public* host the attacker chose (that is just the scan). |
| Exploit in Chromium from a malicious page | L / H | Headless Chromium kept current with Playwright. JavaScript runs, but no downloads, no service workers and no clicks. The container runs as a non-root user (uid 10001). Secrets come through the managed identity, not files. | **Reduced 14 Dec:** on Azure (default `main.bicepparam`), scans run in a separate `shineeye-scanner` Container App with no secrets, no data volume, internal-only ingress and a pull-only identity; the bot calls it over HTTP (`SHINEEYE_SCANNER_URL`). A zero-day there finds nothing to steal, though it could still see the scanned URLs and reach the internet. In limited-rights mode with ACR, and when run locally, scans still share the bot process. |
| Pack HTML or the dashboard used to attack the people reading them | L / M | Suspect domains are defanged (`inec-pvc[.]xyz`) and never linked. The dashboard has a strict Content-Security-Policy and no third-party scripts. | Low. |
| **Supply chain:** a compromised dependency, GitHub Action or base image, or a key committed by mistake | M / H | **Added 21 Dec.** `.github/workflows/security.yml` on every PR and push: gitleaks over the full git history (clean on 21 Dec: one public Azure role GUID allowlisted with its reason), `pip-audit` (0 findings), `npm audit --omit=dev --audit-level=high` for the dashboard (0 after a lockfile-only `semver` fix) and the extension, CycloneDX SBOMs as artefacts. Every Action pinned to a commit SHA; both Dockerfile base images and the certstream sidecar pinned to digests. Dependabot weekly for pip, npm, Actions and Docker. `tests/test_workflows.py` fails on an unpinned `uses:` or `FROM`. | Pinned versions go stale: Dependabot PRs need a person to merge them. pip-audit and npm audit only know published advisories. |

## 3. Safety threats specific to elections

| Threat | Mitigation | Residual |
| --- | --- | --- |
| ShineEye itself used for persuasion or targeting | No feature profiles, targets or messages voters unprompted. The bot only answers messages sent to it. Nothing is partisan. | Low. |
| A false SAFE gives a scam credibility | SAFE only for the official registry. An unknown link gets at most "No signs found" with a tip. | A lapsed and re-registered official domain (see Spoofing). |
| A false DANGEROUS discourages people from sharing genuine INEC information or anti-scam warnings | Reasons are shown, so readers can judge for themselves. | **Measured, and real:** in the evaluation, 0 of 6 anti-scam warnings (2 before the condemned-request and described-scam fixes, which they prompted) and 0 of 8 genuine INEC notices (1 before the negation fix). Held-out sets: 0 of 21 negation, 0 of 22 condemnation and 5 of 22 described-scam warnings flagged. |
| Probing INEC's own systems | Official domains are never scanned (bot and pipeline). The demo and tests run offline on fabricated sites. | None found. |

## 4. Residual risks, ranked

1. **Text-rule evasion.** Simple phrase rules miss reworded scams. Mitigated partly by the domain score
   and page scan. Needs real, approved scam messages to measure and improve.
2. **Link-open confirmation to scammers** when a forwarded link is scanned.
3. **Lookalikes without the word "INEC"** are missed by the domain score (1 of 12 caught in the
   evaluation). Only the page scan can catch them.
4. **Reviewer names in public packs**, and indefinite retention of hashed sender IDs.
5. **Meta processes all WhatsApp content.** This is inherent to using WhatsApp and must be in the bot's
   welcome text.
6. **A Chromium exploit in the scanner.** On Azure's default setup scans run in their own container
   without secrets; in limited-rights mode and on a laptop they still share the bot process.
7. **A single developer, no outside review** of the code or of the translations.

## 5. Privacy metrics

Measured on 21 December 2026 by `eval/privacy_metrics.py` (offline, on a throwaway database with the 88
fabricated messages in `eval/messages.csv`); the full output is `eval/privacy_metrics.md`.

| Metric | Value | Where it is checked |
| --- | --- | --- |
| Fields written per bot check | **5 tables, counts and keyed hashes only**: `bot_verdicts` (day, verdict, language, count), `bot_category_days` (day, category, count), `bot_senders` (day, sender hash), `bot_rate_hits` (sender hash, time), `bot_seen_messages` (hash of the platform's message id, time) | `eval/privacy_metrics.py`, section 1 |
| Message text or phone number in the database files | **None found** (the script searches the raw files) | `eval/privacy_metrics.py`; `tests/test_trends.py` |
| Sender identifier kept | HMAC-SHA256 with a secret salt, cut to **64 bits** | `bot/store.py: hash_sender` |
| Retention of message content | **None**: processed in memory, then dropped | `bot/service.py` |
| Retention per table | Sender hashes 30 days, then a plain count; language choice 90 days after last use; rate-limit times 1 day; message-id hashes 2 days; scan cache 6 hours; counts kept | `eval/privacy_metrics.py`, section 2 |
| Smallest count ever published (k) | **10**: under 10 shows as "fewer than 10". Checked in the bot, again in the sync, again by a database check constraint | `bot/trends.py`, `sync_cli.py`, migration `20261221030000_check_trends.sql` |
| Share of cells hidden by the threshold | **40%** (4 of 10 weekly cells) when the whole eval set is one week; smallest published count 12 | `eval/privacy_metrics.py`, section 3 |
| Linking one person across days | Possible **only** for someone holding both the bot database and its salt, for up to 30 days; nothing published allows it | `eval/privacy_metrics.py`, section 4 |
| Bot data published | **Weekly totals only**, from `trends.json`; the sync never opens the bot's database | `sync_cli.py`, `tests/test_trends.py` |
| Registrant personal data collected for packs | **0 fields** (registrar, dates and abuse contacts only) | `takedown/lookup.py`, `tests/test_takedown.py` |
| Requests leaving the machine in the offline demo | **0**: browser DNS disabled, Python sockets off, every request served from local files | `tests/test_demo.py` |
| Data sent to outside AI services | **0**: CLIP and speech run locally | `clone/embedding.py`, `bot/voice.py` |

The 40% figure is from a small fabricated set. With real traffic most weekly categories should pass 10,
but a quiet week will show mostly "fewer than 10". That is the intended trade-off.

## 6. How to reproduce the claims here

```bash
pytest -q                     # all tests, offline
shineeye demo                 # the full pipeline on fabricated sites, network off
python eval/run_eval.py       # the false-alarm and miss figures quoted above
python eval/privacy_metrics.py  # the privacy figures in section 5
```
