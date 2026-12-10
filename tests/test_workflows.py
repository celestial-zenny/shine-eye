"""GitHub Actions workflows that are not exercised by the test suite itself."""

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

WORKFLOWS = Path(__file__).parent.parent / ".github" / "workflows"


def test_keep_alive_pings_supabase_daily_with_secrets_only():
    text = (WORKFLOWS / "keep-alive.yml").read_text()
    data = yaml.safe_load(text)
    triggers = data[True]  # YAML reads the bare key `on` as True
    assert "workflow_dispatch" in triggers
    assert len(triggers["schedule"]) == 1
    assert data["permissions"] == {}
    env = data["jobs"]["ping"]["steps"][0]["env"]
    assert env == {"SUPABASE_URL": "${{ secrets.SUPABASE_URL }}",
                   "SUPABASE_ANON_KEY": "${{ secrets.SUPABASE_ANON_KEY }}"}
    # Only the read-only publishable key; the service key and literal keys never appear.
    assert "SERVICE_ROLE" not in text
    assert not re.search(r"sb_(publishable|secret)_[A-Za-z0-9_-]{10,}|eyJ[A-Za-z0-9_-]{20,}", text)
    assert "/rest/v1/dashboard_counts" in text
