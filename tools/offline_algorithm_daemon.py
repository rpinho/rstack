#!/usr/bin/env python3
"""Live 1-hour Offline Algorithm daemon (0-LLM deterministic refresh + parsimonious dual-track queue).

Runs hourly via launchd (com.ricardo.offline-algorithm) with zero paid X API calls:
  1. Polls api.vxtwitter.com (10s timeout, polite pacing) for the most recent 25 root tweets
     in state/rpinho_sci_published_ledger.json to refresh likes/replies/retweets and compute
     live reply velocity since the previous snapshot.
  2. Optionally refreshes clean IG Reels (/reel/ only, Stories quarantined) & TikTok metrics
     from Zernio if local credentials exist (graceful fallback to cached JSON).
  3. Builds the parsimonious Dual-Track Queue (zero Ridge, zero floor starvation):
     - X: 3/4 Exploit (0.5*generic_scope + 0.5*generic_stakes, genre != last_root, prestige tie-break)
       + 1/4 Explore (least-represented genre in last 20 roots, logging selection_prob).
     - IG Reels & TikTok: Shared least-recently-posted-genre rotation (visual_cinema tie-break).
  4. Preserves the Top-3 Auto-Packaging invariant into state/publish_packet_queue.json.
  5. Logs pre-publish forecasts (pre_publish_score, slot_type, selection_prob, candidate_count)
     in state/offline_algorithm_snapshot.json and runs tools/rstate.py sync.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
import time
import urllib.error
import urllib.request

TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import backlog_ranker as ranker
import trend_heat_updater as thu

try:
    import backtest_backlog_ranker as backtest
except Exception:
    backtest = None

try:
    import rstate
except Exception:
    rstate = None

try:
    import reply_ranker
except Exception:
    reply_ranker = None


def _default_bookmarks_dir() -> Path | None:
    env_dir = os.environ.get("RSTACK_BOOKMARKS_DIR")
    if env_dir:
        return Path(env_dir).expanduser()
    cfg_path = Path.home() / ".config" / "rstack" / "x_bookmark_sync.json"
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            bdir = cfg.get("bookmarks_dir")
            if bdir:
                return Path(str(bdir)).expanduser()
        except (OSError, ValueError):
            pass
    return None


DEFAULT_STATE_DIR = REPO_ROOT / "state"
DEFAULT_SNAPSHOT_NAME = "offline_algorithm_snapshot.json"
DEFAULT_PACKET_QUEUE_NAME = "publish_packet_queue.json"
DEFAULT_REPLY_QUEUE_NAME = "reply_guy_queue.json"
DEFAULT_BOOKMARKS_DIR = _default_bookmarks_dir()
TOP_K_READINESS_INVARIANT = 3
VXTWITTER_TIMEOUT_S = 10.0
DEFAULT_MAX_ROOTS = 25
DEFAULT_DELAY_S = 0.25
BOOKMARK_HALF_LIFE_H = 36.0
BOOKMARK_MAX_AGE_H = 168.0
USER_AGENT = "rstack-offline-algorithm/2.0"


def _atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as tmp:
        json.dump(payload, tmp, indent=2, ensure_ascii=False, allow_nan=False)
        tmp.write("\n")
        tmp_name = tmp.name
    Path(tmp_name).replace(path)


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def fetch_vxtwitter_status(account: str, tweet_id: str, timeout: float = VXTWITTER_TIMEOUT_S) -> dict | None:
    """Fetch live tweet metrics via $0 api.vxtwitter.com endpoint. Returns None on error."""
    handle = account.lstrip("@").strip() or "rpinho_sci"
    url = f"https://api.vxtwitter.com/{handle}/status/{tweet_id}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if getattr(resp, "status", 200) != 200:
                return None
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            if not isinstance(data, dict):
                return None
            return {
                "likes": int(data.get("likes") or 0),
                "replies": int(data.get("replies") or 0),
                "retweets": int(data.get("retweets") or 0),
                "views": int(data["views"]) if isinstance(data.get("views"), int) else None,
            }
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, TypeError):
        return None


def _extract_existing_metrics(ledger: dict) -> dict[str, dict]:
    """Index existing public metrics by tweet ID across ledger tweets[] and posts[]."""
    out: dict[str, dict] = {}
    for row in ledger.get("tweets", []):
        tid = str(row.get("id") or "")
        if not tid:
            continue
        pm = row.get("public_metrics") if isinstance(row.get("public_metrics"), dict) else {}
        out[tid] = {
            "likes": int(pm.get("like_count") or row.get("likes") or 0),
            "replies": int(pm.get("reply_count") or row.get("replies") or 0),
            "retweets": int(pm.get("retweet_count") or row.get("retweets") or 0),
            "views": int(pm.get("impression_count") or row.get("views") or 0),
        }
    for row in ledger.get("posts", []):
        tid = str(row.get("tweet_id") or row.get("id") or "")
        if not tid or tid in out:
            continue
        pm = row.get("public_metrics") if isinstance(row.get("public_metrics"), dict) else {}
        out[tid] = {
            "likes": int(pm.get("like_count") or row.get("likes") or 0),
            "replies": int(pm.get("reply_count") or row.get("replies") or 0),
            "retweets": int(pm.get("retweet_count") or row.get("retweets") or 0),
            "views": int(pm.get("impression_count") or row.get("views") or 0),
        }
    return out


def _update_ledger_metrics(ledger: dict, updates: dict[str, dict], refreshed_at_iso: str) -> int:
    """Apply refreshed metrics in-place to matching tweet/post entries in the ledger."""
    touched = 0
    for key in ("tweets", "posts"):
        for row in ledger.get(key, []):
            tid = str(row.get("id") or row.get("tweet_id") or "")
            if tid not in updates:
                continue
            m = updates[tid]
            pm = row.get("public_metrics")
            if not isinstance(pm, dict):
                pm = {}
                row["public_metrics"] = pm
            pm["like_count"] = max(int(pm.get("like_count") or 0), int(m["likes"]))
            pm["reply_count"] = max(int(pm.get("reply_count") or 0), int(m["replies"]))
            pm["retweet_count"] = max(int(pm.get("retweet_count") or 0), int(m["retweets"]))
            if m.get("views") is not None:
                pm["impression_count"] = max(int(pm.get("impression_count") or 0), int(m["views"]))
            row["vxtwitter_refreshed_at_utc"] = refreshed_at_iso
            touched += 1
    return touched


def compute_engagement_deltas(
    current_metrics: dict[str, dict],
    previous_tracked: dict[str, dict],
    now: datetime,
    prev_snapshot_ts: datetime | None,
) -> tuple[dict[str, dict], dict]:
    """Compute per-root deltas and reply velocity since the previous snapshot."""
    elapsed_h = None
    if prev_snapshot_ts is not None:
        dt_s = (now - prev_snapshot_ts).total_seconds()
        if dt_s > 60.0:
            elapsed_h = dt_s / 3600.0

    deltas: dict[str, dict] = {}
    total_new_replies = 0
    total_new_likes = 0
    total_new_retweets = 0
    by_genre: dict[str, dict] = {}
    surging: list[dict] = []

    for tid, cur in current_metrics.items():
        prev = previous_tracked.get(tid)
        if prev is None:
            d_rep = 0
            d_lik = 0
            d_rt = 0
        else:
            d_rep = max(0, int(cur["replies"]) - int(prev.get("replies") or 0))
            d_lik = max(0, int(cur["likes"]) - int(prev.get("likes") or 0))
            d_rt = max(0, int(cur["retweets"]) - int(prev.get("retweets") or 0))
        vel = round(d_rep / elapsed_h, 3) if elapsed_h else 0.0
        deltas[tid] = {
            "delta_replies": d_rep,
            "delta_likes": d_lik,
            "delta_retweets": d_rt,
            "replies_per_hour": vel,
        }
        total_new_replies += d_rep
        total_new_likes += d_lik
        total_new_retweets += d_rt
        genre = cur.get("genre") or "other"
        g_row = by_genre.setdefault(genre, {"delta_replies": 0, "delta_likes": 0, "roots": 0})
        g_row["delta_replies"] += d_rep
        g_row["delta_likes"] += d_lik
        g_row["roots"] += 1
        if d_rep > 0 or d_lik >= 5:
            surging.append(
                {
                    "id": tid,
                    "genre": genre,
                    "delta_replies": d_rep,
                    "delta_likes": d_lik,
                    "replies_per_hour": vel,
                    "replies": cur["replies"],
                    "likes": cur["likes"],
                }
            )

    surging.sort(key=lambda r: (-r["delta_replies"], -r["delta_likes"], r["id"]))
    summary = {
        "elapsed_hours_since_prev": round(elapsed_h, 3) if elapsed_h is not None else None,
        "total_new_replies": total_new_replies,
        "total_new_likes": total_new_likes,
        "total_new_retweets": total_new_retweets,
        "surging_roots": surging[:5],
        "by_genre": by_genre,
    }
    return deltas, summary


def scan_fresh_bookmarks_heat(
    bookmarks_dir: Path | None,
    now: datetime,
    half_life_hours: float = BOOKMARK_HALF_LIFE_H,
    max_age_hours: float = BOOKMARK_MAX_AGE_H,
) -> tuple[dict[str, float], int, int]:
    """Scan recent x-ingest bookmark JSON files for telemetry (not applied as a ranking boost)."""
    scores = dict.fromkeys(thu.GENRES, 0.0)
    if not bookmarks_dir or not bookmarks_dir.exists():
        return scores, 0, 0

    cutoff_epoch = now.timestamp() - max_age_hours * 3600.0
    seen_ids: set[str] = set()
    scanned = 0
    active = 0

    files = sorted(bookmarks_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in files:
        try:
            if path.stat().st_mtime < cutoff_epoch:
                break
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        rows = payload.get("data") if isinstance(payload, dict) else (payload if isinstance(payload, list) else [])
        users = {}
        if isinstance(payload, dict):
            for u in (payload.get("includes") or {}).get("users") or []:
                if isinstance(u, dict) and u.get("id"):
                    users[str(u["id"])] = str(u.get("username") or u.get("name") or "")
        for row in rows:
            if not isinstance(row, dict):
                continue
            scanned += 1
            tid = str(row.get("id") or "")
            if not tid or tid in seen_ids:
                continue
            dt = _parse_iso(row.get("created_at"))
            if dt is None:
                continue
            age_h = (now - dt).total_seconds() / 3600.0
            if age_h < 0:
                age_h = 0.0
            if age_h > max_age_hours:
                continue
            seen_ids.add(tid)
            author = users.get(str(row.get("author_id") or ""), "")
            text = str(row.get("text") or "")
            note = row.get("note_tweet")
            if isinstance(note, dict) and note.get("text"):
                text = str(note["text"])
            topics = thu._topics(author, text)
            if not topics:
                continue
            active += 1
            weight = 0.5 ** (age_h / half_life_hours)
            for genre in topics:
                scores[genre] += weight / len(topics)

    total = sum(scores.values())
    heat = {g: round(scores[g] / max(1.0, total), 6) for g in thu.GENRES}
    return heat, scanned, active


def _compact_top(items: list[dict], score_key: str, limit: int = 5) -> list[dict]:
    out = []
    for i, it in enumerate(items[:limit], 1):
        pre_score = it.get("pre_publish_score")
        if pre_score is None:
            pre_score = round(float(it.get(score_key) or 0.0), 1)
        out.append(
            {
                "rank": i,
                "id": it.get("id"),
                "title": it.get("title"),
                "genre": it.get("x_genre") or ranker.x_genre(it),
                "ready_to_publish": it.get("ready_to_publish", "NO"),
                "status": it.get("status", ""),
                "score": round(float(it.get(score_key) or 0.0), 1),
                "x_score": round(float(it.get("x_score") or 0.0), 1),
                "ig_reels_score": round(float(it.get("ig_reels_score") or 0.0), 1),
                "tiktok_score": round(float(it.get("tiktok_score") or 0.0), 1),
                "prestige": it.get("prestige", 50),
                "pre_publish_score": round(float(pre_score), 1),
                "slot_type": it.get("slot_type", "exploit"),
                "selection_prob": float(it.get("selection_prob", 1.0)),
                "candidate_count": int(it.get("candidate_count", len(items))),
            }
        )
    return out


def _is_social_hold(item: dict) -> bool:
    """Return True if an item must not be auto-packaged for social release."""
    if item.get("social_hold") is True:
        return True
    status = str(item.get("status") or "").strip().upper()
    if status in {"SOCIAL_EMBARGO", "PRIVATE_HOLD", "PRIVATE_HOLD_ASSETS_READY", "BLOCKED_GATE_FAIL", "BLOCKED_GATE_ERROR"}:
        return True
    if "EMBARGO" in status or "PRIVATE" in status:
        return True
    repo = str(item.get("repo") or item.get("hub_repo") or "").lower()
    if "private" in repo or "ricardo-bench" in repo:
        return True
    return False


def infer_missing_artifacts(item: dict, platforms: list[str] | None = None) -> list[str]:
    """Infer concrete missing publish-packet artifacts from backlog metadata."""
    missing: list[str] = []
    wm = str(item.get("whats_missing") or "").lower()
    assets = str(item.get("assets") or "").lower()
    doi = str(item.get("zenodo_doi") or "").strip()
    status = str(item.get("status") or "").strip().upper()
    ref_status = str(item.get("referee_status") or "").lower()

    if not doi or doi.upper().startswith("PENDING") or not doi.startswith("10.5281/zenodo."):
        missing.append("zenodo_doi")
    if (
        "video" in wm
        or "9:16" in wm
        or "16:9" in wm
        or "animation" in wm
        or "reel" in wm
        or (not any(tok in assets for tok in (".mp4", "9:16", "16:9", "video", "reel", "animation")))
    ):
        missing.append("video")
    if (
        "card" in wm
        or "png" in wm
        or "figure" in wm
        or (not any(tok in assets for tok in (".png", "card", "figure")) and not item.get("card_path"))
    ):
        missing.append("hero_png")
    if "referee" in wm or (
        "accept" not in ref_status
        and "referee" not in assets
        and "referee accept" not in wm
        and "double_accept" not in ref_status
    ):
        missing.append("dual_lab_referee")
    if "draft" in wm or "thread" in wm or status not in {"READY_TO_LAUNCH", "SCHEDULED"}:
        missing.append("x_draft")
    if status == "AWAITING_AUTHOR_REPLY" or "author_right_of_reply" in wm:
        missing.append("author_reply_wait")
    if not missing:
        missing.append("final_packaging_check")
    return list(dict.fromkeys(missing))


def enqueue_unpackaged_top_k(
    *,
    queue_path: Path,
    x_all: list[dict],
    ig_all: list[dict],
    tt_all: list[dict],
    now_iso: str,
    top_k: int = TOP_K_READINESS_INVARIANT,
) -> list[dict]:
    """Ensure every unpackaged Top-K item across X and IG/TikTok Rotation is queued in publish_packet_queue.json."""
    existing_doc = {"schema_version": 1, "updated_at_utc": now_iso, "items": []}
    if queue_path.exists():
        try:
            loaded = json.loads(queue_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("items"), list):
                existing_doc = loaded
        except (OSError, ValueError):
            pass

    active_ids = {
        str(row.get("id") or "")
        for row in existing_doc["items"]
        if str(row.get("status") or "").lower() in {"pending", "in_progress", "completed"}
    }

    candidates: dict[str, dict] = {}
    channel_specs = (
        ("x", x_all[:top_k], "x_score"),
        ("ig_reels", ig_all[:top_k], "ig_reels_score"),
        ("tiktok", tt_all[:top_k], "tiktok_score"),
    )
    for platform, rows, score_key in channel_specs:
        for rank_idx, it in enumerate(rows, 1):
            iid = str(it.get("id") or "")
            if not iid:
                continue
            if str(it.get("ready_to_publish") or "").upper() == "YES":
                continue
            if _is_social_hold(it):
                continue
            if iid in active_ids:
                continue
            score_val = round(float(it.get(score_key) or it.get("x_score") or 0.0), 1)
            if iid not in candidates:
                candidates[iid] = {
                    "id": iid,
                    "title": it.get("title", ""),
                    "status": "pending",
                    "priority_rank": rank_idx,
                    "platform": platform,
                    "platforms": [platform],
                    "score": score_val,
                    "x_score": round(float(it.get("x_score") or 0.0), 1),
                    "ig_reels_score": round(float(it.get("ig_reels_score") or 0.0), 1),
                    "tiktok_score": round(float(it.get("tiktok_score") or 0.0), 1),
                    "genre": it.get("x_genre") or ranker.x_genre(it),
                    "slot_type": it.get("slot_type", "exploit"),
                    "backlog_status": it.get("status", ""),
                    "hub_repo": it.get("hub_repo") or it.get("hub") or "",
                    "repo": it.get("repo") or "",
                    "zenodo_doi": it.get("zenodo_doi") or "",
                    "whats_missing": it.get("whats_missing") or "",
                    "missing_artifacts": infer_missing_artifacts(it, [platform]),
                    "enqueued_at_utc": now_iso,
                    "attempts": 0,
                }
            else:
                entry = candidates[iid]
                if platform not in entry["platforms"]:
                    entry["platforms"].append(platform)
                if rank_idx < entry["priority_rank"]:
                    entry["priority_rank"] = rank_idx
                    entry["platform"] = platform
                entry["score"] = max(entry["score"], score_val)

    newly_enqueued = sorted(
        candidates.values(),
        key=lambda r: (r["priority_rank"], -r["score"], r["id"]),
    )
    if newly_enqueued or not queue_path.exists():
        existing_doc["items"].extend(newly_enqueued)
        existing_doc["updated_at_utc"] = now_iso
        _atomic_write_json(queue_path, existing_doc)
    return newly_enqueued


def run_cycle(
    *,
    state_dir: Path = DEFAULT_STATE_DIR,
    bookmarks_dir: Path | None = DEFAULT_BOOKMARKS_DIR,
    max_roots: int = DEFAULT_MAX_ROOTS,
    delay_s: float = DEFAULT_DELAY_S,
    skip_network: bool = False,
    skip_zernio: bool = False,
    fetcher=fetch_vxtwitter_status,
    zernio_fetcher=None,
    reply_forecast_log: Path | None = None,
    reply_outcomes_log: Path | None = None,
    hot_watch_source: Path | None = None,
    reply_ranker_evaluator=None,
    reply_queue_builder=None,
    sync_rstate_enabled: bool = True,
    explore_seed: int | None = None,
    now: datetime | None = None,
) -> dict:
    """Execute one full 0-LLM offline algorithm refresh + parsimonious dual-track queue cycle."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    now_iso = now.isoformat(timespec="seconds").replace("+00:00", "Z")
    cycle_seed = explore_seed if explore_seed is not None else int(now.strftime("%Y%m%d"))

    ledger_path = state_dir / "rpinho_sci_published_ledger.json"
    backlog_path = state_dir / "publish_backlog.json"
    snapshot_path = state_dir / DEFAULT_SNAPSHOT_NAME
    zernio_cache_path = state_dir / "zernio_historical_metrics.json"

    prev_snapshot = {}
    if snapshot_path.exists():
        try:
            prev_snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            prev_snapshot = {}
    prev_tracked = prev_snapshot.get("tracked_roots") if isinstance(prev_snapshot.get("tracked_roots"), dict) else {}
    prev_ts = _parse_iso(prev_snapshot.get("updated_at_utc"))

    # 1. Load ledger and refresh recent 25 root tweets via $0 vxtwitter
    ledger = json.loads(ledger_path.read_text(encoding="utf-8")) if ledger_path.exists() else {"account": "@rpinho_sci", "tweets": [], "posts": []}
    account = str(ledger.get("account") or "@rpinho_sci")
    recent_roots_all = ranker.recent_published_roots(ledger_path=ledger_path, window=max(max_roots, ranker.EXPLORE_WINDOW))
    existing_metrics = _extract_existing_metrics(ledger)

    vx_ok = 0
    vx_errors = 0
    live_updates: dict[str, dict] = {}
    tracked_roots: dict[str, dict] = {}

    for idx, root in enumerate(recent_roots_all[:max_roots]):
        tid = root["id"]
        base = existing_metrics.get(tid, {"likes": 0, "replies": 0, "retweets": 0, "views": 0})
        cur = dict(base)
        if not skip_network and tid.isdecimal():
            if idx > 0 and delay_s > 0:
                time.sleep(delay_s)
            fetched = fetcher(account, tid, VXTWITTER_TIMEOUT_S)
            if fetched is not None:
                vx_ok += 1
                cur["likes"] = max(cur["likes"], int(fetched["likes"]))
                cur["replies"] = max(cur["replies"], int(fetched["replies"]))
                cur["retweets"] = max(cur["retweets"], int(fetched["retweets"]))
                if fetched.get("views") is not None:
                    cur["views"] = max(cur["views"], int(fetched["views"]))
                live_updates[tid] = cur
            else:
                vx_errors += 1
        tracked_roots[tid] = {
            "likes": cur["likes"],
            "replies": cur["replies"],
            "retweets": cur["retweets"],
            "views": cur["views"],
            "genre": root["genre"],
            "created_at": root["created_at"],
            "updated_at_utc": now_iso,
        }

    if live_updates and ledger_path.exists():
        _update_ledger_metrics(ledger, live_updates, now_iso)
        ledger["updated_at"] = now_iso
        _atomic_write_json(ledger_path, ledger)

    deltas, momentum = compute_engagement_deltas(tracked_roots, prev_tracked, now, prev_ts)

    # 2. Refresh Zernio clean IG Reels (/reel/ only) & TikTok metrics if credentials exist
    zernio_refreshed = False
    zernio_counts: dict[str, int] = {}
    if not skip_network and not skip_zernio:
        zf = zernio_fetcher
        if zf is None and backtest is not None and backtest.ZERNIO_ENV_PATH.exists():
            zf = lambda: backtest.fetch_zernio_metrics(out_path=zernio_cache_path)
        if zf is not None:
            try:
                zdata = zf()
                if isinstance(zdata, dict):
                    zernio_refreshed = True
                    zernio_counts = dict(zdata.get("counts_by_platform") or {})
            except Exception:
                zernio_refreshed = False
    if not zernio_counts and zernio_cache_path.exists():
        try:
            zdata = json.loads(zernio_cache_path.read_text(encoding="utf-8"))
            zernio_counts = dict(zdata.get("counts_by_platform") or {})
        except (OSError, ValueError):
            pass

    # 3. Bookmark telemetry (logged only, zero unvalidated ranking boost)
    _, bm_scanned, bm_active = scan_fresh_bookmarks_heat(bookmarks_dir, now)

    # 4. Parsimonious Dual-Track Queue (X 3/4 Exploit + 1/4 Explore; IG/TikTok Shared Rotation)
    recent_20_genres = [r["genre"] for r in recent_roots_all[: ranker.EXPLORE_WINDOW]]
    recent_5 = recent_roots_all[:5]
    recent_vid_genres = ranker.recent_video_genres(zernio_cache_path=zernio_cache_path) or recent_20_genres

    backlog = json.loads(backlog_path.read_text(encoding="utf-8"))
    ranker.enrich_scores(
        backlog,
        recent_genres=recent_20_genres,
        recent_video_genres_list=recent_vid_genres,
        seed=cycle_seed,
    )
    backlog["updated_at"] = now.astimezone().isoformat(timespec="seconds")
    _atomic_write_json(backlog_path, backlog)
    if state_dir.resolve() == ranker.STATE.resolve():
        ranker.render_md(backlog, channel="x", ready_only=False)

    unpublished = [it for it in backlog.get("items", []) if str(it.get("status", "")).upper() != "PUBLISHED"]
    ready_items = [it for it in unpublished if ranker._is_ready_candidate(it)]

    x_all = ranker.build_x_queue(unpublished, recent_genres=recent_20_genres, seed=cycle_seed)
    x_ready = ranker.build_x_queue(ready_items, recent_genres=recent_20_genres, seed=cycle_seed)
    video_all = ranker.build_video_rotation_queue(unpublished, recent_genres=recent_vid_genres)
    video_ready = ranker.build_video_rotation_queue(ready_items, recent_genres=recent_vid_genres)

    packet_queue_path = state_dir / DEFAULT_PACKET_QUEUE_NAME
    newly_enqueued = enqueue_unpackaged_top_k(
        queue_path=packet_queue_path,
        x_all=x_all,
        ig_all=video_all,
        tt_all=video_all,
        now_iso=now_iso,
        top_k=TOP_K_READINESS_INVARIANT,
    )

    recent_summary = []
    for r in recent_5:
        tid = r["id"]
        m = tracked_roots.get(tid, {})
        d = deltas.get(tid, {})
        recent_summary.append(
            {
                "id": tid,
                "created_at": r["created_at"],
                "genre": r["genre"],
                "likes": m.get("likes", 0),
                "replies": m.get("replies", 0),
                "retweets": m.get("retweets", 0),
                "delta_replies": d.get("delta_replies", 0),
                "replies_per_hour": d.get("replies_per_hour", 0.0),
                "text_snippet": r["text"][:100],
            }
        )

    top_video_all = _compact_top(video_all, "ig_reels_score", limit=5)
    top_video_ready = _compact_top(video_ready, "ig_reels_score", limit=5)

    # 5. Closed-loop 24h reply outcome evaluation (0 API calls when nothing new matured >= 24h)
    reply_ranker_24h: dict = {"skipped": True}
    if not skip_network and (reply_ranker_evaluator is not None or reply_ranker is not None):
        try:
            if reply_ranker_evaluator is not None:
                rr_rep = reply_ranker_evaluator()
            else:
                rr_rep = reply_ranker.evaluate_outcomes(
                    forecast_log=reply_forecast_log or reply_ranker.DEFAULT_FORECAST_LOG,
                    outcomes_log=reply_outcomes_log or reply_ranker.DEFAULT_OUTCOMES_LOG,
                    now_utc=now,
                )
            reply_ranker_24h = {
                "skipped": False,
                "primary_metric": rr_rep.get("primary_metric", "log1p(views)"),
                "n_evaluated": rr_rep.get("n_evaluated", 0),
                "n_with_views": rr_rep.get("n_with_views", 0),
                "newly_fetched": rr_rep.get("newly_fetched", 0),
                "n_fetched_x_v2": rr_rep.get("n_fetched_x_v2", 0),
                "n_fetched_vxtwitter_fallback": rr_rep.get("n_fetched_vxtwitter_fallback", 0),
                "spearman_rho_views": rr_rep.get("spearman_rho_views"),
                "top20_precision_views": rr_rep.get("top20_precision_views"),
                "ready_for_ml_refit": bool(rr_rep.get("ready_for_ml_refit", False)),
                "refit_status": rr_rep.get("refit_status", ""),
                "fetch_errors_count": len(rr_rep.get("fetch_errors") or []),
            }
        except Exception as exc:
            reply_ranker_24h = {"skipped": False, "error": str(exc)}

    # 6. Live Top-5 Reply-Guy Queue from x-hot-watch (<6h candidates)
    reply_guy_queue_summary: dict = {"skipped": True}
    if reply_queue_builder is not None or reply_ranker is not None:
        reply_queue_path = state_dir / DEFAULT_REPLY_QUEUE_NAME
        try:
            if reply_queue_builder is not None:
                rq_doc = reply_queue_builder()
            else:
                rq_doc = reply_ranker.build_live_reply_queue(
                    hot_watch_source=hot_watch_source if hot_watch_source is not None else reply_ranker.DEFAULT_HOT_WATCH_DIR,
                    output_path=reply_queue_path,
                    ledger_path=ledger_path,
                    forecast_log=reply_forecast_log or reply_ranker.DEFAULT_FORECAST_LOG,
                    seed=cycle_seed,
                    now_utc=now,
                    skip_network=skip_network,
                )
            rq_items = rq_doc.get("queue") or []
            reply_guy_queue_summary = {
                "skipped": False,
                "queue_path": str(reply_queue_path),
                "candidates_loaded": rq_doc.get("candidates_loaded", 0),
                "candidates_enriched": rq_doc.get("candidates_enriched", 0),
                "eligible_count": rq_doc.get("eligible_count", 0),
                "top_k_count": len(rq_items),
                "top_ids": [r.get("tweet_id") for r in rq_items],
                "enrich_error": rq_doc.get("enrich_error"),
            }
        except Exception as exc:
            reply_guy_queue_summary = {"skipped": False, "error": str(exc)}

    snapshot = {
        "updated_at_utc": now_iso,
        "daemon": "com.ricardo.offline-algorithm",
        "version": "2.0",
        "policy": {
            "x": "0-fit (0.5*scope + 0.5*stakes); 3/4 Exploit (genre!=last_root, prestige tie-break) + 1/4 Explore (least-represented genre in last 20 roots)",
            "video": "shared IG Reels & TikTok least-recently-posted-genre rotation (visual_cinema tie-break)",
            "min_ready_score": None,
        },
        "live_refresh": {
            "roots_checked": len(recent_roots_all[:max_roots]),
            "vxtwitter_ok": vx_ok,
            "vxtwitter_errors": vx_errors,
            "zernio_refreshed": zernio_refreshed,
            "zernio_counts": zernio_counts,
            "bookmarks_scanned": bm_scanned,
            "bookmarks_active": bm_active,
        },
        "recent_published_genres": recent_20_genres,
        "recent_video_genres": recent_vid_genres[:20],
        "recent_published_roots": recent_summary,
        "active_momentum": momentum,
        "packet_queue_enqueued": newly_enqueued,
        "reply_ranker_24h": reply_ranker_24h,
        "reply_guy_queue": reply_guy_queue_summary,
        "top5": {
            "x_all": _compact_top(x_all, "x_score", limit=5),
            "x_ready": _compact_top(x_ready, "x_score", limit=5),
            "video_rotation_all": top_video_all,
            "video_rotation_ready": top_video_ready,
            "ig_reels_all": top_video_all,
            "ig_reels_ready": top_video_ready,
            "tiktok_all": top_video_all,
            "tiktok_ready": top_video_ready,
        },
        "tracked_roots": tracked_roots,
    }
    _atomic_write_json(snapshot_path, snapshot)

    if sync_rstate_enabled and rstate is not None:
        try:
            rstate.cmd_sync(None, state_dir)
        except Exception:
            pass

    return snapshot


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--once", action="store_true", help="Run one refresh cycle and exit (default behavior)")
    ap.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
    ap.add_argument("--bookmarks-dir", type=Path, default=DEFAULT_BOOKMARKS_DIR)
    ap.add_argument("--max-roots", type=int, default=DEFAULT_MAX_ROOTS)
    ap.add_argument("--delay", type=float, default=DEFAULT_DELAY_S)
    ap.add_argument("--skip-network", action="store_true", help="Skip vxtwitter and Zernio network calls")
    ap.add_argument("--skip-zernio", action="store_true", help="Skip Zernio refresh")
    ap.add_argument("--no-rstate-sync", action="store_true", help="Skip tools/rstate.py sync")
    ap.add_argument("--json", action="store_true", help="Print JSON summary to stdout")
    args = ap.parse_args(argv)

    snap = run_cycle(
        state_dir=args.state_dir,
        bookmarks_dir=args.bookmarks_dir,
        max_roots=args.max_roots,
        delay_s=args.delay,
        skip_network=args.skip_network,
        skip_zernio=args.skip_zernio,
        sync_rstate_enabled=not args.no_rstate_sync,
    )
    if args.json:
        print(json.dumps(snap, indent=2, ensure_ascii=False))
    else:
        lr = snap["live_refresh"]
        print(
            f"[offline-algorithm v2] {snap['updated_at_utc']} "
            f"vxtwitter={lr['vxtwitter_ok']}/{lr['roots_checked']} (err={lr['vxtwitter_errors']}) "
            f"zernio={lr['zernio_refreshed']} recent5={snap['recent_published_genres'][:5]}"
        )
        for row in snap["top5"]["x_ready"][:4]:
            print(
                f"  X-READY #{row['rank']} [{row['slot_type']} p={row['selection_prob']}]: "
                f"{row['id']} (X={row['pre_publish_score']}, genre={row['genre']})"
            )
        for row in snap["top5"]["video_rotation_ready"][:4]:
            print(
                f"  VIDEO-READY #{row['rank']} [{row['slot_type']}]: "
                f"{row['id']} (cinema={row['pre_publish_score']}, genre={row['genre']})"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
