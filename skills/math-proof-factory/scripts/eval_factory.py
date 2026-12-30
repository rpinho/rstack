#!/usr/bin/env python3
"""Ground-truth Precision/Recall evaluator for `math-proof-factory`.

Performs REAL deterministic static/semantic verification:
  - Python `ast.parse()` on Verifier A & Verifier B source code to detect
    `ast.Assert` / `__debug__`, trivial no-ops, identical ASTs, relative imports,
    dynamic imports (`importlib`), and shared non-stdlib/non-allowlisted imports.
  - Exact `Decimal` strict numeric bound comparison (no float64 truncation,
    no missing/infinite/boolean defaults).
  - Real Lean 4 lexer stripping nested `/- ... -/` comments, `--` line comments,
    and `"..."` string literals; requires declared theorem/lemma, catches
    `sorry`/`sorryAx`/`admit`/`native_decide`/`decide +native`/`unsafe`/custom
    `axiom` (with any modifier), and verifies ALL `#print axioms` lists.
  - Strict `check_pages.py` exit-code + zero-warning/zero-error verification,
    closed `kind` enum, and >=2 distinct lab referee consensus.
"""

from __future__ import annotations

import argparse
import ast
import json
import math
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import factory_core as fc  # noqa: E402

FACTORY_ID = "math-proof-factory"
GOLD_SET_PATH = Path(__file__).resolve().parents[1] / "gold_set.json"

STDLIB_NAMES: Set[str] = set(getattr(sys, "stdlib_module_names", ())) | {
    "math", "fractions", "decimal", "itertools", "collections", "json", "re", "sys", "os", "functools",
}
ALLOWED_THIRD_PARTY_LIBS: Set[str] = {"numpy", "scipy", "sympy", "mpmath", "gmpy2"}
STANDARD_LEAN_AXIOMS: Set[str] = {"propext", "Classical.choice", "Quot.sound"}
ALLOWED_KINDS: Set[str] = {"tao_constant", "erdos_record", "lean4_proof"}


def _inspect_python_verifier(source: object) -> Tuple[int, bool, Set[str], Set[str], str, Optional[str]]:
    """Return (assert_or_debug_count, has_real_check, local_imports, dynamic_or_rel_imports, norm_ast, error)."""
    if not isinstance(source, str) or not source.strip():
        return 0, False, set(), set(), "", "empty_or_non_string_verifier_source"
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return 0, False, set(), set(), "", f"syntax_error:{exc}"

    assert_or_debug = 0
    local_imports: Set[str] = set()
    forbidden_imports: Set[str] = set()
    has_func = False
    has_branch_or_loop = False
    has_return = False

    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            assert_or_debug += 1
        elif isinstance(node, ast.Name) and node.id == "__debug__":
            assert_or_debug += 1
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            has_func = True
        elif isinstance(node, (ast.If, ast.For, ast.While, ast.Compare)):
            has_branch_or_loop = True
        elif isinstance(node, ast.Return):
            has_return = True
        elif isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root == "importlib":
                    forbidden_imports.add("importlib")
                elif root not in STDLIB_NAMES and root not in ALLOWED_THIRD_PARTY_LIBS:
                    local_imports.add(root)
        elif isinstance(node, ast.ImportFrom):
            if (node.level or 0) > 0:
                names = ",".join(a.name for a in node.names)
                forbidden_imports.add(f"relative_import:{'.' * node.level}{node.module or ''}:{names}")
            elif node.module:
                root = node.module.split(".")[0]
                if root == "importlib":
                    forbidden_imports.add("importlib")
                elif root not in STDLIB_NAMES and root not in ALLOWED_THIRD_PARTY_LIBS:
                    local_imports.add(root)
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == "__import__":
                forbidden_imports.add("__import__")
            elif isinstance(node.func, ast.Attribute) and node.func.attr == "import_module":
                forbidden_imports.add("import_module")

    has_real_check = has_func and has_branch_or_loop and has_return
    norm_ast = ast.dump(tree, include_attributes=False)
    return assert_or_debug, has_real_check, local_imports, forbidden_imports, norm_ast, None


def _strip_lean_comments_and_strings(src: str) -> str:
    """Lex Lean 4 source, removing nested `/- ... -/` comments, `--` comments, and string literals."""
    out: List[str] = []
    i = 0
    n = len(src)
    block_depth = 0
    in_string = False

    while i < n:
        ch = src[i]
        nxt = src[i + 1] if i + 1 < n else ""

        if block_depth > 0:
            if ch == "/" and nxt == "-":
                block_depth += 1
                i += 2
            elif ch == "-" and nxt == "/":
                block_depth -= 1
                i += 2
                out.append(" ")
            else:
                if ch == "\n":
                    out.append("\n")
                i += 1
            continue

        if in_string:
            if ch == "\\" and i + 1 < n:
                i += 2
            elif ch == '"':
                in_string = False
                out.append('""')
                i += 1
            else:
                i += 1
            continue

        if ch == "-" and nxt == "-":
            # Line comment to end of line
            while i < n and src[i] != "\n":
                i += 1
            continue
        if ch == "/" and nxt == "-":
            block_depth = 1
            i += 2
            continue
        if ch == '"':
            in_string = True
            i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out)


def _check_lean_purity(item: Dict) -> List[str]:
    failures: List[str] = []
    raw_src = item.get("lean_source")
    if not isinstance(raw_src, str) or not raw_src.strip():
        failures.append("empty_or_non_string_lean_source")
        return failures
    exit_code = fc.parse_strict_int(item.get("lake_build_exit_code"))
    if exit_code != 0:
        failures.append(f"lake_build_failed_or_invalid:{item.get('lake_build_exit_code')!r}")

    code = _strip_lean_comments_and_strings(raw_src)
    declared_thms = re.findall(r"\b(?:theorem|lemma)\s+([A-Za-z_][A-Za-z0-9_'.]*)", code)
    if not declared_thms:
        failures.append("no_theorem_or_lemma_declared")

    for tok in ("sorry", "sorryAx", "admit", "native_decide", "unsafe"):
        if re.search(rf"\b{tok}\b", code):
            failures.append(f"lean_forbidden_token:{tok}")
    if re.search(r"\bdecide\s+\+native\b", code):
        failures.append("lean_forbidden_token:decide_+native")
    # Catch axiom declarations even with modifiers (private/protected/@[...])
    if re.search(r"\baxiom\s+[A-Za-z_]", code):
        failures.append("lean_custom_axiom_declared")

    raw_ax = item.get("print_axioms_output")
    if not isinstance(raw_ax, str) or not raw_ax.strip():
        failures.append("missing_print_axioms_output")
        return failures
    if re.search(r"\berror\s*:", raw_ax, re.I):
        failures.append("print_axioms_contains_error")
        return failures

    # Parse ALL axiom lines and verify at least one declared theorem is checked
    lists_found = re.findall(r"\[([^\]]*)\]", raw_ax)
    no_ax_matches = re.findall(r"'([^']+)'\s+does\s+not\s+depend\s+on\s+any\s+axioms", raw_ax)
    dep_matches = re.findall(r"'([^']+)'\s+depends\s+on\s+axioms\s*:\s*\[([^\]]*)\]", raw_ax)
    if not lists_found and not no_ax_matches:
        failures.append("unrecognized_print_axioms_output")
        return failures

    checked_thms = set(no_ax_matches) | {thm for thm, _ in dep_matches}
    if declared_thms and checked_thms and not (set(declared_thms) & checked_thms):
        failures.append(f"print_axioms_theorem_mismatch:declared={declared_thms},checked={sorted(checked_thms)}")

    for raw_list in lists_found:
        used = {a.strip() for a in raw_list.split(",") if a.strip()}
        non_std = sorted(used - STANDARD_LEAN_AXIOMS)
        if non_std:
            failures.append(f"lean_nonstandard_axioms:{non_std}")
    return failures


def _check_pages_clean(output: object, exit_code: object = 0) -> bool:
    if not isinstance(output, str) or not output.strip():
        return False
    ec = fc.parse_strict_int(exit_code)
    if ec != 0:
        return False
    if re.search(r"\b[1-9]\d*\s+(?:warnings?|errors?)\b", output, flags=re.I):
        return False
    if re.search(r"\b(?:warnings?|errors?)\s*:\s*[1-9]\d*\b", output, flags=re.I):
        return False
    if re.search(r"(?:^|\s)(?:WARNING|ERROR)\s*:", output, flags=re.M | re.I):
        return False
    if re.search(r"\b(?:Traceback|FAILED)\b", output):
        return False
    return bool(re.search(r"\b0\s+warnings?\b", output, flags=re.I))


def _parse_exact_bound(val: object) -> Optional[Decimal]:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, float) and not math.isfinite(val):
        return None
    if not isinstance(val, (int, float, str)):
        return None
    try:
        d = Decimal(str(val).strip())
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


def certify_math_submission(item: Dict) -> Tuple[bool, List[str]]:
    """Deterministic certification gate for Tao, Erdos, and Lean 4 submissions."""
    if not isinstance(item, dict):
        return False, ["invalid_item_object"]
    failures: List[str] = []

    raw_kind = item.get("kind")
    if not isinstance(raw_kind, str) or raw_kind not in ALLOWED_KINDS:
        failures.append(f"unknown_or_missing_kind:{raw_kind!r}")
        return False, failures

    ref_ok, ref_detail, _labs = fc.check_referee_consensus(item.get("referee_verdicts"))
    if not ref_ok:
        failures.append(ref_detail)

    if raw_kind == "lean4_proof":
        failures.extend(_check_lean_purity(item))
    else:
        a_asserts, a_real, a_imports, a_forb, a_ast, a_err = _inspect_python_verifier(item.get("verifier_a_source"))
        b_asserts, b_real, b_imports, b_forb, b_ast, b_err = _inspect_python_verifier(item.get("verifier_b_source"))
        if a_err:
            failures.append(f"verifier_a:{a_err}")
        if b_err:
            failures.append(f"verifier_b:{b_err}")
        if not a_err and not a_real:
            failures.append("verifier_a:trivial_or_noop_verifier")
        if not b_err and not b_real:
            failures.append("verifier_b:trivial_or_noop_verifier")
        if a_asserts > 0 or b_asserts > 0:
            failures.append(f"ast_assert_or_debug_nonzero:a={a_asserts},b={b_asserts}")
        if a_forb or b_forb:
            failures.append(f"forbidden_dynamic_or_relative_imports:{sorted(a_forb | b_forb)}")
        if a_ast and b_ast and a_ast == b_ast:
            failures.append("identical_verifier_asts_not_independent")
        shared = sorted(a_imports & b_imports)
        if shared:
            failures.append(f"shared_local_imports_between_verifiers:{shared}")

        direction = item.get("bound_direction")
        direction_str = direction.strip().lower() if isinstance(direction, str) else ""
        old_b = _parse_exact_bound(item.get("old_bound"))
        new_b = _parse_exact_bound(item.get("new_bound"))
        if old_b is None or new_b is None:
            failures.append(f"missing_or_invalid_bounds:old={item.get('old_bound')!r},new={item.get('new_bound')!r}")
        elif direction_str == "upper":
            if not (new_b < old_b):
                failures.append(f"not_strict_upper_improvement:{new_b}>={old_b}")
        elif direction_str == "lower":
            if not (new_b > old_b):
                failures.append(f"not_strict_lower_improvement:{new_b}<={old_b}")
        else:
            failures.append(f"unknown_bound_direction:{direction!r}")

        if raw_kind == "tao_constant":
            ec = item.get("check_pages_exit_code", 0)
            if not _check_pages_clean(item.get("check_pages_output"), exit_code=ec):
                failures.append("check_pages_failed_or_warnings_detected")

    if not failures:
        return True, ["certified"]
    return False, failures


def main() -> int:
    parser = argparse.ArgumentParser(description=f"Evaluate {FACTORY_ID} against gold_set.json or a single --item")
    parser.add_argument("--item", type=Path, help="Evaluate a single candidate JSON file (exit 0=certified, 1=reject)")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    if args.item is not None:
        item = json.loads(args.item.read_text(encoding="utf-8"))
        flag, reasons = certify_math_submission(item)
        out = {"factory_id": FACTORY_ID, "certified": flag, "reasons": reasons}
        print(json.dumps(out, indent=2) if args.json else f"[{FACTORY_ID}] {'CERTIFIED' if flag else 'REJECT'}: {reasons}")
        return 0 if flag else 1

    gold = fc.load_gold_set(GOLD_SET_PATH, expected_factory_id=FACTORY_ID)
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
        target_precision=gold.get("target_precision", 0.95),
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
