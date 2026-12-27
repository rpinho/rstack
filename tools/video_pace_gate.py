#!/usr/bin/env python3
"""Deterministic duration, WPM pacing, and provenance anti-AI-b-roll gate for X and Reels/TikTok videos."""
import argparse, json, os, re, subprocess, sys
from typing import List, Optional

LIMITS = {
    "x":      {"min_s": 22.0, "max_s": 30.0, "min_wpm": 140.0, "max_wpm": 166.0},
    "reels":  {"min_s": 22.0, "max_s": 30.0, "min_wpm": 140.0, "max_wpm": 168.0},
}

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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--script", required=True, help="Path to VO script txt")
    ap.add_argument("--platform", choices=["x", "reels"], required=True)
    ap.add_argument("--provenance", default=None, help="Optional path to provenance.json (auto-detects sibling provenance.json)")
    ap.add_argument("--benchmark-receipt", default=None, help="Optional path to benchmark_receipt.json (auto-detects sibling benchmark_receipt.json)")
    ap.add_argument("--allow-long-cut", action="store_true", help="Allow extended duration up to 58.0s instead of default 30.0s cap")
    args = ap.parse_args()

    prov_path = resolve_provenance_path(args.video, args.provenance)
    prov_errs = check_provenance(prov_path) if prov_path else []

    br_path = resolve_benchmark_receipt_path(args.video, args.script, args.benchmark_receipt)
    vo_errs = check_vo_slop(args.script, br_path)

    dur = probe_duration(args.video)
    words = len(open(args.script, encoding="utf-8").read().split())
    wpm = (words / dur) * 60.0 if dur > 0 else 0.0
    lim = dict(LIMITS[args.platform])
    if args.allow_long_cut:
        lim["max_s"] = 58.0

    pace_errs = []
    if dur < lim["min_s"] or dur > lim["max_s"]:
        pace_errs.append(f"duration {dur:.2f}s outside [{lim['min_s']}s, {lim['max_s']}s]")
    if wpm < lim["min_wpm"] or wpm > lim["max_wpm"]:
        pace_errs.append(f"WPM {wpm:.1f} outside [{lim['min_wpm']}, {lim['max_wpm']}]")

    errs = prov_errs + vo_errs + pace_errs
    if prov_errs:
        status = "AI_BROLL_BANNED"
        code = 1
    elif vo_errs:
        status = "VO_AI_SLOP_FAIL"
        code = 3
    elif pace_errs:
        status = "PACE_FAIL"
        code = 2
    else:
        status = "PACE_PASS"
        code = 0

    print(json.dumps({
        "status": status,
        "platform": args.platform,
        "duration_s": round(dur, 2),
        "words": words,
        "wpm": round(wpm, 1),
        "provenance": prov_path,
        "benchmark_receipt": br_path,
        "errors": errs,
    }))
    return code


if __name__ == "__main__":
    sys.exit(main())
