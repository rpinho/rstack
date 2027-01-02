#!/usr/bin/env python3
"""Strict chronological forward-chaining backtest for Backlog Ranker (0-fit X + clean IG Reels & TikTok)."""
import argparse
import json
import math
import re
import urllib.request
from collections import Counter, defaultdict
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
MIN_MATURITY_DAYS = 7
ZERNIO_CACHE_PATH = ranker.STATE / "zernio_historical_metrics.json"
ZERNIO_ENV_PATH = Path.home() / ".config/instagram/zernio.env"


@dataclass
class Row:
    item: dict
    views: int
    likes: int
    matched: bool
    bookmarks: int = 0
    retweets: int = 0
    replies: int = 0
    quotes: int = 0
    qt_follower_weight: float = 1.0
    created_at: str = ""


def parse_iso_utc(ts):
    """Parse ISO-8601 string or epoch seconds into a timezone-aware UTC datetime, or None."""
    if ts is None or ts == "":
        return None
    if isinstance(ts, (int, float)):
        return datetime.fromtimestamp(float(ts), timezone.utc)
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def is_mature(ts, now=None, min_age_days=MIN_MATURITY_DAYS):
    """Return True if timestamp is at least `min_age_days` old (or absent in synthetic rows)."""
    if not ts:
        return True
    dt = parse_iso_utc(ts)
    if dt is None:
        return True
    ref = parse_iso_utc(now) if now is not None and not isinstance(now, datetime) else (now or datetime.now(timezone.utc))
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    return (ref - dt).total_seconds() >= float(min_age_days) * 86400.0


def parse_is_ai_generated(raw_post):
    """Parse Zernio `isAiGenerated` strictly: missing/None stays None (never silently False)."""
    if not isinstance(raw_post, dict):
        return None
    for key in ("isAiGenerated", "is_ai_generated"):
        if key in raw_post and raw_post[key] is not None:
            return bool(raw_post[key])
    return None


def is_ig_reel(post):
    """Return True iff `post` is a clean Instagram Reel (strictly `/reel/` URL, never `/stories/`)."""
    if not isinstance(post, dict):
        return False
    if str(post.get("platform") or "").lower() != "instagram":
        return False
    url = str(post.get("url") or post.get("platformPostUrl") or "").lower()
    mtype = str(post.get("media_type") or post.get("mediaType") or post.get("mediaProductType") or "").lower()
    if "/stories/" in url or mtype in ("story", "stories"):
        return False
    if url and "/reel/" not in url:
        return False
    return True


def filter_mature_rows(rows, now=None, min_age_days=MIN_MATURITY_DAYS):
    """Exclude rows younger than `min_age_days` from backtest metrics."""
    return [r for r in rows if is_mature(r.created_at, now=now, min_age_days=min_age_days)]


def filter_video_posts(posts, platform, now=None, min_age_days=MIN_MATURITY_DAYS):
    """Filter Zernio video posts by platform, quarantining IG `/stories/` and `< min_age_days` immature rows."""
    plat = str(platform or "").lower()
    out = []
    for p in posts:
        if not isinstance(p, dict):
            continue
        if str(p.get("platform") or "").lower() != plat:
            continue
        if plat == "instagram" and not is_ig_reel(p):
            continue
        if not is_mature(p.get("published_at") or p.get("publishedAt"), now=now, min_age_days=min_age_days):
            continue
        out.append(p)
    return out


def heavy_ranker_target(views, likes=0, bookmarks=0, retweets=0, replies=0, quotes=0, qt_follower_weight=1.0):
    """Multi-action quality-adjusted reach composite for X evaluation."""
    qt_proxy = max(0.0, float(quotes) * max(0.0, float(qt_follower_weight)))
    return (
        math.log1p(max(0, views))
        + 0.35 * math.log1p(max(0, likes))
        + 0.60 * math.log1p(max(0, bookmarks))
        + 0.50 * math.log1p(max(0, retweets))
        + 0.25 * math.log1p(max(0, replies))
        + 0.40 * math.log1p(qt_proxy)
    )


def row_heavy_target(row):
    return heavy_ranker_target(
        row.views,
        row.likes,
        row.bookmarks,
        row.retweets,
        row.replies,
        row.quotes,
        row.qt_follower_weight,
    )


def zernio_multi_action_target(views, likes=0, shares=0, comments=0, saves=0):
    """Multi-action quality-adjusted composite for IG Reels and TikTok evaluation."""
    return (
        math.log1p(max(0, views))
        + 0.35 * math.log1p(max(0, likes))
        + 0.75 * math.log1p(max(0, shares))
        + 0.45 * math.log1p(max(0, comments))
        + 0.40 * math.log1p(max(0, saves))
    )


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


def legacy_tier75_score(item, priors):
    prior = priors.get(ranker.x_genre(item), priors["pooled"])
    return round(0.75 * prior + 0.25 * ranker.heuristic_x_score(item), 1)


def evaluate(rows, training=None, now=None, min_age_days=MIN_MATURITY_DAYS):
    """Evaluate 0-fit X score alongside reference baselines (strictly mature rows)."""
    eligible = filter_mature_rows(rows, now=now, min_age_days=min_age_days)
    external = (fit(training), log_fit(training)) if training is not None else None
    result = []
    for i, row in enumerate(eligible):
        if external:
            priors, logs = external
        else:
            train = eligible[:i] + eligible[i + 1 :]
            priors = fit(train) if train else {"pooled": 50.0}
            logs = log_fit(train) if train else {"pooled": 50.0}
        genre = ranker.x_genre(row.item)
        result.append(
            dict(
                genre=genre,
                matched=row.matched,
                views=row.views,
                likes=row.likes,
                heavy=row_heavy_target(row),
                old=ranker.heuristic_x_score(row.item),
                log=legacy_tier75_score(row.item, logs),
                prior=priors.get(genre, priors["pooled"]),
                tier75=legacy_tier75_score(row.item, priors),
                new=ranker.compute_x_score(row.item),
            )
        )
    return result


def evaluate_forward(rows, min_train=1, now=None, min_age_days=MIN_MATURITY_DAYS):
    """Strict chronological forward-chaining evaluation: row `t` only sees `rows[:t]`."""
    eligible = filter_mature_rows(rows, now=now, min_age_days=min_age_days)
    result = []
    for t in range(max(1, min_train), len(eligible)):
        train = eligible[:t]
        row = eligible[t]
        priors = fit(train)
        genre = ranker.x_genre(row.item)
        result.append(
            dict(
                index=t,
                created_at=row.created_at,
                genre=genre,
                matched=row.matched,
                views=row.views,
                likes=row.likes,
                heavy=row_heavy_target(row),
                old=ranker.heuristic_x_score(row.item),
                prior=priors.get(genre, priors["pooled"]),
                new=ranker.compute_x_score(row.item),
            )
        )
    return result


def evaluate_video(posts, platform, now=None, min_age_days=MIN_MATURITY_DAYS):
    """Evaluate clean IG Reels (/reel/ only) or TikTok mature posts using 0-fit visual_cinema tie-breaker."""
    sub = filter_video_posts(posts, platform, now=now, min_age_days=min_age_days)
    results = []
    for post in sub:
        it = ranker.auto_score_item({"title": post.get("content", "")})
        pred = (
            ranker.compute_ig_reels_score(it)
            if platform == "instagram"
            else ranker.compute_tiktok_score(it)
        )
        multi = zernio_multi_action_target(
            post.get("views", 0),
            post.get("likes", 0),
            post.get("shares", 0),
            post.get("comments", 0),
            post.get("saves", 0),
        )
        results.append(
            {
                "id": post.get("id", ""),
                "published_at": post.get("published_at", ""),
                "genre": ranker.x_genre(it),
                "views": int(post.get("views", 0)),
                "likes": int(post.get("likes", 0)),
                "shares": int(post.get("shares", 0)),
                "comments": int(post.get("comments", 0)),
                "is_ai_generated": parse_is_ai_generated(post),
                "multi": multi,
                "heur": pred,
                "new": pred,
            }
        )
    return results


def fetch_zernio_metrics(env_path=ZERNIO_ENV_PATH, out_path=ZERNIO_CACHE_PATH):
    """Fetch historical IG Reels & TikTok analytics from Zernio, quarantining IG Stories."""
    env = {}
    for line in Path(env_path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    base = env["ZERNIO_API_BASE"].rstrip("/")
    api_key = env["ZERNIO_API_KEY"]
    all_posts = []
    page = 1
    while True:
        url = f"{base}/analytics?limit=100&page={page}"
        req = urllib.request.Request(
            url,
            headers={"Authorization": f"Bearer {api_key}", "User-Agent": "rstack-ranker/4.0"},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        posts = data.get("posts") or []
        all_posts.extend(posts)
        pag = data.get("pagination") or {}
        if page >= int(pag.get("pages") or 1) or not posts:
            break
        page += 1

    clean = []
    quarantined_stories = []
    for p in all_posts:
        if p.get("status") != "published":
            continue
        plat = (p.get("platform") or "").lower()
        if plat not in ("instagram", "tiktok"):
            continue
        an = p.get("analytics") or {}
        row = {
            "id": p.get("_id") or p.get("latePostId") or "",
            "platform": plat,
            "published_at": p.get("publishedAt") or "",
            "url": p.get("platformPostUrl") or "",
            "content": p.get("content") or "",
            "media_type": p.get("mediaType") or p.get("mediaProductType") or "",
            "is_ai_generated": parse_is_ai_generated(p),
            "views": int(an.get("views") or an.get("impressions") or 0),
            "impressions": int(an.get("impressions") or 0),
            "reach": int(an.get("reach") or 0),
            "likes": int(an.get("likes") or 0),
            "comments": int(an.get("comments") or 0),
            "shares": int(an.get("shares") or 0),
            "saves": int(an.get("saves") or 0),
            "avg_watch_time_ms": an.get("igReelsAvgWatchTime"),
            "skip_rate": an.get("reelsSkipRate"),
        }
        if plat == "instagram" and not is_ig_reel(row):
            quarantined_stories.append(row)
        else:
            clean.append(row)

    payload = {
        "account": "@rpinho_sci",
        "source": "zernio_analytics_api_v1",
        "updated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "total_posts": len(clean),
        "quarantined_stories_count": len(quarantined_stories),
        "counts_by_platform": dict(Counter(r["platform"] for r in clean)),
        "posts": clean,
        "quarantined_stories": quarantined_stories,
    }
    Path(out_path).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return payload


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

    def observation(key, text, views, likes, bookmarks=0, retweets=0, replies=0, quotes=0, created_at=""):
        if key in seen or not text or not all(type(v) is int and v >= 0 for v in (views, likes)):
            return
        caption = re.sub(r"https?://\S+", "", text).strip()[:140]
        if not caption or caption in captions:
            return
        seen.add(key)
        captions.add(caption)
        item = ranker.auto_score_item(dict(published.get(key, {"title": text})))
        return Row(
            item,
            views,
            likes,
            key in published,
            bookmarks=max(0, int(bookmarks or 0)),
            retweets=max(0, int(retweets or 0)),
            replies=max(0, int(replies or 0)),
            quotes=max(0, int(quotes or 0)),
            created_at=str(created_at or ""),
        )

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
        if (
            tweet
            and str(tweet.get("id")) == key
            and tweet.get("author", {}).get("screen_name", "").lower() == account
            and not tweet.get("replying_to_status")
            and not tweet.get("reposted_by")
            and not tweet.get("quote")
            and all(type(tweet.get(k)) is int and tweet[k] >= 0 for k in ("views", "likes"))
        ):
            return tweet

    last_native = max((p.get("created_at", "") for p in ledger["tweets"] if p.get("public_metrics")), default="")
    for post in sorted(ledger["tweets"], key=lambda p: p.get("created_at") or ""):
        key, metrics = post.get("id"), post.get("public_metrics")
        created = post.get("created_at") or post.get("posted_at") or ""
        if not key or not metrics or not created or created[:10] < START:
            continue
        if post.get("conversation_id") != key or post.get("referenced_tweets") or post.get("in_reply_to_user_id"):
            continue
        row = observation(
            key,
            post["text"],
            metrics.get("impression_count"),
            metrics.get("like_count"),
            metrics.get("bookmark_count", 0),
            metrics.get("retweet_count", 0),
            metrics.get("reply_count", 0),
            metrics.get("quote_count", 0),
            created_at=created,
        )
        if row:
            native.append(row)
            new = extra(key)
            if new and new["views"] > row.views:
                row = Row(
                    row.item,
                    new["views"],
                    new["likes"],
                    row.matched,
                    bookmarks=max(row.bookmarks, int(new.get("bookmarks") or 0)),
                    retweets=max(row.retweets, int(new.get("retweets") or 0)),
                    replies=max(row.replies, int(new.get("replies") or 0)),
                    quotes=max(row.quotes, int(new.get("quotes") or 0)),
                    created_at=row.created_at,
                )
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
            if (
                str(meta.get("tweetID")) == key == str(meta.get("conversationID"))
                and meta["user_screen_name"].lower() == account
                and not meta.get("qrt")
                and not meta.get("retweet")
                and not meta.get("replyingToID")
            ):
                row = observation(
                    key,
                    tweet["text"],
                    tweet["views"],
                    tweet.get("likes"),
                    tweet.get("bookmarks", 0),
                    tweet.get("retweets", 0),
                    tweet.get("replies", 0),
                    tweet.get("quotes", 0),
                    created_at=posted.isoformat().replace("+00:00", "Z"),
                )
                if row:
                    later.append(row)
    return native, later, refreshed


def report(label, results):
    def rho(x, y):
        r = spearman([row[x] for row in results], [row[y] for row in results])
        return "n/a" if r is None else f"{r:+.3f}"

    if results:
        print(
            f"| {label} | {len(results)} | "
            + " | ".join(
                rho(x, y)
                for y in ("heavy", "views", "likes")
                for x in ("old", "new")
            )
            + " |"
        )


def summary(rows):
    print("| Genre | n | Median views | Mean views | Median likes | Mean likes | Median old | Median new |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|")
    for genre in sorted({row["genre"] for row in rows}):
        group = [r for r in rows if r["genre"] == genre]
        fields = [
            (median, "views"),
            (mean, "views"),
            (median, "likes"),
            (mean, "likes"),
            (median, "old"),
            (median, "new"),
        ]
        print(f"| {genre} | {len(group)} | " + " | ".join(f"{stat(r[k] for r in group):,.1f}" for stat, k in fields) + " |")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=ranker.STATE)
    parser.add_argument("--ledger", type=Path, help="Published ledger if the state directory contains several")
    parser.add_argument("--cache", type=Path, help="Optional local public API cache")
    parser.add_argument("--zernio-cache", type=Path, default=ZERNIO_CACHE_PATH)
    parser.add_argument("--refresh-zernio", action="store_true", help="Refresh Zernio IG/TikTok cache from live API")
    parser.add_argument("--min-age-days", type=float, default=MIN_MATURITY_DAYS, help="Exclude posts younger than N days")
    args = parser.parse_args()

    if args.refresh_zernio:
        fetch_zernio_metrics(out_path=args.zernio_cache)

    ledgers = [args.ledger] if args.ledger else list(args.state.glob("*_published_ledger.json"))
    if len(ledgers) != 1:
        parser.error("Specify one published ledger with --ledger")
    ledger = json.loads(ledgers[0].read_text())
    backlog = json.loads((args.state / "publish_backlog.json").read_text())
    native, later, refreshed = observations(ledger, backlog, args.cache)
    if len(native) < 2:
        raise SystemExit("Need at least two eligible roots")
    fwd = evaluate_forward(refreshed, min_train=20, min_age_days=args.min_age_days)
    print("### X 0-Fit Scope+Stakes Forward-Chaining Backtest (mature >= 7d)")
    print("| Split | n | Heavy Heuristic | Heavy 0-Fit | Views Heuristic | Views 0-Fit | Likes Heuristic | Likes 0-Fit |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|")
    report("Forward (min_train=20)", fwd)
    all_mature = evaluate(refreshed, min_age_days=args.min_age_days)
    report("All mature", all_mature)
    print()
    summary(all_mature)

    if args.zernio_cache.exists():
        zdata = json.loads(args.zernio_cache.read_text(encoding="utf-8"))
        zposts = zdata.get("posts") or []
        print("\n### Zernio Clean IG Reels (/reel/ only) & TikTok (mature >= 7d)")
        print("| Platform | n | Multi-Action visual_cinema | Views visual_cinema |")
        print("|---|---:|---:|---:|")
        for plat in ("instagram", "tiktok"):
            vres = evaluate_video(zposts, plat, min_age_days=args.min_age_days)
            if len(vres) < 2:
                continue
            rm_n = spearman([r["new"] for r in vres], [r["multi"] for r in vres])
            rv_n = spearman([r["new"] for r in vres], [r["views"] for r in vres])
            print(f"| {plat} | {len(vres)} | {rm_n:+.3f} | {rv_n:+.3f} |")


if __name__ == "__main__":
    main()
