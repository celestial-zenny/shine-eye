# Testing evidence

All numbers below come from real runs on 10 December 2026, on the repository's `main` branch (commit
`2f1561b`). Nothing here is estimated.

## Automated tests (GitHub Actions, every push and pull request)

| Suite | Result |
| --- | --- |
| Python tests (Python 3.11, 3.12 and 3.13) | **683 passed**, 0 failed, 29 skipped on 22 Dec (skipped: tests that need tools not installed here, such as ffmpeg or the CLIP model; CI runs them on 3.11 to 3.13) |
| Domain self-test (`shineeye-hunter --test`) | **22/22**: 12 known fakes flagged, 10 real or benign domains not flagged |
| Dashboard unit tests (Node) | **48 passed** |
| Dashboard type check and production build | passed |
| Azure infrastructure (`az bicep build`) | compiles |
| Docker image smoke test | builds; hunter self-test, translation check, ffmpeg and a Chromium launch work; runs as a non-root user; bot answers `/health` |
| Secret scanning (gitleaks, full history) | passed; also `pip-audit` and `npm audit`, every pull request |

The tests run offline against local test pages and synthetic data. They cover:
- **Domain scoring:** every self-test case, including homoglyphs and Unicode lookalikes.
- **Page scanning:** real headless-browser scans of local fake INEC pages, and proof that the scanner
  never lets a page's form submission or tracking request leave the browser.
- **Campaign grouping:** three pages from one kit are grouped, an unrelated kit is not, and values copied
  from INEC are ignored.
- **The WhatsApp bot:** signature checks, duplicate deliveries, every scam rule in all five main
  languages, language detection, voice notes, and a check that **neither the database nor the logs ever
  contain a phone number or message text**.
- **Takedown packs:** the review gate, the refusal of official domains, and that registrant personal data
  never appears.
- **Dashboard sync:** what is published, URL cleaning, and that nothing about bot users leaves the
  machine.
- **The Azure container startup script and infrastructure rules.**

## Measured accuracy on synthetic test sets (11 December 2026)

Two labelled test sets were written and committed **before** the first run, and the rules were not
changed afterwards. Method, data and every error: [`eval/README.md`](../../eval/README.md),
[`eval/results.md`](../../eval/results.md), [datasheet](DATASHEET.md).

| Detector | Test set | Precision (95% CI) | Recall (95% CI) | False alarms | Naive baseline ("contains inec") |
| --- | --- | --- | --- | --- | --- |
| Domain score (flag at 40) | 319 domains: 245 generated lookalikes, 5 INEC, 69 real benign | 100% (98–100); 98.7% before C3 | 94.3% (91–97) | 0 of 74 (3 of 74 before C3; this set was not held out for C3) | precision 91.4%, recall 78.4%, 24.3% false alarms |
| Domain score, held out for C3 | 57 domains (`live_fp.csv`): 30 lookalikes, 27 benign | 100% (88–100); 67.5% before C3 | 90.0% (74–97) | 0 of 27 (13 of 27 before C3) | precision 52.8%, recall 93.3%, 92.6% false alarms |
| WhatsApp verdict, page scan off | 88 messages in en, pcm, ha, yo, ig | 95.3% (85–99) | 91.1% (79–96) | 2 of 43 (4.7%) | precision 69.2%, recall 80.0%, 37.2% false alarms |

What these numbers hide:
- **Lookalikes without "inec" are mostly missed: 1 of 12.** The domain score needs the brand name.
- **The two remaining false alarms are "pay you back" messages** (SUSPICIOUS). The first run had 5 of
  43; negation, condemned-request and described-scam handling (each added after it and measured on its
  own held-out set) brought that to 2. Both anti-scam warnings in this set prompted those changes, so
  it no longer tests them.
- **Negation set:** 38 held-out rows frozen before the negation code. The old rules flagged 4 of 21
  warnings; the new rules flagged 1 of 21 on first run and 0 of 21 after one fix made after seeing
  that run (a comma inside "N50,000" was read as a clause break). 3 of 17 scams that use negation
  words were missed (Yoruba/Igbo phrase gaps, not negation errors).
- **Condemnation set:** 40 held-out rows frozen before the code ("anybody who asks you to pay is a
  scammer" in five languages, plus scams using the same words). Warnings flagged went from 11 of 22 to
  0 of 22 on the first and only run; scams missed from 7 of 18 to 5 of 18, and no scam caught before
  was lost. The 5 misses are phrase gaps, mostly Hausa/Yoruba/Igbo.
- **Described-scam set:** 38 held-out rows frozen before the code (warnings like "a fake INEC page is
  asking voters to enter their BVN", plus scams wrapped in the same words). Warnings flagged went from
  11 of 22 to 5 of 22. The first run lost one scam ("ignore fake messages asking you to pay N3,000;
  ... send it to our agent now"); a guard added after seeing that result (a message pointing to "our
  agent" is never a description) brought losses to 0. Scams missed stay at 5 of 16 (phrase gaps).
- **Four scams got NO_SIGNS:** short Yoruba and Igbo "pay our agent" messages with no link, and an
  English one with a brand-free link.
- **The sets are synthetic and written by the same team.** Non-English messages are unreviewed AI
  drafts, 14 to 16 per language. Treat the per-language figures as a smoke test.
- **Clone detection is not measured** (page scanning was off).

## First live run on Azure (18 December 2026)

The test sets above are three-quarters lookalikes. The live certificate feed is the opposite: almost
every new address is an ordinary website. So the real question is how many flags turn out to be fakes.

In its first afternoon on Azure the hunter flagged **6 addresses** between 13:04 and 14:32 UTC.
**None was a fake INEC site.** A team member dismissed 5 as false alarms and 1 is still to be checked:

| Address | Score | Why it was flagged | Review |
| --- | --- | --- | --- |
| `ftp[.]portál-inicio-lóginmx[.]com` | 45 | Spanish *inicio* is one letter from *inec*; accented letters; "portal" | Not INEC: a Spanish-language login page, judged from the name |
| `www[.]ineckwara[.]org` | 40 | Contains *inec* | Not a fake: opened by a team member, an expired domain on a parking page with no INEC content |
| a personal birthday page on a free host (address withheld) | 50 | the name contains *nectarine*, which contains *nec*; free hosting | Not INEC: a birthday page, judged from the name |
| `inecnacional[.]org` | 40 | Contains *inec* | **Not yet reviewed.** Probably a Latin American statistics office (several are called INEC) |
| `linecycle[.]site` | 50 | *linecycle* contains *inec*; .site ending | Not INEC, judged from the name |
| `newsletter[.]inec[.]cat` | 40 | Contains *inec* | Not INEC: a Catalan (.cat) site, judged from the name |

- **Precision on the live feed so far: 0 of 6.** Six flags are far too few for a rate, but the
  direction is clear. A 4% false-alarm rate on the test set becomes a stream of false flags when it
  applies to over a million ordinary addresses a day, and real fakes are rare.
- **Volume:** the hunter counted 1,692,207 new addresses on 18 December up to 14:38 UTC. Counting
  started only when that version was deployed, part-way through the window above, so the two numbers
  can't be divided into a per-address rate.
- **What it means:** every flag is a lead for a person to check, never a verdict. The dashboard says
  "Flagged (automatic, not reviewed)", and `shineeye hits dismiss` takes a false alarm off it. The
  scorer was not changed to dodge these six; that would be tuning against the data we report.
- **What would help:** a page scan of each flag before it is shown (a parked or unrelated page drops
  out), and fewer points for *inec* inside a longer ordinary word (*nectarine*, *linecycle*). Neither
  is built or measured yet.

## Official domains (21 December 2026)

The official list moved to one file, `shineeye_hunter/data/official_domains.yaml`, and gained
`pres.inecnigeria.org` (SAFE), `inecnews.com` and `inec.gov.ng` (never flagged, "No signs found").
`python eval/run_eval.py` after the change: every number above is unchanged (domain precision 98.7%,
recall 94.3%; message precision 95.3%, recall 91.1%). `tests/test_official_domains.py` covers each
domain with `--simulate`-equivalent checks, two lookalikes of the INECPRES host, and drift between
the YAML, the scorer, the bot and the extension.

## Offline end-to-end demo

`shineeye demo` runs the whole pipeline in about 20 seconds with **no network**: 22 synthetic
certificate domains, 8 flagged (9 before the C3 precision fixes), 5 fabricated sites scanned (all risk 70+), 1 three-site campaign found,
5 bot replies (3 DANGEROUS, 1 SAFE official link, 1 NO_SIGNS), and 2 evidence packs after a human
confirmation (the 3 unreviewed sites are refused). `tests/test_demo.py` runs it in CI and fails if any
browser request is passed through to the network.

## Voice notes

| Language | Recorded clips | Result |
| --- | --- | --- |
| English | 25/25 | Every reply plays as a recorded voice note (checked: 24 s reply) |
| Hausa | 25/25 | Every reply plays as a recorded voice note (checked: 26 s and 33 s replies) |
| Efik/Ibibio | 9/25 | Tips and footer not recorded yet, so replies are text only |
| Igala | 21/25 | Voice note in Igala, text in English (no written Igala yet). Most dangerous and suspicious replies play recorded (checked: a 45 s dangerous reply); safe and "no signs" replies, and replies giving the fake-portal or forward-to-groups reason, are text only until those 4 clips are recorded |
| Pidgin, Yoruba, Igbo | 0/25 | Machine voice (Meta MMS), not yet reviewed by native speakers |

The English, Hausa and Efik/Ibibio voice notes were recorded by native speakers, who read the drafted
sentences as written, with natural delivery. They didn't flag any errors, but this was not a formal
review of the wording or the scam keywords. The Igala voice notes were recorded by a native speaker who doesn't write Igala: they translated the English script aloud while recording. There is no written Igala yet, so Igala replies come as an Igala voice note with English text, and nobody else has checked the spoken translations.

A native Hausa speaker reviewed two Hausa scam phrases ("ku tura", "ku biya"), and they were added to
the rules. The test message "Ku tura BVN da NIN dinku…" now scores 85 (DANGEROUS) instead of 45.

## Honest limitations

- **No accuracy figures on real-world fakes yet.** The figures above are on synthetic sets, and the
  22-case self-test uses known patterns, not a measured sample of live phishing sites. We did not run
  historical fake INEC sites through the full pipeline before submission: most reported fakes are
  already offline, and we found no approved, archived set we could use. Real-world accuracy is
  therefore unknown.
- **Thresholds are first guesses.** The image-similarity thresholds (0.78 "unrelated", 0.95 "same page")
  and the scam-rule points were tuned on test examples, not measured on approved real scam messages.
- **Translations are first drafts.** The Pidgin, Hausa, Yoruba, Igbo, Fulfulde and Efik/Ibibio reply
  texts and keywords still need full native-speaker review; only two Hausa phrases are confirmed so far.
  The Hausa and Efik/Ibibio reply sentences that were recorded were read aloud by native speakers as
  written, without changes, but that was not a formal review.
- **Some fakes need a hardcoded list.** A fake with no INEC wording at all (for example `gvly.xyz`) is
  only caught because it is on a known-bad list; page similarity should catch these on its own.
- **The bot has not been tested on a live WhatsApp number yet.** We could not get a Meta WhatsApp
  test number before submission: the team has no registered business, and getting one through a
  friend's developer account was still in progress. So the bot has never answered a real WhatsApp
  message. Everything up to the Meta API call is tested with simulated, signed webhook payloads, and
  sending replies is tested against a mock of Meta's API.
- **Lookups are untested live.** Registration and hosting lookups for takedown packs are tested on
  synthetic records only, and the registrar and host contacts are not yet verified.
- **One worker only.** The bot's rate limits are kept in memory, so it runs as a single instance.
- **The official links registry is our own list.** INEC publishes no registry. Three domains were
  confirmed by finding them linked from INEC's homepage on 27 November 2026; `inec.gov.ng` was not
  found there, so it was dropped from the registry on 11 December 2026.
