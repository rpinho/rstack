"""Tests for Stage 1 Canonical Evaluator Cascade linters:
  - tools/editorial_lint.py
  - tools/visual_lint.py
"""
from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
sys.path.insert(0, str(TOOLS_DIR))

import editorial_lint  # noqa: E402
import visual_lint  # noqa: E402


# ---------------------------------------------------------------------------
# Helpers to synthesize valid PNGs (pure stdlib, no PIL required)
# ---------------------------------------------------------------------------


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _write_indexed_pal256_png(
    path: Path,
    width: int,
    height: int,
    palette: list[tuple[int, int, int]],
    row_generator,
) -> Path:
    """Write a valid 8-bit indexed colormap (color_type=3) PNG using pure stdlib."""
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 3, 0, 0, 0)
    plte = b"".join(struct.pack("BBB", r, g, b) for r, g, b in palette)
    raw_rows = bytearray()
    for y in range(height):
        raw_rows.append(0)  # filter type 0 (None)
        raw_rows.extend(row_generator(y, width))
    idat = zlib.compress(bytes(raw_rows), level=6)
    data = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"PLTE", plte)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )
    path.write_bytes(data)
    return path


def _write_rgb_png(path: Path, width: int, height: int) -> Path:
    """Write a valid 24-bit RGB (color_type=2, non-pal256) PNG using pure stdlib."""
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    row = b"\x00" + (b"\xfa\xf6\xee\x18\x20\x30" * (width // 2))
    idat = zlib.compress(row * height, level=6)
    data = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )
    path.write_bytes(data)
    return path


def _make_dense_card_rows(y: int, width: int) -> bytes:
    """Dense chart/card pattern with crisp high-contrast stripes (compresses tiny in pal256,
    large in Q85 JPEG, and has zero dead-whitespace bands > 22%)."""
    if y < 60 or y >= 1740:
        return bytes([0]) * width
    # Repeat crisp bars/text-like bands every 120px so max uniform gap is ~40px (~2.3%)
    phase = y % 120
    if phase < 80:
        # High-frequency alternating horizontal/vertical crisp chart elements
        block = bytes([0] * 60 + [1, 2, 3, 1, 2, 3, 0, 0] * ((width - 120) // 8))
        return block + bytes([0]) * (width - len(block))
    return bytes([0]) * width


# ===========================================================================
# 1. editorial_lint.py tests
# ===========================================================================


class TestEditorialLint:
    def test_clean_post1_passes(self):
        text = (
            "We tested 18 frontier AI models on real blind research tasks.\n"
            "Opus 5.6 led overall at 84.2, with Gemini 4 Carbon close behind.\n"
            "Details and interactive leaderboard in the reply below."
        )
        violations = editorial_lint.lint_text(text, mode="post1")
        assert violations == []

    def test_em_dash_unicode_and_double_hyphen_fail(self):
        text = f"This result is real\u2014not noise.\nAnd this -- also fails."
        violations = editorial_lint.lint_text(text, mode="general")
        rules = [v.rule for v in violations]
        assert rules.count("EM_DASH") == 2
        assert [v.line for v in violations] == [1, 2]

    def test_accidental_autolink_domains_fail(self):
        t1 = "Checked CT.gov records and found 4 switched outcomes. https://example.org/study"
        v1 = editorial_lint.lint_text(t1, mode="general")
        assert any(v.rule == "ACCIDENTAL_AUTOLINK" for v in v1)

        t2 = "Classified under error.reviews taxonomy. https://example.org/study"
        v2 = editorial_lint.lint_text(t2, mode="general")
        assert any(v.rule == "ACCIDENTAL_AUTOLINK" for v in v2)

        t3 = "See foo.io before our link https://example.org/study"
        v3 = editorial_lint.lint_text(t3, mode="general")
        assert any(v.rule == "ACCIDENTAL_AUTOLINK" for v in v3)

    def test_bare_generic_repo_link_fails_but_specific_skill_passes(self):
        bad = "Full workflow at https://github.com/rpinho/rstack for anyone interested."
        v_bad = editorial_lint.lint_text(bad, mode="reply")
        assert any(v.rule == "BARE_GENERIC_REPO" for v in v_bad)

        good = "Full workflow at https://github.com/rpinho/rstack/tree/main/skills/release-gate today."
        v_good = editorial_lint.lint_text(good, mode="reply")
        assert v_good == []

    def test_audit_claim_reality_fails_raw_stats_only_and_passes_plain_english(self):
        bad = "Audit summary: 3 p-values flipped NS after ANOVA and IQR re-analysis (p < 0.05)."
        v_bad = editorial_lint.lint_text(bad, mode="audit")
        assert any(v.rule == "AUDIT_CLAIM_REALITY" for v in v_bad)

        good = (
            "The paper claimed the supplement cut pain scores (p < 0.05). "
            "Once we fixed the leaked test split, the effect vanished into noise."
        )
        v_good = editorial_lint.lint_text(good, mode="audit")
        assert v_good == []

    def test_post1_plain_english_blocks_plumbing_and_stats_jargon(self):
        bad_lines = [
            "Our CLI-wrapper rerun fixed the timeout bug.",
            "Rankings held under +-5 pt weight shakes and Bonferroni p_bonf correction.",
            "Wilcoxon z-score and null exclusion details: full code and DOI on GitHub.",
        ]
        violations = editorial_lint.lint_text("\n".join(bad_lines), mode="post1")
        hits = [v for v in violations if v.rule == "POST1_PLAIN_ENGLISH"]
        assert len(hits) >= 7

    def test_pii_leak_blocks_real_email_and_phone_but_allows_example_domain(self):
        fake_real_email = "researcher" + "@" + "acme-biolab.biz"
        fake_phone = "(" + "415" + ") " + "555" + "-" + "0199"
        bad = f"Contact {fake_real_email} or call {fake_phone} for raw data."
        violations = editorial_lint.lint_text(bad, mode="general")
        pii = [v for v in violations if v.rule == "PII_LEAK"]
        assert len(pii) == 2

        ok = "Demo address: alice@example.org (ORCID 0009-0006-2744-2599)."
        assert editorial_lint.lint_text(ok, mode="general") == []

    def test_cli_exit_codes_and_json(self, tmp_path: Path):
        clean_file = tmp_path / "clean.txt"
        clean_file.write_text("Plain English finding with 42 samples.\n", encoding="utf-8")
        proc_ok = subprocess.run(
            [sys.executable, str(TOOLS_DIR / "editorial_lint.py"), "--mode", "post1", "--json", str(clean_file)],
            capture_output=True,
            text=True,
        )
        assert proc_ok.returncode == 0
        assert json.loads(proc_ok.stdout)["status"] == "PASS"

        bad_file = tmp_path / "bad.txt"
        bad_file.write_text(f"Broken\u2014post with CT.gov and Bonferroni.\n", encoding="utf-8")
        proc_fail = subprocess.run(
            [sys.executable, str(TOOLS_DIR / "editorial_lint.py"), "--mode", "post1", "--json", str(bad_file)],
            capture_output=True,
            text=True,
        )
        assert proc_fail.returncode == 1
        data = json.loads(proc_fail.stdout)
        assert data["status"] == "FAIL"
        rules = {v["rule"] for v in data["violations"]}
        assert {"EM_DASH", "ACCIDENTAL_AUTOLINK", "POST1_PLAIN_ENGLISH"} <= rules


# ===========================================================================
# 2. visual_lint.py tests
# ===========================================================================


class TestVisualLint:
    PALETTE = [
        (250, 246, 238),  # 0: warm cream background
        (24, 32, 48),     # 1: dark ink
        (196, 78, 42),    # 2: terracotta accent
        (46, 125, 110),   # 3: teal accent
    ]

    def test_retina_2x_pal256_card_passes(self, tmp_path: Path):
        card = _write_indexed_pal256_png(
            tmp_path / "good_2x_pal256.png",
            2400,
            1800,
            self.PALETTE,
            _make_dense_card_rows,
        )
        res = visual_lint.lint_image(card)
        assert res.passed, f"Expected PASS, got failures: {res.failures}"
        assert res.metrics["width"] == 2400
        assert res.metrics["height"] == 1800
        assert res.metrics["is_indexed_pal256"] is True
        assert res.metrics["png_to_q85_jpg_ratio"] < 0.50
        assert res.metrics["whitespace"]["worst_gap_ratio"] <= 0.22

    def test_blurry_1x_card_fails_retina_check(self, tmp_path: Path):
        def rows_1x(y: int, width: int) -> bytes:
            if y < 30 or y >= 870:
                return bytes([0]) * width
            if (y % 60) < 40:
                block = bytes([0] * 30 + [1, 2, 3, 0] * ((width - 60) // 4))
                return block + bytes([0]) * (width - len(block))
            return bytes([0]) * width

        card_1x = _write_indexed_pal256_png(
            tmp_path / "blurry_1x_1200x900.png",
            1200,
            900,
            self.PALETTE,
            rows_1x,
        )
        res = visual_lint.lint_image(card_1x)
        assert not res.passed
        rules = {f["rule"] for f in res.failures}
        assert "RETINA_2X" in rules

    def test_non_indexed_rgb_png_fails_pal256_gate(self, tmp_path: Path):
        rgb_card = _write_rgb_png(tmp_path / "rgb_2x.png", 2400, 1800)
        res = visual_lint.lint_image(rgb_card)
        assert not res.passed
        rules = {f["rule"] for f in res.failures}
        assert "PAL256_GATE" in rules

    def test_dead_whitespace_card_fails(self, tmp_path: Path):
        def dead_gap_rows(y: int, width: int) -> bytes:
            # Top header [60..260], massive dead gap [260..1460] (~71% of content), bottom footer [1460..1740]
            if 60 <= y < 260 or 1460 <= y < 1740:
                block = bytes([0] * 60 + [1, 2, 3, 1, 2, 3, 0, 0] * ((width - 120) // 8))
                return block + bytes([0]) * (width - len(block))
            return bytes([0]) * width

        gap_card = _write_indexed_pal256_png(
            tmp_path / "dead_gap_2x_pal256.png",
            2400,
            1800,
            self.PALETTE,
            dead_gap_rows,
        )
        res = visual_lint.lint_image(gap_card)
        assert not res.passed
        rules = {f["rule"] for f in res.failures}
        assert "DEAD_WHITESPACE" in rules
        assert res.metrics["whitespace"]["worst_gap_ratio"] > 0.22

    def test_optional_live_sample_card_via_env(self):
        sample = os.environ.get("VISUAL_LINT_SAMPLE_CARD")
        if not sample:
            pytest.skip("VISUAL_LINT_SAMPLE_CARD not set")
        res = visual_lint.lint_image(Path(sample))
        assert res.passed, f"Sample card failed: {res.failures}"

    @pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
    def test_video_audio_and_frame0_motion_checks(self, tmp_path: Path):
        # 1. Good video: moving testsrc2 + sine audio track (2.0s)
        good_mp4 = tmp_path / "good.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=15:duration=2",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                str(good_mp4),
            ],
            check=True,
        )
        res_good = visual_lint.lint_video(good_mp4)
        assert res_good.passed, f"Expected good video to PASS, got: {res_good.failures}"

        # 2. Bad video: frozen solid color (frame 0.0s == frame 0.8s) AND muted (no audio)
        bad_mp4 = tmp_path / "frozen_muted.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-i", "color=c=blue:size=320x180:rate=15:duration=2",
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                str(bad_mp4),
            ],
            check=True,
        )
        res_bad = visual_lint.lint_video(bad_mp4)
        assert not res_bad.passed
        rules = {f["rule"] for f in res_bad.failures}
        assert "VIDEO_AUDIO" in rules
        assert "VIDEO_FRAME0_LIVE" in rules
