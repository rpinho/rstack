#!/usr/bin/env python3
"""Pre-publish gate for public scientific criticisms and refutations.

Enforces architecture > prose:
1. Every entry carrying a public criticism verdict (MYTH_BUSTED*, FALSIFIED*, OVERSTATED*)
   must have a matching Blue Team vs. Red Team arbiter ruling (`arbiter_ruling.json`) whose
   ruling is `CRITICISM_SURVIVES_BULLETPROOF` or `SOFTEN_CRITICISM` (never unreviewed or
   `WITHDRAW_CRITICISM`).
2. Every headline entry must be traced (`TRACED` / `PARTIAL`, never `PROSE_ONLY`).
3. Optional `--ban-terms` check prevents private internal labels from leaking into public
   JSON/Markdown releases.

Usage:
    criticism-trace-gate.py --scoreboard master.json --conjectures-dir ./conjectures \
        [--public-files README.md SCOREBOARD.md] [--ban-terms term1,term2]
"""

import argparse
import json
import pathlib
import sys

CRITICISM_PREFIXES = ("MYTH_BUSTED", "FALSIFIED", "OVERSTATED")
ALLOWED_RULINGS = {"CRITICISM_SURVIVES_BULLETPROOF", "SOFTEN_CRITICISM"}


def main() -> int:
    ap = argparse.ArgumentParser(description="Gate public scientific criticisms on Blue/Red arbiter rulings & traceability.")
    ap.add_argument("--scoreboard", required=True, help="Path to scoreboard JSON (list of dicts or dict of dicts).")
    ap.add_argument("--conjectures-dir", required=True, help="Directory containing per-item folders (e.g. conjecture_<id>/).")
    ap.add_argument("--dir-prefix", default="conjecture_", help="Folder prefix inside --conjectures-dir.")
    ap.add_argument("--public-files", nargs="*", default=[], help="Extra public files to scan for --ban-terms.")
    ap.add_argument("--ban-terms", default="", help="Comma-separated case-insensitive terms forbidden in public outputs.")
    ap.add_argument("--allow-partial", action="store_true", help="Allow PARTIAL traceability (still blocks PROSE_ONLY).")
    args = ap.parse_args()

    raw = json.loads(pathlib.Path(args.scoreboard).read_text(encoding="utf-8"))
    rows = raw if isinstance(raw, list) else list(raw.values())
    croot = pathlib.Path(args.conjectures_dir)
    failures: list[str] = []

    for r in rows:
        cid = str(r.get("id", "?"))
        verdict = str(r.get("verdict", "")).upper()
        trace = str(r.get("evidence_traceability") or r.get("traceability") or "").upper()

        if trace == "PROSE_ONLY" or (not args.allow_partial and trace not in ("TRACED", "")):
            if trace == "PROSE_ONLY":
                failures.append(f"#{cid}: PROSE_ONLY traceability — decisive numbers must be saved under results/")

        if any(verdict.startswith(pref) for pref in CRITICISM_PREFIXES):
            ruling_path = croot / f"{args.dir_prefix}{cid}" / "results" / "blue_red_team" / "arbiter_ruling.json"
            if not ruling_path.exists():
                failures.append(f"#{cid} ({verdict}): missing Blue/Red Team ruling at {ruling_path}")
                continue
            try:
                arb = json.loads(ruling_path.read_text(encoding="utf-8"))
            except Exception as exc:
                failures.append(f"#{cid}: invalid arbiter_ruling.json ({exc})")
                continue
            ruling = str(arb.get("ruling", "")).upper()
            if ruling not in ALLOWED_RULINGS:
                failures.append(f"#{cid} ({verdict}): Blue/Red ruling is {ruling!r} (must update verdict or withdraw)")

    ban_terms = [t.strip().lower() for t in args.ban_terms.split(",") if t.strip()]
    if ban_terms:
        scan_paths = [pathlib.Path(args.scoreboard)] + [pathlib.Path(p) for p in args.public_files]
        for sp in scan_paths:
            if not sp.exists():
                continue
            txt = sp.read_text(encoding="utf-8", errors="ignore").lower()
            for term in ban_terms:
                if term in txt:
                    failures.append(f"BANNED_TERM {term!r} found in {sp}")

    if failures:
        sys.stderr.write("CRITICISM_TRACE_GATE: FAIL\n")
        for f in failures:
            sys.stderr.write(f"  - {f}\n")
        return 2
    print(f"CRITICISM_TRACE_GATE: PASS ({len(rows)} entries verified)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
