-- Certificates seen in public Certificate Transparency logs for official INEC names: a name not on the
-- official list, or a changed issuer. For reviewers only (never public): they decide whether to tell INEC
-- (iccc@inec.gov.ng). ShineEye never resolves, opens or tests these hosts.

create table public.official_cert_alerts (
  id              bigint primary key,
  name            text not null check (name ~ '^[a-z0-9*.-]{1,253}$'),
  kind            text not null check (kind in ('new_name', 'issuer_changed')),
  issuer          text check (char_length(issuer) <= 200),
  previous_issuer text check (char_length(previous_issuer) <= 200),
  seen_at         timestamptz not null
);

alter table public.official_cert_alerts enable row level security;
create policy "reviewers read" on public.official_cert_alerts for select to authenticated
  using (public.reviewer_pseudonym() is not null);
revoke all on public.official_cert_alerts from anon, authenticated;
grant select on public.official_cert_alerts to authenticated;
