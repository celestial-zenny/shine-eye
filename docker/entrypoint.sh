#!/usr/bin/env bash
# Container entrypoint. The first argument picks the role:
#   bot     WhatsApp webhook on $PORT (default 8000)
#   scanner page-scan service on $PORT (default 8000) for the bot; needs no secrets
#   hunter  certstream hunter; also runs `shineeye sync` every $SHINEEYE_SYNC_EVERY seconds
#           when SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are set
#   sync    one sync to Supabase
#   other   run that command as given (e.g. `shineeye scan https://example.xyz`)
# Working files (SQLite databases, screenshots, packs, model cache) live in $SHINEEYE_DATA,
# a persistent volume. Credentials come from environment variables only.
set -euo pipefail

DATA="${SHINEEYE_DATA:-/data}"
DB="${SHINEEYE_DB:-$DATA/shineeye_hits.db}"
mkdir -p "$DATA/screenshots" "$DATA/packs" "$DATA/bot"
cd "$DATA"

# Without CLIP in the image, page scans fall back to the lightweight thumbnail embedder.
if [[ "${SHINEEYE_HAS_CLIP:-true}" != "true" ]]; then
    export SHINEEYE_BOT_EMBEDDER="${SHINEEYE_BOT_EMBEDDER:-thumbnail}"
fi

sync_once() {
    shineeye sync --db "$DB" --screenshots "$DATA/screenshots" "$@"
}

sync_loop() {
    local every="$1"
    while true; do
        sleep "$every"
        # A failed sync (network, empty database) is logged and retried next round.
        sync_once || echo "shineeye-entrypoint: sync failed with exit code $?; retrying in ${every}s" >&2
    done
}

run_hunter() {
    local url="${CERTSTREAM_URL:-wss://certstream.calidog.io}"
    local every="${SHINEEYE_SYNC_EVERY:-0}"
    local sync_pid=""
    if [[ "$every" =~ ^[0-9]+$ && "$every" -gt 0 && -n "${SUPABASE_URL:-}" && -n "${SUPABASE_SERVICE_ROLE_KEY:-}" ]]; then
        echo "shineeye-entrypoint: syncing to Supabase every ${every}s" >&2
        sync_loop "$every" &
        sync_pid=$!
    fi
    shineeye-hunter --db "$DB" --url "$url" "$@" &
    local hunter_pid=$!
    trap 'kill -TERM "$hunter_pid" ${sync_pid:+"$sync_pid"} 2>/dev/null || true' TERM INT
    local status=0
    wait "$hunter_pid" || status=$?
    if [[ -n "$sync_pid" ]]; then
        kill "$sync_pid" 2>/dev/null || true
        wait "$sync_pid" 2>/dev/null || true
    fi
    exit "$status"
}

role="${1:-bot}"
[[ $# -gt 0 ]] && shift

case "$role" in
    bot)
        exec shineeye bot --serve --host 0.0.0.0 --port "${PORT:-8000}" "$@"
        ;;
    scanner)
        exec shineeye scanner --host 0.0.0.0 --port "${PORT:-8000}" "$@"
        ;;
    hunter)
        run_hunter "$@"
        ;;
    sync)
        sync_once "$@"
        ;;
    *)
        exec "$role" "$@"
        ;;
esac
