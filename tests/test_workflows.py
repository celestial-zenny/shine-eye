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


ROOT = Path(__file__).parent.parent


def test_every_action_is_pinned_to_a_commit_sha():
    for path in WORKFLOWS.glob("*.yml"):
        for line in path.read_text().splitlines():
            if "uses:" in line:
                assert re.search(r"uses: [\w./-]+@[0-9a-f]{40} # v\d", line), f"{path.name}: {line.strip()}"


def test_security_workflow_scans_history_audits_and_builds_sboms():
    data = yaml.safe_load((WORKFLOWS / "security.yml").read_text())
    assert "pull_request" in data[True] and data[True]["push"] == {"branches": ["main"]}
    jobs = data["jobs"]
    assert jobs["gitleaks"]["steps"][0]["with"]["fetch-depth"] == 0
    text = (WORKFLOWS / "security.yml").read_text()
    assert "sha256sum -c" in text and "-c .gitleaks.toml" in text
    assert "pip-audit" in text and "-r requirements-clone.txt" in text
    assert jobs["npm-audit"]["strategy"]["matrix"]["dir"] == ["dashboard", "extension"]
    assert "npm audit --omit=dev --audit-level=high" in text
    assert "cyclonedx-py" in text and "cyclonedx-npm" in text
    assert (ROOT / "extension" / "package-lock.json").exists()  # npm audit needs a lockfile


def test_dependabot_covers_every_ecosystem_weekly():
    data = yaml.safe_load((ROOT / ".github" / "dependabot.yml").read_text())
    seen = {(u["package-ecosystem"], u["directory"]) for u in data["updates"]}
    assert {("pip", "/"), ("npm", "/dashboard"), ("github-actions", "/"), ("docker", "/"), ("docker", "/dashboard")} <= seen
    assert all(u["schedule"]["interval"] == "weekly" and u.get("groups") for u in data["updates"])


def test_images_are_pinned_to_digests():
    for dockerfile in (ROOT / "Dockerfile", ROOT / "dashboard" / "Dockerfile"):
        for line in dockerfile.read_text().splitlines():
            if line.startswith("FROM "):
                assert re.search(r"@sha256:[0-9a-f]{64}", line), line
    bicep = (ROOT / "infra" / "main.bicep").read_text()
    assert re.search(r"param certstreamImage string = '[^']+@sha256:[0-9a-f]{64}'", bicep)


def test_licence_files_are_present():
    assert "Apache License" in (ROOT / "LICENSE").read_text()
    notice = (ROOT / "NOTICE").read_text()
    assert "CC-BY-NC 4.0" in notice and "voices/" in notice
    assert "written permission" in (ROOT / "voices" / "LICENSE").read_text()
    assert "Report a vulnerability" in (ROOT / "SECURITY.md").read_text()


def test_anchor_workflow_parses_and_never_holds_the_signing_key():
    path = Path(__file__).parent.parent / ".github" / "workflows" / "ledger-anchor.yml"
    text = path.read_text()
    data = yaml.safe_load(text)
    assert "schedule" in data[True] and data["permissions"] == {"contents": "write"}
    assert "SIGNING_KEY" not in text and "SERVICE_ROLE" not in text
    assert "ledger/checkpoints" in text and "ledger_checkpoints?select=" in text
