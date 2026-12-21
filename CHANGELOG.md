# Changelog

What changed after the original submission deadline (14 December 2026). Pull request numbers link
to the full description, tests and what was checked by hand.

## 21 to 22 December 2026: the one-day build

The plan is in [`docs/SPRINT_PLAN.md`](docs/SPRINT_PLAN.md).

### Safety and correctness
- **One list of official INEC addresses** for the hunter, the bot, the browser extension and `/check`,
  each entry with the INEC page that names it and the date it was checked (#60).
- **Judging-safe mode** (#61):
  - The bot never opens a link (`liveFetch=false` by default).
  - The public dashboard shows unreviewed addresses masked (`ine•••.org`).
  - A private person's website was removed from the docs.
- **Ready to publish** (#62):
  - Apache-2.0 licence and `SECURITY.md`.
  - The full git history scanned for secrets (clean).
  - `pip-audit`, `npm audit`, gitleaks and SBOMs in CI.
  - Dependabot.
  - Actions and container images pinned to exact versions.

### Security controls
- **Tamper-evident evidence ledger** (#66): every flag, review, pack and status change is hash-chained.
  Checkpoints are signed with Ed25519 every 6 hours and copied into git daily.
  `shineeye ledger verify` checks it, and `/verify` explains it.
- **Two-person confirmation** (#67): a site counts as a confirmed fake only after two different
  reviewers agree. The `/review` page is behind sign-in, and roles are enforced in the database.
  Reviewers appear only as R1, R2.
- **Election-week resilience** (#68):
  - Rate limits and duplicate checks survive a restart.
  - A short "busy" reply under heavy load.
  - A local load test: 0 errors at 50 messages a second.
  - The election-week runbook.
- **Privacy metrics and "what people are checking"** (#69): only counts of 10 or more ever leave the
  server, enforced in three places and measured in `eval/privacy_metrics.md`.

### New ways to use ShineEye
- **Telegram** (#70): the same checker, voice notes and quiz, for anyone, with no business account
  needed.
- **"Spot the fake" quiz** (#71): 24 made-up scenarios for voters, ad-hoc staff applicants, corps
  members and polling staff. It runs on the bot (`quiz`) and on `/learn`, with printable kits for
  trainers.
- **`/check`** (#72): check a link in the browser. The scoring runs on the phone or laptop, and
  nothing is sent anywhere.
- **Signed official list and the INEC certificate watch** (#73):
  - `/registry.json` is signed, and a proposal shows how INEC could publish its own list.
  - The hunter records new certificates issued for INEC's own names, from the public log only.
- **Screenshot reading on Azure** (#74): switched on by default, now that the organisers registered
  `Microsoft.CognitiveServices`.
- **Lookalike watchlist and fewer false alarms** (#75): on the held-out set, frozen before the change,
  false alarms went from 13 of 27 to 0 of 27. Recall was 90%. One caveat: the same person wrote the
  set and the fixes.

### Docs
- The handover was rewritten so the team can deploy, run and submit without help. It covers keys,
  WhatsApp, one ordered deploy list with a check for each step, the daily routine, fixes for the
  likeliest failures, and the submission text.
- `docs/submission/demo-script.md`: a timed 2-minute demo.

### Not built (cut for time)
- The accuracy page (C6), the judge tour (D1) and the weekly summary picture (D2).
