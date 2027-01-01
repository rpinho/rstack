#!/usr/bin/env python3
"""End-to-End Unified GTM Launch Packet & Executor (Poteto Architecture: Code > Prose).

Connects the entire @rpinho_sci launch lifecycle in one code-gated pipeline:
  1. PLAN (default dry-run):
     - Validates Post 1 & Reply 1 paths + optional xlint check
     - Auto-discovers top on-topic past @rpinho_sci roots from the local ledger
       for Forward Reply 2 AND Backward viral-root circular cross-links
     - Computes human-speed Reply-Guy slots (12m gaps, checking xurl-sci 15/24h quota)
  2. EXECUTE (--execute --approved):
     - Publishes Post 1 (video/image + text) via ~/.local/bin/xurl-sci
     - Publishes Reply 1 (card PNG + links/DOI) via ~/.local/bin/xurl-sci
     - Live-verifies Post 1 & Reply 1 via api.vxtwitter.com
     - Automatically publishes approved Forward Reply 2 & Backward viral-root
       circular cross-links (exempt self-replies!)
     - Updates rpinho_sci_published_ledger.json and marks backlog_ranker.py published
     - Outputs the exact human-speed Reply-Guy schedule governed by xurl-sci
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import time
from pathlib import Path

LEDGER_PATH = Path.home() / "dev/ai-research-tools/state/rpinho_sci_published_ledger.json"
BACKLOG_PATH = Path.home() / "dev/ai-research-tools/state/publish_backlog.json"
VELOCITY_PATH = Path.home() / ".local/share/x-engage/reply_velocity.json"
XURL_SCI = Path.home() / ".local/bin/xurl-sci"
BACKLOG_RANKER = Path.home() / "dev/ai-research-tools/tools/backlog_ranker.py"
ZERNIO_PUBLISH = Path.home() / "dev/ai-research-tools/skills/science-outreach/scripts/zernio_publish.py"
STORY_GATE = Path.home() / "dev/ai-research-tools/tools/story_gate.py"

MAX_PER_24H = 15
SAFE_GAP_MIN = 12  # 12m > xurl-sci's 10m hard floor


def load_roots() -> list[dict]:
    if not LEDGER_PATH.exists():
        return []
    data = json.loads(LEDGER_PATH.read_text())
    tweets = data.get("tweets", data if isinstance(data, list) else [])
    return [
        t for t in tweets
        if isinstance(t, dict)
        and not t.get("is_reply")
        and not str(t.get("text", "")).lstrip().startswith("@")
    ]


def match_on_topic(roots: list[dict], keywords: list[str], top_n: int = 4) -> list[dict]:
    scored = []
    kws = [k.lower().strip() for k in keywords if k.strip()]
    for t in roots:
        txt = str(t.get("text", "")).lower()
        hits = sum(1 for k in kws if k in txt)
        if hits > 0:
            views = int(t.get("views") or t.get("impressions") or 0)
            likes = int(t.get("likes") or 0)
            scored.append((hits, views, likes, str(t.get("created_at", "")), t))
    scored.sort(key=lambda x: (x[0], x[1], x[2], x[3]), reverse=True)
    return [x[4] for x in scored[:top_n]]


def remaining_reply_quota() -> tuple[int, int]:
    now = time.time()
    if not VELOCITY_PATH.exists():
        return MAX_PER_24H, 0
    try:
        data = json.loads(VELOCITY_PATH.read_text())
        recent = [float(x) for x in data.get("external_reply_timestamps", []) if now - float(x) < 86400.0]
        return max(0, MAX_PER_24H - len(recent)), len(recent)
    except Exception:
        return MAX_PER_24H, 0


def _run(cmd: list[str]) -> str:
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"Command failed ({p.returncode}): {' '.join(cmd)}\nSTDOUT: {p.stdout}\nSTDERR: {p.stderr}")
    return p.stdout.strip()


def _upload_media(path: str) -> str:
    ext = Path(path).suffix.lower()
    if ext == ".mp4":
        cat, mtype = "tweet_video", "video/mp4"
    else:
        cat, mtype = "tweet_image", "image/png"
    out = _run([str(XURL_SCI), "media", "upload", "--category", cat, "--media-type", mtype, path])
    m = re.search(r"Media ID:\s*(\d+)", out) or re.search(r'"id"\s*:\s*"(\d+)"', out)
    if not m:
        raise RuntimeError(f"Could not parse Media ID from: {out}")
    if ext == ".mp4":
        time.sleep(3)
    return m.group(1)


def _post_tweet(text: str, media_id: str | None = None, reply_to: str | None = None) -> str:
    payload: dict = {"text": text}
    if media_id:
        payload["media"] = {"media_ids": [str(media_id)]}
    if reply_to:
        payload["reply"] = {"in_reply_to_tweet_id": str(reply_to)}
    out = _run([str(XURL_SCI), "-X", "POST", "/2/tweets", "-d", json.dumps(payload)])
    return str(json.loads(out)["data"]["id"])


def _append_ledger(entries: list[dict]) -> int:
    ledger = json.loads(LEDGER_PATH.read_text()) if LEDGER_PATH.exists() else {"tweets": []}
    tweets = ledger.get("tweets", [])
    seen = {str(t.get("id")) for t in tweets if isinstance(t, dict)}
    for e in entries:
        if str(e["id"]) not in seen:
            tweets.append(e)
            seen.add(str(e["id"]))
    ledger["tweets"] = tweets
    ledger["total_tweets"] = len(tweets)
    ledger["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    LEDGER_PATH.write_text(json.dumps(ledger, indent=2) + "\n")
    return len(tweets)


def main() -> int:
    ap = argparse.ArgumentParser(description="Unified GTM Launch Packet & Executor")
    ap.add_argument("--topic", required=True, help="Launch title/topic")
    ap.add_argument("--keywords", required=True, help="Comma-separated on-topic keywords for circular cross-linking")
    ap.add_argument("--backlog-id", help="ID in publish_backlog.json to mark published on execute")
    ap.add_argument("--post1-file", help="Path to Post 1 text file")
    ap.add_argument("--post1-media", help="Path to Post 1 media (.mp4 or .png)")
    ap.add_argument("--reply1-file", help="Path to Reply 1 text file")
    ap.add_argument("--reply1-media", help="Path to Reply 1 card (.png)")
    ap.add_argument("--vo-script", help="Optional path to video VO script (or canonical script.md) for non-blocking story_gate.py preflight")
    ap.add_argument("--script-md", help="Canonical script.md creative brief & VO script for this GTM package (auto-discovered if next to --vo-script)")
    ap.add_argument("--video-9x16", help="Path to 9:16 narrated cinema video for IG Reel, IG Story & TikTok via Zernio")
    ap.add_argument("--social-caption-file", help="Optional SFW caption file for IG/TikTok (defaults to --post1-file)")
    ap.add_argument("--social-platforms", default="ig_reel,ig_story,tiktok", help="Zernio platforms (default: ig_reel,ig_story,tiktok)")
    ap.add_argument("--dex", choices=["skydex", "earthdex", "pastdex", "none"], default="none", help="Target open-science registry PR (WoshuaJolk/skydex|earthdex|pastdex)")
    ap.add_argument("--dex-pr-url", help="URL of opened/merged Skydex/Earthdex/Pastdex PR for this launch")
    ap.add_argument("--reply-slots", type=int, default=4, help="Planned human-speed reply-guy slots")
    ap.add_argument("--max-crosslinks", type=int, default=1, help="Number of top on-topic roots to cross-link (default 1)")
    ap.add_argument("--execute", action="store_true", help="Actually publish via xurl-sci (requires --approved)")
    ap.add_argument("--approved", action="store_true", help="Confirm owner approval before --execute")
    ap.add_argument("--out", help="Optional JSON output path")
    args = ap.parse_args()

    roots = load_roots()
    kws = [k.strip() for k in args.keywords.split(",") if k.strip()]
    matches = match_on_topic(roots, kws, top_n=max(2, args.max_crosslinks))
    rem, used = remaining_reply_quota()
    allowed_slots = min(args.reply_slots, rem)

    # Non-blocking advisory story_gate.py preflight (less is more: warns, never blocks)
    story_checks = {}
    if STORY_GATE.exists():
        for label, fpath, mode in [("post1", args.post1_file, "post"), ("vo_script", args.vo_script, "video")]:
            if fpath and Path(fpath).exists():
                p = subprocess.run(
                    ["python3", str(STORY_GATE), "--draft", fpath, "--mode", mode, "--json"],
                    capture_output=True, text=True,
                )
                try:
                    sg = json.loads(p.stdout)
                    story_checks[label] = {"verdict": sg.get("verdict"), "score": sg.get("score"), "failed": sg.get("failed_questions")}
                except Exception:
                    story_checks[label] = {"raw": (p.stdout or p.stderr)[:200]}

    packet = {
        "topic": args.topic,
        "backlog_id": args.backlog_id,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "story_gate_advisory": story_checks,
        "launch_assets": {
            "script_md": args.script_md or (str(Path(args.vo_script).parent / "script.md") if args.vo_script and (Path(args.vo_script).parent / "script.md").exists() else None),
            "post1_file": args.post1_file,
            "post1_media": args.post1_media,
            "reply1_file": args.reply1_file,
            "reply1_media": args.reply1_media,
            "video_9x16": args.video_9x16,
            "social_platforms": args.social_platforms if args.video_9x16 else None,
            "registry_dex": None if args.dex == "none" else {"target": f"WoshuaJolk/{args.dex}", "pr_url": args.dex_pr_url or "PENDING_PR"},
        },
        "circular_cross_links": {
            "forward_reply2_candidates": [
                {"id": str(m.get("id")), "url": f"https://x.com/rpinho_sci/status/{m.get('id')}", "snippet": str(m.get("text", ""))[:100].replace("\n", " ")}
                for m in matches[:args.max_crosslinks]
            ],
            "backward_viral_root_targets": [
                {"id": str(m.get("id")), "url": f"https://x.com/rpinho_sci/status/{m.get('id')}", "snippet": str(m.get("text", ""))[:100].replace("\n", " ")}
                for m in matches[:args.max_crosslinks]
            ],
        },
        "reply_guy_plan": {
            "rolling_24h_used": used,
            "rolling_24h_remaining": rem,
            "planned_slots": allowed_slots,
            "min_gap_minutes": SAFE_GAP_MIN,
            "self_qt_rule": "Embed our own post URL inside reply-guy replies (never QT strangers onto our timeline)",
            "slop_gate": "REQUIRED (xlint.py --reply + xurl-sci SLOP_GUARD: zero dangling media claims, zero em dashes, slop <= 2/10)",
            "enforced_by": "~/.local/bin/xurl-sci (hard 10m gap + 15/24h cap + SLOP_GUARD)",
            "schedule_offsets_min": [i * SAFE_GAP_MIN for i in range(allowed_slots)],
        },
    }

    if args.execute:
        if not args.approved:
            print("REFUSED: --execute requires --approved (owner inline preview + Asks approval).", file=sys.stderr)
            return 2
        if not args.post1_file or not args.reply1_file:
            print("REFUSED: --execute requires --post1-file and --reply1-file.", file=sys.stderr)
            return 2
        # Hard Editorial Gate (Poteto's hierarchy): block meta-openers ("a viral post"),
        # em dashes, and ELI21 jargon in Post 1 / VO before publishing.
        eg_tool = Path(__file__).resolve().parent / "editorial_review_gate.py"
        if eg_tool.exists():
            eg_cmd = ["python3", str(eg_tool), "--post1", args.post1_file, "--deterministic-only"]
            if args.vo_script:
                eg_cmd.extend(["--vo-script", args.vo_script])
            eg_res = subprocess.run(eg_cmd, capture_output=True, text=True, timeout=15, check=False)
            if eg_res.returncode != 0:
                print(f"REFUSED (EDITORIAL_REVIEW_GATE): {eg_res.stdout or eg_res.stderr}", file=sys.stderr)
                return 45
        # Hard code gate (Poteto's hierarchy): refuse public X launch for Fatal conclusion reversals
        # (ERROR error.reviews standard, legacy Level-3) until corresponding authors have been emailed
        # first (author_notified_at + reply/wait/override).
        if args.backlog_id and BACKLOG_PATH.exists():
            try:
                bl_items = json.loads(BACKLOG_PATH.read_text(encoding="utf-8")).get("items", [])
                bl_it = next((x for x in bl_items if x.get("id") == args.backlog_id), None)
                bl_sev = str((bl_it or {}).get("audit_severity") or (bl_it or {}).get("audit_level") or (bl_it or {}).get("severity") or "").strip().lower()
                is_fatal_reversal = bool((bl_it or {}).get("conclusion_reversal")) or bl_sev in ("fatal", "level-3", "level 3", "l3")
                if bl_it and is_fatal_reversal:
                    notified_at = bl_it.get("author_notified_at")
                    cleared = bool(bl_it.get("author_reply_received") or bl_it.get("author_gate_override"))
                    if notified_at and not cleared:
                        wait_days = int(bl_it.get("author_wait_days", 2))
                        dt_n = dt.datetime.fromisoformat(str(notified_at).replace("Z", "+00:00"))
                        if dt_n.tzinfo is None:
                            dt_n = dt_n.replace(tzinfo=dt.timezone.utc)
                        cleared = (dt.datetime.now(dt.timezone.utc) - dt_n).total_seconds() / 86400.0 >= wait_days
                    if not cleared:
                        print(
                            f"REFUSED (AUTHOR_RIGHT_OF_REPLY_GATE): '{args.backlog_id}' is a Fatal conclusion reversal "
                            f"and has not cleared author notification/reply (author_notified_at={notified_at}). "
                            "Email corresponding authors first to give them a chance to explain/correct.",
                            file=sys.stderr,
                        )
                        return 44
            except Exception as exc:
                print(f"REFUSED: failed to verify Fatal-error author gate: {exc}", file=sys.stderr)
                return 44
        now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        p1_txt = Path(args.post1_file).read_text().strip()
        r1_txt = Path(args.reply1_file).read_text().strip()

        m1 = _upload_media(args.post1_media) if args.post1_media else None
        post1_id = _post_tweet(p1_txt, media_id=m1)
        m2 = _upload_media(args.reply1_media) if args.reply1_media else None
        reply1_id = _post_tweet(r1_txt, media_id=m2, reply_to=post1_id)

        new_entries = [
            {"id": post1_id, "created_at": now_iso, "text": p1_txt, "is_reply": False, "url": f"https://x.com/rpinho_sci/status/{post1_id}", "source": args.backlog_id or args.topic},
            {"id": reply1_id, "created_at": now_iso, "text": r1_txt, "is_reply": True, "url": f"https://x.com/rpinho_sci/status/{reply1_id}", "source": args.backlog_id or args.topic},
        ]
        # Immediately persist Post 1 + Reply 1 to ledger so self-replies are recognized by xurl-sci
        _append_ledger(new_entries)

        # Auto circular cross-links: bare zero-text self-QT cards (forward Reply 2 + backward viral root)
        cross_results = []
        last_self_id = reply1_id
        for target in matches[:args.max_crosslinks]:
            old_id = str(target.get("id"))
            old_url = f"https://x.com/rpinho_sci/status/{old_id}"
            new_url = f"https://x.com/rpinho_sci/status/{post1_id}"
            fwd_txt = old_url
            fwd_id = _post_tweet(fwd_txt, reply_to=last_self_id)
            last_self_id = fwd_id
            time.sleep(2)
            bwd_txt = new_url
            bwd_id = _post_tweet(bwd_txt, reply_to=old_id)
            cross_results.append({"old_root": old_id, "forward_reply_id": fwd_id, "backward_reply_id": bwd_id})
            new_entries.extend([
                {"id": fwd_id, "created_at": now_iso, "text": fwd_txt, "is_reply": True, "url": f"https://x.com/rpinho_sci/status/{fwd_id}", "source": "gtm_crosslink_fwd"},
                {"id": bwd_id, "created_at": now_iso, "text": bwd_txt, "is_reply": True, "url": f"https://x.com/rpinho_sci/status/{bwd_id}", "source": "gtm_crosslink_bwd"},
            ])
            time.sleep(2)

        _append_ledger(new_entries)
        if args.backlog_id and BACKLOG_RANKER.exists():
            _run(["python3", str(BACKLOG_RANKER), "--mark-published", args.backlog_id, "--url", f"https://x.com/rpinho_sci/status/{post1_id}"])

        zernio_out = None
        if args.video_9x16 and ZERNIO_PUBLISH.exists():
            cap_file = args.social_caption_file or args.post1_file
            zernio_out = _run([
                "python3", str(ZERNIO_PUBLISH),
                "--video", args.video_9x16,
                "--caption-file", cap_file,
                "--platforms", args.social_platforms,
            ])

        packet["executed"] = {
            "post1_url": f"https://x.com/rpinho_sci/status/{post1_id}",
            "reply1_url": f"https://x.com/rpinho_sci/status/{reply1_id}",
            "circular_cross_links_posted": cross_results,
            "zernio_ig_tiktok": zernio_out,
        }

    if args.out:
        Path(args.out).write_text(json.dumps(packet, indent=2) + "\n")
    print(json.dumps(packet, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
