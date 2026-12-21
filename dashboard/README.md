# ShineEye dashboard

The public view of ShineEye's detection work, for INEC, fact-checkers, journalists and hackathon
judges. Citizens check links through the WhatsApp bot. Every page has a "Check a link on WhatsApp"
button for that. `/check` also checks an address in the visitor's own browser, with the extension's
scorer copied byte for byte into `lib/linkcheck/` by `python extension/build_rules.py`. It sends nothing
(CSP `connect-src 'none'`) and never opens the page, and "no signs found" is never called safe.

| Page | Shows |
| --- | --- |
| `/` Overview | Flagged domains, confirmed fakes, campaigns and sites taken down; newest flagged domains; new flagged domains per day (last 30 days, Nigerian time) |
| `/campaigns` | Groups of sites built from one phishing kit, with confidence and shared signals |
| `/campaigns/C<id>` | Member sites with screenshot, status, risk and kit fingerprint; the links between them |
| `/takedowns` | Sites two team members confirmed as fake: confirmed / reported / taken down, and the evidence pack PDF |
| `/official-links` | The official INEC links registry the bot trusts, including whether each has been confirmed on INEC's site yet |
| `/check` | Paste a link or message: each address is scored in the browser (official, dangerous, suspicious, or "no warning signs found", which is never called safe). Sends nothing |
| `/learn` | "Spot the fake": 5 real-or-fake questions per group, in the browser, English or Pidgin. Sends nothing; best score in `localStorage` |
| `/learn/results` | Per question: answers and share right from the WhatsApp quiz, "fewer than 10" under 10 answers |
| `/trends` | What people are checking: weekly counts per scam category and bot answer, "fewer than 10" under 10 |
| `/verify` | The newest signed checkpoint of the evidence ledger, and how to check a pack against it |
| `/review` | Private, reviewers only (email code sign-in): confirm, reject and dismiss. Not in the sitemap, blocked in robots.txt |

Data comes from Supabase Postgres, which `shineeye sync` fills from the local SQLite database (see the
main README). Public pages only read. `/review` writes, with the signed-in reviewer's own token and
row level security, into queues the hunter's sync applies (see the main README).

## Privacy and safety

- Only website data is published: domains, scores, reasons, screenshots, kit fingerprints, takedown
  status and evidence packs. Nothing about the people who use the WhatsApp bot is in the database.
- Suspect domains are shown defanged (`inec-pvc[.]xyz`) and never as links, so nobody lands on a
  phishing page from the dashboard. Screen readers read them as normal domains.
- The anon key is used on the server only. Row level security lets it SELECT and nothing else, and
  only from the public views (`public_domains`, `public_sites`): an address nobody has confirmed as
  fake comes back masked (`ine•••.org`) with its page, URL and screenshot hidden. The overview's
  letter-comb shows the newest confirmed fake, or a labelled made-up `.example` address.
- No analytics, session replay, cookies or third-party scripts. Fonts are self-hosted from
  `@fontsource-variable/noto-sans` and `@fontsource/atkinson-hyperlegible-mono`, so no font CDN is involved. Production responses send a strict
  Content-Security-Policy (only our own origin plus the Supabase storage origin for images),
  `Referrer-Policy: no-referrer` and `frame-ancestors 'none'`.
- The footer says ShineEye is an independent project, not an INEC service, and points to the
  official links.

## Slow connections and accessibility

- Pages are rendered on the server and cached for 60 seconds (ISR), and they work with JavaScript
  turned off. There is no client-side data fetching, and the chart is plain SVG, so no chart library
  is shipped.
- A first visit to the overview transfers about 240 kB (measured on a local production build), mostly
  the cached framework runtime. Fonts are 81 kB of it: one 60 kB Noto Sans file covers every weight
  and width, plus two 10 kB Atkinson Hyperlegible Mono files. Links don't prefetch other pages. Screenshots are 640×400 WebP thumbnails (a few kB
  each) that load lazily; the full PNG is one click away.
- Mobile first: single column at phone width, cards instead of wide tables, tap targets at least
  44 px.
- Accessibility: skip link, landmarks, `aria-current` in the navigation, a visible focus ring,
  status shown as text (never colour alone), and the chart has a text summary plus a "Show as a
  table" view. All colour pairs pass WCAG AA in light and dark mode.
- Styling is one plain stylesheet, `app/globals.css`. Colours and sizes are CSS variables at the top,
  so the designer can restyle without touching components.

## Design

The dashboard is laid out like an examiner's bench for forged web addresses.

- **The specimen** (overview, under the headline): the newest flagged address written one letter per
  box, like the boxed fields on an INEC registration form, under the real INEC address. Each column
  holds a real letter over a fake one, so a swapped letter stands out and a missing or extra letter
  shows as an empty dashed box. The boxes shrink to keep the address on one line (down to about 20 px
  on a phone) and wrap whole columns only for very long addresses. They are hidden from screen readers,
  which get the addresses and the caption as text, and can't be selected, so the flagged address can't
  be copied from them. `compareToOfficial` in `lib/format.ts` decides what to mark: a lookalike (at most
  3 edits from a genuine domain) gets letter pairs (`pairs`); an address that contains the name of a
  genuine site (`cvr-inecnigeria.online`) is shown alone with that name marked; anything else is
  unmarked. This is an explanation drawn by the dashboard, not part of ShineEye's score.
- **Overview sections:** "How to tell a real INEC website" (four checks, matching the bot's tips:
  official list, letter by letter, INEC never charges, never share BVN/PIN/OTP) and "How ShineEye finds
  a fake" (the four steps, numbered because they are a sequence).
- **Type:** Noto Sans for all text (it has ƙ ɗ ẹ ọ ṣ ị ụ), with headings at 75% width and heavy weight.
  Suspect and genuine domains and hashes use Atkinson Hyperlegible Mono, designed so l/I/1 and 0/O
  never look alike. It has no Nigerian letters, so it is never used for prose.
- **Colour:** brand greens and the gold spark as before, status colours matching the bot, and one new
  colour, indelible-ink violet (`--examiner`), used only for what the examiner found: marked
  characters, the bracket joining a campaign's sites, and its shared signals.
- **Guilloche:** the thin strip under the header (`public/guilloche.svg`) is the anti-forgery print
  used on PVCs and banknotes. It appears nowhere else.
- **Structure:** the overview's totals are a funnel (flagged, confirmed, taken down) with bars sized
  against all flagged domains; lists are ruled rows; takedowns are grouped in the order a fake moves
  through; only screenshots get a frame. Score bars carry a tick at 40, where "flagged" starts, and
  the score is always written out in text as well.

## Search engines and link previews

- Every page has its own title, description and, when `SHINEEYE_SITE_URL` is set, a canonical link.
  Set it to the one address you share: the same dashboard on Vercel and Azure would otherwise be two
  copies of one site. Without it there is no canonical link and the sitemap is empty.
- `app/robots.ts` allows everything and points to `app/sitemap.ts` (main pages plus every campaign).
- `app/opengraph-image.tsx` draws the link preview (real address over a one-letter fake) at build time,
  with no outside font or image.
- The layout adds JSON-LD (`WebSite`, published by ShineEye, about INEC) that says ShineEye is not INEC.
- No analytics or search-console scripts are added. If one is ever needed, verify by DNS record, not by
  a script on the page.
- Search volumes, rankings and backlinks were not measured: they need a data source we don't have.

## Set up

### 1. Supabase

1. Create a project (the free tier is enough).
2. Apply the migrations in `supabase/migrations/`, oldest first: paste each into the SQL editor, or run
   `supabase link` then `supabase db push` from this folder with the Supabase CLI. They create the tables, two views, read-only RLS
   policies and a public `evidence` storage bucket (PNG, WebP and PDF only, 20 MB max).
   `20261218000000_hunter_daily.sql` adds the hunter's daily totals for the stats strip. Until it is applied,
   the strip stays hidden and `shineeye sync` prints a warning but still syncs everything else.
3. From Project Settings > API, note the project URL, the anon (publishable) key and the
   service_role (secret) key.

### 2. Push data

On the machine running the hunter (never on Vercel):

```bash
export SUPABASE_URL=https://<project>.supabase.co
export SUPABASE_SERVICE_ROLE_KEY=<service key>
shineeye sync
```

### 3. Vercel

1. Import the GitHub repository in Vercel and set **Root Directory** to `dashboard`. The framework
   preset is detected as Next.js.
2. Add these environment variables (Production and Preview):

   | Variable | Value |
   | --- | --- |
   | `SUPABASE_URL` | the project URL |
   | `SUPABASE_ANON_KEY` | the anon key, **not** the service key |
   | `SHINEEYE_WHATSAPP_NUMBER` | the bot's number in international format, digits only, e.g. `2348012345678` |

3. Deploy. New data appears within a minute of each sync.

If the WhatsApp number is missing or not a valid international number, the button is left out and
the server logs a warning, so set it before the demo.

## Develop

```bash
cd dashboard
cp .env.example .env.local   # fill in the values
npm install
npm run dev                  # http://localhost:3000
npm test                     # helper unit tests (Node's test runner)
npm run typecheck
npm run build
```

Without `SUPABASE_URL` and `SUPABASE_ANON_KEY`, pages render with a "data source is not configured"
notice instead of failing.

## Layout

```
app/
  layout.tsx            header with the WhatsApp button and navigation, footer
  page.tsx              overview
  campaigns/page.tsx    campaign list
  campaigns/[id]/       campaign detail
  takedowns/page.tsx    confirmed fakes and evidence packs
  official-links/       official INEC links registry
  globals.css           all styling (tokens at the top)
components/             WhatsAppButton, NavLinks, Domain (defanged), StatusBadge + ScoreMeter, SiteCard,
                        DetectionsChart, Specimen (overview centrepiece), Funnel
public/guilloche.svg    the header's security-print strip
lib/data.ts             server-only reads from Supabase's REST API
lib/format.ts           pure helpers (dates in WAT, wa.me link, day filling, domain comparison) with tests
supabase/migrations/    database schema
```

## Known limits

- Nothing has been deployed to a real Supabase project or Vercel yet. The migration is tested on a
  local PostgreSQL 16 with Supabase's roles stubbed. The pages were checked against a local
  stand-in for Supabase's REST API, filled by a real `shineeye sync` of synthetic data.
- "Live" means at most about a minute old. Pages are cached for 60 seconds and don't update while
  open, which keeps them light and avoids announcing changes to screen readers.
- The chart counts domains by the day ShineEye first saw them, not the day they were registered.
- Registry entries show "Not yet confirmed on INEC's own website" until someone fills in
  `last_checked` in `official_links.yaml`.
