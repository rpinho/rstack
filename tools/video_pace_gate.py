#!/usr/bin/env python3
"""Deterministic duration & WPM pacing gate for X (16:9) and Reels/TikTok (9:16) videos."""
import argparse, json, subprocess, sys

LIMITS = {
    "x":      {"min_s": 28.0, "max_s": 40.0, "min_wpm": 155.0, "max_wpm": 185.0},
    "reels":  {"min_s": 22.0, "max_s": 35.0, "min_wpm": 165.0, "max_wpm": 195.0},
}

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
    args = ap.parse_args()

    dur = probe_duration(args.video)
    words = len(open(args.script).read().split())
    wpm = (words / dur) * 60.0 if dur > 0 else 0.0
    lim = LIMITS[args.platform]

    errs = []
    if dur < lim["min_s"] or dur > lim["max_s"]:
        errs.append(f"duration {dur:.2f}s outside [{lim['min_s']}s, {lim['max_s']}s]")
    if wpm < lim["min_wpm"] or wpm > lim["max_wpm"]:
        errs.append(f"WPM {wpm:.1f} outside [{lim['min_wpm']}, {lim['max_wpm']}]")

    status = "PACE_PASS" if not errs else "PACE_FAIL"
    print(json.dumps({"status": status, "platform": args.platform, "duration_s": round(dur, 2), "words": words, "wpm": round(wpm, 1), "errors": errs}))
    return 0 if not errs else 2

if __name__ == "__main__":
    sys.exit(main())
