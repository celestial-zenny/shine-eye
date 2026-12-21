"""Azure readiness, checked offline: the container entrypoint, the Dockerfile and the Bicep template.

The entrypoint runs for real with stub `shineeye` and `shineeye-hunter` commands that record how they
were called. The Dockerfile and Bicep checks are rule checks (names and region are parameters, no
secrets, private storage, secrets from Key Vault); CI also compiles the Bicep and builds the image.
"""

import os
import re
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
ENTRYPOINT = ROOT / "docker" / "entrypoint.sh"
DOCKERFILE = (ROOT / "Dockerfile").read_text()
DOCKERIGNORE = (ROOT / ".dockerignore").read_text().split()
BICEP = (ROOT / "infra" / "main.bicep").read_text()
BICEPPARAM = (ROOT / "infra" / "main.bicepparam").read_text()
LIMITEDPARAM = (ROOT / "infra" / "limited.bicepparam").read_text()
DASH_DOCKERFILE = (ROOT / "dashboard" / "Dockerfile").read_text()
DASH_DOCKERIGNORE = (ROOT / "dashboard" / ".dockerignore").read_text().split()

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")

STUB = """#!/usr/bin/env bash
echo "$(basename "$0") $* | cwd=$PWD | embedder=${SHINEEYE_BOT_EMBEDDER:-}" >> "$CALLS"
if [[ "$(basename "$0")" == "shineeye-hunter" ]]; then sleep "${HUNTER_SECONDS:-0}"; exit "${HUNTER_EXIT:-0}"; fi
"""


@pytest.fixture
def run(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name in ("shineeye", "shineeye-hunter"):
        stub = bindir / name
        stub.write_text(STUB)
        stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
    calls = tmp_path / "calls.log"
    data = tmp_path / "data"

    def _run(*args, **env):
        full = {"PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}", "CALLS": str(calls),
                "SHINEEYE_DATA": str(data), "HOME": str(tmp_path), **env}
        result = subprocess.run(["bash", str(ENTRYPOINT), *args], env=full, capture_output=True, text=True,
                                timeout=30)
        lines = calls.read_text().splitlines() if calls.exists() else []
        return result, lines

    _run.data = data
    return _run


def test_bot_role_serves_on_port(run):
    result, calls = run("bot", PORT="9001")
    assert result.returncode == 0
    assert calls == [f"shineeye bot --serve --host 0.0.0.0 --port 9001 | cwd={run.data} | embedder="]
    for sub in ("screenshots", "packs", "bot"):
        assert (run.data / sub).is_dir()


def test_default_role_is_bot(run):
    _, calls = run()
    assert calls[0].startswith("shineeye bot --serve --host 0.0.0.0 --port 8000")


def test_hunter_without_supabase_never_syncs(run):
    result, calls = run("hunter", CERTSTREAM_URL="ws://localhost:8080/domains-only", SHINEEYE_SYNC_EVERY="1",
                        HUNTER_SECONDS="2")
    assert result.returncode == 0
    assert calls == [f"shineeye-hunter --db {run.data}/shineeye_hits.db --url ws://localhost:8080/domains-only"
                     f" | cwd={run.data} | embedder="]


def test_hunter_syncs_on_a_timer(run):
    result, calls = run("hunter", SHINEEYE_SYNC_EVERY="1", HUNTER_SECONDS="3.5",
                        SUPABASE_URL="https://example.supabase.co", SUPABASE_SERVICE_ROLE_KEY="test-key")
    assert result.returncode == 0
    syncs = [c for c in calls if c.startswith("shineeye sync")]
    assert 2 <= len(syncs) <= 4
    assert syncs[0].startswith(f"shineeye sync --db {run.data}/shineeye_hits.db --screenshots {run.data}/screenshots")
    assert calls[0].startswith("shineeye-hunter --db")
    assert "test-key" not in result.stdout + result.stderr  # the key is never echoed
    time.sleep(1.5)
    assert len(Path(run.data.parent / "calls.log").read_text().splitlines()) == len(calls)  # loop stopped


def test_hunter_exit_code_is_passed_on(run):
    result, _ = run("hunter", HUNTER_EXIT="3")
    assert result.returncode == 3


def test_sync_role_and_passthrough(run):
    _, calls = run("sync", "--dry-run")
    assert calls == [f"shineeye sync --db {run.data}/shineeye_hits.db --screenshots {run.data}/screenshots --dry-run"
                     f" | cwd={run.data} | embedder="]
    _, calls = run("shineeye", "takedown", "list")
    assert calls[-1].startswith("shineeye takedown list | cwd=")


def test_image_without_clip_scans_with_thumbnails(run):
    _, calls = run("bot", SHINEEYE_HAS_CLIP="false")
    assert calls[0].endswith("embedder=thumbnail")
    _, calls = run("bot", SHINEEYE_HAS_CLIP="false", SHINEEYE_BOT_EMBEDDER="clip")
    assert calls[-1].endswith("embedder=clip")


def test_references_dir_from_environment(tmp_path):
    code = "from shineeye_hunter.clone import DEFAULT_REFERENCES; print(DEFAULT_REFERENCES)"
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                         env={**os.environ, "SHINEEYE_REFERENCES": str(tmp_path)})
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == str(tmp_path)


# --- Dockerfile ---------------------------------------------------------------------

def test_dockerfile_has_browser_ffmpeg_and_runs_as_non_root():
    assert "playwright install --with-deps chromium" in DOCKERFILE
    assert re.search(r"apt-get install[^\n]*\bffmpeg\b", DOCKERFILE)
    # Playwright's bundled Node.js won't start on slim Debian without libatomic1 (first CI build failed on it).
    assert re.search(r"apt-get install[^\n]*\blibatomic1\b", DOCKERFILE)
    assert "USER shineeye" in DOCKERFILE and "--uid 10001" in DOCKERFILE
    assert 'ENTRYPOINT ["tini", "--", "shineeye-entrypoint"]' in DOCKERFILE


def test_dockerfile_keeps_speech_models_optional():
    assert "ARG INSTALL_VOICE=false" in DOCKERFILE
    assert re.search(r'if \[ "\$INSTALL_VOICE" = "true" \]; then pip install transformers', DOCKERFILE)
    assert "from_pretrained" not in DOCKERFILE and "huggingface-cli download" not in DOCKERFILE  # nothing baked in
    assert "HF_HOME=/data/" in DOCKERFILE
    # CPU-only torch: torchvision comes from the same index, so PyPI's CUDA build is never pulled in.
    assert 'pip install --extra-index-url "$TORCH_INDEX" torch torchvision' in DOCKERFILE


def test_dockerfile_and_dockerignore_keep_secrets_and_data_out():
    for line in DOCKERFILE.splitlines():
        if line.strip().startswith(("ENV", "ARG")) or "=" in line:
            assert not re.search(r"(TOKEN|SECRET|PASSWORD|SERVICE_ROLE_KEY|SALT)\w*=", line), line
    for pattern in (".env", "*.db", "packs", "screenshots", ".git"):
        assert pattern in DOCKERIGNORE


def test_dockerfile_copies_runtime_data():
    for path in ("references", "voices", "shineeye_hunter"):
        assert f"COPY {path} ./{path}" in DOCKERFILE
    assert "SHINEEYE_REFERENCES=/app/references" in DOCKERFILE
    assert "SHINEEYE_VOICES_DIR=/app/voices" in DOCKERFILE


# --- Bicep --------------------------------------------------------------------------

def _resource_blocks():
    """(symbol, type, body) for each top-level resource."""
    blocks = re.split(r"\n(?=(?:resource|var|output|param) )", BICEP)
    out = []
    for block in blocks:
        m = re.match(r"resource (\w+) '([^']+)'", block)
        if m:
            out.append((m.group(1), m.group(2), block))
    return out


def test_every_name_and_region_is_a_parameter():
    assert "param location string = resourceGroup().location" in BICEP
    for symbol, rtype, body in _resource_blocks():
        name = re.search(r"\n  name: (.+)", body).group(1).strip()
        if rtype.count("/") > 1 and name == "'default'":
            continue  # fixed child names Azure requires (fileServices/default, blobServices/default)
        assert not name.startswith("'"), f"{symbol} has a hard-coded name {name}"
        if "location:" in body.split("properties:")[0]:
            assert re.search(r"\n  location: location\b", body), f"{symbol} ignores the location parameter"


def test_no_secrets_in_infra():
    text = BICEP + BICEPPARAM + LIMITEDPARAM
    for pattern in (r"sb_secret_", r"\bEAA[A-Za-z0-9]{20,}", r"AccountKey=", r"eyJhbGci", r"password\s*[:=]\s*'",
                    r"gh[pousr]_[A-Za-z0-9]{20,}"):
        assert not re.search(pattern, text, re.I), pattern
    # Parameters carry names and settings only; nothing that looks like a credential.
    assert not re.search(r"param \w*(token|secret|password|key|salt)\w* string = '[^']+'", text, re.I)
    # Secure parameters exist only for appSecrets mode and the optional outside registry, all empty by
    # default, and the parameter files set none of them.
    secure = re.findall(r"@secure\(\)\nparam (\w+) string = ''", BICEP)
    assert BICEP.count("@secure()") == len(secure) == 12
    for name in secure:
        assert f"param {name}" not in BICEPPARAM + LIMITEDPARAM


def test_secrets_come_from_key_vault_with_a_managed_identity():
    # Default: Key Vault with Azure RBAC, the registry without a password, images pulled by the identity.
    assert "param accessMode string = 'keyVaultRbac'" in BICEP
    assert "param accessMode = 'keyVaultRbac'" in BICEPPARAM
    assert "var useRoles = accessMode == 'keyVaultRbac'" in BICEP
    assert "enableRbacAuthorization: useRoles" in BICEP
    assert "var acrAdmin = createRegistry && !useRoles" in BICEP and "adminUserEnabled: acrAdmin" in BICEP
    assert BICEP.count("keyVaultUrl: '${vaultUri}secrets/${name}'") == 3
    for name in ("whatsapp-access-token", "whatsapp-app-secret", "whatsapp-verify-token", "shineeye-hash-salt",
                 "supabase-service-role-key", "supabase-anon-key"):
        assert f"'{name}'" in BICEP
    assert "value: '" not in re.sub(r"value: '(8000|3000|0\.0\.0\.0|ws://localhost:8080/domains-only|1)'", "", BICEP)


def test_limited_rights_mode_needs_no_role_assignments():
    assert "param accessMode = 'keyVaultPolicies'" in LIMITEDPARAM
    roles = [b for _, t, b in _resource_blocks() if t.startswith("Microsoft.Authorization/roleAssignments")]
    assert roles and all(re.search(r"= if \(useRoles\b", b) for b in roles)
    # Access policies: the apps may only read secrets.
    assert "secrets: ['get', 'list']" in BICEP
    vault = next(b for s, _, b in _resource_blocks() if s == "vault")
    assert "accessPolicies: useRoles ? [] :" in vault


def test_dashboard_app_is_public_https_and_read_only():
    body = next(b for s, _, b in _resource_blocks() if s == "dashboard")
    assert "if (deployApps && deployDashboard)" in body
    assert "allowInsecure: false" in body and "targetPort: 3000" in body
    assert "supabase-anon-key" in BICEP and "supabase-service-role-key" not in body
    assert "SUPABASE_SERVICE_ROLE_KEY" not in body and "dataMount" not in body  # no admin key, no /data
    assert "param deployDashboard = true" in BICEPPARAM


def test_dashboard_dockerfile_is_non_root_and_keeps_keys_out():
    assert "USER node" in DASH_DOCKERFILE and 'CMD ["node", "server.js"]' in DASH_DOCKERFILE
    assert "NEXT_OUTPUT=standalone" in DASH_DOCKERFILE
    # Only the public project URL is a build argument; the anon key is given at run time.
    code = [l for l in DASH_DOCKERFILE.splitlines() if not l.lstrip().startswith("#")]
    assert re.findall(r"^ARG (\w+)", "\n".join(code), re.M) == ["SUPABASE_URL"]
    for line in code:
        assert not re.search(r"(TOKEN|SECRET|PASSWORD|KEY)\w*=", line), line
    for pattern in ("node_modules", ".next", ".env", ".env*.local"):
        assert pattern in DASH_DOCKERIGNORE


def test_storage_is_private():
    assert "allowBlobPublicAccess: false" in BICEP
    assert "publicAccess: 'None'" in BICEP
    assert "minimumTlsVersion: 'TLS1_2'" in BICEP
    assert "supportsHttpsTrafficOnly: true" in BICEP


def test_apps_are_single_replica_and_always_on():
    for app in ("bot", "hunter"):
        body = next(b for s, _, b in _resource_blocks() if s == app)
        assert "minReplicas: 1" in body and "maxReplicas: 1" in body
        assert "if (deployApps)" in body
    hunter = next(b for s, _, b in _resource_blocks() if s == "hunter")
    assert "ingress" not in hunter  # nothing reaches the hunter from outside
    assert "ws://localhost:8080/domains-only" in hunter and "certstreamImage" in hunter
    bot = next(b for s, _, b in _resource_blocks() if s == "bot")
    assert "allowInsecure: false" in bot and "path: '/health'" in bot
    assert "value: botReplyMode" in bot
    assert re.search(r"param botReplyMode string = 'voice\+text'", BICEP)


def test_logs_are_kept_briefly():
    assert re.search(r"param logRetentionDays int = 30\b", BICEP)
    assert "retentionInDays: logRetentionDays" in BICEP


def test_ocr_is_on_by_default_can_be_turned_off_and_its_key_is_never_a_literal():
    assert "param enableOcr bool = true" in BICEP  # Microsoft.CognitiveServices registered 21 Dec 2026
    ocr = next(b for s, _, b in _resource_blocks() if s == "ocr")
    assert "if (enableOcr)" in ocr and "kind: 'FormRecognizer'" in ocr
    assert "var botOcrSecrets = enableOcr ? (useKeyVault ? [" in BICEP
    assert "keyVaultUrl: '${vaultUri}secrets/shineeye-ocr-key'" in BICEP
    assert "keyVaultUrl: '${vaultUri}secrets/shineeye-ocr-endpoint'" in BICEP
    assert "{ name: 'ocr-key', value: ocr!.listKeys().key1 }" in BICEP  # no Key Vault: from the account
    bot = next(b for s, _, b in _resource_blocks() if s == "bot")
    assert "botOcrSecrets" in bot and "botOcrEnv" in bot
    assert "{ name: 'AZURE_DOCUMENT_INTELLIGENCE_KEY', secretRef: 'ocr-key' }" in BICEP
    assert "{ name: 'AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT', secretRef: 'ocr-endpoint' }" in BICEP


def test_transcription_is_optional_and_its_key_never_a_literal():
    assert "param enableTranscription bool = false" in BICEP
    speech = next(b for s, _, b in _resource_blocks() if s == "speech")
    assert "if (enableTranscription)" in speech and "kind: 'SpeechServices'" in speech
    assert "{ name: 'speech-key', value: speech!.listKeys().key1 }" in BICEP
    bot = next(b for s, _, b in _resource_blocks() if s == "bot")
    assert "botSpeechSecrets" in bot and "botSpeechEnv" in bot
    assert "{ name: 'AZURE_SPEECH_KEY', secretRef: 'speech-key' }" in BICEP


def test_scanner_role(run):
    result, calls = run("scanner", PORT="9001")
    assert result.returncode == 0
    assert calls[-1].startswith("shineeye scanner --host 0.0.0.0 --port 9001")


def test_separate_scanner_holds_no_secrets():
    body = next(b for s, _, b in _resource_blocks() if s == "scanner")
    assert "if (deployScanner)" in body
    assert "external: false" in body and "allowInsecure: false" in body  # reachable only inside the environment
    assert "secretRef" not in body and "volumeMounts" not in body and "appIdentity" not in body
    assert "secrets: useAcrBackend ? [] : externalSecret" in body
    assert "args: ['scanner']" in body and "minReplicas: 1" in body and "maxReplicas: 1" in body
    # Only a pull-only registry login: never ACR's admin password, which could push images.
    assert "var scannerPullOnly = !useAcrBackend || useRoles" in BICEP
    assert "var deployScanner = deployApps && separateScanner && scannerPullOnly" in BICEP
    assert "param separateScanner bool = false" in BICEP
    pull = next(b for s, _, b in _resource_blocks() if s == "scannerAcrPull")
    assert "roles.acrPull" in pull and "keyVaultSecretsUser" not in pull
    # The bot is told where the scanner is only when it exists.
    assert "{ name: 'SHINEEYE_SCANNER_URL', value: scannerInternalUrl }" in BICEP
    bot = next(b for s, _, b in _resource_blocks() if s == "bot")
    assert "botScannerEnv" in bot


def test_data_share_mount_lets_sqlite_open_its_databases():
    # Without nobrl, SQLite on an Azure Files (SMB) mount fails with "database is locked".
    assert "nobrl" in BICEP
    # nobrl is only safe while each app writing SQLite runs a single replica.
    assert BICEP.count("maxReplicas: 1") >= 3


def test_certstream_feed_has_room_to_keep_up():
    # 0.25 vCPU fell behind the public CT logs on Azure, for the feed and for the hunter.
    # Together they must be an allowed pair (here 1.5 vCPU, 3 GiB).
    assert "param certstreamCpu string = '0.75'" in BICEP
    assert "param certstreamMemory string = '1.5Gi'" in BICEP
    assert "param hunterCpu string = '0.75'" in BICEP and "param hunterMemory string = '1.5Gi'" in BICEP
    assert "GOMAXPROCS" in BICEP


def test_live_fetch_is_off_by_default():
    assert "param liveFetch bool = false" in BICEP
    assert "{ name: 'SHINEEYE_LIVE_FETCH', value: liveFetch ? '1' : '0' }" in BICEP


def test_ledger_signing_is_off_by_default_and_only_the_hunter_gets_the_key():
    assert "param signLedger bool = false" in BICEP
    assert "keyVaultUrl: '${vaultUri}secrets/shineeye-ledger-signing-key'" in BICEP
    hunter = next(b for s, _, b in _resource_blocks() if s == "hunter")
    assert "ledgerSecrets" in hunter and "hunterLedgerEnv" in hunter
    others = [b for s, t, b in _resource_blocks() if t.startswith("Microsoft.App/containerApps") and s != "hunter"]
    assert others and not any("ledger" in b.lower() for b in others)


def test_bot_queue_and_notice_are_parameters():
    assert "param botMaxQueue int = 200" in BICEP and "param botNotice string = ''" in BICEP
    assert "{ name: 'SHINEEYE_BOT_MAX_QUEUE', value: string(botMaxQueue) }" in BICEP
    assert "{ name: 'SHINEEYE_NOTICE', value: botNotice }" in BICEP


def test_telegram_is_off_by_default_and_only_the_bot_gets_its_secrets():
    assert "param enableTelegram bool = false" in BICEP
    assert "keyVaultUrl: '${vaultUri}secrets/shineeye-telegram-bot-token'" in BICEP
    assert "keyVaultUrl: '${vaultUri}secrets/shineeye-telegram-webhook-secret'" in BICEP
    bot = next(b for s, _, b in _resource_blocks() if s == "bot")
    assert "telegramSecrets" in bot and "botTelegramEnv" in bot
    others = [b for s, t, b in _resource_blocks() if t.startswith("Microsoft.App/containerApps") and s != "bot"]
    assert others and not any("telegramSecrets" in b or "TELEGRAM_BOT_TOKEN" in b for b in others)
    dashboard = next(b for s, _, b in _resource_blocks() if s == "dashboard")
    assert "{ name: 'SHINEEYE_TELEGRAM_USERNAME', value: telegramUsername }" in dashboard
