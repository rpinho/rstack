#!/usr/bin/env python3
"""Offline replay of X root impressions, with optional cached later public snapshots."""
import argparse
import json
import math
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median

if __package__:
    from . import backlog_ranker as ranker
else:
    import backlog_ranker as ranker

START = "2026-12-07"
PSEUDO_POSTS = 5


@dataclass
class Row:
    item: dict
    views: int
    likes: int
    matched: bool


def ranks(values):
    groups = defaultdict(list)
    for i, value in enumerate(values):
        groups[value].append(i)
    result = [0] * len(values)
    offset = 0
    for value in sorted(groups):
        group = groups[value]
        for i in group:
            result[i] = offset + (len(group) + 1) / 2
        offset += len(group)
    return result


def spearman(x, y):
    if not x or len(x) != len(y):
        raise ValueError("Expected paired observations")
    center = (len(x) + 1) / 2
    a = [v - center for v in ranks(x)]
    b = [v - center for v in ranks(y)]
    denom = math.sqrt(sum(v * v for v in a) * sum(v * v for v in b))
    return sum(i * j for i, j in zip(a, b)) / denom if denom else None


def log_fit(rows):
    logs = defaultdict(list)
    for row in rows:
        value = math.log10(max(1, row.views))
        logs["pooled"].append(value)
        logs[ranker.x_genre(row.item)].append(value)
    pooled = mean(logs["pooled"])

    def scale(values):
        estimate = (sum(values) + PSEUDO_POSTS * pooled) / (len(values) + PSEUDO_POSTS)
        return round(max(0, min(100, (estimate - 2) * 100 / 3)), 5)

    return {k: scale(v) for k, v in sorted(logs.items())}


def tier(views):
    """Midpoints of the five view bands in the pre-calibration backlog."""
    for cutoff, score in ((100000, 95), (10000, 77.5), (2000, 55), (500, 30)):
        if views >= cutoff:
            return score
    return 7.5


def fit(rows):
    groups = defaultdict(list)
    for row in rows:
        value = tier(row.views)
        groups["pooled"].append(value)
        groups[ranker.x_genre(row.item)].append(value)
    pooled = mean(groups["pooled"])
    return {k: round((sum(v) + PSEUDO_POSTS * pooled) / (len(v) + PSEUDO_POSTS), -1)
            for k, v in sorted(groups.items())}


def evaluate(rows, training=None):
    """Pool one held-out prediction per root. External rows use a single earlier fit."""
    external = (fit(training), log_fit(training)) if training is not None else None
    result = []
    for i, row in enumerate(rows):
        if external:
            priors, logs = external
        else:
            train = rows[:i] + rows[i+1:]
            priors, logs = fit(train), log_fit(train)
        genre = ranker.x_genre(row.item)
        result.append(dict(genre=genre, matched=row.matched, views=row.views, likes=row.likes,
                           old=ranker.heuristic_x_score(row.item),
                           log=ranker.compute_x_score(row.item, logs),
                           prior=priors.get(genre, priors["pooled"]),
                           new=ranker.compute_x_score(row.item, priors)))
    return result


def status_id(url):
    match = re.search(r"/status/(\d+)", url or "")
    return match.group(1) if match else None


def observations(ledger, backlog, cache=None):
    published = {}
    for item in backlog["items"]:
        key = status_id(item.get("published_url"))
        if key and item.get("status") == "PUBLISHED":
            published[key] = item
    native, later, refreshed = [], [], []
    seen, captions = set(), set()
    account = ledger["account"].lstrip("@").lower()

    def observation(key, text, views, likes):
        if key in seen or not text or not all(type(v) is int and v >= 0 for v in (views, likes)):
            return
        caption = re.sub(r"https?://\S+", "", text).strip()[:140]
        if not caption or caption in captions:
            return
        seen.add(key)
        captions.add(caption)
        item = ranker.auto_score_item(dict(published.get(key, {"title": text})))
        return Row(item, views, likes, key in published)

    def cached(path):
        try:
            return json.loads(path.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def extra(key):
        if not cache or not key or not key.isdigit():
            return None
        path = cache / ("fx" + key + ".json")
        tweet = cached(path).get("tweet")
        if (tweet and str(tweet.get("id")) == key
                and tweet.get("author", {}).get("screen_name", "").lower() == account
                and not tweet.get("replying_to_status") and not tweet.get("reposted_by")
                and not tweet.get("quote")
                and all(type(tweet.get(k)) is int and tweet[k] >= 0 for k in ("views", "likes"))):
            return tweet

    last_native = max((p.get("created_at", "") for p in ledger["tweets"] if p.get("public_metrics")), default="")
    for post in sorted(ledger["tweets"], key=lambda p: p.get("created_at") or ""):
        key, metrics = post.get("id"), post.get("public_metrics")
        if not key or not metrics or post["created_at"][:10] < START:
            continue
        if post.get("conversation_id") != key or post.get("referenced_tweets") or post.get("in_reply_to_user_id"):
            continue
        row = observation(key, post["text"], metrics.get("impression_count"), metrics.get("like_count"))
        if row:
            native.append(row)
            new = extra(key)
            if new and new["views"] > row.views:
                row = Row(row.item, new["views"], new["likes"], row.matched)
            refreshed.append(row)

    if cache:
        for post in ledger["tweets"] + ledger.get("posts", []):
            if post.get("conversation_id") or post.get("is_reply") or post.get("in_reply_to"):
                continue
            kind = post.get("type") or post.get("kind")
            if kind not in (None, "post", "root", "launch_root"):
                continue
            key = status_id(post.get("post1_url") or post.get("url"))
            if not key or key in seen:
                continue
            tweet = extra(key)
            if not tweet or not tweet.get("created_timestamp"):
                continue
            posted = datetime.fromtimestamp(tweet["created_timestamp"], timezone.utc)
            if posted.isoformat()[:19] <= last_native[:19] or posted.date().isoformat() < START:
                continue
            meta = cached(cache / (key + ".json"))
            if (str(meta.get("tweetID")) == key == str(meta.get("conversationID"))
                    and meta["user_screen_name"].lower() == account and not meta.get("qrt")
                    and not meta.get("retweet") and not meta.get("replyingToID")):
                row = observation(key, tweet["text"], tweet["views"], tweet.get("likes"))
                if row:
                    later.append(row)
    return native, later, refreshed


def report(label, results):
    def rho(x, y):
        r = spearman([row[x] for row in results], [row[y] for row in results])
        return "n/a" if r is None else f"{r:+.3f}"

    if results:
        print(f"| {label} | {len(results)} | " + " | ".join(
            rho(x, y) for y in ("views", "likes") for x in ("old", "log", "prior", "new")) + " |")


def summary(rows):
    print("| Genre | n | Median views | Mean views | Median likes | Mean likes | Median old | Median new |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|")
    for genre in sorted({row["genre"] for row in rows}):
        group = [r for r in rows if r["genre"] == genre]
        fields = [(median, "views"), (mean, "views"), (median, "likes"), (mean, "likes"),
                  (median, "old"), (median, "new")]
        print(f"| {genre} | {len(group)} | " + " | ".join(
            f"{stat(r[k] for r in group):,.1f}" for stat, k in fields) + " |")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=ranker.STATE)
    parser.add_argument("--ledger", type=Path, help="Published ledger if the state directory contains several")
    parser.add_argument("--cache", type=Path, help="Optional local public API cache")
    args = parser.parse_args()
    ledgers = [args.ledger] if args.ledger else list(args.state.glob("*_published_ledger.json"))
    if len(ledgers) != 1:
        parser.error("Specify one published ledger with --ledger")
    ledger = json.loads(ledgers[0].read_text())
    backlog = json.loads((args.state / "publish_backlog.json").read_text())
    native, later, refreshed = observations(ledger, backlog, args.cache)
    if len(native) < 2:
        raise SystemExit("Need at least two eligible roots")
    loo = evaluate(refreshed)
    print("| Split | n | Views old | Log | Tier | New | Likes old | Log | Tier | New |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    if refreshed != native:
        report("Native LOO", evaluate(native))
    report("LOO", loo)
    report("URL matches", [r for r in loo if r["matched"]])
    if len(refreshed) > 2:
        trimmed = refreshed.copy()
        trimmed.remove(max(trimmed, key=lambda r: r.views))
        report("Without largest", evaluate(trimmed))
    report("Reconstructed", [r for r in loo if not r["matched"]])
    if later:
        future = evaluate(later, refreshed)
        combined = evaluate(refreshed + later)
        report("Combined LOO", combined)
        report("Combined URL matches", [r for r in combined if r["matched"]])
        direct = [r for r in refreshed + later if r.matched]
        if len(direct) >= 2:
            report("Fit and test only URL matches", evaluate(direct))
        report("Later", future)
        report("Later URL matches", [r for r in future if r["matched"]])
    print()
    summary(loo)
    if later:
        print("\nLater snapshots\n")
        summary(future)
    print("\nUpdated impressions", sum(a != b for a, b in zip(native, refreshed)))
    print("X_PRIORS =", fit(refreshed))
    print("Matches deployed priors", fit(refreshed) == ranker.X_PRIORS)


if __name__ == "__main__":
    main()
