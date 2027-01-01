#!/usr/bin/env python3
"""Publish a copyright-safe 9:16 video to Instagram Reel, Instagram Story, and TikTok via Zernio.

Reads credentials from ~/.config/instagram/zernio.env and NEVER prints any secret or token.

Usage:
  zernio_publish.py --video clip_9x16.mp4 --caption "Plain-English caption" \
      [--tiktok-video clip_tiktok_9x16.mp4] \
      [--platforms ig_reel,ig_story,tiktok] \
      [--dry-run]
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import embargo  # noqa: E402

DEFAULT_ENV_FILE = "~/.config/instagram/zernio.env"
DEFAULT_API_BASE = "https://zernio.com/api/v1"
DEFAULT_STATE_FILE = "~/.local/state/rstack/zernio_publish_history.json"
# Account IDs come from --ig-account/--tiktok-account or ZERNIO_IG_ACCOUNT_ID/ZERNIO_TIKTOK_ACCOUNT_ID in the env file.
DEFAULT_IG_ACCOUNT = ""
DEFAULT_TIKTOK_ACCOUNT = ""
VALID_PLATFORMS = ("ig_reel", "ig_story", "tiktok")

# Empirical platform GTM guardrails
TIKTOK_MIN_SPACING_MIN = 15
IG_REEL_MIN_SPACING_MIN = 180
IG_MAX_HASHTAGS = 5
IG_MAX_CAPTION_CHARS = 400

HASHTAG_RE = re.compile(r"(?<![A-Za-z0-9_])#[A-Za-z][A-Za-z0-9_]*")
TIKTOK_RAW_URL_RE = re.compile(
    r"(?:https?://[^\s)\]>\"']+|(?<![/@A-Za-z0-9.-])\b(?:www\.[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?:/[^\s)\]>\"']*)?|"
    r"github\.com(?:/[^\s)\]>\"']*)?|[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.github\.io(?:/[^\s)\]>\"']*)?))",
    re.I,
)


def strip_tiktok_urls(caption: str) -> tuple[str, list[str]]:
    """Strip raw https://, www., github.com, and *.github.io URLs from TikTok captions."""
    stripped: list[str] = []

    def _repl(match: re.Match[str]) -> str:
        stripped.append(match.group(0))
        return ""

    cleaned_lines: list[str] = []
    for raw_line in (caption or "").splitlines():
        without_urls = TIKTOK_RAW_URL_RE.sub(_repl, raw_line)
        collapsed = re.sub(r"[ \t]{2,}", " ", without_urls).strip()
        # Drop lines that were solely a link label once the URL was stripped
        if raw_line.strip() and not collapsed:
            continue
        if stripped and re.fullmatch(r"(?:code|link|links|repo|data|source|code\s*&\s*data|full\s+code)[:\-\s]*", collapsed, re.I):
            continue
        cleaned_lines.append(collapsed)

    # Collapse 3+ consecutive blank lines to at most 1 blank line
    final_lines: list[str] = []
    blank_run = 0
    for line in cleaned_lines:
        if not line:
            blank_run += 1
            if blank_run <= 1 and final_lines:
                final_lines.append("")
        else:
            blank_run = 0
            final_lines.append(line)
    while final_lines and not final_lines[-1]:
        final_lines.pop()

    return "\n".join(final_lines).strip(), stripped


def validate_ig_caption(
    caption: str,
    *,
    allow_long_caption: bool = False,
) -> list[str]:
    """Validate Instagram Reels caption against empirical hashtag (<=5) and length (<=400) limits."""
    errors: list[str] = []
    hashtags = HASHTAG_RE.findall(caption or "")
    if len(hashtags) > IG_MAX_HASHTAGS:
        errors.append(
            f"IG_HASHTAG_LIMIT: Instagram Reels caption has {len(hashtags)} hashtags "
            f"(max {IG_MAX_HASHTAGS}; >5 hashtags causes 0.51x reach drag)."
        )
    caption_len = len((caption or "").strip())
    if not allow_long_caption and caption_len > IG_MAX_CAPTION_CHARS:
        errors.append(
            f"IG_CAPTION_LENGTH: Instagram Reels caption is {caption_len} chars "
            f"(max {IG_MAX_CAPTION_CHARS}; >400 chars hurts reach, p=0.026). "
            "Shorten or pass --allow-long-caption."
        )
    return errors


def _parse_iso_ts(value: str | None) -> float | None:
    if not value or not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return None


def load_publish_history(state_file: str) -> dict[str, float]:
    path = os.path.expanduser(state_file)
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return {}
        out: dict[str, float] = {}
        for k, v in data.items():
            if isinstance(v, (int, float)):
                out[str(k)] = float(v)
        return out
    except (OSError, json.JSONDecodeError):
        return {}


def save_publish_history(state_file: str, history: dict[str, float]) -> None:
    path = os.path.expanduser(state_file)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2, sort_keys=True)


def fetch_remote_last_published(base: str, api_key: str) -> dict[str, float]:
    """Query recent published Zernio posts to get latest publish timestamps per platform."""
    status, resp = api_request(base, api_key, "GET", "/posts?limit=20&status=published")
    if status != 200 or not isinstance(resp, dict):
        return {}
    posts = resp.get("posts", resp.get("data", []))
    if not isinstance(posts, list):
        return {}
    latest: dict[str, float] = {}
    for post in posts:
        if not isinstance(post, dict):
            continue
        post_ts = _parse_iso_ts(post.get("publishedAt") or post.get("createdAt"))
        for p in post.get("platforms") or []:
            if not isinstance(p, dict):
                continue
            plat = (p.get("platform") or "").lower()
            pdata = p.get("platformSpecificData") or {}
            ctype = (pdata.get("contentType") or "").lower()
            ts = _parse_iso_ts(p.get("publishedAt")) or post_ts
            if ts is None:
                continue
            if plat == "tiktok":
                latest["tiktok"] = max(latest.get("tiktok", 0.0), ts)
            elif plat == "instagram" and ctype != "story":
                latest["ig_reel"] = max(latest.get("ig_reel", 0.0), ts)
    return latest


def check_spacing_guard(
    platforms: list[str],
    last_published: dict[str, float],
    *,
    now: float | None = None,
    force: bool = False,
) -> list[str]:
    """Enforce inter-post spacing guards (>=15m TikTok, >=180m Instagram Reels)."""
    if force:
        return []
    now_ts = time.time() if now is None else now
    errors: list[str] = []
    limits = {
        "tiktok": TIKTOK_MIN_SPACING_MIN,
        "ig_reel": IG_REEL_MIN_SPACING_MIN,
    }
    for plat, min_minutes in limits.items():
        if plat not in platforms:
            continue
        last_ts = last_published.get(plat)
        if last_ts is None:
            continue
        elapsed_min = (now_ts - last_ts) / 60.0
        if 0.0 <= elapsed_min < min_minutes:
            wait_min = min_minutes - elapsed_min
            errors.append(
                f"SPACING_GUARD: {plat} last published {elapsed_min:.1f}m ago "
                f"(min {min_minutes}m; wait {wait_min:.1f}m or pass --force to override)."
            )
    return errors



def load_env(path: str) -> dict[str, str]:
    env: dict[str, str] = {}
    path = os.path.expanduser(path)
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Zernio env file not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def scrub_secret(text: str, secret: str | None) -> str:
    if not secret:
        return text
    return text.replace(secret, "[REDACTED]")


def inspect_video_ffprobe(filepath: str) -> dict | None:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    proc = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_streams",
            "-show_format",
            filepath,
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return None
    try:
        info = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None
    v_stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    if not v_stream:
        return {"has_video": False}
    width = int(v_stream.get("width") or 0)
    height = int(v_stream.get("height") or 0)
    duration = float(info.get("format", {}).get("duration") or v_stream.get("duration") or 0.0)
    # Detect letterboxed landscape padded into a 9:16 portrait canvas (any solid color, incl. dark navy)
    active_height_ratio = 1.0
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg and height > width and width > 0:
        sample_ts = max(1.0, min(duration * 0.5, 10.0)) if duration > 2.0 else 0.0
        # Downscale 1 mid-video frame to 90x160 grayscale raw bytes to measure active vertical band
        cproc = subprocess.run(
            [
                ffmpeg,
                "-v",
                "error",
                "-ss",
                f"{sample_ts:.2f}",
                "-i",
                filepath,
                "-frames:v",
                "1",
                "-vf",
                "scale=90:160,format=gray",
                "-f",
                "rawvideo",
                "pipe:1",
            ],
            capture_output=True,
        )
        raw = cproc.stdout or b""
        if len(raw) == 90 * 160:
            top_bg = sum(raw[:90]) / 90.0
            bot_bg = sum(raw[-90:]) / 90.0
            active_rows = []
            for r in range(160):
                row = raw[r * 90 : (r + 1) * 90]
                mean_r = sum(row) / 90.0
                mad_r = sum(abs(px - mean_r) for px in row) / 90.0
                if mad_r > 2.5 or (abs(mean_r - top_bg) > 8.0 and abs(mean_r - bot_bg) > 8.0):
                    active_rows.append(r)
            if active_rows:
                span = (max(active_rows) - min(active_rows) + 1) / 160.0
                active_height_ratio = round(span, 3)
            else:
                active_height_ratio = 0.0
    return {
        "has_video": True,
        "has_audio": a_stream is not None,
        "width": width,
        "height": height,
        "duration_s": round(duration, 2),
        "is_vertical_9x16": (height > width and width > 0),
        "active_height_ratio": active_height_ratio,
        "is_letterboxed": (active_height_ratio < 0.72),
    }


def api_request(base: str, api_key: str, method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Authorization": f"Bearer {api_key}",
        "User-Agent": "rstack-outreach/1.0",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read().decode("utf-8", errors="replace")
            return r.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        body = scrub_secret(e.read().decode("utf-8", errors="replace"), api_key)
        return e.code, {"error": body[:500]}


def upload_video(base: str, api_key: str, filepath: str) -> str:
    fname = os.path.basename(filepath)
    status, presign = api_request(
        base,
        api_key,
        "POST",
        "/media/presign",
        {"filename": fname, "contentType": "video/mp4"},
    )
    if status not in (200, 201) or "uploadUrl" not in presign:
        raise RuntimeError(f"Presign failed for {fname}: HTTP {status} {presign}")
    with open(filepath, "rb") as f:
        blob = f.read()
    put_req = urllib.request.Request(
        presign["uploadUrl"],
        data=blob,
        headers={
            "Content-Type": "video/mp4",
            "Content-Length": str(len(blob)),
        },
        method="PUT",
    )
    with urllib.request.urlopen(put_req, timeout=180) as r:
        if r.status not in (200, 201, 204):
            raise RuntimeError(f"PUT upload failed for {fname}: HTTP {r.status}")
    public_url = presign.get("publicUrl") or presign.get("url")
    if not public_url:
        raise RuntimeError(f"Presign response missing publicUrl for {fname}")
    return public_url


def build_jobs(
    platforms: list[str],
    caption: str,
    reel_url: str,
    tiktok_url: str,
    ig_account: str,
    tiktok_account: str,
    is_aigc: bool = False,
) -> list[tuple[str, dict]]:
    jobs: list[tuple[str, dict]] = []
    if "ig_reel" in platforms:
        jobs.append(
            (
                "instagram_reel",
                {
                    "content": caption,
                    "publishNow": True,
                    "mediaItems": [{"type": "video", "url": reel_url}],
                    "platforms": [
                        {
                            "platform": "instagram",
                            "accountId": ig_account,
                            "platformSpecificData": {
                                "contentType": "reel",
                                "shareToFeed": True,
                            },
                        }
                    ],
                },
            )
        )
    if "ig_story" in platforms:
        jobs.append(
            (
                "instagram_story",
                {
                    "content": "",
                    "publishNow": True,
                    "mediaItems": [{"type": "video", "url": reel_url}],
                    "platforms": [
                        {
                            "platform": "instagram",
                            "accountId": ig_account,
                            "platformSpecificData": {
                                "contentType": "story",
                            },
                        }
                    ],
                },
            )
        )
    if "tiktok" in platforms:
        tiktok_caption, _ = strip_tiktok_urls(caption)
        jobs.append(
            (
                "tiktok",
                {
                    "content": tiktok_caption,
                    "publishNow": True,
                    "mediaItems": [{"type": "video", "url": tiktok_url}],
                    "platforms": [
                        {
                            "platform": "tiktok",
                            "accountId": tiktok_account,
                            "platformSpecificData": {
                                "tiktokSettings": {
                                    "is_aigc": bool(is_aigc),
                                    "allow_duet": True,
                                    "allow_stitch": True,
                                    "allow_comment": True,
                                    "privacy_level": "PUBLIC_TO_EVERYONE",
                                    "express_consent_given": True,
                                    "content_preview_confirmed": True,
                                }
                            },
                        }
                    ],
                },
            )
        )
    return jobs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Publish a 9:16 video to Instagram Reel, Instagram Story, and TikTok via Zernio."
    )
    parser.add_argument("--video", required=True, help="Path to 9:16 .mp4 video (used for IG Reel, IG Story, and TikTok unless --tiktok-video is set)")
    parser.add_argument("--tiktok-video", help="Optional separate 9:16 .mp4 cut for TikTok")
    parser.add_argument("--caption", default="", help="Caption text for IG Reel and TikTok")
    parser.add_argument("--caption-file", help="Path to UTF-8 text file containing the caption")
    parser.add_argument(
        "--platforms",
        default="ig_reel,ig_story,tiktok",
        help="Comma-separated platforms from: ig_reel,ig_story,tiktok (default: all three)",
    )
    parser.add_argument("--env-file", default=DEFAULT_ENV_FILE, help="Path to zernio.env")
    parser.add_argument(
        "--state-file",
        default=os.environ.get("ZERNIO_STATE_FILE", DEFAULT_STATE_FILE),
        help="Path to local publish-history JSON used for inter-post spacing guards",
    )
    parser.add_argument("--ig-account", help="Override Instagram accountId")
    parser.add_argument("--tiktok-account", help="Override TikTok accountId")
    parser.add_argument(
        "--aigc",
        action="store_true",
        help="Set TikTok is_aigc=true (ONLY for photorealistic AI-generated scenes or cloned voices; default: false)",
    )
    parser.add_argument(
        "--no-aigc",
        action="store_true",
        help="Explicitly set TikTok is_aigc=false (now the default; kept for backwards compatibility)",
    )
    parser.add_argument(
        "--allow-long-caption",
        action="store_true",
        help="Allow >400-char Instagram Reels caption",
    )
    parser.add_argument(
        "--allow-minimal-portrait",
        action="store_true",
        help="Allow verified native 9:16 kinetic-typography portraits with intentional margins",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Override inter-post spacing guards (15m TikTok / 180m Instagram Reels)",
    )
    parser.add_argument("--poll-seconds", type=int, default=90, help="Max seconds to poll Zernio for live URLs")
    parser.add_argument("--allow-embargo", action="append", default=[], metavar="TOPIC", help="Lift one embargoed topic (owner's explicit green light only); repeatable")
    parser.add_argument("--dry-run", action="store_true", help="Validate inputs and print payloads without uploading or posting")
    args = parser.parse_args(argv)

    platforms = [p.strip() for p in args.platforms.split(",") if p.strip()]
    invalid = [p for p in platforms if p not in VALID_PLATFORMS]
    if not platforms or invalid:
        print(f"ERROR: invalid --platforms {invalid}; allowed: {list(VALID_PLATFORMS)}", file=sys.stderr)
        return 1

    caption = args.caption
    if args.caption_file:
        with open(args.caption_file, "r", encoding="utf-8") as f:
            caption = f.read().strip()
    if any(p in ("ig_reel", "tiktok") for p in platforms) and not caption.strip():
        print("ERROR: --caption or --caption-file is required when publishing ig_reel or tiktok", file=sys.stderr)
        return 1

    # Platform-specific caption guards
    if "ig_reel" in platforms:
        ig_errors = validate_ig_caption(caption, allow_long_caption=args.allow_long_caption)
        if ig_errors:
            for err in ig_errors:
                print(f"ERROR: {err}", file=sys.stderr)
            return 1

    if "tiktok" in platforms:
        cleaned_tt, stripped_urls = strip_tiktok_urls(caption)
        if stripped_urls:
            print(
                f"INFO: auto-stripped {len(stripped_urls)} raw URL(s) from TikTok caption: {stripped_urls}",
                file=sys.stderr,
            )
        if not cleaned_tt:
            print("ERROR: TikTok caption is empty after stripping raw URLs", file=sys.stderr)
            return 1

    video_path = os.path.abspath(args.video)
    tiktok_path = os.path.abspath(args.tiktok_video) if args.tiktok_video else video_path
    for label, path in [("video", video_path), ("tiktok-video", tiktok_path)]:
        if not os.path.isfile(path):
            print(f"ERROR: {label} file not found: {path}", file=sys.stderr)
            return 1

    haystack = caption + "\n" + "\n".join(os.path.basename(p) for p in (video_path, tiktok_path))
    try:
        blocked = embargo.check(haystack, args.allow_embargo)
    except embargo.EmbargoConfigError as e:
        blocked = [f"embargo file unreadable, refusing to publish: {e}"]
    if blocked:
        print("BLOCKED: " + "; ".join(blocked), file=sys.stderr)
        return 1

    env = load_env(args.env_file)
    api_base = env.get("ZERNIO_API_BASE", DEFAULT_API_BASE).rstrip("/")
    api_key = env.get("ZERNIO_API_KEY", "")
    if not api_key:
        print(f"ERROR: ZERNIO_API_KEY missing in {args.env_file}", file=sys.stderr)
        return 1

    ig_account = args.ig_account or env.get("ZERNIO_IG_ACCOUNT_ID") or DEFAULT_IG_ACCOUNT
    tiktok_account = args.tiktok_account or env.get("ZERNIO_TIKTOK_ACCOUNT_ID") or DEFAULT_TIKTOK_ACCOUNT
    if ("ig_reel" in platforms or "ig_story" in platforms) and not ig_account:
        print("ERROR: set ZERNIO_IG_ACCOUNT_ID in the env file (or pass --ig-account)", file=sys.stderr)
        return 1
    if "tiktok" in platforms and not tiktok_account:
        print("ERROR: set ZERNIO_TIKTOK_ACCOUNT_ID in the env file (or pass --tiktok-account)", file=sys.stderr)
        return 1

    # Default is_aigc=False (stylized charts/wireframes/real footage); require explicit --aigc
    is_aigc = bool(args.aigc and not args.no_aigc)

    # Inter-post spacing guard (15m TikTok, 180m Instagram Reels; --force overrides)
    history = load_publish_history(args.state_file)
    if not args.dry_run and not args.force:
        remote_last = fetch_remote_last_published(api_base, api_key)
        for plat_key, ts in remote_last.items():
            history[plat_key] = max(history.get(plat_key, 0.0), ts)
    spacing_errors = check_spacing_guard(platforms, history, force=args.force)
    if spacing_errors:
        for err in spacing_errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    video_meta = inspect_video_ffprobe(video_path)
    if video_meta is not None:
        if not video_meta.get("has_video"):
            print(f"ERROR: no video stream detected in {video_path}", file=sys.stderr)
            return 1
        if not video_meta.get("is_vertical_9x16"):
            print(
                f"ERROR: PORTRAIT_REQUIRED — {os.path.basename(video_path)} is "
                f"{video_meta.get('width')}x{video_meta.get('height')} (must be vertical 9:16 portrait)",
                file=sys.stderr,
            )
            return 2
        if video_meta.get("is_letterboxed") and not args.allow_minimal_portrait:
            print(
                f"ERROR: LETTERBOXED_LANDSCAPE_IN_PORTRAIT — {os.path.basename(video_path)} "
                f"only fills {int(video_meta.get('active_height_ratio', 0)*100)}% of vertical height "
                "(re-render native 9:16 portrait layout, no letterbox bars)",
                file=sys.stderr,
            )
            return 2

    if args.dry_run:
        dry_reel_url = f"https://media.zernio.com/dry-run/{os.path.basename(video_path)}"
        dry_tiktok_url = f"https://media.zernio.com/dry-run/{os.path.basename(tiktok_path)}"
        jobs = build_jobs(
            platforms=platforms,
            caption=caption,
            reel_url=dry_reel_url,
            tiktok_url=dry_tiktok_url,
            ig_account=ig_account,
            tiktok_account=tiktok_account,
            is_aigc=is_aigc,
        )
        summary = {
            "mode": "dry_run",
            "api_base": api_base,
            "env_file_ok": True,
            "api_key_present": True,
            "video": {
                "path": video_path,
                "size_bytes": os.path.getsize(video_path),
                "ffprobe": video_meta,
            },
            "tiktok_video": {
                "path": tiktok_path,
                "same_as_video": (tiktok_path == video_path),
            },
            "jobs": [{"name": name, "endpoint": f"{api_base}/posts", "payload": payload} for name, payload in jobs],
        }
        print(json.dumps(summary, indent=2))
        return 0

    try:
        print(f"Uploading video: {os.path.basename(video_path)}...")
        reel_url = upload_video(api_base, api_key, video_path)
        print(f"Uploaded Reel/Story URL: {reel_url}")

        if tiktok_path == video_path or "tiktok" not in platforms:
            tiktok_url = reel_url
        else:
            print(f"Uploading TikTok video: {os.path.basename(tiktok_path)}...")
            tiktok_url = upload_video(api_base, api_key, tiktok_path)
            print(f"Uploaded TikTok URL: {tiktok_url}")

        jobs = build_jobs(
            platforms=platforms,
            caption=caption,
            reel_url=reel_url,
            tiktok_url=tiktok_url,
            ig_account=ig_account,
            tiktok_account=tiktok_account,
            is_aigc=is_aigc,
        )

        created: dict[str, str] = {}
        results: dict[str, dict] = {}
        for name, payload in jobs:
            st, resp = api_request(api_base, api_key, "POST", "/posts", payload)
            post = resp.get("post", resp) if isinstance(resp, dict) else {}
            pid = post.get("_id") or post.get("id")
            print(f"POST {name}: HTTP {st}, id={pid}, status={post.get('status')}")
            if st not in (200, 201) or not pid:
                results[name] = {"status": "failed", "http_status": st, "error": resp}
            else:
                created[name] = pid

        if created:
            deadline = time.time() + max(5, args.poll_seconds)
            while True:
                time.sleep(5)
                all_done = True
                for name, pid in created.items():
                    st, resp = api_request(api_base, api_key, "GET", f"/posts/{pid}")
                    post = resp.get("post", resp) if isinstance(resp, dict) else {}
                    p0 = (post.get("platforms") or [{}])[0]
                    p_status = p0.get("status") or post.get("status")
                    results[name] = {
                        "zernio_id": pid,
                        "status": p_status,
                        "platformPostId": p0.get("platformPostId"),
                        "platformPostUrl": p0.get("platformPostUrl"),
                        "error": p0.get("errorMessage") or p0.get("error"),
                    }
                    if p_status not in ("published", "failed", "error"):
                        all_done = False
                if all_done or time.time() >= deadline:
                    break

        print("=== FINAL ZERNIO STATUS ===")
        print(json.dumps(results, indent=2))
        now_ts = time.time()
        updated_history = dict(history)
        if results.get("instagram_reel", {}).get("status") == "published":
            updated_history["ig_reel"] = now_ts
        if results.get("tiktok", {}).get("status") == "published":
            updated_history["tiktok"] = now_ts
        if updated_history != history:
            try:
                save_publish_history(args.state_file, updated_history)
            except OSError:
                pass
        failed = [k for k, v in results.items() if v.get("status") in ("failed", "error")]
        return 1 if failed else 0
    except Exception as e:
        print(f"ERROR: {scrub_secret(str(e), api_key)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
