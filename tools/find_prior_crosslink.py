#!/usr/bin/env python3
"""Deterministic Same-Subtopic Prior Cross-Link Finder (0-LLM).

Prevents lazy coarse-bucket cross-linking (e.g., linking an Aliens/Dyson-Spheres
thread to an unrelated Black-Hole Galaxy Flare thread just because both are
"astronomy") by scoring candidate root threads in `rpinho_sci_published_ledger.json`
using sub-topic buckets + keyword/token overlap.

Usage:
  python3 tools/find_prior_crosslink.py --text "Are we alone? Dyson spheres, SETI, K2-18b..."
  python3 tools/find_prior_crosslink.py --text-file video/post1.txt --top 3
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
from collections import Counter

DEFAULT_LEDGER = pathlib.Path.home() / "dev/ai-research-tools/state/rpinho_sci_published_ledger.json"

STOPWORDS = {
    "the", "and", "for", "that", "with", "this", "from", "have", "were", "are",
    "was", "but", "not", "you", "all", "can", "had", "her", "one", "our", "out",
    "day", "get", "has", "him", "his", "how", "man", "new", "now", "old", "see",
    "two", "way", "who", "boy", "did", "its", "let", "put", "say", "she", "too",
    "use", "into", "than", "then", "them", "they", "been", "more", "only", "over",
    "such", "very", "just", "most", "also", "made", "after", "about", "there",
    "their", "which", "would", "could", "should", "across", "using", "through",
    "still", "years", "year", "found", "checked", "audited", "scanned", "https",
    "http", "tco", "com", "org", "status", "rpinho", "sci",
}

SUBTOPIC_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("aliens_dyson_seti", ("dyson", "alien", "aliens", "seti", "hephaistos", "technosignature", "technosignatures", "biosignature", "k2-18b", "oumuamua", "3i/atlas", "kardashev", "vasco", "extraterrestrial")),
    ("black_holes_tde", ("black hole", "tidal disruption", "tde", "flare", "quasar", "agn", "liner", "neowise", "interstellar", "kerr", "event horizon", "ligo", "gravitational wave")),
    ("exoplanets_lenses_roman", ("gravitational lens", "einstein ring", "roman space telescope", "red dots", "exoplanet", "tess", "gaia dr4", "5-star", "double star", "multi-orbit")),
    ("science_medical_audits", ("retracted", "fraud", "clinical trial", "rct", "glp-1", "diabetes", "p-value", "peer review", "sleuth", "55,000", "10,581", "nature papers", "impossible math", "citation")),
    ("goat_sports_bench", ("goat", "messi", "pele", "maradona", "nba", "jordan", "lebron", "nfl", "brady", "ufc", "soccer", "football")),
    ("ai_benchmarks", ("ricardo-bench", "coital-bench", "fireworks-bench", "gym-bench", "sleep-bench", "leaderboard", "frontier ai", "opus", "astra", "neon", "grok")),
    ("earth_ocean_volcano", ("kilauea", "volcano", "rogue wave", "earthquake", "seismic", "mh370", "sonar", "buoy", "tsunami", "tokamak", "bolide")),
    ("math_lean", ("lean 4", "sorry", "langlands", "terence tao", "optimization", "theorem", "formal proof")),
]


def tokenize(text: str) -> list[str]:
    clean = re.sub(r"https?://\S+", " ", text.lower())
    return [t for t in re.findall(r"[a-z0-9][a-z0-9_-]{2,}", clean) if t not in STOPWORDS]


def detect_subtopics(text: str) -> set[str]:
    low = text.lower()
    hits: set[str] = set()
    for name, kws in SUBTOPIC_RULES:
        if any(kw in low for kw in kws):
            hits.add(name)
    return hits


def load_root_posts(ledger_path: pathlib.Path) -> list[dict]:
    data = json.loads(ledger_path.read_text(encoding="utf-8"))
    rows: list[dict] = []
    if isinstance(data, dict):
        for k in ("posts", "tweets"):
            if isinstance(data.get(k), list):
                rows.extend(data[k])
    elif isinstance(data, list):
        rows = data
    roots: list[dict] = []
    seen: set[str] = set()
    for r in rows:
        if not isinstance(r, dict):
            continue
        tid = r.get("tweet_id") if r.get("tweet_id") is not None else r.get("id")
        if tid is None:
            continue
        tid_s = str(tid)
        if tid_s in seen:
            continue
        if r.get("in_reply_to") or r.get("reply_to"):
            continue
        if r.get("type") in ("cold_reply", "own_thread_reply", "own_thread_crosslink", "reply"):
            continue
        txt = str(r.get("text") or "").strip()
        if not txt or txt.startswith("@") or re.fullmatch(r"https?://\S+", txt):
            continue
        seen.add(tid_s)
        roots.append({"id": tid_s, "text": txt, "posted_at": str(r.get("posted_at") or "")})
    return roots


def rank_prior_crosslinks(
    query_text: str,
    roots: list[dict],
    *,
    exclude_ids: set[str] | None = None,
    top_k: int = 5,
) -> list[dict]:
    exclude = exclude_ids or set()
    q_tokens = Counter(tokenize(query_text))
    q_subtopics = detect_subtopics(query_text)

    # IDF across corpus
    doc_freq: Counter[str] = Counter()
    doc_tokens: dict[str, Counter[str]] = {}
    for r in roots:
        toks = Counter(tokenize(r["text"]))
        doc_tokens[r["id"]] = toks
        for w in toks:
            doc_freq[w] += 1
    n_docs = max(len(roots), 1)

    def tfidf_vec(counts: Counter[str]) -> dict[str, float]:
        return {w: c * (1.0 + math.log((n_docs + 1) / (doc_freq.get(w, 0) + 1))) for w, c in counts.items()}

    q_vec = tfidf_vec(q_tokens)
    q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0

    scored: list[dict] = []
    for r in roots:
        if r["id"] in exclude:
            continue
        r_subtopics = detect_subtopics(r["text"])
        overlap = q_subtopics & r_subtopics
        if q_subtopics and not overlap:
            continue  # Hard sub-topic barrier: never cross-link aliens to black holes!

        d_vec = tfidf_vec(doc_tokens[r["id"]])
        d_norm = math.sqrt(sum(v * v for v in d_vec.values())) or 1.0
        dot = sum(q_vec[w] * d_vec.get(w, 0.0) for w in q_vec)
        cos = dot / (q_norm * d_norm)
        subtopic_bonus = 0.25 * len(overlap)
        score = round(cos + subtopic_bonus, 4)
        if score <= 0.05:
            continue
        scored.append({
            "id": r["id"],
            "url": f"https://x.com/rpinho_sci/status/{r['id']}",
            "score": score,
            "cosine": round(cos, 4),
            "shared_subtopics": sorted(overlap),
            "snippet": r["text"].replace("\n", " ")[:130],
        })

    scored.sort(key=lambda x: (x["score"], int(x["id"])), reverse=True)
    return scored[:top_k]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Find best same-subtopic prior root thread for circular cross-linking")
    parser.add_argument("--text", default="", help="Draft text of the new thread")
    parser.add_argument("--text-file", type=pathlib.Path, default=None, help="Path to draft text file")
    parser.add_argument("--ledger", type=pathlib.Path, default=DEFAULT_LEDGER)
    parser.add_argument("--exclude-id", action="append", default=[])
    parser.add_argument("--top", type=int, default=5)
    args = parser.parse_args(argv)

    query = args.text_file.read_text(encoding="utf-8") if args.text_file else args.text
    if not query.strip():
        parser.error("Provide --text or --text-file")

    roots = load_root_posts(args.ledger)
    matches = rank_prior_crosslinks(query, roots, exclude_ids=set(args.exclude_id), top_k=args.top)
    if not matches:
        print("NO_SAME_SUBTOPIC_MATCH (use --no-prior-same-topic)")
        return 0
    for i, m in enumerate(matches, 1):
        print(f"{i}. {m['id']} (score={m['score']}, subtopics={m['shared_subtopics']}) -> {m['snippet']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
