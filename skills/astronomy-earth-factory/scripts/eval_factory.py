#!/usr/bin/env python3
"""Ground-truth Precision/Recall evaluator for `astronomy-earth-factory`.

Computes actual SHA-256 hex provenance validity, synthetic injection-recovery
rate, empirical Monte Carlo p-value, negative-control false-alarm rate,
deduplicated independent sensor count, surviving-candidate count, and >=2 lab
blind referee consensus. Zero label-reading shortcuts.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import factory_core as fc  # noqa: E402

FACTORY_ID = "astronomy-earth-factory"
GOLD_SET_PATH = Path(__file__).resolve().parents[1] / "gold_set.json"

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
MIN_INJECTION_TOTAL = 20
MIN_INJECTION_RECOVERY = 0.80
MIN_MC_TRIALS = 1000
MAX_EMPIRICAL_P = 0.001
MIN_NEG_CONTROL_TRIALS = 20
MAX_NEG_CONTROL_FPR = 0.05


def verify_discovery_candidate(item: Dict) -> Tuple[bool, List[str]]:
    """Deterministic Space/Earth raised-bar quantitative verification gate."""
    failures: List[str] = []

    hashes = item.get("raw_sha256_entries") or []
    valid_hashes = [h for h in hashes if isinstance(h, str) and SHA256_RE.match(h.strip().lower())]
    if not valid_hashes:
        failures.append("missing_or_invalid_sha256_manifest")

    summary = str(item.get("pixel_or_waveform_summary", "")).strip()
    if len(summary) < 15:
        failures.append("missing_pixel_or_waveform_inspection")

    if int(item.get("surviving_candidates", 0)) < 1:
        failures.append("zero_surviving_candidates_after_vetting")

    inj_tot = int(item.get("injection_total", 0))
    inj_rec = int(item.get("injection_recovered", 0))
    if inj_tot < MIN_INJECTION_TOTAL:
        failures.append(f"insufficient_injection_trials:{inj_tot}<{MIN_INJECTION_TOTAL}")
    else:
        rec_rate = inj_rec / inj_tot
        if rec_rate < MIN_INJECTION_RECOVERY:
            failures.append(f"low_injection_recovery:{rec_rate:.2f}<{MIN_INJECTION_RECOVERY:.2f}")

    mc_trials = int(item.get("mc_trials", 0))
    mc_exc = int(item.get("mc_exceedances", mc_trials))
    if mc_trials < MIN_MC_TRIALS:
        failures.append(f"insufficient_mc_trials:{mc_trials}<{MIN_MC_TRIALS}")
    else:
        emp_p = (mc_exc + 1) / (mc_trials + 1)
        if emp_p > MAX_EMPIRICAL_P:
            failures.append(f"mc_null_not_rejected:p={emp_p:.5f}>{MAX_EMPIRICAL_P}")

    nc_trials = int(item.get("neg_control_trials", 0))
    nc_fa = int(item.get("neg_control_false_alarms", nc_trials))
    if nc_trials < MIN_NEG_CONTROL_TRIALS:
        failures.append(f"insufficient_neg_control_trials:{nc_trials}<{MIN_NEG_CONTROL_TRIALS}")
    else:
        fpr = nc_fa / nc_trials
        if fpr > MAX_NEG_CONTROL_FPR:
            failures.append(f"high_neg_control_fpr:{fpr:.3f}>{MAX_NEG_CONTROL_FPR:.2f}")

    sensors = {str(s).strip().lower() for s in (item.get("independent_sensors") or []) if str(s).strip()}
    if len(sensors) < 2:
        failures.append(f"insufficient_independent_sensors:{len(sensors)}<2")

    verdicts = item.get("referee_verdicts") or {}
    if not isinstance(verdicts, dict) or len(verdicts) < 2:
        failures.append("requires_at_least_2_independent_lab_referees")
    else:
        non_accept = {k: v for k, v in verdicts.items() if str(v).strip().upper() != "ACCEPT"}
        if non_accept:
            failures.append(f"referee_not_unanimous_accept:{non_accept}")

    if not failures:
        return True, ["pass:all_raised_bar_quantitative_gates"]
    return False, failures


def main() -> int:
    parser = argparse.ArgumentParser(description=f"Evaluate {FACTORY_ID} against gold_set.json")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    gold = fc.load_gold_set(GOLD_SET_PATH)
    pos_items = gold["positives"]
    neg_items = gold["negatives"]

    predicted: List[str] = []
    diagnostics: Dict[str, List[str]] = {}
    for item in pos_items + neg_items:
        flag, reasons = verify_discovery_candidate(item)
        diagnostics[item["id"]] = reasons
        if flag:
            predicted.append(item["id"])

    res = fc.eval_precision_recall(
        [x["id"] for x in pos_items],
        [x["id"] for x in neg_items],
        predicted,
        target_precision=float(gold.get("target_precision", 0.90)),
        target_recall=float(gold.get("target_recall", 0.85)),
    )

    payload = {
        "factory_id": FACTORY_ID,
        "status": "PASS" if res.meets_targets else "NEEDS_HILL_CLIMB",
        "calibration": res.to_dict(),
        "diagnostics": diagnostics,
    }

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(fc.format_pr_summary(FACTORY_ID, res))
    return 0 if res.meets_targets else 1


if __name__ == "__main__":
    raise SystemExit(main())
