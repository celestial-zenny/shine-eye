import type { MetadataRoute } from "next";

import { getCampaigns } from "@/lib/data";
import { siteUrl } from "@/lib/site";

export const revalidate = 3600;

/** Every public page. Empty until SHINEEYE_SITE_URL is set, because a sitemap needs full addresses. */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const site = siteUrl();
  if (!site) return [];
  const at = (path: string) => new URL(path, site).href;
  const pages: MetadataRoute.Sitemap = [
    { url: at("/"), changeFrequency: "hourly", priority: 1 },
    { url: at("/official-links"), changeFrequency: "weekly", priority: 0.9 },
    { url: at("/campaigns"), changeFrequency: "daily", priority: 0.7 },
    { url: at("/takedowns"), changeFrequency: "daily", priority: 0.7 },
    { url: at("/check"), changeFrequency: "monthly", priority: 0.7 },
    { url: at("/learn"), changeFrequency: "monthly", priority: 0.6 },
    { url: at("/learn/results"), changeFrequency: "weekly", priority: 0.3 },
    { url: at("/trends"), changeFrequency: "weekly", priority: 0.5 },
    { url: at("/accuracy"), changeFrequency: "weekly", priority: 0.5 },
    { url: at("/tour"), changeFrequency: "monthly", priority: 0.6 },
    { url: at("/week"), changeFrequency: "daily", priority: 0.5 },
    { url: at("/verify"), changeFrequency: "daily", priority: 0.5 },
  ];
  const campaigns = await getCampaigns();
  if (campaigns.ok) {
    for (const c of campaigns.data) {
      pages.push({ url: at(`/campaigns/${c.id}`), lastModified: c.last_seen, changeFrequency: "weekly", priority: 0.4 });
    }
  }
  return pages;
}
