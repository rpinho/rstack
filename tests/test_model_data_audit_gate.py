"""Tests for pre-fit raw-data audit gate on internal ranking/ML models."""

import datetime as dt

from tools.model_data_audit_gate import audit_dataset


def test_catches_mixed_ig_stories_and_immature_rows():
    now = dt.datetime(2027, 1, 2, 12, 0, tzinfo=dt.timezone.utc)
    rows = [
        {"url": "https://www.instagram.com/reel/abc/", "publishedAt": "2026-12-15T12:00:00Z"},
        {"url": "https://www.instagram.com/stories/rpinho_sci/123/", "publishedAt": "2026-12-15T12:00:00Z"},
        {"url": "https://www.instagram.com/reel/def/", "publishedAt": "2027-01-01T12:00:00Z"},
    ]
    ok, summary, failures = audit_dataset(rows, min_maturity_days=7, now_utc=now)
    assert not ok
    codes = {f.split()[0] for f in failures}
    assert codes == {"MIXED_CONTENT_TYPES", "IMMATURE_ROWS_PRESENT"}
    assert summary["url_buckets"] == {"reel": 2, "stories": 1}


def test_passes_clean_mature_reels():
    now = dt.datetime(2027, 1, 2, 12, 0, tzinfo=dt.timezone.utc)
    rows = [
        {"url": "https://www.instagram.com/reel/abc/", "publishedAt": "2026-12-15T12:00:00Z", "isAiGenerated": None},
        {"url": "https://www.instagram.com/reel/def/", "publishedAt": "2026-12-20T12:00:00Z", "isAiGenerated": False},
    ]
    ok, summary, failures = audit_dataset(rows, min_maturity_days=7, now_utc=now)
    assert ok and failures == []
    assert summary["missing_counts"]["isAiGenerated"] == 1
