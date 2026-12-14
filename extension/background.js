// Scores the address of every page you open, on this device only. Official INEC sites get a green
// tick; likely fakes (60+) are stopped by a warning page before they load; doubtful ones (40-59) get
// an amber "!" on the toolbar icon. Nothing is stored except the sites you chose to open anyway, and
// only until the browser closes (storage.session).

import { scoreDomain, verdict } from "./scorer.js";

const BADGES = {
  official: { text: "✓", color: "#0b7a4b" },
  caution: { text: "!", color: "#b26a00" },
  danger: { text: "!", color: "#b3261e" },
  none: { text: "", color: "#00000000" },
};

export function hostOf(url) {
  try {
    const u = new URL(url);
    return u.protocol === "http:" || u.protocol === "https:" ? u.hostname : null;
  } catch {
    return null;
  }
}

async function allowed(host) {
  const { allowed = [] } = await chrome.storage.session.get("allowed");
  return allowed.includes(host);
}

async function setBadge(tabId, level) {
  const badge = BADGES[level];
  await chrome.action.setBadgeText({ tabId, text: badge.text });
  if (badge.text) await chrome.action.setBadgeBackgroundColor({ tabId, color: badge.color });
}

chrome.webNavigation.onBeforeNavigate.addListener(async (details) => {
  if (details.frameId !== 0) return;
  const host = hostOf(details.url);
  if (!host) return;
  const result = scoreDomain(host);
  const level = verdict(result);
  if (level === "danger" && !(await allowed(host))) {
    const warning = chrome.runtime.getURL(`warning.html?url=${encodeURIComponent(details.url)}`);
    await chrome.tabs.update(details.tabId, { url: warning });
    return;
  }
  await setBadge(details.tabId, level);
});

chrome.webNavigation.onCommitted.addListener(async (details) => {
  if (details.frameId !== 0) return;
  const host = hostOf(details.url);
  if (host) await setBadge(details.tabId, verdict(scoreDomain(host)));
});
