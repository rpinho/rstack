#!/usr/bin/env python3
"""Pure-Python stdlib supplementary spreadsheet integrity scanner (.xlsx, .csv, .tsv).

Zero external dependencies (uses zipfile + xml.etree.ElementTree for .xlsx and
csv for .csv/.tsv). Designed as a clean-room MIT-licensed companion to
screen_paper.py for auditing supplementary data tables and replication archives.

Detectors:
  1. SUPP_DIGIT_SWAP_BLOCK      Near-duplicate rectangular blocks (within-sheet or
                                cross-sheet) that are mostly exact copies of
                                informative measurements with isolated single-digit
                                substitutions, transpositions, or insertions/deletions.
  2. SUPP_EXACT_DUPLICATE_BLOCK Exact copied rectangular blocks across distinct
                                groups or worksheets (flagged at suspicious severity;
                                requires checking for legitimate shared controls).
  3. SUPP_FIXED_OFFSET_BLOCK    Two non-monotone measurement columns differing by a
                                nonzero constant additive offset across >=85% of rows.
  4. SUPP_SHUFFLED_OR_TRANSPOSED_BLOCK
                                Order-independent multiset fingerprint matching for
                                shuffled columns/rows and transposed col-vs-row copies.
  5. SUPP_PRNG_SEED_MATCH       Affine-invariant rank-permutation PRNG seed fingerprint
                                (Python random / NumPy MT19937 / PCG64, R^2 > 0.999999).
  6. OOXML_VOLATILE_FORMULA / OOXML_HIDDEN_SHEET / OOXML_STYLE_FRACTURE / OOXML_CALCCHAIN_ANOMALY
                                Pure-stdlib OOXML (.xlsx) XML tampering & provenance checks.

False-positive guards:
  - Informative-value filter (skips zeros, small integers, calendar years, low-sig constants).
  - Monotone arithmetic & geometric sequence guard (skips timepoints, dose grids, indices).
  - Rounding/truncation guard (excludes 0.4745 vs 0.475 from digit-edit counts).
  - Metadata/axis header guard (skips ID, Time, Dose, Wavelength, Gene, Sample columns).
  - Empirical misaligned-row Fisher's exact test with Bonferroni search-space correction.

Conceptual note:
  Near-duplicate rectangular block screening with digit-edit classification and
  misaligned-row chance calibration is a forensic metascience technique highlighted
  by The Metascience Observatory; this module is an independent, clean-room
  stdlib implementation licensed under MIT.

Usage:
  python3 screen_supplements.py supplement.xlsx
  python3 screen_supplements.py supplement.csv --json
  python3 screen_supplements.py supp_dir/ --json
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import struct
import sys
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import exp, fsum, lgamma
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

SUPPORTED_SUPP_EXTS = (".xlsx", ".csv", ".tsv")

_METADATA_HEADER_RE = re.compile(
    r"(?:^|[\s_\-/])(?:id|ids|subject|patient|sample_id|participant_id|animal_id|"
    r"time|timepoint|day|days|week|weeks|month|months|hour|hours|min|minute|minutes|sec|second|seconds|"
    r"dose|conc|concentration|dilution|wavelength|mass|mz|m/z|rt|retention|"
    r"gene|probe|locus|chr|chrom|chromosome|position|pos|start|end|index|idx|row|col|"
    r"year|date|well|plate|run|batch|visit|cycle|step|bin|rank)(?:$|[\s_\-/0-9])",
    re.IGNORECASE,
)

_CELL_REF_RE = re.compile(r"^([A-Za-z]+)(\d+)$")
_NUM_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")


@dataclass(frozen=True)
class NumCell:
    raw: str
    val: float
    canon: str        # canonical decimal string without sign, e.g. "3.6412"
    sign: int         # -1, 0, or 1
    sig_digits: int
    decimals: int
    informative: bool


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def col_to_excel(col_idx: int) -> str:
    """Convert 0-based column index to Excel column letters (0 -> A, 26 -> AA)."""
    n = col_idx + 1
    chars: list[str] = []
    while n > 0:
        n, rem = divmod(n - 1, 26)
        chars.append(chr(ord("A") + rem))
    return "".join(reversed(chars))


def excel_to_col(letters: str) -> int:
    """Convert Excel column letters to 0-based index (A -> 0, AA -> 26)."""
    idx = 0
    for ch in letters.upper():
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def format_range(sheet: str, r0: int, c0: int, r1: int, c1: int) -> str:
    """Format 0-based inclusive rectangle as Sheet!A1:B10."""
    return f"{sheet}!{col_to_excel(c0)}{r0 + 1}:{col_to_excel(c1)}{r1 + 1}"


# ---------------------------------------------------------------------------
# Pure stdlib spreadsheet readers (.xlsx, .csv, .tsv)
# ---------------------------------------------------------------------------

def _read_xlsx_sheets(path: Path, max_rows: int = 10000, max_cols: int = 200) -> list[tuple[str, list[list[str]]]]:
    sheets: list[tuple[str, list[list[str]]]] = []
    with zipfile.ZipFile(path, "r") as zf:
        names = set(zf.namelist())

        # 1. Shared strings table (optional)
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in names:
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_root:
                if _local_tag(si.tag) != "si":
                    continue
                parts = [elem.text or "" for elem in si.iter() if _local_tag(elem.tag) == "t"]
                shared_strings.append("".join(parts))

        # 2. Map sheet names to worksheet XML paths
        sheet_targets: list[tuple[str, str]] = []
        rels_map: dict[str, str] = {}
        if "xl/_rels/workbook.xml.rels" in names:
            rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            for rel in rels_root:
                if _local_tag(rel.tag) == "Relationship":
                    rid = rel.attrib.get("Id", "")
                    target = rel.attrib.get("Target", "")
                    if rid and target:
                        target = target.lstrip("/")
                        if not target.startswith("xl/"):
                            target = "xl/" + target
                        rels_map[rid] = target

        if "xl/workbook.xml" in names:
            wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
            for elem in wb_root.iter():
                if _local_tag(elem.tag) == "sheet":
                    sname = elem.attrib.get("name", "Sheet")
                    rid = ""
                    for k, v in elem.attrib.items():
                        if k == "id" or k.endswith("}id"):
                            rid = v
                            break
                    target = rels_map.get(rid, "")
                    if target and target in names:
                        sheet_targets.append((sname, target))

        if not sheet_targets:
            ws_files = sorted(n for n in names if re.match(r"^xl/worksheets/sheet\d+\.xml$", n))
            sheet_targets = [(Path(wf).stem, wf) for wf in ws_files]

        # 3. Parse each worksheet
        for sname, target in sheet_targets:
            ws_root = ET.fromstring(zf.read(target))
            row_map: dict[int, dict[int, str]] = {}
            max_r = -1
            max_c = -1
            auto_r = 0

            for elem in ws_root.iter():
                if _local_tag(elem.tag) != "row":
                    continue
                r_attr = elem.attrib.get("r")
                r_idx = (int(r_attr) - 1) if (r_attr and r_attr.isdigit()) else auto_r
                auto_r = r_idx + 1
                if r_idx >= max_rows:
                    continue

                auto_c = 0
                for c_elem in elem:
                    if _local_tag(c_elem.tag) != "c":
                        continue
                    ref = c_elem.attrib.get("r", "")
                    m = _CELL_REF_RE.match(ref)
                    if m:
                        c_idx = excel_to_col(m.group(1))
                        r_idx_cell = int(m.group(2)) - 1
                    else:
                        c_idx = auto_c
                        r_idx_cell = r_idx
                    auto_c = c_idx + 1
                    if r_idx_cell >= max_rows or c_idx >= max_cols:
                        continue

                    ctype = c_elem.attrib.get("t", "")
                    val_str = ""
                    if ctype == "inlineStr":
                        val_str = "".join(
                            t_el.text or "" for t_el in c_elem.iter() if _local_tag(t_el.tag) == "t"
                        )
                    else:
                        v_el = next((ch for ch in c_elem if _local_tag(ch.tag) == "v"), None)
                        raw_v = (v_el.text or "") if v_el is not None else ""
                        if ctype == "s":
                            try:
                                idx = int(raw_v)
                                val_str = shared_strings[idx] if 0 <= idx < len(shared_strings) else ""
                            except ValueError:
                                val_str = ""
                        elif ctype == "b":
                            val_str = "TRUE" if raw_v == "1" else "FALSE"
                        else:
                            val_str = raw_v

                    if val_str != "":
                        row_map.setdefault(r_idx_cell, {})[c_idx] = val_str
                        if r_idx_cell > max_r:
                            max_r = r_idx_cell
                        if c_idx > max_c:
                            max_c = c_idx

            if max_r < 0 or max_c < 0:
                sheets.append((sname, []))
                continue

            grid: list[list[str]] = []
            for r in range(max_r + 1):
                cells = row_map.get(r, {})
                grid.append([cells.get(c, "") for c in range(max_c + 1)])
            sheets.append((sname, grid))

    return sheets


def _read_delimited_sheet(path: Path, max_rows: int = 10000, max_cols: int = 200) -> list[tuple[str, list[list[str]]]]:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    delim = "\t" if path.suffix.lower() == ".tsv" else ","
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    rows: list[list[str]] = []
    max_c = 0
    for r_idx, row in enumerate(reader):
        if r_idx >= max_rows:
            break
        trimmed = row[:max_cols]
        if len(trimmed) > max_c:
            max_c = len(trimmed)
        rows.append(trimmed)
    # Pad to rectangular grid
    for row in rows:
        if len(row) < max_c:
            row.extend([""] * (max_c - len(row)))
    return [(path.stem, rows)]


def load_spreadsheet(path: Path, max_rows: int = 10000, max_cols: int = 200) -> list[tuple[str, list[list[str]]]]:
    low = path.name.lower()
    if low.endswith(".xlsx"):
        return _read_xlsx_sheets(path, max_rows=max_rows, max_cols=max_cols)
    if low.endswith((".csv", ".tsv")):
        return _read_delimited_sheet(path, max_rows=max_rows, max_cols=max_cols)
    raise ValueError(f"Unsupported spreadsheet extension: {path.name}")


# ---------------------------------------------------------------------------
# Informative numeric parsing & single-digit edit classification
# ---------------------------------------------------------------------------

def parse_num_cell(raw: str) -> NumCell | None:
    s = raw.strip()
    if not s:
        return None
    # Allow thousands commas only in well-formed numbers like 1,234.56
    cleaned = s.replace(",", "") if re.match(r"^[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?$", s) else s
    if not _NUM_RE.match(cleaned):
        return None
    try:
        val = float(cleaned)
    except ValueError:
        return None
    if not math.isfinite(val):
        return None

    sign = 0 if val == 0.0 else (1 if val > 0.0 else -1)
    # Canonical decimal string without sign (handle scientific notation cleanly)
    abs_val = abs(val)
    if "e" in cleaned.lower():
        canon = f"{abs_val:.12g}"
        if "e" in canon.lower():
            canon = f"{abs_val:.10f}".rstrip("0").rstrip(".") or "0"
    else:
        canon = cleaned.lstrip("+-")
        if canon.startswith("."):
            canon = "0" + canon
        if "." in canon:
            # Strip float-noise tails like 3.6412000000000004 from Excel XML
            int_p, frac_p = canon.split(".", 1)
            if len(frac_p) >= 10:
                short = f"{abs_val:.10g}"
                if "e" not in short.lower():
                    canon = short
            elif frac_p == "":
                canon = int_p

    if "." in canon:
        int_part, frac_part = canon.split(".", 1)
        decimals = len(frac_part)
        digits_only = (int_part + frac_part).lstrip("0")
        sig_digits = len(digits_only)
    else:
        decimals = 0
        stripped = canon.lstrip("0")
        sig_digits = len(stripped.rstrip("0")) if stripped else 0

    # Informative check: exclude zeros, small integers, calendar years, and low-sig constants
    is_int = (decimals == 0) or (abs_val == round(abs_val) and sig_digits <= 2)
    informative = True
    if val == 0.0:
        informative = False
    elif sig_digits < 3:
        informative = False
    elif is_int and abs_val < 100:
        informative = False
    elif is_int and 1900 <= abs_val <= 2100:
        informative = False

    return NumCell(
        raw=s,
        val=val,
        canon=canon,
        sign=sign,
        sig_digits=sig_digits,
        decimals=decimals,
        informative=informative,
    )


def _is_rounding_pair(a: NumCell, b: NumCell) -> bool:
    """Return True if the shorter-precision number is simply a rounded version of the other."""
    if a.decimals == b.decimals:
        return False
    short, long_ = (a, b) if a.decimals < b.decimals else (b, a)
    d = short.decimals
    step = 10.0 ** (-d)
    # Allow both half-up and half-even rounding within float tolerance
    return abs(long_.val - short.val) <= 0.5000001 * step


def classify_pair(a: NumCell | None, b: NumCell | None) -> tuple[str, str] | None:
    """Classify a pair of informative numeric cells.

    Returns:
      ("EXACT", "exact")
      ("EDIT", "substitution" | "transposition" | "indel")
      or None if not matching or not informative.
    """
    if a is None or b is None or not (a.informative and b.informative):
        return None

    scale = max(1.0, abs(a.val), abs(b.val))
    if abs(a.val - b.val) <= 1e-12 * scale:
        return ("EXACT", "exact")

    if a.sign != b.sign:
        return None

    if _is_rounding_pair(a, b):
        return None

    s1, s2 = a.canon, b.canon
    dot1 = s1.find(".")
    dot2 = s2.find(".")

    # 1. Single-digit substitution or adjacent transposition (same length & decimal placement)
    if len(s1) == len(s2) and dot1 == dot2:
        n_digits = len(s1) - (1 if dot1 >= 0 else 0)
        if n_digits >= 4:
            diffs = [i for i in range(len(s1)) if s1[i] != s2[i]]
            if len(diffs) == 1:
                idx = diffs[0]
                if s1[idx].isdigit() and s2[idx].isdigit():
                    # Guard against trivial trailing-zero-only integer difference like 3000 vs 4000
                    shared_digits = [s1[i] for i in range(len(s1)) if i != idx and s1[i].isdigit()]
                    if sum(1 for ch in shared_digits if ch != "0") >= 2:
                        return ("EDIT", "substitution")
            elif len(diffs) == 2:
                i, j = diffs
                if j == i + 1 and s1[i].isdigit() and s1[j].isdigit():
                    if s1[i] == s2[j] and s1[j] == s2[i]:
                        return ("EDIT", "transposition")

    # 2. Single-digit insertion or deletion (same integer-part length, shorter has >= 4 digits)
    if abs(len(s1) - len(s2)) == 1:
        long_s, short_s = (s1, s2) if len(s1) > len(s2) else (s2, s1)
        int_long = long_s.split(".", 1)[0]
        int_short = short_s.split(".", 1)[0]
        n_short_digits = len(short_s) - (1 if "." in short_s else 0)
        if len(int_long) == len(int_short) and n_short_digits >= 4:
            for k in range(len(long_s)):
                if long_s[k].isdigit() and (long_s[:k] + long_s[k + 1 :]) == short_s:
                    return ("EDIT", "indel")

    return None


# ---------------------------------------------------------------------------
# IEEE-754 float32 precision & ADC quantization-grid forensics (pure stdlib)
# ---------------------------------------------------------------------------

def _float32_roundtrip(val: float) -> tuple[float, int]:
    """Pack/unpack val as little-endian IEEE-754 float32 and return (f32_val, uint32_bits)."""
    try:
        packed = struct.pack("<f", val)
    except OverflowError:
        return val, 0
    f32_val = struct.unpack("<f", packed)[0]
    bits = struct.unpack("<I", packed)[0]
    return f32_val, bits


def check_float32_pair(val_a: float, val_b: float) -> dict[str, Any]:
    """Check whether two flagged values are IEEE-754 float32-equivalent or <=1 ULP apart."""
    f32_a, bits_a = _float32_roundtrip(val_a)
    f32_b, bits_b = _float32_roundtrip(val_b)
    same_sign = (val_a >= 0.0 and val_b >= 0.0) or (val_a < 0.0 and val_b < 0.0)
    ulp_distance = abs(bits_a - bits_b) if same_sign else None
    exact_f32_match = (bits_a == bits_b)
    within_1_ulp = (ulp_distance is not None and ulp_distance <= 1)
    return {
        "val_a_f32": f32_a,
        "val_b_f32": f32_b,
        "exact_f32_match": exact_f32_match,
        "ulp_distance_f32": ulp_distance,
        "within_1_ulp_f32": within_1_ulp,
    }


def check_adc_quantization_grid(
    values: list[float],
    *,
    constant_delta: float | None = None,
    rel_tol: float = 0.02,
) -> dict[str, Any]:
    """Test whether numeric values lie on a uniform ADC / instrument quantization grid."""
    uniq = sorted({round(v, 10) for v in values if math.isfinite(v)})
    if len(uniq) < 5:
        return {
            "is_quantized_grid": False,
            "estimated_step": None,
            "grid_fit_fraction": 0.0,
            "n_unique": len(uniq),
            "delta_is_grid_multiple": None,
        }

    diffs = [uniq[i + 1] - uniq[i] for i in range(len(uniq) - 1)]
    pos_diffs = [d for d in diffs if d > 1e-11]
    if not pos_diffs:
        return {
            "is_quantized_grid": False,
            "estimated_step": None,
            "grid_fit_fraction": 0.0,
            "n_unique": len(uniq),
            "delta_is_grid_multiple": None,
        }

    min_step = min(pos_diffs)
    rounded_small = Counter(round(d, 8) for d in sorted(pos_diffs)[: max(3, len(pos_diffs) // 2)])
    modal_step = rounded_small.most_common(1)[0][0]
    candidates = [s for s in (min_step, modal_step) if s > 1e-11]

    best_step = min_step
    best_fit = 0.0
    for step in candidates:
        hits = 0
        for d in pos_diffs:
            ratio = d / step
            if abs(ratio - round(ratio)) <= rel_tol:
                hits += 1
        fit = hits / len(pos_diffs)
        if fit > best_fit:
            best_fit = fit
            best_step = step

    is_grid = best_fit >= 0.90
    delta_mult: bool | None = None
    if constant_delta is not None and best_step > 1e-11:
        dr = abs(constant_delta) / best_step
        delta_mult = abs(dr - round(dr)) <= rel_tol

    return {
        "is_quantized_grid": is_grid,
        "estimated_step": round(best_step, 10),
        "grid_fit_fraction": round(best_fit, 4),
        "n_unique": len(uniq),
        "delta_is_grid_multiple": delta_mult,
    }


def forensic_precision_check(
    val_pairs: list[tuple[float, float]],
    *,
    series_values: list[float] | None = None,
    constant_delta: float | None = None,
) -> dict[str, Any]:
    """Run IEEE-754 float32 round-trip + ADC quantization-grid diagnostics on flagged cells."""
    f32_checks = [check_float32_pair(a, b) for a, b in val_pairs[:10]]
    n_f32_artifact = sum(1 for c in f32_checks if c["within_1_ulp_f32"])
    adc = check_adc_quantization_grid(
        series_values if series_values is not None else [a for a, _ in val_pairs],
        constant_delta=constant_delta,
    )
    return {
        "float32_checked_pairs": len(f32_checks),
        "float32_within_1_ulp_pairs": n_f32_artifact,
        "all_pairs_float32_artifact": bool(f32_checks) and n_f32_artifact == len(f32_checks),
        "adc_quantization": adc,
    }


# ---------------------------------------------------------------------------
# Statistical calibration & structural false-positive guards
# ---------------------------------------------------------------------------

def fisher_onesided_ge(k: int, n: int, k0: int, n0: int) -> float:
    """One-sided Fisher's exact p-value for P(X >= k | X + Y = k + k0, n, n0)."""
    if k <= 0:
        return 1.0
    if n <= 0:
        return 1.0
    if n0 <= 0:
        return 1.0
    s = k + k0
    total = n + n0

    def log_comb(a: int, b: int) -> float:
        return lgamma(a + 1) - lgamma(b + 1) - lgamma(a - b + 1)

    lo = max(0, s - n0)
    hi = min(n, s)
    if k > hi:
        return 0.0

    log_denom = log_comb(total, s)
    log_probs = [log_comb(n, i) + log_comb(n0, s - i) - log_denom for i in range(k, hi + 1)]
    if not log_probs:
        return 1.0
    peak = max(log_probs)
    p = exp(peak) * fsum(exp(lp - peak) for lp in log_probs)
    return min(1.0, max(0.0, p))


def _is_monotone_sequence(vals: list[float]) -> bool:
    """True if vals is a monotone arithmetic or geometric progression (e.g. time/dose axis)."""
    if len(vals) < 4:
        return False
    diffs = [vals[i + 1] - vals[i] for i in range(len(vals) - 1)]
    non_decreasing = all(d >= -1e-12 for d in diffs) and any(d > 1e-12 for d in diffs)
    non_increasing = all(d <= 1e-12 for d in diffs) and any(d < -1e-12 for d in diffs)
    if not (non_decreasing or non_increasing):
        return False
    # Constant step (arithmetic progression)
    nonzero_diffs = [abs(d) for d in diffs if abs(d) > 1e-12]
    if nonzero_diffs:
        med = sorted(nonzero_diffs)[len(nonzero_diffs) // 2]
        if med > 0 and sum(1 for d in nonzero_diffs if abs(d - med) <= 0.02 * med) >= 0.8 * len(nonzero_diffs):
            return True
    # Constant ratio (geometric progression / serial dilutions)
    if all(v > 0 for v in vals) or all(v < 0 for v in vals):
        ratios = [vals[i + 1] / vals[i] for i in range(len(vals) - 1)]
        med_r = sorted(ratios)[len(ratios) // 2]
        if med_r > 0 and sum(1 for r in ratios if abs(r - med_r) <= 0.02 * med_r) >= 0.8 * len(ratios):
            return True
    return False


def _extract_headers(grid: list[list[str]], ncols: int) -> list[str]:
    """Extract likely header text from the first 2 rows for each column."""
    headers: list[str] = []
    for c in range(ncols):
        parts = []
        for r in range(min(2, len(grid))):
            cell = grid[r][c].strip()
            if cell and parse_num_cell(cell) is None:
                parts.append(cell)
        headers.append(" / ".join(parts))
    return headers


def _is_metadata_col(header: str) -> bool:
    return bool(header and _METADATA_HEADER_RE.search(header))


def _misaligned_background(
    num_a: list[list[NumCell | None]],
    num_b: list[list[NumCell | None]],
    r0: int,
    r1: int,
    c0: int,
    c1: int,
    dr: int,
    dc: int,
) -> tuple[int, int]:
    """Measure chance agreement rate on the same columns with rows shifted by +-1..+-4."""
    nrows_b = len(num_b)
    ncols_b = len(num_b[0]) if nrows_b else 0
    k0 = 0
    n0 = 0
    for shift in (-4, -3, -2, -1, 1, 2, 3, 4):
        for r in range(r0, r1 + 1):
            rb = r + dr + shift
            if not (0 <= rb < nrows_b):
                continue
            for c in range(c0, c1 + 1):
                cb = c + dc
                if not (0 <= cb < ncols_b):
                    continue
                ca = num_a[r][c]
                cb_cell = num_b[rb][cb]
                if ca is None or cb_cell is None or not (ca.informative and cb_cell.informative):
                    continue
                n0 += 1
                if classify_pair(ca, cb_cell) is not None:
                    k0 += 1
    return k0, n0


# ---------------------------------------------------------------------------
# Block extraction at a fixed 2D displacement (dr, dc)
# ---------------------------------------------------------------------------

def _find_blocks_at_displacement(
    sheet_a: str,
    num_a: list[list[NumCell | None]],
    headers_a: list[str],
    sheet_b: str,
    num_b: list[list[NumCell | None]],
    headers_b: list[str],
    dr: int,
    dc: int,
    same_sheet: bool,
    search_space: int,
) -> list[dict[str, Any]]:
    nrows_a = len(num_a)
    ncols_a = len(num_a[0]) if nrows_a else 0
    nrows_b = len(num_b)
    ncols_b = len(num_b[0]) if nrows_b else 0

    # Build sparse match dictionary: (r, c) -> (kind, op)
    matches: dict[tuple[int, int], tuple[str, str]] = {}
    for r in range(nrows_a):
        rb = r + dr
        if not (0 <= rb < nrows_b):
            continue
        for c in range(ncols_a):
            cb = c + dc
            if not (0 <= cb < ncols_b):
                continue
            res = classify_pair(num_a[r][c], num_b[rb][cb])
            if res is not None:
                matches[(r, c)] = res

    if len(matches) < 6:
        return []

    # Connected components of matched cells (allowing 1-cell gap so isolated non-matching cells
    # inside a copied rectangle don't split the block).
    visited: set[tuple[int, int]] = set()
    components: list[list[tuple[int, int]]] = []
    match_set = set(matches.keys())

    for seed in sorted(match_set):
        if seed in visited:
            continue
        comp: list[tuple[int, int]] = []
        stack = [seed]
        visited.add(seed)
        while stack:
            cr, cc = stack.pop()
            comp.append((cr, cc))
            for nr in range(cr - 2, cr + 3):
                for nc in range(cc - 1, cc + 2):
                    nb = (nr, nc)
                    if nb in match_set and nb not in visited:
                        visited.add(nb)
                        stack.append(nb)
        if len(comp) >= 6:
            components.append(comp)

    findings: list[dict[str, Any]] = []
    for comp in components:
        r0 = min(r for r, _ in comp)
        r1 = max(r for r, _ in comp)
        c0 = min(c for _, c in comp)
        c1 = max(c for _, c in comp)

        # Ensure source and target rectangles do not overlap when on the same sheet
        if same_sheet:
            r0_b, r1_b = r0 + dr, r1 + dr
            c0_b, c1_b = c0 + dc, c1 + dc
            if not (r1 < r0_b or r1_b < r0 or c1 < c0_b or c1_b < c0):
                # Trim rectangle along the offset axis so source and target are disjoint
                if dc > 0 and c1 >= c0_b:
                    c1 = c0_b - 1
                elif dr > 0 and r1 >= r0_b:
                    r1 = r0_b - 1
                if c1 < c0 or r1 < r0:
                    continue

        # Skip if all columns in source or target are metadata/axis headers
        if all(_is_metadata_col(headers_a[c]) for c in range(c0, c1 + 1)) or all(
            _is_metadata_col(headers_b[c + dc]) for c in range(c0, c1 + 1)
        ):
            continue

        comparable = 0
        exact_pairs: list[tuple[int, int, NumCell, NumCell]] = []
        edit_pairs: list[tuple[int, int, NumCell, NumCell, str]] = []
        col_vals: dict[int, list[float]] = defaultdict(list)

        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                ca = num_a[r][c]
                cb = num_b[r + dr][c + dc]
                if ca is None or cb is None or not (ca.informative and cb.informative):
                    continue
                comparable += 1
                col_vals[c].append(ca.val)
                res = matches.get((r, c))
                if res is not None:
                    kind, op = res
                    if kind == "EXACT":
                        exact_pairs.append((r, c, ca, cb))
                    else:
                        edit_pairs.append((r, c, ca, cb, op))

        if comparable < 6:
            continue

        # Guard: reject if every column in the block is a monotone arithmetic/geometric axis
        if col_vals and all(_is_monotone_sequence(vs) for vs in col_vals.values() if len(vs) >= 4):
            if any(len(vs) >= 4 for vs in col_vals.values()):
                continue

        distinct_exact = {round(ca.val, 8) for _, _, ca, _ in exact_pairs}
        n_exact = len(exact_pairs)
        n_edit = len(edit_pairs)
        n_agree = n_exact + n_edit

        if len(distinct_exact) < 4:
            continue

        # Check if all edit pairs share a single constant additive delta (that's a fixed offset, not digit swap)
        qualifying_edits = edit_pairs
        if len(edit_pairs) >= 2:
            deltas = {round(cb.val - ca.val, 6) for _, _, ca, cb, _ in edit_pairs}
            if len(deltas) == 1:
                qualifying_edits = []

        # Empirical misaligned-row chance test
        k0, n0 = _misaligned_background(num_a, num_b, r0, r1, c0, c1, dr, dc)
        p_fisher = fisher_onesided_ge(n_agree, comparable, k0, n0)
        p_adj = min(1.0, p_fisher * max(1, search_space))
        if p_adj >= 1e-4:
            continue

        range_a = format_range(sheet_a, r0, c0, r1, c1)
        range_b = format_range(sheet_b, r0 + dr, c0 + dc, r1 + dr, c1 + dc)

        if qualifying_edits and n_exact >= 5 and n_exact > comparable / 2.0 and (n_agree / comparable) >= 0.70:
            examples = [
                {
                    "cell_a": f"{sheet_a}!{col_to_excel(c)}{r + 1}",
                    "cell_b": f"{sheet_b}!{col_to_excel(c + dc)}{r + dr + 1}",
                    "val_a": ca.raw,
                    "val_b": cb.raw,
                    "edit_type": op,
                }
                for r, c, ca, cb, op in qualifying_edits[:5]
            ]
            block_series = [v for vs in col_vals.values() for v in vs]
            precision_diag = forensic_precision_check(
                [(ca.val, cb.val) for _, _, ca, cb, _ in qualifying_edits],
                series_values=block_series,
            )
            findings.append({
                "detector": "SUPP_DIGIT_SWAP_BLOCK",
                "severity": "high",
                "scope": "within_sheet" if same_sheet else "cross_sheet",
                "range_a": range_a,
                "range_b": range_b,
                "comparable_pairs": comparable,
                "exact_pairs": n_exact,
                "distinct_exact_values": len(distinct_exact),
                "digit_edit_pairs": len(qualifying_edits),
                "background_hits": k0,
                "background_pairs": n0,
                "p_fisher": round(p_fisher, 12),
                "p_bonferroni": round(p_adj, 12),
                "edit_examples": examples,
                "precision_forensics": precision_diag,
                "quote": (
                    f"{range_a} vs {range_b}: {n_exact}/{comparable} exact + "
                    f"{len(qualifying_edits)} digit edit(s) "
                    f"(e.g. {examples[0]['val_a']} -> {examples[0]['val_b']}; p_adj={p_adj:.2e})"
                ),
            })
        elif not qualifying_edits and n_exact >= 6 and (n_exact / comparable) >= 0.85:
            findings.append({
                "detector": "SUPP_EXACT_DUPLICATE_BLOCK",
                "severity": "suspicious",
                "scope": "within_sheet" if same_sheet else "cross_sheet",
                "range_a": range_a,
                "range_b": range_b,
                "comparable_pairs": comparable,
                "exact_pairs": n_exact,
                "distinct_exact_values": len(distinct_exact),
                "digit_edit_pairs": 0,
                "background_hits": k0,
                "background_pairs": n0,
                "p_fisher": round(p_fisher, 12),
                "p_bonferroni": round(p_adj, 12),
                "quote": (
                    f"{range_a} vs {range_b}: {n_exact}/{comparable} exact informative matches "
                    f"({len(distinct_exact)} distinct values; p_adj={p_adj:.2e}; check shared control)"
                ),
            })

    return findings


# ---------------------------------------------------------------------------
# Fixed-offset column detector (SUPP_FIXED_OFFSET_BLOCK)
# ---------------------------------------------------------------------------

def _scan_fixed_offset_columns(
    sheet_name: str,
    num_grid: list[list[NumCell | None]],
    headers: list[str],
) -> list[dict[str, Any]]:
    nrows = len(num_grid)
    ncols = len(num_grid[0]) if nrows else 0
    if nrows < 8 or ncols < 2:
        return []

    findings: list[dict[str, Any]] = []
    search_space = max(1, ncols * (ncols - 1) // 2)

    for c1 in range(ncols):
        if _is_metadata_col(headers[c1]):
            continue
        for c2 in range(c1 + 1, ncols):
            if _is_metadata_col(headers[c2]):
                continue
            pairs: list[tuple[int, NumCell, NumCell]] = []
            for r in range(nrows):
                ca = num_grid[r][c1]
                cb = num_grid[r][c2]
                if ca is not None and cb is not None and ca.informative and cb.informative:
                    pairs.append((r, ca, cb))
            if len(pairs) < 8:
                continue
            vals1 = [ca.val for _, ca, _ in pairs]
            if len({round(v, 8) for v in vals1}) < 6:
                continue
            if _is_monotone_sequence(vals1):
                continue

            deltas = Counter(round(cb.val - ca.val, 6) for _, ca, cb in pairs)
            modal_delta, modal_count = deltas.most_common(1)[0]
            if abs(modal_delta) <= 1e-6:
                continue
            if modal_count < 8 or (modal_count / len(pairs)) < 0.85:
                continue

            # Misaligned-row background check for this exact delta
            k0 = 0
            n0 = 0
            for shift in (-3, -2, -1, 1, 2, 3):
                for r, ca, _ in pairs:
                    rb = r + shift
                    if 0 <= rb < nrows:
                        cb_s = num_grid[rb][c2]
                        if cb_s is not None and cb_s.informative:
                            n0 += 1
                            if abs((cb_s.val - ca.val) - modal_delta) <= 1e-5:
                                k0 += 1
            p_fisher = fisher_onesided_ge(modal_count, len(pairs), k0, n0)
            p_adj = min(1.0, p_fisher * search_space)
            if p_adj >= 1e-4:
                continue

            r0 = pairs[0][0]
            r1 = pairs[-1][0]
            range_a = format_range(sheet_name, r0, c1, r1, c1)
            range_b = format_range(sheet_name, r0, c2, r1, c2)
            exceptions = [
                {
                    "row": r + 1,
                    "val_a": ca.raw,
                    "val_b": cb.raw,
                    "delta": round(cb.val - ca.val, 6),
                }
                for r, ca, cb in pairs
                if abs((cb.val - ca.val) - modal_delta) > 1e-5
            ]
            precision_diag = forensic_precision_check(
                [(ca.val, cb.val) for _, ca, cb in pairs[:10]],
                series_values=vals1,
                constant_delta=modal_delta,
            )
            findings.append({
                "detector": "SUPP_FIXED_OFFSET_BLOCK",
                "severity": "suspicious",
                "scope": "within_sheet",
                "range_a": range_a,
                "range_b": range_b,
                "constant_delta": modal_delta,
                "matching_rows": modal_count,
                "comparable_rows": len(pairs),
                "exception_rows": exceptions[:5],
                "p_fisher": round(p_fisher, 12),
                "p_bonferroni": round(p_adj, 12),
                "precision_forensics": precision_diag,
                "quote": (
                    f"{range_b} = {range_a} + {modal_delta:g} on {modal_count}/{len(pairs)} rows "
                    f"(p_adj={p_adj:.2e})"
                ),
            })

    return findings


# ---------------------------------------------------------------------------
# Order-independent numerical fingerprinting (SUPP_SHUFFLED_OR_TRANSPOSED_BLOCK)
# ---------------------------------------------------------------------------

def _multiset_jaccard(c1: Counter[float], c2: Counter[float]) -> tuple[float, int, int]:
    """Return (multiset_jaccard, shared_count, distinct_shared) for two value multisets."""
    inter = c1 & c2
    union = c1 | c2
    shared = sum(inter.values())
    total = sum(union.values())
    if total == 0:
        return 0.0, 0, 0
    return shared / total, shared, len(inter)


def _signature_sha16(counter: Counter[float]) -> str:
    """Order-independent SHA-256 prefix of sorted rounded informative values."""
    items = sorted(counter.elements())
    payload = ",".join(f"{v:.6f}" for v in items).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


def _scan_order_independent_fingerprints(
    parsed_sheets: list[tuple[str, list[list[NumCell | None]], list[str]]],
) -> list[dict[str, Any]]:
    """Detect copy-pasted numeric vectors/blocks even when shuffled or transposed."""
    # Collect candidate informative vectors (both columns and rows) across all sheets
    # Each entry: dict with sheet, axis ("col"|"row"), index, coords, ordered_vals, counter, range_str
    vectors: list[dict[str, Any]] = []

    for sname, num_grid, headers in parsed_sheets:
        nrows = len(num_grid)
        ncols = len(num_grid[0]) if nrows else 0
        if nrows == 0 or ncols == 0:
            continue

        # 1. Column vectors
        for c in range(ncols):
            if _is_metadata_col(headers[c]):
                continue
            coords: list[tuple[int, int]] = []
            vals: list[float] = []
            for r in range(nrows):
                cell = num_grid[r][c]
                if cell is not None and cell.informative:
                    coords.append((r, c))
                    vals.append(round(cell.val, 6))
            if len(vals) < 6 or len(set(vals)) < 5 or _is_monotone_sequence(vals):
                continue
            cnt = Counter(vals)
            vectors.append({
                "sheet": sname,
                "axis": "col",
                "index": c,
                "coords": set(coords),
                "ordered_vals": vals,
                "counter": cnt,
                "sig": _signature_sha16(cnt),
                "range_str": format_range(sname, coords[0][0], c, coords[-1][0], c),
            })

        # 2. Row vectors
        for r in range(nrows):
            coords_r: list[tuple[int, int]] = []
            vals_r: list[float] = []
            for c in range(ncols):
                if _is_metadata_col(headers[c]):
                    continue
                cell = num_grid[r][c]
                if cell is not None and cell.informative:
                    coords_r.append((r, c))
                    vals_r.append(round(cell.val, 6))
            if len(vals_r) < 6 or len(set(vals_r)) < 5 or _is_monotone_sequence(vals_r):
                continue
            cnt_r = Counter(vals_r)
            vectors.append({
                "sheet": sname,
                "axis": "row",
                "index": r,
                "coords": set(coords_r),
                "ordered_vals": vals_r,
                "counter": cnt_r,
                "sig": _signature_sha16(cnt_r),
                "range_str": format_range(sname, r, coords_r[0][1], r, coords_r[-1][1]),
            })

    # Pre-index by informative value to avoid O(V^2) on large workbooks
    val_to_vecs: dict[float, list[int]] = defaultdict(list)
    for vi, vec in enumerate(vectors):
        for v in vec["counter"]:
            val_to_vecs[v].append(vi)

    pair_hits: Counter[tuple[int, int]] = Counter()
    for v, idxs in val_to_vecs.items():
        if len(idxs) > 25:
            continue
        for a_pos in range(len(idxs)):
            i = idxs[a_pos]
            for b_pos in range(a_pos + 1, len(idxs)):
                j = idxs[b_pos]
                pair_hits[(i, j)] += 1

    findings: list[dict[str, Any]] = []
    for (i, j), distinct_hits in pair_hits.items():
        if distinct_hits < 5:
            continue
        va = vectors[i]
        vb = vectors[j]

        # Exclude shared intersection cell(s) if on the same sheet
        c1 = va["counter"]
        c2 = vb["counter"]
        if va["sheet"] == vb["sheet"]:
            overlap_coords = va["coords"] & vb["coords"]
            if len(overlap_coords) > 1:
                continue
            if len(overlap_coords) == 1:
                # Subtract the single intersecting cell value before scoring
                ir, ic = next(iter(overlap_coords))
                # Look up its rounded value from the sheet
                sname_idx = next(idx for idx, s in enumerate(parsed_sheets) if s[0] == va["sheet"])
                ic_cell = parsed_sheets[sname_idx][1][ir][ic]
                if ic_cell is not None:
                    iv = round(ic_cell.val, 6)
                    c1 = c1.copy()
                    c2 = c2.copy()
                    if c1[iv] > 0:
                        c1[iv] -= 1
                        if c1[iv] == 0:
                            del c1[iv]
                    if c2[iv] > 0:
                        c2[iv] -= 1
                        if c2[iv] == 0:
                            del c2[iv]

        jacc, shared, distinct_shared = _multiset_jaccard(c1, c2)
        if shared < 6 or distinct_shared < 5 or jacc < 0.85:
            continue

        # Determine mode: transposed vs shuffled
        if va["axis"] != vb["axis"]:
            mode = "transposed_col_row"
        else:
            # Skip if already aligned in the exact same order (handled by aligned-block detector)
            min_len = min(len(va["ordered_vals"]), len(vb["ordered_vals"]))
            aligned_matches = sum(
                1 for k in range(min_len) if va["ordered_vals"][k] == vb["ordered_vals"][k]
            )
            if min_len > 0 and (aligned_matches / min_len) >= 0.85:
                continue
            mode = "shuffled_column" if va["axis"] == "col" else "shuffled_row"

        findings.append({
            "detector": "SUPP_SHUFFLED_OR_TRANSPOSED_BLOCK",
            "severity": "high" if mode == "transposed_col_row" or jacc >= 0.95 else "suspicious",
            "scope": "within_sheet" if va["sheet"] == vb["sheet"] else "cross_sheet",
            "mode": mode,
            "range_a": va["range_str"],
            "range_b": vb["range_str"],
            "multiset_jaccard": round(jacc, 4),
            "shared_informative": shared,
            "distinct_shared": distinct_shared,
            "signature_a": va["sig"],
            "signature_b": vb["sig"],
            "quote": (
                f"{va['range_str']} vs {vb['range_str']} ({mode}): "
                f"multiset Jaccard={jacc:.3f} ({shared} shared informative values, "
                f"{distinct_shared} distinct; sig={va['sig']})"
            ),
        })

    return findings


# ---------------------------------------------------------------------------
# Sheet & workbook orchestration
# ---------------------------------------------------------------------------

def _dedupe_findings(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate overlapping/duplicate findings, prioritizing SUPP_DIGIT_SWAP_BLOCK."""
    priority = {
        "SUPP_DIGIT_SWAP_BLOCK": 0,
        "SUPP_PRNG_SEED_MATCH": 1,
        "OOXML_VOLATILE_FORMULA": 1,
        "OOXML_HIDDEN_SHEET": 1,
        "OOXML_STYLE_FRACTURE": 2,
        "OOXML_CALCCHAIN_ANOMALY": 2,
        "SUPP_SHUFFLED_OR_TRANSPOSED_BLOCK": 3,
        "SUPP_FIXED_OFFSET_BLOCK": 4,
        "SUPP_EXACT_DUPLICATE_BLOCK": 5,
    }
    ordered = sorted(
        findings,
        key=lambda f: (priority.get(f["detector"], 9), f.get("p_bonferroni", 1.0), -f.get("exact_pairs", 0)),
    )
    kept: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()
    seen_single: set[tuple[str, str, str, str]] = set()
    for f in ordered:
        ra = f.get("range_a", "")
        rb = f.get("range_b", "")
        if ra and rb:
            key = (ra, rb)
            rev = (rb, ra)
            if key in seen_pairs or rev in seen_pairs:
                continue
            seen_pairs.add(key)
        else:
            skey = (f["detector"], f.get("sheet", ""), ra, f.get("column", ""))
            if skey in seen_single:
                continue
            seen_single.add(skey)
        kept.append(f)
    return kept


def scan_sheets(sheets: list[tuple[str, list[list[str]]]], paper_id: str) -> list[dict[str, Any]]:
    parsed_sheets: list[tuple[str, list[list[NumCell | None]], list[str]]] = []
    for sname, grid in sheets:
        if not grid:
            continue
        ncols = max((len(r) for r in grid), default=0)
        if ncols == 0:
            continue
        num_grid = [[parse_num_cell(cell) for cell in row] for row in grid]
        headers = _extract_headers(grid, ncols)
        parsed_sheets.append((sname, num_grid, headers))

    all_flags: list[dict[str, Any]] = []

    # 1. Within-sheet aligned blocks (horizontal & vertical offsets) + fixed-offset columns
    for sname, num_grid, headers in parsed_sheets:
        nrows = len(num_grid)
        ncols = len(num_grid[0]) if nrows else 0
        search_space = max(1, nrows * ncols)

        # Horizontal offsets (side-by-side groups)
        for dc in range(1, min(ncols, 60)):
            all_flags.extend(
                _find_blocks_at_displacement(
                    sname, num_grid, headers, sname, num_grid, headers,
                    dr=0, dc=dc, same_sheet=True, search_space=search_space,
                )
            )
        # Vertical offsets (stacked tables)
        for dr in range(2, min(nrows, 200)):
            all_flags.extend(
                _find_blocks_at_displacement(
                    sname, num_grid, headers, sname, num_grid, headers,
                    dr=dr, dc=0, same_sheet=True, search_space=search_space,
                )
            )
        # Fixed-offset columns
        all_flags.extend(_scan_fixed_offset_columns(sname, num_grid, headers))

    # 2. Cross-sheet anchored aligned blocks (using rare informative value anchors)
    for i in range(len(parsed_sheets)):
        sa, na, ha = parsed_sheets[i]
        idx_a: dict[float, list[tuple[int, int]]] = defaultdict(list)
        for r, row in enumerate(na):
            for c, cell in enumerate(row):
                if cell is not None and cell.informative:
                    idx_a[round(cell.val, 8)].append((r, c))

        for j in range(i + 1, len(parsed_sheets)):
            sb, nb, hb = parsed_sheets[j]
            idx_b: dict[float, list[tuple[int, int]]] = defaultdict(list)
            for r, row in enumerate(nb):
                for c, cell in enumerate(row):
                    if cell is not None and cell.informative:
                        idx_b[round(cell.val, 8)].append((r, c))

            disp_counts: Counter[tuple[int, int]] = Counter()
            for val, coords_a in idx_a.items():
                if len(coords_a) > 4:
                    continue
                coords_b = idx_b.get(val)
                if not coords_b or len(coords_b) > 4:
                    continue
                for ra, ca in coords_a:
                    for rb, cb in coords_b:
                        disp_counts[(rb - ra, cb - ca)] += 1

            nrows_a = len(na)
            ncols_a = len(na[0]) if nrows_a else 0
            nrows_b = len(nb)
            ncols_b = len(nb[0]) if nrows_b else 0
            cross_space = max(1, nrows_a * ncols_a + nrows_b * ncols_b)

            for (dr, dc), cnt in disp_counts.most_common(12):
                if cnt < 3:
                    break
                all_flags.extend(
                    _find_blocks_at_displacement(
                        sa, na, ha, sb, nb, hb,
                        dr=dr, dc=dc, same_sheet=False, search_space=cross_space,
                    )
                )

    # 3. Order-independent numerical fingerprinting (shuffled rows/cols & transposed blocks)
    all_flags.extend(_scan_order_independent_fingerprints(parsed_sheets))

    # 4. Affine-invariant PRNG seed fingerprinting on numeric columns (len >= 10)
    script_dir = str(Path(__file__).resolve().parent)
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
    import prng_fingerprint  # noqa: E402

    for sname, num_grid, headers in parsed_sheets:
        nrows = len(num_grid)
        ncols = len(num_grid[0]) if nrows else 0
        prng_cols: list[tuple[str, str, list[float]]] = []
        for c in range(ncols):
            if _is_metadata_col(headers[c]):
                continue
            coords: list[int] = []
            vals: list[float] = []
            for r in range(nrows):
                cell = num_grid[r][c]
                if cell is not None:
                    coords.append(r)
                    vals.append(cell.val)
            if len(vals) >= prng_fingerprint.MIN_SERIES_LEN and not _is_monotone_sequence(vals):
                rstr = format_range(sname, coords[0], c, coords[-1], c)
                prng_cols.append((rstr, headers[c], vals))
        if prng_cols:
            all_flags.extend(prng_fingerprint.scan_numeric_columns(sname, prng_cols, paper_id=paper_id))

    deduped = _dedupe_findings(all_flags)
    for f in deduped:
        f["paper_id"] = paper_id
    return deduped


def scan_supplement_file(path: Path) -> dict[str, Any]:
    paper_id = path.stem
    if not path.name.lower().endswith(SUPPORTED_SUPP_EXTS):
        return {
            "paper_id": paper_id,
            "path": str(path),
            "status": "UNSUPPORTED",
            "error": f"Unsupported spreadsheet extension: {path.name}",
            "n_flags": 0,
            "detectors": [],
            "flags": [],
        }
    try:
        sheets = load_spreadsheet(path)
        flags = scan_sheets(sheets, paper_id)
        if path.name.lower().endswith(".xlsx"):
            script_dir = str(Path(__file__).resolve().parent)
            if script_dir not in sys.path:
                sys.path.insert(0, script_dir)
            import ooxml_forensics  # noqa: E402

            ooxml_flags = ooxml_forensics.scan_xlsx_forensics(path, paper_id=paper_id)
            if ooxml_flags:
                flags = _dedupe_findings(flags + ooxml_flags)
    except Exception as exc:
        return {
            "paper_id": paper_id,
            "path": str(path),
            "status": "ERROR",
            "error": str(exc),
            "n_flags": 0,
            "detectors": [],
            "flags": [],
        }
    return {
        "paper_id": paper_id,
        "path": str(path),
        "status": "FLAGGED" if flags else "CLEAN",
        "n_sheets": len(sheets),
        "n_flags": len(flags),
        "detectors": sorted({f["detector"] for f in flags}),
        "flags": flags,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Pure-Python stdlib supplementary spreadsheet integrity scanner (.xlsx, .csv, .tsv).")
    ap.add_argument("target", help="Path to a spreadsheet (.xlsx, .csv, .tsv) or directory of spreadsheets")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    args = ap.parse_args()

    target = Path(args.target)
    if target.is_dir():
        files = sorted(p for p in target.iterdir() if p.is_file() and p.name.lower().endswith(SUPPORTED_SUPP_EXTS))
    elif target.is_file():
        files = [target]
    else:
        print(f"ERROR: target not found: {target}", file=sys.stderr)
        return 2

    results = [scan_supplement_file(f) for f in files]
    if args.json:
        print(json.dumps(results if target.is_dir() else (results[0] if results else {}), indent=2))
    else:
        for res in results:
            if res.get("error"):
                print(f"{res['paper_id']}: {res.get('status', 'ERROR')} ({res['error']})")
                continue
            status = f"FLAGGED ({res['n_flags']}: {', '.join(res['detectors'])})" if res["n_flags"] else "CLEAN"
            print(f"{res['paper_id']}: {status}")
            for fl in res["flags"]:
                print(f"  - [{fl['detector']}] ({fl['severity']}) {fl['quote']}")
    any_error = any(r.get("status") in ("ERROR", "UNSUPPORTED") or r.get("error") for r in results)
    return 1 if any_error else 0


if __name__ == "__main__":
    sys.exit(main())
