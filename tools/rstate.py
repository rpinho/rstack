#!/usr/bin/env python3
"""Reusable per-project stateful ledger CLI (index.md / state.md / log.md) for rstack workspaces."""
import argparse
import os
import sys
import time
from pathlib import Path

DEFAULT_STATE_DIR = Path(os.environ.get("RSTATE_DIR", Path.home() / "dev" / "ai-research-tools" / "state"))


def _paths(state_dir: Path) -> tuple[Path, Path, Path]:
    return state_dir / "index.md", state_dir / "state.md", state_dir / "log.md"


def cmd_init(args, state_dir: Path) -> int:
    state_dir.mkdir(parents=True, exist_ok=True)
    index_md, state_md, log_md = _paths(state_dir)
    name = args.name or state_dir.parent.name
    today = time.strftime("%Y-%m-%d")
    created = []
    if not index_md.exists():
        index_md.write_text(f"# {name} — Index (`index.md`)\n\nUpdated: `{today}`\n\n## Canonical Map\n- (Add repos, datasets, and key artifacts here.)\n")
        created.append("index.md")
    if not state_md.exists():
        state_md.write_text(f"# {name} — Live State (`state.md`)\n\nUpdated: `{today}`\n\n> Read `index.md` + `state.md` first after compaction or before claiming anything is missing.\n\n## Open Loops & Active Work\n- (Track active runs, decisions, and open loops here.)\n")
        created.append("state.md")
    if not log_md.exists():
        log_md.write_text(f"# {name} — Chronological Log (`log.md`)\n\n## {today}\n- Initialized stateful ledger.\n")
        created.append("log.md")
    print(f"State dir ready: {state_dir} (created: {', '.join(created) or 'none — already initialized'})")
    return 0


def cmd_show(_args, state_dir: Path) -> int:
    _, state_md, _ = _paths(state_dir)
    if state_md.exists():
        print(state_md.read_text())
        return 0
    print(f"Missing {state_md} (run `rstate.py --dir {state_dir} init`)", file=sys.stderr)
    return 1


def cmd_log(args, state_dir: Path) -> int:
    state_dir.mkdir(parents=True, exist_ok=True)
    _, _, log_md = _paths(state_dir)
    today = time.strftime("%Y-%m-%d")
    hhmm = time.strftime("%H:%M")
    line = f"- **{hhmm}** — {args.message}\n"
    text = log_md.read_text() if log_md.exists() else "# Chronological Log (`log.md`)\n"
    header = f"## {today}\n"
    if header not in text:
        text = text.rstrip() + f"\n\n{header}{line}"
    else:
        text = text.rstrip() + f"\n{line}"
    log_md.write_text(text)
    print(f"Logged to {log_md}: {line.strip()}")
    return 0


def cmd_search(args, state_dir: Path) -> int:
    q = args.query.lower()
    hits = 0
    for p in _paths(state_dir):
        if not p.exists():
            continue
        for i, line in enumerate(p.read_text().splitlines(), 1):
            if q in line.lower():
                print(f"{p.name}:{i}: {line}")
                hits += 1
    if not hits:
        print(f"No matches for '{args.query}' in {state_dir}/{{index,state,log}}.md")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Per-project stateful ledger CLI (index.md / state.md / log.md)")
    ap.add_argument("--dir", type=Path, default=DEFAULT_STATE_DIR, help="State directory (or set RSTATE_DIR)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_init = sub.add_parser("init", help="Initialize index.md, state.md, log.md in a project state dir")
    p_init.add_argument("--name", help="Project/workspace display name")
    sub.add_parser("show", help="Print live state.md")
    p_log = sub.add_parser("log", help="Append a timestamped entry to log.md")
    p_log.add_argument("message", help="Log line text")
    p_search = sub.add_parser("search", help="Search index.md, state.md, and log.md")
    p_search.add_argument("query", help="Case-insensitive substring")
    args = ap.parse_args()
    if args.cmd == "init":
        return cmd_init(args, args.dir)
    if args.cmd == "show":
        return cmd_show(args, args.dir)
    if args.cmd == "log":
        return cmd_log(args, args.dir)
    if args.cmd == "search":
        return cmd_search(args, args.dir)
    return 2


if __name__ == "__main__":
    sys.exit(main())
