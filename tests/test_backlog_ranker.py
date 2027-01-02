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
])
def test_topic_over_generic_keywords(topic, genre):
    item = {"title": topic, "id": "medical", "whats_missing": "clinical trials", "repo": "ai"}
    assert br.x_genre(item) == genre


def test_explicit_inputs_recalibrated_once():
    item = dict(id="x", title="Bermuda Triangle", x_tam=90, x_debate=84,
                qt_magnet=84, visual_05s=84, tam=90, status="READY")
    data = {"items": [item]}
    assert br.heuristic_x_score(item) == 85.8
    assert br.compute_x_score(item, {"pooled": 40}) == 51.5
    br.enrich_scores(data)
    assert item["x_score"] < 85.8
    once = dict(item)
    br.enrich_scores(data)
    assert item == once
    assert br.heuristic_x_score(item) == 85.8


def test_spearman_average_ties_and_constant():
    assert bt.ranks([2, 3, 2, 1]) == [2.5, 4, 2.5, 1]
    assert bt.spearman([1, 2, 2], [3, 2, 1]) == pytest.approx(-0.8660254)
    assert bt.spearman([2, 2], [3, 4]) is None


def test_holdout_cannot_affect_its_prediction():
    rows = [bt.Row({"title": title}, v, 3, False) for title, v in
            [("Hurricane", 0), ("Hurricane", 11000), ("Stars", 100), ("Medical", 6000)]]
    before = bt.evaluate(rows)
    for i, row in enumerate(rows):
        changed = rows.copy()
        changed[i] = bt.Row(row.item, 999999, 999, False)
        after = bt.evaluate(changed)[i]
        for col in ("old", "new", "log", "prior"):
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
