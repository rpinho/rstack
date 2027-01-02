import json
import sys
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
    ("Frontier AI benchmark", "ai_benchmark"),
    ("Rogue wave on Christmas Eve", "earth"),
    ("Collapsing Wave-Packet Supertask Computer (1+1D Spherical GR)", "space"),
])
def test_topic_over_generic_keywords(topic, genre):
    item = {"title": topic, "id": "medical", "whats_missing": "clinical trials", "repo": "ai"}
    assert br.x_genre(item) == genre


def test_explicit_inputs_recalibrated_once():
    item = dict(id="x", title="Bermuda Triangle", x_tam=90, x_debate=84,
                qt_magnet=84, visual_05s=84, tam=90, status="READY")
    data = {"items": [item]}
    assert br.heuristic_x_score(item) == 85.8
    assert br.compute_x_score(item, {"pooled": 40}, recent_genres=[]) < 85.8
    br.enrich_scores(data, recent_genres=[])
    assert item["x_score"] < 85.8
    once = dict(item)
    br.enrich_scores(data, recent_genres=[])
    assert item == once
    assert br.heuristic_x_score(item) == 85.8


def test_scope_and_stakes_separate_flagship_from_single_paper_rct():
    mega_audit = br.auto_score_item({
        "id": "cardio-autoimmune-rct-audit-2026",
        "title": "Heart Attack PCI Trial Primary-Outcome Reversal (4,496-Paper Cardiology RCT Audit)",
        "genre": "Health & Medicine",
        "conclusion_reversal": True,
    })
    space_disc = br.auto_score_item({
        "id": "sdss-j141036-repeat-mir-flare-2027",
        "title": "A Previously Unreported Second Mid-IR Flare (5.46 yr Later) in Black-Hole Galaxy SDSS J141036.81+265425.0",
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
    assert br.compute_x_score(mega_audit) > br.compute_x_score(single_rct) + 15
    assert br.compute_x_score(space_disc) > br.compute_x_score(single_rct) + 10


def test_topic_diversity_penalty_decays_saturated_genre_only():
    space_disc = br.auto_score_item({
        "id": "sdss-j141036-repeat-mir-flare-2027",
        "title": "A Previously Unreported Second Mid-IR Flare in Black-Hole Galaxy",
        "genre": "Astronomy & Space",
        "novelty_discovery": True,
    })
    mega_med = br.auto_score_item({
        "id": "cardio-autoimmune-rct-audit-2026",
        "title": "Heart Attack PCI Trial Primary-Outcome Reversal (4,496-Paper Audit)",
        "genre": "Health & Medicine",
        "conclusion_reversal": True,
    })
    single_rct = br.auto_score_item({
        "id": "rct-pmid39800452-primary-claim",
        "title": "Secondary endpoint miscount (PMID:39800452)",
        "genre": "Disease RCT Audit",
        "source_factory": "factory-101-disease-rct",
    })
    recent = ["medical", "medical", "science", "ai_benchmark", "sports"]
    assert br.topic_diversity_penalty(space_disc, recent) == 0.0
    p_mega = br.topic_diversity_penalty(mega_med, recent)
    p_single = br.topic_diversity_penalty(single_rct, recent)
    assert p_single > p_mega > 0.0
    assert br.compute_x_score(single_rct, recent_genres=recent) < br.compute_x_score(single_rct, recent_genres=[])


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


def test_per_platform_ig_and_tiktok_prefer_visual_cinema_over_text_audits():
    space_flare = br.auto_score_item({
        "id": "sdss-j141036-repeat-mir-flare-2027",
        "title": "A Previously Unreported Second Mid-IR Flare in Black-Hole Galaxy",
        "genre": "Astronomy & Space",
        "novelty_discovery": True,
    })
    single_rct = br.auto_score_item({
        "id": "rct-pmid39800452-primary-claim",
        "title": "Secondary endpoint miscount (PMID:39800452)",
        "genre": "Disease RCT Audit",
        "source_factory": "factory-101-disease-rct",
    })
    assert br.heuristic_ig_reels_score(space_flare) > br.heuristic_ig_reels_score(single_rct) + 20
    assert br.heuristic_tiktok_score(space_flare) > br.heuristic_tiktok_score(single_rct) + 30
    assert br.compute_ig_reels_score(space_flare) > br.compute_ig_reels_score(single_rct) + 15
    assert br.compute_tiktok_score(space_flare) > br.compute_tiktok_score(single_rct) + 15


def test_spearman_average_ties_and_constant():
    assert bt.ranks([2, 3, 2, 1]) == [2.5, 4, 2.5, 1]
    assert bt.spearman([1, 2, 2], [3, 2, 1]) == pytest.approx(-0.8660254)
    assert bt.spearman([2, 2], [3, 4]) is None


def test_holdout_cannot_affect_its_prediction():
    rows = [bt.Row(br.auto_score_item({"title": title}), v, 3, False) for title, v in
            [("Hurricane", 0), ("Hurricane", 11000), ("Stars", 100), ("Medical", 6000)]]
    before = bt.evaluate(rows)
    for i, row in enumerate(rows):
        changed = rows.copy()
        changed[i] = bt.Row(row.item, 999999, 999, False)
        after = bt.evaluate(changed)[i]
        for col in ("old", "new", "tier75", "log", "prior"):
            assert before[i][col] == after[col]
    assert before[-1]["prior"] == bt.fit(rows[:-1])["pooled"]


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


def test_mmr_rerank_interleaves_same_topic_clusters():
    items = [
        {"id": "med1", "title": "Heart Attack PCI Trial Audit (4,000 Papers)", "genre": "medical", "x_score": 82.0, "overall_virality": 85.0, "prestige": 88},
        {"id": "med2", "title": "Diabetes GLP-1 Clinical Trial Audit (5,000 Papers)", "genre": "medical", "x_score": 81.5, "overall_virality": 84.0, "prestige": 86},
        {"id": "med3", "title": "Cancer Oncology RCT Audit (3,500 Papers)", "genre": "medical", "x_score": 81.0, "overall_virality": 83.0, "prestige": 85},
        {"id": "space1", "title": "Previously Unreported Black-Hole Galaxy Mid-IR Flare", "genre": "space", "x_score": 79.0, "overall_virality": 82.0, "prestige": 84},
        {"id": "bench1", "title": "50-Model Frontier AI Benchmark Arena", "genre": "ai_benchmark", "x_score": 78.0, "overall_virality": 80.0, "prestige": 82},
    ]
    ranked = br.mmr_rerank(items, channel="x")
    top3_buckets = [br.mmr_topic_bucket(it) for it in ranked[:3]]
    assert ranked[0]["id"] == "med1"
    assert len(set(top3_buckets)) == 3
    assert ranked[1]["id"] in ("space1", "bench1")


def test_trend_heat_boost_applies_36h_half_life_and_physics_mapping():
    from datetime import datetime, timezone
    heat = {
        "updated_at_utc": "2027-01-01T00:00:00Z",
        "half_life_hours": 36.0,
        "genre_heat": {"physics": 1.0, "space": 0.25},
        "genre_boost": {"physics": 4.0, "space": 1.0},
    }
    phys_item = {"title": "Collapsing Wave-Packet Supertask Computer (1+1D Spherical GR)", "genre": "Physics"}
    t0 = datetime(2027, 1, 1, 0, 0, tzinfo=timezone.utc)
    t36 = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)
    assert br.trend_heat_boost(phys_item, trend_heat=heat, now=t0) == pytest.approx(4.0)
    assert br.trend_heat_boost(phys_item, trend_heat=heat, now=t36) == pytest.approx(2.0)


def test_video_loocv_holdout_cannot_affect_its_prediction():
    posts = [
        {"platform": "instagram", "content": "Black hole flare animation", "views": 2000, "likes": 100, "shares": 20, "comments": 5, "saves": 30},
        {"platform": "instagram", "content": "Rogue wave 79-ft ocean buoy", "views": 1800, "likes": 80, "shares": 15, "comments": 4, "saves": 20},
        {"platform": "instagram", "content": "Clinical trial audit paper", "views": 400, "likes": 5, "shares": 0, "comments": 0, "saves": 1},
        {"platform": "instagram", "content": "NBA GOAT 3D pose physics", "views": 3500, "likes": 200, "shares": 40, "comments": 10, "saves": 50},
    ]
    before = bt.evaluate_video(posts, "instagram")
    for i in range(len(posts)):
        mod = [dict(p) for p in posts]
        mod[i]["views"] = 999999
        mod[i]["shares"] = 9999
        after = bt.evaluate_video(mod, "instagram")[i]
        assert before[i]["new"] == after["new"]
        assert before[i]["heur"] == after["heur"]


def test_3platform_loocv_and_mmr_diversity_regression_floor():
    """Tier-2 regression floor: never regress multi-action LOOCV across X/IG/TikTok or MMR diversity."""
    root = Path(__file__).resolve().parents[1]
    zernio = root / "state/zernio_historical_metrics.json"
    if zernio.exists():
        import json
        posts = json.loads(zernio.read_text()).get("posts", [])
        ig_eval = bt.evaluate_video(posts, "instagram")
        tt_eval = bt.evaluate_video(posts, "tiktok")
        if len(ig_eval) >= 30:
            rho_ig = bt.spearman([r["new"] for r in ig_eval], [r["multi"] for r in ig_eval])
            assert rho_ig >= 0.55, f"IG Reels LOOCV regressed: {rho_ig:.3f}"
        if len(tt_eval) >= 20:
            rho_tt = bt.spearman([r["new"] for r in tt_eval], [r["multi"] for r in tt_eval])
            assert rho_tt >= 0.15, f"TikTok LOOCV regressed: {rho_tt:.3f}"
    # Verify MMR never stacks consecutive same-topic items when distinct topics exist
    sample = [
        {"id": f"m{i}", "title": f"Clinical Trial Audit {i}", "genre": "medical", "x_score": 80 - i, "overall_virality": 70}
        for i in range(4)
    ] + [
        {"id": "s1", "title": "Black Hole Flare", "genre": "space", "x_score": 76, "overall_virality": 70},
        {"id": "b1", "title": "Gym Bench", "genre": "ai_benchmark", "x_score": 75, "overall_virality": 70},
    ]
    ranked = br.mmr_rerank(sample)
    assert ranked[0]["genre"] != ranked[1]["genre"]


def test_visual_discovery_beats_dry_subthreshold_audit_on_ig_and_tiktok():
    gwosc_dry = br.auto_score_item({
        "id": "gwosc-subthreshold-audit-2026",
        "title": "LIGO GWOSC Open Strain Sub-Threshold Coincident Trigger & Glitch-Morphology Audit (O1-O3b, All 22 Marginal Triggers)",
        "genre": "Physics & Space",
        "category": "gravitational-waves",
        "tam": 70, "dm_shareability": 52, "visual_05s": 76, "ig_tam": 62,
        "visual_cinema": 72, "text_heavy": 1, "sfw_clean": 1,
    })
    nba_goat = br.auto_score_item({
        "id": "goat-bench-nba",
        "title": "GOAT-BENCH NBA: Blind 3D Biomechanics vs. Named Reputation",
        "genre": "Sports GOAT",
        "category": "sports-goat",
        "tam": 88, "dm_shareability": 86, "visual_05s": 86, "ig_tam": 88,
        "visual_cinema": 82, "text_heavy": 0, "sfw_clean": 1,
    })
    gw_comp = br.auto_score_item({
        "id": "gravitational_wave_computer_2027",
        "title": "Collapsing Wave-Packet Supertask Computer (1+1D Spherical GR): The Error-Correction Black-Hole Paradox",
        "genre": "Physics & Space",
        "novelty_discovery": True,
        "tam": 90, "dm_shareability": 86, "visual_05s": 90, "ig_tam": 88,
        "visual_cinema": 92, "text_heavy": 0, "sfw_clean": 1,
    })
    assert br.is_dry_statistical_audit(gwosc_dry)
    assert not br.is_dry_statistical_audit(nba_goat)
    assert not br.is_dry_statistical_audit(gw_comp)
    assert br.is_visual_discovery_story(gw_comp)
    assert br.compute_ig_reels_score(gw_comp) > br.compute_ig_reels_score(gwosc_dry) + 15
    assert br.compute_ig_reels_score(nba_goat) > br.compute_ig_reels_score(gwosc_dry) + 10
    assert br.compute_tiktok_score(gw_comp) > br.compute_tiktok_score(gwosc_dry) + 15


def test_partition_by_ready_floor_separates_sub_65_filler():
    items = [
        {"id": "flagship", "x_score": 78.5},
        {"id": "borderline", "x_score": 65.0},
        {"id": "filler", "x_score": 57.4},
    ]
    above, below = br.partition_by_ready_floor(items, score_key="x_score")
    assert [it["id"] for it in above] == ["flagship", "borderline"]
    assert [it["id"] for it in below] == ["filler"]
