import { explain, scoreDomain, verdict } from "./scorer.js";

const TITLES = {
  official: "Official INEC website",
  danger: "Likely a fake INEC website",
  caution: "Be careful: this address looks like INEC",
  none: "No signs of INEC impersonation",
};

const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
let host = "";
try {
  const u = new URL(tab?.url || "");
  if (u.protocol === "http:" || u.protocol === "https:") host = u.hostname;
} catch { /* chrome:// pages and the like */ }

const title = document.getElementById("title");
if (!host) {
  title.textContent = "Open a website to check its address";
} else {
  const result = scoreDomain(host);
  const level = verdict(result);
  title.textContent = TITLES[level];
  document.body.dataset.level = level;
  document.getElementById("address").textContent =
    level === "official" ? result.domain : result.domain.replaceAll(".", "[.]");
  if (level === "none") {
    document.getElementById("reasons").outerHTML =
      '<p class="small">This only means the address does not look like INEC. It does not mean the site is safe.</p>';
  } else if (level !== "official") {
    const list = document.getElementById("reasons");
    for (const reason of result.reasons) {
      const li = document.createElement("li");
      li.textContent = explain(reason);
      list.append(li);
    }
  }
}
