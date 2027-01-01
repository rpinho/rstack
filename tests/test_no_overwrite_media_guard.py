"""Regression tests for tools/no_overwrite_media_guard.py (Shift-Left /learn guard)."""
from pathlib import Path
from tools import no_overwrite_media_guard as guard


def test_blocks_overwriting_existing_versioned_mp4(tmp_path: Path):
    v3 = tmp_path / "global_science_audit_v3_16x9.mp4"
    v3.write_bytes(b"fake-mp4")

    ok, msg = guard.check_path(str(v3))
    assert not ok
    assert "NO_OVERWRITE_MEDIA" in msg
    assert "global_science_audit_v4_16x9.mp4" in msg


def test_allows_new_versioned_mp4(tmp_path: Path):
    v4 = tmp_path / "global_science_audit_v4_16x9.mp4"
    ok, msg = guard.check_path(str(v4))
    assert ok
    assert msg == "OK"


def test_blocks_ffmpeg_overwrite_command(tmp_path: Path):
    v3 = tmp_path / "trailer_v3_9x16.mp4"
    v3.write_bytes(b"old")
    errs = guard.check_command(f"ffmpeg -y -i in.mp4 {v3}")
    assert len(errs) == 1
    assert "NO_OVERWRITE_MEDIA" in errs[0]
    assert "trailer_v4_9x16.mp4" in errs[0]


def test_next_versioned_path_skips_existing(tmp_path: Path):
    (tmp_path / "hero_v1_pal256.png").write_bytes(b"1")
    (tmp_path / "hero_v2_pal256.png").write_bytes(b"2")
    nxt = guard.next_versioned_path(str(tmp_path / "hero_v1_pal256.png"))
    assert nxt.endswith("hero_v3_pal256.png")


def test_allows_non_versioned_temp_file(tmp_path: Path):
    tmp = tmp_path / "preview.mp4"
    tmp.write_bytes(b"tmp")
    ok, _ = guard.check_path(str(tmp))
    assert ok
