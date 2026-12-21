-- "Spot the fake" results: per lesson, how many quiz answers and the share right (rounded to 10%).
-- Counts only, no player. Under 10 answers both stay null and the page shows "fewer than 10". The bot
-- applies that rule when it writes trainer.json, the sync applies it again, and these checks a third time.

create table public.trainer_results (
  lesson_id     text primary key check (lesson_id ~ '^[a-z][0-9]{1,2}$'),
  answered      integer check (answered is null or answered >= 10),
  percent_right integer check (percent_right is null or (percent_right between 0 and 100 and percent_right % 10 = 0)),
  check ((answered is null) = (percent_right is null))
);

alter table public.trainer_results enable row level security;
create policy "public read" on public.trainer_results for select to anon, authenticated using (true);
revoke all on public.trainer_results from anon, authenticated;
grant select on public.trainer_results to anon, authenticated;
