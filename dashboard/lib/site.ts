/**
 * The public address search engines should treat as the real one (canonical links, sitemap, social
 * previews). The same dashboard can run on Vercel and on Azure, so without this each copy would compete
 * with the other. Set SHINEEYE_SITE_URL on every deployment to the one address you want people to find.
 */
export function siteUrl(value = process.env.SHINEEYE_SITE_URL): URL | undefined {
  if (!value) return undefined;
  try {
    const url = new URL(value);
    return url.protocol === "https:" || url.hostname === "localhost" ? new URL(url.origin) : undefined;
  } catch {
    return undefined;
  }
}

/** Canonical link for a page, only when the public address is known (a wrong canonical is worse than none). */
export function canonical(path: string): { canonical: string } | undefined {
  return siteUrl() ? { canonical: path } : undefined;
}

export const SITE_NAME = "ShineEye";
export const SITE_DESCRIPTION =
  "Check whether an INEC website is real. ShineEye finds web addresses that imitate Nigeria's electoral " +
  "commission, shows the forged letters, groups fakes run by the same people and tracks their takedown.";
