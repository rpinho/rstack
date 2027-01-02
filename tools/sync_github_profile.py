#!/usr/bin/env python3
"""Deterministically sync live GitHub and Zenodo stats + work-weekly SVG into a profile README.

Zero-token, idempotent updater for:
  1. <!-- AUTO-STATS:START --> ... <!-- AUTO-STATS:END --> in README.md
     - Merged/open PR counts via `gh api search/issues` for configured upstream repos
     - Study folder counts across 1-word domain hubs via `gh api repos/<owner>/<hub>/contents`
     - Zenodo public record count by ORCID (best-effort; never fails on rate-limit)
  2. <!-- WORK-STATS:START --> ... <!-- WORK-STATS:END --> in README.md + assets/work-weekly.svg
     - Public contribution calendar for `--work-user` via `gh api graphql`
     - Re-renders the 13-completed-week Warm Editorial SVG (zero private repo names/details)

Note: `assets/cumulative.svg` and `assets/weekly.svg` (and `<!-- scorecard:start -->`)
are refreshed daily by the separate Scorecard pipeline and are left untouched here.

Commits and pushes only when the underlying metrics actually change, and gates
every push with `egress-gate scan` when available.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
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
WORK_START_MARKER = "<!-- WORK-STATS:START -->"
WORK_END_MARKER = "<!-- WORK-STATS:END -->"

UPSTREAM_REPOS = [
    ("Skydex (Astronomy)", "dexes-org/skydex", "https://skydex.org"),
    ("Earthdex (Earth & Ocean)", "dexes-org/earthdex", "https://earthdex.org"),
    ("Pastdex (History & Archives)", "dexes-org/pastdex", "https://pastdex.org"),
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

WORK_CALENDAR_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""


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
    env.setdefault("GIT_TERMINAL_PROMPT", "0")
    env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes -o ConnectTimeout=10")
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
        ["gh", "api", "--method", "GET", "search/issues", "-f", f"q={query}", "--jq", ".total_count"],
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


def fetch_work_calendar(login: str, today: dt.date) -> dict | None:
    if not login:
        return None
    try:
        res = run_cmd(
            ["gh", "api", "graphql", "-f", f"query={WORK_CALENDAR_QUERY}", "-f", f"login={login}"],
            timeout=30,
        )
        payload = json.loads(res.stdout)
        cal = payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    except (subprocess.SubprocessError, KeyError, TypeError, ValueError) as exc:
        print(f"warn: work calendar unavailable for {login} ({exc}); skipping", file=sys.stderr)
        return None

    days: dict[dt.date, int] = {}
    for week in cal.get("weeks", []):
        for day in week.get("contributionDays", []):
            days[dt.date.fromisoformat(day["date"])] = int(day["contributionCount"])

    this_monday = today - dt.timedelta(days=today.weekday())
    weeks: list[tuple[dt.date, dt.date, int]] = []
    for i in range(13, 0, -1):
        start = this_monday - dt.timedelta(weeks=i)
        end = start + dt.timedelta(days=6)
        tot = sum(days.get(start + dt.timedelta(days=k), 0) for k in range(7))
        weeks.append((start, end, tot))

    return {
        "login": login,
        "total_12m": int(cal["totalContributions"]),
        "weeks": weeks,
        "sum_13w": sum(t for _, _, t in weeks),
        "avg_13w": sum(t for _, _, t in weeks) / 13.0,
        "peak": max(weeks, key=lambda x: x[2]),
        "latest": weeks[-1],
    }


def render_work_weekly_svg(work: dict, today_str: str) -> str:
    login = work["login"]
    total_12m = work["total_12m"]
    weeks: list[tuple[dt.date, dt.date, int]] = work["weeks"]
    sum_13w = work["sum_13w"]
    avg_13w = work["avg_13w"]
    peak_start, _, peak_val = work["peak"]
    latest_start, latest_end, latest_val = work["latest"]

    span_start = weeks[0][0].strftime("%b %d")
    span_end = weeks[-1][1].strftime("%b %d, %Y")
    peak_label = peak_start.strftime("%b %d")
    latest_label = latest_start.strftime("%b %d")

    # Compute a clean Y-axis max (multiple of 500 if >= 600, else multiple of 200).
    max_val = max(peak_val, 1)
    step = 500 if max_val >= 600 else 200
    y_max = int(math.ceil(max_val / step) * step)
    if y_max == max_val:
        y_max += step

    y_bottom = 660.0
    y_top = 320.0
    plot_h = y_bottom - y_top

    # Gridlines: 0, mid, y_max
    grid_vals = [0, y_max // 2, y_max]

    sans = "-apple-system, BlinkMacSystemFont, Helvetica Neue, Arial, sans-serif"
    lines: list[str] = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1360" height="820" viewBox="0 0 1360 820" role="img" aria-labelledby="title desc">',
        f'<title id="title">{total_12m:,} work contributions in the last year.</title>'
        f'<desc id="desc">Weekly GitHub contributions by {login} across 13 completed weeks ({span_start} to {span_end})</desc>',
        '<rect width="1360" height="820" fill="#FBF7EF"/>',
        f'<g fill="#2E5E3F" font-family="Arial, sans-serif" font-size="15" font-weight="700" letter-spacing="1.8">'
        f'<text x="64" y="42">DAY JOB · GITHUB CONTRIBUTIONS ({login.upper()})</text></g>',
        f'<text x="64.0" y="99.0" fill="#1c1c28" font-family="Georgia" font-size="44" font-weight="700" text-anchor="start">{total_12m:,} contributions in the last year.</text>',
        f'<text x="64.0" y="152.0" fill="#2f6f4f" font-family="Georgia" font-size="24" font-weight="700" text-anchor="start">'
        f'{sum_13w:,} contributions over the last 13 completed weeks ({avg_13w:.0f}/week · {peak_val:,} peak week)</text>',
        f'<text x="64.0" y="200.0" fill="#6b675c" font-family="{sans}" font-size="17" font-weight="400" text-anchor="start">'
        'Weekly GitHub contributions (commits, PRs, reviews) across 13 completed Monday-start weeks</text>',
        f'<text x="64.0" y="226.0" fill="#6b675c" font-family="{sans}" font-size="17" font-weight="400" text-anchor="start">'
        f'Public contribution counts from github.com/{login} (private repos) · {span_start} to {span_end}</text>',
        '<path d="M64 247H1296" stroke="#E5DFD3"/>',
    ]

    for gv in grid_vals:
        gy = y_bottom - (gv / y_max) * plot_h
        lines.append(f'<path d="M100 {gy:.1f}H1030" stroke="#E5DFD3" stroke-width="0.7"/>')
        lines.append(
            f'<text x="84.0" y="{gy + 5.0:.1f}" fill="#6b675c" font-family="{sans}" '
            f'font-size="16" font-weight="400" text-anchor="end">{gv:,}</text>'
        )

    bar_w = 48.6
    x_start = 111.4
    x_step = 71.54
    for idx, (w_start, _, count) in enumerate(weeks):
        bx = x_start + idx * x_step
        bh = max((count / y_max) * plot_h, 4.0) if count > 0 else 2.0
        by = y_bottom - bh
        is_peak = (w_start == peak_start) and (count == peak_val)
        fill = "#1f4e37" if is_peak else "#2f6f4f"
        lines.append(
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="6" fill="{fill}"/>'
        )
        cx = bx + bar_w / 2.0
        if bh >= 36.0:
            ty = by + 30.0
            tfill = "#FBF7EF"
        else:
            ty = by - 10.0
            tfill = fill
        lines.append(
            f'<text x="{cx:.1f}" y="{ty:.1f}" fill="{tfill}" font-family="Georgia" '
            f'font-size="18" font-weight="700" text-anchor="middle">{count:,}</text>'
        )

    # X-axis labels every 2 weeks (indices 0, 2, 4, 6, 8, 10, 12)
    for idx in range(0, len(weeks), 2):
        cx = x_start + idx * x_step + bar_w / 2.0
        lbl = weeks[idx][0].strftime("%b %d")
        lines.append(
            f'<text x="{cx:.1f}" y="690.0" fill="#6b675c" font-family="{sans}" '
            f'font-size="15" font-weight="400" text-anchor="middle">{lbl}</text>'
        )

    # Right-hand callout column
    lines.extend(
        [
            f'<text x="1082.0" y="352.0" fill="#2f6f4f" font-family="Georgia" font-size="38" font-weight="700" text-anchor="start">{avg_13w:.0f}/wk</text>',
            f'<text x="1082.0" y="380.0" fill="#1c1c28" font-family="{sans}" font-size="17" font-weight="400" text-anchor="start">13-week avg</text>',
            f'<text x="1082.0" y="404.0" fill="#6b675c" font-family="{sans}" font-size="15" font-weight="400" text-anchor="start">{sum_13w:,} total contribs</text>',
            f'<text x="1082.0" y="476.0" fill="#1f4e37" font-family="Georgia" font-size="38" font-weight="700" text-anchor="start">{peak_val:,}</text>',
            f'<text x="1082.0" y="504.0" fill="#1c1c28" font-family="{sans}" font-size="17" font-weight="400" text-anchor="start">Peak week</text>',
            f'<text x="1082.0" y="528.0" fill="#6b675c" font-family="{sans}" font-size="15" font-weight="400" text-anchor="start">Week of {peak_label}</text>',
            f'<text x="1082.0" y="600.0" fill="#2f6f4f" font-family="Georgia" font-size="38" font-weight="700" text-anchor="start">{latest_val:,}</text>',
            f'<text x="1082.0" y="628.0" fill="#1c1c28" font-family="{sans}" font-size="17" font-weight="400" text-anchor="start">Latest full week</text>',
            f'<text x="1082.0" y="652.0" fill="#6b675c" font-family="{sans}" font-size="15" font-weight="400" text-anchor="start">{latest_label} to {latest_end.strftime("%b %d")}</text>',
            f'<text x="64.0" y="741.0" fill="#6b675c" font-family="{sans}" font-size="14" font-weight="400" text-anchor="start">'
            f'Source: github.com/{login} public contribution calendar · Snapshot {today_str} · {total_12m:,} contributions in trailing 12 months</text>',
            f'<text x="64.0" y="764.0" fill="#6b675c" font-family="{sans}" font-size="14" font-weight="400" text-anchor="start">'
            'Auto-synced daily via GitHub GraphQL public contributionCalendar API · Private repository names and details omitted</text>',
            f'<text x="64.0" y="787.0" fill="#6b675c" font-family="{sans}" font-size="14" font-weight="400" text-anchor="start">'
            'Weeks start Monday · Current partial week excluded</text>',
            "</svg>",
        ]
    )
    return "\n".join(lines) + "\n"


def normalize_work_svg(svg_text: str) -> str:
    return re.sub(r"Snapshot \d{4}-\d{2}-\d{2}", "Snapshot YYYY-MM-DD", svg_text).strip()


def build_work_block(work: dict) -> tuple[str, str]:
    login = work["login"]
    total_12m = work["total_12m"]
    sum_13w = work["sum_13w"]
    avg_13w = work["avg_13w"]
    peak_start, _, peak_val = work["peak"]
    span_start = work["weeks"][0][0].strftime("%b %d")
    span_end = work["weeks"][-1][1].strftime("%b %d, %Y")

    body = (
        f"My work account is [{login}](https://github.com/{login}) "
        "(private repositories, public contribution counts enabled): "
        f"**{total_12m:,} GitHub contributions in the last year** and "
        f"**{sum_13w:,} contributions over the last 13 completed weeks** "
        f"({span_start} to {span_end}; **{avg_13w:.0f}/week** average, "
        f"**{peak_val:,}** peak week of {peak_start.strftime('%b %d')})."
    )
    full_block = f"{WORK_START_MARKER}\n{body}\n{WORK_END_MARKER}"
    return full_block, body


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


def strip_date_line(block: str, start_marker: str, end_marker: str) -> str:
    kept = [
        ln
        for ln in block.splitlines()
        if ln.strip() not in (start_marker, end_marker)
        and not ln.strip().startswith("_Last synced:")
    ]
    return "\n".join(kept).strip()


def update_delimited_block(
    readme_path: Path,
    start_marker: str,
    end_marker: str,
    full_block: str,
    body_no_date: str,
    *,
    required: bool = True,
) -> bool:
    text = readme_path.read_text(encoding="utf-8")
    pattern = re.compile(
        re.escape(start_marker) + r".*?" + re.escape(end_marker),
        flags=re.DOTALL,
    )
    match = pattern.search(text)
    if not match:
        if required:
            raise RuntimeError(f"Missing {start_marker} ... {end_marker} markers in {readme_path}")
        return False

    existing_body = strip_date_line(match.group(0), start_marker, end_marker)
    if existing_body == body_no_date.strip():
        return False

    new_text = text[: match.start()] + full_block + text[match.end() :]
    readme_path.write_text(new_text, encoding="utf-8")
    return True


def update_work_svg_file(svg_path: Path, new_svg: str) -> bool:
    if svg_path.exists():
        existing = svg_path.read_text(encoding="utf-8")
        if normalize_work_svg(existing) == normalize_work_svg(new_svg):
            return False
    svg_path.parent.mkdir(parents=True, exist_ok=True)
    svg_path.write_text(new_svg, encoding="utf-8")
    return True


def run_egress_gate(targets: list[Path]) -> None:
    gate = shutil.which("egress-gate") or str(Path.home() / ".local" / "bin" / "egress-gate")
    if not Path(gate).exists():
        print("warn: egress-gate not found; skipping scan", file=sys.stderr)
        return
    res = run_cmd([gate, "scan", *[str(t) for t in targets]], timeout=30, check=False)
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
    parser.add_argument(
        "--work-user",
        default="ricardophantom",
        help="Optional public work GitHub username for work-weekly.svg (empty to disable)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print blocks without editing/pushing")
    parser.add_argument("--no-push", action="store_true", help="Edit locally without git commit/push")
    args = parser.parse_args()

    repo_dir = args.repo_dir.expanduser().resolve()
    readme_path = repo_dir / "README.md"
    work_svg_path = repo_dir / "assets" / "work-weekly.svg"
    if not readme_path.exists():
        print(f"error: {readme_path} does not exist", file=sys.stderr)
        return 1

    remote_url = f"https://github.com/{args.owner}/{args.owner}.git"
    gh_bin = shutil.which("gh") or "/opt/homebrew/bin/gh"
    git_auth_args = [
        "-c",
        "credential.helper=",
        "-c",
        f"credential.helper=!{gh_bin} auth git-credential",
    ]

    if not args.dry_run and not args.no_push:
        try:
            pull = run_cmd(
                ["git", *git_auth_args, "pull", "--rebase", "--autostash", remote_url, "main"],
                cwd=repo_dir,
                timeout=20,
                check=False,
            )
            if pull.returncode != 0:
                print(
                    f"warn: git pull returned {pull.returncode}: {pull.stderr.strip()}",
                    file=sys.stderr,
                )
        except subprocess.TimeoutExpired:
            print("warn: git pull timed out after 20s; continuing with local HEAD", file=sys.stderr)

    upstream_counts: dict[str, tuple[int, int]] = {}
    for _, repo, _ in UPSTREAM_REPOS:
        merged = gh_search_count(f"repo:{repo} is:pr author:{args.owner} is:merged")
        open_prs = gh_search_count(f"repo:{repo} is:pr author:{args.owner} is:open")
        upstream_counts[repo] = (merged, open_prs)

    hub_counts: dict[str, int] = {}
    for hub, _ in DOMAIN_HUBS:
        hub_counts[hub] = count_hub_studies(args.owner, hub)

    zenodo_count = fetch_zenodo_count(args.orcid)
    now_utc = dt.datetime.now(dt.timezone.utc)
    today_utc = now_utc.strftime("%Y-%m-%d")

    full_block, body_no_date = build_stats_block(
        args.owner, args.orcid, upstream_counts, hub_counts, zenodo_count, today_utc
    )

    work = fetch_work_calendar(args.work_user, dt.date.today()) if args.work_user else None
    work_block_pair = build_work_block(work) if work else None
    work_svg = render_work_weekly_svg(work, today_utc) if work else None

    if args.dry_run:
        print(full_block)
        if work_block_pair:
            print("\n" + work_block_pair[0])
        return 0

    changed_files: list[Path] = []
    stats_changed = update_delimited_block(
        readme_path, START_MARKER, END_MARKER, full_block, body_no_date, required=True
    )
    work_text_changed = False
    if work_block_pair:
        work_text_changed = update_delimited_block(
            readme_path,
            WORK_START_MARKER,
            WORK_END_MARKER,
            work_block_pair[0],
            work_block_pair[1],
            required=False,
        )
    if stats_changed or work_text_changed:
        changed_files.append(readme_path)

    if work_svg and update_work_svg_file(work_svg_path, work_svg):
        changed_files.append(work_svg_path)

    if not changed_files:
        print("sync_github_profile: stats and charts unchanged; no commit needed.")
        return 0

    run_egress_gate(changed_files)

    if args.no_push:
        print(f"sync_github_profile: updated {[p.name for p in changed_files]} (--no-push set).")
        return 0

    rel_paths = [str(p.relative_to(repo_dir)) for p in changed_files]
    run_cmd(["git", "add", *rel_paths], cwd=repo_dir)
    diff_check = run_cmd(["git", "diff", "--cached", "--quiet"], cwd=repo_dir, check=False)
    if diff_check.returncode == 0:
        print("sync_github_profile: nothing staged after update.")
        return 0

    run_cmd(
        ["git", "commit", "-m", f"chore(profile): sync live GitHub, Zenodo, and work stats ({today_utc})"],
        cwd=repo_dir,
    )
    run_cmd(["git", *git_auth_args, "push", remote_url, "HEAD:main"], cwd=repo_dir)
    sha = run_cmd(["git", "rev-parse", "HEAD"], cwd=repo_dir).stdout.strip()
    print(f"sync_github_profile: pushed {sha} ({', '.join(rel_paths)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
