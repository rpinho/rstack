import fcntl
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parents[1] / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import offline_algorithm_daemon as daemon
import publish_packet_factory as factory


class TestPublishPacketFactory(unittest.TestCase):
    def _sample_queue(self):
        return {
            "schema_version": 1,
            "updated_at_utc": "2027-01-02T15:00:00Z",
            "items": [
                {
                    "id": "rank2-item",
                    "title": "Rank 2 Study",
                    "status": "pending",
                    "priority_rank": 2,
                    "platform": "x",
                    "platforms": ["x"],
                    "score": 80.0,
                    "missing_artifacts": ["video", "x_draft"],
                    "enqueued_at_utc": "2027-01-02T15:00:00Z",
                    "attempts": 0,
                },
                {
                    "id": "rank1-item",
                    "title": "Rank 1 Flagship",
                    "status": "pending",
                    "priority_rank": 1,
                    "platform": "x",
                    "platforms": ["x", "ig_reels"],
                    "score": 78.0,
                    "missing_artifacts": ["video", "hero_png", "zenodo_doi"],
                    "enqueued_at_utc": "2027-01-02T15:01:00Z",
                    "attempts": 0,
                },
            ],
        }

    def test_dry_run_selects_highest_priority_and_enforces_gates(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            q_path = root / "publish_packet_queue.json"
            b_path = root / "publish_backlog.json"
            l_path = root / "factory.lock"
            q_path.write_text(json.dumps(self._sample_queue()), encoding="utf-8")
            b_path.write_text(json.dumps({"items": []}), encoding="utf-8")

            res = factory.run_once(
                queue_path=q_path,
                backlog_path=b_path,
                lock_path=l_path,
                dry_run=True,
                now=datetime(2027, 1, 2, 15, 5, tzinfo=timezone.utc),
            )
            self.assertEqual(res["status"], "dry_run")
            self.assertEqual(res["item_id"], "rank1-item")
            self.assertIn("tools/multi_lab_referee_gate.py", res["required_gates"])
            self.assertIn("tools/video_pace_gate.py", res["required_gates"])
            self.assertIn("tools/editorial_lint.py", res["required_gates"])
            self.assertIn("egress-gate", res["required_gates"])

    def test_lock_contention_returns_locked_cleanly(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            q_path = root / "publish_packet_queue.json"
            b_path = root / "publish_backlog.json"
            l_path = root / "factory.lock"
            q_path.write_text(json.dumps(self._sample_queue()), encoding="utf-8")
            b_path.write_text(json.dumps({"items": []}), encoding="utf-8")

            with l_path.open("a+", encoding="utf-8") as fh:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                res = factory.run_once(
                    queue_path=q_path,
                    backlog_path=b_path,
                    lock_path=l_path,
                    dry_run=True,
                )
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            self.assertEqual(res["status"], "locked")

    def test_runner_success_and_failure_transitions(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            q_path = root / "publish_packet_queue.json"
            b_path = root / "publish_backlog.json"
            l_path = root / "factory.lock"
            q_path.write_text(json.dumps(self._sample_queue()), encoding="utf-8")
            b_path.write_text(json.dumps({"items": []}), encoding="utf-8")

            captured_cmds = []

            def ok_runner(cmd, cwd, timeout_s, log_path):
                captured_cmds.append(cmd)
                return 0

            res1 = factory.run_once(
                queue_path=q_path,
                backlog_path=b_path,
                lock_path=l_path,
                runner=ok_runner,
                now=datetime(2027, 1, 2, 15, 10, tzinfo=timezone.utc),
            )
            self.assertEqual(res1["status"], "completed")
            self.assertEqual(res1["item_id"], "rank1-item")
            self.assertIn("sandbox_workspace_write.network_access=true", captured_cmds[0])

            def fail_runner(cmd, cwd, timeout_s, log_path):
                return 2

            res2 = factory.run_once(
                queue_path=q_path,
                backlog_path=b_path,
                lock_path=l_path,
                runner=fail_runner,
                now=datetime(2027, 1, 2, 15, 15, tzinfo=timezone.utc),
            )
            self.assertEqual(res2["status"], "failed")
            self.assertEqual(res2["item_id"], "rank2-item")

    def test_prunes_already_ready_and_social_hold_items(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            q_path = root / "publish_packet_queue.json"
            b_path = root / "publish_backlog.json"
            l_path = root / "factory.lock"
            q_path.write_text(json.dumps(self._sample_queue()), encoding="utf-8")
            b_path.write_text(
                json.dumps(
                    {
                        "items": [
                            {"id": "rank1-item", "status": "READY", "ready_to_publish": "YES"},
                            {"id": "rank2-item", "status": "SOCIAL_EMBARGO", "ready_to_publish": "NO", "social_hold": True},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            res = factory.run_once(queue_path=q_path, backlog_path=b_path, lock_path=l_path, dry_run=True)
            self.assertEqual(res["status"], "idle")
            q_after = json.loads(q_path.read_text(encoding="utf-8"))
            statuses = {r["id"]: r["status"] for r in q_after["items"]}
            self.assertEqual(statuses["rank1-item"], "completed")
            self.assertEqual(statuses["rank2-item"], "skipped_social_hold")

    def test_end_to_end_daemon_enqueue_then_factory_consume(self):
        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td)
            backlog = {
                "updated_at": "2027-01-02T00:00:00Z",
                "items": [
                    {
                        "id": "e2e-top-space",
                        "title": "Previously Unreported Black-Hole Galaxy Flare Across 20,000 Stars",
                        "genre": "Astronomy & Space",
                        "status": "READY",
                        "ready_to_publish": "NO",
                        "novelty_discovery": True,
                        "whats_missing": "9:16 video + X thread draft",
                        "tam": 92, "x_tam": 92, "x_debate": 90, "qt_magnet": 90,
                        "visual_05s": 90, "visual_cinema": 92, "prestige": 92, "text_heavy": 0, "sfw_clean": 1,
                    }
                ],
            }
            (state_dir / "publish_backlog.json").write_text(json.dumps(backlog), encoding="utf-8")
            (state_dir / "rpinho_sci_published_ledger.json").write_text(
                json.dumps({"account": "@rpinho_sci", "tweets": [], "posts": []}),
                encoding="utf-8",
            )
            daemon.run_cycle(
                state_dir=state_dir,
                bookmarks_dir=None,
                skip_network=True,
                sync_rstate_enabled=False,
                now=datetime(2027, 1, 2, 15, 0, tzinfo=timezone.utc),
            )
            res = factory.run_once(
                queue_path=state_dir / "publish_packet_queue.json",
                backlog_path=state_dir / "publish_backlog.json",
                lock_path=state_dir / "factory.lock",
                runner=lambda cmd, cwd, timeout_s, log_path: 0,
                now=datetime(2027, 1, 2, 15, 5, tzinfo=timezone.utc),
            )
            self.assertEqual(res["status"], "completed")
            self.assertEqual(res["item_id"], "e2e-top-space")


if __name__ == "__main__":
    unittest.main()
