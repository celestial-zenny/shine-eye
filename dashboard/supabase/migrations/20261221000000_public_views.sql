-- Nothing unreviewed is public by name.
--
-- Until 21 Dec 2026 the public (anon) role read `domains` and `sites` directly, so every address the
-- hunter flagged was shown in full before anyone had looked at it. On the live feed the first flags
-- were all false alarms. From here on the public reads two views instead:
--
--   public_domains  every flagged address, but an address nobody has confirmed as fake is masked to
--                   its first 3 letters plus its ending (`ine•••.org`), and the quoted parts of its
--                   reasons are removed. Confirmed fakes (confirmed, reported or down) show in full.
--   public_sites    scanned pages; a page nobody has confirmed loses its host, URL, title,
--                   screenshot and form actions.
--
-- Dismissed addresses never reach Supabase at all: sync leaves them out and `dismissals` keeps them
-- out. Reviewers get their own access in a later migration; nobody but the service key reads the
-- raw tables.
--
-- The views run with their owner's rights (security_invoker off) on purpose: that is what lets anon
-- read the masked rows without reading the table. They expose only the columns listed here.

create or replace function public.mask_host(host text) returns text
language sql immutable strict set search_path = '' as $$
  select left(regexp_replace(host, '(\.(com|net|org|gov|edu|co|ac|gob|mil|sch|nic)\.[a-z]{2}|\.[a-z0-9-]+)$', ''), 3)
         || '•••'
         || coalesce(substring(host from '(\.(com|net|org|gov|edu|co|ac|gob|mil|sch|nic)\.[a-z]{2}|\.[a-z0-9-]+)$'), '')
$$;

create or replace function public.is_confirmed(status text) returns boolean
language sql immutable strict set search_path = '' as $$
  select status in ('confirmed', 'reported', 'down')
$$;

-- "brand 'inec' in 'inecnacional'" -> "brand 'inec'": the second quote would name the address.
create or replace function public.scrub_reasons(reasons jsonb) returns jsonb
language sql immutable strict set search_path = '' as $$
  select coalesce(jsonb_agg(regexp_replace(r, ' in ''[^'']*''', '', 'g') order by n), '[]'::jsonb)
  from jsonb_array_elements_text(reasons) with ordinality as t(r, n)
$$;

create view public.public_domains as
select
  case when public.is_confirmed(status) then domain else public.mask_host(domain) end as domain,
  not public.is_confirmed(status) as masked,
  domain_score,
  risk_score,
  case when greatest(domain_score, coalesce(risk_score, 0)) >= 70 then 'high' else 'medium' end as score_band,
  case when public.is_confirmed(status) then reasons else public.scrub_reasons(reasons) end as reasons,
  source,
  status,
  first_seen
from public.domains;

create view public.public_sites as
select
  id,
  case when public.is_confirmed(status) then host else public.mask_host(host) end as host,
  not public.is_confirmed(status) as masked,
  case when public.is_confirmed(status) then url else '' end as url,
  case when public.is_confirmed(status) then title else '' end as title,
  risk_score, scanned_at, campaign_id, status, confirmed_at, status_updated_at,
  pack_id, pack_path, pack_sha256,
  case when public.is_confirmed(status) then screenshot_path end as screenshot_path,
  case when public.is_confirmed(status) then thumbnail_path end as thumbnail_path,
  case when public.is_confirmed(status) then screenshot_sha256 end as screenshot_sha256,
  html_hash, html_tag_count, script_hashes, style_hashes, favicon_hash, form_fields,
  case when public.is_confirmed(status) then form_actions else '[]'::jsonb end as form_actions
from public.sites;

-- The counts views read the raw tables as the caller, so they move onto the public views.
create or replace view public.dashboard_counts with (security_invoker = true) as
select
  (select count(*) from public.public_domains) as flagged,
  (select count(*) from public.public_sites where status in ('confirmed', 'reported', 'down')) as confirmed,
  (select count(*) from public.campaigns) as campaigns,
  (select count(*) from public.public_sites where status = 'down') as taken_down,
  (select max(synced_at) from public.sync_runs) as synced_at;

create or replace view public.detections_daily with (security_invoker = true) as
select (first_seen at time zone 'Africa/Lagos')::date as day, count(*)::integer as detections
from public.public_domains
group by 1;

drop policy "public read" on public.domains;
drop policy "public read" on public.sites;
revoke all on public.domains, public.sites from anon, authenticated;
revoke all on function public.mask_host(text), public.is_confirmed(text), public.scrub_reasons(jsonb) from public;
grant execute on function public.mask_host(text), public.is_confirmed(text), public.scrub_reasons(jsonb)
  to anon, authenticated, service_role;
-- Supabase's default privileges grant everything on new views, and these views are simple enough to be
-- updatable through their owner's rights: take every write away, then give back read only.
revoke all on public.public_domains, public.public_sites from anon, authenticated;
grant select on public.public_domains, public.public_sites, public.dashboard_counts, public.detections_daily
  to anon, authenticated;
