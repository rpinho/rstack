#!/usr/bin/env python3
"""Ground-truth Precision/Recall evaluator for `outreach-factory`.

Directly invokes the LIVE `tools/editorial_review_gate.py` (`deterministic_check`
and `_reviewer_passed`) on Post 1 + `script.md` voiceover text, plus real
narration word-count & plain `Charon` TTS checks, `png_bytes / jpg_q85_bytes`
pal256 compression ratio math, `broll_clips` burned-in tag & AI-provenance
auditing, Wave-4 reply-guy age/depth checks, and TikTok `is_aigc` compliance.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import editorial_review_gate as erg  # noqa: E402
import factory_core as fc  # noqa: E402

FACTORY_ID = "outreach-factory"
GOLD_SET_PATH = Path(__file__).resolve().parents[1] / "gold_set.json"

MAX_PNG_TO_JPG_RATIO = 0.50
MAX_REPLY_AGE_HOURS = 36.0
MIN_VO_WORDS = 20


def detect_outreach_defect(item: Dict) -> Tuple[bool, List[str]]:
    """Deterministic outreach & media QC gate using live editorial_review_gate."""
    defects: List[str] = []
    post1 = str(item.get("post1_text", ""))
    vo_text = str(item.get("vo_script_text", ""))
    is_reply_only = bool(item.get("is_reply_only", False))

    # 1. LIVE editorial_review_gate.deterministic_check()
    defects.extend(erg.deterministic_check(post1, vo_text))

    # 2. LIVE editorial_review_gate._reviewer_passed()
    ed_rev = item.get("editorial_review")
    if isinstance(ed_rev, dict):
        ok, reasons = erg._reviewer_passed(ed_rev)
        if not ok:
            defects.append(f"editorial_rubric_fail:{','.join(reasons)}")

    # 3. Narrated video & plain Charon TTS checks (for non-reply-only launches)
    if not is_reply_only:
        vo_words = len(vo_text.split())
        if vo_words < MIN_VO_WORDS:
            defects.append(f"muted_or_short_vo_script:{vo_words}<{MIN_VO_WORDS}_words")
        tts_voice = str(item.get("tts_voice", "")).strip()
        if tts_voice != "Charon":
            defects.append(f"non_charon_tts_voice:{tts_voice}")
        if str(item.get("tts_style_override", "")).strip():
            defects.append("forbidden_charon_style_override")
        if not item.get("tiktok_is_aigc", False):
            defects.append("tiktok_missing_is_aigc_true")

    # 4. B-roll clip provenance & burned-in tag match check
    for clip in item.get("broll_clips") or []:
        if clip.get("is_ai_generated"):
            defects.append(f"banned_ai_broll:{clip.get('source')}")
        burned = str(clip.get("burned_in_tag", "")).strip().lower()
        expected = str(clip.get("expected_tag", "")).strip().lower()
        if burned and expected and burned != expected:
            defects.append(f"broll_tag_mismatch:{burned}!={expected}")

    # 5. Real pal256 PNG vs Q85 JPG byte-ratio gate
    png_b = int(item.get("png_bytes", 0))
    jpg_b = int(item.get("jpg_q85_bytes", 0))
    if jpg_b > 0:
        ratio = png_b / jpg_b
        if ratio >= MAX_PNG_TO_JPG_RATIO:
            defects.append(f"png_exceeds_pal256_gate:{ratio:.2f}>={MAX_PNG_TO_JPG_RATIO}")

    # 6. Wave-4 reply-guy age & root-post depth gate
    age_h = item.get("reply_target_age_hours")
    if age_h is not None:
        if float(age_h) > MAX_REPLY_AGE_HOURS:
            defects.append(f"stale_reply_target:{age_h}h>{MAX_REPLY_AGE_HOURS}h")
        if int(item.get("reply_parent_depth", 0)) > 0:
            defects.append(f"nested_reply_target:depth={item.get('reply_parent_depth')}")

    return (len(defects) > 0), (defects if defects else ["clean"])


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
        flag, reasons = detect_outreach_defect(item)
        diagnostics[item["id"]] = reasons
        if flag:
            predicted.append(item["id"])

    res = fc.eval_precision_recall(
        [x["id"] for x in pos_items],
        [x["id"] for x in neg_items],
        predicted,
        target_precision=float(gold.get("target_precision", 0.90)),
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
