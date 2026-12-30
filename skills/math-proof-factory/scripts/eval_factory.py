#!/usr/bin/env python3
"""Ground-truth Precision/Recall evaluator for `math-proof-factory`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import factory_core as fc  # noqa: E402

FACTORY_ID = "math-proof-factory"
GOLD_SET_PATH = Path(__file__).resolve().parents[1] / "gold_set.json"


def certify_math_submission(item: Dict) -> Tuple[bool, List[str]]:
    """Deterministic certification gate for Tao, Erdos, and Lean 4 submissions."""
    failures: List[str] = []
    kind = str(item.get("kind", ""))

    if str(item.get("referee_verdict", "")).upper() != "ACCEPT":
        failures.append(f"referee_not_accept:{item.get('referee_verdict')}")

    if kind == "lean4_proof":
        if int(item.get("lean_sorry_count", 0)) > 0:
            failures.append("lean_sorry_detected")
        if int(item.get("lean_custom_axioms", 0)) > 0:
            failures.append("lean_custom_axiom_detected")
        if int(item.get("independent_verifiers", 0)) < 1:
            failures.append("missing_kernel_build")
    else:
        if int(item.get("independent_verifiers", 0)) < 2:
            failures.append("requires_dual_verifiers")
        if item.get("shared_code_between_verifiers"):
            failures.append("shared_code_violation")
        if int(item.get("ast_assert_count", 0)) > 0:
            failures.append("ast_assert_nonzero")
        if not item.get("python_O_passed"):
            failures.append("python_O_failed")
        if not item.get("strict_improvement"):
            failures.append("no_strict_improvement")
        if kind == "tao_constant" and int(item.get("check_pages_warnings", 0)) > 0:
            failures.append("check_pages_warnings_nonzero")

    if not failures:
        return True, ["certified"]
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
        flag, reasons = certify_math_submission(item)
        diagnostics[item["id"]] = reasons
        if flag:
            predicted.append(item["id"])

    res = fc.eval_precision_recall(
        [x["id"] for x in pos_items],
        [x["id"] for x in neg_items],
        predicted,
        target_precision=float(gold.get("target_precision", 0.95)),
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
