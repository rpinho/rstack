"""Append-only local decision metrics. Never persist prompts or exception text."""

from collections import defaultdict
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import statistics


def path():
    return Path(os.getenv("RSTACK_DECISION_LOG_PATH") or
                "~/.local/state/rstack/decision_api_log.jsonl").expanduser()


def append(row):
    try:
        target = path()
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        record = {"ts": datetime.now(timezone.utc).isoformat(), **row}
        data = (json.dumps(record, allow_nan=False) + "\n").encode()
        fd = os.open(target, os.O_APPEND | os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        try:
            os.write(fd, data)
        finally:
            os.close(fd)
    except (OSError, ValueError, RuntimeError):
        # Read-only environments must still return the decision.
        return False
    return True


def _summary(rows):
    count = len(rows)
    times = sorted(r["latency_ms"] for r in rows)
    costs = [r["est_cost_usd"] for r in rows if r["est_cost_usd"] is not None]
    fallbacks = sum(bool(r["fallback_used"]) for r in rows)
    return {"calls": count, "errors": sum(bool(r["error"]) for r in rows),
            "est_cost_usd": round(math.fsum(costs), 10), "unknown_cost_calls": count - len(costs),
            "p50_ms": statistics.median(times) if times else None,
            "p95_ms": times[math.ceil(count * .95) - 1] if times else None,
            "fallback_rate": fallbacks / count if count else 0}


def stats():
    rows = []
    models, tasks = defaultdict(list), defaultdict(list)
    skipped = 0
    try:
        with path().open("rb") as stream:
            for line in stream:
                try:
                    r = json.loads(line)
                    if not all(isinstance(r[k], str) for k in ("provider", "model", "task")):
                        raise ValueError
                    cost, latency = r["est_cost_usd"], r["latency_ms"]
                    if not (math.isfinite(latency) and latency >= 0 and
                            (cost is None or math.isfinite(cost) and cost >= 0)):
                        raise ValueError
                    if "fallback_used" not in r or "error" not in r:
                        raise ValueError
                except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
                    skipped += 1
                    continue
                rows.append(r)
                models[r["provider"] + ":" + r["model"]].append(r)
                tasks[r["task"]].append(r)
    except FileNotFoundError:
        pass
    return {**_summary(rows), "invalid_rows": skipped,
            "by_provider_model": {k: _summary(v) for k, v in models.items()},
            "by_task": {k: _summary(v) for k, v in tasks.items()}}
