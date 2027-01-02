#!/usr/bin/env python3
"""Safe $0 Codex consumer for ~/.local/state/triage-runner/pilot_queue.json.

Bridges the gap between `tools/triage_runner.py` (which populates pilot_queue.json)
and autonomous execution:
  - Reads `~/.local/state/triage-runner/pilot_queue.json`
  - Skips any pilot already claimed/completed in `~/.local/state/triage-runner/pilot_runs.json`
  - In default `--dry-run` mode: prints the exact `$0` `codex exec` command and
    workspace scaffold it would launch without touching disk or running Codex.
  - With `--execute`: creates an isolated pilot workspace under
    `<work-dir>/<pilot_id>`, writes `PILOT_BRIEF.md`, runs a bounded `$0`
    `codex exec` (with `-s workspace-write -c sandbox_workspace_write.network_access=true`),
    and records the run receipt in `pilot_runs.json`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(os.environ.get("RSTACK_ROOT", TOOLS_DIR.parent))
DEFAULT_BACKLOG_PATH = REPO_ROOT / "state" / "publish_backlog.json"
DEFAULT_STATE_DIR = Path(
    os.environ.get("TRIAGE_STATE_DIR", Path.home() / ".local" / "state" / "triage-runner")
)
DEFAULT_WORK_DIR = Path(
    os.environ.get("PILOT_WORK_DIR", Path.home() / "dev" / "open-science" / "pilots")
)
DEFAULT_CODEX_MODEL = os.environ.get("PILOT_CODEX_MODEL", "gpt-6.3-astra")


def _iso_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9._-]+", "-", text.lower()).strip("-") or "pilot"


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _save_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=str(path.parent), delete=False
    ) as tmp:
        json.dump(payload, tmp, indent=2, ensure_ascii=False)
        tmp.write("\n")
        tmp_name = tmp.name
    os.replace(tmp_name, path)


def parse_pilot_verdict(result_md_path: Path) -> str:
    """Return 'GO', 'NO-GO', or 'UNKNOWN' from PILOT_RESULT.md."""
    if not result_md_path.is_file():
        return "UNKNOWN"
    try:
        text = result_md_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "UNKNOWN"
    if re.search(r"\bNO[\s-]?GO\b", text, re.I):
        return "NO-GO"
    if re.search(r"\b(?:verdict|decision|status)\s*[:\-]\s*\*?\*?GO\b|\bGO\b", text):
        return "GO"
    return "UNKNOWN"


def register_pilot_to_backlog(
    pilot: Dict[str, Any],
    work_dir: Path,
    backlog_path: Path = DEFAULT_BACKLOG_PATH,
) -> bool:
    """Register a completed GO pilot into state/publish_backlog.json so it enters the Offline Algorithm."""
    if not backlog_path.is_file():
        return False
    try:
        if str(TOOLS_DIR) not in sys.path:
            sys.path.insert(0, str(TOOLS_DIR))
        import backlog_ranker  # type: ignore

        data = _load_json(backlog_path, {})
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            return False
        pid = _slug(str(pilot.get("id") or pilot.get("title") or "pilot"))
        new_item = {
            "id": f"pilot-{pid}" if not pid.startswith("pilot-") else pid,
            "title": str(pilot.get("title") or pid),
            "status": "PILOT_GO",
            "ready_to_publish": "NO",
            "hub_repo": str(pilot.get("hub_repo") or "rpinho/science"),
            "source": "pilot_runner",
            "whats_missing": f"Full cross-lab referee + packaging (pilot GO at {work_dir / 'PILOT_RESULT.md'})",
            "pilot_work_dir": str(work_dir),
            "updated_at": _iso_now(),
        }
        backlog_ranker.register_or_update_item(data, new_item)
        _save_json(backlog_path, data)
        return True
    except Exception:
        return False


def build_codex_prompt(pilot: Dict[str, Any]) -> str:
    title = str(pilot.get("title") or pilot.get("id") or "Pilot")
    hook = str(pilot.get("hook") or "")
    hub = str(pilot.get("hub_repo") or "TBD")
    urls = pilot.get("urls") or []
    url_block = "\n".join(f"- {u}" for u in urls[:5]) if urls else "- (none provided)"
    return (
        f"You are running a bounded 15-minute empirical pilot for: {title}\n"
        f"Pilot ID: {pilot.get('id')}\n"
        f"Target Hub: {hub}\n"
        f"Hypothesis / Hook: {hook}\n"
        f"Source URLs:\n{url_block}\n\n"
        "Deliverables in the current working directory:\n"
        "1. Verify primary open-data availability (download a small public sample if accessible).\n"
        "2. Write a minimal deterministic verifier script (`pilot_check.py`) with 1 clear KPI.\n"
        "3. Write `PILOT_RESULT.md` stating GO / NO-GO, exact dataset URL/checksum, and next step.\n"
        "Do NOT publish, push, or send any external messages."
    )


def build_codex_cmd(work_dir: Path, prompt: str, model: str) -> List[str]:
    codex_bin = shutil.which("codex") or "codex"
    return [
        codex_bin,
        "exec",
        "-m",
        model,
        "-s",
        "workspace-write",
        "-c",
        "sandbox_workspace_write.network_access=true",
        "-c",
        'model_reasoning_effort="high"',
        "-C",
        str(work_dir),
        prompt,
    ]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
    parser.add_argument("--work-dir", type=Path, default=DEFAULT_WORK_DIR)
    parser.add_argument("--backlog-path", type=Path, default=DEFAULT_BACKLOG_PATH)
    parser.add_argument("--model", default=DEFAULT_CODEX_MODEL)
    parser.add_argument("--max-pilots", type=int, default=1, help="Max unclaimed pilots to process per run")
    parser.add_argument("--timeout", type=int, default=900, help="Per-pilot timeout seconds (default: 900)")
    parser.add_argument("--execute", action="store_true", help="Actually launch $0 codex exec (default is --dry-run)")
    parser.add_argument("--dry-run", action="store_true", help="Preview without executing (default when --execute omitted)")
    args = parser.parse_args(argv)

    dry_run = (not args.execute) or args.dry_run
    state_dir = args.state_dir.expanduser()
    queue_path = state_dir / "pilot_queue.json"
    runs_path = state_dir / "pilot_runs.json"

    queue = _load_json(queue_path, {})
    pilots = queue.get("pilots") if isinstance(queue, dict) else None
    if not isinstance(pilots, list) or not pilots:
        print(f"pilot_runner: no pilots in {queue_path}")
        return 0

    runs = _load_json(runs_path, {"schema_version": 1, "runs": {}})
    claimed = runs.get("runs") if isinstance(runs, dict) else {}
    if not isinstance(claimed, dict):
        claimed = {}

    pending = [p for p in pilots if isinstance(p, dict) and str(p.get("id") or "") not in claimed]
    if not pending:
        print(f"pilot_runner: all {len(pilots)} queued pilots already claimed in {runs_path}")
        return 0

    selected = pending[: max(1, args.max_pilots)]
    for pilot in selected:
        pid = str(pilot.get("id") or _slug(str(pilot.get("title") or "pilot")))
        pdir = args.work_dir.expanduser() / _slug(pid)
        prompt = build_codex_prompt(pilot)
        cmd = build_codex_cmd(pdir, prompt, args.model)

        if dry_run:
            print(f"[DRY-RUN] pilot={pid} comp={pilot.get('composite_score')} dir={pdir}")
            print("  cmd:", " ".join(shlex.quote(x) for x in cmd[:-1]), "<prompt>")
            continue

        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "PILOT_BRIEF.md").write_text(prompt + "\n", encoding="utf-8")
        started = _iso_now()
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=args.timeout)
            rc = proc.returncode
            (pdir / "codex.stdout.log").write_text(proc.stdout, encoding="utf-8")
            (pdir / "codex.stderr.log").write_text(proc.stderr, encoding="utf-8")
        except subprocess.TimeoutExpired:
            rc = 124
        verdict = parse_pilot_verdict(pdir / "PILOT_RESULT.md") if rc == 0 else "ERROR"
        registered = False
        if rc == 0 and verdict == "GO":
            registered = register_pilot_to_backlog(pilot, pdir, backlog_path=args.backlog_path)
        claimed[pid] = {
            "id": pid,
            "title": pilot.get("title"),
            "started_at": started,
            "finished_at": _iso_now(),
            "work_dir": str(pdir),
            "model": args.model,
            "returncode": rc,
            "verdict": verdict,
            "registered_to_backlog": registered,
        }
        _save_json(runs_path, {"schema_version": 1, "updated_at": _iso_now(), "runs": claimed})
        print(f"[EXECUTED] pilot={pid} rc={rc} verdict={verdict} registered={registered} dir={pdir}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
