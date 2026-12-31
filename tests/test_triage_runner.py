#!/usr/bin/env python3
"""Unit tests for tools/triage_runner.py."""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

import triage_runner as tr  # noqa: E402


def _make_bookmark_file(path: Path, tweets: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"data": tweets}), encoding="utf-8")


def _make_repo_fixture(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    state = repo / "state"
    state.mkdir(parents=True, exist_ok=True)

    ideas_backlog = {
        "schema_version": 2,
        "items": [
            {
                "id": "crisp-clinical-audit",
                "title": "CONSORT RCT Missing-Patient Audit on Europe PMC XML",
                "hub_repo": "example/science",
                "pillar": "open-science-audits",
                "x_score": 90.0,
                "ig_tiktok_score": 82.0,
                "tam": 92,
                "effort": "Low",
                "hook": "Automated forensic scanner over Europe PMC XML and ClinicalTrials.gov RCTs to verify exact participant dropout counts.",
                "status": "UNSTARTED",
            },
            {
                "id": "fuzzy-blocked-study",
                "title": "Deep Sea Mystery Search",
                "hub_repo": "example/ocean",
                "pillar": "earth-ocean-history",
                "x_score": 87.0,
                "ig_tiktok_score": 82.0,
                "tam": 92,
                "effort": "High",
                "hook": "Needs high-res sonar survey and human review (SOCIAL EMBARGO).",
                "status": "UNSTARTED",
            },
            {
                "id": "already-piloted-bench",
                "title": "CDC Mortality Counterfactual Audit",
                "hub_repo": "example/science",
                "pillar": "open-science-audits",
                "x_score": 88.0,
                "ig_tiktok_score": 85.0,
                "tam": 91,
                "effort": "Low",
                "hook": "Exact CDC life-table counterfactual verification.",
                "status": "PILOTED",
            },
        ],
    }
    (state / "ideas_backlog.json").write_text(
        json.dumps(ideas_backlog), encoding="utf-8"
    )

    moonshots = {
        "schema_version": 1,
        "moonshots": [
            {
                "id": "moonshot-bio",
                "title": "Novel Biology Discovery",
                "domain": "biology",
                "hub_repo": "example/biology",
                "status": "BLOCKED_NEEDS_BREAKTHROUGH",
                "why_blocked": "Needs a new mechanism.",
                "next_angles": [
                    "Scan PDB and ChEMBL open-access pockets for deterministic off-target audit."
                ],
            }
        ],
    }
    (state / "moonshots_backlog.json").write_text(
        json.dumps(moonshots), encoding="utf-8"
    )
    return repo


def test_ingest_multi_account_bookmarks_and_dedup(tmp_path: Path) -> None:
    bm_dir = tmp_path / "bookmarks"
    now = dt.datetime(2026, 12, 31, 12, 0, tzinfo=dt.timezone.utc)

    _make_bookmark_file(
        bm_dir / "2026-12-30-page-01.json",
        [
            {
                "id": "1001",
                "created_at": "2026-12-30T10:00:00Z",
                "text": "Shared crisp benchmark on arXiv dataset with exact Monte Carlo verifier.",
                "public_metrics": {"like_count": 200, "bookmark_count": 50, "retweet_count": 20},
            },
            {
                "id": "1002",
                "created_at": "2026-12-29T10:00:00Z",
                "text": "Decentralized betting pool to dox judges and violent criminals.",
                "public_metrics": {"like_count": 500, "bookmark_count": 100, "retweet_count": 80},
            },
        ],
    )
    _make_bookmark_file(
        bm_dir / "2026-12-30-sci-page-01.json",
        [
            {
                "id": "1001",
                "created_at": "2026-12-30T10:00:00Z",
                "note_tweet": {
                    "text": "Shared crisp benchmark on arXiv dataset with exact Monte Carlo verifier."
                },
                "_source_account": "sci_acct",
                "public_metrics": {"like_count": 200, "bookmark_count": 50, "retweet_count": 20},
            },
            {
                "id": "1003",
                "created_at": "2026-12-30T11:00:00Z",
                "text": "New NASA Roman FITS dataset released for blind transient shift-and-stack audit.",
                "_source_account": "sci_acct",
                "public_metrics": {"like_count": 90, "bookmark_count": 30, "retweet_count": 10},
            },
        ],
    )
    # Old file outside 30-day window should be skipped
    _make_bookmark_file(
        bm_dir / "2025-01-01-page-01.json",
        [{"id": "9999", "created_at": "2025-01-01T00:00:00Z", "text": "Ancient bookmark"}],
    )

    cfg = tmp_path / "triage_accounts.json"
    cfg.write_text(
        json.dumps(
            {
                "accounts": [
                    {
                        "name": "acct_a",
                        "kind": "bookmarks",
                        "path": str(bm_dir),
                        "file_glob": "*.json",
                        "exclude_substring": "-sci-",
                    },
                    {
                        "name": "acct_b",
                        "kind": "bookmarks",
                        "path": str(bm_dir),
                        "file_glob": "*-sci-*.json",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    accounts = tr.load_accounts_config(cfg)
    items, stats = tr.ingest_bookmarks(accounts, days=30, now=now)
    by_id = {it["id"]: it for it in items}

    assert "x-bm-1001" in by_id
    assert "x-bm-1002" in by_id
    assert "x-bm-1003" in by_id
    assert "x-bm-9999" not in by_id
    assert len(by_id["x-bm-1001"]["accounts"]) == 2
    assert stats["acct_a"]["files_scanned"] == 1
    assert stats["acct_b"]["files_scanned"] == 1


def test_rank_separates_crisp_autonomous_from_fuzzy(tmp_path: Path) -> None:
    repo = _make_repo_fixture(tmp_path)
    lanes = tmp_path / "lanes"
    # Active public lane idea + retired lean-golf lane + private lane idea
    (lanes / "space").mkdir(parents=True)
    (lanes / "space" / "IDEAS.jsonl").write_text(
        json.dumps(
            {
                "id": "abc123456789",
                "created": "2026-12-30T10:00:00+00:00",
                "claim": "Verify Gaia DR4 and TESS FITS lightcurves with exact bootstrap outlier audit",
                "test": "Run deterministic blind calibration",
                "bar": "p-value < 1e-4",
                "status": "new",
                "data_tags": [],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    (lanes / "lean-golf").mkdir(parents=True)
    (lanes / "lean-golf" / "IDEAS.jsonl").write_text(
        json.dumps(
            {
                "id": "retired999",
                "created": "2026-12-30T10:00:00+00:00",
                "claim": "Retired lean golf proof",
                "status": "new",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    (lanes / "math").mkdir(parents=True)
    (lanes / "math" / "IDEAS.jsonl").write_text(
        json.dumps(
            {
                "id": "priv12345678",
                "created": "2026-12-30T10:00:00+00:00",
                "claim": "Private archive audit on arXiv dataset",
                "status": "new",
                "data_tags": ["private"],
            }
        )
        + "\n",
        encoding="utf-8",
    )

    now = dt.datetime(2026, 12, 31, 12, 0, tzinfo=dt.timezone.utc)
    ingested = tr.run_ingest(
        repo_root=repo,
        accounts_config=tmp_path / "missing.json",
        lanes_dir=lanes,
        days=30,
        now=now,
    )
    # Retired lean-golf must not be ingested
    assert all("lean-golf" not in c["id"] for c in ingested["candidates"])

    ranked = tr.run_rank(ingested, now=now)
    crisp_ids = {c["id"] for c in ranked["crisp_autonomous"]}
    fuzzy_by_id = {c["id"]: c for c in ranked["fuzzy_human_needed"]}

    assert "crisp-clinical-audit" in crisp_ids
    assert "lane-space-abc123456789" in crisp_ids
    assert "fuzzy-blocked-study" in fuzzy_by_id
    assert "social_hold" in fuzzy_by_id["fuzzy-blocked-study"]["fuzzy_reasons"]
    assert "already-piloted-bench" in fuzzy_by_id
    assert "already_piloted" in fuzzy_by_id["already-piloted-bench"]["fuzzy_reasons"]
    assert "lane-math-priv12345678" in fuzzy_by_id
    assert "private_data_tag" in fuzzy_by_id["lane-math-priv12345678"]["fuzzy_reasons"]
    assert "moonshot-bio" in fuzzy_by_id


def test_select_pilot_writes_queue_and_enqueues_sqlite(tmp_path: Path) -> None:
    repo = _make_repo_fixture(tmp_path)
    state_dir = tmp_path / "state_out"
    wq_path = tmp_path / "work_queue.sqlite"
    # Create empty sqlite file so select-pilot detects its presence and enqueues
    sqlite3.connect(str(wq_path)).close()

    ingested = tr.run_ingest(
        repo_root=repo,
        accounts_config=tmp_path / "missing.json",
        lanes_dir=tmp_path / "no_lanes",
        days=30,
    )
    ranked = tr.run_rank(ingested)
    pq = tr.run_select_pilot(
        ranked=ranked,
        top_n=2,
        state_dir=state_dir,
        work_queue_path=wq_path,
        repo_root=repo,
        sync_state=False,
        dry_run=False,
    )

    assert (state_dir / "pilot_queue.json").exists()
    assert (state_dir / "latest_report.md").exists()
    assert len(pq["pilots"]) == 1
    assert pq["pilots"][0]["id"] == "crisp-clinical-audit"
    assert pq["enqueued_work_queue_ids"] == ["crisp-clinical-audit"]

    conn = sqlite3.connect(str(wq_path))
    rows = conn.execute("SELECT id, status FROM work_queue").fetchall()
    conn.close()
    assert rows == [("crisp-clinical-audit", "queued")]


def test_cli_run_dry_run_writes_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = _make_repo_fixture(tmp_path)
    state_dir = tmp_path / "dry_state"
    rc = tr.main(
        [
            "run",
            "--repo-root",
            str(repo),
            "--state-dir",
            str(state_dir),
            "--accounts-config",
            str(tmp_path / "missing.json"),
            "--lanes-dir",
            str(tmp_path / "no_lanes"),
            "--dry-run",
            "--json",
        ]
    )
    assert rc == 0
    assert not state_dir.exists()
    out = json.loads(capsys.readouterr().out)
    assert out["dry_run"] is True
    assert out["pilots"][0]["id"] == "crisp-clinical-audit"
