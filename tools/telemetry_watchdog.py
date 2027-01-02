#!/usr/bin/env python3
"""Production telemetry watchdog, self-healer, active email alerter & daily heartbeat.

0-LLM deterministic Python (stdlib only + local daemon_health_audit).
Monitors critical M5 daemons, M4 SSH + daemon health, disk free space, stale lockfiles,
credential presence (never logging values), and factory state freshness.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import smtplib
import socket
import subprocess
import sys
import time
from typing import Any, Callable

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

try:
    from tools import daemon_health_audit
except Exception:  # pragma: no cover - fallback when executed directly from tools/
    import daemon_health_audit  # type: ignore


DEFAULT_CRITICAL_DAEMONS = (
    "com.ricardo.science-gmail-poller",
    "com.ricardo.moonshot-factory",
    "com.ricardo.offline-algorithm",
    "com.ricardo.publish-packet-factory",
    "com.ricardo.pilot-runner",
    "com.ricardo.x-bookmark-sync",
    "com.ricardo.x-reply-poller",
    "com.ricardo.daemon-health-audit",
    "com.ricardo.publish-queue-dispatcher",
    "com.ricardo.telemetry-watchdog",
    "com.ricardo.daily-heartbeat",
)

DEFAULT_DISK_WARN_GB = 15.0
DEFAULT_DISK_CRIT_GB = 5.0
DEFAULT_LOCK_MAX_AGE_S = 7200  # 2 hours
DEFAULT_COOLDOWN_S = 14400  # 4 hours
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465


def _iso_utc(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso(ts_str: str | None) -> float | None:
    if not ts_str or not isinstance(ts_str, str):
        return None
    try:
        cleaned = ts_str.strip().replace("Z", "+00:00")
        return datetime.fromisoformat(cleaned).timestamp()
    except ValueError:
        return None


def _atomic_write_json(path: Path, payload: Any, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)
            fh.write("\n")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _append_jsonl(path: Path, record: dict[str, Any], mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, mode)
    with os.fdopen(fd, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=False) + "\n")


def _read_json(path: Path, default: Any = None) -> Any:
    try:
        if not path.is_file():
            return default
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def resolve_smtp_config(home: Path) -> dict[str, str] | None:
    """Resolve Gmail SMTP credentials and alert recipient without hardcoding personal emails."""
    cfg_dir = home / ".config/rstack"
    pw_path = cfg_dir / "gmail_app_password"
    if not pw_path.is_file():
        return None
    try:
        password = pw_path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not password:
        return None

    recipient = os.getenv("RSTACK_ALERT_EMAIL", "").strip()
    if not recipient:
        alert_path = cfg_dir / "alert_email"
        if alert_path.is_file():
            recipient = alert_path.read_text(encoding="utf-8").strip()
    if not recipient:
        alias_path = cfg_dir / "audit_from_email"
        if alias_path.is_file():
            alias = alias_path.read_text(encoding="utf-8").strip()
            recipient = re.sub(r"\+[^@]+@", "@", alias)
    if not recipient or "@" not in recipient:
        return None

    sender = recipient
    alias_path = cfg_dir / "audit_from_email"
    if alias_path.is_file():
        alias = alias_path.read_text(encoding="utf-8").strip()
        if alias and "@" in alias:
            sender = re.sub(r"\+[^@]+@", "@", alias)

    return {
        "user": sender,
        "password": password,
        "recipient": recipient,
        "host": os.getenv("RSTACK_SMTP_HOST", SMTP_HOST),
        "port": os.getenv("RSTACK_SMTP_PORT", str(SMTP_PORT)),
    }


def send_smtp_email(
    home: Path,
    subject: str,
    body: str,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Send an email via Gmail SMTP_SSL (port 465). Never logs password."""
    cfg = resolve_smtp_config(home)
    if not cfg:
        return {"sent": False, "reason": "missing_smtp_config"}
    if dry_run:
        return {
            "sent": False,
            "dry_run": True,
            "subject": subject,
            "recipient_domain": cfg["recipient"].split("@")[-1],
        }
    msg = EmailMessage()
    msg["From"] = cfg["user"]
    msg["To"] = cfg["recipient"]
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP_SSL(cfg["host"], int(cfg["port"]), timeout=30) as smtp:
            smtp.login(cfg["user"], cfg["password"])
            smtp.send_message(msg)
        return {"sent": True, "subject": subject}
    except (smtplib.SMTPException, OSError, ValueError) as exc:
        return {"sent": False, "reason": f"smtp_error:{type(exc).__name__}"}


def check_disk_space(
    paths: list[Path],
    *,
    warn_gb: float = DEFAULT_DISK_WARN_GB,
    crit_gb: float = DEFAULT_DISK_CRIT_GB,
    disk_usage_fn: Callable[[Path], Any] = shutil.disk_usage,
) -> list[dict[str, Any]]:
    results = []
    for p in paths:
        if not p.exists():
            results.append({"path": str(p), "status": "not_mounted", "free_gb": None})
            continue
        try:
            usage = disk_usage_fn(p)
            free_gb = round(usage.free / (1024 ** 3), 2)
            total_gb = round(usage.total / (1024 ** 3), 2)
            if free_gb < crit_gb:
                status = "critical"
            elif free_gb < warn_gb:
                status = "warn"
            else:
                status = "ok"
            results.append({
                "path": str(p),
                "status": status,
                "free_gb": free_gb,
                "total_gb": total_gb,
            })
        except OSError as exc:
            results.append({"path": str(p), "status": "error", "error": type(exc).__name__})
    return results


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _is_flock_held(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                return False
            except BlockingIOError:
                return True
    except OSError:
        return False


def cleanup_stale_locks(
    lock_dirs: list[Path],
    *,
    now: float,
    max_age_s: int = DEFAULT_LOCK_MAX_AGE_S,
    dry_run: bool = False,
    pid_alive_fn: Callable[[int], bool] = _pid_alive,
    flock_held_fn: Callable[[Path], bool] = _is_flock_held,
) -> dict[str, Any]:
    """Find and remove stale *.lock files older than max_age_s with dead PIDs / no flock."""
    cleaned: list[str] = []
    skipped_active: list[str] = []
    errors: list[str] = []
    seen: set[Path] = set()

    for directory in lock_dirs:
        if not directory.is_dir():
            continue
        for lock_path in sorted(directory.glob("*.lock")):
            if lock_path in seen or not lock_path.is_file():
                continue
            seen.add(lock_path)
            try:
                age_s = now - lock_path.stat().st_mtime
            except OSError as exc:
                errors.append(f"{lock_path.name}:{type(exc).__name__}")
                continue
            if age_s <= max_age_s:
                continue

            raw = ""
            try:
                raw = lock_path.read_text(encoding="utf-8", errors="ignore").strip()
            except OSError:
                pass

            pid_match = re.search(r"\b(\d{2,7})\b", raw)
            if pid_match:
                pid = int(pid_match.group(1))
                if pid_alive_fn(pid):
                    skipped_active.append(str(lock_path))
                    continue
            else:
                if flock_held_fn(lock_path):
                    skipped_active.append(str(lock_path))
                    continue

            if not dry_run:
                try:
                    lock_path.unlink()
                    cleaned.append(str(lock_path))
                except OSError as exc:
                    errors.append(f"{lock_path.name}:{type(exc).__name__}")
            else:
                cleaned.append(str(lock_path))

    return {
        "cleaned": cleaned,
        "skipped_active": skipped_active,
        "errors": errors,
        "dry_run": dry_run,
    }


def check_credentials(
    home: Path,
    *,
    runner: Callable[..., Any] = subprocess.run,
) -> dict[str, dict[str, Any]]:
    """Verify presence and non-emptiness of required credentials. NEVER reads/logs values."""
    checks: dict[str, dict[str, Any]] = {}

    def _nonempty(path: Path) -> bool:
        try:
            return path.is_file() and path.stat().st_size > 0
        except OSError:
            return False

    # 1. Gmail app password (critical)
    gmail_pw = home / ".config/rstack/gmail_app_password"
    checks["gmail_app_password"] = {
        "status": "ok" if _nonempty(gmail_pw) else "missing",
        "severity": "critical",
    }

    # 2. Gemini API key (optional if intentionally disabled as api_key.disabled*)
    gemini_key = home / ".config/gemini/api_key"
    gemini_dir = home / ".config/gemini"
    if _nonempty(gemini_key):
        checks["gemini_api_key"] = {"status": "ok", "severity": "warn"}
    elif gemini_dir.is_dir() and list(gemini_dir.glob("api_key.disabled*")):
        checks["gemini_api_key"] = {"status": "disabled", "severity": "info"}
    else:
        checks["gemini_api_key"] = {"status": "missing", "severity": "warn"}

    # 3. Zenodo token (critical)
    zenodo_tok = home / ".config/zenodo/token"
    checks["zenodo_token"] = {
        "status": "ok" if _nonempty(zenodo_tok) else "missing",
        "severity": "critical",
    }

    # 4. Zernio token (check known paths)
    zernio_candidates = [
        home / ".config/instagram/zernio.env",
        home / ".config/zernio/api_key",
        home / ".config/zernio/token",
    ]
    zernio_ok = any(_nonempty(p) for p in zernio_candidates)
    checks["zernio_token"] = {
        "status": "ok" if zernio_ok else "missing",
        "severity": "critical",
    }

    # 5. xurl OAuth2 health
    xurl_bin = shutil.which("xurl") or str(home / ".local/bin/xurl")
    if Path(xurl_bin).is_file():
        try:
            proc = runner([xurl_bin, "auth", "status"], capture_output=True, text=True, timeout=10)
            out = (proc.stdout or "") + "\n" + (proc.stderr or "")
            if proc.returncode == 0 and "rpinho_sci" in out and "oauth2" in out.lower():
                checks["xurl_oauth2"] = {"status": "ok", "severity": "critical"}
            else:
                checks["xurl_oauth2"] = {
                    "status": "unhealthy",
                    "severity": "critical",
                    "detail": f"exit={proc.returncode}",
                }
        except (OSError, subprocess.SubprocessError) as exc:
            checks["xurl_oauth2"] = {
                "status": "error",
                "severity": "critical",
                "detail": type(exc).__name__,
            }
    else:
        checks["xurl_oauth2"] = {"status": "missing_binary", "severity": "critical"}

    return checks


def check_m4_health(
    *,
    runner: Callable[..., Any] = subprocess.run,
    host: str = "m4",
) -> dict[str, Any]:
    """Check M4 SSH reachability and M4 daemon_health_audit summary."""
    try:
        ping = runner(
            ["ssh", "-o", "ConnectTimeout=5", "-o", "BatchMode=yes", host, "true"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"reachable": False, "status": "unreachable", "error": type(exc).__name__}

    if ping.returncode != 0:
        return {"reachable": False, "status": "unreachable", "exit_code": ping.returncode}

    try:
        audit_cmd = (
            "python3 ~/dev/ai-research-tools/tools/daemon_health_audit.py "
            "--no-telemetry --json"
        )
        proc = runner(
            ["ssh", "-o", "ConnectTimeout=5", "-o", "BatchMode=yes", host, audit_cmd],
            capture_output=True,
            text=True,
            timeout=25,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            data = json.loads(proc.stdout)
            failing = int(data.get("failing_count", 0))
            broken = int(data.get("broken_count", 0))
            healthy = int(data.get("healthy_count", 0))
            failing_labels = [
                d.get("label") for d in data.get("daemons", [])
                if d.get("status") in ("failing", "broken")
            ]
            return {
                "reachable": True,
                "status": "ok" if (failing == 0 and broken == 0) else "degraded",
                "healthy_count": healthy,
                "failing_count": failing,
                "broken_count": broken,
                "unloaded_count": int(data.get("unloaded_count", 0)),
                "failing_daemons": failing_labels,
            }
        return {
            "reachable": True,
            "status": "audit_error",
            "exit_code": proc.returncode,
        }
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return {
            "reachable": True,
            "status": "audit_error",
            "error": type(exc).__name__,
        }


def check_factory_liveness(
    repo_root: Path,
    home: Path,
    *,
    now: float,
) -> list[dict[str, Any]]:
    """Verify key factory JSON files are valid, non-empty, and reasonably fresh."""
    moonshots_path = repo_root / "state/moonshots/MOONSHOTS.json"
    if not moonshots_path.exists():
        moonshots_path = repo_root / "state/moonshots_backlog.json"

    targets = [
        ("moonshots", moonshots_path, 48 * 3600),
        ("offline_algorithm", repo_root / "state/offline_algorithm_snapshot.json", 6 * 3600),
        ("published_ledger", repo_root / "state/rpinho_sci_published_ledger.json", 72 * 3600),
        ("science_gmail_seen", home / ".local/state/rstack/science_gmail_seen.json", 6 * 3600),
    ]
    rows = []
    for name, path, max_age in targets:
        res = daemon_health_audit.check_state_file(path, now, max_age=max_age)
        res["name"] = name
        res["max_age_seconds"] = max_age
        rows.append(res)
    return rows


def _kickstart_and_recheck(
    label: str,
    *,
    runner: Callable[..., Any] = subprocess.run,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    uid = os.getuid()
    target = f"gui/{uid}/{label}"
    try:
        ks = runner(
            ["launchctl", "kickstart", "-k", target],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"label": label, "outcome": "UNRESOLVED", "error": type(exc).__name__}

    if ks.returncode != 0:
        return {"label": label, "outcome": "UNRESOLVED", "kickstart_exit": ks.returncode}

    sleep_fn(2.0)
    try:
        detail = runner(
            ["launchctl", "print", target],
            capture_output=True,
            text=True,
            timeout=10,
        )
        out = detail.stdout or ""
        m_exit = re.search(r"^\s*last exit code\s*=\s*(-?\d+)\s*$", out, re.M)
        m_state = re.search(r"^\s*state\s*=\s*(\S+)", out, re.M)
        exit_code = int(m_exit.group(1)) if m_exit else None
        state = m_state.group(1) if m_state else "unknown"
        if exit_code == 0 or state == "running":
            return {
                "label": label,
                "outcome": "SELF_HEALED",
                "last_exit_code": exit_code,
                "state": state,
            }
        return {
            "label": label,
            "outcome": "UNRESOLVED",
            "last_exit_code": exit_code,
            "state": state,
        }
    except (OSError, subprocess.SubprocessError) as exc:
        return {"label": label, "outcome": "UNRESOLVED", "error": type(exc).__name__}


def evaluate_and_alert(
    incidents: dict[str, str],
    alert_state: dict[str, Any],
    *,
    now: float,
    cooldown_s: int = DEFAULT_COOLDOWN_S,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Compute state-transition alerts (OK -> RED, RED -> OK) with per-incident cooldown.

    Returns (updated_alert_state, notifications_to_send).
    """
    prev_active: dict[str, dict[str, Any]] = dict(alert_state.get("active_incidents", {}))
    new_active: dict[str, dict[str, Any]] = {}
    new_or_repeat_red: list[tuple[str, str]] = []
    recovered: list[tuple[str, str]] = []

    for key, detail in sorted(incidents.items()):
        prior = prev_active.get(key)
        if prior is None:
            # OK -> RED transition: alert immediately
            new_or_repeat_red.append((key, detail))
            new_active[key] = {
                "detail": detail,
                "first_seen": now,
                "last_alerted": now,
                "heal_attempted": False,
            }
        else:
            last_alerted = float(prior.get("last_alerted", 0.0))
            updated = dict(prior)
            updated["detail"] = detail
            if now - last_alerted >= cooldown_s:
                new_or_repeat_red.append((key, detail))
                updated["last_alerted"] = now
            new_active[key] = updated

    for key, prior in sorted(prev_active.items()):
        if key not in incidents:
            recovered.append((key, str(prior.get("detail", "resolved"))))

    notifications: list[dict[str, Any]] = []
    if new_or_repeat_red:
        lines = [f"Watchdog detected {len(incidents)} active issue(s) at {_iso_utc(now)}:", ""]
        for k, d in new_or_repeat_red:
            lines.append(f"- [{k}] {d}")
        if len(incidents) > len(new_or_repeat_red):
            lines.append("")
            lines.append(f"(Plus {len(incidents) - len(new_or_repeat_red)} already-alerted issue(s) in cooldown.)")
        notifications.append({
            "kind": "ALERT",
            "subject": f"[RSTACK ALERT] {len(incidents)} issue(s): {', '.join(k for k, _ in new_or_repeat_red[:3])}",
            "body": "\n".join(lines) + "\n",
        })

    if recovered and not incidents:
        lines = [f"All watchdog checks recovered to GREEN at {_iso_utc(now)}:", ""]
        for k, d in recovered:
            lines.append(f"- RESOLVED [{k}] (was: {d})")
        notifications.append({
            "kind": "RECOVERED",
            "subject": f"[RSTACK RECOVERED] {len(recovered)} issue(s) resolved",
            "body": "\n".join(lines) + "\n",
        })

    next_state = dict(alert_state)
    next_state["active_incidents"] = new_active
    next_state["status"] = "RED" if incidents else "OK"
    next_state["updated_at"] = _iso_utc(now)
    return next_state, notifications


def _count_recent_jsonl(path: Path, since_ts: float, ts_keys: tuple[str, ...] = ("ts", "timestamp")) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    out = []
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            ts_val = None
            for k in ts_keys:
                if k in rec:
                    ts_val = _parse_iso(rec.get(k)) if isinstance(rec.get(k), str) else rec.get(k)
                    if ts_val is not None:
                        break
            if ts_val is not None and float(ts_val) >= since_ts:
                out.append(rec)
    except OSError:
        return []
    return out


def load_pending_approvals(home: Path) -> list[dict[str, Any]]:
    """Return active pending approval items from ~/.local/state/rstack/pending_approvals.json."""
    raw = _read_json(home / ".local/state/rstack/pending_approvals.json", [])
    if isinstance(raw, dict):
        items = raw.get("items") or raw.get("pending") or []
    elif isinstance(raw, list):
        items = raw
    else:
        items = []
    active: list[dict[str, Any]] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        st = str(it.get("status", "PENDING_APPROVAL")).upper()
        if st in ("PENDING_APPROVAL", "PENDING", ""):
            active.append({
                "id": str(it.get("id") or "unknown"),
                "title": str(it.get("title") or it.get("id") or "untitled")[:100],
                "priority": it.get("priority"),
                "platforms": it.get("platforms") or [],
            })
    return active


def build_daily_heartbeat(
    report: dict[str, Any],
    repo_root: Path,
    home: Path,
    *,
    now: float,
) -> tuple[str, str]:
    """Format the daily 8:00 AM ET heartbeat email (subject, body)."""
    since_24h = now - 86400
    date_str = datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d")

    m5 = report["m5_daemons"]
    m5_healthy = m5["healthy_count"]
    m5_loaded = m5_healthy + m5["failing_count"] + m5["broken_count"] + m5["stale_count"]
    m4 = report["m4"]
    m4_healthy = m4.get("healthy_count", 0)
    m4_loaded = m4_healthy + m4.get("failing_count", 0) + m4.get("broken_count", 0)
    total_healthy = m5_healthy + m4_healthy
    total_loaded = m5_loaded + m4_loaded
    pending = report.get("pending_approvals")
    if pending is None:
        pending = load_pending_approvals(home)
    pending_suffix = f" | {len(pending)} pending approval(s)" if pending else ""

    subject = f"[RSTACK HEARTBEAT] {date_str}: {total_healthy}/{total_loaded} daemons OK{pending_suffix}"

    lines = [
        f"RSTACK Daily Production Heartbeat ({_iso_utc(now)})",
        f"Overall Watchdog Status: {report['status']}",
        "",
        "1. DAEMON HEALTH (M5 & M4)",
        f"   - M5: {m5_healthy}/{m5_loaded} loaded healthy (failing={m5['failing_count']}, broken={m5['broken_count']}, stale={m5['stale_count']}, unloaded={m5['unloaded_count']})",
    ]
    if m4.get("reachable"):
        lines.append(
            f"   - M4: {m4_healthy}/{m4_loaded} loaded healthy (failing={m4.get('failing_count', 0)}, broken={m4.get('broken_count', 0)})"
        )
    else:
        lines.append(f"   - M4: UNREACHABLE ({m4.get('error') or m4.get('status')})")

    if report.get("self_heal_actions"):
        lines.append("   - Self-heal actions: " + ", ".join(
            f"{a['label']}={a['outcome']}" for a in report["self_heal_actions"]
        ))

    # 2. Last 24h Moonshot Factory runs + Offline Algorithm Top 3 Next Tweets
    ms_runs = _count_recent_jsonl(home / ".local/state/moonshot-factory/telemetry.jsonl", since_24h)
    ms_real = [r for r in ms_runs if r.get("status") != "dry_run"]
    lines.extend([
        "",
        "2. MOONSHOT FACTORY & OFFLINE ALGORITHM (LAST 24H)",
        f"   - Moonshot Factory runs (24h): {len(ms_real)} real ({len(ms_runs)} total incl. dry runs)",
    ])
    for r in ms_real[-3:]:
        lines.append(
            f"     * {r.get('moonshot_id', '?')}: status={r.get('status')} outcome={r.get('outcome', '-')} model={r.get('model', '-')}"
        )

    algo = _read_json(repo_root / "state/offline_algorithm_snapshot.json", {}) or {}
    top5 = algo.get("top5", {}) if isinstance(algo, dict) else {}
    top_x = top5.get("x_ready") or top5.get("x_all") or []
    lines.append("   - Offline Algorithm Top 3 Next Tweets:")
    if top_x:
        for item in top_x[:3]:
            title = str(item.get("title", item.get("id", "unknown")))[:88]
            score = item.get("score") or item.get("predicted_score") or item.get("composite_score")
            score_txt = f" (score={score:.1f})" if isinstance(score, (int, float)) else ""
            lines.append(f"     {item.get('rank', '-')}. {title}{score_txt}")
    else:
        lines.append("     (no ranked candidates in snapshot)")

    # 3. Last 24h Gmail author replies
    gmail_rows = _count_recent_jsonl(home / ".local/state/rstack/science_gmail_ledger.jsonl", since_24h)
    auto_replied = sum(1 for r in gmail_rows if r.get("auto_replied"))
    needs_owner = sum(
        1 for r in gmail_rows
        if isinstance(r.get("decision"), dict) and r["decision"].get("needs_owner_attention")
    )
    lines.extend([
        "",
        "3. GMAIL AUTHOR REPLIES (LAST 24H)",
        f"   - Processed: {len(gmail_rows)} | Auto-replied: {auto_replied} | Needs owner attention: {needs_owner}",
    ])
    for r in gmail_rows[-3:]:
        subj = " ".join(str(r.get("subject", "")).split())[:72]
        lines.append(f"     * [{r.get('label', '?')}] {subj} ({r.get('sender_domain', '?')})")

    # 4. Last 24h X / IG / TikTok posts & engagement snapshot
    ledger = _read_json(repo_root / "state/rpinho_sci_published_ledger.json", {}) or {}
    posts = ledger.get("posts", []) if isinstance(ledger, dict) else []
    recent_x = [p for p in posts if (_parse_iso(p.get("timestamp")) or 0) >= since_24h]
    zernio_hist = _read_json(home / ".local/state/rstack/zernio_publish_history.json", {}) or {}
    recent_ig = 1 if float(zernio_hist.get("ig_reel", 0) or 0) >= since_24h else 0
    recent_tt = 1 if float(zernio_hist.get("tiktok", 0) or 0) >= since_24h else 0
    zernio_metrics = _read_json(repo_root / "state/zernio_historical_metrics.json", {}) or {}
    counts_by_plat = zernio_metrics.get("counts_by_platform", {}) if isinstance(zernio_metrics, dict) else {}

    lines.extend([
        "",
        "4. X / IG / TIKTOK POSTS & ENGAGEMENT (LAST 24H)",
        f"   - X posts (24h): {len(recent_x)} | Total ledger posts: {len(posts)}",
        f"   - Zernio recent (24h): IG Reels={recent_ig}, TikTok={recent_tt} | Historical tracked: {counts_by_plat}",
    ])

    # 5. Disk free space & credential status
    lines.extend(["", "5. DISK & CREDENTIAL HEALTH"])
    for d in report["disk"]:
        if d.get("free_gb") is not None:
            lines.append(f"   - Disk {d['path']}: {d['free_gb']:.1f} GB free / {d.get('total_gb', 0):.1f} GB ({d['status'].upper()})")
        else:
            lines.append(f"   - Disk {d['path']}: {d['status']}")
    cred_summary = ", ".join(f"{k}={v['status']}" for k, v in sorted(report["credentials"].items()))
    lines.append(f"   - Credentials: {cred_summary}")

    # 6. Pending approvals waiting on Ricardo
    lines.extend([
        "",
        "6. PENDING APPROVALS (AWAITING OWNER)",
        f"   - Pending count: {len(pending)}",
    ])
    for it in pending[:5]:
        plats = ",".join(str(p) for p in (it.get("platforms") or [])) or "x"
        lines.append(f"     * [{it['id']}] ({plats}) {it['title']}")

    if report["incidents"]:
        lines.extend(["", "ACTIVE INCIDENTS:"])
        for k, v in sorted(report["incidents"].items()):
            lines.append(f"   - [{k}] {v}")

    return subject, "\n".join(lines) + "\n"


def update_daemon_alerts_file(alert_path: Path, report: dict[str, Any]) -> None:
    """Write ~/.local/state/rstack/daemon_alerts.json for SessionStart hooks; remove when OK."""
    incidents = report.get("incidents", {})
    if not incidents:
        if alert_path.exists():
            try:
                alert_path.unlink()
            except OSError:
                pass
        return
    failing_daemons = [
        d["label"] for d in report.get("m5_daemons", {}).get("failing_list", [])
    ]
    payload = {
        "timestamp": report["timestamp"],
        "status": report["status"],
        "summary": "; ".join(f"{k}: {v}" for k, v in sorted(incidents.items())),
        "failing_daemons": failing_daemons,
        "incidents": incidents,
    }
    _atomic_write_json(alert_path, payload, mode=0o600)


def run_watchdog(
    *,
    home: Path | None = None,
    repo_root: Path | None = None,
    now: float | None = None,
    dry_run: bool = False,
    send_heartbeat: bool = False,
    skip_m4: bool = False,
    critical_daemons: tuple[str, ...] = DEFAULT_CRITICAL_DAEMONS,
    disk_paths: list[Path] | None = None,
    disk_warn_gb: float = DEFAULT_DISK_WARN_GB,
    disk_crit_gb: float = DEFAULT_DISK_CRIT_GB,
    lock_dirs: list[Path] | None = None,
    lock_max_age_s: int = DEFAULT_LOCK_MAX_AGE_S,
    cooldown_s: int = DEFAULT_COOLDOWN_S,
    alert_state_path: Path | None = None,
    telemetry_path: Path | None = None,
    daemon_alerts_path: Path | None = None,
    runner: Callable[..., Any] = subprocess.run,
    smtp_sender: Callable[..., dict[str, Any]] | None = None,
    disk_usage_fn: Callable[[Path], Any] = shutil.disk_usage,
    pid_alive_fn: Callable[[int], bool] = _pid_alive,
    flock_held_fn: Callable[[Path], bool] = _is_flock_held,
    sleep_fn: Callable[[float], None] = time.sleep,
    m5_audit_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    home = (home or Path.home()).expanduser()
    repo_root = (repo_root or REPO).expanduser()
    now = time.time() if now is None else now
    state_dir = home / ".local/state/rstack"
    alert_state_path = alert_state_path or (state_dir / "watchdog_alert_state.json")
    telemetry_path = telemetry_path or (state_dir / "telemetry_watchdog.jsonl")
    daemon_alerts_path = daemon_alerts_path or (state_dir / "daemon_alerts.json")
    smtp_fn = smtp_sender or (lambda subj, body: send_smtp_email(home, subj, body, dry_run=dry_run))

    # 1. Overall M5 daemon health audit
    if m5_audit_override is not None:
        m5_raw = m5_audit_override
    else:
        audit_ns = argparse.Namespace(
            prefix=os.getenv("DAEMON_AUDIT_PREFIX", f"com.{home.name}."),
            launch_agents_dir=home / "Library/LaunchAgents",
            hooks_dirs=[repo_root / "hooks", home / ".claude/hooks"],
            state_files=None,
            state_max_age=86400,
            use_decision_api=False,
            decision_provider="auto",
        )
        m5_raw = daemon_health_audit.audit(audit_ns, runner=runner)

    daemon_by_label = {d["label"]: d for d in m5_raw.get("daemons", []) if isinstance(d, dict) and "label" in d}
    alert_state = _read_json(alert_state_path, {"active_incidents": {}, "status": "OK"}) or {
        "active_incidents": {},
        "status": "OK",
    }
    prev_active = alert_state.get("active_incidents", {})

    # 2. Safe self-healing for critical daemons (1 retry max per incident)
    self_heal_actions: list[dict[str, Any]] = []
    critical_status: dict[str, dict[str, Any]] = {}
    for label in critical_daemons:
        row = daemon_by_label.get(label)
        if row is None:
            critical_status[label] = {"status": "missing"}
            continue
        st = row.get("status", "unknown")
        exit_code = row.get("last_exit_code")
        incident_key = f"daemon:{label}"
        needs_heal = st in ("failing", "broken") or (row.get("pid") is None and exit_code not in (None, 0))
        already_attempted = bool(prev_active.get(incident_key, {}).get("heal_attempted"))
        if needs_heal and not dry_run and not already_attempted:
            heal_res = _kickstart_and_recheck(label, runner=runner, sleep_fn=sleep_fn)
            self_heal_actions.append(heal_res)
            if heal_res["outcome"] == "SELF_HEALED":
                st = "healthy"
                exit_code = heal_res.get("last_exit_code", 0)
        critical_status[label] = {
            "status": st,
            "last_exit_code": exit_code,
            "pid": row.get("pid"),
        }

    # 3. System checks: disk, stale locks, credentials, M4, factory liveness
    if disk_paths is None:
        disk_paths = [Path("/")]
        env_disks = os.getenv("RSTACK_DISK_PATHS", "").strip()
        if env_disks:
            disk_paths.extend(Path(p.strip()) for p in env_disks.split(":") if p.strip())
        else:
            vol_root = Path("/") / "Volumes"
            if vol_root.is_dir():
                for child in sorted(vol_root.iterdir()):
                    if child.is_dir() and not child.is_symlink():
                        disk_paths.append(child)
    disk_res = check_disk_space(
        disk_paths,
        warn_gb=disk_warn_gb,
        crit_gb=disk_crit_gb,
        disk_usage_fn=disk_usage_fn,
    )

    if lock_dirs is None:
        lock_dirs = [
            home / ".config/rstack",
            home / ".local/state/rstack",
            home / ".local/state/moonshot-factory",
            home / ".local/state/publish-packet-factory",
        ]
    lock_res = cleanup_stale_locks(
        lock_dirs,
        now=now,
        max_age_s=lock_max_age_s,
        dry_run=dry_run,
        pid_alive_fn=pid_alive_fn,
        flock_held_fn=flock_held_fn,
    )

    creds_res = check_credentials(home, runner=runner)
    m4_res = {"reachable": True, "status": "skipped"} if skip_m4 else check_m4_health(runner=runner)
    liveness_res = check_factory_liveness(repo_root, home, now=now)
    pending_approvals = load_pending_approvals(home)

    # 4. Aggregate RED incidents
    incidents: dict[str, str] = {}
    for label, info in critical_status.items():
        if info["status"] != "healthy":
            incidents[f"daemon:{label}"] = f"status={info['status']} exit={info.get('last_exit_code')}"

    for d in m5_raw.get("daemons", []):
        lbl = d.get("label", "")
        if lbl in critical_status:
            continue
        if d.get("status") in ("failing", "broken"):
            incidents[f"daemon:{lbl}"] = f"status={d['status']} exit={d.get('last_exit_code')}"

    for d in disk_res:
        if d["status"] in ("warn", "critical", "error"):
            incidents[f"disk:{d['path']}"] = f"{d['status']} ({d.get('free_gb')} GB free)"

    for name, info in creds_res.items():
        if info["severity"] == "critical" and info["status"] != "ok":
            incidents[f"cred:{name}"] = f"status={info['status']}"

    if not skip_m4:
        if not m4_res.get("reachable"):
            incidents["m4:ssh"] = f"unreachable ({m4_res.get('error') or m4_res.get('exit_code')})"
        elif m4_res.get("failing_count", 0) > 0 or m4_res.get("broken_count", 0) > 0:
            incidents["m4:daemons"] = (
                f"failing={m4_res.get('failing_count', 0)} broken={m4_res.get('broken_count', 0)} "
                f"({','.join(m4_res.get('failing_daemons', []))})"
            )

    for item in liveness_res:
        if item["status"] in ("missing", "invalid", "empty", "unreadable", "stale"):
            incidents[f"state:{item['name']}"] = f"status={item['status']} age_s={item.get('age_seconds')}"

    # 5. State transitions & active alerts
    next_state, notifications = evaluate_and_alert(
        incidents,
        alert_state,
        now=now,
        cooldown_s=cooldown_s,
    )
    # Record heal attempts so we don't thrash on next cycle
    for act in self_heal_actions:
        k = f"daemon:{act['label']}"
        if k in next_state.get("active_incidents", {}):
            next_state["active_incidents"][k]["heal_attempted"] = True

    email_results: list[dict[str, Any]] = []
    for note in notifications:
        res = smtp_fn(note["subject"], note["body"])
        email_results.append({"kind": note["kind"], "subject": note["subject"], **res})

    failing_list = [
        {"label": lbl, "status": info["status"]}
        for lbl, info in critical_status.items()
        if info["status"] != "healthy"
    ]
    report: dict[str, Any] = {
        "timestamp": _iso_utc(now),
        "host": socket.gethostname(),
        "status": "RED" if incidents else "OK",
        "m5_daemons": {
            "healthy_count": m5_raw.get("healthy_count", 0),
            "failing_count": m5_raw.get("failing_count", 0),
            "broken_count": m5_raw.get("broken_count", 0),
            "stale_count": m5_raw.get("stale_count", 0),
            "unloaded_count": m5_raw.get("unloaded_count", 0),
            "hooks_failing": m5_raw.get("hooks_failing", 0),
            "critical": critical_status,
            "failing_list": failing_list,
        },
        "m4": m4_res,
        "disk": disk_res,
        "locks": lock_res,
        "credentials": creds_res,
        "factory_liveness": liveness_res,
        "pending_approvals": pending_approvals,
        "self_heal_actions": self_heal_actions,
        "incidents": incidents,
        "notifications": email_results,
    }

    if send_heartbeat:
        hb_subject, hb_body = build_daily_heartbeat(report, repo_root, home, now=now)
        hb_res = smtp_fn(hb_subject, hb_body)
        report["heartbeat"] = {"subject": hb_subject, "body": hb_body, **hb_res}

    if not dry_run:
        _atomic_write_json(alert_state_path, next_state, mode=0o600)
        _append_jsonl(telemetry_path, report, mode=0o600)
        update_daemon_alerts_file(daemon_alerts_path, report)

    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Do not send real emails, heal, or mutate state.")
    parser.add_argument("--send-heartbeat", action="store_true", help="Send the daily 8:00 AM ET summary email.")
    parser.add_argument("--skip-m4", action="store_true", help="Skip M4 SSH check.")
    parser.add_argument("--json", action="store_true", help="Print full JSON report.")
    args = parser.parse_args(argv)

    report = run_watchdog(
        dry_run=args.dry_run,
        send_heartbeat=args.send_heartbeat,
        skip_m4=args.skip_m4,
    )
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        m5 = report["m5_daemons"]
        m4 = report["m4"]
        print(
            f"[telemetry_watchdog] status={report['status']} "
            f"m5={m5['healthy_count']}ok/{m5['failing_count']}fail/{m5['broken_count']}broken "
            f"m4={m4.get('healthy_count', '?')}ok/{m4.get('failing_count', '?')}fail "
            f"incidents={len(report['incidents'])} "
            f"locks_cleaned={len(report['locks']['cleaned'])} "
            f"alerts={len(report['notifications'])}"
        )
        if args.send_heartbeat and "heartbeat" in report:
            print("--- HEARTBEAT ---")
            print(report["heartbeat"]["subject"])
            print(report["heartbeat"]["body"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
