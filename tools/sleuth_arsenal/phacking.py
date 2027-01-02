"""Dedicated P-Hacking, Caliper Bunching & Statistical Spin Detector.

Implements:
  1. Caliper / bunching test comparing p-values in [0.040, 0.050) vs [0.050, 0.060)
     with exact one-sided binomial test (H0: prob = 0.5).
  2. P-curve evidential strength ratio: p < 0.005 vs 0.005 <= p < 0.050.
  3. Spin-phrase detector ("marginally significant", "trend toward significance",
     "approaching significance", "borderline significant", etc.).
  4. Post-hoc subgroup-slicing and optional-stopping textual red-flag detector.

Zero external dependencies; safe under `python3 -O` (`ast.Assert == 0`).
"""

from __future__ import annotations

import math
import re
from typing import Any

# Match reported p-values in text: e.g., p = 0.043, P < .05, p-value = 3.2e-4, p = 2.1 x 10^-3
_PVAL_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"[pP](?:\s*[- ]?value)?\s*"
    r"(?P<op><=|>=|≤|≥|<|>|=)\s*"
    r"(?P<val>(?:0?\.\d+|1(?:\.0+)?|\d+(?:\.\d+)?\s*(?:[eE][+\-]?\d+|[xX×]\s*10\s*\^?\s*[+\-−]?\d+)))"
)

_SCI_X10_RE = re.compile(
    r"^(?P<mant>\d+(?:\.\d+)?)\s*[xX×]\s*10\s*\^?\s*(?P<exp>[+\-−]?\d+)$"
)

SPIN_PHRASES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("marginally_significant", re.compile(r"\bmarginally\s+(?:statistically\s+)?significant\b", re.I)),
    ("marginal_significance", re.compile(r"\bmarginal\s+(?:statistical\s+)?significance\b", re.I)),
    ("trend_toward_significance", re.compile(r"\btrend(?:s|ed|ing)?\s+towards?\s+(?:statistical\s+)?significance\b", re.I)),
    ("approaching_significance", re.compile(r"\bapproach(?:es|ed|ing)\s+(?:statistical\s+)?significance\b", re.I)),
    ("borderline_significant", re.compile(r"\bborderline\s+(?:statistically\s+)?significan(?:t|ce)\b", re.I)),
    ("nearly_significant", re.compile(r"\bnearly\s+(?:statistically\s+)?significant\b", re.I)),
    ("almost_significant", re.compile(r"\balmost\s+(?:statistically\s+)?significant\b", re.I)),
    ("close_to_significance", re.compile(r"\bclose\s+to\s+(?:statistical\s+)?significance\b", re.I)),
    ("just_shy_of_significance", re.compile(r"\bjust\s+(?:shy|short)\s+of\s+(?:statistical\s+)?significance\b", re.I)),
    ("weakly_significant", re.compile(r"\bweakly\s+(?:statistically\s+)?significant\b", re.I)),
    ("tentatively_significant", re.compile(r"\btentatively\s+(?:statistically\s+)?significant\b", re.I)),
    ("failed_to_reach_conventional", re.compile(r"\bfailed\s+to\s+reach\s+conventional\s+(?:statistical\s+)?significance\b", re.I)),
)

POSTHOC_SUBGROUP_PHRASES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("posthoc_subgroup", re.compile(r"\bpost[\s-]?hoc\s+(?:subgroup|sub-group|stratified|analysis|analyses)\b", re.I)),
    ("exploratory_subgroup", re.compile(r"\bexploratory\s+(?:subgroup|sub-group)\b", re.I)),
    ("unplanned_subgroup", re.compile(r"\bunplanned\s+(?:subgroup|sub-group|interim|analysis)\b", re.I)),
    ("after_excluding_outliers", re.compile(r"\b(?:after|upon|when)\s+excluding\s+(?:outliers?|non-?responders?|extreme\s+values?)\b", re.I)),
    ("data_driven_cutoff", re.compile(r"\b(?:data[\s-]?driven|optimal|receiver[\s-]?operating)\s+(?:cut[\s-]?off|threshold)\b", re.I)),
    ("when_restricted_to", re.compile(r"\bwhen\s+(?:the\s+analysis\s+was\s+)?restricted\s+to\s+(?:the\s+)?(?:subgroup|subset|patients)\b", re.I)),
)

OPTIONAL_STOPPING_PHRASES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("stopped_early", re.compile(r"\b(?:trial|study|recruitment|enrollment|data\s+collection)\s+was\s+(?:stopped|terminated|halted)\s+early\b", re.I)),
    ("early_termination", re.compile(r"\bearly\s+(?:termination|stopping)\s+(?:for|due\s+to)\s+(?:efficacy|benefit|significance)\b", re.I)),
    ("sample_size_increased", re.compile(r"\b(?:sample\s+size\s+was\s+increased|additional\s+(?:participants?|subjects?|patients?)\s+were\s+(?:recruited|added|enrolled))\b", re.I)),
    ("continued_until_significant", re.compile(r"\bcontinued\s+(?:recruiting|collecting|sampling)\s+until\b", re.I)),
    ("unplanned_interim", re.compile(r"\bunplanned\s+interim\s+analys(?:is|es)\b", re.I)),
    ("data_peeking", re.compile(r"\bpeek(?:ed|ing)\s+at\s+the\s+data\b", re.I)),
)


def _parse_numeric_p(raw: str) -> float | None:
    cleaned = raw.strip().replace("−", "-")
    m = _SCI_X10_RE.match(cleaned)
    if m:
        try:
            val = float(m.group("mant")) * (10.0 ** int(m.group("exp")))
        except (ValueError, OverflowError):
            return None
    else:
        try:
            val = float(cleaned)
        except ValueError:
            return None
    if math.isnan(val) or math.isinf(val) or val < 0.0 or val > 1.0:
        return None
    return val


def _binom_upper_tail(k: int, n: int, prob: float = 0.5) -> float:
    """Exact one-sided binomial p-value P(X >= k) for X ~ Binomial(n, prob)."""
    if n <= 0 or k <= 0:
        return 1.0
    if k > n:
        return 0.0
    total = 0.0
    log_p = math.log(prob)
    log_q = math.log(1.0 - prob)
    for i in range(k, n + 1):
        log_comb = math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
        total += math.exp(log_comb + i * log_p + (n - i) * log_q)
    return min(1.0, max(0.0, total))


def _snippet(text: str, start: int, end: int, pad: int = 55) -> str:
    lo = max(0, start - pad)
    hi = min(len(text), end + pad)
    return re.sub(r"\s+", " ", text[lo:hi]).strip()


def extract_pvalues(text: str) -> list[dict[str, Any]]:
    """Extract all reported p-values with operator and snippet."""
    results: list[dict[str, Any]] = []
    for match in _PVAL_PATTERN.finditer(text):
        op = match.group("op").replace("≤", "<=").replace("≥", ">=")
        val = _parse_numeric_p(match.group("val"))
        if val is None:
            continue
        results.append(
            {
                "op": op,
                "value": val,
                "raw": match.group(0).strip(),
                "snippet": _snippet(text, match.start(), match.end()),
            }
        )
    return results


def analyze_phacking(text: str) -> dict[str, Any]:
    """Run caliper bunching, p-curve evidential ratio, spin, and subgroup/stopping checks."""
    pvals = extract_pvalues(text)
    findings: list[dict[str, Any]] = []

    # Exact '=' p-values are used for caliper bunching so "p < 0.05" doesn't distort [0.04, 0.05)
    exact_ps = [entry["value"] for entry in pvals if entry["op"] == "="]
    n_below = sum(1 for p in exact_ps if 0.040 <= p < 0.050)
    n_above = sum(1 for p in exact_ps if 0.050 <= p < 0.060)
    caliper_n = n_below + n_above
    caliper_binom_p = _binom_upper_tail(n_below, caliper_n, 0.5) if caliper_n > 0 else 1.0
    caliper_ratio = round(n_below / n_above, 3) if n_above > 0 else (float(n_below) if n_below > 0 else 0.0)

    if n_below >= 4 and caliper_binom_p < 0.05:
        findings.append(
            {
                "detector": "phacking",
                "code": "CALIPER_BUNCHING",
                "severity": "Major",
                "message": (
                    f"Significant p-value bunching just below 0.05: "
                    f"{n_below} in [0.040, 0.050) vs {n_above} in [0.050, 0.060) "
                    f"(one-sided binomial p = {caliper_binom_p:.4f})."
                ),
                "evidence": {
                    "n_below_040_050": n_below,
                    "n_above_050_060": n_above,
                    "caliper_ratio": caliper_ratio,
                    "binomial_p": round(caliper_binom_p, 6),
                },
            }
        )
    elif n_below >= 3 and n_above == 0:
        findings.append(
            {
                "detector": "phacking",
                "code": "CALIPER_BUNCHING_WARNING",
                "severity": "Minor",
                "message": (
                    f"Asymmetric p-value cluster just below 0.05: "
                    f"{n_below} in [0.040, 0.050) vs 0 in [0.050, 0.060)."
                ),
                "evidence": {
                    "n_below_040_050": n_below,
                    "n_above_050_060": n_above,
                    "binomial_p": round(caliper_binom_p, 6),
                },
            }
        )

    # P-curve evidential ratio: strong (p < 0.005) vs weak significant (0.005 <= p < 0.050)
    n_strong = sum(
        1
        for entry in pvals
        if (entry["op"] in ("=", "<", "<=") and entry["value"] < 0.005)
        or (entry["op"] == "<" and entry["value"] == 0.005)
    )
    n_weak_sig = sum(
        1
        for entry in pvals
        if entry["op"] == "=" and 0.005 <= entry["value"] < 0.050
    )
    n_sig_for_ratio = n_strong + n_weak_sig
    weak_share = round(n_weak_sig / n_sig_for_ratio, 4) if n_sig_for_ratio > 0 else 0.0
    strong_to_weak_ratio = (
        round(n_strong / n_weak_sig, 3) if n_weak_sig > 0 else (float(n_strong) if n_strong > 0 else None)
    )

    if n_sig_for_ratio >= 5 and weak_share >= 0.75:
        findings.append(
            {
                "detector": "phacking",
                "code": "WEAK_EVIDENTIAL_PCURVE",
                "severity": "Minor",
                "message": (
                    f"Weak evidential p-curve: {n_weak_sig}/{n_sig_for_ratio} ({weak_share * 100:.1f}%) "
                    f"of significant p-values fall in [0.005, 0.050) vs only {n_strong} with p < 0.005."
                ),
                "evidence": {
                    "n_p_lt_0005": n_strong,
                    "n_p_0005_to_005": n_weak_sig,
                    "weak_share": weak_share,
                    "strong_to_weak_ratio": strong_to_weak_ratio,
                },
            }
        )

    # Spin phrases
    spin_hits: list[dict[str, Any]] = []
    for label, pattern in SPIN_PHRASES:
        for m in pattern.finditer(text):
            spin_hits.append(
                {
                    "phrase_type": label,
                    "match": m.group(0),
                    "snippet": _snippet(text, m.start(), m.end()),
                }
            )
    if spin_hits:
        findings.append(
            {
                "detector": "phacking",
                "code": "SPIN_LANGUAGE",
                "severity": "Major" if len(spin_hits) >= 3 else "Minor",
                "message": f"Detected {len(spin_hits)} statistical spin phrase(s) framing non-significant results as trends.",
                "evidence": {"count": len(spin_hits), "matches": spin_hits[:10]},
            }
        )

    # Post-hoc subgroup slicing
    subgroup_hits: list[dict[str, Any]] = []
    for label, pattern in POSTHOC_SUBGROUP_PHRASES:
        for m in pattern.finditer(text):
            subgroup_hits.append(
                {
                    "flag_type": label,
                    "match": m.group(0),
                    "snippet": _snippet(text, m.start(), m.end()),
                }
            )
    if subgroup_hits:
        findings.append(
            {
                "detector": "phacking",
                "code": "POSTHOC_SUBGROUP_SLICING",
                "severity": "Minor" if len(subgroup_hits) == 1 else "Major",
                "message": f"Detected {len(subgroup_hits)} post-hoc subgroup-slicing / outlier-exclusion red flag(s).",
                "evidence": {"count": len(subgroup_hits), "matches": subgroup_hits[:10]},
            }
        )

    # Optional stopping
    stopping_hits: list[dict[str, Any]] = []
    for label, pattern in OPTIONAL_STOPPING_PHRASES:
        for m in pattern.finditer(text):
            stopping_hits.append(
                {
                    "flag_type": label,
                    "match": m.group(0),
                    "snippet": _snippet(text, m.start(), m.end()),
                }
            )
    if stopping_hits:
        findings.append(
            {
                "detector": "phacking",
                "code": "OPTIONAL_STOPPING_SIGNAL",
                "severity": "Major",
                "message": f"Detected {len(stopping_hits)} optional-stopping / adaptive-recruitment red flag(s).",
                "evidence": {"count": len(stopping_hits), "matches": stopping_hits[:10]},
            }
        )

    return {
        "detector": "phacking",
        "metrics": {
            "total_pvalues_extracted": len(pvals),
            "exact_pvalues_extracted": len(exact_ps),
            "caliper_below_040_050": n_below,
            "caliper_above_050_060": n_above,
            "caliper_ratio": caliper_ratio,
            "caliper_binomial_p": round(caliper_binom_p, 6),
            "n_p_lt_0005": n_strong,
            "n_p_0005_to_005": n_weak_sig,
            "strong_to_weak_ratio": strong_to_weak_ratio,
            "spin_hit_count": len(spin_hits),
            "subgroup_hit_count": len(subgroup_hits),
            "optional_stopping_hit_count": len(stopping_hits),
        },
        "findings": findings,
    }
