#!/usr/bin/env python3
"""One outcome number per lane: things published in the last 24 h (11-30 cull, Ricardo: "So we keep getting in the
way of ourselves"). It replaces the activity checks (cadence, lane-yield, liveness, process counts).

Published = PRs opened or merged by us in the lane's repos, results recorded (RESULTS.jsonl rows, IDEAS result or
close events with a result file), and X replies and posts (lane "x"). A PR with a result receipt counts once in the
lane that recorded it when ownership is clear. One line per lane, e.g.
  math 3 (results 2, PRs 1) · lts 6 (PRs 6) · x 4 (replies 4) · lean-golf 0

--alarm: a lane that did work in the last 6 h (model runs logged for it) and published nothing in those 6 h gets ONE
push to general with the reason, once per 6 h. That is the only alarm.

Config (optional) ~/.config/rstack/published.json: {"login": "rpinho", "repos": {"lts": ["owner/repo"], ...}}.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[2]))   # harness/ in the repo, the install root installed
from lane_paths import lane_dirs  # noqa: E402
import lane_registry  # noqa: E402

ROOT = Path(os.path.expanduser(os.environ.get('RH_ROOT', '~/.local/share/research-harness')))
CONFIG = Path(os.path.expanduser(os.environ.get('RSTACK_PUBLISHED_CONFIG', '~/.config/rstack/published.json')))
X_LOG = Path(os.path.expanduser(os.environ.get('RH_X_LOG', '~/.local/share/x-engage/log.jsonl')))
RUNS = Path(os.path.expanduser(os.environ.get('RH_MODEL_RUNS_LOG', '~/.local/state/model-runs.jsonl')))
STATE = Path(os.path.expanduser(os.environ.get('RSTACK_STATE_DIR', '~/.local/state/rstack'))) / 'published-alarm.json'
PR_URL = re.compile(r'https?://github\.com/([\w.-]+/[\w.-]+)/pull/([1-9][0-9]*)/?', re.IGNORECASE)


def when(value):
    try:
        t = dt.datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def rows(path):
    try:
        lines = Path(path).read_text(errors='replace').splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


def results(lane, since, receipts):
    """Count other results and record PR receipt owners with their in-window status."""
    n = 0
    for r in rows(lane / 'RESULTS.jsonl'):
        timestamp = when(r.get('utc'))
        if timestamp is None:
            continue
        recent = timestamp > since
        link = r.get('link')
        match = PR_URL.fullmatch(link.strip()) if isinstance(link, str) else None
        if match:
            pr = (match[1].lower(), int(match[2]))
            owners = receipts.setdefault(pr, {})
            owners[lane.name] = owners.get(lane.name, False) or recent
        elif recent:
            n += 1
    n += sum(1 for r in rows(lane / 'IDEAS.jsonl')
             if r.get('event') in ('result', 'close') and r.get('result_path') and (when(r.get('revised')) or since) > since)
    return n


def prs(login, since, run=subprocess.run):
    """Identity set of our PRs opened or merged since, empty when gh is unavailable."""
    day = since.strftime('%Y-%m-%dT%H:%M:%SZ')
    identities = set()
    for field in ('created', 'merged'):
        try:
            out = run(['gh', 'search', 'prs', '--author', login, f'--{field}', f'>={day}', '--limit', '200',
                       '--json', 'repository,number'], capture_output=True, text=True, timeout=60)
            found = json.loads(out.stdout or '[]') if out.returncode == 0 else []
        except (OSError, ValueError, subprocess.SubprocessError):
            return set()
        for pr in found:
            identities.add((pr['repository']['nameWithOwner'].lower(), pr['number']))
    return identities


def x_posts(since):
    n = {'replies': 0, 'posts': 0}
    for r in rows(X_LOG):
        if r.get('action') in ('reply', 'post') and (when(r.get('utc')) or since) > since:
            n['replies' if r['action'] == 'reply' else 'posts'] += 1
    return n


def tally(hours, run=subprocess.run, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    since = now - dt.timedelta(hours=hours)
    try:
        cfg = json.loads(CONFIG.read_text())
    except (OSError, ValueError):
        cfg = {}
    repo_lanes = {repo.lower(): lane for lane, repos in (cfg.get('repos') or {}).items() for repo in repos}
    registry = lane_registry.load(ROOT / 'lanes')
    out = {}
    receipts = {}
    for lane in lane_dirs(ROOT):
        if registry.status(registry.lane_of_session(lane.name)) in ('retired', 'ended', 'held'):
            continue
        n = results(lane, since, receipts)
        out[lane.name] = {'results': n} if n else {}

    github_prs = prs(cfg.get('login', 'rpinho'), since, run)
    for pr, owners in receipts.items():
        for lane, recent in owners.items():
            if recent:
                counts = out[lane]
                counts['results'] = counts.get('results', 0) + 1
                github_prs.discard(pr)
    for pr in sorted(github_prs):
        owners = receipts.get(pr, {})
        lane = next(iter(owners)) if len(owners) == 1 else repo_lanes.get(pr[0])
        if lane:
            counts = out.setdefault(lane, {})
            counts['PRs'] = counts.get('PRs', 0) + 1
    x = x_posts(since)
    out['x'] = {k: v for k, v in x.items() if v}
    return out


def line(table):
    def part(lane, kinds):
        total = sum(kinds.values())
        return f'{lane} {total}' + (' (' + ', '.join(f'{k} {v}' for k, v in kinds.items()) + ')' if kinds else '')
    order = sorted(table.items(), key=lambda kv: (-sum(kv[1].values()), kv[0]))
    return 'Published 24h: ' + ' · '.join(part(lane, kinds) for lane, kinds in order)


def worked(lane, since):
    return any(r.get('lane') == lane and (when(r.get('started_at')) or since) > since and r.get('purpose') != 'probe'
               for r in rows(RUNS))


def alarm(run=subprocess.run, now=None, tell=None):
    """Lanes that worked in the last 6 h and published nothing in those 6 h; each pushed to general once per 6 h."""
    now = now or dt.datetime.now(dt.timezone.utc)
    six = tally(6, run, now)
    since = now - dt.timedelta(hours=6)
    try:
        sent = json.loads(STATE.read_text())
    except (OSError, ValueError):
        sent = {}
    quiet = [lane for lane, kinds in six.items() if not sum(kinds.values()) and worked(lane, since)]
    pushed = []
    for lane in quiet:
        last = when(sent.get(lane, '')) if sent.get(lane) else None
        if last and now - last < dt.timedelta(hours=6):
            continue
        text = (f'published: lane {lane} ran model jobs in the last 6 h and published nothing (no PR, result or post). '
                'Find out what is stuck, or stop the work.')
        (tell or (lambda t: subprocess.run(['tell-general', 'fyi', t], capture_output=True, timeout=60)))(text)
        sent[lane] = now.isoformat()
        pushed.append(lane)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(sent))
    return pushed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--hours', type=float, default=24)
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--alarm', action='store_true', help='push general for lanes that worked 6 h and published nothing')
    a = ap.parse_args(argv)
    table = tally(a.hours)
    print(json.dumps(table) if a.json else line(table))
    if a.alarm:
        for lane in alarm():
            print(f'pushed general: {lane}', file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
