"""eval/load_test.py runs against a local process only and reports per rate."""

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("uvicorn")
pytest.importorskip("fastapi")

SCRIPT = Path(__file__).parent.parent / "eval" / "load_test.py"


def test_load_test_runs_locally(tmp_path):
    spec = importlib.util.spec_from_file_location("load_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    out = tmp_path / "load.md"
    assert module.main(["--rates", "5", "--seconds", "0.6", "--out", str(out)]) == 0
    text = out.read_text()
    assert "| 5 | 3 | 0 |" in text and "127.0.0.1" in text


def test_load_test_only_talks_to_localhost():
    text = SCRIPT.read_text()
    assert 'host="127.0.0.1"' in text and "https://" not in text.replace("https://inec-pvc-verify.example", "")
