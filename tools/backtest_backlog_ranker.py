#!/usr/bin/env python3
"""Offline LOOCV backtest for Backlog Ranker v3 across X, IG Reels, and TikTok."""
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
EB_PSEUDO_POSTS = 6.0
RIDGE_LAMBDA = 35.0
VIDEO_EB_PSEUDO_POSTS = 8.0
VIDEO_RIDGE_LAMBDA = 60.0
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


def heavy_ranker_target(views, likes=0, bookmarks=0, retweets=0, replies=0, quotes=0, qt_follower_weight=1.0):
    """Multi-action quality-adjusted reach composite for X HeavyRanker training."""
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
    """Multi-action quality-adjusted composite for IG Reels and TikTok."""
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


def percentile_targets(values):
    """Map raw continuous targets onto [0, 100] percentile ranks within a training fold."""
    n = len(values)
    if n == 0:
        return []
    return [100.0 * (rk - 0.5) / n for rk in ranks(values)]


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


def _solve_linear(A, b):
    """Pure-Python Gaussian elimination with partial pivoting."""
    n = len(b)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        M[col], M[piv] = M[piv], M[col]
        if abs(M[col][col]) < 1e-12:
            continue
        for r in range(col + 1, n):
            factor = M[r][col] / M[col][col]
            for c in range(col, n + 1):
                M[r][c] -= factor * M[col][c]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        if abs(M[r][r]) < 1e-12:
            continue
        x[r] = (M[r][n] - sum(M[r][c] * x[c] for c in range(r + 1, n))) / M[r][r]
    return x


def _fit_nested_eb_ridge(genres, raw_targets, extra_features, lam, m):
    """Fit Nested-EB genre priors + L2-regularized Ridge on outlier-robust percentile targets."""
    n = len(raw_targets)
    ys = percentile_targets(raw_targets)
    total_y = sum(ys)
    g_sum = defaultdict(float)
    g_cnt = defaultdict(int)
    for g, yv in zip(genres, ys):
        g_sum[g] += yv
        g_cnt[g] += 1
    pooled_all = total_y / n
    priors = {"pooled": round(pooled_all, 2)}
    for g in sorted(g_sum):
        priors[g] = round((g_sum[g] + m * pooled_all) / (g_cnt[g] + m), 2)

    X = []
    for i in range(n):
        g = genres[i]
        yv = ys[i]
        pooled_loo = (total_y - yv) / (n - 1) if n > 1 else pooled_all
        eb_loo = ((g_sum[g] - yv) + m * pooled_loo) / ((g_cnt[g] - 1) + m)
        X.append([eb_loo] + list(extra_features[i]))
    d = len(X[0])
    mu = [sum(row[j] for row in X) / n for j in range(d)]
    sd = [math.sqrt(sum((row[j] - mu[j]) ** 2 for row in X) / n) or 1.0 for j in range(d)]
    y_mean = total_y / n
    Xs = [[(row[j] - mu[j]) / sd[j] for j in range(d)] for row in X]
    XtX = [[sum(Xs[i][j] * Xs[i][k] for i in range(n)) + (lam if j == k else 0.0) for k in range(d)] for j in range(d)]
    Xty = [sum(Xs[i][j] * (ys[i] - y_mean) for i in range(n)) for j in range(d)]
    w = _solve_linear(XtX, Xty)
    return {
        "priors": priors,
        "mu": [round(v, 3) for v in mu],
        "sd": [round(v, 3) for v in sd],
        "y_mean": round(y_mean, 3),
        "w": [round(v, 4) for v in w],
        "ridge_lambda": float(lam),
        "eb_pseudo_posts": float(m),
    }


def fit_ridge(rows, lam=RIDGE_LAMBDA, m=EB_PSEUDO_POSTS):
    """Fit X HeavyRanker Nested-EB + Ridge model using multi-action composite target."""
    genres = [ranker.x_genre(r.item) for r in rows]
    raw_targets = [row_heavy_target(r) for r in rows]
    extra = [
        [
            ranker.compute_scope_signal(r.item),
            ranker.compute_stakes_novelty(r.item),
            float(r.item.get("prestige", 70)),
            float(ranker.heuristic_x_score(r.item)),
        ]
        for r in rows
    ]
    mdl = _fit_nested_eb_ridge(genres, raw_targets, extra, lam=lam, m=m)
    mdl["target"] = "heavy_ranker_multi_action_pct"
    return mdl


def fit_video_ridge(posts, platform, lam=VIDEO_RIDGE_LAMBDA, m=VIDEO_EB_PSEUDO_POSTS):
    """Fit separate IG Reels or TikTok Nested-EB + Ridge model from Zernio multi-action metrics."""
    sub = [p for p in posts if p.get("platform") == platform]
    genres, raw_targets, extra = [], [], []
    for p in sub:
        it = ranker.auto_score_item({"title": p.get("content", "")})
        genres.append(ranker.x_genre(it))
        raw_targets.append(
            zernio_multi_action_target(
                p.get("views", 0),
                p.get("likes", 0),
                p.get("shares", 0),
                p.get("comments", 0),
                p.get("saves", 0),
            )
        )
        heur = (
            ranker.heuristic_ig_reels_score(it)
            if platform == "instagram"
            else ranker.heuristic_tiktok_score(it)
        )
        extra.append(
            [
                float(it.get("visual_cinema", it.get("visual_05s", 70))),
                float(it.get("text_heavy", 0)),
                float(ranker._motion_story_bonus(it)),
                float(heur),
            ]
        )
    mdl = _fit_nested_eb_ridge(genres, raw_targets, extra, lam=lam, m=m)
    mdl["platform"] = platform
    mdl["target"] = "zernio_multi_action_pct"
    return mdl


def evaluate_video(posts, platform, lam=VIDEO_RIDGE_LAMBDA, m=VIDEO_EB_PSEUDO_POSTS):
    """Strict leave-one-out cross-validation for IG Reels or TikTok."""
    sub = [p for p in posts if p.get("platform") == platform]
    results = []
    for i, post in enumerate(sub):
        train = sub[:i] + sub[i + 1 :]
        mdl = fit_video_ridge(train, platform, lam=lam, m=m)
        it = ranker.auto_score_item({"title": post.get("content", "")})
        heur = (
            ranker.heuristic_ig_reels_score(it)
            if platform == "instagram"
            else ranker.heuristic_tiktok_score(it)
        )
        pred = (
            ranker.compute_ig_reels_score(it, model=mdl)
            if platform == "instagram"
            else ranker.compute_tiktok_score(it, model=mdl)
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
                "genre": ranker.x_genre(it),
                "views": int(post.get("views", 0)),
                "likes": int(post.get("likes", 0)),
                "shares": int(post.get("shares", 0)),
                "comments": int(post.get("comments", 0)),
                "multi": multi,
                "heur": heur,
                "new": pred,
            }
        )
    return results


def fetch_zernio_metrics(env_path=ZERNIO_ENV_PATH, out_path=ZERNIO_CACHE_PATH):
    """Fetch all historical IG Reels & TikTok analytics from Zernio (never logs secrets)."""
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
            headers={"Authorization": f"Bearer {api_key}", "User-Agent": "rstack-ranker/3.0"},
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
    for p in all_posts:
        if p.get("status") != "published":
            continue
        plat = (p.get("platform") or "").lower()
        if plat not in ("instagram", "tiktok"):
            continue
        an = p.get("analytics") or {}
        clean.append(
            {
                "id": p.get("_id") or p.get("latePostId") or "",
                "platform": plat,
                "published_at": p.get("publishedAt") or "",
                "url": p.get("platformPostUrl") or "",
                "content": p.get("content") or "",
                "media_type": p.get("mediaType") or p.get("mediaProductType") or "",
                "is_ai_generated": bool(p.get("isAiGenerated")),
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
        )
    payload = {
        "account": "@rpinho_sci",
        "source": "zernio_analytics_api_v1",
        "updated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "total_posts": len(clean),
        "counts_by_platform": dict(Counter(r["platform"] for r in clean)),
        "posts": clean,
    }
    Path(out_path).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return payload


def legacy_tier75_score(item, priors):
    prior = priors.get(ranker.x_genre(item), priors["pooled"])
    return round(0.75 * prior + 0.25 * ranker.heuristic_x_score(item), 1)


def evaluate(rows, training=None):
    """Pool one held-out prediction per root. External rows use a single earlier fit."""
    external = (fit(training), log_fit(training), fit_ridge(training)) if training is not None else None
    result = []
    for i, row in enumerate(rows):
        if external:
            priors, logs, ridge = external
        else:
            train = rows[:i] + rows[i + 1 :]
            priors, logs, ridge = fit(train), log_fit(train), fit_ridge(train)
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
                new=ranker.compute_x_score(row.item, model=ridge, recent_genres=[], trend_heat={}),
            )
        )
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

    def observation(key, text, views, likes, bookmarks=0, retweets=0, replies=0, quotes=0):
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
                for x in ("old", "tier75", "new")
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
    loo = evaluate(refreshed)
    print("### X HeavyRanker LOOCV")
    print("| Split | n | Heavy old | Heavy Tier75 | Heavy v3 Ridge | Views old | Views Tier75 | Views v3 Ridge | Likes old | Likes Tier75 | Likes v3 Ridge |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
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
        report("Later", future)
    print()
    summary(loo)
    fitted_x = fit_ridge(refreshed)
    print("\nX_PRIORS =", fitted_x["priors"])
    print("X_RIDGE_MODEL =", json.dumps(fitted_x, sort_keys=True))
    print("Matches deployed X ridge model:", fitted_x == ranker.X_RIDGE_MODEL)

    if args.zernio_cache.exists():
        zdata = json.loads(args.zernio_cache.read_text(encoding="utf-8"))
        zposts = zdata.get("posts") or []
        print("\n### Zernio IG Reels & TikTok LOOCV")
        print("| Platform | n | Multi-Action Heuristic | Multi-Action v3 Ridge | Views Heuristic | Views v3 Ridge |")
        print("|---|---:|---:|---:|---:|---:|")
        for plat in ("instagram", "tiktok"):
            vres = evaluate_video(zposts, plat)
            if len(vres) < 2:
                continue
            rm_h = spearman([r["heur"] for r in vres], [r["multi"] for r in vres])
            rm_n = spearman([r["new"] for r in vres], [r["multi"] for r in vres])
            rv_h = spearman([r["heur"] for r in vres], [r["views"] for r in vres])
            rv_n = spearman([r["new"] for r in vres], [r["views"] for r in vres])
            print(f"| {plat} | {len(vres)} | {rm_h:+.3f} | {rm_n:+.3f} | {rv_h:+.3f} | {rv_n:+.3f} |")
            fitted_v = fit_video_ridge(zposts, plat)
            const_name = "IG_REELS_RIDGE_MODEL" if plat == "instagram" else "TIKTOK_RIDGE_MODEL"
            print(f"{const_name} = {json.dumps(fitted_v, sort_keys=True)}")


if __name__ == "__main__":
    main()
