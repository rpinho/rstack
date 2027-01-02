#!/usr/bin/env python3
"""Tier-2 deterministic gate enforcing the Zenodo-vs-GitHub/Dex publishing rule.

Policy:
- GitHub + Skydex / Earthdex / Pastdex: publish ALL verified studies (positive
  discoveries AND clean null / upper-limit notes).
- Zenodo DOI: mint ONLY for refereed positive discoveries and major multi-paper
  audits. Block routine null / upper-limit notes (exit 46) so Zenodo/ORCID stays
  high-signal and never resembles automated DOI spam.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

NULL_PATH_RE = re.compile(r"(?:^|[_/-])null(?:[_/-]|$)", re.I)
NULL_TEXT_RE = re.compile(
    r"\b(?:honest null|clean null|clean all-sky null|clean negative result|"
    r"verdict:\s*(?:honest |clean )?null|0 uncataloged (?:survivors|discoveries))\b",
    re.I,
)
MAJOR_AUDIT_RE = re.compile(
    r"\b(?:meta[- ]audit|rct audit|clinical trial audit|literature audit|"
    r"major audit|benchmark|leaderboard|\d{3,}\s+(?:papers|trials|rcts)\s+audited)\b",
    re.I,
)


def evaluate_study(
    *,
    path: Path | None = None,
    title: str = "",
    summary: str = "",
    target: str = "zenodo",
    major_audit: bool = False,
    allow_null_doi: bool = False,
) -> tuple[bool, str]:
    """Return (allowed, reason) for publishing to target ('zenodo'|'github'|'dex')."""
    tgt = target.strip().lower()
    if tgt in {"github", "skydex", "earthdex", "pastdex", "dex"}:
        return True, f"ALLOW ({tgt}): all verified discoveries and clean null notes belong on GitHub/Dex."

    if allow_null_doi or major_audit:
        return True, f"ALLOW ({tgt}): explicit major-audit or owner override."

    blob_parts = [title, summary]
    name_str = ""
    if path is not None:
        name_str = path.name
        if path.is_dir():
            for fname in ("README.md", "REPORT.md"):
                f = path / fname
                if f.exists():
                    blob_parts.append(f.read_text(encoding="utf-8", errors="replace")[:4000])
        elif path.is_file():
            blob_parts.append(path.read_text(encoding="utf-8", errors="replace")[:4000])

    blob = "\n".join(blob_parts)
    is_major = bool(MAJOR_AUDIT_RE.search(title) or MAJOR_AUDIT_RE.search(name_str))
    is_null = bool(NULL_PATH_RE.search(name_str) or NULL_TEXT_RE.search(blob))

    if is_null and not is_major:
        return (
            False,
            "ZENODO_NULL_BLOCKED: routine null / upper-limit study detected. "
            "Publish to GitHub + Skydex/Earthdex/Pastdex instead of minting a Zenodo DOI.",
        )
    return True, f"ALLOW ({tgt}): refereed positive discovery or major audit eligible for Zenodo DOI."


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Gate Zenodo DOI minting against routine null studies.")
    ap.add_argument("path", nargs="?", help="Study directory or README/REPORT file to inspect")
    ap.add_argument("--title", default="", help="Study title")
    ap.add_argument("--summary", default="", help="Study summary text")
    ap.add_argument("--target", default="zenodo", choices=["zenodo", "github", "skydex", "earthdex", "pastdex", "dex"])
    ap.add_argument("--major-audit", action="store_true", help="Mark as a major multi-paper audit")
    ap.add_argument("--allow-null-doi", action="store_true", help="Explicit owner override for a null DOI")
    args = ap.parse_args(argv)

    p = Path(args.path) if args.path else None
    allowed, reason = evaluate_study(
        path=p,
        title=args.title,
        summary=args.summary,
        target=args.target,
        major_audit=args.major_audit,
        allow_null_doi=args.allow_null_doi,
    )
    print(reason, file=sys.stdout if allowed else sys.stderr)
    return 0 if allowed else 46


if __name__ == "__main__":
    raise SystemExit(main())
