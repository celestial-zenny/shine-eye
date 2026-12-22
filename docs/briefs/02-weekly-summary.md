# 2. Weekly summary picture

Status: built on 22 December 2026 (D2). The picture shows no address at all, not even confirmed
fakes, and every count follows the 10-or-more rule. No download button beyond a plain link.

## Why
The dashboard numbers ("29 million addresses checked today") are good content, but someone has
to screenshot and crop them. A ready-made picture each week makes posting easy for the socials
team.

## What it does
- A page `/week` and a picture at `/week/image` (1080×1350, the size Instagram and WhatsApp
  status use well).
- Shows, for the last 7 days: addresses checked, addresses flagged (after reviews), fakes confirmed
  by a reviewer, and one tip ("INEC never asks you to pay for your PVC").
- Footer: dashboard address and "Not affiliated with INEC".

## How it should work
- Use `next/og` `ImageResponse`, like `dashboard/app/opengraph-image.tsx`.
- Numbers come from Supabase: `hunter_daily` (checked per day), `domains` and `sites`. Use the
  same helpers as `dashboard/components/StatsStrip.tsx` and `dashboard/lib/data.ts`.
- Only show a number if it is real. If a day is missing, say "6 of 7 days" instead of guessing.
- Optionally a "download" button on `/week`.

## Files
- `dashboard/app/week/page.tsx`, `dashboard/app/week/image/route.tsx` (new).
- Format numbers with `dashboard/lib/format.ts`.

## Tests
- Unit test for the 7-day totals, including missing days.
- The image route returns `image/png` and renders with no data (shows "no data yet").

## Watch out for
- No flagged address in the picture unless a reviewer confirmed it is a fake. An address in a
  picture spreads further than a page and can't be taken back.
- The fonts must be the self-hosted ones the dashboard already uses.
