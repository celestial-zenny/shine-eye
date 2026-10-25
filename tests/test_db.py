from datetime import datetime, timedelta, timezone

from shineeye_hunter.db import HitStore
from shineeye_hunter.scorer import ScoreResult


def test_save_and_dedupe(tmp_path):
    store = HitStore(tmp_path / "hits.db")
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)

    assert store.save(ScoreResult("inec-pvc.xyz", 50, ["a"]), t0) is True
    assert store.save(ScoreResult("inec-pvc.xyz", 45, ["b"]), t0 + timedelta(hours=1)) is False
    assert store.all() == [("inec-pvc.xyz", 50, ["a"], t0.isoformat())]

    # Higher score updates score/reasons but keeps first_seen.
    assert store.save(ScoreResult("inec-pvc.xyz", 90, ["c"]), t0 + timedelta(hours=2)) is False
    assert store.all() == [("inec-pvc.xyz", 90, ["c"], t0.isoformat())]
    store.close()
