"""Arithmetic & Statistical Consistency Detector (Statcheck, GRIM, GRIMMER).

Implements:
  1. Pure-Python exact two-sided p-value recalculation for t, F, chi2, r, and z
     statistics (zero scipy dependency), flagging decision errors across p = 0.05
     and non-decision reporting inconsistencies with rounding-aware tolerances.
  2. GRIM (Granularity-Related Inconsistency of Means) for integer-scale N.
  3. GRIMMER (Granularity-Related Inconsistency of Means Mapped to Error Repeats)
     for SD granularity and sum-of-squares parity consistency.

Zero external dependencies; safe under `python3 -O` (`ast.Assert == 0`).
"""

from __future__ import annotations

import math
import re
from typing import Any


# ---------------------------------------------------------------------------
# Pure-Python Special Functions (Beta & Gamma) for Exact Distribution CDFs
# ---------------------------------------------------------------------------


def _beta_cf(a: float, b: float, x: float) -> float:
    def guard(v: float) -> float:
        return v if abs(v) > 1e-300 else 1e-300

    c = 1.0
    d = 1.0 / guard(1.0 - (a + b) * x / (a + 1.0))
    result = d
    for m in range(1, 5000):
        t = a + 2.0 * m
        q1 = m * (b - m) * x / ((t - 1.0) * t)
        d = 1.0 / guard(1.0 + q1 * d)
        c = guard(1.0 + q1 / c)
        result *= d * c

        q2 = -(a + m) * (a + b + m) * x / (t * (t + 1.0))
        d = 1.0 / guard(1.0 + q2 * d)
        c = guard(1.0 + q2 / c)
        step = d * c
        result *= step
        if abs(step - 1.0) < 2e-14:
            return result
    return result


def betainc_reg(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    v = math.exp(
        math.lgamma(a + b)
        - math.lgamma(a)
        - math.lgamma(b)
        + a * math.log(x)
        + b * math.log1p(-x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return min(1.0, max(0.0, v * _beta_cf(a, b, x) / a))
    return min(1.0, max(0.0, 1.0 - v * _beta_cf(b, a, 1.0 - x) / b))


def gammaincc(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x) = 1 - P(a, x)."""
    if x <= 0.0:
        return 1.0
    if a <= 0.0:
        return 0.0
    log_pref = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series representation for P(a, x), then Q = 1 - P
        ap = a
        term = 1.0 / a
        total = term
        for _ in range(1, 5000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        p_val = total * math.exp(log_pref)
        return min(1.0, max(0.0, 1.0 - p_val))
    # Lentz continued fraction for Q(a, x)
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / (b if abs(b) > tiny else tiny)
    h = d
    for i in range(1, 5000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return min(1.0, max(0.0, math.exp(log_pref) * h))


def z_to_p(z: float) -> float:
    """Two-sided p-value from standard normal z statistic."""
    return min(1.0, max(0.0, math.erfc(abs(z) / math.sqrt(2.0))))


def t_to_p(t: float, df: float) -> float:
    """Two-sided p-value from Student's t statistic with df degrees of freedom."""
    if df <= 0.0:
        return 1.0
    x = df / (df + t * t)
    return min(1.0, max(0.0, betainc_reg(df / 2.0, 0.5, x)))


def f_to_p(f_val: float, df1: float, df2: float) -> float:
    """Upper-tail p-value from F statistic with (df1, df2) degrees of freedom."""
    if f_val < 0.0 or df1 <= 0.0 or df2 <= 0.0:
        return 1.0
    if f_val == 0.0:
        return 1.0
    x = df2 / (df2 + df1 * f_val)
    return min(1.0, max(0.0, betainc_reg(df2 / 2.0, df1 / 2.0, x)))


def chi2_to_p(chi2_val: float, df: float) -> float:
    """Upper-tail p-value from chi-square statistic with df degrees of freedom."""
    if chi2_val < 0.0 or df <= 0.0:
        return 1.0
    if chi2_val == 0.0:
        return 1.0
    return min(1.0, max(0.0, gammaincc(df / 2.0, chi2_val / 2.0)))


def r_to_p(r_val: float, df: float) -> float | None:
    """Two-sided p-value from Pearson r with df = n - 2. Returns None if |r| > 1."""
    if abs(r_val) > 1.0:
        return None
    if df <= 0.0:
        return 1.0
    if abs(r_val) == 1.0:
        return 0.0
    t_val = r_val * math.sqrt(df / (1.0 - r_val * r_val))
    return t_to_p(t_val, df)


# ---------------------------------------------------------------------------
# GRIM & GRIMMER Granularity Tests
# ---------------------------------------------------------------------------


def _infer_decimals(value: float | str, decimals: int | None) -> tuple[float, int]:
    if isinstance(value, str):
        s = value.strip().replace("−", "-")
        val = float(s)
        if decimals is None:
            decimals = len(s.split(".")[1]) if "." in s else 0
        return val, decimals
    val = float(value)
    if decimals is None:
        s = f"{val:.10f}".rstrip("0").rstrip(".")
        decimals = len(s.split(".")[1]) if "." in s else 0
    return val, decimals


def grim_test(
    mean: float | str,
    n: int,
    decimals: int | None = None,
    items: int = 1,
) -> dict[str, Any]:
    """GRIM test (Brown & Heathers 2017) for integer-scale means.

    Returns dict with keys: testable, consistent, possible_sums, mean, n, decimals, items.
    """
    m_val, dec = _infer_decimals(mean, decimals)
    denom = n * items
    if n <= 0 or items <= 0 or dec < 0:
        return {
            "testable": False,
            "consistent": True,
            "reason": "invalid_parameters",
            "mean": m_val,
            "n": n,
            "decimals": dec,
            "items": items,
            "possible_sums": [],
        }

    # GRIM has no power when denominator >= 10**decimals
    if denom >= 10**dec:
        return {
            "testable": False,
            "consistent": True,
            "reason": "n_too_large_for_decimals",
            "mean": m_val,
            "n": n,
            "decimals": dec,
            "items": items,
            "possible_sums": [],
        }

    tol = 0.5 * (10.0 ** (-dec)) + 1e-9
    lo_sum = math.floor((m_val - tol) * denom)
    hi_sum = math.ceil((m_val + tol) * denom)
    possible_sums: list[int] = []
    for k in range(lo_sum, hi_sum + 1):
        candidate = k / denom
        if abs(candidate - m_val) <= tol:
            possible_sums.append(k)

    return {
        "testable": True,
        "consistent": len(possible_sums) > 0,
        "mean": m_val,
        "n": n,
        "decimals": dec,
        "items": items,
        "possible_sums": possible_sums,
    }


def grimmer_test(
    mean: float | str,
    sd: float | str,
    n: int,
    mean_decimals: int | None = None,
    sd_decimals: int | None = None,
    items: int = 1,
) -> dict[str, Any]:
    """GRIMMER test (Anaya 2016 / Allard 2018) for SD granularity and sum-of-squares parity.

    Checks both sample SD (ddof=1) and population SD (ddof=0) so population-divisor
    reporting does not produce false positives.
    """
    m_val, m_dec = _infer_decimals(mean, mean_decimals)
    sd_val, s_dec = _infer_decimals(sd, sd_decimals)

    if n < 2 or items <= 0 or sd_val < 0.0:
        return {
            "testable": False,
            "consistent": sd_val >= 0.0,
            "reason": "negative_sd" if sd_val < 0.0 else "invalid_parameters",
            "mean": m_val,
            "sd": sd_val,
            "n": n,
        }

    grim_res = grim_test(mean, n, decimals=m_dec, items=items)
    if not grim_res["testable"]:
        return {
            "testable": False,
            "consistent": True,
            "reason": "grim_not_testable",
            "mean": m_val,
            "sd": sd_val,
            "n": n,
        }
    if not grim_res["consistent"]:
        return {
            "testable": True,
            "consistent": False,
            "reason": "failed_grim_mean",
            "mean": m_val,
            "sd": sd_val,
            "n": n,
        }

    if items != 1:
        # Parity check applies strictly to single-item integer observations
        return {
            "testable": False,
            "consistent": True,
            "reason": "multi_item_scale_skipped",
            "mean": m_val,
            "sd": sd_val,
            "n": n,
        }

    sd_tol = 0.5 * (10.0 ** (-s_dec)) + 1e-9
    sd_lo = max(0.0, sd_val - sd_tol)
    sd_hi = sd_val + sd_tol

    # Check if ANY valid integer sum S admits a valid integer sum-of-squares Q
    # with matching parity (x^2 === x mod 2 => sum(x^2) === sum(x) mod 2).
    for s_int in grim_res["possible_sums"]:
        min_sum_sq = (s_int * s_int) / n
        for divisor in (n - 1, n):
            q_lo = (sd_lo * sd_lo) * divisor + min_sum_sq
            q_hi = (sd_hi * sd_hi) * divisor + min_sum_sq
            int_lo = math.ceil(q_lo - 1e-9)
            int_hi = math.floor(q_hi + 1e-9)
            for q_int in range(int_lo, int_hi + 1):
                if q_int < math.ceil(min_sum_sq - 1e-9):
                    continue
                if (q_int % 2) == (s_int % 2):
                    # Verify reconstructed SD rounds within tolerance
                    var = (q_int - min_sum_sq) / divisor
                    if var >= -1e-12:
                        rec_sd = math.sqrt(max(0.0, var))
                        if abs(rec_sd - sd_val) <= sd_tol:
                            return {
                                "testable": True,
                                "consistent": True,
                                "mean": m_val,
                                "sd": sd_val,
                                "n": n,
                                "matched_sum": s_int,
                                "matched_sum_sq": q_int,
                                "divisor": divisor,
                            }

    return {
        "testable": True,
        "consistent": False,
        "reason": "no_valid_integer_sum_of_squares",
        "mean": m_val,
        "sd": sd_val,
        "n": n,
        "mean_decimals": m_dec,
        "sd_decimals": s_dec,
    }


# ---------------------------------------------------------------------------
# APA / Biomedical NHST Extractor & Recalculator (Statcheck)
# ---------------------------------------------------------------------------

_P_TAIL = (
    r"[,;\s]+"
    r"(?:(?P<ns>\bn\.?\s*s\.?\b)|"
    r"[pP](?:\s*[- ]?value)?\s*(?P<pop><=|>=|≤|≥|<|>|=)\s*"
    r"(?P<pval>0?\.\d+|1(?:\.0+)?|\d+(?:\.\d+)?[eE][+\-]?\d+))"
)

_T_RE = re.compile(
    r"(?<![A-Za-z0-9_])t\s*\(\s*(?P<df>\d+(?:\.\d+)?)\s*\)\s*=\s*(?P<stat>[+\-−]?\d+(?:\.\d+)?)"
    + _P_TAIL
)
_F_RE = re.compile(
    r"(?<![A-Za-z0-9_])F\s*\(\s*(?P<df1>\d+(?:\.\d+)?)\s*,\s*(?P<df2>\d+(?:\.\d+)?)\s*\)\s*=\s*(?P<stat>[+\-−]?\d+(?:\.\d+)?)"
    + _P_TAIL
)
_CHI2_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:chi2|χ2|χ²|X2|X²)\s*\(\s*(?P<df>\d+(?:\.\d+)?)(?:\s*,\s*[nN]\s*=\s*\d+)?\s*\)\s*=\s*(?P<stat>[+\-−]?\d+(?:\.\d+)?)"
    + _P_TAIL,
    re.I,
)
_R_RE = re.compile(
    r"(?<![A-Za-z0-9_])r\s*\(\s*(?P<df>\d+(?:\.\d+)?)\s*\)\s*=\s*(?P<stat>[+\-−]?(?:0?\.\d+|\d+(?:\.\d+)?))"
    + _P_TAIL
)
_Z_RE = re.compile(
    r"(?<![A-Za-z0-9_])[zZ]\s*=\s*(?P<stat>[+\-−]?\d+(?:\.\d+)?)" + _P_TAIL
)

# Inline M / SD / n tuples for automatic GRIM/GRIMMER scanning
_GRIM_INLINE_RE = re.compile(
    r"(?:\bM\b|\bmean\b)\s*=\s*(?P<mean>[+\-−]?\d+\.\d+)\s*[,;]\s*"
    r"(?:\bSD\b)\s*=\s*(?P<sd>\d+\.\d+)\s*[,;]\s*"
    r"(?:\b[nN]\b)\s*=\s*(?P<n>\d+)",
    re.I,
)


def _stat_decimals(raw_stat: str) -> int:
    s = raw_stat.strip().replace("−", "-")
    return len(s.split(".")[1]) if "." in s else 0


def _evaluate_p_consistency(
    p_low: float,
    p_high: float,
    p_exact: float,
    op: str,
    reported_p: float | None,
    is_ns: bool,
    p_decimals: int,
) -> tuple[bool, bool, str]:
    """Compare recalculated p interval [p_low, p_high] against reported p.

    Returns (consistent, decision_error, detail).
    """
    p_tol = 0.5 * (10.0 ** (-p_decimals)) + 1e-6 if p_decimals > 0 else 1e-4

    if is_ns:
        consistent = p_high > 0.05
        decision_error = p_high <= 0.05
        return consistent, decision_error, "reported_ns"

    if reported_p is None:
        return True, False, "no_p"

    # Determine claimed significance at alpha = 0.05
    claimed_sig = (op in ("=", "<", "<=") and reported_p <= 0.05) and not (
        op == "<" and reported_p > 0.05
    )
    claimed_nonsig = (op in ("=", ">", ">=") and reported_p > 0.05) or (
        op == ">" and reported_p >= 0.05
    )

    if op == "=":
        consistent = (p_low - p_tol) <= reported_p <= (p_high + p_tol)
    elif op == "<":
        consistent = p_low < reported_p + p_tol
    elif op == "<=":
        consistent = p_low <= reported_p + p_tol
    elif op == ">":
        consistent = p_high > reported_p - p_tol
    elif op == ">=":
        consistent = p_high >= reported_p - p_tol
    else:
        consistent = True

    decision_error = False
    if not consistent:
        if claimed_sig and p_low > 0.05:
            decision_error = True
        elif claimed_nonsig and p_high <= 0.05:
            decision_error = True

    detail = "decision_error" if decision_error else ("inconsistent" if not consistent else "consistent")
    return consistent, decision_error, detail


def _recalc_interval(stat_type: str, stat_val: float, df1: float, df2: float, dec: int) -> tuple[float, float, float] | None:
    tol = 0.5 * (10.0 ** (-dec))
    if stat_type == "t":
        p_mid = t_to_p(stat_val, df1)
        p_a = t_to_p(abs(stat_val) + tol, df1)
        p_b = t_to_p(max(0.0, abs(stat_val) - tol), df1)
        return min(p_a, p_b), max(p_a, p_b), p_mid
    if stat_type == "F":
        if stat_val < 0.0:
            return None
        p_mid = f_to_p(stat_val, df1, df2)
        p_a = f_to_p(stat_val + tol, df1, df2)
        p_b = f_to_p(max(0.0, stat_val - tol), df1, df2)
        return min(p_a, p_b), max(p_a, p_b), p_mid
    if stat_type == "chi2":
        if stat_val < 0.0:
            return None
        p_mid = chi2_to_p(stat_val, df1)
        p_a = chi2_to_p(stat_val + tol, df1)
        p_b = chi2_to_p(max(0.0, stat_val - tol), df1)
        return min(p_a, p_b), max(p_a, p_b), p_mid
    if stat_type == "r":
        p_mid = r_to_p(stat_val, df1)
        if p_mid is None:
            return None
        p_a = r_to_p(min(0.9999999, abs(stat_val) + tol), df1)
        p_b = r_to_p(max(0.0, abs(stat_val) - tol), df1)
        if p_a is None or p_b is None:
            return None
        return min(p_a, p_b), max(p_a, p_b), p_mid
    if stat_type == "z":
        p_mid = z_to_p(stat_val)
        p_a = z_to_p(abs(stat_val) + tol)
        p_b = z_to_p(max(0.0, abs(stat_val) - tol))
        return min(p_a, p_b), max(p_a, p_b), p_mid
    return None


def analyze_statcheck_grim(text: str) -> dict[str, Any]:
    """Run Statcheck NHST recalculation and inline GRIM/GRIMMER checks on text."""
    findings: list[dict[str, Any]] = []
    nhst_records: list[dict[str, Any]] = []

    patterns: list[tuple[str, re.Pattern[str]]] = [
        ("t", _T_RE),
        ("F", _F_RE),
        ("chi2", _CHI2_RE),
        ("r", _R_RE),
        ("z", _Z_RE),
    ]

    for stat_type, pat in patterns:
        for m in pat.finditer(text):
            raw_stat = m.group("stat").replace("−", "-")
            stat_val = float(raw_stat)
            dec = _stat_decimals(raw_stat)
            df1 = float(m.group("df1")) if "df1" in m.groupdict() else (float(m.group("df")) if "df" in m.groupdict() else 0.0)
            df2 = float(m.group("df2")) if "df2" in m.groupdict() else 0.0

            is_ns = bool(m.group("ns"))
            op = (m.group("pop") or "=").replace("≤", "<=").replace("≥", ">=")
            raw_p = m.group("pval")
            reported_p = float(raw_p) if raw_p is not None else None
            p_dec = _stat_decimals(raw_p) if raw_p is not None else 2

            interval = _recalc_interval(stat_type, stat_val, df1, df2, dec)
            if interval is None:
                findings.append(
                    {
                        "detector": "statcheck_grim",
                        "code": "IMPOSSIBLE_TEST_STATISTIC",
                        "severity": "Fatal",
                        "message": f"Impossible {stat_type} test statistic ({raw_stat}) in: {m.group(0).strip()}",
                        "evidence": {"raw": m.group(0).strip(), "stat_type": stat_type, "value": stat_val},
                    }
                )
                continue

            p_low, p_high, p_exact = interval
            consistent, decision_error, detail = _evaluate_p_consistency(
                p_low, p_high, p_exact, op, reported_p, is_ns, p_dec
            )

            rec = {
                "stat_type": stat_type,
                "stat_value": stat_val,
                "df1": df1,
                "df2": df2,
                "reported_op": "ns" if is_ns else op,
                "reported_p": reported_p,
                "recalculated_p": round(p_exact, 6),
                "recalculated_interval": [round(p_low, 6), round(p_high, 6)],
                "consistent": consistent,
                "decision_error": decision_error,
                "raw": m.group(0).strip(),
            }
            nhst_records.append(rec)

            if decision_error:
                findings.append(
                    {
                        "detector": "statcheck_grim",
                        "code": "STATCHECK_DECISION_ERROR",
                        "severity": "Fatal",
                        "message": (
                            f"NHST decision error across p = 0.05: {m.group(0).strip()} "
                            f"recalculates to p = {p_exact:.5f} (range {p_low:.5f}-{p_high:.5f})."
                        ),
                        "evidence": rec,
                    }
                )
            elif not consistent:
                findings.append(
                    {
                        "detector": "statcheck_grim",
                        "code": "STATCHECK_INCONSISTENCY",
                        "severity": "Minor",
                        "message": (
                            f"NHST p-value mismatch: {m.group(0).strip()} "
                            f"recalculates to p = {p_exact:.5f} (range {p_low:.5f}-{p_high:.5f})."
                        ),
                        "evidence": rec,
                    }
                )

    # Automatic inline GRIM / GRIMMER checks on (M = X, SD = Y, n = N)
    grim_checked = 0
    grim_failed = 0
    grimmer_failed = 0
    for m in _GRIM_INLINE_RE.finditer(text):
        mean_str = m.group("mean").replace("−", "-")
        sd_str = m.group("sd")
        n_val = int(m.group("n"))
        g_res = grim_test(mean_str, n_val)
        if g_res["testable"]:
            grim_checked += 1
            if not g_res["consistent"]:
                grim_failed += 1
                findings.append(
                    {
                        "detector": "statcheck_grim",
                        "code": "GRIM_INCONSISTENT",
                        "severity": "Major",
                        "message": (
                            f"GRIM granularity failure: M = {mean_str} is mathematically impossible "
                            f"for integer-scale N = {n_val}."
                        ),
                        "evidence": g_res,
                    }
                )
            else:
                gm_res = grimmer_test(mean_str, sd_str, n_val)
                if gm_res["testable"] and not gm_res["consistent"]:
                    grimmer_failed += 1
                    findings.append(
                        {
                            "detector": "statcheck_grim",
                            "code": "GRIMMER_INCONSISTENT",
                            "severity": "Major",
                            "message": (
                                f"GRIMMER SD granularity failure: M = {mean_str}, SD = {sd_str} "
                                f"is impossible for integer-scale N = {n_val}."
                            ),
                            "evidence": gm_res,
                        }
                    )

    return {
        "detector": "statcheck_grim",
        "metrics": {
            "nhst_checked": len(nhst_records),
            "nhst_decision_errors": sum(1 for r in nhst_records if r["decision_error"]),
            "nhst_inconsistencies": sum(1 for r in nhst_records if not r["consistent"]),
            "grim_checked": grim_checked,
            "grim_failed": grim_failed,
            "grimmer_failed": grimmer_failed,
        },
        "findings": findings,
    }
