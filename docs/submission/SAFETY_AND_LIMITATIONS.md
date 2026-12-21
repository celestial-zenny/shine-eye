# Safety and limitations

Follows the hackathon's SAFETY_AND_LIMITATIONS template. Team ShineEye, Track 4 (Electoral
Cybersecurity and Resilience). Written 11 December 2026.

Related documents: [threat model](threat-model.md), [model card](MODEL_CARD.md),
[datasheet](DATASHEET.md), [privacy and safety note](privacy-and-safety.md),
[testing evidence](testing.md).

## 1. Compliance checklist

| Requirement | Status | Evidence |
| --- | --- | --- |
| No scanning, probing, exploiting or load-testing of live, institutional or third-party systems | **Met for the demo and all tests.** Official INEC domains are never scanned. `shineeye demo` and the tests run offline on fabricated sites: browser DNS is off, Python sockets are off, and every request is served from local files. | `shineeye_hunter/demo/`, `tests/test_demo.py`, `tests/test_clone_scan.py` |
| | **The deployed tool opens nothing (from 21 Dec 2026).** The bot runs with `SHINEEYE_LIVE_FETCH=0` (Bicep `liveFetch`, default `false`): it never opens a forwarded link, never calls RDAP/WHOIS and fetches no media except WhatsApp's own. It answers from the address score, the text rules, the official list and the saved INEC statements. The scanner and the takedown pack's lookups still exist for a reviewer's laptop, and print a warning unless run with `--live`. | `bot/config.py`, `livefetch.py`, `tests/test_live_fetch.py` |
| Synthetic, public or authorised data only | **Met.** Evaluation sets are synthetic (see the datasheet). Reference screenshots come from INEC's public pages. Recorded voices come only from speakers who agreed in writing. No real scam victim's data is used. | `eval/`, `references/README.md` |
| Evidence can't be quietly changed | Every flag, review, pack and status change is a hash-chained ledger entry; signed checkpoints are published and anchored in git daily | `shineeye_hunter/ledger/`, `.github/workflows/ledger-anchor.yml` | `tests/test_ledger.py` (edits, deletions, reordering, insertions and bad signatures are caught) |
| Non-partisan | **Met.** No persuasion, targeting or profiling. The bot answers only what people send it, and says nothing about parties or candidates. | Code review; `bot/data/` |
| Human oversight | **Met.** No takedown request without a named reviewer's confirmation, and nothing is ever sent automatically. SAFE is given only to links on the official registry. | `takedown/cases.py`, `tests/test_takedown.py` |
| No malware, exploit development, credential harvesting or social engineering of real people | **Met.** The fabricated phishing pages in the demo contain forms but send nothing anywhere, and are served only to our own scanner. | `shineeye_hunter/demo/sites/` |

### Why the hunter is passive

The hunter reads the public Certificate Transparency feed: a list of certificates that certificate
authorities are required to publish. It scores each name in that list as text and saves the ones
scoring 40 or more. It never resolves, connects to or scans any of the addresses it scores, so the
sites themselves can't tell that ShineEye exists. Reading a public log is the same as reading a public
web page; it puts no load on the sites named in it. The hunter's only network connection is to the
certstream server that relays the log, which we run ourselves next to it on Azure.

### Each rule, how we meet it, and how we prove it

| Rule (hackathon or our own red line) | How ShineEye meets it | Enforced in | Proven by |
| --- | --- | --- | --- |
| No scanning, probing or load-testing of live, institutional or third-party systems | The deployed bot opens no link (`SHINEEYE_LIVE_FETCH=0`); the hunter only reads a public log; laptop tools warn unless `--live` | `bot/config.py`, `livefetch.py`, `infra/main.bicep` (`liveFetch`) | `tests/test_live_fetch.py` (no socket opened while handling scam messages), `tests/test_azure.py` |
| Never probe INEC's live systems | Official domains are never scanned; the official list is checked by reading INEC's public pages only | `bot/checker.py`, `data/official_domains.yaml` | `tests/test_official_domains.py`, `tests/test_bot.py` |
| Fabricated examples only | The demo, tests and examples use made-up sites, `.example` names and RFC 5737 addresses; the dashboard's sample picture is a labelled made-up `.example` address | `demo/sites/`, `dashboard/lib/specimen.ts` | `tests/test_demo.py`, `dashboard/lib/specimen.test.ts` |
| A person reviews every flag before it is shown by name | The public dashboard reads masked views: an unconfirmed address shows as `ine•••.org`, its page, screenshot and URL are hidden | `dashboard/supabase/migrations/20261221000000_public_views.sql` | `tests/test_dashboard_schema.py` (anon can't read `domains` or `sites`, the views mask, the views can't be written) |
| A person reviews every flag before it is reported | Two different reviewers must confirm a site before a non-draft takedown pack is built or it is shown as fake; nothing is sent automatically | `takedown/cases.py`, `takedown/pack.py`, `20261221020000_review.sql` | `tests/test_takedown.py` (two-person rule), `tests/test_dashboard_schema.py` (same reviewer can't confirm twice, non-reviewers can't act) |
| No personal data from people who check links | The bot stores daily-salted hashes of senders and verdict counts only; no phone numbers, no message text | `bot/store.py` | `tests/test_bot.py` (privacy tests) |
| Non-partisan | No persuasion, targeting or profiling; nothing about parties or candidates | `bot/data/` | Code review |
| Never overstate accuracy | Frozen evaluation sets, committed before each run; live false alarms reported | `eval/`, `docs/submission/testing.md` | `tests/test_eval.py` |
| Keys never in code | Environment variables and Key Vault only | `bot/config.py`, `infra/main.bicep` | `tests/test_azure.py` |

## 2. Risk register

Likelihood and impact: Low / Medium / High, the team's judgement.

| Risk | Who is harmed | Likelihood | Impact | Mitigation | Residual |
| --- | --- | --- | --- | --- | --- |
| **False positive:** a genuine INEC notice, an anti-scam warning or an everyday message is called SUSPICIOUS or DANGEROUS | People sharing good information; trust in the bot | Medium (2 of 43 benign test messages, 4.7%) | Medium | Reasons are shown with every verdict. Official links are SAFE. Sites need a human before any takedown. | **Medium.** Negation and condemned requests are handled (0 of 21 and 0 of 22 held-out warnings flagged). Warnings that describe a scam are partly handled: 5 of 22 held-out ones are still flagged. |
| **False flag on the public dashboard:** an ordinary website is listed as a suspect address | The site's owner; trust in the dashboard | High (none of the 6 live flags on 18 Dec was a fake) | Medium | Listed as "Flagged (automatic, not reviewed)", addresses are defanged so they can't be clicked, and `shineeye hits dismiss` removes a false alarm at the next sync. Nothing is reported to a registrar without a person confirming it. | **Medium.** Until someone reviews it, a false alarm stays public. Scanning each flag before it is shown is not built yet. |
| **A screenshot is misread or exposes someone:** OCR gets a word or a link wrong (worst on dotted Hausa, Yoruba and Igbo letters in blurry pictures), or a forwarded screenshot shows other people's names or numbers | The person who asks; people shown in the picture | Medium (accuracy not measured; never run against the real service before 21 Dec) | Medium | The picture is read in memory only (4 MB cap), Azure is asked to delete it and its text at once, and nothing about it is logged except a failure reason. The reply says the picture was read and not kept. | **Medium.** No accuracy figure for OCR yet; the first real check is in `docs/HANDOVER.md`. |
| **Real INEC announcement called "not found":** a genuine notice that is very new, came from INEC's social media or a briefing, or was misread from a screenshot gets SUSPICIOUS | People sharing true information; trust in the bot | Medium (not measured on real messages) | Medium | The reply says "It may be fake, or too new for me to know" and points to inecnigeria.org/press. Softer wording ("INEC says ...") gets a note, not a warning. The bot re-reads the press page every 6 hours. | **Medium.** INEC also announces things on social media and at briefings, and those are not read. |
| **False negative:** a scam message or site gets NO_SIGNS or is not flagged | Voters, who may pay or give away BVN/NIN | Medium (4 of 45 test scams; 11 of 12 lookalikes without "inec") | High | NO_SIGNS never says "safe" and points to inecnigeria.org. The page scan catches clones the domain score misses. | **Medium–High** for reworded scams and brand-free domains. |
| **Language bias:** weaker detection or worse replies outside English | Speakers of pcm, ha, yo, ig, ff, efi and unsupported languages | High | Medium | Replies in 7 languages; voice notes for people who read less; English backup for draft languages. | **High** until native speakers review the rules and test messages. Yoruba recall was 71% on a tiny sample. |
| **Privacy breach or re-identification** of people who check links | Bot users | Low | High | No phone numbers, text or URLs stored. Keyed 64-bit sender hash. Bot data never published. | **Low–Medium.** Hashed senders are kept indefinitely with one salt (linkable across days). Meta processes WhatsApp content. Scanning a tokenised link tells the scammer someone opened it. |
| **Misuse:** the scanner pointed at systems it should not touch, or packs used to harass | Third-party sites, INEC, reviewers | Low | Medium | Official domains refused. Private addresses refused before a scan. Packs need human confirmation. | **Low–Medium:** an egress guard now stops redirects and sub-resources reaching private addresses (SSRF fixed 11 Dec, tested). Reviewer names still appear in public pack PDFs. |
| **Adversarial manipulation:** scammers avoid keywords, show the scanner a clean page (cloaking), or use names without "inec" | Voters | High | High | Several independent signals (domain, page look, wording, form fields, text). Kit fingerprints group operators. | **High.** Simple rules are easy to study and avoid; they are published. |
| **Over-reliance:** people treat NO_SIGNS as "safe", or partners treat flags as proof | Voters; accused site owners | Medium | High | Every reply says the check is automatic and can make mistakes. NO_SIGNS wording says we cannot confirm. Evidence packs are reviewed by people. | **Medium.** Wording helps, but cannot guarantee how people read it. |
| **Availability** during peak election days | Voters | Medium | Medium | Per-sender rate limit, bounded scans, background replies. Domain-only fallback when scanning fails. | **Medium:** one replica only (in-memory limits). |

## 3. Privacy and data protection

- **Data minimisation:** the bot keeps no phone numbers, message text or URLs. It keeps daily verdict
  counts, a keyed hash of the sender per day, an optional language choice by that hash, and a 6-hour
  scan cache keyed by URL hash.
- **Purpose limitation:** bot data is never read by the sync or published.
- **Third parties:** Meta (WhatsApp Cloud API) processes every message. Supabase (London) and Vercel
  host only website evidence. Azure hosts the bot, the hunter and the dashboard. No message goes to an outside AI
  service.
- **Nigeria Data Protection Act 2023:** we believe the bot processes personal data (phone numbers)
  only in transit, with nothing personal stored. We have **not** had a legal review. The
  hackathon's legal/data-protection mentor clinic has not been booked yet (we asked the organisers how).
- **Retention:** hashed sender IDs are kept for 30 days, then replaced by a plain daily count; a picked
  reply language is forgotten 90 days after it was last used. Both periods are settings.
- Details and measured privacy metrics: [threat-model.md](threat-model.md) section 5.

## 4. Known limitations

- **Accuracy is measured only on synthetic data** written by the team. There are no figures on real
  scam messages or real phishing sites.
- **The clone detector's thresholds are not calibrated.** Visual similarity cut-offs are guesses.
- **The text rules understand negation and "anybody who... is a scammer" warnings, but miss rewording.** They still flag some warnings that describe a scam without calling it fake (5 of 22 held out) and miss scams worded outside the phrase lists, especially in Yoruba, Igbo and Hausa.
- **Brand-free lookalike domains are mostly missed** by the domain score.
- **Non-English rules, replies and test messages are AI-assisted drafts.** Only two Hausa phrases are
  confirmed by a native speaker. The recorded Hausa and Efik/Ibibio reply sentences were read aloud by
  native speakers as written, with no errors flagged, but not formally reviewed. Fulfulde and Efik/Ibibio are rough. Tiv and Kanuri are missing.
- **The bot has never run on a live WhatsApp number.** It is tested on simulated Meta webhooks.
- **Takedown contacts are unverified,** and live RDAP/WHOIS lookups have not been tested.
- **Single instance:** rate limits and duplicate detection are in memory.
- **The official links registry is our own** (INEC publishes none). `inec.gov.ng` could not be confirmed and was dropped from it on 11 Dec 2026.
- **WhatsApp is not connected on Azure.** The bot is deployed there, but we have no Meta number yet, so it
  answers no real messages.
- **No outside security or legal review.**

## 5. Conditions for further testing

Before any pilot with real users, all of these must hold:

1. **Scan isolation:** page scans run in a container without the bot's secrets. (SSRF hardening, the
   egress guard that refuses private addresses for every browser connection, is done.)
2. **Native-speaker review** of every non-English phrase list, reply template and test message, with
   `english_backup` switched off only after that review.
3. **Evaluation on approved real data:** reported scam messages and phishing domains, obtained with
   permission (for example from INEC or civil-society scam alerts). Frozen before running, and
   reported with confidence intervals as in `eval/`.
4. **Calibration of the clone detector** on real clones and unrelated sites.
5. **Retention limits** on hashed sender data, and role names instead of personal names in public packs.
6. **Legal and data-protection review** under the NDPA 2023, and a clear privacy notice in the bot's
   first reply.
7. **A live test on a Meta test number,** with rate limits and failure modes observed.
8. **Agreement with INEC** on the official links registry and on how takedown requests reach them.
9. **A takedown process with verified contacts,** and a named reviewer rota.

## 6. Statement

This prototype was built for the #AI4Elections Hackathon 2026. It is **not approved for operational
electoral deployment**. It must not be used to make or automate decisions about websites, messages
or people during an election without the conditions in section 5 being met, and without the agreement
of the Independent National Electoral Commission.

Team representative: ______________________ (Ekuma Kelechi Azubuike, team lead)

Date: ______________________
