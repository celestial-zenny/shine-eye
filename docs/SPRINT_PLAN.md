# ShineEye: one-day build plan (Monday 21 December 2026)

This is the plan for the last build day before submission. The status table is kept current in every
pull request, so anyone can see what is done if work stops part way. The full plan follows the table.

## Status

Status values: `todo`, `in progress`, `merged (#PR)`, `cut (reason)`.

| Item | What | Lane | Status |
|---|---|---|---|
| A1 | Save this plan, refresh the notes | 1 | merged (#59) |
| A2 | Official INEC addresses from one source of truth | 1 | merged (#60); `inecpres-app.com` left out: no inecnigeria.org page names it on 21 Dec |
| A3 | Judging-safe mode: no live fetch, nothing unreviewed in public | 1 | merged (#61) |
| A4 | Publish-ready repo and CI security | 1 | merged (#62); history clean |
| B1 | Tamper-evident evidence ledger | 2 | merged (#66); signing off until signLedger=true |
| B2 | Review page with two-person confirmation | 2 | merged (#67) |
| B4 | Persistent rate limits, overload reply, load test, runbook | 2 | merged (#68) |
| B3 | Privacy metrics and forwarding board | 2 | merged (#69) |
| C4 | Telegram channel | 3 | merged (#70); off until enableTelegram=true |
| C1 | "Spot the fake" trainer | 3 | merged (#71) |
| C5 | In-browser link checker `/check` | 3 | merged (#72) |
| C2 | Signed official list and official-domain watch | 3 | merged (#73); list unsigned until Ekuma signs it |
| OCR | Screenshot reading on Azure (added 21 Dec, CognitiveServices registered) | - | merged (#74); on by default |
| C3 | Lookalike watchlist and fewer false alarms | 3 | merged (#75); held-out false alarms 13/27 to 0/27 |
| C6 | Honest accuracy page | 3 | merged (#78); live precision shown from 10 reviewed flags |
| D1 | Judge tour `/tour` | 3 | merged (#83); axe: no WCAG 2.2 AA violations |
| D2 | Weekly summary picture | 3 | merged (#84); no address in the picture at all |
| D3 | Documentation | 1 | merged (#80) |
| D4 | Final verification | 1 | merged (this PR); `docs/submission/CHECKLIST.md` |

Also merged on 21 Dec: Dependabot #64 (GitHub Actions) and #65 (dashboard packages). #63 was closed
because it moved the dashboard to Node 25, which is not an LTS release; #76 (the same bump again) was
closed for the same reason. #77 (actions/checkout 4 to 7) is left open for Ekuma to decide. #79 (a parallel D3/D4) was closed as
merged work overlapped it; its midnight date fix went in as #82. #81 repeats that fix with WhatsApp
setup steps and is left open for Ekuma.

Cut order if time runs short (bottom first): D2, C6, D1, C3, C2, B3. Never cut A1 to A4, B1, B2,
C4, C1, D3 or D4.

---

ShineEye (`celestial-zenny/shine-eye`) is Team ShineEye's entry in Track 4 (Electoral Cybersecurity
and Resilience, brief 4C) of the #AI4Elections Hackathon 2026. Team lead: Ekuma Kelechi Azubuike
(GitHub `celestial-zenny`). Use that full name in any official or submitted document.

**It all has to happen today.** Everything that ships must be merged on `main` by tonight, and Ekuma
must be able to deploy, run and submit it alone until 8 January. That changes how we work:

- Work in the priority order below, not in phase order, and merge each item as soon as its CI is
  green. A merged small thing beats an unmerged big one.
- The checkpoints only mean "write the deploy commands into `docs/HANDOVER.md`", then carry on. The
  one real stop: if the history secret scan in A4 finds anything.
- Each item is a vertical slice: code, tests, docs and handover steps in the same PR.
- If time runs short, cut from the bottom of the priority list, never the tests or the docs of what
  did ship.
- Keep this file current after every merge.

## 0. Read first, in this order

1. `docs/PROJECT_NOTES.md`: hard rules, code map, how to work from a cloud session.
2. `docs/HANDOVER.md`: what runs on Azure and how it is deployed.
3. `README.md`, `docs/submission/*.md` (especially `SAFETY_AND_LIMITATIONS.md`, `threat-model.md`,
   `testing.md`), `docs/briefs/*.md`.
4. The official hackathon repo: https://github.com/Rise-Networks-AI-Labs/-AI4Elections-Hackathon,
   files `docs/01_technical_briefs/00_general_challenge_rules.md` and
   `docs/01_technical_briefs/track4_electoral_cybersecurity_resilience.md`.

Then run the full test suite and `shineeye demo` once, to know the starting state. On 20 Dec 2026
the suite gave 508 passed, 34 skipped (on 21 Dec in a cloud session with the browser: 532 passed,
9 skipped). One test failed when its file ran alone: see A4.

## 1. The situation (checked on 20 Dec 2026)

### Dates

| Date (WAT) | What |
|---|---|
| Tue 22 Dec | Organisers assign mentors |
| Thu 7 Jan | Policy roundtable in Abuja |
| **Fri 8 Jan** | **Final solutions due**: repo URL + Azure deployment URL. Time not announced: aim to be done by Thu 7 Jan, 18:00 |
| 11 to 15 Jan | Preliminary judging: judges read the code and try the prototype |
| **Sat 16 Jan** | **Presidential and National Assembly elections** (INEC revised timetable, https://inecnigeria.org/elections/calendar) |
| 18 to 19 Jan | Live judging, virtual |
| Wed 20 Jan | Winners notified |
| Wed 27 Jan | Grand Finale, Lagos (winners) |
| Sat 6 Feb | Governorship and State Assembly elections |

ShineEye will be live during a real general election, between submission and live judging. That is
both the best story and the biggest risk: anything wrong on the public dashboard that week reaches
real voters.

### Judging rubric (published)

Technical functionality and innovation 25% | Electoral relevance and usefulness 20% | Cybersecurity,
privacy and responsible AI 20% | Inclusion and multilingual 15% | Scalability and feasibility 15% |
Demonstration and documentation 5%. "Critical security, privacy, safety or legal concerns can
exclude a project regardless of score."

Track 4 brief, in short:
- In scope: defensive monitoring, phishing and impersonation awareness tools, threat models,
  incident-response playbooks, privacy-preserving analytics, hash-chained audit trails, signed
  artefacts, role-based access, secrets management, dependency scanning in your own repo.
- 4C reads: "Impersonation/phishing awareness tool for election staff and voters using only
  fabricated examples."
- Out of scope, disqualifying: "scanning, probing, exploiting or load-testing any live,
  institutional or third-party system".
- Success criteria: quality of threat model, demonstrated mitigations, privacy metrics,
  reproducible offline demo, clarity on residual risk.

### Where we stand against the field

Public Track 4 repos: PollSentry (`am-Oche/PollSentry`), Votex AI (`Ibrahim-15217/votex-ai`),
AuditChain (`kingayederikumo-boop/AuditChain`), Guarded Election Assistant
(`Matutozi/ai4elections-guarded-assistant`). Read for context; copy no code.

- We lead on: live detection from certificate logs, visual clone matching, campaign grouping,
  7 languages with native-speaker voice notes, a real Azure deployment, honest evaluation docs.
- We trail on the 20% security pillar. All four list Track 4's named controls: hash-chained audit
  logs, Ed25519-signed checkpoints published on a schedule, k-anonymity on published statistics,
  role gates with human approval, two-person confirmation before an alert.
- Every one of them says it uses synthetic data only. We run on the live certificate feed, the bot
  can open real suspect pages, and the public dashboard shows addresses nobody has reviewed yet. The
  organisers never answered our written question (25 Nov, 2 Dec, 11 Dec) about whether this is
  allowed. Phase A removes that risk without throwing the live system away.

### Problems found in the 20 Dec review

1. The bot calls an official INEC address suspicious: `inecpres-app.com`, the INECPRES Android
   download host in INEC's notices (https://inecnigeria.org/?p=11362, https://inecnigeria.org/?p=12870).
   `inecnews.com` (INEC's newsletter) also scores 40.
2. Unreviewed flags are public (overview list and the `Specimen` hero). On the live feed, 0 of the
   first 6 flags were fakes. In the frozen tests the scorer also flags `inec.cr`, Costa Rica's INEC.
3. A private person's website is named in the docs. Remove it before the repo goes public.
4. The repo is private and has no licence. Ekuma makes it public after A4's history scan passes.
5. Supply chain: Actions pinned by tag, certstream sidecar on `:latest`, no dependency audit, secret
   scanning, SBOM or Dependabot.
6. Reviewer names are public in takedown pack PDFs.
7. Rate limiting and duplicate-message tracking are in memory.
8. `tests/test_bot_voice.py::test_missing_voice_packages_means_text_only` depends on the environment.
9. Stale docs: `PROJECT_NOTES.md` dates and branch status, the hunter location, the repo homepage
   URL, the signature line in `SAFETY_AND_LIMITATIONS.md`.
10. Live precision is poor: "inec" inside ordinary words (*nectarine*, *linecycle*), the Spanish
    *inicio*, other countries' INECs (.cr, .gob.pa, .cat).

## 1b. Priority order

| Order | Lane 1: safety and docs | Lane 2: security pillar | Lane 3: new channels and features |
|---|---|---|---|
| 1 | A1 plan and notes | B1 ledger | C4 Telegram |
| 2 | A2 official addresses | B2 two-person rule (CLI first, then the web page) | C1 trainer (bot, then `/learn`) |
| 3 | A3 judging-safe mode | B4 persistent rate limits and runbook | C5 `/check` |
| 4 | A4 publish-ready repo and CI security | B3 privacy metrics | C2 signed list and official-domain watch |
| 5 | D3 docs (after the other lanes) | C3 watchlist and precision | D1 judge tour |
| 6 | D4 final verification | C6 accuracy page | D2 weekly picture |

With one person working, do lane 1, then lane 2, then lane 3. Only lane 1 edits `README.md`,
`docs/submission/*` and `docs/HANDOVER.md`. Size each item for hours, not days. Reuse what exists.
Prefer the smallest version that meets the item's tests, and write down what was left out.

## 2. Rules (never break these)

- **Defensive only.** Nothing that persuades voters, targets anyone or takes a side. Don't name or
  depict any candidate or party, even in fabricated examples.
- **Never probe, scan or test INEC's live systems.** Reading INEC's public website pages is fine.
  The official-domain watch reads the public certificate logs only and never connects to INEC hosts.
- **Fabricated examples only** for anything shown as an example: trainer content, demo data, docs,
  screenshots, tests. Use reserved names (`*.example`, `*.test`) or obviously invented ones, and
  RFC 5737 / RFC 3849 addresses.
- **No personal data** from anyone who checks a link, plays the trainer or visits the dashboard. Hash
  whatever must be kept. No analytics, no session replay, no third-party scripts, self-hosted fonts.
- **Small numbers stay private.** Any count published outside the server is shown only when it is 10
  or more. Smaller counts become "fewer than 10", enforced in the sync, not only on the page.
- **A person reviews every flag** before it is shown publicly by name or reported. After B2, it takes
  two different reviewers to confirm a site as fake.
- **Never overstate accuracy.** Report real numbers with their limits. Don't tune against a frozen
  evaluation set: build and commit a new held-out set before changing scoring, then report before
  and after.
- **Keys never go in code, chat, commits, logs or screenshots.** Environment variables or Key Vault
  only, entered with `read -rs`.
- **Keep the existing core behaviour:** voice notes stay a core feature (`SHINEEYE_BOT_REPLY`
  defaults to `voice+text`), text-only is the fallback, recorded clips only with written consent.
- **The scorer must match the extension.** After any change to `shineeye_hunter/scorer.py` or the
  official domains, regenerate `extension/rules.js` with `python extension/build_rules.py` and keep
  `tests/test_extension.py` green.
- **NDPA:** every new processing activity gets a row in the lawful-basis table in
  `docs/submission/privacy-and-safety.md`; any public page or bot flow (the trainer especially) shows
  "Under 18? Do this with a parent, guardian or teacher."; any message the team sends people names
  the sender and has a working way to stop.

### Working rules

- One PR per item, branch `sprint/<id>-<short-name>`.
- Git identity in every fresh container: `git config --local user.name celestial-zenny` and
  `git config --local user.email 218161642+celestial-zenny@users.noreply.github.com`.
- No AI attribution anywhere: commits, PR bodies or docs.
- Merge with `gh api -X PUT repos/celestial-zenny/shine-eye/pulls/N/merge -f merge_method=squash
  -f commit_title=... -f commit_message=...`, only when every CI job is green.
- Every PR has offline tests for new code and passes `python -m pytest -q`,
  `python -m shineeye_hunter --test`, and in `dashboard/` `npm test`, `npm run typecheck`,
  `npm run build`. CI also compiles the Bicep. Its body says what was tested for real and what wasn't.
- When scoring, rules or registries change: rerun `python eval/run_eval.py` and commit the new
  `eval/results.*` with a one-line note in `testing.md`.
- Infra changes: new things are Bicep parameters that default to off or to the current behaviour.
  Never deploy from a build session; Ekuma deploys with the commands in `docs/HANDOVER.md`.
- If something in this plan turns out to be wrong, stop and report it instead of working around it.
- Writing: plain, specific English, sentence-case headings, straight quotes, no hype words, numbers
  and file names rather than adjectives.

---

## Phase A: safety and correctness

### A1. Save this plan and refresh the notes
- Save this plan as `docs/SPRINT_PLAN.md`, link it from `PROJECT_NOTES.md`, keep the status column.
- Rewrite the stale parts of `PROJECT_NOTES.md`: handoff, dates, merged branches, hunter on Azure.
- Point `docs/HANDOVER.md`'s "Still to do" at this plan.
- Signature line in `SAFETY_AND_LIMITATIONS.md`: "Ekuma Kelechi Azubuike, team lead".
- Add the Ekuma-only checklist (section 4) to `docs/HANDOVER.md`.

### A2. Fix the official INEC addresses, from one source of truth
- `shineeye_hunter/data/official_domains.yaml` is the only list. Each entry: `domain`,
  `include_subdomains`, `purpose`, `source_url` (an inecnigeria.org page that names it),
  `verified_on`, `kind` (`website` | `portal` | `download` | `email` | `newsletter`).
- Generate `scorer.WHITELIST`, the bot registry and `extension/rules.js` from it; a test fails on
  drift.
- Verify each candidate on inecnigeria.org (public pages only, 2 s apart, the existing `USER_AGENT`):
  `inecpres-app.com`, `pres.inecnigeria.org`, `presmobile.inecnigeria.org`, `inecnews.com`,
  `inec.gov.ng`. Leave out what can't be verified and say so.
- SAFE only for `website`, `portal` and `download` kinds. A `download` reply adds: "INEC's real app
  for ad-hoc staff. INEC never charges to apply."
- Tests: each verified domain is SAFE in `--simulate`; `inecpres-app.com.verify-ng.xyz` and
  `inecpres-app.co` are not; extension parity holds. Rerun the evaluation; update the README table.

### A3. Judging-safe mode: no live fetch, nothing unreviewed in public
- Bot: `SHINEEYE_LIVE_FETCH` (off: no page opens, no RDAP/WHOIS, no media URLs other than WhatsApp's
  own). Off implies `SHINEEYE_BOT_SCAN=0`, logged once. Bicep `liveFetch`, default `false`.
  `shineeye scan`, `takedown pack` and `campaigns enrich` warn unless `--live`.
- Hunter unchanged; explain in `SAFETY_AND_LIMITATIONS.md` why reading the certificate log is passive.
- Dashboard: anon reads a view `public_domains` that masks unreviewed or dismissed hostnames
  (`ine•••.org`); confirmed fakes show in full, defanged, never linked. Migration revokes anon
  `select` on `domains`. `Specimen` uses the newest confirmed fake or a labelled made-up example.
- Docs: remove the private birthday page everywhere, defang real addresses, add a rule-by-rule table
  to `SAFETY_AND_LIMITATIONS.md`.
- Tests: zero outbound connections with `SHINEEYE_LIVE_FETCH=0`; anon read of `domains` refused; the
  view masks; `Specimen` never renders an unconfirmed host.

### A4. Make the repo safe to publish, and harden the supply chain
- `LICENSE` (Apache-2.0), `NOTICE` (MMS weights CC-BY-NC 4.0, not included; `voices/` recordings
  used with each speaker's written permission, `voices/LICENSE`).
- `SECURITY.md`: private vulnerability reporting, scope, never testing third-party or INEC systems.
- `security.yml`: gitleaks over full history, pip-audit, `npm audit --omit=dev --audit-level=high`
  in `dashboard/` and `extension/`, CycloneDX SBOMs as artefacts. Fail on findings; document any
  ignore with a reason and an expiry date.
- `.github/dependabot.yml`: pip, npm, github-actions, docker, weekly, grouped.
- Pin every `uses:` to a commit SHA; pin `certstreamImage` and the Dockerfile base images to digests
  (or a `TODO(digest)` note listed for Ekuma).
- Fix the order-dependent voice test.
- Run gitleaks over the full history. If anything is found, STOP and tell Ekuma.
- Checkpoint: deploy commands in `docs/HANDOVER.md` (`liveFetch=false`, the migration, a dashboard
  rebuild, making the repo public, the homepage URL).

## Phase B: catch up on the security pillar

### B1. Tamper-evident evidence ledger
- `shineeye_hunter/ledger/`, SQLite table `ledger`: `seq`, `ts`, `kind`, `subject`,
  `payload_sha256`, `prev_hash`, `entry_hash` (SHA-256 of canonical JSON of the rest).
- Kinds: `flag`, `dismiss`, `restore`, `review_confirm`, `review_reject`, `pack_created`,
  `takedown_status`, `registry_change`, `official_cert_seen`, `checkpoint`.
- Reviewers as pseudonyms (`R1`, `R2`); the mapping stays local. Pack PDFs use the pseudonym.
- Ed25519 checkpoints every 6 hours and on demand over `(seq, entry_hash, ts, key_id)`, key from
  `SHINEEYE_LEDGER_SIGNING_KEY` (Key Vault). Public keys in `ledger/keys/<key_id>.pub`; rotation
  keeps old checkpoints verifiable. `shineeye sync` pushes checkpoints to public `ledger_checkpoints`.
- `ledger-anchor.yml` (daily) commits the newest public checkpoint to
  `ledger/checkpoints/YYYY-MM-DD.json`. It never holds the signing key.
- CLI: `shineeye ledger verify`, `ledger export --since`, `ledger checkpoint`.
- Every state change writes an entry; the pack PDF prints its entry hash and the latest checkpoint.
- Dashboard `/verify`.
- Tests: edits, deletes, reorders and inserts are detected; bad signature fails; rotation; sync
  idempotent; no personal data in exports; the anchor workflow parses.

### B2. Review page with two-person confirmation
- `docs/briefs/01-review-page.md` plus: "confirmed fake" needs two different reviewers ("1 of 2");
  any single reviewer can reject; `takedown pack` refuses a non-draft pack until 2 confirmations;
  dismissing needs one reviewer and is ledgered.
- `reviewers(email, pseudonym, role)` with `reviewer` | `lead`; only `lead` adds reviewers. No
  service key in the dashboard.
- Web actions go to private queue tables (`dismissals`, `review_actions`); the hunter's sync applies
  them, writes ledger entries, marks them done.
- `/review`: dynamic, blocked in robots, not in the sitemap, Supabase Auth magic link, full hostname,
  click-through warning before opening a suspect link.
- Tests: signed out sees no data; non-reviewer can't act; same reviewer can't confirm twice; actions
  survive a sync and land in the ledger.

### B3. Privacy metrics and the "what people are checking" board
- `docs/briefs/03-forwarding-board.md` with the 10-or-more rule enforced in sync.
- "Privacy metrics" in `threat-model.md`, measured by `eval/privacy_metrics.py`: fields stored per
  bot check, retention per table, smallest published k, share hidden by the threshold, a
  re-identification test across days.
- The NDPA lawful-basis table.

### B4. Election-week resilience
- Rate limits and duplicate-message tracking in the bot's SQLite (WAL); one replica, documented.
- `SHINEEYE_BOT_MAX_QUEUE`: over the limit, a short text-only "busy" reply, never a silent drop.
- `eval/load_test.py` against our own local process only: p50/p95 and errors at 1, 10, 50 msg/s.
- `docs/runbooks/election-week.md`: review rota (election day every 2 hours, 07:00 to 22:00 WAT),
  the switches (`SHINEEYE_LIVE_FETCH`, `SHINEEYE_BOT_SCAN`, `SHINEEYE_NOTICE`), unexpected
  certificates on official domains (tell iccc@inec.gov.ng, never test the host), a viral fake,
  standing down.
- Checkpoint: Key Vault ledger key, Bicep parameters, migrations, anchor workflow secrets.

## Phase C: new features

### C1. "Spot the fake" trainer
- `shineeye_hunter/trainer/data/lessons.yaml`: 24 fabricated, reviewed items, 6 per audience
  (`voter`, `adhoc_applicant`, `corps_member`, `polling_staff`); scenario, answer, 1 to 2 clues, one
  habit; English and Pidgin first.
- Bot: "quiz" starts a 5-question round (interactive buttons, "1/2" text fallback), feedback,
  score, voice where clips exist; progress per sender hash for 24 hours only; aggregate counts only.
- Web `/learn`: static, client-side, `localStorage` in try/catch, CSP `connect-src 'none'`, age notice.
- `shineeye trainer kit --audience ... --out kit.pdf`.
- `/learn/results` with the 10-or-more rule.
- Tests: items validate; real answers are official; no real non-INEC domain; a full round in
  `--simulate`; only aggregates and the 24-hour row stored; `/learn` makes no requests.

### C2. Signed official list and official-domain watch
- `/registry.json` and `/registry.json.sig` (Ed25519, separate key); CI fails if bundled copies drift;
  `shineeye registry verify URL`.
- `docs/proposals/inec-verify-json.md`: a spec INEC could publish at
  `https://inecnigeria.org/.well-known/inec-official.json`.
- Official-domain watch: record certificates for official domains (name, issuer, first seen), ledger
  `official_cert_seen`, alert reviewers on a new subdomain or a changed issuer. Never resolve or
  connect. Reviewers only, on `/review`.

### C3. Lookalike watchlist, and fewer false alarms
- Freeze `eval/live_fp.csv` (with `SHA256SUMS`) before any code.
- `shineeye_hunter/watchlist.py`: permutations of every official domain; exact matches get a strong,
  explained signal; ported to the extension with parity tests; `shineeye watchlist report` with no
  DNS or WHOIS.
- Precision fixes (dictionary words, other countries' INECs, Nigeria context words), each measured
  on the new set and the old sets.

### C4. Telegram channel
- `shineeye_hunter/bot/telegram.py`: `POST /telegram`, secret header checked in constant time, same
  `Bot`, voice notes (`sendVoice`), trainer and rate limits.
- Chat id hashed with the daily salt; no usernames or message text stored; `/start` gives a privacy
  and age notice.
- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET` from Key Vault; Bicep `enableTelegram` (default
  false); `shineeye bot --set-telegram-webhook URL`. Dashboard button when
  `SHINEEYE_TELEGRAM_USERNAME` is set.
- Tests: fake Telegram API; bad secret 401; forwarded scam gets voice+text; `/quiz` works.

### C5. In-browser link checker `/check`
- Verdict computed in the browser with the extension's scorer and the official list. CSP
  `connect-src 'none'`; a Playwright test that it makes no requests. "No signs found" is not SAFE.

### C6. Honest accuracy page `/accuracy`
- Frozen results, live counts under the 10-or-more rule, live precision with a Wilson interval once
  there are 10 or more reviewed flags, known limits. No hostnames.

## Phase D: polish and hand over

### D1. Judge tour `/tour`
Six steps on fabricated data only, keyboard navigable, captions, no autoplay audio, WCAG 2.2 AA.

### D2. Weekly summary picture
`docs/briefs/02-weekly-summary.md`, only confirmed fakes by name, 10-or-more rule.

### D3. Documentation
README top screen, submission docs, `docs/submission/demo-script.md`, `CHANGELOG.md`, and a
HANDOVER that lets Ekuma work alone until 8 January: one ordered deploy list, a check after each
step, the election-week routine, "if X breaks, do Y" for the five likeliest failures, the submission
text, every command copy-paste ready.

### D4. Final verification
Record in `docs/submission/CHECKLIST.md` with the date and commit SHA: tests, Bicep, demo, eval,
gitleaks, pip-audit, npm audit, ledger verify, a Markdown link check, `--simulate` in every language.
List what could not be verified here.

## 3. Deferred: not today

SMS/USSD (Africa's Talking sandbox), voter Q&A (brief 04), old-photo check (brief 05), an Azure AI
Speech `en-NG` voice, any reverse image search, RDAP/WHOIS by default, anything that sends a user's
content to a new third party.

## 4. Only Ekuma can do these

Listed with steps in `docs/HANDOVER.md`.

1. Rotate the Supabase secret key, update Key Vault, restart the hunter.
2. Generate the ledger and registry signing keys on the laptop, put them in Key Vault with
   `read -rs`, commit only the public keys.
3. Make the repo public after A4 says the history is clean; set the homepage to the Azure dashboard.
4. Create the Telegram bot with @BotFather, put the token and secret in Key Vault, set the webhook.
5. Keep trying the Meta business portfolio and test number.
6. Ask the organisers in writing about passive certificate-log monitoring, optional RDAP, and
   registering `Microsoft.CognitiveServices`; keep the answers in `docs/submission/`.
7. Add reviewer emails in Supabase; pick a second reviewer.
8. Review the waiting flags.
9. Collect the remaining voice clips (written consent only); native-speaker review of Hausa and Efik
   text and the trainer items.
10. Sign `SAFETY_AND_LIMITATIONS.md`.
11. Deploy everything merged today with the ordered list in HANDOVER.
12. Submit on 7 Jan.

## 5. Definition of done
- Every item is merged with green CI, or marked cut here with the reason.
- A judge who opens the README can see it live, try it in a browser and on Telegram in under a
  minute, read how we meet each rule, and verify our evidence chain.
- Nothing public shows an unreviewed address by name, a person's data, or a number below 10.
- Every claim in the docs has a test, a file or a measured number behind it.
