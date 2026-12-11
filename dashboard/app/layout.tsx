import type { Metadata, Viewport } from "next";
import Link from "next/link";

// Self-hosted fonts, served from our own domain (no font CDN). Each file declares its subset with a
// unicode-range, so a browser downloads only what a page uses.
// - Noto Sans (variable weight and width, 60 kB for latin): all text. Its latin-ext and vietnamese
//   files carry the letters Hausa, Yoruba and Igbo need (ƙ ɗ ẹ ọ ṣ ị ụ). Headings use its condensed width.
// - Atkinson Hyperlegible Mono (10 kB per weight): suspect domains and hashes only. It was drawn so that
//   l, I and 1, and 0 and O, never look alike, which is exactly how lookalike domains fool people.
//   It has no Nigerian letters, so it is never used for prose.
import "@fontsource-variable/noto-sans/wdth.css";
import "@fontsource/atkinson-hyperlegible-mono/latin-400.css";
import "@fontsource/atkinson-hyperlegible-mono/latin-700.css";
import "./globals.css";

import { NavLinks } from "@/components/NavLinks";
import { WhatsAppButton } from "@/components/WhatsAppButton";
import { canonical, SITE_DESCRIPTION, SITE_NAME, siteUrl } from "@/lib/site";

export const metadata: Metadata = {
  metadataBase: siteUrl(),
  title: { default: "Is that INEC website real? Fake INEC site checker | ShineEye", template: "%s | ShineEye" },
  description: SITE_DESCRIPTION,
  applicationName: SITE_NAME,
  alternates: canonical("/"),
  openGraph: {
    type: "website",
    siteName: SITE_NAME,
    locale: "en_NG",
    title: "Is that INEC website real? | ShineEye",
    description: SITE_DESCRIPTION,
  },
  twitter: { card: "summary_large_image" },
  formatDetection: { telephone: false, email: false, address: false },
  referrer: "no-referrer",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#06402d" },
    { media: "(prefers-color-scheme: dark)", color: "#08251a" },
  ],
};

// Structured data for search engines: who publishes the site and what it is. Not executed (JSON only),
// and it says plainly that ShineEye is not INEC.
function structuredData() {
  const site = siteUrl();
  const data = {
    "@context": "https://schema.org",
    "@type": "WebSite",
    name: SITE_NAME,
    description: SITE_DESCRIPTION,
    inLanguage: "en-NG",
    ...(site && { url: site.href }),
    publisher: {
      "@type": "Organization",
      name: SITE_NAME,
      description: "An independent project that detects websites impersonating Nigeria's Independent National Electoral Commission (INEC). Not affiliated with INEC.",
    },
    about: { "@type": "GovernmentOrganization", name: "Independent National Electoral Commission", alternateName: "INEC", url: "https://inecnigeria.org" },
  };
  // "<" is escaped so the JSON can never close the script element.
  return JSON.stringify(data).replace(/</g, "\\u003c");
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-NG">
      <body>
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: structuredData() }} />
        <a className="skip-link" href="#main">Skip to content</a>
        <header className="site-header">
          <div className="wrap header-inner">
            <p className="brand">
              <Link href="/" prefetch={false}>
                <svg className="brand-mark" viewBox="0 0 64 64" aria-hidden="true" focusable="false">
                  <path d="M32 3 L57 11.5 V30 C57 45.5 46.5 56 32 61 C17.5 56 7 45.5 7 30 V11.5 Z" fill="#0B6E4F" />
                  <path d="M32 7.5 L53 14.6 V30 C53 43 44.3 52 32 56.6" fill="none" stroke="#1E9E6A" strokeWidth="1.6" strokeLinecap="round" />
                  <path d="M13.5 33 C19.5 22.5 44.5 22.5 50.5 33 C44.5 43.5 19.5 43.5 13.5 33 Z" fill="#FFFFFF" />
                  <circle cx="32" cy="33" r="8" fill="#0B6E4F" />
                  <circle cx="32" cy="33" r="3.6" fill="#0A1A12" />
                  <circle cx="34.8" cy="30.2" r="1.7" fill="#FFFFFF" />
                  <path d="M46 6.5 l1.3 3.2 3.2 1.3 -3.2 1.3 -1.3 3.2 -1.3 -3.2 -3.2 -1.3 3.2 -1.3 Z" fill="#F2B705" />
                </svg>
                <span className="brand-name">Shine<span className="brand-eye">Eye</span></span>
              </Link>
              <span className="tagline">Fake INEC website detection</span>
            </p>
            <nav aria-label="Main" className="site-nav">
              <NavLinks />
            </nav>
            <WhatsAppButton />
          </div>
        </header>
        <main id="main" className="wrap" tabIndex={-1}>
          {children}
        </main>
        <footer className="site-footer">
          <div className="wrap">
            <p>
              ShineEye is an independent project, not an INEC service. Always check election information on INEC&apos;s
              official websites, listed under <Link href="/official-links" prefetch={false}>Official INEC websites</Link>.
            </p>
            <p>
              This dashboard shows website domains, scores and evidence only. It holds nothing about the people who
              use the WhatsApp bot, and it uses no cookies, analytics or tracking.
            </p>
          </div>
        </footer>
      </body>
    </html>
  );
}
