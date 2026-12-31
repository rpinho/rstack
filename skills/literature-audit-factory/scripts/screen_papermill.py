#!/usr/bin/env python3
"""Pure-Python stdlib paper-mill & citation-mill screening helper.

Zero external dependencies. Provides two complementary forensic screening layers:

  1. TORTURED_PHRASE (deterministic paper-mill synonym detector):
     Flags classic synonym-substitution "tortured phrases" (Cabanac, Labbe &
     Magazinov 2021) such as "bosom peril", "counterfeit consciousness",
     "colossal information", "profound neural", "arbitrary woodland",
     "flag to commotion", "mean squared blunder", etc., with a built-in
     meta-research context guard so papers *discussing* tortured phrases
     are not false-flagged.

  2. Citation-mill graph & reference-list checks (offline JSON or optional
     live OpenAlex / Crossref API fetch via stdlib urllib.request):
     - CITATION_RING_CLIQUE    : Reciprocal citation clique density (>=3 nodes,
                                 directed density >=0.65, reciprocal ratio >=0.50,
                                 >=4 mutual directed edges).
     - BURSTY_SELF_CITATION    : Author self-citation ratio >=0.40 (>=8 self-cites)
                                 with >=70% concentrated in a <=2-year burst window.
     - RECYCLED_REFERENCE_LIST : Distinct-author papers (>=15 refs each) sharing
                                 reference-list Jaccard overlap >=0.60.

Usage:
  python3 screen_papermill.py paper.txt --json
  python3 screen_papermill.py citation_corpus.json --citation-graph --json
  python3 screen_papermill.py --openalex-dois 10.1000/a 10.1000/b --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

# High-specificity paper-mill tortured phrases mapped to canonical scientific terms.
TORTURED_PHRASES: list[tuple[str, str]] = [
    ("bosom peril", "breast cancer"),
    ("bosom malignant growth", "breast cancer"),
    ("bosom disease", "breast cancer"),
    ("counterfeit consciousness", "artificial intelligence"),
    ("man-made consciousness", "artificial intelligence"),
    ("counterfeit neural", "artificial neural"),
    ("fake neural organization", "artificial neural network"),
    ("colossal information", "big data"),
    ("enormous information", "big data"),
    ("profound neural", "deep neural"),
    ("profound learning", "deep learning"),
    ("profound convolution", "deep convolution"),
    ("arbitrary woodland", "random forest"),
    ("irregular woodland", "random forest"),
    ("arbitrary timberland", "random forest"),
    ("flag to commotion", "signal to noise"),
    ("signal to commotion", "signal to noise"),
    ("sign to clamor", "signal to noise"),
    ("mean squared blunder", "mean squared error"),
    ("mean square blunder", "mean squared error"),
    ("root mean square blunder", "root mean square error"),
    ("guileless bayes", "naive Bayes"),
    ("credulous bayes", "naive Bayes"),
    ("bolster vector machine", "support vector machine"),
    ("support vector apparatus", "support vector machine"),
    ("head segment examination", "principal component analysis"),
    ("head part investigation", "principal component analysis"),
    ("haze figuring", "fog computing"),
    ("cloud registering", "cloud computing"),
    ("vitality utilization", "energy consumption"),
    ("vitality proficiency", "energy efficiency"),
    ("back engendering", "backpropagation"),
    ("back-engendering", "backpropagation"),
    ("hereditary calculation", "genetic algorithm"),
    ("hereditary calculations", "genetic algorithms"),
    ("disarray framework", "confusion matrix"),
    ("disarray network", "confusion matrix"),
    ("molecule swarm streamlining", "particle swarm optimization"),
    ("glucose bigotry", "glucose intolerance"),
]

_TORTURED_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"\b" + re.escape(phrase).replace(r"\ ", r"[\s\-]+") + r"\b", re.IGNORECASE), phrase, canonical)
    for phrase, canonical in TORTURED_PHRASES
]

# Meta-research guard: papers explicitly studying tortured phrases / paper mills.
_META_RESEARCH_GUARD_RE = re.compile(
    r"\b(?:tortured\s+phrases?|problematic\s+paper\s+screener|paper[\s\-]+mills?|"
    r"cabanac\s+et\s+al\.?|paraphrasing\s+tools?|synonym\s+substitution)\b",
    re.IGNORECASE,
)


def scan_tortured_phrases(text: str, paper_id: str = "unknown") -> list[dict[str, Any]]:
    """Scan prose text for high-specificity paper-mill tortured phrases."""
    if not text:
        return []
    # Skip metascience papers discussing tortured phrases themselves
    if _META_RESEARCH_GUARD_RE.search(text):
        return []

    flags: list[dict[str, Any]] = []
    for pat, phrase, canonical in _TORTURED_PATTERNS:
        matches = list(pat.finditer(text))
        if not matches:
            continue
        first = matches[0]
        lo = max(0, first.start() - 45)
        hi = min(len(text), first.end() + 45)
        snippet = " ".join(text[lo:hi].split())
        flags.append({
            "paper_id": paper_id,
            "detector": "TORTURED_PHRASE",
            "severity": "high",
            "phrase": phrase,
            "canonical_term": canonical,
            "count": len(matches),
            "quote": f"'{phrase}' (canonical: '{canonical}', {len(matches)}x) in: ...{snippet}...",
        })
    return flags


# ---------------------------------------------------------------------------
# Citation-mill graph & reference-list analysis
# ---------------------------------------------------------------------------

def _norm_id(s: str) -> str:
    return str(s).strip().lower()


def _find_reciprocal_cliques(
    adj_weights: dict[str, Counter[str]],
    min_nodes: int = 3,
    min_density: float = 0.65,
    min_reciprocal_ratio: float = 0.50,
    min_mutual_edges: int = 4,
    excluded_edges: set[tuple[str, str]] | None = None,
) -> list[dict[str, Any]]:
    """Find dense reciprocal citation cliques among authors/groups, excluding co-author consortium edges."""
    excl = excluded_edges or set()
    # Build undirected mutual-edge graph: edge (u, v) exists if u cites v AND v cites u
    # and (u, v) is not an excluded co-author consortium edge.
    mutual_neighbors: dict[str, set[str]] = defaultdict(set)
    for u, targets in adj_weights.items():
        for v, w in targets.items():
            if u != v and w > 0 and (u, v) not in excl and (v, u) not in excl and adj_weights.get(v, {}).get(u, 0) > 0:
                mutual_neighbors[u].add(v)
                mutual_neighbors[v].add(u)

    nodes = sorted(n for n, nbrs in mutual_neighbors.items() if len(nbrs) >= min_nodes - 1)
    if len(nodes) < min_nodes:
        return []

    # Connected components of mutual-citation graph, then verify clique density
    visited: set[str] = set()
    findings: list[dict[str, Any]] = []
    for seed in nodes:
        if seed in visited:
            continue
        comp: list[str] = []
        stack = [seed]
        visited.add(seed)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for nb in sorted(mutual_neighbors[cur]):
                if nb not in visited:
                    visited.add(nb)
                    stack.append(nb)
        if len(comp) < min_nodes:
            continue

        comp_set = set(comp)
        k = len(comp)
        possible_directed = k * (k - 1)
        present_directed = 0
        reciprocal_directed = 0
        total_weight = 0

        for u in comp:
            for v in comp:
                if u == v or (u, v) in excl or (v, u) in excl:
                    continue
                w_uv = adj_weights.get(u, {}).get(v, 0)
                if w_uv > 0:
                    present_directed += 1
                    total_weight += w_uv
                    if adj_weights.get(v, {}).get(u, 0) > 0:
                        reciprocal_directed += 1

        density = present_directed / possible_directed if possible_directed else 0.0
        recip_ratio = reciprocal_directed / present_directed if present_directed else 0.0
        mutual_pairs = reciprocal_directed // 2

        if density >= min_density and recip_ratio >= min_reciprocal_ratio and reciprocal_directed >= min_mutual_edges:
            findings.append({
                "detector": "CITATION_RING_CLIQUE",
                "severity": "high",
                "nodes": sorted(comp),
                "clique_size": k,
                "directed_density": round(density, 4),
                "reciprocal_ratio": round(recip_ratio, 4),
                "mutual_pairs": mutual_pairs,
                "internal_citation_weight": total_weight,
                "quote": (
                    f"Reciprocal citation clique of {k} authors ({', '.join(sorted(comp)[:5])}): "
                    f"density={density:.2f}, reciprocal={recip_ratio:.2f}, "
                    f"mutual_pairs={mutual_pairs}, internal_cites={total_weight}"
                ),
            })
    return findings


def scan_citation_graph(papers: list[dict[str, Any]], paper_id: str = "corpus") -> list[dict[str, Any]]:
    """Run deterministic citation-mill checks on a corpus of paper metadata records.

    Expected record schema per paper:
      {
        "id": "10.1000/p1",
        "authors": ["Author A", "Author B"],
        "year": 2025,
        "references": ["10.1000/ref1", ...]
      }
    """
    if not papers:
        return []

    paper_authors: dict[str, set[str]] = {}
    paper_year: dict[str, int] = {}
    paper_refs: dict[str, set[str]] = {}

    for rec in papers:
        pid = _norm_id(rec.get("id") or rec.get("doi") or "")
        if not pid:
            continue
        authors = {_norm_id(a) for a in (rec.get("authors") or []) if str(a).strip()}
        refs = {_norm_id(r) for r in (rec.get("references") or []) if str(r).strip()}
        paper_authors[pid] = authors
        paper_refs[pid] = refs
        try:
            paper_year[pid] = int(rec.get("year") or 0)
        except (TypeError, ValueError):
            paper_year[pid] = 0

    flags: list[dict[str, Any]] = []

    # Build co-author consortium edge set across all corpus papers so legitimate
    # multi-author collaborations citing each other's work are excluded from citation rings.
    coauthor_edges: set[tuple[str, str]] = set()
    for authors in paper_authors.values():
        if len(authors) < 2:
            continue
        sorted_a = sorted(authors)
        for i in range(len(sorted_a)):
            for j in range(i + 1, len(sorted_a)):
                coauthor_edges.add((sorted_a[i], sorted_a[j]))
                coauthor_edges.add((sorted_a[j], sorted_a[i]))

    # 1. Build directed author citation graph & self-citation timelines
    adj_weights: dict[str, Counter[str]] = defaultdict(Counter)
    author_total_cites: Counter[str] = Counter()
    author_self_cites: Counter[str] = Counter()
    author_self_years: dict[str, list[int]] = defaultdict(list)

    for pid, refs in paper_refs.items():
        citing_authors = paper_authors.get(pid, set())
        yr = paper_year.get(pid, 0)
        for ref_id in refs:
            cited_authors = paper_authors.get(ref_id, set())
            if not cited_authors:
                # External reference still counts toward total citations of citing authors
                for ca in citing_authors:
                    author_total_cites[ca] += 1
                continue
            for ca in citing_authors:
                author_total_cites[ca] += 1
                if ca in cited_authors:
                    author_self_cites[ca] += 1
                    if yr > 0:
                        author_self_years[ca].append(yr)
                for ta in cited_authors:
                    if ca != ta and (ca, ta) not in coauthor_edges:
                        adj_weights[ca][ta] += 1

    # 1a. Reciprocal citation clique density (excluding co-author consortium edges)
    for f in _find_reciprocal_cliques(adj_weights, excluded_edges=coauthor_edges):
        f["paper_id"] = paper_id
        flags.append(f)

    # 1b. Bursty self-citation ratio
    for author, self_n in sorted(author_self_cites.items()):
        total_n = author_total_cites[author]
        if self_n < 8 or total_n == 0:
            continue
        ratio = self_n / total_n
        if ratio < 0.40:
            continue
        yrs = sorted(author_self_years.get(author, []))
        burst_frac = 1.0
        burst_window = (0, 0)
        if yrs:
            best_cnt = 0
            best_win = (yrs[0], yrs[0])
            for y0 in sorted(set(yrs)):
                cnt = sum(1 for y in yrs if y0 <= y <= y0 + 2)
                if cnt > best_cnt:
                    best_cnt = cnt
                    best_win = (y0, y0 + 2)
            burst_frac = best_cnt / len(yrs)
            burst_window = best_win
        if burst_frac >= 0.70:
            flags.append({
                "paper_id": paper_id,
                "detector": "BURSTY_SELF_CITATION",
                "severity": "suspicious",
                "author": author,
                "self_citations": self_n,
                "total_citations": total_n,
                "self_citation_ratio": round(ratio, 4),
                "burst_window": list(burst_window),
                "burst_fraction": round(burst_frac, 4),
                "quote": (
                    f"Author '{author}': {self_n}/{total_n} self-citations ({ratio*100:.1f}%), "
                    f"{burst_frac*100:.0f}% concentrated in {burst_window[0]}-{burst_window[1]}"
                ),
            })

    # 2. Recycled reference-list Jaccard overlap across distinct-author papers
    pids = sorted(pid for pid, refs in paper_refs.items() if len(refs) >= 15)
    for i in range(len(pids)):
        pa = pids[i]
        ra = paper_refs[pa]
        aa = paper_authors.get(pa, set())
        for j in range(i + 1, len(pids)):
            pb = pids[j]
            ab = paper_authors.get(pb, set())
            # Guard: skip papers sharing any author (legitimate follow-up / companion studies)
            if aa and ab and (aa & ab):
                continue
            rb = paper_refs[pb]
            inter = len(ra & rb)
            union = len(ra | rb)
            if union == 0:
                continue
            jacc = inter / union
            if jacc >= 0.60:
                flags.append({
                    "paper_id": paper_id,
                    "detector": "RECYCLED_REFERENCE_LIST",
                    "severity": "high",
                    "paper_a": pa,
                    "paper_b": pb,
                    "jaccard": round(jacc, 4),
                    "shared_refs": inter,
                    "union_refs": union,
                    "quote": (
                        f"Distinct-author papers {pa} vs {pb} share {inter}/{union} references "
                        f"(Jaccard={jacc:.3f})"
                    ),
                })

    return flags


# ---------------------------------------------------------------------------
# Optional live OpenAlex & Crossref fetchers (stdlib urllib.request, opt-in)
# ---------------------------------------------------------------------------

def fetch_openalex_works(dois: list[str], timeout: int = 20) -> list[dict[str, Any]]:
    """Fetch paper metadata (authors, year, referenced_works) from OpenAlex API."""
    records: list[dict[str, Any]] = []
    for doi in dois:
        clean = doi.strip().removeprefix("https://doi.org/").removeprefix("http://doi.org/")
        url = f"https://api.openalex.org/works/https://doi.org/{urllib.parse.quote(clean, safe='/')}"
        req = urllib.request.Request(url, headers={"User-Agent": "literature-audit-factory/1.0 (mailto:open-science@example.org)"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        authors = [
            (a.get("author") or {}).get("display_name", "")
            for a in (data.get("authorships") or [])
        ]
        records.append({
            "id": data.get("id") or clean,
            "doi": clean,
            "authors": [a for a in authors if a],
            "year": data.get("publication_year") or 0,
            "references": data.get("referenced_works") or [],
        })
    return records


def fetch_crossref_works(dois: list[str], timeout: int = 20) -> list[dict[str, Any]]:
    """Fetch paper metadata (authors, year, reference DOIs) from Crossref REST API."""
    records: list[dict[str, Any]] = []
    for doi in dois:
        clean = doi.strip().removeprefix("https://doi.org/").removeprefix("http://doi.org/")
        url = f"https://api.crossref.org/works/{urllib.parse.quote(clean, safe='')}"
        req = urllib.request.Request(url, headers={"User-Agent": "literature-audit-factory/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            msg = (json.loads(resp.read().decode("utf-8"))).get("message") or {}
        authors = []
        for a in (msg.get("author") or []):
            name = " ".join(x for x in (a.get("given", ""), a.get("family", "")) if x).strip()
            if name:
                authors.append(name)
        refs = [r.get("DOI") for r in (msg.get("reference") or []) if r.get("DOI")]
        year = 0
        for key in ("published-print", "published-online", "issued"):
            parts = ((msg.get(key) or {}).get("date-parts") or [[]])[0]
            if parts and isinstance(parts[0], int):
                year = parts[0]
                break
        records.append({
            "id": clean,
            "doi": clean,
            "authors": authors,
            "year": year,
            "references": refs,
        })
    return records


def main() -> int:
    ap = argparse.ArgumentParser(description="Pure-Python stdlib paper-mill & citation-mill screener.")
    ap.add_argument("target", nargs="?", help="Path to text/XML file or citation-corpus JSON file")
    ap.add_argument("--citation-graph", action="store_true", help="Treat target JSON as citation graph corpus")
    ap.add_argument("--openalex-dois", nargs="+", help="Fetch works from OpenAlex API by DOI and run citation-graph checks")
    ap.add_argument("--crossref-dois", nargs="+", help="Fetch works from Crossref API by DOI and run citation-graph checks")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    args = ap.parse_args()

    flags: list[dict[str, Any]] = []
    label = "corpus"
    if args.openalex_dois:
        papers = fetch_openalex_works(args.openalex_dois)
        flags = scan_citation_graph(papers, paper_id="openalex")
        label = "openalex"
    elif args.crossref_dois:
        papers = fetch_crossref_works(args.crossref_dois)
        flags = scan_citation_graph(papers, paper_id="crossref")
        label = "crossref"
    elif args.target:
        p = Path(args.target)
        label = p.stem
        if args.citation_graph or p.suffix.lower() == ".json":
            raw = json.loads(p.read_text(encoding="utf-8"))
            papers = raw.get("papers", raw) if isinstance(raw, dict) else raw
            flags = scan_citation_graph(papers, paper_id=label)
        else:
            text = p.read_text(encoding="utf-8", errors="replace")
            flags = scan_tortured_phrases(text, paper_id=label)
    else:
        ap.error("Provide a file path, --openalex-dois, or --crossref-dois")

    payload = {
        "paper_id": label,
        "status": "FLAGGED" if flags else "CLEAN",
        "n_flags": len(flags),
        "detectors": sorted({f["detector"] for f in flags}),
        "flags": flags,
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"{label}: {payload['status']} ({len(flags)} flag(s))")
        for f in flags:
            print(f"  - [{f['detector']}] ({f['severity']}) {f['quote']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
