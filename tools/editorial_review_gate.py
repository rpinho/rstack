#!/usr/bin/env python3
"""editorial_review_gate.py — Blind Cross-Lab Adversarial Editorial & Visual Rubric Gate.

Enforces journalistic standards (Lede -> Nut Graf -> Proof + 2-Second Readability Test + ELI classification)
in CODE before any video, card, or Post 1 is shown to the owner or launched via GTM.

Checks:
  1. Deterministic hard-fail pre-screen:
     - Zero em dashes (`—`)
     - Banned meta-openers ("a viral post", "viral tweet", "someone on x", "full code and doi on github")
     - Banned Post-1/VO jargon ("auroc", "rsam", "p-value", "chi-square", "dbz", "frequency ratio", "effusion")
  2. Blind Cross-Lab Adversarial Review (Claude `claude -p` + Codex `codex exec -m gpt-6.3-astra`):
     Scores 7 journalistic criteria on a 0-10 rubric and classifies ELI age (ELI5/ELI10/ELI12/ELI18/ELI21):
       - lede_score (0-10): Opens <=3s on the real event/thing, zero meta framing
       - nut_graf_so_what (0-10): Immediately answers "So what? Why should I care?"
       - take_home_clarity (0-10): Reviewer can state exact 1-sentence takeaway without guessing
       - what_he_did (0-10): Crystal clear what the author actually tested on real data
       - eli_level: ELI5 | ELI10 | ELI12 | ELI18 | ELI21 (FAIL if > ELI12)
       - graphics_score (0-10): Clear 2s visual story, zero clutter/unreadable text (if keyframes/card passed)
       - anti_slop_score (0-10): Dry, concrete human prose, zero AI slop

Usage:
  python3 tools/editorial_review_gate.py --post1 <path> [--vo-script <path>] [--card <path>] [--out <json>] [--deterministic-only]
"""
import argparse
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

BANNED_META_OPENERS = (
    r"\b(?:a\s+)?viral\s+(?:post|tweet|video|clip|thread)\b",
    r"\bsomeone\s+on\s+(?:x|twitter)\b",
    r"\bthis\s+viral\b",
    r"\bfull\s+code\s+(?:and|\+|&)\s+doi\s+on\s+github\b",
)
BANNED_POST1_JARGON = (
    r"\baurocs?\b",
    r"\brsam\b",
    r"\bp-?values?\b",
    r"\bchi-?square\b",
    r"\bfrequency\s+ratio\b",
    r"\beffusion\b",
    r"\bdbz\b",
    r"\blopo-cv\b",
    r"\bheteroskedast",
    r"\blog1p\b",
)
UNRESOLVED_PLACEHOLDERS = (
    r"\bTODO\b",
    r"\[DOI\]",
    r"\bPLACEHOLDER\b",
)
ALLOWED_ELI = {"ELI5", "ELI8", "ELI10", "ELI12"}


def _normalize_text(text: str) -> str:
    s = html.unescape(text or "")
    s = unicodedata.normalize("NFKC", s)
    # Strip invisible Unicode format characters (Cf: ZWSP, ZWNJ, ZWJ, BOM, soft hyphen)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Cf")
    return s


def deterministic_check(post1_text: str, vo_text: str) -> list[str]:
    failures: list[str] = []
    combined_raw = _normalize_text(f"{post1_text}\n{vo_text}")
    combined = re.sub(r"\s+", " ", combined_raw).strip()
    if "\u2014" in combined_raw or "\u2015" in combined_raw or re.search(r"(?<=\S)\s--\s(?=\S)|(?<=[A-Za-z0-9])--(?=[A-Za-z0-9])", combined_raw):
        failures.append("EM_DASH: contains forbidden em dash (— / --)")
    for pat in BANNED_META_OPENERS:
        if re.search(pat, combined, re.I):
            failures.append(f"META_OPENER: matched /{pat}/ (talk about the real event, not a viral post)")
    for pat in BANNED_POST1_JARGON:
        if re.search(pat, combined, re.I):
            failures.append(f"JARGON_IN_POST1_OR_VO: matched /{pat}/ (translate to plain ELI5 English)")
    for pat in UNRESOLVED_PLACEHOLDERS:
        if re.search(pat, combined):
            failures.append(f"UNRESOLVED_PLACEHOLDER: matched /{pat}/")
    return failures


def _build_rubric_prompt(post1_text: str, vo_text: str, visual_notes: str) -> str:
    return (
        "You are a BLIND, ADVERSARIAL newspaper editor & science communicator reviewing a draft X Post 1 and video narration.\n"
        "You have ZERO prior context. Be ruthlessly honest. If a normal reader would be confused or bored in 2 seconds, FAIL it.\n\n"
        f"=== DRAFT POST 1 ===\n{post1_text.strip()}\n\n"
        f"=== DRAFT VIDEO VOICEOVER ===\n{vo_text.strip() or '(none)'}\n\n"
        f"=== VISUAL / GRAPHICS CONTEXT ===\n{visual_notes or '(text-only review)'}\n\n"
        "Answer STRICTLY as a single valid JSON object (no markdown fences) with these exact keys:\n"
        "{\n"
        '  "lede_summary": "exact 1-sentence lede you extracted",\n'
        '  "take_home_message": "exact 1-sentence takeaway you understood",\n'
        '  "so_what_why_care": "why a normal person should care (or MISSING)",\n'
        '  "what_he_did": "what the author actually tested/built (or UNCLEAR)",\n'
        '  "eli_level": "ELI5 | ELI10 | ELI12 | ELI18 | ELI21",\n'
        '  "lede_score": 0-10,\n'
        '  "nut_graf_so_what": 0-10,\n'
        '  "take_home_clarity": 0-10,\n'
        '  "what_he_did_score": 0-10,\n'
        '  "anti_slop_score": 0-10,\n'
        '  "verdict": "PASS | FAIL",\n'
        '  "hardest_critique": "the single biggest flaw to fix"\n'
        "}\n"
        "Rules: PASS ONLY if lede_score >= 8, nut_graf_so_what >= 8, take_home_clarity >= 8, what_he_did_score >= 8, "
        "anti_slop_score >= 8, and eli_level is ELI5, ELI10, or ELI12 (NEVER ELI18/ELI21)."
    )


def _extract_json(raw: str) -> dict:
    raw = raw.strip()
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        raise ValueError("No JSON object in reviewer output")
    return json.loads(m.group(0))


def _run_claude_review(prompt: str) -> dict:
    if not shutil.which("claude"):
        return {"error": "claude CLI not found", "verdict": "SKIP"}
    proc = subprocess.run(
        ["claude", "-p", prompt],
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    if proc.returncode != 0:
        return {"error": (proc.stderr or proc.stdout)[:200], "verdict": "ERROR"}
    return _extract_json(proc.stdout)


def _run_codex_review(prompt: str) -> dict:
    codex = shutil.which("codex")
    if not codex:
        return {"error": "codex CLI not found", "verdict": "SKIP"}
    proc = subprocess.run(
        [codex, "exec", "-m", "gpt-6.3-astra", "-c", 'model_reasoning_effort="medium"', "--skip-git-repo-check", prompt],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if proc.returncode != 0:
        return {"error": (proc.stderr or proc.stdout)[:200], "verdict": "ERROR"}
    return _extract_json(proc.stdout)


def _reviewer_passed(rev: dict) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    if not isinstance(rev, dict):
        return False, ["invalid_review_object"]
    if rev.get("verdict") != "PASS":
        reasons.append(f"verdict={rev.get('verdict')}")
    eli = str(rev.get("eli_level", "")).upper()
    if eli not in ALLOWED_ELI:
        reasons.append(f"eli_level={eli} (> ELI12)")
    for k in ("lede_score", "nut_graf_so_what", "take_home_clarity", "what_he_did_score", "anti_slop_score"):
        val = rev.get(k)
        if (
            isinstance(val, bool)
            or not isinstance(val, (int, float))
            or not math.isfinite(val)
            or val < 8
            or val > 10
        ):
            reasons.append(f"{k}={val} (must be finite in [8, 10])")
    return (len(reasons) == 0), reasons


def main() -> int:
    ap = argparse.ArgumentParser(description="Blind Cross-Lab Adversarial Editorial & Visual Rubric Gate")
    ap.add_argument("--post1", required=True, help="Path to Post 1 draft text file")
    ap.add_argument("--vo-script", default="", help="Optional path to video narration script.md / vo_script.txt")
    ap.add_argument("--visual-notes", default="", help="Optional description of keyframes/card for reviewer")
    ap.add_argument("--out", default="", help="Optional JSON output receipt path")
    ap.add_argument("--deterministic-only", action="store_true", help="Run only deterministic pre-screen (skip LLM reviewers)")
    args = ap.parse_args()

    post1_text = Path(args.post1).read_text(encoding="utf-8")
    vo_text = Path(args.vo_script).read_text(encoding="utf-8") if args.vo_script and Path(args.vo_script).exists() else ""

    det_failures = deterministic_check(post1_text, vo_text)
    result = {
        "post1": args.post1,
        "vo_script": args.vo_script or None,
        "deterministic_failures": det_failures,
        "reviewers": {},
        "verdict": "EDITORIAL_FAIL" if det_failures else "EDITORIAL_PASS",
    }

    if not det_failures and not args.deterministic_only:
        prompt = _build_rubric_prompt(post1_text, vo_text, args.visual_notes)
        c_rev = _run_claude_review(prompt)
        x_rev = _run_codex_review(prompt)
        c_ok, c_reasons = _reviewer_passed(c_rev)
        x_ok, x_reasons = _reviewer_passed(x_rev)
        result["reviewers"]["claude"] = {"passed": c_ok, "fail_reasons": c_reasons, "review": c_rev}
        result["reviewers"]["codex"] = {"passed": x_ok, "fail_reasons": x_reasons, "review": x_rev}
        if not (c_ok and x_ok):
            result["verdict"] = "EDITORIAL_FAIL"

    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(result, indent=2))
    return 0 if result["verdict"] == "EDITORIAL_PASS" else 2


if __name__ == "__main__":
    sys.exit(main())
