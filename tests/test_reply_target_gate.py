"""Tests for Wave 4 cold-reply target gate (<6h, <=50 replies, root only)."""

from tools.reply_target_gate import evaluate_target


def test_accepts_fresh_low_reply_root():
    ok, failures = evaluate_target(tweet_id="123", age_hours=1.2, replies=14, likes=45, is_root=True)
    assert ok and failures == []


def test_rejects_low_traction_dead_post():
    ok, failures = evaluate_target(tweet_id="999", age_hours=0.5, replies=0, likes=2, is_root=True)
    assert not ok
    assert {f.split()[0] for f in failures} == {"TOO_LOW_TRACTION"}


def test_rejects_stale_high_reply_graveyard():
    ok, failures = evaluate_target(tweet_id="2138830914633273362", age_hours=35.2, replies=187, is_root=True)
    assert not ok
    codes = {f.split()[0] for f in failures}
    assert codes == {"TOO_OLD", "TOO_MANY_REPLIES"}


def test_rejects_nested_reply_and_duplicate():
    ok, failures = evaluate_target(
        tweet_id="555",
        age_hours=0.5,
        replies=3,
        is_root=False,
        replied_ids={"555"},
    )
    assert not ok
    codes = {f.split()[0] for f in failures}
    assert codes == {"NOT_ROOT_POST", "ALREADY_REPLIED"}
