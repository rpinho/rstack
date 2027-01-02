import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parents[1] / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import backlog_ranker as ranker
import offline_algorithm_daemon as daemon


class TestOfflineAlgorithmDaemon(unittest.TestCase):
    def _make_backlog(self):
        return {
            "updated_at": "2027-01-02T00:00:00Z",
            "items": [
                {
                    "id": "space-next-flare",
                    "title": "NASA Roman Discovery of 12 Unreported Exoplanet Transits & Stars",
                    "genre": "Astronomy & Space",
                    "status": "READY",
                    "ready_to_publish": "YES",
                    "novelty_discovery": True,
                    "tam": 84,
                    "x_tam": 84,
                    "x_debate": 80,
                    "qt_magnet": 80,
                    "visual_05s": 86,
                    "prestige": 86,
                },
                {
                    "id": "bio-medical-audit",
                    "title": "10,500-Paper Clinical Trial Reporting Audit Across Oncology & Cardiology",
                    "genre": "Health & Medicine",
                    "status": "READY",
                    "ready_to_publish": "YES",
                    "conclusion_reversal": True,
                    "author_gate_override": True,
                    "tam": 90,
                    "x_tam": 90,
                    "x_debate": 88,
                    "qt_magnet": 88,
                    "visual_05s": 82,
                    "prestige": 88,
                },
                {
                    "id": "ai-bench-next",
                    "title": "FRONTIER-BENCH v2: Blind 25-Model Reasoning Evaluation",
                    "genre": "AI Benchmarks",
                    "status": "READY",
                    "ready_to_publish": "YES",
                    "tam": 83,
                    "x_tam": 84,
                    "x_debate": 82,
                    "qt_magnet": 82,
                    "visual_05s": 80,
                    "prestige": 82,
                },
            ],
        }

    def test_space_publish_penalizes_next_space_and_promotes_diverse_item(self):
        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td)
            backlog_path = state_dir / "publish_backlog.json"
            ledger_path = state_dir / "rpinho_sci_published_ledger.json"

            # Before posting Space: recent roots are medical & earth -> Space is unpenalized
            ledger_before = {
                "account": "@rpinho_sci",
                "tweets": [
                    {
                        "id": "1001",
                        "created_at": "2027-01-01T12:00:00Z",
                        "type": "root",
                        "text": "Audited 4,450 diabetes clinical trials for primary outcome reporting.",
                    },
                    {
                        "id": "1002",
                        "created_at": "2027-01-01T18:00:00Z",
                        "type": "root",
                        "text": "Bermuda Triangle 27,025 hurricane and ocean accident records audited.",
                    },
                ],
                "posts": [],
            }
            backlog_path.write_text(json.dumps(self._make_backlog()), encoding="utf-8")
            ledger_path.write_text(json.dumps(ledger_before), encoding="utf-8")

            snap_before = daemon.run_cycle(
                state_dir=state_dir,
                bookmarks_dir=None,
                skip_network=True,
                sync_rstate_enabled=False,
                now=datetime(2027, 1, 2, 13, 0, tzinfo=timezone.utc),
            )
            space_before = next(r for r in snap_before["top5"]["x_ready"] if r["id"] == "space-next-flare")
            self.assertEqual(space_before["x_diversity_penalty"], 0.0)

            # Now publish a Space root tweet (e.g. Black-Hole Galaxy Flare)
            ledger_after = json.loads(ledger_path.read_text(encoding="utf-8"))
            ledger_after["tweets"].append(
                {
                    "id": "1003",
                    "created_at": "2027-01-02T13:58:09Z",
                    "type": "root",
                    "text": "A previously unreported second mid-IR flare in a galaxy 1.5 billion light-years away (NASA WISE stars).",
                }
            )
            ledger_path.write_text(json.dumps(ledger_after), encoding="utf-8")

            snap_after = daemon.run_cycle(
                state_dir=state_dir,
                bookmarks_dir=None,
                skip_network=True,
                sync_rstate_enabled=False,
                now=datetime(2027, 1, 2, 14, 5, tzinfo=timezone.utc),
            )
            self.assertEqual(snap_after["recent_published_genres"][0], "space")
            space_after = next(r for r in snap_after["top5"]["x_ready"] if r["id"] == "space-next-flare")
            top1_after = snap_after["top5"]["x_ready"][0]

            # Space item must be penalized and a non-space item must take #1
            self.assertGreater(space_after["x_diversity_penalty"], 0.0)
            self.assertLess(space_after["x_mmr_score"], space_before["x_mmr_score"])
            self.assertNotEqual(top1_after["genre"], "space")

    def test_live_engagement_delta_and_reply_velocity(self):
        t0 = datetime(2027, 1, 2, 13, 0, tzinfo=timezone.utc)
        t1 = datetime(2027, 1, 2, 14, 30, tzinfo=timezone.utc)  # 1.5h later
        prev_tracked = {
            "2001": {"likes": 10, "replies": 2, "retweets": 1, "views": 500, "genre": "space"},
            "2002": {"likes": 50, "replies": 5, "retweets": 4, "views": 2000, "genre": "medical"},
        }
        cur_metrics = {
            "2001": {"likes": 25, "replies": 8, "retweets": 3, "views": 500, "genre": "space"},
            "2002": {"likes": 52, "replies": 5, "retweets": 4, "views": 2000, "genre": "medical"},
        }
        deltas, summary = daemon.compute_engagement_deltas(cur_metrics, prev_tracked, t1, t0)
        self.assertEqual(deltas["2001"]["delta_replies"], 6)
        self.assertEqual(deltas["2001"]["delta_likes"], 15)
        self.assertAlmostEqual(deltas["2001"]["replies_per_hour"], 4.0, places=2)
        self.assertEqual(summary["total_new_replies"], 6)
        self.assertEqual(summary["total_new_likes"], 17)
        self.assertEqual(summary["surging_roots"][0]["id"], "2001")

    def test_graceful_api_fallback_when_vxtwitter_and_zernio_fail(self):
        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td)
            (state_dir / "publish_backlog.json").write_text(json.dumps(self._make_backlog()), encoding="utf-8")
            (state_dir / "rpinho_sci_published_ledger.json").write_text(
                json.dumps(
                    {
                        "account": "@rpinho_sci",
                        "tweets": [
                            {
                                "id": "3001",
                                "created_at": "2027-01-02T13:58:09Z",
                                "type": "root",
                                "text": "Galaxy flare discovered in WISE space archive.",
                                "public_metrics": {"like_count": 7, "reply_count": 2, "retweet_count": 1, "impression_count": 300},
                            }
                        ],
                        "posts": [],
                    }
                ),
                encoding="utf-8",
            )

            def failing_vx(account, tid, timeout):
                return None

            def failing_zernio():
                raise RuntimeError("Zernio unreachable")

            snap = daemon.run_cycle(
                state_dir=state_dir,
                bookmarks_dir=None,
                delay_s=0.0,
                skip_network=False,
                fetcher=failing_vx,
                zernio_fetcher=failing_zernio,
                sync_rstate_enabled=False,
                min_ready_score=0.0,
                now=datetime(2027, 1, 2, 14, 15, tzinfo=timezone.utc),
            )
            self.assertEqual(snap["live_refresh"]["vxtwitter_ok"], 0)
            self.assertEqual(snap["live_refresh"]["vxtwitter_errors"], 1)
            self.assertFalse(snap["live_refresh"]["zernio_refreshed"])
            # Existing ledger metrics are preserved cleanly
            self.assertEqual(snap["tracked_roots"]["3001"]["likes"], 7)
            self.assertEqual(len(snap["top5"]["x_ready"]), 3)

    def test_fresh_bookmarks_36h_exponential_decay(self):
        with tempfile.TemporaryDirectory() as td:
            bm_dir = Path(td)
            now = datetime(2027, 1, 2, 15, 0, tzinfo=timezone.utc)
            fresh_ts = (now - timedelta(hours=1)).isoformat().replace("+00:00", "Z")
            old_ts = (now - timedelta(hours=72)).isoformat().replace("+00:00", "Z")
            payload = {
                "data": [
                    {
                        "id": "9001",
                        "created_at": fresh_ts,
                        "author_id": "u1",
                        "text": "New quantum gravity and spacetime physics paper from CERN.",
                    },
                    {
                        "id": "9002",
                        "created_at": old_ts,
                        "author_id": "u2",
                        "text": "New NASA exoplanet galaxy discovery from JWST.",
                    },
                ],
                "includes": {"users": [{"id": "u1", "username": "physicist"}, {"id": "u2", "username": "nasa"}]},
            }
            p = bm_dir / "2027-01-02-page-01.json"
            p.write_text(json.dumps(payload), encoding="utf-8")
            os.utime(p, (now.timestamp(), now.timestamp()))

            heat, scanned, active = daemon.scan_fresh_bookmarks_heat(bm_dir, now)
            self.assertEqual(scanned, 2)
            self.assertEqual(active, 2)
            # 1h-old physics bookmark (~0.98 weight) must strongly outweigh 72h-old space bookmark (0.25 weight)
            self.assertGreater(heat["physics"], heat["space"] * 3.0)

    def test_min_ready_floor_and_top3_auto_enqueue_invariant(self):
        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td)
            backlog = {
                "updated_at": "2027-01-02T00:00:00Z",
                "items": [
                    {
                        "id": "unpackaged-top-flagship",
                        "title": "Previously Unreported Black-Hole Galaxy Flare Across 10,000 Stars",
                        "genre": "Astronomy & Space",
                        "status": "READY",
                        "ready_to_publish": "NO",
                        "novelty_discovery": True,
                        "whats_missing": "9:16 video + X thread draft + Zenodo DOI",
                        "tam": 92, "x_tam": 92, "x_debate": 90, "qt_magnet": 90,
                        "visual_05s": 90, "visual_cinema": 92, "prestige": 92, "text_heavy": 0, "sfw_clean": 1,
                    },
                    {
                        "id": "held-embargo-item",
                        "title": "MH370 Sonar Gap 100M-Sample Posterior Synthesis",
                        "genre": "MH370",
                        "status": "SOCIAL_EMBARGO",
                        "social_hold": True,
                        "ready_to_publish": "NO",
                        "tam": 90, "x_tam": 90, "x_debate": 90, "qt_magnet": 90,
                        "visual_05s": 90, "visual_cinema": 92, "prestige": 92, "text_heavy": 0, "sfw_clean": 1,
                    },
                    {
                        "id": "ready-sub-floor-filler",
                        "title": "Routine Single-Note Calibration Check",
                        "genre": "Science",
                        "status": "READY_TO_PUBLISH",
                        "ready_to_publish": "YES",
                        "tam": 55, "x_tam": 55, "x_debate": 52, "qt_magnet": 50,
                        "visual_05s": 50, "visual_cinema": 45, "prestige": 65, "text_heavy": 1, "sfw_clean": 1,
                    },
                ],
            }
            (state_dir / "publish_backlog.json").write_text(json.dumps(backlog), encoding="utf-8")
            (state_dir / "rpinho_sci_published_ledger.json").write_text(
                json.dumps({"account": "@rpinho_sci", "tweets": [], "posts": []}),
                encoding="utf-8",
            )

            snap = daemon.run_cycle(
                state_dir=state_dir,
                bookmarks_dir=None,
                skip_network=True,
                sync_rstate_enabled=False,
                now=datetime(2027, 1, 2, 15, 0, tzinfo=timezone.utc),
            )
            # Sub-65 filler must NOT appear in top5.x_ready, must be in below_floor.x_ready
            self.assertEqual(snap["top5"]["x_ready"], [])
            self.assertEqual([r["id"] for r in snap["below_floor"]["x_ready"]], ["ready-sub-floor-filler"])

            # Unpackaged Top-3 flagship must be auto-enqueued; social_hold item must NOT be enqueued
            q_path = state_dir / "publish_packet_queue.json"
            self.assertTrue(q_path.exists())
            q_doc = json.loads(q_path.read_text(encoding="utf-8"))
            enqueued_ids = [r["id"] for r in q_doc["items"]]
            self.assertIn("unpackaged-top-flagship", enqueued_ids)
            self.assertNotIn("held-embargo-item", enqueued_ids)
            self.assertNotIn("ready-sub-floor-filler", enqueued_ids)
            entry = next(r for r in q_doc["items"] if r["id"] == "unpackaged-top-flagship")
            self.assertEqual(entry["status"], "pending")
            self.assertIn("video", entry["missing_artifacts"])
            self.assertIn("zenodo_doi", entry["missing_artifacts"])

            # Re-running cycle must NOT duplicate already in-flight pending item
            snap2 = daemon.run_cycle(
                state_dir=state_dir,
                bookmarks_dir=None,
                skip_network=True,
                sync_rstate_enabled=False,
                now=datetime(2027, 1, 2, 16, 0, tzinfo=timezone.utc),
            )
            self.assertEqual(snap2["packet_queue_enqueued"], [])
            q_doc2 = json.loads(q_path.read_text(encoding="utf-8"))
            self.assertEqual(len(q_doc2["items"]), 1)


if __name__ == "__main__":
    unittest.main()
