"""The browser extension (extension/): same rules and same scores as the Python scorer, and a manifest
that asks for as little as possible. The JavaScript checks need Node; they skip without it."""

from __future__ import annotations

import csv
import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from shineeye_hunter.scorer import WATCHLIST, score_domain

ROOT = Path(__file__).resolve().parents[1]
EXT = ROOT / "extension"
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed")


def test_rules_js_is_generated_from_the_python_scorer():
    import importlib.util

    spec = importlib.util.spec_from_file_location("build_rules", EXT / "build_rules.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert (EXT / "rules.js").read_text(encoding="utf-8") == module.render(), \
        "extension/rules.js is out of date: run python extension/build_rules.py"


def test_dashboard_check_page_uses_the_extension_scorer_unchanged():
    copy = EXT.parent / "dashboard" / "lib" / "linkcheck"
    for name in ("rules.js", "scorer.js", "punycode.js"):
        assert (copy / name).read_bytes() == (EXT / name).read_bytes(), \
            f"dashboard/lib/linkcheck/{name} differs from the extension's: run python extension/build_rules.py"


def test_manifest_asks_for_little_and_loads_nothing_remote():
    manifest = json.loads((EXT / "manifest.json").read_text())
    assert manifest["manifest_version"] == 3
    assert set(manifest["permissions"]) == {"webNavigation", "storage", "activeTab"}
    assert "host_permissions" not in manifest and "content_scripts" not in manifest
    csp = manifest["content_security_policy"]["extension_pages"]
    assert "script-src 'self'" in csp and "connect-src 'none'" in csp
    for page in ("warning.html", "popup.html"):
        assert "http" not in (EXT / page).read_text().split("<body")[0]  # no remote scripts or styles
    for script in EXT.glob("*.js"):
        text = script.read_text()
        assert "fetch(" not in text and "XMLHttpRequest" not in text, script.name


def domains() -> list[str]:
    out = [r["domain"] for name in ("domains.csv", "live_fp.csv")
           for r in csv.DictReader(open(ROOT / "eval" / name, encoding="utf-8"))]
    rng = random.Random(7)
    out += rng.sample(sorted(WATCHLIST), 200) + [f"www.{d}" for d in rng.sample(sorted(WATCHLIST), 50)]
    out += ["inec.go.cr", "x.inec.gob.pa", "inec.gov.uk", "inec.gob.ng", "vaccinecentre-pvc.xyz", "inecng.com"]
    words = ["inec", "inecnigeria", "registration", "recruitment", "election", "register", "nigeria",
             "portal", "voter", "pvc", "cvr", "irev", "adhoc", "online", "verify", "1nec", "lnec", "machine"]
    alpha = "abcdefghijklmnopqrstuvwxyz0-"

    def mutate(word):
        w = list(word)
        for _ in range(rng.randint(0, 2)):
            i = rng.randrange(len(w) + 1)
            op = rng.random()
            if op < 0.33 and w:
                w[min(i, len(w) - 1)] = rng.choice(alpha)
            elif op < 0.66:
                w.insert(i, rng.choice(alpha))
            elif w:
                del w[min(i, len(w) - 1)]
        return "".join(w) or "x"

    tlds = ["org", "com", "ng", "com.ng", "xyz", "online", "netlify.app", "gov.ng", "top", "info"]
    for _ in range(1500):
        parts = [mutate(rng.choice(words)) for _ in range(rng.randint(1, 3))]
        out.append(rng.choice(["-", "", ".", "_"]).join(parts) + "." + rng.choice(tlds))
    return out + ["xn--necnigeria-w2i.org", "іnecnigeria.org", "INEC-PVC.XYZ.", "*.inec.gov.ng", "a.b.gvly.xyz"]


@needs_node
def test_javascript_scores_match_python_exactly():
    hosts = domains()
    result = subprocess.run([NODE, str(EXT / "test" / "score_cli.mjs")], input=json.dumps(hosts),
                            capture_output=True, text=True, check=True, timeout=120)
    js = json.loads(result.stdout)
    mismatches = [(h, score_domain(h).score, score_domain(h).reasons, j["score"], j["reasons"])
                  for h, j in zip(hosts, js)
                  if (score_domain(h).score, score_domain(h).reasons) != (j["score"], j["reasons"])]
    assert len(js) == len(hosts) > 1500
    assert mismatches == []


@needs_node
def test_javascript_unit_tests():
    result = subprocess.run([NODE, "--test", str(EXT / "test" / "scorer.test.mjs")],
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
