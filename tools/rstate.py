#!/usr/bin/env python3
"""Lightweight stateful ledger CLI for research & publishing ops (index/state/log pattern)."""
import argparse
import sys
import time
from pathlib import Path

STATE_DIR = Path.home() / "dev" / "ai-research-tools" / "state"
INDEX_MD = STATE_DIR / "MASTER_INDEX.md"
STATE_MD = STATE_DIR / "STATE.md"
LOG_MD = STATE_DIR / "LOG.md"


def cmd_show(_args) -> int:
    if STATE_MD.exists():
        print(STATE_MD.read_text())
    else:
        print(f"Missing {STATE_MD}", file=sys.stderr)
        return 1
    return 0


def cmd_log(args) -> int:
    today = time.strftime("%Y-%m-%d")
    hhmm = time.strftime("%H:%M")
    line = f"- **{hhmm}** — {args.message}\n"
    text = LOG_MD.read_text() if LOG_MD.exists() else "# Research & Publishing Chronological Log (`LOG.md`)\n"
    header = f"## {today}\n"
    if header not in text:
        text = text.rstrip() + f"\n\n{header}{line}"
    else:
        text = text.rstrip() + f"\n{line}"
    LOG_MD.write_text(text)
    print(f"Logged to {LOG_MD}: {line.strip()}")
    return 0


def cmd_search(args) -> int:
    q = args.query.lower()
    hits = 0
    for p in (INDEX_MD, STATE_MD, LOG_MD):
        if not p.exists():
            continue
        for i, line in enumerate(p.read_text().splitlines(), 1):
            if q in line.lower():
                print(f"{p.name}:{i}: {line}")
                hits += 1
    if not hits:
        print(f"No matches for '{args.query}' in MASTER_INDEX.md / STATE.md / LOG.md")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Research & publishing state ledger CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show", help="Print live STATE.md")
    p_log = sub.add_parser("log", help="Append a timestamped entry to LOG.md")
    p_log.add_argument("message", help="Log line text")
    p_search = sub.add_parser("search", help="Search MASTER_INDEX.md, STATE.md, and LOG.md")
    p_search.add_argument("query", help="Case-insensitive substring")
    args = ap.parse_args()
    if args.cmd == "show":
        return cmd_show(args)
    if args.cmd == "log":
        return cmd_log(args)
    if args.cmd == "search":
        return cmd_search(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
