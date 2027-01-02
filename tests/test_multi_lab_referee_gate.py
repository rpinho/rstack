"""Unit tests for tools/multi_lab_referee_gate.py."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import multi_lab_referee_gate as gate  # noqa: E402


def test_blocks_single_lab_only(tmp_path: Path) -> None:
    rt = tmp_path / "redteam"
    rt.mkdir()
    (rt / "gpt63_astra_referee.md").write_text("# GPT-6.3 Astra\nVERDICT: ACCEPT\n")
    ok, msg = gate.check_referee_dir(tmp_path)
    assert not ok
    assert "SINGLE_LAB_REFEREE_BLOCKED" in msg
    assert gate.main([str(tmp_path)]) == 47


def test_blocks_unresolved_revise(tmp_path: Path) -> None:
    rt = tmp_path / "redteam"
    rt.mkdir()
    (rt / "gpt63_astra_referee.md").write_text("# GPT-6.3 Astra\nVERDICT: ACCEPT\n")
    (rt / "claude_opus56_referee.md").write_text("# Claude Opus 5.6\nVERDICT: REVISE\n")
    ok, msg = gate.check_referee_dir(tmp_path)
    assert not ok
    assert "REFEREE_REVISE_BLOCKED" in msg


def test_passes_dual_lab_accept(tmp_path: Path) -> None:
    rt = tmp_path / "redteam"
    rt.mkdir()
    (rt / "gpt63_astra_referee.md").write_text("# GPT-6.3 Astra\nVERDICT: ACCEPT\n")
    (rt / "claude_opus56_referee.md").write_text("# Claude Opus 5.6\nVERDICT: ACCEPT\n")
    ok, msg = gate.check_referee_dir(tmp_path)
    assert ok
    assert "PASS" in msg
    assert gate.main([str(tmp_path)]) == 0
