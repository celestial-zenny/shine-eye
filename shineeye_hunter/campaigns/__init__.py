"""Group phishing sites into campaigns by shared kit fingerprints."""

from __future__ import annotations

from pathlib import Path

from shineeye_hunter.campaigns.cluster import Campaign, Link, Signal, campaign_of, cluster, compare
from shineeye_hunter.campaigns.fingerprint import Fingerprint, fingerprint_capture
from shineeye_hunter.campaigns.store import FingerprintStore

__all__ = [
    "Campaign",
    "Fingerprint",
    "FingerprintStore",
    "Link",
    "Signal",
    "campaign_of",
    "cluster",
    "compare",
    "fingerprint_capture",
    "record",
]


def record(capture, db: str | Path, risk_score: int | None = None) -> tuple[Fingerprint, Campaign | None]:
    """Fingerprint a capture, store it, and return the campaign it now belongs to."""
    store = FingerprintStore(db)
    try:
        fp = fingerprint_capture(capture, risk_score)
        store.save(fp)
        campaign = None if fp.official else campaign_of(store.all(), fp.id)
    finally:
        store.close()
    return fp, campaign
