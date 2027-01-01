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
import launch_postflight_gate  # noqa: E402
import visual_lint  # noqa: E402
import zernio_publish  # noqa: E402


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

    def test_post1_question_opener_rejected_unless_allowed(self):
        question_openers = [
            "Which AI writes the best gym split? We tested 12 models.",
            "Can AI beat human coaches on spine safety?",
            "What if your training plan is backwards?",
            "Do frontier models actually know biomechanics?",
        ]
        for text in question_openers:
            violations = editorial_lint.lint_text(text, mode="post1")
            assert any(v.rule == "POST1_QUESTION_OPENER" for v in violations), text
            allowed = editorial_lint.lint_text(text, mode="post1", allow_question=True)
            assert not any(v.rule == "POST1_QUESTION_OPENER" for v in allowed), text

        # Declarative opener with decimals and a later question must pass
        declarative = "I tested 12 frontier models at 3.5x load. Which one won?"
        assert editorial_lint.lint_text(declarative, mode="post1") == []

        # CLI --allow-question flag
        proc_fail = subprocess.run(
            [sys.executable, str(TOOLS_DIR / "editorial_lint.py"), "--mode", "post1", "--text", "Which AI won?"],
            capture_output=True,
            text=True,
        )
        assert proc_fail.returncode == 1
        proc_ok = subprocess.run(
            [
                sys.executable,
                str(TOOLS_DIR / "editorial_lint.py"),
                "--mode",
                "post1",
                "--allow-question",
                "--text",
                "Which AI won?",
            ],
            capture_output=True,
            text=True,
        )
        assert proc_ok.returncode == 0

    def test_ig_mode_hashtag_and_length_gates(self):
        ok_caption = "I tested 12 AI models on real gym plans. #ai #science #fitness #benchmark #data"
        assert editorial_lint.lint_text(ok_caption, mode="ig") == []

        too_many_tags = "Tested 12 models. #ai #science #fitness #benchmark #data #gym"
        v_tags = editorial_lint.lint_text(too_many_tags, mode="ig")
        assert any(v.rule == "IG_HASHTAG_LIMIT" for v in v_tags)

        long_caption = "A" * 405 + " #ai #science"
        v_len = editorial_lint.lint_text(long_caption, mode="ig")
        assert any(v.rule == "IG_CAPTION_LENGTH" for v in v_len)
        assert editorial_lint.lint_text(long_caption, mode="ig", allow_long_caption=True) == []

    def test_tiktok_mode_blocks_raw_urls(self):
        clean = "I tested 12 frontier AI models on real clinical spine physics. Full code in bio."
        assert editorial_lint.lint_text(clean, mode="tiktok") == []

        for bad in [
            "Read the full study at https://rpinho.github.io/gym-bench today.",
            "Code on github.com/rpinho/science/gym-bench for anyone curious.",
            "Interactive leaderboard: rpinho.github.io/gym-bench",
        ]:
            v = editorial_lint.lint_text(bad, mode="tiktok")
            assert any(x.rule == "TIKTOK_RAW_URL" for x in v), bad

    def test_reply_bench_rejects_dry_stat_dump_and_passes_funny_hook(self):
        old_dry_draft = (
            "Your Intelligence Index correlates at r = 0.97 with my 63-model, 20-test "
            "real-world benchmark (where Grok 4.7 sat 16th at 57.3 behind Opus 5.6, "
            "GPT-6.3 Astra, and Gemini 4 Neon)..."
        )
        v_old = editorial_lint.lint_text(old_dry_draft, mode="reply-bench")
        old_rules = {v.rule for v in v_old}
        assert "POWERPOINT_STAT_DUMP" in old_rules
        assert "DRY_OPENER" in old_rules

        new_funny_reply = (
            "Impressive Artificial Analysis score, but can Grok 5 finally crack the top 10 "
            "on Coital-Bench and stop going 0-22 in 5v5 AI soccer? Grok 4.7 also fired 200g "
            "fireworks 13 ft from a 5-year-old. Testing Grok 5 the second the API opens: "
            "https://x.com/rpinho_sci/status/2138705095722209591"
        )
        assert editorial_lint.lint_text(new_funny_reply, mode="reply-bench") == []

        # Also check >240 non-URL chars fails POWERPOINT_STAT_DUMP even with a hook
        too_long = "Can Grok 5 finally crack Coital-Bench? " + ("word " * 50) + "https://x.com/rpinho_sci/status/1"
        v_long = editorial_lint.lint_text(too_long, mode="reply-bench")
        assert any(v.rule == "POWERPOINT_STAT_DUMP" for v in v_long)

        # Also check other dry academic openers
        for dry in [
            "Across 63 models on 20 real-world tests, this release lands in the middle.",
            "Our independent 63-model benchmark puts this model behind the frontier.",
        ]:
            v_dry = editorial_lint.lint_text(dry, mode="reply-bench")
            assert any(v.rule == "DRY_OPENER" for v in v_dry), dry

        # CLI check for --mode reply-bench
        proc_fail = subprocess.run(
            [sys.executable, str(TOOLS_DIR / "editorial_lint.py"), "--mode", "reply-bench", "--text", old_dry_draft],
            capture_output=True,
            text=True,
        )
        assert proc_fail.returncode == 1
        proc_ok = subprocess.run(
            [sys.executable, str(TOOLS_DIR / "editorial_lint.py"), "--mode", "reply-bench", "--text", new_funny_reply],
            capture_output=True,
            text=True,
        )
        assert proc_ok.returncode == 0


# ===========================================================================
# 1b. zernio_publish.py tests
# ===========================================================================


class TestZernioPublishGuards:
    def test_tiktok_is_aigc_defaults_false_and_strips_raw_urls(self):
        caption = (
            "I tested 12 AI models on real physics.\n"
            "Full study: https://rpinho.github.io/gym-bench\n"
            "Code: github.com/rpinho/science/tree/main/gym"
        )
        jobs = zernio_publish.build_jobs(
            platforms=["ig_reel", "tiktok"],
            caption=caption,
            reel_url="https://media.zernio.com/dry-run/clip.mp4",
            tiktok_url="https://media.zernio.com/dry-run/clip.mp4",
            ig_account="ig_test",
            tiktok_account="tt_test",
        )
        by_name = dict(jobs)
        tt_payload = by_name["tiktok"]
        assert tt_payload["platforms"][0]["platformSpecificData"]["tiktokSettings"]["is_aigc"] is False
        assert "https://" not in tt_payload["content"]
        assert "github.com" not in tt_payload["content"]
        assert "github.io" not in tt_payload["content"]
        assert "I tested 12 AI models on real physics." in tt_payload["content"]
        # IG Reel keeps the original caption intact
        assert "github.com/rpinho/science" in by_name["instagram_reel"]["content"]

        # Explicit is_aigc=True sets true
        jobs_aigc = zernio_publish.build_jobs(
            platforms=["tiktok"],
            caption="Photorealistic AI scene.",
            reel_url="https://media.zernio.com/dry-run/clip.mp4",
            tiktok_url="https://media.zernio.com/dry-run/clip.mp4",
            ig_account="ig_test",
            tiktok_account="tt_test",
            is_aigc=True,
        )
        assert jobs_aigc[0][1]["platforms"][0]["platformSpecificData"]["tiktokSettings"]["is_aigc"] is True

    def test_ig_caption_validation_and_spacing_guards(self):
        # IG hashtags <= 5 and length <= 400
        assert zernio_publish.validate_ig_caption("Short caption #a #b #c #d #e") == []
        err_tags = zernio_publish.validate_ig_caption("Too many #a #b #c #d #e #f")
        assert any("IG_HASHTAG_LIMIT" in e for e in err_tags)
        err_len = zernio_publish.validate_ig_caption("x" * 401)
        assert any("IG_CAPTION_LENGTH" in e for e in err_len)
        assert zernio_publish.validate_ig_caption("x" * 401, allow_long_caption=True) == []

        # Spacing guards: 15m TikTok, 180m IG Reel
        now = 1_800_000_000.0
        history = {
            "tiktok": now - 10 * 60,   # 10m ago (<15m -> blocked)
            "ig_reel": now - 90 * 60,  # 90m ago (<180m -> blocked)
        }
        errs = zernio_publish.check_spacing_guard(["tiktok", "ig_reel"], history, now=now)
        assert len(errs) == 2
        assert any("tiktok" in e for e in errs)
        assert any("ig_reel" in e for e in errs)

        # Force overrides spacing guards
        assert zernio_publish.check_spacing_guard(["tiktok", "ig_reel"], history, now=now, force=True) == []

        # Past thresholds passes
        old_history = {
            "tiktok": now - 20 * 60,
            "ig_reel": now - 185 * 60,
        }
        assert zernio_publish.check_spacing_guard(["tiktok", "ig_reel"], old_history, now=now) == []

    def test_zernio_cli_dry_run_flags_and_guards(self, tmp_path: Path):
        # Dummy file (not a real mp4; inspect_video_ffprobe returns None on invalid bytes)
        dummy_video = tmp_path / "clip.mp4"
        dummy_video.write_bytes(b"not-a-real-mp4")
        env_file = tmp_path / "zernio.env"
        env_file.write_text(
            "ZERNIO_API_KEY=test_dummy_key\nZERNIO_IG_ACCOUNT_ID=ig_123\nZERNIO_TIKTOK_ACCOUNT_ID=tt_456\n",
            encoding="utf-8",
        )
        state_file = tmp_path / "history.json"

        # 1. Default dry-run: is_aigc=False and TikTok URLs stripped
        proc = subprocess.run(
            [
                sys.executable,
                str(TOOLS_DIR / "zernio_publish.py"),
                "--video",
                str(dummy_video),
                "--env-file",
                str(env_file),
                "--state-file",
                str(state_file),
                "--platforms",
                "tiktok",
                "--caption",
                "I tested 12 models. https://rpinho.github.io/demo",
                "--dry-run",
            ],
            capture_output=True,
            text=True,
        )
        assert proc.returncode == 0, proc.stderr
        payload = json.loads(proc.stdout)["jobs"][0]["payload"]
        assert payload["platforms"][0]["platformSpecificData"]["tiktokSettings"]["is_aigc"] is False
        assert "https://" not in payload["content"]

        # 2. Explicit --aigc sets is_aigc=True
        proc_aigc = subprocess.run(
            [
                sys.executable,
                str(TOOLS_DIR / "zernio_publish.py"),
                "--video",
                str(dummy_video),
                "--env-file",
                str(env_file),
                "--state-file",
                str(state_file),
                "--platforms",
                "tiktok",
                "--caption",
                "Photorealistic AI scene.",
                "--aigc",
                "--dry-run",
            ],
            capture_output=True,
            text=True,
        )
        assert proc_aigc.returncode == 0, proc_aigc.stderr
        payload_aigc = json.loads(proc_aigc.stdout)["jobs"][0]["payload"]
        assert payload_aigc["platforms"][0]["platformSpecificData"]["tiktokSettings"]["is_aigc"] is True

        # 3. IG > 5 hashtags fails hard
        proc_ig_fail = subprocess.run(
            [
                sys.executable,
                str(TOOLS_DIR / "zernio_publish.py"),
                "--video",
                str(dummy_video),
                "--env-file",
                str(env_file),
                "--state-file",
                str(state_file),
                "--platforms",
                "ig_reel",
                "--caption",
                "Test #a #b #c #d #e #f",
                "--dry-run",
            ],
            capture_output=True,
            text=True,
        )
        assert proc_ig_fail.returncode == 1
        assert "IG_HASHTAG_LIMIT" in proc_ig_fail.stderr

        # 4. Spacing guard blocks recent TikTok post unless --force is passed
        import time

        state_file.write_text(json.dumps({"tiktok": time.time() - 120}), encoding="utf-8")
        proc_spaced = subprocess.run(
            [
                sys.executable,
                str(TOOLS_DIR / "zernio_publish.py"),
                "--video",
                str(dummy_video),
                "--env-file",
                str(env_file),
                "--state-file",
                str(state_file),
                "--platforms",
                "tiktok",
                "--caption",
                "Fresh science clip.",
                "--dry-run",
            ],
            capture_output=True,
            text=True,
        )
        assert proc_spaced.returncode == 1
        assert "SPACING_GUARD" in proc_spaced.stderr

        proc_forced = subprocess.run(
            [
                sys.executable,
                str(TOOLS_DIR / "zernio_publish.py"),
                "--video",
                str(dummy_video),
                "--env-file",
                str(env_file),
                "--state-file",
                str(state_file),
                "--platforms",
                "tiktok",
                "--caption",
                "Fresh science clip.",
                "--force",
                "--dry-run",
            ],
            capture_output=True,
            text=True,
        )
        assert proc_forced.returncode == 0, proc_forced.stderr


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


# ===========================================================================
# 3. launch_postflight_gate.py tests
# ===========================================================================


class TestLaunchPostflightGate:
    @staticmethod
    def _soccer_bench_base_posts() -> list[dict]:
        """Reproduces the initial SOCCER-BENCH launch state before Reply 2 added links."""
        return [
            {
                "tweet_id": "2138705095722209591",
                "type": "root",
                "in_reply_to": None,
                "topic": "ricardo-bench-launch-post1",
            },
            {
                "tweet_id": "2138796656908738836",
                "type": "launch_root",
                "in_reply_to": None,
                "topic": "soccer-bench-v1",
                "text": "We pitted 16 AI models in 5v5 3D physics soccer.",
            },
            {
                "tweet_id": "2138796670087311649",
                "type": "launch_reply_1",
                "in_reply_to": "2138796656908738836",
                "topic": "soccer-bench-v1",
                "text": "Full leaderboard table attached.",
            },
            {
                "tweet_id": "2138796690169602519",
                "type": "own_thread_crosslink",
                "in_reply_to": "2138796670087311649",
                "topic": "soccer-bench-to-ricardo-bench-backward",
            },
            {
                "tweet_id": "2138796704480501809",
                "type": "own_thread_crosslink",
                "in_reply_to": "2138705095722209591",
                "topic": "ricardo-bench-to-soccer-bench-forward",
            },
        ]

    def test_launch_postflight_blocks_missing_github_and_zenodo(self, tmp_path: Path):
        ledger = tmp_path / "ledger.json"
        ledger.write_text(json.dumps({"posts": self._soccer_bench_base_posts()}), encoding="utf-8")

        ok, failures = launch_postflight_gate.check_launch(
            ledger,
            "2138796656908738836",
            prior_same_topic_id="2138705095722209591",
        )
        assert not ok
        assert any("MISSING_GITHUB_LINK" in f for f in failures)
        assert any("MISSING_ZENODO_DOI" in f for f in failures)

        proc = subprocess.run(
            [
                sys.executable,
                str(TOOLS_DIR / "launch_postflight_gate.py"),
                "2138796656908738836",
                "--ledger",
                str(ledger),
                "--prior-same-topic-id",
                "2138705095722209591",
            ],
            capture_output=True,
            text=True,
        )
        assert proc.returncode == 1
        assert "MISSING_GITHUB_LINK" in proc.stdout
        assert "MISSING_ZENODO_DOI" in proc.stdout

    def test_launch_postflight_passes_with_github_and_zenodo_in_reply(self, tmp_path: Path):
        posts = self._soccer_bench_base_posts() + [
            {
                "tweet_id": "2138803459235152183",
                "kind": "own_thread_reply",
                "in_reply_to": "2138796670087311649",
                "topic": "soccer_bench_v1_github_zenodo_links",
                "text": (
                    "Full 3D physics engine, all 16 AI controllers, 224 match logs, and tests:\n\n"
                    "Code: https://github.com/rpinho/physics/tree/main/soccer_bench\n"
                    "Zenodo archive: https://doi.org/10.5281/zenodo.25855450"
                ),
            }
        ]
        ledger = tmp_path / "ledger.json"
        ledger.write_text(json.dumps({"posts": posts}), encoding="utf-8")

        ok, failures = launch_postflight_gate.check_launch(
            ledger,
            "2138796656908738836",
            prior_same_topic_id="2138705095722209591",
        )
        assert ok, f"Expected PASS, got failures: {failures}"
        assert failures == []

    def test_launch_postflight_draft_preflight_mode(self, tmp_path: Path):
        bad_draft = tmp_path / "draft_missing.md"
        bad_draft.write_text(
            "Post 1: We pitted 16 AI models in 5v5 3D soccer.\nReply 1: Leaderboard attached.\n",
            encoding="utf-8",
        )
        proc_fail = subprocess.run(
            [
                sys.executable,
                str(TOOLS_DIR / "launch_postflight_gate.py"),
                "--draft-text",
                str(bad_draft),
            ],
            capture_output=True,
            text=True,
        )
        assert proc_fail.returncode == 1
        assert "MISSING_GITHUB_LINK" in proc_fail.stdout
        assert "MISSING_ZENODO_DOI" in proc_fail.stdout

        good_draft = tmp_path / "draft_complete.md"
        good_draft.write_text(
            "Post 1: We pitted 16 AI models in 5v5 3D soccer.\n"
            "Reply 2: Code https://github.com/rpinho/physics/tree/main/soccer_bench "
            "and archive https://zenodo.org/records/25855450\n",
            encoding="utf-8",
        )
        proc_ok = subprocess.run(
            [
                sys.executable,
                str(TOOLS_DIR / "launch_postflight_gate.py"),
                "--draft-text",
                str(good_draft),
            ],
            capture_output=True,
            text=True,
        )
        assert proc_ok.returncode == 0, proc_ok.stdout + proc_ok.stderr

    def test_launch_postflight_allows_explicit_opt_out(self, tmp_path: Path):
        ledger = tmp_path / "ledger.json"
        ledger.write_text(json.dumps({"posts": self._soccer_bench_base_posts()}), encoding="utf-8")

        proc = subprocess.run(
            [
                sys.executable,
                str(TOOLS_DIR / "launch_postflight_gate.py"),
                "2138796656908738836",
                "--ledger",
                str(ledger),
                "--prior-same-topic-id",
                "2138705095722209591",
                "--no-github",
                "--no-zenodo",
            ],
            capture_output=True,
            text=True,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert "PASS launch_postflight" in proc.stdout
