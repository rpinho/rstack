#!/usr/bin/env python3
"""Ground-truth Precision/Recall evaluator for `ideas-factory`.

Exercises the LIVE `tools/backlog_ranker.py` TAM scorer (`auto_score_item` +
`heuristic_x_score`) plus strict primary-archive URL/hostname/format validation,
1-sentence falsifiability/control checks, duplicate-slug/title detection, and
anti-noise filtering. Zero label-reading shortcuts.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import re
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Set, Tuple
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import backlog_ranker as br  # noqa: E402
import factory_core as fc  # noqa: E402

FACTORY_ID = "ideas-factory"
GOLD_SET_PATH = Path(__file__).resolve().parents[1] / "gold_set.json"

SECONDARY_BLOG_HOSTS = (
    "medium.com",
    "substack.com",
    "reddit.com",
    "x.com",
    "twitter.com",
    "blogspot.com",
    "wordpress.com",
    "tumblr.com",
)
VALID_ARCHIVE_SCHEMES = {"https", "http", "s3", "ftp"}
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
    "tsv",
}
NOISE_TEXT_PATTERNS = (
    r"\bslack\b",
    r"\bgovernance\s+debate\b",
    r"\bdrama\b",
    r"\bholiday[- ]only\b",
    r"\bsanta\s+(?:claus|security|cam|tracker)\b",
    r"\bseasonal\s+(?:fun|novelty|trivia)\b",
    r"\binternal\s+harness\b",
    r"\binternal[- ]ops\b",
    r"\bragdoll\b",
    r"\btoy\s+.*simulator\b",
)


def _is_private_or_local_host(host: str) -> bool:
    h = host.strip().lower().rstrip(".")
    if h in {"localhost", "localhost.localdomain"} or h.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(h)
        return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified
    except ValueError:
        return False


def _has_valid_primary_archive(item: Dict) -> bool:
    raw_url = item.get("primary_archive_url")
    if not isinstance(raw_url, str) or not raw_url.strip():
        return False
    parsed = urlparse(raw_url.strip())
    if parsed.scheme.lower() not in VALID_ARCHIVE_SCHEMES:
        return False
    host = (parsed.hostname or "").strip().lower()
    if not host or (parsed.scheme.lower() != "s3" and "." not in host):
        return False
    if _is_private_or_local_host(host):
        return False
    if any(host == bh or host.endswith("." + bh) for bh in SECONDARY_BLOG_HOSTS):
        return False

    raw_fmt = item.get("archive_format")
    if not isinstance(raw_fmt, str) or not raw_fmt.strip():
        return False
    fmt_tokens = [tok for tok in re.split(r"[\s/,+&]+", raw_fmt.strip().lower()) if tok]
    if not fmt_tokens:
        return False
    return all(tok in VALID_ARCHIVE_FORMATS for tok in fmt_tokens)


def _is_duplicate(slug: str, published_slugs: Set[str]) -> bool:
    norm = slug.strip().lower()
    if not norm:
        return True
    if norm in published_slugs:
        return True
    slug_toks = {t for t in re.split(r"[^a-z0-9]+", norm) if len(t) > 2}
    for pub in published_slugs:
        pub_toks = {t for t in re.split(r"[^a-z0-9]+", pub.lower()) if len(t) > 2}
        if slug_toks and pub_toks:
            inter = len(slug_toks & pub_toks)
            jaccard = inter / len(slug_toks | pub_toks)
            containment = inter / min(len(slug_toks), len(pub_toks))
            if jaccard >= 0.70 or (len(pub_toks) >= 3 and containment >= 0.80):
                return True
    return False


def score_idea(item: Dict, published_slugs: Iterable[str] = ()) -> Tuple[bool, List[str]]:
    """Deterministic intake & live backlog_ranker TAM triage rule."""
    if not isinstance(item, dict):
        return False, ["reject:invalid_item_object"]
    reasons: List[str] = []
    pub_set = {str(s).strip().lower() for s in published_slugs if isinstance(s, str) and s.strip()}

    if not _has_valid_primary_archive(item):
        reasons.append("reject:no_valid_primary_archive_url_or_format")
        return False, reasons

    raw_method = item.get("method_1_sentence")
    raw_kpi = item.get("kpi")
    has_ctrl = fc.parse_strict_bool(item.get("has_negative_control"))
    if not isinstance(raw_method, str) or not isinstance(raw_kpi, str) or has_ctrl is not True:
        reasons.append("reject:missing_falsifiable_method_kpi_or_control")
        return False, reasons
    method = raw_method.strip()
    kpi = raw_kpi.strip()
    words = method.split()
    distinct_substantive = {re.sub(r"[^a-z0-9]+", "", w.lower()) for w in words}
    distinct_substantive = {w for w in distinct_substantive if len(w) >= 3}
    if len(words) < 10 or len(distinct_substantive) < 6 or len(kpi) < 3 or not re.search(r"[a-zA-Z0-9]", kpi):
        reasons.append("reject:missing_falsifiable_method_kpi_or_control")
        return False, reasons

    raw_slug = item.get("slug")
    if not isinstance(raw_slug, str) or not raw_slug.strip():
        reasons.append("reject:missing_canonical_slug")
        return False, reasons
    if _is_duplicate(raw_slug, pub_set):
        reasons.append("reject:duplicate_published_slug")
        return False, reasons

    title = item.get("title") if isinstance(item.get("title"), str) else ""
    category = item.get("category") if isinstance(item.get("category"), str) else ""
    hay = f"{title} {category} {method}".lower()
    for pat in NOISE_TEXT_PATTERNS:
        if re.search(pat, hay):
            reasons.append(f"reject:noise_filter:{pat}")
            return False, reasons

    # Exercise live production backlog_ranker auto-scoring (opaque ID excluded from scoring)
    candidate = {
        "title": title,
        "category": category,
        "genre": category,
    }
    scored = br.auto_score_item(candidate)
    # Intake thresholds were set on the original scale. Genre priors apply at publication.
    x_score = br.heuristic_x_score(scored)
    tam = float(scored.get("tam", 0))
    prestige = float(scored.get("prestige", 0))

    if (tam >= 74.0 and x_score >= 73.0) or (prestige >= 85.0 and tam >= 60.0 and x_score >= 66.0):
        reasons.append(f"accept:tam={tam:.0f},x_heuristic={x_score:.1f},prestige={prestige:.0f}")
        return True, reasons

    reasons.append(f"reject:low_tam_or_x_score(tam={tam:.0f},x_heuristic={x_score:.1f})")
    return False, reasons


def main() -> int:
    parser = argparse.ArgumentParser(description=f"Evaluate {FACTORY_ID} against gold_set.json or a single --item")
    parser.add_argument("--item", type=Path, help="Evaluate a single candidate JSON file (exit 0=accept, 1=reject)")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    gold = fc.load_gold_set(GOLD_SET_PATH, expected_factory_id=FACTORY_ID)
    published_slugs = gold.get("published_slugs", [])

    if args.item is not None:
        item = json.loads(args.item.read_text(encoding="utf-8"))
        flag, reasons = score_idea(item, published_slugs=published_slugs)
        out = {"factory_id": FACTORY_ID, "accepted": flag, "reasons": reasons}
        print(json.dumps(out, indent=2) if args.json else f"[{FACTORY_ID}] {'ACCEPT' if flag else 'REJECT'}: {reasons}")
        return 0 if flag else 1

    pos_items = gold["positives"]
    neg_items = gold["negatives"]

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
        target_precision=gold.get("target_precision", 0.90),
        target_recall=gold.get("target_recall", 0.85),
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
