-- The /accuracy page: how many flagged addresses reviewers have confirmed as fake, and how many they
-- dismissed as false alarms. Counts only, never an address.
--
-- * confirmed  addresses whose status is confirmed, reported or down (two reviewers agreed, B2)
-- * dismissed  addresses a reviewer dismissed (the private `dismissals` table; the public never reads it)
-- * reviewed   the two together
--
-- Each count is null until it reaches 10, shown as "fewer than 10". `precision_k` is the confirmed count
-- again, given only once `reviewed` reaches 10, so the page can show confirmed / reviewed with a Wilson
-- interval. Once it is given, the split between confirmed and dismissed can be worked out. These are counts
-- of websites, not of people, so that is acceptable; under 10 reviewed flags nothing is given.
--
-- Known gap: a site the reviewers rejected (B2) stays in the hunter's own database and is not synced, so its
-- address still reads as unreviewed here. Rejections are not counted as false alarms, which can make the
-- live precision look better than it is. The page says so.
--
-- The view runs with its owner's rights (security_invoker off) on purpose, like public_domains: that is what
-- lets anon count dismissals without reading them.

create view public.accuracy_counts as
with c as (
  select (select count(*) from public.domains where public.is_confirmed(status))::integer as confirmed,
         (select count(*) from public.dismissals)::integer as dismissed
)
select
  case when confirmed >= 10 then confirmed end as confirmed,
  case when dismissed >= 10 then dismissed end as dismissed,
  case when confirmed + dismissed >= 10 then confirmed + dismissed end as reviewed,
  case when confirmed + dismissed >= 10 then confirmed end as precision_k
from c;

revoke all on public.accuracy_counts from anon, authenticated;
grant select on public.accuracy_counts to anon, authenticated;
