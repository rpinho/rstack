#!/usr/bin/env python3
"""Deterministically sync live GitHub and Zenodo stats into a profile README.

Zero-token, idempotent updater for the delimited block:
    <!-- AUTO-STATS:START -->
    ...
    <!-- AUTO-STATS:END -->

Queries:
  - Merged/open PR counts via `gh api search/issues` for configured upstream repos
  - Study folder counts across 1-word domain hubs via `gh api repos/<owner>/<hub>/contents`
  - Zenodo public record count by ORCID (best-effort; never fails on rate-limit)

Commits and pushes only when the stats content actually changes, and gates
every push with `egress-gate scan` when available.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

START_MARKER = "<!-- AUTO-STATS:START -->"
END_MARKER = "<!-- AUTO-STATS:END -->"

UPSTREAM_REPOS = [
    ("Skydex (Astronomy)", "WoshuaJolk/skydex", "https://skydex.org"),
    ("Earthdex (Earth & Ocean)", "WoshuaJolk/earthdex", "https://earthdex.org"),
    ("Pastdex (History & Archives)", "WoshuaJolk/pastdex", "https://pastdex.org"),
    (
        "Terence Tao's Table of Constants",
        "teorth/optimizationproblems",
        "https://teorth.github.io/optimizationproblems/",
    ),
]

DOMAIN_HUBS = [
    ("space", "Space, Astronomy & SETI"),
    ("earth", "Earth, Ocean & Climate"),
    ("biology", "Biology & Medicine"),
    ("physics", "Physics"),
    ("math", "Math & Optimization"),
    ("history", "History & Archives"),
    ("science", "Meta-Science & Audits"),
]

# Non-study infrastructure directories excluded when counting hub study folders.
NON_STUDY_DIRS = {
    ".github",
    "assets",
    "audits",
    "code",
    "figures",
    "friends",
    "planet_hunt",
    "referee_reports",
    "replays",
    "reports",
    "results",
    "studies",
    "tools",
}


def run_cmd(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    timeout: int = 30,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    # Ensure Homebrew / local binaries are on PATH under launchd.
    extra_paths = [
        "/opt/homebrew/bin",
        "/usr/local/bin",
        str(Path.home() / ".local" / "bin"),
    ]
    current_path = env.get("PATH", "")
    parts = [p for p in extra_paths if p not in current_path.split(":")]
    if parts:
        env["PATH"] = ":".join(parts + ([current_path] if current_path else []))
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        text=True,
        capture_output=True,
        timeout=timeout,
        check=check,
    )


def gh_search_count(query: str) -> int:
    res = run_cmd(
        ["gh", "api", "-X", "GET", "search/issues", "-f", f"q={query}", "--jq", ".total_count"],
        timeout=30,
    )
    return int(res.stdout.strip())


def count_hub_studies(owner: str, hub: str) -> int:
    res = run_cmd(
        ["gh", "api", f"repos/{owner}/{hub}/contents"],
        timeout=30,
    )
    entries = json.loads(res.stdout)
    count = 0
    for entry in entries:
        if entry.get("type") != "dir":
            continue
        name = entry.get("name", "")
        if name.startswith(".") or name in NON_STUDY_DIRS:
            continue
        count += 1
    return count


def fetch_zenodo_count(orcid: str) -> int | None:
    if not orcid:
        return None
    url = (
        "https://zenodo.org/api/records?"
        f"q=metadata.creators.person_or_org.identifiers.identifier:{orcid}&size=1"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "github-profile-sync/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        total = data.get("hits", {}).get("total")
        return int(total) if total is not None else None
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as exc:
        print(f"warn: Zenodo API unavailable ({exc}); skipping live count", file=sys.stderr)
        return None


def build_stats_block(
    owner: str,
    orcid: str,
    upstream_counts: dict[str, tuple[int, int]],
    hub_counts: dict[str, int],
    zenodo_count: int | None,
    today_utc: str,
) -> tuple[str, str]:
    """Return (full_block_with_date, body_without_date_for_diff)."""
    lines: list[str] = []
    lines.append("### Live Open-Science Stats (Auto-Synced Daily)")
    lines.append("")
    lines.append("| Registry / Track | Live Status | Links |")
    lines.append("|---|---|---|")

    for label, repo, site_url in UPSTREAM_REPOS:
        merged, open_prs = upstream_counts[repo]
        status = f"**{merged} merged PRs**"
        if open_prs > 0:
            status += f" (+ {open_prs} open)"
        repo_link = f"[`{repo}`](https://github.com/{repo}/pulls?q=is%3Apr+author%3A{owner})"
        site_label = site_url.replace("https://", "").rstrip("/")
        lines.append(f"| **{label}** | {status} | {repo_link} · [{site_label}]({site_url}) |")

    total_hub_studies = sum(hub_counts.values())
    hub_parts = [
        f"[`{hub}`](https://github.com/{owner}/{hub}) ({hub_counts[hub]})"
        for hub, _ in DOMAIN_HUBS
    ]
    lines.append(
        f"| **Domain Hub Subfolders** | **{total_hub_studies} study folders** across {len(DOMAIN_HUBS)} hubs | "
        + " · ".join(hub_parts)
        + " |"
    )

    if zenodo_count is not None:
        zenodo_url = (
            f"https://zenodo.org/search?q=metadata.creators.person_or_org.identifiers.identifier:{orcid}"
        )
        lines.append(
            f"| **Zenodo Archived Records** | **{zenodo_count} published DOIs** (ORCID `{orcid}`) | "
            f"[Zenodo catalog]({zenodo_url}) |"
        )

    body_no_date = "\n".join(lines)
    full_block = (
        f"{START_MARKER}\n"
        f"{body_no_date}\n\n"
        f"_Last synced: {today_utc} UTC (automated 0-token check via `gh api` & Zenodo API)._\n"
        f"{END_MARKER}"
    )
    return full_block, body_no_date


def strip_date_line(block: str) -> str:
    kept = [
        ln
        for ln in block.splitlines()
        if ln.strip() not in (START_MARKER, END_MARKER)
        and not ln.strip().startswith("_Last synced:")
    ]
    return "\n".join(kept).strip()


def update_readme(readme_path: Path, full_block: str, body_no_date: str) -> bool:
    text = readme_path.read_text(encoding="utf-8")
    pattern = re.compile(
        re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER),
        flags=re.DOTALL,
    )
    match = pattern.search(text)
    if not match:
        raise RuntimeError(
            f"Missing {START_MARKER} ... {END_MARKER} markers in {readme_path}"
        )

    existing_body = strip_date_line(match.group(0))
    if existing_body == body_no_date.strip():
        return False

    new_text = text[: match.start()] + full_block + text[match.end() :]
    readme_path.write_text(new_text, encoding="utf-8")
    return True


def run_egress_gate(target: Path) -> None:
    gate = shutil.which("egress-gate") or str(Path.home() / ".local" / "bin" / "egress-gate")
    if not Path(gate).exists():
        print("warn: egress-gate not found; skipping scan", file=sys.stderr)
        return
    res = run_cmd([gate, "scan", str(target)], timeout=30, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"egress-gate failed ({res.returncode}):\n{res.stdout}\n{res.stderr}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo-dir",
        type=Path,
        default=Path.home() / "dev" / "rpinho",
        help="Path to local GitHub profile repo checkout (default: ~/dev/rpinho)",
    )
    parser.add_argument("--owner", default="rpinho", help="GitHub username")
    parser.add_argument("--orcid", default="0009-0006-2744-2599", help="ORCID for Zenodo lookup")
    parser.add_argument("--dry-run", action="store_true", help="Print block without editing/pushing")
    parser.add_argument("--no-push", action="store_true", help="Edit locally without git commit/push")
    args = parser.parse_args()

    repo_dir = args.repo_dir.expanduser().resolve()
    readme_path = repo_dir / "README.md"
    if not readme_path.exists():
        print(f"error: {readme_path} does not exist", file=sys.stderr)
        return 1

    if not args.dry_run and not args.no_push:
        pull = run_cmd(["git", "pull", "--rebase", "--autostash", "origin", "main"], cwd=repo_dir, check=False)
        if pull.returncode != 0:
            print(f"warn: git pull returned {pull.returncode}: {pull.stderr.strip()}", file=sys.stderr)

    upstream_counts: dict[str, tuple[int, int]] = {}
    for _, repo, _ in UPSTREAM_REPOS:
        merged = gh_search_count(f"repo:{repo} is:pr author:{args.owner} is:merged")
        open_prs = gh_search_count(f"repo:{repo} is:pr author:{args.owner} is:open")
        upstream_counts[repo] = (merged, open_prs)

    hub_counts: dict[str, int] = {}
    for hub, _ in DOMAIN_HUBS:
        hub_counts[hub] = count_hub_studies(args.owner, hub)

    zenodo_count = fetch_zenodo_count(args.orcid)
    today_utc = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")

    full_block, body_no_date = build_stats_block(
        args.owner, args.orcid, upstream_counts, hub_counts, zenodo_count, today_utc
    )

    if args.dry_run:
        print(full_block)
        return 0

    changed = update_readme(readme_path, full_block, body_no_date)
    if not changed:
        print("sync_github_profile: stats unchanged; no commit needed.")
        return 0

    run_egress_gate(readme_path)

    if args.no_push:
        print("sync_github_profile: updated README.md (--no-push set).")
        return 0

    run_cmd(["git", "add", "README.md"], cwd=repo_dir)
    diff_check = run_cmd(["git", "diff", "--cached", "--quiet"], cwd=repo_dir, check=False)
    if diff_check.returncode == 0:
        print("sync_github_profile: nothing staged after update.")
        return 0

    run_cmd(
        ["git", "commit", "-m", f"chore(profile): sync live GitHub and Zenodo stats ({today_utc})"],
        cwd=repo_dir,
    )
    run_cmd(["git", "push", "origin", "main"], cwd=repo_dir)
    sha = run_cmd(["git", "rev-parse", "HEAD"], cwd=repo_dir).stdout.strip()
    print(f"sync_github_profile: pushed {sha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
