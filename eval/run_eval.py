"""Run ShineEye on the frozen test sets and write eval/results.md and eval/results.json.

Offline: no network, no page scans, no models. What it measures:

* Domains (eval/domains.csv): the hunter's domain score, flagged at 40 or more
  (``shineeye_hunter.scorer.FLAG_THRESHOLD``). Positive = "fake". Genuine INEC and
  benign domains are negatives.
* Messages (eval/messages.csv): the WhatsApp bot's verdict with page scanning off
  (``Checker(scanner=None)``), so links count only through their domain score and
  the official registry. Positive = SUSPICIOUS or DANGEROUS. Also reports how often
  the reply language was detected correctly.
* Negation (eval/negation.csv): anti-scam warnings that must not be flagged and
  scams that use negation words themselves, with the same bot verdict.
* Condemnation (eval/condemnation.csv): warnings that describe a request only to
  condemn it ("anybody who asks you to pay is a scammer"), and scams using the same words.
* Quoted (eval/quoted.csv): warnings that describe a scam's request ("a fake link
  asking for a form fee"), and scams using the same words.
* Held-out domains (eval/live_fp.csv, frozen before the C3 precision fixes): lookalikes of
  inecnews.com and inec.gov.ng (not in domains.csv), "inec" with Nigeria words, ordinary words that
  contain "inec", other countries' INECs and unrelated "INEC" companies. Same flag rule.
* A naive baseline for both: flag anything containing "inec".

Precision/recall get Wilson 95% intervals. The sets are small and synthetic, so the
intervals are wide; read them before the point estimates.

It also writes dashboard/lib/accuracy.json for the dashboard's /accuracy page: the headline counts
and intervals only, with no domain, message text or example in it.

Run: python eval/run_eval.py
"""

from __future__ import annotations

import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from shineeye_hunter.bot.checker import Checker  # noqa: E402
from shineeye_hunter.scorer import FLAG_THRESHOLD, score_domain  # noqa: E402


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    if n == 0:
        return None
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def metrics(rows: list[dict], key: str = "pred") -> dict:
    tp = sum(1 for r in rows if r["positive"] and r[key])
    fn = sum(1 for r in rows if r["positive"] and not r[key])
    fp = sum(1 for r in rows if not r["positive"] and r[key])
    tn = sum(1 for r in rows if not r["positive"] and not r[key])
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * precision * recall / (precision + recall) if precision and recall else (0.0 if tp + fp and tp + fn else None)
    return {
        "n": len(rows), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": precision, "precision_ci": wilson(tp, tp + fp),
        "recall": recall, "recall_ci": wilson(tp, tp + fn),
        "f1": f1,
        "false_positive_rate": fp / (fp + tn) if fp + tn else None,
        "fpr_ci": wilson(fp, fp + tn),
    }


def eval_domains(path: Path) -> dict:
    rows = []
    for r in csv.DictReader(path.open(encoding="utf-8")):
        result = score_domain(r["domain"])
        rows.append({**r, "score": result.score, "reasons": result.reasons,
                     "positive": r["label"] == "fake", "pred": result.score >= FLAG_THRESHOLD,
                     "baseline": "inec" in r["domain"].lower()})
    by_cat = defaultdict(list)
    for r in rows:
        by_cat[(r["label"], r["category"])].append(r)
    return {
        "overall": metrics(rows), "baseline": metrics(rows, "baseline"),
        "by_category": {f"{lab}/{cat}": {"n": len(rs), "flagged": sum(r["pred"] for r in rs),
                                         "baseline_flagged": sum(r["baseline"] for r in rs)}
                        for (lab, cat), rs in sorted(by_cat.items())},
        "misses": [{"domain": r["domain"], "category": r["category"], "score": r["score"]}
                   for r in rows if r["positive"] and not r["pred"]],
        "false_alarms": [{"domain": r["domain"], "category": r["category"], "score": r["score"],
                          "reasons": r["reasons"]} for r in rows if not r["positive"] and r["pred"]],
        "genuine_flagged": [r["domain"] for r in rows if r["label"] == "genuine" and r["pred"]],
    }


def eval_messages(path: Path) -> dict:
    checker = Checker(scanner=None)
    rows = []
    for r in csv.DictReader(path.open(encoding="utf-8")):
        v = checker.check(r["text"])
        rows.append({**r, "verdict": v.verdict, "detected_language": v.language,
                     "rules": sorted(v.text.rules), "text_score": v.text.score,
                     "positive": r["label"] == "scam", "pred": v.verdict in ("SUSPICIOUS", "DANGEROUS"),
                     "baseline": "inec" in r["text"].lower()})
    by_lang = defaultdict(list)
    by_cat = defaultdict(list)
    for r in rows:
        by_lang[r["language"]].append(r)
        by_cat[(r["label"], r["category"])].append(r)
    verdicts = defaultdict(lambda: defaultdict(int))
    for r in rows:
        verdicts[r["label"]][r["verdict"]] += 1
    return {
        "overall": metrics(rows), "baseline": metrics(rows, "baseline"),
        "by_language": {lang: {**metrics(rs), "baseline": metrics(rs, "baseline"),
                               "language_detected": sum(r["detected_language"] == lang for r in rs)}
                        for lang, rs in sorted(by_lang.items())},
        "by_category": {f"{lab}/{cat}": {"n": len(rs), "flagged": sum(r["pred"] for r in rs)}
                        for (lab, cat), rs in sorted(by_cat.items())},
        "verdicts": {lab: dict(v) for lab, v in verdicts.items()},
        "misses": [{"id": r["id"], "language": r["language"], "category": r["category"], "verdict": r["verdict"],
                    "text_score": r["text_score"], "rules": r["rules"], "text": r["text"]}
                   for r in rows if r["positive"] and not r["pred"]],
        "false_alarms": [{"id": r["id"], "language": r["language"], "category": r["category"],
                          "verdict": r["verdict"], "text_score": r["text_score"], "rules": r["rules"], "text": r["text"]}
                         for r in rows if not r["positive"] and r["pred"]],
        "wrong_language": [{"id": r["id"], "language": r["language"], "detected": r["detected_language"]}
                           for r in rows if r["detected_language"] != r["language"]],
    }


def eval_negation(path: Path) -> dict:
    checker = Checker(scanner=None)
    rows = []
    for r in csv.DictReader(path.open(encoding="utf-8")):
        v = checker.check(r["text"])
        rows.append({**r, "verdict": v.verdict, "rules": sorted(v.text.rules), "text_score": v.text.score,
                     "positive": r["label"] == "scam", "pred": v.verdict in ("SUSPICIOUS", "DANGEROUS")})
    by_lang = defaultdict(list)
    for r in rows:
        by_lang[r["language"]].append(r)
    return {
        "overall": metrics(rows),
        "warnings_flagged": sum(1 for r in rows if not r["positive"] and r["pred"]),
        "warnings": sum(1 for r in rows if not r["positive"]),
        "scams_missed": sum(1 for r in rows if r["positive"] and not r["pred"]),
        "scams": sum(1 for r in rows if r["positive"]),
        "by_language": {lang: {"n": len(rs), "warnings_flagged": sum(1 for r in rs if not r["positive"] and r["pred"]),
                               "scams_missed": sum(1 for r in rs if r["positive"] and not r["pred"])}
                        for lang, rs in sorted(by_lang.items())},
        "errors": [{"id": r["id"], "language": r["language"], "label": r["label"], "verdict": r["verdict"],
                    "text_score": r["text_score"], "rules": r["rules"], "text": r["text"]}
                   for r in rows if r["positive"] != r["pred"]],
    }


def pct(x) -> str:
    return "n/a" if x is None else f"{100 * x:.1f}%"


def ci(c) -> str:
    return "" if c is None else f" ({100 * c[0]:.0f}–{100 * c[1]:.0f})"


def metric_row(name: str, m: dict) -> str:
    return (f"| {name} | {m['n']} | {m['tp']} | {m['fp']} | {m['fn']} | {pct(m['precision'])}{ci(m['precision_ci'])} | "
            f"{pct(m['recall'])}{ci(m['recall_ci'])} | {pct(m['f1'])} | {pct(m['false_positive_rate'])}{ci(m['fpr_ci'])} |")


HEAD = ("| Slice | n | TP | FP | FN | Precision (95% CI) | Recall (95% CI) | F1 | False alarm rate (95% CI) |\n"
        "|---|---|---|---|---|---|---|---|---|")


def render(d: dict, m: dict) -> str:
    out = ["# ShineEye evaluation results", "",
           "Generated by `python eval/run_eval.py` from the frozen sets in `eval/` (see `eval/README.md`).",
           "Synthetic data only. Page scanning off. Do not read these as real-world accuracy.", "",
           "## 1. Domain scoring (hunter)", "",
           f"Flag rule: domain score ≥ {FLAG_THRESHOLD}. Positive = generated lookalike. "
           "Negatives = INEC's own domains plus real benign domains.", "", HEAD,
           metric_row("ShineEye domain score", d["overall"]),
           metric_row("Baseline: contains \"inec\"", d["baseline"]), "",
           f"Official INEC domains flagged: {len(d['genuine_flagged'])} of 5.", "",
           "### By category", "", "| Label / category | n | ShineEye flagged | Baseline flagged |", "|---|---|---|---|"]
    for k, v in d["by_category"].items():
        out.append(f"| {k} | {v['n']} | {v['flagged']} | {v['baseline_flagged']} |")
    out += ["", "### Missed lookalikes", ""]
    out += [f"- `{x['domain']}` ({x['category']}, score {x['score']})" for x in d["misses"]] or ["None."]
    out += ["", "### False alarms", ""]
    out += [f"- `{x['domain']}` ({x['category']}, score {x['score']}): {'; '.join(x['reasons'])}"
            for x in d["false_alarms"]] or ["None."]
    out += ["", "## 2. Message verdicts (WhatsApp bot, scanning off)", "",
            "Positive = SUSPICIOUS or DANGEROUS. NO_SIGNS and SAFE count as not flagged.", "", HEAD,
            metric_row("ShineEye bot", m["overall"]), metric_row("Baseline: contains \"inec\"", m["baseline"])]
    for lang, v in m["by_language"].items():
        out.append(metric_row(f"bot, {lang}", v))
    out += ["", "Verdicts by true label: " + "; ".join(
        f"{lab}: " + ", ".join(f"{k} {n}" for k, n in sorted(v.items())) for lab, v in m["verdicts"].items()), "",
        "### Reply language detected correctly", "", "| Language | n | Correct |", "|---|---|---|"]
    for lang, v in m["by_language"].items():
        out.append(f"| {lang} | {v['n']} | {v['language_detected']} |")
    out += ["", "### By category", "", "| Label / category | n | Flagged |", "|---|---|---|"]
    for k, v in m["by_category"].items():
        out.append(f"| {k} | {v['n']} | {v['flagged']} |")
    out += ["", "### Missed scams", ""]
    out += [f"- {x['id']} [{x['language']}, {x['category']}] {x['verdict']}, text score {x['text_score']}, "
            f"rules {x['rules'] or '-'}: \"{x['text']}\"" for x in m["misses"]] or ["None."]
    out += ["", "### False alarms", ""]
    out += [f"- {x['id']} [{x['language']}, {x['category']}] {x['verdict']}, text score {x['text_score']}, "
            f"rules {x['rules']}: \"{x['text']}\"" for x in m["false_alarms"]] or ["None."]
    out.append("")
    return "\n".join(out)


def render_live(d: dict) -> str:
    out = ["## 6. Held-out domains (`live_fp.csv`, frozen before the C3 precision fixes)", "",
           "Written and frozen (SHA-256 in `SHA256SUMS`) before any C3 scoring change. Same flag rule as section 1.",
           "", HEAD, metric_row("ShineEye domain score", d["overall"]),
           metric_row("Baseline: contains \"inec\"", d["baseline"]), "",
           "### By category", "", "| Label / category | n | ShineEye flagged | Baseline flagged |", "|---|---|---|---|"]
    for k, v in d["by_category"].items():
        out.append(f"| {k} | {v['n']} | {v['flagged']} | {v['baseline_flagged']} |")
    out += ["", "### Missed lookalikes", ""]
    out += [f"- `{x['domain']}` ({x['category']}, score {x['score']})" for x in d["misses"]] or ["None."]
    out += ["", "### False alarms", ""]
    out += [f"- `{x['domain']}` ({x['category']}, score {x['score']}): {'; '.join(x['reasons'])}"
            for x in d["false_alarms"]] or ["None."]
    out.append("")
    return "\n".join(out)


def render_negation(n: dict, title: str = "## 3. Negation (held-out set, scanning off)",
                    blurb: str = "Warnings must stay unflagged; scams that use negation words must still be flagged.") -> str:
    out = [title, "", blurb, "", HEAD,
           metric_row("ShineEye bot", n["overall"]), "",
           f"Warnings flagged: {n['warnings_flagged']} of {n['warnings']}. "
           f"Scams missed: {n['scams_missed']} of {n['scams']}.", "",
           "| Language | n | Warnings flagged | Scams missed |", "|---|---|---|---|"]
    for lang, v in n["by_language"].items():
        out.append(f"| {lang} | {v['n']} | {v['warnings_flagged']} | {v['scams_missed']} |")
    out += ["", "### Errors", ""]
    out += [f"- {x['id']} [{x['language']}, {x['label']}] {x['verdict']}, text score {x['text_score']}, "
            f"rules {x['rules'] or '-'}: \"{x['text']}\"" for x in n["errors"]] or ["None."]
    out.append("")
    return "\n".join(out)


DASHBOARD_JSON = HERE.parent / "dashboard" / "lib" / "accuracy.json"

# What the /accuracy page shows, in this order. Counts and intervals only: never a domain or a message.
DASHBOARD_SETS = [
    ("domains", "Website addresses", "eval/domains.csv", "Fake INEC addresses against genuine and ordinary ones"),
    ("live_fp", "Held-out addresses", "eval/live_fp.csv",
     "Lookalikes and look-innocent addresses frozen before the December precision fixes"),
    ("messages", "Messages", "eval/messages.csv", "Scam and genuine messages in five languages, page scanning off"),
    ("negation", "Warnings that say \u201cdo not\u201d", "eval/negation.csv",
     "Anti-scam warnings that must not be flagged, and scams that use the same words"),
    ("condemnation", "Warnings that condemn a request", "eval/condemnation.csv",
     "\u201cAnyone who asks you to pay is a scammer\u201d, and scams that use the same words"),
    ("quoted", "Warnings that describe a scam", "eval/quoted.csv",
     "\u201cA fake link asking for a form fee\u201d, and scams that use the same words"),
]
KEEP = ("n", "tp", "fp", "fn", "tn", "precision", "precision_ci", "recall", "recall_ci")


def dashboard_summary(results: dict) -> dict:
    """The frozen results for the dashboard, stripped of every example."""
    def tidy(v):
        if isinstance(v, float):
            return round(v, 4)
        if isinstance(v, (list, tuple)):
            return [tidy(x) for x in v]
        return v
    sets = []
    for key, label, path, about in DASHBOARD_SETS:
        o = results[key]["overall"]
        entry = {"key": key, "label": label, "file": path, "about": about, **{k: tidy(o[k]) for k in KEEP}}
        if "baseline" in results[key]:
            b = results[key]["baseline"]
            entry["baseline"] = {k: tidy(b[k]) for k in ("precision", "recall", "fp")}
        sets.append(entry)
    return {"threshold": FLAG_THRESHOLD, "sets": sets}


def main() -> None:
    d = eval_domains(HERE / "domains.csv")
    m = eval_messages(HERE / "messages.csv")
    n = eval_negation(HERE / "negation.csv")
    c = eval_negation(HERE / "condemnation.csv")
    q = eval_negation(HERE / "quoted.csv")
    live = eval_domains(HERE / "live_fp.csv")
    (HERE / "results.json").write_text(
        json.dumps({"domains": d, "messages": m, "negation": n, "condemnation": c, "quoted": q, "live_fp": live},
                   indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
    results = {"domains": d, "messages": m, "negation": n, "condemnation": c, "quoted": q, "live_fp": live}
    DASHBOARD_JSON.write_text(json.dumps(dashboard_summary(results), indent=2, ensure_ascii=False) + "\n",
                              encoding="utf-8")
    (HERE / "results.md").write_text(
        render(d, m) + "\n" + render_negation(n) + "\n" + render_negation(
            c, "## 4. Condemned requests (held-out set, scanning off)",
            "Warnings that report a request only to condemn it must stay unflagged; scams using the same words "
            "must still be flagged.") + "\n" + render_negation(
            q, "## 5. Described scams (held-out set, scanning off)",
            "Warnings that describe what a scam asks for must stay unflagged; scams wrapped in the same words "
            "must still be flagged.") + "\n" + render_live(live), encoding="utf-8")
    for name, res in (("domains", d), ("messages", m), ("live_fp", live)):
        o, b = res["overall"], res["baseline"]
        print(f"{name}: precision {pct(o['precision'])} recall {pct(o['recall'])} false alarms {o['fp']}/{o['fp'] + o['tn']}"
              f" | baseline precision {pct(b['precision'])} recall {pct(b['recall'])}")
    print(f"negation: warnings flagged {n['warnings_flagged']}/{n['warnings']}, scams missed {n['scams_missed']}/{n['scams']}")
    print(f"condemnation: warnings flagged {c['warnings_flagged']}/{c['warnings']}, scams missed {c['scams_missed']}/{c['scams']}")
    print(f"quoted: warnings flagged {q['warnings_flagged']}/{q['warnings']}, scams missed {q['scams_missed']}/{q['scams']}")


if __name__ == "__main__":
    main()
