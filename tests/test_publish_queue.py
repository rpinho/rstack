"""Unit & integration tests for the End-to-End Factory -> Publish Queue -> Signal Bus pipeline."""

from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import audit_worker  # noqa: E402
import disease_rct_factory  # noqa: E402
import publish_queue as pq  # noqa: E402


def _valid_packet(
    pid: str = "study-alpha-v1",
    *,
    priority: int = 80,
    post1: str | None = None,
    reply1: str | None = None,
    github_url: str = "https://github.com/rpinho/science/tree/main/study_alpha",
    zenodo_doi: str = "10.5281/zenodo.25799999",
) -> dict:
    return {
        "id": pid,
        "title": f"Verified Study {pid}",
        "priority": priority,
        "platforms": ["x", "ig_reel"],
        "post1_text": post1
        or (
            "I recomputed 120 open-access clinical trial tables from raw XML and found "
            "4 published studies whose headline numbers did not match their own source data."
        ),
        "reply1_text": reply1
        or f"Full code and data: {github_url}\nArchive: https://doi.org/{zenodo_doi}",
        "github_url": github_url,
        "zenodo_doi": zenodo_doi,
        "source_factory": "test_suite",
    }


def _write_ledger(path: Path, entries: list[dict]) -> Path:
    path.write_text(json.dumps({"account": "@rpinho_sci", "posts": entries}, indent=2), encoding="utf-8")
    return path


def test_enqueue_passes_clean_packet(tmp_path: Path) -> None:
    res = pq.enqueue_packet(_valid_packet(), state_dir=tmp_path)
    assert res["ok"] is True
    assert res["status"] == "READY"
    queue = pq.load_queue(tmp_path)
    assert len(queue["packets"]) == 1
    assert queue["packets"][0]["id"] == "study-alpha-v1"
    assert pq.pop_signals(state_dir=tmp_path) == []


def test_enqueue_rejects_em_dash_and_rhetorical_question(tmp_path: Path) -> None:
    bad_em = _valid_packet(
        "bad-em",
        post1="I tested 10 models \u2014 and only 1 passed the clinical trial check.",
    )
    res_em = pq.enqueue_packet(bad_em, state_dir=tmp_path)
    assert res_em["ok"] is False
    assert any("EDITORIAL_LINT_POST1_FAIL" in e for e in res_em["errors"])

    bad_q = _valid_packet(
        "bad-q",
        post1="Can AI really beat a cardiologist on raw trial tables? I tested 10 models.",
    )
    res_q = pq.enqueue_packet(bad_q, state_dir=tmp_path)
    assert res_q["ok"] is False
    assert any("EDITORIAL_LINT_POST1_FAIL" in e for e in res_q["errors"])

    assert pq.load_queue(tmp_path)["packets"] == []


def test_enqueue_rejects_missing_github_or_zenodo_by_default(tmp_path: Path) -> None:
    no_doi = _valid_packet(
        "missing-doi",
        reply1="Full code: https://github.com/rpinho/science/tree/main/study_alpha",
        zenodo_doi="",
    )
    res = pq.enqueue_packet(no_doi, state_dir=tmp_path)
    assert res["ok"] is False
    assert any("LAUNCH_POSTFLIGHT_FAIL" in e for e in res["errors"])

    # Explicit opt-out allows pending DOI bundles (e.g. private repo until launch)
    res_ok = pq.enqueue_packet(no_doi, state_dir=tmp_path, no_zenodo=True)
    assert res_ok["ok"] is True


def test_preempt_moves_packet_to_slot_one(tmp_path: Path) -> None:
    assert pq.enqueue_packet(_valid_packet("slot-a", priority=90), state_dir=tmp_path)["ok"]
    assert pq.enqueue_packet(_valid_packet("slot-b", priority=50), state_dir=tmp_path)["ok"]

    st_before = pq.get_status(state_dir=tmp_path, ledger_path=None)
    assert [x["id"] for x in st_before["ready_queue"]] == ["slot-a", "slot-b"]

    pre = pq.preempt_packet("slot-b", state_dir=tmp_path)
    assert pre["ok"] is True
    st_after = pq.get_status(state_dir=tmp_path, ledger_path=None)
    assert [x["id"] for x in st_after["ready_queue"]] == ["slot-b", "slot-a"]


def test_cadence_hold_tick_pop_and_mark_published(tmp_path: Path) -> None:
    assert pq.enqueue_packet(_valid_packet("pkt-1", priority=100), state_dir=tmp_path)["ok"]
    assert pq.enqueue_packet(_valid_packet("pkt-2", priority=80), state_dir=tmp_path)["ok"]

    # Ledger has a root launch at 00:35Z AND a cold reply at 02:15Z (replies must NOT reset 3h cadence!)
    ledger = _write_ledger(
        tmp_path / "ledger.json",
        [
            {
                "tweet_id": "1001",
                "type": "root",
                "posted_at": "2027-01-01T00:35:00Z",
                "text": "SOCCER-BENCH launch root post",
            },
            {
                "tweet_id": "1002",
                "type": "cold_reply",
                "in_reply_to": "999",
                "posted_at": "2027-01-01T02:15:00Z",
                "text": "Reply to someone else",
            },
        ],
    )

    # At 02:25Z (1h50m after root): cadence_wait, pending_approvals stays []
    t_early = dt.datetime(2027, 1, 1, 2, 25, tzinfo=dt.timezone.utc)
    r_early = pq.tick_queue(state_dir=tmp_path, ledger_path=ledger, now=t_early)
    assert r_early["action"] == "cadence_wait"
    assert r_early["seconds_until_next_slot"] == 70 * 60
    assert pq.pop_signals(state_dir=tmp_path) == []

    # Hold blocks promotion even after 3h elapsed
    assert pq.set_hold("save slot for breaking paper", state_dir=tmp_path)["ok"]
    t_due = dt.datetime(2027, 1, 1, 3, 40, tzinfo=dt.timezone.utc)
    r_held = pq.tick_queue(state_dir=tmp_path, ledger_path=ledger, now=t_due)
    assert r_held["action"] == "held"
    assert pq.pop_signals(state_dir=tmp_path) == []

    # Unhold + tick promotes pkt-1 to PENDING_APPROVAL and writes pending_approvals.json
    assert pq.clear_hold(state_dir=tmp_path)["ok"]
    r_prom = pq.tick_queue(state_dir=tmp_path, ledger_path=ledger, now=t_due)
    assert r_prom["action"] == "promoted_to_pending_approval"
    assert r_prom["promoted_id"] == "pkt-1"
    signals = pq.pop_signals(state_dir=tmp_path)
    assert len(signals) == 1
    assert signals[0]["id"] == "pkt-1"
    assert signals[0]["status"] == "PENDING_APPROVAL"

    # Second tick while pkt-1 is still pending does NOT flood pending_approvals.json
    r_dup = pq.tick_queue(state_dir=tmp_path, ledger_path=ledger, now=t_due + dt.timedelta(minutes=15))
    assert r_dup["action"] == "signal_already_pending"
    assert len(pq.pop_signals(state_dir=tmp_path)) == 1

    # mark-published clears signal, records URLs, and resets 3h cadence clock
    t_pub = dt.datetime(2027, 1, 1, 3, 50, tzinfo=dt.timezone.utc)
    r_pub = pq.mark_published(
        "pkt-1",
        urls={"x": "https://x.com/rpinho_sci/status/2139000000000000001"},
        state_dir=tmp_path,
        now=t_pub,
    )
    assert r_pub["ok"] is True
    assert pq.pop_signals(state_dir=tmp_path) == []

    # 1h later (04:50Z), pkt-2 waits for 06:50Z
    r_wait2 = pq.tick_queue(state_dir=tmp_path, ledger_path=ledger, now=t_pub + dt.timedelta(hours=1))
    assert r_wait2["action"] == "cadence_wait"
    assert r_wait2["next_packet_id"] == "pkt-2"

    # At 06:55Z with --auto-publish, pkt-2 triggers auto_publish_due
    r_auto = pq.tick_queue(
        state_dir=tmp_path,
        ledger_path=ledger,
        auto_publish=True,
        now=t_pub + dt.timedelta(hours=3, minutes=5),
    )
    assert r_auto["action"] == "auto_publish_due"
    assert r_auto["promoted_id"] == "pkt-2"

    # Reject clears pending_approvals.json
    r_rej = pq.reject_packet("pkt-2", reason="superseded", state_dir=tmp_path)
    assert r_rej["ok"] is True
    assert pq.pop_signals(state_dir=tmp_path) == []


def test_enqueue_verified_artifact_egress_gate_and_clean_pass(tmp_path: Path) -> None:
    clean_file = tmp_path / "clean_report.md"
    clean_file.write_text("# Verified Report\n\nAll numbers match primary tables.\n", encoding="utf-8")

    res_ok = pq.enqueue_verified_artifact(
        packet_id="verified-clean-1",
        title="Verified Clean Study",
        source_factory="unit_test",
        post1_text=(
            "I recomputed 50 open-access cardiology tables and verified a published "
            "arithmetic discrepancy that flipped one secondary endpoint."
        ),
        reply1_text=(
            "Code: https://github.com/rpinho/science/tree/main/cardio_check\n"
            "DOI: https://doi.org/10.5281/zenodo.25799998"
        ),
        artifact_path=clean_file,
        github_url="https://github.com/rpinho/science/tree/main/cardio_check",
        zenodo_doi="10.5281/zenodo.25799998",
        state_dir=tmp_path,
        run_egress_gate=True,
    )
    assert res_ok["ok"] is True

    # Artifact containing a leaked private email must be blocked by egress-gate (if installed)
    if pq._resolve_egress_gate_bin():
        dirty_file = tmp_path / "dirty_report.md"
        fake_email = "author.person" + "@" + "harvard.edu"
        dirty_file.write_text(f"Contact author at {fake_email} for raw sheet.\n", encoding="utf-8")
        res_bad = pq.enqueue_verified_artifact(
            packet_id="verified-dirty-1",
            title="Dirty Study",
            source_factory="unit_test",
            post1_text="I recomputed 50 open-access cardiology tables and verified one error.",
            reply1_text="Code: https://github.com/rpinho/science/tree/main/cardio_check",
            artifact_path=dirty_file,
            github_url="https://github.com/rpinho/science/tree/main/cardio_check",
            no_zenodo=True,
            state_dir=tmp_path,
            run_egress_gate=True,
        )
        assert res_bad["ok"] is False
        assert res_bad.get("stage") == "egress_gate_scan"


def test_factory_hooks_enqueue_into_publish_queue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pq, "DEFAULT_STATE_DIR", tmp_path)
    # Re-bind default arg via wrapper so factory helpers write into tmp_path
    orig_fn = pq.enqueue_verified_artifact

    def _patched_enqueue(**kwargs):
        kwargs.setdefault("state_dir", tmp_path)
        return orig_fn(**kwargs)

    monkeypatch.setattr(audit_worker, "enqueue_verified_artifact", _patched_enqueue)
    monkeypatch.setattr(disease_rct_factory, "enqueue_verified_artifact", _patched_enqueue)

    # 1. audit_worker confirmed draft hook
    draft_path = audit_worker.emit_claim_vs_reality_draft(
        tmp_path / "drafts",
        "10.1038/s41598-026-00001-1",
        {"subject": "Correction confirmed", "snippet": "Thank you, we will issue a correction."},
        {
            "journal": "Scientific Reports",
            "severity": "Major",
            "short_finding": "Table 2 row totals summed to 114 percent instead of 100 percent",
            "github_url": "https://github.com/rpinho/science/tree/main/audit_demo",
            "zenodo_doi": "10.5281/zenodo.25799997",
        },
    )
    aw_res = audit_worker._enqueue_confirmed_audit_draft(
        draft_path,
        "10.1038/s41598-026-00001-1",
        {"subject": "Correction confirmed"},
        {
            "journal": "Scientific Reports",
            "severity": "Major",
            "short_finding": "Table 2 row totals summed to 114 percent instead of 100 percent",
            "github_url": "https://github.com/rpinho/science/tree/main/audit_demo",
            "zenodo_doi": "10.5281/zenodo.25799997",
        },
    )
    assert aw_res["ok"] is True

    # 2. disease_rct_factory verified L2/L3 hook
    run_file = tmp_path / "run_demo.json"
    run_file.write_text(json.dumps({"status": "OK", "verified": 1}), encoding="utf-8")
    rct_res = disease_rct_factory._enqueue_verified_factory_run(
        {"slug": "glp1-obesity-weight-loss", "name": "GLP-1 Obesity Trials"},
        [
            {
                "id": "factory101-glp1-demo",
                "title": "GLP-1 Obesity Trial Table Reversal",
                "summary": "recomputing the reported group counts flipped the headline weight-loss benefit to noise",
                "github_url": "https://github.com/rpinho/science/tree/main/glp1_demo",
                "zenodo_doi": "10.5281/zenodo.25799996",
                "conclusion_reversal": True,
            }
        ],
        run_file,
    )
    assert len(rct_res) == 1
    assert rct_res[0]["ok"] is True

    queued_ids = {p["id"] for p in pq.load_queue(tmp_path)["packets"]}
    assert "audit-confirmed-10.1038_s41598-026-00001-1" in queued_ids
    assert "factory101-glp1-demo" in queued_ids


def test_cli_end_to_end(tmp_path: Path) -> None:
    pkt_file = tmp_path / "pkt.json"
    pkt_file.write_text(json.dumps(_valid_packet("cli-pkt-1")), encoding="utf-8")

    p1 = subprocess.run(
        [sys.executable, str(TOOLS_DIR / "publish_queue.py"), "--state-dir", str(tmp_path), "enqueue", "--packet", str(pkt_file), "--json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert p1.returncode == 0, p1.stderr
    assert json.loads(p1.stdout)["ok"] is True

    p2 = subprocess.run(
        [sys.executable, str(TOOLS_DIR / "publish_queue.py"), "--state-dir", str(tmp_path), "--ledger", str(tmp_path / "none.json"), "tick"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert p2.returncode == 0, p2.stderr
    assert json.loads(p2.stdout)["action"] == "promoted_to_pending_approval"

    p3 = subprocess.run(
        [sys.executable, str(TOOLS_DIR / "publish_queue.py"), "--state-dir", str(tmp_path), "pop-signals", "--json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert p3.returncode == 0
    sigs = json.loads(p3.stdout)
    assert len(sigs) == 1 and sigs[0]["id"] == "cli-pkt-1"
