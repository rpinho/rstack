from pathlib import Path
from tools.factory_seed_gate import check_factory_seed, check_trend_hype


def test_unrefereed_seed_is_blocked(tmp_path: Path):
    seed = tmp_path / "BAD_SEED.md"
    seed.write_text("# Wishlist\n\n1. Planet Nine\n2. Aliens\n", encoding="utf-8")
    res = check_factory_seed(seed)
    assert not res["ok"]
    assert res["code"] == "UNREFEREED_FACTORY_SEED"
    assert len(res["errors"]) == 3


def test_single_lab_seed_is_blocked(tmp_path: Path):
    seed = tmp_path / "ONE_LAB_SEED.md"
    seed.write_text(
        "# Wishlist\n\n**Refereed by:** Claude Opus 5.6\n\n## Hard Quality Gate\n- x\n\n## Cut\n- y\n",
        encoding="utf-8",
    )
    res = check_factory_seed(seed)
    assert not res["ok"]
    assert res["labs_found"] == ["anthropic"]


def test_cross_lab_refereed_seed_passes(tmp_path: Path):
    seed = tmp_path / "GOOD_SEED.md"
    seed.write_text(
        "# Wishlist v2\n\n**Refereed by:** Blind Cross-Lab Court (Claude Opus 5.6 + GPT-6.3 Astra)\n\n"
        "## Hard Quality Gate\n- injection recovery\n\n## Cut / Retired\n- Planet Nine\n",
        encoding="utf-8",
    )
    res = check_factory_seed(seed)
    assert res["ok"]
    assert res["code"] == "PASS"
    assert set(res["labs_found"]) == {"anthropic", "openai"}


def test_live_cosmic_wishlist_seed_passes():
    live = Path(__file__).resolve().parents[1] / "state" / "COSMIC_WISHLIST_SEED.md"
    if live.exists():
        res = check_factory_seed(live)
        assert res["ok"], res["errors"]


def test_unverified_trend_hype_is_blocked():
    res = check_trend_hype("This Decision API benchmark is red-hot on AI Twitter right now!")
    assert not res["ok"]
    assert res["code"] == "UNVERIFIED_TREND_HYPE"


def test_trend_hype_with_numeric_receipt_passes():
    res = check_trend_hype("This topic is going viral on X right now (420k views, 3,200 likes across N=12 roots).")
    assert res["ok"]
    assert res["code"] == "PASS_WITH_RECEIPT"


def test_measured_prose_without_hype_passes():
    res = check_trend_hype("Our 3-way benchmark compares gemini-decision-1, gpt-6-luna, and jev-router.")
    assert res["ok"]
    assert res["code"] == "PASS"
