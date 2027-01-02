#!/usr/bin/env python3
"""Unit tests for caption-vs-audio duration sync checks in tools/video_pace_gate.py."""

from __future__ import annotations

from pathlib import Path

from tools.video_pace_gate import (
    check_caption_sync,
    extract_max_caption_end,
    resolve_scene_html_path,
)


def test_caption_sync_catches_39s_vs_33s_lag(tmp_path: Path):
    scene = tmp_path / "scene.html"
    scene.write_text(
        """<!doctype html>
<html><body><script>
const CAPTIONS = [
  { start: 0.0, end: 4.5, text: "Hook line" },
  { start: 4.5, end: 18.0, text: "Middle line" },
  { start: 33.0, end: 39.0, text: "Final CTA drifting past audio" }
];
</script></body></html>
""",
        encoding="utf-8",
    )
    max_end, errs = check_caption_sync(str(scene), video_duration=33.0)
    assert max_end == 39.0
    assert len(errs) == 1
    assert errs[0].startswith("CAPTION_DURATION_MISMATCH")


def test_caption_sync_passes_when_within_2s(tmp_path: Path):
    scene = tmp_path / "scene.html"
    scene.write_text(
        """<!doctype html>
<html><body><script>
const captions = [
  [0.0, 5.2, "Opening hook"],
  [5.2, 19.8, "Core evidence"],
  [19.8, 32.5, "Closing card"]
];
</script></body></html>
""",
        encoding="utf-8",
    )
    max_end, errs = check_caption_sync(str(scene), video_duration=33.0)
    assert max_end == 32.5
    assert errs == []


def test_extract_max_caption_end_data_attr_and_missing_scene(tmp_path: Path):
    html = '<div class="cap" data-start="0.0" data-end="14.2">A</div><div class="cap" data-end="28.4">B</div>'
    assert extract_max_caption_end(html) == 28.4

    fake_video = tmp_path / "out.mp4"
    fake_video.write_bytes(b"")
    assert resolve_scene_html_path(str(fake_video)) is None

    sibling_scene = tmp_path / "scene.html"
    sibling_scene.write_text("<html><body>no captions here</body></html>", encoding="utf-8")
    assert resolve_scene_html_path(str(fake_video)) == str(sibling_scene)
    assert check_caption_sync(str(sibling_scene), video_duration=30.0) == (None, [])
