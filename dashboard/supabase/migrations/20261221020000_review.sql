-- The /review page: signed-in reviewers confirm, reject and dismiss from a browser, with no service key
-- in the dashboard. Two-person rule: a site is "confirmed fake" only after two different reviewers.
--
-- * `reviewers` lists who may review (by Supabase Auth email) and their pseudonym (R1, R2...). Only a
--   `lead` adds or removes reviewers; nobody else can read the table.
-- * A reviewer reads the raw `domains` and `sites` (full hostnames) and the private `dismissals`.
-- * Web actions are queued: confirm/reject go into `review_actions`, dismissals into `dismissals`.
--   The hunter's next sync applies them to its own database, writes the ledger entries and marks each
--   action done. The hunter's database stays the one source of truth.
-- * Anyone else signed in (an email not in `reviewers`) gets nothing more than a visitor.

create table public.reviewers (
  email      text primary key check (email = lower(email) and email like '%@%'),
  pseudonym  text not null unique check (pseudonym ~ '^R[0-9]+$'),
  role       text not null default 'reviewer' check (role in ('reviewer', 'lead')),
  added_at   timestamptz not null default now()
);

-- The signed-in user's pseudonym, or null for anyone who is not a reviewer. Security definer so the
-- check works although `reviewers` itself is unreadable.
create function public.reviewer_pseudonym() returns text
  language sql stable security definer set search_path = public as $$
    select pseudonym from public.reviewers where email = lower(coalesce(auth.jwt() ->> 'email', ''))
$$;
create function public.is_lead() returns boolean
  language sql stable security definer set search_path = public as $$
    select exists (select 1 from public.reviewers
                   where email = lower(coalesce(auth.jwt() ->> 'email', '')) and role = 'lead')
$$;
revoke all on function public.reviewer_pseudonym(), public.is_lead() from public, anon;
grant execute on function public.reviewer_pseudonym(), public.is_lead() to authenticated;

alter table public.reviewers enable row level security;
revoke all on public.reviewers from anon, authenticated;
grant select, insert, update, delete on public.reviewers to authenticated;
create policy "reviewer sees self, lead sees all" on public.reviewers for select to authenticated
  using (email = lower(coalesce(auth.jwt() ->> 'email', '')) or public.is_lead());
create policy "lead adds" on public.reviewers for insert to authenticated with check (public.is_lead());
create policy "lead edits" on public.reviewers for update to authenticated using (public.is_lead()) with check (public.is_lead());
create policy "lead removes" on public.reviewers for delete to authenticated using (public.is_lead());

-- How many reviewers have confirmed each site so far ("1 of 2"); filled in by the sync.
alter table public.sites add column confirmations smallint not null default 0;

-- Raw tables: reviewers only (the public keeps reading the masked views).
grant select on public.domains, public.sites to authenticated;
create policy "reviewers read" on public.domains for select to authenticated using (public.reviewer_pseudonym() is not null);
create policy "reviewers read" on public.sites for select to authenticated using (public.reviewer_pseudonym() is not null);
-- Dismissing removes the address from the dashboard at once; the dismissal keeps it away after syncs.
grant delete on public.domains to authenticated;
create policy "reviewers dismiss" on public.domains for delete to authenticated
  using (public.reviewer_pseudonym() is not null and source = 'certstream');

grant select, insert, delete on public.dismissals to authenticated;
create policy "reviewers read" on public.dismissals for select to authenticated using (public.reviewer_pseudonym() is not null);
create policy "reviewers dismiss" on public.dismissals for insert to authenticated with check (public.reviewer_pseudonym() is not null);
create policy "reviewers restore" on public.dismissals for delete to authenticated using (public.reviewer_pseudonym() is not null);

create table public.review_actions (
  id          bigint generated always as identity primary key,
  site_id     bigint not null,
  action      text not null check (action in ('confirm', 'reject')),
  reviewer    text not null default public.reviewer_pseudonym(),
  created_at  timestamptz not null default now(),
  applied_at  timestamptz,           -- set by the hunter's sync
  result      text                   -- applied, or why not (already confirmed, unknown site, official domain)
);
-- The same reviewer can't confirm a site twice while waiting for the sync (the hunter checks again).
create unique index review_actions_one_confirm on public.review_actions (site_id, reviewer)
  where action = 'confirm' and applied_at is null;

alter table public.review_actions enable row level security;
revoke all on public.review_actions from anon, authenticated;
grant select, insert on public.review_actions to authenticated;
create policy "reviewers read" on public.review_actions for select to authenticated
  using (public.reviewer_pseudonym() is not null);
-- A reviewer acts only as themselves.
create policy "reviewers act as themselves" on public.review_actions for insert to authenticated
  with check (reviewer = public.reviewer_pseudonym() and applied_at is null and result is null);
