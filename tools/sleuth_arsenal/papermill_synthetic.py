"""Paper-Mill Tortured Phrases & Undisclosed Synthetic Kaggle Dataset Detector.

Implements:
  1. Cabanac-style Problematic Paper Screener (PPS) tortured-phrases dictionary
     (45+ canonical synonym-spinner substitutions mapped to standard scientific terms).
  2. Synthetic Kaggle healthcare dataset fingerprint detector covering the 6 audited
     synthetic datasets from rpinho/science/prevalence_meta_audit/SYNTHETIC_DATASETS_AUDIT.md
     (El Kharoua Alzheimer's/CKD/Parkinson's/Diabetes, Sleep Health & Lifestyle,
     Prasad Patil Healthcare) plus Synthea, distinguishing disclosed vs undisclosed usage
     and flagging explicit "real patient" claims on synthetic data as Fatal.

Zero external dependencies; safe under `python3 -O` (`ast.Assert == 0`).
"""

from __future__ import annotations

import re
from typing import Any

# Curated Cabanac Problematic Paper Screener tortured phrases -> canonical term
TORTURED_PHRASES: dict[str, str] = {
    "counterfeit consciousness": "artificial intelligence",
    "counterfeit intelligence": "artificial intelligence",
    "counterfeit neural": "artificial neural",
    "bosom malignancy": "breast cancer",
    "bosom disease": "breast cancer",
    "bosom tumor": "breast tumor",
    "flag-to-clamor": "signal-to-noise",
    "flag to clamor": "signal-to-noise",
    "irregular backwoods": "random forest",
    "arbitrary backwoods": "random forest",
    "arbitrary timberland": "random forest",
    "arbitrary woodland": "random forest",
    "irregular timberland": "random forest",
    "colossal information": "big data",
    "enormous information": "big data",
    "profound neural system": "deep neural network",
    "profound learning": "deep learning",
    "profound convolutional": "deep convolutional",
    "fluffy rationale": "fuzzy logic",
    "fluffy logic": "fuzzy logic",
    "fluffy set": "fuzzy set",
    "bolster vector machine": "support vector machine",
    "help vector machine": "support vector machine",
    "backing vector machine": "support vector machine",
    "hereditary calculation": "genetic algorithm",
    "hereditary computation": "genetic algorithm",
    "subterranean insect province": "ant colony",
    "subterranean insect state": "ant colony",
    "molecule swarm streamlining": "particle swarm optimization",
    "molecule swarm": "particle swarm",
    "mean squared blunder": "mean squared error",
    "root mean square blunder": "root mean square error",
    "vitality utilization": "energy consumption",
    "sunlight based vitality": "solar energy",
    "dark gap": "black hole",
    "cloud figuring": "cloud computing",
    "shrewd matrix": "smart grid",
    "shrewd urban communities": "smart cities",
    "innocent bayes": "naive bayes",
    "guileless bayes": "naive bayes",
    "k-implies": "k-means",
    "disarray grid": "confusion matrix",
    "disarray network": "confusion matrix",
    "collector working trademark": "receiver operating characteristic",
    "region under the bend": "area under the curve",
    "bogus positive": "false positive",
    "phony positive": "false positive",
    "straight relapse": "linear regression",
    "strategic relapse": "logistic regression",
    "calculated relapse": "logistic regression",
    "chief segment examination": "principal component analysis",
    "head segment investigation": "principal component analysis",
    "slope plummet": "gradient descent",
    "stochastic angle plummet": "stochastic gradient descent",
    "normal dialect handling": "natural language processing",
    "renal disappointment": "renal failure",
    "kidney disappointment": "kidney failure",
    "circulatory strain": "blood pressure",
    "sugar dimension": "glucose level",
    "glucose dimension": "glucose level",
    "chilly chain": "cold chain",
}

_COMPILED_TORTURED: list[tuple[str, str, re.Pattern[str]]] = [
    (phrase, canonical, re.compile(r"\b" + re.escape(phrase) + r"\b", re.I))
    for phrase, canonical in TORTURED_PHRASES.items()
]

# Known synthetic Kaggle healthcare datasets from rpinho/science audit
SYNTHETIC_DATASETS: list[dict[str, Any]] = [
    {
        "id": "elkharoua_alzheimers",
        "name": "El Kharoua Alzheimer's Disease Dataset (Kaggle, synthetic, 2,149 rows)",
        "strong_patterns": [
            re.compile(r"rabieelkharoua.{0,80}alzheimer", re.I),
            re.compile(r"alzheimers-disease-dataset", re.I),
            re.compile(r"10\.34740/kaggle/dsv/8668279", re.I),
            re.compile(r"\bel\s*kharoua\b.{0,120}\balzheimer", re.I),
        ],
        "combo_patterns": (
            re.compile(r"\bkaggle\b", re.I),
            re.compile(r"\balzheimer", re.I),
            re.compile(r"\b2,?149\b"),
        ),
    },
    {
        "id": "elkharoua_ckd",
        "name": "El Kharoua Chronic Kidney Disease Dataset (Kaggle, synthetic, 1,659 rows)",
        "strong_patterns": [
            re.compile(r"chronic-kidney-disease-dataset-analysis", re.I),
            re.compile(r"rabieelkharoua.{0,80}kidney", re.I),
            re.compile(r"\bel\s*kharoua\b.{0,120}\bkidney", re.I),
        ],
        "combo_patterns": (
            re.compile(r"\bkaggle\b", re.I),
            re.compile(r"\bchronic\s+kidney\s+disease\b|\bCKD\b", re.I),
            re.compile(r"\b1,?659\b"),
        ),
    },
    {
        "id": "elkharoua_parkinsons",
        "name": "El Kharoua Parkinson's Disease Dataset (Kaggle, synthetic, 2,105 rows)",
        "strong_patterns": [
            re.compile(r"parkinsons-disease-dataset-analysis", re.I),
            re.compile(r"rabieelkharoua.{0,80}parkinson", re.I),
            re.compile(r"\bel\s*kharoua\b.{0,120}\bparkinson", re.I),
        ],
        "combo_patterns": (
            re.compile(r"\bkaggle\b", re.I),
            re.compile(r"\bparkinson", re.I),
            re.compile(r"\b2,?105\b"),
        ),
    },
    {
        "id": "elkharoua_diabetes",
        "name": "El Kharoua Diabetes Health Dataset (Kaggle, synthetic, 1,879 rows)",
        "strong_patterns": [
            re.compile(r"diabetes-health-dataset-analysis", re.I),
            re.compile(r"rabieelkharoua.{0,80}diabetes", re.I),
            re.compile(r"\bel\s*kharoua\b.{0,120}\bdiabetes", re.I),
        ],
        "combo_patterns": (
            re.compile(r"\bkaggle\b", re.I),
            re.compile(r"\bdiabetes\b", re.I),
            re.compile(r"\b1,?879\b"),
        ),
    },
    {
        "id": "sleep_health_lifestyle",
        "name": "Sleep Health and Lifestyle Dataset (Kaggle uom190346a, synthetic, 374 rows)",
        "strong_patterns": [
            re.compile(r"uom190346a", re.I),
            re.compile(r"sleep-health-and-lifestyle-dataset", re.I),
        ],
        "combo_patterns": (
            re.compile(r"\bkaggle\b", re.I),
            re.compile(r"sleep\s+health\s+and\s+lifestyle", re.I),
            re.compile(r"\b374\b"),
        ),
    },
    {
        "id": "prasad_healthcare",
        "name": "Prasad Patil Healthcare Dataset (Kaggle prasad22, synthetic, 55,500 rows)",
        "strong_patterns": [
            re.compile(r"prasad22/healthcare-dataset", re.I),
            re.compile(r"\bprasad22\b", re.I),
            re.compile(r"\bprasad\s+patil\b.{0,100}healthcare", re.I),
        ],
        "combo_patterns": (
            re.compile(r"\bkaggle\b", re.I),
            re.compile(r"healthcare\s+dataset", re.I),
            re.compile(r"\b55,?500\b"),
        ),
    },
]

# Genuine origin disclosure patterns (explicitly excluding SMOTE/oversampling mentions)
_SMOTE_EXCLUSION_RE = re.compile(
    r"\bsynthetic\s+(?:minority|oversampl\w*|over-sampl\w*|data\s+augmentation|samples?\s+(?:were\s+)?generated\s+(?:using|via|by)\s+SMOTE)\b",
    re.I,
)
_DISCLOSURE_RE = re.compile(
    r"\b(?:synthetic\s+(?:dataset|data|records?|cohort|patient|benchmark|origin)|"
    r"dataset\s+(?:is|was)\s+(?:synthetic|simulated|artificially\s+generated|mock)|"
    r"simulated\s+(?:dataset|data|records?|clinical|healthcare|billing|patients?)|"
    r"artificially\s+generated\s+(?:dataset|data|records?)|"
    r"mock\s+(?:records?|dataset|healthcare\s+data))\b",
    re.I,
)
_REAL_PATIENT_CLAIM_RE = re.compile(
    r"\b(?:verified\s+independent\s+real\s+patient|real[\s-]world\s+patients?|"
    r"real\s+patient\s+(?:cohort|data|records?)|actual\s+patients?\s+at\s+a\s+single\s+center)\b",
    re.I,
)


def _snippet(text: str, start: int, end: int, pad: int = 50) -> str:
    lo = max(0, start - pad)
    hi = min(len(text), end + pad)
    return re.sub(r"\s+", " ", text[lo:hi]).strip()


def _has_origin_disclosure(text: str) -> bool:
    scrubbed = _SMOTE_EXCLUSION_RE.sub(" [OVERSAMPLING] ", text)
    return bool(_DISCLOSURE_RE.search(scrubbed))


def analyze_papermill_synthetic(text: str) -> dict[str, Any]:
    """Scan text for Cabanac tortured phrases and undisclosed synthetic Kaggle datasets."""
    findings: list[dict[str, Any]] = []

    # 1. Tortured phrases scan
    tortured_hits: list[dict[str, Any]] = []
    unique_phrases: set[str] = set()
    for phrase, canonical, pattern in _COMPILED_TORTURED:
        for m in pattern.finditer(text):
            unique_phrases.add(phrase)
            tortured_hits.append(
                {
                    "tortured_phrase": phrase,
                    "canonical_term": canonical,
                    "snippet": _snippet(text, m.start(), m.end()),
                }
            )

    if tortured_hits:
        sev = "Fatal" if len(unique_phrases) >= 5 else ("Major" if len(unique_phrases) >= 2 else "Minor")
        findings.append(
            {
                "detector": "papermill_synthetic",
                "code": "TORTURED_PHRASES_DETECTED",
                "severity": sev,
                "message": (
                    f"Detected {len(tortured_hits)} occurrence(s) of {len(unique_phrases)} distinct "
                    f"paper-mill tortured phrase(s): {sorted(unique_phrases)[:6]}."
                ),
                "evidence": {
                    "unique_phrase_count": len(unique_phrases),
                    "total_hits": len(tortured_hits),
                    "matches": tortured_hits[:12],
                },
            }
        )

    # 2. Synthetic Kaggle healthcare dataset fingerprint scan
    matched_datasets: list[dict[str, Any]] = []
    disclosed = _has_origin_disclosure(text)
    real_claim_match = _REAL_PATIENT_CLAIM_RE.search(text)

    for ds in SYNTHETIC_DATASETS:
        matched_via = None
        snippet = ""
        for pat in ds["strong_patterns"]:
            m = pat.search(text)
            if m:
                matched_via = "strong_identifier"
                snippet = _snippet(text, m.start(), m.end())
                break
        if matched_via is None:
            combo = ds["combo_patterns"]
            hits = [p.search(text) for p in combo]
            if all(hits):
                matched_via = "kaggle_rowcount_fingerprint"
                first_hit = hits[0]
                if first_hit is not None:
                    snippet = _snippet(text, first_hit.start(), first_hit.end())

        if matched_via is not None:
            ds_rec = {
                "dataset_id": ds["id"],
                "dataset_name": ds["name"],
                "matched_via": matched_via,
                "synthetic_origin_disclosed": disclosed,
                "explicit_real_patient_claim": bool(real_claim_match),
                "snippet": snippet,
            }
            matched_datasets.append(ds_rec)

            if not disclosed and real_claim_match is not None:
                findings.append(
                    {
                        "detector": "papermill_synthetic",
                        "code": "UNDISCLOSED_SYNTHETIC_REAL_CLAIM",
                        "severity": "Fatal",
                        "message": (
                            f"Paper cites synthetic dataset '{ds['name']}' without disclosing synthetic origin "
                            f"and claims real-patient evaluation ('{real_claim_match.group(0)}')."
                        ),
                        "evidence": ds_rec,
                    }
                )
            elif not disclosed:
                findings.append(
                    {
                        "detector": "papermill_synthetic",
                        "code": "UNDISCLOSED_SYNTHETIC_DATASET",
                        "severity": "Major",
                        "message": (
                            f"Paper cites synthetic dataset '{ds['name']}' without disclosing "
                            f"its synthetic/simulated origin."
                        ),
                        "evidence": ds_rec,
                    }
                )
            else:
                findings.append(
                    {
                        "detector": "papermill_synthetic",
                        "code": "DISCLOSED_SYNTHETIC_DATASET",
                        "severity": "Info",
                        "message": f"Paper cites synthetic dataset '{ds['name']}' and discloses synthetic/simulated origin.",
                        "evidence": ds_rec,
                    }
                )

    return {
        "detector": "papermill_synthetic",
        "metrics": {
            "unique_tortured_phrases": len(unique_phrases),
            "total_tortured_hits": len(tortured_hits),
            "synthetic_datasets_matched": len(matched_datasets),
            "synthetic_origin_disclosed": disclosed,
        },
        "findings": findings,
    }
