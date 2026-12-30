#!/usr/bin/env python3
"""Ground-truth Precision/Recall evaluator for `benchmark-factory`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import factory_core as fc  # noqa: E402

FACTORY_ID = "benchmark-factory"
GOLD_SET_PATH = Path(__file__).resolve().parents[1] / "gold_set.json"

CEILING_MAX = 92.0
MIN_TOP10_SPREAD = 8.0
MIN_TOP1_TOP2_GAP = 0.5
MIN_COMPLETION_RATE = 0.75
MIN_JUDGE_CHARS = 4000


def detect_benchmark_defect(item: Dict) -> Tuple[bool, List[str]]:
    """Deterministic benchmark harness & leaderboard defect detector."""
    defects: List[str] = []

    req_m = str(item.get("requested_model", "")).strip().lower()
    ret_m = str(item.get("returned_model", "")).strip().lower()
    if req_m and ret_m and req_m != ret_m:
        defects.append(f"silent_model_substitution:{req_m}->{ret_m}")

    comp = float(item.get("completion_rate", 1.0))
    if comp < MIN_COMPLETION_RATE or item.get("padded_errors_as_zero"):
        defects.append(f"incomplete_or_zero_padded:completion={comp:.2f}")

    if float(item.get("false_refusal_rate", 0.0)) >= 0.10 and not item.get("false_refusal_tracked_separately"):
        defects.append("untracked_false_refusal_spike")

    top1 = float(item.get("top1_score", 0.0))
    top2 = float(item.get("top2_score", 0.0))
    spread = float(item.get("top10_spread", 0.0))
    if top1 >= CEILING_MAX:
        defects.append(f"ceiling_saturated:{top1:.1f}>={CEILING_MAX}")
    if (top1 - top2) < MIN_TOP1_TOP2_GAP:
        defects.append(f"top1_top2_tie:{top1 - top2:.2f}<{MIN_TOP1_TOP2_GAP}")
    if spread < MIN_TOP10_SPREAD:
        defects.append(f"narrow_top10_spread:{spread:.1f}<{MIN_TOP10_SPREAD}")

    if item.get("weak_canary_in_top10"):
        defects.append("weak_canary_in_top10")
    if item.get("within_family_inversion"):
        defects.append("within_family_inversion")

    trunc_chars = int(item.get("judge_truncation_chars", MIN_JUDGE_CHARS))
    if trunc_chars < MIN_JUDGE_CHARS:
        defects.append(f"judge_truncation_bias:{trunc_chars}<{MIN_JUDGE_CHARS}")

    if int(item.get("ssot_mismatches", 0)) > 0:
        defects.append("ssot_mismatch")

    return (len(defects) > 0), (defects if defects else ["clean"])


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
        flag, reasons = detect_benchmark_defect(item)
        diagnostics[item["id"]] = reasons
        if flag:
            predicted.append(item["id"])

    res = fc.eval_precision_recall(
        [x["id"] for x in pos_items],
        [x["id"] for x in neg_items],
        predicted,
        target_precision=float(gold.get("target_precision", 0.90)),
        target_recall=float(gold.get("target_recall", 0.90)),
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
