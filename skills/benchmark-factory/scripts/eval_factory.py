#!/usr/bin/env python3
"""Ground-truth Precision/Recall evaluator for `benchmark-factory`.

Directly invokes the LIVE `tools/benchmark_sanity_gate.py` (`audit_rows` +
AST `audit_judge_script`) on real 10-model leaderboard fixtures and judge
Python scripts, plus real 1-token probe response JSON parsing, completion-rate
and zero-padding checks, false-refusal separation, and cross-artifact SSOT parity.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import benchmark_sanity_gate as bsg  # noqa: E402
import factory_core as fc  # noqa: E402

FACTORY_ID = "benchmark-factory"
GOLD_SET_PATH = Path(__file__).resolve().parents[1] / "gold_set.json"

MIN_COMPLETION_RATE = 0.75


def _extract_returned_models(probe_json: Dict) -> List[str]:
    models: List[str] = []
    if isinstance(probe_json.get("model"), str) and probe_json["model"].strip():
        models.append(probe_json["model"].strip().lower())
    usage = probe_json.get("modelUsage")
    if isinstance(usage, dict):
        models.extend(str(k).strip().lower() for k in usage.keys() if str(k).strip())
    return models


def detect_benchmark_defect(item: Dict) -> Tuple[bool, List[str]]:
    """Deterministic benchmark harness & leaderboard defect detector."""
    defects: List[str] = []

    # 1. Real 1-token probe silent-substitution check
    req_m = str(item.get("probe_requested", "")).strip().lower()
    ret_models = _extract_returned_models(item.get("probe_response_json") or {})
    if req_m and ret_models and not any(req_m == rm for rm in ret_models):
        defects.append(f"silent_model_substitution:{req_m}->{ret_models}")

    # 2. Completion rate (<75%) & error-as-zero padding check
    total_calls = max(1, int(item.get("total_calls", 100)))
    completed_calls = int(item.get("completed_calls", total_calls))
    comp_rate = completed_calls / total_calls
    if comp_rate < MIN_COMPLETION_RATE or item.get("scored_errors_as_zero"):
        defects.append(f"incomplete_or_zero_padded:completion={comp_rate:.2f}")

    # 3. Untracked false-refusal spike
    refusal_rate = int(item.get("false_refusals", 0)) / total_calls
    if refusal_rate >= 0.10 and not item.get("false_refusal_tracked_separately"):
        defects.append(f"untracked_false_refusal_spike:{refusal_rate:.2f}")

    # 4. LIVE benchmark_sanity_gate.audit_rows() on real 10+ model leaderboard
    raw_rows = item.get("leaderboard_rows") or []
    rows = sorted([(str(m), float(s)) for m, s in raw_rows], key=lambda x: x[1], reverse=True)
    lb_failures, lb_warnings = bsg.audit_rows(rows)
    defects.extend(lb_failures)
    defects.extend(lb_warnings)

    # 5. LIVE benchmark_sanity_gate.audit_judge_script() via AST parsing
    judge_src = str(item.get("judge_source", "")).strip()
    if judge_src:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
            tf.write(judge_src)
            tmp_path = Path(tf.name)
        try:
            j_failures, _j_warnings = bsg.audit_judge_script(tmp_path)
            defects.extend(j_failures)
        finally:
            tmp_path.unlink(missing_ok=True)

    # 6. Cross-artifact SSOT parity check (JSON vs HTML vs Launch Card)
    ssot = item.get("ssot_values") or {}
    if all(k in ssot for k in ("json_top1", "html_top1", "card_top1")):
        vals = {round(float(ssot["json_top1"]), 2), round(float(ssot["html_top1"]), 2), round(float(ssot["card_top1"]), 2)}
        if len(vals) > 1:
            defects.append(f"ssot_mismatch:{ssot}")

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
