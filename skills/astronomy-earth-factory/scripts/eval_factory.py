#!/usr/bin/env python3
"""Ground-truth Precision/Recall evaluator for `astronomy-earth-factory`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import factory_core as fc  # noqa: E402

FACTORY_ID = "astronomy-earth-factory"
GOLD_SET_PATH = Path(__file__).resolve().parents[1] / "gold_set.json"


def verify_discovery_candidate(item: Dict) -> Tuple[bool, List[str]]:
    """Deterministic Space/Earth raised-bar verification gate."""
    failures: List[str] = []

    if item.get("finding_type") != "positive_discovery":
        failures.append(f"not_positive_discovery:{item.get('finding_type')}")
    if not item.get("raw_sha256_manifest"):
        failures.append("missing_raw_sha256_manifest")
    if not item.get("pixel_or_waveform_checked"):
        failures.append("missing_pixel_or_waveform_check")
    if not item.get("injection_or_null_passed"):
        failures.append("failed_injection_or_null_bound")
    if not item.get("negative_control_clean"):
        failures.append("failed_negative_control")
    if int(item.get("multi_sensor_or_catalog_count", 0)) < 2:
        failures.append("insufficient_independent_sensors_or_catalogs")
    if str(item.get("referee_verdict", "")).upper() != "ACCEPT":
        failures.append(f"referee_not_accept:{item.get('referee_verdict')}")

    if not failures:
        return True, ["pass:all_raised_bar_gates"]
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
