"""Tests for rstack/tools/x-media-gate (cross-harness Playbook enforcement)."""
import datetime as dt
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import subprocess

import pytest


def _load_gate():
    p = Path(__file__).resolve().parents[1] / "tools" / "x-media-gate"
    loader = importlib.machinery.SourceFileLoader("x_media_gate", str(p))
    spec = importlib.util.spec_from_loader("x_media_gate", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def _make_video(path: Path, color: str, duration: float, size: str = "640x360"):
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"color=c={color}:s={size}:d={duration}",
            "-pix_fmt", "yuv420p", str(path),
        ],
        check=True,
    )


def test_x_root_passes_bright_short_loop(tmp_path):
    gate = _load_gate()
    vid = tmp_path / "good.mp4"
    _make_video(vid, "dodgerblue", 6.0, "640x360")
    f0 = tmp_path / "f0.png"
    fails = gate.check_media(vid, "x-root", frame0_out=f0)
    assert fails == []
    assert f0.exists()


def test_x_root_rejects_black_frame0(tmp_path):
    gate = _load_gate()
    vid = tmp_path / "black.mp4"
    _make_video(vid, "black", 6.0, "640x360")
    fails = gate.check_media(vid, "x-root")
    assert any("blank/black" in f for f in fails)


def test_x_root_rejects_long_video(tmp_path):
    gate = _load_gate()
    vid = tmp_path / "long.mp4"
    _make_video(vid, "steelblue", 15.0, "640x360")
    fails = gate.check_media(vid, "x-root")
    assert any("too long" in f for f in fails)


def test_x_root_rejects_matplotlib_sidecar(tmp_path):
    gate = _load_gate()
    vid = tmp_path / "plot.mp4"
    _make_video(vid, "white", 5.0, "640x360")
    Path(str(vid) + ".matplotlib").write_text("1")
    fails = gate.check_media(vid, "x-root")
    assert any("matplotlib sidecar" in f for f in fails)


def test_tiktok_requires_vertical(tmp_path):
    gate = _load_gate()
    vid = tmp_path / "horiz.mp4"
    _make_video(vid, "white", 12.0, "640x360")
    fails = gate.check_media(vid, "tiktok")
    assert any("vertical" in f for f in fails)


def test_cooldown_blocks_burst_and_allows_spaced(tmp_path):
    gate = _load_gate()
    log = tmp_path / "x-route.jsonl"
    now = dt.datetime(2026, 12, 13, 14, 0, tzinfo=dt.timezone.utc)
    log.write_text(json.dumps({"kind": "post", "ok": True, "utc": "2026-12-13T13:07:47Z"}) + "\n")
    fails = gate.check_cooldown(log, 18.0, now=now)
    assert len(fails) == 1 and "cooldown active" in fails[0]
    later = dt.datetime(2026, 12, 14, 8, 0, tzinfo=dt.timezone.utc)
    assert gate.check_cooldown(log, 18.0, now=later) == []


def test_x_root_rejects_ai_art_provenance(tmp_path):
    gate = _load_gate()
    vid = tmp_path / "ai_slide.mp4"
    _make_video(vid, "dodgerblue", 6.0, "640x360")
    (tmp_path / "render.py").write_text("# generated with gemini-nano-banana-3\n")
    fails = gate.check_media(vid, "x-root")
    assert any("AI-generated visuals" in f for f in fails)
    # Reels explicitly allow AI cinema
    assert gate.check_media(vid, "x-root", allow_ai_art=True) == []


def test_x_root_rejects_vertical_reel_video(tmp_path):
    gate = _load_gate()
    vid = tmp_path / "vert.mp4"
    _make_video(vid, "steelblue", 8.0, "360x640")
    fails = gate.check_media(vid, "x-root")
    assert any("vertical 9:16" in f for f in fails)
