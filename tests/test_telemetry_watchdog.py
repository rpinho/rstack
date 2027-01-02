#!/usr/bin/env python3
"""Unit & chaos tests for tools/telemetry_watchdog.py (zero real emails sent)."""

from __future__ import annotations

from collections import namedtuple
import json
import os
from pathlib import Path
import subprocess
import time
import unittest

from tools import telemetry_watchdog as tw

DiskUsage = namedtuple("DiskUsage", ["total", "used", "free"])


def _mk_fake_home_and_repo(tmp: Path) -> tuple[Path, Path]:
    home = tmp / "home"
    repo = tmp / "repo"
    (home / ".config/rstack").mkdir(parents=True)
    (home / ".config/zenodo").mkdir(parents=True)
    (home / ".config/instagram").mkdir(parents=True)
    (home / ".config/gemini").mkdir(parents=True)
    (home / ".local/state/rstack").mkdir(parents=True)
    (home / ".local/state/moonshot-factory").mkdir(parents=True)
    (home / ".local/bin").mkdir(parents=True)
    (repo / "state/moonshots").mkdir(parents=True)

    (home / ".config/rstack/gmail_app_password").write_text("dummy-app-pw\n", encoding="utf-8")
    (home / ".config/rstack/audit_from_email").write_text("owner+science@example.com\n", encoding="utf-8")
    (home / ".config/zenodo/token").write_text("dummy-zenodo\n", encoding="utf-8")
    (home / ".config/instagram/zernio.env").write_text("ZERNIO_API_KEY=dummy\n", encoding="utf-8")
    (home / ".config/gemini/api_key.disabled-test").write_text("disabled\n", encoding="utf-8")

    xurl_bin = home / ".local/bin/xurl"
    xurl_bin.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    xurl_bin.chmod(0o755)

    (repo / "state/moonshots/MOONSHOTS.json").write_text(json.dumps({"items": []}), encoding="utf-8")
    (repo / "state/offline_algorithm_snapshot.json").write_text(
        json.dumps({
            "top5": {
                "x_ready": [
                    {"rank": 1, "title": "Study Alpha", "score": 91.2},
                    {"rank": 2, "title": "Study Beta", "score": 84.5},
                    {"rank": 3, "title": "Study Gamma", "score": 78.0},
                ]
            }
        }),
        encoding="utf-8",
    )
    (repo / "state/rpinho_sci_published_ledger.json").write_text(
        json.dumps({"posts": [{"timestamp": "2027-01-02T12:00:00Z", "text": "hello"}]}),
        encoding="utf-8",
    )
    (home / ".local/state/rstack/science_gmail_seen.json").write_text(json.dumps({"seen": []}), encoding="utf-8")
    return home, repo


def _fake_runner_factory(*, m4_failing: int = 0, kickstart_succeeds: bool = False):
    def _runner(cmd, **kwargs):
        cmd_str = " ".join(str(c) for c in cmd)
        if "xurl" in cmd_str and "auth status" in cmd_str:
            return subprocess.CompletedProcess(cmd, 0, stdout="  rpinho-sci\n    oauth2: rpinho_sci\n", stderr="")
        if cmd[0] == "ssh" and cmd[-1] == "true":
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        if cmd[0] == "ssh" and "daemon_health_audit.py" in cmd_str:
            payload = {
                "healthy_count": 54 - m4_failing,
                "failing_count": m4_failing,
                "broken_count": 0,
                "unloaded_count": 0,
                "daemons": [{"label": "com.ricardo.harness-follow", "status": "failing"}] if m4_failing else [],
            }
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(payload), stderr="")
        if cmd[:2] == ["launchctl", "kickstart"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        if cmd[:2] == ["launchctl", "print"]:
            code = 0 if kickstart_succeeds else 1
            return subprocess.CompletedProcess(
                cmd, 0, stdout=f"\tstate = not running\n\tlast exit code = {code}\n", stderr=""
            )
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    return _runner


def _healthy_m5_audit(failed_label: str | None = None) -> dict:
    daemons = []
    for lbl in tw.DEFAULT_CRITICAL_DAEMONS:
        is_fail = lbl == failed_label
        daemons.append({
            "label": lbl,
            "status": "failing" if is_fail else "healthy",
            "pid": None,
            "last_exit_code": 1 if is_fail else 0,
        })
    return {
        "healthy_count": len(daemons) - (1 if failed_label else 0),
        "failing_count": 1 if failed_label else 0,
        "broken_count": 0,
        "stale_count": 0,
        "unloaded_count": 0,
        "hooks_failing": 0,
        "daemons": daemons,
    }


class TestTelemetryWatchdog(unittest.TestCase):
    def test_alert_state_transitions_and_4h_cooldown(self):
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            home, repo = _mk_fake_home_and_repo(Path(td))
            sent: list[tuple[str, str]] = []

            def fake_smtp(subj, body):
                sent.append((subj, body))
                return {"sent": True, "subject": subj}

            t0 = time.time()
            disk_ok = lambda _p: DiskUsage(500 * 1024**3, 100 * 1024**3, 400 * 1024**3)
            runner = _fake_runner_factory(kickstart_succeeds=False)

            # 1) OK -> RED triggers [RSTACK ALERT] immediately (and attempts 1 self-heal)
            r1 = tw.run_watchdog(
                home=home,
                repo_root=repo,
                now=t0,
                disk_paths=[Path(td)],
                disk_usage_fn=disk_ok,
                runner=runner,
                smtp_sender=fake_smtp,
                sleep_fn=lambda _: None,
                m5_audit_override=_healthy_m5_audit("com.ricardo.moonshot-factory"),
            )
            self.assertEqual(r1["status"], "RED")
            self.assertEqual(len(r1["self_heal_actions"]), 1)
            self.assertEqual(r1["self_heal_actions"][0]["outcome"], "UNRESOLVED")
            self.assertEqual(len(sent), 1)
            self.assertIn("[RSTACK ALERT]", sent[0][0])
            self.assertTrue((home / ".local/state/rstack/daemon_alerts.json").exists())

            # 2) Repeat failure within 4h cooldown -> suppressed (no spam, no second heal)
            r2 = tw.run_watchdog(
                home=home,
                repo_root=repo,
                now=t0 + 1800,
                disk_paths=[Path(td)],
                disk_usage_fn=disk_ok,
                runner=runner,
                smtp_sender=fake_smtp,
                sleep_fn=lambda _: None,
                m5_audit_override=_healthy_m5_audit("com.ricardo.moonshot-factory"),
            )
            self.assertEqual(r2["status"], "RED")
            self.assertEqual(len(r2["self_heal_actions"]), 0)
            self.assertEqual(len(sent), 1)

            # 3) RED -> OK triggers [RSTACK RECOVERED] and clears daemon_alerts.json
            r3 = tw.run_watchdog(
                home=home,
                repo_root=repo,
                now=t0 + 3600,
                disk_paths=[Path(td)],
                disk_usage_fn=disk_ok,
                runner=runner,
                smtp_sender=fake_smtp,
                sleep_fn=lambda _: None,
                m5_audit_override=_healthy_m5_audit(None),
            )
            self.assertEqual(r3["status"], "OK")
            self.assertEqual(len(sent), 2)
            self.assertIn("[RSTACK RECOVERED]", sent[1][0])
            self.assertFalse((home / ".local/state/rstack/daemon_alerts.json").exists())

    def test_stale_lock_cleanup_dead_vs_live_pid(self):
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            lock_dir = Path(td)
            now = 1_800_000_000.0
            dead_lock = lock_dir / "dead_factory.lock"
            dead_lock.write_text("999999\n", encoding="utf-8")
            os.utime(dead_lock, (now - 9000, now - 9000))

            live_lock = lock_dir / "live_factory.lock"
            live_lock.write_text("4242\n", encoding="utf-8")
            os.utime(live_lock, (now - 9000, now - 9000))

            fresh_lock = lock_dir / "fresh.lock"
            fresh_lock.write_text("999999\n", encoding="utf-8")
            os.utime(fresh_lock, (now - 60, now - 60))

            res = tw.cleanup_stale_locks(
                [lock_dir],
                now=now,
                max_age_s=7200,
                dry_run=False,
                pid_alive_fn=lambda pid: pid == 4242,
                flock_held_fn=lambda _p: False,
            )
            self.assertIn(str(dead_lock), res["cleaned"])
            self.assertFalse(dead_lock.exists())
            self.assertIn(str(live_lock), res["skipped_active"])
            self.assertTrue(live_lock.exists())
            self.assertTrue(fresh_lock.exists())

    def test_disk_threshold_warning_and_critical(self):
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            warn_res = tw.check_disk_space(
                [p],
                warn_gb=15.0,
                crit_gb=5.0,
                disk_usage_fn=lambda _: DiskUsage(100 * 1024**3, 90 * 1024**3, 10 * 1024**3),
            )
            self.assertEqual(warn_res[0]["status"], "warn")

            crit_res = tw.check_disk_space(
                [p],
                warn_gb=15.0,
                crit_gb=5.0,
                disk_usage_fn=lambda _: DiskUsage(100 * 1024**3, 97 * 1024**3, 3 * 1024**3),
            )
            self.assertEqual(crit_res[0]["status"], "critical")

    def test_dry_run_heartbeat_formatting_sends_zero_emails(self):
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            home, repo = _mk_fake_home_and_repo(Path(td))
            now = time.time()
            disk_ok = lambda _p: DiskUsage(500 * 1024**3, 100 * 1024**3, 400 * 1024**3)
            r = tw.run_watchdog(
                home=home,
                repo_root=repo,
                now=now,
                dry_run=True,
                send_heartbeat=True,
                disk_paths=[Path(td)],
                disk_usage_fn=disk_ok,
                runner=_fake_runner_factory(),
                m5_audit_override=_healthy_m5_audit(None),
            )
            self.assertEqual(r["status"], "OK")
            hb = r["heartbeat"]
            self.assertFalse(hb["sent"])
            self.assertTrue(hb["dry_run"])
            self.assertIn("[RSTACK HEARTBEAT]", hb["subject"])
            expected_total = len(tw.DEFAULT_CRITICAL_DAEMONS) + 54
            self.assertIn(f"{expected_total}/{expected_total} daemons OK", hb["subject"])
            self.assertIn("Study Alpha", hb["body"])
            self.assertIn("DAEMON HEALTH (M5 & M4)", hb["body"])
            self.assertIn("DISK & CREDENTIAL HEALTH", hb["body"])
            self.assertIn("PENDING APPROVALS (AWAITING OWNER)", hb["body"])

    def test_pending_approvals_surfaced_in_heartbeat_subject_and_body(self):
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            home, repo = _mk_fake_home_and_repo(Path(td))
            (home / ".local/state/rstack/pending_approvals.json").write_text(
                json.dumps([
                    {
                        "id": "prevalence-meta-audit-v4",
                        "title": "Scientific Literature Audits v4",
                        "status": "PENDING_APPROVAL",
                        "priority": 90,
                        "platforms": ["x"],
                    }
                ]),
                encoding="utf-8",
            )
            now = time.time()
            disk_ok = lambda _p: DiskUsage(500 * 1024**3, 100 * 1024**3, 400 * 1024**3)
            r = tw.run_watchdog(
                home=home,
                repo_root=repo,
                now=now,
                dry_run=True,
                send_heartbeat=True,
                disk_paths=[Path(td)],
                disk_usage_fn=disk_ok,
                runner=_fake_runner_factory(),
                m5_audit_override=_healthy_m5_audit(None),
            )
            self.assertEqual(len(r["pending_approvals"]), 1)
            hb = r["heartbeat"]
            self.assertIn("1 pending approval(s)", hb["subject"])
            self.assertIn("prevalence-meta-audit-v4", hb["body"])
            self.assertIn("Scientific Literature Audits v4", hb["body"])


if __name__ == "__main__":
    unittest.main()
