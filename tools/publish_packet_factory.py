#!/usr/bin/env python3
"""0-LLM deterministic Publish Packet Factory (keeps Top-3 Offline Algorithm items ready to publish).

Consumes the highest-priority pending item from state/publish_packet_queue.json (populated
automatically by tools/offline_algorithm_daemon.py whenever any Top-3 item on X, IG Reels,
or TikTok has ready_to_publish != YES and is not under social_hold).

Runs at most 1 bounded $0 Codex packaging job at a time under an fcntl exclusive lock,
enforcing multi_lab_referee_gate + video_pace_gate + editorial_lint + egress-gate, and
NEVER publishes externally.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import NamedTemporaryFile

TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parent
DEFAULT_STATE_DIR = REPO_ROOT / "state"
DEFAULT_QUEUE_PATH = DEFAULT_STATE_DIR / "publish_packet_queue.json"
DEFAULT_BACKLOG_PATH = DEFAULT_STATE_DIR / "publish_backlog.json"
DEFAULT_RUNTIME_DIR = Path.home() / ".local" / "state" / "publish-packet-factory"
DEFAULT_LOCK_PATH = DEFAULT_RUNTIME_DIR / "publish_packet_factory.lock"
DEFAULT_TIMEOUT_S = 1200
MAX_ATTEMPTS = 3

REQUIRED_GATES = (
    "tools/multi_lab_referee_gate.py",
    "tools/video_pace_gate.py",
    "tools/editorial_lint.py",
    "egress-gate",
)


def _atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as tmp:
        json.dump(payload, tmp, indent=2, ensure_ascii=False, allow_nan=False)
        tmp.write("\n")
        tmp_name = tmp.name
    Path(tmp_name).replace(path)


def _load_json(path: Path, default: dict) -> dict:
    if not path.exists():
        return dict(default)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else dict(default)
    except (OSError, ValueError):
        return dict(default)


def _is_social_hold(item: dict) -> bool:
    if item.get("social_hold") is True:
        return True
    status = str(item.get("status") or "").strip().upper()
    if status in {"SOCIAL_EMBARGO", "PRIVATE_HOLD", "PRIVATE_HOLD_ASSETS_READY", "BLOCKED_GATE_FAIL", "BLOCKED_GATE_ERROR"}:
        return True
    if "EMBARGO" in status or "PRIVATE" in status:
        return True
    repo = str(item.get("repo") or item.get("hub_repo") or "").lower()
    return "private" in repo or "ricardo-bench" in repo


def select_next_pending(queue_doc: dict, backlog_index: dict[str, dict], now_iso: str) -> tuple[dict | None, bool]:
    """Return the highest-priority pending item, pruning items already ready/published/held."""
    changed = False
    candidates: list[dict] = []
    for row in queue_doc.get("items", []):
        if str(row.get("status") or "").lower() != "pending":
            continue
        iid = str(row.get("id") or "")
        bl = backlog_index.get(iid)
        if bl is not None:
            b_status = str(bl.get("status") or "").upper()
            if b_status == "PUBLISHED":
                row["status"] = "skipped_published"
                row["finished_at_utc"] = now_iso
                changed = True
                continue
            if str(bl.get("ready_to_publish") or "").upper() == "YES":
                row["status"] = "completed"
                row["finished_at_utc"] = now_iso
                row["note"] = "already_ready_to_publish"
                changed = True
                continue
            if _is_social_hold(bl):
                row["status"] = "skipped_social_hold"
                row["finished_at_utc"] = now_iso
                changed = True
                continue
        if int(row.get("attempts") or 0) >= MAX_ATTEMPTS:
            row["status"] = "blocked"
            row["finished_at_utc"] = now_iso
            row["note"] = f"max_attempts_reached ({MAX_ATTEMPTS})"
            changed = True
            continue
        candidates.append(row)

    if not candidates:
        return None, changed

    candidates.sort(
        key=lambda r: (
            int(r.get("priority_rank") or 99),
            -float(r.get("score") or 0.0),
            str(r.get("enqueued_at_utc") or ""),
            str(r.get("id") or ""),
        )
    )
    return candidates[0], changed


def build_packaging_prompt(item: dict) -> str:
    """Build a bounded, gate-enforced local packaging prompt for $0 Codex."""
    missing = ", ".join(item.get("missing_artifacts") or ["final_packaging_check"])
    platforms = ", ".join(item.get("platforms") or [item.get("platform") or "x"])
    author_wait = "author_reply_wait" in (item.get("missing_artifacts") or [])
    ready_clause = (
        "Because this item is AWAITING_AUTHOR_REPLY, prepare all local packaging artifacts "
        "(video, hero_png, x_draft) and leave ready_to_publish='NO' until the author window clears."
        if author_wait
        else "After every required gate passes with 0 errors, update state/publish_backlog.json "
             "with ready_to_publish='YES' and the verified asset paths."
    )
    return (
        f"Package publish-ready local artifacts for backlog item '{item.get('id')}' "
        f"({item.get('title', '')}).\n"
        f"- Priority rank: #{item.get('priority_rank', 1)} on {platforms} (score={item.get('score', 0)})\n"
        f"- Repo / Hub: {item.get('repo') or item.get('hub_repo') or 'unknown'}\n"
        f"- Zenodo DOI: {item.get('zenodo_doi') or 'PENDING'}\n"
        f"- Missing artifacts: {missing}\n"
        f"- Backlog note: {item.get('whats_missing') or 'none'}\n\n"
        "Strict requirements:\n"
        "1. Work locally only. NEVER post to X, NEVER upload to Zernio, NEVER send emails, "
        "and NEVER create a new GitHub repo.\n"
        "2. Build/verify the missing local artifacts (2x Retina pal256 hero PNG, narrated Charon "
        "video if missing, X thread draft with zero em dashes).\n"
        "3. Enforce and record PASS for all required gates:\n"
        "   - tools/multi_lab_referee_gate.py\n"
        "   - tools/video_pace_gate.py (when video is present/built)\n"
        "   - tools/editorial_lint.py\n"
        "   - egress-gate (0 PII / 0 secrets)\n"
        f"4. {ready_clause}\n"
    )


def build_codex_command(prompt: str, codex_bin: str = "codex") -> list[str]:
    """Return the bounded $0 Codex workspace-write CLI invocation."""
    return [
        codex_bin,
        "exec",
        "-s",
        "workspace-write",
        "-c",
        "sandbox_workspace_write.network_access=true",
        "-c",
        'model_reasoning_effort="high"',
        prompt,
    ]


def _default_runner(cmd: list[str], cwd: Path, timeout_s: int, log_path: Path) -> int:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8") as fh:
        fh.write(f"$ {' '.join(cmd[:6])} <prompt len={len(cmd[-1])}>\n\n")
        fh.flush()
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(cwd),
                stdout=fh,
                stderr=subprocess.STDOUT,
                timeout=timeout_s,
                check=False,
            )
            return int(proc.returncode)
        except subprocess.TimeoutExpired:
            fh.write(f"\n[TIMEOUT] exceeded {timeout_s}s\n")
            return 124
        except OSError as exc:
            fh.write(f"\n[OSERROR] {exc}\n")
            return 127


def run_once(
    *,
    queue_path: Path = DEFAULT_QUEUE_PATH,
    backlog_path: Path = DEFAULT_BACKLOG_PATH,
    lock_path: Path = DEFAULT_LOCK_PATH,
    log_dir: Path | None = None,
    dry_run: bool = False,
    timeout_s: int = DEFAULT_TIMEOUT_S,
    runner=None,
    codex_bin: str | None = None,
    now: datetime | None = None,
) -> dict:
    """Acquire non-blocking fcntl lock and process at most 1 pending publish-packet job."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    now_iso = now.isoformat(timespec="seconds").replace("+00:00", "Z")
    lock_path.parent.mkdir(parents=True, exist_ok=True)

    lock_fh = lock_path.open("a+", encoding="utf-8")
    try:
        try:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {
                "status": "locked",
                "updated_at_utc": now_iso,
                "message": "Another publish_packet_factory instance holds the lock.",
            }

        queue_doc = _load_json(queue_path, {"schema_version": 1, "updated_at_utc": now_iso, "items": []})
        backlog_doc = _load_json(backlog_path, {"items": []})
        backlog_index = {
            str(it.get("id") or ""): it
            for it in backlog_doc.get("items", [])
            if isinstance(it, dict) and it.get("id")
        }

        target, pruned = select_next_pending(queue_doc, backlog_index, now_iso)
        if target is None:
            if pruned:
                queue_doc["updated_at_utc"] = now_iso
                _atomic_write_json(queue_path, queue_doc)
            return {
                "status": "idle",
                "updated_at_utc": now_iso,
                "pruned": pruned,
                "message": "No pending Top-3 publish packets in queue.",
            }

        prompt = build_packaging_prompt(target)
        resolved_codex = codex_bin or shutil.which("codex") or "codex"
        cmd = build_codex_command(prompt, codex_bin=resolved_codex)

        if dry_run:
            if pruned:
                queue_doc["updated_at_utc"] = now_iso
                _atomic_write_json(queue_path, queue_doc)
            return {
                "status": "dry_run",
                "updated_at_utc": now_iso,
                "item_id": target["id"],
                "priority_rank": target.get("priority_rank"),
                "platform": target.get("platform"),
                "missing_artifacts": target.get("missing_artifacts", []),
                "required_gates": list(REQUIRED_GATES),
                "command": cmd[:-1] + ["<prompt>"],
            }

        target["status"] = "in_progress"
        target["attempts"] = int(target.get("attempts") or 0) + 1
        target["started_at_utc"] = now_iso
        target["required_gates"] = list(REQUIRED_GATES)
        queue_doc["updated_at_utc"] = now_iso
        _atomic_write_json(queue_path, queue_doc)

        jobs_dir = log_dir if log_dir is not None else (lock_path.parent / "jobs")
        stamp = now.strftime("%Y%m%dT%H%M%SZ")
        safe_id = "".join(c if (c.isalnum() or c in "-_") else "_" for c in str(target["id"]))
        log_path = jobs_dir / f"{safe_id}_{stamp}.log"

        exec_fn = runner if runner is not None else _default_runner
        rc = int(exec_fn(cmd, REPO_ROOT, timeout_s, log_path))

        fin_iso = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        target["exit_code"] = rc
        target["finished_at_utc"] = fin_iso
        target["log_path"] = str(log_path)
        if rc == 0:
            target["status"] = "completed"
        elif int(target["attempts"]) >= MAX_ATTEMPTS:
            target["status"] = "blocked"
        else:
            target["status"] = "failed"
        queue_doc["updated_at_utc"] = fin_iso
        _atomic_write_json(queue_path, queue_doc)

        return {
            "status": target["status"],
            "updated_at_utc": fin_iso,
            "item_id": target["id"],
            "exit_code": rc,
            "attempts": target["attempts"],
            "log_path": str(log_path),
            "required_gates": list(REQUIRED_GATES),
        }
    finally:
        try:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        lock_fh.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--once", action="store_true", help="Consume at most 1 pending item and exit (default)")
    ap.add_argument("--dry-run", action="store_true", help="Select top pending item without running Codex")
    ap.add_argument("--queue-path", type=Path, default=DEFAULT_QUEUE_PATH)
    ap.add_argument("--backlog-path", type=Path, default=DEFAULT_BACKLOG_PATH)
    ap.add_argument("--lock-path", type=Path, default=DEFAULT_LOCK_PATH)
    ap.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_S)
    ap.add_argument("--json", action="store_true", help="Print JSON result")
    args = ap.parse_args(argv)

    result = run_once(
        queue_path=args.queue_path,
        backlog_path=args.backlog_path,
        lock_path=args.lock_path,
        dry_run=args.dry_run,
        timeout_s=args.timeout,
    )
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"[publish-packet-factory] status={result['status']} item={result.get('item_id', 'none')}")
    return 0 if result["status"] in {"idle", "locked", "dry_run", "completed"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
