import type { Metadata, Viewport } from "next";
import Link from "next/link";

// Self-hosted Noto Sans, served from our own domain (no font CDN). These files declare every
// subset with a unicode-range, so a browser downloads only the subsets a page uses: plain
// English text needs the 13 kB latin file per weight, and the latin-ext and vietnamese
// files carry the letters Hausa, Yoruba and Igbo need (ƙ ɗ ẹ ọ ṣ ị ụ) when a page has them.
import "@fontsource/noto-sans/400.css";
import "@fontsource/noto-sans/700.css";
import "./globals.css";

import { NavLinks } from "@/components/NavLinks";
import { WhatsAppButton } from "@/components/WhatsAppButton";

export const metadata: Metadata = {
  title: { default: "ShineEye: fake INEC website detection", template: "%s · ShineEye" },
  description:
    "ShineEye finds websites that impersonate Nigeria's electoral commission (INEC), groups them into campaigns and tracks takedowns.",
  formatDetection: { telephone: false, email: false, address: false },
  referrer: "no-referrer",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <a className="skip-link" href="#main">Skip to content</a>
        <header className="site-header">
          <div className="wrap">
            <p className="brand">
              <Link href="/" prefetch={false}>ShineEye</Link>
              <span className="tagline">Fake INEC website detection</span>
            </p>
            <WhatsAppButton />
            <nav aria-label="Main">
              <NavLinks />
            </nav>
          </div>
        </header>
        <main id="main" className="wrap" tabIndex={-1}>
          {children}
        </main>
        <footer className="site-footer">
          <div className="wrap">
            <p>
              ShineEye is an independent project, not an INEC service. Always check election information on INEC&apos;s
              official websites, listed under <Link href="/official-links" prefetch={false}>Official INEC links</Link>.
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
