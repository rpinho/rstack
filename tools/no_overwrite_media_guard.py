#!/usr/bin/env python3
"""Tier-2 Shift-Left Guard: Never overwrite existing versioned media deliverables.

Blocks shell commands (`ffmpeg -y`, `cp`, `mv`, redirects) that target an already-existing
versioned media artifact (`*_v<N>*.{mp4,mov,png,jpg,jpeg,webp,wav,flac,mp3}`) and suggests
the exact next unused version path (`_v<N+1>`).

Can be used as:
1. Library helper: `from tools.no_overwrite_media_guard import next_versioned_path, check_command`
2. PreToolUse hook (reads JSON stdin with `tool_input.command` or `CommandLine`, exits 2 on block)
3. CLI check: `python3 tools/no_overwrite_media_guard.py --check-path path/to/file_v3.mp4`
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
from pathlib import Path
from typing import List, Optional, Tuple

MEDIA_EXTS = {".mp4", ".mov", ".png", ".jpg", ".jpeg", ".webp", ".wav", ".flac", ".mp3"}
VERSION_RE = re.compile(r"(_v)(\d+)(\.[0-9]+)?", re.IGNORECASE)
ALLOW_ENV = "RSTACK_ALLOW_MEDIA_OVERWRITE"


def is_versioned_media_path(path_str: str) -> bool:
    p = Path(path_str)
    if p.suffix.lower() not in MEDIA_EXTS:
        return False
    return bool(VERSION_RE.search(p.stem))


def next_versioned_path(path_str: str) -> str:
    """Return the next non-existent versioned path (`_v3` -> `_v4`, `_v5`, ...)."""
    p = Path(path_str)
    m = VERSION_RE.search(p.stem)
    if not m:
        candidate = p.with_name(f"{p.stem}_v2{p.suffix}")
        n = 2
        while candidate.exists():
            n += 1
            candidate = p.with_name(f"{p.stem}_v{n}{p.suffix}")
        return str(candidate)
    prefix = p.stem[: m.start()]
    tag = m.group(1)
    num = int(m.group(2))
    rest = p.stem[m.end() :]
    while True:
        num += 1
        candidate = p.with_name(f"{prefix}{tag}{num}{rest}{p.suffix}")
        if not candidate.exists():
            return str(candidate)


def _extract_target_paths(command: str, cwd: Optional[str] = None) -> List[str]:
    """Extract likely output media paths from a shell command (ffmpeg, cp, mv, redirect)."""
    targets: List[str] = []
    # Split compound shell commands conservatively on &&, ;, ||
    segments = re.split(r"(?:&&|\|\||;|\n)", command)
    base = Path(cwd) if cwd else Path.cwd()

    for seg in segments:
        seg = seg.strip()
        if not seg:
            continue
        # Output redirection: > path or >| path
        for m in re.finditer(r"(?:^|[^2&])>\|?\s*([^\s;&|]+)", seg):
            raw = m.group(1).strip("'\"")
            targets.append(str((base / raw) if not os.path.isabs(raw) else Path(raw)))
        try:
            tokens = shlex.split(seg)
        except ValueError:
            tokens = seg.split()
        if not tokens:
            continue
        cmd0 = os.path.basename(tokens[0])
        if cmd0 == "ffmpeg" and len(tokens) >= 2:
            last = tokens[-1]
            if not last.startswith("-"):
                targets.append(str((base / last) if not os.path.isabs(last) else Path(last)))
        elif cmd0 in {"cp", "mv"} and len(tokens) >= 3:
            last = tokens[-1]
            if not last.startswith("-"):
                targets.append(str((base / last) if not os.path.isabs(last) else Path(last)))
    return targets


def check_path(path_str: str) -> Tuple[bool, str]:
    """Return (ok, message). Fails closed if a versioned media path already exists."""
    if os.environ.get(ALLOW_ENV) == "1":
        return True, "ALLOWED_BY_ENV"
    p = Path(path_str)
    if is_versioned_media_path(str(p)) and p.exists():
        nxt = next_versioned_path(str(p))
        return (
            False,
            f"NO_OVERWRITE_MEDIA: Refusing to overwrite existing versioned artifact '{p}'. "
            f"Write to next version instead: '{nxt}'",
        )
    return True, "OK"


def check_command(command: str, cwd: Optional[str] = None) -> List[str]:
    if os.environ.get(ALLOW_ENV) == "1":
        return []
    errors: List[str] = []
    for target in _extract_target_paths(command, cwd=cwd):
        ok, msg = check_path(target)
        if not ok:
            errors.append(msg)
    return errors


def main() -> int:
    ap = argparse.ArgumentParser(description="Block overwriting existing versioned media artifacts.")
    ap.add_argument("--check-path", help="Check a single output file path before writing.")
    ap.add_argument("--next-version", help="Print the next unused versioned path for a file.")
    ap.add_argument("--check-command", help="Check a shell command string for media overwrites.")
    ap.add_argument("--cwd", default=None, help="Working directory for relative paths.")
    ap.add_argument("--hook", action="store_true", help="Read PreToolUse JSON payload from stdin.")
    args = ap.parse_args()

    if args.next_version:
        print(next_versioned_path(args.next_version))
        return 0

    if args.check_path:
        ok, msg = check_path(args.check_path)
        print(msg, file=sys.stdout if ok else sys.stderr)
        return 0 if ok else 2

    if args.check_command:
        errs = check_command(args.check_command, cwd=args.cwd)
        if errs:
            for e in errs:
                print(e, file=sys.stderr)
            return 2
        print("OK")
        return 0

    if args.hook or not sys.stdin.isatty():
        raw = sys.stdin.read().strip()
        if not raw:
            return 0
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            return 0
        ti = payload.get("tool_input") or payload
        cmd = ti.get("command") or ti.get("CommandLine") or ""
        cwd = payload.get("cwd") or ti.get("cwd")
        if cmd:
            errs = check_command(cmd, cwd=cwd)
            if errs:
                for e in errs:
                    print(e, file=sys.stderr)
                return 2
        return 0

    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
