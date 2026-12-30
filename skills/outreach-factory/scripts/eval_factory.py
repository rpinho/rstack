#!/usr/bin/env python3
"""Ground-truth Precision/Recall evaluator for `outreach-factory`."""

from __future__ import annotations

import argparse
import json
import re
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


def detect_outreach_defect(item: Dict) -> Tuple[bool, List[str]]:
    """Deterministic outreach & media QC gate using editorial_review_gate rules."""
    defects: List[str] = []
    text = str(item.get("post1_text", ""))

    if "\u2014" in text:
        defects.append("em_dash_detected")

    for pat in erg.BANNED_META_OPENERS:
        if re.search(pat, text, flags=re.IGNORECASE):
            defects.append(f"banned_meta_opener:{pat}")

    for pat in getattr(erg, "BANNED_POST1_JARGON", ()):
        if re.search(pat, text, flags=re.IGNORECASE):
            defects.append(f"banned_post1_jargon:{pat}")

    if not item.get("has_nut_graf_so_what", True):
        defects.append("missing_nut_graf_so_what")
    if not item.get("has_charon_narration", True):
        defects.append("muted_video_missing_charon_narration")
    if item.get("broll_tag_mismatch"):
        defects.append("broll_burned_in_tag_mismatch")
    if item.get("uses_ai_broll"):
        defects.append("banned_ai_broll")

    png_ratio = float(item.get("png_to_jpg_ratio", 0.0))
    if png_ratio >= MAX_PNG_TO_JPG_RATIO:
        defects.append(f"png_exceeds_pal256_gate:{png_ratio:.2f}>={MAX_PNG_TO_JPG_RATIO}")

    age_h = item.get("reply_target_age_hours")
    if age_h is not None:
        if float(age_h) > MAX_REPLY_AGE_HOURS:
            defects.append(f"stale_reply_target:{age_h}h>{MAX_REPLY_AGE_HOURS}h")
        if not item.get("reply_is_root", True):
            defects.append("nested_reply_target_not_root")

    if item.get("tiktok_ai_tts") and not item.get("tiktok_is_aigc"):
        defects.append("tiktok_missing_is_aigc_true")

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
