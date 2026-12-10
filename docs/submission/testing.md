# Testing evidence

All numbers below come from real runs on 10 December 2026, on the repository's `main` branch (commit
`2f1561b`). Nothing here is estimated.

## Automated tests (GitHub Actions, every push and pull request)

| Suite | Result |
| --- | --- |
| Python tests (Python 3.11, 3.12 and 3.13) | **344 passed**, 0 failed, 0 skipped (3.12 run) |
| Domain self-test (`shineeye-hunter --test`) | **22/22**: 12 known fakes flagged, 10 real or benign domains not flagged |
| Dashboard unit tests (Node) | **6 passed** |
| Dashboard type check and production build | passed |
| Azure infrastructure (`az bicep build`) | compiles |
| Docker image smoke test | builds; hunter self-test, translation check, ffmpeg and a Chromium launch work; runs as a non-root user; bot answers `/health` |
| Secret scanning (GitGuardian) | passed |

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

## Voice notes

| Language | Recorded clips | Result |
| --- | --- | --- |
| English | 25/25 | Every reply plays as a recorded voice note (checked: 24 s reply) |
| Hausa | 25/25 | Every reply plays as a recorded voice note (checked: 26 s and 33 s replies) |
| Efik/Ibibio | 9/25 | Tips and footer not recorded yet, so replies are text only |
| Pidgin, Yoruba, Igbo | 0/25 | Machine voice (Meta MMS), not yet reviewed by native speakers |

A native Hausa speaker reviewed two Hausa scam phrases ("ku tura", "ku biya"), and they were added to
the rules. The test message "Ku tura BVN da NIN dinku…" now scores 85 (DANGEROUS) instead of 45.

## Honest limitations

- **No accuracy figures on real-world fakes yet.** The 22-case self-test uses known patterns, not a
  measured sample of live phishing sites. **TO FILL:** results of running historical fake INEC sites
  through the full pipeline, if completed before submission.
- **Thresholds are first guesses.** The image-similarity thresholds (0.78 "unrelated", 0.95 "same page")
  and the scam-rule points were tuned on test examples, not measured on approved real scam messages.
- **Translations are first drafts.** The Pidgin, Hausa, Yoruba, Igbo, Fulfulde and Efik/Ibibio reply
  texts and keywords still need full native-speaker review; only two Hausa phrases are confirmed so far.
- **Some fakes need a hardcoded list.** A fake with no INEC wording at all (for example `gvly.xyz`) is
  only caught because it is on a known-bad list; page similarity should catch these on its own.
- **The bot has not been tested on a live WhatsApp number yet.** It is tested against simulated Meta
  webhook payloads. **TO FILL** after the live test.
- **Lookups are untested live.** Registration and hosting lookups for takedown packs are tested on
  synthetic records only, and the registrar and host contacts are not yet verified.
- **One worker only.** The bot's rate limits are kept in memory, so it runs as a single instance.
- **The official links registry is our own list.** INEC publishes no registry. Three domains were
  confirmed by finding them linked from INEC's homepage on 27 November 2026; `inec.gov.ng` was not
  found there.
