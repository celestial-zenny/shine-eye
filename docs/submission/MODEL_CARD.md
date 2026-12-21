# Model card: ShineEye detectors

Follows the hackathon's MODEL_CARD template. ShineEye is not one trained model. It is four
detectors, three of them hand-written rules and one a pretrained image model used without training.
This card covers all four, because together they make every verdict.

| | |
| --- | --- |
| System | ShineEye 0.x (`shineeye_hunter` package), repository `celestial-zenny/shine-eye` |
| Card date | 11 December 2026 |
| Owner | Team ShineEye (Ekuma Kelechi Azubuike, developer and contact) |
| Licence | Code: see repository. MMS voices: CC-BY-NC 4.0 (non-commercial use only) |

## 1. Summary

ShineEye flags websites and WhatsApp messages that impersonate Nigeria's Independent National
Electoral Commission (INEC). It gives each a score with readable reasons, and a person makes every
final decision.

| Detector | Type | Input | Output |
| --- | --- | --- | --- |
| Domain scorer (`scorer.py`) | Hand-written rules: brand match, homoglyphs, edit distance to official domains, election keywords, suspicious TLDs and free hosts | A domain name | 0–100; flagged at 40+ |
| Clone detector (`clone/`) | Up to 50 points from visual similarity with a **pretrained OpenCLIP ViT-B-32** image embedding (no fine-tuning), plus rules for INEC wording (30), an INEC-labelled logo or favicon (20) and fields asking for NIN, BVN, card details, PIN or password (15) | A screenshot and the page's DOM | clone_score 0–100, combined with the domain score into a risk score |
| Message classifier (`bot/classifier.py`) | Weighted phrase rules in en, pcm, ha, yo, ig (plus draft ff, efi): payment 40, personal data 40, chain sharing 30, cash reward 25, unofficial link 25, fake portal 20, urgency 15 | Message text | 30+ SUSPICIOUS, 60+ DANGEROUS |
| Bot verdict (`bot/checker.py`) | The worst of the link and text levels. SAFE only for links on the official registry | Message with up to 3 links | SAFE, NO_SIGNS, SUSPICIOUS, DANGEROUS, with up to 2 reasons |

Voice replies use recorded native-speaker clips first, then Meta's MMS text-to-speech (pretrained,
run locally). Speech generation does not affect any verdict, so this card does not evaluate it.

## 2. Intended use

**Intended:**
- Voters forward a link or message to the WhatsApp bot and get a quick, explained warning in their
  language.
- The team, and later INEC or civil-society partners, use the hunter's flags and clone scans to find
  impersonation sites early, confirm them by hand and file takedown requests with evidence.
- Journalists and fact-checkers read the public dashboard of confirmed fakes.

**Out of scope, must not be used for:**
- Any automatic action against a site or a person: takedowns, blocking or reporting without human
  confirmation.
- Judging whether a website is *safe*. NO_SIGNS means "nothing found", not "safe".
- Checking content that is not about INEC or elections. The rules know nothing else.
- Profiling, targeting or persuading voters, or anything partisan.
- Probing, scanning or testing INEC's own systems. Official domains are never scanned.
- Operational use during an election before the conditions in
  [SAFETY_AND_LIMITATIONS.md](SAFETY_AND_LIMITATIONS.md) section 5 are met.

## 3. Training and data

- **No model was trained or fine-tuned by the team.** The rules were written by hand from public INEC
  pages, public scam warnings and invented examples.
- **OpenCLIP ViT-B-32** (pretrained weights, downloaded at first use) turns screenshots into vectors.
  Its training data is the model publisher's; we did not inspect it. Reference images are screenshots of
  three public INEC pages (`references/`: home page, CVR portal, IReV), taken by reading public pages
  only.
- **Rule points and thresholds were tuned on the unit-test examples** (`tests/`). That is the training
  set in practice, and it is small.
- Phrase lists outside English are AI-assisted drafts. A native speaker has confirmed only two Hausa
  phrases. The English, Hausa and Efik/Ibibio voice notes were recorded by native speakers, who read the
  drafted sentences as written, with natural delivery. They didn't flag any errors, but this was not a
  formal review of the wording or the scam keywords. The Igala voice notes were translated aloud
  from the English script by a native speaker who doesn't write Igala, so Igala replies are an Igala
  voice note with English text, and the spoken translations are unchecked.

## 4. Evaluation

Full method and every error: [`eval/README.md`](../../eval/README.md),
[`eval/results.md`](../../eval/results.md). Data: [DATASHEET.md](DATASHEET.md).

**Test-set construction.** Two synthetic sets were written and committed (commit `00095e2`) **before**
the evaluation was first run. The rules were not changed after seeing the results.
- 319 domains: 245 generated INEC lookalikes (11 typosquat families applied to INEC's real domain
  names with a fixed seed, plus brand-and-keyword, free hosting, subdomain abuse, and 12 lookalikes
  without "inec"), 5 genuine INEC domains and 69 real benign domains.
- 88 invented WhatsApp-style messages (45 scam, 43 benign) in en, pcm, ha, yo, ig.

**Leakage checks.** The message author did not open the phrase lists while writing. They did know
the rule categories from the project notes, which may bias the set towards them. The domain
permutations are mechanical, not chosen by hand, but they are exactly what an edit-distance scorer
is built to catch. No test message appears in the unit tests or the phrase lists. **8 of the 319
test domains do appear in the unit tests or the scorer's own lists**: 2 fakes (`lnecnigeria.org`,
`inecnigeria.com`) and 6 benign (`google.com`, `x.com`, `nigeria.gov.ng`, and the free hosts
`vercel.app`, `netlify.app`, `blogspot.com`). They were kept so the frozen set stays unchanged; removing
them changes no headline figure by more than 1 point.

**Results (95% Wilson confidence intervals in brackets):**

| Slice | n | Precision | Recall | F1 | Notes |
| --- | --- | --- | --- | --- | --- |
| Domains, all | 319 | 100% (98–100) | 94.3% (91–97) | 97.1% | 0 false alarms of 74 negatives since C3 (was 3: `inec.cr`, `www.inec.cr`, `inec.gob.pa`; 98.7% precision). This set is not held out for the C3 fixes |
| Domains, held out for C3 (`live_fp.csv`) | 57 | 100% (88–100) | 90.0% (74–97) | 94.7% | 0 false alarms of 27 (was 13 of 27, precision 67.5%); same person wrote the set and the fixes |
| Domains, typosquat families | 165 fakes | – | 100% | – | `inencigeria.org` now caught by the watchlist (same families as the set, so not independent) |
| Domains, brand + keyword | 45 fakes | – | 93.3% | – | `verifyinec.org.ng`, `verifyinecng.site` missed, and since C3 `portalinecng.online` ("portal-ine-c" holds the word "line") |
| Domains, free hosting and subdomain abuse | 23 fakes | – | 100% | – | |
| Domains, **no "inec" in the name** | 12 fakes | – | **8.3%** | – | The domain score depends on the brand word |
| Domains, genuine INEC | 5 | – | – | – | 0 flagged |
| Messages, all (page scan off) | 88 | 95.3% (85–99) | 91.1% (79–96) | 93.2% | 2 false alarms of 43 benign (4.7%); first run before negation handling: 89.1% precision, 5 of 43 |
| Messages, English | 30 | 93.8% | 93.8% | 93.8% | Written by the developer |
| Messages, Pidgin | 16 | 88.9% | 100% | 94.1% | AI-drafted, unreviewed |
| Messages, Hausa | 14 | 100% | 100% | 100% | AI-drafted, unreviewed; n too small |
| Messages, Yoruba | 14 | 100% | 71.4% | 83.3% | AI-drafted, unreviewed; n too small |
| Messages, Igbo | 14 | 100% | 85.7% | 92.3% | AI-drafted, unreviewed; n too small |
| Negation set: warnings | 21 | – | – | – | 0 flagged (1 on first run; old rules 4) |
| Negation set: scams using negation words | 17 | – | 82.4% | – | 3 missed, Yoruba/Igbo phrase gaps |
| Condemnation set: warnings | 22 | – | – | – | 0 flagged (old rules 11) |
| Condemnation set: scams using the same words | 18 | – | 72.2% | – | 5 missed, all missed by the old rules too (phrase gaps) |
| Described-scam set: warnings | 22 | – | – | – | 5 flagged (old rules 11) |
| Described-scam set: scams using the same words | 16 | – | 68.8% | – | 5 missed, as before; the first run lost 1 more, fixed after seeing it |

**Baseline comparison.** A naive rule, "flag if it contains *inec*", gets precision 91.4%, recall 78.4%
and a 24.3% false alarm rate on domains. On messages it gets precision 69.2%, recall 80.0% and a 37.2%
false alarm rate. ShineEye beats it on every measure, but the margins are what one would expect on
textbook cases, not proof of real-world performance.

**Live feed, first afternoon on Azure (18 December 2026):** 6 addresses flagged between 13:04
and 14:32 UTC, **0 fakes**. 5 were dismissed as false alarms (Spanish *inicio*, *nectarine*,
*linecycle*, the Catalan `inec.cat`, and `ineckwara.org`, an expired parked domain); 1
(`inecnacional[.]org`) is not yet reviewed. On the real feed, where fakes are rare, the domain score alone produces mostly false
flags. That is why each flag waits for a person. Details: [testing.md](testing.md#first-live-run-on-azure-18-december-2026).

**Not evaluated:** the clone detector and its CLIP thresholds (0.78 "unrelated", 0.95 "same page")
have no measured accuracy. They are untested guesses until calibrated on real clones and unrelated
sites. The offline demo shows the detector working on five fabricated sites only.

## 5. Error analysis: who bears the cost

| Error | Example from the evaluation | Who is hurt | How bad |
| --- | --- | --- | --- |
| Missed scam message (NO_SIGNS) | Yoruba/Igbo "send N4,000 to our agent for a new card", no link | The voter, who may pay or hand over BVN/NIN | **High.** The reply still says it cannot confirm the message is from INEC and points to inecnigeria.org. |
| Missed lookalike domain | `voters-card-verify.com` (no "inec") | Voters who land on it before anyone notices | High; partly covered by the page scan, which is not measured |
| False DANGEROUS on an anti-scam warning | "Some people are going round asking voters to pay N2,000 for their PVC" (describes the scam with no "fake"/"scam" word); 5 of 22 held-out described-scam warnings are still flagged | Whoever shares the warning; trust in the bot | Medium: it discourages sharing good warnings |
| False SUSPICIOUS on everyday payment talk | "Send me your account number, I want to pay back the N5,000" | The user, briefly | Low: annoying, harmless |
| False flag on a foreign agency | `inec[.]cr` (Costa Rica), `inec[.]gob[.]pa` (Panama) at score 40 | Nobody: a reviewer dismisses them | Low, but it costs reviewer time |
| False flag on the live feed | 6 of 6 flags on 18 Dec were not INEC fakes, e.g. a personal birthday page on a free host | The site owner, named on a public list until a reviewer dismisses it; reviewer time | Medium: the list is labelled "not reviewed", but a false flag is public for up to 10 minutes after dismissal |
| False SAFE | Not observed: SAFE is only given to registry links | The voter | Would be **very high**. This is why SAFE is restricted. |

## 6. Fairness and bias

- **Language:** English rules are the most developed. The non-English test messages are AI drafts,
  and there are too few of them to compare languages fairly. The Yoruba recall (71%) and Igbo recall
  (86%) suggest those phrase lists are thinner. Speakers of Tiv, Kanuri and other languages get English
  replies; Fulfulde and Efik/Ibibio replies are rough drafts with an English backup.
- **Reply language detection** was correct for 82 of 88 test messages (Pidgin 13/16 was the weakest,
  often mistaken for English). A wrong detection still produces a verdict, just in another language.
- **Literacy and disability:** every reply is also a voice note, so people who cannot read well can
  use it. Recorded human voices exist for English and Hausa only.
- **Negation and condemnation (fixed 2026-12-11, each measured on its own held-out set):** a negation up
  to 6 words before a match in the same clause cancels it ("never send your BVN", "babu tallafi"), and so
  does a sentence that reports the request only to condemn it ("anybody wey ask you to pay na scammer").
  So does a clause that describes a scam's request ("a fake INEC link asking for a form fee"). A warning
  that describes the scam with no scam word before the request, or condemns without an opener ("paying
  for a PVC is a scam"), is still flagged. This hurts the people
  doing the most good: those who share warnings. Non-English negation words are unreviewed drafts.

## 7. Uncertainty and abstention

- The bot **abstains by design**. When nothing is found it says NO_SIGNS ("No scam signs found... I
  can't confirm it is from INEC"), never SAFE.
- Every verdict carries its top reasons. The scores are rule points, not calibrated probabilities,
  and the bot does not present them as probabilities.
- When a page scan fails or is impossible (private address, timeout, scanner not installed), the bot
  falls back to the domain score and says nothing about the page.

## 8. Human oversight

- No takedown pack can be built until a named team member confirms the site. Nothing is ever sent
  automatically.
- Rejected sites, and their domain, never appear on the public dashboard.
- Rule changes are pull requests with CI. Every bot reply says the check is automatic and can be
  wrong.

## 9. Ethical and legal considerations

- **Non-partisan and defensive only.** The system only reacts to content people send it, or to public
  certificate logs. It never contacts voters on its own.
- **Nigeria Data Protection Act 2023:** no personal data of bot users is stored (see the privacy
  metrics in [threat-model.md](threat-model.md)). WhatsApp messages pass through Meta under its terms.
  Registrant personal data is never collected for takedown packs.
- **Misuse:** the scanner could in principle be pointed at any website. It never submits forms or
  types, and every outgoing data request is answered inside the browser. Official INEC domains are
  refused.
- **Voice licence:** MMS voices are CC-BY-NC 4.0, so a commercial deployment would need recorded
  voices or another engine.

## 10. Maintenance

- **Re-evaluate on every rule change:** `python eval/run_eval.py`. The test sets stay frozen.
  Results that change are committed with the rule change, so a reviewer can see the trade-off.
- **Next data needed:** approved real scam messages and reported phishing domains, plus a
  native-speaker review of every non-English phrase list and test message.
- **Known next fixes:** Yoruba/Igbo/Hausa payment phrases, warnings that describe a scam without a scam word, scan isolation from the bot's secrets, and
  CLIP-threshold calibration on real clones.
- Contact: open an issue on the repository.
