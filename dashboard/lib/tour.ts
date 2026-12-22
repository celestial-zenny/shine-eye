// The judge tour (/tour): six steps through ShineEye on one made-up address. Nothing here is real data,
// and the address ends in .example, a name reserved so it can never be a real website.

import bot from "./tour.json" with { type: "json" };
import { checkHost, type CheckResult } from "./check.ts";
import { EXAMPLE_DOMAIN } from "./specimen.ts";

export const TOUR_DOMAIN = EXAMPLE_DOMAIN;

export type TourStep = {
  id: string;
  title: string;
  /** One sentence under the picture: what the step shows. */
  caption: string;
  body: string[];
  /** Where to see the real thing. */
  link?: { href: string; label: string };
};

export const BOT_EXAMPLE = bot as { message: string; verdict: string; reply: string[] };

/** The address scored by the same code as /check and the browser extension, so the numbers are real. */
export function tourScore(): CheckResult {
  return checkHost(TOUR_DOMAIN);
}

/** "inecnigerla-pvc.example" -> "ine•••.example", the way the public dashboard shows an unreviewed flag. */
export function maskLikeDashboard(host: string): string {
  const dot = host.lastIndexOf(".");
  const ending = dot > 0 ? host.slice(dot) : "";
  return `${host.slice(0, 3)}•••${ending}`;
}

export function tourSteps(score: CheckResult = tourScore()): TourStep[] {
  return [
    {
      id: "certificate",
      title: "A fake site gets a certificate",
      caption: `A made-up certificate log entry for ${TOUR_DOMAIN}.`,
      body: [
        "Almost every new website gets an HTTPS certificate, and every certificate is written to public " +
          "Certificate Transparency logs within minutes. ShineEye's hunter reads those logs as they arrive.",
        "It never visits INEC's own systems and never contacts the new site at this stage.",
      ],
    },
    {
      id: "score",
      title: "The hunter scores the address",
      caption: `${TOUR_DOMAIN} scores ${score.score} out of 100 with the real scorer (flagged at 40).`,
      body: [
        "Each new address is compared with INEC's official domains: the name INEC, swapped or look-alike " +
          "letters, election bait words and cheap endings. Addresses scoring 40 or more are kept for review.",
        "Most are never fakes. That is why a person looks at every flag before anything else happens.",
      ],
      link: { href: "/check", label: "Score an address yourself on /check" },
    },
    {
      id: "review",
      title: "Two people review it",
      caption: `Until two reviewers confirm it, the public sees only ${maskLikeDashboard(TOUR_DOMAIN)}.`,
      body: [
        "A reviewer opens the flag on the private review page. One reviewer can dismiss a false alarm; " +
          "calling a site fake takes two different reviewers.",
        "Until then the public dashboard masks the address, so an innocent site is never named.",
      ],
      link: { href: "/accuracy", label: "See how often flags turn out right on /accuracy" },
    },
    {
      id: "campaign",
      title: "Fakes from the same kit are grouped",
      caption: "Sites that share a page layout, icon or hosting are shown together as one campaign.",
      body: [
        "Scammers reuse the same phishing kit on many addresses. Grouping them means one report can cover " +
          "a whole campaign, and a new address from a known kit is spotted quickly.",
      ],
      link: { href: "/campaigns", label: "Campaigns" },
    },
    {
      id: "takedown",
      title: "Evidence for the takedown",
      caption: "A confirmed fake gets an evidence pack and an entry in a signed, hash-chained ledger.",
      body: [
        "The pack holds the screenshot, the reasons and the registrar and host to send it to. Every flag, " +
          "review and status change goes into a ledger that anyone can check has not been altered.",
      ],
      link: { href: "/verify", label: "Check the ledger on /verify" },
    },
    {
      id: "voter",
      title: "A voter checks the link",
      caption: "The bot's real answer to a made-up message, as text (it also sends a voice note).",
      body: [
        "Anyone can forward a link, message or screenshot to the bot and get an answer in English, Pidgin, " +
          "Hausa, Yoruba, Igbo, Fulfulde or Efik/Ibibio. The bot keeps no messages and no phone numbers.",
      ],
      link: { href: "/learn", label: "Practise spotting fakes on /learn" },
    },
  ];
}
