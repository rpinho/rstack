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
import math
import re
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import screen_design  # noqa: E402
import screen_paper  # noqa: E402
import screen_papermill  # noqa: E402
import screen_supplements  # noqa: E402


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
    "SUPP_DIGIT_SWAP_BLOCK": "SUPP_DUPLICATION",
    "SUPP_EXACT_DUPLICATE_BLOCK": "SUPP_DUPLICATION",
    "SUPP_FIXED_OFFSET_BLOCK": "SUPP_DUPLICATION",
    "SUPP_SHUFFLED_OR_TRANSPOSED_BLOCK": "SUPP_DUPLICATION",
    "SUPP_PRNG_SEED_MATCH": "SUPP_PRNG",
    "OOXML_VOLATILE_FORMULA": "OOXML_FORENSICS",
    "OOXML_HIDDEN_SHEET": "OOXML_FORENSICS",
    "OOXML_STYLE_FRACTURE": "OOXML_FORENSICS",
    "OOXML_CALCCHAIN_ANOMALY": "OOXML_FORENSICS",
    "TORTURED_PHRASE": "PAPERMILL",
    "CITATION_RING_CLIQUE": "CITATION_MILL",
    "BURSTY_SELF_CITATION": "CITATION_MILL",
    "RECYCLED_REFERENCE_LIST": "CITATION_MILL",
    "OUTCOME_SWITCHING": "DESIGN_REPORTING",
    "SUBGROUP_SPIN": "DESIGN_REPORTING",
    "CONSORT_ATTRITION_IMBALANCE": "DESIGN_REPORTING",
    "UNADJUSTED_MULTIPLICITY": "DESIGN_REPORTING",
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
    if re.search(r"\b(?:outcome_switching|subgroup_spin|consort_attrition|attrition|multiplicity|design_reporting)\b", blob):
        fams.add("DESIGN_REPORTING")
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


def _write_minimal_xlsx(path: Path, sheets: list[tuple[str, list[list[str | float]]]]) -> None:
    """Write a minimal standards-compliant .xlsx workbook using pure stdlib zipfile."""
    ns_main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    ns_rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    ns_pkg = "http://schemas.openxmlformats.org/package/2006/relationships"

    wb_sheets = []
    rels = []
    sheet_xmls: dict[str, str] = {}

    for idx, (sname, rows) in enumerate(sheets, start=1):
        rid = f"rId{idx}"
        wb_sheets.append(f'<sheet name="{sname}" sheetId="{idx}" r:id="{rid}"/>')
        rels.append(
            f'<Relationship Id="{rid}" '
            f'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            f'Target="worksheets/sheet{idx}.xml"/>'
        )
        row_elems = []
        for r_i, row in enumerate(rows, start=1):
            c_elems = []
            for c_i, val in enumerate(row):
                ref = f"{screen_supplements.col_to_excel(c_i)}{r_i}"
                if isinstance(val, (int, float)):
                    c_elems.append(f'<c r="{ref}"><v>{val}</v></c>')
                else:
                    esc = (
                        str(val)
                        .replace("&", "&amp;")
                        .replace("<", "&lt;")
                        .replace(">", "&gt;")
                    )
                    c_elems.append(f'<c r="{ref}" t="inlineStr"><is><t>{esc}</t></is></c>')
            row_elems.append(f'<row r="{r_i}">{"".join(c_elems)}</row>')
        sheet_xmls[f"xl/worksheets/sheet{idx}.xml"] = (
            f'<?xml version="1.0" encoding="UTF-8"?>'
            f'<worksheet xmlns="{ns_main}"><sheetData>{"".join(row_elems)}</sheetData></worksheet>'
        )

    wb_xml = (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<workbook xmlns="{ns_main}" xmlns:r="{ns_rel}"><sheets>{"".join(wb_sheets)}</sheets></workbook>'
    )
    rels_xml = (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<Relationships xmlns="{ns_pkg}">{"".join(rels)}</Relationships>'
    )
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/workbook.xml", wb_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", rels_xml)
        for name, xml_body in sheet_xmls.items():
            zf.writestr(name, xml_body)


def _run_supplement_self_tests() -> list[tuple[str, str, str | None, list[str]]]:
    """Build synthetic .xlsx and .csv supplement test cases (4 positive + 2 clean controls)."""
    out: list[tuple[str, str, str | None, list[str]]] = []
    with tempfile.TemporaryDirectory(prefix="supp_selftest_") as td:
        tdir = Path(td)

        # 1. Positive: XLSX within-sheet duplicated block with digit substitution & transposition
        p1 = tdir / "digit_swap.xlsx"
        _write_minimal_xlsx(p1, [
            ("Figure2", [
                ["Assay", "Ctrl_1", "Ctrl_2", "Drug_1", "Drug_2"],
                ["M1", 3.6412, 8.1945, 3.4412, 8.1945],   # substitution 6->4
                ["M2", 5.2837, 4.7123, 5.2837, 4.7123],
                ["M3", 7.4192, 9.3841, 7.4192, 9.3841],
                ["M4", 2.9154, 6.4286, 2.9154, 6.4826],   # transposition 28->82
                ["M5", 4.8371, 3.1592, 4.8371, 3.1592],
                ["M6", 6.1248, 5.8473, 6.1248, 5.8473],
                ["M7", 8.5369, 2.6714, 8.5369, 2.6714],
                ["M8", 1.7429, 7.9235, 1.7429, 7.9235],
            ]),
        ])
        r1 = screen_paper.scan_file(p1)
        out.append(("SYN_SUPP_XLSX_DIGIT_SWAP", "positive", "SUPP_DIGIT_SWAP_BLOCK", r1["detectors"]))

        # 2. Positive: XLSX cross-sheet duplicated block with a single-digit swap
        p2 = tdir / "cross_sheet_swap.xlsx"
        _write_minimal_xlsx(p2, [
            ("ExpA", [
                ["Gene", "Rep1", "Rep2"],
                ["G1", 11.482, 22.731],
                ["G2", 19.346, 14.892],
                ["G3", 27.615, 31.428],
                ["G4", 15.924, 18.673],
                ["G5", 23.187, 29.514],
                ["G6", 12.653, 25.389],
            ]),
            ("ExpB", [
                ["Gene", "Rep1", "Rep2"],
                ["G1", 11.482, 22.731],
                ["G2", 19.346, 14.392],   # substitution 8->3
                ["G3", 27.615, 31.428],
                ["G4", 15.924, 18.673],
                ["G5", 23.187, 29.514],
                ["G6", 12.653, 25.389],
            ]),
        ])
        r2 = screen_paper.scan_file(p2)
        out.append(("SYN_SUPP_XLSX_CROSS_SHEET_SWAP", "positive", "SUPP_DIGIT_SWAP_BLOCK", r2["detectors"]))

        # 3. Positive: CSV exact copied block across distinct arms
        p3 = tdir / "exact_block.csv"
        p3.write_text(
            "Marker,Vehicle_A,Vehicle_B,Treated_A,Treated_B\n"
            "K1,4.182,7.913,4.182,7.913\n"
            "K2,9.347,2.658,9.347,2.658\n"
            "K3,6.521,8.149,6.521,8.149\n"
            "K4,3.874,5.426,3.874,5.426\n"
            "K5,8.295,1.763,8.295,1.763\n"
            "K6,2.469,9.581,2.469,9.581\n",
            encoding="utf-8",
        )
        r3 = screen_paper.scan_file(p3)
        out.append(("SYN_SUPP_CSV_EXACT_BLOCK", "positive", "SUPP_EXACT_DUPLICATE_BLOCK", r3["detectors"]))

        # 4. Positive: CSV fixed constant-offset column copy (ArmB = ArmA + 1.25)
        p4 = tdir / "fixed_offset.csv"
        p4.write_text(
            "Biomarker,ArmA,ArmB\n"
            "B1,12.418,13.668\n"
            "B2,8.732,9.982\n"
            "B3,15.904,17.154\n"
            "B4,6.285,7.535\n"
            "B5,19.147,20.397\n"
            "B6,11.629,12.879\n"
            "B7,7.493,8.743\n"
            "B8,14.816,16.066\n"
            "B9,9.351,10.601\n"
            "B10,17.264,18.514\n",
            encoding="utf-8",
        )
        r4 = screen_paper.scan_file(p4)
        out.append(("SYN_SUPP_CSV_FIXED_OFFSET", "positive", "SUPP_FIXED_OFFSET_BLOCK", r4["detectors"]))

        # 5. Clean negative: XLSX independent realistic measurements
        p5 = tdir / "clean_independent.xlsx"
        _write_minimal_xlsx(p5, [
            ("Results", [
                ["Assay", "Ctrl_1", "Ctrl_2", "Drug_1", "Drug_2"],
                ["M1", 3.6412, 8.1945, 4.9183, 6.2741],
                ["M2", 5.2837, 4.7123, 2.3914, 9.8452],
                ["M3", 7.4192, 9.3841, 8.6527, 3.1296],
                ["M4", 2.9154, 6.4286, 5.1478, 7.6384],
                ["M5", 4.8371, 3.1592, 9.4821, 1.9547],
                ["M6", 6.1248, 5.8473, 3.7295, 8.4163],
                ["M7", 8.5369, 2.6714, 6.8342, 4.5918],
                ["M8", 1.7429, 7.9235, 2.5169, 5.3827],
            ]),
        ])
        r5 = screen_paper.scan_file(p5)
        out.append(("SYN_SUPP_CLEAN_INDEPENDENT", "negative", None, r5["detectors"]))

        # 6. Clean negative: CSV repeated monotone dose/time grid + coarse integer counts
        p6 = tdir / "clean_monotone_grid.csv"
        p6.write_text(
            "Time_min,Dose_uM,PlateA_Time,PlateA_Dose,Count_A,Count_B\n"
            "10.0,0.125,10.0,0.125,1,1\n"
            "20.0,0.250,20.0,0.250,2,2\n"
            "30.0,0.500,30.0,0.500,3,3\n"
            "40.0,1.000,40.0,1.000,4,4\n"
            "50.0,2.000,50.0,2.000,5,5\n"
            "60.0,4.000,60.0,4.000,6,6\n"
            "70.0,8.000,70.0,8.000,7,7\n"
            "80.0,16.00,80.0,16.00,8,8\n",
            encoding="utf-8",
        )
        r6 = screen_paper.scan_file(p6)
        out.append(("SYN_SUPP_CLEAN_MONOTONE_GRID", "negative", None, r6["detectors"]))

        # 7. Positive: XLSX shuffled-row copied column (order-independent multiset fingerprint)
        p7 = tdir / "shuffled_col.xlsx"
        _write_minimal_xlsx(p7, [
            ("Plate1", [
                ["Assay", "Control", "Treated"],
                ["M1", 4.182, 8.295],
                ["M2", 9.347, 2.469],
                ["M3", 6.521, 9.347],
                ["M4", 3.874, 4.182],
                ["M5", 8.295, 7.614],
                ["M6", 2.469, 3.874],
                ["M7", 7.614, 6.521],
            ]),
        ])
        r7 = screen_paper.scan_file(p7)
        out.append(("SYN_SUPP_XLSX_SHUFFLED_COL", "positive", "SUPP_SHUFFLED_OR_TRANSPOSED_BLOCK", r7["detectors"]))

        # 8. Positive: XLSX transposed block (column in Sheet1 pasted as row in Sheet2)
        p8 = tdir / "transposed_block.xlsx"
        _write_minimal_xlsx(p8, [
            ("Orig", [
                ["Marker", "ArmA"],
                ["K1", 11.482],
                ["K2", 19.346],
                ["K3", 27.615],
                ["K4", 15.924],
                ["K5", 23.187],
                ["K6", 12.653],
                ["K7", 31.842],
            ]),
            ("Transposed", [
                ["Group", "V1", "V2", "V3", "V4", "V5", "V6", "V7"],
                ["ArmB", 11.482, 19.346, 27.615, 15.924, 23.187, 12.653, 31.842],
            ]),
        ])
        r8 = screen_paper.scan_file(p8)
        out.append(("SYN_SUPP_XLSX_TRANSPOSED", "positive", "SUPP_SHUFFLED_OR_TRANSPOSED_BLOCK", r8["detectors"]))

        # 9. Positive: Affine-transformed Python random.Random(42).gauss() column
        import random as _rnd

        rng42 = _rnd.Random(42)
        prng_vals_py = [round(3.7 * rng42.gauss(0.0, 1.0) + 52.4, 6) for _ in range(15)]
        p9 = tdir / "prng_py_gauss.csv"
        p9.write_text(
            "Sample,Biomarker\n" + "\n".join(f"S{i+1},{v}" for i, v in enumerate(prng_vals_py)) + "\n",
            encoding="utf-8",
        )
        r9 = screen_paper.scan_file(p9)
        out.append(("SYN_SUPP_PRNG_PY_GAUSS", "positive", "SUPP_PRNG_SEED_MATCH", r9["detectors"]))

        # 10. Positive: Affine-transformed NumPy PCG64(2026).normal() (or py random(2026) fallback)
        try:
            import numpy as _np_st

            raw_np = _np_st.random.default_rng(2026).normal(0.0, 1.0, 16).tolist()
        except ImportError:
            rng2026 = _rnd.Random(2026)
            raw_np = [rng2026.random() for _ in range(16)]
        prng_vals_np = [round(1.85 * x + 12.1, 6) for x in raw_np]
        p10 = tdir / "prng_np_pcg64.csv"
        p10.write_text(
            "Sample,Score\n" + "\n".join(f"P{i+1},{v}" for i, v in enumerate(prng_vals_np)) + "\n",
            encoding="utf-8",
        )
        r10 = screen_paper.scan_file(p10)
        out.append(("SYN_SUPP_PRNG_NP_PCG64", "positive", "SUPP_PRNG_SEED_MATCH", r10["detectors"]))

        # 11. Clean negative: Realistic non-PRNG numeric column (seed outside bank + nonlinear transform)
        rng_ext = _rnd.Random(987654321)
        clean_vals = [round(10.0 + 2.5 * math.sin(i * 0.7) + 0.4 * rng_ext.gauss(0.0, 1.0), 4) for i in range(18)]
        p11 = tdir / "prng_clean.csv"
        p11.write_text(
            "Sample,Biomarker\n" + "\n".join(f"C{i+1},{v}" for i, v in enumerate(clean_vals)) + "\n",
            encoding="utf-8",
        )
        r11 = screen_paper.scan_file(p11)
        out.append(("SYN_SUPP_PRNG_CLEAN", "negative", None, r11["detectors"]))

        # 12. Positive: OOXML live volatile/random formula in worksheet XML
        ns_m = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        ns_r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        ns_p = "http://schemas.openxmlformats.org/package/2006/relationships"
        p12 = tdir / "ooxml_volatile.xlsx"
        with zipfile.ZipFile(p12, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "xl/workbook.xml",
                f'<?xml version="1.0"?><workbook xmlns="{ns_m}" xmlns:r="{ns_r}">'
                f'<sheets><sheet name="Data" sheetId="1" r:id="rId1"/></sheets></workbook>',
            )
            zf.writestr(
                "xl/_rels/workbook.xml.rels",
                f'<?xml version="1.0"?><Relationships xmlns="{ns_p}">'
                f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
            )
            zf.writestr(
                "xl/worksheets/sheet1.xml",
                f'<?xml version="1.0"?><worksheet xmlns="{ns_m}"><sheetData>'
                f'<row r="1"><c r="A1" t="inlineStr"><is><t>Val</t></is></c></row>'
                f'<row r="2"><c r="A2"><f>NORM.INV(RAND(),10,2)</f><v>11.42</v></c></row>'
                f'<row r="3"><c r="A3"><f>RANDBETWEEN(1,100)</f><v>47</v></c></row>'
                f'</sheetData></worksheet>',
            )
        r12 = screen_paper.scan_file(p12)
        out.append(("SYN_OOXML_VOLATILE_FORMULA", "positive", "OOXML_VOLATILE_FORMULA", r12["detectors"]))

        # 13. Positive: OOXML veryHidden scratch sheet
        p13 = tdir / "ooxml_veryhidden.xlsx"
        with zipfile.ZipFile(p13, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "xl/workbook.xml",
                f'<?xml version="1.0"?><workbook xmlns="{ns_m}" xmlns:r="{ns_r}"><sheets>'
                f'<sheet name="Main" sheetId="1" r:id="rId1"/>'
                f'<sheet name="Scratch" sheetId="2" state="veryHidden" r:id="rId2"/>'
                f'</sheets></workbook>',
            )
            zf.writestr(
                "xl/_rels/workbook.xml.rels",
                f'<?xml version="1.0"?><Relationships xmlns="{ns_p}">'
                f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
                f'<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
                f'</Relationships>',
            )
            zf.writestr("xl/worksheets/sheet1.xml", f'<?xml version="1.0"?><worksheet xmlns="{ns_m}"><sheetData/></worksheet>')
            zf.writestr("xl/worksheets/sheet2.xml", f'<?xml version="1.0"?><worksheet xmlns="{ns_m}"><sheetData><row r="1"><c r="A1"><v>42.5</v></c></row></sheetData></worksheet>')
        r13 = screen_paper.scan_file(p13)
        out.append(("SYN_OOXML_VERY_HIDDEN_SHEET", "positive", "OOXML_HIDDEN_SHEET", r13["detectors"]))

        # 14. Positive: OOXML silent style fracture (2 outlier s="5" cells in 22-row numeric col)
        p14 = tdir / "ooxml_style_fracture.xlsx"
        rows_xml_14 = ['<row r="1"><c r="A1" t="inlineStr"><is><t>Patient</t></is></c><c r="B1" t="inlineStr"><is><t>Score</t></is></c></row>']
        for ri in range(2, 24):
            s_idx = "5" if ri in (9, 17) else "1"
            val = round(14.0 + 3.1 * math.sin(ri * 1.3), 4)
            rows_xml_14.append(
                f'<row r="{ri}"><c r="A{ri}" t="inlineStr"><is><t>P{ri}</t></is></c>'
                f'<c r="B{ri}" s="{s_idx}"><v>{val}</v></c></row>'
            )
        with zipfile.ZipFile(p14, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "xl/workbook.xml",
                f'<?xml version="1.0"?><workbook xmlns="{ns_m}" xmlns:r="{ns_r}">'
                f'<sheets><sheet name="Cohort" sheetId="1" r:id="rId1"/></sheets></workbook>',
            )
            zf.writestr(
                "xl/_rels/workbook.xml.rels",
                f'<?xml version="1.0"?><Relationships xmlns="{ns_p}">'
                f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
            )
            zf.writestr(
                "xl/worksheets/sheet1.xml",
                f'<?xml version="1.0"?><worksheet xmlns="{ns_m}"><sheetData>{"".join(rows_xml_14)}</sheetData></worksheet>',
            )
        r14 = screen_paper.scan_file(p14)
        out.append(("SYN_OOXML_STYLE_FRACTURE", "positive", "OOXML_STYLE_FRACTURE", r14["detectors"]))

        # 15. Positive: OOXML non-monotonic calcChain anomaly (B6 late-appended at end of B2..B15)
        p15 = tdir / "ooxml_calcchain.xlsx"
        chain_rows = [2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 6]
        cc_elems = "".join(
            f'<c r="B{r}"' + (' i="1"' if idx == 0 else "") + "/>"
            for idx, r in enumerate(chain_rows)
        )
        with zipfile.ZipFile(p15, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "xl/workbook.xml",
                f'<?xml version="1.0"?><workbook xmlns="{ns_m}" xmlns:r="{ns_r}">'
                f'<sheets><sheet name="Calc" sheetId="1" r:id="rId1"/></sheets></workbook>',
            )
            zf.writestr(
                "xl/_rels/workbook.xml.rels",
                f'<?xml version="1.0"?><Relationships xmlns="{ns_p}">'
                f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
            )
            zf.writestr("xl/worksheets/sheet1.xml", f'<?xml version="1.0"?><worksheet xmlns="{ns_m}"><sheetData/></worksheet>')
            zf.writestr("xl/calcChain.xml", f'<?xml version="1.0"?><calcChain xmlns="{ns_m}">{cc_elems}</calcChain>')
        r15 = screen_paper.scan_file(p15)
        out.append(("SYN_OOXML_CALCCHAIN_ANOMALY", "positive", "OOXML_CALCCHAIN_ANOMALY", r15["detectors"]))

        # 16. Clean negative: Well-formed OOXML workbook with SUM formula, bold Total row, monotonic calcChain, text-only hidden Notes
        p16 = tdir / "ooxml_clean.xlsx"
        rows_xml_16 = ['<row r="1"><c r="A1" t="inlineStr"><is><t>Patient</t></is></c><c r="B1" t="inlineStr"><is><t>Score</t></is></c></row>']
        for ri in range(2, 22):
            val = round(21.0 + 4.3 * math.cos(ri * 1.1), 4)
            rows_xml_16.append(
                f'<row r="{ri}"><c r="A{ri}" t="inlineStr"><is><t>P{ri}</t></is></c>'
                f'<c r="B{ri}" s="1"><v>{val}</v></c></row>'
            )
        rows_xml_16.append(
            '<row r="22"><c r="A22" t="inlineStr"><is><t>Total</t></is></c>'
            '<c r="B22" s="2"><f>SUM(B2:B21)</f><v>420.0</v></c></row>'
        )
        clean_cc = "".join(f'<c r="C{r}"' + (' i="1"' if r == 2 else "") + "/>" for r in range(2, 16))
        with zipfile.ZipFile(p16, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "xl/workbook.xml",
                f'<?xml version="1.0"?><workbook xmlns="{ns_m}" xmlns:r="{ns_r}"><sheets>'
                f'<sheet name="Data" sheetId="1" r:id="rId1"/>'
                f'<sheet name="Notes" sheetId="2" state="hidden" r:id="rId2"/>'
                f'</sheets></workbook>',
            )
            zf.writestr(
                "xl/_rels/workbook.xml.rels",
                f'<?xml version="1.0"?><Relationships xmlns="{ns_p}">'
                f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
                f'<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
                f'</Relationships>',
            )
            zf.writestr(
                "xl/worksheets/sheet1.xml",
                f'<?xml version="1.0"?><worksheet xmlns="{ns_m}"><sheetData>{"".join(rows_xml_16)}</sheetData></worksheet>',
            )
            zf.writestr(
                "xl/worksheets/sheet2.xml",
                f'<?xml version="1.0"?><worksheet xmlns="{ns_m}"><sheetData>'
                f'<row r="1"><c r="A1" t="inlineStr"><is><t>Internal formatting notes only</t></is></c></row>'
                f'</sheetData></worksheet>',
            )
            zf.writestr("xl/calcChain.xml", f'<?xml version="1.0"?><calcChain xmlns="{ns_m}">{clean_cc}</calcChain>')
        r16 = screen_paper.scan_file(p16)
        out.append(("SYN_OOXML_CLEAN_WORKBOOK", "negative", None, r16["detectors"]))

    return out


def _run_papermill_self_tests() -> list[tuple[str, str, str | None, list[str]]]:
    """Synthetic paper-mill & citation-mill tests (4 positive + 2 clean controls)."""
    out: list[tuple[str, str, str | None, list[str]]] = []

    # 1. Positive: Tortured phrases in XML prose
    tp_xml = ET.fromstring(
        b"<article><body><p>We trained an arbitrary woodland and profound neural model to detect "
        b"bosom peril with high flag to commotion ratio.</p></body></article>"
    )
    tp_dets = sorted({f["detector"] for f in screen_paper.scan_xml(tp_xml, "SYN_TORTURED_PHRASE")})
    out.append(("SYN_TORTURED_PHRASE", "positive", "TORTURED_PHRASE", tp_dets))

    # 2. Clean negative: Metascience paper discussing tortured phrases (meta-research guard)
    meta_xml = ET.fromstring(
        b"<article><body><p>Following Cabanac et al., we audited tortured phrases such as "
        b"'bosom peril' and 'counterfeit consciousness' produced by paper mills.</p></body></article>"
    )
    meta_dets = sorted({f["detector"] for f in screen_paper.scan_xml(meta_xml, "SYN_CLEAN_METASCIENCE_GUARD")})
    out.append(("SYN_CLEAN_METASCIENCE_GUARD", "negative", None, meta_dets))

    # 3. Positive: Dense reciprocal citation ring clique (4 authors citing each other mutually)
    ring_corpus = [
        {"id": "p1", "authors": ["Author A"], "year": 2025, "references": ["p2", "p3", "p4"]},
        {"id": "p2", "authors": ["Author B"], "year": 2025, "references": ["p1", "p3", "p4"]},
        {"id": "p3", "authors": ["Author C"], "year": 2025, "references": ["p1", "p2", "p4"]},
        {"id": "p4", "authors": ["Author D"], "year": 2025, "references": ["p1", "p2", "p3"]},
    ]
    ring_dets = sorted({f["detector"] for f in screen_papermill.scan_citation_graph(ring_corpus, "SYN_RING")})
    out.append(("SYN_CITATION_RING_CLIQUE", "positive", "CITATION_RING_CLIQUE", ring_dets))

    # 4. Positive: Bursty self-citation (10/14 = 71% self-cites concentrated in 2024-2025)
    burst_corpus = [
        {"id": f"s{i}", "authors": ["Author X"], "year": 2023, "references": []}
        for i in range(1, 11)
    ] + [
        {
            "id": "s_new",
            "authors": ["Author X"],
            "year": 2025,
            "references": [f"s{i}" for i in range(1, 11)] + ["ext1", "ext2", "ext3", "ext4"],
        },
    ]
    burst_dets = sorted({f["detector"] for f in screen_papermill.scan_citation_graph(burst_corpus, "SYN_BURST")})
    out.append(("SYN_BURSTY_SELF_CITATION", "positive", "BURSTY_SELF_CITATION", burst_dets))

    # 5. Positive: Recycled reference list across distinct-author papers (Jaccard = 17/23 = 0.739)
    shared_refs = [f"10.1000/ref{i}" for i in range(1, 18)]
    recycled_corpus = [
        {"id": "m1", "authors": ["Author P"], "year": 2025, "references": shared_refs + ["10.1000/a1", "10.1000/a2", "10.1000/a3"]},
        {"id": "m2", "authors": ["Author Q"], "year": 2025, "references": shared_refs + ["10.1000/b1", "10.1000/b2", "10.1000/b3"]},
    ]
    rec_dets = sorted({f["detector"] for f in screen_papermill.scan_citation_graph(recycled_corpus, "SYN_RECYCLED")})
    out.append(("SYN_RECYCLED_REF_LIST", "positive", "RECYCLED_REFERENCE_LIST", rec_dets))

    # 6. Clean negative: Normal citation corpus + legitimate same-author follow-up sharing refs
    clean_corpus = [
        {"id": "c1", "authors": ["Dr Smith"], "year": 2022, "references": [f"10.1000/r{i}" for i in range(1, 19)]},
        {"id": "c2", "authors": ["Dr Smith", "Dr Lee"], "year": 2024, "references": [f"10.1000/r{i}" for i in range(1, 18)] + ["c1"]},
        {"id": "c3", "authors": ["Dr Patel"], "year": 2025, "references": [f"10.1000/x{i}" for i in range(1, 19)] + ["c1"]},
        {"id": "c4", "authors": ["Dr Chen"], "year": 2025, "references": [f"10.1000/y{i}" for i in range(1, 19)] + ["c2"]},
    ]
    clean_dets = sorted({f["detector"] for f in screen_papermill.scan_citation_graph(clean_corpus, "SYN_CLEAN_CITE")})
    out.append(("SYN_CLEAN_CITATION_CORPUS", "negative", None, clean_dets))

    return out


def _run_design_self_tests() -> list[tuple[str, str, str | None, list[str]]]:
    """Synthetic Stage-2 design, endpoint-switching & selective-reporting tests (6 positive + 5 clean controls)."""
    out: list[tuple[str, str, str | None, list[str]]] = []

    ctgov_fixture = {
        "NCT01234567": {
            "protocolSection": {
                "identificationModule": {"nctId": "NCT01234567"},
                "designModule": {"enrollmentInfo": {"count": 400, "type": "ESTIMATED"}},
                "outcomesModule": {
                    "primaryOutcomes": [
                        {"measure": "30-day all-cause mortality", "timeFrame": "30 days"}
                    ],
                    "secondaryOutcomes": [
                        {"measure": "6-minute walk distance", "timeFrame": "12 weeks"}
                    ],
                },
            }
        }
    }

    # 1. Positive: OUTCOME_SWITCHING (unreported/demoted primary + promoted secondary)
    os_xml = ET.fromstring(
        b"<article><abstract><p>In randomized trial NCT01234567, 390 patients were randomized. "
        b"The primary endpoint was 6-minute walk distance at 12 weeks, which improved significantly (p = 0.02). "
        b"Secondary outcomes included hospital readmission.</p></abstract></article>"
    )
    os_dets = sorted({
        f["detector"]
        for f in screen_paper.scan_xml(os_xml, "SYN_OUTCOME_SWITCH", ctgov_fixtures=ctgov_fixture)
    })
    out.append(("SYN_OUTCOME_SWITCHING_ENDPOINT", "positive", "OUTCOME_SWITCHING", os_dets))

    # 2. Positive: OUTCOME_SWITCHING (>=25% sample-size shortfall: 240 vs 400 = 40% shortfall)
    sf_xml = ET.fromstring(
        b"<article><abstract><p>In randomized trial NCT01234567, 240 patients were randomized to drug or placebo. "
        b"The primary endpoint was 30-day all-cause mortality, which did not differ (p = 0.31).</p></abstract></article>"
    )
    sf_dets = sorted({
        f["detector"]
        for f in screen_paper.scan_xml(sf_xml, "SYN_SHORTFALL", ctgov_fixtures=ctgov_fixture)
    })
    out.append(("SYN_OUTCOME_SWITCHING_SHORTFALL", "positive", "OUTCOME_SWITCHING", sf_dets))

    # 3. Clean negative: OUTCOME_SWITCHING (registered primary matches + enrollment 380/400 = 5% shortfall)
    ok_os_xml = ET.fromstring(
        b"<article><abstract><p>In randomized trial NCT01234567, 380 patients were randomized. "
        b"The primary endpoint was 30-day all-cause mortality (p = 0.01). "
        b"Secondary outcomes included 6-minute walk distance.</p></abstract></article>"
    )
    ok_os_dets = sorted({
        f["detector"]
        for f in screen_paper.scan_xml(ok_os_xml, "SYN_CLEAN_OUTCOME", ctgov_fixtures=ctgov_fixture)
    })
    out.append(("SYN_CLEAN_OUTCOME_MATCH", "negative", None, ok_os_dets))

    # 4. Positive: SUBGROUP_SPIN (non-sig primary + celebratory unadjusted subgroup p < 0.05)
    spin_xml = ET.fromstring(
        b"<article><abstract><p>The primary outcome of 30-day mortality showed no significant difference between arms (p = 0.42). "
        b"However, in the subgroup of patients aged over 65 years, treatment significantly reduced events (p = 0.03). "
        b"Conclusion: Drug X provides a significant clinical benefit for older patients.</p></abstract></article>"
    )
    spin_dets = sorted({f["detector"] for f in screen_paper.scan_xml(spin_xml, "SYN_SUBGROUP_SPIN")})
    out.append(("SYN_SUBGROUP_SPIN", "positive", "SUBGROUP_SPIN", spin_dets))

    # 5. Clean negative: SUBGROUP_SPIN guard (explicit exploratory/hypothesis-generating caveat)
    clean_spin_xml = ET.fromstring(
        b"<article><abstract><p>The primary outcome of 30-day mortality showed no significant difference between arms (p = 0.48). "
        b"A nominal difference in the older subgroup (p = 0.03) is exploratory only and hypothesis-generating, "
        b"not adjusted for multiplicity.</p></abstract></article>"
    )
    clean_spin_dets = sorted({f["detector"] for f in screen_paper.scan_xml(clean_spin_xml, "SYN_CLEAN_SUBGROUP_GUARD")})
    out.append(("SYN_CLEAN_SUBGROUP_GUARD", "negative", None, clean_spin_dets))

    # 6. Positive: CONSORT_ATTRITION_IMBALANCE (severe overall attrition 32% >= 25% without ITT/sensitivity)
    ov_attr_xml = ET.fromstring(
        b"<article><body><table-wrap><label>Table 1</label><caption><p>Participant Flow</p></caption>"
        b"<table><thead><tr><th>Stage</th><th>Drug</th><th>Placebo</th></tr></thead><tbody>"
        b"<tr><td>Randomized</td><td>100</td><td>100</td></tr>"
        b"<tr><td>Analyzed</td><td>68</td><td>68</td></tr>"
        b"</tbody></table></table-wrap></body></article>"
    )
    ov_attr_dets = sorted({f["detector"] for f in screen_paper.scan_xml(ov_attr_xml, "SYN_ATTR_OVERALL")})
    out.append(("SYN_CONSORT_ATTRITION_OVERALL", "positive", "CONSORT_ATTRITION_IMBALANCE", ov_attr_dets))

    # 7. Positive: CONSORT_ATTRITION_IMBALANCE (differential arm attrition 28% vs 5% = 23pp >= 10pp)
    diff_attr_xml = ET.fromstring(
        b"<article><body><table-wrap><label>Table 1</label><caption><p>CONSORT Flow</p></caption>"
        b"<table><thead><tr><th>Disposition</th><th>Intervention</th><th>Control</th></tr></thead><tbody>"
        b"<tr><td>Randomized</td><td>100</td><td>100</td></tr>"
        b"<tr><td>Included in primary analysis</td><td>72</td><td>95</td></tr>"
        b"</tbody></table></table-wrap></body></article>"
    )
    diff_attr_dets = sorted({f["detector"] for f in screen_paper.scan_xml(diff_attr_xml, "SYN_ATTR_DIFF")})
    out.append(("SYN_CONSORT_ATTRITION_DIFF", "positive", "CONSORT_ATTRITION_IMBALANCE", diff_attr_dets))

    # 8. Clean negative: CONSORT_ATTRITION_IMBALANCE (low balanced attrition: 5% vs 4%)
    clean_attr_xml = ET.fromstring(
        b"<article><body><table-wrap><label>Table 1</label><caption><p>CONSORT Flow</p></caption>"
        b"<table><thead><tr><th>Disposition</th><th>Intervention</th><th>Control</th></tr></thead><tbody>"
        b"<tr><td>Randomized</td><td>100</td><td>100</td></tr>"
        b"<tr><td>Analyzed</td><td>95</td><td>96</td></tr>"
        b"</tbody></table></table-wrap></body></article>"
    )
    clean_attr_dets = sorted({f["detector"] for f in screen_paper.scan_xml(clean_attr_xml, "SYN_CLEAN_ATTR_BAL")})
    out.append(("SYN_CLEAN_CONSORT_BALANCED", "negative", None, clean_attr_dets))

    # 9. Clean negative: CONSORT_ATTRITION_IMBALANCE guard (multiple imputation + sensitivity analysis disclosed)
    itt_attr_xml = ET.fromstring(
        b"<article><body><p>Missing outcomes were handled using multiple imputation and a tipping-point "
        b"sensitivity analysis for attrition confirmed the primary result.</p>"
        b"<table-wrap><label>Table 1</label><caption><p>CONSORT Flow</p></caption>"
        b"<table><thead><tr><th>Disposition</th><th>Drug</th><th>Placebo</th></tr></thead><tbody>"
        b"<tr><td>Randomized</td><td>100</td><td>100</td></tr>"
        b"<tr><td>Completed follow-up</td><td>70</td><td>92</td></tr>"
        b"</tbody></table></table-wrap></body></article>"
    )
    itt_attr_dets = sorted({f["detector"] for f in screen_paper.scan_xml(itt_attr_xml, "SYN_CLEAN_ATTR_ITT")})
    out.append(("SYN_CLEAN_CONSORT_ITT_GUARD", "negative", None, itt_attr_dets))

    # 10. Positive: UNADJUSTED_MULTIPLICITY (>=10 distinct p-values, borderline 0.01<=p<0.05, zero adjustment)
    mult_rows = "".join(
        f"<tr><td>Endpoint {i}</td><td>{pv}</td></tr>"
        for i, pv in enumerate(
            ["0.61", "0.44", "0.28", "0.73", "0.19", "0.52", "0.85", "0.33", "0.11", "0.034", "0.041", "0.67"],
            start=1,
        )
    )
    mult_xml = ET.fromstring(
        (
            "<article><body><p>We evaluated 12 clinical endpoints across the cohort.</p>"
            "<table-wrap><label>Table 2</label><caption><p>Efficacy Outcomes</p></caption>"
            "<table><thead><tr><th>Endpoint</th><th>P value</th></tr></thead>"
            f"<tbody>{mult_rows}</tbody></table></table-wrap></body></article>"
        ).encode("utf-8")
    )
    mult_dets = sorted({f["detector"] for f in screen_paper.scan_xml(mult_xml, "SYN_MULTIPLICITY")})
    out.append(("SYN_UNADJUSTED_MULTIPLICITY", "positive", "UNADJUSTED_MULTIPLICITY", mult_dets))

    # 11. Clean negative: UNADJUSTED_MULTIPLICITY guard (Benjamini-Hochberg FDR adjustment disclosed)
    clean_mult_xml = ET.fromstring(
        (
            "<article><body><p>We evaluated 12 clinical endpoints and applied Benjamini-Hochberg FDR "
            "adjustment for multiple testing.</p>"
            "<table-wrap><label>Table 2</label><caption><p>Efficacy Outcomes</p></caption>"
            "<table><thead><tr><th>Endpoint</th><th>P value</th></tr></thead>"
            f"<tbody>{mult_rows}</tbody></table></table-wrap></body></article>"
        ).encode("utf-8")
    )
    clean_mult_dets = sorted({f["detector"] for f in screen_paper.scan_xml(clean_mult_xml, "SYN_CLEAN_MULT_FDR")})
    out.append(("SYN_CLEAN_MULTIPLICITY_FDR", "negative", None, clean_mult_dets))

    return out


def run_self_test() -> dict:
    """Built-in synthetic JATS XML + supplementary spreadsheet + paper-mill benchmark (20 positive + 8 clean controls)."""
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

    for cid, label, expected_det, dets in _run_supplement_self_tests() + _run_papermill_self_tests() + _run_design_self_tests():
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
