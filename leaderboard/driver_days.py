#!/usr/bin/env python3
"""Driver-days: one graded row per unit per day for the model that drove it, scored on outcomes (12-01).

Ricardo, via general and ideas: the leaderboard showed Opus 5.5 with 205 graded tasks and Gemini 4 Neon with 402,
because only delegated jobs were graded; driving the lanes (the main work of the session models) never was. Now each
day a model drove a unit gets one row in the everyday grades (role `driver`), so the counts read "graded tasks
(delegated + driver-days)".

Units: the lanes in lanes/REGISTRY.json that are not retired or ended, plus every Claude session that drives no lane
(claude-ideas: ideas). A unit's sessions are its registry sessions and aliases, the session its DRIVER_STATUS.md
names ("driver: claude-open-source"), and for a non-lane unit its own session.

Who drove (per unit, per UTC day; two drivers in a day get a row each):
  * Claude: assistant turns that day in the unit's transcripts (~/.claude/projects, both Macs), with the model each
    turn names. A session's transcripts are those of its working directory: lanes/SESSION, ROOT/SESSION for each
    RH_DRIVER_SESSION_ROOTS root, and where its tmux pane is now (both Macs; claude-harness works in the repo).
  * agy: launches that day whose RH_LAUNCH_DRIVER is agy-SESSION (model-runs.jsonl, both Macs); the model is the
    one DRIVER_STATUS.md names, else Gemini 4 Neon High.

Outcomes, each credited to one unit and, when it says, one model (else the unit's driver active nearest its time):
  + a PR of ours merged, or a PR or issue of ours someone else answered: credited to the unit whose transcripts
    mention that exact item most, with that transcript's model; else the lane whose repos it is
    (~/.config/rstack/published.json, then the lane whose files mention the repo most)
  + a RESULTS.jsonl row whose referee HOLDS (or ACCEPT/PASS/CONFIRMED): the lane's
  + an IDEAS.jsonl result event: the session that recorded it (recorded_session/recorded_by, 12-01), never the
    delegated job that produced it (that job has its own grade). Older events name no recorder: a report in an
    ideas_* folder was recorded by the ideas session, any other by the lane that owns it.
  - a RESULTS.jsonl row whose referee FAILS, a retraction or correction row: the lane's
  - a Ricardo correction (~/.local/state/corrections.jsonl on the M4): its lane, and the model it names
Verdict: pass = a positive and no negative; partial = both; fail = a negative and no positive; void = the driver
worked and nothing shipped (void never counts). An outcome on a day its unit did not otherwise drive still makes a
row for the model it names; with no driver and no named model it is dropped.

Rows are a run record plus an everyday grade (job driver-day/UNIT/DAY), so model-roles ingest and grades_feed
carry them unchanged. daily.sh calls it every hour; once per UTC day it (re)grades the last three finished days,
and a changed grade appends a new grade row. --since DAY backfills; --dry-run prints the rows without writing.
"""
import argparse
from collections import Counter, defaultdict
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
CODEX_AWK = r'''index($0, "\"type\":\"turn_context\"") { t = ""; c = ""; m = "";
  if (match($0, /"timestamp":"[^"]*"/)) t = substr($0, RSTART + 13, RLENGTH - 14);
  if (match($0, /"cwd":"[^"]*"/)) c = substr($0, RSTART + 7, RLENGTH - 8);
  if (match($0, /"model":"[^"]*"/)) m = substr($0, RSTART + 9, RLENGTH - 10);
  if (t != "" && c != "" && m != "") print c "\t" t "\t" m }'''
PANES = '"$HOME/.local/bin/tmux" list-panes -a -F "#{session_name}\t#{pane_current_path}" 2>/dev/null; exit 0'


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


def hosts():
    """This Mac, then the remote one (RH_DRIVER_DAYS_REMOTE; empty for none)."""
    return [None] + ([REMOTE] if REMOTE else [])


def sh(cmd, host=None, timeout=300, data=None):
    """stdout of a shell command here or on HOST; '' when it fails (every source fails open)."""
    argv = ['/bin/bash', '-c', cmd] if host is None else ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10',
                                                          host, cmd]
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, input=data)
    except (OSError, subprocess.SubprocessError):
        return ''
    return r.stdout if r.returncode == 0 else ''


def encode(path):
    return re.sub(r'[^A-Za-z0-9-]', '-', str(path))


def bare(session):
    return re.sub(r'^(?:claude|agy|codex)-', '', session)


def panes():
    """[(session, cwd)] of the tmux panes on this Mac and the remote one."""
    out = []
    for host in hosts():
        for line in sh(PANES, host).splitlines():
            name, _, cwd = line.partition('\t')
            if name and cwd:
                out.append((name, cwd))
    return out


def units(root=None, live=None):
    """{unit: {sessions}}: registry lanes not retired or ended, then Claude sessions that drive no lane."""
    root = root or ROOT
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
                sessions.add(bare(name))
        except OSError:
            pass
        out[lane] = sessions
    taken = {s for sessions in out.values() for s in sessions}
    for name, _ in (panes() if live is None else live):
        if name.startswith(('claude-', 'codex-')) and bare(name) not in taken:
            out[bare(name)] = {bare(name)}
            taken.add(bare(name))
    return out


def transcript_dirs(unit_sessions, live=None):
    """{encoded transcript dir: unit}."""
    owner = {s: unit for unit, sessions in unit_sessions.items() for s in sessions}
    dirs = {}
    for unit, sessions in unit_sessions.items():
        for s in sessions:
            for cwd in [ROOT / 'lanes' / s] + [Path(r).expanduser() / s for r in SESSION_ROOTS]:
                dirs[encode(cwd)] = unit
    for name, cwd in (panes() if live is None else live):
        if name.startswith(('claude-', 'codex-')) and bare(name) in owner:
            dirs.setdefault(encode(cwd), owner[bare(name)])
    return dirs


def scan(dirs, since, body, data=None):
    """Run BODY (reading the file list on stdin, one path per line) over the transcripts of DIRS modified since."""
    days = (dt.date.today() - since).days + 2
    files = ('cd "$HOME/.claude/projects" 2>/dev/null || exit 0; for d in {}; do [ -d "$d" ] && '
             'find "./$d" -maxdepth 1 -name "*.jsonl" -mtime -{} -print; done').format(' '.join(sorted(dirs)), days)
    return [(host, line) for host in hosts()
            for line in sh(files + ' | ' + body, host, data=data).splitlines()]


def unit_of(path, dirs):
    return dirs.get(path.removeprefix('./').split('/')[0])


def claude_turns(dirs, since):
    """({(unit, day): [(time, model)]}, {(host, file): model}) from the units' transcripts."""
    out, file_model = defaultdict(list), {}
    body = "while read -r f; do awk '{}' \"$f\"; done".format(AWK.replace("'", "'\\''"))
    for host, line in scan(dirs, since, body):
        path, _, rest = line.partition('\t')
        stamp, _, model = rest.partition('\t')
        unit, when, model = unit_of(path, dirs), utc(stamp), canon(model)
        if unit and when and model:
            file_model[(host, path)] = model
            if when.date() >= since:
                out[(unit, when.date())].append((when, model))
    return out, file_model


def codex_turns(dirs, since):
    """{(unit, day): [(time, model)]} from Codex rollout files (.jsonl and .jsonl.zst) on both Macs."""
    days = (dt.date.today() - since).days + 2
    awk_q = CODEX_AWK.replace("'", "'\\''")
    cmd = ('cd "$HOME/.codex/sessions" 2>/dev/null || exit 0; '
           f'find . \\( -name "*.jsonl" -o -name "*.jsonl.zst" \\) -mtime -{days} | while read -r f; do '
           'case "$f" in '
           f'*.zst) zstd -dc "$f" 2>/dev/null | awk \'{awk_q}\' ;; '
           f'*) awk \'{awk_q}\' "$f" ;; '
           'esac; done')
    out = defaultdict(list)
    for host in hosts():
        for line in sh(cmd, host).splitlines():
            cwd, _, rest = line.partition('\t')
            stamp, _, model = rest.partition('\t')
            unit = dirs.get(encode(cwd))
            when = utc(stamp)
            cm = canon(model)
            if unit and when and cm and when.date() >= since:
                out[(unit, when.date())].append((when, cm))
    return out


def agy_turns(unit_sessions, since):
    """{(unit, day): [(time, model)]} from launches an agy driver made."""
    owner = {s: unit for unit, sessions in unit_sessions.items() for s in sessions}
    models = {}
    for unit in unit_sessions:
        try:
            m = GEMINI.search((ROOT / 'lanes' / unit / 'DRIVER_STATUS.md').read_text(errors='replace'))
        except OSError:
            m = None
        models[unit] = canon(m.group().lower() if m else 'gemini-4-neon') or 'google/gemini-4-neon-high'
    out = defaultdict(list)
    cmd = 'grep -h \'"driver": "agy-\' "$HOME/.local/state/model-runs.jsonl" 2>/dev/null; exit 0'
    seen = set()
    for host in hosts():
        for r in jsonl(sh(cmd, host)):
            unit = owner.get(str(r.get('driver', ''))[4:])
            when = utc(r.get('started_at') or r.get('utc'))
            if unit and when and when.date() >= since and (r.get('run_id'), unit) not in seen:
                seen.add((r.get('run_id'), unit))
                out[(unit, when.date())].append((when, models[unit]))
    return out


def lane_rows(lane, name):
    try:
        return jsonl((ROOT / 'lanes' / lane / name).read_text(errors='replace'))
    except OSError:
        return []


def repo_lanes(unit_sessions):
    """{owner/repo: lane}: published.json first, then the lane whose own files mention the repo most."""
    counts = defaultdict(Counter)
    for lane in unit_sessions:
        for f in list((ROOT / 'lanes' / lane).glob('*.md')) + list((ROOT / 'lanes' / lane).glob('*.jsonl')):
            try:
                for repo in REPO.findall(f.read_text(errors='replace')):
                    counts[repo.lower()][lane] += 1
            except OSError:
                continue
    out = {repo: by.most_common(1)[0][0] for repo, by in counts.items()}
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


def github_items(first, last, run=subprocess.run):
    """[(time, repo, number, text)] for FIRST..LAST: our PRs merged, and our PRs or issues someone else answered, by
    the day it happened. One search over the whole span: an item found by its last update day would lose earlier
    answers. None when GitHub could not be read (search allows ~30 calls a minute), so those days are not graded."""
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
        if when and first <= when.date().isoformat() <= last:
            out.append((when, repo, pr['number'], '{}#{} merged'.format(repo, pr['number'])))
    for item in items:
        repo, days = item['repository']['nameWithOwner'], set()
        for path in ('issues/{}/comments', 'pulls/{}/reviews'):
            notes = gh(['api', 'repos/{}/{}'.format(repo, path.format(item['number'])), '--paginate'], run)
            for n in notes or []:
                who, when = (n.get('user') or {}).get('login'), utc(n.get('created_at') or n.get('submitted_at') or '')
                if who and who != LOGIN and not BOTS.search(who) and when and first <= when.date().isoformat() <= last:
                    if when.date() not in days:
                        days.add(when.date())
                        out.append((when, repo, item['number'], '{}#{} answered'.format(repo, item['number'])))
    return out


ITEM_REF = "[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(/pull/|/issues/|#)[0-9]+"
ITEM = re.compile(r'([\w.-]+/[\w.-]+)(?:/pull/|/issues/|#)(\d+)$')


def mentions(items, dirs, since, file_model):
    """{(repo, number): (unit, model)}: the unit whose transcripts mention the item most, and that file's model.
    One extended regex pulls every owner/repo/pull/N, /issues/N or owner/repo#N reference out of the transcripts
    (a fixed-string grep for hundreds of items took over ten minutes on one 665 MB folder; this takes ten seconds)."""
    wanted = {(repo.lower(), int(number)): (repo, number) for _, repo, number, _ in items}
    if not wanted:
        return {}
    body = "tr '\\n' '\\0' | xargs -0 grep -HoE '{}' 2>/dev/null; exit 0".format(ITEM_REF)
    counts, best = defaultdict(Counter), {}
    for host, line in scan(dirs, since, body):
        path, _, ref = line.rpartition(':')
        m = ITEM.match(ref)
        item = wanted.get((m.group(1).lower(), int(m.group(2)))) if m else None
        unit = unit_of(path, dirs)
        if item and unit:
            counts[item][unit] += 1
            best.setdefault((item, unit), file_model.get((host, path)))
    return {item: (by.most_common(1)[0][0], best.get((item, by.most_common(1)[0][0])))
            for item, by in counts.items()}


def corrections():
    return [r for host in hosts()
            for r in jsonl(sh('cat "$HOME/.local/state/corrections.jsonl" 2>/dev/null; exit 0', host))]


def idea_recorder(row, owner):
    """(unit, model) that recorded an idea result: its recorded_session, else the ideas session when the report is
    in an ideas_* folder (before 12-01 results named no recorder), else (None, model): the lane that owns it.
    12-01 ideas: `session: digest` only says where the idea came from; every digest idea has it, whichever lane
    tests it (math_ivanov_1130 was the math lane's own job)."""
    session = bare(str(row.get('recorded_session') or ''))
    model = canon(row.get('recorded_by') or '') or None
    if session:
        return owner.get(session, session), model
    if re.search(r'/ideas_[^/]+/', str(row.get('result_path', ''))):
        return owner.get('ideas', 'ideas'), model
    return None, model


def outcomes(unit_sessions, days, github, credit, fixes, turns=None):
    """{(unit, day): [(time, +1|-1, model or None, text)]}."""
    owner = {s: unit for unit, sessions in unit_sessions.items() for s in sessions}
    wanted = set(days)
    found = defaultdict(list)

    def add(unit, when, sign, model, text):
        if unit and when and when.date() in wanted:
            found[(unit, when.date())].append((when, sign, model, text))

    def verified_idea_model(unit, when, row, claimed_model):
        session_name = str(row.get('recorded_session') or '')
        if not turns or not when or not session_name:
            return claimed_model
        prefix = 'openai/' if session_name.startswith('codex-') else 'anthropic/' if session_name.startswith('claude-') else None
        if not prefix:
            return claimed_model
        matching = [(t, m) for t, m in turns.get((unit, when.date()), ()) if m.startswith(prefix)]
        if not matching:
            return claimed_model
        nearest = min(matching, key=lambda x: abs((x[0] - when).total_seconds()))[1]
        return nearest

    for lane in unit_sessions:
        for r in lane_rows(lane, 'RESULTS.jsonl'):
            when, what = utc(r.get('utc')), str(r.get('what', ''))[:60]
            if str(r.get('kind', '')).lower() in ('correction', 'retraction') or 'retract' in what.lower():
                add(lane, when, -1, None, 'retraction: ' + what)
            elif FAILS.match(str(r.get('referee', ''))):
                add(lane, when, -1, None, 'referee FAILS: ' + what)
            elif HOLDS.match(str(r.get('referee', ''))):
                add(lane, when, 1, None, 'referee HOLDS: ' + what)
        for r in lane_rows(lane, 'IDEAS.jsonl'):
            if r.get('event') == 'result' and r.get('result_path'):
                unit, model = idea_recorder(r, owner)
                when = utc(r.get('revised') or r.get('utc'))
                target_unit = unit or lane
                model = verified_idea_model(target_unit, when, r, model)
                add(target_unit, when, 1, model,
                    'idea result ({}): {}'.format(lane, str(r.get('id', ''))[:8]))
    repos = repo_lanes(unit_sessions)
    for when, repo, number, text in github:
        unit, model = credit.get((repo, number), (repos.get(repo.lower()), None))
        add(unit, when, 1, model, text)
    for r in fixes:
        add(owner.get(str(r.get('lane', '')), r.get('lane')), utc(r.get('utc') or r.get('date')), -1,
            canon(r.get('model') or r.get('producing_model') or '') or None,
            'Ricardo correction: ' + str(r.get('what', ''))[:60])
    return found


def grade(turns, found):
    """{model: (verdict, reason)} for one unit-day."""
    by_model = defaultdict(list)
    for when, model in turns:
        by_model[model].append(when)
    for when, _, model, _ in found:          # an outcome on a day the unit did not otherwise drive
        if model and model not in by_model:
            by_model[model].append(when)
    if not by_model:
        return {}
    credit = defaultdict(list)
    for when, sign, model, text in found:
        if model not in by_model:   # the driver active nearest its time
            model = min(by_model, key=lambda m: min(abs((t - when).total_seconds()) for t in by_model[m]))
        credit[model].append((sign, text))
    out = {}
    for model, times in by_model.items():
        pos = [t for s, t in credit[model] if s > 0]
        neg = [t for s, t in credit[model] if s < 0]
        verdict = ('partial' if pos and neg else 'pass' if pos else 'fail' if neg else
                   'void: driver-day with nothing shipped')
        # Counts first: the detail is cut at 400 characters (ideas, 12-01: its PRs fell off the end of the reason).
        reason = ('{} positive, {} negative: {}'.format(len(pos), len(neg), '; '.join(pos + neg))[:400]
                  if pos or neg else 'worked {} turns, shipped nothing'.format(len(times)))
        out[model] = (verdict, reason)
    return out


def rows_for(days, run=subprocess.run):
    live = panes()
    unit_sessions = units(live=live)
    dirs = transcript_dirs(unit_sessions, live)
    since = min(days)
    turns, file_model = claude_turns(dirs, since)
    for key, value in codex_turns(dirs, since).items():
        turns[key].extend(value)
    for key, value in agy_turns(unit_sessions, since).items():
        turns[key].extend(value)
    github = github_items(days[0].isoformat(), days[-1].isoformat(), run)
    if github is None:
        print('driver-days: GitHub could not be read; nothing graded this run', file=sys.stderr)
        return []
    found = outcomes(unit_sessions, days, github, mentions(github, dirs, since, file_model), corrections(), turns=turns)
    rows = []
    for day in days:
        for unit in sorted(unit_sessions):
            for model, (verdict, reason) in grade(turns.get((unit, day), []), found.get((unit, day), [])).items():
                ident = 'driverday-' + hashlib.sha256('{}/{}/{}'.format(unit, day, model).encode()).hexdigest()[:24]
                job = 'driver-day/{}/{}'.format(unit, day)
                run_row = dict(run_id=ident, utc='{}T23:59:00+00:00'.format(day), job=job, lane=unit, model=model,
                               effort='as run', role='driver', backend='driver-day', rc=None, purpose='driver-day')
                grade_row = run_records.grade_fields(ident, job, model, 'driver', verdict, reason)
                grade_row['date'] = day.isoformat()
                rows.append((run_row, grade_row))
    return rows


def show(unit=None, out=None):
    """Print the stored driver-day rows (the latest grade of each), optionally for one unit. Reads only the ledgers."""
    out = out or sys.stdout
    pairs, _ = table(run_records.runs_path())
    n = 0
    for run, record in sorted(pairs, key=lambda p: (p[0].get('job', ''), p[0].get('model', ''))):
        if run.get('backend') != 'driver-day' or (unit and run.get('lane') != unit):
            continue
        g = record[0] if record else {}
        print('\t'.join((run['job'].rsplit('/', 1)[-1], run.get('lane', ''), run.get('model', ''),
                         str(g.get('grade', 'ungraded')), str(g.get('reason', ''))[:200])), file=out)
        n += 1
    print('{} driver-day row(s){}'.format(n, ' for ' + unit if unit else ''), file=sys.stderr)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__.split('\n')[0], formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='Where the rows land (12-01, ideas asked):\n'
               '  runs    {}  (backend driver-day, job driver-day/UNIT/DAY)\n'
               '  grades  {}  (role driver; the latest row per run_id counts)\n'
               '  scorer  $MODEL_LEDGER, ~/.local/state/model-scorer/evaluations.jsonl on the m5 (pick_role driver),\n'
               '          after the hourly com.ricardo.model-scorer run; grades_feed.py exports them from there.\n'
               'Check your own rows in seconds: driver_days.py --show UNIT (e.g. --show ideas).\n'
               'A --dry-run regrades from scratch (transcripts on both Macs, then GitHub) and takes 10-20 minutes;\n'
               'run it in the background, not under a 2-minute command timeout.'.format(
                   run_records.runs_path(), run_records.grades_path()))
    ap.add_argument('--since', help='first day to grade (YYYY-MM-DD); default: the last three finished days')
    ap.add_argument('--dry-run', action='store_true', help='print the rows, write nothing (10-20 minutes)')
    ap.add_argument('--show', nargs='?', const='', metavar='UNIT',
                    help='print the stored rows (all units, or one) from the ledgers and exit; takes seconds')
    a = ap.parse_args(argv)
    if a.show is not None:
        return show(a.show or None)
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
    if a.dry_run or a.since:
        print('driver-days: regrading {}..{} from transcripts on both Macs and GitHub; this takes 10-20 minutes'
              .format(days[0], days[-1]), file=sys.stderr)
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
            # A regrade that no longer finds a row (a unit or model it credited before) voids the old one.
            fresh = {r['run_id'] for r, _ in rows}
            graded = {d.isoformat() for d in days}
            for run, record in pairs:
                if (run.get('backend') == 'driver-day' and run['run_id'] not in fresh
                        and run['job'].rsplit('/', 1)[-1] in graded and record
                        and not str(record[0].get('grade', '')).startswith('void: regraded away')):
                    g = run_records.grade_fields(run['run_id'], run['job'], run['model'], 'driver',
                                                 'void: regraded away', 'a later regrade gives this day to no such row')
                    g['date'] = run['job'].rsplit('/', 1)[-1]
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
