-- "What people are checking": weekly counts from the WhatsApp bot, per scam category and per verdict.
-- Counts only: no message text, link, number or picture ever reaches this table. A count under 10 is
-- never stored: the row holds null, shown as "fewer than 10". The bot applies that rule when it
-- writes its counts file, the sync applies it again, and this check applies it a third time.

create table public.check_trends (
  week   date not null,                      -- the Monday of the week (UTC days)
  kind   text not null check (kind in ('category', 'verdict')),
  key    text not null check (key ~ '^[A-Za-z_]{1,40}$'),
  count  integer check (count is null or count >= 10),
  primary key (week, kind, key)
);

alter table public.check_trends enable row level security;
create policy "public read" on public.check_trends for select to anon, authenticated using (true);
revoke all on public.check_trends from anon, authenticated;
grant select on public.check_trends to anon, authenticated;
