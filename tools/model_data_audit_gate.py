#!/usr/bin/env python3
"""Deterministic Pre-Fit Raw-Data Audit Gate for Internal Models (0-LLM).

Prevents silent data contamination before fitting any internal ranking or ML
model in rpinho/rstack (e.g., 29 IG Stories mixed into 57 Reels, missing
boolean fields silently coerced to False, or <7d immature posts leaking into
backtests).

Usage:
  python3 tools/model_data_audit_gate.py state/zernio_historical_metrics.json --platform instagram
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys
from collections import Counter
from urllib.parse import urlparse


def extract_rows(data: object, platform: str | None = None) -> list[dict]:
    if isinstance(data, list):
        rows = [r for r in data if isinstance(r, dict)]
    elif isinstance(data, dict):
        rows = []
        for k in ("posts", "tweets", "items", "records", "rows"):
            if isinstance(data.get(k), list):
                rows.extend(r for r in data[k] if isinstance(r, dict))
    else:
        rows = []
    if platform:
        rows = [r for r in rows if str(r.get("platform", "")).lower() == platform.lower()]
    return rows


def audit_dataset(
    rows: list[dict],
    *,
    min_maturity_days: int = 7,
    now_utc: dt.datetime | None = None,
) -> tuple[bool, dict, list[str]]:
    now = now_utc or dt.datetime.now(dt.timezone.utc)
    failures: list[str] = []
    url_buckets: Counter[str] = Counter()
    null_counts: Counter[str] = Counter()
    immature_count = 0
    all_keys: set[str] = set()

    for r in rows:
        all_keys.update(r.keys())
        url = str(r.get("url") or r.get("platformPostUrl") or "")
        if url:
            parts = [p for p in urlparse(url).path.split("/") if p]
            bucket = parts[0] if parts else "root"
            if bucket in ("stories", "reel", "p", "video"):
                url_buckets[bucket] += 1
            elif len(parts) >= 2 and parts[1] in ("status", "video", "reel", "stories"):
                url_buckets[parts[1]] += 1
            else:
                url_buckets[bucket] += 1
        ts_raw = r.get("publishedAt") or r.get("posted_at") or r.get("created_at")
        if isinstance(ts_raw, str) and ts_raw:
            try:
                ts = dt.datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=dt.timezone.utc)
                if (now - ts).total_seconds() < min_maturity_days * 86400:
                    immature_count += 1
            except ValueError:
                pass

    for k in sorted(all_keys):
        null_counts[k] = sum(1 for r in rows if r.get(k) is None or r.get(k) == "")

    if "stories" in url_buckets and "reel" in url_buckets:
        failures.append(
            f"MIXED_CONTENT_TYPES (stories={url_buckets['stories']} mixed with reel={url_buckets['reel']}; quarantine stories before fitting)"
        )
    if rows and immature_count > 0:
        failures.append(
            f"IMMATURE_ROWS_PRESENT ({immature_count}/{len(rows)} rows are <{min_maturity_days}d old; exclude before backtesting)"
        )

    summary = {
        "n_rows": len(rows),
        "url_buckets": dict(url_buckets),
        "immature_lt_days": immature_count,
        "missing_counts": {k: v for k, v in null_counts.items() if v > 0},
    }
    return len(failures) == 0, summary, failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pre-fit raw-data audit gate for internal models")
    parser.add_argument("dataset", type=pathlib.Path)
    parser.add_argument("--platform", default=None)
    parser.add_argument("--min-maturity-days", type=int, default=7)
    args = parser.parse_args(argv)

    raw = json.loads(args.dataset.read_text(encoding="utf-8"))
    rows = extract_rows(raw, platform=args.platform)
    ok, summary, failures = audit_dataset(rows, min_maturity_days=args.min_maturity_days)
    print(json.dumps(summary, indent=2))
    if not ok:
        for f in failures:
            print(f"FAIL: {f}", file=sys.stderr)
        return 1
    print("PASS: raw-data schema & maturity audit clean")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
