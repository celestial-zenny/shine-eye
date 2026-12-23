# Changelog

What changed, newest first. Pull request numbers link to the change on GitHub. Earlier history is in
`git log`.

## 21 December 2026: one-day build

Merged on `main` with every CI check green. Deploy steps: `docs/HANDOVER.md`, "Deploy everything
merged on 21 December, in order".

### Added
- `/week`: the last 7 days as a 1080 by 1350 picture to post; counts only, no address, 10-or-more rule (D2, #84).
- `/review` sign-in in two clear steps, with a message when Supabase's email limit is hit and a warning not to open the link in the email.
- HANDOVER: steps to connect the Meta WhatsApp test number (from #81).
- Final verification recorded in `docs/submission/CHECKLIST.md` (D4).
- `/tour`: six steps on one made-up address, keyboard navigable, no sound or motion (D1, #83).
- Fix: a screenshot's date chip between midnight and 01:00 Lagos time is no longer a "changed detail" (#82).
- `/accuracy`: frozen test results with Wilson intervals, and live counts of reviewed flags; precision
  shown only from 10 reviewed flags (C6, #78).
- Lookalike watchlist (693 names from INEC's official domains) and fewer false alarms. Held-out false
  alarms went from 13 of 27 to 0 of 27; recall on the held-out fakes stayed at 90% (C3, #75).
- Screenshot reading switched on in the Azure deployment by default (`enableOcr`), with the key and
  endpoint from Key Vault. Pictures over 4 MB are not sent; nothing is stored (#74).
- Signed official list (`/registry.json`) and alerts for new certificates on official INEC names (C2, #73).
- `/check`: score an address in the browser, sending nothing (C5, #72).
- "Spot the fake" trainer: `quiz` in the bot, `/learn` on the dashboard, printable workshop kits (C1, #71).
- Telegram channel, off by default (C4, #70).
- "What people are checking" (`/trends`): weekly counts, never under 10 (B3, #69).
- Election-week resilience: reply queue limit, notice line, runbook (B4, #68).
- `/review`: two different reviewers before a site is a confirmed fake (B2, #67).
- Tamper-evident evidence ledger with signed checkpoints and `/verify` (B1, #66).
- Licence, security policy, gitleaks, pip-audit, npm audit and SBOM in CI (A4, #62).

### Changed
- Judging-safe mode: the bot opens no links by default, and the dashboard masks any address nobody has
  confirmed (A3, #61).
- One list of official INEC domains for the hunter, the bot and the extension (A2, #60).
- Dependency updates for GitHub Actions and the dashboard (#64, #65). The Node 25 update was declined
  because it is not an LTS release.

## Before 21 December

Certificate-log hunter, page scanner and campaigns; WhatsApp bot with voice notes in seven languages,
screenshot and voice-note checks, and press-release comparison; takedown evidence packs; browser
extension; dashboard on Azure and Vercel. See `git log` and the README.
