#!/usr/bin/env python3
"""Baby-Out-With-The-Bathwater Reviewer Guard (0-LLM Deterministic Enforcement).

Prevents adversarial model reviewers from killing the owner's core story, thesis,
KPIs, or naming when fixing statistical/methodological bugs.

Enforces an immutable STORY_CONTRACT schema:
  - owner_thesis: 1-sentence core story locked by the owner
  - required_terms: owner-locked KPIs / framing concepts / names (case-insensitive)
  - banned_substitutes: proxy/nerf substitutions forbidden without owner sign-off
  - forbid_hedge_soup_opener: default True; blocks classic hedge-soup Sentence 1 openers

Also provides `classify_review_item(...)` to separate auto-applicable `FIX_EVIDENCE`
items (numerator/denominator, CI, attribution, caveat) from hard-blocked
`STORY_MUTATION` items unless `--owner-override` is explicitly passed.

Pure Python 3.10+ standard library only (zero external dependencies).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_HEDGE_SOUP_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "it depends on what you check",
        re.compile(r"\bit\s+depends\s+on\s+what\s+you\s+check\b", re.IGNORECASE),
    ),
    (
        "different audits measure different things",
        re.compile(r"\bdifferent\s+audits\s+measure\s+different\s+things\b", re.IGNORECASE),
    ),
    (
        "no single number can answer",
        re.compile(r"\bno\s+single\s+number\s+can\s+answer\b", re.IGNORECASE),
    ),
    (
        "it is complicated",
        re.compile(r"\bit(?:\s+is|'s)\s+complicated\b", re.IGNORECASE),
    ),
    (
        "the answer is nuanced",
        re.compile(r"\bthe\s+answer\s+is\s+nuanced\b", re.IGNORECASE),
    ),
)

EVIDENCE_FIX_RE = re.compile(
    r"\b(?:numerator|denominator|confidence\s+interval|95%\s*ci|\bci\b|attribution|"
    r"caveat|limitation|sample\s+size|n\s*=|citation|footnote|rounding|typo|"
    r"arithmetic|scope|denominator|methodolog\w*|recompute|erratum|date|source\s+table)\b",
    re.IGNORECASE,
)

DROP_OR_RENAME_VERB_RE = re.compile(
    r"\b(?:drop|remove|delete|replace|rename|sanitize|soften|swap\s+out|avoid\s+using|tone\s+down)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class StoryContract:
    """Immutable owner-locked story contract."""

    owner_thesis: str
    required_terms: tuple[str, ...] = ()
    banned_substitutes: tuple[str, ...] = ()
    forbid_hedge_soup_opener: bool = True

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "StoryContract":
        if not isinstance(raw, dict):
            raise ValueError("STORY_CONTRACT must be a JSON object / dict")
        thesis = str(raw.get("owner_thesis") or "").strip()
        req_raw = raw.get("required_terms") or []
        ban_raw = raw.get("banned_substitutes") or []
        if not isinstance(req_raw, list) or not isinstance(ban_raw, list):
            raise ValueError("'required_terms' and 'banned_substitutes' must be lists")
        required = tuple(str(x).strip() for x in req_raw if str(x).strip())
        banned = tuple(str(x).strip() for x in ban_raw if str(x).strip())
        forbid_hedge = bool(raw.get("forbid_hedge_soup_opener", True))
        return cls(
            owner_thesis=thesis,
            required_terms=required,
            banned_substitutes=banned,
            forbid_hedge_soup_opener=forbid_hedge,
        )

    @classmethod
    def from_file(cls, path: Path | str) -> "StoryContract":
        p = Path(path)
        data = json.loads(p.read_text(encoding="utf-8"))
        return cls.from_dict(data)

    def to_dict(self) -> dict[str, Any]:
        return {
            "owner_thesis": self.owner_thesis,
            "required_terms": list(self.required_terms),
            "banned_substitutes": list(self.banned_substitutes),
            "forbid_hedge_soup_opener": self.forbid_hedge_soup_opener,
        }


def _coerce_contract(contract: StoryContract | dict[str, Any]) -> StoryContract:
    if isinstance(contract, StoryContract):
        return contract
    return StoryContract.from_dict(contract)


def _term_pattern(term: str) -> re.Pattern[str]:
    escaped = re.escape(term.strip())
    prefix = r"(?<!\w)" if term and (term[0].isalnum() or term[0] == "_") else ""
    suffix = r"(?!\w)" if term and (term[-1].isalnum() or term[-1] == "_") else ""
    return re.compile(f"{prefix}{escaped}{suffix}", re.IGNORECASE)


def extract_first_sentence(text: str) -> str:
    """Extract the first prose sentence from plain text or markdown."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return ""
    # Skip leading markdown headings if followed by body text
    idx = 0
    while idx < len(lines) - 1 and lines[idx].startswith("#"):
        idx += 1
    first_block = lines[idx].lstrip("#>*- ").strip()
    parts = re.split(r"(?<=[.!?])\s+", first_block, maxsplit=1)
    return parts[0].strip() if parts else first_block


def check_text(
    text: str,
    contract: StoryContract | dict[str, Any],
    *,
    owner_override: bool = False,
) -> dict[str, Any]:
    """Deterministically verify that `text` preserves the owner's STORY_CONTRACT."""
    c = _coerce_contract(contract)
    violations: list[dict[str, str]] = []

    for term in c.required_terms:
        if not _term_pattern(term).search(text):
            violations.append(
                {
                    "code": "DROPPED_OWNER_KPI",
                    "term": term,
                    "message": f"DROPPED_OWNER_KPI: required owner term '{term}' is missing from draft",
                }
            )

    for banned in c.banned_substitutes:
        if _term_pattern(banned).search(text):
            violations.append(
                {
                    "code": "BANNED_SUBSTITUTE",
                    "term": banned,
                    "message": f"BANNED_SUBSTITUTE: forbidden proxy/nerf term '{banned}' found in draft",
                }
            )

    sentence_1 = extract_first_sentence(text)
    if c.forbid_hedge_soup_opener and sentence_1:
        for label, pat in DEFAULT_HEDGE_SOUP_PATTERNS:
            if pat.search(sentence_1):
                violations.append(
                    {
                        "code": "HEDGE_SOUP_OPENER",
                        "term": label,
                        "message": f"HEDGE_SOUP_OPENER: Sentence 1 uses story-killing hedge opener '{label}'",
                    }
                )
                break

    passed = (len(violations) == 0) or bool(owner_override)
    return {
        "ok": passed,
        "passed": passed,
        "owner_override": bool(owner_override),
        "overridden": bool(owner_override and len(violations) > 0),
        "owner_thesis": c.owner_thesis,
        "sentence_1": sentence_1,
        "violation_codes": [v["code"] for v in violations],
        "violations": violations,
    }


def classify_review_item(
    review_item: str | dict[str, Any],
    contract: StoryContract | dict[str, Any],
    *,
    revised_text: str | None = None,
    owner_override: bool = False,
) -> dict[str, Any]:
    """Classify a reviewer action as FIX_EVIDENCE vs STORY_MUTATION.

    - FIX_EVIDENCE: numerator/denominator, CI, attribution, caveat -> auto_applicable=True, blocked=False
    - STORY_MUTATION: drops required terms, inserts banned substitutes, or introduces
      a hedge-soup opener -> HARD BLOCKED unless owner_override=True.
    """
    c = _coerce_contract(contract)
    if isinstance(review_item, dict):
        comment = str(
            review_item.get("comment")
            or review_item.get("description")
            or review_item.get("suggestion")
            or ""
        ).strip()
        candidate_text = revised_text if revised_text is not None else review_item.get("revised_text")
    else:
        comment = str(review_item or "").strip()
        candidate_text = revised_text

    reasons: list[str] = []
    violations: list[dict[str, str]] = []

    # 1. If a revised draft is provided, run full contract check on it.
    if isinstance(candidate_text, str) and candidate_text.strip():
        chk = check_text(candidate_text, c, owner_override=False)
        if not chk["ok"]:
            violations.extend(chk["violations"])
            reasons.extend(v["message"] for v in chk["violations"])

    # 2. Inspect the review comment itself for explicit story-mutation instructions.
    if comment:
        for banned in c.banned_substitutes:
            if _term_pattern(banned).search(comment):
                msg = f"BANNED_SUBSTITUTE: reviewer suggests forbidden substitute '{banned}'"
                if msg not in reasons:
                    reasons.append(msg)
                    violations.append({"code": "BANNED_SUBSTITUTE", "term": banned, "message": msg})

        if DROP_OR_RENAME_VERB_RE.search(comment):
            for term in c.required_terms:
                if _term_pattern(term).search(comment):
                    msg = f"DROPPED_OWNER_KPI: reviewer proposes dropping or renaming '{term}'"
                    if msg not in reasons:
                        reasons.append(msg)
                        violations.append({"code": "DROPPED_OWNER_KPI", "term": term, "message": msg})

        if c.forbid_hedge_soup_opener:
            for label, pat in DEFAULT_HEDGE_SOUP_PATTERNS:
                if pat.search(comment):
                    msg = f"HEDGE_SOUP_OPENER: reviewer suggests hedge-soup opener '{label}'"
                    if msg not in reasons:
                        reasons.append(msg)
                        violations.append({"code": "HEDGE_SOUP_OPENER", "term": label, "message": msg})

    if violations:
        return {
            "classification": "STORY_MUTATION",
            "auto_applicable": False,
            "blocked": not bool(owner_override),
            "owner_override": bool(owner_override),
            "reasons": reasons,
            "violations": violations,
        }

    evidence_note = (
        "Evidence/methodology fix (auto-applicable)"
        if EVIDENCE_FIX_RE.search(comment)
        else "Preserves owner story contract (auto-applicable)"
    )
    return {
        "classification": "FIX_EVIDENCE",
        "auto_applicable": True,
        "blocked": False,
        "owner_override": bool(owner_override),
        "reasons": [evidence_note],
        "violations": [],
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Deterministic Story Preservation Gate (Baby-Out-With-The-Bathwater Reviewer Guard)",
    )
    parser.add_argument(
        "--contract",
        required=True,
        help="Path to STORY_CONTRACT JSON file",
    )
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--text-file", help="Path to draft text/markdown file")
    src.add_argument("--text", help="Inline draft text to check")
    parser.add_argument(
        "--owner-override",
        action="store_true",
        help="Explicit owner sign-off to override STORY_MUTATION blocks",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        contract = StoryContract.from_file(args.contract)
    except Exception as exc:
        err = {"ok": False, "error": f"INVALID_CONTRACT: {exc}"}
        print(json.dumps(err, indent=2) if args.as_json else f"FAIL: {err['error']}", file=sys.stderr)
        return 1

    try:
        if args.text_file:
            draft_text = Path(args.text_file).read_text(encoding="utf-8")
        else:
            draft_text = str(args.text or "")
    except Exception as exc:
        err = {"ok": False, "error": f"INVALID_TEXT_INPUT: {exc}"}
        print(json.dumps(err, indent=2) if args.as_json else f"FAIL: {err['error']}", file=sys.stderr)
        return 1

    result = check_text(draft_text, contract, owner_override=args.owner_override)

    if args.as_json:
        print(json.dumps(result, indent=2))
    else:
        if result["ok"]:
            if result["overridden"]:
                codes = ", ".join(result["violation_codes"])
                print(f"PASS (OWNER_OVERRIDE waived: {codes})")
            else:
                print("PASS: draft preserves owner STORY_CONTRACT")
        else:
            print("FAIL: STORY_CONTRACT violations detected:", file=sys.stderr)
            for v in result["violations"]:
                print(f"  - {v['message']}", file=sys.stderr)

    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
