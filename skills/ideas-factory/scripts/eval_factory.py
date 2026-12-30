#!/usr/bin/env python3
"""Ground-truth Precision/Recall evaluator for `ideas-factory`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import factory_core as fc  # noqa: E402

FACTORY_ID = "ideas-factory"
GOLD_SET_PATH = Path(__file__).resolve().parents[1] / "gold_set.json"

HIGH_SIGNAL_CATEGORIES = {
    "Benchmarks-Universal",
    "Space-Discovery",
    "Science-Audit",
    "Earth-Science",
    "Earth-History",
}


def score_idea(item: Dict) -> Tuple[bool, List[str]]:
    """Deterministic intake & TAM triage rule for candidate ideas."""
    reasons: List[str] = []

    if not item.get("has_primary_data"):
        reasons.append("reject:no_primary_data")
        return False, reasons
    if not item.get("falsifiable_1_sentence"):
        reasons.append("reject:not_falsifiable_1_sentence")
        return False, reasons
    if item.get("is_duplicate"):
        reasons.append("reject:duplicate")
        return False, reasons
    if item.get("is_social_drama"):
        reasons.append("reject:social_drama")
        return False, reasons

    tam = float(item.get("tam_score", 0))
    hook = float(item.get("human_hook_clarity", 0))
    qt_bonus = 6.0 if item.get("qt_magnet") else 0.0
    cat_bonus = 4.0 if item.get("category") in HIGH_SIGNAL_CATEGORIES else 0.0
    composite = 0.65 * tam + 3.0 * hook + qt_bonus + cat_bonus

    if tam >= 75.0 and hook >= 7.0 and composite >= 74.0:
        reasons.append(f"accept:composite={composite:.1f}")
        return True, reasons

    reasons.append(f"reject:low_composite={composite:.1f}")
    return False, reasons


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
        flag, reasons = score_idea(item)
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
