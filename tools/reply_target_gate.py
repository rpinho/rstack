#!/usr/bin/env python3
"""Deterministic Wave-4 Cold-Reply Target Gate (0-LLM).

Enforces empirical X cold-reply target thresholds directly in code before any
reply target can be queued or scheduled:
  - Must be a root post (not a nested reply)
  - Live views >= 10,000 (configurable via --min-views)
  - Age <= 6 hours by default for Wave-4 sweet spot (configurable via --max-age-hours)
  - Views-per-reply >= 250 (configurable via --min-vpr)

Exit 0 = PASS, Exit 1 = FAIL (blocked), Exit 2 = fetch/usage error.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import urllib.request
from email.utils import parsedate_to_datetime


TWEET_RE = re.compile(r"(?:x\.com|twitter\.com)/([^/]+)/status/(\d+)")


def parse_tweet_url(url_or_id: str) -> tuple[str, str]:
    m = TWEET_RE.search(url_or_id)
    if m:
        return m.group(1), m.group(2)
    if url_or_id.isdigit():
        return "i", url_or_id
    raise ValueError(f"Unrecognized tweet URL or ID: {url_or_id}")


def fetch_fxtwitter(user: str, tid: str, timeout: int = 15) -> dict:
    url = f"https://api.fxtwitter.com/{user}/status/{tid}"
    req = urllib.request.Request(url, headers={"User-Agent": "rstack-reply-target-gate/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "tweet" not in data:
        raise RuntimeError(f"Unexpected fxtwitter payload for {tid}")
    return data["tweet"]


def evaluate_target(
    tweet: dict,
    *,
    min_views: int = 10_000,
    max_age_hours: float = 6.0,
    min_vpr: float = 250.0,
    now_utc: dt.datetime | None = None,
) -> tuple[bool, list[str], dict]:
    now = now_utc or dt.datetime.now(dt.timezone.utc)
    views = tweet.get("views")
    replies = tweet.get("replies") or 0
    likes = tweet.get("likes") or 0
    followers = (tweet.get("author") or {}).get("followers") or 0
    screen_name = (tweet.get("author") or {}).get("screen_name") or "?"
    replying_to = tweet.get("replying_to") or tweet.get("replying_to_status")

    created_raw = tweet.get("created_at")
    age_hours = None
    if created_raw:
        created_dt = parsedate_to_datetime(created_raw)
        if created_dt.tzinfo is None:
            created_dt = created_dt.replace(tzinfo=dt.timezone.utc)
        age_hours = (now - created_dt.astimezone(dt.timezone.utc)).total_seconds() / 3600.0

    vpr = (views / max(replies, 1)) if isinstance(views, (int, float)) else 0.0
    failures: list[str] = []

    if replying_to:
        failures.append(f"NOT_ROOT_POST (replying_to={replying_to})")
    if not isinstance(views, (int, float)) or views < min_views:
        failures.append(f"LOW_VIEWS (views={views} < {min_views})")
    if age_hours is not None and age_hours > max_age_hours:
        failures.append(f"STALE_TARGET (age={age_hours:.1f}h > {max_age_hours:.1f}h)")
    if isinstance(views, (int, float)) and views >= min_views and vpr < min_vpr:
        failures.append(f"CROWDED_THREAD (views_per_reply={vpr:.0f} < {min_vpr:.0f})")

    summary = {
        "screen_name": screen_name,
        "views": views,
        "likes": likes,
        "replies": replies,
        "followers": followers,
        "age_hours": round(age_hours, 2) if age_hours is not None else None,
        "views_per_reply": round(vpr, 1),
    }
    return len(failures) == 0, failures, summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic Wave-4 cold-reply target gate")
    parser.add_argument("targets", nargs="+", help="One or more X tweet URLs or numeric IDs")
    parser.add_argument("--min-views", type=int, default=10_000)
    parser.add_argument("--max-age-hours", type=float, default=6.0)
    parser.add_argument("--min-vpr", type=float, default=250.0)
    args = parser.parse_args(argv)

    all_ok = True
    for raw in args.targets:
        try:
            user, tid = parse_tweet_url(raw)
            tweet = fetch_fxtwitter(user, tid)
        except Exception as exc:
            print(f"ERROR {raw}: {exc}", file=sys.stderr)
            return 2
        ok, failures, s = evaluate_target(
            tweet,
            min_views=args.min_views,
            max_age_hours=args.max_age_hours,
            min_vpr=args.min_vpr,
        )
        tag = "PASS" if ok else "FAIL"
        print(
            f"{tag} @{s['screen_name']} ({tid}) | views={s['views']} | likes={s['likes']} | "
            f"replies={s['replies']} | vpr={s['views_per_reply']} | age={s['age_hours']}h"
        )
        if not ok:
            all_ok = False
            for f in failures:
                print(f"  - {f}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
