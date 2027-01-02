"""Baseline Randomization (Carlisle) & RNG / Synthetic-Table Anomaly Detector.

Implements:
  1. Carlisle / Stouffer / Fisher / Reverse-Fisher / KS baseline p-value uniformity
     and excess-similarity tests across Table 1 arms (2-arm Welch t or k-arm ANOVA).
  2. Seeded PRNG fingerprinting against NumPy RandomState and Generator (`default_rng`)
     for common seeds (0, 1, 42, 123, 1234, 12345, 2024, 2025, 2026) on Uniform & Normal.
  3. Terminal-digit uniformity chi-square test.
  4. Duplicate-row, duplicate-column, and impossible/zero-variance table checks.

Uses pure Python + numpy (zero scipy dependency); safe under `python3 -O` (`ast.Assert == 0`).
"""

from __future__ import annotations

import csv
import io
import math
from collections import Counter
from typing import Any

import numpy as np

from .statcheck_grim import chi2_to_p, f_to_p, t_to_p, z_to_p

COMMON_PRNG_SEEDS: tuple[int, ...] = (0, 1, 42, 123, 1234, 12345, 2024, 2025, 2026)


def norm_ppf(p: float) -> float:
    """Inverse standard normal CDF (Acklam rational approximation, max error < 1.15e-9)."""
    p = min(1.0 - 1e-12, max(1e-12, p))
    a = (
        -3.969683028665376e01,
        2.209460984245205e02,
        -2.759285104469687e02,
        1.383577518672690e02,
        -3.066479806614716e01,
        2.506628277459239e00,
    )
    b = (
        -5.447609879822406e01,
        1.615858368580409e02,
        -1.556989798598866e02,
        6.680131188771972e01,
        -1.328068155288572e01,
    )
    c = (
        -7.784894002430293e-03,
        -3.223964580411365e-01,
        -2.400758277161838e00,
        -2.549732539343734e00,
        4.374664141464968e00,
        2.938163982698783e00,
    )
    d = (
        7.784695709041462e-03,
        3.224671290700398e-01,
        2.445134137142996e00,
        3.754408661907416e00,
    )
    p_low = 0.02425
    p_high = 1.0 - p_low
    if p < p_low:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
            (((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0
        )
    if p <= p_high:
        q = p - 0.5
        r = q * q
        return (
            (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q
            / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)
        )
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
        (((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0
    )


def baseline_row_p_value(arms: list[tuple[float, float, int]]) -> float | None:
    """Compute baseline comparison p-value across 2+ arms of (mean, sd, n)."""
    valid = [(m, s, n) for (m, s, n) in arms if n >= 2 and s >= 0.0]
    if len(valid) < 2:
        return None
    if len(valid) == 2:
        (m1, s1, n1), (m2, s2, n2) = valid
        v1 = (s1 * s1) / n1
        v2 = (s2 * s2) / n2
        if v1 + v2 <= 0.0:
            return 1.0 if m1 == m2 else 0.0
        t_val = (m1 - m2) / math.sqrt(v1 + v2)
        df = ((v1 + v2) ** 2) / ((v1 * v1) / (n1 - 1) + (v2 * v2) / (n2 - 1))
        return t_to_p(t_val, df)
    # Multi-arm one-way ANOVA F-test
    total_n = sum(n for _, _, n in valid)
    k = len(valid)
    if total_n <= k:
        return None
    grand_mean = sum(m * n for m, _, n in valid) / total_n
    ss_between = sum(n * ((m - grand_mean) ** 2) for m, _, n in valid)
    ss_within = sum((n - 1) * (s * s) for _, s, n in valid)
    if ss_within <= 0.0:
        return 1.0 if ss_between == 0.0 else 0.0
    ms_between = ss_between / (k - 1)
    ms_within = ss_within / (total_n - k)
    return f_to_p(ms_between / ms_within, k - 1, total_n - k)


def carlisle_baseline_test(p_values: list[float]) -> dict[str, Any]:
    """Carlisle / Stouffer / Fisher / Reverse-Fisher uniformity test on baseline p-values."""
    clean_p = [min(1.0 - 1e-12, max(1e-12, float(p))) for p in p_values if 0.0 <= p <= 1.0]
    k = len(clean_p)
    findings: list[dict[str, Any]] = []
    if k < 4:
        return {
            "testable": False,
            "k": k,
            "stouffer_z": None,
            "stouffer_p_excess_similarity": None,
            "stouffer_p_excess_difference": None,
            "fisher_p": None,
            "reverse_fisher_p": None,
            "ks_stat": None,
            "findings": findings,
        }

    # Stouffer Z: large p -> negative z -> negative Z_stouffer (excess similarity)
    z_scores = [norm_ppf(1.0 - p) for p in clean_p]
    z_stouffer = sum(z_scores) / math.sqrt(k)
    p_two_sided = z_to_p(z_stouffer)
    # One-sided excess similarity (Z << 0) and excess difference (Z >> 0)
    p_excess_sim = 0.5 * math.erfc(-z_stouffer / math.sqrt(2.0))
    p_excess_diff = 0.5 * math.erfc(z_stouffer / math.sqrt(2.0))

    fisher_stat = -2.0 * sum(math.log(p) for p in clean_p)
    fisher_p = chi2_to_p(fisher_stat, 2 * k)

    rev_fisher_stat = -2.0 * sum(math.log(1.0 - p) for p in clean_p)
    rev_fisher_p = chi2_to_p(rev_fisher_stat, 2 * k)

    sorted_p = sorted(clean_p)
    ks_stat = max(
        max(abs((i + 1) / k - p), abs(i / k - p)) for i, p in enumerate(sorted_p)
    )

    if p_excess_sim < 0.001 or rev_fisher_p < 0.001:
        findings.append(
            {
                "detector": "carlisle_rng",
                "code": "CARLISLE_EXCESS_SIMILARITY",
                "severity": "Major",
                "message": (
                    f"Carlisle baseline excess-similarity anomaly across {k} variables: "
                    f"Stouffer Z = {z_stouffer:.3f} (p_sim = {p_excess_sim:.2e}), "
                    f"reverse-Fisher p = {rev_fisher_p:.2e}."
                ),
                "evidence": {
                    "k": k,
                    "stouffer_z": round(z_stouffer, 4),
                    "stouffer_p_excess_similarity": p_excess_sim,
                    "reverse_fisher_p": rev_fisher_p,
                    "ks_stat": round(ks_stat, 4),
                },
            }
        )
    elif p_excess_diff < 0.001 or fisher_p < 0.001:
        findings.append(
            {
                "detector": "carlisle_rng",
                "code": "CARLISLE_EXCESS_DIFFERENCE",
                "severity": "Major",
                "message": (
                    f"Carlisle baseline imbalance anomaly across {k} variables: "
                    f"Stouffer Z = {z_stouffer:.3f} (p_diff = {p_excess_diff:.2e}), "
                    f"Fisher p = {fisher_p:.2e}."
                ),
                "evidence": {
                    "k": k,
                    "stouffer_z": round(z_stouffer, 4),
                    "stouffer_p_excess_difference": p_excess_diff,
                    "fisher_p": fisher_p,
                    "ks_stat": round(ks_stat, 4),
                },
            }
        )

    return {
        "testable": True,
        "k": k,
        "stouffer_z": round(z_stouffer, 4),
        "stouffer_p_two_sided": p_two_sided,
        "stouffer_p_excess_similarity": p_excess_sim,
        "stouffer_p_excess_difference": p_excess_diff,
        "fisher_p": fisher_p,
        "reverse_fisher_p": rev_fisher_p,
        "ks_stat": round(ks_stat, 4),
        "findings": findings,
    }


def _pearson_abs(x: np.ndarray, y: np.ndarray) -> float:
    if x.size != y.size or x.size < 2:
        return 0.0
    xc = x - np.mean(x)
    yc = y - np.mean(y)
    denom = float(np.sqrt(np.sum(xc * xc) * np.sum(yc * yc)))
    if denom <= 1e-15:
        return 0.0
    return abs(float(np.sum(xc * yc)) / denom)


def detect_prng_sequence(values: list[float], column_name: str = "column") -> dict[str, Any] | None:
    """Check if a numeric sequence (or its leading prefix) matches common NumPy PRNG seeds."""
    n = len(values)
    if n < 10:
        return None
    arr = np.asarray(values, dtype=np.float64)
    if float(np.std(arr)) <= 1e-12:
        return None

    # Check both the full column and a 20-element leading prefix (handles appended summary/duplicate rows)
    slices: list[tuple[int, np.ndarray]] = [(n, arr)]
    if n > 20 and float(np.std(arr[:20])) > 1e-12:
        slices.append((20, arr[:20]))

    for seed in COMMON_PRNG_SEEDS:
        generators = (
            ("numpy.RandomState.uniform", np.random.RandomState(seed).random(n)),
            ("numpy.RandomState.normal", np.random.RandomState(seed).standard_normal(n)),
            ("numpy.default_rng.uniform", np.random.default_rng(seed).random(n)),
            ("numpy.default_rng.normal", np.random.default_rng(seed).standard_normal(n)),
        )
        for gen_name, cand in generators:
            for length, target_arr in slices:
                r_val = _pearson_abs(target_arr, cand[:length])
                if r_val >= 0.999:
                    return {
                        "column": column_name,
                        "generator": gen_name,
                        "seed": seed,
                        "n": length,
                        "abs_r": round(r_val, 6),
                    }
    return None


def terminal_digit_test(raw_numbers: list[str]) -> dict[str, Any]:
    """Chi-square uniformity test on terminal digits (0..9) of multi-digit decimals."""
    digits: list[int] = []
    for raw in raw_numbers:
        s = raw.strip().replace("−", "-")
        if "." not in s:
            continue
        frac = s.split(".", 1)[1]
        if len(frac) >= 1 and frac[-1].isdigit():
            digits.append(int(frac[-1]))
    n = len(digits)
    if n < 30:
        return {"testable": False, "n": n, "chi2": None, "p_value": None}
    counts = Counter(digits)
    expected = n / 10.0
    chi2_val = sum(((counts.get(d, 0) - expected) ** 2) / expected for d in range(10))
    p_val = chi2_to_p(chi2_val, 9)
    return {
        "testable": True,
        "n": n,
        "chi2": round(chi2_val, 4),
        "p_value": p_val,
        "counts": {str(d): counts.get(d, 0) for d in range(10)},
    }


def _try_float(s: str) -> float | None:
    try:
        v = float(s.strip().replace(",", ""))
    except ValueError:
        return None
    if math.isnan(v) or math.isinf(v):
        return None
    return v


def analyze_carlisle_rng(
    csv_text: str | None = None,
    baseline_p_values: list[float] | None = None,
    baseline_arm_rows: list[list[tuple[float, float, int]]] | None = None,
) -> dict[str, Any]:
    """Run Carlisle baseline, PRNG seed, terminal-digit, duplicate, and variance checks."""
    findings: list[dict[str, Any]] = []
    metrics: dict[str, Any] = {
        "carlisle_k": 0,
        "prng_matches": 0,
        "duplicate_row_count": 0,
        "duplicate_column_pairs": 0,
        "impossible_variance_count": 0,
        "terminal_digit_p": None,
    }

    # 1. Carlisle baseline test from provided p-values or arm summary rows
    p_list: list[float] = list(baseline_p_values or [])
    if baseline_arm_rows:
        for arms in baseline_arm_rows:
            for m, s, n in arms:
                if s < 0.0 or (s == 0.0 and n >= 5):
                    metrics["impossible_variance_count"] += 1
                    findings.append(
                        {
                            "detector": "carlisle_rng",
                            "code": "IMPOSSIBLE_VARIANCE",
                            "severity": "Major",
                            "message": f"Impossible/zero variance in summary row: mean={m}, sd={s}, n={n}.",
                            "evidence": {"mean": m, "sd": s, "n": n},
                        }
                    )
            pv = baseline_row_p_value(arms)
            if pv is not None:
                p_list.append(pv)

    carlisle_res = carlisle_baseline_test(p_list)
    metrics["carlisle_k"] = carlisle_res["k"]
    findings.extend(carlisle_res["findings"])

    # 2. Tabular CSV / source-data forensics
    if csv_text and csv_text.strip():
        reader = csv.reader(io.StringIO(csv_text.strip()))
        all_rows = [row for row in reader if any(cell.strip() for cell in row)]
        if len(all_rows) >= 2:
            headers = [h.strip() for h in all_rows[0]]
            data_rows = all_rows[1:]
            ncols = len(headers)

            # Parse numeric columns
            col_floats: dict[int, list[float]] = {}
            col_raws: dict[int, list[str]] = {}
            for ci in range(ncols):
                vals: list[float] = []
                raws: list[str] = []
                for r in data_rows:
                    if ci < len(r):
                        f = _try_float(r[ci])
                        if f is not None:
                            vals.append(f)
                            raws.append(r[ci].strip())
                if len(vals) >= max(5, int(0.8 * len(data_rows))):
                    col_floats[ci] = vals
                    col_raws[ci] = raws

            # PRNG seed-42 / common-seed fingerprinting
            for ci, vals in col_floats.items():
                col_name = headers[ci] if ci < len(headers) else f"col_{ci}"
                if col_name.lower() in ("id", "patientid", "patient_id", "person id", "index", "row"):
                    continue
                hit = detect_prng_sequence(vals, col_name)
                if hit is not None:
                    metrics["prng_matches"] += 1
                    findings.append(
                        {
                            "detector": "carlisle_rng",
                            "code": "PRNG_SEED_MATCH",
                            "severity": "Fatal",
                            "message": (
                                f"Column '{col_name}' (n={hit['n']}) matches seeded PRNG "
                                f"{hit['generator']}(seed={hit['seed']}) with |r| = {hit['abs_r']}."
                            ),
                            "evidence": hit,
                        }
                    )

            # Impossible variance checks on SD/SE columns
            lower_headers = [h.lower() for h in headers]
            for ci, vals in col_floats.items():
                h_low = lower_headers[ci]
                if h_low in ("sd", "std", "stdev") or h_low.endswith("_sd"):
                    neg = [v for v in vals if v < 0.0]
                    if neg:
                        metrics["impossible_variance_count"] += len(neg)
                        findings.append(
                            {
                                "detector": "carlisle_rng",
                                "code": "IMPOSSIBLE_VARIANCE",
                                "severity": "Fatal",
                                "message": f"Negative SD value(s) detected in column '{headers[ci]}'.",
                                "evidence": {"column": headers[ci], "negative_values": neg[:5]},
                            }
                        )
                elif len(vals) >= 10 and h_low not in ("id", "group", "arm", "diagnosis", "label", "sex", "gender"):
                    if len(set(vals)) == 1:
                        metrics["impossible_variance_count"] += 1
                        findings.append(
                            {
                                "detector": "carlisle_rng",
                                "code": "IMPOSSIBLE_VARIANCE",
                                "severity": "Major",
                                "message": f"Zero-variance constant column '{headers[ci]}' across {len(vals)} rows.",
                                "evidence": {"column": headers[ci], "constant_value": vals[0], "n": len(vals)},
                            }
                        )

            # Duplicate rows (excluding first ID-like column if present)
            start_col = 1 if (ncols >= 3 and lower_headers[0] in ("id", "patientid", "patient_id", "person id", "subject_id", "index")) else 0
            row_keys = [
                tuple(c.strip() for c in r[start_col:ncols])
                for r in data_rows
                if len(r) >= ncols
            ]
            dup_count = len(row_keys) - len(set(row_keys))
            metrics["duplicate_row_count"] = dup_count
            if dup_count >= 2 and (dup_count / max(1, len(row_keys))) >= 0.05:
                findings.append(
                    {
                        "detector": "carlisle_rng",
                        "code": "DUPLICATE_ROWS",
                        "severity": "Major",
                        "message": (
                            f"Detected {dup_count} exact duplicate data row(s) out of {len(row_keys)} "
                            f"({dup_count / len(row_keys) * 100:.1f}%)."
                        ),
                        "evidence": {"duplicate_rows": dup_count, "total_rows": len(row_keys)},
                    }
                )

            # Duplicate numeric columns
            col_indices = sorted(col_floats.keys())
            dup_pairs: list[tuple[str, str]] = []
            for idx_a in range(len(col_indices)):
                for idx_b in range(idx_a + 1, len(col_indices)):
                    ca, cb = col_indices[idx_a], col_indices[idx_b]
                    va, vb = col_floats[ca], col_floats[cb]
                    if len(va) == len(vb) and len(va) >= 5 and va == vb and len(set(va)) >= 3:
                        dup_pairs.append((headers[ca], headers[cb]))
            metrics["duplicate_column_pairs"] = len(dup_pairs)
            if dup_pairs:
                findings.append(
                    {
                        "detector": "carlisle_rng",
                        "code": "DUPLICATE_COLUMNS",
                        "severity": "Major",
                        "message": f"Detected {len(dup_pairs)} identical numeric column pair(s): {dup_pairs[:5]}.",
                        "evidence": {"pairs": dup_pairs[:10]},
                    }
                )

            # Terminal-digit uniformity across all multi-digit decimal cells
            all_raw_decimals = [cell for raws in col_raws.values() for cell in raws]
            td_res = terminal_digit_test(all_raw_decimals)
            metrics["terminal_digit_p"] = td_res["p_value"]
            if td_res["testable"] and td_res["p_value"] is not None and td_res["p_value"] < 1e-4:
                findings.append(
                    {
                        "detector": "carlisle_rng",
                        "code": "TERMINAL_DIGIT_ANOMALY",
                        "severity": "Minor",
                        "message": (
                            f"Non-uniform terminal digit distribution across {td_res['n']} decimals "
                            f"(chi2 = {td_res['chi2']}, p = {td_res['p_value']:.2e})."
                        ),
                        "evidence": td_res,
                    }
                )

    return {
        "detector": "carlisle_rng",
        "metrics": metrics,
        "carlisle": carlisle_res,
        "findings": findings,
    }
