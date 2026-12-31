#!/usr/bin/env python3
"""Unit tests for tools/work_queue.py and tools/audit_worker.py."""

from __future__ import annotations

import concurrent.futures
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

import audit_worker  # noqa: E402
from work_queue import WorkQueue  # noqa: E402


def test_wal_mode_and_idempotent_enqueue(tmp_path: Path) -> None:
    db = tmp_path / "work_queue.sqlite"
    wq = WorkQueue(db)

    conn = sqlite3.connect(str(db))
    mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    conn.close()
    assert str(mode).lower() == "wal"

    r1 = wq.enqueue("factory101_finding", "doi:10.1001/test.001", {"doi": "10.1001/test.001"}, priority=100)
    r2 = wq.enqueue("factory101_finding", "doi:10.1001/test.001", {"doi": "10.1001/test.001"}, priority=50)
    assert r1["inserted"] is True
    assert r2["inserted"] is False
    assert r1["id"] == r2["id"]
    assert wq.stats()["total"] == 1
    assert wq.stats()["by_status"]["queued"] == 1


def test_priority_order_and_atomic_concurrent_lease(tmp_path: Path) -> None:
    wq = WorkQueue(tmp_path / "work_queue.sqlite")
    for i in range(12):
        prio = 100 if i == 5 else 50
        wq.enqueue("pmc_doi", f"doi:10.1000/item.{i}", {"idx": i}, priority=prio)

    # First lease must pick the highest priority item (idx=5)
    first = wq.lease("worker-lead", lease_seconds=600)
    assert first is not None
    assert first["key"] == "doi:10.1000/item.5"
    assert first["status"] == "leased"
    assert first["attempts"] == 1

    # Concurrent workers leasing remaining 11 items must never collide
    def _worker(wid: int) -> list[str]:
        keys: list[str] = []
        while True:
            item = wq.lease(f"worker-{wid}", lease_seconds=600)
            if item is None:
                break
            keys.append(item["key"])
        return keys

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_worker, range(4)))

    leased_keys = [k for sub in results for k in sub]
    assert len(leased_keys) == 11
    assert len(set(leased_keys)) == 11
    assert "doi:10.1000/item.5" not in leased_keys
    assert wq.stats()["by_status"]["leased"] == 12
    assert wq.stats()["by_status"]["queued"] == 0


def test_heartbeat_and_lease_expiry_requeue(tmp_path: Path) -> None:
    wq = WorkQueue(tmp_path / "work_queue.sqlite")
    wq.enqueue("pmc_doi", "doi:10.1000/exp.1", {"x": 1}, priority=80, max_attempts=2, now=1000.0)

    item = wq.lease("w1", lease_seconds=60, now=1000.0)
    assert item is not None
    assert item["lease_expires_at"] == pytest.approx(1060.0)

    # Wrong worker cannot heartbeat
    assert wq.heartbeat(item["id"], "w-other", lease_seconds=120, now=1020.0) is False
    # Correct worker extends lease
    assert wq.heartbeat(item["id"], "w1", lease_seconds=120, now=1020.0) is True
    refreshed = wq.get(item["id"])
    assert refreshed is not None
    assert refreshed["lease_expires_at"] == pytest.approx(1140.0)

    # Not expired yet at t=1100
    assert wq.requeue_expired(now=1100.0) == 0
    # Expired at t=1141 -> requeued because attempts(1) < max_attempts(2)
    assert wq.stats(now=1141.0)["expired_leases"] == 1
    assert wq.requeue_expired(now=1141.0) == 1
    after = wq.get(item["id"])
    assert after is not None
    assert after["status"] == "queued"

    # Lease a second time (attempts=2 == max_attempts), then expire -> marked failed
    item2 = wq.lease("w2", lease_seconds=60, now=1150.0)
    assert item2 is not None
    assert item2["attempts"] == 2
    assert wq.requeue_expired(now=1220.0) == 1
    dead = wq.get(item["id"])
    assert dead is not None
    assert dead["status"] == "failed"


def test_complete_and_fail_retry_semantics(tmp_path: Path) -> None:
    wq = WorkQueue(tmp_path / "work_queue.sqlite")
    wq.enqueue("pmc_doi", "doi:10.1000/c.1", {}, max_attempts=3)
    wq.enqueue("pmc_doi", "doi:10.1000/f.1", {}, max_attempts=3)
    wq.enqueue("pmc_doi", "doi:10.1000/f.2", {}, max_attempts=3)

    a = wq.lease("w1")
    b = wq.lease("w1")
    c = wq.lease("w1")
    assert a and b and c

    assert wq.complete(a["id"], {"outcome": "verified"}, worker_id="w1") is True
    done_a = wq.get(a["id"])
    assert done_a and done_a["status"] == "completed"
    assert done_a["result"] == {"outcome": "verified"}

    # Fail with retry=True -> goes back to queued
    fb = wq.fail(b["id"], "transient timeout", retry=True, worker_id="w1")
    assert fb["updated"] is True
    assert fb["status"] == "queued"

    # Fail with retry=False -> immediately failed
    fc = wq.fail(c["id"], "permanent parse error", retry=False, worker_id="w1")
    assert fc["updated"] is True
    assert fc["status"] == "failed"

    st = wq.stats()
    assert st["by_status"] == {"queued": 1, "leased": 0, "completed": 1, "failed": 1}


def test_ledger_append_scrubs_emails_and_draft_has_no_em_dash(tmp_path: Path) -> None:
    ledger_dir = tmp_path / "science_ledger"
    res = audit_worker.append_to_ledger(
        ledger_dir,
        {
            "doi": "10.1001/example.2026.01",
            "pmcid": "PMC9999999",
            "journal": "Test Journal",
            "year": 2026,
            "severity": "Fatal",
            "short_finding": "Primary p-value flips from 0.04 to 0.21 — contact test.author@example.edu",
            "author_status": "verified_not_yet_contacted",
        },
    )
    assert res["appended"] is True
    raw_json = (ledger_dir / "audit_ledger.json").read_text(encoding="utf-8")
    raw_md = (ledger_dir / "AUDIT_LEDGER.md").read_text(encoding="utf-8")
    assert "test.author@example.edu" not in raw_json
    assert "test.author@example.edu" not in raw_md
    assert "\u2014" not in raw_json
    assert "\u2014" not in raw_md

    # Idempotent second append
    res2 = audit_worker.append_to_ledger(
        ledger_dir,
        {"doi": "10.1001/example.2026.01", "severity": "Fatal", "short_finding": "dup"},
    )
    assert res2["appended"] is False

    # Draft emitter
    draft_path = audit_worker.emit_claim_vs_reality_draft(
        tmp_path / "drafts",
        "10.1001/example.2026.01",
        {"subject": "Re: Question — 10.1001/example.2026.01", "snippet": "We will issue a correction."},
        {"journal": "Test Journal", "severity": "Fatal", "short_finding": "Primary p-value flips."},
    )
    draft_txt = draft_path.read_text(encoding="utf-8")
    assert "\u2014" not in draft_txt
    assert "Claim vs. Reality" in draft_txt


def test_audit_worker_cli_status_dry_run_and_factory101_ingest(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    ledger_dir = tmp_path / "ledger"
    f101_dir = tmp_path / "f101_runs"
    f101_dir.mkdir(parents=True)

    sample_run = {
        "slice_slug": "cardiology-test",
        "parsed_result": {
            "findings": [
                {
                    "id": "f-major",
                    "title": "Sample Major RCT Error",
                    "doi": "10.1001/sample.2026.100",
                    "pmid": "12345678",
                    "journal": "JAMA Network Open",
                    "year": 2026,
                    "severity": "Major",
                    "verified": True,
                    "conclusion_reversal": False,
                    "issue_type": "table_mismatch",
                    "reported_claim": "HR 0.60 (0.31-1.16)",
                    "recomputed_result": "Text gives upper limit 1.19 across margin",
                    "evidence_urls": ["https://pmc.ncbi.nlm.nih.gov/articles/PMC1234567/"],
                },
                {
                    "id": "f-minor",
                    "title": "Sample Minor Typo",
                    "doi": "10.1001/sample.2026.101",
                    "severity": "Minor",
                    "verified": True,
                },
            ]
        },
    }
    (f101_dir / "20261231T000000Z_cardiology-test.json").write_text(
        json.dumps(sample_run), encoding="utf-8"
    )

    worker_script = str(REPO_ROOT / "tools" / "audit_worker.py")

    # --enqueue-from-factory101
    p_enq = subprocess.run(
        [
            sys.executable,
            worker_script,
            "--enqueue-from-factory101",
            "--state-dir",
            str(state_dir),
            "--ledger-dir",
            str(ledger_dir),
            "--factory101-dir",
            str(f101_dir),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert p_enq.returncode == 0, p_enq.stderr
    enq_data = json.loads(p_enq.stdout)
    assert enq_data["factory101_ingest"]["enqueued"] == 1
    assert enq_data["queue_stats"]["by_status"]["queued"] == 1

    # --status
    p_status = subprocess.run(
        [
            sys.executable,
            worker_script,
            "--status",
            "--state-dir",
            str(state_dir),
            "--ledger-dir",
            str(ledger_dir),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert p_status.returncode == 0, p_status.stderr
    st_data = json.loads(p_status.stdout)
    assert st_data["queue"]["total"] == 1

    # --dry-run
    p_dry = subprocess.run(
        [
            sys.executable,
            worker_script,
            "--dry-run",
            "--skip-gmail",
            "--state-dir",
            str(state_dir),
            "--ledger-dir",
            str(ledger_dir),
            "--factory101-dir",
            str(f101_dir),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert p_dry.returncode == 0, p_dry.stderr
    dry_data = json.loads(p_dry.stdout)
    assert dry_data["dry_run"] is True
    assert dry_data["stages"]["ingest"]["factory101"]["skipped_existing_queue"] == 1
