#!/usr/bin/env python3
"""Mobile-first Autonomous Harness Telemetry Dashboard.

Serves a Warm Editorial Light Mode (with Dark toggle) HTML dashboard at `/`
and live JSON telemetry at `/api/telemetry` using only the Python standard library.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


REPO_ROOT = Path(__file__).resolve().parent.parent
HOME = Path.home()
LOCAL_STATE = HOME / ".local" / "state"

DEFAULT_PORT = 8795
COLD_REPLY_LIMIT_24H = 25
COLD_REPLY_MIN_GAP_MINUTES = 10

WORKER_LABELS = (
    "com.ricardo.audit-worker",
    "com.ricardo.disease-rct-factory",
    "com.ricardo.publicpaper-worker",
    "com.ricardo.ideas-runner",
)

FACTORY_LINE_RE = re.compile(
    r"Factory 101 COMPLETE:\s+slice=(?P<slice>\S+)\s+status=(?P<status>\S+)\s+"
    r"verified_L2_L3=(?P<verified>\d+)(?:\s+run_file=(?P<run_file>\S+))?"
)
FACTORY_TS_RE = re.compile(r"(\d{8}T\d{6}Z)")

PUBLICPAPER_SUBMIT_RE = re.compile(
    r"\[(?P<worker>w\d+)\s+#(?P<seq>\d+)\]\s+kind=(?P<kind>\S+)\s+check=(?P<check>\S+)\s+"
    r"model=(?P<model>\S+)\s+action=(?P<action>\S+)\s+http=(?P<http>\S+)\s+"
    r"label=(?P<label>\S+)\s+outcome=(?P<outcome>\S+)\s+\((?P<elapsed>[^)]+)\)"
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_utc(dt: datetime | None = None) -> str:
    target = dt or utc_now()
    return target.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso_dt(value: str | None) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    raw = value.strip()
    if not raw:
        return None
    try:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def safe_read_json(path: Path) -> Any:
    try:
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None


def read_tail_lines(path: Path, max_bytes: int = 131072, max_lines: int = 200) -> list[str]:
    if not path.is_file():
        return []
    try:
        size = path.stat().st_size
        with path.open("rb") as fh:
            if size > max_bytes:
                fh.seek(size - max_bytes)
            chunk = fh.read().decode("utf-8", errors="replace")
        lines = chunk.splitlines()
        if size > max_bytes and lines:
            lines = lines[1:]
        return lines[-max_lines:]
    except Exception:
        return []


def parse_last_json_object(text: str) -> dict[str, Any] | None:
    """Extract the last top-level JSON object from a log file."""
    decoder = json.JSONDecoder()
    last_obj: dict[str, Any] | None = None
    idx = 0
    length = len(text)
    while idx < length:
        brace = text.find("{", idx)
        if brace == -1:
            break
        try:
            obj, end = decoder.raw_decode(text, brace)
            if isinstance(obj, dict):
                last_obj = obj
            idx = end
        except json.JSONDecodeError:
            idx = brace + 1
    return last_obj


def resolve_audit_ledger_dir() -> Path:
    env_dir = os.environ.get("AUDIT_LEDGER_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    for candidate in (
        HOME / "dev" / "rpinho-science",
        HOME / "dev" / "open-science" / "science",
        LOCAL_STATE / "audit-worker" / "ledger",
    ):
        if (candidate / "audit_ledger.json").is_file() or candidate.is_dir():
            return candidate
    return HOME / "dev" / "rpinho-science"


def get_launchctl_map() -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    try:
        proc = subprocess.run(
            ["launchctl", "list"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode != 0:
            return result
        for line in proc.stdout.splitlines()[1:]:
            parts = line.split("\t")
            if len(parts) < 3:
                parts = line.split(None, 2)
            if len(parts) < 3:
                continue
            pid_raw, exit_raw, label = parts[0].strip(), parts[1].strip(), parts[2].strip()
            pid = int(pid_raw) if pid_raw.isdigit() else None
            try:
                last_exit = int(exit_raw)
            except ValueError:
                last_exit = None
            if pid is not None:
                state = "running"
            elif last_exit == 0:
                state = "idle"
            else:
                state = "error"
            result[label] = {
                "loaded": True,
                "pid": pid,
                "last_exit_code": last_exit,
                "state": state,
            }
    except Exception:
        pass
    return result


def get_launchd_status(lmap: dict[str, dict[str, Any]], label: str) -> dict[str, Any]:
    return lmap.get(
        label,
        {
            "loaded": False,
            "pid": None,
            "last_exit_code": None,
            "state": "unloaded",
        },
    )


def collect_audit_worker(lmap: dict[str, dict[str, Any]]) -> dict[str, Any]:
    label = "com.ricardo.audit-worker"
    state_dir = LOCAL_STATE / "audit-worker"
    db_path = state_dir / "work_queue.sqlite"
    log_path = state_dir / "launchd.out.log"
    drafts_dir = state_dir / "drafts"

    queue_counts = {"queued": 0, "leased": 0, "completed": 0, "failed": 0, "total": 0}
    if db_path.is_file():
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=2.0)
            try:
                cur = conn.execute(
                    "SELECT status, COUNT(*) FROM work_items GROUP BY status"
                )
                total = 0
                for status, count in cur.fetchall():
                    key = str(status or "").lower()
                    if key in queue_counts:
                        queue_counts[key] = int(count)
                    total += int(count)
                queue_counts["total"] = total
            finally:
                conn.close()
        except Exception:
            pass

    ledger_dir = resolve_audit_ledger_dir()
    ledger_json = safe_read_json(ledger_dir / "audit_ledger.json") or {}
    verified_entries = ledger_json.get("verified_major_plus_ledger") or []
    tally = ledger_json.get("aggregate_tally") or {}
    author_breakdown = tally.get("author_status_breakdown") or {}

    total_dois = (
        len(verified_entries)
        if isinstance(verified_entries, list) and verified_entries
        else int(tally.get("dual_refereed_major_plus_active_ledger_papers") or 0)
    )

    last_run_obj = None
    if log_path.is_file():
        tail_text = "\n".join(read_tail_lines(log_path, max_bytes=65536, max_lines=160))
        last_run_obj = parse_last_json_object(tail_text)

    confirmations_stage = (
        (last_run_obj or {}).get("stages", {}).get("confirmations", {})
        if isinstance(last_run_obj, dict)
        else {}
    )
    new_confirmations = int(confirmations_stage.get("new_confirmations") or 0)
    confirmations_note = confirmations_stage.get("reason") if not confirmations_stage.get("ok", True) else None

    drafts_ready = len(list(drafts_dir.glob("*_draft.md"))) if drafts_dir.is_dir() else 0

    return {
        "label": label,
        "launchd": get_launchd_status(lmap, label),
        "queue": queue_counts,
        "ledger": {
            "total_dois": total_dois,
            "fatal": int(tally.get("dual_refereed_fatal_count") or 0),
            "major": int(tally.get("dual_refereed_major_count") or 0),
            "confirmed_corrections": int(
                author_breakdown.get("confirmed_correction_in_progress") or 0
            ),
            "under_investigation": int(author_breakdown.get("under_investigation") or 0),
            "contacted_pending": int(author_breakdown.get("contacted_pending") or 0),
            "updated_utc": ledger_json.get("updated_utc"),
        },
        "new_confirmations": new_confirmations,
        "confirmations_note": confirmations_note,
        "drafts_ready": drafts_ready,
        "last_run_at": (last_run_obj or {}).get("timestamp_utc"),
    }


def collect_disease_rct_factory(lmap: dict[str, dict[str, Any]]) -> dict[str, Any]:
    label = "com.ricardo.disease-rct-factory"
    state_dir = LOCAL_STATE / "disease-rct-factory"
    state_json = safe_read_json(state_dir / "state.json") or {}
    log_lines = read_tail_lines(state_dir / "launchd.out.log", max_bytes=65536, max_lines=120)

    parsed_runs: list[dict[str, Any]] = []
    for line in log_lines:
        m = FACTORY_LINE_RE.search(line)
        if not m:
            continue
        run_file = m.group("run_file") or ""
        ts_match = FACTORY_TS_RE.search(run_file)
        run_ts = None
        if ts_match:
            raw_ts = ts_match.group(1)
            try:
                dt = datetime.strptime(raw_ts, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
                run_ts = iso_utc(dt)
            except ValueError:
                run_ts = raw_ts
        parsed_runs.append(
            {
                "slice": m.group("slice"),
                "status": m.group("status"),
                "verified_l2_l3": int(m.group("verified")),
                "timestamp_utc": run_ts,
            }
        )

    latest_5 = list(reversed(parsed_runs[-5:]))

    return {
        "label": label,
        "launchd": get_launchd_status(lmap, label),
        "total_runs": int(state_json.get("total_runs") or len(parsed_runs)),
        "total_verified_l2_l3": int(state_json.get("total_verified_l2_l3") or 0),
        "updated_at": state_json.get("updated_at"),
        "latest_runs": latest_5,
    }


def collect_publicpaper_worker(lmap: dict[str, dict[str, Any]]) -> dict[str, Any]:
    label = "com.ricardo.publicpaper-worker"
    state_dir = LOCAL_STATE / "publicpaper"
    state_json = safe_read_json(state_dir / "state.json") or {}
    log_lines = read_tail_lines(state_dir / "launchd.out.log", max_bytes=65536, max_lines=120)

    recent_submitted: list[dict[str, Any]] = []
    for line in reversed(log_lines):
        m = PUBLICPAPER_SUBMIT_RE.search(line)
        if not m:
            continue
        if m.group("action") != "submitted":
            continue
        recent_submitted.append(
            {
                "worker": m.group("worker"),
                "seq": int(m.group("seq")),
                "kind": m.group("kind"),
                "check": m.group("check"),
                "outcome": m.group("outcome"),
                "label": m.group("label"),
                "elapsed": m.group("elapsed"),
            }
        )
        if len(recent_submitted) >= 6:
            break

    last_me = state_json.get("last_me") or {}
    return {
        "label": label,
        "launchd": get_launchd_status(lmap, label),
        "total_submitted": int(state_json.get("total_submitted") or 0),
        "total_processed": int(state_json.get("total_processed") or 0),
        "total_released": int(state_json.get("total_released") or 0),
        "total_failed": int(state_json.get("total_failed") or 0),
        "total_reviews": int(state_json.get("total_reviews") or 0),
        "test_accuracy": last_me.get("test_accuracy"),
        "test_total": last_me.get("test_total"),
        "open_leases": len(last_me.get("open_lease_ids") or []),
        "max_parallel_leases": last_me.get("max_parallel_leases"),
        "last_run_at": state_json.get("last_run_at"),
        "recent_submitted": recent_submitted,
    }


def collect_ideas_runner(lmap: dict[str, dict[str, Any]]) -> dict[str, Any]:
    label = "com.ricardo.ideas-runner"
    state_dir = LOCAL_STATE / "triage-runner"
    pq = safe_read_json(state_dir / "pilot_queue.json") or {}
    counts = pq.get("counts") or {}
    bm = pq.get("bookmark_accounts") or {}

    promoted_ids = {
        str(p.get("id")) for p in (pq.get("pilots") or []) if isinstance(p, dict) and p.get("id")
    }

    combined: list[dict[str, Any]] = []
    seen: set[str] = set()
    for bucket in (pq.get("pilots") or [], pq.get("top_crisp_preview") or []):
        if not isinstance(bucket, list):
            continue
        for item in bucket:
            if not isinstance(item, dict):
                continue
            item_id = str(item.get("id") or "")
            if not item_id or item_id in seen:
                continue
            seen.add(item_id)
            combined.append(
                {
                    "id": item_id,
                    "title": str(item.get("title") or item_id),
                    "composite_score": item.get("composite_score"),
                    "crispness_score": item.get("crispness_score"),
                    "tam_score": item.get("tam_score"),
                    "source_type": item.get("source_type"),
                    "is_literature_audit": bool(item.get("is_literature_audit")),
                    "promoted": item_id in promoted_ids,
                }
            )
            if len(combined) >= 5:
                break
        if len(combined) >= 5:
            break

    accounts_summary: dict[str, Any] = {}
    for acct_key, acct_val in bm.items():
        if isinstance(acct_val, dict):
            accounts_summary[acct_key] = {
                "files_scanned": int(acct_val.get("files_scanned") or 0),
                "tweets_seen": int(acct_val.get("tweets_seen") or 0),
                "unique_added": int(acct_val.get("unique_added") or 0),
            }

    return {
        "label": label,
        "launchd": get_launchd_status(lmap, label),
        "last_run_at": pq.get("generated_at"),
        "total_candidates": int(counts.get("total") or 0),
        "crisp_autonomous": int(counts.get("crisp_autonomous") or 0),
        "fuzzy_human_needed": int(counts.get("fuzzy_human_needed") or 0),
        "promoted_count": len(promoted_ids),
        "bookmark_accounts": accounts_summary,
        "top_pilots": combined,
    }


def collect_x_distribution() -> dict[str, Any]:
    ledger_path = REPO_ROOT / "state" / "rpinho_sci_published_ledger.json"
    data = safe_read_json(ledger_path) or {}
    now = utc_now()
    cutoff_24h = now - timedelta(hours=24)

    posts = data.get("posts") or []
    tweets = data.get("tweets") or []

    normalized: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for p in posts:
        if not isinstance(p, dict):
            continue
        tid = str(p.get("tweet_id") or p.get("id") or "")
        ts_str = p.get("posted_at_utc") or p.get("created_at") or ""
        dt = parse_iso_dt(ts_str)
        url = p.get("url") or (f"https://x.com/rpinho_sci/status/{tid}" if tid else "")
        rec = {
            "tweet_id": tid,
            "url": url,
            "type": str(p.get("type") or "post"),
            "topic": str(p.get("topic") or p.get("text") or "").strip(),
            "posted_at_utc": iso_utc(dt) if dt else ts_str,
            "_dt": dt,
        }
        if tid:
            seen_ids.add(tid)
        normalized.append(rec)

    for t in tweets[-20:]:
        if not isinstance(t, dict):
            continue
        tid = str(t.get("id") or "")
        if tid and tid in seen_ids:
            continue
        ts_str = t.get("created_at") or ""
        dt = parse_iso_dt(ts_str)
        text = str(t.get("text") or "").replace("\n", " ").strip()
        normalized.append(
            {
                "tweet_id": tid,
                "url": t.get("url") or (f"https://x.com/rpinho_sci/status/{tid}" if tid else ""),
                "type": "reply" if t.get("is_reply") else "root",
                "topic": text[:90] + ("..." if len(text) > 90 else ""),
                "posted_at_utc": iso_utc(dt) if dt else ts_str,
                "_dt": dt,
            }
        )

    cold_24h: list[datetime] = []
    all_cold: list[datetime] = []
    for item in normalized:
        if item["type"] == "cold_reply" and item["_dt"] is not None:
            all_cold.append(item["_dt"])
            if item["_dt"] >= cutoff_24h:
                cold_24h.append(item["_dt"])

    used_24h = len(cold_24h)
    remaining_24h = max(0, COLD_REPLY_LIMIT_24H - used_24h)
    last_cold_dt = max(all_cold) if all_cold else None
    minutes_since_last = (
        round((now - last_cold_dt).total_seconds() / 60.0, 1) if last_cold_dt else None
    )
    cooldown_remaining_min = (
        max(0.0, round(COLD_REPLY_MIN_GAP_MINUTES - minutes_since_last, 1))
        if minutes_since_last is not None
        else 0.0
    )

    normalized.sort(
        key=lambda x: x["_dt"] or datetime(1970, 1, 1, tzinfo=timezone.utc),
        reverse=True,
    )
    latest_8 = []
    for item in normalized[:8]:
        latest_8.append(
            {
                "tweet_id": item["tweet_id"],
                "url": item["url"],
                "type": item["type"],
                "topic": item["topic"],
                "posted_at_utc": item["posted_at_utc"],
            }
        )

    return {
        "account": data.get("account") or "@rpinho_sci",
        "updated_at": data.get("updated_at"),
        "cold_replies_24h": used_24h,
        "cold_reply_limit_24h": COLD_REPLY_LIMIT_24H,
        "cold_replies_remaining": remaining_24h,
        "minutes_since_last_cold_reply": minutes_since_last,
        "last_cold_reply_at": iso_utc(last_cold_dt) if last_cold_dt else None,
        "cooldown_remaining_min": cooldown_remaining_min,
        "latest_posts": latest_8,
    }


def collect_release_queue() -> dict[str, Any]:
    backlog_path = REPO_ROOT / "state" / "publish_backlog.json"
    data = safe_read_json(backlog_path) or {}
    items = data.get("items") or []

    published_count = 0
    unpublished: list[dict[str, Any]] = []
    ready_yes_count = 0
    awaiting_author_count = 0

    for item in items:
        if not isinstance(item, dict):
            continue
        status = str(item.get("status") or "").upper()
        if status == "PUBLISHED":
            published_count += 1
            continue
        unpublished.append(item)
        if str(item.get("ready_to_publish") or "").upper() == "YES":
            ready_yes_count += 1
        if status == "AWAITING_AUTHOR_REPLY":
            awaiting_author_count += 1

    def rank_key(entry: dict[str, Any]) -> tuple[float, float]:
        vir = entry.get("overall_virality")
        xsc = entry.get("x_score")
        return (
            float(vir) if isinstance(vir, (int, float)) else -1.0,
            float(xsc) if isinstance(xsc, (int, float)) else -1.0,
        )

    ranked = sorted(unpublished, key=rank_key, reverse=True)
    top_8 = [
        {
            "id": str(it.get("id") or ""),
            "title": str(it.get("title") or it.get("id") or ""),
            "status": str(it.get("status") or "UNKNOWN"),
            "ready_to_publish": str(it.get("ready_to_publish") or "NO"),
            "overall_virality": it.get("overall_virality"),
            "x_score": it.get("x_score"),
            "genre": it.get("genre"),
            "hub_repo": it.get("hub_repo") or it.get("repo"),
            "whats_missing": str(it.get("whats_missing") or ""),
        }
        for it in ranked[:8]
    ]

    return {
        "updated_at": data.get("updated_at"),
        "total_items": len(items),
        "total_published": published_count,
        "total_unpublished": len(unpublished),
        "ready_yes": ready_yes_count,
        "awaiting_author": awaiting_author_count,
        "top_items": top_8,
    }


def collect_publish_queue(lmap: dict[str, dict[str, Any]]) -> dict[str, Any]:
    rstack_dir = LOCAL_STATE / "rstack"
    queue_data = safe_read_json(rstack_dir / "publish_queue.json") or {}
    signals_data = safe_read_json(rstack_dir / "pending_approvals.json")
    pending_signals = signals_data if isinstance(signals_data, list) else []

    cadence_hours = float(queue_data.get("cadence_hours") or 3.0)
    auto_publish = bool(queue_data.get("auto_publish", False))
    hold = queue_data.get("hold")
    packets = queue_data.get("packets") if isinstance(queue_data.get("packets"), list) else []

    # Determine effective last_published_at (queue state + published packets + ledger roots)
    ts_candidates: list[datetime] = []
    q_last = parse_iso_dt(queue_data.get("last_published_at"))
    if q_last:
        ts_candidates.append(q_last)
    for pkt in packets:
        if isinstance(pkt, dict) and str(pkt.get("status") or "").upper() == "PUBLISHED":
            p_ts = parse_iso_dt(pkt.get("published_at"))
            if p_ts:
                ts_candidates.append(p_ts)

    ledger = safe_read_json(REPO_ROOT / "state" / "rpinho_sci_published_ledger.json")
    if isinstance(ledger, dict):
        for key in ("posts", "tweets"):
            for item in ledger.get(key) or []:
                if not isinstance(item, dict):
                    continue
                ptype = str(item.get("type") or "").lower()
                if ptype in ("cold_reply", "own_thread_reply", "own_thread_crosslink", "solicited_reply", "reply"):
                    continue
                if item.get("in_reply_to") or item.get("in_reply_to_user_id"):
                    continue
                refs = item.get("referenced_tweets") or []
                if isinstance(refs, list) and any(
                    isinstance(r, dict) and str(r.get("type") or "").lower() == "replied_to"
                    for r in refs
                ):
                    continue
                txt = str(item.get("text") or "").strip()
                if txt.startswith("https://x.com/") and " " not in txt:
                    continue
                ts = parse_iso_dt(item.get("posted_at") or item.get("created_at") or item.get("timestamp"))
                if ts:
                    ts_candidates.append(ts)

    now = utc_now()
    last_pub = max(ts_candidates) if ts_candidates else None
    next_slot = (last_pub + timedelta(hours=cadence_hours)) if last_pub else now
    secs_until = max(0, int((next_slot - now).total_seconds()))

    ready_raw = [
        p for p in packets
        if isinstance(p, dict) and str(p.get("status") or "").upper() == "READY"
    ]
    ready_sorted = sorted(
        ready_raw,
        key=lambda p: (-int(p.get("priority", 0)), str(p.get("created_at") or ""), str(p.get("id") or "")),
    )

    counts = {"READY": 0, "PENDING_APPROVAL": 0, "PUBLISHED": 0, "HELD": 0, "REJECTED": 0}
    for pkt in packets:
        if isinstance(pkt, dict):
            st = str(pkt.get("status") or "").upper()
            if st in counts:
                counts[st] += 1

    return {
        "mode": "AUTO-PUBLISH" if auto_publish else "HUMAN-IN-THE-LOOP",
        "auto_publish": auto_publish,
        "cadence_hours": cadence_hours,
        "hold": hold,
        "last_published_at": iso_utc(last_pub) if last_pub else None,
        "next_slot_at": iso_utc(next_slot),
        "seconds_until_next_slot": secs_until,
        "counts": counts,
        "pending_approvals": pending_signals,
        "ready_packets": [
            {
                "slot": idx + 1,
                "id": str(p.get("id") or ""),
                "title": str(p.get("title") or p.get("id") or ""),
                "priority": int(p.get("priority", 0)),
                "platforms": p.get("platforms") or ["x"],
                "source_factory": str(p.get("source_factory") or "manual"),
                "github_url": str(p.get("github_url") or ""),
                "zenodo_doi": str(p.get("zenodo_doi") or ""),
                "created_at": p.get("created_at"),
            }
            for idx, p in enumerate(ready_sorted)
        ],
        "dispatcher_launchd": get_launchd_status(lmap, "com.ricardo.publish-queue-dispatcher"),
        "updated_at": queue_data.get("updated_at"),
    }


def collect_telemetry() -> dict[str, Any]:
    lmap = get_launchctl_map()
    return {
        "generated_at_utc": iso_utc(),
        "host": socket.gethostname(),
        "publish_queue": collect_publish_queue(lmap),
        "workers": {
            "audit_worker": collect_audit_worker(lmap),
            "disease_rct_factory": collect_disease_rct_factory(lmap),
            "publicpaper_worker": collect_publicpaper_worker(lmap),
            "ideas_runner": collect_ideas_runner(lmap),
        },
        "x_distribution": collect_x_distribution(),
        "release_queue": collect_release_queue(),
    }


DASHBOARD_HTML = r"""<!doctype html>
<html lang="en" data-theme="light">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <meta name="theme-color" content="#FAF7F2" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-title" content="Telemetry" />
  <link rel="manifest" href="/manifest.webmanifest" />
  <link rel="icon" type="image/png" sizes="192x192" href="/icon-192.png" />
  <link rel="apple-touch-icon" href="/icon-192.png" />
  <title>Harness Telemetry</title>
  <style>
    :root {
      --bg: #FAF7F2;
      --surface: #FFFFFF;
      --surface-alt: #F4EFE6;
      --ink: #1C1917;
      --ink-muted: #645E56;
      --border: #E5DDD0;
      --accent: #B45309;
      --accent-soft: #FEF3C7;
      --green: #15803D;
      --green-soft: #DCFCE7;
      --red: #B91C1C;
      --red-soft: #FEE2E2;
      --blue: #1D4ED8;
      --blue-soft: #DBEAFE;
      --shadow: 0 1px 2px rgba(28, 25, 23, 0.05), 0 6px 18px rgba(28, 25, 23, 0.04);
      --font-serif: Georgia, "Iowan Old Style", "Times New Roman", serif;
      --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    }
    [data-theme="dark"] {
      --bg: #141210;
      --surface: #1E1B18;
      --surface-alt: #27231F;
      --ink: #F5F0E8;
      --ink-muted: #A9A094;
      --border: #332E28;
      --accent: #F59E0B;
      --accent-soft: rgba(245, 158, 11, 0.16);
      --green: #4ADE80;
      --green-soft: rgba(74, 222, 128, 0.14);
      --red: #F87171;
      --red-soft: rgba(248, 113, 113, 0.15);
      --blue: #60A5FA;
      --blue-soft: rgba(96, 165, 250, 0.15);
      --shadow: 0 2px 10px rgba(0, 0, 0, 0.35);
    }
    * { box-sizing: border-box; }
    html, body {
      margin: 0;
      padding: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: var(--font-sans);
      font-size: 14px;
      line-height: 1.45;
      -webkit-font-smoothing: antialiased;
    }
    a { color: var(--accent); text-decoration: none; }
    a:hover { text-decoration: underline; }

    .topbar {
      position: sticky;
      top: 0;
      z-index: 20;
      background: color-mix(in srgb, var(--bg) 92%, transparent);
      backdrop-filter: blur(10px);
      -webkit-backdrop-filter: blur(10px);
      border-bottom: 1px solid var(--border);
      padding: 12px 16px;
    }
    .topbar-inner {
      max-width: 1120px;
      margin: 0 auto;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
    }
    .brand {
      display: flex;
      align-items: baseline;
      gap: 10px;
    }
    .brand h1 {
      margin: 0;
      font-family: var(--font-serif);
      font-size: 20px;
      font-weight: 700;
      letter-spacing: -0.01em;
    }
    .live-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: 11px;
      font-weight: 600;
      color: var(--ink-muted);
      font-family: var(--font-mono);
    }
    .dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--green);
      display: inline-block;
    }
    .dot.stale { background: var(--accent); }
    .dot.err { background: var(--red); }

    .controls {
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .btn {
      appearance: none;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--ink);
      border-radius: 8px;
      padding: 6px 11px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 5px;
    }
    .btn:active { transform: scale(0.98); }

    .wrap {
      max-width: 1120px;
      margin: 0 auto;
      padding: 16px 14px 44px;
    }
    .section-head {
      display: flex;
      align-items: baseline;
      justify-content: space-between;
      margin: 22px 2px 10px;
      gap: 8px;
    }
    .section-head:first-of-type { margin-top: 4px; }
    .section-head h2 {
      margin: 0;
      font-family: var(--font-serif);
      font-size: 17px;
      font-weight: 700;
      letter-spacing: -0.01em;
    }
    .section-sub {
      font-size: 12px;
      color: var(--ink-muted);
      font-family: var(--font-mono);
    }

    .grid-2 {
      display: grid;
      grid-template-columns: 1fr;
      gap: 12px;
    }
    @media (min-width: 760px) {
      .grid-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }

    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 14px 15px;
      box-shadow: var(--shadow);
      min-width: 0;
    }
    .card-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 10px;
    }
    .card-title {
      font-weight: 700;
      font-size: 15px;
      letter-spacing: -0.01em;
    }
    .card-subtitle {
      font-size: 11px;
      color: var(--ink-muted);
      font-family: var(--font-mono);
      margin-top: 1px;
    }

    .badge {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 3px 8px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 700;
      font-family: var(--font-mono);
      text-transform: uppercase;
      letter-spacing: 0.03em;
      white-space: nowrap;
    }
    .badge.ok { background: var(--green-soft); color: var(--green); }
    .badge.warn { background: var(--accent-soft); color: var(--accent); }
    .badge.err { background: var(--red-soft); color: var(--red); }
    .badge.info { background: var(--blue-soft); color: var(--blue); }
    .badge.muted { background: var(--surface-alt); color: var(--ink-muted); }

    .kpi-row {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 8px;
      margin-bottom: 10px;
    }
    .kpi-row.cols-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .kpi-row.cols-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .kpi {
      background: var(--surface-alt);
      border-radius: 10px;
      padding: 8px 9px;
      min-width: 0;
    }
    .kpi-val {
      font-family: var(--font-mono);
      font-variant-numeric: tabular-nums;
      font-size: 17px;
      font-weight: 700;
      line-height: 1.2;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .kpi-lbl {
      font-size: 11px;
      color: var(--ink-muted);
      margin-top: 2px;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .meta-strip {
      display: flex;
      flex-wrap: wrap;
      gap: 6px 12px;
      font-size: 12px;
      color: var(--ink-muted);
      padding-top: 6px;
      border-top: 1px solid var(--border);
    }
    .meta-strip strong { color: var(--ink); font-family: var(--font-mono); font-weight: 600; }

    .list {
      list-style: none;
      margin: 8px 0 0;
      padding: 0;
      border-top: 1px solid var(--border);
    }
    .list li {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 10px;
      padding: 8px 0;
      border-bottom: 1px solid var(--border);
      font-size: 12.5px;
    }
    .list li:last-child { border-bottom: none; padding-bottom: 0; }
    .item-main {
      min-width: 0;
      flex: 1;
    }
    .item-title {
      font-weight: 600;
      color: var(--ink);
      word-break: break-word;
    }
    .item-sub {
      font-size: 11.5px;
      color: var(--ink-muted);
      margin-top: 2px;
      word-break: break-word;
    }
    .item-right {
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      gap: 3px;
      flex-shrink: 0;
      font-family: var(--font-mono);
      font-size: 11px;
      color: var(--ink-muted);
    }

    .meter-wrap {
      margin: 6px 0 12px;
    }
    .meter-top {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      margin-bottom: 6px;
      gap: 8px;
      flex-wrap: wrap;
    }
    .meter-big {
      font-family: var(--font-mono);
      font-size: 22px;
      font-weight: 700;
      font-variant-numeric: tabular-nums;
    }
    .bar-track {
      width: 100%;
      height: 10px;
      border-radius: 999px;
      background: var(--surface-alt);
      overflow: hidden;
      border: 1px solid var(--border);
    }
    .bar-fill {
      height: 100%;
      background: var(--green);
      border-radius: 999px;
      transition: width 0.3s ease;
    }
    .bar-fill.warn { background: var(--accent); }
    .bar-fill.err { background: var(--red); }

    .mono { font-family: var(--font-mono); font-variant-numeric: tabular-nums; }
    .note-warn {
      margin-top: 8px;
      padding: 6px 9px;
      border-radius: 8px;
      background: var(--accent-soft);
      color: var(--accent);
      font-size: 11.5px;
      font-weight: 600;
    }
    .signal-alert {
      border: 2px solid var(--accent);
      background: var(--accent-soft);
      border-radius: 12px;
      padding: 12px 14px;
      margin-bottom: 12px;
    }
    .signal-alert-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
      margin-bottom: 6px;
    }
    .signal-alert-title {
      font-weight: 700;
      font-size: 14px;
      color: var(--ink);
    }
    .signal-alert-body {
      font-size: 12.5px;
      color: var(--ink);
      white-space: pre-wrap;
      margin: 6px 0 8px;
      padding: 8px 10px;
      border-radius: 8px;
      background: var(--surface);
      border: 1px solid var(--border);
    }
    footer {
      margin-top: 26px;
      text-align: center;
      font-size: 11.5px;
      color: var(--ink-muted);
      font-family: var(--font-mono);
    }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <div class="brand">
        <h1>Harness Telemetry</h1>
        <span class="live-pill" id="live-status"><span class="dot" id="live-dot"></span><span id="live-text">Loading...</span></span>
      </div>
      <div class="controls">
        <button class="btn" id="refresh-btn" type="button">Refresh</button>
        <button class="btn" id="theme-btn" type="button">&#9728; Light</button>
      </div>
    </div>
  </header>

  <main class="wrap">
    <div class="section-head">
      <h2>Publish Queue (3h Cadence)</h2>
      <span class="section-sub" id="pq-updated">publish_queue.json</span>
    </div>
    <section class="card" id="pq-card"></section>

    <div class="section-head">
      <h2>Autonomous Workers</h2>
      <span class="section-sub" id="workers-summary">4 launchd services</span>
    </div>
    <section class="grid-2" id="workers-grid"></section>

    <div class="section-head">
      <h2>X Distribution &amp; Cold-Reply Budget</h2>
      <span class="section-sub" id="x-account-label">@rpinho_sci</span>
    </div>
    <section class="card" id="x-card"></section>

    <div class="section-head">
      <h2>Release Queue</h2>
      <span class="section-sub" id="queue-updated">publish_backlog.json</span>
    </div>
    <section class="card" id="queue-card"></section>

    <footer id="footer-meta">Auto-refresh every 30s &middot; /api/telemetry</footer>
  </main>

  <script>
    const REFRESH_SECONDS = 30;
    let countdown = REFRESH_SECONDS;
    let lastFetchOk = true;

    function esc(s) {
      return String(s ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function fmtNum(n) {
      if (n === null || n === undefined || Number.isNaN(Number(n))) return "-";
      return Number(n).toLocaleString("en-US");
    }

    function relTime(isoStr) {
      if (!isoStr) return "n/a";
      const dt = new Date(isoStr);
      if (Number.isNaN(dt.getTime())) return isoStr;
      const diffSec = Math.max(0, Math.floor((Date.now() - dt.getTime()) / 1000));
      if (diffSec < 60) return diffSec + "s ago";
      const diffMin = Math.floor(diffSec / 60);
      if (diffMin < 60) return diffMin + "m ago";
      const diffHr = Math.floor(diffMin / 60);
      if (diffHr < 48) return diffHr + "h ago";
      return Math.floor(diffHr / 24) + "d ago";
    }

    function launchdBadge(ld) {
      if (!ld) return '<span class="badge muted">unknown</span>';
      if (ld.state === "running") {
        return '<span class="badge ok">RUNNING &middot; PID ' + esc(ld.pid) + '</span>';
      }
      if (ld.state === "idle") {
        return '<span class="badge info">IDLE &middot; exit 0</span>';
      }
      if (ld.state === "error") {
        return '<span class="badge err">EXIT ' + esc(ld.last_exit_code) + '</span>';
      }
      return '<span class="badge muted">' + esc(ld.state) + '</span>';
    }

    function postTypeBadge(t) {
      if (t === "cold_reply") return '<span class="badge warn">cold reply</span>';
      if (t === "root" || t === "post") return '<span class="badge ok">root</span>';
      if (t === "own_thread_reply") return '<span class="badge info">thread</span>';
      if (t === "solicited_reply") return '<span class="badge ok">solicited</span>';
      return '<span class="badge muted">' + esc(t) + '</span>';
    }

    function renderWorkers(w) {
      const aw = w.audit_worker;
      const df = w.disease_rct_factory;
      const pp = w.publicpaper_worker;
      const ir = w.ideas_runner;

      const auditCard = `
        <article class="card">
          <div class="card-head">
            <div>
              <div class="card-title">Audit Worker</div>
              <div class="card-subtitle">${esc(aw.label)}</div>
            </div>
            ${launchdBadge(aw.launchd)}
          </div>
          <div class="kpi-row">
            <div class="kpi"><div class="kpi-val">${fmtNum(aw.queue.queued)}</div><div class="kpi-lbl">Queued</div></div>
            <div class="kpi"><div class="kpi-val">${fmtNum(aw.queue.leased)}</div><div class="kpi-lbl">Leased</div></div>
            <div class="kpi"><div class="kpi-val">${fmtNum(aw.queue.completed)}</div><div class="kpi-lbl">Done</div></div>
            <div class="kpi"><div class="kpi-val">${fmtNum(aw.queue.failed)}</div><div class="kpi-lbl">Failed</div></div>
          </div>
          <div class="kpi-row cols-3">
            <div class="kpi"><div class="kpi-val">${fmtNum(aw.ledger.total_dois)}</div><div class="kpi-lbl">Ledger DOIs</div></div>
            <div class="kpi"><div class="kpi-val">${fmtNum(aw.ledger.confirmed_corrections)}</div><div class="kpi-lbl">Confirmed</div></div>
            <div class="kpi"><div class="kpi-val">${fmtNum(aw.drafts_ready)}</div><div class="kpi-lbl">Drafts Ready</div></div>
          </div>
          <div class="meta-strip">
            <span>Fatal: <strong>${fmtNum(aw.ledger.fatal)}</strong></span>
            <span>Major: <strong>${fmtNum(aw.ledger.major)}</strong></span>
            <span>New confs: <strong>${fmtNum(aw.new_confirmations)}</strong></span>
            <span>Last run: <strong>${esc(relTime(aw.last_run_at))}</strong></span>
          </div>
          ${aw.confirmations_note ? '<div class="note-warn">Confirmations check: ' + esc(aw.confirmations_note) + '</div>' : ''}
        </article>
      `;

      const factoryRunsHtml = (df.latest_runs || []).map(r => `
        <li>
          <div class="item-main">
            <div class="item-title mono">${esc(r.slice)}</div>
            <div class="item-sub">${esc(relTime(r.timestamp_utc))}</div>
          </div>
          <div class="item-right">
            <span class="badge ${r.verified_l2_l3 > 0 ? 'ok' : 'muted'}">L2/L3: ${fmtNum(r.verified_l2_l3)}</span>
            <span>${esc(r.status)}</span>
          </div>
        </li>
      `).join("") || '<li><div class="item-sub">No recent runs logged.</div></li>';

      const factoryCard = `
        <article class="card">
          <div class="card-head">
            <div>
              <div class="card-title">Factory 101 (Disease RCTs)</div>
              <div class="card-subtitle">${esc(df.label)}</div>
            </div>
            ${launchdBadge(df.launchd)}
          </div>
          <div class="kpi-row cols-3">
            <div class="kpi"><div class="kpi-val">${fmtNum(df.total_runs)}</div><div class="kpi-lbl">Total Runs</div></div>
            <div class="kpi"><div class="kpi-val">${fmtNum(df.total_verified_l2_l3)}</div><div class="kpi-lbl">Verified L2/L3</div></div>
            <div class="kpi"><div class="kpi-val">${esc(relTime(df.updated_at))}</div><div class="kpi-lbl">Updated</div></div>
          </div>
          <ul class="list">${factoryRunsHtml}</ul>
        </article>
      `;

      const accPct = pp.test_accuracy !== null && pp.test_accuracy !== undefined
        ? Math.round(Number(pp.test_accuracy) * 100) + "%"
        : "-";

      const ppRecentHtml = (pp.recent_submitted || []).slice(0, 5).map(r => `
        <li>
          <div class="item-main">
            <div class="item-title mono">${esc(r.kind)} &middot; ${esc(r.check)}</div>
            <div class="item-sub">${esc(r.worker)} #${fmtNum(r.seq)} &middot; ${esc(r.elapsed)}</div>
          </div>
          <div class="item-right">
            <span class="badge ${r.outcome === 'consistent' || r.outcome === 'not_applicable' ? 'muted' : 'warn'}">${esc(r.outcome)}</span>
          </div>
        </li>
      `).join("") || '<li><div class="item-sub">No recent submissions in log.</div></li>';

      const ppCard = `
        <article class="card">
          <div class="card-head">
            <div>
              <div class="card-title">PublicPaper Worker</div>
              <div class="card-subtitle">${esc(pp.label)}</div>
            </div>
            ${launchdBadge(pp.launchd)}
          </div>
          <div class="kpi-row">
            <div class="kpi"><div class="kpi-val">${fmtNum(pp.total_submitted)}</div><div class="kpi-lbl">Submitted</div></div>
            <div class="kpi"><div class="kpi-val">${esc(accPct)}</div><div class="kpi-lbl">Test Acc (${fmtNum(pp.test_total)})</div></div>
            <div class="kpi"><div class="kpi-val">${fmtNum(pp.open_leases)}/${fmtNum(pp.max_parallel_leases)}</div><div class="kpi-lbl">Leases</div></div>
            <div class="kpi"><div class="kpi-val">${fmtNum(pp.total_failed)}</div><div class="kpi-lbl">Failed</div></div>
          </div>
          <div class="meta-strip">
            <span>Processed: <strong>${fmtNum(pp.total_processed)}</strong></span>
            <span>Reviews: <strong>${fmtNum(pp.total_reviews)}</strong></span>
            <span>Last tick: <strong>${esc(relTime(pp.last_run_at))}</strong></span>
          </div>
          <ul class="list">${ppRecentHtml}</ul>
        </article>
      `;

      const acctSummary = Object.entries(ir.bookmark_accounts || {})
        .map(([k, v]) => `${k}: ${fmtNum(v.tweets_seen)} seen (${fmtNum(v.unique_added)} new)`)
        .join(" &middot; ");

      const pilotsHtml = (ir.top_pilots || []).map((p, idx) => `
        <li>
          <div class="item-main">
            <div class="item-title">#${idx + 1} ${esc(p.id)}</div>
            <div class="item-sub">${esc(p.title.slice(0, 88))}${p.title.length > 88 ? "..." : ""}</div>
          </div>
          <div class="item-right">
            <span class="badge ${p.promoted ? 'ok' : 'info'}">${p.promoted ? 'PILOT' : 'CRISP'} ${p.composite_score !== null && p.composite_score !== undefined ? Number(p.composite_score).toFixed(1) : '-'}</span>
            <span>TAM ${p.tam_score !== null && p.tam_score !== undefined ? Number(p.tam_score).toFixed(0) : '-'}</span>
          </div>
        </li>
      `).join("") || '<li><div class="item-sub">No pilots queued.</div></li>';

      const ideasCard = `
        <article class="card">
          <div class="card-head">
            <div>
              <div class="card-title">Ideas Runner (Triage)</div>
              <div class="card-subtitle">${esc(ir.label)}</div>
            </div>
            ${launchdBadge(ir.launchd)}
          </div>
          <div class="kpi-row cols-3">
            <div class="kpi"><div class="kpi-val">${fmtNum(ir.total_candidates)}</div><div class="kpi-lbl">Candidates</div></div>
            <div class="kpi"><div class="kpi-val">${fmtNum(ir.crisp_autonomous)}</div><div class="kpi-lbl">Crisp Auto</div></div>
            <div class="kpi"><div class="kpi-val">${esc(relTime(ir.last_run_at))}</div><div class="kpi-lbl">Last Run</div></div>
          </div>
          ${acctSummary ? '<div class="meta-strip"><span>' + acctSummary + '</span></div>' : ''}
          <ul class="list">${pilotsHtml}</ul>
        </article>
      `;

      document.getElementById("workers-grid").innerHTML = auditCard + factoryCard + ppCard + ideasCard;
    }

    function renderX(x) {
      document.getElementById("x-account-label").textContent = x.account || "@rpinho_sci";
      const pct = Math.min(100, Math.round((x.cold_replies_24h / Math.max(1, x.cold_reply_limit_24h)) * 100));
      const fillClass = pct >= 90 ? "err" : (pct >= 70 ? "warn" : "");
      const minsSince = x.minutes_since_last_cold_reply !== null && x.minutes_since_last_cold_reply !== undefined
        ? x.minutes_since_last_cold_reply + "m ago"
        : "none";
      const cooldownText = x.cooldown_remaining_min > 0
        ? `Cooldown: ${x.cooldown_remaining_min}m left`
        : "Ready to reply (>=10m gap met)";

      const postsHtml = (x.latest_posts || []).map(p => `
        <li>
          <div class="item-main">
            <div class="item-title">
              ${p.url ? `<a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.topic || p.tweet_id)}</a>` : esc(p.topic || p.tweet_id)}
            </div>
            <div class="item-sub mono">${esc(p.posted_at_utc)} &middot; ${esc(relTime(p.posted_at_utc))}</div>
          </div>
          <div class="item-right">
            ${postTypeBadge(p.type)}
          </div>
        </li>
      `).join("") || '<li><div class="item-sub">No recent posts recorded.</div></li>';

      document.getElementById("x-card").innerHTML = `
        <div class="meter-wrap">
          <div class="meter-top">
            <div>
              <span class="meter-big">${fmtNum(x.cold_replies_24h)} / ${fmtNum(x.cold_reply_limit_24h)}</span>
              <span class="item-sub" style="margin-left:8px;">cold replies in rolling 24h</span>
            </div>
            <span class="badge ${x.cold_replies_remaining > 5 ? 'ok' : (x.cold_replies_remaining > 0 ? 'warn' : 'err')}">
              ${fmtNum(x.cold_replies_remaining)} slots left
            </span>
          </div>
          <div class="bar-track"><div class="bar-fill ${fillClass}" style="width:${pct}%"></div></div>
        </div>
        <div class="meta-strip">
          <span>Last cold reply: <strong>${esc(minsSince)}</strong></span>
          <span>Status: <strong>${esc(cooldownText)}</strong></span>
        </div>
        <ul class="list">${postsHtml}</ul>
      `;
    }

    function renderQueue(q) {
      document.getElementById("queue-updated").textContent = "Updated " + relTime(q.updated_at);
      const itemsHtml = (q.top_items || []).map((it, idx) => {
        const isReady = String(it.ready_to_publish).toUpperCase() === "YES";
        const score = it.overall_virality !== null && it.overall_virality !== undefined
          ? Number(it.overall_virality).toFixed(1)
          : (it.x_score !== null && it.x_score !== undefined ? Number(it.x_score).toFixed(1) : "-");
        return `
          <li>
            <div class="item-main">
              <div class="item-title">#${idx + 1} ${esc(it.title)}</div>
              <div class="item-sub">
                <span class="mono">${esc(it.status)}</span>
                ${it.whats_missing ? ' &middot; ' + esc(it.whats_missing.slice(0, 95)) + (it.whats_missing.length > 95 ? '...' : '') : ''}
              </div>
            </div>
            <div class="item-right">
              <span class="badge ${isReady ? 'ok' : 'muted'}">Ready: ${isReady ? 'YES' : 'NO'}</span>
              <span>Score ${esc(score)}</span>
            </div>
          </li>
        `;
      }).join("") || '<li><div class="item-sub">No unpublished items in backlog.</div></li>';

      document.getElementById("queue-card").innerHTML = `
        <div class="kpi-row">
          <div class="kpi"><div class="kpi-val">${fmtNum(q.ready_yes)}</div><div class="kpi-lbl">Ready: YES</div></div>
          <div class="kpi"><div class="kpi-val">${fmtNum(q.awaiting_author)}</div><div class="kpi-lbl">Awaiting Author</div></div>
          <div class="kpi"><div class="kpi-val">${fmtNum(q.total_unpublished)}</div><div class="kpi-lbl">Unpublished</div></div>
          <div class="kpi"><div class="kpi-val">${fmtNum(q.total_published)}</div><div class="kpi-lbl">Published</div></div>
        </div>
        <ul class="list">${itemsHtml}</ul>
      `;
    }

    function fmtCountdown(sec) {
      const s = Math.max(0, Math.floor(Number(sec) || 0));
      if (s <= 0) return "DUE NOW";
      const h = Math.floor(s / 3600);
      const m = Math.floor((s % 3600) / 60);
      const r = s % 60;
      if (h > 0) return h + "h " + String(m).padStart(2, "0") + "m " + String(r).padStart(2, "0") + "s";
      return m + "m " + String(r).padStart(2, "0") + "s";
    }

    let pqNextSlotMs = null;

    function renderPublishQueue(pq) {
      if (!pq) return;
      document.getElementById("pq-updated").textContent =
        "Dispatcher: " + ((pq.dispatcher_launchd && pq.dispatcher_launchd.state) || "unknown") +
        " · Updated " + relTime(pq.updated_at);

      pqNextSlotMs = pq.next_slot_at ? new Date(pq.next_slot_at).getTime() : null;
      const modeBadge = pq.auto_publish
        ? '<span class="badge ok">AUTO-PUBLISH</span>'
        : '<span class="badge info">HUMAN-IN-THE-LOOP</span>';
      const holdBadge = pq.hold
        ? '<span class="badge warn">HOLD: ' + esc(pq.hold.reason || "active") + '</span>'
        : '<span class="badge ok">HOLD: NONE</span>';
      const dispBadge = launchdBadge(pq.dispatcher_launchd);

      const pending = pq.pending_approvals || [];
      const pendingHtml = pending.map((sig) => {
        const plats = (sig.platforms || ["x"]).join(", ");
        const links = [sig.github_url, sig.zenodo_doi && !String(sig.zenodo_doi).startsWith("PENDING") ? sig.zenodo_doi : ""]
          .filter(Boolean)
          .map((u) => '<span class="mono">' + esc(u) + '</span>')
          .join(" &middot; ");
        return `
          <div class="signal-alert">
            <div class="signal-alert-head">
              <span class="badge warn">PENDING APPROVAL SIGNAL</span>
              <span class="mono" style="font-size:11.5px;">${esc(sig.id)} &middot; ${esc(plats)}</span>
            </div>
            <div class="signal-alert-title">${esc(sig.title || sig.id)}</div>
            <div class="signal-alert-body">${esc((sig.post1_text || "").slice(0, 360))}${(sig.post1_text || "").length > 360 ? "..." : ""}</div>
            ${links ? '<div class="item-sub">' + links + '</div>' : ''}
          </div>
        `;
      }).join("");

      const ready = pq.ready_packets || [];
      const readyHtml = ready.map((pkt) => {
        const plats = (pkt.platforms || ["x"]).join(", ");
        return `
          <li>
            <div class="item-main">
              <div class="item-title">#${fmtNum(pkt.slot)} ${esc(pkt.title)}</div>
              <div class="item-sub">
                <span class="mono">${esc(pkt.id)}</span>
                &middot; platforms: <span class="mono">${esc(plats)}</span>
                &middot; source: <span class="mono">${esc(pkt.source_factory)}</span>
              </div>
            </div>
            <div class="item-right">
              <span class="badge ok">READY</span>
              <span>prio ${fmtNum(pkt.priority)}</span>
            </div>
          </li>
        `;
      }).join("") || '<li><div class="item-sub">No READY packets queued.</div></li>';

      document.getElementById("pq-card").innerHTML = `
        ${pendingHtml}
        <div class="card-head" style="flex-wrap:wrap;">
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
            ${modeBadge}
            ${holdBadge}
          </div>
          ${dispBadge}
        </div>
        <div class="kpi-row">
          <div class="kpi"><div class="kpi-val" id="pq-countdown">${esc(fmtCountdown(pq.seconds_until_next_slot))}</div><div class="kpi-lbl">Next 3h Slot</div></div>
          <div class="kpi"><div class="kpi-val">${fmtNum(pending.length)}</div><div class="kpi-lbl">Pending Approval</div></div>
          <div class="kpi"><div class="kpi-val">${fmtNum(ready.length)}</div><div class="kpi-lbl">Ready Queued</div></div>
          <div class="kpi"><div class="kpi-val">${fmtNum((pq.counts && pq.counts.PUBLISHED) || 0)}</div><div class="kpi-lbl">Published</div></div>
        </div>
        <div class="meta-strip">
          <span>Cadence: <strong>${esc(pq.cadence_hours)}h</strong></span>
          <span>Last published: <strong>${esc(relTime(pq.last_published_at))}</strong></span>
          <span>Next slot UTC: <strong>${esc(pq.next_slot_at || "now")}</strong></span>
        </div>
        <ul class="list">${readyHtml}</ul>
      `;
    }

    async function loadTelemetry() {
      const dot = document.getElementById("live-dot");
      const txt = document.getElementById("live-text");
      try {
        const res = await fetch("/api/telemetry", { cache: "no-store" });
        if (!res.ok) throw new Error("HTTP " + res.status);
        const data = await res.json();
        renderPublishQueue(data.publish_queue);
        renderWorkers(data.workers);
        renderX(data.x_distribution);
        renderQueue(data.release_queue);
        lastFetchOk = true;
        countdown = REFRESH_SECONDS;
        dot.className = "dot";
        const hhmmss = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
        txt.textContent = "Live " + hhmmss + " (" + countdown + "s)";
        document.getElementById("footer-meta").textContent =
          `Host ${data.host} \u00b7 Auto-refresh every 30s \u00b7 /api/telemetry`;
      } catch (err) {
        lastFetchOk = false;
        dot.className = "dot err";
        txt.textContent = "Error: " + err.message;
      }
    }

    function applyTheme(theme) {
      document.documentElement.setAttribute("data-theme", theme);
      const btn = document.getElementById("theme-btn");
      btn.innerHTML = theme === "dark" ? "&#9790; Dark" : "&#9728; Light";
      try { localStorage.setItem("telemetry-theme", theme); } catch (_) {}
    }

    (function init() {
      let saved = "light";
      try {
        const stored = localStorage.getItem("telemetry-theme");
        if (stored === "dark" || stored === "light") saved = stored;
      } catch (_) {}
      applyTheme(saved);

      document.getElementById("theme-btn").addEventListener("click", () => {
        const cur = document.documentElement.getAttribute("data-theme") || "light";
        applyTheme(cur === "dark" ? "light" : "dark");
      });
      document.getElementById("refresh-btn").addEventListener("click", () => {
        loadTelemetry();
      });

      loadTelemetry();
      setInterval(() => {
        countdown -= 1;
        if (countdown <= 0) {
          loadTelemetry();
        } else if (lastFetchOk) {
          const txt = document.getElementById("live-text");
          const base = txt.textContent.replace(/\s*\(\d+s\)$/, "");
          txt.textContent = base + " (" + countdown + "s)";
        }
        if (pqNextSlotMs !== null) {
          const cdEl = document.getElementById("pq-countdown");
          if (cdEl) {
            cdEl.textContent = fmtCountdown((pqNextSlotMs - Date.now()) / 1000);
          }
        }
      }, 1000);
      if ("serviceWorker" in navigator) {
        navigator.serviceWorker.register("/sw.js").catch(() => {});
      }
    })();
  </script>
</body>
</html>
"""


def _build_pwa_icon_png(size: int) -> bytes:
    """Render a crisp Warm Editorial PWA icon PNG in pure Python stdlib."""
    import struct
    import zlib

    bg = (28, 25, 23, 255)      # #1C1917 espresso frame
    cream = (250, 247, 242, 255) # #FAF7F2 warm editorial paper
    amber = (180, 83, 9, 255)    # #B45309 accent
    green = (21, 128, 61, 255)   # #15803D live dot
    ink = (28, 25, 23, 255)

    pad = size // 10
    radius = size // 6
    rows = []
    # Three rising telemetry bars + live green pulse dot
    bar_specs = [
        (0.24, 0.36, 0.56, 0.76, ink),
        (0.44, 0.56, 0.42, 0.76, ink),
        (0.64, 0.76, 0.26, 0.76, amber),
    ]
    dot_cx, dot_cy, dot_r2 = 0.29 * size, 0.30 * size, (0.075 * size) ** 2

    for y in range(size):
        row = bytearray([0])  # filter type 0
        for x in range(size):
            # Inner rounded cream card
            in_card = pad <= x < size - pad and pad <= y < size - pad
            if in_card:
                dx = max(pad + radius - x, 0, x - (size - pad - radius - 1))
                dy = max(pad + radius - y, 0, y - (size - pad - radius - 1))
                if dx * dx + dy * dy > radius * radius:
                    in_card = False
            px = cream if in_card else bg
            if in_card:
                if (x - dot_cx) ** 2 + (y - dot_cy) ** 2 <= dot_r2:
                    px = green
                else:
                    fx, fy = x / size, y / size
                    for x0, x1, y0, y1, col in bar_specs:
                        if x0 <= fx <= x1 and y0 <= fy <= y1:
                            px = col
                            break
            row.extend(px)
        rows.append(bytes(row))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    idat = zlib.compress(b"".join(rows), 9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


PWA_ICON_192 = _build_pwa_icon_png(192)
PWA_ICON_512 = _build_pwa_icon_png(512)
PWA_MANIFEST = json.dumps(
    {
        "name": "Harness Telemetry",
        "short_name": "Telemetry",
        "description": "Live autonomous research harness telemetry dashboard",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#FAF7F2",
        "theme_color": "#FAF7F2",
        "icons": [
            {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
            {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
        ],
    },
    indent=2,
).encode("utf-8")
PWA_SW_JS = (
    b"self.addEventListener('install', (e) => { self.skipWaiting(); });\n"
    b"self.addEventListener('activate', (e) => { e.waitUntil(self.clients.claim()); });\n"
    b"self.addEventListener('fetch', (e) => { e.respondWith(fetch(e.request)); });\n"
)


class TelemetryHandler(BaseHTTPRequestHandler):
    server_version = "HarnessTelemetry/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        # Keep launchd logs quiet except for errors.
        pass

    def _send_bytes(self, status: int, content_type: str, payload: bytes, head_only: bool = False) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.end_headers()
        if not head_only:
            self.wfile.write(payload)

    def _handle(self, head_only: bool = False) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        if path == "/":
            self._send_bytes(
                HTTPStatus.OK,
                "text/html; charset=utf-8",
                DASHBOARD_HTML.encode("utf-8"),
                head_only=head_only,
            )
            return
        if path == "/api/telemetry":
            body = json.dumps(collect_telemetry(), indent=2).encode("utf-8")
            self._send_bytes(
                HTTPStatus.OK,
                "application/json; charset=utf-8",
                body,
                head_only=head_only,
            )
            return
        if path == "/manifest.webmanifest":
            self._send_bytes(
                HTTPStatus.OK,
                "application/manifest+json; charset=utf-8",
                PWA_MANIFEST,
                head_only=head_only,
            )
            return
        if path == "/sw.js":
            self._send_bytes(
                HTTPStatus.OK,
                "application/javascript; charset=utf-8",
                PWA_SW_JS,
                head_only=head_only,
            )
            return
        if path == "/icon-192.png":
            self._send_bytes(
                HTTPStatus.OK,
                "image/png",
                PWA_ICON_192,
                head_only=head_only,
            )
            return
        if path == "/icon-512.png":
            self._send_bytes(
                HTTPStatus.OK,
                "image/png",
                PWA_ICON_512,
                head_only=head_only,
            )
            return
        if path == "/health":
            body = json.dumps({"ok": True, "timestamp_utc": iso_utc()}).encode("utf-8")
            self._send_bytes(
                HTTPStatus.OK,
                "application/json; charset=utf-8",
                body,
                head_only=head_only,
            )
            return
        body = json.dumps({"error": "not_found", "path": parsed.path}).encode("utf-8")
        self._send_bytes(
            HTTPStatus.NOT_FOUND,
            "application/json; charset=utf-8",
            body,
            head_only=head_only,
        )

    def do_GET(self) -> None:
        self._handle(head_only=False)

    def do_HEAD(self) -> None:
        self._handle(head_only=True)


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Autonomous Harness Telemetry Dashboard")
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"Bind port (default: {DEFAULT_PORT})")
    parser.add_argument("--dump-json", action="store_true", help="Print telemetry JSON to stdout and exit")
    args = parser.parse_args(argv)

    if args.dump_json:
        print(json.dumps(collect_telemetry(), indent=2))
        return 0

    server = ReusableThreadingHTTPServer((args.host, args.port), TelemetryHandler)
    print(f"[{iso_utc()}] Telemetry dashboard listening on http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
