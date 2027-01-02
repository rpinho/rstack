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
MD_OUT = str(STATE / "PUBLISH_BACKLOG.md")
READY_STATUSES = {"READY", "READY_TO_LAUNCH", "READY_TO_PUBLISH", "CARDS_READY", "SCHEDULED"}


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
    ).lower()

    def _has_any(tokens):
        return any(re.search(rf"(?<![a-z0-9]){re.escape(tok)}(?![a-z0-9])", hay) for tok in tokens)

    # Baseline priors by topic family (word-boundary matched to avoid 'rct' in 'antarctic' or 'ai' in 'gaia')
    if _has_any(("cancer", "alzheimer", "diabetes", "glp-1", "ozempic", "mounjaro", "heart", "stroke", "depression", "clinical", "trial", "trials", "rct", "rcts", "medical")):
        base = dict(tam=88, dm=82, vis=78, x_tam=86, x_debate=86, ig_tam=84, qt=84, cinema=72, prestige=84, text_heavy=1, rg=86)
    elif _has_any(("fraud", "error", "errors", "pubpeer", "retract", "retraction", "journal", "audit", "10,581", "paper", "papers")):
        base = dict(tam=84, dm=78, vis=76, x_tam=85, x_debate=86, ig_tam=74, qt=84, cinema=68, prestige=82, text_heavy=1, rg=86)
    elif _has_any(("bench", "benchmark", "benchmarks", "llm", "llms", "ai", "gpt", "claude", "gemini", "leaderboard", "sycophancy")):
        base = dict(tam=82, dm=76, vis=80, x_tam=86, x_debate=85, ig_tam=70, qt=84, cinema=70, prestige=80, text_heavy=1, rg=88)
    elif _has_any(("roman", "jwst", "nasa", "lens", "lenses", "galaxy", "black hole", "star", "stars", "pulsar", "exoplanet", "space", "gaia", "tno", "tnos", "astronomy")):
        base = dict(tam=78, dm=74, vis=86, x_tam=78, x_debate=74, ig_tam=82, qt=76, cinema=86, prestige=82, text_heavy=0, rg=78)
    elif _has_any(("quake", "earthquake", "ocean", "rogue wave", "dinosaur", "volcano", "eruption", "eruptions", "kilauea", "seamount", "methane", "climate", "history", "eclipse", "cipher", "epigraphy", "lidar", "calipso", "earth", "emit")):
        base = dict(tam=76, dm=74, vis=82, x_tam=74, x_debate=72, ig_tam=80, qt=72, cinema=82, prestige=78, text_heavy=0, rg=72)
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


# X calibration from original roots. Refit with tools/backtest_backlog_ranker.py.
# Scores are priority indices, not probabilities or expected view counts.
X_PRIORS = {
    "ai_audit": 40, "ai_benchmark": 50, "earth": 40, "formal": 40,
    "holiday": 40, "medical": 50, "other": 30, "pooled": 40,
    "science": 50, "space": 50, "sports": 50,
}


def x_genre(item):
    """Use subject matter before generic words such as audit, AI or benchmark."""
    topic = " ".join(str(item.get(k) or "") for k in ("domain", "genre", "category", "title"))
    topic = topic.lower().replace("_", " ")

    def matches(pattern):
        return re.search(r"\b(?:" + pattern + r")\b", topic) is not None

    if matches(r"santa|norad"):
        return "holiday"
    if matches(r"space[- ]weather"):
        return "space"
    if matches(r"history-ciphers|history-epidemiology"):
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
    if matches(r"ai coaches|benchmark-fitness|physics soccer arena|model olympics"):
        return "ai_benchmark"
    if matches(r"goat|sports?|soccer|nfl|nba|mlb|nhl|tennis|cricket|boxing|football|basketball"):
        # Model Olympics compares AI agents, not historical athletes.
        if not matches(r"olympic\w*"):
            return "sports"
    if matches(r"homelessness|deepfake|science papers|science a fraud|research labs"):
        return "science"
    if matches(r"medical|medicine|biomedical|clinical|trials?|rcts?|disease\w*|oncology|"
               r"cancer|diabetes|alzheimer\w*|glp-1|ozempic|pharma|fda|allergy|cardiology"):
        return "medical"
    if matches(r"lean|lean4|formal verification|proofs?|erd[oő]s|math records|tao"):
        return "formal"
    if matches(r"space|astronomy|gaia|tess|nasa|telescope\w*|stars?|planet\w*|galax\w*|"
               r"asteroids?|alien\w*|seti|black hole|dyson|supergiants?|three-body|stellar"):
        return "space"
    if matches(r"claude conjectures?|ai audits?|x algorithm|metascience"):
        return "ai_audit"
    if matches(r"bench(?:marks?)?|ai models?|ais|llms?|sycophancy|gpt|gemini|chatgpt|ai coaches"):
        return "ai_benchmark"
    if matches(r"papers?|audits?|audited|journals?|open science|nature|elife|plos|peer review"):
        return "science"
    return "other"


def compute_x_score(it, priors=None):
    """Keep one quarter of the editorial score to differentiate similar posts."""
    if priors is None:
        priors = X_PRIORS
    prior = priors.get(x_genre(it), priors["pooled"])
    return round(0.75 * prior + 0.25 * heuristic_x_score(it), 1)


def compute_ig_reels_score(it):
    # IG Reels rewards <=30s visual-phenomenon cinema (45%) + universal human TAM (30%)
    # + partner/friend DM shareability (25%), minus text-heavy (-10) and non-SFW caption (-6) penalties.
    tam = it.get("tam", 70)
    dm = it.get("dm_shareability", 70)
    vis = it.get("visual_05s", 70)
    visual_cinema = it.get("visual_cinema", vis)
    base = (
        0.45 * visual_cinema
        + 0.30 * it.get("ig_tam", tam)
        + 0.25 * dm
    )
    pen = (10.0 if it.get("text_heavy", 0) else 0.0) + (0.0 if it.get("sfw_clean", 1) else 6.0)
    return round(max(0.0, min(100.0, base - pen)), 1)


def compute_tiktok_score(it):
    # TikTok rewards pure <=30s visual-phenomenon cinema (65%) + 0.5s scroll-stop (35%),
    # minus strong text-heavy benchmark/audit (-16) and strict SFW (-14) penalties.
    vis = it.get("visual_05s", 70)
    visual_cinema = it.get("visual_cinema", vis)
    base = 0.65 * visual_cinema + 0.35 * vis
    pen = (16.0 if it.get("text_heavy", 0) else 0.0) + (0.0 if it.get("sfw_clean", 1) else 14.0)
    return round(max(0.0, min(100.0, base - pen)), 1)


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


def enrich_scores(data):
    # Migrate the legacy formula without touching the other channel descriptions.
    if "scoring_formula" in data:
        data["scoring_formula"] = data["scoring_formula"].replace(
            "x_score = 0.30*x_tam + 0.30*x_debate + 0.25*qt_magnet + 0.15*visual_05s",
            "x_heuristic = 0.30*x_tam + 0.30*x_debate + 0.25*qt_magnet + 0.15*visual_05s"
            "; x_score = round(0.75*x_prior + 0.25*x_heuristic, 1)",
        )
    for it in data["items"]:
        auto_score_item(it)
        it["x_genre"] = x_genre(it)
        it["x_prior"] = X_PRIORS.get(it["x_genre"], X_PRIORS["pooled"])
        it["x_heuristic"] = heuristic_x_score(it)
        it["x_score"] = compute_x_score(it)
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
    # Assign deterministic 1-indexed backlog_rank across all unpublished items
    unpublished = [it for it in data["items"] if str(it.get("status", "")).upper() != "PUBLISHED"]
    unpublished.sort(key=sort_key_for_channel("x"))
    for idx, it in enumerate(unpublished, 1):
        it["backlog_rank"] = idx
    for it in data["items"]:
        if str(it.get("status", "")).upper() == "PUBLISHED":
            it.pop("backlog_rank", None)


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


def render_md(data, channel="x", ready_only=False):
    items = [it for it in data["items"] if it.get("status") != "PUBLISHED"]
    total_unpublished = len(items)
    ready_count = sum(1 for it in items if it.get("ready_to_publish") == "YES")
    if ready_only:
        items = [it for it in items if it.get("ready_to_publish") == "YES"]
    items.sort(key=sort_key_for_channel(channel))

    filter_note = " | Filter: **`READY ONLY`**" if ready_only else ""
    lines = [
        "# Master Running Publication Backlog (X vs IG Reels vs TikTok vs Virality vs Prestige)",
        "",
        f"Updated: `{data['updated_at']}` | Sorted by: **`{channel.upper()}`**{filter_note} | Total Unpublished: **{total_unpublished}** | Ready Now: **{ready_count}**",
        "",
        "X priority weights the historical genre tier at 75% and the original score at 25%. "
        "Scores are for ranking. [See the backtest and limitations](BACKLOG_RANKER_BACKTEST.md).",
        "",
        "| Rank | X | IG Reels | TikTok | Viral | RG Fit | TAM | Prest | Ready | Genre | Best Window (ET) | Hub | Repo | Zenodo DOI | What's Missing | ID | Title |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|---|---|:---:|---|---|",
    ]
    for i, it in enumerate(items, 1):
        window = f"{it.get('best_day', 'TBD')} {it.get('best_time_et', '')}".strip()
        lines.append(
            f"| {i} | **{it['x_score']:.1f}** | **{it['ig_reels_score']:.1f}** | **{it['tiktok_score']:.1f}** | {it['overall_virality']:.1f} | "
            f"{it.get('reply_guy_fit', 70)} | {it.get('tam', 70)} | {it.get('prestige', 50)} | `{it.get('ready_to_publish', 'NO')}` | "
            f"{it.get('genre') or it.get('category') or it.get('x_genre', '')} | {window} | `{it.get('hub_repo', '')}` | `{it.get('repo', '')}` | `{it.get('zenodo_doi', '')}` | "
            f"{it.get('whats_missing', '')} | `{it['id']}` | {it['title']} |"
        )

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
