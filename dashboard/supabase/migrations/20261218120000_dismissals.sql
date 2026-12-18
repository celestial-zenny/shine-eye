-- Flagged addresses a reviewer dismissed as not fakes, from any machine.
--
-- `shineeye hits dismiss --remote` writes here and deletes the address from
-- `domains`; the hunter's sync reads the list so it doesn't put the address
-- back. Only the address and the time are stored: the reviewer's name and
-- note stay on their own machine. Private: the public cannot read it.

create table public.dismissals (
  domain        text primary key,
  dismissed_at  timestamptz not null
);

alter table public.dismissals enable row level security;
-- No policy for anon or authenticated: only the service key (which bypasses RLS) reads or writes.
revoke all on public.dismissals from anon, authenticated;
