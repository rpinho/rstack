#!/usr/bin/env python3
"""Standard factory_core.py --eval-all entrypoint wrapping eval_recall_precision.py --self-test."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

FACTORY_ID = "literature-audit-factory"
TARGET_PRECISION = 0.95
TARGET_RECALL = 1.00


def main() -> int:
    parser = argparse.ArgumentParser(description=f"Evaluate {FACTORY_ID} via built-in XML self-test")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    script = Path(__file__).with_name("eval_recall_precision.py")
    try:
        proc = subprocess.run(
            [sys.executable, str(script), "--self-test", "--json"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except subprocess.TimeoutExpired:
        payload = {"factory_id": FACTORY_ID, "status": "TIMEOUT", "error": "self-test timed out after 60s"}
        print(json.dumps(payload, indent=2) if args.json else f"[{FACTORY_ID}] TIMEOUT")
        return 1

    try:
        d = json.loads((proc.stdout or "").strip())
    except json.JSONDecodeError:
        payload = {
            "factory_id": FACTORY_ID,
            "status": "PARSE_ERROR",
            "exit_code": proc.returncode,
            "raw_output": (proc.stdout or proc.stderr or "")[:400],
        }
        print(json.dumps(payload, indent=2) if args.json else f"[{FACTORY_ID}] PARSE_ERROR")
        return proc.returncode or 1

    tp = int(d.get("tp", 0))
    fp = int(d.get("fp", 0))
    fn = int(d.get("fn", 0))
    tn = int(d.get("tn", 0))
    precision = round(float(d.get("precision", 0.0)), 4)
    recall = round(float(d.get("recall", 0.0)), 4)
    f1 = round(float(d.get("f1", 0.0)), 4)
    specificity = round(tn / (tn + fp), 4) if (tn + fp) > 0 else 0.0
    total = tp + fp + fn + tn
    accuracy = round((tp + tn) / total, 4) if total > 0 else 0.0
    meets = (proc.returncode == 0) and (precision >= TARGET_PRECISION) and (recall >= TARGET_RECALL)

    details = d.get("details") or []
    fps = [x["id"] for x in details if isinstance(x, dict) and not x.get("pass") and x.get("expected") == "CLEAN"]
    fns = [x["id"] for x in details if isinstance(x, dict) and not x.get("pass") and x.get("expected") != "CLEAN"]

    payload = {
        "factory_id": FACTORY_ID,
        "status": "PASS" if meets else "NEEDS_HILL_CLIMB",
        "calibration": {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "specificity": specificity,
            "accuracy": accuracy,
            "false_positives": fps,
            "false_negatives": fns,
            "support_pos": tp + fn,
            "support_neg": tn + fp,
            "target_precision": TARGET_PRECISION,
            "target_recall": TARGET_RECALL,
            "meets_targets": meets,
        },
    }

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        badge = "PASS" if meets else "NEEDS_HILL_CLIMB"
        print(
            f"[{FACTORY_ID}] {badge} | "
            f"P={precision:.3f} (target {TARGET_PRECISION:.2f}) | "
            f"R={recall:.3f} (target {TARGET_RECALL:.2f}) | "
            f"F1={f1:.3f} | TP={tp} FP={fp} FN={fn} TN={tn}"
        )
    return 0 if meets else 1


if __name__ == "__main__":
    raise SystemExit(main())
