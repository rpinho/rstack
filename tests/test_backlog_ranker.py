import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import backlog_ranker as br
import backtest_backlog_ranker as bt


@pytest.mark.parametrize("topic, genre", [
    ("Bermuda Triangle shipping audit", "earth"),
    ("Satellite lightning in hurricanes", "earth"),
    ("Sinkholes on Earth and in space", "earth"),
    ("AI medical trial audit", "medical"),
    ("NBA GOAT benchmark using AI models", "sports"),
    ("UFC and MMA judge scoring bias audit", "sports"),
    ("Coital-Bench: 3D Biomechanics Arena Across 25 Frontier Models", "ai_benchmark"),
    ("Pelvic biomechanics arena for AI models", "ai_benchmark"),
    ("Frontier AI benchmark", "ai_benchmark"),
    ("Rogue wave on Christmas Eve", "earth"),
    ("Collapsing Wave-Packet Supertask Computer (1+1D Spherical GR)", "space"),
])
def test_topic_over_generic_keywords(topic, genre):
    item = {"title": topic, "id": "medical", "whats_missing": "clinical trials", "repo": "ai"}
    assert br.x_genre(item) == genre


def test_explicit_inputs_enriched_idempotently():
    item = dict(id="x", title="Bermuda Triangle 2,000 Shipwrecks", x_tam=90, x_debate=84,
                qt_magnet=84, visual_05s=84, tam=90, status="READY")
    data = {"items": [item]}
    assert br.heuristic_x_score(item) == 85.8
    br.enrich_scores(data, recent_genres=[])
    once = dict(item)
    br.enrich_scores(data, recent_genres=[])
    assert item == once
    assert br.heuristic_x_score(item) == 85.8
    assert item["x_score"] == round(0.5 * br.compute_scope_signal(item) + 0.5 * br.compute_stakes_novelty(item), 1)


def test_scope_and_stakes_separate_flagship_from_single_paper_rct():
    mega_audit = br.auto_score_item({
        "id": "cardio-autoimmune-rct-audit-2026",
        "title": "Heart Attack PCI Trial Primary-Outcome Reversal (4,496-Paper Cardiology RCT Audit)",
        "genre": "Health & Medicine",
        "conclusion_reversal": True,
    })
    space_disc = br.auto_score_item({
        "id": "sdss-j141036-repeat-flare-2027",
        "title": "A Previously Unreported Second Infrared Flare (5.46 yr Later) in Galaxy SDSS J141036",
        "genre": "Astronomy & Space",
        "novelty_discovery": True,
    })
    single_rct = br.auto_score_item({
        "id": "rct-pmid39800452-primary-claim",
        "title": "Blarcamesine success claim counts a secondary endpoint (PMID:39800452 / NCT03790709)",
        "genre": "Disease RCT Audit (Neurology)",
        "source_factory": "factory-101-disease-rct",
        "audit_level": "Level-2",
        "conclusion_reversal": False,
    })
    assert br.is_single_paper_audit(single_rct)
    assert not br.is_single_paper_audit(mega_audit)
    assert br.compute_scope_signal(mega_audit) > br.compute_scope_signal(single_rct) + 40
    assert br.compute_scope_signal(space_disc) > br.compute_scope_signal(single_rct) + 40
    assert br.compute_x_score(mega_audit) > br.compute_x_score(single_rct) + 25
    assert br.compute_x_score(space_disc) > br.compute_x_score(single_rct) + 25


def test_recent_published_genres_merges_and_orders(tmp_path):
    ledger = {
        "account": "@rpinho_sci",
        "tweets": [
            {"id": "10", "conversation_id": "10", "created_at": "2026-12-28T10:00:00Z", "text": "Hurricane lightning audit"},
            {"id": "11", "conversation_id": "10", "created_at": "2026-12-28T10:05:00Z", "text": "Reply ignored"},
        ],
        "posts": [
            {"type": "reply", "tweet_id": "12", "posted_at_utc": "2026-12-29T00:00:00Z", "text": "Reply ignored"},
            {"type": "launch_root", "tweet_id": "13", "posted_at_utc": "2026-12-30T00:00:00Z", "topic": "soccer-bench-v1"},
            {"type": "launch_root", "tweet_id": "14", "posted_at_utc": "2027-01-01T00:00:00Z", "campaign": "glp1_metabolic_rct_audit_2026"},
        ],
    }
    p = tmp_path / "ledger.json"
    p.write_text(json.dumps(ledger), encoding="utf-8")
    assert br.recent_published_genres(p, window=5) == ["medical", "sports", "earth"]


def test_spearman_average_ties_and_constant():
    assert bt.ranks([2, 3, 2, 1]) == [2.5, 4, 2.5, 1]
    assert bt.spearman([1, 2, 2], [3, 2, 1]) == pytest.approx(-0.8660254)
    assert bt.spearman([2, 2], [3, 4]) is None


def test_root_selection_and_cache_validation(tmp_path):
    root = dict(id="1", conversation_id="1", created_at="2026-12-20", text="A",
                public_metrics=dict(impression_count=10, like_count=1))
    ledger = dict(account="@example", tweets=[
        root, dict(root, id="2", text="Reply"),
        dict(root, id="3", conversation_id="3", text="Quote", referenced_tweets=[{"type": "quoted"}]),
        dict(root, id="4", conversation_id="4", text="A https://example.org/other"),
        dict(root, id="5", conversation_id="5", text="Missing", public_metrics={"like_count": 0}),
    ])
    backlog = {"items": [dict(status="PUBLISHED", published_url="https://example.org/status/1",
                              title="Space", x_tam=88)]}
    fx = dict(id="1", author={"screen_name": "other"}, views=900, likes=1)
    path = tmp_path / "fx1.json"
    path.write_text(json.dumps({"tweet": fx}))
    native, later, refreshed = bt.observations(ledger, backlog, tmp_path)
    assert len(native) == 1 and native[0].matched and native[0].item["x_tam"] == 88
    assert native == refreshed and not later
    fx["author"]["screen_name"] = "example"
    path.write_text(json.dumps({"tweet": fx}))
    assert bt.observations(ledger, backlog, tmp_path)[2][0].views == 900


def test_new_root_needs_verified_identity_and_views(tmp_path):
    ledger = dict(account="example", tweets=[], posts=[
        dict(type="root", url="https://example.org/status/7"),
        dict(type="root", url="https://example.org/status/7"),
    ])
    tweet = dict(id="7", author={"screen_name": "example"}, text="Hurricane",
                 views=0, likes=0, created_timestamp=1800000000)
    fx = tmp_path / "fx7.json"
    fx.write_text(json.dumps({"tweet": tweet}))
    vx = tmp_path / "7.json"
    meta = dict(tweetID="7", conversationID="8", user_screen_name="example")
    vx.write_text(json.dumps(meta))

    def later():
        return bt.observations(ledger, {"items": []}, tmp_path)[1]

    assert not later()
    meta["conversationID"] = "7"
    vx.write_text(json.dumps(meta))
    assert len(later()) == 1 and later()[0].views == 0
    tweet["views"] = None
    fx.write_text(json.dumps({"tweet": tweet}))
    assert not later()


def test_tiers_and_held_out_genre_fallback():
    assert [bt.tier(v) for v in [0, 499, 500, 2000, 10000, 100000]] == [7.5, 7.5, 30, 55, 77.5, 95]
    rows = [bt.Row({"title": "Medical"}, 100000, 0, False),
            bt.Row({"title": "Hurricane"}, 0, 0, False)]
    assert bt.fit(rows) == {"pooled": 50, "medical": 60, "earth": 40}
    assert [x["prior"] for x in bt.evaluate(rows)] == [10, 100]


def test_heavy_ranker_multi_action_target_monotonic():
    base = bt.heavy_ranker_target(1000, likes=10, bookmarks=2, retweets=1, replies=1, quotes=0)
    more_bm = bt.heavy_ranker_target(1000, likes=10, bookmarks=20, retweets=1, replies=1, quotes=0)
    more_rt = bt.heavy_ranker_target(1000, likes=10, bookmarks=2, retweets=15, replies=1, quotes=0)
    more_qt = bt.heavy_ranker_target(1000, likes=10, bookmarks=2, retweets=1, replies=1, quotes=5, qt_follower_weight=2.0)
    assert more_bm > base
    assert more_rt > base
    assert more_qt > base


def test_x_queue_exploit_explore_and_video_rotation():
    items = [
        {"id": "med1", "title": "10,000-Paper Clinical Trial Reversal", "genre": "medical", "conclusion_reversal": True, "prestige": 90, "visual_cinema": 70},
        {"id": "space1", "title": "Previously Unreported Galaxy Survey of 5,000 Stars", "genre": "space", "novelty_discovery": True, "prestige": 88, "visual_cinema": 92},
        {"id": "bench1", "title": "50-Model Frontier AI Benchmark Arena", "genre": "ai_benchmark", "prestige": 86, "visual_cinema": 80},
        {"id": "earth1", "title": "Ocean Seismic Buoy Survey", "genre": "earth", "prestige": 84, "visual_cinema": 88},
        {"id": "sports1", "title": "UFC Judging Scorecard Audit", "genre": "sports", "prestige": 82, "visual_cinema": 85},
    ]
    recent_20 = ["medical"] * 8 + ["space"] * 7 + ["ai_benchmark"] * 5
    q = br.build_x_queue(items, recent_genres=recent_20, seed=42)
    assert [r["slot_type"] for r in q[:4]] == ["exploit", "exploit", "exploit", "explore"]
    # Slot 1 must not repeat last_root_genre ("medical")
    assert q[0]["x_genre"] != "medical"
    # Slot 4 must explore one of the 0-count genres ("earth" or "sports") with positive selection_prob
    assert q[3]["x_genre"] in ("earth", "sports")
    assert 0.0 < q[3]["selection_prob"] <= 1.0
    assert q[3]["candidate_count"] >= 1

    # Shared video rotation: least-recently-posted genres first, visual_cinema tie-break
    vid_q = br.build_video_rotation_queue(items, recent_genres=["medical", "space", "ai_benchmark"])
    # Never-posted genres ("earth" cinema=88, "sports" cinema=85) must come before posted ones, ordered by visual_cinema
    assert [r["id"] for r in vid_q[:2]] == ["earth1", "sports1"]
    assert all(r["slot_type"] == "rotation" for r in vid_q)


# =============================================================================
# 6 P2 Invariants from OFFLINE_ALGORITHM_OBJECTIVE_AUDIT_2027.md
# =============================================================================

def test_invariant_story_isolation():
    """Invariant 1: Appending IG /stories/ rows cannot change any Reel metric, count, or rank."""
    now = datetime(2027, 1, 2, 15, 0, tzinfo=timezone.utc)
    mature_ts = (now - timedelta(days=14)).isoformat().replace("+00:00", "Z")
    reels = [
        {
            "id": "r1", "platform": "instagram", "published_at": mature_ts,
            "url": "https://www.instagram.com/reel/AAA111/", "media_type": "video",
            "content": "Galaxy stars survey across 5,000 stars", "views": 2200, "likes": 120, "shares": 25, "comments": 6, "saves": 30,
        },
        {
            "id": "r2", "platform": "instagram", "published_at": mature_ts,
            "url": "https://www.instagram.com/reel/BBB222/", "media_type": "video",
            "content": "Clinical trial audit across 4,000 papers", "views": 600, "likes": 12, "shares": 2, "comments": 1, "saves": 4,
        },
        {
            "id": "r3", "platform": "instagram", "published_at": mature_ts,
            "url": "https://www.instagram.com/reel/CCC333/", "media_type": "video",
            "content": "NBA GOAT biomechanics analysis", "views": 3500, "likes": 200, "shares": 40, "comments": 10, "saves": 50,
        },
    ]
    stories = [
        {
            "id": f"s{i}", "platform": "instagram", "published_at": mature_ts,
            "url": f"https://www.instagram.com/stories/rpinho_sci/{1000 + i}/", "media_type": "video",
            "content": "", "views": 14, "likes": 0, "shares": 0, "comments": 0, "saves": 0,
        }
        for i in range(15)
    ]
    clean_eval = bt.evaluate_video(reels, "instagram", now=now)
    polluted_eval = bt.evaluate_video(reels + stories, "instagram", now=now)
    assert len(clean_eval) == 3
    assert polluted_eval == clean_eval


def test_invariant_temporal_isolation():
    """Invariant 2: Mutating future rows t >= T cannot alter predictions for t < T; <7d immature rows are excluded."""
    now = datetime(2027, 1, 20, 0, 0, tzinfo=timezone.utc)
    rows = [
        bt.Row(br.auto_score_item({"title": f"Study {i} across {100 * (i + 1)} papers"}), 500 + 200 * i, 10 + i, False,
               created_at=(now - timedelta(days=30 - i)).isoformat().replace("+00:00", "Z"))
        for i in range(10)
    ]
    # Add an immature (< 7d) row at the end
    immature = bt.Row(
        br.auto_score_item({"title": "Brand new immature post 50,000 papers"}), 999999, 5000, False,
        created_at=(now - timedelta(days=2)).isoformat().replace("+00:00", "Z"),
    )
    fwd_before = bt.evaluate_forward(rows + [immature], min_train=3, now=now)
    assert len(fwd_before) == 7  # 10 mature rows -> indices 3..9 evaluated; immature excluded

    # Mutate all future rows t >= 6 (indices 6, 7, 8, 9) drastically
    mutated = list(rows)
    for idx in range(6, 10):
        mutated[idx] = bt.Row(
            br.auto_score_item({"title": "Mutated future outlier 999,999 papers"}), 9999999, 99999, False,
            created_at=rows[idx].created_at,
        )
    fwd_after = bt.evaluate_forward(mutated + [immature], min_train=3, now=now)
    # Predictions for t < 6 (positions 0, 1, 2 in fwd output corresponding to indices 3, 4, 5) MUST be identical
    for k in range(3):
        assert fwd_before[k] == fwd_after[k]


def test_invariant_missing_aigc_is_none():
    """Invariant 3: Missing isAiGenerated parses as None, never silently False."""
    assert bt.parse_is_ai_generated({"id": "1", "platform": "tiktok"}) is None
    assert bt.parse_is_ai_generated({"id": "2", "isAiGenerated": None}) is None
    assert bt.parse_is_ai_generated({"id": "3", "isAiGenerated": False}) is False
    assert bt.parse_is_ai_generated({"id": "4", "isAiGenerated": True}) is True


def test_invariant_negation_and_winner_noun_invariance():
    """Invariant 4: Negated phrases ('not hidden', 'no video') and retrospective winner nouns cannot boost scores."""
    base = br.auto_score_item({"id": "b0", "title": "Survey results in ocean archive", "genre": "Earth"})
    neg_hidden = br.auto_score_item({"id": "b1", "title": "Survey results not hidden in ocean archive", "genre": "Earth"})
    neg_video = br.auto_score_item({"id": "b2", "title": "Survey results with no video in ocean archive", "genre": "Earth"})
    neg_novel = br.auto_score_item({"id": "b3", "title": "Survey results not newly discovered in ocean archive", "genre": "Earth"})
    winner_nouns = br.auto_score_item({"id": "b4", "title": "Kilauea rogue wave dyson survey results in ocean archive", "genre": "Earth"})

    base_x = br.compute_x_score(base)
    base_vid = br.compute_ig_reels_score(base)
    for variant in (neg_hidden, neg_video, neg_novel, winner_nouns):
        assert br.compute_x_score(variant) <= base_x
        assert br.compute_ig_reels_score(variant) <= base_vid
        assert br.compute_tiktok_score(variant) <= base_vid


def test_invariant_queue_consistency():
    """Invariant 5: Adding a blocked 100-score item cannot reorder eligible ready challengers."""
    ready_a = {
        "id": "ready-a", "title": "10,000-Paper Clinical Trial Audit", "genre": "medical",
        "status": "READY", "ready_to_publish": "YES", "prestige": 88,
    }
    ready_b = {
        "id": "ready-b", "title": "50-Model Frontier AI Benchmark", "genre": "ai_benchmark",
        "status": "READY", "ready_to_publish": "YES", "prestige": 85,
    }
    ready_c = {
        "id": "ready-c", "title": "Previously Unreported Galaxy Survey", "genre": "space",
        "status": "READY", "ready_to_publish": "YES", "novelty_discovery": True, "prestige": 84,
    }
    sched = {
        "id": "sched-item", "title": "Routine Single Note", "genre": "other",
        "status": "SCHEDULED", "ready_to_publish": "YES", "prestige": 70,
    }
    blocked_100 = {
        "id": "blocked-100", "title": "100,000-Paper Fatal Reversal Previously Unreported",
        "genre": "medical", "status": "BLOCKED_GATE_FAIL", "ready_to_publish": "NO",
        "conclusion_reversal": True, "novelty_discovery": True, "prestige": 100, "x_score": 100.0,
    }

    data_clean = {"items": [dict(ready_a), dict(ready_b), dict(ready_c), dict(sched)]}
    data_with_blocked = {"items": [dict(ready_a), dict(ready_b), dict(ready_c), dict(sched), dict(blocked_100)]}

    br.enrich_scores(data_clean, recent_genres=["earth"], seed=7)
    br.enrich_scores(data_with_blocked, recent_genres=["earth"], seed=7)

    ready_q_clean = br.build_x_queue([it for it in data_clean["items"] if br._is_ready_candidate(it)], recent_genres=["earth"], seed=7)
    ready_q_blocked = br.build_x_queue([it for it in data_with_blocked["items"] if br._is_ready_candidate(it)], recent_genres=["earth"], seed=7)
    assert [it["id"] for it in ready_q_clean] == [it["id"] for it in ready_q_blocked]

    pre_clean = br.check_preemption(data_clean, scheduled_id="sched-item")
    pre_blocked = br.check_preemption(data_with_blocked, scheduled_id="sched-item")
    assert [c["id"] for c in pre_clean["challengers"]] == [c["id"] for c in pre_blocked["challengers"]]


def test_invariant_positive_exploration_support():
    """Invariant 6: Every ready non-blocked genre has positive selection probability (zero 65-floor starvation)."""
    items = [
        {"id": "med-hi", "title": "10,000-Paper Clinical Trial Reversal", "genre": "medical", "conclusion_reversal": True, "prestige": 92, "status": "READY", "ready_to_publish": "YES"},
        {"id": "space-hi", "title": "Previously Unreported Galaxy Survey of 5,000 Stars", "genre": "space", "novelty_discovery": True, "prestige": 90, "status": "READY", "ready_to_publish": "YES"},
        {"id": "bench-hi", "title": "50-Model Frontier AI Benchmark Arena", "genre": "ai_benchmark", "prestige": 88, "status": "READY", "ready_to_publish": "YES"},
        # Low-score (< 65) ready items in underrepresented genres must NOT be starved
        {"id": "earth-low", "title": "Routine Ocean Buoy Note", "genre": "earth", "prestige": 75, "status": "READY", "ready_to_publish": "YES"},
        {"id": "formal-low", "title": "Lean Proof Verification Note", "genre": "formal", "prestige": 75, "status": "READY", "ready_to_publish": "YES"},
        {"id": "other-low", "title": "Historical Cipher Note", "genre": "other", "prestige": 75, "status": "READY", "ready_to_publish": "YES"},
    ]
    for it in items:
        br.auto_score_item(it)
        it["x_score"] = br.compute_x_score(it)
        it["x_genre"] = br.x_genre(it)

    assert items[3]["x_score"] < 65.0
    assert items[4]["x_score"] < 65.0
    assert items[5]["x_score"] < 65.0

    # All underrepresented genres are equally 0-count in recent_20; across seeds each must be selectable in Slot 4
    recent_20 = ["medical"] * 8 + ["space"] * 7 + ["ai_benchmark"] * 5
    seen_slot4_genres = set()
    for seed in range(30):
        q = br.build_x_queue(items, recent_genres=recent_20, seed=seed)
        assert len(q) == len(items)  # zero floor starvation
        slot4 = q[3]
        assert slot4["slot_type"] == "explore"
        assert slot4["selection_prob"] > 0.0
        seen_slot4_genres.add(slot4["x_genre"])
    assert {"earth", "formal", "other"}.issubset(seen_slot4_genres)
