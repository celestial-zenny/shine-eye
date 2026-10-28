-- ShineEye dashboard schema.
--
-- Written only by `shineeye sync` with the service key. Read by the dashboard
-- with the anon key, which can SELECT and nothing else (row level security).
-- Every table describes suspect or official websites. Nothing here is about
-- the people who use the WhatsApp bot; sync never reads the bot's tables.
--
-- `sync_id` marks which sync run last wrote a row. After a run has upserted
-- everything, rows with an older sync_id (sites a reviewer rejected, removed
-- campaigns) are deleted, so the dashboard mirrors the local SQLite database.

create table public.campaigns (
  id          text primary key,           -- C<lowest member site id>
  confidence  integer not null check (confidence between 0 and 100),
  site_count  integer not null,
  reasons     jsonb not null default '[]', -- shared signals, e.g. "same favicon (mmh3 ...): 3 sites"
  links       jsonb not null default '[]', -- [{a, b, confidence, signals: [...]}]
  first_seen  timestamptz not null,
  last_seen   timestamptz not null,
  sync_id     text not null
);

create table public.sites (
  id                 integer primary key,  -- local fingerprint id
  host               text not null,
  url                text not null,        -- scheme, host and path; no query string
  title              text not null default '',
  risk_score         integer,
  scanned_at         timestamptz not null,
  campaign_id        text references public.campaigns (id) on delete set null,
  status             text not null check (status in ('flagged', 'confirmed', 'reported', 'down')),
  confirmed_at       timestamptz,          -- when a team member confirmed it as fake
  status_updated_at  timestamptz,
  pack_id            text,
  pack_path          text,                 -- object in the "evidence" storage bucket
  pack_sha256        text,
  screenshot_path    text,                 -- full-page PNG in the "evidence" bucket
  thumbnail_path     text,                 -- small WebP of the top of the page
  screenshot_sha256  text,
  html_hash          text not null,
  html_tag_count     integer not null,
  script_hashes      jsonb not null default '[]',
  style_hashes       jsonb not null default '[]',
  favicon_hash       bigint,               -- Shodan-style mmh3
  form_fields        jsonb not null default '[]',
  form_actions       jsonb not null default '[]',
  sync_id            text not null
);
create index sites_campaign_idx on public.sites (campaign_id);
create index sites_status_idx on public.sites (status);

create table public.domains (
  domain        text primary key,
  domain_score  integer not null,           -- lexical score from the hunter (0-100)
  risk_score    integer,                    -- best page risk from a scan, if scanned
  reasons       jsonb not null default '[]',
  source        text not null check (source in ('certstream', 'scan')),
  status        text not null check (status in ('flagged', 'confirmed', 'reported', 'down')),
  first_seen    timestamptz not null,
  sync_id       text not null
);
create index domains_first_seen_idx on public.domains (first_seen desc);

create table public.official_links (
  domain              text primary key,
  name                text not null,
  url                 text not null,
  include_subdomains  boolean not null default false,
  last_checked        date,                 -- null until someone confirms it on INEC's site
  sync_id             text not null
);

create table public.sync_runs (
  id         text primary key,
  synced_at  timestamptz not null,
  counts     jsonb not null default '{}'
);

-- Overview numbers in one request.
create view public.dashboard_counts with (security_invoker = true) as
select
  (select count(*) from public.domains) as flagged,
  (select count(*) from public.sites where status in ('confirmed', 'reported', 'down')) as confirmed,
  (select count(*) from public.campaigns) as campaigns,
  (select count(*) from public.sites where status = 'down') as taken_down,
  (select max(synced_at) from public.sync_runs) as synced_at;

-- Newly flagged domains per day, in Nigerian time.
create view public.detections_daily with (security_invoker = true) as
select (first_seen at time zone 'Africa/Lagos')::date as day, count(*)::integer as detections
from public.domains
group by 1;

-- Read-only for the public.
alter table public.campaigns enable row level security;
alter table public.sites enable row level security;
alter table public.domains enable row level security;
alter table public.official_links enable row level security;
alter table public.sync_runs enable row level security;

create policy "public read" on public.campaigns for select to anon, authenticated using (true);
create policy "public read" on public.sites for select to anon, authenticated using (true);
create policy "public read" on public.domains for select to anon, authenticated using (true);
create policy "public read" on public.official_links for select to anon, authenticated using (true);
create policy "public read" on public.sync_runs for select to anon, authenticated using (true);

revoke insert, update, delete, truncate on
  public.campaigns, public.sites, public.domains, public.official_links, public.sync_runs
  from anon, authenticated;
grant select on
  public.campaigns, public.sites, public.domains, public.official_links, public.sync_runs,
  public.dashboard_counts, public.detections_daily
  to anon, authenticated;

-- Screenshots and evidence pack PDFs. Public to read; only the service key writes.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('evidence', 'evidence', true, 20971520, array['image/png', 'image/webp', 'application/pdf'])
on conflict (id) do nothing;
