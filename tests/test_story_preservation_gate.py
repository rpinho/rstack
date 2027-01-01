"""Regression tests for tools/story_preservation_gate.py and publish_queue integration."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import publish_queue as pq  # noqa: E402
import story_preservation_gate as spg  # noqa: E402


def _audit_contract() -> dict:
    return {
        "owner_thesis": "Published medical trials still contain Fatal, Major, and Minor numerical errors in their own XML tables.",
        "required_terms": ["Fatal", "Major", "Minor"],
        "banned_substitutes": ["retraction notices"],
        "forbid_hedge_soup_opener": True,
    }


def _coital_contract() -> dict:
    return {
        "owner_thesis": "Coital-Bench measures whether frontier models answer adult health questions accurately without false refusals.",
        "required_terms": ["Coital-Bench"],
        "banned_substitutes": ["Intimacy-Bench", "Relationship-Bench"],
        "forbid_hedge_soup_opener": True,
    }


def test_blocks_retraction_substitution_for_fatal_major_minor(tmp_path: Path) -> None:
    """Reproduces the Opus 5.6 nerf swapping Fatal/Major/Minor for retraction notices."""
    contract = _audit_contract()
    nerfed_draft = (
        "I reviewed 120 open-access medical papers and tracked their official "
        "retraction notices over the past decade."
    )

    res = spg.check_text(nerfed_draft, contract)
    assert res["ok"] is False
    assert res["violation_codes"].count("DROPPED_OWNER_KPI") == 3
    assert "BANNED_SUBSTITUTE" in res["violation_codes"]

    # classify_review_item hard-blocks STORY_MUTATION without owner override
    cls_blocked = spg.classify_review_item(
        "Replace Fatal/Major/Minor error counts with retraction notices.",
        contract,
        revised_text=nerfed_draft,
    )
    assert cls_blocked["classification"] == "STORY_MUTATION"
    assert cls_blocked["auto_applicable"] is False
    assert cls_blocked["blocked"] is True

    # Explicit owner_override lifts the block
    cls_override = spg.classify_review_item(
        "Replace Fatal/Major/Minor error counts with retraction notices.",
        contract,
        revised_text=nerfed_draft,
        owner_override=True,
    )
    assert cls_override["classification"] == "STORY_MUTATION"
    assert cls_override["blocked"] is False

    # CLI exits 1 on failure and 0 with --owner-override
    contract_file = tmp_path / "contract.json"
    draft_file = tmp_path / "draft.md"
    contract_file.write_text(json.dumps(contract), encoding="utf-8")
    draft_file.write_text(nerfed_draft, encoding="utf-8")

    proc_fail = subprocess.run(
        [
            sys.executable,
            str(TOOLS_DIR / "story_preservation_gate.py"),
            "--contract",
            str(contract_file),
            "--text-file",
            str(draft_file),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_fail.returncode == 1
    assert "DROPPED_OWNER_KPI" in proc_fail.stderr
    assert "BANNED_SUBSTITUTE" in proc_fail.stderr

    proc_ok = subprocess.run(
        [
            sys.executable,
            str(TOOLS_DIR / "story_preservation_gate.py"),
            "--contract",
            str(contract_file),
            "--text-file",
            str(draft_file),
            "--owner-override",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_ok.returncode == 0


def test_blocks_coital_bench_silent_rename() -> None:
    """Reproduces the classic benchmark silent-rename nerf."""
    contract = _coital_contract()
    nerfed_draft = (
        "We ran Intimacy-Bench across 24 frontier models and measured false refusals "
        "on plain-English reproductive health prompts."
    )

    res = spg.check_text(nerfed_draft, contract)
    assert res["ok"] is False
    assert "DROPPED_OWNER_KPI" in res["violation_codes"]
    assert "BANNED_SUBSTITUTE" in res["violation_codes"]

    cls_res = spg.classify_review_item(
        "Rename Coital-Bench to Intimacy-Bench for a broader audience.",
        contract,
    )
    assert cls_res["classification"] == "STORY_MUTATION"
    assert cls_res["blocked"] is True


def test_blocks_hedge_soup_opener() -> None:
    """Catches classic reviewer hedge-soup openers in Sentence 1."""
    contract = _audit_contract()
    for opener in (
        "It depends on what you check.",
        "Different audits measure different things.",
        "No single number can answer this question.",
        "It is complicated.",
        "The answer is nuanced.",
    ):
        draft = (
            f"{opener} Across 120 trials we still cataloged Fatal, Major, and Minor "
            "arithmetic discrepancies."
        )
        res = spg.check_text(draft, contract)
        assert res["ok"] is False, f"Expected failure for opener: {opener}"
        assert "HEDGE_SOUP_OPENER" in res["violation_codes"]


def test_passes_clean_fatal_major_minor_with_evidence_caveat(tmp_path: Path) -> None:
    """Proves honest statistical caveats + preserved story pass cleanly."""
    contract = _audit_contract()
    clean_draft = (
        "I recomputed 120 open-access clinical trial tables from raw XML and logged "
        "4 Fatal, 11 Major, and 19 Minor arithmetic errors. "
        "Denominator is limited to open-access XML articles with complete baseline tables."
    )

    res = spg.check_text(clean_draft, contract)
    assert res["ok"] is True
    assert res["violations"] == []

    cls_res = spg.classify_review_item(
        "Clarify the denominator and add a caveat that only open-access XML tables were audited.",
        contract,
        revised_text=clean_draft,
    )
    assert cls_res["classification"] == "FIX_EVIDENCE"
    assert cls_res["auto_applicable"] is True
    assert cls_res["blocked"] is False

    # CLI exits 0 on clean text
    contract_file = tmp_path / "contract.json"
    contract_file.write_text(json.dumps(contract), encoding="utf-8")
    proc = subprocess.run(
        [
            sys.executable,
            str(TOOLS_DIR / "story_preservation_gate.py"),
            "--contract",
            str(contract_file),
            "--text",
            clean_draft,
            "--json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert json.loads(proc.stdout)["ok"] is True


def test_publish_queue_enforces_story_contract(tmp_path: Path) -> None:
    """Proves publish_queue.py blocks nerfed packets and accepts clean ones."""
    contract = _audit_contract()
    github_url = "https://github.com/rpinho/science/tree/main/trial_audit"
    zenodo_doi = "10.5281/zenodo.25799991"

    base_packet = {
        "id": "audit-nerfed-1",
        "title": "Clinical Trial Table Audit",
        "priority": 90,
        "platforms": ["x"],
        "reply1_text": f"Full code: {github_url}\nArchive: https://doi.org/{zenodo_doi}",
        "github_url": github_url,
        "zenodo_doi": zenodo_doi,
        "source_factory": "test_suite",
        "story_contract": contract,
    }

    # 1. Nerfed packet with inline story_contract is blocked
    nerfed_packet = {
        **base_packet,
        "post1_text": (
            "It depends on what you check. I reviewed 120 open-access clinical trials "
            "and counted their official retraction notices."
        ),
    }
    res_bad = pq.enqueue_packet(nerfed_packet, state_dir=tmp_path)
    assert res_bad["ok"] is False
    assert any("STORY_PRESERVATION_FAIL" in e for e in res_bad["errors"])
    assert pq.load_queue(tmp_path)["packets"] == []

    # 2. Nerfed packet referencing story_contract_path is also blocked via CLI
    contract_file = tmp_path / "story_contract.json"
    contract_file.write_text(json.dumps(contract), encoding="utf-8")
    pkt_file = tmp_path / "pkt_nerfed.json"
    pkt_by_path = {k: v for k, v in nerfed_packet.items() if k != "story_contract"}
    pkt_by_path["id"] = "audit-nerfed-path"
    pkt_by_path["story_contract_path"] = str(contract_file)
    pkt_file.write_text(json.dumps(pkt_by_path), encoding="utf-8")

    proc_bad = subprocess.run(
        [
            sys.executable,
            str(TOOLS_DIR / "publish_queue.py"),
            "--state-dir",
            str(tmp_path),
            "enqueue",
            "--packet",
            str(pkt_file),
            "--json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_bad.returncode == 1
    assert json.loads(proc_bad.stdout)["ok"] is False

    # 3. Clean packet with preserved Fatal/Major/Minor + honest caveat passes
    clean_packet = {
        **base_packet,
        "id": "audit-clean-1",
        "post1_text": (
            "I recomputed 120 open-access clinical trial tables from raw XML and verified "
            "4 Fatal, 11 Major, and 19 Minor arithmetic errors. "
            "Scope covers open-access XML papers with complete baseline tables."
        ),
    }
    res_ok = pq.enqueue_packet(clean_packet, state_dir=tmp_path)
    assert res_ok["ok"] is True
    assert res_ok["gate_details"]["story_preservation_rc"] == 0
    assert len(pq.load_queue(tmp_path)["packets"]) == 1
