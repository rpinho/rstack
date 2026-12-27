#!/usr/bin/env python3
"""
benchmark_sanity_gate.py — Hard code gate for benchmark model leaderboards.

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

Usage:
  python3 ~/dev/ai-research-tools/tools/benchmark_sanity_gate.py <leaderboard.json> [--score-key <key>]
  # Or pass a JSON list of {"model": ..., "score": ...}
"""

from __future__ import annotations

import argparse
import json
import sys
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


def is_weak_canary(name: str) -> bool:
    low = name.lower()
    return any(tok in low for tok in WEAK_CANARY_TOKENS)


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

    top1_m, top1_s = rows[0]
    top2_m, top2_s = rows[1]
    top10_m, top10_s = rows[9]

    if top1_s >= 92.0:
        failures.append(f"CEILING_SATURATION: #1 {top1_m} = {top1_s:.2f}% >= 92.0%")

    spread = top1_s - top10_s
    if spread < 8.0:
        failures.append(f"COMPRESSED_SPREAD: Top-10 spread = {spread:.2f} pts ({top1_s:.2f}% -> {top10_s:.2f}%) < 8.0 pts")

    gap12 = top1_s - top2_s
    if gap12 < 0.5:
        failures.append(f"NOISE_TIE_TOP2: #1 {top1_m} ({top1_s:.2f}%) - #2 {top2_m} ({top2_s:.2f}%) = {gap12:.2f} pts < 0.5 pts")

    for rank, (m, s) in enumerate(rows[:10], start=1):
        if is_weak_canary(m):
            failures.append(f"WEAK_CANARY_IN_TOP10: #{rank} {m} ({s:.2f}%)")

    # Within-family generational / tier inversions
    score_map = {m.lower(): (m, s) for m, s in rows}
    for weaker_tok, stronger_tok, label in FAMILY_ORDER_CHECKS:
        w_hits = [v for k, v in score_map.items() if weaker_tok in k]
        s_hits = [v for k, v in score_map.items() if stronger_tok in k]
        for wm, ws in w_hits:
            for sm, ss in s_hits:
                if wm != sm and ws > ss:
                    warnings.append(f"INVERSION_RCA_REQUIRED: {label} ({wm}={ws:.2f}% > {sm}={ss:.2f}%)")

    return failures, warnings


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("path", type=Path)
    ap.add_argument("--score-key", default=None)
    args = ap.parse_args()

    data = json.loads(args.path.read_text())
    rows = extract_rows(data, args.score_key)
    failures, warnings = audit_rows(rows)

    print(f"Audited {len(rows)} models from {args.path.name}")
    print(f"Top 3: {rows[:3]}")
    print(f"#10: {rows[9] if len(rows) >= 10 else None}")
    for w in warnings:
        print(f"  [WARN] {w}")
    for f in failures:
        print(f"  [FAIL] {f}")

    if failures:
        print("VERDICT: FAIL — DO NOT RENDER LEADERBOARD CARD OR PUBLISH")
        return 1
    if warnings:
        print("VERDICT: WARN — RUN RED/BLUE RCA BEFORE PUBLISHING")
        return 2
    print("VERDICT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
