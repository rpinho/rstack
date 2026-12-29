#!/usr/bin/env python3
"""Check Antigravity subagent transcripts and flag any active worker stalled > threshold minutes."""
import argparse
import json
import pathlib
import sys
import time


def check_subagent(conv_id: str, brain_dir: pathlib.Path, max_idle_min: float) -> tuple[str, str]:
    tpath = brain_dir / conv_id / ".system_generated" / "logs" / "transcript.jsonl"
    if not tpath.exists():
        return "MISSING", f"{conv_id}: transcript not found"
    mtime = tpath.stat().st_mtime
    age_min = (time.time() - mtime) / 60.0
    last_line = ""
    try:
        lines = tpath.read_text(errors="ignore").splitlines()
        if lines:
            d = json.loads(lines[-1])
            last_line = str(d.get("summary") or d.get("content") or d.get("type") or "")[:90].replace("\n", " ")
    except Exception:
        pass
    if age_min > max_idle_min:
        return "STALLED", f"STALLED: {conv_id} ({age_min:.1f}m idle > {max_idle_min:.0f}m) | last: {last_line}"
    return "OK", f"OK: {conv_id} ({age_min:.1f}m ago) | last: {last_line}"


def main() -> int:
    ap = argparse.ArgumentParser(description="Detect stalled Antigravity subagents via transcript mtime.")
    ap.add_argument("ids", nargs="+", help="Subagent conversation IDs to check")
    ap.add_argument("--max-idle-min", type=float, default=20.0, help="Stall threshold in minutes (default: 20)")
    ap.add_argument(
        "--brain-dir",
        default=str(pathlib.Path.home() / ".gemini" / "antigravity" / "brain"),
        help="Path to Antigravity brain directory",
    )
    args = ap.parse_args()
    brain_dir = pathlib.Path(args.brain_dir)

    stalled = 0
    for cid in args.ids:
        status, msg = check_subagent(cid, brain_dir, args.max_idle_min)
        print(msg)
        if status == "STALLED":
            stalled += 1
    return 2 if stalled else 0


if __name__ == "__main__":
    sys.exit(main())
