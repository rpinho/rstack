"""Exact-cell consensus must survive reordered, duplicate and pivoted votes."""

import json
from pathlib import Path
import subprocess
import sys

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import consensus_cell_gate as gate  # noqa: E402


def vote(proof="15 (0.17)", check=2, **changes):
    return dict({"pmcid": "PMC13282607", "check": f"CHECK_{check}",
                 "verdict": "CONFIRMED_DISCREPANCY", "verbatim_proof": proof,
                 "rationale": "The stated percentage is inconsistent."}, **changes)


def test_pmc13282607_check_2_pivot_does_not_remove_check_3():
    opus = vote(
        "Appendix 1, Participants, N = 87: Motion sickness, n (%): 10 (11). "
        "Table 1: Motion sickness, n (%): Dexamethasone, N = 41: 23 (56); Placebo, N = 46: 19 (41)",
        rationale="The flagged 15 (0.17) alone would be rejected as proportion notation (15/87=0.17). "
        "Source review found a separate discrepancy in the same appendix table: motion sickness "
        "is 10 of 87, but the two arms making up those 87 participants sum to 42.",
    )
    gpt = vote("Participants, N = 87\nExtremity numbness, n (%)\n4 (14)\n15 (0.17)\n0.778")
    a3 = vote("Appendix 1: Motion sickness | 13 (44) | 10 (11) | 0.585", 3)
    b3 = vote('N = 29, N = 87 <td rowspan="1">13 (44)</td><td>10 (11)</td><td>0.585</td>', 3)
    report = gate.verify({"check_2": [opus], "check_3": [a3]}, {"check_2": [gpt], "check_3": [b3]})
    assert report["unanimous_pairs"] == 2
    assert report["verified_count"] == report["unique_documents"] == 1
    assert report["verified"][0]["check"] == "check_3"
    assert report["mismatches"] == [{
        "code": "CELL_MISMATCH_OR_PIVOT", "doc_id": "PMC13282607", "check": "check_2",
        "claim_id": None, "reasons": ["rationale_pivot", "proof_anchor_disagreement"],
        "pivot_referees": [1],
    }]


@pytest.mark.parametrize("check, proof, other", [
    (1, "Table 2: RR 0.47 [95% CI 0.02–0.29], p = 0.033", "0.47 (0.02 to 0.29)"),
    (2, "Table 1 n = 87, 15 (0.17%)", "15 (0.17)"),
    (3, "13/29 vs 10/87 p = 0.585", "13/29 vs 10/87 p = 0.585"),
    (4, "Registered pain score, published walking distance", "Registered pain score, published walking distance"),
    (4, 'CT.gov primary: "Pain score" | Article: "Walking distance".',
     'XML: "Walking distance" ClinicalTrials.gov primary: "Pain score"'),
])
@pytest.mark.parametrize("identity", [{}, {"claim_id": "c"}, {"cell_anchor": "R3C4"}])
def test_verified_checks(check, proof, other, identity):
    a = vote(proof, check, **identity)
    b = vote(other, check, **identity)
    b["doc_id"] = b.pop("pmcid")
    report = gate.verify([a], [b])
    assert report["verified_count"] == 1 and not report["mismatches"]
    assert report["verified"][0]["claim_id"]
    assert gate.verify([b], [a]) == report


@pytest.mark.parametrize("check, proof, other", [
    (1, "0.47 [95% CI 0.02–0.29]", "0.47 [95% CI 0.02–0.39]"),
    (1, "-0.47 (0.02 to 0.29)", "0.47 (0.02 to 0.29)"),
    (2, "N = 87: 15 (0.17)", "N = 87: 10 (11)"),
    (2, "15/87 (0.17)", "15/88 (0.17)"),
    (2, "Table 1 N = 87", "Table 1 N = 87"),
    (2, "Row: cough 15 (0.17)", "Row: fever 15 (0.17)"),
    (2, "Table 3 15 (0.17)", "Table 1 15 (0.17)"),
    (2, "Row 1 15 (0.17)", "Row 2 15 (0.17)"),
    (2, "N=87, 10 (11) 15 (0.17)", "N=87, 10 (11) 9 (14)"),
    (3, "13/29 vs 10/87 p=0.585", "13/29 vs 10/87 p=0.45"),
    (4, "primary outcome fever", "primary outcome cough"),
    (2, "", ""),
])
def test_conflicting_proofs_even_with_same_id(check, proof, other):
    a = vote(proof, check, claim_id="c1", rationale="")
    b = vote(other, check, claim_id="c1", rationale="")
    report = gate.verify([a], [b])
    assert report["verified_count"] == 0
    assert report["mismatches"][0]["code"] == gate.MISMATCH


@pytest.mark.parametrize("reason", [
    "would be rejected", "A separate discrepancy", "different error", "Rejected the original cell",
])
def test_either_referee_can_pivot_despite_quoting_target(reason):
    a, b = [vote()], [vote(rationale=reason.upper())]
    for pair in ((a, b), (b, a)):
        assert gate.verify(*pair)["mismatches"][0]["reasons"] == ["rationale_pivot"]


def test_incidentals_cannot_supply_votes_evidence_or_pivots():
    incidental = vote("10 (11)", claim_id="other", rationale="different error")
    a = vote(claim_id="flag", incidental_findings=[incidental])
    b = vote(claim_id="flag", incidental_findings=[incidental])
    assert gate.verify([a], [b])["verified_count"] == 1
    b.update(verdict="REJECTED_BENIGN_OR_NUANCE", verbatim_proof="")
    assert gate.verify([a], [b])["unanimous_pairs"] == 0
    b.update(verdict="CONFIRMED", verbatim_proof="10 (11)")
    assert gate.verify([a], [b])["mismatch_count"] == 1


def test_strict_multi_referee_join_no_overwrite_or_cross_vote():
    a = vote(claim_id="first", cell_anchor="R1")
    b = vote("10 (11)", claim_id="second", cell_anchor="R2")
    no = dict(b, verdict="REJECTED")
    result = gate.verify([a, b], [no, a], [b, a])
    assert [m["claim_id"] for m in result["verified"]] == ["first"]
    assert gate.verify([a], [a], [dict(a, cell_anchor="R3")])["mismatch_count"]
    assert gate.verify([a], [dict(a, claim_id="second")])["mismatch_count"]
    assert gate.verify([a], [dict(a, pmcid="PMC42")])["mismatch_count"]
    assert gate.verify([a], [vote()])["mismatch_count"]
    assert gate.verify([a, a], [a])["mismatch_count"]
    assert gate.verify([vote(), vote()], [vote()])["mismatch_count"]


def test_both_cannot_retarget_frozen_literal():
    a = vote("10 (11)", cell_anchor="15 (0.17)")
    assert gate.verify([a], [a])["mismatch_count"] == 1


def test_legacy_column_requires_same_population_quote_arm_and_denominators():
    quote = "Table 1 shows characteristics of all subjects included in the final analysis."
    a = vote("Arm (N = 46) 71 (86.6%) " + quote, rationale="46 participants but 82 counted")
    b = vote(quote, rationale="Arm includes 46 subjects but counts imply 82")
    assert gate.verify([a], [b])["verified"][0]["basis"] == "column"
    assert gate.verify([a], [dict(b, rationale="Arm includes 46 but counts imply 85")])["mismatch_count"]


@pytest.mark.parametrize("bad", [[], {}, [None], [vote(claim_id="")], [vote(verdict="maybe")],
                                 {"check_3": [vote()]}, [vote(incidental_findings={})]])
def test_invalid_inputs_cannot_pass(bad):
    with pytest.raises(ValueError):
        gate.verify(bad, [vote()])


@pytest.mark.parametrize("payload, code", [(json.dumps([vote()]), 0), ("{", 2),
                                           (json.dumps([vote("10 (11)")]), 2)])
def test_cli_structured_report(tmp_path, payload, code):
    a, b, out = [tmp_path / name for name in ("a.json", "b.json", "report.json")]
    a.write_text(json.dumps([vote()]))
    b.write_text(payload)
    run = subprocess.run([sys.executable, gate.__file__, "--referee-a", a, "--referee-b", b,
                          "--report-json", out], capture_output=True, text=True)
    assert run.returncode == code
    assert json.loads(run.stdout) == json.loads(out.read_text())
    assert bool(json.loads(run.stdout)["mismatches"]) == bool(code)


@pytest.mark.parametrize("check,a,b", [
    (2, "Cough 15 (0.17)", "Fever 15 (0.17)"),
    (3, "13/29 vs 10/87 p < 0.585", "13/29 vs 10/87 p = 0.585"),
])
def test_same_numbers_are_not_sufficient(check, a, b):
    result, = gate.adjudicate([vote(a, check)], [vote(b, check)])
    assert result["raw_unanimous"] and not result["unanimous"]


@pytest.mark.parametrize("check,target,proof", [
    (1, "2.5 (0.1 to 0.8)", "1.2 (0.1 to 0.8)"),
    (2, "Table 2 row 3", "Table 1 row 3 15 (0.17)"),
    (2, "15 (0.17)", "10 versus 42"),
    (3, "0.31", "2/10 vs 3/10 p=0.51"),
])
def test_literal_target_must_be_present(check, target, proof):
    a = vote(proof, check, cell_anchor=target)
    assert not gate.verify([a], [a])["verified_count"]
