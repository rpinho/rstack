"""Comprehensive unit tests for the 52-Sleuth Open-Science Forensic Arsenal.

Covers positive and negative cases for every module:
  - phacking.py
  - statcheck_grim.py
  - carlisle_rng.py
  - papermill_synthetic.py
  - image_dup.py
  - scan.py (end-to-end CLI under `python3 -O`)
  - AST `ast.Assert == 0` and zero-em-dash hygiene checks across the entire package.
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

from tools.sleuth_arsenal import (
    analyze_carlisle_rng,
    analyze_papermill_synthetic,
    analyze_phacking,
    analyze_statcheck_grim,
    grim_test,
    grimmer_test,
    scan_image_directory,
    scan_target,
)
from tools.sleuth_arsenal.image_dup import encode_grayscale_png

REPO_ROOT = Path(__file__).resolve().parents[1]
ARSENAL_DIR = REPO_ROOT / "tools" / "sleuth_arsenal"
CATALOG_MD = REPO_ROOT / "docs" / "SLEUTH_ARSENAL_CATALOG.md"


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def _codes(report: dict) -> set[str]:
    return {f["code"] for f in report.get("findings", [])}


# ---------------------------------------------------------------------------
# 1. P-Hacking & Spin Detector Tests
# ---------------------------------------------------------------------------


def test_phacking_positive_caliper_spin_subgroup_stopping() -> None:
    text = (
        "Across primary endpoints we observed p = 0.041, p = 0.044, p = 0.046, "
        "p = 0.048, p = 0.049, and p = 0.043, with no values between 0.05 and 0.06. "
        "The secondary biomarker was marginally significant (p = 0.072), showed a "
        "trend toward significance in males, and was approaching significance in age > 60. "
        "A post-hoc subgroup analysis after excluding outliers yielded p = 0.042. "
        "Because interim results were promising, the trial was stopped early and "
        "additional participants were recruited in the control arm."
    )
    res = analyze_phacking(text)
    codes = _codes(res)
    _require("CALIPER_BUNCHING" in codes, f"Expected CALIPER_BUNCHING, got {codes}")
    _require("WEAK_EVIDENTIAL_PCURVE" in codes, f"Expected WEAK_EVIDENTIAL_PCURVE, got {codes}")
    _require("SPIN_LANGUAGE" in codes, f"Expected SPIN_LANGUAGE, got {codes}")
    _require("POSTHOC_SUBGROUP_SLICING" in codes, f"Expected POSTHOC_SUBGROUP_SLICING, got {codes}")
    _require("OPTIONAL_STOPPING_SIGNAL" in codes, f"Expected OPTIONAL_STOPPING_SIGNAL, got {codes}")


def test_phacking_negative_clean_paper() -> None:
    text = (
        "Primary outcome reached p = 0.0002 and key secondary reached p = 0.0011. "
        "Exploratory markers showed p = 0.042, p = 0.054, p = 0.21, and p = 0.48. "
        "All analyses followed the preregistered statistical analysis plan with no early stopping."
    )
    res = analyze_phacking(text)
    _require(len(res["findings"]) == 0, f"Expected 0 findings on clean paper, got {res['findings']}")


# ---------------------------------------------------------------------------
# 2. Statcheck, GRIM & GRIMMER Tests
# ---------------------------------------------------------------------------


def test_statcheck_positive_decision_errors() -> None:
    text = (
        "Group comparison yielded t(48) = 1.10, p = 0.03. "
        "ANOVA showed F(2, 45) = 1.20, p = 0.02. "
        "Contingency table gave chi2(1) = 1.50, p = 0.04. "
        "Correlation was r(30) = 0.15, p = 0.01. "
        "Mann-Whitney approximation gave z = 1.05, p = 0.03."
    )
    res = analyze_statcheck_grim(text)
    _require(res["metrics"]["nhst_checked"] == 5, f"Expected 5 NHST checks, got {res['metrics']}")
    _require(res["metrics"]["nhst_decision_errors"] == 5, f"Expected 5 decision errors, got {res['metrics']}")
    _require("STATCHECK_DECISION_ERROR" in _codes(res), "Missing STATCHECK_DECISION_ERROR")


def test_statcheck_negative_consistent_nhst() -> None:
    text = (
        "Group comparison yielded t(48) = 2.40, p = 0.020. "
        "ANOVA showed F(2, 45) = 5.10, p = 0.010. "
        "Contingency table gave chi2(1) = 6.63, p = 0.010. "
        "Correlation was r(30) = 0.45, p = 0.010. "
        "Standard normal test gave z = 1.96, p = 0.050."
    )
    res = analyze_statcheck_grim(text)
    _require(res["metrics"]["nhst_checked"] == 5, f"Expected 5 NHST checks, got {res['metrics']}")
    _require(len(res["findings"]) == 0, f"Expected 0 findings on consistent NHST, got {res['findings']}")


def test_grim_and_grimmer_positive_and_negative() -> None:
    # Impossible mean for integer-scale n = 10
    bad_grim = grim_test("3.14", n=10)
    _require(bad_grim["testable"] and not bad_grim["consistent"], f"Expected GRIM fail: {bad_grim}")

    # Possible mean for n = 10
    good_grim = grim_test("3.10", n=10)
    _require(good_grim["testable"] and good_grim["consistent"], f"Expected GRIM pass: {good_grim}")

    # Exact dataset [1, 2, 3, 4, 5]: mean = 3.00, sample SD = sqrt(10/4) = 1.58
    good_grimmer = grimmer_test("3.00", "1.58", n=5)
    _require(good_grimmer["testable"] and good_grimmer["consistent"], f"Expected GRIMMER pass: {good_grimmer}")

    # Impossible SD for n = 5, mean = 3.00 (S = 15, odd; Q must be odd >= 45;
    # Q=47 -> sd=sqrt(2/4)=0.71, Q=49 -> sd=sqrt(4/4)=1.00, so SD=0.85 is impossible for both ddof=1 and ddof=0!)
    bad_grimmer = grimmer_test("3.00", "0.85", n=5)
    _require(bad_grimmer["testable"] and not bad_grimmer["consistent"], f"Expected GRIMMER fail: {bad_grimmer}")

    # Inline extraction test
    inline_text = "Arm A had M = 3.14, SD = 1.20, n = 10 and Arm B had M = 3.00, SD = 0.85, n = 5."
    res = analyze_statcheck_grim(inline_text)
    codes = _codes(res)
    _require("GRIM_INCONSISTENT" in codes, f"Expected GRIM_INCONSISTENT, got {codes}")
    _require("GRIMMER_INCONSISTENT" in codes, f"Expected GRIMMER_INCONSISTENT, got {codes}")


# ---------------------------------------------------------------------------
# 3. Carlisle Baseline & PRNG / Tabular Forensics Tests
# ---------------------------------------------------------------------------


def test_carlisle_and_prng_positive() -> None:
    # Suspiciously similar baseline p-values (Carlisle excess similarity)
    sim_ps = [0.95, 0.92, 0.89, 0.97, 0.91, 0.94, 0.98, 0.93, 0.96, 0.90]

    # CSV with NumPy seed 42 normal column, duplicated column, duplicate rows, negative SD
    rs = np.random.RandomState(42)
    seeded = 50.0 + 10.0 * rs.standard_normal(40)
    lines = ["patient_id,biomarker_a,biomarker_dup,sd,const_col"]
    for idx, val in enumerate(seeded):
        sd_val = -1.5 if idx == 0 else 2.5
        lines.append(f"P{idx:03d},{val:.5f},{val:.5f},{sd_val:.2f},7.00")
    # Append 4 exact duplicate feature rows with new patient IDs
    for extra in range(4):
        lines.append(f"P90{extra},{seeded[0]:.5f},{seeded[0]:.5f},2.50,7.00")
    csv_text = "\n".join(lines)

    res = analyze_carlisle_rng(csv_text=csv_text, baseline_p_values=sim_ps)
    codes = _codes(res)
    _require("CARLISLE_EXCESS_SIMILARITY" in codes, f"Expected CARLISLE_EXCESS_SIMILARITY, got {codes}")
    _require("PRNG_SEED_MATCH" in codes, f"Expected PRNG_SEED_MATCH, got {codes}")
    _require("DUPLICATE_COLUMNS" in codes, f"Expected DUPLICATE_COLUMNS, got {codes}")
    _require("DUPLICATE_ROWS" in codes, f"Expected DUPLICATE_ROWS, got {codes}")
    _require("IMPOSSIBLE_VARIANCE" in codes, f"Expected IMPOSSIBLE_VARIANCE, got {codes}")


def test_carlisle_and_prng_negative() -> None:
    uniform_ps = [0.12, 0.27, 0.41, 0.53, 0.68, 0.81, 0.19, 0.64]
    # Non-seeded deterministic values with uniform terminal digits and distinct columns
    lines = ["patient_id,age,glucose"]
    for i in range(40):
        d1 = (i * 7 + 3) % 10
        d2 = (i * 3 + 1) % 10
        age = 40 + (i % 35) + d1 / 10.0 + ((i + 2) % 10) / 100.0
        gluc = 85 + ((i * 5) % 45) + d2 / 10.0 + ((i * 9 + 4) % 10) / 100.0
        lines.append(f"P{i:03d},{age:.2f},{gluc:.2f}")
    res = analyze_carlisle_rng(csv_text="\n".join(lines), baseline_p_values=uniform_ps)
    _require(len(res["findings"]) == 0, f"Expected 0 findings on clean CSV/baseline, got {res['findings']}")


# ---------------------------------------------------------------------------
# 4. Paper-Mill Tortured Phrases & Synthetic Kaggle Dataset Tests
# ---------------------------------------------------------------------------


def test_papermill_and_synthetic_positive() -> None:
    text = (
        "We apply counterfeit consciousness and irregular backwoods alongside a "
        "bolster vector machine for bosom malignancy prediction with high flag-to-clamor ratio. "
        "We downloaded the Alzheimer's dataset from Kaggle (rabieelkharoua/alzheimers-disease-dataset, "
        "2,149 patients) and applied SMOTE synthetic oversampling during training. "
        "Table 6 reports 95.1% accuracy on a verified independent real patient cohort of 430."
    )
    res = analyze_papermill_synthetic(text)
    codes = _codes(res)
    _require("TORTURED_PHRASES_DETECTED" in codes, f"Expected TORTURED_PHRASES_DETECTED, got {codes}")
    _require(
        "UNDISCLOSED_SYNTHETIC_REAL_CLAIM" in codes,
        f"Expected UNDISCLOSED_SYNTHETIC_REAL_CLAIM (SMOTE must not count as origin disclosure), got {codes}",
    )


def test_papermill_and_synthetic_negative_disclosed() -> None:
    text = (
        "We trained a random forest and support vector machine for breast cancer risk modeling. "
        "For benchmarking, we evaluated the Prasad Patil Healthcare Dataset (prasad22/healthcare-dataset), "
        "which is an explicitly synthetic dataset of simulated healthcare billing records."
    )
    res = analyze_papermill_synthetic(text)
    codes = _codes(res)
    _require("TORTURED_PHRASES_DETECTED" not in codes, f"Unexpected tortured phrase hit: {codes}")
    _require("UNDISCLOSED_SYNTHETIC_DATASET" not in codes, f"Should be disclosed: {codes}")
    _require("UNDISCLOSED_SYNTHETIC_REAL_CLAIM" not in codes, f"Should be disclosed: {codes}")
    _require("DISCLOSED_SYNTHETIC_DATASET" in codes, f"Expected DISCLOSED_SYNTHETIC_DATASET Info: {codes}")


# ---------------------------------------------------------------------------
# 5. Image-Panel Duplication Screener Tests
# ---------------------------------------------------------------------------


def _make_textured_panel(seed: int, h: int = 64, w: int = 64) -> np.ndarray:
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    base = 128.0 + 45.0 * np.sin(xx / 4.2 + seed) * np.cos(yy / 5.1 - seed * 0.5)
    blobs = rng.normal(0.0, 28.0, size=(h, w)).astype(np.float32)
    return np.clip(base + blobs, 0.0, 255.0).astype(np.uint8)


def test_image_dup_positive_cross_and_intra(tmp_path: Path) -> None:
    panel_a = _make_textured_panel(77, 64, 64)
    # Cross-image duplicate: horizontally flipped copy of panel_a
    panel_b = np.fliplr(panel_a)
    (tmp_path / "fig1_a.png").write_bytes(encode_grayscale_png(panel_a))
    (tmp_path / "fig1_b.png").write_bytes(encode_grayscale_png(panel_b))

    # Intra-image duplicate: 64x140 canvas with panel_c pasted twice side-by-side
    panel_c = _make_textured_panel(91, 48, 48)
    canvas = np.full((64, 140), 240, dtype=np.uint8)
    canvas[8:56, 8:56] = panel_c
    canvas[8:56, 80:128] = panel_c
    (tmp_path / "fig2_multipanel.png").write_bytes(encode_grayscale_png(canvas))

    res = scan_image_directory(tmp_path)
    codes = _codes(res)
    _require("IMAGE_PHASH_DUPLICATE" in codes, f"Expected IMAGE_PHASH_DUPLICATE, got {codes}")
    _require("IMAGE_NCC_DUPLICATE" in codes, f"Expected IMAGE_NCC_DUPLICATE, got {codes}")
    _require("INTRA_IMAGE_PANEL_DUPLICATE" in codes, f"Expected INTRA_IMAGE_PANEL_DUPLICATE, got {codes}")


def test_image_dup_negative_distinct_panels(tmp_path: Path) -> None:
    rng = np.random.default_rng(123456)
    img1 = rng.integers(0, 255, size=(64, 64), dtype=np.uint8)
    img2 = rng.integers(0, 255, size=(64, 64), dtype=np.uint8)
    (tmp_path / "unique_1.png").write_bytes(encode_grayscale_png(img1))
    (tmp_path / "unique_2.png").write_bytes(encode_grayscale_png(img2))

    res = scan_image_directory(tmp_path)
    _require(len(res["findings"]) == 0, f"Expected 0 image dupe findings, got {res['findings']}")


# ---------------------------------------------------------------------------
# 6. Unified CLI Orchestrator (`scan.py`) End-to-End Test under `python3 -O`
# ---------------------------------------------------------------------------


def test_scan_cli_end_to_end_under_optimize(tmp_path: Path) -> None:
    xml_content = """<?xml version="1.0" encoding="UTF-8"?>
<article>
  <body>
    <sec>
      <p>Results were marginally significant with t(40) = 1.05, p = 0.03 and p = 0.041, p = 0.044, p = 0.047, p = 0.049.</p>
      <p>We used counterfeit consciousness on the uom190346a sleep-health-and-lifestyle-dataset.</p>
    </sec>
    <table-wrap>
      <label>Table 1. Baseline characteristics</label>
      <table>
        <thead><tr><th>Variable</th><th>Arm A</th><th>Arm B</th><th>p-value</th></tr></thead>
        <tbody>
          <tr><td>Age</td><td>50</td><td>50</td><td>0.96</td></tr>
          <tr><td>BMI</td><td>25</td><td>25</td><td>0.95</td></tr>
          <tr><td>SBP</td><td>120</td><td>120</td><td>0.94</td></tr>
          <tr><td>DBP</td><td>80</td><td>80</td><td>0.97</td></tr>
          <tr><td>LDL</td><td>100</td><td>100</td><td>0.93</td></tr>
          <tr><td>HDL</td><td>55</td><td>55</td><td>0.98</td></tr>
        </tbody>
      </table>
    </table-wrap>
  </body>
</article>
"""
    (tmp_path / "paper.xml").write_text(xml_content, encoding="utf-8")
    panel = _make_textured_panel(33, 64, 64)
    (tmp_path / "fig_a.png").write_bytes(encode_grayscale_png(panel))
    (tmp_path / "fig_b.png").write_bytes(encode_grayscale_png(panel))

    out_json = tmp_path / "receipt.json"
    proc = subprocess.run(
        [
            sys.executable,
            "-O",
            str(ARSENAL_DIR / "scan.py"),
            "--input",
            str(tmp_path),
            "--output",
            str(out_json),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    _require(proc.returncode == 0, f"scan.py failed (rc={proc.returncode}): {proc.stderr}")
    receipt = json.loads(out_json.read_text(encoding="utf-8"))
    _require(receipt["schema_version"] == "sleuth_arsenal.v1", f"Bad schema: {receipt['schema_version']}")
    _require(
        set(receipt["detectors_run"])
        == {"phacking", "statcheck_grim", "papermill_synthetic", "carlisle_rng", "image_dup"},
        f"Missing detectors: {receipt['detectors_run']}",
    )
    _require(receipt["severity_summary"]["max_severity"] == "Fatal", f"Expected Fatal max severity: {receipt['severity_summary']}")

    # Direct Python API call matches CLI receipt
    api_receipt = scan_target(tmp_path)
    _require(
        api_receipt["severity_summary"] == receipt["severity_summary"],
        "Python API and CLI receipts diverged",
    )


# ---------------------------------------------------------------------------
# 7. Static Hygiene: Zero `ast.Assert`, Zero Em Dashes, 52-Project Catalog Check
# ---------------------------------------------------------------------------


def test_zero_ast_asserts_and_zero_em_dashes() -> None:
    py_files = sorted(ARSENAL_DIR.glob("*.py")) + [Path(__file__).resolve()]
    for pf in py_files:
        src = pf.read_text(encoding="utf-8")
        tree = ast.parse(src, filename=str(pf))
        assert_nodes = [node for node in ast.walk(tree) if isinstance(node, ast.Assert)]
        _require(len(assert_nodes) == 0, f"Found {len(assert_nodes)} ast.Assert node(s) in {pf.name}")
        _require("\u2014" not in src, f"Found forbidden em dash in {pf.name}")

    catalog_src = CATALOG_MD.read_text(encoding="utf-8")
    _require("\u2014" not in catalog_src, "Found forbidden em dash in docs/SLEUTH_ARSENAL_CATALOG.md")
    _require("| 52 |" in catalog_src and "| 1 |" in catalog_src, "Catalog must cover all 52 projects")
