// The /check page: score web addresses in the browser with the extension's own scorer and the
// official INEC list it carries. Nothing typed here is sent anywhere.

import { explain, scoreDomain, verdict } from "./linkcheck/scorer.js";

export type Level = "official" | "danger" | "caution" | "none";
export type CheckResult = { host: string; level: Level; score: number; title: string; reasons: string[]; advice: string };

export const MAX_ADDRESSES = 5;

const TITLES: Record<Level, string> = {
  official: "Official INEC website",
  danger: "Dangerous: likely a fake INEC website",
  caution: "Suspicious: be careful",
  none: "No warning signs found. That does not mean it is safe.",
};

const ADVICE: Record<Level, string> = {
  official: "It is on INEC's own list. Even so, INEC never asks you to pay, or for your BVN, PIN or OTP.",
  danger: "Don't open it, pay or type anything into it. Warn the person who sent it.",
  caution: "Don't enter your details. Type inecnigeria.org yourself instead.",
  none:
    "This check reads the address only; it can't see the page. If the page asks for money, your BVN, NIN, PIN or " +
    "OTP, stop. For anything about the election, type inecnigeria.org yourself.",
};

const URL_RE = /\b(?:https?|hxxps?):\/\/[^\s<>"']+/gi;
const HOST_RE = /(?<![\w.@/-])((?:[a-z0-9\u00a1-\uffff-]+\.)+[a-z\u00a1-\uffff]{2,}|xn--[a-z0-9-]+(?:\.[a-z0-9-]+)+)(?![\w-])/gi;

/** Host names in what someone pasted: whole links first, then bare addresses. "[.]" and "hxxp" are undone. */
export function hostsIn(text: string): string[] {
  const clean = text.replace(/\[\.\]|\(\.\)|\[dot\]/gi, ".").replace(/\bhxxp/gi, "http").slice(0, 4000);
  const hosts: string[] = [];
  for (const m of clean.matchAll(URL_RE)) {
    try {
      hosts.push(new URL(m[0]).hostname);
    } catch {
      // not a URL after all
    }
  }
  const rest = clean.replace(URL_RE, " ");
  for (const m of rest.matchAll(HOST_RE)) hosts.push(m[1]);
  const seen = new Set<string>();
  return hosts
    .map((h) => h.toLowerCase().replace(/\.+$/, ""))
    .filter((h) => h && !seen.has(h) && (seen.add(h), true))
    .slice(0, MAX_ADDRESSES);
}

export function checkHost(host: string): CheckResult {
  const result = scoreDomain(host);
  const level = verdict(result) as Level;
  const reasons = level === "official" ? [] : result.reasons.map(explain);
  return { host: result.domain, level, score: result.score, title: TITLES[level], reasons, advice: ADVICE[level] };
}

export function check(text: string): CheckResult[] {
  return hostsIn(text).map(checkHost);
}
