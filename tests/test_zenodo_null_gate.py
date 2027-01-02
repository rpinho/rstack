"""Unit tests for tools/zenodo_null_gate.py."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import zenodo_null_gate as zng  # noqa: E402


def test_blocks_routine_null_on_zenodo(tmp_path: Path) -> None:
    d = tmp_path / "wd_planetary_destruction_null_2027"
    d.mkdir()
    (d / "README.md").write_text("# WD Hunt\nVERDICT: HONEST NULL (0 uncataloged survivors)\n")
    ok, reason = zng.evaluate_study(path=d, target="zenodo")
    assert not ok
    assert "ZENODO_NULL_BLOCKED" in reason
    assert zng.main([str(d), "--target", "zenodo"]) == 46


def test_allows_routine_null_on_github_and_dex(tmp_path: Path) -> None:
    d = tmp_path / "lprt_wd_binary_null_2027"
    d.mkdir()
    (d / "README.md").write_text("# LPRT Hunt\nVERDICT: CLEAN NULL\n")
    for target in ("github", "skydex", "earthdex", "pastdex"):
        ok, _ = zng.evaluate_study(path=d, target=target)
        assert ok


def test_allows_positive_discovery_on_zenodo(tmp_path: Path) -> None:
    d = tmp_path / "sdss_j141036_repeat_mir_flare_2027"
    d.mkdir()
    (d / "README.md").write_text("# A Previously Unreported Second Mid-IR Flare\nConfirmed 11.1 sigma.\n")
    ok, _ = zng.evaluate_study(path=d, target="zenodo")
    assert ok
    assert zng.main([str(d), "--target", "zenodo"]) == 0


def test_allows_major_audit_even_if_zero_reversals() -> None:
    ok, _ = zng.evaluate_study(
        title="4,450 Clinical Trials Audited: GLP-1 & Diabetes RCT Audit",
        summary="Clean null on primary outcome reversals; 3 major reporting errors.",
        target="zenodo",
    )
    assert ok
