#!/usr/bin/env python3
"""Executable 3-stage Open-Science Assembly Line CLI.

Stages:
  1. ideas   - Refreshes/reads ideas-loop + ideas_backlog.json + live engagement
               topic weights from the published ledger, ranking top 5 ideas to swarm.
  2. story   - Audits ready-to-launch studies from publish_backlog.json and the
               latest HUB_AND_DEX_AUDIT_*.md for Hub URL, Zenodo DOI, and
               Skydex/Earthdex/Pastdex PR status (--dex).
  3. publish - Checks rolling 24h reply velocity and >=3h root launch spacing,
               selects the next highest-ranked ready bundle, and builds a
               ready-to-execute gtm_launch_packet.py command (never auto-posts).

Local forensic screening uses the arsenal when available.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backlog_ranker as _br
from factory_arsenal import PAPER_FIELDS, screen_paper
from factory_seed_gate import check_factory_seed

REPO_ROOT = Path(os.environ.get("RSTACK_ROOT", Path(__file__).resolve().parent.parent))
STATE_DIR = Path(os.environ.get("RSTATE_DIR", REPO_ROOT / "state"))
ASSEMBLY_STATE_DIR = Path(
    os.environ.get("ASSEMBLY_LINE_STATE_DIR", Path.home() / ".local" / "state" / "assembly-line")
)
IDEAS_RUNNER_LATEST = Path.home() / ".local" / "state" / "ideas-runner" / "latest.json"
VELOCITY_PATH = Path.home() / ".local" / "share" / "x-engage" / "reply_velocity.json"
LEDGER_PATH = STATE_DIR / "rpinho_sci_published_ledger.json"
IDEAS_BACKLOG_PATH = STATE_DIR / "ideas_backlog.json"
PUBLISH_BACKLOG_PATH = STATE_DIR / "publish_backlog.json"
RSTATE_TOOL = REPO_ROOT / "tools" / "rstate.py"
GTM_TOOL = REPO_ROOT / "tools" / "gtm_launch_packet.py"

MAX_REPLIES_24H = 25
MIN_ROOT_SPACING_HOURS = 3.0
READY_STATUSES = {"READY", "READY_TO_LAUNCH", "READY_TO_PUBLISH", "CARDS_READY"}
EXCLUDED_IDEA_STATUSES = {"DONE", "PUBLISHED", "RETIRED", "ARCHIVED", "COMPLETED"}

PILLAR_KEYWORDS: dict[str, tuple[str, ...]] = {
    "ai-benchmarks": (
        "bench", "ai", "llm", "gpt", "claude", "gemini", "grok", "model",
        "elo", "sycophancy", "eval", "leaderboard", "agent",
    ),
    "open-science-audits": (
        "trial", "rct", "clinical", "paper", "journal", "cell", "pnas",
        "nature", "lancet", "audit", "forensic", "cancer", "alzheimer", "lean",
    ),
    "space-astronomy": (
        "gaia", "roman", "nasa", "star", "galaxy", "black hole", "exoplanet",
        "tess", "kbo", "dyson", "asteroid", "jwst", "sextuple", "pulsar", "space",
    ),
    "earth-ocean-history": (
        "quake", "radon", "ocean", "rogue wave", "seamount", "sinkhole",
        "methane", "weather", "ship", "wreck", "mortality", "dinosaur", "cipher",
        "historical", "earth", "buoy", "drifter", "homelessness",
    ),
    "math-records": (
        "ramsey", "erdos", "tao", "conjecture", "proof", "theorem", "langlands",
        "optimization", "math", "bound", "record",
    ),
}

EFFORT_BONUS = {"low": 1.5, "med": 0.0, "medium": 0.0, "high": -1.5}


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _iso_utc(ts: dt.datetime | None = None) -> str:
    t = ts or _utc_now()
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso(ts_str: str | None) -> dt.datetime | None:
    if not ts_str:
        return None
    s = str(ts_str).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(s)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc)
    except ValueError:
        return None


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _load_ledger_roots() -> list[dict[str, Any]]:
    data = _load_json(LEDGER_PATH, {})
    tweets = data.get("tweets", data if isinstance(data, list) else [])
    roots: list[dict[str, Any]] = []
    for t in tweets:
        if not isinstance(t, dict):
            continue
        if t.get("is_reply"):
            continue
        txt = str(t.get("text", "")).lstrip()
        if txt.startswith("@"):
            continue
        refs = t.get("referenced_tweets") or []
        if any(isinstance(r, dict) and r.get("type") == "replied_to" for r in refs):
            continue
        roots.append(t)
    roots.sort(key=lambda x: str(x.get("created_at", "")), reverse=True)
    return roots


def _tweet_engagement(t: dict[str, Any]) -> float:
    pm = t.get("public_metrics") if isinstance(t.get("public_metrics"), dict) else {}
    views = float(t.get("views") or t.get("impressions") or pm.get("impression_count") or 0)
    likes = float(t.get("likes") or pm.get("like_count") or 0)
    rts = float(t.get("retweets") or pm.get("retweet_count") or 0)
    bms = float(t.get("bookmarks") or pm.get("bookmark_count") or 0)
    replies = float(t.get("replies") or pm.get("reply_count") or 0)
    return math.log1p(views) + 2.0 * math.log1p(likes + 2.0 * bms + 2.0 * rts + replies)


def _classify_pillar(text: str) -> str:
    low = text.lower()
    best_pillar = "open-science-audits"
    best_hits = 0
    for pillar, kws in PILLAR_KEYWORDS.items():
        hits = sum(1 for k in kws if k in low)
        if hits > best_hits:
            best_hits = hits
            best_pillar = pillar
    return best_pillar


def _compute_topic_weights(roots: list[dict[str, Any]], ideas_runner: dict[str, Any]) -> dict[str, float]:
    buckets: dict[str, list[float]] = {p: [] for p in PILLAR_KEYWORDS}
    for idx, t in enumerate(roots[:80]):
        txt = str((t.get("note_tweet") or {}).get("text") or t.get("text") or "")
        pillar = _classify_pillar(txt)
        eng = _tweet_engagement(t)
        if eng > 0:
            recency = 1.0 if idx < 25 else 0.75
            buckets[pillar].append(eng * recency)

    means = {p: (sum(vals) / len(vals)) for p, vals in buckets.items() if vals}
    global_mean = (sum(means.values()) / len(means)) if means else 1.0

    # Incorporate ideas-runner lane throughput if available
    lane_map = {
        "math": "math-records",
        "planets": "space-astronomy",
        "open-source": "open-science-audits",
    }
    lane_bonus: dict[str, float] = {}
    for lane in ideas_runner.get("lanes", []):
        if not isinstance(lane, dict):
            continue
        p = lane_map.get(str(lane.get("lane", "")).lower())
        if p:
            closed = float(lane.get("closed_with_result") or 0)
            tested = float(lane.get("tested") or 0)
            if tested > 0 and closed > 0:
                lane_bonus[p] = min(0.08, 0.08 * (closed / tested))

    weights: dict[str, float] = {}
    for pillar in PILLAR_KEYWORDS:
        if pillar in means and global_mean > 0:
            ratio = means[pillar] / global_mean
            w = max(0.88, min(1.18, 0.85 + 0.15 * ratio))
        else:
            w = 1.0
        w = min(1.22, w + lane_bonus.get(pillar, 0.0))
        weights[pillar] = round(w, 3)
    return weights


def _refresh_ideas_loop(run_refresh: bool) -> tuple[dict[str, Any], str]:
    candidates = [
        REPO_ROOT / "harness" / "tools" / "ideas-loop",
        Path(shutil.which("ideas-loop")) if shutil.which("ideas-loop") else None,
    ]
    ideas_loop_bin = next((p for p in candidates if p and p.exists() and os.access(p, os.X_OK)), None)
    source = "cached_latest"
    if run_refresh and ideas_loop_bin is not None:
        try:
            proc = subprocess.run(
                [str(ideas_loop_bin), "--days", "7", "--json"],
                capture_output=True,
                text=True,
                timeout=25,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                parsed = json.loads(proc.stdout)
                IDEAS_RUNNER_LATEST.parent.mkdir(parents=True, exist_ok=True)
                IDEAS_RUNNER_LATEST.write_text(json.dumps(parsed) + "\n", encoding="utf-8")
                return parsed, "ideas-loop:live"
        except Exception:
            source = "cached_latest_fallback"
    return _load_json(IDEAS_RUNNER_LATEST, {"days": 7, "lanes": []}), source


def _seed_allowed(item: dict[str, Any]) -> bool:
    for key in ("seed", "seed_file", "seed_path", "source", "path", *PAPER_FIELDS):
        value = item.get(key)
        if not value:
            continue
        if key not in ("seed_file", "seed_path") and not str(value).strip().lower().endswith("_seed.md"):
            continue
        try:
            result = check_factory_seed(REPO_ROOT / str(value).strip())
        except (OSError, ValueError):
            return False
        if not result["ok"]:
            return False
    return True


def run_stage1_ideas(roots: list[dict[str, Any]], run_refresh: bool, *, screens=None) -> dict[str, Any]:
    ideas_runner, runner_source = _refresh_ideas_loop(run_refresh=run_refresh)
    topic_weights = _compute_topic_weights(roots, ideas_runner)
    backlog = _load_json(IDEAS_BACKLOG_PATH, {"items": []})
    items = backlog.get("items", []) if isinstance(backlog, dict) else []

    screens = {} if screens is None else screens
    ranked: list[dict[str, Any]] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        status = str(it.get("status", "UNSTARTED")).upper()
        if status in EXCLUDED_IDEA_STATUSES or not _seed_allowed(it):
            continue
        pillar = str(it.get("pillar") or _classify_pillar(f"{it.get('title', '')} {it.get('genre', '')}"))
        x_score = float(it.get("x_score") or 0.0)
        ig_score = float(it.get("ig_tiktok_score") or 0.0)
        tam = float(it.get("tam") or 0.0)
        effort = str(it.get("effort") or "Med").strip().lower()
        base_score = 0.50 * x_score + 0.30 * ig_score + 0.20 * tam + EFFORT_BONUS.get(effort, 0.0)
        weight = topic_weights.get(pillar, 1.0)
        weighted_score = round(base_score * weight, 2)
        ranked.append(
            {
                "id": it.get("id"),
                "title": it.get("title"),
                "pillar": pillar,
                "hub_repo": it.get("hub_repo"),
                "effort": it.get("effort", "Med"),
                "status": status,
                "base_score": round(base_score, 2),
                "topic_weight": weight,
                "weighted_score": weighted_score,
                "hook": it.get("hook", ""),
                "sleuth_arsenal": screen_paper(it, REPO_ROOT, screens),
            }
        )

    ranked.sort(key=lambda r: (r["weighted_score"], r["base_score"]), reverse=True)
    return {
        "ideas_runner_source": runner_source,
        "ideas_runner_lanes": len(ideas_runner.get("lanes", [])),
        "total_candidates": len(ranked),
        "topic_weights": topic_weights,
        "top5": ranked[:5],
    }


def _find_latest_audit_md() -> Path | None:
    audits = sorted(STATE_DIR.glob("HUB_AND_DEX_AUDIT_*.md"), reverse=True)
    return audits[0] if audits else None


def _infer_dex_target(item: dict[str, Any]) -> str:
    hub = str(item.get("hub_repo") or item.get("repo") or "").lower()
    cat = f"{item.get('genre', '')} {item.get('category', '')}".lower()
    if any(k in hub for k in ("/space", "/aliens", "/physics")) or any(
        k in cat for k in ("astronomy", "space", "exoplanet", "astro", "physics")
    ):
        return "skydex"
    if any(k in hub for k in ("/earth", "/ocean")) or any(
        k in cat for k in ("earth", "ocean", "geology", "climate", "weather")
    ):
        return "earthdex"
    if "/history" in hub or "cipher-bench" in hub or "history" in cat:
        return "pastdex"
    return "none"


def _check_dex_status_in_audit(item: dict[str, Any], dex_target: str, audit_text: str) -> str:
    if dex_target == "none":
        return "not_applicable"
    if not audit_text:
        return "audit_missing"
    low_audit = audit_text.lower()
    needles = [
        str(item.get("zenodo_doi") or "").lower(),
        str(item.get("repo") or "").lower(),
        str(item.get("id") or "").replace("-", " ").lower(),
    ]
    title_words = [w for w in re.findall(r"[a-z0-9]+", str(item.get("title") or "").lower()) if len(w) >= 5]
    if title_words:
        needles.append(" ".join(title_words[:2]))
    for needle in needles:
        if needle and needle not in ("pending", "pending_public_flip", "none") and needle in low_audit:
            if f"{dex_target}#" in low_audit and needle in low_audit:
                return "check_merged_or_followup"
            return f"unsubmitted_{dex_target}"
    return f"verify_{dex_target}_pr"


def run_stage2_story(persist_scores: bool = False, *, screens=None) -> tuple[dict[str, Any], dict[str, Any]]:
    backlog = _load_json(PUBLISH_BACKLOG_PATH, {"items": []})
    if isinstance(backlog, dict) and isinstance(backlog.get("items"), list):
        _br.enrich_scores(backlog)
        if persist_scores and PUBLISH_BACKLOG_PATH.exists():
            _br.save_backlog(backlog, channel="x", ready_only=False)
    items = backlog.get("items", []) if isinstance(backlog, dict) else []
    sched_slot = backlog.get("scheduled_slot") if isinstance(backlog, dict) else None
    sched_id = sched_slot.get("id") if isinstance(sched_slot, dict) else None
    audit_path = _find_latest_audit_md()
    audit_text = audit_path.read_text(encoding="utf-8", errors="ignore") if audit_path else ""

    # Filter the selection view only. Keep blocked records on disk for review.
    items = [it for it in items if isinstance(it, dict) and _seed_allowed(it)]
    backlog = dict(backlog, items=items) if isinstance(backlog, dict) else {"items": []}
    screens = {} if screens is None else screens
    ready_studies: list[dict[str, Any]] = []
    for it in items:
        status = str(it.get("status", "")).upper()
        if status not in READY_STATUSES and it.get("id") != sched_id:
            continue
        repo = str(it.get("repo") or it.get("hub_repo") or "").strip()
        hub_repo = str(it.get("hub_repo") or repo).strip()
        is_private = "private" in repo.lower() or "ricardo-bench" in hub_repo.lower()
        clean_repo = repo.split()[0] if repo else ""
        hub_url = f"https://github.com/{clean_repo}" if clean_repo and "/" in clean_repo else None
        doi = str(it.get("zenodo_doi") or "").strip()
        has_doi = doi.startswith("10.5281/zenodo.")
        dex_target = _infer_dex_target(it)
        dex_pr_status = _check_dex_status_in_audit(it, dex_target, audit_text)
        rtp = str(it.get("ready_to_publish") or "").upper() == "YES"
        bundle_complete = bool(hub_url and not is_private and has_doi and rtp)

        ready_studies.append(
            {
                "id": it.get("id"),
                "title": it.get("title"),
                "status": status,
                "ready_to_publish": rtp,
                "backlog_rank": it.get("backlog_rank"),
                "tam": it.get("tam"),
                "x_score": float(it.get("x_score") or 0.0),
                "overall_virality": float(it.get("overall_virality") or 0.0),
                "is_scheduled": it.get("id") == sched_id,
                "hub_repo": hub_repo or None,
                "hub_url": hub_url,
                "is_private_hold": is_private,
                "zenodo_doi": doi or None,
                "has_zenodo_doi": has_doi,
                "dex_target": dex_target,
                "dex_pr_status": dex_pr_status,
                "bundle_complete": bundle_complete,
                "sleuth_arsenal": screen_paper(it, REPO_ROOT, screens),
                "whats_missing": it.get("whats_missing", ""),
            }
        )

    ready_studies.sort(
        key=lambda r: (
            1 if r["bundle_complete"] else 0,
            r["x_score"],
            r["overall_virality"],
        ),
        reverse=True,
    )
    complete_count = sum(1 for r in ready_studies if r["bundle_complete"])
    dex_gaps = [r["id"] for r in ready_studies if r["dex_pr_status"].startswith("unsubmitted_")]

    return {
        "audit_file": audit_path.name if audit_path else None,
        "ready_count": len(ready_studies),
        "complete_bundle_count": complete_count,
        "dex_unsubmitted_ready": dex_gaps,
        "ready_studies": ready_studies,
    }, backlog


def _extract_keywords(study: dict[str, Any]) -> str:
    raw = f"{study.get('id', '')} {study.get('title', '')}"
    stop = {"2026", "bench", "audit", "with", "from", "that", "this", "into", "over", "real", "full"}
    words: list[str] = []
    for tok in re.findall(r"[a-zA-Z]{4,}", raw.lower()):
        if tok not in stop and tok not in words:
            words.append(tok)
        if len(words) >= 4:
            break
    return ",".join(words or ["science", "audit"])


def run_stage3_publish(
    roots: list[dict[str, Any]],
    story_stage: dict[str, Any],
    backlog: dict[str, Any],
    approved_flag: bool = False,
    scheduled_id: str | None = None,
) -> dict[str, Any]:
    now_ts = time.time()
    now_dt = _utc_now()

    vel = _load_json(VELOCITY_PATH, {})
    raw_stamps = vel.get("external_reply_timestamps", []) if isinstance(vel, dict) else []
    recent_24h = sorted(float(x) for x in raw_stamps if now_ts - float(x) < 86400.0)
    used_24h = len(recent_24h)
    remaining_24h = max(0, MAX_REPLIES_24H - used_24h)
    last_reply_ts = recent_24h[-1] if recent_24h else None
    min_since_last_reply = round((now_ts - last_reply_ts) / 60.0, 1) if last_reply_ts else None

    last_root = roots[0] if roots else None
    last_root_dt = _parse_iso(last_root.get("created_at")) if last_root else None
    hours_since_last_root = (
        round((now_dt - last_root_dt).total_seconds() / 3600.0, 2) if last_root_dt else None
    )
    spacing_ok = True if hours_since_last_root is None else (hours_since_last_root >= MIN_ROOT_SPACING_HOURS)
    next_window_utc = (
        _iso_utc(now_dt)
        if spacing_ok or last_root_dt is None
        else _iso_utc(last_root_dt + dt.timedelta(hours=MIN_ROOT_SPACING_HOURS))
    )

    ready_studies = story_stage.get("ready_studies", [])
    next_bundle = next((s for s in ready_studies if s.get("bundle_complete")), None)
    if next_bundle is None and ready_studies:
        next_bundle = ready_studies[0]

    gtm_cmd = None
    if next_bundle:
        cmd_parts = [
            "python3",
            str(GTM_TOOL),
            "--topic",
            str(next_bundle["title"]),
            "--keywords",
            _extract_keywords(next_bundle),
            "--backlog-id",
            str(next_bundle["id"]),
            "--dex",
            str(next_bundle.get("dex_target") or "none"),
            "--reply-slots",
            str(min(4, remaining_24h)),
        ]
        if approved_flag:
            cmd_parts.extend(["--execute", "--approved"])
        gtm_cmd = " ".join(shlex.quote(p) for p in cmd_parts)

    preemption = _br.check_preemption(backlog, scheduled_id=scheduled_id) if isinstance(backlog, dict) else {"should_flip": False}

    return {
        "auto_post": False,
        "approved_mode": approved_flag,
        "preemption": preemption,
        "reply_velocity": {
            "used_24h": used_24h,
            "remaining_24h": remaining_24h,
            "cap_24h": MAX_REPLIES_24H,
            "minutes_since_last_reply": min_since_last_reply,
        },
        "root_spacing": {
            "min_hours": MIN_ROOT_SPACING_HOURS,
            "last_root_id": last_root.get("id") if last_root else None,
            "last_root_at": last_root.get("created_at") if last_root else None,
            "hours_since_last_root": hours_since_last_root,
            "spacing_ok": spacing_ok,
            "next_window_utc": next_window_utc,
        },
        "next_bundle": (
            {
                "id": next_bundle["id"],
                "title": next_bundle["title"],
                "x_score": next_bundle["x_score"],
                "overall_virality": next_bundle["overall_virality"],
                "hub_url": next_bundle["hub_url"],
                "zenodo_doi": next_bundle["zenodo_doi"],
                "dex_target": next_bundle["dex_target"],
                "bundle_complete": next_bundle["bundle_complete"],
            }
            if next_bundle
            else None
        ),
        "gtm_command": gtm_cmd,
    }


def _fingerprint(manifest: dict[str, Any]) -> dict[str, Any]:
    return {
        "top5_ideas": [x.get("id") for x in manifest.get("stage1_ideas", {}).get("top5", [])],
        "ready_count": manifest.get("stage2_story", {}).get("ready_count", 0),
        "complete_bundle_count": manifest.get("stage2_story", {}).get("complete_bundle_count", 0),
        "next_bundle_id": (manifest.get("stage3_publish", {}).get("next_bundle") or {}).get("id"),
    }


def _write_atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _log_heartbeat_if_changed(prev_manifest: dict[str, Any], new_manifest: dict[str, Any]) -> bool:
    if _fingerprint(prev_manifest) == _fingerprint(new_manifest):
        return False
    if not RSTATE_TOOL.exists():
        return False
    top1 = (new_manifest["stage1_ideas"]["top5"] or [{}])[0].get("id", "none")
    ready_n = new_manifest["stage2_story"]["ready_count"]
    complete_n = new_manifest["stage2_story"]["complete_bundle_count"]
    nxt = (new_manifest["stage3_publish"].get("next_bundle") or {}).get("id", "none")
    spacing = "OK" if new_manifest["stage3_publish"]["root_spacing"]["spacing_ok"] else "WAIT"
    rem = new_manifest["stage3_publish"]["reply_velocity"]["remaining_24h"]
    preempt = new_manifest["stage3_publish"].get("preemption") or {}
    preempt_tag = f" | PREEMPT={preempt['top_challenger']['id']}" if preempt.get("should_flip") and preempt.get("top_challenger") else ""
    msg = (
        f"assembly-line: top_idea={top1} | ready={ready_n} (complete={complete_n}) | "
        f"next_publish={nxt} | root_spacing={spacing} | reply_quota={rem}/{MAX_REPLIES_24H}{preempt_tag}"
    )
    proc = subprocess.run(
        ["python3", str(RSTATE_TOOL), "--dir", str(STATE_DIR), "log", msg],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    return proc.returncode == 0


def _print_summary(manifest: dict[str, Any]) -> None:
    s1 = manifest["stage1_ideas"]
    s2 = manifest["stage2_story"]
    s3 = manifest["stage3_publish"]
    print(f"Open-Science Assembly Line ({manifest['generated_at']})")
    print(
        f"  Stage 1 [ideas]: {s1['total_candidates']} candidates "
        f"(runner={s1['ideas_runner_source']}) | top5="
        + ", ".join(f"{x['id']}({x['weighted_score']})" for x in s1["top5"])
    )
    for idea in s1["top5"]:
        if "decision_prescreen" in idea:
            print(f"    {idea['id']} prescreen: {json.dumps(idea['decision_prescreen'])}")
    print(
        f"  Stage 2 [story]: {s2['ready_count']} ready ({s2['complete_bundle_count']} complete bundles) "
        f"| dex_gaps={len(s2['dex_unsubmitted_ready'])} | audit={s2['audit_file']}"
    )
    nxt = s3.get("next_bundle") or {}
    rs = s3["root_spacing"]
    rv = s3["reply_velocity"]
    print(
        f"  Stage 3 [publish]: next={nxt.get('id', 'none')} (x={nxt.get('x_score', 0)}, "
        f"doi={nxt.get('zenodo_doi', 'none')}, dex={nxt.get('dex_target', 'none')})"
    )
    print(
        f"  Guards: root_spacing={'OK' if rs['spacing_ok'] else 'WAIT'} "
        f"({rs['hours_since_last_root']}h/{rs['min_hours']}h) | "
        f"reply_24h={rv['used_24h']}/{rv['cap_24h']} (rem={rv['remaining_24h']})"
    )
    preempt = s3.get("preemption") or {}
    if preempt.get("should_flip") and preempt.get("suggestion"):
        print(f"  [!] {preempt['suggestion']}")
    elif preempt.get("scheduled_id"):
        print(
            f"  Scheduled Slot: {preempt['scheduled_id']} (Rank #{preempt.get('scheduled_rank')}, "
            f"X={preempt.get('scheduled_x_score')}, TAM={preempt.get('scheduled_tam')}) - holds #1 among ready challengers."
        )
    if s3.get("gtm_command"):
        print(f"  Next GTM (dry-run): {s3['gtm_command']}")


def main() -> int:
    ap = argparse.ArgumentParser(description="3-Stage Open-Science Assembly Line CLI")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--run", action="store_true", help="Run all 3 stages, persist latest.json, log on change")
    mode.add_argument("--status", action="store_true", help="Show live status (read-only, no state mutation)")
    ap.add_argument("--json", action="store_true", help="Emit full JSON manifest to stdout")
    ap.add_argument("--use-decision-prescreen", action="store_true",
                    help="Send the top five idea titles and hooks for optional audit prioritization")
    ap.add_argument(
        "--approved",
        action="store_true",
        help="Include --execute --approved in rendered GTM command string (still never auto-posts)",
    )
    ap.add_argument(
        "--scheduled-id",
        default=None,
        help="Override currently scheduled backlog ID for preemption check",
    )
    ap.add_argument(
        "--register-result",
        default=None,
        help="Path to JSON file (object or list) to auto-score TAM, rank in backlog, and check preemption",
    )
    args = ap.parse_args()

    do_run = args.run or not args.status
    if args.status and not args.run:
        do_run = False

    screens = {}
    if args.register_result:
        bl = _br.load_backlog()
        raw = json.loads(Path(args.register_result).read_text(encoding="utf-8"))
        batch = raw if isinstance(raw, list) else [raw]
        existing = {it["id"]: it for it in bl["items"] if "id" in it}
        candidates = [{**existing.get(entry.get("id"), {}), **entry} for entry in batch]
        if not all(_seed_allowed(entry) for entry in candidates):
            sys.stderr.write("Seed rejected. Check the source with factory_seed_gate.py seed.\n")
            return 46
        for entry, candidate in zip(batch, candidates):
            entry["sleuth_arsenal"] = screen_paper(candidate, REPO_ROOT, screens)
            _br.register_or_update_item(bl, entry, scheduled_id=args.scheduled_id)
        _br.save_backlog(bl, channel="x", ready_only=False)

    roots = _load_ledger_roots()
    stage1 = run_stage1_ideas(roots, run_refresh=do_run, screens=screens)
    if args.use_decision_prescreen:
        if __package__:
            from .factory_decision_prescreen import prescreen_candidate
        else:
            from factory_decision_prescreen import prescreen_candidate

        for idea in stage1["top5"]:
            idea["decision_prescreen"] = prescreen_candidate(idea["title"], idea["hook"])
    stage2, backlog = run_stage2_story(persist_scores=do_run, screens=screens)
    stage3 = run_stage3_publish(
        roots,
        stage2,
        backlog,
        approved_flag=args.approved,
        scheduled_id=args.scheduled_id,
    )

    manifest: dict[str, Any] = {
        "schema_version": 1,
        "generated_at": _iso_utc(),
        "mode": "run" if do_run else "status",
        "stage1_ideas": stage1,
        "stage2_story": stage2,
        "stage3_publish": stage3,
    }

    latest_path = ASSEMBLY_STATE_DIR / "latest.json"
    if do_run:
        prev = _load_json(latest_path, {})
        logged = _log_heartbeat_if_changed(prev, manifest)
        manifest["heartbeat_logged"] = logged
        _write_atomic_json(latest_path, manifest)
        if RSTATE_TOOL.exists():
            subprocess.run(
                ["python3", str(RSTATE_TOOL), "--dir", str(STATE_DIR), "sync"],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )

    if args.json:
        print(json.dumps(manifest, indent=2))
    else:
        _print_summary(manifest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
