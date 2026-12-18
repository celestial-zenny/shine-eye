-- Daily totals from the certstream hunter, for the stats strip on the overview.
--
-- Counts only: how many new addresses were checked each day and the highest
-- score among them. Addresses below the flag threshold are never sent, so no
-- row here names a website. Written by `shineeye sync`, never pruned.

create table public.hunter_daily (
  day        date primary key,             -- in West Africa Time
  checked    bigint not null check (checked >= 0),
  top_score  integer not null check (top_score between 0 and 100),
  last_seen  timestamptz not null          -- newest address the hunter counted that day
);

alter table public.hunter_daily enable row level security;
create policy "public read" on public.hunter_daily for select to anon, authenticated using (true);
revoke insert, update, delete, truncate on public.hunter_daily from anon, authenticated;
grant select on public.hunter_daily to anon, authenticated;
