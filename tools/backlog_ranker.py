#!/usr/bin/env python3
"""Master publication backlog ranker (X vs IG Reels vs TikTok vs Prestige vs Virality) + empirical backtest tracker."""
import argparse
import json
import os
import re
import sys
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
TREND_HEAT_PATH = str(STATE / "trend_heat.json")
MD_OUT = str(STATE / "PUBLISH_BACKLOG.md")
READY_STATUSES = {"READY", "READY_TO_LAUNCH", "READY_TO_PUBLISH", "CARDS_READY", "SCHEDULED"}
MIN_READY_SCORE = 65.0
TREND_MAX_BOOST = 4.0
MMR_STREAK_DECAY = 0.82
MMR_WINDOW_DECAY = 0.92
MMR_WINDOW = 5


def _clamp(val, lo=0, hi=100):
    return int(round(max(lo, min(hi, val))))


def auto_score_item(it):
    """Automatically estimate TAM and channel sub-scores when not explicitly provided.

    Keep these legacy features stable for the historical comparison and video channels.
    """
    if it.get("tam") is not None and it.get("x_tam") is not None and it.get("x_debate") is not None:
        return it

    hay = " ".join(
        str(it.get(k) or "")
        for k in ("title", "genre", "category", "hub_repo", "repo", "assets", "whats_missing")
    ).lower().replace("-", " ").replace("_", " ")

    def _has_any(tokens):
        return any(re.search(rf"(?<![a-z0-9]){re.escape(tok)}(?![a-z0-9])", hay) for tok in tokens)

    # Baseline priors by topic family (subject matter checked before generic audit/error terms)
    if _has_any(("cancer", "alzheimer", "diabetes", "glp 1", "ozempic", "mounjaro", "heart", "stroke", "depression", "clinical", "trial", "trials", "rct", "rcts", "medical")):
        base = dict(tam=88, dm=82, vis=78, x_tam=86, x_debate=86, ig_tam=84, qt=84, cinema=72, prestige=84, text_heavy=1, rg=86)
    elif _has_any(("roman", "jwst", "nasa", "lens", "lenses", "galaxy", "black hole", "star", "stars", "pulsar", "exoplanet", "space", "gaia", "tno", "tnos", "astronomy", "gravitational wave", "relativity", "supertask")):
        base = dict(tam=78, dm=74, vis=86, x_tam=78, x_debate=74, ig_tam=82, qt=76, cinema=86, prestige=82, text_heavy=0, rg=78)
    elif _has_any(("quake", "earthquake", "ocean", "rogue wave", "dinosaur", "volcano", "eruption", "eruptions", "kilauea", "seamount", "methane", "climate", "history", "eclipse", "cipher", "epigraphy", "lidar", "calipso", "earth", "emit", "hurricane", "sinkhole", "bermuda")):
        base = dict(tam=76, dm=74, vis=82, x_tam=74, x_debate=72, ig_tam=80, qt=72, cinema=82, prestige=78, text_heavy=0, rg=72)
    elif _has_any(("fraud", "error", "errors", "pubpeer", "retract", "retraction", "journal", "audit", "10,581", "paper", "papers")):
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
        or any(
            k in hay
            for k in (
                "conclusion reversal",
                "fatal error",
                "fatal reversal",
                "expression of concern",
                "level-3",
                "level 3",
                "flips conclusion",
                "overturns",
            )
        )
    ):
        base["tam"] += 8
        base["x_tam"] += 7
        base["x_debate"] += 10
        base["qt"] += 10
        base["dm"] += 8
        base["prestige"] += 6
    if any(k in hay for k in ("zero pubpeer", "0/64", "uncorrected", "still standing")):
        base["x_debate"] += 4
        base["qt"] += 4
    if any(k in hay for k in ("9:16", "mp4", "video", "cinema", "reel")):
        base["vis"] += 4
        base["cinema"] += 5
    if it.get("zenodo_doi", "").startswith("10.5281/zenodo."):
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
    """Original X formula, also used as the fixed backtest baseline."""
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


# Continuous Empirical-Bayes genre priors + Nested-EB Ridge models (v3 HeavyRanker
# multi-action percentile targets). Refit with tools/backtest_backlog_ranker.py.
# Scores are priority indices, not probabilities or expected view counts.
X_PRIORS = {
    "ai_audit": 49.3,
    "ai_benchmark": 51.13,
    "earth": 44.11,
    "formal": 45.77,
    "holiday": 43.27,
    "medical": 58.01,
    "other": 31.43,
    "pooled": 50.0,
    "science": 51.52,
    "space": 55.77,
    "sports": 53.91,
}

X_RIDGE_MODEL = {
    "eb_pseudo_posts": 6.0,
    "mu": [51.556, 65.718, 54.958, 81.746, 79.121],
    "priors": X_PRIORS,
    "ridge_lambda": 35.0,
    "sd": [6.599, 13.946, 8.048, 5.059, 4.884],
    "target": "heavy_ranker_multi_action_pct",
    "w": [2.3832, 3.5334, 6.131, -0.1694, 3.5298],
    "y_mean": 50.0,
}

IG_REELS_RIDGE_MODEL = {
    "eb_pseudo_posts": 8.0,
    "mu": [47.051, 75.628, 0.279, 0.407, 74.657],
    "platform": "instagram",
    "priors": {
        "ai_audit": 48.39,
        "ai_benchmark": 62.05,
        "earth": 56.32,
        "formal": 54.97,
        "holiday": 50.97,
        "medical": 55.81,
        "other": 24.54,
        "pooled": 50.0,
        "science": 52.13,
        "space": 62.13,
        "sports": 60.92,
    },
    "ridge_lambda": 60.0,
    "sd": [16.634, 7.564, 0.449, 1.114, 10.901],
    "target": "zernio_multi_action_pct",
    "w": [9.6052, 3.6066, 6.7004, 2.5279, 1.9704],
    "y_mean": 50.0,
}

TIKTOK_RIDGE_MODEL = {
    "eb_pseudo_posts": 8.0,
    "mu": [51.045, 78.904, 0.385, 0.577, 77.39],
    "platform": "tiktok",
    "priors": {
        "ai_audit": 48.4,
        "ai_benchmark": 37.56,
        "earth": 52.88,
        "formal": 50.96,
        "holiday": 46.23,
        "medical": 48.85,
        "other": 47.33,
        "pooled": 50.0,
        "science": 50.53,
        "space": 56.35,
        "sports": 54.97,
    },
    "ridge_lambda": 60.0,
    "sd": [6.64, 7.697, 0.487, 1.23, 17.334],
    "target": "zernio_multi_action_pct",
    "w": [0.8043, 0.8489, -1.5267, 4.7259, 2.3248],
    "y_mean": 50.0,
}

# Genre visual-cinema calibration for vertical short-form video (<=30s motion storytelling),
# anchored to empirical IG Reels / TikTok performance (NFL GOAT v3 3,461 IG, NORAD 3,205 IG,
# 79-ft Rogue Wave 2,096 IG / 448 TT vs 31,545 Clinical Trials 593 IG / 61 TT).
IG_GENRE_CINEMA_ADJ = {
    "space": 6.0,
    "earth": 5.0,
    "sports": 6.0,
    "holiday": 5.0,
    "ai_benchmark": 0.0,
    "science": -4.0,
    "medical": -6.0,
    "ai_audit": -6.0,
    "formal": -8.0,
    "other": -2.0,
}

TIKTOK_GENRE_CINEMA_ADJ = {
    "space": 6.0,
    "earth": 6.0,
    "sports": 5.0,
    "holiday": 4.0,
    "ai_benchmark": -2.0,
    "science": -6.0,
    "medical": -8.0,
    "ai_audit": -8.0,
    "formal": -10.0,
    "other": -3.0,
}


def x_genre(item):
    """Use subject matter before generic words such as audit, AI or benchmark."""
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
    if matches(r"ai coaches|benchmark fitness|physics soccer arena|model olympics"):
        return "ai_benchmark"
    if matches(r"goat|sports?|soccer|nfl|nba|mlb|nhl|tennis|cricket|boxing|football|basketball"):
        # Model Olympics compares AI agents, not historical athletes.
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
        # Ignore bare calendar years (e.g. 2024, 2026)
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
    """0-100 score for study scope: mega-audit / novel discovery / frontier benchmark >> single-paper typo."""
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
    if item.get("novelty_discovery") or re.search(
        r"\b(previously unreported|unreported|uncataloged|newly discovered|hidden|"
        r"supertask|paradox|black hole|technosignature|great dimmings?|"
        r"repeat.*flare|mid ir flare|gravitational lens)\b",
        hay,
    ):
        score = max(score, 84.0)
    if re.search(r"\b(goat bench|bench|benchmark|arena)\b", hay) and (
        scale >= 15 or re.search(r"\b(\d+\s*ais?|\d+\s*models?|frontier|blind)\b", hay)
    ):
        score = max(score, 80.0)
    return score


def compute_stakes_novelty(item):
    """0-100 score for real-world stakes, novelty discovery, conclusion reversals, and author confirmations."""
    hay = " ".join(str(item.get(k) or "") for k in ("title", "genre", "category", "notes")).lower().replace("-", " ").replace("_", " ")
    score = 50.0
    if item.get("novelty_discovery") or re.search(
        r"\b(previously unreported|unreported|uncataloged|newly discovered|hidden|"
        r"first ever|repeat.*flare|mid ir flare|gravitational lens|great dimmings?)\b",
        hay,
    ):
        score += 22.0
    if re.search(r"\b(black hole|paradox|supertask|gravitational wave|alien|technosignature|dyson)\b", hay):
        score += 14.0
    sev = str(item.get("audit_severity") or item.get("audit_level") or item.get("severity") or "").strip().lower()
    if item.get("conclusion_reversal") or sev in ("fatal", "level-3", "level 3", "l3"):
        score += 20.0
    elif re.search(r"\b(impossible|broken|error|errors|fraud|revers\w*|wrong|fail\w*|myth|debunk|fake|contradict\w*)\b", hay):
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


def _is_bare_url_only(text):
    stripped = (text or "").strip()
    return bool(stripped) and bool(re.fullmatch(r"https?://\S+", stripped))


def recent_published_roots(ledger_path=None, window=5):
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
            entries.append(
                {
                    "id": tid,
                    "created_at": ts,
                    "genre": x_genre(item_stub),
                    "bucket": mmr_topic_bucket(item_stub),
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
        entries.append(
            {
                "id": tid,
                "created_at": ts,
                "genre": x_genre(item_stub),
                "bucket": mmr_topic_bucket(item_stub),
                "text": text,
            }
        )
    entries.sort(key=lambda x: (x["created_at"], x["id"]))
    return list(reversed(entries[-window:])) if window else list(reversed(entries))


def recent_published_genres(ledger_path=None, window=5):
    """Read the last `window` published root post genres from the ledger (most recent first)."""
    return [r["genre"] for r in recent_published_roots(ledger_path=ledger_path, window=window)]


def topic_diversity_penalty(item, recent_genres=None):
    """Recency-weighted saturation penalty when the same genre was published in the last 5 roots."""
    if not recent_genres:
        return 0.0
    g = x_genre(item)
    weights = (1.0, 0.8, 0.6, 0.4, 0.2)
    exposure = sum(weights[i] for i, rg in enumerate(recent_genres[: len(weights)]) if rg == g)
    if exposure <= 0.0:
        return 0.0
    if is_single_paper_audit(item):
        return round(min(10.0, 5.0 * exposure), 2)
    return round(min(6.0, 2.5 * exposure), 2)


def load_trend_heat(path=None):
    """Load live 6h trend-heat state written by tools/trend_heat_updater.py."""
    p = Path(path) if path is not None else Path(TREND_HEAT_PATH)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _is_physics_item(item):
    hay = " ".join(str(item.get(k) or "") for k in ("domain", "genre", "category", "title", "notes")).lower()
    hay = hay.replace("-", " ").replace("_", " ")
    return re.search(
        r"\b(physics|quantum|relativity|gravitational wave|supertask|wave packet|"
        r"black hole|spacetime|thermodynamics|fluid dynamics|aerodynamics|plasma)\b",
        hay,
    ) is not None


def mmr_topic_bucket(item):
    """Fine-grained topic bucket for MMR queue interleaving (separates physics from general space)."""
    g = x_genre(item)
    if g == "space" and _is_physics_item(item):
        return "physics"
    return g


def trend_heat_boost(item, trend_heat=None, now=None):
    """Compute time-decayed live trend-heat boost in [0.0, TREND_MAX_BOOST] from state/trend_heat.json."""
    if trend_heat is None:
        trend_heat = load_trend_heat()
    if not isinstance(trend_heat, dict) or not trend_heat:
        return 0.0
    boosts = trend_heat.get("genre_boost")
    heats = trend_heat.get("genre_heat")
    if not isinstance(boosts, dict) and not isinstance(heats, dict):
        return 0.0
    g = x_genre(item)
    candidates = [g]
    if _is_physics_item(item):
        candidates.append("physics")
    raw = 0.0
    for key in candidates:
        if isinstance(boosts, dict) and key in boosts:
            raw = max(raw, float(boosts[key] or 0.0))
        elif isinstance(heats, dict) and key in heats:
            raw = max(raw, TREND_MAX_BOOST * float(heats[key] or 0.0))
    if raw <= 0.0:
        return 0.0
    # Apply additional half-life decay since updated_at_utc so stale files decay cleanly.
    decay = 1.0
    ts = trend_heat.get("updated_at_utc")
    half_life = float(trend_heat.get("half_life_hours") or 36.0)
    if ts and half_life > 0:
        try:
            dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            ref = now if now is not None else datetime.now(timezone.utc)
            age_h = max(0.0, (ref - dt).total_seconds() / 3600.0)
            decay = 0.5 ** (age_h / half_life)
        except ValueError:
            decay = 1.0
    return round(max(0.0, min(TREND_MAX_BOOST, raw * decay)), 2)


def x_feature_vector(it, priors=None):
    """Return the 5-feature standardized input vector for the X Ridge model."""
    p = priors if priors is not None else X_PRIORS
    g = x_genre(it)
    return [
        float(p.get(g, p["pooled"])),
        compute_scope_signal(it),
        compute_stakes_novelty(it),
        float(it.get("prestige", 70)),
        float(heuristic_x_score(it)),
    ]


def compute_x_score(it, priors=None, model=None, recent_genres=None, trend_heat=None):
    """Regularized Empirical-Bayes + HeavyRanker Ridge X score with trend-heat boost & recent-topic decay."""
    if model is not None:
        mdl = model
        p = priors if priors is not None else mdl["priors"]
    elif isinstance(priors, dict) and "w" in priors and "mu" in priors:
        mdl = priors
        p = mdl["priors"]
    else:
        mdl = X_RIDGE_MODEL
        p = priors if priors is not None else mdl["priors"]
    feats = x_feature_vector(it, priors=p)
    xs = [(feats[j] - mdl["mu"][j]) / (mdl["sd"][j] or 1.0) for j in range(len(feats))]
    pred = mdl["y_mean"] + sum(mdl["w"][j] * xs[j] for j in range(len(feats)))
    if trend_heat is not None:
        pred += trend_heat_boost(it, trend_heat=trend_heat)
    pred -= topic_diversity_penalty(it, recent_genres)
    return round(max(0.0, min(100.0, pred)), 1)


def is_dry_statistical_audit(it):
    """Identify dry null / subthreshold / calibration / statistical audits that lack visual cinema.

    Distinct from visual discoveries (black-hole flares, rogue waves, Kilauea, supertask GR
    simulations, GOAT 3D sports, or high-TAM 'Are We Alone?' mega-syntheses).
    """
    if it.get("visual_discovery") is True:
        return False
    hay = " ".join(
        str(it.get(k) or "") for k in ("id", "title", "genre", "category", "notes")
    ).lower().replace("-", " ").replace("_", " ")
    # Explicit dry-audit / subthreshold / calibration / resweep / glitch / null-pilot cues
    if re.search(
        r"\b(sub ?threshold|marginal triggers?|glitch morphology|calibration study|"
        r"retroactive\b.*\bresweep|baseline randomization|xml injection|"
        r"coadd failure|pilot tno\b.*\b0 new|coincident trigger|trigger\b.*\baudit|"
        r"null audit|statistical audit|open strain sub ?threshold)\b",
        hay,
    ):
        return True
    # Text-heavy generic audits without visual/discovery/dramatic-story hooks
    if int(it.get("text_heavy") or 0) == 1 and re.search(r"\baudit\b|\bresweep\b|\bcalibration\b", hay):
        if not re.search(
            r"\b(are we alone|alien|dyson|black hole|supertask|paradox|rogue wave|"
            r"volcano|kilauea|hurricane|lightning|sinkhole|shipwreck|sonar|goat|"
            r"3d biomechanics|eclipse|supergiant|mid ir flare|bermuda triangle)\b",
            hay,
        ):
            return True
    return False


def is_visual_discovery_story(it):
    """Identify genuine visual-discovery, dramatic-story, or GOAT-sports items for IG Reels & TikTok."""
    if is_dry_statistical_audit(it):
        return False
    if it.get("novelty_discovery") or it.get("visual_discovery"):
        return True
    hay = " ".join(
        str(it.get(k) or "") for k in ("id", "title", "genre", "category", "notes")
    ).lower().replace("-", " ").replace("_", " ")
    return re.search(
        r"\b(black hole|mid ir flare|supertask|paradox|are we alone|dyson sphere|exoplanet|"
        r"rogue wave|kilauea|volcano|eruption|hurricane|lightning|sinkhole|blue holes?|"
        r"shipwreck|bathymetry|sonar|goat bench|3d biomechanics|supergiant|eclipse)\b",
        hay,
    ) is not None


def _motion_story_bonus(it):
    """Bonus for <=30s visual-motion storytelling hooks (cinema, simulation, natural hazards, biomechanics)."""
    if is_dry_statistical_audit(it):
        return 0.0
    hay = " ".join(str(it.get(k) or "") for k in ("title", "genre", "category", "assets", "notes")).lower().replace("-", " ")
    bonus = 0.0
    if re.search(
        r"\b(black hole|flare|rogue wave|sinkhole|volcano|eruption|hurricane|lightning|"
        r"biomechanics|simulation|supertask|paradox|gravitational|eclipse|shipwreck|sonar|plunge|"
        r"are we alone|dyson|exoplanet|goat bench)\b",
        hay,
    ):
        bonus += 3.0
    if re.search(r"\b(9:16|mp4|video|cinema|reel|animation)\b", hay):
        bonus += 2.0
    return bonus


def heuristic_ig_reels_score(it):
    """Heuristic IG Reels score: visual cinema (45%) + universal human TAM (25%) + DM shareability (20%)
    + 0.5s scroll-stop (10%) + genre cinema & <=30s motion storytelling, minus text-heavy/dry-audit/RCT/SFW penalties.
    """
    tam = it.get("tam", 70)
    dm = it.get("dm_shareability", 70)
    vis = it.get("visual_05s", 70)
    visual_cinema = it.get("visual_cinema", vis)
    g = x_genre(it)
    base = (
        0.45 * visual_cinema
        + 0.25 * it.get("ig_tam", tam)
        + 0.20 * dm
        + 0.10 * vis
    )
    adj = IG_GENRE_CINEMA_ADJ.get(g, 0.0) + _motion_story_bonus(it)
    if is_visual_discovery_story(it):
        adj += 4.0
    pen = (10.0 if it.get("text_heavy", 0) else 0.0) + (0.0 if it.get("sfw_clean", 1) else 8.0)
    if is_single_paper_audit(it):
        pen += 8.0
    if is_dry_statistical_audit(it):
        pen += 14.0
    return round(max(0.0, min(100.0, base + adj - pen)), 1)


def heuristic_tiktok_score(it):
    """Heuristic TikTok score: pure <=30s visual cinema (65%) + 0.5s hook clarity (35%)
    + genre cinema & motion storytelling, minus heavy text-heavy/dry-audit/RCT and strict SFW penalties.
    """
    vis = it.get("visual_05s", 70)
    visual_cinema = it.get("visual_cinema", vis)
    g = x_genre(it)
    base = 0.65 * visual_cinema + 0.35 * vis
    adj = TIKTOK_GENRE_CINEMA_ADJ.get(g, 0.0) + _motion_story_bonus(it)
    if is_visual_discovery_story(it):
        adj += 4.0
    pen = (16.0 if it.get("text_heavy", 0) else 0.0) + (0.0 if it.get("sfw_clean", 1) else 14.0)
    if is_single_paper_audit(it):
        pen += 10.0
    if is_dry_statistical_audit(it):
        pen += 16.0
    return round(max(0.0, min(100.0, base + adj - pen)), 1)


def _predict_video_ridge(it, mdl, heur_val):
    p = mdl["priors"]
    g = x_genre(it)
    feats = [
        float(p.get(g, p["pooled"])),
        float(it.get("visual_cinema", it.get("visual_05s", 70))),
        float(it.get("text_heavy", 0)),
        float(_motion_story_bonus(it)),
        float(heur_val),
    ]
    xs = [(feats[j] - mdl["mu"][j]) / (mdl["sd"][j] or 1.0) for j in range(len(feats))]
    pred = mdl["y_mean"] + sum(mdl["w"][j] * xs[j] for j in range(len(feats)))
    if is_visual_discovery_story(it):
        pred += 4.0
    if is_dry_statistical_audit(it):
        pred -= 14.0
    if is_single_paper_audit(it):
        pred -= 8.0
    if not it.get("sfw_clean", 1):
        pred -= 10.0
    return round(max(0.0, min(100.0, pred)), 1)


def partition_by_ready_floor(items, score_key="x_score", min_score=MIN_READY_SCORE):
    """Split ready items into (above_floor, below_floor) using the >= min_score quality floor."""
    above, below = [], []
    for it in items:
        val = float(it.get(score_key) or 0.0)
        if val >= float(min_score):
            above.append(it)
        else:
            below.append(it)
    return above, below


def compute_ig_reels_score(it, model=None):
    """IG Reels score backed by Zernio multi-action LOOCV Nested-EB Ridge model."""
    heur = heuristic_ig_reels_score(it)
    mdl = model if model is not None else IG_REELS_RIDGE_MODEL
    if mdl is None:
        return heur
    return _predict_video_ridge(it, mdl, heur)


def compute_tiktok_score(it, model=None):
    """TikTok score backed by Zernio multi-action LOOCV Nested-EB Ridge model."""
    heur = heuristic_tiktok_score(it)
    mdl = model if model is not None else TIKTOK_RIDGE_MODEL
    if mdl is None:
        return heur
    return _predict_video_ridge(it, mdl, heur)


def mmr_rerank(items, channel="x", streak_decay=MMR_STREAK_DECAY, window_decay=MMR_WINDOW_DECAY, window=MMR_WINDOW, recent_buckets=None):
    """Greedy Maximal Marginal Relevance (MMR) re-ranking with exponential topic-diversity decay.

    Applies `streak_decay**k_consec * window_decay**k_window` to items sharing the same
    topic bucket as consecutive trailing or recent selected items (including recently
    published root buckets when `recent_buckets` is passed, most-recent-first), naturally
    interleaving Astronomy/Space, Physics, AI Benchmarks, Earth, Sports, and Medical Audits.
    """
    score_key = {
        "x": "x_score",
        "reels": "ig_reels_score",
        "tiktok": "tiktok_score",
        "prestige": "prestige",
        "virality": "overall_virality",
    }[channel]
    remaining = list(items)
    remaining.sort(key=sort_key_for_channel(channel))
    selected = []
    selected_buckets = list(reversed(recent_buckets[:window])) if recent_buckets else []
    while remaining:
        best_idx = 0
        best_tuple = None
        for idx, it in enumerate(remaining):
            base = float(it.get(score_key, 0.0) or 0.0)
            bucket = mmr_topic_bucket(it)
            consec = 0
            for prev in reversed(selected_buckets):
                if prev == bucket:
                    consec += 1
                else:
                    break
            recent_cnt = sum(1 for prev in selected_buckets[-window:] if prev == bucket)
            eff = base * (streak_decay ** consec) * (window_decay ** recent_cnt)
            cand_tuple = (round(eff, 4), base, float(it.get("overall_virality", 0.0)), float(it.get("prestige", 50.0)), -idx)
            if best_tuple is None or cand_tuple > best_tuple:
                best_tuple = cand_tuple
                best_idx = idx
        chosen = remaining.pop(best_idx)
        if channel == "x":
            chosen["x_mmr_score"] = round(best_tuple[0], 1)
        selected.append(chosen)
        selected_buckets.append(mmr_topic_bucket(chosen))
    return selected


def compute_ig_tiktok_score(it):
    # Combined vertical-video score for legacy consumers (50% IG Reels + 50% TikTok)
    return round(0.50 * compute_ig_reels_score(it) + 0.50 * compute_tiktok_score(it), 1)


def compute_overall_virality(it):
    # Canonical TAM x DM-Shareability x 0.5s formula from outreach.md
    return round(
        0.45 * it.get("tam", 70)
        + 0.35 * it.get("dm_shareability", 70)
        + 0.20 * it.get("visual_05s", 70),
        1,
    )


def enrich_scores(data, recent_genres=None, trend_heat=None, recent_buckets=None):
    # Migrate the legacy formula without touching the other channel descriptions.
    if "scoring_formula" in data:
        new_x_desc = (
            "x_score = HeavyRanker_Ridge(eb_genre_prior, scope_signal, stakes_novelty, prestige, x_heuristic) "
            "+ trend_heat_boost(t_half=36h) - topic_diversity_penalty(last_5_roots); queue ordered by MMR diversity"
        )
        data["scoring_formula"] = data["scoring_formula"].replace(
            "x_score = 0.30*x_tam + 0.30*x_debate + 0.25*qt_magnet + 0.15*visual_05s",
            new_x_desc,
        ).replace(
            "x_heuristic = 0.30*x_tam + 0.30*x_debate + 0.25*qt_magnet + 0.15*visual_05s"
            "; x_score = round(0.75*x_prior + 0.25*x_heuristic, 1)",
            new_x_desc,
        ).replace(
            "x_score = Ridge(eb_genre_prior, scope_signal, stakes_novelty, prestige, x_heuristic) "
            "- topic_diversity_penalty(last_5_roots)",
            new_x_desc,
        )
    if recent_genres is None:
        roots = recent_published_roots()
        recent_genres = [r["genre"] for r in roots]
        if recent_buckets is None:
            recent_buckets = [r["bucket"] for r in roots]
    if trend_heat is None:
        trend_heat = load_trend_heat()
    data["recent_published_genres"] = list(recent_genres)
    if recent_buckets is not None:
        data["recent_published_buckets"] = list(recent_buckets)
    for it in data["items"]:
        auto_score_item(it)
        it["x_genre"] = x_genre(it)
        it["x_topic_bucket"] = mmr_topic_bucket(it)
        it["x_prior"] = X_PRIORS.get(it["x_genre"], X_PRIORS["pooled"])
        it["x_scope"] = compute_scope_signal(it)
        it["x_stakes"] = compute_stakes_novelty(it)
        it["x_trend_boost"] = trend_heat_boost(it, trend_heat=trend_heat)
        it["x_diversity_penalty"] = topic_diversity_penalty(it, recent_genres)
        it["x_heuristic"] = heuristic_x_score(it)
        it["x_score"] = compute_x_score(it, recent_genres=recent_genres, trend_heat=trend_heat)
        it["ig_reels_score"] = compute_ig_reels_score(it)
        it["tiktok_score"] = compute_tiktok_score(it)
        it["ig_tiktok_score"] = compute_ig_tiktok_score(it)
        it["overall_virality"] = compute_overall_virality(it)
        # Hard CI/lint enforcement: never allow ready_to_publish=YES or CARDS_READY if leaderboard_json fails sanity gate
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

        # Hard CI/lint enforcement (Poteto's hierarchy): Fatal conclusion reversals
        # (ERROR error.reviews standard, legacy Level-3) MUST notify corresponding
        # authors first (chance to explain/correct) before public launch.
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
    # Assign deterministic 1-indexed backlog_rank across all unpublished items (MMR-interleaved on X)
    unpublished = [it for it in data["items"] if str(it.get("status", "")).upper() != "PUBLISHED"]
    unpublished = mmr_rerank(unpublished, channel="x", recent_buckets=recent_buckets)
    for idx, it in enumerate(unpublished, 1):
        it["backlog_rank"] = idx
    for it in data["items"]:
        if str(it.get("status", "")).upper() == "PUBLISHED":
            it.pop("backlog_rank", None)
            it.pop("x_mmr_score", None)


def _is_ready_candidate(it):
    status = str(it.get("status", "")).upper()
    if status == "PUBLISHED" or status.startswith("BLOCKED") or status == "AWAITING_AUTHOR_REPLY" or "PRIVATE" in status:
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

    Returns a structured dict with `should_flip`, `top_challenger`, and a
    human-readable `suggestion` whenever a ready item outranks the scheduled slot.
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
    challengers = []
    for it in data["items"]:
        if it.get("id") == target_id or not _is_ready_candidate(it):
            continue
        if sort_key_for_channel("x")(it) < sched_key:
            challengers.append(
                {
                    "id": it["id"],
                    "title": it["title"],
                    "backlog_rank": it.get("backlog_rank"),
                    "x_score": it["x_score"],
                    "tam": it.get("tam"),
                    "overall_virality": it["overall_virality"],
                    "delta_x": round(it["x_score"] - sched["x_score"], 1),
                    "delta_tam": int((it.get("tam") or 0) - (sched.get("tam") or 0)),
                    "zenodo_doi": it.get("zenodo_doi"),
                }
            )

    challengers.sort(key=lambda c: (c["backlog_rank"] or 9999, -c["x_score"]))
    top = challengers[0] if challengers else None
    should_flip = top is not None
    suggestion = None
    if should_flip:
        suggestion = (
            f"PREEMPT_SUGGESTION: '{top['id']}' (Rank #{top['backlog_rank']}, X={top['x_score']}, TAM={top['tam']}) "
            f"outranks scheduled '{target_id}' (Rank #{sched.get('backlog_rank')}, X={sched['x_score']}, TAM={sched.get('tam')}, "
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


def save_backlog(data, channel="x", ready_only=False, sync_rstate=True, use_mmr=True):
    enrich_scores(data)
    data["updated_at"] = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    with open(BACKLOG_PATH, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")
    render_md(data, channel=channel, ready_only=ready_only, use_mmr=use_mmr)
    if sync_rstate:
        try:
            import rstate as _rs
            _rs.cmd_sync(None, Path(BACKLOG_PATH).parent)
        except Exception:
            pass


def sort_key_for_channel(channel):
    if channel == "x":
        return lambda it: (-it["x_score"], -it["overall_virality"], -it.get("prestige", 50))
    if channel == "reels":
        return lambda it: (-it["ig_reels_score"], -it["tiktok_score"], -it["overall_virality"])
    if channel == "tiktok":
        return lambda it: (-it["tiktok_score"], -it["ig_reels_score"], -it["overall_virality"])
    if channel == "prestige":
        return lambda it: (-it.get("prestige", 50), -it["x_score"], -it["overall_virality"])
    if channel == "virality":
        return lambda it: (-it["overall_virality"], -it["x_score"], -it["ig_reels_score"])
    raise ValueError(f"Unknown channel: {channel}")


def render_md(data, channel="x", ready_only=False, use_mmr=True, min_ready_score=MIN_READY_SCORE):
    items = [it for it in data["items"] if it.get("status") != "PUBLISHED"]
    total_unpublished = len(items)
    ready_count = sum(1 for it in items if it.get("ready_to_publish") == "YES")
    if ready_only:
        items = [it for it in items if it.get("ready_to_publish") == "YES"]
    if channel == "x" and use_mmr:
        items = mmr_rerank(items, channel="x", recent_buckets=data.get("recent_published_buckets"))
    else:
        items.sort(key=sort_key_for_channel(channel))

    below_floor = []
    if ready_only and min_ready_score is not None and min_ready_score > 0:
        score_key = {
            "x": "x_score",
            "reels": "ig_reels_score",
            "tiktok": "tiktok_score",
            "prestige": "prestige",
            "virality": "overall_virality",
        }[channel]
        items, below_floor = partition_by_ready_floor(items, score_key=score_key, min_score=min_ready_score)

    filter_note = f" | Filter: **`READY ONLY (>= {min_ready_score:.0f})`**" if ready_only else ""
    recent_note = ", ".join(data.get("recent_published_genres") or []) or "none"
    lines = [
        "# Master Running Publication Backlog (X vs IG Reels vs TikTok vs Virality vs Prestige)",
        "",
        f"Updated: `{data['updated_at']}` | Sorted by: **`{channel.upper()}`**{filter_note} | Total Unpublished: **{total_unpublished}** | Ready Now: **{ready_count}**",
        "",
        f"X priority (v3 HeavyRanker) uses a Nested Empirical-Bayes + Ridge model fitted on multi-action quality-adjusted reach "
        f"(`views + likes + bookmarks + retweets + replies + quotes`), live 36h half-life trend-heat boosts (`state/trend_heat.json`), "
        f"recency-weighted decay against the last 5 published roots (`{recent_note}`), and MMR exponential topic-diversity re-ranking. "
        f"IG Reels and TikTok use separate Zernio multi-action LOOCV Ridge models with visual-discovery vs dry-audit separation. "
        f"[See the backtest and limitations](BACKLOG_RANKER_BACKTEST.md).",
        "",
        "| Rank | X | IG Reels | TikTok | Viral | RG Fit | TAM | Prest | Ready | Genre | Best Window (ET) | Hub | Repo | Zenodo DOI | What's Missing | ID | Title |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|---|---|:---:|---|---|",
    ]
    def _row_md(rank_idx, it):
        window = f"{it.get('best_day', 'TBD')} {it.get('best_time_et', '')}".strip()
        return (
            f"| {rank_idx} | **{it['x_score']:.1f}** | **{it['ig_reels_score']:.1f}** | **{it['tiktok_score']:.1f}** | {it['overall_virality']:.1f} | "
            f"{it.get('reply_guy_fit', 70)} | {it.get('tam', 70)} | {it.get('prestige', 50)} | `{it.get('ready_to_publish', 'NO')}` | "
            f"{it.get('genre') or it.get('category') or it.get('x_genre', '')} | {window} | `{it.get('hub_repo', '')}` | `{it.get('repo', '')}` | `{it.get('zenodo_doi', '')}` | "
            f"{it.get('whats_missing', '')} | `{it['id']}` | {it['title']} |"
        )
    for i, it in enumerate(items, 1):
        lines.append(_row_md(i, it))

    if below_floor:
        lines += [
            "",
            f"## Ready Backlog Below Publish Floor (< {min_ready_score:.0f})",
            "",
            "| Rank | X | IG Reels | TikTok | Viral | RG Fit | TAM | Prest | Ready | Genre | Best Window (ET) | Hub | Repo | Zenodo DOI | What's Missing | ID | Title |",
            "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|---|---|:---:|---|---|",
        ]
        for i, it in enumerate(below_floor, 1):
            lines.append(_row_md(i, it))

    if data.get("empirical_backtest"):
        lines += [
            "",
            "## Selected historical snapshots",
            "",
            "These legacy examples predate the X recalibration. Their view counts have different capture dates.",
            "",
            "| Post | Channel | Reported result |",
            "|---|---|---|",
        ]
        for row in data["empirical_backtest"]:
            if not row["post"].startswith("Multi-Platform Backtest Summary"):
                result = row["actual"].replace("|", "&#124;")
                lines.append(f"| {row['post']} | {row['channel']} | {result} |")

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
    ap.add_argument("--ready-only", action="store_true", help="Show only items with ready_to_publish == YES")
    ap.add_argument("--no-mmr", action="store_true", help="Disable MMR topic-diversity interleaving on X output")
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

    save_backlog(data, channel=args.channel, ready_only=args.ready_only, use_mmr=not args.no_mmr)
    if args.check_preempt:
        print(json.dumps(check_preemption(data), indent=2))
        return
    with open(MD_OUT, encoding="utf-8") as fh:
        print(fh.read())


if __name__ == "__main__":
    main()
