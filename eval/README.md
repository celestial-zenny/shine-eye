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
3. `SHA256SUMS` pins the files, and `tests/test_eval.py` checks that the builders still
   reproduce them byte for byte (fixed seed 20261211).

## Headline (2026-12-11, rerun after the negation and condemnation changes)

| Detector | n | Precision (95% CI) | Recall (95% CI) | False alarm rate | Naive baseline ("contains inec") |
|---|---|---|---|---|---|
| Domain score ≥ 40 | 319 | 98.7% (96–100) | 94.3% (91–97) | 3 of 74 (4.1%) | precision 91.4%, recall 78.4%, false alarm rate 24.3% |
| Bot verdict (scan off) | 88 | 93.2% (82–98) | 91.1% (79–96) | 3 of 43 (7.0%) | precision 69.2%, recall 80.0%, false alarm rate 37.2% |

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
- **Anti-scam warnings can still be called DANGEROUS.** "Scam alert! People are sharing a fake INEC
  recruitment link asking for a form fee" (m021) quotes the scam's own words, and nothing says the
  request is condemned. This is the worst kind of false alarm because it discourages people from
  sharing warnings. The first run (before negation handling) had 5 of 43 false alarms, precision
  89.1%; after negation 4 of 43; after condemned-request handling 3 of 43 (see below).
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

## Negation set (added 2026-12-11)

`build_negation_set.py` writes `negation.csv`: 38 rows. 21 are anti-scam warnings that must not
be flagged ("Never send your BVN to anyone", "INEC no dey ask anybody to pay for PVC", "Babu
tallafi..."). 17 are scams that use negation words themselves ("Don't miss out!", "No need to
queue, just send your BVN", "This is not a scam"). It was **committed on its own (commit
`62e3c18`) before any negation code was written**, and is pinned in `SHA256SUMS`.

| Run | Warnings flagged | Scams missed |
|---|---|---|
| Old rules (3-word negation, payment and personal data only) | 4 of 21 | 3 of 17 |
| New clause-scoped negation, first run | 1 of 21 | 3 of 17 |
| After one fix made **after seeing** the first run | 0 of 21 | 3 of 17 |

Disclosure: the first run flagged "There is no N50,000 voter grant" because the comma inside
"N50,000" was read as a clause break. Commas and full stops between digits now count as part of a
number. That fix was made after seeing a held-out result, so the 0 of 21 is not a clean held-out
figure; the 1 of 21 is.

The 3 missed scams are Yoruba and Igbo "pay our agent" messages whose wording is not in the phrase
lists at all; they are phrase gaps, not negation errors, and were deliberately not patched against
this set. Non-English rows are unreviewed AI drafts. No scam was lost to the new negation.

### Effect on the main message set

`messages.csv` was frozen before the negation work, but it is no longer held out for it: its
false alarms were known when the negation code was written. With the change it went from 5 to 4
false alarms of 43 (precision 89.1% to 91.1%, recall unchanged at 91.1%). Read it carefully:

- **Both anti-scam warnings in it were still flagged** by the negation change alone. m039 ("Anybody wey tell you to pay or send
  BVN na scammer") condemns the request *after* it, and the negation only looks backwards. m021
  ("a fake INEC recruitment link asking for a form fee") quotes the scam's own words.
- The false alarm that cleared is m029, a genuine INEC notice ("PVCs not collected before the
  deadline..."): "not" now falls inside the window before "deadline". That is partly luck: the
  "not" negates "collected", not the deadline.

## Condemnation set (added 2026-12-11)

The negation change only looks backwards from a match, so a warning that condemns a request
*after* it ("Anybody wey tell you to pay or send BVN na scammer") stayed DANGEROUS.
`build_condemnation_set.py` writes `condemnation.csv`: 40 rows. 22 warnings report a request only
to condemn it, in en, pcm, ha, yo and ig. 18 scams use the same words to slip through: "Beware of
scammers! Pay...", "...no be scam", "ba damfara ba ne", "Anyone who calls this a scam is jealous",
and threats like "Anybody who doesn't send their BVN by Friday will lose their PVC". It was
**committed on its own (commit `289bda1`) before the code was written**. No change was made after
seeing the result.

The change: a negatable match is ignored when, in the same sentence, an opener comes before it
("anybody who", "whoever", "if someone", "anybody wey", "duk wanda", "enikeni ti", "onye obula") and a
condemning predicate after it ("is a scammer", "na scammer", "dan damfara ne", "onijibiti ni", "bu onye
aghugho"). A negation right after an opener ("anybody who doesn't send...") now counts as a condition,
not advice.

| Run | Warnings flagged | Scams missed |
|---|---|---|
| Rules before this change | 11 of 22 | 7 of 18 |
| With the change, first and only run | 0 of 22 | 5 of 18 |

No scam that the old rules caught was lost; two threats ("anybody who doesn't / wey never send BVN")
are now caught. The 5 misses were all missed before: Hausa, Yoruba and Igbo wording the phrase lists
do not have ("ya biya Naira", "san N2,000", "kwụrụ N2,000", "fi BVN... ranse"), and "Anyone who
sends N2,000 today gets their PVC tomorrow", where "sends N2,000" is not a listed payment phrase.
They were not patched against this set. Non-English rows are unreviewed AI drafts, and the English
rows were written by the developer who also wrote the opener and condemnation lists, the same day.

Effect on `messages.csv` (not held out for this change; m039 prompted it): false alarms 4 → 3 of
43, precision 91.1% → 93.2%, recall unchanged. m039 is no longer flagged. Negation set unchanged.

Known gaps: a scam that condemns refusal ("Anyone who refuses to pay N2,000 is a saboteur") is not
fooled because "saboteur" is not a listed predicate, but a scam written as "Anyone who doesn't pay
is a fraud. Pay N2,000 now" relies on its second sentence to be caught. A warning with no opener
("Paying anyone for your voter card is a scam") or that quotes the scam (m021) is still handled only
by luck or not at all.

## Next step for a real measurement

Collect approved, real scam messages and reported phishing domains, for example from INEC's or
civil-society scam alerts, with permission. Freeze them the same way, then run the same script.
Native-speaker review of the pcm/ha/yo/ig rows comes before quoting any per-language figure.
