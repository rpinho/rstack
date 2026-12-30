#!/usr/bin/env python3
"""Ground-truth Precision/Recall evaluator for `benchmark-factory`.

Directly invokes the LIVE `tools/benchmark_sanity_gate.py` (`audit_rows` +
AST `audit_judge_script`) on real 10-model leaderboard fixtures and judge
Python scripts, plus strict 1-token probe response JSON parsing, completion-rate
and zero-padding checks, false-refusal separation, and cross-artifact SSOT parity.
"""

from __future__ import annotations

import argparse
import json
import re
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
DATE_CONTEXT_SUFFIX_RE = re.compile(r"(?:-\d{8}|\[[^\]]+\])+$")


def _norm_probe_id(model_id: str) -> str:
    s = model_id.strip().lower()
    return DATE_CONTEXT_SUFFIX_RE.sub("", s)


def _extract_returned_models(probe_json: object) -> Tuple[str | None, List[str]]:
    if not isinstance(probe_json, dict):
        return None, []
    primary = probe_json.get("model")
    primary_str = primary.strip().lower() if isinstance(primary, str) and primary.strip() else None
    usage_models: List[str] = []
    usage = probe_json.get("modelUsage")
    if isinstance(usage, dict):
        usage_models = [str(k).strip().lower() for k in usage.keys() if isinstance(k, str) and k.strip()]
    return primary_str, usage_models


def detect_benchmark_defect(item: Dict) -> Tuple[bool, List[str]]:
    """Deterministic benchmark harness & leaderboard defect detector (fail-closed)."""
    if not isinstance(item, dict):
        return True, ["invalid_item_object"]
    defects: List[str] = []

    # 1. Real 1-token probe silent-substitution check (required evidence)
    raw_req = item.get("probe_requested")
    req_m = raw_req.strip().lower() if isinstance(raw_req, str) and raw_req.strip() else ""
    primary_m, usage_models = _extract_returned_models(item.get("probe_response_json"))
    all_ret = ([primary_m] if primary_m else []) + usage_models
    if not req_m or not all_ret:
        defects.append("missing_probe_evidence")
    else:
        req_norm = _norm_probe_id(req_m)
        if primary_m and _norm_probe_id(primary_m) != req_norm:
            defects.append(f"silent_model_substitution:primary={req_m}->{primary_m}")
        mismatched_usage = [um for um in usage_models if _norm_probe_id(um) != req_norm]
        if mismatched_usage:
            defects.append(f"silent_model_substitution:usage={req_m}->{mismatched_usage}")

    # 2. Completion rate (<75%) & error-as-zero padding check (strict types)
    total_calls = fc.parse_strict_int(item.get("total_calls"))
    completed_calls = fc.parse_strict_int(item.get("completed_calls"))
    zero_padded = fc.parse_strict_bool(item.get("scored_errors_as_zero"))
    if total_calls is None or total_calls < 1 or completed_calls is None or zero_padded is None:
        defects.append("missing_or_invalid_completion_telemetry")
    elif completed_calls < 0 or completed_calls > total_calls:
        defects.append(f"impossible_completion_counts:{completed_calls}/{total_calls}")
    else:
        comp_rate = completed_calls / total_calls
        if comp_rate < MIN_COMPLETION_RATE or zero_padded:
            defects.append(f"incomplete_or_zero_padded:completion={comp_rate:.2f},zero_padded={zero_padded}")

    # 3. Untracked false-refusal spike (strict types)
    false_refusals = fc.parse_strict_int(item.get("false_refusals"))
    refusal_tracked = fc.parse_strict_bool(item.get("false_refusal_tracked_separately"))
    if false_refusals is None or refusal_tracked is None:
        defects.append("missing_or_invalid_false_refusal_telemetry")
    elif total_calls is not None and total_calls >= 1 and (false_refusals < 0 or false_refusals > total_calls):
        defects.append(f"impossible_false_refusal_count:{false_refusals}/{total_calls}")
    elif total_calls is not None and total_calls >= 1:
        refusal_rate = false_refusals / total_calls
        if refusal_rate >= 0.10 and not refusal_tracked:
            defects.append(f"untracked_false_refusal_spike:{refusal_rate:.2f}")

    # 4. LIVE benchmark_sanity_gate.audit_rows() — handles null ("Not tested") cleanly, rejects NaN/Inf/dupes
    raw_rows = item.get("leaderboard_rows")
    valid_rows: List[Tuple[str, float]] = []
    if not isinstance(raw_rows, list) or not raw_rows:
        defects.append("missing_or_invalid_leaderboard_rows")
    else:
        for entry in raw_rows:
            if not isinstance(entry, (list, tuple)) or len(entry) != 2:
                defects.append(f"malformed_leaderboard_row:{entry!r}")
                continue
            m_name, raw_score = entry
            if not isinstance(m_name, str) or not m_name.strip():
                defects.append("empty_model_name_in_leaderboard")
                continue
            if raw_score is None:
                # Explicitly allowed by SKILL.md: incomplete (<75%) models are recorded as null ("Not tested")
                continue
            score = fc.parse_strict_float(raw_score)
            if score is None or score < 0.0 or score > 100.0:
                defects.append(f"invalid_leaderboard_score:{m_name}={raw_score!r}")
                continue
            valid_rows.append((m_name, score))

        if valid_rows:
            valid_rows.sort(key=lambda x: x[1], reverse=True)
            lb_failures, lb_warnings = bsg.audit_rows(valid_rows)
            defects.extend(lb_failures)
            defects.extend(lb_warnings)
        else:
            defects.append("no_valid_scored_leaderboard_rows")

    # 5. LIVE benchmark_sanity_gate.audit_judge_script() via AST parsing (required, warnings promoted)
    raw_judge = item.get("judge_source")
    judge_src = raw_judge.strip() if isinstance(raw_judge, str) else ""
    if not judge_src:
        defects.append("missing_judge_source")
    else:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
            tf.write(judge_src)
            tmp_path = Path(tf.name)
        try:
            j_failures, j_warnings = bsg.audit_judge_script(tmp_path)
            defects.extend(j_failures)
            defects.extend(j_warnings)
        finally:
            tmp_path.unlink(missing_ok=True)

    # 6. Cross-artifact SSOT parity check (required, anchored to actual leaderboard #1)
    ssot = item.get("ssot_values")
    req_ssot = ("json_top1", "html_top1", "card_top1")
    if not isinstance(ssot, dict) or not all(k in ssot for k in req_ssot):
        defects.append("missing_ssot_values")
    else:
        parsed_ssot: List[float] = []
        for k in req_ssot:
            v = fc.parse_strict_float(ssot.get(k))
            if v is None:
                defects.append(f"invalid_ssot_value:{k}={ssot.get(k)!r}")
            else:
                parsed_ssot.append(round(v, 2))
        if len(parsed_ssot) == 3:
            if len(set(parsed_ssot)) > 1:
                defects.append(f"ssot_mismatch:{ssot}")
            elif valid_rows and abs(parsed_ssot[0] - round(valid_rows[0][1], 2)) > 0.05:
                defects.append(f"ssot_drifts_from_leaderboard_top1:{parsed_ssot[0]}!={valid_rows[0][1]:.2f}")

    return (len(defects) > 0), (defects if defects else ["clean"])


def main() -> int:
    parser = argparse.ArgumentParser(description=f"Evaluate {FACTORY_ID} against gold_set.json or a single --item")
    parser.add_argument("--item", type=Path, help="Evaluate a single candidate JSON file (exit 0=clean, 1=defect)")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    if args.item is not None:
        item = json.loads(args.item.read_text(encoding="utf-8"))
        has_defect, reasons = detect_benchmark_defect(item)
        out = {"factory_id": FACTORY_ID, "defect_detected": has_defect, "reasons": reasons}
        print(json.dumps(out, indent=2) if args.json else f"[{FACTORY_ID}] {'DEFECT' if has_defect else 'CLEAN'}: {reasons}")
        return 1 if has_defect else 0

    gold = fc.load_gold_set(GOLD_SET_PATH, expected_factory_id=FACTORY_ID)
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
        target_precision=gold.get("target_precision", 0.90),
        target_recall=gold.get("target_recall", 0.90),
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
