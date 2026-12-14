// Reads a JSON array of domains on stdin, prints [{domain, score, reasons}] (used by tests/test_extension.py).
import { scoreDomain } from "../scorer.js";

let input = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (chunk) => (input += chunk));
process.stdin.on("end", () => {
  const out = JSON.parse(input).map((d) => {
    const r = scoreDomain(d);
    return { domain: d, score: r.score, reasons: r.reasons };
  });
  process.stdout.write(JSON.stringify(out));
});
