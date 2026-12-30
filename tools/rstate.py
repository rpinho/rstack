#!/usr/bin/env python3
"""Reusable per-project stateful ledger CLI (index.md / state.md / log.md) for rstack workspaces.

Includes the ported agent-kb automation framework:
  - `init`    : initialize index.md, state.md, log.md in any project state dir
  - `sync`    : auto-refresh live snapshot block in state.md from backlog/velocity/ledger + lint
  - `lint`    : run state_lint.py coherence & staleness checks on state.md
  - `context` : emit compact SessionStart injection payload (state.md + index.md map)
  - `show`    : print live state.md
  - `log`     : append timestamped entry to log.md
  - `search`  : search across index.md, state.md, and log.md
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import backlog_ranker as _br
except Exception:
    _br = None
try:
    import state_lint as _slint
except Exception:
    _slint = None

DEFAULT_STATE_DIR = Path(os.environ.get("RSTATE_DIR", Path.home() / "dev" / "ai-research-tools" / "state"))
VELOCITY_PATH = Path.home() / ".local" / "share" / "x-engage" / "reply_velocity.json"
AUTO_START = "<!-- AUTO-SYNC:START -->"
AUTO_END = "<!-- AUTO-SYNC:END -->"
AUTO_INDEX_START = "<!-- AUTO-INDEX:START -->"
AUTO_INDEX_END = "<!-- AUTO-INDEX:END -->"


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


def _load_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _build_auto_sync_block(state_dir: Path) -> str:
    now_str = dt.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
    lines = [
        AUTO_START,
        f"## Live Auto-Synced Telemetry (`{now_str}`)",
    ]

    # 1. Scheduled slot + preemption from publish_backlog.json
    bl_path = state_dir / "publish_backlog.json"
    if bl_path.exists() and _br is not None:
        bl = _load_json(bl_path, {"items": []})
        if isinstance(bl, dict) and isinstance(bl.get("items"), list):
            _br.enrich_scores(bl)
            pre = _br.check_preemption(bl)
            slot = bl.get("scheduled_slot") if isinstance(bl.get("scheduled_slot"), dict) else {}
            if slot.get("id"):
                lines.append(
                    f"- **Scheduled Slot:** `{slot['id']}` at `{slot.get('scheduled_for_et', 'TBD')}` "
                    f"(Rank `#{pre.get('scheduled_rank')}`, X=`{pre.get('scheduled_x_score')}`, TAM=`{pre.get('scheduled_tam')}`)"
                )
            else:
                lines.append("- **Scheduled Slot:** none set")
            if pre.get("should_flip") and pre.get("top_challenger"):
                tc = pre["top_challenger"]
                lines.append(
                    f"- **Preemption Alert:** `{tc['id']}` (Rank `#{tc['backlog_rank']}`, X=`{tc['x_score']}`, TAM=`{tc['tam']}`) "
                    f"outranks scheduled slot by `{tc['delta_x']:+.1f}` X / `{tc['delta_tam']:+d}` TAM."
                )
            ready = [it for it in bl["items"] if _br._is_ready_candidate(it)]
            ready.sort(key=_br.sort_key_for_channel("x"))
            top3 = ", ".join(f"`{it['id']}` (X={it['x_score']}, TAM={it['tam']})" for it in ready[:3])
            lines.append(f"- **Top Ready Backlog ({len(ready)} ready):** {top3 or 'none'}")

    # 2. Reply-Guy 24h velocity
    vel = _load_json(VELOCITY_PATH, {})
    stamps = sorted(float(x) for x in vel.get("external_reply_timestamps", [])) if isinstance(vel, dict) else []
    now_ts = time.time()
    recent = [s for s in stamps if now_ts - s < 86400.0]
    last_ago = f"{(now_ts - recent[-1]) / 60.0:.0f}m ago" if recent else "none"
    lines.append(f"- **Cold Reply-Guy Velocity (24h):** `{len(recent)}/25` used (`{max(0, 25 - len(recent))}` remaining, last `{last_ago}`; own-thread replies exempt)")

    # 3. Latest published roots from ledger
    ledger = _load_json(state_dir / "rpinho_sci_published_ledger.json", {})
    tweets = ledger.get("tweets", []) if isinstance(ledger, dict) else []
    roots = [t for t in tweets if isinstance(t, dict) and not t.get("is_reply") and not str(t.get("text", "")).lstrip().startswith("@")]
    roots.sort(key=lambda t: str(t.get("created_at", "")), reverse=True)
    if roots:
        latest = roots[0]
        lines.append(f"- **Latest Published Root:** `{latest.get('id')}` at `{latest.get('created_at', 'unknown')}`")

    lines.append(AUTO_END)
    return "\n".join(lines)


def _build_auto_index_block(state_dir: Path) -> tuple[str, dict]:
    now_str = dt.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
    lines = [
        AUTO_INDEX_START,
        f"## Auto-Synced Live Catalog (`{now_str}`)",
    ]
    fp: dict = {}

    bl_path = state_dir / "publish_backlog.json"
    bl = _load_json(bl_path, {"items": []})
    items = bl.get("items", []) if isinstance(bl, dict) else []
    if items and _br is not None:
        _br.enrich_scores(bl)

    pub_n = sum(1 for it in items if str(it.get("status", "")).upper() == "PUBLISHED")
    unpub = [it for it in items if str(it.get("status", "")).upper() != "PUBLISHED"]
    ready = [it for it in items if _br is not None and _br._is_ready_candidate(it)]
    ideas = _load_json(state_dir / "ideas_backlog.json", {"items": []})
    ideas_items = ideas.get("items", []) if isinstance(ideas, dict) else []
    ideas_active = sum(
        1 for it in ideas_items
        if isinstance(it, dict) and str(it.get("status", "UNSTARTED")).upper() not in {"DONE", "PUBLISHED", "RETIRED", "ARCHIVED", "COMPLETED"}
    )
    state_files = sorted(p.name for p in state_dir.iterdir() if p.is_file() and not p.name.startswith("."))

    lines.append(
        f"- **Counts:** `{len(items)}` total backlog studies (`{len(unpub)}` unpublished, `{len(ready)}` ready, `{pub_n}` published) | "
        f"`{ideas_active}` active ideas | `{len(state_files)}` state files in `{state_dir}`"
    )
    lines.append("- **State Files:** " + ", ".join(f"`{f}`" for f in state_files))

    # Top active/ready/scheduled studies table (guaranteed no newly landed study is ever missing from index.md)
    slot = bl.get("scheduled_slot") if isinstance(bl, dict) and isinstance(bl.get("scheduled_slot"), dict) else {}
    sched_id = slot.get("id")
    featured = [
        it for it in unpub
        if it.get("id") == sched_id
        or str(it.get("status", "")).upper() in {"READY", "READY_TO_LAUNCH", "READY_TO_PUBLISH", "CARDS_READY", "SCHEDULED"}
    ]
    if _br is not None:
        featured.sort(key=_br.sort_key_for_channel("x"))
    if featured:
        lines.append("")
        lines.append("| Rank | ID | Status | X | TAM | Hub | Zenodo DOI |")
        lines.append("|---:|---|---|---:|---:|---|---|")
        for it in featured[:25]:
            st = "SCHEDULED" if it.get("id") == sched_id else str(it.get("status", ""))
            lines.append(
                f"| {it.get('backlog_rank', '-')} | `{it.get('id')}` | `{st}` | "
                f"{float(it.get('x_score') or 0):.1f} | {it.get('tam', '-')} | "
                f"`{it.get('hub_repo') or it.get('repo') or ''}` | `{it.get('zenodo_doi') or ''}` |"
            )

    lines.append(AUTO_INDEX_END)

    # Snapshot fingerprint for idempotent automatic log.md diff entries
    pre = _br.check_preemption(bl) if (_br is not None and items) else {}
    vel = _load_json(VELOCITY_PATH, {})
    stamps = sorted(float(x) for x in vel.get("external_reply_timestamps", [])) if isinstance(vel, dict) else []
    recent_24h = sum(1 for s in stamps if time.time() - s < 86400.0)
    ledger = _load_json(state_dir / "rpinho_sci_published_ledger.json", {})
    tweets = ledger.get("tweets", []) if isinstance(ledger, dict) else []
    roots = [t for t in tweets if isinstance(t, dict) and not t.get("is_reply") and not str(t.get("text", "")).lstrip().startswith("@")]
    roots.sort(key=lambda t: str(t.get("created_at", "")), reverse=True)
    fp = {
        "backlog_total": len(items),
        "published_count": pub_n,
        "ready_count": len(ready),
        "scheduled_id": sched_id,
        "preempt_id": (pre.get("top_challenger") or {}).get("id") if pre.get("should_flip") else None,
        "latest_root_id": roots[0].get("id") if roots else None,
        "reply_24h": recent_24h,
    }
    return "\n".join(lines), fp


def _auto_append_log_if_changed(state_dir: Path, fp: dict) -> bool:
    snap_path = state_dir / ".rstate_last_sync.json"
    prev = _load_json(snap_path, {})
    diffs = []
    for k in ("backlog_total", "published_count", "ready_count", "scheduled_id", "preempt_id", "latest_root_id", "reply_24h"):
        if prev.get(k) != fp.get(k):
            diffs.append(f"{k}:{prev.get(k)}->{fp.get(k)}")
    if not diffs:
        return False
    snap_path.write_text(json.dumps(fp, indent=2) + "\n", encoding="utf-8")
    _, _, log_md = _paths(state_dir)
    today = time.strftime("%Y-%m-%d")
    hhmm = time.strftime("%H:%M")
    line = f"- **{hhmm}** — rstate-sync: " + ", ".join(diffs) + "\n"
    text = log_md.read_text(encoding="utf-8") if log_md.exists() else "# Chronological Log (`log.md`)\n"
    header = f"## {today}\n"
    if header not in text:
        text = text.rstrip() + f"\n\n{header}{line}"
    else:
        text = text.rstrip() + f"\n{line}"
    log_md.write_text(text, encoding="utf-8")
    return True


def cmd_sync(_args, state_dir: Path) -> int:
    index_md, state_md, _ = _paths(state_dir)
    if not state_md.exists():
        print(f"Missing {state_md}; run `rstate.py init` first.", file=sys.stderr)
        return 1
    now_str = dt.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")

    # 1. Auto-sync state.md
    text = state_md.read_text(encoding="utf-8")
    text = re.sub(r"^Updated:\s*`[^`]+`", f"Updated: `{now_str}`", text, count=1, flags=re.M)
    block = _build_auto_sync_block(state_dir)
    if AUTO_START in text and AUTO_END in text:
        text = re.sub(f"{re.escape(AUTO_START)}.*?{re.escape(AUTO_END)}", block, text, flags=re.S)
    else:
        text = text.rstrip() + "\n\n" + block + "\n"
    state_md.write_text(text, encoding="utf-8")

    # 2. Auto-sync index.md
    idx_block, fp = _build_auto_index_block(state_dir)
    if index_md.exists():
        idx_text = index_md.read_text(encoding="utf-8")
        idx_text = re.sub(r"^Updated:\s*`[^`]+`", f"Updated: `{now_str}`", idx_text, count=1, flags=re.M)
        if AUTO_INDEX_START in idx_text and AUTO_INDEX_END in idx_text:
            idx_text = re.sub(f"{re.escape(AUTO_INDEX_START)}.*?{re.escape(AUTO_INDEX_END)}", idx_block, idx_text, flags=re.S)
        else:
            idx_text = idx_text.rstrip() + "\n\n" + idx_block + "\n"
        index_md.write_text(idx_text, encoding="utf-8")

    # 3. Auto-append diff to log.md when state/index/backlog/velocity changed
    logged = _auto_append_log_if_changed(state_dir, fp)

    rc = 0
    if _slint is not None:
        problems = _slint.check(text.splitlines())
        if problems:
            print(f"rstate sync: updated index.md+state.md (log_appended={logged}), WARNING: {len(problems)} lint issue(s):", file=sys.stderr)
            for n, was, now, head in problems:
                print(f"  state.md:{n}: '{was}' -> {now}: {head}", file=sys.stderr)
            rc = 1
        else:
            print(f"rstate sync: PASS (index.md + state.md synced, log_appended={logged}, state_lint=PASS)")
    else:
        print(f"rstate sync: updated index.md + state.md (log_appended={logged})")
    return rc


def cmd_lint(_args, state_dir: Path) -> int:
    _, state_md, _ = _paths(state_dir)
    if _slint is None:
        print("state_lint module not available", file=sys.stderr)
        return 1
    problems = _slint.check(state_md.read_text(encoding="utf-8").splitlines())
    for n, was, now, head in problems:
        print(f"state.md:{n}: '{was}' -> {now}: {head}")
    if problems:
        print(f"rstate lint: FAIL ({len(problems)} stale item(s))")
        return 1
    print(f"rstate lint: PASS ({state_md})")
    return 0


def cmd_context(_args, state_dir: Path) -> int:
    index_md, state_md, _ = _paths(state_dir)
    out = [f"PROJECT STATE SNAPSHOT ({state_dir}) — auto-injected at SessionStart."]
    out.append("Before claiming any file/dataset/status is missing, check state.md and index.md.")
    if state_md.exists():
        out.append("\n--- state.md ---")
        out.append(state_md.read_text(encoding="utf-8")[:3200])
    if index_md.exists():
        out.append("\n--- index.md (headings & paths) ---")
        idx_lines = [l for l in index_md.read_text(encoding="utf-8").splitlines() if l.startswith(("#", "- ", "| "))]
        out.append("\n".join(idx_lines[:45]))
    print("\n".join(out))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Per-project stateful ledger CLI (index.md / state.md / log.md)")
    ap.add_argument("--dir", type=Path, default=DEFAULT_STATE_DIR, help="State directory (or set RSTATE_DIR)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_init = sub.add_parser("init", help="Initialize index.md, state.md, log.md in a project state dir")
    p_init.add_argument("--name", help="Project/workspace display name")
    sub.add_parser("show", help="Print live state.md")
    sub.add_parser("sync", help="Auto-sync live telemetry into state.md and run state_lint")
    sub.add_parser("lint", help="Lint state.md for stale/contradicted items")
    sub.add_parser("context", help="Emit compact SessionStart context payload")
    p_log = sub.add_parser("log", help="Append a timestamped entry to log.md")
    p_log.add_argument("message", help="Log line text")
    p_search = sub.add_parser("search", help="Search index.md, state.md, and log.md")
    p_search.add_argument("query", help="Case-insensitive substring")
    args = ap.parse_args()
    if args.cmd == "init":
        return cmd_init(args, args.dir)
    if args.cmd == "show":
        return cmd_show(args, args.dir)
    if args.cmd == "sync":
        return cmd_sync(args, args.dir)
    if args.cmd == "lint":
        return cmd_lint(args, args.dir)
    if args.cmd == "context":
        return cmd_context(args, args.dir)
    if args.cmd == "log":
        return cmd_log(args, args.dir)
    if args.cmd == "search":
        return cmd_search(args, args.dir)
    return 2


if __name__ == "__main__":
    sys.exit(main())
