# Evaluation

An offline evaluation of ShineEye's two first-line detectors on labelled **synthetic** data:

- the hunter's **domain score** (flags new certificate domains that impersonate INEC), and
- the WhatsApp bot's **message verdict** (scam text plus link domain scores, page scanning off).

Results: [`results.md`](results.md) (readable) and [`results.json`](results.json) (every number,
every miss, every false alarm). The dataset is described in
[`../docs/submission/DATASHEET.md`](../docs/submission/DATASHEET.md).

```bash
python eval/run_eval.py
```

It needs only the base Python dependencies: no network, no browser and no model download.

## How the sets were made, and why you can trust them a little

1. `build_domain_set.py` and `build_message_set.py` wrote `domains.csv` (319 rows) and
   `messages.csv` (88 rows). They were **committed on their own (commit `00095e2`) before the
   evaluation was run once**. The commit history shows the test sets came first.
2. The scoring rules were **not changed after seeing the results**. Every miss and false alarm
   below is reported as it came out.
3. `SHA256SUMS` pins both files, and `tests/test_eval.py` checks that the builders still
   reproduce them byte for byte (fixed seed 20261211).

## Headline (2026-12-11)

| Detector | n | Precision (95% CI) | Recall (95% CI) | False alarm rate | Naive baseline ("contains inec") |
|---|---|---|---|---|---|
| Domain score ≥ 40 | 319 | 98.7% (96–100) | 94.3% (91–97) | 3 of 74 (4.1%) | precision 91.4%, recall 78.4%, false alarm rate 24.3% |
| Bot verdict (scan off) | 88 | 89.1% (77–95) | 91.1% (79–96) | 5 of 43 (11.6%) | precision 69.2%, recall 80.0%, false alarm rate 37.2% |

None of INEC's five official domains was flagged.

## What the numbers do *not* show (read this before quoting them)

- **These are synthetic sets built by the same team that wrote the rules.** The generated
  typosquats (omission, swap, homoglyph...) are exactly the patterns an edit-distance scorer
  is built to catch, so a high recall on them is expected. Treat the results as "the rules do what
  they claim on textbook cases", not as accuracy on real phishing.
- **Lookalikes without the word "inec" are mostly missed: 1 of 12.** Examples:
  `pvc-collection-ng.com` and `voters-card-verify.com`. The domain score depends on the brand name.
  Only the page scan (clone detection, not measured here) can catch these.
- **Other countries' agencies called INEC** (`inec.cr` in Costa Rica, `inec.gob.pa` in Panama) are
  flagged at exactly 40. A human reviewer would dismiss them, but a reviewer would see them.
- **Anti-scam warnings can be called DANGEROUS.** "INEC no dey collect money for PVC. Anybody wey
  tell you to pay or send BVN na scammer" scored 60: the rules count the scam words without seeing
  the negation. This is the worst false alarm because it discourages people from sharing warnings.
- **Paying a friend back looks like a payment scam.** "Send me your account number, I want to pay
  back the N5,000" is SUSPICIOUS in English and Pidgin.
- **Scams with no link and few keywords slip through.** In Yoruba and Igbo, a "send N4,000 to our
  agent for a new card" message got NO_SIGNS. The English "Electoral Commission... linked BVN"
  message with a no-brand link also got NO_SIGNS.
- **Non-English messages were drafted with AI help and not checked by native speakers.** The
  per-language rows have 14 to 16 messages each. Their confidence intervals are 30 to 60 points
  wide, so they are a smoke test only.
- The message author knew the rule *categories* (payment, personal data, chain sharing...) from
  the project notes, though not the phrase lists. That can bias the set towards what the rules look for.
- **8 of the 319 domains overlap with the unit tests or the scorer's lists** (2 fakes:
  `lnecnigeria.org`, `inecnigeria.com`; 6 benign, such as `google.com` and the free hosts
  `vercel.app`, `netlify.app` and `blogspot.com`). No message overlaps.
- **Page scanning was off**, so clone detection, the logo/form checks and the visual similarity
  thresholds are not measured here. They still need calibrating against real clones (see `CLAUDE.md`).

## Next step for a real measurement

Collect approved, real scam messages and reported phishing domains, for example from INEC's or
civil-society scam alerts, with permission. Freeze them the same way, then run the same script.
Native-speaker review of the pcm/ha/yo/ig rows comes before quoting any per-language figure.
