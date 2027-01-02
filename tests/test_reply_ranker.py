"""Unit tests for tools/reply_ranker.py (Wave 4 concave ranker + closed-loop evaluator)."""

from __future__ import annotations

import datetime as dt
import json
import subprocess
from unittest.mock import patch

from tools.reply_ranker import (
    ML_REFIT_MIN_N,
    build_live_reply_queue,
    evaluate_outcomes,
    fetch_x_v2_metrics,
    filter_eligible_candidates,
    log_forecast,
    score_reply_candidate,
    select_reply_queue,
)


def test_concave_sweet_spot_ordering():
    """Fast-rising 45m/120-like/8-reply root beats both stale graveyard AND dead fresh post."""
    sweet_spot = score_reply_candidate(
        age_h=0.75, likes=120, replies=8, views=12_000, followers=50_000, is_root=True
    )
    stale_graveyard = score_reply_candidate(
        age_h=35.0, likes=5_000, replies=187, views=500_000, followers=500_000, is_root=True
    )
    dead_fresh = score_reply_candidate(
        age_h=0.25, likes=2, replies=0, views=80, followers=5_000, is_root=True
    )
    crowded_rising = score_reply_candidate(
        age_h=1.0, likes=200, replies=48, views=15_000, followers=50_000, is_root=True
    )

    assert sweet_spot["score"] > stale_graveyard["score"] + 30.0
    assert sweet_spot["score"] > dead_fresh["score"] + 35.0
    assert sweet_spot["score"] > crowded_rising["score"] + 15.0
    assert sweet_spot["crowding_factor"] == 1.0
    assert sweet_spot["freshness_factor"] == 1.0
    assert crowded_rising["crowding_factor"] < 0.30


def test_root_only_rt_and_duplicate_exclusion():
    """Hard eligibility filter rejects nested replies, pure RTs, stale/crowded, low traction, and duplicates."""
    candidates = [
        {"tweet_id": "101", "age_h": 0.75, "likes": 120, "replies": 8, "views": 10_000, "followers": 40_000, "is_root": True},
        {"tweet_id": "102", "age_h": 0.30, "likes": 6, "replies": 2, "views": 800, "followers": 12_000, "is_root": True},  # <30m & >=5 likes -> PASS
        {"tweet_id": "103", "age_h": 0.5, "likes": 50, "replies": 4, "is_root": False},  # nested reply
        {"tweet_id": "104", "age_h": 0.5, "likes": 50, "replies": 4, "is_root": True, "text": "RT @someone hello"},  # pure RT
        {"tweet_id": "105", "age_h": 0.75, "likes": 80, "replies": 5, "is_root": True},  # already replied
        {"tweet_id": "106", "age_h": 35.0, "likes": 1000, "replies": 187, "is_root": True},  # stale + crowded
        {"tweet_id": "107", "age_h": 0.25, "likes": 2, "replies": 0, "is_root": True},  # dead post
        {"tweet_id": "101", "age_h": 0.75, "likes": 120, "replies": 8, "is_root": True},  # duplicate in batch
    ]
    eligible, rejected = filter_eligible_candidates(candidates, replied_ids={"105"}, ledger_path=None)

    assert [c["tweet_id"] for c in eligible] == ["101", "102"]
    rej_map = {c["tweet_id"]: {r.split()[0] for r in c["rejection_reasons"]} for c in rejected}
    assert "NOT_ROOT_POST" in rej_map["103"]
    assert "PURE_RETWEET" in rej_map["104"]
    assert "ALREADY_REPLIED" in rej_map["105"]
    assert {"TOO_OLD", "TOO_MANY_REPLIES"}.issubset(rej_map["106"])
    assert "TOO_LOW_TRACTION" in rej_map["107"]
    # Duplicate "101" in same batch also rejected
    assert any(c["tweet_id"] == "101" and any("ALREADY_REPLIED" in r for r in c["rejection_reasons"]) for c in rejected)


def test_exploit_explore_slot_tagging():
    """Slots 1-3 are exploit (prob=1.0), slot 4 is explore from least-represented bucket with exact IPW prob."""
    candidates = [
        {"tweet_id": "a1", "age_h": 0.5, "likes": 200, "replies": 8, "views": 20_000, "followers": 50_000, "is_root": True},
        {"tweet_id": "a2", "age_h": 0.6, "likes": 180, "replies": 10, "views": 18_000, "followers": 60_000, "is_root": True},
        {"tweet_id": "a3", "age_h": 0.7, "likes": 160, "replies": 12, "views": 16_000, "followers": 70_000, "is_root": True},
        {"tweet_id": "a4", "age_h": 0.8, "likes": 150, "replies": 9, "views": 15_000, "followers": 80_000, "is_root": True},
        # Underrepresented follower/reply bucket (<10k | 21-35)
        {"tweet_id": "exp1", "age_h": 1.2, "likes": 30, "replies": 24, "views": 2_000, "followers": 4_000, "is_root": True},
    ]
    selected, rejected = select_reply_queue(candidates, replied_ids=set(), ledger_path=None, seed=42)
    assert rejected == []
    assert len(selected) == 5
    assert [s["slot_type"] for s in selected] == ["exploit", "exploit", "exploit", "explore", "exploit"]
    assert all(s["selection_prob"] == 1.0 for s in selected[:3])
    # Slot 4 must explore the underrepresented bucket ("<10k|21-35") rather than a4 ("10k-100k|6-20")
    assert selected[3]["tweet_id"] == "exp1"
    assert selected[3]["slot_type"] == "explore"
    assert selected[3]["selection_prob"] == 1.0  # 1 candidate in the least-represented bucket
    assert selected[4]["tweet_id"] == "a4"


def test_forecast_logging_and_24h_evaluation_round_trip(tmp_path):
    """Forecast log -> 24h maturity filter -> outcome fetch -> Spearman rho + Top-20% precision + refit flag."""
    flog = tmp_path / "reply_ranker_forecasts.jsonl"
    olog = tmp_path / "reply_ranker_outcomes.jsonl"
    now = dt.datetime(2027, 1, 5, 12, 0, 0, tzinfo=dt.timezone.utc)

    # Log 6 mature (>= 24h) forecasts with monotonic actuals + 1 immature (< 24h) forecast
    mature_specs = [
        ("t1", 90.0, 5000, 20, 4, 2),
        ("t2", 80.0, 2500, 12, 2, 1),
        ("t3", 70.0, 900, 6, 1, 0),
        ("t4", 60.0, 300, 3, 0, 0),
        ("t5", 50.0, 100, 1, 0, 0),
        ("t6", 40.0, 20, 0, 0, 0),
    ]
    fake_outcomes = {}
    for idx, (tid, score, views, likes, reps, rts) in enumerate(mature_specs):
        posted = (now - dt.timedelta(hours=30 + idx)).isoformat().replace("+00:00", "Z")
        log_forecast(
            tweet_id=tid,
            target_id=f"parent_{tid}",
            predicted_score=score,
            slot_type="explore" if idx == 3 else "exploit",
            selection_prob=0.5 if idx == 3 else 1.0,
            parent_age_h=0.8,
            parent_likes=100,
            parent_replies=10,
            parent_followers=50_000,
            parent_views=10_000,
            posted_at=posted,
            forecast_log=flog,
        )
        fake_outcomes[tid] = {"views": views, "likes": likes, "replies": reps, "retweets": rts}

    # Immature forecast (3h old) must be excluded from evaluation
    log_forecast(
        tweet_id="t_immature",
        target_id="parent_imm",
        predicted_score=95.0,
        slot_type="exploit",
        selection_prob=1.0,
        parent_age_h=0.5,
        parent_likes=200,
        parent_replies=5,
        parent_followers=None,
        parent_views=None,
        posted_at=(now - dt.timedelta(hours=3)).isoformat().replace("+00:00", "Z"),
        forecast_log=flog,
    )

    report = evaluate_outcomes(
        forecast_log=flog,
        outcomes_log=olog,
        now_utc=now,
        fetcher=lambda tid: fake_outcomes[tid],
        pace_seconds=0.0,
    )
    assert report["hygiene"]["n_total"] == 7
    assert report["hygiene"]["n_mature_ge_24h"] == 6
    assert report["hygiene"]["n_immature_lt_24h"] == 1
    assert report["hygiene"]["missing_counts"]["parent_views"] == 1
    assert report["n_evaluated"] == 6
    assert report["newly_fetched"] == 6
    assert report["spearman_rho_views"] == 1.0
    assert report["spearman_rho_engagement"] == 1.0
    assert report["top20_precision_views"] == 1.0
    assert report["top20_precision_engagement"] == 1.0
    assert report["ready_for_ml_refit"] is False
    assert report["ml_refit_threshold"] == ML_REFIT_MIN_N

    # Second run uses cached outcomes (newly_fetched == 0) and preserves identical metrics
    report2 = evaluate_outcomes(
        forecast_log=flog,
        outcomes_log=olog,
        now_utc=now,
        fetcher=lambda tid: (_ for _ in ()).throw(AssertionError("should not refetch cached outcome")),
        pace_seconds=0.0,
    )
    assert report2["newly_fetched"] == 0
    assert report2["spearman_rho_views"] == 1.0


def test_ready_for_ml_refit_flag_at_80_mature(tmp_path):
    """Flags ready_for_ml_refit=True once n >= 80 mature prospective replies are evaluated."""
    flog = tmp_path / "f.jsonl"
    olog = tmp_path / "o.jsonl"
    now = dt.datetime(2027, 1, 10, 0, 0, 0, tzinfo=dt.timezone.utc)
    posted = (now - dt.timedelta(hours=36)).isoformat().replace("+00:00", "Z")
    for i in range(ML_REFIT_MIN_N):
        log_forecast(
            tweet_id=f"m{i}",
            target_id=f"p{i}",
            predicted_score=50.0 + (i % 40),
            slot_type="exploit",
            selection_prob=1.0,
            parent_age_h=1.0,
            parent_likes=50,
            parent_replies=10,
            parent_followers=25_000,
            parent_views=5_000,
            posted_at=posted,
            forecast_log=flog,
        )
    report = evaluate_outcomes(
        forecast_log=flog,
        outcomes_log=olog,
        now_utc=now,
        fetcher=lambda tid: {"views": None, "likes": int(tid[1:]) % 10, "replies": 1, "retweets": 0},
        pace_seconds=0.0,
    )
    assert report["n_evaluated"] == ML_REFIT_MIN_N
    assert report["n_with_views"] == 0
    assert report["spearman_rho_views"] is None
    assert report["ready_for_ml_refit"] is True
    assert "READY_FOR_ML_REFIT" in report["refit_status"]


def test_fetch_x_v2_metrics_batched_chunks_and_exact_fields(tmp_path):
    """fetch_x_v2_metrics chunks up to 100 IDs, passes XURL_ALLOW_REASON, and parses views/bookmarks/quotes."""
    calls = []

    def fake_run(cmd, capture_output, text, timeout, env):
        calls.append((cmd, env.get("XURL_ALLOW_REASON")))
        # Extract IDs from endpoint
        endpoint = cmd[1]
        ids_part = endpoint.split("ids=")[1].split("&")[0]
        ids = ids_part.split(",")
        data = [
            {
                "id": tid,
                "created_at": "2027-01-01T10:00:00.000Z",
                "public_metrics": {
                    "impression_count": 1000 + int(tid),
                    "bookmark_count": 5,
                    "like_count": 12,
                    "reply_count": 2,
                    "retweet_count": 1,
                    "quote_count": 3,
                },
            }
            for tid in ids
        ]
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({"data": data}), stderr="")

    all_ids = [str(i) for i in range(1, 106)]  # 105 IDs -> 2 chunks (100 + 5)
    with patch("tools.reply_ranker.subprocess.run", side_effect=fake_run):
        res = fetch_x_v2_metrics(all_ids, xurl_sci_path=tmp_path / "xurl-sci")

    assert len(calls) == 2
    assert all(reason == "reply_ranker_24h_views" for _, reason in calls)
    assert len(res) == 105
    assert res["1"]["views"] == 1001
    assert res["1"]["bookmarks"] == 5
    assert res["1"]["likes"] == 12
    assert res["1"]["replies"] == 2
    assert res["1"]["retweets"] == 1
    assert res["1"]["quotes"] == 3
    assert res["1"]["source"] == "x_v2"


def test_evaluate_outcomes_x_v2_primary_with_vxtwitter_fallback(tmp_path):
    """evaluate_outcomes batch-fetches via X v2 in 1 call, falls back to vxtwitter for omitted IDs, preserves views=None."""
    flog = tmp_path / "forecasts.jsonl"
    olog = tmp_path / "outcomes.jsonl"
    now = dt.datetime(2027, 1, 5, 12, 0, 0, tzinfo=dt.timezone.utc)

    specs = [
        ("t1", 92.0, 18119, 9, 14),
        ("t2", 80.0, 1220, 2, 3),
        ("t3", 70.0, 126, 0, 1),
        ("t4", 60.0, 55, 0, 0),
        ("t5", 45.0, 9, 0, 0),
        ("t_omitted", 30.0, None, None, 0),  # omitted by X v2 -> vxtwitter fallback with views=None
    ]
    for idx, (tid, score, _, _, _) in enumerate(specs):
        log_forecast(
            tweet_id=tid,
            target_id=f"p_{tid}",
            predicted_score=score,
            slot_type="exploit",
            selection_prob=1.0,
            parent_age_h=1.0,
            parent_likes=100,
            parent_replies=10,
            parent_followers=5_000,
            parent_views=10_000,
            posted_at=(now - dt.timedelta(hours=30 + idx)).isoformat().replace("+00:00", "Z"),
            forecast_log=flog,
        )

    batch_calls = []

    def fake_batch(ids):
        batch_calls.append(list(ids))
        return {
            tid: {
                "views": v,
                "bookmarks": b,
                "likes": lk,
                "replies": 0,
                "retweets": 0,
                "quotes": 0,
                "source": "x_v2",
            }
            for tid, _, v, b, lk in specs
            if tid != "t_omitted"
        }

    fallback_calls = []

    def fake_fallback(tid):
        fallback_calls.append(tid)
        return {"views": None, "bookmarks": None, "likes": 1, "replies": 0, "retweets": 0, "quotes": None, "source": "vxtwitter"}

    report = evaluate_outcomes(
        forecast_log=flog,
        outcomes_log=olog,
        now_utc=now,
        batch_fetcher=fake_batch,
        fetcher=fake_fallback,
        pace_seconds=0.0,
    )
    assert len(batch_calls) == 1
    assert len(batch_calls[0]) == 6
    assert fallback_calls == ["t_omitted"]
    assert report["primary_metric"] == "log1p(views)"
    assert report["n_evaluated"] == 6
    assert report["n_with_views"] == 5
    assert report["n_fetched_x_v2"] == 5
    assert report["n_fetched_vxtwitter_fallback"] == 1
    assert report["spearman_rho"] == 1.0
    assert report["spearman_rho_views"] == 1.0
    assert report["top20_precision"] == 1.0
    assert report["top20_precision_views"] == 1.0

    # Verify cached bookmarks + views=None preserved on disk
    saved = {json.loads(line)["tweet_id"]: json.loads(line) for line in olog.read_text().splitlines()}
    assert saved["t1"]["views"] == 18119
    assert saved["t1"]["bookmarks"] == 9
    assert saved["t_omitted"]["views"] is None
    assert saved["t_omitted"]["source"] == "vxtwitter"

    # Second run makes 0 API calls when nothing new matured
    report2 = evaluate_outcomes(
        forecast_log=flog,
        outcomes_log=olog,
        now_utc=now,
        batch_fetcher=lambda ids: (_ for _ in ()).throw(AssertionError("should not call X v2 when cached")),
        fetcher=lambda tid: (_ for _ in ()).throw(AssertionError("should not call fallback when cached")),
        pace_seconds=0.0,
    )
    assert report2["newly_fetched"] == 0
    assert report2["spearman_rho_views"] == 1.0


def test_build_live_reply_queue_from_hot_watch_with_batched_enrichment(tmp_path):
    """--scout-queue reads fresh <6h hot-watch JSONL, batch-enriches <=25 candidates, and writes Top-5 queue."""
    hot_dir = tmp_path / "x-hot-watch"
    hot_dir.mkdir()
    now = dt.datetime(2027, 1, 2, 16, 0, 0, tzinfo=dt.timezone.utc)

    # 5 fresh (<6h) candidates + 1 stale (>6h) candidate in hot.jsonl
    rows = [
        {"post_id": "1001", "author": "creator1", "queued_utc": (now - dt.timedelta(hours=1)).isoformat().replace("+00:00", "Z")},
        {"post_id": "1002", "author": "creator2", "queued_utc": (now - dt.timedelta(hours=1.5)).isoformat().replace("+00:00", "Z")},
        {"post_id": "1003", "author": "creator3", "queued_utc": (now - dt.timedelta(hours=2)).isoformat().replace("+00:00", "Z")},
        {"post_id": "1004", "author": "creator4", "queued_utc": (now - dt.timedelta(hours=2.5)).isoformat().replace("+00:00", "Z")},
        {"post_id": "1005", "author": "creator5", "queued_utc": (now - dt.timedelta(hours=3)).isoformat().replace("+00:00", "Z")},
        {"post_id": "9999", "author": "stale_old", "queued_utc": (now - dt.timedelta(hours=12)).isoformat().replace("+00:00", "Z")},
    ]
    (hot_dir / "hot.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    enriched_calls = []

    def fake_enrich(ids):
        enriched_calls.append(list(ids))
        return {
            "1001": {"created_at": (now - dt.timedelta(hours=0.8)).isoformat().replace("+00:00", "Z"), "likes": 300, "replies": 12, "views": 80_000, "followers": 4_000, "is_root": True, "text": "Hot rising science root"},
            "1002": {"created_at": (now - dt.timedelta(hours=1.0)).isoformat().replace("+00:00", "Z"), "likes": 180, "replies": 10, "views": 40_000, "followers": 20_000, "is_root": True, "text": "Second rising root"},
            "1003": {"created_at": (now - dt.timedelta(hours=1.2)).isoformat().replace("+00:00", "Z"), "likes": 140, "replies": 9, "views": 30_000, "followers": 25_000, "is_root": True, "text": "Third rising root"},
            "1004": {"created_at": (now - dt.timedelta(hours=1.5)).isoformat().replace("+00:00", "Z"), "likes": 120, "replies": 8, "views": 25_000, "followers": 30_000, "is_root": True, "text": "Fourth rising root"},
            "1005": {"created_at": (now - dt.timedelta(hours=2.0)).isoformat().replace("+00:00", "Z"), "likes": 50, "replies": 24, "views": 8_000, "followers": 2_000, "is_root": True, "text": "Underrepresented explore bucket"},
        }

    out_path = tmp_path / "reply_guy_queue.json"
    flog = tmp_path / "forecasts.jsonl"
    doc = build_live_reply_queue(
        hot_watch_source=hot_dir,
        output_path=out_path,
        ledger_path=None,
        forecast_log=flog,
        top_k=5,
        seed=42,
        now_utc=now,
        enrich_fetcher=fake_enrich,
    )

    assert len(enriched_calls) == 1
    assert set(enriched_calls[0]) == {"1001", "1002", "1003", "1004", "1005"}  # 9999 filtered out as >6h
    assert doc["candidates_loaded"] == 5
    assert doc["candidates_enriched"] == 5
    assert doc["eligible_count"] == 5
    assert len(doc["queue"]) == 5
    assert [q["slot_type"] for q in doc["queue"]] == ["exploit", "exploit", "exploit", "explore", "exploit"]
    assert doc["queue"][0]["tweet_id"] == "1001"
    assert out_path.exists()
    persisted = json.loads(out_path.read_text(encoding="utf-8"))
    assert len(persisted["queue"]) == 5
