#!/usr/bin/env python3
"""Pure-Python stdlib Author / ORCID publication portfolio fetcher (Mode 2).

Zero external dependencies (Python 3.10+ stdlib only). Queries OpenAlex and/or
Europe PMC REST APIs to assemble a deduplicated, neutral publication manifest
for a researcher (by ORCID or disambiguated author name + institution), and
optionally downloads open-access JATS full-text XML from Europe PMC so
`screen_paper.py` can run deterministic Stage-1 screening across the portfolio.

Governance & Neutrality Guardrails:
  - Always prefer `--orcid` to prevent homonym conflation; if `--author`
    resolves to multiple distinct OpenAlex profiles, the tool surfaces the top
    candidates for disambiguation rather than silently merging records.
  - Every candidate discrepancy found in downloaded XML must pass Stage 3
    (ERROR `error.reviews` Severity Taxonomy: Not an error / Minor / Major /
    Fatal), Stage 4 (dual cross-lab blind refereeing + prior-art check), and
    Stage 5 (2-day Fatal-error author right-of-reply gate) before any external
    communication.

Usage:
  python3 fetch_author_portfolio.py --orcid 0000-0002-1825-0097 --limit 20 --json
  python3 fetch_author_portfolio.py --author "Jane Doe" --institution "Stanford" --limit 15
  python3 fetch_author_portfolio.py --orcid 0000-0002-1825-0097 --download-xml ./portfolio_xml/
  python3 fetch_author_portfolio.py --self-test --json
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

USER_AGENT = "literature-audit-factory/1.0 (open-science portfolio metadata fetch; mailto:open-science@example.org)"
ORCID_RE = re.compile(r"^\d{4}-\d{4}-\d{4}-\d{3}[\dX]$")
PMCID_RE = re.compile(r"^PMC\d+$", re.IGNORECASE)

OPENALEX_BASE = "https://api.openalex.org"
EUROPEPMC_SEARCH = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
EUROPEPMC_FULLTEXT = "https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"


def normalize_orcid(raw: str) -> str:
    """Normalize an ORCID URL or bare ID into canonical XXXX-XXXX-XXXX-XXXX form."""
    cleaned = raw.strip()
    cleaned = re.sub(r"^https?://(www\.)?orcid\.org/", "", cleaned, flags=re.IGNORECASE).strip("/")
    cleaned = cleaned.upper()
    if not ORCID_RE.match(cleaned):
        raise ValueError(f"Invalid ORCID format: {raw!r} (expected XXXX-XXXX-XXXX-XXXX)")
    return cleaned


def normalize_doi(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).strip()
    s = re.sub(r"^https?://(dx\.)?doi\.org/", "", s, flags=re.IGNORECASE).strip()
    return s.lower() if s else None


def _http_get_bytes(url: str, timeout: int = 20, accept: str = "application/json") -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": accept,
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _http_get_json(url: str, timeout: int = 20) -> dict[str, Any]:
    raw = _http_get_bytes(url, timeout=timeout, accept="application/json")
    return json.loads(raw.decode("utf-8"))


def resolve_openalex_author(
    *,
    orcid: str | None = None,
    author: str | None = None,
    institution: str | None = None,
    timeout: int = 20,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Resolve an OpenAlex author profile. Returns (selected_author, candidates)."""
    if orcid:
        norm = normalize_orcid(orcid)
        url = f"{OPENALEX_BASE}/authors/https://orcid.org/{urllib.parse.quote(norm)}"
        try:
            data = _http_get_json(url, timeout=timeout)
            return _summarize_openalex_author(data), [_summarize_openalex_author(data)]
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None, []
            raise

    if not author:
        return None, []

    params = {"search": author.strip(), "per-page": "10"}
    url = f"{OPENALEX_BASE}/authors?{urllib.parse.urlencode(params)}"
    payload = _http_get_json(url, timeout=timeout)
    raw_results = payload.get("results") or []
    candidates = [_summarize_openalex_author(item) for item in raw_results]

    if institution:
        inst_q = institution.strip().lower()
        filtered = [
            c for c in candidates
            if any(inst_q in aff.lower() for aff in c.get("affiliations", []))
        ]
        if filtered:
            candidates = filtered

    if len(candidates) == 1:
        return candidates[0], candidates
    if len(candidates) > 1:
        top = candidates[0]
        second = candidates[1]
        # Only auto-select when one profile overwhelmingly dominates and institution matched
        if institution and top.get("works_count", 0) >= 3 * max(1, second.get("works_count", 0)):
            return top, candidates
        return None, candidates
    return None, []


def _summarize_openalex_author(item: dict[str, Any]) -> dict[str, Any]:
    affs: list[str] = []
    for inst in item.get("last_known_institutions") or []:
        name = inst.get("display_name")
        if name and name not in affs:
            affs.append(name)
    for aff in item.get("affiliations") or []:
        inst = aff.get("institution") or {}
        name = inst.get("display_name")
        if name and name not in affs:
            affs.append(name)
    raw_orcid = item.get("orcid")
    norm_orcid = None
    if raw_orcid:
        try:
            norm_orcid = normalize_orcid(raw_orcid)
        except ValueError:
            norm_orcid = None
    return {
        "openalex_id": item.get("id"),
        "display_name": item.get("display_name"),
        "orcid": norm_orcid,
        "works_count": int(item.get("works_count") or 0),
        "cited_by_count": int(item.get("cited_by_count") or 0),
        "affiliations": affs[:5],
    }


def fetch_openalex_works(
    openalex_author_id: str,
    *,
    since_year: int,
    limit: int = 25,
    timeout: int = 20,
) -> list[dict[str, Any]]:
    short_id = openalex_author_id.rstrip("/").split("/")[-1]
    per_page = max(1, min(100, limit))
    params = {
        "filter": f"authorships.author.id:{short_id},publication_year:>{since_year - 1},type:article",
        "sort": "publication_year:desc,cited_by_count:desc",
        "per-page": str(per_page),
        "select": "id,doi,ids,title,publication_year,primary_location,open_access,authorships,cited_by_count",
    }
    url = f"{OPENALEX_BASE}/works?{urllib.parse.urlencode(params)}"
    payload = _http_get_json(url, timeout=timeout)
    out: list[dict[str, Any]] = []
    for w in payload.get("results") or []:
        ids = w.get("ids") or {}
        pmcid = _extract_pmcid(ids.get("pmcid"))
        pmid = _extract_pmid(ids.get("pmid"))
        doi = normalize_doi(w.get("doi") or ids.get("doi"))
        loc = w.get("primary_location") or {}
        src = loc.get("source") or {}
        oa = w.get("open_access") or {}
        pos, is_corr = _extract_author_role(w.get("authorships") or [], short_id)
        out.append({
            "doi": doi,
            "pmcid": pmcid,
            "pmid": pmid,
            "openalex_id": w.get("id"),
            "title": (w.get("title") or "").strip(),
            "year": w.get("publication_year"),
            "journal": src.get("display_name") or "",
            "is_oa": bool(oa.get("is_oa")),
            "cited_by_count": int(w.get("cited_by_count") or 0),
            "author_position": pos,
            "is_corresponding": is_corr,
            "sources": ["openalex"],
        })
    return out


def _extract_pmcid(raw: str | None) -> str | None:
    if not raw:
        return None
    m = re.search(r"(PMC\d+)", str(raw), re.IGNORECASE)
    return m.group(1).upper() if m else None


def _extract_pmid(raw: str | None) -> str | None:
    if not raw:
        return None
    m = re.search(r"(\d+)", str(raw))
    return m.group(1) if m else None


def _extract_author_role(authorships: list[dict[str, Any]], short_author_id: str) -> tuple[str | None, bool]:
    for a in authorships:
        aid = ((a.get("author") or {}).get("id") or "").rstrip("/").split("/")[-1]
        if aid == short_author_id:
            return a.get("author_position"), bool(a.get("is_corresponding"))
    return None, False


def fetch_europepmc_works(
    *,
    orcid: str | None = None,
    author: str | None = None,
    institution: str | None = None,
    since_year: int,
    limit: int = 25,
    timeout: int = 20,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    if orcid:
        clauses.append(f'AUTHORID:"{normalize_orcid(orcid)}"')
    elif author:
        clauses.append(f'AUTH:"{author.strip()}"')
        if institution:
            clauses.append(f'AFF:"{institution.strip()}"')
    else:
        return []

    clauses.append(f"PUB_YEAR:[{since_year} TO 2100]")
    clauses.append("SRC:MED")
    query = " AND ".join(clauses)
    params = {
        "query": query,
        "format": "json",
        "resultType": "core",
        "pageSize": str(max(1, min(100, limit))),
        "sort": "P_PDATE_D desc",
    }
    url = f"{EUROPEPMC_SEARCH}?{urllib.parse.urlencode(params)}"
    payload = _http_get_json(url, timeout=timeout)
    results = ((payload.get("resultList") or {}).get("result")) or []
    out: list[dict[str, Any]] = []
    for r in results:
        pmcid = _extract_pmcid(r.get("pmcid"))
        pmid = _extract_pmid(r.get("pmid"))
        doi = normalize_doi(r.get("doi"))
        year_raw = r.get("pubYear")
        year = int(year_raw) if year_raw and str(year_raw).isdigit() else None
        is_oa = str(r.get("isOpenAccess") or "").upper() == "Y" or bool(pmcid)
        out.append({
            "doi": doi,
            "pmcid": pmcid,
            "pmid": pmid,
            "openalex_id": None,
            "title": (r.get("title") or "").strip().rstrip("."),
            "year": year,
            "journal": ((r.get("journalInfo") or {}).get("journal") or {}).get("title") or r.get("journalTitle") or "",
            "is_oa": is_oa,
            "cited_by_count": int(r.get("citedByCount") or 0),
            "author_position": None,
            "is_corresponding": False,
            "sources": ["europepmc"],
        })
    return out


def merge_works(oa_works: list[dict[str, Any]], epmc_works: list[dict[str, Any]], limit: int = 25) -> list[dict[str, Any]]:
    """Deduplicate works across OpenAlex and Europe PMC by DOI, PMCID, PMID, or normalized title."""
    merged: list[dict[str, Any]] = []
    index: dict[str, int] = {}

    def _keys(w: dict[str, Any]) -> list[str]:
        ks: list[str] = []
        if w.get("doi"):
            ks.append(f"doi:{w['doi']}")
        if w.get("pmcid"):
            ks.append(f"pmcid:{w['pmcid']}")
        if w.get("pmid"):
            ks.append(f"pmid:{w['pmid']}")
        t = re.sub(r"[^a-z0-9]+", "", (w.get("title") or "").lower())
        if len(t) >= 20:
            ks.append(f"title:{t}")
        return ks

    for item in oa_works + epmc_works:
        ks = _keys(item)
        existing_idx = next((index[k] for k in ks if k in index), None)
        if existing_idx is None:
            idx = len(merged)
            record = dict(item)
            record["sources"] = list(dict.fromkeys(item.get("sources") or []))
            merged.append(record)
            for k in ks:
                index[k] = idx
        else:
            cur = merged[existing_idx]
            for field in ("doi", "pmcid", "pmid", "openalex_id", "title", "year", "journal", "author_position"):
                if not cur.get(field) and item.get(field):
                    cur[field] = item[field]
            cur["is_oa"] = bool(cur.get("is_oa") or item.get("is_oa"))
            cur["is_corresponding"] = bool(cur.get("is_corresponding") or item.get("is_corresponding"))
            cur["cited_by_count"] = max(int(cur.get("cited_by_count") or 0), int(item.get("cited_by_count") or 0))
            cur["sources"] = list(dict.fromkeys((cur.get("sources") or []) + (item.get("sources") or [])))
            for k in ks:
                index[k] = existing_idx

    # Prioritize: has full-text PMCID first, then corresponding/first/last role, then newest year
    def _sort_key(w: dict[str, Any]) -> tuple[int, int, int, int]:
        has_pmc = 1 if w.get("pmcid") else 0
        key_role = 1 if (w.get("is_corresponding") or w.get("author_position") in ("first", "last")) else 0
        yr = int(w.get("year") or 0)
        cites = int(w.get("cited_by_count") or 0)
        return (has_pmc, key_role, yr, cites)

    merged.sort(key=_sort_key, reverse=True)
    return merged[:limit]


def download_europepmc_xml(
    works: list[dict[str, Any]],
    out_dir: Path,
    *,
    timeout: int = 25,
    delay_sec: float = 0.25,
) -> dict[str, Any]:
    """Download available Europe PMC JATS full-text XML files for works with a PMCID."""
    out_dir.mkdir(parents=True, exist_ok=True)
    downloaded = 0
    skipped = 0
    errors: list[dict[str, str]] = []
    for w in works:
        pmcid = w.get("pmcid")
        if not pmcid or not PMCID_RE.match(pmcid):
            skipped += 1
            continue
        dest = out_dir / f"{pmcid}.xml"
        if dest.exists() and dest.stat().st_size > 200:
            w["xml_path"] = str(dest)
            downloaded += 1
            continue
        url = EUROPEPMC_FULLTEXT.format(pmcid=urllib.parse.quote(pmcid))
        try:
            raw = _http_get_bytes(url, timeout=timeout, accept="application/xml")
            if b"<article" not in raw[:4000].lower():
                errors.append({"pmcid": pmcid, "error": "Response is not JATS <article> XML"})
                continue
            dest.write_bytes(raw)
            w["xml_path"] = str(dest)
            downloaded += 1
            if delay_sec > 0:
                time.sleep(delay_sec)
        except Exception as exc:
            errors.append({"pmcid": pmcid, "error": str(exc)})
    return {"downloaded": downloaded, "skipped_no_pmcid": skipped, "errors": errors}


def run_self_test() -> dict[str, Any]:
    """Offline deterministic self-test for ORCID normalization, deduplication, and priority ordering."""
    assert normalize_orcid("https://orcid.org/0000-0002-1825-0097") == "0000-0002-1825-0097"
    assert normalize_orcid("0000-0002-1825-009x") == "0000-0002-1825-009X"
    try:
        normalize_orcid("invalid-orcid")
        raise AssertionError("Expected ValueError for invalid ORCID")
    except ValueError:
        pass

    oa_sample = [
        {
            "doi": "10.1000/study.1",
            "pmcid": None,
            "pmid": "12345678",
            "openalex_id": "https://openalex.org/W1",
            "title": "Randomized trial of intervention A",
            "year": 2024,
            "journal": "Example Med",
            "is_oa": True,
            "cited_by_count": 42,
            "author_position": "last",
            "is_corresponding": True,
            "sources": ["openalex"],
        },
        {
            "doi": "10.1000/study.2",
            "pmcid": None,
            "pmid": "23456789",
            "openalex_id": "https://openalex.org/W2",
            "title": "Observational cohort study B",
            "year": 2025,
            "journal": "Example Bio",
            "is_oa": False,
            "cited_by_count": 5,
            "author_position": "middle",
            "is_corresponding": False,
            "sources": ["openalex"],
        },
    ]
    epmc_sample = [
        {
            "doi": "10.1000/study.1",
            "pmcid": "PMC9999991",
            "pmid": "12345678",
            "openalex_id": None,
            "title": "Randomized trial of intervention A",
            "year": 2024,
            "journal": "Example Med",
            "is_oa": True,
            "cited_by_count": 40,
            "author_position": None,
            "is_corresponding": False,
            "sources": ["europepmc"],
        }
    ]
    merged = merge_works(oa_sample, epmc_sample, limit=10)
    assert len(merged) == 2
    assert merged[0]["doi"] == "10.1000/study.1"
    assert merged[0]["pmcid"] == "PMC9999991"
    assert merged[0]["sources"] == ["openalex", "europepmc"]
    assert merged[0]["is_corresponding"] is True
    return {
        "mode": "self_test",
        "status": "PASS",
        "checks": ["orcid_normalization", "invalid_orcid_rejection", "cross_source_dedup", "pmcid_priority_sort"],
        "merged_count": len(merged),
    }


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Neutral pure-stdlib Mode 2 Author/ORCID publication portfolio fetcher (OpenAlex + Europe PMC)."
    )
    ap.add_argument("--orcid", help="Researcher ORCID (preferred for unambiguous identification)")
    ap.add_argument("--author", help="Researcher full name (pair with --institution to disambiguate)")
    ap.add_argument("--institution", help="Optional institution substring for disambiguation")
    ap.add_argument("--years", type=int, default=10, help="Lookback window in years (default: 10)")
    ap.add_argument("--limit", type=int, default=25, help="Max works to return (default: 25, max: 100)")
    ap.add_argument(
        "--source",
        choices=("both", "openalex", "europepmc"),
        default="both",
        help="Metadata source APIs (default: both)",
    )
    ap.add_argument("--download-xml", type=Path, help="Optional directory to save Europe PMC JATS full-text XML")
    ap.add_argument("--timeout", type=int, default=20, help="HTTP timeout in seconds (default: 20)")
    ap.add_argument("--json", action="store_true", help="Emit structured JSON manifest")
    ap.add_argument("--self-test", action="store_true", help="Run offline deterministic self-test")
    args = ap.parse_args()

    if args.self_test:
        res = run_self_test()
        print(json.dumps(res, indent=2) if args.json else f"PASS: {res['checks']}")
        return 0

    if not args.orcid and not args.author:
        ap.error("Provide --orcid <ID> or --author <NAME> (or --self-test)")

    norm_orcid = normalize_orcid(args.orcid) if args.orcid else None
    since_year = dt.date.today().year - max(1, args.years)
    limit = max(1, min(100, args.limit))

    oa_profile: dict[str, Any] | None = None
    oa_candidates: list[dict[str, Any]] = []
    oa_works: list[dict[str, Any]] = []
    epmc_works: list[dict[str, Any]] = []
    api_errors: list[str] = []

    if args.source in ("both", "openalex"):
        try:
            oa_profile, oa_candidates = resolve_openalex_author(
                orcid=norm_orcid,
                author=args.author,
                institution=args.institution,
                timeout=args.timeout,
            )
            if oa_profile is None and len(oa_candidates) > 1:
                payload = {
                    "status": "DISAMBIGUATION_REQUIRED",
                    "query": {"author": args.author, "institution": args.institution},
                    "message": "Multiple OpenAlex profiles match this name. Re-run with --orcid to avoid homonym conflation.",
                    "candidates": oa_candidates[:5],
                }
                print(json.dumps(payload, indent=2) if args.json else payload["message"])
                return 2
            if oa_profile and oa_profile.get("openalex_id"):
                norm_orcid = norm_orcid or oa_profile.get("orcid")
                oa_works = fetch_openalex_works(
                    oa_profile["openalex_id"],
                    since_year=since_year,
                    limit=limit,
                    timeout=args.timeout,
                )
        except Exception as exc:
            api_errors.append(f"openalex: {exc}")

    if args.source in ("both", "europepmc"):
        try:
            epmc_works = fetch_europepmc_works(
                orcid=norm_orcid,
                author=None if norm_orcid else args.author,
                institution=None if norm_orcid else args.institution,
                since_year=since_year,
                limit=limit,
                timeout=args.timeout,
            )
        except Exception as exc:
            api_errors.append(f"europepmc: {exc}")

    works = merge_works(oa_works, epmc_works, limit=limit)
    download_summary = None
    if args.download_xml and works:
        download_summary = download_europepmc_xml(works, args.download_xml, timeout=max(args.timeout, 25))

    manifest = {
        "status": "OK",
        "author_profile": oa_profile or {"display_name": args.author, "orcid": norm_orcid},
        "query": {
            "orcid": norm_orcid,
            "author": args.author,
            "institution": args.institution,
            "since_year": since_year,
            "limit": limit,
            "source": args.source,
        },
        "summary": {
            "total_works": len(works),
            "with_pmcid": sum(1 for w in works if w.get("pmcid")),
            "open_access": sum(1 for w in works if w.get("is_oa")),
            "api_errors": api_errors,
            "xml_download": download_summary,
        },
        "governance_reminder": (
            "Neutral reproducibility screening only. Classify verified findings via Stage 3 "
            "(ERROR error.reviews Severity Taxonomy: Not an error / Minor / Major / Fatal), "
            "complete Stage 4 dual cross-lab blind refereeing + erratum check, and honor "
            "Stage 5 (2-day Fatal-error author right-of-reply gate) before any external communication."
        ),
        "works": works,
    }

    if args.json:
        print(json.dumps(manifest, indent=2))
    else:
        prof = manifest["author_profile"]
        print(f"Portfolio: {prof.get('display_name') or norm_orcid} (ORCID: {prof.get('orcid') or 'n/a'})")
        print(f"Works: {len(works)} total | {manifest['summary']['with_pmcid']} with PMCID | since {since_year}")
        for idx, w in enumerate(works[:15], 1):
            print(f"  {idx:2d}. [{w.get('year') or '????'}] {w.get('pmcid') or 'no-PMCID':10s} | {w.get('doi') or 'no-DOI'} | {w.get('title', '')[:80]}")
        if download_summary:
            print(f"Downloaded XML: {download_summary['downloaded']} files into {args.download_xml}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
