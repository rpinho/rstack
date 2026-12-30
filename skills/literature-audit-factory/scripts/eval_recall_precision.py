#!/usr/bin/env python3
"""Empirical Precision, Recall & F1 benchmark harness for screen_paper.py.

Supports two modes:
  1. --manifest <path.json> : Evaluate screen_paper.py against a labeled gold set
     of real published papers (Positives + Negatives), reporting paper-level AND
     detector-family Precision, Recall, F1, and every False Negative / False Positive.
  2. --self-test            : Built-in synthetic JATS XML benchmark (zero external
     files required) covering all 8 core detector families + clean controls.

Manifest JSON schema:
  [
    {
      "pmcid": "PMC1234567",
      "label": "positive" | "negative",
      "source_audit": "cancer",
      "xml_path": "/path/to/PMC1234567.xml",
      "expected_errors": ["impossible_ci: ..."]
    }
  ]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import screen_paper  # noqa: E402


DETECTOR_FAMILY = {
    "CI_OUTSIDE": "CI",
    "CI_INVERTED": "CI",
    "CI_NEGATIVE_RATIO": "CI",
    "STATCHECK_DECISION_ERROR": "STATCHECK",
    "IMPOSSIBLE_STAT": "STATCHECK",
    "TABLE_PCT_MISMATCH": "TABLE_ARITH",
    "PCT_GT_100": "TABLE_ARITH",
    "SEX_SUM_EXCEEDS_N": "TABLE_ARITH",
    "ARM_SUM_MISMATCH": "TABLE_ARITH",
    "TABLE_2X2_FLIP": "TABLE_FLIP",
    "INLINE_2X2_FLIP": "TABLE_FLIP",
    "TABLE_MEAN_SD_FLIP": "TABLE_FLIP",
    "TABLE_ANOVA_FLIP": "TABLE_FLIP",
    "DUPLICATED_COLUMN": "DUPLICATION",
    "DUPLICATED_ROW": "DUPLICATION",
    "GRIM_INCOMPATIBLE": "GRIM",
    "CARLISLE_BASELINE": "CARLISLE",
}


def infer_expected_family(expected_errors: list[str]) -> set[str]:
    fams = set()
    for err in expected_errors:
        tok = str(err).strip().upper()
        if tok in DETECTOR_FAMILY:
            fams.add(DETECTOR_FAMILY[tok])
    blob = " ".join(str(x) for x in expected_errors).lower()
    if re.search(r"\b(?:cis?|or_ci|impossible_ci|ci_outside|ci_inverted|ci_negative_ratio|hazard ratio|confidence interval)\b", blob):
        fams.add("CI")
    if re.search(r"\b(?:statcheck|statcheck_mismatch|statcheck_decision_error|impossible_stat|f-statistic|t-statistic|z_reported)\b", blob):
        fams.add("STATCHECK")
    if re.search(r"\b(?:table_sum|table_sum_impossibility|table_impossibility|table_pct_mismatch|percentage|subgroup|denominator|pct_gt_100|sex_sum|sex_sum_exceeds_n|sex_n_sum|sex_pct|arm_sum_mismatch)\b", blob):
        fams.add("TABLE_ARITH")
    if re.search(r"\b(?:anova|table_anova_flip|mean_sd|table_mean_sd_flip|2x2|table_2x2_flip|inline_2x2_flip)\b", blob):
        fams.add("TABLE_FLIP")
    if re.search(r"\bgrim(?:_incompatible)?\b", blob):
        fams.add("GRIM")
    if re.search(r"\bduplicat", blob):
        fams.add("DUPLICATION")
    if re.search(r"\bcarlisle(?:_baseline)?\b", blob):
        fams.add("CARLISLE")
    return fams


def run_manifest(manifest_path: Path, enable_carlisle: bool = False) -> dict:
    items = json.loads(manifest_path.read_text(encoding="utf-8"))
    tp = fp = fn = tn = 0
    strict_tp = 0
    strict_fn_list = []
    fns = []
    fps = []
    scan_errors = []
    by_audit: dict[str, Counter] = {}
    detector_hits: Counter = Counter()

    for item in items:
        label = item.get("label")
        if label not in ("positive", "negative"):
            raise ValueError(f"Invalid label {label!r} for {item.get('pmcid')}; expected 'positive' or 'negative'")
        res = screen_paper.scan_file(Path(item["xml_path"]), enable_carlisle=enable_carlisle)
        if res.get("error") or res.get("status") in ("ERROR", "UNSUPPORTED"):
            scan_errors.append({
                "pmcid": item.get("pmcid"),
                "label": label,
                "status": res.get("status", "ERROR"),
                "error": res.get("error", "unknown scan error"),
            })
            continue
        flagged = res["n_flags"] > 0
        fams_hit = {DETECTOR_FAMILY.get(d, d) for d in res["detectors"]}
        audit = item.get("source_audit", "unknown")
        by_audit.setdefault(audit, Counter())

        if label == "positive":
            exp_fams = set(item.get("expected_families") or infer_expected_family(item.get("expected_errors", [])))
            for d in res["detectors"]:
                detector_hits[d] += 1
            if flagged:
                tp += 1
                by_audit[audit]["tp"] += 1
                if exp_fams and exp_fams.issubset(fams_hit):
                    strict_tp += 1
                else:
                    strict_fn_list.append({
                        "pmcid": item["pmcid"],
                        "source_audit": audit,
                        "expected_families": sorted(exp_fams),
                        "got_detectors": res["detectors"],
                        "expected_errors": item.get("expected_errors", []),
                    })
            else:
                fn += 1
                by_audit[audit]["fn"] += 1
                fns.append({
                    "pmcid": item["pmcid"],
                    "source_audit": audit,
                    "expected_families": sorted(exp_fams),
                    "expected_errors": item.get("expected_errors", []),
                })
        else:
            if flagged:
                fp += 1
                by_audit[audit]["fp"] += 1
                fps.append({
                    "pmcid": item["pmcid"],
                    "detectors": res["detectors"],
                    "flags": res["flags"][:3],
                })
            else:
                tn += 1
                by_audit[audit]["tn"] += 1

    n_pos = tp + fn
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / n_pos if n_pos else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    strict_rec = strict_tp / n_pos if n_pos else 0.0
    return {
        "n_total": len(items),
        "n_evaluated": tp + fp + fn + tn,
        "n_scan_errors": len(scan_errors),
        "n_positive": n_pos,
        "n_negative": fp + tn,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
        "strict_family_tp": strict_tp,
        "strict_family_recall": round(strict_rec, 4),
        "by_audit": {k: dict(v) for k, v in by_audit.items()},
        "detector_hits_on_positives": dict(detector_hits),
        "scan_errors": scan_errors,
        "false_positives": fps,
        "false_negatives": fns,
        "strict_family_mismatches": strict_fn_list,
    }


def run_self_test() -> dict:
    """Built-in synthetic JATS XML benchmark (10 positive cases covering all 8 non-Carlisle detector categories + 4 clean controls)."""
    cases = [
        (
            "SYN_CI_OUTSIDE", "positive", "CI_OUTSIDE",
            "<article xmlns=\"urn:jats\"><body><p>Treatment reduced mortality (HR 0.45, 95% confidence interval 0.67 to 1.12, p = 0.03).</p></body></article>",
        ),
        (
            "SYN_CI_INVERTED", "positive", "CI_INVERTED",
            "<article><body><p>Event risk was lower (OR 0.62, 95% CI 1.91 to 1.04).</p></body></article>",
        ),
        (
            "SYN_STATCHECK", "positive", "STATCHECK_DECISION_ERROR",
            "<article><body><p>The interaction was significant, F(1, 74) = 0.22, p = 0.002.</p></body></article>",
        ),
        (
            "SYN_PCT_GT_100", "positive", "PCT_GT_100",
            "<article><body><table-wrap><label>Table 1</label><caption><p>Safety (%)</p></caption><table><thead><tr><th>Event</th><th>Drug (n=50)</th><th>Placebo (n=50)</th></tr></thead><tbody><tr><td>Headache</td><td>10 (20.0%)</td><td>12 (24.0%)</td></tr><tr><td>Rash</td><td>38 (280%)</td><td>5 (10.0%)</td></tr></tbody></table></table-wrap></body></article>",
        ),
        (
            "SYN_SEX_SUM", "positive", "SEX_SUM_EXCEEDS_N",
            "<article><body><table-wrap><label>Table 1</label><caption><p>Baseline (%)</p></caption><table><thead><tr><th>Var</th><th>Arm A (n=25)</th><th>Arm B (n=25)</th></tr></thead><tbody><tr><td>Male</td><td>17 (65.4%)</td><td>12 (48.0%)</td></tr><tr><td>Female</td><td>9 (34.6%)</td><td>13 (52.0%)</td></tr></tbody></table></table-wrap></body></article>",
        ),
        (
            "SYN_2X2_FLIP", "positive", "TABLE_2X2_FLIP",
            "<article><body><table-wrap><label>Table 2</label><caption><p>Outcomes (%)</p></caption><table><thead><tr><th>Outcome</th><th>Arm A (n=50)</th><th>Arm B (n=50)</th><th>P value</th></tr></thead><tbody><tr><td>Response</td><td>25 (50.0%)</td><td>24 (48.0%)</td><td>0.008</td></tr></tbody></table></table-wrap></body></article>",
        ),
        (
            "SYN_MEAN_SD_FLIP", "positive", "TABLE_MEAN_SD_FLIP",
            "<article><body><table-wrap><label>Table 2</label><caption><p>Scores (mean ± SD)</p></caption><table><thead><tr><th>Metric</th><th>Arm A (n=65)</th><th>Arm B (n=65)</th><th>P</th></tr></thead><tbody><tr><td>Pain</td><td>13.15 ± 2.35</td><td>16.08 ± 2.82</td><td>0.304</td></tr></tbody></table></table-wrap></body></article>",
        ),
        (
            "SYN_ANOVA_FLIP", "positive", "TABLE_ANOVA_FLIP",
            "<article><body><table-wrap><label>Table 3</label><caption><p>3-arm scores (mean ± SD)</p></caption><table><thead><tr><th>Metric</th><th>A (n=30)</th><th>B (n=30)</th><th>C (n=30)</th><th>P</th></tr></thead><tbody><tr><td>Score</td><td>10.1 ± 2.5</td><td>10.3 ± 2.4</td><td>10.2 ± 2.6</td><td>0.003</td></tr></tbody></table></table-wrap></body></article>",
        ),
        (
            "SYN_DUP_COL", "positive", "DUPLICATED_COLUMN",
            "<article><body><table-wrap><label>Table 4</label><caption><p>Results</p></caption><table><thead><tr><th>Var</th><th>Arm A</th><th>Arm B</th></tr></thead><tbody><tr><td>M1</td><td>12.4 ± 1.1</td><td>12.4 ± 1.1</td></tr><tr><td>M2</td><td>8.3 ± 0.9</td><td>8.3 ± 0.9</td></tr><tr><td>M3</td><td>5.7 ± 0.6</td><td>5.7 ± 0.6</td></tr></tbody></table></table-wrap></body></article>",
        ),
        (
            "SYN_GRIM", "positive", "GRIM_INCOMPATIBLE",
            "<article><body><table-wrap><label>Table 1</label><caption><p>Baseline (mean ± SD)</p></caption><table><thead><tr><th>Scale</th><th>Drug (n=27)</th><th>Control (n=26)</th></tr></thead><tbody><tr><td>MMSE score</td><td>25.003 ± 1.697</td><td>25.38 ± 1.69</td></tr></tbody></table></table-wrap></body></article>",
        ),
        (
            "SYN_CLEAN_1", "negative", None,
            "<article><body><p>Treatment reduced mortality (HR 0.72, 95% CI 0.58 to 0.89, p = 0.002). ANOVA showed F(1, 74) = 10.22, p = 0.002.</p></body></article>",
        ),
        (
            "SYN_CLEAN_2", "negative", None,
            "<article><body><table-wrap><label>Table 1</label><caption><p>Baseline (%)</p></caption><table><thead><tr><th>Var</th><th>Arm A (n=50)</th><th>Arm B (n=50)</th><th>P</th></tr></thead><tbody><tr><td>Male</td><td>26 (52.0%)</td><td>24 (48.0%)</td><td>0.689</td></tr><tr><td>Female</td><td>24 (48.0%)</td><td>26 (52.0%)</td><td>0.689</td></tr></tbody></table></table-wrap></body></article>",
        ),
        (
            "SYN_CLEAN_SEM_GUARD", "negative", None,
            "<article><body><table-wrap><label>Table 2</label><caption><p>3-arm scores (mean ± SEM)</p></caption><table><thead><tr><th>Metric</th><th>A (n=100)</th><th>B (n=100)</th><th>C (n=100)</th><th>P</th></tr></thead><tbody><tr><td>Score</td><td>10 ± 1</td><td>11 ± 1</td><td>12 ± 1</td><td>0.37</td></tr></tbody></table></table-wrap></body></article>",
        ),
        (
            "SYN_CLEAN_SCINOT", "negative", None,
            "<article><body><p>Rates were 1/50 vs 40/50, p = 0.2e-16; and t(20) = 8.00, p = 0.25 × 10−6.</p></body></article>",
        ),
    ]
    tp = fp = fn = tn = 0
    details = []
    for cid, label, expected_det, xml_str in cases:
        root = ET.fromstring(xml_str.encode("utf-8"))
        flags = screen_paper.scan_xml(root, cid)
        dets = sorted({f["detector"] for f in flags})
        if label == "positive":
            hit = expected_det in dets
            tp += int(hit)
            fn += int(not hit)
            details.append({"id": cid, "expected": expected_det, "got": dets, "pass": hit})
        else:
            clean = len(dets) == 0
            tn += int(clean)
            fp += int(not clean)
            details.append({"id": cid, "expected": "CLEAN", "got": dets, "pass": clean})
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    return {"mode": "self_test", "tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": prec, "recall": rec, "f1": round(f1, 4), "details": details}


def main() -> int:
    ap = argparse.ArgumentParser(description="Evaluate screen_paper.py Precision, Recall, and F1.")
    ap.add_argument("--manifest", help="Path to labeled gold-set manifest JSON")
    ap.add_argument("--self-test", action="store_true", help="Run built-in synthetic XML self-test")
    ap.add_argument("--carlisle", action="store_true", help="Enable Carlisle-Stouffer baseline check")
    ap.add_argument("--json", action="store_true", help="Emit full JSON output")
    args = ap.parse_args()

    if args.self_test:
        out = run_self_test()
    elif args.manifest:
        out = run_manifest(Path(args.manifest), enable_carlisle=args.carlisle)
    else:
        ap.error("Provide --manifest <path> or --self-test")

    if args.json:
        print(json.dumps(out, indent=2))
    else:
        print(f"TP={out['tp']} FP={out['fp']} FN={out['fn']} TN={out['tn']}")
        print(f"Precision={out['precision']*100:.1f}%  Recall={out['recall']*100:.1f}%  F1={out.get('f1', 0)*100:.1f}%")
        if "strict_family_recall" in out:
            print(f"Strict Family-Matched Recall={out['strict_family_recall']*100:.1f}% ({out['strict_family_tp']}/{out['n_positive']})")
        if out.get("scan_errors"):
            print(f"\nScan Errors ({len(out['scan_errors'])}):")
            for x in out["scan_errors"]:
                print(f"  {x['pmcid']} [{x['status']}]: {x['error']}")
        if out.get("false_positives"):
            print(f"\nFalse Positives ({len(out['false_positives'])}):")
            for x in out["false_positives"]:
                print(f"  {x['pmcid']}: {x['detectors']}")
        if out.get("false_negatives"):
            print(f"\nFalse Negatives ({len(out['false_negatives'])}):")
            for x in out["false_negatives"]:
                desc = (x.get("expected_errors") or ["(no description)"])[0][:95]
                print(f"  {x['pmcid']} [{x['source_audit']}] exp={x['expected_families']}: {desc}")
        if out.get("strict_family_mismatches"):
            print(f"\nStrict Family Mismatches ({len(out['strict_family_mismatches'])}):")
            for x in out["strict_family_mismatches"]:
                desc = (x.get("expected_errors") or ["(no description)"])[0][:85]
                print(f"  {x['pmcid']} [{x['source_audit']}] exp={x['expected_families']} got={x['got_detectors']}: {desc}")
    if args.self_test and (out["fn"] > 0 or out["fp"] > 0):
        return 1
    if args.manifest and (out.get("n_scan_errors", 0) > 0 or out.get("n_evaluated", 0) == 0):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
