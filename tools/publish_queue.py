#!/usr/bin/env python3
"""Canonical 3-Hour Cadence Publish Queue & Kafka-Style Approval Signal Bus.

Ensures no autonomous factory output ever dies silently on disk:
  - State files live in `~/.local/state/rstack/` (override via `RSTACK_STATE_DIR`
    or `--state-dir`):
      * `publish_queue.json`: ordered queue of launch packets plus global
        cadence/mode/hold config (`cadence_hours: 3.0`, `auto_publish: false`,
        `hold: null`, `last_published_at`).
      * `pending_approvals.json`: Kafka-style signal file (empty `[]` when idle;
        populated with the single next due `PENDING_APPROVAL` packet whenever
        `>= 3h` has elapsed since effective `last_published_at`, `hold` is null,
        and a `READY` packet exists).
  - Every `enqueue` is strictly gated by:
      1. `tools/editorial_lint.py` (Post 1 plain-English + zero em dashes + PII)
      2. `tools/launch_postflight_gate.py --draft-text` (GitHub + Zenodo DOI)
      3. `tools/story_preservation_gate.py` (immutable `STORY_CONTRACT` guard when present)
  - Peer outreach is advisory unless required by the packet or enqueue flag.
    Record `peer_outreach` with status "contacted" and a list of contacts, or
    "not_needed" and a reason. These details stay out of the public draft.
  - Exposes `enqueue_verified_artifact(...)` so autonomous factories
    (`audit_worker.py`, `disease_rct_factory.py`) run `egress-gate` and enqueue
    verified outputs automatically.

Pure Python 3.10+ standard library only (zero external dependencies).
"""

from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(os.environ.get("RSTACK_ROOT", str(TOOLS_DIR.parent)))

DEFAULT_STATE_DIR = Path(
    os.environ.get(
        "RSTACK_STATE_DIR",
        str(Path.home() / ".local" / "state" / "rstack"),
    )
)
DEFAULT_LEDGER_PATH = Path(
    os.environ.get(
        "RSTACK_PUBLISHED_LEDGER",
        str(REPO_ROOT / "state" / "rpinho_sci_published_ledger.json"),
    )
)

EDITORIAL_LINT_SCRIPT = TOOLS_DIR / "editorial_lint.py"
LAUNCH_POSTFLIGHT_SCRIPT = TOOLS_DIR / "launch_postflight_gate.py"

if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import story_preservation_gate  # noqa: E402
from launch_postflight_gate import normalize_peer_outreach, peer_outreach_from_note  # noqa: E402

VALID_STATUSES = ("READY", "PENDING_APPROVAL", "PUBLISHED", "HELD", "REJECTED")
VALID_PLATFORMS = ("x", "ig_reel", "tiktok")
DEFAULT_CADENCE_HOURS = 3.0
PEER_OUTREACH_WARNING = (
    "[PEER_OUTREACH_UNCHECKED] Record peers contacted with --peer-outreach-contacted "
    "or explain why outreach is unnecessary with --peer-outreach-skip-reason."
)


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def iso_utc(ts: dt.datetime | None = None) -> str:
    target = ts or utc_now()
    return target.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso_dt(value: str | None) -> dt.datetime | None:
    if not value or not isinstance(value, str):
        return None
    raw = value.strip()
    if not raw:
        return None
    try:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        parsed = dt.datetime.fromisoformat(raw)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc)
    except ValueError:
        return None


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


class QueueLock:
    """Exclusive file lock for safe concurrent factory enqueue + launchd tick."""

    def __init__(self, state_dir: Path) -> None:
        self.lock_path = state_dir / "publish_queue.lock"
        self._fh: Any = None

    def __enter__(self) -> "QueueLock":
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = self.lock_path.open("a+", encoding="utf-8")
        fcntl.flock(self._fh.fileno(), fcntl.LOCK_EX)
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._fh is not None:
            try:
                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
            finally:
                self._fh.close()
                self._fh = None


def default_queue_state() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "cadence_hours": DEFAULT_CADENCE_HOURS,
        "auto_publish": False,
        "hold": None,
        "last_published_at": None,
        "updated_at": iso_utc(),
        "packets": [],
    }


def queue_file_path(state_dir: Path) -> Path:
    return state_dir / "publish_queue.json"


def signals_file_path(state_dir: Path) -> Path:
    return state_dir / "pending_approvals.json"


def load_queue(state_dir: Path) -> dict[str, Any]:
    qpath = queue_file_path(state_dir)
    if not qpath.is_file():
        return default_queue_state()
    try:
        data = json.loads(qpath.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return default_queue_state()
    except Exception:
        return default_queue_state()
    base = default_queue_state()
    base.update(data)
    if not isinstance(base.get("packets"), list):
        base["packets"] = []
    if not isinstance(base.get("cadence_hours"), (int, float)) or float(base["cadence_hours"]) <= 0:
        base["cadence_hours"] = DEFAULT_CADENCE_HOURS
    return base


def save_queue(state_dir: Path, queue: dict[str, Any]) -> None:
    queue["updated_at"] = iso_utc()
    _atomic_write_json(queue_file_path(state_dir), queue)


def load_signals(state_dir: Path) -> list[dict[str, Any]]:
    spath = signals_file_path(state_dir)
    if not spath.is_file():
        return []
    try:
        data = json.loads(spath.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def sync_signals_file(state_dir: Path, queue: dict[str, Any]) -> list[dict[str, Any]]:
    pending = [
        p for p in queue.get("packets", [])
        if isinstance(p, dict) and str(p.get("status") or "").upper() == "PENDING_APPROVAL"
    ]
    _atomic_write_json(signals_file_path(state_dir), pending)
    return pending


def latest_ledger_root_published_at(ledger_path: Path | None) -> dt.datetime | None:
    """Return latest root launch timestamp from rpinho_sci_published_ledger.json."""
    if not ledger_path or not ledger_path.is_file():
        return None
    try:
        data = json.loads(ledger_path.read_text(encoding="utf-8"))
    except Exception:
        return None

    items: list[dict[str, Any]] = []
    if isinstance(data, dict):
        for key in ("posts", "tweets"):
            val = data.get(key)
            if isinstance(val, list):
                items.extend(x for x in val if isinstance(x, dict))
    elif isinstance(data, list):
        items = [x for x in data if isinstance(x, dict)]

    latest: dt.datetime | None = None
    for item in items:
        post_type = str(item.get("type") or "").lower()
        if post_type in ("cold_reply", "own_thread_reply", "own_thread_crosslink", "solicited_reply", "reply"):
            continue
        if item.get("in_reply_to") or item.get("in_reply_to_user_id"):
            continue
        refs = item.get("referenced_tweets") or []
        if isinstance(refs, list) and any(
            isinstance(r, dict) and str(r.get("type") or "").lower() == "replied_to"
            for r in refs
        ):
            continue
        # Ignore bare self-QT cross-links whose entire text is a single x.com URL
        text = str(item.get("text") or "").strip()
        if text.startswith("https://x.com/") and " " not in text:
            continue
        raw_ts = item.get("posted_at") or item.get("created_at") or item.get("timestamp")
        parsed = parse_iso_dt(raw_ts)
        if parsed and (latest is None or parsed > latest):
            latest = parsed
    return latest


def effective_last_published_at(
    queue: dict[str, Any],
    ledger_path: Path | None = None,
) -> dt.datetime | None:
    candidates: list[dt.datetime] = []
    q_ts = parse_iso_dt(queue.get("last_published_at"))
    if q_ts:
        candidates.append(q_ts)
    for pkt in queue.get("packets", []):
        if isinstance(pkt, dict) and str(pkt.get("status") or "").upper() == "PUBLISHED":
            p_ts = parse_iso_dt(pkt.get("published_at"))
            if p_ts:
                candidates.append(p_ts)
    ledger_ts = latest_ledger_root_published_at(ledger_path)
    if ledger_ts:
        candidates.append(ledger_ts)
    return max(candidates) if candidates else None


def _ready_sort_key(pkt: dict[str, Any]) -> tuple[int, str, str]:
    try:
        prio = int(pkt.get("priority", 0))
    except (TypeError, ValueError):
        prio = 0
    created = str(pkt.get("created_at") or "")
    pid = str(pkt.get("id") or "")
    return (-prio, created, pid)


def ordered_ready_packets(queue: dict[str, Any]) -> list[dict[str, Any]]:
    ready = [
        p for p in queue.get("packets", [])
        if isinstance(p, dict) and str(p.get("status") or "").upper() == "READY"
    ]
    return sorted(ready, key=_ready_sort_key)


def _normalize_packet(raw: dict[str, Any]) -> dict[str, Any]:
    pid = str(raw.get("id") or "").strip()
    title = str(raw.get("title") or pid).strip()
    platforms_raw = raw.get("platforms") or ["x"]
    if isinstance(platforms_raw, str):
        platforms_raw = [x.strip() for x in platforms_raw.split(",") if x.strip()]
    platforms = [str(p).strip().lower() for p in platforms_raw if str(p).strip()]
    if not platforms:
        platforms = ["x"]

    try:
        priority = int(raw.get("priority", 50))
    except (TypeError, ValueError):
        priority = 50

    status = str(raw.get("status") or "READY").strip().upper()
    if status not in VALID_STATUSES:
        status = "READY"

    return {
        "id": pid,
        "title": title,
        "priority": priority,
        "status": status,
        "platforms": platforms,
        "post1_text": str(raw.get("post1_text") or "").strip(),
        "reply1_text": str(raw.get("reply1_text") or "").strip(),
        "media_16x9": str(raw.get("media_16x9") or "").strip(),
        "media_9x16": str(raw.get("media_9x16") or "").strip(),
        "card_png": str(raw.get("card_png") or "").strip(),
        "github_url": str(raw.get("github_url") or "").strip(),
        "zenodo_doi": str(raw.get("zenodo_doi") or "").strip(),
        "dex_pr_url": str(raw.get("dex_pr_url") or "").strip(),
        "prior_same_topic_id": str(raw.get("prior_same_topic_id") or "").strip(),
        "source_factory": str(raw.get("source_factory") or "manual").strip(),
        "created_at": str(raw.get("created_at") or iso_utc()),
        "approved_at": raw.get("approved_at"),
        "published_at": raw.get("published_at"),
        "published_urls": raw.get("published_urls") if isinstance(raw.get("published_urls"), dict) else {},
        "no_github": bool(raw.get("no_github", False)),
        "no_zenodo": bool(raw.get("no_zenodo", False)),
        "peer_outreach": normalize_peer_outreach(raw.get("peer_outreach")),
        "require_peer_outreach_check": raw.get("require_peer_outreach_check") is True,
        "story_contract": raw.get("story_contract") if isinstance(raw.get("story_contract"), dict) else None,
        "story_contract_path": str(raw.get("story_contract_path") or "").strip(),
        "owner_override": bool(raw.get("owner_override", False)),
    }


def run_packet_gates(
    packet: dict[str, Any],
    *,
    no_github: bool = False,
    no_zenodo: bool = False,
    require_peer_outreach_check: bool = False,
) -> tuple[bool, list[str], dict[str, Any]]:
    """Run deterministic 0-LLM gates before a packet can enter publish_queue.json."""
    errors: list[str] = []
    details: dict[str, Any] = {}

    if not packet.get("id"):
        errors.append("MISSING_ID: packet must define a non-empty 'id'")
    if not packet.get("post1_text"):
        errors.append("MISSING_POST1_TEXT: packet must define non-empty 'post1_text'")

    bad_platforms = [p for p in packet.get("platforms", []) if p not in VALID_PLATFORMS]
    if bad_platforms:
        errors.append(f"INVALID_PLATFORMS: unsupported platforms {bad_platforms} (allowed: {list(VALID_PLATFORMS)})")

    if require_peer_outreach_check or packet.get("require_peer_outreach_check") is True:
        if normalize_peer_outreach(packet.get("peer_outreach")) is None:
            errors.append(PEER_OUTREACH_WARNING)

    if errors:
        return False, errors, details

    # 1. editorial_lint.py on post1_text (--mode post1)
    if EDITORIAL_LINT_SCRIPT.is_file():
        # Only enqueue may request a decision, once all packet gates pass.
        lint_env = {**os.environ, "RSTACK_USE_DECISION_API": "0"}
        proc = subprocess.run(
            [sys.executable, str(EDITORIAL_LINT_SCRIPT), "--mode", "post1", "--json", "--text", packet["post1_text"]],
            env=lint_env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        details["editorial_lint_post1_rc"] = proc.returncode
        if proc.returncode != 0:
            msg = (proc.stdout or proc.stderr).strip()
            errors.append(f"EDITORIAL_LINT_POST1_FAIL: {msg[:500]}")

        if packet.get("reply1_text"):
            proc_rep = subprocess.run(
                [sys.executable, str(EDITORIAL_LINT_SCRIPT), "--mode", "reply", "--json", "--text", packet["reply1_text"]],
                env=lint_env,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            details["editorial_lint_reply1_rc"] = proc_rep.returncode
            if proc_rep.returncode != 0:
                msg = (proc_rep.stdout or proc_rep.stderr).strip()
                errors.append(f"EDITORIAL_LINT_REPLY1_FAIL: {msg[:500]}")
    else:
        errors.append(f"MISSING_GATE_SCRIPT: {EDITORIAL_LINT_SCRIPT}")

    # 2. launch_postflight_gate.py --draft-text on combined draft + canonical URLs
    if LAUNCH_POSTFLIGHT_SCRIPT.is_file():
        draft_parts = [packet["post1_text"]]
        if packet.get("reply1_text"):
            draft_parts.append(packet["reply1_text"])
        if packet.get("github_url"):
            draft_parts.append(packet["github_url"])
        zenodo = packet.get("zenodo_doi") or ""
        if zenodo and not zenodo.upper().startswith("PENDING"):
            if zenodo.startswith("10.5281/"):
                draft_parts.append(f"https://doi.org/{zenodo}")
            else:
                draft_parts.append(zenodo)
        draft_blob = "\n\n".join(draft_parts) + "\n"

        eff_no_github = bool(no_github or packet.get("no_github"))
        eff_no_zenodo = bool(no_zenodo or packet.get("no_zenodo"))

        with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8", delete=False) as tf:
            tf.write(draft_blob)
            tmp_path = Path(tf.name)
        try:
            cmd = [sys.executable, str(LAUNCH_POSTFLIGHT_SCRIPT), "--draft-text", str(tmp_path)]
            if eff_no_github:
                cmd.append("--no-github")
            if eff_no_zenodo:
                cmd.append("--no-zenodo")
            proc_gate = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            details["launch_postflight_rc"] = proc_gate.returncode
            if proc_gate.returncode != 0:
                msg = (proc_gate.stdout or proc_gate.stderr).strip()
                errors.append(f"LAUNCH_POSTFLIGHT_FAIL: {msg[:500]}")
        finally:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
    else:
        errors.append(f"MISSING_GATE_SCRIPT: {LAUNCH_POSTFLIGHT_SCRIPT}")

    # 3. story_preservation_gate.py when story_contract or story_contract_path is present
    contract_obj = packet.get("story_contract")
    contract_path = packet.get("story_contract_path")
    if contract_obj is not None or contract_path:
        try:
            contract = (
                story_preservation_gate.StoryContract.from_dict(contract_obj)
                if contract_obj is not None
                else story_preservation_gate.StoryContract.from_file(contract_path)
            )
            sp_res = story_preservation_gate.check_text(
                packet["post1_text"],
                contract,
                owner_override=bool(packet.get("owner_override", False)),
            )
            details["story_preservation_rc"] = 0 if sp_res["ok"] else 1
            if not sp_res["ok"]:
                summary = "; ".join(v["message"] for v in sp_res["violations"])
                errors.append(f"STORY_PRESERVATION_FAIL: {summary}")
        except Exception as exc:
            details["story_preservation_rc"] = 1
            errors.append(f"STORY_CONTRACT_INVALID: {exc}")

    return len(errors) == 0, errors, details


def _peer_outreach_advisory(packet: dict[str, Any]) -> dict[str, Any]:
    if __package__:
        from . import decision_client
    else:
        import decision_client

    draft = "\n\n".join(filter(None, (packet["post1_text"], packet["reply1_text"])))
    result = decision_client.safe_triage(draft, context="Pre-publish peer outreach")
    if not result["available"]:
        return result
    probability = result["answers"]["needs_peer_outreach"]["noul"]
    return {"available": True, "probability": probability, "recommended": probability >= 0.5}


def enqueue_packet(
    raw_packet: dict[str, Any],
    *,
    state_dir: Path = DEFAULT_STATE_DIR,
    no_github: bool = False,
    no_zenodo: bool = False,
    require_peer_outreach_check: bool = False,
    story_contract: dict[str, Any] | None = None,
    story_contract_path: str = "",
    replace: bool = False,
    use_decision_api: bool = False,
) -> dict[str, Any]:
    packet = _normalize_packet(raw_packet)
    packet["status"] = "READY"
    if require_peer_outreach_check:
        packet["require_peer_outreach_check"] = True

    ok, errors, gate_details = run_packet_gates(
        packet,
        no_github=no_github,
        no_zenodo=no_zenodo,
    )
    if not ok:
        return {
            "ok": False,
            "id": packet.get("id"),
            "errors": errors,
            "gate_details": gate_details,
        }

    packet["gate_results"] = {
        "passed": True,
        "checked_at": iso_utc(),
        **gate_details,
    }

    if packet["peer_outreach"] is None and (use_decision_api or os.getenv("RSTACK_USE_DECISION_API") == "1"):
        packet["peer_outreach_advisory"] = _peer_outreach_advisory(packet)

    with QueueLock(state_dir):
        queue = load_queue(state_dir)
        packets: list[dict[str, Any]] = queue["packets"]
        existing_idx = next(
            (i for i, p in enumerate(packets) if isinstance(p, dict) and p.get("id") == packet["id"]),
            None,
        )
        if existing_idx is not None:
            existing_status = str(packets[existing_idx].get("status") or "").upper()
            if existing_status == "PUBLISHED":
                return {
                    "ok": False,
                    "id": packet["id"],
                    "errors": [f"ALREADY_PUBLISHED: packet '{packet['id']}' is already PUBLISHED"],
                }
            if not replace:
                return {
                    "ok": False,
                    "id": packet["id"],
                    "errors": [f"DUPLICATE_ID: packet '{packet['id']}' already exists (pass --replace to overwrite)"],
                }
            packets[existing_idx] = packet
        else:
            packets.append(packet)

        save_queue(state_dir, queue)
        sync_signals_file(state_dir, queue)

    result = {
        "ok": True,
        "id": packet["id"],
        "status": packet["status"],
        "priority": packet["priority"],
        "gate_details": gate_details,
    }
    if "peer_outreach_advisory" in packet:
        result["peer_outreach_advisory"] = packet["peer_outreach_advisory"]
        result["peer_outreach_warning"] = PEER_OUTREACH_WARNING
    return result


def preempt_packet(
    packet_id: str,
    *,
    state_dir: Path = DEFAULT_STATE_DIR,
) -> dict[str, Any]:
    with QueueLock(state_dir):
        queue = load_queue(state_dir)
        packets = queue["packets"]
        target = next((p for p in packets if isinstance(p, dict) and p.get("id") == packet_id), None)
        if target is None:
            return {"ok": False, "error": f"NOT_FOUND: packet '{packet_id}' not in queue"}
        status = str(target.get("status") or "").upper()
        if status not in ("READY", "HELD"):
            return {"ok": False, "error": f"INVALID_STATE: cannot preempt packet in status '{status}'"}

        max_prio = max(
            (int(p.get("priority", 0)) for p in packets if isinstance(p, dict)),
            default=0,
        )
        target["priority"] = max(max_prio + 10, int(target.get("priority", 0)) + 10)
        target["status"] = "READY"
        target["preempted_at"] = iso_utc()

        # Move to front of list for clarity
        packets.remove(target)
        packets.insert(0, target)
        save_queue(state_dir, queue)
        sync_signals_file(state_dir, queue)

    return {
        "ok": True,
        "id": packet_id,
        "priority": target["priority"],
        "status": target["status"],
    }


def set_hold(
    reason: str,
    *,
    state_dir: Path = DEFAULT_STATE_DIR,
) -> dict[str, Any]:
    clean_reason = reason.strip()
    if not clean_reason:
        return {"ok": False, "error": "MISSING_REASON: --reason must be non-empty"}
    with QueueLock(state_dir):
        queue = load_queue(state_dir)
        queue["hold"] = {
            "reason": clean_reason,
            "set_at": iso_utc(),
        }
        save_queue(state_dir, queue)
    return {"ok": True, "hold": queue["hold"]}


def clear_hold(*, state_dir: Path = DEFAULT_STATE_DIR) -> dict[str, Any]:
    with QueueLock(state_dir):
        queue = load_queue(state_dir)
        queue["hold"] = None
        save_queue(state_dir, queue)
    return {"ok": True, "hold": None}


def set_last_published(
    timestamp_iso: str,
    *,
    state_dir: Path = DEFAULT_STATE_DIR,
) -> dict[str, Any]:
    parsed = parse_iso_dt(timestamp_iso)
    if parsed is None:
        return {"ok": False, "error": f"INVALID_TIMESTAMP: '{timestamp_iso}'"}
    norm = iso_utc(parsed)
    with QueueLock(state_dir):
        queue = load_queue(state_dir)
        queue["last_published_at"] = norm
        save_queue(state_dir, queue)
    return {"ok": True, "last_published_at": norm}


def tick_queue(
    *,
    state_dir: Path = DEFAULT_STATE_DIR,
    ledger_path: Path | None = DEFAULT_LEDGER_PATH,
    auto_publish: bool = False,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Advance queue by one 15-min dispatcher tick.

    Promotes the top READY packet to PENDING_APPROVAL and writes it to
    `pending_approvals.json` when:
      - `hold` is null
      - no packet is already in `PENDING_APPROVAL`
      - `>= cadence_hours` has elapsed since effective `last_published_at`
    """
    current = (now or utc_now()).astimezone(dt.timezone.utc)

    with QueueLock(state_dir):
        queue = load_queue(state_dir)
        cadence_hours = float(queue.get("cadence_hours", DEFAULT_CADENCE_HOURS))
        eff_auto = bool(auto_publish or queue.get("auto_publish", False))
        last_pub = effective_last_published_at(queue, ledger_path)

        pending = sync_signals_file(state_dir, queue)
        hold = queue.get("hold")

        next_slot_dt = (
            last_pub + dt.timedelta(hours=cadence_hours)
            if last_pub is not None
            else current
        )
        secs_remaining = max(0, int((next_slot_dt - current).total_seconds()))

        if hold:
            return {
                "ok": True,
                "action": "held",
                "hold": hold,
                "pending_count": len(pending),
                "ready_count": len(ordered_ready_packets(queue)),
                "last_published_at": iso_utc(last_pub) if last_pub else None,
                "next_slot_at": iso_utc(next_slot_dt),
                "seconds_until_next_slot": secs_remaining,
            }

        if pending:
            return {
                "ok": True,
                "action": "signal_already_pending",
                "pending_id": pending[0].get("id"),
                "pending_count": len(pending),
                "ready_count": len(ordered_ready_packets(queue)),
                "last_published_at": iso_utc(last_pub) if last_pub else None,
                "next_slot_at": iso_utc(next_slot_dt),
                "seconds_until_next_slot": secs_remaining,
            }

        ready = ordered_ready_packets(queue)
        if not ready:
            return {
                "ok": True,
                "action": "idle_empty_queue",
                "pending_count": 0,
                "ready_count": 0,
                "last_published_at": iso_utc(last_pub) if last_pub else None,
                "next_slot_at": iso_utc(next_slot_dt),
                "seconds_until_next_slot": secs_remaining,
            }

        if secs_remaining > 0:
            return {
                "ok": True,
                "action": "cadence_wait",
                "pending_count": 0,
                "ready_count": len(ready),
                "next_packet_id": ready[0].get("id"),
                "last_published_at": iso_utc(last_pub) if last_pub else None,
                "next_slot_at": iso_utc(next_slot_dt),
                "seconds_until_next_slot": secs_remaining,
            }

        # Slot is due! Promote top READY packet.
        chosen = ready[0]
        if eff_auto:
            chosen["status"] = "PENDING_APPROVAL"
            chosen["auto_publish_eligible"] = True
            chosen["signaled_at"] = iso_utc(current)
            save_queue(state_dir, queue)
            sync_signals_file(state_dir, queue)
            return {
                "ok": True,
                "action": "auto_publish_due",
                "mode": "AUTO-PUBLISH",
                "promoted_id": chosen["id"],
                "pending_count": 1,
                "ready_count": len(ready) - 1,
                "last_published_at": iso_utc(last_pub) if last_pub else None,
                "next_slot_at": iso_utc(next_slot_dt),
                "seconds_until_next_slot": 0,
            }

        chosen["status"] = "PENDING_APPROVAL"
        chosen["signaled_at"] = iso_utc(current)
        save_queue(state_dir, queue)
        sync_signals_file(state_dir, queue)
        return {
            "ok": True,
            "action": "promoted_to_pending_approval",
            "mode": "HUMAN-IN-THE-LOOP",
            "promoted_id": chosen["id"],
            "pending_count": 1,
            "ready_count": len(ready) - 1,
            "last_published_at": iso_utc(last_pub) if last_pub else None,
            "next_slot_at": iso_utc(next_slot_dt),
            "seconds_until_next_slot": 0,
        }


def _peer_outreach_warnings(queue: dict[str, Any]) -> list[str]:
    return [
        f"{packet.get('id')}: {PEER_OUTREACH_WARNING}"
        for packet in queue["packets"]
        if isinstance(packet, dict)
        and str(packet.get("status")).upper() in ("READY", "PENDING_APPROVAL", "HELD")
        and normalize_peer_outreach(packet.get("peer_outreach")) is None
    ]


def pop_signals(*, state_dir: Path = DEFAULT_STATE_DIR) -> list[dict[str, Any]]:
    signals = load_signals(state_dir)
    for signal in signals:
        if isinstance(signal, dict) and normalize_peer_outreach(signal.get("peer_outreach")) is None:
            signal["peer_outreach_warning"] = PEER_OUTREACH_WARNING
    return signals


def mark_published(
    packet_id: str,
    *,
    urls: dict[str, Any] | None = None,
    state_dir: Path = DEFAULT_STATE_DIR,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    ts = iso_utc(now or utc_now())
    with QueueLock(state_dir):
        queue = load_queue(state_dir)
        target = next(
            (p for p in queue["packets"] if isinstance(p, dict) and p.get("id") == packet_id),
            None,
        )
        if target is None:
            return {"ok": False, "error": f"NOT_FOUND: packet '{packet_id}' not in queue"}

        target["status"] = "PUBLISHED"
        if not target.get("approved_at"):
            target["approved_at"] = ts
        target["published_at"] = ts
        if urls:
            target["published_urls"] = urls
        queue["last_published_at"] = ts
        save_queue(state_dir, queue)
        sync_signals_file(state_dir, queue)

    return {
        "ok": True,
        "id": packet_id,
        "status": "PUBLISHED",
        "published_at": ts,
        "published_urls": target.get("published_urls", {}),
    }


def reject_packet(
    packet_id: str,
    *,
    reason: str = "",
    state_dir: Path = DEFAULT_STATE_DIR,
) -> dict[str, Any]:
    ts = iso_utc()
    with QueueLock(state_dir):
        queue = load_queue(state_dir)
        target = next(
            (p for p in queue["packets"] if isinstance(p, dict) and p.get("id") == packet_id),
            None,
        )
        if target is None:
            return {"ok": False, "error": f"NOT_FOUND: packet '{packet_id}' not in queue"}

        target["status"] = "REJECTED"
        target["rejected_at"] = ts
        if reason.strip():
            target["reject_reason"] = reason.strip()
        save_queue(state_dir, queue)
        sync_signals_file(state_dir, queue)

    return {"ok": True, "id": packet_id, "status": "REJECTED", "rejected_at": ts}


def compute_shipped_throughput_24h(
    queue: dict[str, Any],
    ledger_path: Path | None,
    now: dt.datetime,
) -> dict[str, Any]:
    """Count actual shipped output in the last 24h (published queue packets + X ledger posts/replies)."""
    cutoff = now - dt.timedelta(hours=24)
    packets_24h = 0
    for pkt in queue.get("packets", []):
        if isinstance(pkt, dict) and str(pkt.get("status") or "").upper() == "PUBLISHED":
            ts = parse_iso_dt(pkt.get("published_at"))
            if ts is not None and ts >= cutoff:
                packets_24h += 1

    x_roots_24h = 0
    x_replies_24h = 0
    if ledger_path and ledger_path.exists():
        try:
            ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
            seen: set[str] = set()
            for bucket in ("posts", "tweets"):
                for item in ledger.get(bucket, []) if isinstance(ledger.get(bucket), list) else []:
                    if not isinstance(item, dict):
                        continue
                    tid = str(item.get("id") or item.get("tweet_id") or "")
                    if tid and tid in seen:
                        continue
                    ts = parse_iso_dt(
                        item.get("posted_at_utc") or item.get("created_at") or item.get("timestamp")
                    )
                    if ts is not None and ts >= cutoff:
                        if tid:
                            seen.add(tid)
                        if str(item.get("type") or "").lower() == "reply" or item.get("in_reply_to"):
                            x_replies_24h += 1
                        else:
                            x_roots_24h += 1
        except (OSError, ValueError):
            pass

    return {
        "window_hours": 24,
        "published_packets": packets_24h,
        "x_roots": x_roots_24h,
        "x_replies": x_replies_24h,
        "total_shipped": packets_24h + x_roots_24h + x_replies_24h,
    }


def get_status(
    *,
    state_dir: Path = DEFAULT_STATE_DIR,
    ledger_path: Path | None = DEFAULT_LEDGER_PATH,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    current = (now or utc_now()).astimezone(dt.timezone.utc)
    queue = load_queue(state_dir)
    signals = pop_signals(state_dir=state_dir)
    cadence_hours = float(queue.get("cadence_hours", DEFAULT_CADENCE_HOURS))
    last_pub = effective_last_published_at(queue, ledger_path)
    next_slot_dt = (
        last_pub + dt.timedelta(hours=cadence_hours)
        if last_pub is not None
        else current
    )
    secs_remaining = max(0, int((next_slot_dt - current).total_seconds()))

    ready = ordered_ready_packets(queue)
    counts = {s: 0 for s in VALID_STATUSES}
    for pkt in queue.get("packets", []):
        if isinstance(pkt, dict):
            st = str(pkt.get("status") or "").upper()
            if st in counts:
                counts[st] += 1

    shipped_24h = compute_shipped_throughput_24h(queue, ledger_path, current)

    return {
        "mode": "AUTO-PUBLISH" if queue.get("auto_publish") else "HUMAN-IN-THE-LOOP",
        "auto_publish": bool(queue.get("auto_publish", False)),
        "shipped_24h": shipped_24h,
        "cadence_hours": cadence_hours,
        "hold": queue.get("hold"),
        "last_published_at": iso_utc(last_pub) if last_pub else None,
        "next_slot_at": iso_utc(next_slot_dt),
        "seconds_until_next_slot": secs_remaining,
        "counts": counts,
        "warnings": _peer_outreach_warnings(queue),
        "pending_approvals": signals,
        "ready_queue": [
            {
                "slot": idx + 1,
                "id": p.get("id"),
                "title": p.get("title"),
                "priority": p.get("priority"),
                "platforms": p.get("platforms"),
                "source_factory": p.get("source_factory"),
                "github_url": p.get("github_url"),
                "zenodo_doi": p.get("zenodo_doi"),
                "peer_outreach": p.get("peer_outreach"),
                **({"peer_outreach_advisory": p["peer_outreach_advisory"]} if "peer_outreach_advisory" in p else {}),
                "created_at": p.get("created_at"),
            }
            for idx, p in enumerate(ready)
        ],
        "state_dir": str(state_dir),
        "updated_at": queue.get("updated_at"),
    }


def _resolve_egress_gate_bin() -> str | None:
    found = shutil.which("egress-gate")
    if found:
        return found
    candidate = Path.home() / ".local" / "bin" / "egress-gate"
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return str(candidate)
    return None


def enqueue_verified_artifact(
    *,
    packet_id: str,
    title: str,
    source_factory: str,
    post1_text: str,
    reply1_text: str = "",
    artifact_path: Path | str | None = None,
    github_url: str = "",
    zenodo_doi: str = "",
    media_16x9: str = "",
    media_9x16: str = "",
    card_png: str = "",
    dex_pr_url: str = "",
    prior_same_topic_id: str = "",
    platforms: list[str] | None = None,
    priority: int = 50,
    no_github: bool = False,
    no_zenodo: bool = False,
    peer_outreach: dict[str, Any] | None = None,
    require_peer_outreach_check: bool = False,
    story_contract: dict[str, Any] | None = None,
    story_contract_path: str = "",
    replace: bool = False,
    state_dir: Path = DEFAULT_STATE_DIR,
    run_egress_gate: bool = True,
) -> dict[str, Any]:
    """Post-completion hook for autonomous factories.

    1. Runs `egress-gate` on the verified artifact (and post/reply text).
    2. Enqueues the packet through `publish_queue.py` (which enforces
       `editorial_lint.py` + `launch_postflight_gate.py --draft-text`).
    """
    if run_egress_gate:
        egress_bin = _resolve_egress_gate_bin()
        if egress_bin:
            if artifact_path is not None:
                ap = Path(artifact_path)
                if ap.exists():
                    scan = subprocess.run(
                        [egress_bin, "scan", str(ap)],
                        capture_output=True,
                        text=True,
                        timeout=60,
                        check=False,
                    )
                    if scan.returncode != 0:
                        return {
                            "ok": False,
                            "id": packet_id,
                            "stage": "egress_gate_scan",
                            "errors": [f"EGRESS_GATE_BLOCKED: {(scan.stdout or scan.stderr).strip()[:400]}"],
                        }
            combined_text = f"{post1_text}\n\n{reply1_text}\n"
            chk = subprocess.run(
                [egress_bin, "check-text"],
                input=combined_text,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if chk.returncode != 0:
                return {
                    "ok": False,
                    "id": packet_id,
                    "stage": "egress_gate_text",
                    "errors": [f"EGRESS_GATE_TEXT_BLOCKED: {(chk.stdout or chk.stderr).strip()[:400]}"],
                }

    packet = {
        "id": packet_id,
        "title": title,
        "priority": priority,
        "platforms": platforms or ["x"],
        "post1_text": post1_text,
        "reply1_text": reply1_text,
        "media_16x9": media_16x9,
        "media_9x16": media_9x16,
        "card_png": card_png,
        "github_url": github_url,
        "zenodo_doi": zenodo_doi,
        "dex_pr_url": dex_pr_url,
        "prior_same_topic_id": prior_same_topic_id,
        "source_factory": source_factory,
        "no_github": no_github,
        "no_zenodo": no_zenodo,
        "peer_outreach": peer_outreach,
        "require_peer_outreach_check": require_peer_outreach_check,
        "story_contract": story_contract,
        "story_contract_path": story_contract_path,
    }
    return enqueue_packet(
        packet,
        state_dir=state_dir,
        no_github=no_github,
        no_zenodo=no_zenodo,
        replace=replace,
    )


def _format_duration(seconds: int) -> str:
    if seconds <= 0:
        return "DUE NOW"
    hrs, rem = divmod(seconds, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs}h {mins:02d}m"
    if mins > 0:
        return f"{mins}m {secs:02d}s"
    return f"{secs}s"


def _print_status_human(st: dict[str, Any]) -> None:
    hold = st.get("hold")
    hold_str = f"HELD ({hold.get('reason')})" if isinstance(hold, dict) else "NONE"
    s24 = st.get("shipped_24h") or {}
    counts = st["counts"]
    print(f"Publish Queue Status ({st['mode']})")
    print(
        f"  Shipped Throughput (24h): {s24.get('published_packets', 0)} published packets | "
        f"{s24.get('x_roots', 0)} X roots | {s24.get('x_replies', 0)} X replies  "
        f"[WIP: READY={counts['READY']}, HELD={counts['HELD']}]"
    )
    print(f"  Cadence:         {st['cadence_hours']}h")
    print(f"  Hold:            {hold_str}")
    print(f"  Last published:  {st['last_published_at'] or 'never'}")
    print(f"  Next 3h slot:    {st['next_slot_at']} ({_format_duration(st['seconds_until_next_slot'])})")
    print(
        f"  Counts:          READY={counts['READY']}  PENDING_APPROVAL={counts['PENDING_APPROVAL']}  "
        f"PUBLISHED={counts['PUBLISHED']}  HELD={counts['HELD']}  REJECTED={counts['REJECTED']}"
    )
    for warning in st["warnings"]:
        print(f"  {warning}")
    pending = st.get("pending_approvals") or []
    if pending:
        print("  Pending Approval Signals:")
        for sig in pending:
            print(f"    [PENDING] {sig.get('id')} | {sig.get('title')} | platforms={','.join(sig.get('platforms') or [])}")
    else:
        print("  Pending Approval Signals: none ([])")

    ready = st.get("ready_queue") or []
    if ready:
        print("  Ordered READY Queue:")
        for item in ready:
            plats = ",".join(item.get("platforms") or [])
            print(
                f"    #{item['slot']} [p={item['priority']}] {item['id']} "
                f"({plats}) - {item['title']}"
            )
    else:
        print("  Ordered READY Queue: empty")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Canonical 3-Hour Cadence Publish Queue & Kafka-Style Approval Signal Bus",
    )
    parser.add_argument(
        "--state-dir",
        type=Path,
        default=DEFAULT_STATE_DIR,
        help="State directory (default: ~/.local/state/rstack)",
    )
    parser.add_argument(
        "--ledger",
        type=Path,
        default=DEFAULT_LEDGER_PATH,
        help="Path to rpinho_sci_published_ledger.json",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_enq = sub.add_parser("enqueue", help="Validate and enqueue a launch packet JSON")
    p_enq.add_argument("--packet", required=True, help="Path to packet JSON file (or '-' for stdin)")
    p_enq.add_argument("--no-github", action="store_true", help="Allow packet without github_url")
    p_enq.add_argument("--no-zenodo", action="store_true", help="Allow packet without zenodo_doi")
    p_enq.add_argument("--require-peer-outreach-check", action="store_true", help="Reject packets without a peer outreach decision")
    p_enq.add_argument("--use-decision-api", action="store_true",
                       help="Send unchecked draft text for optional peer outreach advice")
    outreach = p_enq.add_mutually_exclusive_group()
    outreach.add_argument("--peer-outreach-contacted", metavar="NAMES", help="Comma-separated names of peers contacted")
    outreach.add_argument("--peer-outreach-skip-reason", metavar="REASON", help="Why peer outreach is unnecessary")
    p_enq.add_argument("--replace", action="store_true", help="Overwrite existing non-published packet with same id")
    p_enq.add_argument("--json", action="store_true", dest="as_json")

    p_pre = sub.add_parser("preempt", help="Move a READY/HELD packet to slot #1")
    p_pre.add_argument("id", help="Packet ID to preempt")
    p_pre.add_argument("--json", action="store_true", dest="as_json")

    p_hold = sub.add_parser("hold", help="Hold the queue so tick does not promote new signals")
    p_hold.add_argument("--reason", required=True, help="Why the next slot is being held")
    p_hold.add_argument("--json", action="store_true", dest="as_json")

    p_unhold = sub.add_parser("unhold", help="Clear the queue hold")
    p_unhold.add_argument("--json", action="store_true", dest="as_json")

    p_tick = sub.add_parser("tick", help="Run one 15-min dispatcher tick")
    p_tick.add_argument("--auto-publish", action="store_true", help="Enable auto-publish mode for this tick")
    p_tick.add_argument("--now", default=None, help="Override current UTC timestamp (ISO-8601) for testing")
    p_tick.add_argument("--json", action="store_true", dest="as_json")

    p_pop = sub.add_parser("pop-signals", help="Return currently pending approval signals")
    p_pop.add_argument("--json", action="store_true", dest="as_json")

    p_pub = sub.add_parser("mark-published", help="Mark a packet as PUBLISHED and record URLs")
    p_pub.add_argument("id", help="Packet ID")
    p_pub.add_argument("--urls", default="{}", help="JSON object of live platform URLs")
    p_pub.add_argument("--json", action="store_true", dest="as_json")

    p_rej = sub.add_parser("reject", help="Reject a queued or pending packet")
    p_rej.add_argument("id", help="Packet ID")
    p_rej.add_argument("--reason", default="", help="Optional rejection reason")
    p_rej.add_argument("--json", action="store_true", dest="as_json")

    p_last = sub.add_parser("set-last-published", help="Sync last_published_at timestamp (ISO-8601)")
    p_last.add_argument("timestamp", help="ISO-8601 UTC timestamp")
    p_last.add_argument("--json", action="store_true", dest="as_json")

    p_st = sub.add_parser("status", help="Show publish queue status")
    p_st.add_argument("--json", action="store_true", dest="as_json")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    state_dir: Path = args.state_dir
    ledger_path: Path = args.ledger

    if args.command == "enqueue":
        try:
            if args.packet == "-":
                raw = json.loads(sys.stdin.read())
            else:
                raw = json.loads(Path(args.packet).read_text(encoding="utf-8"))
        except Exception as exc:
            err = {"ok": False, "errors": [f"INVALID_JSON: {exc}"]}
            print(json.dumps(err, indent=2) if args.as_json else f"FAIL: {err['errors'][0]}", file=sys.stderr)
            return 1
        if args.peer_outreach_contacted is not None:
            raw["peer_outreach"] = peer_outreach_from_note("contacted", args.peer_outreach_contacted)
        elif args.peer_outreach_skip_reason is not None:
            raw["peer_outreach"] = peer_outreach_from_note("not_needed", args.peer_outreach_skip_reason)
        res = enqueue_packet(
            raw,
            state_dir=state_dir,
            no_github=args.no_github,
            no_zenodo=args.no_zenodo,
            require_peer_outreach_check=args.require_peer_outreach_check,
            use_decision_api=args.use_decision_api,
            replace=args.replace,
        )
        if args.as_json:
            print(json.dumps(res, indent=2))
        else:
            if res["ok"]:
                print(f"ENQUEUED: {res['id']} (priority={res['priority']}, status={res['status']})")
                if "peer_outreach_advisory" in res:
                    print(res["peer_outreach_warning"], file=sys.stderr)
                    print("Peer outreach advisory:", json.dumps(res["peer_outreach_advisory"]))
            else:
                for e in res.get("errors", []):
                    print(f"REJECTED: {e}", file=sys.stderr)
        return 0 if res["ok"] else 1

    if args.command == "preempt":
        res = preempt_packet(args.id, state_dir=state_dir)
        print(json.dumps(res, indent=2) if args.as_json else (f"PREEMPTED: {res['id']} (priority={res['priority']})" if res["ok"] else f"ERROR: {res['error']}"))
        return 0 if res["ok"] else 1

    if args.command == "hold":
        res = set_hold(args.reason, state_dir=state_dir)
        print(json.dumps(res, indent=2) if args.as_json else (f"HELD: {res['hold']['reason']}" if res["ok"] else f"ERROR: {res['error']}"))
        return 0 if res["ok"] else 1

    if args.command == "unhold":
        res = clear_hold(state_dir=state_dir)
        print(json.dumps(res, indent=2) if args.as_json else "UNHELD: queue hold cleared")
        return 0

    if args.command == "tick":
        now_dt = parse_iso_dt(args.now) if args.now else None
        res = tick_queue(
            state_dir=state_dir,
            ledger_path=ledger_path,
            auto_publish=args.auto_publish,
            now=now_dt,
        )
        print(json.dumps(res, indent=2))
        return 0

    if args.command == "pop-signals":
        # Keep stdout a JSON list even when unchecked packets have not been promoted yet.
        for warning in _peer_outreach_warnings(load_queue(state_dir)):
            print(warning, file=sys.stderr)
        sigs = pop_signals(state_dir=state_dir)
        print(json.dumps(sigs, indent=2))
        return 0

    if args.command == "mark-published":
        try:
            urls = json.loads(args.urls) if args.urls else {}
            if not isinstance(urls, dict):
                raise ValueError("--urls must decode to a JSON object")
        except Exception as exc:
            print(f"ERROR: invalid --urls JSON: {exc}", file=sys.stderr)
            return 1
        res = mark_published(args.id, urls=urls, state_dir=state_dir)
        print(json.dumps(res, indent=2) if args.as_json else (f"PUBLISHED: {res['id']} at {res['published_at']}" if res["ok"] else f"ERROR: {res['error']}"))
        return 0 if res["ok"] else 1

    if args.command == "reject":
        res = reject_packet(args.id, reason=args.reason, state_dir=state_dir)
        print(json.dumps(res, indent=2) if args.as_json else (f"REJECTED: {res['id']}" if res["ok"] else f"ERROR: {res['error']}"))
        return 0 if res["ok"] else 1

    if args.command == "set-last-published":
        res = set_last_published(args.timestamp, state_dir=state_dir)
        print(json.dumps(res, indent=2) if args.as_json else (f"LAST_PUBLISHED_AT: {res['last_published_at']}" if res["ok"] else f"ERROR: {res['error']}"))
        return 0 if res["ok"] else 1

    if args.command == "status":
        st = get_status(state_dir=state_dir, ledger_path=ledger_path)
        if args.as_json:
            print(json.dumps(st, indent=2))
        else:
            _print_status_human(st)
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
