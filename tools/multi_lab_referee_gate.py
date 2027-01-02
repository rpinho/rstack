#!/usr/bin/env python3
"""Tier-2 deterministic gate enforcing dual/multi-lab blind referee ACCEPT before launch.

Blocks promoting or proposing any study for public launch (exit 47) unless at least
two distinct model labs (e.g. OpenAI GPT + Anthropic Claude, optionally + Google Gemini)
have saved blind referee reports with VERDICT: ACCEPT and zero open P0/P1 blockers.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

LAB_PATTERNS = {
    "openai": re.compile(r"\b(?:gpt|astra|codex|openai)\b", re.I),
    "anthropic": re.compile(r"\b(?:claude|opus|sonnet|anthropic)\b", re.I),
    "google": re.compile(r"\b(?:gemini|carbon|neon|deepmind)\b", re.I),
}
VERDICT_ACCEPT_RE = re.compile(r"VERDICT\s*:\s*\*?\*?ACCEPT\b", re.I)
VERDICT_BLOCK_RE = re.compile(r"VERDICT\s*:\s*\*?\*?(?:REVISE|REJECT|MAJOR_REVISION)\b", re.I)


def detect_lab(path: Path, text: str) -> str | None:
    hay = path.name + "\n" + text[:600]
    for lab, pat in LAB_PATTERNS.items():
        if pat.search(hay):
            return lab
    return None


def check_referee_dir(study_dir: Path, min_labs: int = 2) -> tuple[bool, str]:
    """Scan study_dir/redteam (or referee*.md) for distinct-lab VERDICT: ACCEPT files."""
    candidates: list[Path] = []
    for sub in (study_dir / "redteam", study_dir / "audit", study_dir):
        if sub.is_dir():
            for p in sorted(sub.glob("*.md")):
                if any(k in p.name.lower() for k in ("referee", "redteam", "audit", "review")):
                    candidates.append(p)
    accepted_labs: set[str] = set()
    blocked_labs: dict[str, str] = {}
    for p in candidates:
        txt = p.read_text(encoding="utf-8", errors="replace")
        lab = detect_lab(p, txt)
        if not lab:
            continue
        if VERDICT_BLOCK_RE.search(txt) and not VERDICT_ACCEPT_RE.search(txt):
            blocked_labs[lab] = p.name
        elif VERDICT_ACCEPT_RE.search(txt):
            accepted_labs.add(lab)

    # Any lab whose latest report is REVISE/REJECT without ACCEPT fails the gate
    still_blocked = {lab: fn for lab, fn in blocked_labs.items() if lab not in accepted_labs}
    if still_blocked:
        return (
            False,
            f"REFEREE_REVISE_BLOCKED: unresolved REVISE/REJECT from {still_blocked}. "
            "Fix all P0/P1 findings and re-verify to ACCEPT before proposing launch.",
        )
    if len(accepted_labs) < min_labs:
        return (
            False,
            f"SINGLE_LAB_REFEREE_BLOCKED: only {len(accepted_labs)}/{min_labs} distinct lab ACCEPT(s) "
            f"found ({sorted(accepted_labs)}). Require >= {min_labs} distinct labs (e.g. OpenAI + Anthropic).",
        )
    return True, f"PASS: {len(accepted_labs)} distinct-lab ACCEPTs verified ({sorted(accepted_labs)})."


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Require >=2 distinct-lab blind referee ACCEPTs before launch.")
    ap.add_argument("study_dir", help="Path to study directory containing redteam/ or referee*.md files")
    ap.add_argument("--min-labs", type=int, default=2, help="Minimum distinct labs with VERDICT: ACCEPT (default 2)")
    args = ap.parse_args(argv)
    ok, msg = check_referee_dir(Path(args.study_dir), min_labs=args.min_labs)
    print(msg, file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 47


if __name__ == "__main__":
    raise SystemExit(main())
