#!/usr/bin/env python3
"""Deterministic duration, WPM pacing, and provenance anti-AI-b-roll gate for X and Reels/TikTok videos."""
import argparse, json, os, re, shutil, subprocess, sys
from typing import List, Optional, Tuple

LIMITS = {
    "x":      {"min_s": 22.0, "max_s": 30.0, "min_wpm": 140.0, "max_wpm": 166.0},
    "reels":  {"min_s": 22.0, "max_s": 30.0, "min_wpm": 140.0, "max_wpm": 168.0},
    "tiktok": {"min_s": 22.0, "max_s": 30.0, "min_wpm": 140.0, "max_wpm": 168.0},
}
MIN_VERTICAL_ACTIVE_HEIGHT_RATIO = 0.72
MAX_CAPTION_DURATION_DRIFT_S = 2.0

BANNED_AI_BROLL_KEYWORDS = (
    "ai_image_gen",
    "ai_video_gen",
    "imagen",
    "veo",
    "gemini-api image",
    "image-generator",
    "nano-banana",
    "sora",
    "runway",
    "midjourney",
    "dalle",
)


def _match_banned_keyword(text: str) -> Optional[str]:
    low = text.lower()
    for kw in BANNED_AI_BROLL_KEYWORDS:
        if re.search(r"(?:^|[^a-z])" + re.escape(kw) + r"(?:[^a-z]|$)", low):
            return kw
    return None


def check_provenance(provenance_path: str) -> List[str]:
    """Validate provenance.json sources against banned AI hyperrealistic b-roll keywords."""
    if not os.path.isfile(provenance_path):
        return [f"AI_BROLL_BANNED: provenance file not found: {provenance_path}"]
    try:
        data = json.loads(open(provenance_path, encoding="utf-8").read())
    except Exception as exc:
        return [f"AI_BROLL_BANNED: invalid JSON in {provenance_path}: {exc}"]
    sources = data.get("sources") if isinstance(data, dict) else None
    if not isinstance(sources, list):
        return [f"AI_BROLL_BANNED: 'sources' list missing in {provenance_path}"]
    errs: List[str] = []
    for idx, src in enumerate(sources):
        blob = src if isinstance(src, str) else json.dumps(src, sort_keys=True)
        hit = _match_banned_keyword(blob)
        if hit:
            errs.append(f"AI_BROLL_BANNED: source[{idx}] uses banned keyword '{hit}' ({provenance_path})")
    return errs


def resolve_provenance_path(media_path: str, explicit_path: Optional[str] = None) -> Optional[str]:
    if explicit_path:
        return os.path.expanduser(explicit_path)
    sibling = os.path.join(os.path.dirname(os.path.abspath(os.path.expanduser(media_path))), "provenance.json")
    return sibling if os.path.isfile(sibling) else None


def resolve_benchmark_receipt_path(
    video_path: str, script_path: str, explicit_path: Optional[str] = None
) -> Optional[str]:
    if explicit_path:
        return os.path.expanduser(explicit_path)
    for base in (video_path, script_path):
        sibling = os.path.join(os.path.dirname(os.path.abspath(os.path.expanduser(base))), "benchmark_receipt.json")
        if os.path.isfile(sibling):
            return sibling
    return None


def resolve_scene_html_path(video_path: str, explicit_path: Optional[str] = None) -> Optional[str]:
    if explicit_path:
        return os.path.expanduser(explicit_path)
    sibling = os.path.join(os.path.dirname(os.path.abspath(os.path.expanduser(video_path))), "scene.html")
    return sibling if os.path.isfile(sibling) else None


_CAPTION_OBJ_END_RE = re.compile(
    r"""(?:\b(?:end|endTime|end_s|endSec|t1|to)\b|["'](?:end|endTime|end_s|endSec|t1|to)["'])\s*:\s*(\d+(?:\.\d+)?)""",
    re.I,
)
_CAPTION_DATA_END_RE = re.compile(r"""data-end\s*=\s*["'](\d+(?:\.\d+)?)["']""", re.I)
_CAPTION_BLOCK_RE = re.compile(
    r"""(?:const|let|var)\s+(?:CAPTIONS|captions|SUBTITLES|subtitles|CUES|cues)\s*=\s*\[(.*?)\];""",
    re.S,
)
_CAPTION_TUPLE_RE = re.compile(r"""\[\s*\d+(?:\.\d+)?\s*,\s*(\d+(?:\.\d+)?)\s*,\s*["'`]""")


def extract_max_caption_end(scene_html_text: str) -> Optional[float]:
    """Extract the maximum caption end timestamp (seconds) from a Chromium scene.html file."""
    ends: List[float] = []
    for block in _CAPTION_BLOCK_RE.findall(scene_html_text):
        for m in _CAPTION_OBJ_END_RE.findall(block):
            ends.append(float(m))
        for m in _CAPTION_TUPLE_RE.findall(block):
            ends.append(float(m))
    if not ends:
        # Fallback: scan full file for explicit caption-end attributes or start/end objects with text
        for m in _CAPTION_DATA_END_RE.findall(scene_html_text):
            ends.append(float(m))
        for m in re.findall(
            r"""\{[^{}]*(?:start|t0|from)\s*:\s*\d+(?:\.\d+)?[^{}]*(?:end|t1|to)\s*:\s*(\d+(?:\.\d+)?)[^{}]*\}""",
            scene_html_text,
            re.I | re.S,
        ):
            ends.append(float(m))
    return max(ends) if ends else None


def check_caption_sync(
    scene_html_path: str,
    video_duration: float,
    max_drift_s: float = MAX_CAPTION_DURATION_DRIFT_S,
) -> Tuple[Optional[float], List[str]]:
    """Fail if scene.html max caption end timestamp drifts > max_drift_s from video duration."""
    if not os.path.isfile(scene_html_path):
        return None, []
    try:
        html_text = open(scene_html_path, encoding="utf-8", errors="replace").read()
    except OSError:
        return None, []
    max_end = extract_max_caption_end(html_text)
    if max_end is None:
        return None, []
    drift = abs(max_end - video_duration)
    if drift > max_drift_s:
        return max_end, [
            f"CAPTION_DURATION_MISMATCH: max caption end {max_end:.2f}s vs video duration "
            f"{video_duration:.2f}s (drift={drift:.2f}s > {max_drift_s:.1f}s) in {scene_html_path}"
        ]
    return max_end, []


URL_IN_VO_PATTERNS = (
    re.compile(r"https?://", re.I),
    re.compile(r"\bwww\.[a-z0-9-]+", re.I),
    re.compile(r"\b[a-z0-9-]+\.(?:github\.io|com|org|net|edu|gov|ai|io)\b", re.I),
    re.compile(r"\bdot\s+(?:com|org|net|io|ai|github)\b", re.I),
)


def check_vo_urls(script_path: str) -> List[str]:
    """Fail closed if a VO script asks the narrator to read or spell out a URL/domain."""
    try:
        script_text = open(script_path, encoding="utf-8").read()
    except OSError:
        return []
    errs: List[str] = []
    for pat in URL_IN_VO_PATTERNS:
        m = pat.search(script_text)
        if m:
            errs.append(
                f"SPELLED_URL_IN_VO: narrator must never read/spell URLs aloud ('{m.group(0)}'); "
                "say 'link below' or 'link in bio' and show the URL visually on screen."
            )
    return errs


def check_vo_slop(script_path: str, benchmark_receipt_path: Optional[str]) -> List[str]:
    """Run xlint.py --video-vo against the VO script and same-topic benchmark receipt."""
    xlint_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "skills", "x-publish", "scripts", "xlint.py")
    )
    if not os.path.isfile(xlint_path):
        return [f"VO_AI_SLOP_FAIL: xlint.py not found at {xlint_path}"]
    try:
        script_text = open(script_path, encoding="utf-8").read()
    except OSError as exc:
        return [f"VO_AI_SLOP_FAIL: cannot read script {script_path}: {exc}"]
    cmd = [sys.executable, xlint_path, "--video-vo"]
    if benchmark_receipt_path:
        cmd.extend(["--benchmark-receipt", benchmark_receipt_path])
    proc = subprocess.run(cmd, input=script_text, text=True, capture_output=True)
    if proc.returncode == 0:
        return []
    errs: List[str] = []
    for line in proc.stdout.splitlines():
        if line.startswith("FAIL:"):
            errs.append(f"VO_AI_SLOP_FAIL: {line[len('FAIL:'):].strip()}")
    if not errs:
        detail = (proc.stdout or proc.stderr).strip() or f"xlint exited {proc.returncode}"
        errs.append(f"VO_AI_SLOP_FAIL: {detail}")
    return errs


def probe_duration(path: str) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path],
        text=True,
    ).strip()
    return float(out)


def check_vertical_fill(path: str, duration: float) -> Tuple[Optional[float], List[str]]:
    """Measure active vertical content ratio for 9:16 Reels/TikTok (matches zernio_publish.py)."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None, []
    proc = subprocess.run(
        [ffprobe, "-v", "error", "-print_format", "json", "-show_streams", path],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return None, []
    try:
        info = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None, []
    v_stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    if not v_stream:
        return None, [f"LETTERBOXED_LANDSCAPE_IN_PORTRAIT: no video stream detected in {path}"]
    width = int(v_stream.get("width") or 0)
    height = int(v_stream.get("height") or 0)
    if not (height > width and width > 0):
        return 0.0, [
            f"LETTERBOXED_LANDSCAPE_IN_PORTRAIT: {os.path.basename(path)} is {width}x{height} (must be vertical 9:16 portrait)"
        ]
    active_height_ratio = 1.0
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        sample_ts = max(1.0, min(duration * 0.5, 10.0)) if duration > 2.0 else 0.0
        cproc = subprocess.run(
            [
                ffmpeg,
                "-v",
                "error",
                "-ss",
                f"{sample_ts:.2f}",
                "-i",
                path,
                "-frames:v",
                "1",
                "-vf",
                "scale=90:160,format=gray",
                "-f",
                "rawvideo",
                "pipe:1",
            ],
            capture_output=True,
        )
        raw = cproc.stdout or b""
        if len(raw) == 90 * 160:
            top_bg = sum(raw[:90]) / 90.0
            bot_bg = sum(raw[-90:]) / 90.0
            active_rows = []
            for r in range(160):
                row = raw[r * 90 : (r + 1) * 90]
                mean_r = sum(row) / 90.0
                mad_r = sum(abs(px - mean_r) for px in row) / 90.0
                if mad_r > 2.5 or (abs(mean_r - top_bg) > 8.0 and abs(mean_r - bot_bg) > 8.0):
                    active_rows.append(r)
            if active_rows:
                span = (max(active_rows) - min(active_rows) + 1) / 160.0
                active_height_ratio = round(span, 3)
            else:
                active_height_ratio = 0.0
    if active_height_ratio < MIN_VERTICAL_ACTIVE_HEIGHT_RATIO:
        return active_height_ratio, [
            f"LETTERBOXED_LANDSCAPE_IN_PORTRAIT: {os.path.basename(path)} only fills "
            f"{int(active_height_ratio * 100)}% of vertical height (< {int(MIN_VERTICAL_ACTIVE_HEIGHT_RATIO * 100)}%)"
        ]
    return active_height_ratio, []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--script", required=True, help="Path to VO script txt")
    ap.add_argument("--platform", choices=["x", "reels", "tiktok"], required=True)
    ap.add_argument("--provenance", default=None, help="Optional path to provenance.json (auto-detects sibling provenance.json)")
    ap.add_argument("--benchmark-receipt", default=None, help="Optional path to benchmark_receipt.json (auto-detects sibling benchmark_receipt.json)")
    ap.add_argument("--scene-html", default=None, help="Optional path to scene.html for caption-vs-audio duration sync check (auto-detects sibling scene.html)")
    ap.add_argument("--allow-long-cut", action="store_true", help="Legacy no-op (duration/WPM are soft guidelines by default)")
    ap.add_argument("--strict-pace", action="store_true", help="Opt-in hard fail on duration/WPM guidelines")
    args = ap.parse_args()

    prov_path = resolve_provenance_path(args.video, args.provenance)
    prov_errs = check_provenance(prov_path) if prov_path else []

    br_path = resolve_benchmark_receipt_path(args.video, args.script, args.benchmark_receipt)
    vo_url_errs = check_vo_urls(args.script)
    vo_errs = check_vo_slop(args.script, br_path) + vo_url_errs

    dur = probe_duration(args.video)
    scene_path = resolve_scene_html_path(args.video, args.scene_html)
    max_caption_end_s: Optional[float] = None
    caption_errs: List[str] = []
    if scene_path:
        max_caption_end_s, caption_errs = check_caption_sync(scene_path, dur)

    active_height_ratio: Optional[float] = None
    fill_errs: List[str] = []
    if args.platform in ("reels", "tiktok"):
        active_height_ratio, fill_errs = check_vertical_fill(args.video, dur)

    words = len(open(args.script, encoding="utf-8").read().split())
    wpm = (words / dur) * 60.0 if dur > 0 else 0.0
    lim = dict(LIMITS[args.platform])
    if args.allow_long_cut:
        lim["max_s"] = 58.0

    pace_warnings = []
    if dur < lim["min_s"] or dur > lim["max_s"]:
        pace_warnings.append(f"guideline duration {dur:.2f}s outside [{lim['min_s']}s, {lim['max_s']}s]")
    if wpm < lim["min_wpm"] or wpm > lim["max_wpm"]:
        pace_warnings.append(f"guideline WPM {wpm:.1f} outside [{lim['min_wpm']}, {lim['max_wpm']}]")

    hard_errs = prov_errs + vo_errs + fill_errs + caption_errs + (pace_warnings if args.strict_pace else [])
    if prov_errs:
        status = "AI_BROLL_BANNED"
        code = 1
    elif vo_errs:
        status = "VO_AI_SLOP_FAIL"
        code = 3
    elif fill_errs:
        status = "LETTERBOXED_LANDSCAPE_IN_PORTRAIT"
        code = 4
    elif caption_errs:
        status = "CAPTION_DURATION_MISMATCH"
        code = 5
    elif args.strict_pace and pace_warnings:
        status = "PACE_FAIL"
        code = 2
    else:
        status = "PACE_PASS"
        code = 0

    out = {
        "status": status,
        "platform": args.platform,
        "duration_s": round(dur, 2),
        "words": words,
        "wpm": round(wpm, 1),
        "provenance": prov_path,
        "benchmark_receipt": br_path,
        "errors": hard_errs,
        "warnings": pace_warnings,
    }
    if scene_path:
        out["scene_html"] = scene_path
    if max_caption_end_s is not None:
        out["max_caption_end_s"] = round(max_caption_end_s, 2)
    if active_height_ratio is not None:
        out["active_height_ratio"] = active_height_ratio
    print(json.dumps(out))
    return code


if __name__ == "__main__":
    sys.exit(main())
