# Demo script

About four minutes. Everything shown uses fabricated sites and messages: never show a real suspect site,
a real person's message, or any party or candidate. Open these before you start:

- the dashboard: https://shineeye-dashboard.yellowbeach-bbd459ab.southafricanorth.azurecontainerapps.io
- a terminal in the repo with `.venv` active

## 1. The problem (30 seconds)

Say: scam sites copy INEC to collect PVC details and "registration fees". INEC publishes no list of its
official links, so a voter has nothing to compare a link with. Every new HTTPS site appears in public
certificate logs within minutes; ShineEye watches those logs.

## 2. The whole chain, offline (60 seconds)

```bash
shineeye demo
```

Point out, as it prints: the synthetic certificate feed, the lookalike scores, the cloned pages found
by screenshot similarity, the campaign that groups them, the bot replies, the human review step, and
the evidence pack PDF at the end. Nothing leaves the machine.

## 3. A voter checks a message (45 seconds)

```bash
shineeye bot --simulate "Pay N2,500 at inec-pvc-portal.example to collect your PVC" --no-scan
```
```bash
shineeye bot --simulate "Pay N2,500 at inec-pvc-portal.example to collect your PVC" --no-scan --language ha
```

Say: the same answer in Hausa, also sent as a voice note recorded by a native speaker. With screenshot
reading on, the bot reads a forwarded picture too:

```bash
shineeye bot --simulate-image docs/examples/fabricated-scam-screenshot.png
```

(This needs the Azure Document Intelligence key; skip it if it isn't set on the demo machine.)

## 4. The dashboard (60 seconds)

- Overview: what the hunter checked today, and flagged addresses masked as `ine•••.org` until two
  reviewers confirm them.
- `/check`: type `inec-pvc-portal.example`. The score is worked out in the browser; nothing is sent.
- `/accuracy`: the test-set results with their margins of error, and the live reviewed counts. Say
  plainly what it misses.
- `/verify`: the signed ledger checkpoint anyone can check.

## 5. Safety (30 seconds)

Say: a person reviews every flag and two must agree before anything is called fake; the bot stores no
messages and no phone numbers; counts under 10 are never shown; ShineEye never opens or tests INEC's own
systems. The details are in `docs/submission/privacy-and-safety.md`.
