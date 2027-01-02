#!/usr/bin/env python3
"""Master publication backlog ranker (0-fit X Exploit/Explore + IG/TikTok Genre Rotation)."""
import argparse
import json
import os
import random
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import benchmark_sanity_gate as _bsg
except Exception:
    _bsg = None

STATE = Path(__file__).resolve().parents[1] / "state"
BACKLOG_PATH = str(STATE / "publish_backlog.json")
LEDGER_PATH = str(STATE / "rpinho_sci_published_ledger.json")
ZERNIO_CACHE_PATH = str(STATE / "zernio_historical_metrics.json")
MD_OUT = str(STATE / "PUBLISH_BACKLOG.md")
READY_STATUSES = {"READY", "READY_TO_LAUNCH", "READY_TO_PUBLISH", "CARDS_READY", "SCHEDULED"}
EXPLORE_WINDOW = 20
EXPLORE_SLOT_CADENCE = 4
EXPLORE_PRESTIGE_BAND = 5.0

_NEGATION_RE = re.compile(
    r"(?:\b(?:not|no|never|without|zero|neither|nor|non|"
    r"isn't|aren't|wasn't|weren't|don't|doesn't|didn't|cannot|can't)\b)\s*$",
    re.I,
)


def _clamp(val, lo=0, hi=100):
    return int(round(max(lo, min(hi, val))))


def _has_positive_match(text, pattern):
    """Return True if regex `pattern` matches `text` without an immediately preceding negation."""
    for m in re.finditer(pattern, text, re.I):
        prefix = text[max(0, m.start() - 24) : m.start()]
        if not _NEGATION_RE.search(prefix):
            return True
    return False


def auto_score_item(it):
    """Automatically estimate TAM and channel sub-scores when not explicitly provided.

    Uses broad subject-matter priors and structured flags only (no winner nouns or
    negation-blind title keywords).
    """
    if it.get("tam") is not None and it.get("x_tam") is not None and it.get("x_debate") is not None:
        return it

    hay = " ".join(
        str(it.get(k) or "")
        for k in ("title", "genre", "category", "hub_repo", "repo", "whats_missing")
    ).lower().replace("-", " ").replace("_", " ")
    assets_hay = str(it.get("assets") or "").lower()

    def _has_any(tokens):
        return any(re.search(rf"(?<![a-z0-9]){re.escape(tok)}(?![a-z0-9])", hay) for tok in tokens)

    # Baseline priors by topic family (subject matter checked before generic audit/error terms)
    if _has_any(("cancer", "alzheimer", "diabetes", "glp 1", "ozempic", "mounjaro", "heart", "stroke", "depression", "clinical", "trial", "trials", "rct", "rcts", "medical")):
        base = dict(tam=88, dm=82, vis=78, x_tam=86, x_debate=86, ig_tam=84, qt=84, cinema=72, prestige=84, text_heavy=1, rg=86)
    elif _has_any(("roman", "jwst", "nasa", "lens", "lenses", "galaxy", "star", "stars", "pulsar", "exoplanet", "space", "gaia", "tno", "tnos", "astronomy", "gravitational wave", "relativity")):
        base = dict(tam=78, dm=74, vis=86, x_tam=78, x_debate=74, ig_tam=82, qt=76, cinema=86, prestige=82, text_heavy=0, rg=78)
    elif _has_any(("quake", "earthquake", "ocean", "dinosaur", "volcano", "eruption", "eruptions", "seamount", "methane", "climate", "history", "eclipse", "cipher", "epigraphy", "lidar", "calipso", "earth", "emit", "hurricane", "sinkhole", "bermuda")):
        base = dict(tam=76, dm=74, vis=82, x_tam=74, x_debate=72, ig_tam=80, qt=72, cinema=82, prestige=78, text_heavy=0, rg=72)
    elif _has_any(("fraud", "error", "errors", "pubpeer", "retract", "retraction", "journal", "audit", "paper", "papers")):
        base = dict(tam=84, dm=78, vis=76, x_tam=85, x_debate=86, ig_tam=74, qt=84, cinema=68, prestige=82, text_heavy=1, rg=86)
    elif _has_any(("bench", "benchmark", "benchmarks", "llm", "llms", "ai", "gpt", "claude", "gemini", "leaderboard", "sycophancy")):
        base = dict(tam=82, dm=76, vis=80, x_tam=86, x_debate=85, ig_tam=70, qt=84, cinema=70, prestige=80, text_heavy=1, rg=88)
    elif _has_any(("tao", "erdos", "erdős", "ramsey", "lean", "proof", "theorem", "constant", "math")):
        base = dict(tam=64, dm=52, vis=66, x_tam=72, x_debate=70, ig_tam=48, qt=76, cinema=60, prestige=88, text_heavy=1, rg=76)
    else:
        base = dict(tam=72, dm=68, vis=72, x_tam=72, x_debate=70, ig_tam=70, qt=70, cinema=70, prestige=74, text_heavy=0, rg=70)

    # Objective signal adjustments (accept canonical ERROR "Fatal" and legacy "Level-3"/"L3")
    sev_field = str(it.get("audit_severity") or it.get("audit_level") or it.get("severity") or "").strip().lower()
    is_fatal_sev = sev_field in ("fatal", "level-3", "level 3", "l3")
    if (
        it.get("conclusion_reversal")
        or is_fatal_sev
        or _has_positive_match(
            hay,
            r"\b(?:conclusion reversal|fatal error|fatal reversal|expression of concern|flips conclusion|overturns)\b",
        )
    ):
        base["tam"] += 8
        base["x_tam"] += 7
        base["x_debate"] += 10
        base["qt"] += 10
        base["dm"] += 8
        base["prestige"] += 6
    if any(k in assets_hay for k in ("9:16", ".mp4", "reel")):
        base["vis"] += 4
        base["cinema"] += 5
    if str(it.get("zenodo_doi") or "").startswith("10.5281/zenodo."):
        base["prestige"] += 2

    defaults = {
        "tam": _clamp(base["tam"]),
        "dm_shareability": _clamp(base["dm"]),
        "visual_05s": _clamp(base["vis"]),
        "x_tam": _clamp(base["x_tam"]),
        "x_debate": _clamp(base["x_debate"]),
        "ig_tam": _clamp(base["ig_tam"]),
        "qt_magnet": _clamp(base["qt"]),
        "visual_cinema": _clamp(base["cinema"]),
        "prestige": _clamp(base["prestige"]),
        "text_heavy": base["text_heavy"],
        "sfw_clean": 1,
        "reply_guy_fit": _clamp(base["rg"]),
    }
    changed = False
    for k, v in defaults.items():
        if it.get(k) is None:
            it[k] = v
            changed = True
    if changed:
        it["auto_scored"] = True
    return it


def heuristic_x_score(it):
    """Original X heuristic formula, retained as a fixed backtest reference baseline."""
    tam = it.get("tam", 70)
    dm = it.get("dm_shareability", 70)
    vis = it.get("visual_05s", 70)
    x_tam = it.get("x_tam", tam)
    x_debate = it.get("x_debate", dm)
    qt_magnet = it.get("qt_magnet", round(0.5 * x_debate + 0.5 * it.get("prestige", 70), 1))
    return round(
        0.30 * x_tam
        + 0.30 * x_debate
        + 0.25 * qt_magnet
        + 0.15 * vis,
        1,
    )


def x_genre(item):
    """Classify item subject matter before generic words such as audit, AI, or benchmark."""
    topic = " ".join(str(item.get(k) or "") for k in ("domain", "genre", "category", "title"))
    topic = topic.lower().replace("_", " ").replace("-", " ")

    def matches(pattern):
        return re.search(r"\b(?:" + pattern + r")\b", topic) is not None

    if matches(r"santa|norad"):
        return "holiday"
    if matches(r"space weather"):
        return "space"
    if matches(r"history ciphers|history epidemiology"):
        return "other"
    earth = any(re.match(r"earth\b", str(item.get(k) or ""), re.I)
                for k in ("domain", "genre", "category"))
    if earth or matches(
        r"weather|hurricanes?|lightning|bermuda|sinkholes?|seamounts?|ocean|"
        r"earthquakes?|quakes?|seismic|volcano\w*|tsunami|rogue wave|shipwrecks?|"
        r"seabed|eclipse|mh370|climate|tornado\w*|typhoon\w*|flooding|hunga tonga"
    ):
        return "earth"
    if matches(r"christmas"):
        return "holiday"
    if matches(r"coital(?:\s*bench)?|biomechanics\s+arena|ai coaches|benchmark fitness|physics soccer arena|model olympics"):
        return "ai_benchmark"
    if matches(r"goat|sports?|soccer|nfl|nba|mlb|nhl|ufc|mma|tennis|cricket|boxing|football|basketball"):
        if not matches(r"olympic\w*"):
            return "sports"
    if matches(r"homelessness|deepfake|science papers|science a fraud|research labs"):
        return "science"
    if matches(r"medical|medicine|biomedical|clinical|trials?|rcts?|disease\w*|oncology|"
               r"cancer|diabetes|alzheimer\w*|glp 1|ozempic|pharma|fda|allergy|cardiology"):
        return "medical"
    if matches(r"lean|lean4|formal verification|proofs?|erd[oő]s|math records|tao"):
        return "formal"
    if matches(r"space|astronomy|gaia|tess|nasa|telescope\w*|stars?|planet\w*|galax\w*|"
               r"asteroids?|alien\w*|seti|black hole|dyson|supergiants?|three body|stellar|"
               r"gravitational wave|relativity|supertask|mid ir flare"):
        return "space"
    if matches(r"claude conjectures?|ai audits?|x algorithm|metascience"):
        return "ai_audit"
    if matches(r"bench(?:marks?)?|ai models?|ais|llms?|sycophancy|gpt|gemini|chatgpt|ai coaches"):
        return "ai_benchmark"
    if matches(r"papers?|audits?|audited|journals?|open science|nature|elife|plos|peer review"):
        return "science"
    return "other"


def extract_corpus_scale(item):
    """Extract maximum study corpus size (papers, trials, stars, models, records)."""
    text = " ".join(str(item.get(k) or "") for k in ("title", "notes", "whats_missing")).lower()
    best = 0.0
    pattern = (
        r"(?<![a-z0-9/\.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*([kmb])?\+?[\s\-]+"
        r"(?:[a-z0-9\-]+[\s\-]+){0,3}"
        r"(?:papers?|trials?|rcts?|studies|excel|files?|stars?|galaxies|systems?|"
        r"objects?|sources?|clips?|videos?|ais?|models?|accidents?|incidents?|"
        r"patients?|records?|sensors?|waves?|earthquakes?|quakes?|samples?)\b"
    )
    for m in re.finditer(pattern, text):
        raw = m.group(1).replace(",", "")
        try:
            val = float(raw)
        except ValueError:
            continue
        if 1900 <= val <= 2030 and not m.group(2) and "," not in m.group(1):
            continue
        mult = {"k": 1e3, "m": 1e6, "b": 1e9}.get(m.group(2) or "", 1.0)
        best = max(best, val * mult)
    return best


def is_single_paper_audit(item):
    """Identify individual single-paper Factory 101 RCT items vs multi-thousand-paper audits."""
    iid = str(item.get("id") or "").lower()
    sf = str(item.get("source_factory") or "").lower()
    title = str(item.get("title") or "").lower()
    if iid.startswith("rct-pmid") or "factory-101" in sf:
        return True
    if re.search(r"\bpmid[:\s]?\d+\b", title) and extract_corpus_scale(item) < 50:
        return True
    return False


def compute_scope_signal(item):
    """0-100 generic scope score: corpus scale + structured novelty + multi-model benchmarks.

    Zero winner nouns, zero negation-blind adjectives.
    """
    if is_single_paper_audit(item):
        sev = str(item.get("audit_severity") or item.get("audit_level") or item.get("severity") or "").strip().lower()
        if item.get("conclusion_reversal") or sev in ("fatal", "level-3", "level 3", "l3"):
            return 58.0
        return 35.0
    scale = extract_corpus_scale(item)
    score = 55.0
    if scale >= 10000:
        score = 92.0
    elif scale >= 3000:
        score = 86.0
    elif scale >= 500:
        score = 78.0
    elif scale >= 50:
        score = 68.0
    elif scale >= 10:
        score = 62.0
    hay = " ".join(str(item.get(k) or "") for k in ("title", "genre", "category", "notes")).lower().replace("-", " ").replace("_", " ")
    if item.get("novelty_discovery") or _has_positive_match(
        hay,
        r"\b(?:previously unreported|unreported|uncataloged|newly discovered)\b",
    ):
        score = max(score, 84.0)
    if re.search(r"\b(?:goat bench|bench|benchmark|arena)\b", hay) and (
        scale >= 15 or re.search(r"\b(?:\d+\s*ais?|\d+\s*models?|frontier|blind)\b", hay)
    ):
        score = max(score, 80.0)
    return score


def compute_stakes_novelty(item):
    """0-100 generic stakes & novelty score: novelty flag, fatal reversal, author confirmations.

    Zero winner nouns, zero negation-blind adjectives.
    """
    hay = " ".join(str(item.get(k) or "") for k in ("title", "genre", "category", "notes")).lower().replace("-", " ").replace("_", " ")
    score = 50.0
    if item.get("novelty_discovery") or _has_positive_match(
        hay,
        r"\b(?:previously unreported|unreported|uncataloged|newly discovered|first ever)\b",
    ):
        score += 22.0
    sev = str(item.get("audit_severity") or item.get("audit_level") or item.get("severity") or "").strip().lower()
    if item.get("conclusion_reversal") or sev in ("fatal", "level-3", "level 3", "l3"):
        score += 20.0
    elif _has_positive_match(
        hay,
        r"\b(?:impossible|broken|error|errors|fraud|revers\w*|wrong|fail\w*|myth|debunk|fake|contradict\w*)\b",
    ):
        score += 12.0
    ac = item.get("author_confirmations")
    if isinstance(ac, list):
        ac_n = len(ac)
    elif isinstance(ac, (int, float)):
        ac_n = int(ac)
    else:
        ac_n = 1 if item.get("author_reply_received") else 0
    if ac_n > 0:
        score += min(15.0, 8.0 + 3.0 * ac_n)
    return max(0.0, min(100.0, score))


def compute_x_score(it):
    """Parsimonious 0-fit X score: 0.5 * generic_scope + 0.5 * generic_stakes."""
    return round(0.5 * compute_scope_signal(it) + 0.5 * compute_stakes_novelty(it), 1)


def compute_ig_reels_score(it):
    """Editorial visual_cinema tie-breaker for IG Reels (no fitted Ridge or magic offsets)."""
    return round(max(0.0, min(100.0, float(it.get("visual_cinema", it.get("visual_05s", 70))))), 1)


def compute_tiktok_score(it):
    """Editorial visual_cinema tie-breaker for TikTok (shared with IG Reels rotation)."""
    return round(max(0.0, min(100.0, float(it.get("visual_cinema", it.get("visual_05s", 70))))), 1)


def compute_ig_tiktok_score(it):
    """Shared vertical-video editorial tie-breaker score."""
    return compute_ig_reels_score(it)


def compute_overall_virality(it):
    """Canonical TAM x DM-Shareability x 0.5s formula from outreach.md."""
    return round(
        0.45 * it.get("tam", 70)
        + 0.35 * it.get("dm_shareability", 70)
        + 0.20 * it.get("visual_05s", 70),
        1,
    )


def _is_bare_url_only(text):
    stripped = (text or "").strip()
    return bool(stripped) and bool(re.fullmatch(r"https?://\S+", stripped))


def recent_published_roots(ledger_path=None, window=EXPLORE_WINDOW):
    """Read the last `window` published root posts from the ledger (most recent first)."""
    path = Path(ledger_path) if ledger_path is not None else Path(LEDGER_PATH)
    if not path.exists():
        return []
    try:
        ledger = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    entries = []
    seen = set()
    for t in ledger.get("tweets", []):
        tid = str(t.get("id") or "")
        if not tid:
            continue
        kind = str(t.get("type") or t.get("kind") or "").strip().lower()
        is_explicit_reply = (
            bool(t.get("referenced_tweets"))
            or bool(t.get("in_reply_to_user_id"))
            or bool(t.get("reply_to"))
            or bool(t.get("in_reply_to"))
            or bool(t.get("is_reply"))
            or kind in ("reply", "own_thread_reply", "own_thread_crosslink", "crosslink", "quote")
        )
        if is_explicit_reply:
            continue
        conv_id = t.get("conversation_id")
        if conv_id is not None and str(conv_id) != tid:
            continue
        text = str(t.get("text") or "").strip()
        if not text or _is_bare_url_only(text):
            continue
        ts = str(
            t.get("created_at")
            or t.get("posted_at_utc")
            or t.get("posted_at")
            or t.get("published_at_utc")
            or t.get("timestamp_utc")
            or ""
        )
        if ts:
            seen.add(tid)
            item_stub = {"title": text, "topic": t.get("topic") or ""}
            genre = x_genre(item_stub)
            entries.append(
                {
                    "id": tid,
                    "created_at": ts,
                    "genre": genre,
                    "bucket": genre,
                    "text": text,
                }
            )
    for p in ledger.get("posts", []):
        kind = str(p.get("type") or p.get("kind") or "").strip().lower()
        if kind not in ("post", "root", "launch_root"):
            continue
        tid = str(p.get("tweet_id") or p.get("id") or "")
        if not tid:
            m = re.search(r"/status/(\d+)", str(p.get("url") or p.get("post1_url") or ""))
            tid = m.group(1) if m else ""
        if tid and tid in seen:
            continue
        ts = str(
            p.get("posted_at_utc")
            or p.get("published_at_utc")
            or p.get("timestamp_utc")
            or p.get("timestamp")
            or p.get("created_at")
            or ""
        )
        if not ts:
            continue
        if tid:
            seen.add(tid)
        text = " ".join(str(p.get(k) or "") for k in ("topic", "campaign", "title", "text")).strip()
        if not text or _is_bare_url_only(text):
            continue
        item_stub = {"title": text}
        genre = x_genre(item_stub)
        entries.append(
            {
                "id": tid,
                "created_at": ts,
                "genre": genre,
                "bucket": genre,
                "text": text,
            }
        )
    entries.sort(key=lambda x: (x["created_at"], x["id"]))
    return list(reversed(entries[-window:])) if window else list(reversed(entries))


def recent_published_genres(ledger_path=None, window=EXPLORE_WINDOW):
    """Read the last `window` published root post genres from the ledger (most recent first)."""
    return [r["genre"] for r in recent_published_roots(ledger_path=ledger_path, window=window)]


def recent_video_genres(zernio_cache_path=None, window=50):
    """Read recently posted clean IG Reels (/reel/ only, no /stories/) + TikTok genres (most recent first)."""
    path = Path(zernio_cache_path) if zernio_cache_path is not None else Path(ZERNIO_CACHE_PATH)
    if not path.exists():
        return []
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    rows = []
    for p in doc.get("posts") or []:
        if not isinstance(p, dict):
            continue
        plat = str(p.get("platform") or "").lower()
        url = str(p.get("url") or "").lower()
        if plat == "instagram":
            if "/stories/" in url:
                continue
            if url and "/reel/" not in url:
                continue
        elif plat != "tiktok":
            continue
        ts = str(p.get("published_at") or "")
        if not ts:
            continue
        genre = x_genre({"title": p.get("content") or ""})
        rows.append((ts, str(p.get("id") or ""), genre))
    rows.sort(key=lambda r: (r[0], r[1]), reverse=True)
    return [r[2] for r in rows[:window]]


def build_x_queue(items, recent_genres=None, rng=None, seed=None, explore_window=EXPLORE_WINDOW):
    """Build the parsimonious X queue: 3/4 Exploit + 1/4 Explore.

    - Slots 1-3 of every 4 (Exploit): highest 0-fit `x_score` (`0.5*scope + 0.5*stakes`),
      enforcing `genre != last_root_genre` when an alternative exists, tie-breaking by `prestige`.
    - Slot 4 of every 4 (Explore): selects from the least-represented eligible genre(s)
      over the last `explore_window` (20) roots, choosing uniformly at random among the
      top-prestige candidates in that bucket (at least the top-prestige item per
      least-represented genre), and logging `(pre_publish_score, slot_type, selection_prob,
      candidate_count)`.
    """
    if rng is None:
        rng = random.Random(seed)
    remaining = [dict(it) for it in items]
    for it in remaining:
        if "x_score" not in it:
            auto_score_item(it)
            it["x_score"] = compute_x_score(it)
        if "x_genre" not in it:
            it["x_genre"] = x_genre(it)

    window_genres = list(recent_genres[:explore_window]) if recent_genres else []
    last_genre = window_genres[0] if window_genres else None
    selected = []

    while remaining:
        slot_num = len(selected) + 1
        is_explore = (slot_num % EXPLORE_SLOT_CADENCE) == 0

        if is_explore:
            counts = Counter(window_genres[:explore_window])
            rem_genres = {it["x_genre"] for it in remaining}
            min_cnt = min(counts.get(g, 0) for g in rem_genres)
            least_rep_genres = {g for g in rem_genres if counts.get(g, 0) == min_cnt}

            # Prefer non-consecutive genre if multiple least-represented genres exist
            non_consec_genres = least_rep_genres - ({last_genre} if last_genre else set())
            target_genres = non_consec_genres if non_consec_genres else least_rep_genres

            # Top-prestige eligible candidates per least-represented genre (within EXPLORE_PRESTIGE_BAND)
            explore_pool = []
            for g in sorted(target_genres):
                g_cands = [it for it in remaining if it["x_genre"] == g]
                max_p = max(float(it.get("prestige", 50.0)) for it in g_cands)
                explore_pool.extend(
                    it for it in g_cands if float(it.get("prestige", 50.0)) >= max_p - EXPLORE_PRESTIGE_BAND
                )
            explore_pool.sort(key=lambda it: (-float(it.get("prestige", 50.0)), -float(it["x_score"]), str(it.get("id") or "")))
            chosen = rng.choice(explore_pool)
            chosen_idx = remaining.index(chosen)
            remaining.pop(chosen_idx)
            chosen["slot_type"] = "explore"
            chosen["pre_publish_score"] = round(float(chosen["x_score"]), 1)
            chosen["selection_prob"] = round(1.0 / len(explore_pool), 4)
            chosen["candidate_count"] = len(explore_pool)
        else:
            eligible = [it for it in remaining if it["x_genre"] != last_genre]
            if not eligible:
                eligible = list(remaining)
            eligible.sort(
                key=lambda it: (
                    -float(it["x_score"]),
                    -float(it.get("prestige", 50.0)),
                    -float(it.get("overall_virality", compute_overall_virality(it))),
                    str(it.get("id") or ""),
                )
            )
            chosen = eligible[0]
            remaining.remove(chosen)
            chosen["slot_type"] = "exploit"
            chosen["pre_publish_score"] = round(float(chosen["x_score"]), 1)
            chosen["selection_prob"] = 1.0
            chosen["candidate_count"] = len(eligible)

        g_chosen = chosen["x_genre"]
        last_genre = g_chosen
        window_genres = [g_chosen] + window_genres[: explore_window - 1]
        selected.append(chosen)

    return selected


def build_video_rotation_queue(items, recent_genres=None):
    """Shared IG Reels & TikTok queue: least-recently-posted-genre rotation with `visual_cinema` tie-break."""
    remaining = [dict(it) for it in items]
    for it in remaining:
        if "x_genre" not in it:
            it["x_genre"] = x_genre(it)
        if "ig_reels_score" not in it:
            auto_score_item(it)
            it["ig_reels_score"] = compute_ig_reels_score(it)
            it["tiktok_score"] = compute_tiktok_score(it)

    history = list(recent_genres) if recent_genres else []
    selected = []

    while remaining:
        def _recency_distance(genre):
            try:
                return history.index(genre)
            except ValueError:
                return float("inf")

        best_dist = max(_recency_distance(it["x_genre"]) for it in remaining)
        eligible = [it for it in remaining if _recency_distance(it["x_genre"]) == best_dist]
        eligible.sort(
            key=lambda it: (
                -float(it.get("visual_cinema", it.get("visual_05s", 70.0))),
                -float(it.get("prestige", 50.0)),
                -float(it.get("x_score", compute_x_score(it))),
                str(it.get("id") or ""),
            )
        )
        chosen = eligible[0]
        remaining.remove(chosen)
        vis_score = round(float(chosen.get("visual_cinema", chosen.get("visual_05s", 70.0))), 1)
        chosen["slot_type"] = "rotation"
        chosen["pre_publish_score"] = vis_score
        chosen["selection_prob"] = 1.0
        chosen["candidate_count"] = len(eligible)
        history = [chosen["x_genre"]] + history
        selected.append(chosen)

    return selected


def enrich_scores(data, recent_genres=None, recent_video_genres_list=None, seed=None):
    """Compute clean 0-fit scores and assign deterministic 1-indexed backlog_rank."""
    if "scoring_formula" in data:
        data["scoring_formula"] = (
            "x_score = 0.5*generic_scope + 0.5*generic_stakes (0-fit); "
            "X queue = 3/4 Exploit (genre != last_root, prestige tie-break) + 1/4 Explore (least-represented genre in last 20 roots); "
            "IG Reels & TikTok = shared least-recently-posted-genre rotation (visual_cinema tie-break)"
        )
    if recent_genres is None:
        roots = recent_published_roots(window=EXPLORE_WINDOW)
        recent_genres = [r["genre"] for r in roots]
    data["recent_published_genres"] = list(recent_genres)

    for it in data["items"]:
        auto_score_item(it)
        it["x_genre"] = x_genre(it)
        it["x_scope"] = compute_scope_signal(it)
        it["x_stakes"] = compute_stakes_novelty(it)
        it["x_heuristic"] = heuristic_x_score(it)
        it["x_score"] = compute_x_score(it)
        it["ig_reels_score"] = compute_ig_reels_score(it)
        it["tiktok_score"] = compute_tiktok_score(it)
        it["ig_tiktok_score"] = compute_ig_tiktok_score(it)
        it["overall_virality"] = compute_overall_virality(it)
        # Remove obsolete v3 fields if present from previous runs
        for obsolete in ("x_prior", "x_trend_boost", "x_diversity_penalty", "x_mmr_score", "x_topic_bucket"):
            it.pop(obsolete, None)

        # Hard CI/lint enforcement: never allow ready_to_publish=YES if leaderboard_json fails sanity gate
        lb_path = it.get("leaderboard_json")
        if lb_path and _bsg is not None and it.get("status") != "PUBLISHED":
            p = Path(os.path.expanduser(lb_path))
            if p.exists():
                try:
                    rows = _bsg.extract_rows(json.loads(p.read_text()), it.get("leaderboard_score_key"))
                    failures, warnings = _bsg.audit_rows(rows)
                    if failures:
                        it["status"] = "BLOCKED_GATE_FAIL"
                        it["ready_to_publish"] = "NO"
                        it["whats_missing"] = "GATE_FAIL: " + "; ".join(failures[:3])
                    elif warnings and not it.get("rca_approved"):
                        it["ready_to_publish"] = "NO"
                        it["whats_missing"] = "RCA_REQUIRED: " + "; ".join(warnings[:2])
                except Exception as exc:
                    it["status"] = "BLOCKED_GATE_ERROR"
                    it["ready_to_publish"] = "NO"
                    it["whats_missing"] = f"GATE_ERROR: {exc}"

        # Hard CI/lint enforcement: Fatal conclusion reversals MUST notify corresponding authors first
        sev_field = str(it.get("audit_severity") or it.get("audit_level") or it.get("severity") or "").strip().lower()
        is_fatal_reversal = bool(it.get("conclusion_reversal")) or sev_field in ("fatal", "level-3", "level 3", "l3")
        if is_fatal_reversal and str(it.get("status", "")).upper() != "PUBLISHED":
            notified_at = it.get("author_notified_at")
            replied = bool(it.get("author_reply_received"))
            override = bool(it.get("author_gate_override"))
            wait_days = int(it.get("author_wait_days", 2))
            gate_cleared = override or replied
            if notified_at and not gate_cleared:
                try:
                    dt_notified = datetime.fromisoformat(str(notified_at).replace("Z", "+00:00"))
                    if dt_notified.tzinfo is None:
                        dt_notified = dt_notified.replace(tzinfo=timezone.utc)
                    elapsed_days = (datetime.now(timezone.utc) - dt_notified).total_seconds() / 86400.0
                    gate_cleared = elapsed_days >= wait_days
                except ValueError:
                    gate_cleared = False
            if not gate_cleared:
                it["status"] = "AWAITING_AUTHOR_REPLY"
                it["ready_to_publish"] = "NO"
                if not notified_at:
                    it["whats_missing"] = (
                        "AUTHOR_RIGHT_OF_REPLY_REQUIRED: Email corresponding authors first "
                        "(Fatal conclusion reversal; give chance to explain/correct before public launch)"
                    )
                else:
                    it["whats_missing"] = (
                        f"AUTHOR_RIGHT_OF_REPLY_WAIT: Authors notified {notified_at}; "
                        f"awaiting reply or {wait_days}-day window before public launch"
                    )

    # Assign 1-indexed backlog_rank across unpublished items using the X Exploit/Explore queue
    unpublished = [it for it in data["items"] if str(it.get("status", "")).upper() != "PUBLISHED"]
    ranked_x = build_x_queue(unpublished, recent_genres=recent_genres, seed=seed if seed is not None else 0)
    rank_by_id = {it["id"]: idx for idx, it in enumerate(ranked_x, 1)}
    slot_by_id = {it["id"]: it for it in ranked_x}
    for it in data["items"]:
        if str(it.get("status", "")).upper() == "PUBLISHED":
            it.pop("backlog_rank", None)
            for k in ("slot_type", "selection_prob", "candidate_count", "pre_publish_score"):
                it.pop(k, None)
        elif it["id"] in rank_by_id:
            it["backlog_rank"] = rank_by_id[it["id"]]
            meta = slot_by_id[it["id"]]
            it["slot_type"] = meta["slot_type"]
            it["selection_prob"] = meta["selection_prob"]
            it["candidate_count"] = meta["candidate_count"]
            it["pre_publish_score"] = meta["pre_publish_score"]


def _is_ready_candidate(it):
    status = str(it.get("status", "")).upper()
    if status == "PUBLISHED" or status.startswith("BLOCKED") or status == "AWAITING_AUTHOR_REPLY" or "PRIVATE" in status or "EMBARGO" in status:
        return False
    if it.get("social_hold") is True:
        return False
    if it.get("conclusion_reversal") and not (it.get("author_reply_received") or it.get("author_gate_override")):
        notified_at = it.get("author_notified_at")
        if not notified_at:
            return False
    repo = str(it.get("repo") or it.get("hub_repo") or "").lower()
    if "private" in repo or "ricardo-bench" in repo:
        return False
    return status in READY_STATUSES and str(it.get("ready_to_publish", "")).upper() == "YES"


def check_preemption(data, scheduled_id=None):
    """Compare all ready backlog items against the currently scheduled release.

    Uses the clean ready-only X queue so blocked items never distort challenger ordering.
    """
    slot = data.get("scheduled_slot") if isinstance(data.get("scheduled_slot"), dict) else {}
    target_id = scheduled_id or slot.get("id")
    if not target_id:
        sched_item = next((it for it in data["items"] if str(it.get("status", "")).upper() == "SCHEDULED"), None)
        target_id = sched_item["id"] if sched_item else None

    if not target_id:
        return {
            "scheduled_id": None,
            "should_flip": False,
            "challengers": [],
            "top_challenger": None,
            "suggestion": None,
        }

    sched = next((it for it in data["items"] if it.get("id") == target_id), None)
    if sched is None:
        return {
            "scheduled_id": target_id,
            "scheduled_found": False,
            "should_flip": False,
            "challengers": [],
            "top_challenger": None,
            "suggestion": f"Scheduled ID '{target_id}' not found in publish_backlog.json.",
        }

    sched_key = sort_key_for_channel("x")(sched)
    ready_challengers = [
        it for it in data["items"]
        if it.get("id") != target_id and _is_ready_candidate(it) and sort_key_for_channel("x")(it) < sched_key
    ]
    ready_challengers.sort(key=sort_key_for_channel("x"))
    challengers = [
        {
            "id": it["id"],
            "title": it["title"],
            "backlog_rank": idx,
            "x_score": it["x_score"],
            "tam": it.get("tam"),
            "overall_virality": it["overall_virality"],
            "delta_x": round(it["x_score"] - sched["x_score"], 1),
            "delta_tam": int((it.get("tam") or 0) - (sched.get("tam") or 0)),
            "zenodo_doi": it.get("zenodo_doi"),
        }
        for idx, it in enumerate(ready_challengers, 1)
    ]

    top = challengers[0] if challengers else None
    should_flip = top is not None
    suggestion = None
    if should_flip:
        suggestion = (
            f"PREEMPT_SUGGESTION: '{top['id']}' (Ready Rank #{top['backlog_rank']}, X={top['x_score']}, TAM={top['tam']}) "
            f"outranks scheduled '{target_id}' (X={sched['x_score']}, TAM={sched.get('tam')}, "
            f"slot={slot.get('scheduled_for_et', 'scheduled')}) by {top['delta_x']:+.1f} X / {top['delta_tam']:+d} TAM. "
            f"Suggest flipping the scheduled slot!"
        )

    return {
        "scheduled_id": target_id,
        "scheduled_title": sched.get("title"),
        "scheduled_for_et": slot.get("scheduled_for_et"),
        "scheduled_rank": sched.get("backlog_rank"),
        "scheduled_x_score": sched["x_score"],
        "scheduled_tam": sched.get("tam"),
        "scheduled_found": True,
        "should_flip": should_flip,
        "top_challenger": top,
        "challengers": challengers[:5],
        "suggestion": suggestion,
    }


def register_or_update_item(data, new_item, scheduled_id=None):
    """Insert or update a result in `data['items']`, auto-score TAM + rank, and check preemption."""
    item_id = new_item.get("id")
    if not item_id:
        raise ValueError("Item must include 'id'")
    existing = next((it for it in data["items"] if it.get("id") == item_id), None)
    if existing is not None:
        existing.update(new_item)
        target = existing
    else:
        data["items"].append(dict(new_item))
        target = data["items"][-1]
    enrich_scores(data)
    preemption = check_preemption(data, scheduled_id=scheduled_id)
    return target, preemption


def load_backlog():
    with open(BACKLOG_PATH, encoding="utf-8") as fh:
        data = json.load(fh)
    enrich_scores(data)
    return data


def save_backlog(data, channel="x", ready_only=False, sync_rstate=True):
    enrich_scores(data)
    data["updated_at"] = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    with open(BACKLOG_PATH, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")
    render_md(data, channel=channel, ready_only=ready_only)
    if sync_rstate:
        try:
            import rstate as _rs
            _rs.cmd_sync(None, Path(BACKLOG_PATH).parent)
        except Exception:
            pass


def sort_key_for_channel(channel):
    if channel == "x":
        return lambda it: (-it["x_score"], -it.get("prestige", 50), -it["overall_virality"], str(it.get("id") or ""))
    if channel in ("reels", "tiktok"):
        return lambda it: (-it.get("visual_cinema", it.get("visual_05s", 70)), -it.get("prestige", 50), -it["x_score"], str(it.get("id") or ""))
    if channel == "prestige":
        return lambda it: (-it.get("prestige", 50), -it["x_score"], -it["overall_virality"], str(it.get("id") or ""))
    if channel == "virality":
        return lambda it: (-it["overall_virality"], -it["x_score"], -it.get("visual_cinema", 70), str(it.get("id") or ""))
    raise ValueError(f"Unknown channel: {channel}")


def render_md(data, channel="x", ready_only=False):
    items = [it for it in data["items"] if str(it.get("status", "")).upper() != "PUBLISHED"]
    total_unpublished = len(items)
    ready_items = [it for it in items if _is_ready_candidate(it)]
    ready_count = len(ready_items)
    if ready_only:
        items = ready_items

    recent_x = data.get("recent_published_genres") or []
    if channel == "x":
        items = build_x_queue(items, recent_genres=recent_x, seed=0)
    elif channel in ("reels", "tiktok"):
        items = build_video_rotation_queue(items, recent_genres=recent_video_genres() or recent_x)
    else:
        items.sort(key=sort_key_for_channel(channel))

    filter_note = " | Filter: **`READY ONLY`**" if ready_only else ""
    recent_note = ", ".join(recent_x[:5]) or "none"
    lines = [
        "# Master Running Publication Backlog (X Exploit/Explore vs IG/TikTok Rotation)",
        "",
        f"Updated: `{data['updated_at']}` | Sorted by: **`{channel.upper()}`**{filter_note} | Total Unpublished: **{total_unpublished}** | Ready Now: **{ready_count}**",
        "",
        f"X queue uses a 0-fit score (`0.5 * generic_scope + 0.5 * generic_stakes`) with **3/4 Exploit** (`genre != last_root`, `prestige` tie-break) "
        f"and **1/4 Explore** (least-represented genre over last 20 roots; recent 5: `{recent_note}`). "
        f"IG Reels & TikTok share a **least-recently-posted-genre rotation** with `visual_cinema` as editorial tie-breaker (zero Ridge, zero floor starvation). "
        f"[See the 3-Lab Audit](../docs/OFFLINE_ALGORITHM_OBJECTIVE_AUDIT_2027.md).",
        "",
        "| Rank | Slot | X | Cinema | Viral | TAM | Prest | Ready | Genre | Best Window (ET) | Hub | Repo | Zenodo DOI | What's Missing | ID | Title |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---|---|---|---|---|:---:|---|---|",
    ]

    def _row_md(rank_idx, it):
        window = f"{it.get('best_day', 'TBD')} {it.get('best_time_et', '')}".strip()
        slot = it.get("slot_type", "-")
        return (
            f"| {rank_idx} | `{slot}` | **{it['x_score']:.1f}** | **{it['ig_reels_score']:.1f}** | {it['overall_virality']:.1f} | "
            f"{it.get('tam', 70)} | {it.get('prestige', 50)} | `{it.get('ready_to_publish', 'NO')}` | "
            f"{it.get('genre') or it.get('category') or it.get('x_genre', '')} | {window} | `{it.get('hub_repo', '')}` | `{it.get('repo', '')}` | `{it.get('zenodo_doi', '')}` | "
            f"{it.get('whats_missing', '')} | `{it['id']}` | {it['title']} |"
        )

    for i, it in enumerate(items, 1):
        lines.append(_row_md(i, it))

    with open(MD_OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser(description="Rank and render the master publication backlog.")
    ap.add_argument(
        "--channel",
        choices=["x", "reels", "tiktok", "prestige", "virality"],
        default="x",
        help="Sort order: x, reels, tiktok, prestige, or virality",
    )
    ap.add_argument("--ready-only", action="store_true", help="Show only ready non-blocked items")
    ap.add_argument("--mark-published", help="Mark an item ID as PUBLISHED")
    ap.add_argument("--url", default="", help="Optional published URL when using --mark-published")
    ap.add_argument("--register", help="Path to JSON file (object or list of objects) to register/update with auto TAM + rank")
    ap.add_argument("--set-scheduled", help="Set the active scheduled_slot item ID")
    ap.add_argument("--scheduled-for", default="", help="Human-readable scheduled time (e.g. '2026-12-29 20:35 ET')")
    ap.add_argument("--task-id", default="", help="Optional scheduler task ID for scheduled_slot")
    ap.add_argument("--check-preempt", action="store_true", help="Print JSON preemption check against scheduled_slot")
    args = ap.parse_args()

    data = load_backlog()
    if args.register:
        raw = json.loads(Path(args.register).read_text(encoding="utf-8"))
        batch = raw if isinstance(raw, list) else [raw]
        for entry in batch:
            register_or_update_item(data, entry)

    if args.set_scheduled:
        sched_item = next((it for it in data["items"] if it["id"] == args.set_scheduled), None)
        if sched_item is None:
            raise SystemExit(f"Item ID not found for --set-scheduled: {args.set_scheduled}")
        data["scheduled_slot"] = {
            "id": sched_item["id"],
            "title": sched_item["title"],
            "scheduled_for_et": args.scheduled_for or data.get("scheduled_slot", {}).get("scheduled_for_et", ""),
            "task_id": args.task_id or data.get("scheduled_slot", {}).get("task_id", ""),
        }

    if args.mark_published:
        found = False
        for it in data["items"]:
            if it["id"] == args.mark_published:
                it["status"] = "PUBLISHED"
                it["ready_to_publish"] = "NO"
                if args.url:
                    it["published_url"] = args.url
                found = True
        if not found:
            raise SystemExit(f"Item ID not found: {args.mark_published}")
        if isinstance(data.get("scheduled_slot"), dict) and data["scheduled_slot"].get("id") == args.mark_published:
            data.pop("scheduled_slot", None)

    save_backlog(data, channel=args.channel, ready_only=args.ready_only)
    if args.check_preempt:
        print(json.dumps(check_preemption(data), indent=2))
        return
    with open(MD_OUT, encoding="utf-8") as fh:
        print(fh.read())


if __name__ == "__main__":
    main()
