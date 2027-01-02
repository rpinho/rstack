#!/usr/bin/env python3
"""24/7 Autonomous Moonshot Factory Dispatcher.

Deterministic 0-LLM Python launchd worker that picks the next pending 3-lab
refereed Moonshot from `state/moonshots/MOONSHOTS.json`, runs a bounded $0
Codex (`gpt-6.3-astra`) or Gemini (`Gemini Neon (High)`) primary-data
investigation with strict timeouts, atomically updates status and telemetry,
and enqueues verified positive discoveries into `tools/publish_queue.py`.

Strictly read / investigate / log / enqueue only: never posts to X or sends
emails autonomously. Python 3 stdlib only.
"""

from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(os.environ.get("RSTACK_ROOT", TOOLS_DIR.parent))
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from publish_queue import enqueue_verified_artifact  # noqa: E402

DEFAULT_REGISTRY = Path(
    os.environ.get(
        "MOONSHOTS_REGISTRY",
        REPO_ROOT / "state" / "moonshots" / "MOONSHOTS.json",
    )
)
DEFAULT_BACKLOG = Path(
    os.environ.get(
        "PUBLISH_BACKLOG_PATH",
        REPO_ROOT / "state" / "publish_backlog.json",
    )
)
FACTORY_STATE_DIR = Path(
    os.environ.get(
        "MOONSHOT_FACTORY_STATE_DIR",
        Path.home() / ".local" / "state" / "moonshot-factory",
    )
)
LOCK_FILE = FACTORY_STATE_DIR / "factory.lock"
RUNS_DIR = FACTORY_STATE_DIR / "runs"
TELEMETRY_LOG = FACTORY_STATE_DIR / "telemetry.jsonl"
PREFLIGHT_TOOL = TOOLS_DIR / "codex-net-preflight"

DEFAULT_CODEX_MODEL = "gpt-6.3-astra"
DEFAULT_GEMINI_MODEL = "Gemini Neon (High)"
DEFAULT_TIMEOUT_SECONDS = 900
COOLDOWN_SECONDS = 12 * 3600

ELIGIBLE_STATUSES = {"pending", "queued", "needs_followup", "revised"}


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_registry(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Moonshots registry not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("moonshots"), list):
        raise ValueError(f"Invalid Moonshots registry schema: {path}")
    return data


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".moonshots-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _parse_iso(ts: str | None) -> float:
    if not ts:
        return 0.0
    try:
        return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def select_next_moonshot(
    registry: dict[str, Any],
    *,
    moonshot_id: str | None = None,
    now_ts: float | None = None,
    cooldown_seconds: int = COOLDOWN_SECONDS,
) -> dict[str, Any] | None:
    now = time.time() if now_ts is None else now_ts
    items: list[dict[str, Any]] = registry.get("moonshots", [])

    if moonshot_id:
        for item in items:
            if item.get("id") == moonshot_id:
                return item
        return None

    candidates: list[tuple[tuple[int, int, float, int], dict[str, Any]]] = []
    for idx, item in enumerate(items):
        status = str(item.get("status", "pending")).lower()
        if status not in ELIGIBLE_STATUSES:
            continue
        last_run = _parse_iso(item.get("last_run_at"))
        if last_run and (now - last_run) < cooldown_seconds:
            continue
        votes = int(item.get("referee_votes", 0))
        unanimous = 1 if item.get("unanimous") else 0
        score = float(item.get("composite_score", 0.0))
        # Higher votes, unanimous, composite_score first; earlier index breaks ties.
        candidates.append(((votes, unanimous, score, -idx), item))

    if not candidates:
        return None
    candidates.sort(key=lambda pair: pair[0], reverse=True)
    return candidates[0][1]


def build_investigation_prompt(moonshot: dict[str, Any], work_dir: Path) -> str:
    raw_dir = work_dir / "raw_sources"
    return f"""You are running a bounded, primary-data scientific investigation for the autonomous Moonshot Factory.

MOONSHOT ID: {moonshot['id']}
FIELD: {moonshot.get('field', 'science')}
HUB REPO: {moonshot.get('hub_repo', 'rpinho/science')}
TITLE: {moonshot['title']}
BREAKTHROUGH CLAIM: {moonshot['breakthrough_claim']}
PRIMARY PUBLIC DATA: {moonshot['primary_public_data']}
FALSIFICATION TEST: {moonshot['falsification_test']}
NOVELTY VS PRIOR ART: {moonshot.get('novelty_vs_prior_art', '')}
BLUE-TEAM FIXES / CAVEATS: {json.dumps(moonshot.get('blue_team_fixes', []))}

WORKSPACE: {work_dir}
RAW DATA DIR: {raw_dir}

HARD RULES:
1. Download REAL primary public data into `{raw_dir}` (never fabricate numbers or substitute web summaries).
2. Run a bounded pilot script (<= 10 minutes total, per-request curl/HTTP timeout <= 30s) executing the falsification test or synthetic injection-recovery check.
3. Save a crisp report to `{work_dir}/REPORT.md` and structured metrics to `{work_dir}/result.json`.
4. NEVER post externally, push git repos, or send emails.
5. Return ONLY a raw JSON object as your final response with exact keys:
{{
  "outcome": "verified_positive" | "clean_null" | "blocked_data" | "needs_followup",
  "summary": "<2-3 concrete sentences with exact numbers>",
  "primary_data_downloaded": true | false,
  "falsification_passed": true | false,
  "artifact_path": "{work_dir}/REPORT.md",
  "post1_draft": "<concise <=260-char plain-English finding if verified_positive, else empty string>",
  "next_angle": "<concrete next step>"
}}
"""


def extract_json_payload(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{[\s\S]*\}", cleaned)
    if match:
        parsed = json.loads(match.group(0))
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("No valid JSON object in investigation output")


def run_preflight() -> tuple[bool, str]:
    if not PREFLIGHT_TOOL.exists():
        return True, "preflight_not_present"
    try:
        proc = subprocess.run(
            [str(PREFLIGHT_TOOL)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        combined = (proc.stdout + "\n" + proc.stderr).strip()
        if proc.returncode != 0 or "CODEX_SANDBOX_NETWORK_DISABLED" in combined:
            return False, combined or f"preflight_exit_{proc.returncode}"
        return True, "ok"
    except Exception as exc:
        return False, f"preflight_error: {exc}"


def invoke_worker(
    provider: str,
    prompt: str,
    work_dir: Path,
    *,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> tuple[str, dict[str, Any]]:
    chosen = provider
    if chosen == "auto":
        chosen = "codex" if shutil.which("codex") else "gemini"

    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / "raw_sources").mkdir(parents=True, exist_ok=True)

    if chosen == "codex":
        ok, detail = run_preflight()
        if not ok:
            raise RuntimeError(f"CODEX_SANDBOX_NETWORK_DISABLED: {detail}")
        out_msg = work_dir / "codex_last_message.txt"
        cmd = [
            "codex", "exec",
            "--skip-git-repo-check",
            "-s", "workspace-write",
            "-c", "sandbox_workspace_write.network_access=true",
            "-m", DEFAULT_CODEX_MODEL,
            "-c", 'model_reasoning_effort="high"',
            "-C", str(work_dir),
            "-o", str(out_msg),
            "-",
        ]
        proc = subprocess.run(
            cmd,
            input=prompt,
            text=True,
            capture_output=True,
            timeout=timeout,
        )
        (work_dir / "worker.stderr.log").write_text(proc.stderr, encoding="utf-8")
        if proc.returncode != 0 or not out_msg.is_file():
            raise RuntimeError(f"codex exec failed (rc={proc.returncode}): {proc.stderr[:300]}")
        raw = out_msg.read_text(encoding="utf-8")
        return f"codex:{DEFAULT_CODEX_MODEL}", extract_json_payload(raw)

    if chosen == "gemini":
        cmd = [
            "agy",
            "--model", DEFAULT_GEMINI_MODEL,
            "--disable-slash-commands",
            "--output-format", "json",
            f"-p={prompt}",
        ]
        proc = subprocess.run(
            cmd,
            text=True,
            capture_output=True,
            timeout=timeout,
            cwd=str(work_dir),
        )
        (work_dir / "worker.stderr.log").write_text(proc.stderr, encoding="utf-8")
        if proc.returncode != 0:
            raise RuntimeError(f"agy failed (rc={proc.returncode}): {proc.stderr[:300]}")
        outer = json.loads(proc.stdout)
        return f"agy:{DEFAULT_GEMINI_MODEL}", extract_json_payload(outer.get("response", ""))

    raise ValueError(f"Unsupported provider: {chosen}")


def register_moonshot_to_backlog(
    moonshot: dict[str, Any],
    result: dict[str, Any],
    work_dir: Path,
    backlog_path: Path = DEFAULT_BACKLOG,
) -> bool:
    """Upsert a verified_positive Moonshot into state/publish_backlog.json so Offline Algorithm ranks it."""
    if not backlog_path.is_file():
        return False
    try:
        import backlog_ranker  # type: ignore

        data = json.loads(backlog_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            return False
        mid = str(moonshot.get("id") or "moonshot")
        new_item = {
            "id": f"moonshot-{mid}" if not mid.startswith("moonshot-") else mid,
            "title": str(moonshot.get("title") or mid),
            "status": "VERIFIED_POSITIVE_NEEDS_PACKAGING",
            "ready_to_publish": "NO",
            "hub_repo": str(moonshot.get("hub_repo") or "rpinho/science"),
            "domain": str(moonshot.get("field") or "science"),
            "source": "moonshot_factory",
            "artifact_path": str(result.get("artifact_path") or (work_dir / "REPORT.md")),
            "whats_missing": "Cross-lab referee + 2x Retina card/video packaging",
            "updated_at": utc_now(),
        }
        backlog_ranker.register_or_update_item(data, new_item)
        atomic_write_json(backlog_path, data)
        return True
    except Exception:
        return False


def append_telemetry(record: dict[str, Any], log_path: Path = TELEMETRY_LOG) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def run_once(
    *,
    registry_path: Path = DEFAULT_REGISTRY,
    state_dir: Path = FACTORY_STATE_DIR,
    backlog_path: Path = DEFAULT_BACKLOG,
    moonshot_id: str | None = None,
    provider: str = "auto",
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    dry_run: bool = False,
    worker_fn=None,
    enqueue_fn=None,
) -> dict[str, Any]:
    state_dir.mkdir(parents=True, exist_ok=True)
    lock_path = state_dir / "factory.lock"
    telemetry_path = state_dir / "telemetry.jsonl"
    runs_dir = state_dir / "runs"

    lock_fh = lock_path.open("w", encoding="utf-8")
    try:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock_fh.close()
        return {"status": "locked", "message": "Another moonshot_factory instance is running."}

    try:
        registry = load_registry(registry_path)
        target = select_next_moonshot(registry, moonshot_id=moonshot_id)
        if target is None:
            rec = {"ts": utc_now(), "status": "idle", "reason": "no_eligible_moonshot"}
            append_telemetry(rec, telemetry_path)
            return rec

        ts_slug = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        work_dir = runs_dir / f"{ts_slug}_{target['id']}"

        if dry_run:
            rec = {
                "ts": utc_now(),
                "status": "dry_run",
                "moonshot_id": target["id"],
                "field": target.get("field"),
                "title": target.get("title"),
                "votes": target.get("referee_votes"),
                "composite_score": target.get("composite_score"),
                "work_dir": str(work_dir),
            }
            append_telemetry(rec, telemetry_path)
            return rec

        prompt = build_investigation_prompt(target, work_dir)
        t0 = time.time()
        runner = worker_fn or invoke_worker
        enqueued_packet = None

        try:
            model_tag, result = runner(provider, prompt, work_dir, timeout=timeout)
            duration_s = round(time.time() - t0, 1)
            outcome = str(result.get("outcome", "needs_followup"))
            status_map = {
                "verified_positive": "verified_positive",
                "clean_null": "clean_null",
                "blocked_data": "blocked_data",
                "needs_followup": "needs_followup",
            }
            new_status = status_map.get(outcome, "needs_followup")
            target["status"] = new_status
            target["last_run_at"] = utc_now()
            target["last_run_model"] = model_tag
            target["last_run_summary"] = str(result.get("summary", ""))[:500]
            target["run_count"] = int(target.get("run_count", 0)) + 1
            if result.get("next_angle"):
                target["next_angle"] = str(result["next_angle"])[:300]

            backlog_registered = False
            if (
                outcome == "verified_positive"
                and bool(result.get("falsification_passed"))
                and bool(result.get("primary_data_downloaded"))
                and not bool(target.get("social_hold"))
            ):
                enqueuer = enqueue_fn or enqueue_verified_artifact
                packet_id = f"moonshot-{target['id']}-{ts_slug.lower()}"
                post1 = str(result.get("post1_draft") or result.get("summary") or target["title"])[:260]
                enqueued_packet = enqueuer(
                    packet_id=packet_id,
                    title=target["title"],
                    source_factory="moonshot-factory",
                    post1_text=post1,
                    artifact_path=result.get("artifact_path") or str(work_dir / "REPORT.md"),
                    no_github=True,
                    no_zenodo=True,
                    priority=80,
                )
                backlog_registered = register_moonshot_to_backlog(
                    target, result, work_dir, backlog_path=backlog_path
                )

            registry["updated_at"] = utc_now()
            atomic_write_json(registry_path, registry)

            rec = {
                "ts": utc_now(),
                "status": "ok",
                "moonshot_id": target["id"],
                "field": target.get("field"),
                "outcome": outcome,
                "model": model_tag,
                "duration_s": duration_s,
                "enqueued": bool(enqueued_packet),
                "backlog_registered": backlog_registered,
                "work_dir": str(work_dir),
            }
            append_telemetry(rec, telemetry_path)
            return rec

        except Exception as exc:
            duration_s = round(time.time() - t0, 1)
            target["last_run_at"] = utc_now()
            target["last_run_error"] = str(exc)[:300]
            target["run_count"] = int(target.get("run_count", 0)) + 1
            registry["updated_at"] = utc_now()
            atomic_write_json(registry_path, registry)

            rec = {
                "ts": utc_now(),
                "status": "error",
                "moonshot_id": target["id"],
                "error": str(exc)[:300],
                "duration_s": duration_s,
            }
            append_telemetry(rec, telemetry_path)
            return rec
    finally:
        try:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
        finally:
            lock_fh.close()


def print_status(registry_path: Path) -> int:
    registry = load_registry(registry_path)
    items = registry.get("moonshots", [])
    by_status: dict[str, int] = {}
    for item in items:
        st = str(item.get("status", "pending"))
        by_status[st] = by_status.get(st, 0) + 1
    nxt = select_next_moonshot(registry)
    summary = {
        "registry": str(registry_path),
        "total_moonshots": len(items),
        "by_status": by_status,
        "next_up": nxt["id"] if nxt else None,
    }
    print(json.dumps(summary, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="24/7 Autonomous Moonshot Factory Dispatcher")
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--state-dir", type=Path, default=FACTORY_STATE_DIR)
    parser.add_argument("--run", action="store_true", help="Run one bounded Moonshot investigation")
    parser.add_argument("--dry-run", action="store_true", help="Select next Moonshot and log without invoking CLI")
    parser.add_argument("--status", action="store_true", help="Print registry status and exit")
    parser.add_argument("--id", dest="moonshot_id", default=None, help="Target a specific Moonshot ID")
    parser.add_argument("--provider", choices=["auto", "codex", "gemini"], default="auto")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    args = parser.parse_args(argv)

    if args.status:
        return print_status(args.registry)

    if args.run or args.dry_run:
        res = run_once(
            registry_path=args.registry,
            state_dir=args.state_dir,
            moonshot_id=args.moonshot_id,
            provider=args.provider,
            timeout=args.timeout,
            dry_run=args.dry_run,
        )
        print(json.dumps(res, indent=2))
        return 0 if res.get("status") in {"ok", "dry_run", "idle", "locked"} else 1

    return print_status(args.registry)


if __name__ == "__main__":
    raise SystemExit(main())
