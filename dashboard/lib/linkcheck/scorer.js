// INEC-impersonation risk score for a domain (0-100): a line-by-line port of
// shineeye_hunter/scorer.py. The rules come from rules.js, generated from the Python scorer, and
// tests/test_extension.py checks that both give the same score and reasons on every test domain.
// Everything runs in the browser: no request ever leaves it.

import { decodePunycode } from "./punycode.js";
import { RULES } from "./rules.js";

const WHITELIST = RULES.whitelist;
const SUSPICIOUS_TLDS = new Set(RULES.suspiciousTlds);
const MULTI_SUFFIXES = new Set(RULES.multiSuffixes);
const TOKEN_SPLIT = /[.\-_]+/;

export const FLAG_THRESHOLD = RULES.flagThreshold;

export function normalize(domain) {
  let d = String(domain).trim().toLowerCase().replace(/\.+$/, "");
  if (d.startsWith("*.")) d = d.slice(2);
  if (d.includes("xn--")) {
    d = d.split(".").map((label) => {
      if (!label.startsWith("xn--")) return label;
      try {
        return decodePunycode(label.slice(4));
      } catch {
        return label;
      }
    }).join(".");
  }
  return d;
}

export function skeleton(text) {
  const mapped = Array.from(text, (ch) => RULES.unicodeConfusables[ch] ?? ch).join("");
  return mapped.normalize("NFKD").replace(/\p{Mn}/gu, "");
}

export function splitDomain(domain) {
  const labels = domain.split(".");
  if (labels.length >= 3 && MULTI_SUFFIXES.has(labels.slice(-2).join("."))) {
    return [labels.slice(-3).join("."), labels.slice(-2).join(".")];
  }
  if (labels.length >= 2) return [labels.slice(-2).join("."), labels[labels.length - 1]];
  return [domain, ""];
}

function matchesSuffix(domain, suffixes) {
  for (const suffix of suffixes) {
    if (domain === suffix || domain.endsWith("." + suffix)) return suffix;
  }
  return null;
}

export function isWhitelisted(domain) {
  return matchesSuffix(normalize(domain), WHITELIST) !== null;
}

function lookalike(token) {
  return Array.from(token, (ch) => RULES.asciiLookalikes[ch] ?? ch).join("");
}

function collapseRepeats(token) {
  return token.replace(/(.)\1+/gu, "$1");
}

export function levenshtein(a, b) {
  const s = Array.from(a);
  const t = Array.from(b);
  let prev = Array.from({ length: t.length + 1 }, (_, j) => j);
  for (let i = 1; i <= s.length; i++) {
    const cur = [i];
    for (let j = 1; j <= t.length; j++) {
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (s[i - 1] === t[j - 1] ? 0 : 1));
    }
    prev = cur;
  }
  return prev[t.length];
}

function lcs(a, b) {
  let prev = new Array(b.length + 1).fill(0);
  for (let i = 1; i <= a.length; i++) {
    const cur = [0];
    for (let j = 1; j <= b.length; j++) {
      cur[j] = a[i - 1] === b[j - 1] ? prev[j - 1] + 1 : Math.max(prev[j], cur[j - 1]);
    }
    prev = cur;
  }
  return prev[b.length];
}

// rapidfuzz fuzz.ratio: normalized Indel similarity x 100.
function ratio(a, b) {
  const total = a.length + b.length;
  return total === 0 ? 100 : (100 * 2 * lcs(a, b)) / total;
}

// rapidfuzz fuzz.partial_ratio: best ratio of the shorter string against every window of the longer
// one, including the partial windows at both ends.
export function partialRatio(s1, s2) {
  const a = Array.from(s1);
  const b = Array.from(s2);
  if (a.length === 0 || b.length === 0) return 0;
  if (a.length === b.length) return Math.max(partialOneWay(a, b), partialOneWay(b, a));
  return a.length < b.length ? partialOneWay(a, b) : partialOneWay(b, a);
}

function partialOneWay(needle, hay) {
  const m = needle.length;
  let best = 0;
  for (let i = 1; i < m; i++) best = Math.max(best, ratio(needle, hay.slice(0, i)));
  for (let i = 0; i + m <= hay.length; i++) best = Math.max(best, ratio(needle, hay.slice(i, i + m)));
  for (let i = hay.length - m + 1; i < hay.length; i++) best = Math.max(best, ratio(needle, hay.slice(i)));
  return best;
}

const INE_WORDS = [...RULES.ineWords].sort((x, y) => y.length - x.length);
const GOVERNMENT_LABELS = new Set(RULES.governmentLabels);

function withoutIneWords(token) {
  for (const word of INE_WORDS) token = token.replaceAll(word, " ");
  return token;
}

function nigeriaContext(tokens) {
  for (const token of tokens) {
    if (RULES.nigeriaContext.includes(token)) return true;
    if (token.startsWith("inec") && RULES.nigeriaContext.some((w) => token.slice(4).startsWith(w))) return true;
  }
  return false;
}

export function foreignGovernment(domain) {
  const labels = domain.split(".");
  const n = labels.length;
  if (n >= 3 && GOVERNMENT_LABELS.has(labels[n - 2]) && labels[n - 1].length === 2 && labels[n - 1] !== "ng") {
    return labels.slice(-2).join(".");
  }
  return null;
}

function watchlistMatch(domain) {
  const labels = domain.split(".");
  for (let i = 0; i < labels.length - 1; i++) {
    const name = labels.slice(i).join(".");
    const hit = Object.hasOwn(RULES.watchlist, name) ? RULES.watchlist[name] : null;
    if (hit) return [name, hit[0], hit[1]];
  }
  return null;
}

function brandSignal(tokens, hasContext, barePoints = 40) {
  let best = [0, null];
  for (const token of tokens) {
    const look = collapseRepeats(lookalike(token));
    let hit;
    if (token.startsWith("inec")) {
      hit = barePoints < 40
        ? [barePoints, `brand 'inec' in '${token}', with no Nigeria or election words`]
        : [40, `brand 'inec' in '${token}'`];
    } else if (look.startsWith("inec")) hit = [35, `homoglyph/typo of 'inec' in '${token}'`];
    else if (token.includes("inec") && !withoutIneWords(token).includes("inec")) continue;
    else if (token.includes("inec")) hit = [hasContext ? 25 : 10, `embedded 'inec' in '${token}'`];
    else if (hasContext && Array.from(token).length >= 4 && levenshtein(Array.from(token).slice(0, 4).join(""), "inec") === 1) {
      hit = [25, `one-letter typo of 'inec' in '${token}'`];
    } else continue;
    if (hit[0] > best[0]) best = hit;
  }
  return best;
}

function keywordMatches(word, token) {
  if (token.includes(word)) return true;
  return (
    word.length >= RULES.fuzzyMinLen &&
    Array.from(token).length >= word.length - 1 &&
    partialRatio(word, token) >= RULES.fuzzyCutoff
  );
}

function keywordSignal(tokens) {
  const found = new Map();
  for (const token of tokens) {
    for (const [name, { weight, spellings }] of Object.entries(RULES.keywords)) {
      if (!found.has(name) && spellings.some((w) => keywordMatches(w, token))) found.set(name, weight);
    }
  }
  let sum = 0;
  for (const w of found.values()) sum += w;
  return [Math.min(RULES.keywordCap, sum), [...found.keys()].sort()];
}

function similaritySignal(domain) {
  const labels = domain.split(".");
  let best = [0, null];
  for (const target of RULES.levenshteinTargets) {
    const n = target.split(".").length;
    const candidates = new Set([domain, labels.slice(-n).join(".")]);
    for (const candidate of candidates) {
      const dist = levenshtein(candidate, target);
      if (dist === 0 || dist > 3) continue;
      const points = { 1: 35, 2: 30, 3: 20 }[dist];
      if (points > best[0]) best = [points, `Levenshtein ${dist} from ${target}`];
    }
  }
  return best;
}

function embeddingSignal(domain) {
  const flat = domain.replace(/[.\-_]/g, "");
  const official = [...WHITELIST].sort((x, y) => y.length - x.length || (x < y ? -1 : 1));
  for (const name of official) {
    if (flat.includes(name.replaceAll(".", ""))) return [25, `contains official name '${name}'`];
  }
  return [0, null];
}

export function scoreDomain(raw) {
  const domain = normalize(raw);
  if (!domain) return { domain: raw, score: 0, reasons: ["empty"], official: false };

  if (matchesSuffix(domain, WHITELIST)) {
    return { domain, score: 0, reasons: ["official INEC domain (whitelisted)"], official: true };
  }
  const bad = matchesSuffix(domain, RULES.knownBad);
  if (bad) return { domain, score: 100, reasons: [`known malicious domain '${bad}'`], official: false };
  const government = foreignGovernment(domain);
  if (government) {
    return { domain, score: 0, reasons: [`government domain of another country (.${government})`], official: false };
  }

  const reasons = [];
  let score = 0;

  const ascii = skeleton(domain);
  if (ascii !== domain) {
    score += 10;
    reasons.push("+10 Unicode homoglyphs (IDN)");
  }
  const tokens = ascii.split(TOKEN_SPLIT).filter(Boolean);
  const [kwPoints, words] = keywordSignal(tokens);
  const nigeria = nigeriaContext(tokens);

  const freeHost = matchesSuffix(ascii, RULES.freeHosts);
  const hosted = Boolean(freeHost && ascii !== freeHost);
  const tld = splitDomain(ascii)[1].split(".").pop();
  const cheap = !hosted && SUSPICIOUS_TLDS.has(tld);
  const listed = watchlistMatch(ascii);
  const bare = words.length || nigeria || hosted || cheap || listed ? 40 : RULES.bareBrandPoints;

  let [points, reason] = brandSignal(tokens, words.length > 0 || nigeria, bare);
  if (reason) {
    score += points;
    reasons.push(`+${points} ${reason}`);
  }
  if (words.length) {
    score += kwPoints;
    reasons.push(`+${kwPoints} keywords: ${words.join(", ")}`);
  }

  if (hosted) {
    score += 15;
    reasons.push(`+15 free hosting subdomain (${freeHost})`);
  } else if (cheap) {
    score += 15;
    reasons.push(`+15 suspicious TLD .${tld}`);
  }

  [points, reason] = similaritySignal(ascii);
  if (reason) {
    score += points;
    reasons.push(`+${points} ${reason}`);
  }
  [points, reason] = embeddingSignal(ascii);
  if (reason) {
    score += points;
    reasons.push(`+${points} ${reason}`);
  }
  if (listed) {
    score += RULES.watchlistPoints;
    reasons.push(`+${RULES.watchlistPoints} watchlist: '${listed[0]}' is a ${listed[2]} of '${listed[1]}'`);
  }
  return { domain, score: Math.min(100, score), reasons, official: false };
}

// What the extension does with a score: "official" (green), "danger" (warning page), "caution"
// (amber badge), or "none". 60+ matches the bot's DANGEROUS line; 40+ is the hunter's flag line.
export const DANGER_THRESHOLD = 60;

export function verdict(result) {
  if (result.official) return "official";
  if (result.score >= DANGER_THRESHOLD) return "danger";
  if (result.score >= FLAG_THRESHOLD) return "caution";
  return "none";
}

const KIND_WORDS = RULES.watchlistKinds;

// The scorer's reasons in plain words, for people who are not security experts.
const PLAIN = [
  [/^known malicious domain '(.+)'$/, () => "It is a known scam website."],
  [/Unicode homoglyphs/, () => "It uses look-alike letters from other alphabets to imitate a real address."],
  [/^brand 'inec' in '.+', with no Nigeria or election words$/, () => "It starts with “inec”, but nothing else in it points to Nigeria or the election. It may be another organisation with the same initials."],
  [/^brand 'inec' in/, () => "It uses the name INEC, but INEC does not run it."],
  [/^government domain of another country \((.+)\)$/, (m) => `It is a government address of another country (${m[1]}), not a Nigerian one.`],
  [/^watchlist: '(.+)' is a (.+) of '(.+)'$/, (m) => `It is a near copy of the real address ${m[3]}: ${KIND_WORDS[m[2]] ?? m[2]}.`],
  [/^homoglyph\/typo of 'inec' in '(.+)'$/, (m) => `It misspells INEC (“${m[1]}”) to look like it.`],
  [/^embedded 'inec' in '(.+)'$/, (m) => `It hides “inec” inside another word (“${m[1]}”).`],
  [/^one-letter typo of 'inec' in '(.+)'$/, (m) => `It is one letter away from INEC (“${m[1]}”).`],
  [/^keywords: (.+)$/, (m) => `It uses election words that scams use as bait: ${m[1].toUpperCase()}.`],
  [/^free hosting subdomain \((.+)\)$/, (m) => `It is on a free website service (${m[1]}), not on an INEC server.`],
  [/^suspicious TLD (\..+)$/, (m) => `It ends in ${m[1]}, an ending scam sites often use. INEC uses .org and .ng.`],
  [/^Levenshtein (\d) from (.+)$/, (m) => `It is ${m[1]} letter${m[1] === "1" ? "" : "s"} away from the real address ${m[2]}.`],
  [/^contains official name '(.+)'$/, (m) => `It copies the real address ${m[1]} into a different website's address.`],
];

export function explain(reason) {
  const text = reason.replace(/^\+\d+ /, "");
  for (const [pattern, say] of PLAIN) {
    const m = text.match(pattern);
    if (m) return say(m);
  }
  return text;
}
