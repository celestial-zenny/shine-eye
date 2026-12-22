"""The frozen evaluation sets are reproducible and the evaluation runs offline."""

import hashlib
import importlib.util
from pathlib import Path

EVAL = Path(__file__).resolve().parent.parent / "eval"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"eval_{name}", EVAL / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _sums() -> dict[str, str]:
    lines = (EVAL / "SHA256SUMS").read_text().splitlines()
    return {Path(name).name: digest for digest, name in (line.split() for line in lines)}


def test_committed_sets_match_their_checksums():
    sums = _sums()
    for name in ("domains.csv", "messages.csv", "negation.csv", "condemnation.csv", "quoted.csv", "live_fp.csv"):
        assert hashlib.sha256((EVAL / name).read_bytes()).hexdigest() == sums[name], name


def test_builders_reproduce_the_frozen_sets(tmp_path, monkeypatch):
    sums = _sums()
    for builder, name in (("build_domain_set", "domains.csv"), ("build_message_set", "messages.csv"),
                          ("build_negation_set", "negation.csv"),
                          ("build_condemnation_set", "condemnation.csv"),
                          ("build_quoted_set", "quoted.csv")):
        module = _load(builder)
        monkeypatch.setattr(module, "OUT", tmp_path / name)
        module.main()
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == sums[name], name


def test_evaluation_runs_offline_and_never_flags_official_domains():
    run = _load("run_eval")
    domains = run.eval_domains(EVAL / "domains.csv")
    messages = run.eval_messages(EVAL / "messages.csv")
    assert domains["genuine_flagged"] == []
    assert domains["overall"]["n"] == 319 and messages["overall"]["n"] == 88
    for result in (domains, messages):
        m = result["overall"]
        assert m["tp"] + m["fp"] + m["fn"] + m["tn"] == m["n"]
    assert "ShineEye" in run.render(domains, messages)
    negation = run.eval_negation(EVAL / "negation.csv")
    assert negation["overall"]["n"] == 38 and negation["warnings"] == 21
    assert "Negation" in run.render_negation(negation)
    condemnation = run.eval_negation(EVAL / "condemnation.csv")
    assert condemnation["overall"]["n"] == 40 and condemnation["warnings"] == 22
    quoted = run.eval_negation(EVAL / "quoted.csv")
    assert quoted["overall"]["n"] == 38 and quoted["warnings"] == 22


def test_wilson_interval():
    run = _load("run_eval")
    low, high = run.wilson(9, 10)
    assert 0.59 < low < 0.6 and 0.98 < high < 0.99
    assert run.wilson(0, 0) is None


def test_dashboard_accuracy_json_is_current_and_names_nothing():
    """dashboard/lib/accuracy.json is what run_eval.py writes now, and holds counts only."""
    import json
    import re

    run = _load("run_eval")
    results = {"domains": run.eval_domains(EVAL / "domains.csv"),
               "messages": run.eval_messages(EVAL / "messages.csv"),
               "negation": run.eval_negation(EVAL / "negation.csv"),
               "condemnation": run.eval_negation(EVAL / "condemnation.csv"),
               "quoted": run.eval_negation(EVAL / "quoted.csv"),
               "live_fp": run.eval_domains(EVAL / "live_fp.csv")}
    committed = json.loads(run.DASHBOARD_JSON.read_text(encoding="utf-8"))
    assert committed == json.loads(json.dumps(run.dashboard_summary(results))), \
        "run python eval/run_eval.py and commit dashboard/lib/accuracy.json"
    text = run.DASHBOARD_JSON.read_text(encoding="utf-8")
    for s in re.findall(r'"([^"]*)"', text):
        if not s.startswith("eval/"):
            assert not re.search(r"[a-z0-9-]\.[a-z]{2,}", s, re.I), s
