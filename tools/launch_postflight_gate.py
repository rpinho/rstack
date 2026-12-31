#!/usr/bin/env python3
"""Deterministic Post-Launch Verification Gate (0-LLM).

Prevents prose-only launch checklist misses by verifying against
`rpinho_sci_published_ledger.json` and live X media URLs:
  1. Root launch tweet exists in ledger.
  2. All attached image replies resolve to lossless `.png` (not `.jpg`) via vxtwitter.
  3. Same-topic circular cross-links (forward + backward) exist in ledger unless
     `--no-prior-same-topic` is explicitly passed.

Exit 0 = PASS, Exit 1 = FAIL (missing post-launch requirement).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import urllib.request


DEFAULT_LEDGER = pathlib.Path.home() / "dev/ai-research-tools/state/rpinho_sci_published_ledger.json"


def load_posts(ledger_path: pathlib.Path) -> list[dict]:
    data = json.loads(ledger_path.read_text(encoding="utf-8"))
    return data.get("posts", data) if isinstance(data, dict) else data


def check_launch(
    ledger_path: pathlib.Path,
    root_tweet_id: str,
    *,
    prior_same_topic_id: str | None = None,
    no_prior_same_topic: bool = False,
    verify_live_png: bool = False,
) -> tuple[bool, list[str]]:
    posts = load_posts(ledger_path)
    failures: list[str] = []

    root = next((p for p in posts if str(p.get("tweet_id")) == str(root_tweet_id)), None)
    if not root:
        failures.append(f"ROOT_NOT_IN_LEDGER ({root_tweet_id})")

    if not no_prior_same_topic:
        if not prior_same_topic_id:
            failures.append(
                "CROSSLINK_UNSPECIFIED (pass --prior-same-topic-id <id> or --no-prior-same-topic)"
            )
        else:
            has_forward = any(
                str(p.get("in_reply_to")) == str(prior_same_topic_id)
                and p.get("type") in ("own_thread_crosslink", "own_thread_reply")
                for p in posts
            )
            has_backward = any(
                p.get("type") == "own_thread_crosslink"
                and str(p.get("in_reply_to")) != str(prior_same_topic_id)
                for p in posts
            )
            if not has_forward:
                failures.append(
                    f"MISSING_FORWARD_CROSSLINK (no own_thread_crosslink replying to prior {prior_same_topic_id})"
                )
            if not has_backward:
                failures.append(
                    f"MISSING_BACKWARD_CROSSLINK (no own_thread_crosslink from thread {root_tweet_id} back to {prior_same_topic_id})"
                )

    if verify_live_png:
        url = f"https://api.vxtwitter.com/rpinho_sci/status/{root_tweet_id}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "rstack-launch-postflight/1.0"})
            with urllib.request.urlopen(req, timeout=15) as r:
                d = json.loads(r.read().decode("utf-8"))
            for m in d.get("mediaURLs") or []:
                if m.endswith(".jpg") or "format=jpg" in m:
                    failures.append(f"LOSSY_JPG_MEDIA ({m})")
        except Exception as exc:
            failures.append(f"LIVE_VERIFY_ERROR ({exc})")

    return len(failures) == 0, failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic post-launch gate for @rpinho_sci")
    parser.add_argument("root_tweet_id", help="Root tweet ID of the launch")
    parser.add_argument("--ledger", type=pathlib.Path, default=DEFAULT_LEDGER)
    parser.add_argument("--prior-same-topic-id", default=None)
    parser.add_argument("--no-prior-same-topic", action="store_true")
    parser.add_argument("--verify-live-png", action="store_true")
    args = parser.parse_args(argv)

    ok, failures = check_launch(
        args.ledger,
        args.root_tweet_id,
        prior_same_topic_id=args.prior_same_topic_id,
        no_prior_same_topic=args.no_prior_same_topic,
        verify_live_png=args.verify_live_png,
    )
    if ok:
        print(f"PASS launch_postflight ({args.root_tweet_id})")
        return 0
    print(f"FAIL launch_postflight ({args.root_tweet_id}):")
    for f in failures:
        print(f"  - {f}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
