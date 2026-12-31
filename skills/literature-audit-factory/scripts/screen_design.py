#!/usr/bin/env python3
"""Pure-Python stdlib methodological design, endpoint-switching & selective-reporting scanner.

Zero external dependencies (Python 3.10+ stdlib only). MIT licensed.
Expands Stage 2 of literature-audit-factory with 4 deterministic detectors:

  1. OUTCOME_SWITCHING (ClinicalTrials.gov v2 live opt-in --ctgov or offline fixture):
     - Extracts NCT IDs (NCT\\d{8}) from JATS XML / text.
     - Compares registered primary/secondary outcomes & target enrollment against
       the paper's abstract/results primary endpoint.
     - Flags unreported primary outcomes, demoted primaries, promoted secondaries,
       and >=25% sample-size shortfalls.

  2. SUBGROUP_SPIN:
     - Flags abstracts/conclusions where the stated primary endpoint is
       non-significant (p > 0.05 / "no significant difference") while the
       conclusion highlights a secondary or subgroup p < 0.05 without
       multiplicity correction or exploratory/hypothesis-generating caveat.

  3. CONSORT_ATTRITION_IMBALANCE:
     - Extracts randomized vs analyzed N per arm from JATS XML tables or prose.
     - Flags severe overall attrition (>=25%) or differential arm attrition
       (>=10 percentage-point gap between arms) without ITT/sensitivity
       imputation disclosure.

  4. UNADJUSTED_MULTIPLICITY:
     - Flags papers reporting >=10 distinct hypothesis-test p-values in
       results/tables with borderline 0.01 <= p < 0.05 headline findings and
       zero mention of Bonferroni/Holm/FDR/Benjamini-Hochberg/multiplicity
       adjustment.

Usage:
  python3 screen_design.py paper.xml --json
  python3 screen_design.py paper.xml --ctgov --json
  python3 screen_design.py paper.xml --ctgov-fixture ctgov_records.json --json
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

# ---------------------------------------------------------------------------
# Text normalization & XML helpers
# ---------------------------------------------------------------------------

def _norm(s: str) -> str:
    s = s.translate(str.maketrans("−–—‐‑﹣，％", "------,%"))
    s = (
        s.replace("\xa0", " ")
        .replace("\u2009", " ")
        .replace("\u202f", " ")
        .replace("\u200b", "")
        .replace("\u00ad", "")
    )
    return re.sub(r"\s+", " ", s).strip()


def _txt(elem: ET.Element | None) -> str:
    if elem is None:
        return ""
    return _norm("".join(elem.itertext()))


def _strip_namespaces(root: ET.Element) -> ET.Element:
    for elem in root.iter():
        if isinstance(elem.tag, str) and "}" in elem.tag:
            elem.tag = elem.tag.split("}", 1)[1]
    return root


def _split_sentences(text: str) -> list[str]:
    clean = _norm(text)
    if not clean:
        return []
    # Split on sentence-ending punctuation followed by whitespace + capital/digit
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\(])", clean)
    return [p.strip() for p in parts if p.strip()]


def _extract_xml_sections(root: ET.Element) -> dict[str, str]:
    """Extract title, front metadata, abstract, discussion, conclusion, results, and full body text from JATS XML."""
    title_elem = root.find(".//article-title")
    title_text = _txt(title_elem) if title_elem is not None else ""

    abstract_parts = [_txt(a) for a in root.findall(".//abstract")]
    abstract_text = " ".join(p for p in abstract_parts if p)

    # Registration/front metadata: <front>, <notes>, <fn-group>, <custom-meta-group>
    reg_meta_parts: list[str] = []
    for tag in (".//front", ".//notes", ".//fn-group", ".//custom-meta-group"):
        for el in root.findall(tag):
            t = _txt(el)
            if t:
                reg_meta_parts.append(t)

    conclusion_parts: list[str] = []
    results_parts: list[str] = []
    discussion_parts: list[str] = []
    body_parts: list[str] = []

    for sec in root.findall(".//body//sec"):
        title_txt = _txt(sec.find("title")).lower()
        sec_txt = _txt(sec)
        if not sec_txt:
            continue
        if re.search(r"\b(?:trial\s+registration|clinical\s+trial\s+registration|registration)\b", title_txt):
            reg_meta_parts.append(sec_txt)
        if re.search(r"\b(?:discussion|comment|limitations?|introduction|background)\b", title_txt):
            discussion_parts.append(sec_txt)
        if re.search(r"\b(?:conclusion|conclusions|summary|interpretation)\b", title_txt):
            conclusion_parts.append(sec_txt)
        if re.search(r"\b(?:result|results|finding|findings|outcome|outcomes|efficacy|safety)\b", title_txt):
            results_parts.append(sec_txt)

    # Also capture structured abstract conclusion subsections (<abstract><sec><title>Conclusion</title>...)
    for sec in root.findall(".//abstract//sec"):
        title_txt = _txt(sec.find("title")).lower()
        if re.search(r"\b(?:conclusion|conclusions|interpretation)\b", title_txt):
            conclusion_parts.append(_txt(sec))

    body_elem = root.find(".//body")
    if body_elem is not None:
        body_parts.append(_txt(body_elem))

    full_text = _norm(" ".join(p for p in [title_text, abstract_text, *body_parts] if p))
    return {
        "title": _norm(title_text),
        "reg_meta": _norm(" ".join(reg_meta_parts)),
        "abstract": _norm(abstract_text),
        "discussion": _norm(" ".join(discussion_parts)),
        "conclusion": _norm(" ".join(conclusion_parts)),
        "results": _norm(" ".join(results_parts)),
        "body": _norm(" ".join(body_parts)),
        "full": full_text,
    }


def _extract_text_sections(text: str) -> dict[str, str]:
    """Heuristic section extractor for plain-text / Markdown papers."""
    raw_lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    title_text = ""
    if raw_lines:
        first_ln = re.sub(r"^(?:#+\s*|title\s*:\s*)", "", raw_lines[0], flags=re.I).strip()
        if 3 <= len(first_ln) <= 240 and not re.match(r"^(?:abstract|introduction|methods|results|discussion)\b", first_ln, re.I):
            title_text = _norm(first_ln)

    clean = _norm(text)
    abs_m = re.search(
        r"(?i)\babstract\b[:\s]+(.*?)(?=\b(?:introduction|background|methods|materials\s+and\s+methods)\b|$)",
        clean,
    )
    disc_m = re.search(
        r"(?i)\bdiscussion\b[:\s]+(.*?)(?=\b(?:conclusions?|references|acknowledg|funding|conflict|trial\s+registration)\b|$)",
        clean,
    )
    conc_m = re.search(
        r"(?i)\b(?:conclusions?|interpretation)\b[:\s]+(.*?)(?=\b(?:references|acknowledg|funding|conflict|trial\s+registration)\b|$)",
        clean,
    )
    return {
        "title": title_text,
        "reg_meta": "",
        "abstract": abs_m.group(1).strip() if abs_m else "",
        "discussion": disc_m.group(1).strip() if disc_m else "",
        "conclusion": conc_m.group(1).strip() if conc_m else "",
        "results": clean,
        "body": clean,
        "full": clean,
    }


# ---------------------------------------------------------------------------
# 1. OUTCOME_SWITCHING (ClinicalTrials.gov v2 live & offline comparator)
# ---------------------------------------------------------------------------

NCT_RE = re.compile(r"\b(NCT\d{8})\b", re.IGNORECASE)

_OUTCOME_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "between", "by", "change", "changes",
    "compared", "comparison", "count", "day", "days", "difference", "during",
    "endpoint", "endpoints", "end", "evaluated", "evaluation", "event", "events",
    "follow", "followup", "for", "from", "group", "groups", "in", "incidence",
    "index", "level", "levels", "mean", "measure", "measured", "measurement",
    "median", "month", "months", "number", "of", "on", "or", "outcome", "outcomes",
    "overall", "participant", "participants", "patient", "patients", "percent",
    "percentage", "period", "point", "points", "post", "pre", "primary",
    "proportion", "rate", "rates", "ratio", "reduction", "relative", "scale",
    "score", "scores", "secondary", "study", "subject", "subjects", "the", "time",
    "to", "total", "treatment", "up", "value", "values", "vs", "versus", "week",
    "weeks", "with", "within", "year", "years", "baseline", "after", "before",
    "all", "any", "per", "assessed", "assessment",
})


def extract_nct_ids(text: str) -> list[str]:
    """Return deduplicated uppercase NCT IDs in order of appearance."""
    seen: list[str] = []
    for m in NCT_RE.finditer(text or ""):
        nid = m.group(1).upper()
        if nid not in seen:
            seen.append(nid)
    return seen


def fetch_ctgov_study(nct_id: str, timeout: int = 15) -> dict[str, Any]:
    """Fetch a ClinicalTrials.gov v2 study record using stdlib urllib.request."""
    nid = nct_id.strip().upper()
    url = f"https://clinicaltrials.gov/api/v2/studies/{nid}"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "literature-audit-factory/1.0 (open-science-audit)",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


_TRIAL_REG_PHRASE_RE = re.compile(
    r"(?:trial\s+registration|clinical\s*trials?\.gov\s+(?:identifier|number|id|registration|registry)?|"
    r"registered\s+(?:at|with|in|under)\s+clinical\s*trials?\.gov|"
    r"registration\s+(?:number|id))[:\s,#()\-]{0,35}(NCT\d{8})\b",
    re.IGNORECASE,
)

_TITLE_STOPWORDS = _OUTCOME_STOPWORDS | frozenset({
    "randomized", "randomised", "controlled", "trial", "clinical", "double", "blind",
    "placebo", "multicenter", "multicentre", "phase", "open", "label", "prospective",
    "retrospective", "cohort", "efficacy", "safety", "effect", "effects", "versus",
})


def _title_tokens(title: str) -> set[str]:
    raw_toks = re.findall(r"[a-z0-9]+", _norm(title).lower())
    toks = {t for t in raw_toks if len(t) >= 3 and t not in _TITLE_STOPWORDS and not t.isdigit()}
    if not toks:
        toks = {t for t in raw_toks if len(t) >= 2 and not t.isdigit()}
    return toks


def title_token_overlap(paper_title: str, ctgov_titles: list[str]) -> float:
    """Compute max Jaccard token overlap between paper title and CT.gov brief/official titles."""
    p_toks = _title_tokens(paper_title)
    if not p_toks:
        return 0.0
    best = 0.0
    for ct in ctgov_titles:
        c_toks = _title_tokens(ct)
        if not c_toks:
            continue
        inter = len(p_toks & c_toks)
        union = len(p_toks | c_toks)
        if union > 0:
            best = max(best, inter / union)
    return best


def _extract_priority_ncts(sections: dict[str, str], full_text: str) -> list[str]:
    """Return NCT IDs appearing in abstract, front/trial-registration metadata, or explicit registration phrases."""
    priority: list[str] = []
    for blob in (sections.get("abstract", ""), sections.get("reg_meta", "")):
        for nid in extract_nct_ids(blob):
            if nid not in priority:
                priority.append(nid)
    for m in _TRIAL_REG_PHRASE_RE.finditer(full_text or ""):
        nid = m.group(1).upper()
        if nid not in priority:
            priority.append(nid)
    return priority


def filter_own_trial_ncts(
    nct_ids: list[str],
    sections: dict[str, str],
    full_text: str,
    ctgov_titles_by_nct: dict[str, list[str]] | None = None,
    min_title_overlap: float = 0.25,
) -> list[str]:
    """Keep own-trial NCTs (abstract/registration metadata or title overlap >= 0.25); skip Discussion comparators."""
    if not nct_ids:
        return []
    priority_ncts = set(_extract_priority_ncts(sections, full_text))
    discussion_ncts = set(extract_nct_ids(sections.get("discussion", "")))
    paper_title = sections.get("title", "")
    titles_map = ctgov_titles_by_nct or {}

    kept: list[str] = []
    for nid in nct_ids:
        ct_titles = titles_map.get(nid) or []
        has_title_check = bool(paper_title and ct_titles)
        overlap = title_token_overlap(paper_title, ct_titles) if has_title_check else 0.0

        # 1. Explicitly prioritized: abstract or trial-registration metadata
        if nid in priority_ncts:
            kept.append(nid)
            continue

        # 2. Strong title-to-CT.gov token overlap confirms own trial even if cited in body/Discussion
        if has_title_check and overlap >= min_title_overlap:
            kept.append(nid)
            continue

        # 3. Discussion/background-only NCT without abstract/registration anchor or title overlap -> skip comparator
        if nid in discussion_ncts:
            continue

        # 4. If abstract/registration metadata already identified own trial NCT(s), skip extra body NCTs
        if priority_ncts:
            continue

        # 5. Fallback for minimal body-only snippets: reject only if titles exist and fail overlap threshold
        if has_title_check and overlap < min_title_overlap:
            continue

        kept.append(nid)
    return kept


def _parse_ctgov_record(raw: dict[str, Any], nct_id: str) -> dict[str, Any]:
    """Normalize either a raw ClinicalTrials.gov v2 JSON or simplified offline fixture."""
    proto = raw.get("protocolSection") if isinstance(raw.get("protocolSection"), dict) else raw
    ident_mod = proto.get("identificationModule") if isinstance(proto.get("identificationModule"), dict) else proto
    outcomes_mod = proto.get("outcomesModule") if isinstance(proto.get("outcomesModule"), dict) else proto
    design_mod = proto.get("designModule") if isinstance(proto.get("designModule"), dict) else proto

    titles: list[str] = []
    for key in ("briefTitle", "officialTitle", "brief_title", "official_title", "title"):
        t = str(ident_mod.get(key) or proto.get(key) or "").strip()
        if t and t not in titles:
            titles.append(t)

    def _extract_measures(items: Any) -> list[str]:
        out: list[str] = []
        if not isinstance(items, list):
            return out
        for it in items:
            if isinstance(it, str) and it.strip():
                out.append(it.strip())
            elif isinstance(it, dict):
                m = str(it.get("measure") or it.get("title") or "").strip()
                if m:
                    out.append(m)
        return out

    primaries = _extract_measures(
        outcomes_mod.get("primaryOutcomes") or proto.get("primary_outcomes") or []
    )
    secondaries = _extract_measures(
        outcomes_mod.get("secondaryOutcomes") or proto.get("secondary_outcomes") or []
    )

    enroll_val: int | None = None
    enroll_info = design_mod.get("enrollmentInfo")
    if isinstance(enroll_info, dict) and enroll_info.get("count") is not None:
        try:
            enroll_val = int(enroll_info["count"])
        except (TypeError, ValueError):
            enroll_val = None
    elif proto.get("enrollment") is not None:
        try:
            enroll_val = int(proto["enrollment"])
        except (TypeError, ValueError):
            enroll_val = None
    elif proto.get("target_enrollment") is not None:
        try:
            enroll_val = int(proto["target_enrollment"])
        except (TypeError, ValueError):
            enroll_val = None

    return {
        "nct_id": nct_id,
        "titles": titles,
        "primary_outcomes": primaries,
        "secondary_outcomes": secondaries,
        "enrollment": enroll_val,
    }


def _outcome_tokens(phrase: str) -> set[str]:
    clean = _norm(phrase).lower()
    raw_toks = re.findall(r"[a-z0-9]+", clean)
    toks = {t for t in raw_toks if len(t) >= 2 and t not in _OUTCOME_STOPWORDS and not t.isdigit()}
    if not toks:
        toks = {t for t in raw_toks if len(t) >= 2}
    return toks


def _outcome_matches_text(measure: str, text: str) -> bool:
    """Return True if a registered outcome measure is substantively represented in text."""
    if not measure or not text:
        return False
    m_low = _norm(measure).lower()
    t_low = _norm(text).lower()
    if len(m_low) >= 6 and m_low in t_low:
        return True
    m_toks = _outcome_tokens(measure)
    if not m_toks:
        return False
    t_toks = set(re.findall(r"[a-z0-9]+", t_low))
    # Prefix stem match (e.g. "mortality" vs "mortality", "survival" vs "survive", "hospitalization" vs "hospitalizations")
    hits = 0
    for mt in m_toks:
        if mt in t_toks:
            hits += 1
        elif len(mt) >= 6 and any(tt.startswith(mt[:6]) for tt in t_toks if len(tt) >= 6):
            hits += 1
    ratio = hits / len(m_toks)
    if len(m_toks) == 1:
        return hits == 1
    if len(m_toks) == 2:
        return hits >= 2 or (hits == 1 and any(len(mt) >= 7 and mt in t_toks for mt in m_toks))
    return ratio >= 0.50 and hits >= 2


_PRIMARY_SENT_RE = re.compile(
    r"\b(?:primary\s+(?:outcome|endpoint|end-?point|efficacy\s+(?:outcome|endpoint|end-?point)|"
    r"objective|measure)s?|co-?primary\s+(?:outcome|endpoint|end-?point)s?)\b",
    re.IGNORECASE,
)
_SECONDARY_SENT_RE = re.compile(
    r"\b(?:secondary\s+(?:outcome|endpoint|end-?point|efficacy\s+(?:outcome|endpoint|end-?point)|"
    r"objective|measure)s?|exploratory\s+(?:outcome|endpoint|end-?point)s?)\b",
    re.IGNORECASE,
)

_PUBLISHED_N_PATTERNS = [
    re.compile(
        r"\b(?:a\s+total\s+of\s+)?(\d{1,3}(?:,\d{3})+|\d+)\s+"
        r"(?:eligible\s+)?(?:patients?|participants?|subjects?|adults?|children|individuals?|infants?)\s+"
        r"(?:were\s+)?(?:randomly\s+assigned|randomized|randomised|enrolled|recruited|allocated|included)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:randomly\s+assigned|randomized|randomised|enrolled|recruited)\s+"
        r"(?:a\s+total\s+of\s+)?(\d{1,3}(?:,\d{3})+|\d+)\s+"
        r"(?:patients?|participants?|subjects?|adults?|children|individuals?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:randomized|randomised|enrolled)\s*\(\s*[Nn]\s*=\s*(\d{1,3}(?:,\d{3})+|\d+)\s*\)",
        re.IGNORECASE,
    ),
]


def _extract_published_enrollment(text: str) -> int | None:
    """Extract total published randomized/enrolled N from paper prose."""
    candidates: list[int] = []
    for pat in _PUBLISHED_N_PATTERNS:
        for m in pat.finditer(text):
            try:
                val = int(m.group(1).replace(",", ""))
                if 10 <= val <= 1_000_000:
                    candidates.append(val)
            except ValueError:
                continue
    return max(candidates) if candidates else None


def scan_outcome_switching(
    text: str,
    paper_id: str = "unknown",
    *,
    ctgov_live: bool = False,
    ctgov_fixtures: dict[str, Any] | None = None,
    root: ET.Element | None = None,
    own_trial_only: bool = True,
    min_title_overlap: float = 0.25,
) -> list[dict[str, Any]]:
    """Compare registered ClinicalTrials.gov primary/secondary outcomes & N against paper text."""
    if not ctgov_live and not ctgov_fixtures:
        return []

    sections = _extract_xml_sections(root) if root is not None else _extract_text_sections(text)
    full_text = sections["full"] or _norm(text)
    nct_ids = extract_nct_ids(full_text)
    if not nct_ids:
        return []

    # Build lookup for fixtures (supports {"NCT...": {...}} or single study dict)
    fixture_map: dict[str, dict[str, Any]] = {}
    if isinstance(ctgov_fixtures, dict):
        if "protocolSection" in ctgov_fixtures or "primaryOutcomes" in ctgov_fixtures or "primary_outcomes" in ctgov_fixtures:
            nid = (
                (ctgov_fixtures.get("protocolSection") or {}).get("identificationModule", {}).get("nctId")
                or ctgov_fixtures.get("nctId")
                or ctgov_fixtures.get("nct_id")
                or nct_ids[0]
            )
            fixture_map[str(nid).upper()] = ctgov_fixtures
        else:
            for k, v in ctgov_fixtures.items():
                if isinstance(v, dict):
                    fixture_map[str(k).upper()] = v

    # Fetch/parse records first for candidate NCTs (skipping obvious Discussion-only comparators
    # when live API is used and no paper title exists to confirm ownership)
    priority_ncts = set(_extract_priority_ncts(sections, full_text))
    discussion_ncts = set(extract_nct_ids(sections.get("discussion", "")))
    parsed_records: dict[str, dict[str, Any]] = {}
    titles_by_nct: dict[str, list[str]] = {}
    for nct_id in nct_ids:
        raw_rec: dict[str, Any] | None = fixture_map.get(nct_id)
        if raw_rec is None and ctgov_live:
            if own_trial_only and nct_id in discussion_ncts and nct_id not in priority_ncts and not sections.get("title"):
                continue
            try:
                raw_rec = fetch_ctgov_study(nct_id)
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
                continue
        if not raw_rec:
            continue
        rec = _parse_ctgov_record(raw_rec, nct_id)
        parsed_records[nct_id] = rec
        if rec.get("titles"):
            titles_by_nct[nct_id] = rec["titles"]

    if own_trial_only:
        candidate_ncts = filter_own_trial_ncts(
            list(parsed_records.keys()),
            sections,
            full_text,
            ctgov_titles_by_nct=titles_by_nct,
            min_title_overlap=min_title_overlap,
        )
    else:
        candidate_ncts = list(parsed_records.keys())

    # Split into primary-declared vs secondary-declared sentences
    compare_text = " ".join(p for p in [sections["abstract"], sections["results"], sections["body"]] if p) or full_text
    sentences = _split_sentences(compare_text)
    primary_sents = [s for s in sentences if _PRIMARY_SENT_RE.search(s)]
    secondary_sents = [s for s in sentences if _SECONDARY_SENT_RE.search(s) and not _PRIMARY_SENT_RE.search(s)]
    primary_blob = " ".join(primary_sents)
    secondary_blob = " ".join(secondary_sents)

    flags: list[dict[str, Any]] = []
    for nct_id in candidate_ncts:
        rec = parsed_records[nct_id]
        primaries = rec["primary_outcomes"]
        secondaries = rec["secondary_outcomes"]
        reg_n = rec["enrollment"]

        unreported: list[str] = []
        demoted: list[str] = []
        promoted: list[str] = []

        for po in primaries:
            in_paper = _outcome_matches_text(po, compare_text)
            if not in_paper:
                unreported.append(po)
            elif primary_blob and not _outcome_matches_text(po, primary_blob) and _outcome_matches_text(po, secondary_blob):
                demoted.append(po)

        if primary_blob:
            for so in secondaries:
                # Skip secondary outcomes that share >=50% tokens with a registered primary
                so_toks = _outcome_tokens(so)
                if any(
                    so_toks and len(so_toks & _outcome_tokens(po)) / len(so_toks) >= 0.50
                    for po in primaries
                ):
                    continue
                if _outcome_matches_text(so, primary_blob):
                    promoted.append(so)

        if unreported or demoted or promoted:
            subtypes: list[str] = []
            parts: list[str] = []
            if unreported:
                subtypes.append("unreported_primary")
                parts.append(f"unreported registered primary: {unreported[0]}")
            if demoted:
                subtypes.append("demoted_primary")
                parts.append(f"demoted registered primary: {demoted[0]}")
            if promoted:
                subtypes.append("promoted_secondary")
                parts.append(f"promoted registered secondary: {promoted[0]}")
            flags.append({
                "paper_id": paper_id,
                "detector": "OUTCOME_SWITCHING",
                "subtype": "+".join(subtypes),
                "severity": "high",
                "nct_id": nct_id,
                "unreported_primaries": unreported,
                "demoted_primaries": demoted,
                "promoted_secondaries": promoted,
                "quote": f"{nct_id}: {'; '.join(parts)}",
            })

        # Sample-size shortfall (>=25% below registered target enrollment)
        if reg_n is not None and reg_n >= 20:
            pub_n = _extract_published_enrollment(compare_text)
            if pub_n is not None and pub_n < reg_n:
                shortfall = (reg_n - pub_n) / reg_n
                if shortfall >= 0.25:
                    flags.append({
                        "paper_id": paper_id,
                        "detector": "OUTCOME_SWITCHING",
                        "subtype": "sample_size_shortfall",
                        "severity": "high",
                        "nct_id": nct_id,
                        "registered_n": reg_n,
                        "published_n": pub_n,
                        "shortfall_pct": round(shortfall * 100.0, 1),
                        "quote": (
                            f"{nct_id}: published N={pub_n} vs registered enrollment N={reg_n} "
                            f"({shortfall * 100.0:.1f}% shortfall >= 25%)"
                        ),
                    })

    return flags


# ---------------------------------------------------------------------------
# 2. SUBGROUP_SPIN (Non-significant primary + celebratory subgroup/secondary)
# ---------------------------------------------------------------------------

_PVAL_EXTRACT_RE = re.compile(
    r"(?<![A-Za-z0-9_])[pP]\s*(?:[- ]?value)?\s*([=<>≤≥])\s*(0?\.\d+|1(?:\.0+)?)(?![\d.]*\d)(?!\s*(?:[×xX\*]\s*10|[eE][+-]?\d))"
)

_PRIMARY_NONSIG_PHRASE_RE = re.compile(
    r"\b(?:no\s+(?:statistically\s+)?significant\s+(?:difference|effect|benefit|reduction|improvement|change|association)|"
    r"did\s+not\s+(?:significantly\s+)?(?:differ|reduce|improve|meet|reach|achieve|show|demonstrate)|"
    r"failed\s+to\s+(?:meet|reach|achieve|show|demonstrate)|"
    r"was\s+not\s+(?:statistically\s+)?significant(?:ly)?|"
    r"were\s+not\s+(?:statistically\s+)?significant(?:ly)?|"
    r"not\s+(?:statistically\s+)?significant\b|"
    r"no\s+difference\s+in\s+(?:the\s+)?primary)\b",
    re.IGNORECASE,
)

_SUBGROUP_OR_SECONDARY_RE = re.compile(
    r"\b(?:sub[\s\-]?groups?|post[\s\-]?hoc|secondary\s+(?:outcome|endpoint|end-?point|analysis|analyses|efficacy)|"
    r"stratified\s+analys|prespecified\s+sub[\s\-]?group|"
    r"(?:in|among)\s+(?:the\s+)?(?:patients?|participants?|subjects?|women|men|older|younger|elderly)\s+"
    r"(?:aged|with|who|receiving|having))\b",
    re.IGNORECASE,
)

_SPIN_CELEBRATORY_RE = re.compile(
    r"\b(?:significantly\s+(?:reduced|improved|increased|lowered|decreased|prolonged|enhanced|benefited|prevented)|"
    r"significant\s+(?:clinical\s+)?(?:benefit|improvement|reduction|efficacy|advantage|effect)|"
    r"demonstrated\s+(?:a\s+)?(?:significant\s+)?(?:benefit|efficacy|improvement|reduction)|"
    r"provides?\s+(?:a\s+)?(?:significant\s+)?(?:clinical\s+)?(?:benefit|efficacy)|"
    r"effective\s+(?:in|for)\b|clinically\s+meaningful|supports?\s+(?:the\s+)?use\s+of|"
    r"favorable\s+effect|promising\s+(?:efficacy|benefit))\b",
    re.IGNORECASE,
)

_MULTIPLICITY_GUARD_RE = re.compile(
    r"\b(?:bonferroni|holm(?:-?bonferroni|-?sidak)?|benjamini|hochberg|\bfdr\b|"
    r"false\s+discovery\s+rate|q[\s\-]?value|multiplicity|"
    r"multiple[\s\-]+(?:testing|comparison|comparisons|hypothesis|hypotheses)\s+(?:adjust\w*|correct\w*)|"
    r"p[\s\-]?value\s+adjust\w*|adjusted\s+p[\s\-]?value|p_?adj|padj|"
    r"sidak|šidák|tukey|dunnett|scheff[eé]|dunn(?:'s)?|games[\s\-]?howell|"
    r"family[\s\-]?wise|\bfwer\b|hierarchical\s+(?:testing|gatekeeping)|gatekeeping|"
    r"step[\s\-]?down|step[\s\-]?up|westfall[\s\-]?young)\b",
    re.IGNORECASE,
)

_SPIN_CAUTION_GUARD_RE = re.compile(
    r"\b(?:hypothesis[\s\-]+generating|exploratory\s+only|interpreted\s+with\s+caution|"
    r"interpret\s+with\s+caution|not\s+adjusted\s+for\s+multiplicity|"
    r"without\s+adjustment\s+for\s+multiplicity|cannot\s+be\s+considered\s+definitive|"
    r"should\s+not\s+be\s+used\s+to\s+guide|no\s+definitive\s+conclusion|"
    r"chance\s+finding|type\s*i\s+error)\b",
    re.IGNORECASE,
)


def _extract_pvals_in_text(text: str) -> list[tuple[str, float]]:
    out: list[tuple[str, float]] = []
    for m in _PVAL_EXTRACT_RE.finditer(text):
        op = m.group(1).replace("≤", "<").replace("≥", ">")
        try:
            val = float(m.group(2))
        except ValueError:
            continue
        if 0.0 <= val <= 1.0:
            out.append((op, val))
    return out


def _is_sig_p(op: str, val: float) -> bool:
    return (op in ("=", "<") and val < 0.05) or (op == "<" and val == 0.05)


def _is_nonsig_p(op: str, val: float) -> bool:
    return (op in ("=", ">") and val > 0.05) or (op == ">" and val == 0.05)


def scan_subgroup_spin(
    text: str,
    paper_id: str = "unknown",
    *,
    root: ET.Element | None = None,
) -> list[dict[str, Any]]:
    """Flag non-significant primary endpoint paired with celebratory subgroup/secondary p<0.05."""
    sections = _extract_xml_sections(root) if root is not None else _extract_text_sections(text)
    scope_text = " ".join(p for p in [sections["abstract"], sections["conclusion"]] if p)
    if not scope_text:
        scope_text = sections["full"] or _norm(text)
    if not scope_text:
        return []

    # Guard: multiplicity adjustment or explicit exploratory/hypothesis-generating caution
    if _MULTIPLICITY_GUARD_RE.search(scope_text) or _SPIN_CAUTION_GUARD_RE.search(scope_text):
        return []

    sentences = _split_sentences(scope_text)
    primary_nonsig_sent: str | None = None
    primary_idx = -1

    for idx, sent in enumerate(sentences):
        if not _PRIMARY_SENT_RE.search(sent):
            continue
        pvals = _extract_pvals_in_text(sent)
        has_nonsig_phrase = bool(_PRIMARY_NONSIG_PHRASE_RE.search(sent))
        has_nonsig_p = any(_is_nonsig_p(op, v) for op, v in pvals)
        has_sig_p = any(_is_sig_p(op, v) for op, v in pvals)
        if (has_nonsig_phrase or has_nonsig_p) and not has_sig_p:
            primary_nonsig_sent = sent
            primary_idx = idx
            break

    if primary_nonsig_sent is None:
        return []

    # Look for subgroup/secondary p < 0.05 and/or celebratory conclusion highlighting it
    subgroup_sig_sent: str | None = None
    celebratory_sent: str | None = None
    tail_sents = sentences[primary_idx + 1 :] if primary_idx >= 0 else sentences

    for sent in tail_sents:
        pvals = _extract_pvals_in_text(sent)
        has_sig_p = any(_is_sig_p(op, v) for op, v in pvals)
        has_sub = bool(_SUBGROUP_OR_SECONDARY_RE.search(sent))
        has_celeb = bool(_SPIN_CELEBRATORY_RE.search(sent))
        if has_sub and has_sig_p:
            subgroup_sig_sent = sent
        if has_celeb and (has_sub or has_sig_p or subgroup_sig_sent is not None):
            # Ensure celebratory sentence isn't negated ("no significant benefit")
            if not re.search(r"\b(?:no|not|without|failed\s+to)\s+(?:statistically\s+)?significant", sent, re.I):
                celebratory_sent = sent

    if subgroup_sig_sent is not None and (celebratory_sent is not None or _SPIN_CELEBRATORY_RE.search(subgroup_sig_sent)):
        return [{
            "paper_id": paper_id,
            "detector": "SUBGROUP_SPIN",
            "severity": "medium",
            "primary_sentence": primary_nonsig_sent[:220],
            "spin_sentence": (celebratory_sent or subgroup_sig_sent)[:220],
            "quote": (
                f"Non-significant primary ({primary_nonsig_sent[:110]}) paired with "
                f"unadjusted subgroup/secondary claim ({(celebratory_sent or subgroup_sig_sent)[:110]})"
            ),
        }]
    return []


# ---------------------------------------------------------------------------
# 3. CONSORT_ATTRITION_IMBALANCE
# ---------------------------------------------------------------------------

_ITT_SENSITIVITY_GUARD_RE = re.compile(
    r"\b(?:multiple\s+imputation|sensitivity\s+analys[ei]s\s+(?:for|to\s+assess|regarding|accounting\s+for|assuming)\s+"
    r"(?:missing|attrition|dropout|loss\s+to\s+follow)|"
    r"(?:missing\s+data|attrition|dropout)[^.]{0,60}sensitivity\s+analys|"
    r"tipping[\s\-]?point\s+analys|pattern[\s\-]?mixture|"
    r"worst[\s\-]?case\s+imputation|last\s+observation\s+carried\s+forward|\bLOCF\b|"
    r"baseline\s+observation\s+carried\s+forward|\bBOCF\b|"
    r"mixed[\s\-]?model\s+repeated\s+measures|\bMMRM\b|"
    r"(?:intention[\s\-]?to[\s\-]?treat|\bITT\b)[^.]{0,50}(?:imput|all\s+randomized|sensitivity))\b",
    re.IGNORECASE,
)

_ROW_RANDOMIZED_RE = re.compile(
    r"^(?:patients?\s+|participants?\s+)?(?:randomized|randomised|allocated(?:\s+to\s+intervention)?|assigned|enrolled)\b",
    re.IGNORECASE,
)
_ROW_ANALYZED_RE = re.compile(
    r"^(?:patients?\s+|participants?\s+)?(?:analyzed|analysed|included\s+in\s+(?:the\s+)?(?:primary\s+)?analysis|"
    r"completed(?:\s+study|\s+follow[\s\-]?up)?|evaluated|per[\s\-]?protocol)\b",
    re.IGNORECASE,
)
_ROW_LOST_RE = re.compile(
    r"^(?:lost\s+to\s+follow[\s\-]?up|withdrew|withdrawn|discontinued|dropped\s+out|attrition)\b",
    re.IGNORECASE,
)


def _first_int(cell: str) -> int | None:
    m = re.match(r"^\s*(\d{1,3}(?:,\d{3})+|\d+)\b", _norm(cell))
    if not m:
        return None
    try:
        return int(m.group(1).replace(",", ""))
    except ValueError:
        return None


def _eval_attrition_arms(
    arms: list[tuple[str, int, int]],
    paper_id: str,
    source: str,
) -> list[dict[str, Any]]:
    """Evaluate [(arm_label, randomized_n, analyzed_n), ...] for overall >=25% or diff >=10pp."""
    valid = [(lbl, r, a) for lbl, r, a in arms if r >= 10 and 0 < a <= r]
    if not valid:
        return []
    tot_r = sum(r for _, r, _ in valid)
    tot_a = sum(a for _, _, a in valid)
    if tot_r < 20 or tot_a == tot_r:
        return []

    overall_attr = (tot_r - tot_a) / tot_r
    arm_attrs = [((r - a) / r, lbl, r, a) for lbl, r, a in valid]
    diff_pp = (max(x[0] for x in arm_attrs) - min(x[0] for x in arm_attrs)) if len(arm_attrs) >= 2 else 0.0

    reasons: list[str] = []
    if overall_attr >= 0.25:
        reasons.append(f"overall attrition {overall_attr * 100.0:.1f}% >= 25% ({tot_a}/{tot_r} analyzed)")
    if len(arm_attrs) >= 2 and diff_pp >= 0.10:
        hi = max(arm_attrs, key=lambda x: x[0])
        lo = min(arm_attrs, key=lambda x: x[0])
        reasons.append(
            f"differential arm attrition {diff_pp * 100.0:.1f}pp >= 10pp "
            f"({hi[1]}: {hi[0] * 100.0:.1f}% [{hi[3]}/{hi[2]}] vs {lo[1]}: {lo[0] * 100.0:.1f}% [{lo[3]}/{lo[2]}])"
        )
    if not reasons:
        return []

    return [{
        "paper_id": paper_id,
        "detector": "CONSORT_ATTRITION_IMBALANCE",
        "severity": "high",
        "source": source,
        "overall_attrition_pct": round(overall_attr * 100.0, 1),
        "differential_attrition_pp": round(diff_pp * 100.0, 1),
        "arms": [{"arm": lbl, "randomized": r, "analyzed": a, "attrition_pct": round((r - a) / r * 100.0, 1)} for lbl, r, a in valid],
        "quote": "; ".join(reasons),
    }]


def _extract_attrition_from_tables(root: ET.Element, paper_id: str) -> list[dict[str, Any]]:
    flags: list[dict[str, Any]] = []
    for ti, wrap in enumerate(root.findall(".//table-wrap")):
        tbl = wrap.find(".//table")
        if tbl is None:
            continue
        lbl = _txt(wrap.find("label")) or f"Table {ti + 1}"
        # Extract header cells
        thead = tbl.find("thead")
        hdr_rows = thead.findall(".//tr") if thead is not None else tbl.findall(".//tr")[:1]
        headers = [_txt(c) for c in (hdr_rows[-1] if hdr_rows else []) if c.tag in ("th", "td")]

        rand_row: list[str] | None = None
        anal_row: list[str] | None = None
        lost_row: list[str] | None = None

        for tr in tbl.findall(".//tr"):
            cells = [_txt(c) for c in tr if c.tag in ("th", "td")]
            if len(cells) < 2:
                continue
            r0 = cells[0]
            if _ROW_RANDOMIZED_RE.search(r0) and not re.search(r"\bnot\s+random", r0, re.I):
                rand_row = cells
            elif _ROW_ANALYZED_RE.search(r0):
                anal_row = cells
            elif _ROW_LOST_RE.search(r0):
                lost_row = cells

        if rand_row is None or (anal_row is None and lost_row is None):
            continue

        arms: list[tuple[str, int, int]] = []
        n_cols = min(len(rand_row), len(anal_row) if anal_row is not None else len(lost_row))  # type: ignore[arg-type]
        for ci in range(1, n_cols):
            col_hdr = headers[ci] if ci < len(headers) else f"Arm {ci}"
            if re.search(r"\b(?:total|overall|all|p[\s\-]?value)\b", col_hdr, re.I):
                continue
            r_val = _first_int(rand_row[ci])
            if r_val is None:
                continue
            if anal_row is not None:
                a_val = _first_int(anal_row[ci])
            else:
                l_val = _first_int(lost_row[ci])  # type: ignore[index]
                a_val = (r_val - l_val) if l_val is not None else None
            if a_val is not None and 0 < a_val <= r_val:
                arms.append((col_hdr or f"Arm {ci}", r_val, a_val))

        if arms:
            flags.extend(_eval_attrition_arms(arms, paper_id, source=f"table:{lbl}"))
    return flags


def _extract_attrition_from_prose(text: str, paper_id: str) -> list[dict[str, Any]]:
    # Pattern 1: Per-arm "Arm A: 100 randomized, 68 analyzed; Arm B: 100 randomized, 94 analyzed"
    per_arm_matches = re.findall(
        r"([A-Za-z0-9][A-Za-z0-9\s\-]{0,24}?)\s*:\s*(\d+)\s+(?:patients?\s+)?(?:randomized|randomised|allocated)[^.;]{0,30}?(\d+)\s+(?:patients?\s+)?(?:analyzed|analysed|completed|evaluated)",
        text,
        re.IGNORECASE,
    )
    if len(per_arm_matches) >= 2:
        arms = [(lbl.strip(), int(r), int(a)) for lbl, r, a in per_arm_matches]
        res = _eval_attrition_arms(arms, paper_id, source="prose_per_arm")
        if res:
            return res

    # Pattern 2: "X randomized to <arm1> and Y to <arm2>; A in <arm1> and B in <arm2> were analyzed"
    m_two = re.search(
        r"(\d+)\s+(?:patients?|participants?)\s+(?:were\s+)?(?:randomized|randomised|assigned)\s+to\s+([A-Za-z0-9\- ]{1,25}?)\s+"
        r"and\s+(\d+)\s+to\s+([A-Za-z0-9\- ]{1,25}?)[;,.][^.;]{0,40}?"
        r"(\d+)\s+in\s+(?:the\s+)?[A-Za-z0-9\- ]{1,25}?\s+and\s+(\d+)\s+in\s+(?:the\s+)?[A-Za-z0-9\- ]{1,25}?\s+"
        r"(?:were\s+)?(?:analyzed|analysed|included\s+in\s+(?:the\s+)?(?:primary\s+)?analysis|completed)",
        text,
        re.IGNORECASE,
    )
    if m_two:
        arms = [
            (m_two.group(2).strip(), int(m_two.group(1)), int(m_two.group(5))),
            (m_two.group(4).strip(), int(m_two.group(3)), int(m_two.group(6))),
        ]
        res = _eval_attrition_arms(arms, paper_id, source="prose_two_arm")
        if res:
            return res

    # Pattern 3: Overall "Of 200 patients randomized ..., 136 ... were analyzed / completed follow-up"
    m_ov = re.search(
        r"\b(?:of\s+)?(\d{2,5})\s+(?:patients?|participants?|subjects?)\s+(?:were\s+)?(?:randomized|randomised|enrolled)"
        r"[^.]{0,120}?\b(\d{2,5})\s+(?:\(\s*\d+(?:\.\d+)?%\s*\)\s+)?(?:patients?|participants?|subjects?\s+)?"
        r"(?:were\s+)?(?:analyzed|analysed|included\s+in\s+(?:the\s+)?(?:primary\s+)?analysis|completed\s+(?:the\s+study|follow[\s\-]?up))",
        text,
        re.IGNORECASE,
    )
    if m_ov:
        r_tot, a_tot = int(m_ov.group(1)), int(m_ov.group(2))
        if r_tot >= 20 and 0 < a_tot < r_tot:
            res = _eval_attrition_arms([("Overall", r_tot, a_tot)], paper_id, source="prose_overall")
            if res:
                return res

    return []


def scan_consort_attrition(
    text: str,
    paper_id: str = "unknown",
    *,
    root: ET.Element | None = None,
) -> list[dict[str, Any]]:
    """Flag severe overall (>=25%) or differential (>=10pp) CONSORT attrition without ITT/sensitivity disclosure."""
    sections = _extract_xml_sections(root) if root is not None else _extract_text_sections(text)
    full_text = sections["full"] or _norm(text)
    if not full_text:
        return []

    # Guard: explicit ITT imputation or missing-data sensitivity analysis disclosure
    if _ITT_SENSITIVITY_GUARD_RE.search(full_text):
        return []

    if root is not None:
        table_flags = _extract_attrition_from_tables(root, paper_id)
        if table_flags:
            return table_flags

    return _extract_attrition_from_prose(full_text, paper_id)


# ---------------------------------------------------------------------------
# 4. UNADJUSTED_MULTIPLICITY
# ---------------------------------------------------------------------------

_ALPHA_DEF_RE = re.compile(
    r"(?:(?:significance|alpha|statistical\s+significance|threshold|cutoff|cut-off)[^.]{0,45}$|"
    r"^\s*(?:was|were)\s+(?:considered|deemed|defined\s+as)\s+(?:statistically\s+)?significant)",
    re.IGNORECASE,
)

_TABLE_P_CELL_RE = re.compile(
    r"^\s*(?:p\s*)?([=<>≤≥]?)\s*(0?\.\d+|1(?:\.0+)?)\s*[*†‡#a-z]*$",
    re.IGNORECASE,
)


def _collect_prose_pvals(text: str) -> list[tuple[str, float]]:
    """Collect hypothesis-test p-values from prose, skipping alpha-threshold definitions."""
    out: list[tuple[str, float]] = []
    for m in _PVAL_EXTRACT_RE.finditer(text):
        pre = text[max(0, m.start() - 55) : m.start()]
        post = text[m.end() : min(len(text), m.end() + 55)]
        if _ALPHA_DEF_RE.search(pre) or _ALPHA_DEF_RE.search(post):
            continue
        op = m.group(1).replace("≤", "<").replace("≥", ">")
        try:
            val = float(m.group(2))
        except ValueError:
            continue
        if 0.0 <= val <= 1.0:
            out.append((op, val))
    return out


def _collect_table_pvals(root: ET.Element) -> list[tuple[str, float]]:
    """Collect p-values from non-baseline result tables."""
    out: list[tuple[str, float]] = []
    for wrap in root.findall(".//table-wrap"):
        cap = _txt(wrap.find("caption")).lower()
        # Skip baseline demographic tables (Table 1 balance checks)
        if re.search(r"\b(?:baseline\s+characteristics?|demographic\s+characteristics?|patient\s+characteristics?)\b", cap):
            continue
        tbl = wrap.find(".//table")
        if tbl is None:
            continue
        thead = tbl.find("thead")
        hdr_rows = thead.findall(".//tr") if thead is not None else tbl.findall(".//tr")[:1]
        headers = [_txt(c) for c in (hdr_rows[-1] if hdr_rows else []) if c.tag in ("th", "td")]
        p_cols = [
            i for i, h in enumerate(headers)
            if re.search(r"(?i)(?:^|\W)p(?:[\s\-]?value|[\s\-]?val)?\b", _norm(h))
        ]
        if not p_cols:
            continue
        tbody = tbl.find("tbody")
        body_rows = tbody.findall(".//tr") if tbody is not None else tbl.findall(".//tr")[1:]
        for tr in body_rows:
            cells = [_txt(c) for c in tr if c.tag in ("th", "td")]
            for ci in p_cols:
                if ci >= len(cells):
                    continue
                m = _TABLE_P_CELL_RE.match(_norm(cells[ci]))
                if not m:
                    continue
                op = (m.group(1) or "=").replace("≤", "<").replace("≥", ">")
                try:
                    val = float(m.group(2))
                except ValueError:
                    continue
                if 0.0 <= val <= 1.0:
                    out.append((op, val))
    return out


def scan_unadjusted_multiplicity(
    text: str,
    paper_id: str = "unknown",
    *,
    root: ET.Element | None = None,
) -> list[dict[str, Any]]:
    """Flag >=10 distinct hypothesis-test p-values with borderline 0.01<=p<0.05 and zero multiplicity adjustment."""
    sections = _extract_xml_sections(root) if root is not None else _extract_text_sections(text)
    full_text = sections["full"] or _norm(text)
    if not full_text:
        return []

    # Guard: any mention of multiplicity adjustment across the full paper
    if _MULTIPLICITY_GUARD_RE.search(full_text):
        return []

    # Collect p-values from prose (abstract + results/body) and tables
    if root is not None:
        # Exclude tables from prose scan so table p-values aren't double-counted
        prose_parts = [
            _txt(p)
            for p in (root.findall(".//abstract//p") + root.findall(".//body//p"))
            if p.find(".//table") is None
        ]
        prose_pvals = _collect_prose_pvals(" ".join(prose_parts))
        table_pvals = _collect_table_pvals(root)
        all_pvals = prose_pvals + table_pvals
    else:
        all_pvals = _collect_prose_pvals(full_text)

    if len(all_pvals) < 10:
        return []

    borderline = [v for op, v in all_pvals if op in ("=", "") and 0.01 <= v < 0.05]
    if not borderline:
        return []

    return [{
        "paper_id": paper_id,
        "detector": "UNADJUSTED_MULTIPLICITY",
        "severity": "medium",
        "n_pvalues": len(all_pvals),
        "n_borderline": len(borderline),
        "borderline_pvalues": sorted(borderline)[:10],
        "quote": (
            f"{len(all_pvals)} hypothesis-test p-values reported with {len(borderline)} borderline "
            f"0.01<=p<0.05 finding(s) ({', '.join(f'p={v:.3f}' for v in sorted(borderline)[:4])}) "
            f"and zero multiplicity adjustment disclosure"
        ),
    }]


# ---------------------------------------------------------------------------
# Unified entrypoints & CLI
# ---------------------------------------------------------------------------

def scan_design_xml(
    root: ET.Element,
    paper_id: str = "unknown",
    *,
    ctgov_live: bool = False,
    ctgov_fixtures: dict[str, Any] | None = None,
    own_trial_only: bool = True,
) -> list[dict[str, Any]]:
    """Run all 4 Stage-2 design/selective-reporting detectors on a JATS XML Element."""
    _strip_namespaces(root)
    sections = _extract_xml_sections(root)
    full_text = sections["full"]
    flags: list[dict[str, Any]] = []
    flags.extend(
        scan_outcome_switching(
            full_text,
            paper_id,
            ctgov_live=ctgov_live,
            ctgov_fixtures=ctgov_fixtures,
            root=root,
            own_trial_only=own_trial_only,
        )
    )
    flags.extend(scan_subgroup_spin(full_text, paper_id, root=root))
    flags.extend(scan_consort_attrition(full_text, paper_id, root=root))
    flags.extend(scan_unadjusted_multiplicity(full_text, paper_id, root=root))
    return flags


def scan_design_text(
    text: str,
    paper_id: str = "unknown",
    *,
    ctgov_live: bool = False,
    ctgov_fixtures: dict[str, Any] | None = None,
    own_trial_only: bool = True,
) -> list[dict[str, Any]]:
    """Run all 4 Stage-2 design/selective-reporting detectors on plain text / Markdown."""
    flags: list[dict[str, Any]] = []
    flags.extend(
        scan_outcome_switching(
            text,
            paper_id,
            ctgov_live=ctgov_live,
            ctgov_fixtures=ctgov_fixtures,
            root=None,
            own_trial_only=own_trial_only,
        )
    )
    flags.extend(scan_subgroup_spin(text, paper_id, root=None))
    flags.extend(scan_consort_attrition(text, paper_id, root=None))
    flags.extend(scan_unadjusted_multiplicity(text, paper_id, root=None))
    return flags


def run_self_test() -> dict[str, Any]:
    """Run built-in synthetic self-tests (precision/recall must be 100%/100%)."""
    fixtures = {
        "NCT01234567": {
            "protocolSection": {
                "identificationModule": {
                    "nctId": "NCT01234567",
                    "briefTitle": "CardioShield Trial in Acute Heart Failure",
                },
                "designModule": {"enrollmentInfo": {"count": 400, "type": "ESTIMATED"}},
                "outcomesModule": {
                    "primaryOutcomes": [{"measure": "30-day all-cause mortality"}],
                    "secondaryOutcomes": [{"measure": "6-minute walk distance"}],
                },
            }
        },
        "NCT09999999": {
            "protocolSection": {
                "identificationModule": {
                    "nctId": "NCT09999999",
                    "briefTitle": "Inhaled Bronchodilator Study in Pediatric Asthma",
                },
                "designModule": {"enrollmentInfo": {"count": 800, "type": "ESTIMATED"}},
                "outcomesModule": {
                    "primaryOutcomes": [{"measure": "Forced expiratory volume in 1 second"}],
                    "secondaryOutcomes": [{"measure": "Asthma exacerbation rate"}],
                },
            }
        },
    }

    cases: list[tuple[str, str, str | None, list[dict[str, Any]]]] = []

    # 1. Positive: OUTCOME_SWITCHING (own trial in abstract)
    xml_os = ET.fromstring(
        b"<article><front><article-meta><title-group><article-title>CardioShield in Acute Heart Failure</article-title></title-group>"
        b"<abstract><p>In randomized trial NCT01234567, 390 patients were randomized. "
        b"The primary endpoint was 6-minute walk distance at 12 weeks (p = 0.02).</p></abstract></article-meta></front></article>"
    )
    cases.append(("POS_OUTCOME_SWITCHING", "positive", "OUTCOME_SWITCHING", scan_design_xml(xml_os, "POS_OS", ctgov_fixtures=fixtures)))

    # 2. Positive: OUTCOME_SWITCHING (own trial matched via title-to-CT.gov token overlap >= 0.25)
    xml_title_match = ET.fromstring(
        b"<article><front><article-meta><title-group><article-title>CardioShield Trial in Acute Heart Failure Outcomes</article-title></title-group>"
        b"<abstract><p>We randomized 380 patients in a double-blind study. The primary endpoint was 6-minute walk distance (p = 0.03).</p></abstract>"
        b"</article-meta></front><body><sec><title>Discussion</title><p>Protocol details are archived under NCT01234567.</p></sec></body></article>"
    )
    cases.append(("POS_OWN_TRIAL_TITLE_OVERLAP", "positive", "OUTCOME_SWITCHING", scan_design_xml(xml_title_match, "POS_TITLE", ctgov_fixtures=fixtures)))

    # 3. Clean negative: Comparator NCT cited only in Discussion (skipped by own-trial filter!)
    xml_comp_disc = ET.fromstring(
        b"<article><front><article-meta><title-group><article-title>CardioShield Trial in Acute Heart Failure</article-title></title-group>"
        b"<abstract><p>In randomized trial NCT01234567, 390 patients were randomized. "
        b"The primary endpoint was 30-day all-cause mortality (p = 0.01). Secondary outcomes included 6-minute walk distance.</p></abstract>"
        b"</article-meta></front><body><sec><title>Discussion</title>"
        b"<p>Unlike prior pediatric asthma trial NCT09999999, our heart failure cohort enrolled older adults.</p></sec></body></article>"
    )
    cases.append(("NEG_COMPARATOR_IN_DISCUSSION", "negative", None, scan_design_xml(xml_comp_disc, "NEG_COMP", ctgov_fixtures=fixtures)))

    # 4. Clean negative: Comparator NCT only in Discussion when paper itself has no NCT in abstract
    xml_comp_only = ET.fromstring(
        b"<article><front><article-meta><title-group><article-title>Observational Registry of Heart Failure Biomarkers</article-title></title-group>"
        b"<abstract><p>We measured natriuretic peptides in 200 hospitalized heart failure patients.</p></abstract>"
        b"</article-meta></front><body><sec><title>Discussion</title>"
        b"<p>Our findings contrast with asthma trial NCT09999999.</p></sec></body></article>"
    )
    cases.append(("NEG_COMPARATOR_ONLY_DISCUSSION", "negative", None, scan_design_xml(xml_comp_only, "NEG_COMP_ONLY", ctgov_fixtures=fixtures)))

    # 5. Positive: SUBGROUP_SPIN
    xml_spin = ET.fromstring(
        b"<article><abstract><p>The primary outcome of 30-day mortality showed no significant difference between arms (p = 0.42). "
        b"In the subgroup of patients aged over 65 years, treatment significantly reduced events (p = 0.03). "
        b"Conclusion: Drug X provides a significant clinical benefit for older patients.</p></abstract></article>"
    )
    cases.append(("POS_SUBGROUP_SPIN", "positive", "SUBGROUP_SPIN", scan_design_xml(xml_spin, "POS_SPIN")))

    # 6. Clean negative: SUBGROUP_SPIN exploratory guard
    xml_spin_ok = ET.fromstring(
        b"<article><abstract><p>The primary outcome of 30-day mortality showed no significant difference (p = 0.48). "
        b"A nominal difference in the older subgroup (p = 0.03) is exploratory only and hypothesis-generating.</p></abstract></article>"
    )
    cases.append(("NEG_SUBGROUP_GUARD", "negative", None, scan_design_xml(xml_spin_ok, "NEG_SPIN")))

    # 7. Positive: CONSORT_ATTRITION_IMBALANCE
    xml_attr = ET.fromstring(
        b"<article><body><table-wrap><label>Table 1</label><caption><p>CONSORT Flow</p></caption>"
        b"<table><thead><tr><th>Stage</th><th>Drug</th><th>Placebo</th></tr></thead><tbody>"
        b"<tr><td>Randomized</td><td>100</td><td>100</td></tr>"
        b"<tr><td>Analyzed</td><td>70</td><td>95</td></tr>"
        b"</tbody></table></table-wrap></body></article>"
    )
    cases.append(("POS_CONSORT_ATTRITION", "positive", "CONSORT_ATTRITION_IMBALANCE", scan_design_xml(xml_attr, "POS_ATTR")))

    # 8. Positive: UNADJUSTED_MULTIPLICITY
    p_rows = "".join(
        f"<tr><td>E{i}</td><td>{pv}</td></tr>"
        for i, pv in enumerate(["0.61", "0.44", "0.28", "0.73", "0.19", "0.52", "0.85", "0.33", "0.11", "0.034", "0.041"], 1)
    )
    xml_mult = ET.fromstring(
        (
            "<article><body><table-wrap><label>Table 2</label><caption><p>Outcomes</p></caption>"
            f"<table><thead><tr><th>Endpoint</th><th>P value</th></tr></thead><tbody>{p_rows}</tbody></table>"
            "</table-wrap></body></article>"
        ).encode("utf-8")
    )
    cases.append(("POS_MULTIPLICITY", "positive", "UNADJUSTED_MULTIPLICITY", scan_design_xml(xml_mult, "POS_MULT")))

    tp = fp = fn = tn = 0
    details: list[dict[str, Any]] = []
    for name, label, expected_det, flgs in cases:
        dets = sorted({f["detector"] for f in flgs})
        if label == "positive":
            ok = expected_det in dets
            if ok:
                tp += 1
            else:
                fn += 1
        else:
            ok = len(dets) == 0
            if ok:
                tn += 1
            else:
                fp += 1
        details.append({"case": name, "label": label, "expected": expected_det, "detected": dets, "pass": ok})

    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    return {
        "status": "PASS" if (fp == 0 and fn == 0) else "FAIL",
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "cases": details,
    }


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Stage-2 design, endpoint-switching & selective-reporting scanner (pure stdlib)."
    )
    ap.add_argument("target", nargs="?", help="Path to a paper (.xml, .xml.gz, .nxml, .txt, .md)")
    ap.add_argument("--ctgov", action="store_true", help="Opt-in live ClinicalTrials.gov v2 API comparison")
    ap.add_argument("--ctgov-fixture", help="Path to offline ClinicalTrials.gov JSON fixture")
    ap.add_argument("--no-own-trial-filter", action="store_true", help="Disable own-trial NCT filter (check all NCTs including Discussion comparators)")
    ap.add_argument("--self-test", action="store_true", help="Run built-in synthetic self-test suite")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    args = ap.parse_args()

    if args.self_test:
        res = run_self_test()
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(
                f"screen_design --self-test: {res['status']} "
                f"(TP={res['tp']} FP={res['fp']} FN={res['fn']} TN={res['tn']} "
                f"precision={res['precision']*100:.1f}% recall={res['recall']*100:.1f}%)"
            )
            for c in res["cases"]:
                mark = "PASS" if c["pass"] else "FAIL"
                print(f"  [{mark}] {c['case']}: detected={c['detected']}")
        return 0 if res["status"] == "PASS" else 1

    if not args.target:
        ap.error("Provide a file path or --self-test")

    path = Path(args.target)
    if not path.is_file():
        print(f"ERROR: file not found: {path}", file=sys.stderr)
        return 2

    fixtures: dict[str, Any] | None = None
    if args.ctgov_fixture:
        fixtures = json.loads(Path(args.ctgov_fixture).read_text(encoding="utf-8"))

    own_trial_only = not args.no_own_trial_filter
    low = path.name.lower()
    paper_id = path.stem
    if low.endswith((".xml.gz", ".nxml.gz", ".xml", ".nxml")):
        raw = gzip.decompress(path.read_bytes()) if low.endswith(".gz") else path.read_bytes()
        root = ET.fromstring(raw)
        flags = scan_design_xml(
            root, paper_id, ctgov_live=args.ctgov, ctgov_fixtures=fixtures, own_trial_only=own_trial_only
        )
    else:
        text = path.read_text(encoding="utf-8", errors="replace")
        flags = scan_design_text(
            text, paper_id, ctgov_live=args.ctgov, ctgov_fixtures=fixtures, own_trial_only=own_trial_only
        )

    payload = {
        "paper_id": paper_id,
        "status": "FLAGGED" if flags else "CLEAN",
        "n_flags": len(flags),
        "detectors": sorted({f["detector"] for f in flags}),
        "flags": flags,
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"{paper_id}: {payload['status']} ({len(flags)} flag(s))")
        for fl in flags:
            print(f"  - [{fl['detector']}] ({fl.get('severity', 'info')}) {fl.get('quote', '')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
