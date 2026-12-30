#!/usr/bin/env python3
"""state_lint.py — Generalized state.md coherence & staleness linter (ported from agent-kb).

Checks:
  1. An open item (`- [ ]` or plain bullet) must not open with an unresolved status
     (blocked, drafted, awaiting, pending, on hold, scheduled, pr opened) if later text
     in the same item or another item with the same ID records a resolving event
     (SUBMITTED, MERGED, PUBLISHED, ACCEPTED, DELETED, RESOLVED, COMPLETED, APPROVED).
  2. Any ISO date/time under an `Active Scheduled` section that is already in the past
     (more than 30 min ago) is flagged as stale.

Usage:
  python3 tools/state_lint.py [--state path/to/state.md] [--staged]
"""
import argparse
import datetime as dt
import os
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_STATE = Path(os.environ.get("RSTATE_DIR", Path.home() / "dev" / "ai-research-tools" / "state")) / "state.md"

OPEN_STATUS = re.compile(
    r"\b(blocked|drafted|draft (?:done|ready|saved)|unsubmitted|not submitted|not yet submitted|"
    r"pr opened|opened|awaiting|waiting (?:on|for)|pending|on hold|scheduled)\b",
    re.I,
)
RESOLVED = re.compile(
    r"\b(SUBMITTED|RESUBMITTED|MERGED|ENDORSED|PUBLISHED|ACCEPTED|UNBLOCKED|APPROVED|DELETED|RESOLVED|COMPLETED)\b"
)
OVERTURNS = {
    "blocked": {"ENDORSED", "UNBLOCKED", "SUBMITTED", "RESUBMITTED", "MERGED", "PUBLISHED", "RESOLVED"},
    "drafted": {"SUBMITTED", "RESUBMITTED", "PUBLISHED", "DELETED"},
    "draft": {"SUBMITTED", "RESUBMITTED", "PUBLISHED", "DELETED"},
    "unsubmitted": {"SUBMITTED", "RESUBMITTED", "PUBLISHED"},
    "not submitted": {"SUBMITTED", "RESUBMITTED", "PUBLISHED"},
    "not yet submitted": {"SUBMITTED", "RESUBMITTED", "PUBLISHED"},
    "pr opened": {"MERGED"},
    "opened": {"MERGED"},
    "awaiting": {"ACCEPTED", "PUBLISHED", "APPROVED", "MERGED", "ENDORSED", "DELETED", "RESOLVED", "COMPLETED"},
    "waiting": {"ACCEPTED", "PUBLISHED", "APPROVED", "MERGED", "ENDORSED", "DELETED", "RESOLVED", "COMPLETED"},
    "pending": {"ACCEPTED", "PUBLISHED", "APPROVED", "MERGED", "ENDORSED", "DELETED", "RESOLVED", "COMPLETED"},
    "on hold": {"PUBLISHED", "ACCEPTED", "RESOLVED"},
    "scheduled": {"PUBLISHED", "COMPLETED", "DELETED"},
}
SUPERSEDED = re.compile(r"SUPERSEDED|\(header was stale", re.I)
ITEM = re.compile(r"^(\s*)- (?!\[x\])(?:\[ \] )?(.*)$")


def opening(text: str) -> str:
    m = re.match(r"\s*(\*\*.*?\*\*)", text)
    return m.group(1) if m else text[:200]


def ids_in(text: str) -> set[str]:
    keys = {"pr" + x for x in re.findall(r"/pull/(\d+)", text)}
    keys |= {"status" + x for x in re.findall(r"/status/(\d{15,20})", text)}
    keys |= {"task" + x for x in re.findall(r"\btask-(\d+)\b", text)}
    keys |= {"doi" + x for x in re.findall(r"10\.5281/zenodo\.(\d+)", text)}
    if re.search(r"\bPRs?\b", text):
        keys |= {"pr" + x for x in re.findall(r"#(\d{2,5})\b", text)}
    return keys


def check(lines: list[str], only: set[int] | None = None) -> list[tuple[int, str, str, str]]:
    problems: list[tuple[int, str, str, str]] = []
    for n, line in enumerate(lines, 1):
        if only is not None and n not in only:
            continue
        m = ITEM.match(line)
        if not m:
            continue
        body = m.group(2)
        head = opening(body)
        if SUPERSEDED.search(head):
            continue
        rest = body[len(head):] if body.startswith(head) else body[body.find(head) + len(head):]
        for o in OPEN_STATUS.finditer(head):
            key = o.group(1).lower()
            key = "draft" if key.startswith("draft ") else "waiting" if key.startswith("waiting") else key
            hit = next((r.group(1) for r in RESOLVED.finditer(rest) if r.group(1) in OVERTURNS.get(key, set())), None)
            if hit:
                problems.append((n, o.group(1), hit, head[:140]))
                break

    # Cross-item check via shared IDs
    resolved: dict[str, set[tuple[int, str]]] = {}
    for n, line in enumerate(lines, 1):
        if not line.lstrip().startswith("- "):
            continue
        for k in ids_in(line):
            for r in RESOLVED.finditer(line):
                resolved.setdefault(k, set()).add((n, r.group(1)))

    for n, line in enumerate(lines, 1):
        if only is not None and n not in only:
            continue
        m = ITEM.match(line)
        if not m:
            continue
        head = opening(m.group(2))
        if SUPERSEDED.search(head):
            continue
        o = OPEN_STATUS.search(head)
        if not o:
            continue
        key = o.group(1).lower()
        key = "draft" if key.startswith("draft ") else "waiting" if key.startswith("waiting") else key
        for k in ids_in(head):
            hit = next(((ln, w) for ln, w in sorted(resolved.get(k, set())) if ln != n and w in OVERTURNS.get(key, set())), None)
            if hit:
                problems.append((n, o.group(1), f"{hit[1]} (state.md:{hit[0]})", head[:140]))
                break

    # Past-due scheduled timestamp check inside "Active Scheduled" sections
    in_sched = False
    now_local = dt.datetime.now().astimezone()
    for n, line in enumerate(lines, 1):
        if line.startswith("## "):
            in_sched = "scheduled" in line.lower()
            continue
        if not in_sched or (only is not None and n not in only):
            continue
        if not line.lstrip().startswith("- "):
            continue
        m_dt = re.search(r"(\d{4}-\d{2}-\d{2})\s+(\d{1,2}:\d{2})", line)
        if m_dt:
            try:
                parsed = dt.datetime.strptime(f"{m_dt.group(1)} {m_dt.group(2)}", "%Y-%m-%d %H:%M").replace(
                    tzinfo=now_local.tzinfo
                )
                if (now_local - parsed).total_seconds() > 1800:
                    problems.append((n, f"scheduled {m_dt.group(0)}", "PAST_DUE", line.strip()[:140]))
            except ValueError:
                pass
    return problems


def staged_lines(state_path: Path) -> set[int]:
    out = subprocess.run(["git", "diff", "--cached", "-U0", "--", str(state_path)], capture_output=True, text=True).stdout
    nums: set[int] = set()
    for h in re.finditer(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", out, re.M):
        start, count = int(h.group(1)), int(h.group(2) or 1)
        nums.update(range(start, start + count))
    return nums


def main() -> int:
    ap = argparse.ArgumentParser(description="Lint state.md for stale/contradicted openings and past-due schedules.")
    ap.add_argument("--state", type=Path, default=DEFAULT_STATE, help="Path to state.md")
    ap.add_argument("--staged", action="store_true", help="Only lint staged lines in git index")
    args = ap.parse_args()

    if not args.state.exists():
        print(f"state_lint: missing {args.state}", file=sys.stderr)
        return 1

    text = args.state.read_text(encoding="utf-8")
    only = staged_lines(args.state) if args.staged else None
    problems = check(text.splitlines(), only=only)
    for n, was, now, head in problems:
        print(f"{args.state.name}:{n}: '{was}' -> {now}: {head}")
    if problems:
        print(f"state_lint: {len(problems)} stale item(s) found.")
        return 1
    print(f"state_lint: PASS ({args.state})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
