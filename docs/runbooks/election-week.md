# Election-week runbook

What to do in the week of an election, and on the day. Written for the team lead and the reviewers.
Every command assumes "Start of every terminal session" in `docs/HANDOVER.md` has been run.

## Before the week starts

- [ ] Two reviewers at least are in the `reviewers` table and can sign in to `/review` (HANDOVER B2).
- [ ] The hunter is healthy and syncing (HANDOVER, "Is the hunter healthy?"), and `/verify` shows a
      checkpoint from the last 6 hours (HANDOVER B1).
- [ ] The bot runs with live fetch off (`SHINEEYE_LIVE_FETCH=0` in its log at startup).
- [ ] `shineeye ledger verify` passes on a fresh copy of the hunter's database.
- [ ] Everyone on the rota knows: never open a suspect site outside the review page's warning, never
      type into one, never test or probe an INEC system.

## Review rota

| When | Who | What |
| --- | --- | --- |
| Week before, daily | One reviewer, morning and evening | Work through `/review`; a second reviewer confirms anything marked "1 of 2" the same day |
| Election day, every 2 hours from 07:00 to 22:00 WAT | Two reviewers per slot | `/review` in full; anything with a high score gets its second confirmation within the slot |
| Results days | One reviewer, every 4 hours | `/review`, plus the bot's log for "busy" lines |

Fill in names before the week (pseudonyms are fine: R1, R2...). A site is a confirmed fake only after
two different reviewers; one reviewer can reject.

## The switches

All are environment variables on the bot. Set them with the Bicep parameter so the next deploy
keeps them, or for a quick change on the running app (the next deploy resets it):

```bash
az containerapp update -g "$RG" -n shineeye-bot --set-env-vars SHINEEYE_NOTICE="INEC says the CVR portal is closed until Monday."
```

| Switch | Default | When to change it |
| --- | --- | --- |
| `SHINEEYE_LIVE_FETCH` (Bicep `liveFetch`) | `0`: the bot opens no link | Keep it off for the whole week. Turn on only with the team lead's go-ahead, for a reason written down. |
| `SHINEEYE_BOT_SCAN` | follows live fetch | Off whenever live fetch is off. Forced off by `SHINEEYE_LIVE_FETCH=0`. |
| `SHINEEYE_NOTICE` (Bicep `botNotice`) | empty | One line under every reply, for news INEC itself published (a portal closure, a new official address). Quote INEC; never add opinion. Clear it when it is no longer true. |
| `SHINEEYE_BOT_MAX_QUEUE` (Bicep `botMaxQueue`) | `200` | Lower it if the bot's memory or CPU runs high; people over the limit get a short "very busy, send it again in 15 minutes" reply, never silence. |
| `SHINEEYE_BOT_MAX_PER_HOUR` | `30` per sender | Leave it. Kept in the bot's database, so restarts don't reset it. |

The bot runs as **one replica** on purpose: the rate limit, the duplicate-message record and the queue
count live in its SQLite database on the file share (WAL mode; `SHINEEYE_BOT_WAL=0` turns WAL off if
the share gives "database is locked" or I/O errors). Don't scale it out.

How it held up in a local test (`python eval/load_test.py`, see `eval/load_test.md`): no errors at 1,
10 and 50 messages a second on one 4-CPU machine, replies handed to the sender in about 10 ms at
p95. That is our process alone; WhatsApp's delivery and Azure's network are not included.

## An unexpected certificate on an official INEC domain

The hunter only reads public certificate logs. A new certificate for an INEC address could be INEC's
own, or someone else's.

1. Do **not** open, scan, test or probe the INEC host. Not even "just to look".
2. Write down what the log shows: the exact name, the time, the issuer, the certificate's log entry.
3. Tell INEC's ICT security team at `iccc@inec.gov.ng` (the address on INEC's own privacy policy
   page), with those facts and nothing more. Say who you are (ShineEye, the team lead's name) and that
   you saw it in public certificate logs.
4. Don't post about it publicly. It may be INEC's own work.

## A fake goes viral

1. A reviewer finds it in `/review`, or scans it from the laptop (`shineeye scan <url> --live`, only
   with the team lead's go-ahead), and confirms it. A second reviewer confirms it.
2. Build the evidence pack (`shineeye takedown pack <id>`), check it, and report it to the registrar
   and host named in the pack. Mark it `reported`.
3. If INEC has published a warning about it, put INEC's words in `SHINEEYE_NOTICE`, with INEC as the
   source. ShineEye never publishes its own warnings about a person, party or candidate.
4. Watch the bot's log for a jump in checks and for "busy" lines; lower `SHINEEYE_BOT_MAX_QUEUE` only
   if the app is struggling.

## Standing down

1. Clear `SHINEEYE_NOTICE`.
2. Keep the hunter running until the last confirmed fakes are down; mark each `down`.
3. Run `shineeye ledger verify`, and make sure today's checkpoint is in `ledger/checkpoints/`.
4. Remove reviewers who no longer need access (a lead deletes their row in `reviewers`, and their
   account in Supabase, Authentication, Users).
