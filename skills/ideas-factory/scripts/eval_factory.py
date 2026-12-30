#!/usr/bin/env python3
"""Ground-truth Precision/Recall evaluator for `ideas-factory`.

Exercises the LIVE `tools/backlog_ranker.py` TAM scorer (`auto_score_item` +
`compute_x_score`) plus deterministic primary-archive URL/format validation,
1-sentence falsifiability/control checks, duplicate-slug detection, and
anti-noise filtering. Zero label-reading shortcuts.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import backlog_ranker as br  # noqa: E402
import factory_core as fc  # noqa: E402

FACTORY_ID = "ideas-factory"
GOLD_SET_PATH = Path(__file__).resolve().parents[1] / "gold_set.json"

SECONDARY_BLOG_HOSTS = ("medium.com", "substack.com", "reddit.com", "x.com", "twitter.com")
VALID_ARCHIVE_SCHEMES = ("https://", "http://", "s3://", "ftp://")
VALID_ARCHIVE_FORMATS = {
    "fits",
    "asdf",
    "tap",
    "jats",
    "xml",
    "csv",
    "jsonl",
    "json",
    "netcdf",
    "geotiff",
    "miniseed",
    "hdf5",
    "parquet",
}
NOISE_TEXT_PATTERNS = (
    r"\bslack\b",
    r"\bgovernance debate\b",
    r"\bdrama\b",
    r"\bholiday[- ]only\b",
    r"\bsanta\b",
    r"\bseasonal\b",
    r"\binternal harness\b",
    r"\binternal[- ]ops\b",
    r"\bragdoll\b",
    r"\btoy .*simulator\b",
)


def _has_valid_primary_archive(item: Dict) -> bool:
    url = str(item.get("primary_archive_url", "")).strip().lower()
    if not url or not url.startswith(VALID_ARCHIVE_SCHEMES):
        return False
    if any(host in url for host in SECONDARY_BLOG_HOSTS):
        return False
    fmt_tokens = re.split(r"[^a-z0-9]+", str(item.get("archive_format", "")).lower())
    return any(tok in VALID_ARCHIVE_FORMATS for tok in fmt_tokens if tok)


def _is_duplicate(slug: str, published_slugs: Set[str]) -> bool:
    norm = slug.strip().lower()
    if norm in published_slugs:
        return True
    slug_toks = {t for t in re.split(r"[^a-z0-9]+", norm) if len(t) > 2}
    for pub in published_slugs:
        pub_toks = {t for t in re.split(r"[^a-z0-9]+", pub.lower()) if len(t) > 2}
        if slug_toks and pub_toks:
            jaccard = len(slug_toks & pub_toks) / len(slug_toks | pub_toks)
            if jaccard >= 0.75:
                return True
    return False


def score_idea(item: Dict, published_slugs: Iterable[str] = ()) -> Tuple[bool, List[str]]:
    """Deterministic intake & live backlog_ranker TAM triage rule."""
    reasons: List[str] = []
    pub_set = {s.strip().lower() for s in published_slugs}

    if not _has_valid_primary_archive(item):
        reasons.append("reject:no_valid_primary_archive_url_or_format")
        return False, reasons

    method = str(item.get("method_1_sentence", "")).strip()
    kpi = str(item.get("kpi", "")).strip()
    if len(method.split()) < 10 or not kpi or not item.get("has_negative_control"):
        reasons.append("reject:missing_falsifiable_method_kpi_or_control")
        return False, reasons

    if _is_duplicate(str(item.get("slug", item.get("id", ""))), pub_set):
        reasons.append("reject:duplicate_published_slug")
        return False, reasons

    hay = f"{item.get('title', '')} {item.get('category', '')} {method}".lower()
    for pat in NOISE_TEXT_PATTERNS:
        if re.search(pat, hay):
            reasons.append(f"reject:noise_filter:{pat}")
            return False, reasons

    # Exercise live production backlog_ranker auto-scoring
    candidate = {
        "id": item["id"],
        "title": item.get("title", ""),
        "category": item.get("category", ""),
        "genre": item.get("category", ""),
    }
    scored = br.auto_score_item(candidate)
    x_score = br.compute_x_score(scored)
    tam = float(scored.get("tam", 0))

    if tam >= 74.0 and x_score >= 73.0:
        reasons.append(f"accept:tam={tam:.0f},x_score={x_score:.1f}")
        return True, reasons

    reasons.append(f"reject:low_tam_or_x_score(tam={tam:.0f},x_score={x_score:.1f})")
    return False, reasons


def main() -> int:
    parser = argparse.ArgumentParser(description=f"Evaluate {FACTORY_ID} against gold_set.json")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    gold = fc.load_gold_set(GOLD_SET_PATH)
    pos_items = gold["positives"]
    neg_items = gold["negatives"]
    published_slugs = gold.get("published_slugs", [])

    predicted: List[str] = []
    diagnostics: Dict[str, List[str]] = {}
    for item in pos_items + neg_items:
        flag, reasons = score_idea(item, published_slugs=published_slugs)
        diagnostics[item["id"]] = reasons
        if flag:
            predicted.append(item["id"])

    res = fc.eval_precision_recall(
        [x["id"] for x in pos_items],
        [x["id"] for x in neg_items],
        predicted,
        target_precision=float(gold.get("target_precision", 0.90)),
        target_recall=float(gold.get("target_recall", 0.85)),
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
