#!/usr/bin/env python3
"""Live 1-hour Offline Algorithm daemon (0-LLM deterministic refresh + sequence-aware ranking).

Runs hourly via launchd (com.ricardo.offline-algorithm) with zero paid X API calls:
  1. Polls api.vxtwitter.com (10s timeout, polite pacing) for the most recent 25 root tweets
     in state/rpinho_sci_published_ledger.json to refresh likes/replies/retweets and compute
     live reply velocity since the previous snapshot.
  2. Optionally refreshes IG Reels & TikTok metrics from Zernio if local credentials exist
     (graceful fallback to cached state/zernio_historical_metrics.json).
  3. Blends x-hot-watch + fresh x-ingest bookmarks with 36h exponential half-life decay into
     state/trend_heat.json.
  4. Feeds live recent-topic sequence + active-reply momentum into backlog_ranker.py so
     MMR / AuthorDiversityScorer dynamically shifts the #1 Next Tweet across X, IG Reels,
     and TikTok immediately after every publish or engagement surge.
  5. Writes state/offline_algorithm_snapshot.json and runs tools/rstate.py sync.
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
DEFAULT_BOOKMARKS_DIR = _default_bookmarks_dir()
TOP_K_READINESS_INVARIANT = 3
VXTWITTER_TIMEOUT_S = 10.0
DEFAULT_MAX_ROOTS = 25
DEFAULT_DELAY_S = 0.25
BOOKMARK_HALF_LIFE_H = 36.0
BOOKMARK_MAX_AGE_H = 168.0
USER_AGENT = "rstack-offline-algorithm/1.0"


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
    """Scan recent x-ingest bookmark JSON files and compute 36h half-life decayed genre heat."""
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


def build_combined_trend_heat(
    *,
    bookmarks_dir: Path | None,
    out_path: Path,
    now: datetime,
    use_decision_api: bool = False,
) -> tuple[dict, dict]:
    """Blend x-hot-watch trend heat with fresh x-ingest bookmarks (36h half-life) and write trend_heat.json."""
    hot_result = thu.build_trend_heat(offline=not use_decision_api, now=now)
    bm_heat, bm_scanned, bm_active = scan_fresh_bookmarks_heat(bookmarks_dir, now)
    hot_heat = hot_result.get("genre_heat") or dict.fromkeys(thu.GENRES, 0.0)
    hot_active = int(hot_result.get("active_items") or 0)

    blended: dict[str, float] = {}
    for g in thu.GENRES:
        h_val = float(hot_heat.get(g) or 0.0)
        b_val = float(bm_heat.get(g) or 0.0)
        if hot_active > 0 and bm_active > 0:
            blended[g] = round(0.60 * h_val + 0.40 * b_val, 6)
        elif bm_active > 0:
            blended[g] = round(b_val, 6)
        else:
            blended[g] = round(h_val, 6)

    merged = dict(hot_result)
    merged["updated_at_utc"] = now.isoformat().replace("+00:00", "Z")
    merged["half_life_hours"] = BOOKMARK_HALF_LIFE_H
    merged["bookmarks_scanned"] = bm_scanned
    merged["bookmarks_active"] = bm_active
    merged["genre_heat"] = blended
    merged["genre_boost"] = {g: round(ranker.TREND_MAX_BOOST * blended[g], 2) for g in thu.GENRES}
    _atomic_write_json(out_path, merged)
    stats = {"bookmarks_scanned": bm_scanned, "bookmarks_active": bm_active, "hot_active": hot_active}
    return merged, stats


def _compact_top5(items: list[dict], score_key: str) -> list[dict]:
    out = []
    for i, it in enumerate(items[:5], 1):
        out.append(
            {
                "rank": i,
                "id": it.get("id"),
                "title": it.get("title"),
                "genre": it.get("x_genre") or ranker.x_genre(it),
                "topic_bucket": it.get("x_topic_bucket") or ranker.mmr_topic_bucket(it),
                "ready_to_publish": it.get("ready_to_publish", "NO"),
                "status": it.get("status", ""),
                "score": round(float(it.get(score_key) or 0.0), 1),
                "x_score": round(float(it.get("x_score") or 0.0), 1),
                "x_mmr_score": it.get("x_mmr_score"),
                "ig_reels_score": round(float(it.get("ig_reels_score") or 0.0), 1),
                "tiktok_score": round(float(it.get("tiktok_score") or 0.0), 1),
                "x_diversity_penalty": it.get("x_diversity_penalty", 0.0),
                "x_trend_boost": it.get("x_trend_boost", 0.0),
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
    """Ensure every unpackaged Top-K item across X, IG Reels, and TikTok is queued in publish_packet_queue.json."""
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
        ("x", x_all[:top_k], "x_mmr_score"),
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
    use_decision_api: bool = False,
    fetcher=fetch_vxtwitter_status,
    zernio_fetcher=None,
    sync_rstate_enabled: bool = True,
    min_ready_score: float = ranker.MIN_READY_SCORE,
    now: datetime | None = None,
) -> dict:
    """Execute one full 0-LLM offline algorithm refresh + sequence-aware re-ranking cycle."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    now_iso = now.isoformat(timespec="seconds").replace("+00:00", "Z")

    ledger_path = state_dir / "rpinho_sci_published_ledger.json"
    backlog_path = state_dir / "publish_backlog.json"
    trend_path = state_dir / "trend_heat.json"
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
    recent_roots_all = ranker.recent_published_roots(ledger_path=ledger_path, window=max_roots)
    existing_metrics = _extract_existing_metrics(ledger)

    vx_ok = 0
    vx_errors = 0
    live_updates: dict[str, dict] = {}
    tracked_roots: dict[str, dict] = {}

    for idx, root in enumerate(recent_roots_all):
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
            "bucket": root["bucket"],
            "created_at": root["created_at"],
            "updated_at_utc": now_iso,
        }

    if live_updates and ledger_path.exists():
        _update_ledger_metrics(ledger, live_updates, now_iso)
        ledger["updated_at"] = now_iso
        _atomic_write_json(ledger_path, ledger)

    deltas, momentum = compute_engagement_deltas(tracked_roots, prev_tracked, now, prev_ts)

    # 2. Refresh Zernio IG Reels / TikTok metrics if credentials exist (graceful fallback)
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

    # 3. Blend hot-watch + fresh bookmarks into trend_heat.json (36h half-life)
    trend_heat, bm_stats = build_combined_trend_heat(
        bookmarks_dir=bookmarks_dir,
        out_path=trend_path,
        now=now,
        use_decision_api=use_decision_api,
    )

    # 4. Sequence-aware recompute across X, IG Reels, TikTok
    recent_5 = recent_roots_all[:5]
    recent_genres = [r["genre"] for r in recent_5]
    recent_buckets = [r["bucket"] for r in recent_5]

    # Active-reply momentum anti-crowding: if a recent root (<=6h) is actively surging in replies,
    # reinforce its genre/bucket at the front of the diversity window so we don't crowd our own surge.
    for s in momentum["surging_roots"]:
        if s["delta_replies"] >= 2:
            r_dt = _parse_iso(tracked_roots.get(s["id"], {}).get("created_at"))
            if r_dt is not None and (now - r_dt).total_seconds() <= 6 * 3600:
                g = s["genre"]
                b = tracked_roots[s["id"]].get("bucket", g)
                if not recent_genres or recent_genres[0] != g:
                    recent_genres = [g] + recent_genres[:4]
                if not recent_buckets or recent_buckets[0] != b:
                    recent_buckets = [b] + recent_buckets[:4]
                break

    backlog = json.loads(backlog_path.read_text(encoding="utf-8"))
    ranker.enrich_scores(
        backlog,
        recent_genres=recent_genres,
        trend_heat=trend_heat,
        recent_buckets=recent_buckets,
    )
    backlog["updated_at"] = now.astimezone().isoformat(timespec="seconds")
    _atomic_write_json(backlog_path, backlog)
    if state_dir.resolve() == ranker.STATE.resolve():
        ranker.render_md(backlog, channel="x", ready_only=False, use_mmr=True)

    unpublished = [it for it in backlog.get("items", []) if str(it.get("status", "")).upper() != "PUBLISHED"]
    ready_items = [it for it in unpublished if str(it.get("ready_to_publish", "")).upper() == "YES"]

    x_all = ranker.mmr_rerank([dict(it) for it in unpublished], channel="x", recent_buckets=recent_buckets)
    x_ready_all = ranker.mmr_rerank([dict(it) for it in ready_items], channel="x", recent_buckets=recent_buckets)
    x_ready, x_ready_below = ranker.partition_by_ready_floor(x_ready_all, score_key="x_score", min_score=min_ready_score)
    ig_all = sorted(unpublished, key=ranker.sort_key_for_channel("reels"))
    ig_ready_all = sorted(ready_items, key=ranker.sort_key_for_channel("reels"))
    ig_ready, ig_ready_below = ranker.partition_by_ready_floor(ig_ready_all, score_key="ig_reels_score", min_score=min_ready_score)
    tt_all = sorted(unpublished, key=ranker.sort_key_for_channel("tiktok"))
    tt_ready_all = sorted(ready_items, key=ranker.sort_key_for_channel("tiktok"))
    tt_ready, tt_ready_below = ranker.partition_by_ready_floor(tt_ready_all, score_key="tiktok_score", min_score=min_ready_score)

    packet_queue_path = state_dir / DEFAULT_PACKET_QUEUE_NAME
    newly_enqueued = enqueue_unpackaged_top_k(
        queue_path=packet_queue_path,
        x_all=x_all,
        ig_all=ig_all,
        tt_all=tt_all,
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
                "bucket": r["bucket"],
                "likes": m.get("likes", 0),
                "replies": m.get("replies", 0),
                "retweets": m.get("retweets", 0),
                "delta_replies": d.get("delta_replies", 0),
                "replies_per_hour": d.get("replies_per_hour", 0.0),
                "text_snippet": r["text"][:100],
            }
        )

    snapshot = {
        "updated_at_utc": now_iso,
        "daemon": "com.ricardo.offline-algorithm",
        "version": "1.0",
        "live_refresh": {
            "roots_checked": len(recent_roots_all),
            "vxtwitter_ok": vx_ok,
            "vxtwitter_errors": vx_errors,
            "zernio_refreshed": zernio_refreshed,
            "zernio_counts": zernio_counts,
            **bm_stats,
        },
        "recent_published_genres": recent_genres,
        "recent_published_buckets": recent_buckets,
        "recent_published_roots": recent_summary,
        "active_momentum": momentum,
        "trend_heat_boosts": trend_heat.get("genre_boost") or {},
        "min_ready_score": float(min_ready_score),
        "packet_queue_enqueued": newly_enqueued,
        "top5": {
            "x_all": _compact_top5(x_all, "x_mmr_score"),
            "x_ready": _compact_top5(x_ready, "x_mmr_score"),
            "ig_reels_all": _compact_top5(ig_all, "ig_reels_score"),
            "ig_reels_ready": _compact_top5(ig_ready, "ig_reels_score"),
            "tiktok_all": _compact_top5(tt_all, "tiktok_score"),
            "tiktok_ready": _compact_top5(tt_ready, "tiktok_score"),
        },
        "below_floor": {
            "x_ready": _compact_top5(x_ready_below, "x_mmr_score"),
            "ig_reels_ready": _compact_top5(ig_ready_below, "ig_reels_score"),
            "tiktok_ready": _compact_top5(tt_ready_below, "tiktok_score"),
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
    ap.add_argument("--use-decision-api", action="store_true", help="Allow optional Gemini decision call in trend_heat")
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
        use_decision_api=args.use_decision_api,
        sync_rstate_enabled=not args.no_rstate_sync,
    )
    if args.json:
        print(json.dumps(snap, indent=2, ensure_ascii=False))
    else:
        lr = snap["live_refresh"]
        print(
            f"[offline-algorithm] {snap['updated_at_utc']} "
            f"vxtwitter={lr['vxtwitter_ok']}/{lr['roots_checked']} (err={lr['vxtwitter_errors']}) "
            f"zernio={lr['zernio_refreshed']} bm_active={lr['bookmarks_active']} "
            f"recent={snap['recent_published_genres']}"
        )
        for row in snap["top5"]["x_ready"]:
            print(f"  X-READY #{row['rank']}: {row['id']} (X={row['x_score']}, mmr={row['x_mmr_score']}, genre={row['genre']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
