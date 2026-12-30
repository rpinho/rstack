#!/usr/bin/env python3
"""Ground-truth Precision/Recall evaluator for `math-proof-factory`.

Performs REAL deterministic static/semantic verification:
  - Python `ast.parse()` on Verifier A & Verifier B source code to detect
    `ast.Assert` nodes (stripped under `python3 -O`) and shared non-stdlib
    helper module imports between verifiers.
  - Strict numeric bound comparison (`new_bound > old_bound` for lower bounds,
    `new_bound < old_bound` for upper bounds).
  - Comment-stripped Lean 4 source scanning (ignoring `--` and `/- ... -/`
    comments) for `sorry`, `admit`, `axiom`, `native_decide`, and `unsafe`,
    plus `#print axioms` standard-axiom verification.
  - `check_pages.py` warning/error parsing and >=2 lab referee consensus.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import factory_core as fc  # noqa: E402

FACTORY_ID = "math-proof-factory"
GOLD_SET_PATH = Path(__file__).resolve().parents[1] / "gold_set.json"

STDLIB_NAMES: Set[str] = set(getattr(sys, "stdlib_module_names", ()))
STANDARD_LEAN_AXIOMS: Set[str] = {"propext", "Classical.choice", "Quot.sound"}


def _inspect_python_verifier(source: str) -> Tuple[int, Set[str], str | None]:
    """Return (ast_assert_count, non_stdlib_imports, syntax_error)."""
    if not source.strip():
        return 0, set(), "empty_verifier_source"
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return 0, set(), f"syntax_error:{exc}"

    assert_count = 0
    local_imports: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            assert_count += 1
        elif isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root not in STDLIB_NAMES:
                    local_imports.add(root)
        elif isinstance(node, ast.ImportFrom) and node.module:
            root = node.module.split(".")[0]
            if root not in STDLIB_NAMES:
                local_imports.add(root)
    return assert_count, local_imports, None


def _strip_lean_comments(src: str) -> str:
    no_block = re.sub(r"/-.*?-/", "", src, flags=re.S)
    return re.sub(r"--[^\n]*", "", no_block)


def _check_lean_purity(item: Dict) -> List[str]:
    failures: List[str] = []
    src = str(item.get("lean_source", ""))
    if not src.strip():
        failures.append("empty_lean_source")
        return failures
    if int(item.get("lake_build_exit_code", 1)) != 0:
        failures.append("lake_build_failed")

    code = _strip_lean_comments(src)
    for tok in ("sorry", "admit", "native_decide", "unsafe"):
        if re.search(rf"\b{tok}\b", code):
            failures.append(f"lean_forbidden_token:{tok}")
    if re.search(r"^\s*axiom\b", code, flags=re.M):
        failures.append("lean_custom_axiom_declared")

    ax_out = str(item.get("print_axioms_output", ""))
    m = re.search(r"\[([^\]]+)\]", ax_out)
    if m:
        used = {a.strip() for a in m.group(1).split(",") if a.strip()}
        non_std = sorted(used - STANDARD_LEAN_AXIOMS)
        if non_std:
            failures.append(f"lean_nonstandard_axioms:{non_std}")
    return failures


def _check_pages_clean(output: str) -> bool:
    if not output.strip():
        return False
    if re.search(r"\b[1-9]\d*\s+warnings?\b", output, flags=re.I):
        return False
    if re.search(r"^\s*(WARNING|ERROR):", output, flags=re.M | re.I):
        return False
    return True


def certify_math_submission(item: Dict) -> Tuple[bool, List[str]]:
    """Deterministic certification gate for Tao, Erdos, and Lean 4 submissions."""
    failures: List[str] = []
    kind = str(item.get("kind", ""))

    verdicts = item.get("referee_verdicts") or {}
    if not isinstance(verdicts, dict) or len(verdicts) < 2:
        failures.append("requires_at_least_2_independent_lab_referees")
    else:
        non_accept = {k: v for k, v in verdicts.items() if str(v).strip().upper() != "ACCEPT"}
        if non_accept:
            failures.append(f"referee_not_unanimous_accept:{non_accept}")

    if kind == "lean4_proof":
        failures.extend(_check_lean_purity(item))
    else:
        a_asserts, a_imports, a_err = _inspect_python_verifier(str(item.get("verifier_a_source", "")))
        b_asserts, b_imports, b_err = _inspect_python_verifier(str(item.get("verifier_b_source", "")))
        if a_err:
            failures.append(f"verifier_a:{a_err}")
        if b_err:
            failures.append(f"verifier_b:{b_err}")
        if a_asserts > 0 or b_asserts > 0:
            failures.append(f"ast_assert_nonzero:a={a_asserts},b={b_asserts}")
        shared = sorted(a_imports & b_imports)
        if shared:
            failures.append(f"shared_local_imports_between_verifiers:{shared}")

        direction = str(item.get("bound_direction", "")).lower()
        old_b = float(item.get("old_bound", 0.0))
        new_b = float(item.get("new_bound", 0.0))
        if direction == "upper" and not (new_b < old_b):
            failures.append(f"not_strict_upper_improvement:{new_b}>={old_b}")
        elif direction == "lower" and not (new_b > old_b):
            failures.append(f"not_strict_lower_improvement:{new_b}<={old_b}")
        elif direction not in {"upper", "lower"}:
            failures.append(f"unknown_bound_direction:{direction}")

        if kind == "tao_constant" and not _check_pages_clean(str(item.get("check_pages_output", ""))):
            failures.append("check_pages_warnings_detected")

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
