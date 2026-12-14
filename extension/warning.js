import { explain, scoreDomain } from "./scorer.js";

const target = new URLSearchParams(location.search).get("url") || "";
let host = "";
try {
  const u = new URL(target);
  if (u.protocol === "http:" || u.protocol === "https:") host = u.hostname;
} catch { /* not a URL: nothing to open */ }

const result = scoreDomain(host);
// Written with dots as [.] so the address can't be copied as a working link by accident.
document.getElementById("address").textContent = result.domain.replaceAll(".", "[.]");
document.getElementById("score").textContent = String(result.score);
const list = document.getElementById("reasons");
for (const reason of result.reasons) {
  const li = document.createElement("li");
  li.textContent = explain(reason);
  list.append(li);
}

document.getElementById("back").addEventListener("click", () => {
  if (history.length > 1) history.back();
  else location.replace("https://inecnigeria.org/");
});
document.getElementById("continue").addEventListener("click", async () => {
  if (!host) return;
  const { allowed = [] } = await chrome.storage.session.get("allowed");
  await chrome.storage.session.set({ allowed: [...new Set([...allowed, host])] });
  location.replace(target);
});
