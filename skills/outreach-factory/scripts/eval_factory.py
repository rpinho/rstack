#!/usr/bin/env python3
"""Ground-truth Precision/Recall evaluator for `outreach-factory`.

Directly invokes the LIVE `tools/editorial_review_gate.py` (`deterministic_check`
and `_reviewer_passed`) on Post 1 + `script.md` voiceover text, plus strict
narration word-count & plain `Charon` TTS checks, `png_bytes / jpg_q85_bytes`
pal256 compression ratio math, `broll_clips` burned-in tag & AI-provenance
auditing, Wave-4 reply-guy age/depth/cadence checks, and TikTok `is_aigc` compliance.
"""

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
MIN_REPLY_GAP_MINUTES = 10.0
MAX_COLD_REPLIES_24H = 25
MIN_VO_WORDS = 20


def _check_editorial_review(ed_rev: object) -> List[str]:
    """Validate flat reviewer dict OR production nested {'reviewers': {...}} receipt."""
    if not isinstance(ed_rev, dict) or not ed_rev:
        return ["missing_or_invalid_editorial_review"]
    if "reviewers" in ed_rev:
        revs = ed_rev.get("reviewers")
        if not isinstance(revs, dict) or len(revs) < 2:
            return ["editorial_review_requires_at_least_2_reviewers"]
        out: List[str] = []
        for lab, entry in revs.items():
            inner = entry.get("review") if isinstance(entry, dict) and isinstance(entry.get("review"), dict) else entry
            ok, reasons = erg._reviewer_passed(inner)
            if not ok:
                out.append(f"editorial_rubric_fail:{lab}:{','.join(reasons)}")
        return out
    ok, reasons = erg._reviewer_passed(ed_rev)
    return [] if ok else [f"editorial_rubric_fail:{','.join(reasons)}"]


def detect_outreach_defect(item: Dict) -> Tuple[bool, List[str]]:
    """Deterministic outreach & media QC gate using live editorial_review_gate (fail-closed)."""
    if not isinstance(item, dict):
        return True, ["invalid_item_object"]
    defects: List[str] = []

    raw_reply_only = item.get("is_reply_only", False)
    is_reply_only = fc.parse_strict_bool(raw_reply_only)
    if is_reply_only is None:
        defects.append(f"invalid_is_reply_only_type:{raw_reply_only!r}")
        is_reply_only = False

    raw_post1 = item.get("post1_text")
    post1 = raw_post1 if isinstance(raw_post1, str) else ""
    if len(post1.strip()) < 10:
        defects.append("missing_or_empty_post1_text")

    raw_vo = item.get("vo_script_text", "")
    vo_text = raw_vo if isinstance(raw_vo, str) else ""

    # 1. LIVE editorial_review_gate.deterministic_check()
    defects.extend(erg.deterministic_check(post1, vo_text))

    # 2. LIVE editorial_review_gate._reviewer_passed() (required — missing is a defect)
    defects.extend(_check_editorial_review(item.get("editorial_review")))

    # 3. Narrated video & plain Charon TTS checks (for non-reply-only launches)
    if not is_reply_only:
        vo_words = re.findall(r"[A-Za-z0-9]{2,}", vo_text)
        if len(vo_words) < MIN_VO_WORDS:
            defects.append(f"muted_or_short_vo_script:{len(vo_words)}<{MIN_VO_WORDS}_words")
        tts_voice = item.get("tts_voice")
        if not isinstance(tts_voice, str) or tts_voice.strip() != "Charon":
            defects.append(f"non_charon_tts_voice:{tts_voice!r}")
        style_ov = item.get("tts_style_override")
        if style_ov is not None and (not isinstance(style_ov, str) or style_ov.strip()):
            defects.append("forbidden_charon_style_override")
        if fc.parse_strict_bool(item.get("tiktok_is_aigc")) is not True:
            defects.append("tiktok_missing_is_aigc_true")

    # 4. B-roll clip provenance & burned-in tag match check
    broll = item.get("broll_clips", [])
    if not isinstance(broll, list):
        defects.append("invalid_broll_clips_type")
    else:
        for clip in broll:
            if not isinstance(clip, dict):
                defects.append("malformed_broll_clip_entry")
                continue
            if not isinstance(clip.get("source"), str) or not clip["source"].strip():
                defects.append("missing_broll_clip_source")
            ai_flag = fc.parse_strict_bool(clip.get("is_ai_generated"))
            if ai_flag is not False:
                defects.append(f"banned_or_unverified_ai_broll:{clip.get('source')}")
            burned = str(clip.get("burned_in_tag", "") or "").strip().lower()
            expected = str(clip.get("expected_tag", "") or "").strip().lower()
            if burned and (not expected or burned != expected):
                defects.append(f"broll_tag_mismatch:{burned}!={expected or 'MISSING'}")

    # 5. Real pal256 PNG vs Q85 JPG byte-ratio gate (required if card present or non-reply launch)
    has_png_fields = ("png_bytes" in item) or ("jpg_q85_bytes" in item) or (not is_reply_only)
    if has_png_fields:
        png_b = fc.parse_strict_int(item.get("png_bytes"))
        jpg_b = fc.parse_strict_int(item.get("jpg_q85_bytes"))
        if png_b is None or jpg_b is None or png_b <= 0 or jpg_b <= 0:
            defects.append(f"invalid_png_or_jpg_byte_counts:png={item.get('png_bytes')!r},jpg={item.get('jpg_q85_bytes')!r}")
        else:
            ratio = png_b / jpg_b
            if ratio >= MAX_PNG_TO_JPG_RATIO:
                defects.append(f"png_exceeds_pal256_gate:{ratio:.2f}>={MAX_PNG_TO_JPG_RATIO}")

    # 6. Wave-4 reply-guy age, depth (checked independently!), and cadence gates
    depth = item.get("reply_parent_depth")
    if depth is not None:
        d_int = fc.parse_strict_int(depth)
        if d_int is None or d_int < 0:
            defects.append(f"invalid_reply_parent_depth:{depth!r}")
        elif d_int > 0:
            defects.append(f"nested_reply_target:depth={d_int}")

    age_raw = item.get("reply_target_age_hours")
    if is_reply_only or age_raw is not None:
        age_f = fc.parse_strict_float(age_raw)
        if age_f is None or age_f < 0.0:
            defects.append(f"missing_or_invalid_reply_target_age:{age_raw!r}")
        elif age_f > MAX_REPLY_AGE_HOURS:
            defects.append(f"stale_reply_target:{age_f}h>{MAX_REPLY_AGE_HOURS}h")

    if "reply_gap_minutes" in item and item["reply_gap_minutes"] is not None:
        gap_f = fc.parse_strict_float(item["reply_gap_minutes"])
        if gap_f is None or gap_f < MIN_REPLY_GAP_MINUTES:
            defects.append(f"reply_gap_too_short:{item['reply_gap_minutes']}<{MIN_REPLY_GAP_MINUTES}m")

    if "cold_replies_24h" in item and item["cold_replies_24h"] is not None:
        cnt = fc.parse_strict_int(item["cold_replies_24h"])
        if cnt is None or cnt < 0 or cnt > MAX_COLD_REPLIES_24H:
            defects.append(f"cold_reply_24h_cap_exceeded:{item['cold_replies_24h']}>{MAX_COLD_REPLIES_24H}")

    return (len(defects) > 0), (defects if defects else ["clean"])


def main() -> int:
    parser = argparse.ArgumentParser(description=f"Evaluate {FACTORY_ID} against gold_set.json or a single --item")
    parser.add_argument("--item", type=Path, help="Evaluate a single candidate JSON file (exit 0=clean, 1=defect)")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    if args.item is not None:
        item = json.loads(args.item.read_text(encoding="utf-8"))
        has_defect, reasons = detect_outreach_defect(item)
        out = {"factory_id": FACTORY_ID, "defect_detected": has_defect, "reasons": reasons}
        print(json.dumps(out, indent=2) if args.json else f"[{FACTORY_ID}] {'DEFECT' if has_defect else 'CLEAN'}: {reasons}")
        return 1 if has_defect else 0

    gold = fc.load_gold_set(GOLD_SET_PATH, expected_factory_id=FACTORY_ID)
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
        target_precision=gold.get("target_precision", 0.90),
        target_recall=gold.get("target_recall", 0.90),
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
