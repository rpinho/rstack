#!/usr/bin/env python3
"""Deterministic Wave 4 Cold-Reply Target Gate (0-LLM).

Enforces the empirical Wave 4 reply sweet spot (N=2,103 cold replies, 83 KOLs):
  - Must be a root post (not a nested reply; 3.27x lift for roots vs nested).
  - Age <= max_age_hours (default 6.0h; <60m ideal).
  - Replies <= max_replies (default 50; 10-50 replies = 5.5x vs 200+).
  - Must not already be replied to in the ledger.

Exit 0 = PASS, Exit 1 = FAIL.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys
import urllib.request

DEFAULT_LEDGER = pathlib.Path.home() / "dev/ai-research-tools/state/rpinho_sci_published_ledger.json"
USER_AGENT = "rstack-reply-target-gate/1.0"


def evaluate_target(
    *,
    tweet_id: str,
    age_hours: float,
    replies: int,
    is_root: bool,
    likes: int | None = None,
    replied_ids: set[str] | None = None,
    max_age_hours: float = 6.0,
    max_replies: int = 50,
    min_likes: int = 10,
) -> tuple[bool, list[str]]:
    failures: list[str] = []
    if not is_root:
        failures.append(f"NOT_ROOT_POST ({tweet_id}; Wave 4 requires root posts for 3.27x lift)")
    if age_hours > max_age_hours:
        failures.append(f"TOO_OLD ({age_hours:.1f}h > {max_age_hours:.1f}h Wave 4 cap)")
    if replies > max_replies:
        failures.append(f"TOO_MANY_REPLIES ({replies} > {max_replies} Wave 4 sweet spot)")
    if likes is not None and likes < min_likes:
        failures.append(f"TOO_LOW_TRACTION (likes={likes} < {min_likes} Wave 4 minimum traction floor)")
    if replied_ids and str(tweet_id) in replied_ids:
        failures.append(f"ALREADY_REPLIED ({tweet_id})")
    return len(failures) == 0, failures


def load_replied_ids(ledger_path: pathlib.Path) -> set[str]:
    if not ledger_path.exists():
        return set()
    data = json.loads(ledger_path.read_text(encoding="utf-8"))
    rows = []
    if isinstance(data, dict):
        for k in ("posts", "tweets"):
            if isinstance(data.get(k), list):
                rows.extend(data[k])
    elif isinstance(data, list):
        rows = data
    out: set[str] = set()
    for r in rows:
        for k in ("reply_to", "in_reply_to"):
            if r.get(k) is not None:
                out.add(str(r[k]))
    return out


def fetch_vxtwitter(handle: str, tweet_id: str) -> dict:
    url = f"https://api.vxtwitter.com/{handle.lstrip('@')}/status/{tweet_id}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Wave 4 cold-reply target gate (<6h, <=50 replies, root only)")
    parser.add_argument("handle", help="Target X handle (with or without @)")
    parser.add_argument("tweet_id", help="Target tweet ID")
    parser.add_argument("--max-age-hours", type=float, default=6.0)
    parser.add_argument("--max-replies", type=int, default=50)
    parser.add_argument("--min-likes", type=int, default=10)
    parser.add_argument("--ledger", type=pathlib.Path, default=DEFAULT_LEDGER)
    args = parser.parse_args(argv)

    d = fetch_vxtwitter(args.handle, args.tweet_id)
    now = dt.datetime.now(dt.timezone.utc).timestamp()
    age_h = (now - float(d.get("date_epoch", 0))) / 3600.0
    replies = int(d.get("replies") or 0)
    likes = int(d.get("likes") or 0)
    is_root = d.get("replyingToID") is None
    ok, failures = evaluate_target(
        tweet_id=args.tweet_id,
        age_hours=age_h,
        replies=replies,
        is_root=is_root,
        likes=likes,
        replied_ids=load_replied_ids(args.ledger),
        max_age_hours=args.max_age_hours,
        max_replies=args.max_replies,
        min_likes=args.min_likes,
    )
    if ok:
        print(f"PASS @{args.handle.lstrip('@')}/{args.tweet_id} (age={age_h:.1f}h, likes={likes}, replies={replies}, root=True)")
        return 0
    for f in failures:
        print(f"FAIL: {f}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
