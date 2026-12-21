import type { NextConfig } from "next";

// Screenshots and evidence packs come from the Supabase storage bucket; nothing else is loaded from elsewhere.
const supabase = (() => {
  try {
    return process.env.SUPABASE_URL ? new URL(process.env.SUPABASE_URL).origin : "";
  } catch {
    return "";
  }
})();

const policy = (formAction: string, connect = "'self'") => [
  "default-src 'self'",
  // Next.js inlines its bootstrap script; there is no third-party script on any page.
  "script-src 'self' 'unsafe-inline'",
  "style-src 'self' 'unsafe-inline'",
  `img-src 'self' data: ${supabase}`.trim(),
  "font-src 'self'",
  `connect-src ${connect}`,
  "object-src 'none'",
  "base-uri 'self'",
  `form-action ${formAction}`,
  "frame-ancestors 'none'",
].join("; ");
// Only the private /review page has forms (posted back to this site).
const csp = policy("'none'");
const reviewCsp = policy("'self'");
// The trainer and the link checker run entirely in the browser and must never send anything.
const learnCsp = policy("'none'", "'none'");

const nextConfig: NextConfig = {
  // The Docker image (Azure Container Apps) runs Next's self-contained server; Vercel builds as usual.
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  poweredByHeader: false,
  reactStrictMode: true,
  async headers() {
    const headers = [
      { key: "Referrer-Policy", value: "no-referrer" },
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), interest-cohort=()" },
    ];
    // The dev server needs eval for hot reload, so the CSP applies to production builds only.
    const production = process.env.NODE_ENV === "production";
    const withCsp = (value: string) => (production ? [...headers, { key: "Content-Security-Policy", value }] : headers);
    return [
      { source: "/((?!review).*)", headers: withCsp(csp) },
      // Listed after the catch-all so its policy wins for these paths.
      { source: "/learn", headers: withCsp(learnCsp) },
      { source: "/check", headers: withCsp(learnCsp) },
      // The signed official list: anyone may fetch it from anywhere (no cookies are involved).
      { source: "/registry.json", headers: [{ key: "Access-Control-Allow-Origin", value: "*" },
                                            { key: "Cache-Control", value: "public, max-age=300" }] },
      { source: "/registry.json.sig", headers: [{ key: "Access-Control-Allow-Origin", value: "*" },
                                                { key: "Cache-Control", value: "public, max-age=300" }] },
      { source: "/learn/:path*", headers: withCsp(learnCsp) },
      {
        source: "/review",
        headers: [...withCsp(reviewCsp), { key: "Cache-Control", value: "no-store" },
                  { key: "X-Robots-Tag", value: "noindex, nofollow" }],
      },
    ];
  },
};

export default nextConfig;
