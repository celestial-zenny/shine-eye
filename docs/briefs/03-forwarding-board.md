# 3. Forwarding board ("what people are checking")

> **Built on 21 December 2026 (sprint item B3).** Two changes from this brief: the table is
> `check_trends(week, kind, key, count)` so it also holds verdicts, and the sync never reads the bot's
> database. The bot writes `trends.json` next to its database with weekly totals already thresholded;
> the sync reads only that file and applies the 10-or-more rule again. See `shineeye_hunter/bot/trends.py`.

## Why
Knowing which scams are going around this week helps voters, journalists and INEC. It also
gives the socials team a topic each week.

## What it does
A public page `/trends` showing, per week, how many messages the WhatsApp bot checked in each
category, for example:

| Category | Comes from |
|---|---|
| Asks for money | classifier rule `payment` |
| Asks for BVN, PIN or OTP | `personal_data` |
| Promises cash or jobs | `cash_reward` |
| Fake INEC portal link | `fake_portal`, or a DANGEROUS link verdict |
| "Forward to 10 groups" | `chain_share` |
| Fake INEC announcement | statement check `statement_not_found` or `statement_changed` |

Plus the share of each verdict (SAFE, SUSPICIOUS, DANGEROUS, NO SIGNS, MATCHES INEC).

## How it should work
**Counts only.** Never store or show message text, links people sent, phone numbers or pictures.

- The bot already keeps per-day counts per verdict and language in `BotStore`
  (`shineeye_hunter/bot/store.py`, `record`). Add per-day counts per category in the same way: a
  new table `category_days(day, category, count)`. Fill it in `bot/service.py` after
  `Checker.check`, from the matched rule names and statement status in the verdict.
- Add the counts to `shineeye sync` (`shineeye_hunter/sync/collect.py`) and a new Supabase table
  `check_trends(week, category, count)`, public read.
- **Small numbers hide people.** Show a category only if its weekly count is 10 or more; show
  smaller ones as "fewer than 10". Apply this in the sync, so small numbers never leave the server.

## Files
- `shineeye_hunter/bot/store.py`, `shineeye_hunter/bot/service.py`
- `shineeye_hunter/sync/collect.py`, `shineeye_hunter/sync/supabase.py`
- New migration, `dashboard/app/trends/page.tsx`, add to `NavLinks.tsx` and `sitemap.ts`.

## Tests
- After checking a scam message, the category count goes up and nothing else about the message
  is stored (search the database file for the message text: it must not be there).
- Counts under 10 are never sent to Supabase.

## Watch out for
- The bot isn't on WhatsApp yet, so the page will be empty at first. Say so on the page; don't
  fill it with test data.
- Don't present it as "what Nigerians are seeing". It is only what people sent to ShineEye.
