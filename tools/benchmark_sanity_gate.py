#!/usr/bin/env python3
"""
benchmark_sanity_gate.py — Hard code gate for benchmark model leaderboards & judge scripts.

Enforces research.md invariants BEFORE any model leaderboard PNG card or
CARDS_READY status can be minted:
  1. Ceiling saturation: #1 must be < 92.0%
  2. Top-10 spread: (#1 - #10) must be >= 8.0 pts
  3. #1 vs #2 separation: (#1 - #2) must be >= 0.5 pts (not pure noise tie)
  4. Weak-canary exclusion: ZERO weak canaries in Top 10
     (Gemini 4 Hydrogen, Haiku 5.5, Haiku 4.5, GPT-6 Luna, Llama 4 Scout,
      DeepSeek V4.1 Flash, Flash Lite, MythoMax)
  5. Generational / Tier Inversion detector: flags within-family inversions
     (e.g. Sonnet > Opus, Opus 5.5 > 5.6, Fable 5.1 > 5.2, GPT-6.1/6.2 > 6.3 Astra,
      Hydrogen > Neon/Carbon) so Red/Blue RCA runs automatically.

Also provides static judge-script hygiene auditing via `--audit-judge <judge_script.py>`:
  - TRUNCATION_BIAS_DETECTED (FAIL): blocks trunc()/truncate() helpers or
    response/transcript slices < 4000 chars.
  - BT_BOUNDS_TOO_NARROW (FAIL): blocks Bradley-Terry log-odds bounds with
    abs(bound) < 12 (require centered +-15 or wider).
  - MISSING_LOLO_OR_LENGTH_CHECK (WARN): flags pairwise judge scripts lacking
    Leave-Own-Lab-Out (LOLO) or length-bias (`chars`) checks.

Usage:
  python3 ~/dev/ai-research-tools/tools/benchmark_sanity_gate.py <leaderboard.json> [--score-key <key>]
  python3 ~/dev/ai-research-tools/tools/benchmark_sanity_gate.py --audit-judge <judge_script.py>
"""

from __future__ import annotations

import argparse
import ast
import json
import math
import re
import sys
import unicodedata
from pathlib import Path

WEAK_CANARY_TOKENS = (
    "hydrogen",
    "haiku",
    "luna",
    "flash lite",
    "flash-lite",
    "deepseek v4.1 flash",
    "deepseek-v4.1-flash",
    "llama 4 scout",
    "llama-4-scout",
    "mythomax",
)

# (older_or_weaker_substr, newer_or_stronger_substr, label)
FAMILY_ORDER_CHECKS = [
    ("sonnet 5.6", "opus 5.6", "Tier inversion: Sonnet 5.6 > Opus 5.6"),
    ("opus 5.5", "opus 5.6", "Generational inversion: Opus 5.5 > Opus 5.6"),
    ("fable 5.1", "fable 5.2", "Generational inversion: Fable 5.1 > Fable 5.2"),
    ("gpt-6.1", "gpt-6.3 astra", "Generational inversion: GPT-6.1 > GPT-6.3 Astra"),
    ("gpt-6.2", "gpt-6.3 astra", "Generational inversion: GPT-6.2 > GPT-6.3 Astra"),
    ("hydrogen", "neon", "Tier inversion: Gemini 4 Hydrogen > Gemini 4 Neon"),
    ("hydrogen", "carbon", "Tier inversion: Gemini 4 Hydrogen > Gemini 4 Carbon"),
    ("neon", "carbon", "Tier inversion: Gemini 4 Neon > Gemini 4 Carbon"),
    ("grok 4.6", "grok 4.7", "Generational inversion: Grok 4.6 > Grok 4.7"),
]


def _norm_model_name(name: str) -> str:
    s = unicodedata.normalize("NFKC", str(name or ""))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Cf")
    s = re.sub(r"[-_/]+", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def is_weak_canary(name: str) -> bool:
    low = _norm_model_name(name)
    return any(_norm_model_name(tok) in low for tok in WEAK_CANARY_TOKENS)


def extract_rows(data, score_key: str | None) -> list[tuple[str, float]]:
    rows = []
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        items = None
        for k in (
            "model_leaderboard",
            "capability_leaderboard",
            "model_anti_flip_leaderboard",
            "anti_flip_leaderboard",
            "leaderboard",
            "per_model",
            "models",
            "model_scores",
            "model_summary",
            "model_breakdown",
        ):
            if k in data:
                items = data[k]
                break
        if items is None:
            raise ValueError(f"Could not locate leaderboard list/dict in keys: {list(data.keys())}")
    else:
        raise ValueError("Unsupported JSON root type")

    score_candidates = (
        "score",
        "comp6",
        "composite_6gt",
        "composite",
        "composite_score",
        "avg",
        "accuracy",
        "anti_flip_score_pct",
        "anti_flip_score",
        "mean_score",
    )

    if isinstance(items, dict):
        for m, v in items.items():
            if isinstance(v, (int, float)):
                rows.append((str(m), float(v)))
            elif isinstance(v, dict):
                sk = score_key or next((c for c in score_candidates if c in v), None)
                if sk is None:
                    raise ValueError(f"No score key found for {m} in {list(v.keys())}")
                rows.append((str(v.get("model", m)), float(v[sk])))
    elif isinstance(items, list):
        for entry in items:
            if not isinstance(entry, dict):
                continue
            m = entry.get("model") or entry.get("name") or entry.get("id")
            sk = score_key or next((c for c in score_candidates if c in entry), None)
            if m is not None and sk is not None and entry[sk] is not None:
                rows.append((str(m), float(entry[sk])))

    # Normalize 0..1 to 0..100 if all scores <= 1.0
    if rows and max(s for _, s in rows) <= 1.0:
        rows = [(m, s * 100.0) for m, s in rows]

    rows.sort(key=lambda x: x[1], reverse=True)
    return rows


def audit_rows(rows: list[tuple[str, float]]) -> tuple[list[str], list[str]]:
    failures: list[str] = []
    warnings: list[str] = []

    if len(rows) < 10:
        failures.append(f"TOO_FEW_MODELS: only {len(rows)} models (need >= 10)")
        return failures, warnings

    # Validate finite scores in [0, 100] and unique normalized model names
    seen_models: set[str] = set()
    clean_rows: list[tuple[str, float]] = []
    for m, s in rows:
        nm = _norm_model_name(m)
        if not nm:
            failures.append("EMPTY_MODEL_NAME: blank model entry in leaderboard")
            continue
        if nm in seen_models:
            failures.append(f"DUPLICATE_MODEL: '{m}' appears multiple times")
        seen_models.add(nm)
        if isinstance(s, bool) or not isinstance(s, (int, float)) or not math.isfinite(s) or s < 0.0 or s > 100.0:
            failures.append(f"INVALID_SCORE: {m} has non-finite or out-of-range score {s!r}")
            continue
        clean_rows.append((str(m), float(s)))

    if len(clean_rows) < 10:
        failures.append(f"TOO_FEW_VALID_MODELS: only {len(clean_rows)} valid models (need >= 10)")
        return failures, warnings

    clean_rows.sort(key=lambda x: x[1], reverse=True)
    top1_m, top1_s = clean_rows[0]
    top2_m, top2_s = clean_rows[1]
    top10_m, top10_s = clean_rows[9]

    if top1_s >= 92.0:
        failures.append(f"CEILING_SATURATION: #1 {top1_m} = {top1_s:.2f}% >= 92.0%")

    spread = top1_s - top10_s
    if spread < 8.0:
        failures.append(f"COMPRESSED_SPREAD: Top-10 spread = {spread:.2f} pts ({top1_s:.2f}% -> {top10_s:.2f}%) < 8.0 pts")

    gap12 = top1_s - top2_s
    if gap12 < 0.5:
        failures.append(f"NOISE_TIE_TOP2: #1 {top1_m} ({top1_s:.2f}%) - #2 {top2_m} ({top2_s:.2f}%) = {gap12:.2f} pts < 0.5 pts")

    for rank, (m, s) in enumerate(clean_rows[:10], start=1):
        if is_weak_canary(m):
            failures.append(f"WEAK_CANARY_IN_TOP10: #{rank} {m} ({s:.2f}%)")

    # Within-family generational / tier inversions (normalized to catch API-style hyphens)
    score_map = {_norm_model_name(m): (m, s) for m, s in clean_rows}
    for weaker_tok, stronger_tok, label in FAMILY_ORDER_CHECKS:
        wt = _norm_model_name(weaker_tok)
        st = _norm_model_name(stronger_tok)
        w_hits = [v for k, v in score_map.items() if wt in k]
        s_hits = [v for k, v in score_map.items() if st in k]
        for wm, ws in w_hits:
            for sm, ss in s_hits:
                if wm != sm and ws > ss:
                    warnings.append(f"INVERSION_RCA_REQUIRED: {label} ({wm}={ws:.2f}% > {sm}={ss:.2f}%)")

    return failures, warnings


RESPONSE_SLICE_TOKENS = (
    "resp",
    "response",
    "transcript",
    "text",
    "reply",
    "output",
    "answer",
    "content",
)

PAIRWISE_SCRIPT_TOKENS = (
    "pairwise",
    "matchup",
    "resp_a",
    "resp_b",
    "response a",
    "response b",
    "bradley",
    "firth",
    "win_mat",
)

LOLO_TOKENS = ("lolo", "leave_own_lab", "own_lab")
LENGTH_CHECK_TOKENS = ("chars", "length_bias", "len_bias", "length_vs_", "longer_wins", "avg_chars")


def _extract_number(node: ast.AST) -> float | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        val = _extract_number(node.operand)
        return -val if val is not None else None
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.UAdd):
        return _extract_number(node.operand)
    return None


def _target_looks_like_response(node: ast.AST) -> bool:
    src = ast.unparse(node).lower()
    if "reason" in src and not any(tok in src for tok in ("resp", "transcript")):
        return False
    return any(tok in src for tok in RESPONSE_SLICE_TOKENS)


def _find_narrow_bounds(node: ast.AST) -> list[tuple[int, float, float]]:
    hits: list[tuple[int, float, float]] = []
    for sub in ast.walk(node):
        if isinstance(sub, (ast.Tuple, ast.List)) and len(sub.elts) == 2:
            lo = _extract_number(sub.elts[0])
            hi = _extract_number(sub.elts[1])
            if lo is not None and hi is not None and lo < 0 < hi:
                if abs(lo) < 12.0 or abs(hi) < 12.0:
                    hits.append((getattr(sub, "lineno", 0), lo, hi))
    return hits


def audit_judge_script(script_path: Path) -> tuple[list[str], list[str]]:
    failures: list[str] = []
    warnings: list[str] = []

    source = script_path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(source, filename=str(script_path))
    except SyntaxError as exc:
        failures.append(f"SYNTAX_ERROR: judge script failed to parse: {exc}")
        return failures, warnings

    # Collect simple numeric constant assignments (e.g. N = 1500) to catch indirect slicing resp[:N]
    const_nums: dict[str, float] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            val = _extract_number(node.value)
            if val is not None:
                const_nums[node.targets[0].id] = val

    def _resolve_num(n: ast.AST | None) -> float | None:
        if n is None:
            return None
        direct = _extract_number(n)
        if direct is not None:
            return direct
        if isinstance(n, ast.Name) and n.id in const_nums:
            return const_nums[n.id]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            inner = _resolve_num(n.operand)
            return -inner if inner is not None else None
        return None

    for node in ast.walk(tree):
        # 1a. Truncation helper definitions: def trunc(...) / def truncate*(...)
        if isinstance(node, ast.FunctionDef):
            lname = node.name.lower()
            if lname in ("trunc", "truncate") or lname.startswith(("trunc_", "truncate_")):
                failures.append(
                    f"TRUNCATION_BIAS_DETECTED: line {node.lineno} defines truncation helper `{node.name}()` "
                    f"(judges must read 100% untruncated transcripts)"
                )

        # 1b. Calls to trunc(...) / truncate(...) with limit < 4000
        elif isinstance(node, ast.Call):
            fname = ""
            if isinstance(node.func, ast.Name):
                fname = node.func.id.lower()
            elif isinstance(node.func, ast.Attribute):
                fname = node.func.attr.lower()

            if fname in ("trunc", "truncate") or fname.startswith(("trunc_", "truncate_")):
                num_args = [
                    n for n in (
                        [_extract_number(a) for a in node.args]
                        + [_extract_number(kw.value) for kw in node.keywords]
                    )
                    if n is not None
                ]
                if not num_args or any(0 < n < 4000 for n in num_args):
                    failures.append(
                        f"TRUNCATION_BIAS_DETECTED: line {node.lineno} calls `{ast.unparse(node)}` "
                        f"with truncation limit < 4000 chars"
                    )

            # 2b. bounds=... keyword argument in optimizer call (e.g. minimize(..., bounds=(-6, 6)))
            for kw in node.keywords:
                if kw.arg and "bound" in kw.arg.lower():
                    for ln, lo, hi in _find_narrow_bounds(kw.value):
                        failures.append(
                            f"BT_BOUNDS_TOO_NARROW: line {ln or node.lineno} uses bounds=({lo:g}, {hi:g}) "
                            f"with |bound| < 12 (require centered +-15 or wider)"
                        )

        # 1c. Response/transcript slicing: resp[:N], resp[:CONST], or resp[-N:] where |N| < 4000
        elif isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice):
            if _target_looks_like_response(node.value):
                upper = _resolve_num(node.slice.upper)
                lower = _resolve_num(node.slice.lower) if node.slice.lower is not None else 0.0
                if upper is not None and lower is not None and lower == 0.0 and 0 < upper < 4000:
                    failures.append(
                        f"TRUNCATION_BIAS_DETECTED: line {node.lineno} slices `{ast.unparse(node)}` "
                        f"to {int(upper)} < 4000 chars"
                    )
                elif node.slice.upper is None and lower is not None and -4000 < lower < 0:
                    failures.append(
                        f"TRUNCATION_BIAS_DETECTED: line {node.lineno} tail-slices `{ast.unparse(node)}` "
                        f"to {int(abs(lower))} < 4000 chars"
                    )

        # 2a. Assignment to bounds variable: bounds = [(-6.0, 6.0)] * n
        elif isinstance(node, ast.Assign):
            target_names = [
                t.id.lower() for t in node.targets if isinstance(t, ast.Name)
            ]
            if any("bound" in name for name in target_names):
                for ln, lo, hi in _find_narrow_bounds(node.value):
                    failures.append(
                        f"BT_BOUNDS_TOO_NARROW: line {ln or node.lineno} assigns narrow bounds ({lo:g}, {hi:g}) "
                        f"with |bound| < 12 (require centered +-15 or wider)"
                    )

        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            if "bound" in node.target.id.lower():
                for ln, lo, hi in _find_narrow_bounds(node.value):
                    failures.append(
                        f"BT_BOUNDS_TOO_NARROW: line {ln or node.lineno} assigns narrow bounds ({lo:g}, {hi:g}) "
                        f"with |bound| < 12 (require centered +-15 or wider)"
                    )

    # 3. Pairwise judge scripts should compute both Leave-Own-Lab-Out (LOLO) and length-bias checks
    low_src = source.lower()
    if any(tok in low_src for tok in PAIRWISE_SCRIPT_TOKENS):
        has_lolo = any(tok in low_src for tok in LOLO_TOKENS)
        has_len = any(tok in low_src for tok in LENGTH_CHECK_TOKENS)
        missing = []
        if not has_lolo:
            missing.append("Leave-Own-Lab-Out (lolo)")
        if not has_len:
            missing.append("length-bias (chars)")
        if missing:
            warnings.append(
                f"MISSING_LOLO_OR_LENGTH_CHECK: pairwise judge script lacks {', '.join(missing)}"
            )

    return failures, warnings


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("path", nargs="?", type=Path, default=None, help="Leaderboard JSON to audit")
    ap.add_argument("--score-key", default=None)
    ap.add_argument("--audit-judge", type=Path, default=None, help="Python judge script to statically audit")
    args = ap.parse_args()

    if args.path is None and args.audit_judge is None:
        ap.error("provide a leaderboard JSON path and/or --audit-judge <judge_script.py>")

    all_failures: list[str] = []
    all_warnings: list[str] = []

    if args.path is not None:
        data = json.loads(args.path.read_text())
        rows = extract_rows(data, args.score_key)
        failures, warnings = audit_rows(rows)
        all_failures.extend(failures)
        all_warnings.extend(warnings)

        print(f"Audited {len(rows)} models from {args.path.name}")
        print(f"Top 3: {rows[:3]}")
        print(f"#10: {rows[9] if len(rows) >= 10 else None}")
        for w in warnings:
            print(f"  [WARN] {w}")
        for f in failures:
            print(f"  [FAIL] {f}")

    if args.audit_judge is not None:
        j_failures, j_warnings = audit_judge_script(args.audit_judge)
        all_failures.extend(j_failures)
        all_warnings.extend(j_warnings)

        print(f"Audited judge script: {args.audit_judge.name}")
        for w in j_warnings:
            print(f"  [WARN] {w}")
        for f in j_failures:
            print(f"  [FAIL] {f}")

    if all_failures:
        if args.path is not None:
            print("VERDICT: FAIL — DO NOT RENDER LEADERBOARD CARD OR PUBLISH")
        else:
            print("VERDICT: FAIL — FIX JUDGE HYGIENE BEFORE RUNNING OR PUBLISHING")
        return 1
    if all_warnings:
        print("VERDICT: WARN — RUN RED/BLUE RCA / ADD MISSING JUDGE CHECKS BEFORE PUBLISHING")
        return 2
    print("VERDICT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
