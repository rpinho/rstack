#!/usr/bin/env python3
"""Deterministic statistical & numerical integrity scanner for academic papers.

Pure Python 3 standard library (zero external dependencies). Accepts JATS XML
(`.xml`, `.xml.gz`), plain text / Markdown (`.txt`, `.md`), or a directory of
papers. Unifies 9 empirically calibrated detectors:

  1. CI_OUTSIDE / CI_INVERTED / CI_NEGATIVE_RATIO (prose & tables)
  2. STATCHECK_DECISION_ERROR / IMPOSSIBLE_STAT (t, F, chi2, r, z vs p-value)
  3. TABLE_PCT_MISMATCH / PCT_GT_100 / SEX_SUM_EXCEEDS_N / ARM_SUM_MISMATCH
  4. TABLE_2X2_FLIP & INLINE_2X2_FLIP (exact Fisher, Pearson, Yates)
  5. TABLE_MEAN_SD_FLIP (2-arm Student & Welch t-test from summary stats)
  6. TABLE_ANOVA_FLIP (>=3-arm one-way ANOVA F-test from summary stats)
  7. DUPLICATED_COLUMN & DUPLICATED_ROW (copy-paste table blocks)
  8. GRIM_INCOMPATIBLE (integer-scale mean granularity check)
  9. CARLISLE_BASELINE (optional --carlisle: rounding-controlled MC ANOVA + Stouffer Z)

Usage:
  python3 screen_paper.py paper.xml
  python3 screen_paper.py paper.xml.gz --json
  python3 screen_paper.py papers_dir/ --carlisle --json > report.json
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import random
import re
import sys
from collections import Counter
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP
from math import erfc, exp, fsum, lgamma, log, log1p, sqrt
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

# ---------------------------------------------------------------------------
# Pure Python stdlib statistical distributions
# ---------------------------------------------------------------------------

def exact_2x2(a: int, n: int, b: int, m: int) -> dict[str, float]:
    """Exact two-sided Fisher, Pearson chi2, and Yates chi2 p-values for a/n vs b/m."""
    if not (0 <= a <= n and 0 <= b <= m and n * m > 0):
        raise ValueError("invalid 2x2 table")
    s = a + b
    total = n + m
    if s in (0, total):
        return {"fisher": 1.0, "pearson": 1.0, "yates": 1.0}

    def lc(x: int, k: int) -> float:
        return lgamma(x + 1) - lgamma(k + 1) - lgamma(x - k + 1)

    def weight(i: int) -> float:
        return lc(n, i) + lc(m, s - i)

    w0 = weight(a)
    mode = max(0, s - m, min(n, s, int((n + 1) * (s + 1) / (total + 2))))
    peak = weight(mode)
    masses = [weight(i) - peak for i in range(max(0, s - m), min(n, s) + 1)]
    pf = fsum(exp(w) for w in masses if w <= w0 - peak + 1e-8) / fsum(exp(w) for w in masses)
    d = abs(a * m - b * n)
    scale = sqrt(total / (2.0 * n * m * s * (total - s)))
    return {
        "fisher": min(1.0, max(0.0, pf)),
        "pearson": min(1.0, max(0.0, erfc(d * scale))),
        "yates": min(1.0, max(0.0, erfc(max(d - total / 2.0, 0.0) * scale))),
    }


def _beta_cf(a: float, b: float, x: float) -> float:
    def guard(v: float) -> float:
        return v if abs(v) > 1e-300 else 1e-300

    c = 1.0
    d = 1.0 / guard(1.0 - (a + b) * x / (a + 1.0))
    result = d
    for m in range(1, 10001):
        t = a + 2 * m
        for q in (m * (b - m) * x / ((t - 1) * t), -(a + m) * (a + b + m) * x / (t * (t + 1))):
            d = 1.0 / guard(1.0 + q * d)
            c = guard(1.0 + q / c)
            step = d * c
            result *= step
        if abs(step - 1.0) < 2e-14:
            return result
    raise ArithmeticError("beta continued fraction did not converge")


def betainc_reg(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    v = exp(lgamma(a + b) - lgamma(a) - lgamma(b) + a * log(x) + b * log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return v * _beta_cf(a, b, x) / a
    return 1.0 - v * _beta_cf(b, a, 1.0 - x) / b


def gammaincc_reg(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x) = 1 - P(a, x)."""
    if x <= 0.0:
        return 1.0
    if a <= 0.0:
        return 0.0
    if x < a + 1.0:
        # Series representation for P(a, x)
        ap = a
        term = 1.0 / a
        total = term
        for _ in range(1, 10001):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-15:
                break
        p = total * exp(-x + a * log(x) - lgamma(a))
        return max(0.0, min(1.0, 1.0 - p))
    # Lentz continued fraction for Q(a, x)
    fpmin = 1e-300
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b if abs(b) > fpmin else 1.0 / fpmin
    h = d
    for i in range(1, 10001):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    q = exp(-x + a * log(x) - lgamma(a)) * h
    return max(0.0, min(1.0, q))


def z_probability(z: float) -> float:
    return erfc(abs(z) / sqrt(2.0))


def t_probability(t: float, df: float) -> float:
    if df <= 0:
        return 1.0
    x = df / (df + t * t)
    return betainc_reg(df / 2.0, 0.5, x)


def f_probability(f_stat: float, df1: float, df2: float) -> float:
    if f_stat <= 0.0 or df1 <= 0 or df2 <= 0:
        return 1.0
    x = df2 / (df2 + df1 * f_stat)
    return betainc_reg(df2 / 2.0, df1 / 2.0, x)


def chi2_probability(chi2_val: float, df: float) -> float:
    if chi2_val <= 0.0 or df <= 0:
        return 1.0
    return gammaincc_reg(df / 2.0, chi2_val / 2.0)


def norm_isf(p: float) -> float:
    """Inverse survival function of standard normal (Acklam rational approximation)."""
    p = max(1e-15, min(1.0 - 1e-15, p))
    q = 1.0 - p
    # Standard Acklam coefficients for norm_ppf(q)
    a = (-3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02,
         1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00)
    b = (-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02,
         6.680131188771972e01, -1.328068155288572e01)
    c = (-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00,
         -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00)
    d = (7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00,
         3.754408661907416e00)
    plow, phigh = 0.02425, 1.0 - 0.02425
    if q < plow:
        r = sqrt(-2.0 * log(q))
        return (((((c[0] * r + c[1]) * r + c[2]) * r + c[3]) * r + c[4]) * r + c[5]) / (
            ((((d[0] * r + d[1]) * r + d[2]) * r + d[3]) * r) + 1.0
        )
    if q <= phigh:
        r = q - 0.5
        s = r * r
        return (((((a[0] * s + a[1]) * s + a[2]) * s + a[3]) * s + a[4]) * s + a[5]) * r / (
            (((((b[0] * s + b[1]) * s + b[2]) * s + b[3]) * s + b[4]) * s) + 1.0
        )
    r = sqrt(-2.0 * log(1.0 - q))
    return -(((((c[0] * r + c[1]) * r + c[2]) * r + c[3]) * r + c[4]) * r + c[5]) / (
        ((((d[0] * r + d[1]) * r + d[2]) * r + d[3]) * r) + 1.0
    )


def means_2arm(x: float, s: float, n: int, y: float, r: float, m: int) -> dict[str, float]:
    v, w = s * s / n, r * r / m
    df = n + m - 2
    se = sqrt(((n - 1) * s * s + (m - 1) * r * r) / df * (1.0 / n + 1.0 / m))
    wd = (v + w) ** 2 / (v * v / (n - 1) + w * w / (m - 1)) if (v + w) > 0 else df
    t = (x - y) / se if se > 0 else 0.0
    u = (x - y) / sqrt(v + w) if (v + w) > 0 else 0.0
    return {
        "student": t_probability(t, df),
        "welch": t_probability(u, wd),
        "student_t": t,
        "welch_t": u,
        "student_df": float(df),
        "welch_df": float(wd),
    }


def anova_from_summary(groups: list[tuple[float, float, int]]) -> dict[str, float] | None:
    """One-way ANOVA from [(mean, sd, n), ...] with k >= 3 groups."""
    k = len(groups)
    total_n = sum(n for _, _, n in groups)
    if k < 3 or total_n <= k:
        return None
    grand_mean = sum(n * mu for mu, _, n in groups) / total_n
    ss_between = sum(n * (mu - grand_mean) ** 2 for mu, _, n in groups)
    ss_within = sum((n - 1) * (sd ** 2) for _, sd, n in groups)
    df1 = k - 1
    df2 = total_n - k
    if ss_within <= 0:
        return None
    f_stat = (ss_between / df1) / (ss_within / df2)
    return {
        "f_stat": f_stat,
        "df1": float(df1),
        "df2": float(df2),
        "anova_p": f_probability(f_stat, df1, df2),
    }


def grim_possible(mean_str: str, n: int) -> bool:
    """Return True if mean_str is consistent with an integer sum divided by n.

    Uses exact Decimal arithmetic under both ROUND_HALF_UP and ROUND_HALF_EVEN.
    Only meaningful when n < 10^dec (otherwise every decimal is achievable).
    """
    s = mean_str.strip()
    if "." not in s or n <= 0:
        return True
    dec = len(s.split(".", 1)[1])
    if dec == 0 or n >= 10 ** dec:
        return True
    target = Decimal(s)
    quant = Decimal(10) ** (-dec)
    approx_k = int(round(float(target) * n))
    for k in range(approx_k - 2, approx_k + 3):
        frac = Decimal(k) / Decimal(n)
        if frac.quantize(quant, rounding=ROUND_HALF_UP) == target:
            return True
        if frac.quantize(quant, rounding=ROUND_HALF_EVEN) == target:
            return True
    return False


# ---------------------------------------------------------------------------
# Text & JATS XML normalization
# ---------------------------------------------------------------------------

SUP_MAP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+")
RE_UNI_SUP = re.compile(r"([⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+)")

SYNONYM_HEADERS = {
    frozenset(("tpr", "recall")),
    frozenset(("tpr", "sensitivity")),
    frozenset(("recall", "sensitivity")),
    frozenset(("ppv", "precision")),
    frozenset(("tnr", "specificity")),
}

ADJ_KEYWORDS = re.compile(
    r"\b(bonferroni|fdr|holm|tukey|dunn|benjamini|hochberg|"
    r"adjusted\s+p(?:-?value)?|p[- ]?value\s+adjust\w*|multiple[- ](?:testing|comparison)\s+correct\w*|"
    r"padj|p_adj|p-adj|q-val\w*|sidak|scheffe|games-howell|permut\w*|bootstrap\w*|"
    r"satterthwaite|kenward|geisser|huynh|feldt|welch|mixed[- ]effect|lmer|glmer|lmm)\b",
    re.I,
)
ONE_TAIL_KW = re.compile(r"\b(one[- ]tail\w*|one[- ]sid\w*|directional)\b", re.I)

COLLINEAR_FAMILIES = [
    ("anthro", re.compile(r"\bweight\b|\bheight\b|\bbmi\b|\bbody\s*mass|\bwaist\b|\bhip\b|\bbsa\b", re.I)),
    ("bp", re.compile(r"\bsbp\b|\bdbp\b|\bmap\b|systolic|diastolic|blood\s*pressure|pulse\s*pressure", re.I)),
    ("lipid", re.compile(r"cholesterol|\bldl\b|\bhdl\b|triglyceride|non-hdl|apo\s*b", re.I)),
    ("heme", re.compile(r"hemoglobin|haemoglobin|hematocrit|haematocrit|\brbc\b|red\s*blood|\bmcv\b|\bmch\b", re.I)),
    ("liver", re.compile(r"\bast\b|\balt\b|\bggt\b|bilirubin|alkaline\s*phosphatase|transaminase", re.I)),
]

INTEGER_SCALE_RE = re.compile(
    r"\b(MMSE|MoCA|BDI(?:-II)?|PHQ-?9|GAD-?7|HAM-?D|HDRS|MADRS|PANSS|NIHSS|"
    r"APACHE(?:\s*II)?|SOFA|GCS|Glasgow\s+Coma|KPS|ECOG|Barthel|mRS|UPDRS)\b",
    re.I,
)


def _strip_namespaces(root: ET.Element) -> ET.Element:
    """Strip XML namespace URIs in-place so JATS XPath queries work on namespaced XML."""
    for elem in root.iter():
        if isinstance(elem.tag, str) and "}" in elem.tag:
            elem.tag = elem.tag.split("}", 1)[1]
    return root


def norm(s: str) -> str:
    s = s.translate(str.maketrans("−–—‐‑﹣，％", "------,%"))
    s = s.replace("\xa0", " ").replace("\u2009", " ").replace("\u202f", " ").replace("\u200b", "").replace("\u00ad", "")
    s = RE_UNI_SUP.sub(lambda m: f"^{m.group(1).translate(SUP_MAP)}", s)
    return re.sub(r"\s+", " ", s).strip()


def txt(e: ET.Element | None) -> str:
    return " ".join("".join(e.itertext()).replace("\u200b", "").replace("\u00ad", "").split()) if e is not None else ""


def elem_to_stat_text(elem: ET.Element) -> str:
    """Convert JATS XML subtree to text while preserving <sup> scientific notation and <sub> df."""
    parts: list[str] = []

    def walk(node: ET.Element) -> None:
        tag = node.tag.split("}")[-1] if isinstance(node.tag, str) else ""
        if tag in ("ref-list", "back", "table-wrap-foot", "tex-math", "mml:math", "math"):
            if node.tail:
                parts.append(node.tail)
            return
        if tag == "sup":
            inner = "".join(node.itertext()).strip().replace("\u2212", "-").replace("\u2013", "-").strip()
            prev = "".join(parts[-2:]) if parts else ""
            if re.search(r"10\s*$", prev):
                parts.append(f"^{inner}")
            elif inner == "2" and re.search(r"[χΧXx]\s*$", prev):
                parts.append("2")
            else:
                parts.append(f"^{inner}")
            if node.tail:
                parts.append(node.tail)
            return
        if tag == "sub":
            inner = "".join(node.itertext()).strip()
            prev = "".join(parts[-2:]) if parts else ""
            if re.search(r"(?:\b[tFrz]|χ2|X2)\s*$", prev) and re.match(r"^\d+(\.\d+)?(\s*,\s*\d+(\.\d+)?)?$", inner):
                parts.append(f"({inner})")
            else:
                parts.append(f"_{inner}")
            if node.tail:
                parts.append(node.tail)
            return
        if node.text:
            parts.append(node.text)
        for child in node:
            walk(child)
        if tag in ("p", "sec", "title", "caption", "tr", "td", "th", "abstract"):
            parts.append(" ")
        if node.tail:
            parts.append(node.tail)

    walk(elem)
    return norm("".join(parts))


# ---------------------------------------------------------------------------
# Regex patterns for all detectors
# ---------------------------------------------------------------------------

NUM = r"[+\-]?(?:\d+(?:\.\d+)?|\.\d+)"
PVAL_RE = r"(?P<op>[<>=≤≥]?)\s*(?P<p>0?\.\d+|[01](?:\.0+)?)(?![\d.]*\d)(?!\s*(?:[×xX\*]\s*10|[eE][+-]?\d))"
RATIO_RE = (
    r"(?:\b(?:a?HR|a?OR|a?RR|sHR|IRR)\b|(?i:\bEXP\(B\))|"
    r"(?i:\b(?:subdistribution\s+HR|adjusted\s+(?:HR|OR|RR)|hazard\s+ratio|odds\s+ratio|"
    r"risk\s+ratio|relative\s+risk|adjusted\s+odds\s+ratio|adjusted\s+hazard\s+ratio)\b))"
)

# Prose ratio CI: case-sensitive short abbreviations (so English 'or' never matches 'OR'),
# optional bracketed abbreviation like 'hazard ratio [HR]', and negative signs on bounds.
CI_RATIO_PROSE_RE = re.compile(
    r"(\b(?:a?HR|a?OR|a?RR|sHR|IRR)\b|(?i:\bEXP\(B\))|"
    r"(?i:\b(?:subdistribution\s+HR|adjusted\s+(?:HR|OR|RR)|hazard\s+ratio|odds\s+ratio|"
    r"risk\s+ratio|relative\s+risk|adjusted\s+odds\s+ratio|adjusted\s+hazard\s+ratio)\b))"
    r"(?:\s*[\(\[](?:a?HR|a?OR|a?RR|sHR|IRR)[\)\]])?"
    r"\s*(?:\(95\s*%\s*CI\))?\s*(?:(?i:of|was|is)|[=:,])?\s*([+\-]?(?:\d+(?:\.\d+)?|\.\d+))"
    r"[ ,;:\[(]+(?:(?i:95\s*%\s*(?:CI|confidence\s+interval))[ ,;:=\[(]*)?"
    r"([+\-]?(?:\d+(?:\.\d+)?|\.\d+))\s*(?:-|(?i:to)|,)\s*([+\-]?(?:\d+(?:\.\d+)?|\.\d+))(?!\s*[eE][+-]?\d)"
)

# Prose percentage / rate / difference CI: e.g. "94% (95% CI, 84 to 89)" or "0.04% (95% CI 2.3%, 2.4%)"
CI_PCT_PROSE_RE = re.compile(
    r"(?<![\d.])([+\-]?\d+(?:\.\d+)?)\s*%\s*[\(\[]\s*95\s*%\s*(?:CI|confidence\s+interval)\s*[,:;=\s]*"
    r"([+\-]?\d+(?:\.\d+)?)\s*(%?)\s*(?:to|,|-)\s*([+\-]?\d+(?:\.\d+)?)\s*(%?)\s*[\)\]]",
    re.I,
)

INLINE_2X2_RE = re.compile(
    r"(?<![\d./])(\d+)\s*/\s*(\d+)(?![\d/])[^;:!?/]{0,65}?\b(?:vs\.?|versus|compared\s+(?:with|to))\s+"
    r"[^;:!?/]{0,40}?(?<![\d./])(\d+)\s*/\s*(\d+)(?![\d/])[^/!?]{0,90}?\bp\s*(?:[- ]?value)?\s*"
    + PVAL_RE,
    re.I,
)

# Statcheck patterns
STAT_NUM = r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|[+-]?\.\d+"
DF_NUM = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
P_NUM = (
    r"(?:"
    r"\d+(?:\.\d+)?\s*[×xX\*]\s*10\^\{?[+-]?\d+\}?"
    r"|10\^\{?[+-]?\d+\}?"
    r"|\d+(?:\.\d+)?[eE][+-]?\d+"
    r"|[+-]?(?:0?\.\d+|\d+(?:\.\d+)?)(?!\s*[×xX\*]\s*10|\s*[eE][+-]?\d)(?!\d)"
    r")"
)
SEP_TO_P = rf"[,;]\s*(?:[^,;()\.]{{1,30}}[,;]\s*)?[pP]\s*([=<>≤≥])\s*({P_NUM})"

RE_T = re.compile(rf"(?<![A-Za-z0-9_])t\s*\(\s*({DF_NUM})\s*\)\s*=\s*({STAT_NUM})\s*{SEP_TO_P}")
RE_T_DF = re.compile(rf"(?<![A-Za-z0-9_])t\s*=\s*({STAT_NUM})\s*[,;]\s*d\.?f\.?\s*=\s*({DF_NUM})\s*[,;]\s*[pP]\s*([=<>≤≥])\s*({P_NUM})")
RE_F = re.compile(rf"(?<![A-Za-z0-9_])F\s*\(\s*({DF_NUM})\s*,\s*({DF_NUM})\s*\)\s*=\s*({STAT_NUM})\s*{SEP_TO_P}")
RE_CHI2 = re.compile(rf"(?<![A-Za-z0-9_])(?:χ2|Χ2|chi2|χ\^2|Χ\^2|X2|X\^2)\s*\(\s*({DF_NUM})(?:\s*,\s*[Nn]\s*=\s*\d+)?\s*\)\s*=\s*({STAT_NUM})\s*{SEP_TO_P}")
RE_CHI2_DF = re.compile(rf"(?<![A-Za-z0-9_])(?:χ2|Χ2|chi2|χ\^2|Χ\^2|X2|X\^2)\s*=\s*({STAT_NUM})\s*[,;]\s*d\.?f\.?\s*=\s*({DF_NUM})\s*[,;]\s*[pP]\s*([=<>≤≥])\s*({P_NUM})")
RE_R = re.compile(rf"(?<![A-Za-z0-9_])r\s*\(\s*({DF_NUM})\s*\)\s*=\s*([+-]?\d*\.?\d+)\s*{SEP_TO_P}")
RE_Z = re.compile(rf"(?<![A-Za-z0-9_])[zZ]\s*=\s*([+-]?\d+\.\d+)\s*[,;]\s*[pP]\s*([=<>≤≥])\s*({P_NUM})")


# ---------------------------------------------------------------------------
# Table parsing helpers
# ---------------------------------------------------------------------------

def _safe_span(raw: str | None, cap: int = 100) -> int:
    try:
        v = int(str(raw or "1").strip())
        return max(1, min(cap, v))
    except (ValueError, TypeError):
        return 1


def grid(table: ET.Element):
    pending: dict[int, tuple[int, str]] = {}
    for tr in table.findall(".//tr"):
        row: dict[int, str] = {}
        for col, (left, val) in list(pending.items()):
            row[col] = val
            if left == 1:
                del pending[col]
            else:
                pending[col] = (left - 1, val)
        i = 0
        for x in tr:
            if x.tag not in ("th", "td"):
                continue
            while i in row:
                i += 1
            cspan = _safe_span(x.get("colspan"), cap=100)
            rspan = _safe_span(x.get("rowspan"), cap=100)
            cell_txt = txt(x)
            for _ in range(cspan):
                row[i] = cell_txt
                if rspan > 1:
                    pending[i] = (rspan - 1, cell_txt)
                i += 1
        yield [row.get(j, "") for j in range(max(row, default=-1) + 1)]


def header(t: ET.Element) -> list[str]:
    thead = t.find("thead")
    h = list(grid(thead)) if thead is not None else list(grid(t))[:1]
    return [
        " ".join(dict.fromkeys(r[i] for r in h if len(r) > i)).strip()
        for i in range(max(map(len, h), default=0))
    ]


def parse_sample_size(s: str) -> int | None:
    s_clean = norm(s)
    # Support multiplicative denominators like "n = 17 × 7" (patient-days)
    m_mul = re.search(r"(?i)\bn\.?\s*[:=]\s*(\d+)\s*[×x\*]\s*(\d+)", s_clean)
    if m_mul:
        val = int(m_mul.group(1)) * int(m_mul.group(2))
        return val if val > 1 else None
    # Support "n = 18 201" (space thousands separator) or "n = 18,201" or "(N=44)"
    m = re.search(r"(?i)(?:\bn|(?<=\d)n|(?<=\))n|(?<=[a-z])n(?=\s*=))\.?\s*[:=]?\s*(\d{1,3}(?:[,\s]\d{3})+|\d+)", s_clean)
    if m:
        val = int(re.sub(r"[,\s]", "", m.group(1)))
        return val if val > 1 else None
    return None


def countval(s: str) -> tuple[int, float] | None:
    s_clean = norm(s)
    m = re.fullmatch(r"(\d{1,3}(?:[,\s]\d{3})+|\d+)\s*\(\s*(\d+(?:\.\d+)?)\s*%?\s*\)\s*[*a-z†‡]*", s_clean)
    if m:
        return int(re.sub(r"[,\s]", "", m.group(1))), float(m.group(2))
    return None


def meanval_raw(s: str) -> tuple[float, float, str] | None:
    s_clean = norm(s)
    m = re.fullmatch(r"(" + NUM + r")\s*(?:±|\+/-|\()\s*(" + NUM + r")\s*\)?\s*[a-z*†‡#]*", s_clean)
    if m and float(m.group(2)) >= 0:
        return float(m.group(1)), float(m.group(2)), m.group(1)
    return None


def pvalue(s: str) -> tuple[str, float] | None:
    m = re.fullmatch(r"\s*(?:p\s*)?([=<>≤≥]?)\s*(" + NUM + r")\s*[a-z*†‡#§¶⁎]*", norm(s), re.I)
    if m and 0.0 <= float(m.group(2)) <= 1.0:
        op = m.group(1).replace("≤", "<").replace("≥", ">")
        return op, float(m.group(2))
    return None


def is_flip(p: tuple[str, float], ps: list[float], cut: float) -> bool:
    op, v = p
    return (op != ">" and (v < 0.05 or (op == "<" and v == 0.05)) and min(ps) > cut) or (
        op != "<" and (v > cut or (op == ">" and v == cut)) and max(ps) < 0.01
    )


def check_ci_values(est: float, lo: float, hi: float, is_ratio: bool = True) -> str | None:
    """Return reason code if (est, lo, hi) is impossible, else None."""
    if is_ratio and (lo < 0.0 or hi < 0.0):
        return "CI_NEGATIVE_RATIO"
    if lo > hi + 1e-10:
        return "CI_INVERTED"
    if lo <= hi and (est < lo - 0.015 - 1e-10 or est > hi + 0.015 + 1e-10):
        return "CI_OUTSIDE"
    return None


# ---------------------------------------------------------------------------
# Statcheck detector
# ---------------------------------------------------------------------------

def _parse_num(num_str: str) -> float:
    return float(num_str.replace(",", "").strip())


def _count_decimals(num_str: str) -> int:
    s = num_str.replace(",", "").strip()
    return len(s.split(".")[1]) if "." in s else 0


def _parse_p_value(p_str: str) -> tuple[float | None, int]:
    s = p_str.strip()
    m = re.match(r"^(\d+(?:\.\d+)?)\s*[×xX\*]\s*10\^\{?([+-]?\d+)\}?$", s)
    if m:
        exp_i = int(m.group(2))
        if exp_i > 300:
            return None, 0
        val = 0.0 if exp_i < -300 else float(m.group(1)) * (10.0 ** exp_i)
        dec = len(m.group(1).split(".")[1]) if "." in m.group(1) else 0
        return val, max(6, abs(exp_i) + dec)
    m = re.match(r"^10\^\{?([+-]?\d+)\}?$", s)
    if m:
        exp_i = int(m.group(1))
        if exp_i > 300:
            return None, 0
        val = 0.0 if exp_i < -300 else 10.0 ** exp_i
        return val, max(6, abs(exp_i))
    m = re.match(r"^(\d+(?:\.\d+)?)[eE]([+-]?\d+)$", s)
    if m:
        exp_i = int(m.group(2))
        if exp_i > 300:
            return None, 0
        val = 0.0 if exp_i < -300 else float(s)
        return val, max(6, abs(exp_i) + 2)
    m = re.match(r"^([+-]?(?:\d+(?:\.\d+)?|\.\d+))$", s)
    if m:
        val = float(s)
        dec = len(s.split(".")[1]) if "." in s else 0
        return val, dec
    return None, 0


def _calc_p_bounds(stat_type: str, df1: float | None, df2: float | None, val: float, dec: int):
    eps = 0.5 * (10.0 ** (-dec))
    lo, hi = val - eps, val + eps
    if stat_type == "t" and df1 is not None:
        p_ex = t_probability(val, df1)
        max_abs = max(abs(lo), abs(hi))
        min_abs = 0.0 if (lo <= 0 <= hi) else min(abs(lo), abs(hi))
        p_min, p_max = t_probability(max_abs, df1), t_probability(min_abs, df1)
        return p_ex, p_min, p_max, p_min / 2.0, p_max / 2.0
    if stat_type == "F" and df1 is not None and df2 is not None:
        if val < 0:
            return None, None, None, None, None
        p_ex = f_probability(val, df1, df2)
        p_min = f_probability(max(0.0, hi), df1, df2)
        p_max = f_probability(max(0.0, lo), df1, df2)
        return p_ex, p_min, p_max, p_min, p_max
    if stat_type == "chi2" and df1 is not None:
        if val < 0:
            return None, None, None, None, None
        p_ex = chi2_probability(val, df1)
        p_min = chi2_probability(max(0.0, hi), df1)
        p_max = chi2_probability(max(0.0, lo), df1)
        return p_ex, p_min, p_max, p_min, p_max
    if stat_type == "r" and df1 is not None:
        if abs(val) > 1.0 or df1 < 1:
            return None, None, None, None, None
        def r_to_p(rv: float) -> float:
            rv = max(-0.999999999, min(0.999999999, rv))
            tval = abs(rv) * sqrt(df1 / (1.0 - rv * rv))
            return t_probability(tval, df1)
        p_ex = r_to_p(val)
        max_abs = min(0.999999999, max(abs(lo), abs(hi)))
        min_abs = 0.0 if (lo <= 0 <= hi) else min(abs(lo), abs(hi))
        p_min, p_max = r_to_p(max_abs), r_to_p(min_abs)
        return p_ex, p_min, p_max, p_min / 2.0, p_max / 2.0
    if stat_type == "z":
        p_ex = z_probability(val)
        max_abs = max(abs(lo), abs(hi))
        min_abs = 0.0 if (lo <= 0 <= hi) else min(abs(lo), abs(hi))
        p_min, p_max = z_probability(max_abs), z_probability(min_abs)
        return p_ex, p_min, p_max, p_min / 2.0, p_max / 2.0
    return None, None, None, None, None


def scan_statcheck(text: str, paper_id: str, stats: Counter) -> list[dict[str, Any]]:
    flags: list[dict[str, Any]] = []
    seen_spans: set[tuple[int, int]] = set()

    def eval_match(stat_type: str, df1: float | None, df2: float | None, val_s: str, p_op: str, p_s: str, m: re.Match) -> None:
        span = (m.start(), m.end())
        if span in seen_spans:
            return
        seen_spans.add(span)
        val = _parse_num(val_s)
        dec = _count_decimals(val_s)
        rep_p, _ = _parse_p_value(p_s)
        if rep_p is None:
            return
        if (df1 is not None and df1 <= 0) or (df2 is not None and df2 <= 0):
            return
        tail_after = text[m.end() : m.end() + 16]
        if re.match(r"^\s*(?:[×xX\*]\s*10|[eE][+-]?\d)", tail_after):
            return
        ctx = text[max(0, m.start() - 180) : min(len(text), m.end() + 180)]
        if stat_type == "z":
            pre = text[max(0, m.start() - 40) : m.start()]
            if re.search(r"\b[xy]\s*=", pre, re.I) or re.search(r"\b(?:redshift|mni|talairach|coord(?:inate)?s?|altitude|z-?score)\b", ctx, re.I):
                return
        stats["statcheck_tests"] += 1

        if rep_p > 1.0 or rep_p < 0.0:
            flags.append({
                "paper_id": paper_id, "detector": "IMPOSSIBLE_STAT", "stat_type": stat_type,
                "quote": m.group(0), "reason": f"Reported p={rep_p} outside [0, 1]",
            })
            return
        if stat_type == "r" and abs(val) > 1.0:
            flags.append({
                "paper_id": paper_id, "detector": "IMPOSSIBLE_STAT", "stat_type": stat_type,
                "quote": m.group(0), "reason": f"Reported |r|={abs(val)} > 1.0",
            })
            return
        if stat_type in ("F", "chi2") and val < 0:
            flags.append({
                "paper_id": paper_id, "detector": "IMPOSSIBLE_STAT", "stat_type": stat_type,
                "quote": m.group(0), "reason": f"Negative {stat_type}={val}",
            })
            return

        p_ex, p_2t_min, p_2t_max, p_1t_min, _ = _calc_p_bounds(stat_type, df1, df2, val, dec)
        if p_ex is None or math.isnan(p_ex):
            return
        rep_sig = (p_op in ("=", "<", "≤") and rep_p < 0.05) or (p_op == "<" and rep_p == 0.05)
        rep_nonsig = (p_op in ("=", ">", "≥") and rep_p > 0.05) or (p_op == ">" and rep_p == 0.05)

        if rep_sig and p_2t_min >= 0.05 and (p_ex - rep_p) >= 0.015:
            one_tail_explains = (p_1t_min < 0.05) and (stat_type in ("t", "r", "z"))
            if one_tail_explains and ONE_TAIL_KW.search(ctx):
                return
            flags.append({
                "paper_id": paper_id,
                "detector": "STATCHECK_DECISION_ERROR",
                "subtype": "GROSS_SIG_TO_NONSIG",
                "stat_type": stat_type,
                "df1": df1, "df2": df2, "stat_val": val,
                "reported_p": f"{p_op} {rep_p}",
                "recomputed_p": round(p_ex, 6),
                "even_one_tailed_nonsig": bool(p_1t_min >= 0.05),
                "quote": m.group(0),
            })
        elif rep_nonsig and p_2t_max < 0.05 and (rep_p - p_ex) >= 0.015:
            if ADJ_KEYWORDS.search(ctx):
                return
            flags.append({
                "paper_id": paper_id,
                "detector": "STATCHECK_DECISION_ERROR",
                "subtype": "GROSS_NONSIG_TO_SIG",
                "stat_type": stat_type,
                "df1": df1, "df2": df2, "stat_val": val,
                "reported_p": f"{p_op} {rep_p}",
                "recomputed_p": round(p_ex, 6),
                "quote": m.group(0),
            })

    for m in RE_T.finditer(text):
        eval_match("t", _parse_num(m.group(1)), None, m.group(2), m.group(3), m.group(4), m)
    for m in RE_T_DF.finditer(text):
        eval_match("t", _parse_num(m.group(2)), None, m.group(1), m.group(3), m.group(4), m)
    for m in RE_F.finditer(text):
        eval_match("F", _parse_num(m.group(1)), _parse_num(m.group(2)), m.group(3), m.group(4), m.group(5), m)
    for m in RE_CHI2.finditer(text):
        eval_match("chi2", _parse_num(m.group(1)), None, m.group(2), m.group(3), m.group(4), m)
    for m in RE_CHI2_DF.finditer(text):
        eval_match("chi2", _parse_num(m.group(2)), None, m.group(1), m.group(3), m.group(4), m)
    for m in RE_R.finditer(text):
        eval_match("r", _parse_num(m.group(1)), None, m.group(2), m.group(3), m.group(4), m)
    for m in RE_Z.finditer(text):
        eval_match("z", None, None, m.group(1), m.group(2), m.group(3), m)
    return flags


# ---------------------------------------------------------------------------
# Carlisle-Stouffer baseline randomization check (opt-in)
# ---------------------------------------------------------------------------

def carlisle_mc_anova_p(mean_strs: list[str], sd_strs: list[str], ns: list[int], seed_key: str, m_draws: int = 1000) -> float:
    means = [float(x) for x in mean_strs]
    sds = [float(x) for x in sd_strs]
    d_means = [len(x.split(".")[1]) if "." in x else 0 for x in mean_strs]
    d_sds = [len(x.split(".")[1]) if "." in x else 0 for x in sd_strs]
    k = len(ns)
    total_n = sum(ns)
    mu0 = sum(n * mu for n, mu in zip(ns, means)) / total_n
    sigma_p2 = sum((n - 1) * (sd ** 2) for n, sd in zip(ns, sds)) / (total_n - k)
    sigma_p = sqrt(max(sigma_p2, 1e-30))

    def f_calc(ms: list[float], ss: list[float]) -> float:
        g = sum(n * mu for n, mu in zip(ns, ms)) / total_n
        msb = sum(n * (mu - g) ** 2 for n, mu in zip(ns, ms)) / (k - 1)
        msw = sum((n - 1) * (sd ** 2) for n, sd in zip(ns, ss)) / (total_n - k)
        return msb / msw if msw > 0 else 0.0

    f_obs = f_calc(means, sds)
    seed = int.from_bytes(hashlib.sha256(seed_key.encode("utf-8")).digest()[:8], "little")
    rng = random.Random(seed)
    tol = 1e-12 * max(1.0, abs(f_obs))
    greater = 0
    equal = 0
    for _ in range(m_draws):
        sim_m = [round(rng.gauss(mu0, sigma_p / sqrt(n)), dm) for n, dm in zip(ns, d_means)]
        sim_s = []
        for n, ds in zip(ns, d_sds):
            chi2_val = 2.0 * rng.gammavariate((n - 1) / 2.0, 1.0)
            min_sd = 0.5 * (10.0 ** (-ds))
            sim_s.append(max(round(sigma_p * sqrt(chi2_val / (n - 1)), ds), min_sd))
        f_sim = f_calc(sim_m, sim_s)
        if f_sim > f_obs + tol:
            greater += 1
        elif abs(f_sim - f_obs) <= tol:
            equal += 1
    return (greater + rng.random() * (equal + 1.0)) / (m_draws + 1.0)


# ---------------------------------------------------------------------------
# Main JATS XML & plain-text screening engine
# ---------------------------------------------------------------------------

def scan_prose_text(text: str, paper_id: str, stats: Counter, para_idx: int = 0) -> list[dict[str, Any]]:
    flags: list[dict[str, Any]] = []
    line = norm(text)

    # D1a: Ratio CIs in prose
    for m in CI_RATIO_PROSE_RE.finditer(line):
        m_low = m.group(0).lower()
        if "95" not in m_low or ("ci" not in m_low and "confidence interval" not in m_low):
            continue
        try:
            est, lo, hi = float(m.group(2)), float(m.group(3)), float(m.group(4))
        except ValueError:
            continue
        stats["ci_checked"] += 1
        reason = check_ci_values(est, lo, hi, is_ratio=True)
        if reason:
            flags.append({
                "paper_id": paper_id, "detector": reason, "location": "prose",
                "paragraph": para_idx, "metric": m.group(1),
                "values": [est, lo, hi], "quote": m.group(0),
            })

    # D1b: Percentage / difference CIs in prose
    for m in CI_PCT_PROSE_RE.finditer(line):
        try:
            est, lo, hi = float(m.group(1)), float(m.group(2)), float(m.group(4))
        except ValueError:
            continue
        bounds_have_pct = bool(m.group(3) or m.group(5))
        # Guard against different scales (e.g. "50% (95% CI 0.45-0.55)" without % on bounds)
        if not bounds_have_pct and abs(est) > 2.0 and max(abs(lo), abs(hi)) <= 1.0:
            continue
        stats["ci_checked"] += 1
        reason = check_ci_values(est, lo, hi, is_ratio=False)
        if reason:
            flags.append({
                "paper_id": paper_id, "detector": reason, "location": "prose_pct",
                "paragraph": para_idx, "values": [est, lo, hi], "quote": m.group(0),
            })

    # D4b: Inline 2x2 p-value flips
    for m in INLINE_2X2_RE.finditer(re.sub(r"(?<=\d)·(?=\d)", ".", line)):
        if re.search(r"\.\s+[A-Z][a-z]|\bp\s*[=<>].+\bp\s*[=<>]|μg|\bmg\b", m.group(0)):
            continue
        a, n, b, mm = (int(m.group(j)) for j in range(1, 5))
        if not (min(n, mm) > 0 and 0 <= a <= n and 0 <= b <= mm and 0 < a + b < n + mm):
            continue
        stats["inline_comparisons"] += 1
        pv = exact_2x2(a, n, b, mm)
        op = m.group("op").replace("≤", "<").replace("≥", ">")
        val = float(m.group("p"))
        if is_flip((op, val), [pv["fisher"], pv["pearson"], pv["yates"]], 0.12):
            flags.append({
                "paper_id": paper_id, "detector": "INLINE_2X2_FLIP",
                "paragraph": para_idx, "counts": [a, n, b, mm],
                "printed_p": f"{op}{val}", "tests": pv, "quote": m.group(0),
            })

    return flags


def scan_xml(
    root: ET.Element,
    paper_id: str,
    enable_carlisle: bool = False,
    stats: Counter | None = None,
    enable_ctgov: bool = False,
    ctgov_fixtures: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    _strip_namespaces(root)
    if stats is None:
        stats = Counter()
    flags: list[dict[str, Any]] = []
    _script_dir = str(Path(__file__).resolve().parent)
    if _script_dir not in sys.path:
        sys.path.insert(0, _script_dir)

    # 1. Prose CI & inline 2x2 checks (preserve prose even when <p> embeds a <table-wrap>)
    for pi, p in enumerate(root.findall(".//abstract//p") + root.findall(".//body//p")):
        if p.find(".//table") is not None:
            parts_p: list[str] = [p.text or ""]
            for ch in p:
                if ch.tag not in ("table", "table-wrap"):
                    parts_p.append(txt(ch))
                if ch.tail:
                    parts_p.append(ch.tail)
            p_text = " ".join(" ".join(parts_p).split())
            if p_text:
                flags.extend(scan_prose_text(p_text, paper_id, stats, para_idx=pi))
            continue
        flags.extend(scan_prose_text(txt(p), paper_id, stats, para_idx=pi))

    # 2. Full-text Statcheck (preserving <sup>/<sub>) & Tortured-Phrase paper-mill check
    stat_chunks = []
    for node in root.iter():
        tag = node.tag.split("}")[-1] if isinstance(node.tag, str) else ""
        if tag in ("abstract", "body"):
            stat_chunks.append(elem_to_stat_text(node))
    if stat_chunks:
        full_prose = " ".join(stat_chunks)
        flags.extend(scan_statcheck(full_prose, paper_id, stats))
        import screen_papermill
        flags.extend(screen_papermill.scan_tortured_phrases(full_prose, paper_id))

    # 3. Table checks
    seen_rows: dict[tuple[str, ...], tuple[int, int, str]] = {}
    for ti, w in enumerate(root.findall(".//table-wrap")):
        cap = txt(w.find("caption"))
        note = txt(w.find("table-wrap-foot"))
        lbl = txt(w.find("label"))
        t = w.find(".//table")
        if t is None:
            continue
        stats["tables"] += 1
        h = header(t)
        rows = list(grid(t))
        context = norm(" ".join([cap, *h, note]))
        sd = bool(re.search(r"\bSDs?\b|standard\s+deviations?", context, re.I)) and not re.search(
            r"\bSEMs?\b|\bSE\b|standard\s+error", context, re.I
        )
        iqr_or_sem = bool(re.search(r"\bIQR\b|\binterquartile\b|\bmedian\b|\bSEMs?\b|\bSE\b|standard\s+error", context, re.I))
        pct_ctx = "%" in context
        ns = {i: parse_sample_size(s) for i, s in enumerate(h) if parse_sample_size(s)}
        totals = [i for i in ns if re.search(r"\b(overall|all|total|combined)\b", h[i], re.I)]
        arms = [i for i in ns if i not in totals]
        ps = [i for i, s in enumerate(h) if re.search(r"(?i)(?:^|\W)p(?:[a-e]?\b|value)", norm(s))]

        def add(kind: str, **values: Any) -> None:
            flags.append({"paper_id": paper_id, "detector": kind, "table": ti, "label": lbl, "headers": h, **values})

        # D3a: Arm sum mismatch against Total column
        if len(arms) >= 2 and len(totals) == 1 and sum(ns[i] for i in arms) != ns[totals[0]]:
            # Guard against duplicate subheader totals
            if len({h[i] for i in arms}) == len(arms):
                add("ARM_SUM_MISMATCH", sizes=ns)

        # D7a: Duplicated numeric columns (use tbody when present so multi-row thead headers never mask exact column copies)
        tbody = t.find("tbody")
        dup_rows = list(grid(tbody)) if tbody is not None else (rows[1:] if len(rows) > 1 else rows)
        if len(dup_rows) >= 3:
            col_sigs: dict[tuple[str, ...], int] = {}
            for c_idx in range(1, len(h)):
                vals = [norm(r[c_idx]) for r in dup_rows if c_idx < len(r)]
                num_vals = [v for v in vals if re.search(r"\d[.±(]|\d\s+[(±]", v) or re.fullmatch(r"[+\-]?\d+(?:\.\d+)?", v)]
                if len(num_vals) >= 3 and len(set(num_vals)) >= 3:
                    sig = tuple(vals)
                    if sig in col_sigs:
                        prev_idx = col_sigs[sig]
                        if frozenset((h[prev_idx].lower().strip(), h[c_idx].lower().strip())) not in SYNONYM_HEADERS:
                            add("DUPLICATED_COLUMN", columns=[prev_idx, c_idx], n_numeric_cells=len(num_vals))
                    else:
                        col_sigs[sig] = c_idx

        # Track Male / Female rows for sex-sum verification across ALL columns with N
        male_row: list[str] | None = None
        female_row: list[str] | None = None
        # Track baseline continuous rows for optional Carlisle-Stouffer
        carlisle_rows: list[tuple[str, list[str], list[str]]] = []

        # Precompute per-column count(%) consistency so we only flag genuine % errors in general columns
        col_pct_ok_count: Counter = Counter()
        col_pct_total_count: Counter = Counter()
        for row in rows[1:]:
            if not row:
                continue
            for ci, n_col in ns.items():
                if ci < len(row):
                    cv = countval(row[ci])
                    if cv and (pct_ctx or "%" in row[ci] or "%" in row[0]):
                        col_pct_total_count[ci] += 1
                        if cv[0] <= n_col and cv[1] <= 100.0 and abs(100.0 * cv[0] / n_col - cv[1]) <= 1.5:
                            col_pct_ok_count[ci] += 1

        for ri, row in enumerate(rows):
            if not row:
                continue
            row_lbl = norm(row[0]) if row else ""
            row_lbl_low = row_lbl.lower()

            if re.fullmatch(r"(?:male|men|boys)(?:,?\s*n\s*\(%\)|\s*\([^)]*\))?[:,\s]*", row_lbl_low):
                male_row = row
            elif re.fullmatch(r"(?:female|women|girls)(?:,?\s*n\s*\(%\)|\s*\([^)]*\))?[:,\s]*", row_lbl_low):
                female_row = row

            # D7b: Duplicated numeric rows
            sig = tuple(x for x in row if re.search(r"\d[.±(]|\d\s+[(±]", x))
            if len(sig) >= 2 and len(set(sig)) > 1 and len("".join(sig)) >= 14 and re.search("[1-9]", str(sig)):
                if sig in seen_rows and seen_rows[sig][2] != row[0] and not re.search(r"(?i)\bn\s*=", str(sig)):
                    add("DUPLICATED_ROW", row=ri, cells=row, other=seen_rows[sig])
                else:
                    seen_rows[sig] = (ti, ri, row[0])

            # D1c: Table Ratio CI checks (structured CI columns + prose review-table cells)
            for j, s in enumerate(row[: len(h)]):
                s_norm = norm(s)
                if re.search(RATIO_RE, h[j]) and (re.search(r"95\s*%|CI", h[j], re.I) or re.search(r"95\s*%", context)):
                    m = re.fullmatch(
                        r"([+\-]?\d+(?:\.\d+)?)\s*[(\[]\s*([+\-]?\d+(?:\.\d+)?)\s*(?:-|to|,)\s*([+\-]?\d+(?:\.\d+)?)\s*[])]",
                        s_norm,
                    )
                    if m:
                        try:
                            est, lo, hi = float(m.group(1)), float(m.group(2)), float(m.group(3))
                        except ValueError:
                            continue
                        stats["ci_checked"] += 1
                        reason = check_ci_values(est, lo, hi, is_ratio=True)
                        if reason:
                            add(reason, row=ri, cells=row, values=[est, lo, hi], column=j)
                elif len(s_norm) >= 20 and "95" in s_norm and "ci" in s_norm.lower():
                    for m in CI_RATIO_PROSE_RE.finditer(s_norm):
                        if "95" not in m.group(0) or "ci" not in m.group(0).lower():
                            continue
                        try:
                            est, lo, hi = float(m.group(2)), float(m.group(3)), float(m.group(4))
                        except ValueError:
                            continue
                        stats["ci_checked"] += 1
                        reason = check_ci_values(est, lo, hi, is_ratio=True)
                        if reason:
                            add(reason, row=ri, column=j, metric=m.group(1), values=[est, lo, hi], quote=m.group(0))

            # D3b: General per-column percentage & >100% check (works for 1, 2, or 3+ columns)
            if ri > 0:
                # Guard 1: Detect row-percentage tables (arm percentages sum to ~100%, or adjacent arm pair sums to ~100% of preceding total cell)
                arm_cvs = [countval(row[ai]) for ai in arms if ai < len(row)]
                pct_sum_arms = sum(cv[1] for cv in arm_cvs if cv) if all(arm_cvs) else 0.0
                is_row_pct = (
                    len(arms) >= 2
                    and all(arm_cvs)
                    and abs(pct_sum_arms - 100.0) <= 1.5
                    and any(abs(100.0 * cv[0] / ns[ai] - cv[1]) > 5.0 for ai, cv in zip(arms, arm_cvs) if cv)
                )
                row_pct_cols: set[int] = set()
                for c_idx in range(1, len(row) - 1):
                    c1, c2 = countval(row[c_idx]), countval(row[c_idx + 1])
                    if c1 and c2 and abs((c1[1] + c2[1]) - 100.0) <= 1.5:
                        prev_c = countval(row[c_idx - 1]) if c_idx >= 1 else None
                        if prev_c and prev_c[0] == c1[0] + c2[0]:
                            row_pct_cols.update((c_idx, c_idx + 1))
                for ci, n_col in ns.items():
                    if ci >= len(row):
                        continue
                    cv = countval(row[ci])
                    if not cv:
                        continue
                    cell_has_pct = "%" in row[ci] or "%" in row_lbl or "%" in h[ci] or pct_ctx
                    if not cell_has_pct:
                        continue
                    k_val, pct_val = cv
                    if re.search(r"\b(?:mean|median|age|bmi|score|year|month|day|weight|height|mg|mmhg|mmol)\b", row_lbl_low) and "%" not in row[ci]:
                        continue
                    if pct_val > 100.0 and (col_pct_ok_count[ci] >= 1 or "%" in row[ci] or "%" in h[ci] or "%" in row_lbl):
                        add("PCT_GT_100", row=ri, column=ci, n=n_col, k=k_val, printed_pct=pct_val, cells=row)
                    elif not is_row_pct and ci not in row_pct_cols and col_pct_ok_count[ci] >= 2 and col_pct_total_count[ci] >= 3:
                        exp_pct = 100.0 * k_val / n_col
                        err = abs(exp_pct - pct_val)
                        # Guard 2: Missing data / subgroup denominators (n_sub < n_col) can ONLY inflate pct_val > exp_pct.
                        # Only flag if k > n_col (impossible), OR printed_pct is >= 8pp BELOW exp_pct (implies n_sub > n_col, impossible).
                        if k_val > n_col or (pct_val <= 100.0 and (exp_pct - pct_val) >= 8.0):
                            add("TABLE_PCT_MISMATCH", row=ri, column=ci, n=n_col, k=k_val, printed_pct=pct_val, expected_pct=round(exp_pct, 2), cells=row)

            # D8: GRIM check on known integer-valued clinical scales
            if ri > 0 and INTEGER_SCALE_RE.search(row_lbl):
                for ci in arms:
                    if ci < len(row) and ci in ns:
                        mv = meanval_raw(row[ci])
                        if mv and ("±" in row[ci] or "+/-" in row[ci] or sd):
                            if not grim_possible(mv[2], ns[ci]):
                                add("GRIM_INCOMPATIBLE", row=ri, column=ci, scale=row_lbl, mean_str=mv[2], n=ns[ci], cells=row)

            # D6: Multi-arm (>=3 arms) ANOVA mean±SD flip
            if len(arms) >= 3 and max(arms) < len(row) and not iqr_or_sem:
                # Exclude repeated measures / timepoints / non-parametric tables
                hdr_join = " ".join(h).lower()
                if not re.search(r"\b(?:before|after|pre|post|baseline|week\s*\d+|month\s*\d+|day\s*\d+|time\s*point|repeated)\b", hdr_join) and not re.search(r"\b(?:kruskal|friedman)\b", context.lower()):
                    parsed_means = [meanval_raw(row[ai]) for ai in arms]
                    if all(parsed_means) and all(m[1] > 0 for m in parsed_means) and (sd or all("±" in row[ai] or "+/-" in row[ai] for ai in arms)):
                        groups = [(m[0], m[1], ns[ai]) for m, ai in zip(parsed_means, arms)]
                        an = anova_from_summary(groups)
                        if an:
                            for pi in ps:
                                if pi >= len(row) or pi in arms:
                                    continue
                                p = pvalue(row[pi])
                                if p:
                                    stats["anova_comparisons"] += 1
                                    if is_flip(p, [an["anova_p"]], 0.15):
                                        add("TABLE_ANOVA_FLIP", row=ri, cells=row, sizes=[ns[ai] for ai in arms], columns=arms + [pi], tests=an)

            # Collect rows for Carlisle-Stouffer if enabled
            if enable_carlisle and ri > 0 and len(arms) >= 2 and max(arms) < len(row) and sd:
                parsed_c = [meanval_raw(row[ai]) for ai in arms]
                if all(parsed_c) and all(m[1] > 0 for m in parsed_c):
                    sd_strs = [re.search(r"(?:±|\+/-|\()\s*(" + NUM + r")", norm(row[ai])).group(1) for ai in arms]
                    carlisle_rows.append((row_lbl, [m[2] for m in parsed_c], sd_strs))

            # D3c & D4a & D5: 2-arm count(%) and mean±SD checks
            if len(arms) != 2 or max(arms) >= len(row):
                continue
            i, j = arms
            n, m_n = ns[i], ns[j]
            a, b = countval(row[i]), countval(row[j])
            u, v = meanval_raw(row[i]), meanval_raw(row[j])
            both = bool(a and b and (pct_ctx or "%" in row[i] + row[j]))
            ok = False
            if both:
                stats["count_pairs"] += 1
                errors = [abs(z[0] * 100.0 / k - z[1]) for z, k in [(a, n), (b, m_n)]]
                ok = max(errors) <= 1.5 and a[0] <= n and b[0] <= m_n and max(a[1], b[1]) <= 100.0
                if not ok and (min(errors) <= 1.5 or a[0] > n or b[0] > m_n or max(a[1], b[1]) > 100.0):
                    add(
                        "PCT_GT_100" if max(a[1], b[1]) > 100.0 else "TABLE_PCT_MISMATCH",
                        row=ri, cells=row, sizes=[n, m_n], errors=[round(e, 2) for e in errors],
                    )

            for pi in ps:
                if pi >= len(row) or pi in arms:
                    continue
                p = pvalue(row[pi])
                if not p:
                    continue
                kw = {"row": ri, "cells": row, "sizes": [n, m_n], "columns": [i, j, pi]}
                if ok:
                    stats["count_comparisons"] += 1
                    pv = exact_2x2(a[0], n, b[0], m_n)
                    if is_flip(p, list(pv.values()), 0.12):
                        add("TABLE_2X2_FLIP", **kw, tests=pv)
                sd_ok = sd or ("±" in row[i] and "±" in row[j] and not iqr_or_sem)
                is_paired = bool(
                    re.search(r"\b(?:before|after|pre|post|baseline|week\s*\d+|month\s*\d+|day\s*\d+|paired|repeated|crossover)\b", " ".join([cap, h[i], h[j], note]).lower())
                )
                if sd_ok and not is_paired and u and v and u[1] + v[1] > 0 and not ok and not (both and ("%" in row[i] + row[j] or "%" in row[0])):
                    stats["sd_comparisons"] += 1
                    pv = means_2arm(u[0], u[1], n, v[0], v[1], m_n)
                    if is_flip(p, [pv["student"], pv["welch"]], 0.15):
                        add("TABLE_MEAN_SD_FLIP", **kw, tests=pv)

        # D3d: Binary sex-row sum & percentage check across ALL columns with N
        if male_row is not None and female_row is not None:
            for ci, n_col in ns.items():
                if ci < len(male_row) and ci < len(female_row):
                    cm, cf = countval(male_row[ci]), countval(female_row[ci])
                    if cm and cf:
                        k_sum = cm[0] + cf[0]
                        p_sum = cm[1] + cf[1]
                        if k_sum > n_col:
                            add("SEX_SUM_EXCEEDS_N", column=ci, n=n_col, male=cm, female=cf, sum_k=k_sum)
                        elif k_sum == n_col:
                            err_m = abs(100.0 * cm[0] / n_col - cm[1])
                            err_f = abs(100.0 * cf[0] / n_col - cf[1])
                            if max(err_m, err_f) >= 2.0 or abs(p_sum - 100.0) >= 2.0:
                                add("TABLE_PCT_MISMATCH", reason="sex_pct_mismatch", column=ci, n=n_col, male=cm, female=cf, sum_pct=round(p_sum, 2))

        # D9: Optional Carlisle-Stouffer baseline check on Table 1
        if enable_carlisle and ti == 0 and len(carlisle_rows) >= 4:
            seen_fams: set[str] = set()
            deduped = []
            for rlbl, m_strs, s_strs in carlisle_rows:
                fam = next((fname for fname, pat in COLLINEAR_FAMILIES if pat.search(rlbl)), None)
                if fam is None or fam not in seen_fams:
                    if fam:
                        seen_fams.add(fam)
                    deduped.append((rlbl, m_strs, s_strs))
            if len(deduped) >= 4:
                arm_ns = [ns[ai] for ai in arms]
                # Content-derived seed so renaming the file (e.g. 0.xml -> 1.xml) never changes Carlisle output
                content_sig = json.dumps({"ns": arm_ns, "rows": deduped}, sort_keys=True)
                p_vals = [
                    carlisle_mc_anova_p(ms, ss, arm_ns, f"carlisle:{ti}:{rlbl}:{content_sig}", m_draws=1000)
                    for rlbl, ms, ss in deduped
                ]
                zs = [norm_isf(max(1e-12, min(1.0 - 1e-12, p))) for p in p_vals]
                stouffer_z = sum(zs) / sqrt(len(zs))
                p_comb = 0.5 * erfc(stouffer_z / sqrt(2.0))
                if p_comb < 1e-4 or p_comb > 1.0 - 1e-4:
                    add("CARLISLE_BASELINE", n_vars=len(deduped), stouffer_z=round(stouffer_z, 3), p_combined=p_comb)

    # 4. Stage-2 Design, Endpoint-Switching & Selective-Reporting detectors
    import screen_design
    flags.extend(
        screen_design.scan_design_xml(
            root, paper_id, ctgov_live=enable_ctgov, ctgov_fixtures=ctgov_fixtures
        )
    )

    return flags


SUPPORTED_XML_EXTS = (".xml.gz", ".nxml.gz", ".xml", ".nxml")
SUPPORTED_TEXT_EXTS = (".txt", ".md")
SUPPORTED_SUPP_EXTS = (".xlsx", ".csv", ".tsv")


def _paper_id_from_path(path: Path) -> str:
    name = path.name
    low = name.lower()
    for ext in SUPPORTED_XML_EXTS + SUPPORTED_TEXT_EXTS + SUPPORTED_SUPP_EXTS:
        if low.endswith(ext):
            return name[: -len(ext)]
    return path.stem


def scan_file(
    path: Path,
    enable_carlisle: bool = False,
    enable_ctgov: bool = False,
    ctgov_fixtures: dict[str, Any] | None = None,
) -> dict[str, Any]:
    paper_id = _paper_id_from_path(path)
    low_name = path.name.lower()
    stats: Counter = Counter()
    _script_dir = str(Path(__file__).resolve().parent)
    if _script_dir not in sys.path:
        sys.path.insert(0, _script_dir)
    if low_name.endswith(SUPPORTED_SUPP_EXTS):
        import screen_supplements
        return screen_supplements.scan_supplement_file(path)
    if not (low_name.endswith(SUPPORTED_XML_EXTS) or low_name.endswith(SUPPORTED_TEXT_EXTS)):
        return {
            "paper_id": paper_id,
            "path": str(path),
            "status": "UNSUPPORTED",
            "error": f"Unsupported file extension: {path.name}",
            "n_flags": 0,
            "detectors": [],
            "stats": {},
            "flags": [],
        }
    try:
        if low_name.endswith(SUPPORTED_XML_EXTS):
            raw = gzip.decompress(path.read_bytes()) if low_name.endswith(".gz") else path.read_bytes()
            root = ET.fromstring(raw)
            flags = scan_xml(
                root,
                paper_id,
                enable_carlisle=enable_carlisle,
                stats=stats,
                enable_ctgov=enable_ctgov,
                ctgov_fixtures=ctgov_fixtures,
            )
        else:
            text = path.read_text(encoding="utf-8", errors="replace")
            flags = scan_prose_text(text, paper_id, stats, para_idx=0)
            flags.extend(scan_statcheck(norm(text), paper_id, stats))
            import screen_papermill
            flags.extend(screen_papermill.scan_tortured_phrases(text, paper_id))
            import screen_design
            flags.extend(
                screen_design.scan_design_text(
                    text, paper_id, ctgov_live=enable_ctgov, ctgov_fixtures=ctgov_fixtures
                )
            )
    except Exception as exc:
        return {
            "paper_id": paper_id,
            "path": str(path),
            "status": "ERROR",
            "error": str(exc),
            "n_flags": 0,
            "detectors": [],
            "stats": {},
            "flags": [],
        }
    return {
        "paper_id": paper_id,
        "path": str(path),
        "status": "FLAGGED" if flags else "CLEAN",
        "n_flags": len(flags),
        "detectors": sorted({f["detector"] for f in flags}),
        "stats": dict(stats),
        "flags": flags,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Deterministic statistical & numerical integrity scanner for academic papers.")
    ap.add_argument("target", help="Path to a paper/supplement (.xml, .xml.gz, .nxml, .txt, .md, .xlsx, .csv, .tsv) or directory")
    ap.add_argument("--carlisle", action="store_true", help="Enable exploratory Carlisle-Stouffer baseline check on Table 1")
    ap.add_argument("--ctgov", action="store_true", help="Enable live ClinicalTrials.gov v2 API outcome-switching comparison")
    ap.add_argument("--ctgov-fixture", help="Optional path to offline ClinicalTrials.gov JSON fixture")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    args = ap.parse_args()

    ctgov_fixtures = json.loads(Path(args.ctgov_fixture).read_text(encoding="utf-8")) if args.ctgov_fixture else None

    target = Path(args.target)
    if target.is_dir():
        files = sorted(
            p for p in target.iterdir()
            if p.is_file() and p.name.lower().endswith(SUPPORTED_XML_EXTS + SUPPORTED_TEXT_EXTS + SUPPORTED_SUPP_EXTS)
        )
    elif target.is_file():
        files = [target]
    else:
        print(f"ERROR: target not found: {target}", file=sys.stderr)
        return 2

    results = [
        scan_file(f, enable_carlisle=args.carlisle, enable_ctgov=args.ctgov, ctgov_fixtures=ctgov_fixtures)
        for f in files
    ]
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
                detail = fl.get("quote") or fl.get("reason") or fl.get("cells") or ""
                print(f"  - [{fl['detector']}] {str(detail)[:140]}")
    any_error = any(r.get("status") in ("ERROR", "UNSUPPORTED") or r.get("error") for r in results)
    return 1 if any_error else 0


if __name__ == "__main__":
    sys.exit(main())
