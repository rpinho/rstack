#!/usr/bin/env python3
"""Deterministic Tier-2 gate for factory seeds and unverified trend-hype claims.

1. Factory Seed Gate (`check_factory_seed`):
   Refuses any `*_SEED.md` / wishlist seed file unless it documents blind
   cross-lab adversarial review from at least two distinct labs (e.g.,
   Anthropic Claude + OpenAI GPT/Codex, or Google Gemini + OpenAI/Anthropic)
   and includes an explicit quality gate / falsification section.

2. Trend-Hype Receipt Gate (`check_trend_hype`):
   Flags ungrounded social-hype assertions ("red-hot on Twitter", "trending on X",
   "blowing up on X", "going viral") unless accompanied by concrete numeric
   engagement receipts (views, likes, replies, or N= sample counts).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

LAB_PATTERNS: dict[str, re.Pattern[str]] = {
    "anthropic": re.compile(r"\b(claude|opus|sonnet|anthropic)\b", re.I),
    "openai": re.compile(r"\b(gpt-[456]|astra|codex|openai)\b", re.I),
    "google": re.compile(r"\b(gemini|carbon|neon|deepmind)\b", re.I),
}

TREND_HYPE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\bred[-\s]?hot\s+on\s+(?:ai\s+)?(?:x|twitter)\b", re.I),
    re.compile(r"\btrending\s+(?:hard\s+)?on\s+(?:x|twitter)\b", re.I),
    re.compile(r"\bblowing\s+up\s+on\s+(?:x|twitter)\b", re.I),
    re.compile(r"\beveryone\s+(?:on\s+(?:x|twitter)\s+)?is\s+talking\s+about\b", re.I),
    re.compile(r"\bgoing\s+(?:super\s+)?viral\s+on\s+(?:x|twitter)\b", re.I),
]

ENGAGEMENT_RECEIPT_PATTERN = re.compile(
    r"(\b\d[\d,\.]*\s*[kKmM]?\s*(?:likes?|views?|impressions?|retweets?|rts?|replies?|bookmarks?)\b"
    r"|\bN\s*=\s*\d+)",
    re.I,
)


def check_factory_seed(path: Path) -> dict:
    if not path.exists():
        return {"ok": False, "code": "SEED_MISSING", "errors": [f"Missing seed file: {path}"]}
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []

    ref_match = re.search(r"^\*\*Refereed by:\*\*\s*(.+)$", text, re.M)
    labs_found: list[str] = []
    if not ref_match:
        errors.append("UNREFEREED_FACTORY_SEED: missing '**Refereed by:**' cross-lab court header")
    else:
        ref_line = ref_match.group(1)
        for lab, pat in LAB_PATTERNS.items():
            if pat.search(ref_line):
                labs_found.append(lab)
        if len(labs_found) < 2:
            errors.append(
                f"UNREFEREED_FACTORY_SEED: requires >=2 distinct-lab referees in '**Refereed by:**' (found {len(labs_found)}: {labs_found})"
            )

    if not re.search(r"^##\s+.*Quality\s+Gate", text, re.M | re.I):
        errors.append("MISSING_QUALITY_GATE: seed must include a '## ... Quality Gate' section")

    if not re.search(r"^##\s+.*(?:Cut|Retired|Excluded)", text, re.M | re.I):
        errors.append("MISSING_REDTEAM_CUTS: seed must document what the adversarial review cut or retired")

    return {
        "ok": len(errors) == 0,
        "code": "PASS" if not errors else "UNREFEREED_FACTORY_SEED",
        "labs_found": labs_found,
        "errors": errors,
        "path": str(path),
    }


def check_trend_hype(text: str, has_receipt: bool = False) -> dict:
    hits: list[str] = []
    for pat in TREND_HYPE_PATTERNS:
        for m in pat.finditer(text):
            hits.append(m.group(0))
    if not hits:
        return {"ok": True, "code": "PASS", "hits": [], "errors": []}
    if has_receipt or ENGAGEMENT_RECEIPT_PATTERN.search(text):
        return {"ok": True, "code": "PASS_WITH_RECEIPT", "hits": hits, "errors": []}
    return {
        "ok": False,
        "code": "UNVERIFIED_TREND_HYPE",
        "hits": hits,
        "errors": [
            f"UNVERIFIED_TREND_HYPE: ungrounded social-trend claim(s) {hits} without numeric engagement receipt"
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tier-2 gate for factory seeds and trend-hype claims")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_seed = sub.add_parser("seed", help="Validate a factory seed markdown file")
    p_seed.add_argument("path", type=Path)

    p_hype = sub.add_parser("hype", help="Check text for unverified X/Twitter trend-hype claims")
    p_hype.add_argument("--text", type=str, default="")
    p_hype.add_argument("--file", type=Path, default=None)
    p_hype.add_argument("--has-receipt", action="store_true")

    args = parser.parse_args(argv)
    if args.cmd == "seed":
        res = check_factory_seed(args.path)
        print(json.dumps(res, indent=2))
        return 0 if res["ok"] else 46
    text = args.file.read_text(encoding="utf-8") if args.file else args.text
    res = check_trend_hype(text, has_receipt=args.has_receipt)
    print(json.dumps(res, indent=2))
    return 0 if res["ok"] else 47


if __name__ == "__main__":
    raise SystemExit(main())
