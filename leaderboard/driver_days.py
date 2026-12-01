#!/usr/bin/env python3
"""Driver-days: one graded row per lane per day for the model that drove the lane, scored on outcomes (12-01).

Ricardo, via general and ideas: the leaderboard showed Opus 5.5 with 205 graded tasks and Gemini 4 Neon with 402,
because only delegated jobs were graded; driving the lanes (the main work of the session models) never was. Now each
lane-day a model drove gets one row in the everyday grades (role `driver`), so the counts read "graded tasks
(delegated + driver-days)".

Who drove (per lane, per UTC day; two drivers in a day get a row each):
  * Claude: assistant turns that day in the lane sessions' transcripts (~/.claude/projects, both Macs), with the
    model each turn names. A session works in lanes/SESSION or ROOT/SESSION for each RH_DRIVER_SESSION_ROOTS root. A lane's sessions come from lanes/REGISTRY.json (sessions and aliases) and its
    DRIVER_STATUS.md ("driver: claude-open-source").
  * agy: launches that day whose RH_LAUNCH_DRIVER is agy-SESSION (model-runs.jsonl, both Macs); the model is the
    one DRIVER_STATUS.md names, else Gemini 4 Neon High.

Outcomes that day for the lane (each goes to the driver active nearest its time; a correction to the model it names):
  + a PR by us merged, or a PR or issue of ours that someone else answered (gh search; the lane's repos from
    ~/.config/rstack/published.json, else the lane whose files mention the repo most)
  + a RESULTS.jsonl row whose referee HOLDS (or ACCEPT/PASS/CONFIRMED), and an IDEAS.jsonl result event
  - a RESULTS.jsonl row whose referee FAILS, a retraction or correction row, and a Ricardo correction
    (~/.local/state/corrections.jsonl on the M4) for that lane
Verdict: pass = a positive and no negative; partial = both; fail = a negative and no positive; void = the driver
worked and nothing shipped (void never counts). A day with no driver activity gets no row.

Rows are a run record plus an everyday grade (job driver-day/LANE/DAY), so model-roles ingest and grades_feed
carry them unchanged. daily.sh calls it every hour; once per UTC day it (re)grades the last three finished days,
and a changed grade appends a new grade row. --since DAY backfills; --dry-run prints the rows without writing.
"""
import argparse
from collections import defaultdict
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from run_grades import run_records, table
from model_slugs import canon
import settings  # noqa: F401  (the host env file: RH_DRIVER_SESSION_ROOTS)

HOME = Path.home()
ROOT = Path(os.environ.get('RH_EVIDENCE_ROOT') or HOME / '.local/share/research-harness')
REMOTE = os.environ.get('RH_DRIVER_DAYS_REMOTE', 'm4')
# Other directories a lane session may work in, as ROOT/SESSION (host env file, colon-separated).
SESSION_ROOTS = [r for r in os.environ.get('RH_DRIVER_SESSION_ROOTS', '').split(':') if r]
LOGIN = 'rpinho'
HOLDS = re.compile(r'^\s*(?:HOLDS|ACCEPT|PASS|VERIFY PASS|CONFIRMED)', re.I)
FAILS = re.compile(r'^\s*(?:FAILS|REJECT|REFUTED|OVERTURNED)', re.I)
GEMINI = re.compile(r'\bgemini-\d[\w.-]+', re.I)
DRIVER = re.compile(r'\b(?:driver|Driver)\b[^\n]{0,20}?\b((?:claude|agy)-[a-z0-9-]+)')
REPO = re.compile(r'github\.com/([\w.-]+/[\w.-]+?)(?:\.git)?(?=[/#\s)\]"\'`,]|$)')
BOTS = re.compile(r'\[bot\]$|^(?:github-actions|codecov|dependabot|pre-commit-ci|netlify|vercel)', re.I)
# Assistant turns of a transcript: FILE, timestamp and model (awk, so the M4 runs no Python).
AWK = r'''index($0, "\"type\":\"assistant\"") { t = ""; m = "";
  if (match($0, /"timestamp":"[^"]*"/)) t = substr($0, RSTART + 13, RLENGTH - 14);
  if (match($0, /"model":"claude-[^"]*"/)) m = substr($0, RSTART + 9, RLENGTH - 10);
  if (t != "" && m != "") print FILENAME "\t" t "\t" m }'''


def utc(value):
    try:
        t = dt.datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def jsonl(text):
    out = []
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


def sh(cmd, host=None, timeout=300):
    """stdout of a shell command here or on HOST; '' when it fails (every source fails open)."""
    argv = ['/bin/bash', '-c', cmd] if host is None else ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10',
                                                          host, cmd]
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return ''
    return r.stdout if r.returncode == 0 else ''


def encode(path):
    return re.sub(r'[^A-Za-z0-9-]', '-', str(path))


def lanes(root=ROOT):
    """{lane: {sessions}} for the lanes the registry does not mark retired or ended."""
    try:
        reg = json.loads((root / 'lanes/REGISTRY.json').read_text()).get('lanes', {})
    except (OSError, ValueError):
        reg = {}
    out = {}
    # A lane directory that another lane lists as its alias (bio -> open-source) is that lane's.
    aliased = {a for name, e in reg.items() for a in (e.get('sessions', []) + e.get('aliases', [])) if a != name}
    for lane_dir in sorted((root / 'lanes').iterdir()) if (root / 'lanes').is_dir() else []:
        lane = lane_dir.name
        if not lane_dir.is_dir() or '.' in lane or (lane in aliased and lane not in reg):
            continue
        entry = reg.get(lane, {})
        if entry.get('status') in ('retired', 'ended'):
            continue
        sessions = {lane, *entry.get('sessions', []), *entry.get('aliases', [])}
        try:
            for name in DRIVER.findall((lane_dir / 'DRIVER_STATUS.md').read_text(errors='replace')):
                sessions.add(name.split('-', 1)[1])
        except OSError:
            pass
        out[lane] = sessions
    return out


def claude_turns(lane_sessions, since):
    """{(lane, day): [(time, model)]} from the lane sessions' transcripts on this Mac and the remote one."""
    dirs = {}
    for lane, sessions in lane_sessions.items():
        for s in sessions:
            for cwd in [ROOT / 'lanes' / s] + [Path(r).expanduser() / s for r in SESSION_ROOTS]:
                dirs[encode(cwd)] = lane
    days = (dt.date.today() - since).days + 2
    find = ('cd "$HOME/.claude/projects" 2>/dev/null && for d in {}; do [ -d "$d" ] && '
            'find "./$d" -maxdepth 1 -name "*.jsonl" -mtime -{} -print; done | while read -r f; do awk \'{}\' "$f"; done'
            ).format(' '.join(sorted(dirs)), days, AWK.replace("'", "'\\''"))
    out = defaultdict(list)
    for host in (None, REMOTE):
        for line in sh(find, host).splitlines():
            path, _, rest = line.partition('\t')
            stamp, _, model = rest.partition('\t')
            lane, when = dirs.get(path.removeprefix('./').split('/')[0]), utc(stamp)
            if lane and when and when.date() >= since and canon(model):
                out[(lane, when.date())].append((when, canon(model)))
    return out


def agy_turns(lane_sessions, since):
    """{(lane, day): [(time, model)]} from launches an agy driver made."""
    owner = {s: lane for lane, sessions in lane_sessions.items() for s in sessions}
    models = {}
    for lane in lane_sessions:
        try:
            m = GEMINI.search((ROOT / 'lanes' / lane / 'DRIVER_STATUS.md').read_text(errors='replace'))
        except OSError:
            m = None
        models[lane] = canon(m.group().lower() if m else 'gemini-4-neon') or 'google/gemini-4-neon-high'
    out = defaultdict(list)
    cmd = 'grep -h \'"driver": "agy-\' "$HOME/.local/state/model-runs.jsonl" 2>/dev/null; exit 0'
    seen = set()
    for host in (None, REMOTE):
        for r in jsonl(sh(cmd, host)):
            lane = owner.get(str(r.get('driver', ''))[4:])
            when = utc(r.get('started_at') or r.get('utc'))
            if lane and when and when.date() >= since and (r.get('run_id'), lane) not in seen:
                seen.add((r.get('run_id'), lane))
                out[(lane, when.date())].append((when, models[lane]))
    return out


def lane_rows(lane, name):
    try:
        return jsonl((ROOT / 'lanes' / lane / name).read_text(errors='replace'))
    except OSError:
        return []


def repo_lanes(lane_sessions):
    """{owner/repo: lane}: published.json first, then the lane whose own files mention the repo most."""
    counts = defaultdict(lambda: defaultdict(int))
    for lane in lane_sessions:
        for f in list((ROOT / 'lanes' / lane).glob('*.md')) + list((ROOT / 'lanes' / lane).glob('*.jsonl')):
            try:
                for repo in REPO.findall(f.read_text(errors='replace')):
                    counts[repo.lower()][lane] += 1
            except OSError:
                continue
    out = {repo: max(by.items(), key=lambda kv: kv[1])[0] for repo, by in counts.items()}
    try:
        cfg = json.loads((HOME / '.config/rstack/published.json').read_text())
    except (OSError, ValueError):
        cfg = {}
    for lane, repos in (cfg.get('repos') or {}).items():
        for repo in repos:
            out[repo.lower()] = lane
    return out


def gh(args, run=subprocess.run):
    try:
        r = run(['gh'] + args, capture_output=True, text=True, timeout=60)
        return json.loads(r.stdout or 'null') if r.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def github_outcomes(first, last, repos, run=subprocess.run):
    """[(time, lane, text)] for FIRST..LAST: our PRs merged, and our PRs or issues someone else answered, by the day
    it happened. One search over the whole span: an item found by its last update day would lose earlier answers.
    None when GitHub could not be read (search allows ~30 calls a minute), so those days are not graded as empty."""
    out = []
    span = '>={}'.format(first)
    merged = gh(['search', 'prs', '--author', LOGIN, '--merged', span, '--limit', '500',
                 '--json', 'repository,number,closedAt'], run)
    items = gh(['search', 'issues', '--author', LOGIN, '--updated', span, '--include-prs', '--limit', '500',
                '--json', 'repository,number'], run)
    if merged is None or items is None:
        return None
    for pr in merged:
        repo, when = pr['repository']['nameWithOwner'], utc(pr.get('closedAt'))
        if repo.lower() in repos and when and first <= when.date().isoformat() <= last:
            out.append((when, repos[repo.lower()], '{}#{} merged'.format(repo, pr['number'])))
    for item in items:
        repo = item['repository']['nameWithOwner']
        if repo.lower() not in repos:
            continue
        days = set()
        for path in ('issues/{}/comments', 'pulls/{}/reviews'):
            notes = gh(['api', 'repos/{}/{}'.format(repo, path.format(item['number'])), '--paginate'], run)
            for n in notes or []:
                who, when = (n.get('user') or {}).get('login'), utc(n.get('created_at') or n.get('submitted_at') or '')
                if who and who != LOGIN and not BOTS.search(who) and when and first <= when.date().isoformat() <= last:
                    if when.date() not in days:
                        days.add(when.date())
                        out.append((when, repos[repo.lower()], '{}#{} answered'.format(repo, item['number'])))
    return out


def corrections():
    return jsonl(sh('cat "$HOME/.local/state/corrections.jsonl" 2>/dev/null; exit 0', REMOTE)) + \
        jsonl(sh('cat "$HOME/.local/state/corrections.jsonl" 2>/dev/null; exit 0'))


def outcomes(lane, day, github, fixes):
    """[(time, +1|-1, model or None, text)] for LANE on DAY."""
    found = []
    for r in lane_rows(lane, 'RESULTS.jsonl'):
        when = utc(r.get('utc'))
        if not when or when.date() != day:
            continue
        what = str(r.get('what', ''))[:60]
        if str(r.get('kind', '')).lower() in ('correction', 'retraction') or 'retract' in what.lower():
            found.append((when, -1, None, 'retraction: ' + what))
        elif FAILS.match(str(r.get('referee', ''))):
            found.append((when, -1, None, 'referee FAILS: ' + what))
        elif HOLDS.match(str(r.get('referee', ''))):
            found.append((when, 1, None, 'referee HOLDS: ' + what))
    for r in lane_rows(lane, 'IDEAS.jsonl'):
        when = utc(r.get('revised') or r.get('utc'))
        if when and when.date() == day and r.get('event') == 'result' and r.get('result_path'):
            found.append((when, 1, None, 'idea result: ' + str(r.get('id', ''))))
    for when, glane, text in github:
        if glane == lane and when.date() == day:
            found.append((when, 1, None, text))
    for r in fixes:
        when = utc(r.get('utc') or r.get('date'))
        if when and when.date() == day and r.get('lane') == lane:
            model = canon(r.get('model') or r.get('producing_model') or '')
            found.append((when, -1, model, 'Ricardo correction: ' + str(r.get('what', ''))[:60]))
    return found


def grade(lane, day, turns, found):
    """{model: (verdict, reason)} for the drivers of LANE on DAY."""
    by_model = defaultdict(list)
    for when, model in turns:
        by_model[model].append(when)
    if not by_model:
        return {}
    credit = defaultdict(list)
    for when, sign, model, text in found:
        if model not in by_model:   # nearest active driver
            model = min(by_model, key=lambda m: min(abs((t - when).total_seconds()) for t in by_model[m]))
        credit[model].append((sign, text))
    out = {}
    for model in by_model:
        pos = [t for s, t in credit[model] if s > 0]
        neg = [t for s, t in credit[model] if s < 0]
        verdict = ('partial' if pos and neg else 'pass' if pos else 'fail' if neg else
                   'void: driver-day with nothing shipped')
        reason = '; '.join(pos + neg)[:400] or 'worked {} turns, shipped nothing'.format(len(by_model[model]))
        out[model] = (verdict, reason)
    return out


def rows_for(days, run=subprocess.run):
    lane_sessions = lanes()
    since = min(days)
    turns = claude_turns(lane_sessions, since)
    for key, value in agy_turns(lane_sessions, since).items():
        turns[key].extend(value)
    repos = repo_lanes(lane_sessions)
    fixes = corrections()
    rows = []
    github = github_outcomes(days[0].isoformat(), days[-1].isoformat(), repos, run)
    if github is None:
        print('driver-days: GitHub could not be read; nothing graded this run', file=sys.stderr)
        return []
    for day in days:
        for lane in sorted(lane_sessions):
            for model, (verdict, reason) in grade(lane, day, turns.get((lane, day), []),
                                                  outcomes(lane, day, github, fixes)).items():
                ident = 'driverday-' + hashlib.sha256('{}/{}/{}'.format(lane, day, model).encode()).hexdigest()[:24]
                job = 'driver-day/{}/{}'.format(lane, day)
                run_row = dict(run_id=ident, utc='{}T23:59:00+00:00'.format(day), job=job, lane=lane, model=model,
                               effort='as run', role='driver', backend='driver-day', rc=None, purpose='driver-day')
                grade_row = run_records.grade_fields(ident, job, model, 'driver', verdict, reason)
                grade_row['date'] = day.isoformat()
                rows.append((run_row, grade_row))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--since', help='first day to grade (YYYY-MM-DD); default: the last three finished days')
    ap.add_argument('--dry-run', action='store_true', help='print the rows, write nothing')
    a = ap.parse_args(argv)
    today = dt.datetime.now(dt.timezone.utc).date()
    first = dt.date.fromisoformat(a.since) if a.since else today - dt.timedelta(days=3)
    # daily.sh runs every hour; the GitHub reads take minutes, so a day is graded once (a --since run always runs).
    stamp = run_records.runs_path().with_name('driver-days.last')
    if not a.since and not a.dry_run:
        try:
            if stamp.read_text().strip() == today.isoformat():
                return 0
        except OSError:
            pass
    days = [first + dt.timedelta(days=i) for i in range((today - first).days)]
    if not days:
        return 0
    if a.dry_run:
        for run_row, g in rows_for(days):
            print('\t'.join((g['date'], run_row['lane'], g['model'], g['grade'], g['reason'][:160])))
        return 0
    runs = run_records.runs_path()
    runs.parent.mkdir(parents=True, exist_ok=True)
    with runs.with_name('driver-days.lock').open('a') as lock:
        try:   # 12-01: the hourly scorer and a backfill overlapped and graded the same days twice
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print('driver-days: another run is grading; leaving it to that one')
            return 0
        rows = rows_for(days)
        if not rows:
            return 0
        try:
            pairs, _ = table(runs)
            seen = {run['run_id']: record[0] if record else {} for run, record in pairs}
            added = 0
            for run_row, g in rows:
                if run_row['run_id'] not in seen:
                    run_records.append(runs, run_row)
                old = seen.get(run_row['run_id'], {})
                if (old.get('grade'), old.get('reason')) != (g['grade'], g['reason']):
                    run_records.append(run_records.grades_path(), g)
                    added += 1
        except (OSError, ValueError) as exc:
            run_records.warn(exc)
            return 1
    stamp.write_text(today.isoformat() + '\n')
    print('driver-days: {} rows for {}..{}, {} new or changed'.format(len(rows), days[0], days[-1], added))
    return 0


if __name__ == '__main__':
    sys.exit(main())
