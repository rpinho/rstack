#!/usr/bin/env python3
"""Deterministic "What's Our Next Reply-Guy?" Ranker & Closed-Loop Evaluator (0-LLM).

Built from Day 1 with the lessons of the 3-Lab Offline Algorithm Audit (2027-01-02):
  1. Raw-data hygiene audit BEFORE any metric or model fit (zero silent None->0 coercion).
  2. Hard eligibility gate delegating directly to `tools/reply_target_gate.py`.
  3. 0-fit concave sweet-spot scoring (traction/velocity vs reply-slot crowding & freshness)
     with mild follower tie-breaking (Wave 4: parent followers = NULL, p=0.131).
  4. Exploit (3/4) + Explore (1/4) selection with logged `selection_prob` for unbiased IPW.
  5. Append-only pre-publish forecast logging (`~/.local/state/rstack/reply_ranker_forecasts.jsonl`)
     and strict out-of-time 24h outcome evaluation (Spearman rho + Top-20% precision),
     gating any future cross-lab ML weight refit on `n >= 80` mature prospective replies.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import pathlib
import random
import subprocess
import sys
from tempfile import NamedTemporaryFile
import time
import urllib.request
from collections import Counter
from typing import Callable

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from reply_target_gate import DEFAULT_LEDGER, evaluate_target, load_replied_ids

DEFAULT_FORECAST_LOG = pathlib.Path.home() / ".local/state/rstack/reply_ranker_forecasts.jsonl"
DEFAULT_OUTCOMES_LOG = pathlib.Path.home() / ".local/state/rstack/reply_ranker_outcomes.jsonl"
DEFAULT_HOT_WATCH_DIR = pathlib.Path.home() / ".local/state/x-hot-watch"
DEFAULT_REPLY_QUEUE_PATH = REPO_ROOT / "state" / "reply_guy_queue.json"
XURL_SCI_PATH = pathlib.Path.home() / ".local/bin/xurl-sci"
USER_AGENT = "rstack-reply-ranker/1.0"
SELF_USER_ID = "2112278721507864576"

EXPLORE_SLOT_CADENCE = 4
EXPLORE_HISTORY_WINDOW = 40
ML_REFIT_MIN_N = 80
MATURITY_HOURS = 24.0
X_V2_BATCH_SIZE = 100
SCOUT_ENRICH_MAX_CANDIDATES = 25


def _parse_iso_utc(ts: str | None) -> dt.datetime | None:
    if not ts or not isinstance(ts, str):
        return None
    try:
        parsed = dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc)
    except ValueError:
        return None


def follower_bucket(followers: int | float | None) -> str:
    if followers is None:
        return "unknown"
    f = float(followers)
    if f < 10_000:
        return "<10k"
    if f < 100_000:
        return "10k-100k"
    if f < 1_000_000:
        return "100k-1M"
    return "1M+"


def reply_bucket(replies: int) -> str:
    r = int(replies)
    if r <= 5:
        return "0-5"
    if r <= 20:
        return "6-20"
    if r <= 35:
        return "21-35"
    if r <= 50:
        return "36-50"
    return "51+"


def candidate_bucket(followers: int | float | None, replies: int) -> str:
    return f"{follower_bucket(followers)}|{reply_bucket(replies)}"


def _crowding_factor(replies: int) -> float:
    """Concave reply-slot crowding factor in [0, 1].

    Peaks cleanly at 1-20 replies (especially 3-15), slightly lower at 0 replies,
    decays from 21-35, and drops sharply past 35-50 replies.
    """
    r = int(replies)
    if r < 0:
        return 0.0
    if r == 0:
        return 0.78
    if r <= 2:
        return 0.95
    if r <= 15:
        return 1.00
    if r <= 20:
        return 0.95
    if r <= 35:
        return 0.95 - 0.35 * ((r - 20.0) / 15.0)
    if r <= 50:
        return 0.60 - 0.45 * ((r - 35.0) / 15.0)
    return max(0.0, 0.15 * math.exp(-0.08 * (r - 50.0)))


def _freshness_factor(age_h: float) -> float:
    """Concave freshness factor in [0, 1], peaking on < 90m (<= 1.5h)."""
    if age_h < 0.0:
        return 0.0
    if age_h <= 1.5:
        return 1.00
    if age_h <= 3.0:
        return 1.00 - 0.28 * ((age_h - 1.5) / 1.5)
    if age_h <= 6.0:
        return 0.72 - 0.47 * ((age_h - 3.0) / 3.0)
    return max(0.0, 0.25 * math.exp(-0.4 * (age_h - 6.0)))


def score_reply_candidate(
    candidate: dict | None = None,
    *,
    age_h: float | None = None,
    likes: int | None = None,
    replies: int | None = None,
    views: int | float | None = None,
    followers: int | float | None = None,
    is_root: bool | None = None,
    is_retweet: bool | None = None,
    text: str | None = None,
) -> dict:
    """Score a cold-reply candidate on a 0-100 concave sweet-spot scale.

    Balances parent traction/velocity (`likes_per_hour`, `views_per_reply`) against
    reply-slot crowding (peaking at 1-20 replies, decaying sharply past 35-50) and
    freshness (peaking < 90m), with `log1p(followers)` only as a mild <=5pt tie-breaker.
    """
    c = candidate or {}
    eff_age = float(age_h if age_h is not None else c.get("age_h", c.get("age_hours", 0.0)))
    eff_likes = int(likes if likes is not None else (c.get("likes") or 0))
    eff_replies = int(replies if replies is not None else (c.get("replies") or 0))
    eff_views = views if views is not None else c.get("views")
    if eff_views is not None:
        eff_views = float(eff_views)
    eff_followers = followers if followers is not None else c.get("followers")
    if eff_followers is not None:
        eff_followers = float(eff_followers)
    eff_is_root = bool(is_root if is_root is not None else c.get("is_root", True))
    eff_text = str(text if text is not None else (c.get("text") or ""))
    eff_is_rt = bool(
        is_retweet
        if is_retweet is not None
        else (c.get("is_retweet", False) or eff_text.lstrip().startswith("RT @"))
    )

    likes_per_hour = max(eff_likes, 0) / max(eff_age, 0.25)
    vel_norm = min(1.0, math.log1p(likes_per_hour) / math.log1p(500.0))

    if eff_views is not None and eff_views >= 0:
        views_per_reply: float | None = eff_views / max(eff_replies + 1, 1)
        vpr_norm = min(1.0, math.log1p(views_per_reply) / math.log1p(5000.0))
        views_missing = False
    else:
        views_per_reply = None
        vpr_norm = vel_norm
        views_missing = True

    traction = 0.55 * vel_norm + 0.45 * vpr_norm
    # Penalize dead / low-traction posts so fresh 0-reply / 2-like tweets cannot outrank rising roots
    if eff_likes < 5:
        traction *= 0.35
    elif eff_likes < 10 and eff_age >= 0.5:
        traction *= 0.65

    crowding = _crowding_factor(eff_replies)
    freshness = _freshness_factor(eff_age)
    opportunity = crowding * freshness

    fol_norm = (
        min(1.0, math.log1p(max(eff_followers, 0.0)) / math.log1p(1_000_000.0))
        if eff_followers is not None
        else 0.5
    )

    if not eff_is_root or eff_is_rt:
        score = 0.0
    else:
        raw = 100.0 * (
            0.45 * traction * opportunity
            + 0.30 * traction
            + 0.20 * opportunity
            + 0.05 * fol_norm
        )
        score = round(max(0.0, min(100.0, raw)), 2)

    return {
        "score": score,
        "likes_per_hour": round(likes_per_hour, 2),
        "views_per_reply": round(views_per_reply, 2) if views_per_reply is not None else None,
        "views_missing": views_missing,
        "traction_factor": round(traction, 4),
        "crowding_factor": round(crowding, 4),
        "freshness_factor": round(freshness, 4),
        "follower_tiebreak": round(fol_norm, 4),
        "bucket": candidate_bucket(eff_followers, eff_replies),
    }


def check_candidate_eligibility(
    candidate: dict,
    *,
    replied_ids: set[str] | None = None,
    max_age_hours: float = 6.0,
    max_replies: int = 50,
) -> tuple[bool, list[str]]:
    """Hard eligibility filter delegating directly to `tools/reply_target_gate.py`."""
    tweet_id = str(candidate.get("tweet_id") or candidate.get("id") or "")
    age_h = float(candidate.get("age_h", candidate.get("age_hours", 999.0)))
    replies = int(candidate.get("replies") or 0)
    likes = int(candidate.get("likes") or 0)
    is_root = bool(candidate.get("is_root", True))
    text = str(candidate.get("text") or "")
    is_rt = bool(candidate.get("is_retweet", False) or text.lstrip().startswith("RT @"))

    min_likes = 5 if age_h < 0.5 else 10
    ok, failures = evaluate_target(
        tweet_id=tweet_id,
        age_hours=age_h,
        replies=replies,
        is_root=is_root and not is_rt,
        likes=likes,
        replied_ids=replied_ids,
        max_age_hours=max_age_hours,
        max_replies=max_replies,
        min_likes=min_likes,
    )
    if is_rt:
        failures = [f"PURE_RETWEET ({tweet_id})"] + [f for f in failures if not f.startswith("NOT_ROOT_POST")]
        ok = False
    return ok, failures


def filter_eligible_candidates(
    candidates: list[dict],
    *,
    replied_ids: set[str] | None = None,
    ledger_path: pathlib.Path | None = DEFAULT_LEDGER,
    max_age_hours: float = 6.0,
    max_replies: int = 50,
) -> tuple[list[dict], list[dict]]:
    """Partition candidates into (eligible, rejected) using the Wave 4 hard gate."""
    if replied_ids is None and ledger_path is not None:
        replied_ids = load_replied_ids(ledger_path)
    seen_in_batch: set[str] = set()
    eligible: list[dict] = []
    rejected: list[dict] = []

    for raw in candidates:
        cand = dict(raw)
        tid = str(cand.get("tweet_id") or cand.get("id") or "")
        combined_replied = set(replied_ids or set()) | seen_in_batch
        ok, failures = check_candidate_eligibility(
            cand,
            replied_ids=combined_replied,
            max_age_hours=max_age_hours,
            max_replies=max_replies,
        )
        scored = score_reply_candidate(cand)
        cand.update(
            {
                "tweet_id": tid,
                "predicted_score": scored["score"],
                "score_breakdown": scored,
                "bucket": scored["bucket"],
            }
        )
        if ok:
            seen_in_batch.add(tid)
            eligible.append(cand)
        else:
            cand["rejection_reasons"] = failures
            rejected.append(cand)

    return eligible, rejected


def select_reply_queue(
    candidates: list[dict],
    *,
    replied_ids: set[str] | None = None,
    ledger_path: pathlib.Path | None = DEFAULT_LEDGER,
    recent_buckets: list[str] | None = None,
    start_slot_index: int = 0,
    rng: random.Random | None = None,
    seed: int | None = None,
    max_slots: int | None = None,
) -> tuple[list[dict], list[dict]]:
    """Rank eligible cold-reply candidates using 3/4 Exploit + 1/4 Explore.

    - Slots 1-3 of every 4 (Exploit): highest concave `predicted_score` (`selection_prob = 1.0`).
    - Slot 4 of every 4 (Explore): uniformly samples from the least-represented
      `(follower_bucket, reply_bucket)` among eligible candidates over the recent
      window, recording exact `selection_prob = 1 / len(explore_pool)` for IPW.
    """
    if rng is None:
        rng = random.Random(seed)

    eligible, rejected = filter_eligible_candidates(
        candidates, replied_ids=replied_ids, ledger_path=ledger_path
    )
    remaining = list(eligible)
    history = list((recent_buckets or [])[:EXPLORE_HISTORY_WINDOW])
    selected: list[dict] = []

    while remaining and (max_slots is None or len(selected) < max_slots):
        slot_num = start_slot_index + len(selected) + 1
        is_explore = (slot_num % EXPLORE_SLOT_CADENCE) == 0

        if is_explore:
            counts = Counter(history[:EXPLORE_HISTORY_WINDOW])
            rem_buckets = {c["bucket"] for c in remaining}
            min_cnt = min(counts.get(b, 0) for b in rem_buckets)
            least_rep = {b for b in rem_buckets if counts.get(b, 0) == min_cnt}
            explore_pool = [c for c in remaining if c["bucket"] in least_rep]
            explore_pool.sort(key=lambda c: (-c["predicted_score"], str(c.get("tweet_id") or "")))
            chosen = rng.choice(explore_pool)
            remaining.remove(chosen)
            chosen["slot_type"] = "explore"
            chosen["selection_prob"] = round(1.0 / len(explore_pool), 6)
            chosen["candidate_count"] = len(explore_pool)
        else:
            remaining.sort(
                key=lambda c: (
                    -c["predicted_score"],
                    -c["score_breakdown"]["likes_per_hour"],
                    str(c.get("tweet_id") or ""),
                )
            )
            chosen = remaining.pop(0)
            chosen["slot_type"] = "exploit"
            chosen["selection_prob"] = 1.0
            chosen["candidate_count"] = len(remaining) + 1

        chosen["rank"] = len(selected) + 1
        history = [chosen["bucket"]] + history[: EXPLORE_HISTORY_WINDOW - 1]
        selected.append(chosen)

    return selected, rejected


def log_forecast(
    *,
    tweet_id: str,
    target_id: str,
    predicted_score: float,
    slot_type: str,
    selection_prob: float,
    parent_age_h: float,
    parent_likes: int,
    parent_replies: int,
    parent_followers: int | None,
    parent_views: int | None,
    posted_at: str | None = None,
    target_handle: str | None = None,
    candidate_count: int | None = None,
    forecast_log: pathlib.Path = DEFAULT_FORECAST_LOG,
) -> dict:
    """Append a pre-publish forecast record to the append-only JSONL log."""
    if slot_type not in ("exploit", "explore"):
        raise ValueError(f"slot_type must be 'exploit' or 'explore', got {slot_type!r}")
    if not (0.0 < float(selection_prob) <= 1.0):
        raise ValueError(f"selection_prob must be in (0, 1], got {selection_prob}")

    ts = posted_at or dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    record = {
        "tweet_id": str(tweet_id),
        "target_id": str(target_id),
        "target_handle": target_handle,
        "predicted_score": round(float(predicted_score), 2),
        "slot_type": slot_type,
        "selection_prob": round(float(selection_prob), 6),
        "candidate_count": int(candidate_count) if candidate_count is not None else None,
        "parent_age_h": round(float(parent_age_h), 4),
        "parent_likes": int(parent_likes),
        "parent_replies": int(parent_replies),
        "parent_followers": int(parent_followers) if parent_followers is not None else None,
        "parent_views": int(parent_views) if parent_views is not None else None,
        "bucket": candidate_bucket(parent_followers, parent_replies),
        "posted_at": ts,
    }
    forecast_log.parent.mkdir(parents=True, exist_ok=True)
    with forecast_log.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")
    return record


def load_forecasts(forecast_log: pathlib.Path = DEFAULT_FORECAST_LOG) -> list[dict]:
    """Load unique pre-publish forecasts, preserving the earliest record per tweet_id."""
    if not forecast_log.exists():
        return []
    seen: set[str] = set()
    rows: list[dict] = []
    for line in forecast_log.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        tid = str(obj.get("tweet_id") or "")
        if not tid or tid in seen:
            continue
        seen.add(tid)
        rows.append(obj)
    return rows


def audit_forecast_rows(
    rows: list[dict],
    *,
    min_maturity_hours: float = MATURITY_HOURS,
    now_utc: dt.datetime | None = None,
) -> dict:
    """Raw-data hygiene audit before computing any out-of-time metrics."""
    now = now_utc or dt.datetime.now(dt.timezone.utc)
    mature = 0
    immature = 0
    missing: Counter[str] = Counter()
    required_keys = (
        "tweet_id",
        "target_id",
        "predicted_score",
        "slot_type",
        "selection_prob",
        "parent_age_h",
        "parent_likes",
        "parent_replies",
        "parent_followers",
        "parent_views",
        "posted_at",
    )
    for r in rows:
        for k in required_keys:
            if r.get(k) is None or r.get(k) == "":
                missing[k] += 1
        ts = _parse_iso_utc(r.get("posted_at"))
        if ts is None:
            missing["valid_posted_at"] += 1
        elif (now - ts).total_seconds() >= min_maturity_hours * 3600.0:
            mature += 1
        else:
            immature += 1
    return {
        "n_total": len(rows),
        "n_mature_ge_24h": mature,
        "n_immature_lt_24h": immature,
        "missing_counts": dict(missing),
    }


def _average_ranks(values: list[float]) -> list[float]:
    n = len(values)
    indexed = sorted(enumerate(values), key=lambda kv: kv[1])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and indexed[j + 1][1] == indexed[i][1]:
            j += 1
        avg_rank = 0.5 * (i + j) + 1.0
        for k in range(i, j + 1):
            ranks[indexed[k][0]] = avg_rank
        i = j + 1
    return ranks


def spearman_rho(xs: list[float], ys: list[float]) -> float | None:
    """Compute tie-aware Spearman rank correlation without external dependencies."""
    if len(xs) != len(ys) or len(xs) < 3:
        return None
    rx = _average_ranks(xs)
    ry = _average_ranks(ys)
    mx = sum(rx) / len(rx)
    my = sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    dx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    dy = math.sqrt(sum((b - my) ** 2 for b in ry))
    if dx == 0.0 or dy == 0.0:
        return None
    return round(num / (dx * dy), 4)


def top_k_precision(predicted: list[float], actual: list[float], frac: float = 0.20) -> float | None:
    """Fraction of top-20% predicted items that land in the top-20% actual outcomes."""
    n = len(predicted)
    if n < 5 or n != len(actual):
        return None
    k = max(1, int(round(n * frac)))
    pred_top = set(sorted(range(n), key=lambda i: (-predicted[i], i))[:k])
    act_top = set(sorted(range(n), key=lambda i: (-actual[i], i))[:k])
    return round(len(pred_top & act_top) / k, 4)


def _atomic_write_json(path: pathlib.Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as tmp:
        json.dump(payload, tmp, indent=2, ensure_ascii=False, allow_nan=False)
        tmp.write("\n")
        tmp_name = tmp.name
    pathlib.Path(tmp_name).replace(path)


def fetch_x_v2_metrics(
    tweet_ids: list[str],
    *,
    xurl_sci_path: pathlib.Path = XURL_SCI_PATH,
    timeout: float = 30.0,
) -> dict[str, dict]:
    """Batch-fetch exact X API v2 metrics (views/bookmarks/likes/replies/retweets/quotes).

    Chunks up to 100 tweet IDs per request via ~/.local/bin/xurl-sci.
    Never coerces missing impression_count/bookmark_count/quote_count to 0.
    """
    unique_ids = list(dict.fromkeys(str(tid).strip() for tid in tweet_ids if str(tid).strip()))
    if not unique_ids:
        return {}

    now_iso = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    env = {**os.environ, "XURL_ALLOW_REASON": "reply_ranker_24h_views"}
    results: dict[str, dict] = {}

    for i in range(0, len(unique_ids), X_V2_BATCH_SIZE):
        chunk = unique_ids[i : i + X_V2_BATCH_SIZE]
        endpoint = f"/2/tweets?ids={','.join(chunk)}&tweet.fields=public_metrics,created_at"
        proc = subprocess.run(
            [str(xurl_sci_path), endpoint],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
        if proc.returncode != 0:
            err_msg = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
            raise RuntimeError(f"xurl-sci failed ({proc.returncode}): {err_msg}")
        payload = json.loads(proc.stdout)
        for tw in payload.get("data") or []:
            if not isinstance(tw, dict) or not tw.get("id"):
                continue
            tid = str(tw["id"])
            pm = tw.get("public_metrics") or {}
            raw_views = pm.get("impression_count")
            raw_bookmarks = pm.get("bookmark_count")
            raw_quotes = pm.get("quote_count")
            results[tid] = {
                "views": int(raw_views) if raw_views is not None else None,
                "bookmarks": int(raw_bookmarks) if raw_bookmarks is not None else None,
                "likes": int(pm.get("like_count") or 0),
                "replies": int(pm.get("reply_count") or 0),
                "retweets": int(pm.get("retweet_count") or 0),
                "quotes": int(raw_quotes) if raw_quotes is not None else None,
                "created_at": tw.get("created_at"),
                "source": "x_v2",
                "fetched_at": now_iso,
            }
    return results


def fetch_x_v2_candidates(
    tweet_ids: list[str],
    *,
    xurl_sci_path: pathlib.Path = XURL_SCI_PATH,
    timeout: float = 30.0,
) -> dict[str, dict]:
    """Batch-fetch candidate tweet + author metadata via X API v2 (up to 100 IDs/call)."""
    unique_ids = list(dict.fromkeys(str(tid).strip() for tid in tweet_ids if str(tid).strip()))
    if not unique_ids:
        return {}

    env = {**os.environ, "XURL_ALLOW_REASON": "reply_ranker_scout_queue"}
    results: dict[str, dict] = {}

    for i in range(0, len(unique_ids), X_V2_BATCH_SIZE):
        chunk = unique_ids[i : i + X_V2_BATCH_SIZE]
        endpoint = (
            f"/2/tweets?ids={','.join(chunk)}"
            "&tweet.fields=public_metrics,created_at,author_id,conversation_id"
            "&expansions=author_id&user.fields=public_metrics,username"
        )
        proc = subprocess.run(
            [str(xurl_sci_path), endpoint],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
        if proc.returncode != 0:
            err_msg = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
            raise RuntimeError(f"xurl-sci failed ({proc.returncode}): {err_msg}")
        payload = json.loads(proc.stdout)
        users = {
            str(u["id"]): u
            for u in ((payload.get("includes") or {}).get("users") or [])
            if isinstance(u, dict) and u.get("id")
        }
        for tw in payload.get("data") or []:
            if not isinstance(tw, dict) or not tw.get("id"):
                continue
            tid = str(tw["id"])
            pm = tw.get("public_metrics") or {}
            author_obj = users.get(str(tw.get("author_id") or "")) or {}
            upm = author_obj.get("public_metrics") or {}
            username = author_obj.get("username")
            raw_views = pm.get("impression_count")
            raw_fol = upm.get("followers_count")
            text = str(tw.get("text") or "")
            conv_id = str(tw.get("conversation_id") or "")
            results[tid] = {
                "tweet_id": tid,
                "author": username,
                "url": f"https://x.com/{username}/status/{tid}" if username else f"https://x.com/i/status/{tid}",
                "created_at": tw.get("created_at"),
                "is_root": (conv_id == tid) if conv_id else True,
                "is_retweet": text.lstrip().startswith("RT @"),
                "text": text,
                "views": int(raw_views) if raw_views is not None else None,
                "likes": int(pm.get("like_count") or 0),
                "replies": int(pm.get("reply_count") or 0),
                "retweets": int(pm.get("retweet_count") or 0),
                "bookmarks": int(pm["bookmark_count"]) if pm.get("bookmark_count") is not None else None,
                "quotes": int(pm["quote_count"]) if pm.get("quote_count") is not None else None,
                "followers": int(raw_fol) if raw_fol is not None else None,
            }
    return results


def fetch_reply_metrics_vxtwitter(tweet_id: str, handle: str = "rpinho_sci", timeout: float = 10.0) -> dict:
    """Fallback live reply metrics via $0 api.vxtwitter.com (preserves views=None if absent)."""
    url = f"https://api.vxtwitter.com/{handle.lstrip('@')}/status/{tweet_id}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        d = json.loads(resp.read().decode("utf-8"))
    raw_views = d.get("views")
    return {
        "views": int(raw_views) if raw_views is not None else None,
        "bookmarks": None,
        "likes": int(d.get("likes") or 0),
        "replies": int(d.get("replies") or 0),
        "retweets": int(d.get("retweets") or 0),
        "quotes": None,
        "source": "vxtwitter",
        "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
    }


def evaluate_outcomes(
    *,
    forecast_log: pathlib.Path = DEFAULT_FORECAST_LOG,
    outcomes_log: pathlib.Path = DEFAULT_OUTCOMES_LOG,
    min_maturity_hours: float = MATURITY_HOURS,
    now_utc: dt.datetime | None = None,
    batch_fetcher: Callable[[list[str]], dict[str, dict]] | None = None,
    fetcher: Callable[[str], dict] | None = None,
    pace_seconds: float = 0.25,
    handle: str = "rpinho_sci",
) -> dict:
    """Evaluate mature (>= 24h) prospective reply forecasts out-of-time.

    Batch-fetches all newly mature unevaluated forecasts in ONE X API v2 `xurl-sci` call
    for exact `impression_count` (views) and `bookmark_count`, falling back to `api.vxtwitter.com`
    only if X v2 fails or omits a tweet. Makes 0 API calls when nothing new has matured.
    Never mutates the append-only forecast log; writes fetched outcomes to `outcomes_log`.
    Flags `ready_for_ml_refit = True` once `n >= 80` mature prospective replies are evaluated.
    """
    now = now_utc or dt.datetime.now(dt.timezone.utc)
    forecasts = load_forecasts(forecast_log)
    hygiene = audit_forecast_rows(forecasts, min_maturity_hours=min_maturity_hours, now_utc=now)

    # Load previously cached outcomes (keyed by tweet_id)
    cached_outcomes: dict[str, dict] = {}
    if outcomes_log.exists():
        for line in outcomes_log.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if obj.get("tweet_id"):
                    cached_outcomes[str(obj["tweet_id"])] = obj
            except json.JSONDecodeError:
                continue

    mature_rows: list[dict] = []
    uncached_rows: list[dict] = []
    for row in forecasts:
        ts = _parse_iso_utc(row.get("posted_at"))
        if ts is None or (now - ts).total_seconds() < min_maturity_hours * 3600.0:
            continue
        mature_rows.append(row)
        tid = str(row["tweet_id"])
        if tid not in cached_outcomes:
            uncached_rows.append(row)

    # Determine fetch strategy:
    # - Default (neither batch_fetcher nor fetcher passed): X v2 batch primary, vxtwitter fallback
    # - Explicit batch_fetcher passed: batch_fetcher primary, fetcher or vxtwitter fallback
    # - Only legacy single-tweet fetcher passed: use fetcher directly without calling real xurl-sci
    use_batch_fn: Callable[[list[str]], dict[str, dict]] | None
    if batch_fetcher is not None:
        use_batch_fn = batch_fetcher
    elif fetcher is None:
        use_batch_fn = fetch_x_v2_metrics
    else:
        use_batch_fn = None

    fallback_fn = fetcher or (lambda tid: fetch_reply_metrics_vxtwitter(tid, handle=handle, timeout=10.0))

    fetch_errors: list[dict] = []
    batch_results: dict[str, dict] = {}
    if uncached_rows and use_batch_fn is not None:
        uncached_ids = [str(r["tweet_id"]) for r in uncached_rows]
        try:
            batch_results = use_batch_fn(uncached_ids) or {}
        except Exception as exc:
            fetch_errors.append({"tweet_id": "batch_x_v2", "error": str(exc)})
            batch_results = {}

    newly_fetched = 0
    n_fetched_x_v2 = 0
    n_fetched_fallback = 0
    for row in uncached_rows:
        tid = str(row["tweet_id"])
        metrics = batch_results.get(tid)
        used_fallback = False
        if metrics is None:
            try:
                metrics = fallback_fn(tid)
                used_fallback = True
                if pace_seconds > 0:
                    time.sleep(pace_seconds)
            except Exception as exc:
                fetch_errors.append({"tweet_id": tid, "error": str(exc)})
                continue

        raw_views = metrics.get("views")
        raw_bookmarks = metrics.get("bookmarks")
        raw_quotes = metrics.get("quotes")
        outcome = {
            "tweet_id": tid,
            "target_id": row.get("target_id"),
            "views": int(raw_views) if raw_views is not None else None,
            "bookmarks": int(raw_bookmarks) if raw_bookmarks is not None else None,
            "likes": int(metrics.get("likes") or 0),
            "replies": int(metrics.get("replies") or 0),
            "retweets": int(metrics.get("retweets") or 0),
            "quotes": int(raw_quotes) if raw_quotes is not None else None,
            "source": metrics.get("source") or ("vxtwitter" if used_fallback else "x_v2"),
            "fetched_at": metrics.get(
                "fetched_at",
                now.isoformat(timespec="seconds").replace("+00:00", "Z"),
            ),
        }
        outcomes_log.parent.mkdir(parents=True, exist_ok=True)
        with outcomes_log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(outcome, sort_keys=True) + "\n")
        cached_outcomes[tid] = outcome
        newly_fetched += 1
        if used_fallback:
            n_fetched_fallback += 1
        else:
            n_fetched_x_v2 += 1

    evaluated: list[dict] = []
    for row in mature_rows:
        tid = str(row["tweet_id"])
        outcome = cached_outcomes.get(tid)
        if outcome is None:
            continue
        eng = outcome["likes"] + 3 * outcome["replies"] + 2 * outcome["retweets"]
        evaluated.append(
            {
                **row,
                "actual_views": outcome.get("views"),
                "actual_bookmarks": outcome.get("bookmarks"),
                "actual_likes": outcome["likes"],
                "actual_replies": outcome["replies"],
                "actual_retweets": outcome["retweets"],
                "actual_quotes": outcome.get("quotes"),
                "actual_engagement": eng,
                "outcome_source": outcome.get("source"),
            }
        )

    # Strict chronological ordering for reporting
    evaluated.sort(key=lambda r: (str(r.get("posted_at") or ""), str(r.get("tweet_id") or "")))

    with_views = [r for r in evaluated if r["actual_views"] is not None]
    preds_v = [float(r["predicted_score"]) for r in with_views]
    views_v = [math.log1p(float(r["actual_views"])) for r in with_views]
    rho_views = spearman_rho(preds_v, views_v)
    top20_views = top_k_precision(preds_v, views_v, frac=0.20)

    preds_all = [float(r["predicted_score"]) for r in evaluated]
    eng_all = [math.log1p(float(r["actual_engagement"])) for r in evaluated]
    rho_eng = spearman_rho(preds_all, eng_all)
    top20_eng = top_k_precision(preds_all, eng_all, frac=0.20)

    n_eval = len(evaluated)
    ready_for_refit = n_eval >= ML_REFIT_MIN_N
    refit_status = (
        f"READY_FOR_ML_REFIT: {n_eval} >= {ML_REFIT_MIN_N} mature prospective replies; "
        "schedule cross-lab-refereed chronological weight refit."
        if ready_for_refit
        else f"COLLECTING_DATA: {n_eval}/{ML_REFIT_MIN_N} mature prospective replies "
        f"({ML_REFIT_MIN_N - n_eval} more needed before ML refit)."
    )

    return {
        "hygiene": hygiene,
        "primary_metric": "log1p(views)",
        "spearman_rho": rho_views,
        "top20_precision": top20_views,
        "n_evaluated": n_eval,
        "n_with_views": len(with_views),
        "newly_fetched": newly_fetched,
        "n_fetched_x_v2": n_fetched_x_v2,
        "n_fetched_vxtwitter_fallback": n_fetched_fallback,
        "fetch_errors": fetch_errors,
        "spearman_rho_views": rho_views,
        "top20_precision_views": top20_views,
        "spearman_rho_engagement": rho_eng,
        "top20_precision_engagement": top20_eng,
        "ready_for_ml_refit": ready_for_refit,
        "ml_refit_threshold": ML_REFIT_MIN_N,
        "refit_status": refit_status,
    }


def _read_json_or_jsonl_rows(path: pathlib.Path) -> list[dict]:
    if not path.exists() or not path.is_file():
        return []
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    if path.suffix == ".jsonl":
        rows: list[dict] = []
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    rows.append(obj)
            except json.JSONDecodeError:
                continue
        return rows
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return []
    if isinstance(payload, list):
        return [r for r in payload if isinstance(r, dict)]
    if isinstance(payload, dict):
        for key in ("candidates", "items", "data", "tweets"):
            if isinstance(payload.get(key), list):
                return [r for r in payload[key] if isinstance(r, dict)]
    return []


def load_hot_watch_candidates(
    hot_watch_source: pathlib.Path | None = DEFAULT_HOT_WATCH_DIR,
    *,
    max_age_hours: float = 6.0,
    now_utc: dt.datetime | None = None,
) -> list[dict]:
    """Read fresh (< max_age_hours) reply candidates from x-hot-watch JSON/JSONL files."""
    if hot_watch_source is None or not hot_watch_source.exists():
        return []
    now = now_utc or dt.datetime.now(dt.timezone.utc)

    files: list[pathlib.Path] = []
    if hot_watch_source.is_file():
        files = [hot_watch_source]
    else:
        for name in ("hot.jsonl", "review.jsonl", "mentions.jsonl"):
            p = hot_watch_source / name
            if p.exists():
                files.append(p)
        for p in sorted(hot_watch_source.glob("*.json")):
            if p not in files:
                files.append(p)

    by_id: dict[str, dict] = {}
    for fp in files:
        for raw in _read_json_or_jsonl_rows(fp):
            tid = str(raw.get("tweet_id") or raw.get("post_id") or raw.get("id") or "").strip()
            if not tid:
                continue
            ts_str = raw.get("created_at") or raw.get("queued_utc") or raw.get("notified_utc") or raw.get("timestamp")
            age_h = raw.get("age_h", raw.get("age_hours"))
            if age_h is None and ts_str:
                parsed = _parse_iso_utc(str(ts_str))
                if parsed is not None:
                    age_h = max(0.0, (now - parsed).total_seconds() / 3600.0)
            if age_h is None or float(age_h) > max_age_hours:
                continue

            cand = dict(raw)
            cand["tweet_id"] = tid
            cand["age_h"] = round(float(age_h), 4)
            cand.setdefault("source_file", fp.name)
            if tid not in by_id:
                by_id[tid] = cand
            else:
                # Merge richer fields without losing existing metrics
                merged = dict(by_id[tid])
                for k, v in cand.items():
                    if merged.get(k) is None and v is not None:
                        merged[k] = v
                by_id[tid] = merged

    candidates = list(by_id.values())
    candidates.sort(key=lambda c: (float(c.get("age_h", 999.0)), str(c.get("tweet_id") or "")))
    return candidates


def build_live_reply_queue(
    *,
    hot_watch_source: pathlib.Path | None = DEFAULT_HOT_WATCH_DIR,
    candidates: list[dict] | None = None,
    output_path: pathlib.Path | None = DEFAULT_REPLY_QUEUE_PATH,
    ledger_path: pathlib.Path | None = DEFAULT_LEDGER,
    forecast_log: pathlib.Path = DEFAULT_FORECAST_LOG,
    max_age_hours: float = 6.0,
    top_k: int = 5,
    max_enrich: int = SCOUT_ENRICH_MAX_CANDIDATES,
    seed: int | None = None,
    now_utc: dt.datetime | None = None,
    enrich_fetcher: Callable[[list[str]], dict[str, dict]] | None = None,
    skip_network: bool = False,
) -> dict:
    """Scout fresh <6h candidates, batch-enrich missing metrics via xurl-sci (<=25), and rank Top K.

    Writes the live ranked Top-K Reply-Guy Queue (3/4 Exploit + 1/4 Explore) to `output_path`.
    """
    now = (now_utc or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    now_iso = now.isoformat(timespec="seconds").replace("+00:00", "Z")

    loaded = (
        [dict(c) for c in candidates]
        if candidates is not None
        else load_hot_watch_candidates(hot_watch_source, max_age_hours=max_age_hours, now_utc=now)
    )
    for c in loaded:
        tid = str(c.get("tweet_id") or c.get("post_id") or c.get("id") or "").strip()
        if tid:
            c["tweet_id"] = tid

    replied_ids = load_replied_ids(ledger_path) if ledger_path is not None else set()
    need_enrich_ids = [
        c["tweet_id"]
        for c in loaded
        if c.get("tweet_id")
        and c["tweet_id"] not in replied_ids
        and (
            c.get("likes") is None
            or c.get("replies") is None
            or c.get("views") is None
            or c.get("followers") is None
            or c.get("is_root") is None
        )
    ]

    enriched_count = 0
    enrich_error: str | None = None
    enrich_skipped_over_cap = 0
    if not skip_network and need_enrich_ids:
        if len(need_enrich_ids) <= max_enrich:
            to_enrich = need_enrich_ids
        else:
            to_enrich = need_enrich_ids[:max_enrich]
            enrich_skipped_over_cap = len(need_enrich_ids) - max_enrich
        efn = enrich_fetcher or fetch_x_v2_candidates
        try:
            enriched_map = efn(to_enrich) or {}
            for c in loaded:
                tid = c.get("tweet_id")
                if tid in enriched_map:
                    em = enriched_map[tid]
                    for k, v in em.items():
                        if v is not None:
                            c[k] = v
                    created_ts = _parse_iso_utc(c.get("created_at"))
                    if created_ts is not None:
                        c["age_h"] = round(max(0.0, (now - created_ts).total_seconds() / 3600.0), 4)
                    enriched_count += 1
        except Exception as exc:
            enrich_error = str(exc)

    prior = load_forecasts(forecast_log)
    recent_buckets = [r["bucket"] for r in reversed(prior[-EXPLORE_HISTORY_WINDOW:]) if r.get("bucket")]
    selected, rejected = select_reply_queue(
        loaded,
        ledger_path=ledger_path,
        recent_buckets=recent_buckets,
        start_slot_index=len(prior),
        seed=seed,
        max_slots=top_k,
    )

    queue_rows = []
    for item in selected:
        tid = str(item.get("tweet_id") or "")
        author = item.get("author") or item.get("handle")
        url = item.get("url") or (f"https://x.com/{author}/status/{tid}" if author else f"https://x.com/i/status/{tid}")
        queue_rows.append(
            {
                "rank": item["rank"],
                "tweet_id": tid,
                "author": author,
                "url": url,
                "predicted_score": item["predicted_score"],
                "slot_type": item["slot_type"],
                "selection_prob": item["selection_prob"],
                "candidate_count": item["candidate_count"],
                "bucket": item["bucket"],
                "age_h": round(float(item.get("age_h", item.get("age_hours", 0.0))), 2),
                "likes": int(item.get("likes") or 0),
                "replies": int(item.get("replies") or 0),
                "views": item.get("views"),
                "followers": item.get("followers"),
                "score_breakdown": item["score_breakdown"],
                "text_snippet": str(item.get("text") or "")[:140],
            }
        )

    payload = {
        "updated_at_utc": now_iso,
        "source": str(hot_watch_source) if hot_watch_source is not None else "inline_candidates",
        "max_age_hours": max_age_hours,
        "top_k": top_k,
        "candidates_loaded": len(loaded),
        "candidates_enriched": enriched_count,
        "enrich_skipped_over_cap": enrich_skipped_over_cap,
        "enrich_error": enrich_error,
        "eligible_count": len(loaded) - len(rejected),
        "rejected_count": len(rejected),
        "queue": queue_rows,
        "rejected_sample": [
            {
                "tweet_id": r.get("tweet_id"),
                "author": r.get("author"),
                "reasons": r.get("rejection_reasons", []),
            }
            for r in rejected[:10]
        ],
    }
    if output_path is not None:
        _atomic_write_json(output_path, payload)
    return payload


def audit_ledger_cold_replies(
    ledger_path: pathlib.Path = DEFAULT_LEDGER,
    *,
    now_utc: dt.datetime | None = None,
) -> dict:
    """Raw-data hygiene audit of historical @rpinho_sci cold replies in the ledger."""
    now = now_utc or dt.datetime.now(dt.timezone.utc)
    data = json.loads(ledger_path.read_text(encoding="utf-8"))
    tweets = data.get("tweets", []) if isinstance(data, dict) else data
    own_ids = {str(t.get("id") or t.get("tweet_id")) for t in tweets if t.get("id") or t.get("tweet_id")}

    def _rto(t: dict) -> str | None:
        if t.get("reply_to"):
            return str(t["reply_to"])
        if t.get("in_reply_to"):
            return str(t["in_reply_to"])
        for r in t.get("referenced_tweets") or []:
            if r.get("type") == "replied_to" and r.get("id"):
                return str(r["id"])
        return None

    cold: list[dict] = []
    for t in tweets:
        tid = str(t.get("id") or t.get("tweet_id") or "")
        rto = _rto(t)
        uid = str(t.get("in_reply_to_user_id") or "")
        if tid and (rto or uid) and uid != SELF_USER_ID and not (rto and rto in own_ids):
            cold.append(t)

    mature = 0
    missing: Counter[str] = Counter()
    for t in cold:
        ts = _parse_iso_utc(t.get("created_at") or t.get("posted_at") or t.get("timestamp"))
        if ts is None:
            missing["created_at"] += 1
        elif (now - ts).total_seconds() >= MATURITY_HOURS * 3600.0:
            mature += 1
        pm = t.get("public_metrics") or {}
        for k in ("impression_count", "like_count", "reply_count", "retweet_count"):
            if pm.get(k) is None:
                missing[f"public_metrics.{k}"] += 1
        if not _rto(t):
            missing["replied_to_id"] += 1

    return {
        "n_ledger_total": len(tweets),
        "n_total": len(cold),
        "n_mature_ge_24h": mature,
        "missing_counts": dict(missing),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic Wave 4 Cold-Reply Ranker + Closed-Loop 24h Evaluator (0-LLM)"
    )
    parser.add_argument("--rank", type=str, help="Path to candidate JSON list (or '-' for stdin)")
    parser.add_argument("--max-slots", type=int, default=None, help="Maximum ranked slots to emit")
    parser.add_argument("--seed", type=int, default=None, help="Optional RNG seed for explore slots")
    parser.add_argument("--ledger", type=pathlib.Path, default=DEFAULT_LEDGER)
    parser.add_argument("--forecast-log", type=pathlib.Path, default=DEFAULT_FORECAST_LOG)
    parser.add_argument("--outcomes-log", type=pathlib.Path, default=DEFAULT_OUTCOMES_LOG)
    parser.add_argument("--evaluate-outcomes", action="store_true", help="Evaluate >=24h logged forecasts via batched X v2 (vxtwitter fallback)")
    parser.add_argument("--scout-queue", action="store_true", help="Build live Top-K Reply-Guy Queue from x-hot-watch JSON")
    parser.add_argument("--hot-watch-source", type=pathlib.Path, default=DEFAULT_HOT_WATCH_DIR)
    parser.add_argument("--queue-out", type=pathlib.Path, default=DEFAULT_REPLY_QUEUE_PATH)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--skip-network", action="store_true", help="Skip X v2 enrichment in --scout-queue")
    parser.add_argument("--audit-ledger", action="store_true", help="Print raw-data hygiene audit of ledger cold replies")
    parser.add_argument("--log-forecast", action="store_true", help="Log a single pre-publish forecast record")
    parser.add_argument("--tweet-id")
    parser.add_argument("--target-id")
    parser.add_argument("--target-handle")
    parser.add_argument("--predicted-score", type=float)
    parser.add_argument("--slot-type", choices=["exploit", "explore"], default="exploit")
    parser.add_argument("--selection-prob", type=float, default=1.0)
    parser.add_argument("--parent-age-h", type=float)
    parser.add_argument("--parent-likes", type=int)
    parser.add_argument("--parent-replies", type=int)
    parser.add_argument("--parent-followers", type=int, default=None)
    parser.add_argument("--parent-views", type=int, default=None)
    parser.add_argument("--posted-at", default=None)
    args = parser.parse_args(argv)

    if args.audit_ledger:
        print(json.dumps(audit_ledger_cold_replies(args.ledger), indent=2))
        return 0

    if args.log_forecast:
        rec = log_forecast(
            tweet_id=args.tweet_id,
            target_id=args.target_id,
            target_handle=args.target_handle,
            predicted_score=args.predicted_score,
            slot_type=args.slot_type,
            selection_prob=args.selection_prob,
            parent_age_h=args.parent_age_h,
            parent_likes=args.parent_likes,
            parent_replies=args.parent_replies,
            parent_followers=args.parent_followers,
            parent_views=args.parent_views,
            posted_at=args.posted_at,
            forecast_log=args.forecast_log,
        )
        print(json.dumps(rec, indent=2))
        return 0

    if args.evaluate_outcomes:
        report = evaluate_outcomes(
            forecast_log=args.forecast_log,
            outcomes_log=args.outcomes_log,
        )
        print(json.dumps(report, indent=2))
        return 0

    if args.scout_queue:
        queue_doc = build_live_reply_queue(
            hot_watch_source=args.hot_watch_source,
            output_path=args.queue_out,
            ledger_path=args.ledger,
            forecast_log=args.forecast_log,
            top_k=args.top_k,
            seed=args.seed,
            skip_network=args.skip_network,
        )
        print(json.dumps(queue_doc, indent=2))
        return 0

    if args.rank:
        raw_text = sys.stdin.read() if args.rank == "-" else pathlib.Path(args.rank).read_text(encoding="utf-8")
        candidates = json.loads(raw_text)
        prior = load_forecasts(args.forecast_log)
        recent_buckets = [r["bucket"] for r in reversed(prior[-EXPLORE_HISTORY_WINDOW:]) if r.get("bucket")]
        selected, rejected = select_reply_queue(
            candidates,
            ledger_path=args.ledger,
            recent_buckets=recent_buckets,
            start_slot_index=len(prior),
            seed=args.seed,
            max_slots=args.max_slots,
        )
        print(json.dumps({"selected": selected, "rejected": rejected}, indent=2))
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
