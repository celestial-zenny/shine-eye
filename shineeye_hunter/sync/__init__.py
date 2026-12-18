"""`shineeye sync`: mirror detection data from SQLite to the Supabase dashboard."""

from shineeye_hunter.sync.collect import Snapshot, Upload, apply_dismissals, collect, public_url
from shineeye_hunter.sync.supabase import (
    SupabaseClient, SupabaseError, dismiss_remote, fetch_dismissals, push_day_stats, restore_remote, run_sync,
)

__all__ = ["Snapshot", "SupabaseClient", "SupabaseError", "Upload", "apply_dismissals", "collect", "dismiss_remote",
           "fetch_dismissals", "public_url", "push_day_stats", "restore_remote", "run_sync"]
