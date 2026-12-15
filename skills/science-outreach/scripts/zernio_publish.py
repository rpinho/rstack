#!/usr/bin/env python3
"""Publish a copyright-safe 9:16 video to Instagram Reel, Instagram Story, and TikTok via Zernio.

Reads credentials from ~/.config/instagram/zernio.env and NEVER prints any secret or token.

Usage:
  zernio_publish.py --video clip_9x16.mp4 --caption "Plain-English caption" \
      [--tiktok-video clip_tiktok_9x16.mp4] \
      [--platforms ig_reel,ig_story,tiktok] \
      [--dry-run]
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

DEFAULT_ENV_FILE = "~/.config/instagram/zernio.env"
DEFAULT_API_BASE = "https://zernio.com/api/v1"
# Account IDs come from --ig-account/--tiktok-account or ZERNIO_IG_ACCOUNT_ID/ZERNIO_TIKTOK_ACCOUNT_ID in the env file.
DEFAULT_IG_ACCOUNT = ""
DEFAULT_TIKTOK_ACCOUNT = ""
VALID_PLATFORMS = ("ig_reel", "ig_story", "tiktok")

MH370_PATTERNS = [
    re.compile(r"\bmh[\s-]*370\b", re.I),
    re.compile(r"\bmalaysia\s+airlines\s+flight\s+370\b", re.I),
    re.compile(r"\b9m-mro\b", re.I),
]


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


def check_mh370_embargo(caption: str, paths: list[str], allow_mh370: bool) -> None:
    if allow_mh370:
        return
    haystack = caption + "\n" + "\n".join(os.path.basename(p) for p in paths)
    for pat in MH370_PATTERNS:
        if pat.search(haystack):
            raise ValueError(
                "MH370 social embargo active: publishing blocked. "
                "Pass --allow-mh370 only after the owner's explicit green light."
            )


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
    return {
        "has_video": True,
        "has_audio": a_stream is not None,
        "width": width,
        "height": height,
        "duration_s": round(duration, 2),
        "is_vertical_9x16": (height > width and width > 0),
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
    is_aigc: bool,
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
        jobs.append(
            (
                "tiktok",
                {
                    "content": caption,
                    "publishNow": True,
                    "mediaItems": [{"type": "video", "url": tiktok_url}],
                    "platforms": [
                        {
                            "platform": "tiktok",
                            "accountId": tiktok_account,
                            "platformSpecificData": {
                                "tiktokSettings": {
                                    "is_aigc": is_aigc,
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


def main() -> int:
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
    parser.add_argument("--ig-account", help="Override Instagram accountId")
    parser.add_argument("--tiktok-account", help="Override TikTok accountId")
    parser.add_argument("--no-aigc", action="store_true", help="Set TikTok is_aigc=false (default: true)")
    parser.add_argument("--poll-seconds", type=int, default=90, help="Max seconds to poll Zernio for live URLs")
    parser.add_argument("--allow-mh370", action="store_true", help="Explicitly override MH370 social embargo")
    parser.add_argument("--dry-run", action="store_true", help="Validate inputs and print payloads without uploading or posting")
    args = parser.parse_args()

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

    video_path = os.path.abspath(args.video)
    tiktok_path = os.path.abspath(args.tiktok_video) if args.tiktok_video else video_path
    for label, path in [("video", video_path), ("tiktok-video", tiktok_path)]:
        if not os.path.isfile(path):
            print(f"ERROR: {label} file not found: {path}", file=sys.stderr)
            return 1

    try:
        check_mh370_embargo(caption, [video_path, tiktok_path], args.allow_mh370)
    except ValueError as e:
        print(f"BLOCKED: {e}", file=sys.stderr)
        return 1

    env = load_env(args.env_file)
    api_base = env.get("ZERNIO_API_BASE", DEFAULT_API_BASE).rstrip("/")
    api_key = env.get("ZERNIO_API_KEY", "")
    if not api_key:
        print(f"ERROR: ZERNIO_API_KEY missing in {args.env_file}", file=sys.stderr)
        return 1

    ig_account = args.ig_account or env.get("ZERNIO_IG_ACCOUNT_ID") or DEFAULT_IG_ACCOUNT
    tiktok_account = args.tiktok_account or env.get("ZERNIO_TIKTOK_ACCOUNT_ID") or DEFAULT_TIKTOK_ACCOUNT
    if not ig_account or not tiktok_account:
        print("ERROR: set ZERNIO_IG_ACCOUNT_ID and ZERNIO_TIKTOK_ACCOUNT_ID in the env file (or pass --ig-account/--tiktok-account)", file=sys.stderr)
        return 1
    is_aigc = not args.no_aigc

    video_meta = inspect_video_ffprobe(video_path)
    if video_meta is not None:
        if not video_meta.get("has_video"):
            print(f"ERROR: no video stream detected in {video_path}", file=sys.stderr)
            return 1
        if not video_meta.get("is_vertical_9x16"):
            print(
                f"WARNING: {os.path.basename(video_path)} is {video_meta.get('width')}x{video_meta.get('height')} "
                "(expected vertical 9:16)",
                file=sys.stderr,
            )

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
        failed = [k for k, v in results.items() if v.get("status") in ("failed", "error")]
        return 1 if failed else 0
    except Exception as e:
        print(f"ERROR: {scrub_secret(str(e), api_key)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
