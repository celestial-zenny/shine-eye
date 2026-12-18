# 1. Review page

## Why
Flagged addresses are reviewed with `shineeye hits dismiss --remote` in a terminal. The
terminal often freezes or the key has to be loaded again. A private page on the dashboard lets a
reviewer look at each flag and dismiss it from any browser, including a phone.

## What it does
- A `/review` page on the dashboard, only for signed-in reviewers.
- Lists the addresses on the dashboard from the certificate feed (`domains` where
  `source = 'certstream'`), newest first, with score, reasons and first seen.
- Each row has **Dismiss** (needs a short note) and a link that opens the address in a new tab
  with `rel="noopener noreferrer"`.
- A second tab lists dismissed addresses with **Restore**.

## How it should work
Copy what `shineeye hits dismiss --remote` does (`shineeye_hunter/hits_cli.py` `cmd_remote`,
`shineeye_hunter/sync/supabase.py` `dismiss_remote` and `restore_remote`):

1. Dismiss: insert `{domain, dismissed_at}` into `dismissals`, then delete the row from `domains`
   where `source = 'certstream'`. The hunter's sync reads `dismissals`, so the address doesn't come
   back. Deleting from `domains` alone is not enough: the next sync (every 10 minutes) puts it back.
2. Restore: delete the row from `dismissals`. It comes back at the next sync.

Sign-in: use Supabase Auth (email magic link). Do **not** put the Supabase service key in the
dashboard. Instead, add a migration in `dashboard/supabase/migrations/` that:
- creates `reviewers (email text primary key)`, readable by no one but the service key;
- adds RLS policies so a signed-in user whose email is in `reviewers` can select and insert
  `dismissals`, delete from `dismissals`, and delete `domains` rows with `source = 'certstream'`.
  Nobody else gets those rights; `dismissals` stays unreadable to the public.

Reviewer emails are added by hand in the Supabase SQL editor. The page must not show who
dismissed what. The note goes into a new `note` column only if the team agrees; otherwise keep
it out, as the CLI does (names and notes stay on the reviewer's own machine).

## Files
- `dashboard/app/review/page.tsx` (new), plus a sign-in page and a server action or route
  handler.
- `dashboard/lib/data.ts` for the queries.
- New migration in `dashboard/supabase/migrations/`.
- `robots.ts`: disallow `/review`. Keep it out of `sitemap.ts`.

## Tests
- Signed-out visitors get a sign-in screen and no data.
- A signed-in email not in `reviewers` can't dismiss (test the RLS policy, not only the page).
- After dismissing, the address is in `dismissals` and gone from `domains`; after the hunter's
  sync runs (`shineeye sync` with the test database), it stays gone.
- Restore brings it back after a sync.

## Watch out for
- Don't link to the flagged address as a normal clickable link elsewhere on the public site.
- The page loads data per request (`force-dynamic`), never cached.
