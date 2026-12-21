import type { MetadataRoute } from "next";

import { siteUrl } from "@/lib/site";

// Read at request time, so the Docker image picks up SHINEEYE_SITE_URL from its runtime settings.
export const dynamic = "force-dynamic";

export default function robots(): MetadataRoute.Robots {
  const site = siteUrl();
  return {
    rules: { userAgent: "*", allow: "/", disallow: "/review" },
    ...(site && { sitemap: new URL("/sitemap.xml", site).href }),
  };
}
