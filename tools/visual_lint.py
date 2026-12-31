#!/usr/bin/env python3
"""visual_lint.py -- Stage 1 deterministic 0-LLM image and video gate.

Enforces recurring visual quality standards in pure deterministic code before
any card, chart, or video reaches human review or publication.

Exit codes:
  0 = PASS
  1 = FAIL (exact rule diagnostics printed)
  2 = Usage or I/O error

Image / Card checks (default):
  RETINA_2X         Requires 2x Retina resolution: min(w, h) >= 1200 and
                    max(w, h) >= 1500 (rejects blurry 1x 1200x900 cards).
  PAL256_GATE       Verifies X Lossless 8-bit indexed colormap PNG (color_type=3),
                    size <= 900 KB, max(w, h) <= 4096px, and
                    png_bytes < 0.50 * sips_Q85_JPG_bytes.
  DEAD_WHITESPACE   Detects massive contiguous uniform-background horizontal bands
                    (> 22% of content height by default) inside full, left, or
                    right content panels.

Video checks (--video or .mp4/.mov/.webm/.mkv):
  VIDEO_AUDIO       Verifies an audio stream exists (zero muted videos).
  VIDEO_DURATION    Verifies duration sanity (>= 1.0s and finite positive).
  VIDEO_FRAME0_LIVE Verifies frames at 0.0s and 0.8s are NOT byte-identical
                    (catches frozen Frame-0 opener bugs).

Usage:
  python3 tools/visual_lint.py card.png [card2.png ...]
  python3 tools/visual_lint.py --video trailer.mp4
  python3 tools/visual_lint.py --json --max-gap-ratio 0.22 card.png
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Sequence

PNG_SIG = b"\x89PNG\r\n\x1a\n"
VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}


@dataclass
class CheckResult:
    path: str
    kind: str  # "image" | "video"
    passed: bool
    metrics: dict[str, Any] = field(default_factory=dict)
    failures: list[dict[str, str]] = field(default_factory=list)

    def fail(self, rule: str, message: str) -> None:
        self.passed = False
        self.failures.append({"rule": rule, "message": message})


# ---------------------------------------------------------------------------
# PNG header & image decoding helpers (zero required third-party deps)
# ---------------------------------------------------------------------------


def parse_png_ihdr(path: Path) -> dict[str, Any] | None:
    """Parse PNG IHDR chunk directly from file bytes."""
    with path.open("rb") as f:
        header = f.read(33)
    if len(header) < 26 or header[:8] != PNG_SIG:
        return None
    chunk_type = header[12:16]
    if chunk_type != b"IHDR":
        return None
    width, height, bit_depth, color_type = struct.unpack(">IIBB", header[16:26])
    return {
        "width": width,
        "height": height,
        "bit_depth": bit_depth,
        "color_type": color_type,
        "is_indexed_pal256": (color_type == 3 and bit_depth <= 8),
    }


def get_image_dimensions(path: Path) -> tuple[int, int]:
    ihdr = parse_png_ihdr(path)
    if ihdr is not None:
        return int(ihdr["width"]), int(ihdr["height"])
    # Fallback via PIL
    try:
        from PIL import Image  # type: ignore

        with Image.open(path) as im:
            return im.size
    except Exception:
        pass
    # Fallback via sips (macOS)
    sips = shutil.which("sips")
    if sips:
        out = subprocess.check_output(
            [sips, "-g", "pixelWidth", "-g", "pixelHeight", str(path)],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        w = h = 0
        for line in out.splitlines():
            if "pixelWidth:" in line:
                w = int(line.split(":")[1].strip())
            elif "pixelHeight:" in line:
                h = int(line.split(":")[1].strip())
        if w > 0 and h > 0:
            return w, h
    # Fallback via ffprobe
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        out = subprocess.check_output(
            [
                ffprobe,
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height",
                "-of",
                "csv=s=x:p=0",
                str(path),
            ],
            text=True,
        ).strip()
        if "x" in out:
            ws, hs = out.split("x", 1)
            return int(ws), int(hs)
    raise RuntimeError(f"Could not determine image dimensions for {path}")


def compute_q85_jpeg_bytes(path: Path) -> int:
    """Encode image to Q85 JPEG via sips (or ffmpeg fallback) and return byte size."""
    sips = shutil.which("sips")
    ffmpeg = shutil.which("ffmpeg")
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tf:
        jpg_path = Path(tf.name)
    try:
        if sips:
            subprocess.run(
                [
                    sips,
                    "-s",
                    "format",
                    "jpeg",
                    "-s",
                    "formatOptions",
                    "85",
                    str(path),
                    "--out",
                    str(jpg_path),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return jpg_path.stat().st_size
        if ffmpeg:
            subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(path),
                    "-q:v",
                    "4",
                    str(jpg_path),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return jpg_path.stat().st_size
        raise RuntimeError("Neither sips nor ffmpeg is available to compute Q85 JPEG size")
    finally:
        if jpg_path.exists():
            jpg_path.unlink()


def decode_rgb_bytes(path: Path, width: int, height: int) -> bytes:
    """Decode an image to raw RGB24 bytes (PIL if installed, else ffmpeg)."""
    try:
        from PIL import Image  # type: ignore

        with Image.open(path) as im:
            return im.convert("RGB").tobytes()
    except Exception:
        pass
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("Neither PIL nor ffmpeg is available to decode image pixels")
    raw = subprocess.check_output(
        [
            ffmpeg,
            "-v",
            "error",
            "-i",
            str(path),
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ]
    )
    expected = width * height * 3
    if len(raw) < expected:
        raise RuntimeError(f"Decoded RGB buffer too small ({len(raw)} < {expected})")
    return raw[:expected]


def detect_dead_whitespace(
    path: Path,
    width: int,
    height: int,
    *,
    tolerance: int = 6,
    uniform_fraction: float = 0.99,
) -> dict[str, Any]:
    """Compute largest contiguous uniform-background horizontal band inside content regions.

    Checks full interior width [5%..95%] as well as left [5%..48%] and right [52%..95%]
    panels so both full-width gaps and single-column model-card gaps are caught.
    """
    rgb = decode_rgb_bytes(path, width, height)
    regions = [
        ("full", int(width * 0.05), int(width * 0.95)),
        ("left", int(width * 0.05), int(width * 0.48)),
        ("right", int(width * 0.52), int(width * 0.95)),
    ]

    try:
        import numpy as np  # type: ignore

        arr = np.frombuffer(rgb, dtype=np.uint8).reshape((height, width, 3))
        region_stats: dict[str, dict[str, Any]] = {}
        worst_ratio = 0.0
        worst_region = "full"

        for name, x0, x1 in regions:
            if x1 <= x0 + 4:
                continue
            sub = arr[:, x0:x1, :].astype(np.int16)
            med = np.median(sub, axis=1, keepdims=True)
            diff = np.max(np.abs(sub - med), axis=2)
            uniform_row = np.mean(diff <= tolerance, axis=1) >= uniform_fraction
            non_u = np.where(~uniform_row)[0]
            if len(non_u) < 2:
                region_stats[name] = {
                    "content_height": 0,
                    "max_gap_px": height,
                    "max_gap_ratio": 1.0,
                }
                if 1.0 > worst_ratio:
                    worst_ratio = 1.0
                    worst_region = name
                continue
            y_top, y_bot = int(non_u[0]), int(non_u[-1])
            content_h = y_bot - y_top + 1
            max_run = cur = 0
            best_span = (y_top, y_top)
            for y in range(y_top, y_bot + 1):
                if uniform_row[y]:
                    cur += 1
                    if cur > max_run:
                        max_run = cur
                        best_span = (y - cur + 1, y)
                else:
                    cur = 0
            ratio = max_run / float(content_h) if content_h > 0 else 0.0
            region_stats[name] = {
                "content_y": [y_top, y_bot],
                "content_height": content_h,
                "max_gap_px": max_run,
                "max_gap_ratio": round(ratio, 4),
                "gap_span_y": list(best_span),
            }
            if ratio > worst_ratio:
                worst_ratio = ratio
                worst_region = name

        return {
            "worst_region": worst_region,
            "worst_gap_ratio": round(worst_ratio, 4),
            "regions": region_stats,
        }
    except ImportError:
        # Pure Python stdlib fallback (samples up to 120 columns per region for speed)
        region_stats = {}
        worst_ratio = 0.0
        worst_region = "full"
        mv = memoryview(rgb)
        row_stride = width * 3

        for name, x0, x1 in regions:
            span = x1 - x0
            if span <= 4:
                continue
            step = max(1, span // 120)
            xs = list(range(x0, x1, step))
            uniform_rows: list[bool] = []
            for y in range(height):
                base = y * row_stride
                # Reference pixel at midpoint of region
                mid_off = base + xs[len(xs) // 2] * 3
                r0, g0, b0 = mv[mid_off], mv[mid_off + 1], mv[mid_off + 2]
                close = 0
                for x in xs:
                    off = base + x * 3
                    if (
                        abs(mv[off] - r0) <= tolerance
                        and abs(mv[off + 1] - g0) <= tolerance
                        and abs(mv[off + 2] - b0) <= tolerance
                    ):
                        close += 1
                uniform_rows.append((close / len(xs)) >= uniform_fraction)

            non_u = [i for i, u in enumerate(uniform_rows) if not u]
            if len(non_u) < 2:
                region_stats[name] = {
                    "content_height": 0,
                    "max_gap_px": height,
                    "max_gap_ratio": 1.0,
                }
                if 1.0 > worst_ratio:
                    worst_ratio = 1.0
                    worst_region = name
                continue
            y_top, y_bot = non_u[0], non_u[-1]
            content_h = y_bot - y_top + 1
            max_run = cur = 0
            best_span = (y_top, y_top)
            for y in range(y_top, y_bot + 1):
                if uniform_rows[y]:
                    cur += 1
                    if cur > max_run:
                        max_run = cur
                        best_span = (y - cur + 1, y)
                else:
                    cur = 0
            ratio = max_run / float(content_h) if content_h > 0 else 0.0
            region_stats[name] = {
                "content_y": [y_top, y_bot],
                "content_height": content_h,
                "max_gap_px": max_run,
                "max_gap_ratio": round(ratio, 4),
                "gap_span_y": list(best_span),
            }
            if ratio > worst_ratio:
                worst_ratio = ratio
                worst_region = name

        return {
            "worst_region": worst_region,
            "worst_gap_ratio": round(worst_ratio, 4),
            "regions": region_stats,
        }


# ---------------------------------------------------------------------------
# Image linter
# ---------------------------------------------------------------------------


def lint_image(
    path: Path,
    *,
    require_pal256: bool = True,
    max_gap_ratio: float = 0.22,
    max_png_kb: float = 900.0,
    max_png_ratio_vs_q85: float = 0.50,
) -> CheckResult:
    res = CheckResult(path=str(path), kind="image", passed=True)
    file_bytes = path.stat().st_size
    width, height = get_image_dimensions(path)
    ihdr = parse_png_ihdr(path)

    res.metrics["width"] = width
    res.metrics["height"] = height
    res.metrics["file_bytes"] = file_bytes
    res.metrics["file_kb"] = round(file_bytes / 1024.0, 1)

    # 1. 2x Retina Resolution Check
    if min(width, height) < 1200 or max(width, height) < 1500:
        res.fail(
            "RETINA_2X",
            f"Resolution {width}x{height} fails 2x Retina minimum (require min>=1200 and max>=1500; reject 1x 1200x900).",
        )

    # 2. X Lossless pal256 PNG Gate
    if require_pal256:
        if ihdr is None:
            res.fail("PAL256_GATE", "File is not a valid PNG (required for X lossless pal256 card gate).")
        else:
            res.metrics["png_bit_depth"] = ihdr["bit_depth"]
            res.metrics["png_color_type"] = ihdr["color_type"]
            res.metrics["is_indexed_pal256"] = ihdr["is_indexed_pal256"]
            if not ihdr["is_indexed_pal256"]:
                res.fail(
                    "PAL256_GATE",
                    f"PNG is not 8-bit indexed colormap pal256 (color_type={ihdr['color_type']}, bit_depth={ihdr['bit_depth']}; expected color_type=3).",
                )
            if file_bytes > int(max_png_kb * 1024):
                res.fail(
                    "PAL256_GATE",
                    f"PNG size {file_bytes / 1024:.1f} KB exceeds {max_png_kb:.0f} KB X lossless limit.",
                )
            if max(width, height) > 4096:
                res.fail(
                    "PAL256_GATE",
                    f"PNG dimension {max(width, height)}px exceeds 4096px X lossless limit.",
                )
            try:
                jpg_bytes = compute_q85_jpeg_bytes(path)
                ratio = file_bytes / float(jpg_bytes) if jpg_bytes > 0 else 999.0
                res.metrics["sips_q85_jpg_bytes"] = jpg_bytes
                res.metrics["png_to_q85_jpg_ratio"] = round(ratio, 3)
                if ratio >= max_png_ratio_vs_q85:
                    res.fail(
                        "PAL256_GATE",
                        f"PNG/Q85-JPG ratio {ratio:.3f} >= {max_png_ratio_vs_q85:.2f} (X will transcode to blurry JPEG; quantize to pal256 dither=none).",
                    )
            except Exception as exc:
                res.fail("PAL256_GATE", f"Could not verify Q85 JPEG ratio: {exc}")

    # 3. Dead-Whitespace Detector
    try:
        ws = detect_dead_whitespace(path, width, height)
        res.metrics["whitespace"] = ws
        if ws["worst_gap_ratio"] > max_gap_ratio:
            region = ws["worst_region"]
            gap_pct = ws["worst_gap_ratio"] * 100.0
            res.fail(
                "DEAD_WHITESPACE",
                f"Detected massive empty band ({gap_pct:.1f}% > {max_gap_ratio * 100:.0f}% limit) inside '{region}' content panel.",
            )
    except Exception as exc:
        res.fail("DEAD_WHITESPACE", f"Dead-whitespace analysis failed: {exc}")

    return res


# ---------------------------------------------------------------------------
# Video linter
# ---------------------------------------------------------------------------


def _extract_video_frame_rgb(path: Path, timestamp_sec: float) -> bytes:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required for Frame-0 motion checks")
    return subprocess.check_output(
        [
            ffmpeg,
            "-v",
            "error",
            "-ss",
            f"{timestamp_sec:.3f}",
            "-i",
            str(path),
            "-frames:v",
            "1",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ]
    )


def lint_video(path: Path, *, min_duration: float = 1.0, motion_probe_sec: float = 0.8) -> CheckResult:
    res = CheckResult(path=str(path), kind="video", passed=True)
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        res.fail("VIDEO_PROBE", "ffprobe not found on PATH.")
        return res

    try:
        raw_json = subprocess.check_output(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration:stream=codec_type,codec_name,width,height",
                "-of",
                "json",
                str(path),
            ],
            text=True,
        )
        info = json.loads(raw_json)
    except Exception as exc:
        res.fail("VIDEO_PROBE", f"ffprobe failed: {exc}")
        return res

    streams = info.get("streams", [])
    video_streams = [s for s in streams if s.get("codec_type") == "video"]
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]

    duration_raw = info.get("format", {}).get("duration")
    try:
        duration = float(duration_raw)
    except (TypeError, ValueError):
        duration = 0.0

    res.metrics["duration_sec"] = round(duration, 3)
    res.metrics["video_streams"] = len(video_streams)
    res.metrics["audio_streams"] = len(audio_streams)
    if video_streams:
        res.metrics["width"] = video_streams[0].get("width")
        res.metrics["height"] = video_streams[0].get("height")

    # 1. Audio stream check (zero muted videos)
    if not audio_streams:
        res.fail("VIDEO_AUDIO", "Video has NO audio stream (muted videos are forbidden; add full narration).")

    # 2. Duration sanity
    if not math.isfinite(duration) or duration < min_duration:
        res.fail(
            "VIDEO_DURATION",
            f"Video duration {duration:.2f}s fails minimum sanity threshold ({min_duration:.1f}s).",
        )

    # 3. Frame-0 Motion Check (0.0s vs 0.8s must NOT be byte-identical)
    if video_streams and math.isfinite(duration) and duration >= motion_probe_sec:
        try:
            f0 = _extract_video_frame_rgb(path, 0.0)
            f1 = _extract_video_frame_rgb(path, motion_probe_sec)
            res.metrics["frame0_bytes"] = len(f0)
            res.metrics["frame_probe_bytes"] = len(f1)
            res.metrics["frame0_identical_to_probe"] = (len(f0) > 0 and f0 == f1)
            if not f0 or not f1:
                res.fail("VIDEO_FRAME0_LIVE", "Could not decode frames at 0.0s and 0.8s.")
            elif f0 == f1:
                res.fail(
                    "VIDEO_FRAME0_LIVE",
                    f"Frames at 0.0s and {motion_probe_sec:.1f}s are byte-identical (frozen Frame-0 opener detected).",
                )
        except Exception as exc:
            res.fail("VIDEO_FRAME0_LIVE", f"Frame-0 motion check failed: {exc}")

    return res


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Stage 1 deterministic 0-LLM image and video visual gate."
    )
    parser.add_argument("files", nargs="*", help="Image or video file(s) to lint.")
    parser.add_argument(
        "--video",
        action="store_true",
        help="Force video mode (auto-detected for .mp4/.mov/.webm/.mkv).",
    )
    parser.add_argument(
        "--allow-non-pal256",
        action="store_true",
        help="Skip X lossless pal256 PNG check (keep 2x Retina + dead-whitespace checks).",
    )
    parser.add_argument(
        "--max-gap-ratio",
        type=float,
        default=0.22,
        help="Max allowed empty horizontal band fraction inside content (default: 0.22).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit machine-readable JSON output.",
    )
    args = parser.parse_args(argv)

    if not args.files:
        parser.print_help(sys.stderr)
        return 2

    results: list[CheckResult] = []
    for raw in args.files:
        p = Path(raw)
        if not p.is_file():
            print(f"ERROR: file not found: {raw}", file=sys.stderr)
            return 2
        is_video = args.video or (p.suffix.lower() in VIDEO_EXTS)
        if is_video:
            results.append(lint_video(p))
        else:
            results.append(
                lint_image(
                    p,
                    require_pal256=not args.allow_non_pal256,
                    max_gap_ratio=args.max_gap_ratio,
                )
            )

    all_passed = all(r.passed for r in results)

    if args.as_json:
        payload = {
            "status": "PASS" if all_passed else "FAIL",
            "results": [asdict(r) for r in results],
        }
        print(json.dumps(payload, indent=2))
    else:
        for r in results:
            tag = "PASS" if r.passed else "FAIL"
            if r.kind == "image":
                w = r.metrics.get("width", "?")
                h = r.metrics.get("height", "?")
                kb = r.metrics.get("file_kb", "?")
                gap = r.metrics.get("whitespace", {}).get("worst_gap_ratio", "?")
                ratio = r.metrics.get("png_to_q85_jpg_ratio", "n/a")
                print(
                    f"{tag} visual_lint [image] {r.path} "
                    f"({w}x{h}, {kb} KB, png/jpg={ratio}, max_gap={gap})"
                )
            else:
                dur = r.metrics.get("duration_sec", "?")
                aud = r.metrics.get("audio_streams", 0)
                frozen = r.metrics.get("frame0_identical_to_probe", "?")
                print(
                    f"{tag} visual_lint [video] {r.path} "
                    f"(duration={dur}s, audio_streams={aud}, frame0_frozen={frozen})"
                )
            for f in r.failures:
                print(f"  [{f['rule']}] {f['message']}")

    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
