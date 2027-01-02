#!/usr/bin/env python3
"""Unit tests for tools/moonshot_factory.py."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import moonshot_factory as mf  # noqa: E402


def _sample_registry(tmp_path: Path) -> Path:
    reg = {
        "schema_version": "2.0",
        "updated_at": "2027-01-02T00:00:00Z",
        "moonshots": [
            {
                "id": "space-01-repeat-tdes",
                "field": "space",
                "hub_repo": "rpinho/space",
                "title": "Repeat TDEs",
                "breakthrough_claim": "Find repeat TDEs",
                "primary_public_data": "ZTF + NEOWISE",
                "falsification_test": "100k MC DRW",
                "status": "pending",
                "referee_votes": 3,
                "unanimous": True,
                "composite_score": 81.0,
            },
            {
                "id": "earth-01-mh370-multibeam-drift",
                "field": "earth",
                "hub_repo": "rpinho/mh370",
                "title": "MH370 Audit",
                "breakthrough_claim": "Scan multibeam",
                "primary_public_data": "Geoscience Australia",
                "falsification_test": "Injection-recovery",
                "status": "pending",
                "referee_votes": 3,
                "unanimous": True,
                "composite_score": 90.0,
                "social_hold": True,
            },
        ],
    }
    p = tmp_path / "MOONSHOTS.json"
    p.write_text(json.dumps(reg, indent=2), encoding="utf-8")
    return p


def test_select_priority_and_dry_run(tmp_path: Path):
    reg_path = _sample_registry(tmp_path)
    state_dir = tmp_path / "state"
    res = mf.run_once(registry_path=reg_path, state_dir=state_dir, dry_run=True)
    assert res["status"] == "dry_run"
    assert res["moonshot_id"] == "earth-01-mh370-multibeam-drift"
    assert (state_dir / "telemetry.jsonl").is_file()


def test_verified_positive_enqueues_non_hold(tmp_path: Path):
    reg_path = _sample_registry(tmp_path)
    state_dir = tmp_path / "state"
    enqueued = []

    def fake_worker(provider, prompt, work_dir, timeout=900):
        return "codex:gpt-6.3-astra", {
            "outcome": "verified_positive",
            "summary": "Found 2 repeat TDEs passing 100k MC DRW.",
            "primary_data_downloaded": True,
            "falsification_passed": True,
            "artifact_path": str(work_dir / "REPORT.md"),
            "post1_draft": "We found 2 decade-separated repeat TDEs.",
            "next_angle": "Follow-up spectroscopy",
        }

    def fake_enqueue(**kwargs):
        enqueued.append(kwargs)
        return {"id": kwargs["packet_id"]}

    backlog_path = tmp_path / "publish_backlog.json"
    backlog_path.write_text(json.dumps({"schema_version": 2, "items": []}), encoding="utf-8")

    res = mf.run_once(
        registry_path=reg_path,
        state_dir=state_dir,
        backlog_path=backlog_path,
        moonshot_id="space-01-repeat-tdes",
        worker_fn=fake_worker,
        enqueue_fn=fake_enqueue,
    )
    assert res["status"] == "ok"
    assert res["enqueued"] is True
    assert res["backlog_registered"] is True
    assert len(enqueued) == 1
    assert enqueued[0]["source_factory"] == "moonshot-factory"

    bl = json.loads(backlog_path.read_text(encoding="utf-8"))
    assert any(it["id"] == "moonshot-space-01-repeat-tdes" for it in bl["items"])

    updated = json.loads(reg_path.read_text(encoding="utf-8"))
    item = [m for m in updated["moonshots"] if m["id"] == "space-01-repeat-tdes"][0]
    assert item["status"] == "verified_positive"
    assert item["run_count"] == 1


def test_social_hold_never_enqueues_social(tmp_path: Path):
    reg_path = _sample_registry(tmp_path)
    state_dir = tmp_path / "state"
    enqueued = []

    def fake_worker(provider, prompt, work_dir, timeout=900):
        return "codex:gpt-6.3-astra", {
            "outcome": "verified_positive",
            "summary": "Found acoustic contact.",
            "primary_data_downloaded": True,
            "falsification_passed": True,
            "artifact_path": str(work_dir / "REPORT.md"),
            "post1_draft": "Hold",
            "next_angle": "Verify",
        }

    res = mf.run_once(
        registry_path=reg_path,
        state_dir=state_dir,
        moonshot_id="earth-01-mh370-multibeam-drift",
        worker_fn=fake_worker,
        enqueue_fn=lambda **kw: enqueued.append(kw),
    )
    assert res["status"] == "ok"
    assert res["enqueued"] is False
    assert enqueued == []
