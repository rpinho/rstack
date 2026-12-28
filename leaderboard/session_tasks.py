#!/usr/bin/env python3
"""Session tasks: the work Claude models do inside Claude Code sessions, as graded runs (12-02).

Ricardo, twice (12-01, 12-02): "it doesn't make any sense that Opus has fewer scored runs than Neon. That's
impossible." The scorer graded launch.sh jobs (most Neon work) and driver-days, but not what Claude does inside its
sessions: Agent-tool subagents. (Lane driving and reporting are driver_days.py rows, one per lane per day; a run per
tell-general call would have added ~400 ungraded rows a day.) This reads them from the transcripts on
both Macs (~/.claude/projects, jq on each Mac, so the M4 runs no Python) and writes run + everyday-grade rows the way
driver_days.py does, so model-roles ingest carries them unchanged (backend claude-session).

Unit and model: an Agent task, one Agent tool call with its result (role batch; web-fetch agents mechanical). The
model is the one that wrote the majority of assistant replies in that specific job's subagent transcript slice
(falling back to toolUseResult.resolvedModel only when the subagent transcript is unavailable). A background
agent's outcome is its <task-notification>.

Grades (outcomes; a task's own text is never read for praise):
  pass    the subagent completed, the session did not dispatch the same task again, and no Ricardo correction
          followed for that model in that unit
  fail    the subagent failed or errored; or the session re-dispatched the same task (same agent type and prompt
          start) after it returned; or a Ricardo correction (~/.local/state/corrections.jsonl, both Macs) names the
          model and the unit, within 24 h after the task: one fail per correction, on the latest unit of that model
  void    interrupted or stopped by its session, or the outcome was never seen (never counts)

daily.sh runs it every hour; once per UTC day it regrades the last three finished days. --since DAY backfills;
--dry-run prints the rows without writing.
"""
import argparse
from collections import Counter, defaultdict
import datetime as dt
import fcntl
import hashlib
import json
from pathlib import Path
import re
import sys
import time

import driver_days as dd
from run_grades import run_records, table
from model_slugs import canon

# One JSON row per Agent result, task notification, SendMessage follow-up, and subagent assistant turn (jq/awk, both Macs).
JQ = r'''
def txt: if type == "string" then . elif type == "array" then (map(.text? // (.content? | tostring) // "") | join(" ")) else "" end;
if .type == "user" and ((.toolUseResult | type) == "object") and .toolUseResult.agentId != null then
  {k: "a", t: .timestamp, aid: .toolUseResult.agentId, st: .toolUseResult.status, m: .toolUseResult.resolvedModel,
   ty: .toolUseResult.agentType, p: ((.toolUseResult.prompt // "") | tostring | .[0:100]),
   err: ([.message.content[]? | select(.type == "tool_result") | .is_error][0] // false)}
elif .type == "user" and ((.message.content | txt) | contains("<task-notification>")) then
  ((.message.content | txt) | [scan("<task-id>([^<]+)</task-id>[\\s\\S]*?<status>([^<]+)</status>")][]) as $x
  | {k: "n", t: .timestamp, aid: $x[0], st: $x[1]}
elif .type == "assistant" and ((.message.content | type) == "array") then
  (.message.content[]? | select(.type == "tool_use" and .name == "SendMessage")
   | ((.input.to // .input.recipient // "") | tostring) as $to
   | select($to | test("^a[0-9a-f]{15,}$"))
   | {k: "s", t: .timestamp, aid: $to})
else empty end
'''
SUB_AWK = r'''index($0, "\"type\":\"assistant\"") { t = ""; m = "";
  if (match($0, /"timestamp":"[^"]*"/)) t = substr($0, RSTART + 13, RLENGTH - 14);
  if (match($0, /"model":"[^"]*"/)) m = substr($0, RSTART + 9, RLENGTH - 10);
  if (t != "" && m != "" && m != "<synthetic>") {
    gsub(/"/, "", f); gsub(/"/, "", aid); gsub(/"/, "", t); gsub(/"/, "", m);
    printf "{\"k\":\"m\",\"f\":\"%s\",\"aid\":\"%s\",\"t\":\"%s\",\"m\":\"%s\"}\n", f, aid, t, m
  }
}'''
SCAN = ('cd "$HOME/.claude/projects" 2>/dev/null || exit 0; '
        'find . -maxdepth 2 -name "*.jsonl" -mtime -{days} | while read -r f; do '
        'grep -h -e agentId -e "<task-notification>" -e \'"SendMessage"\' "$f" 2>/dev/null | '
        'jq -c --arg f "$f" {jq} 2>/dev/null | sed "s|^{{|{{\\"f\\":\\"$f\\",|"; '
        'sdir="${{f%.jsonl}}/subagents"; '
        'if [ -d "$sdir" ]; then '
        'for sf in "$sdir"/agent-*.jsonl; do [ -f "$sf" ] || continue; '
        'aid="${{sf##*/agent-}}"; aid="${{aid%.jsonl}}"; '
        'awk -v f="$f" -v aid="$aid" {sub_awk} "$sf" 2>/dev/null; done; fi; '
        'done')
REDO_WINDOW = dt.timedelta(hours=6)
FIX_WINDOW = dt.timedelta(hours=24)


def _msg_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return ' '.join(str(x.get('text', '') or x.get('content', '')) if isinstance(x, dict) else str(x) for x in content)
    return ''


def _collect_local(days, root=None):
    """Scan local ~/.claude/projects in one Python pass (~5s vs spawning thousands of jq/awk calls)."""
    base = Path(root) if root is not None else Path.home() / '.claude/projects'
    if not base.is_dir():
        return []
    cutoff = time.time() - days * 86400
    out = []
    for proj in sorted(base.iterdir()):
        if not proj.is_dir():
            continue
        for f in sorted(proj.glob('*.jsonl')):
            try:
                if f.stat().st_mtime < cutoff:
                    continue
                data = f.read_bytes()
            except OSError:
                continue
            if b'agentId' not in data and b'<task-notification>' not in data and b'"SendMessage"' not in data:
                continue
            rel = './{}/{}'.format(proj.name, f.name)
            aids = set()
            for raw in data.splitlines():
                if b'agentId' not in raw and b'<task-notification>' not in raw and b'"SendMessage"' not in raw:
                    continue
                try:
                    d = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(d, dict):
                    continue
                typ = d.get('type')
                ts = d.get('timestamp')
                msg = d.get('message') or {}
                content = msg.get('content')
                tur = d.get('toolUseResult')
                if typ == 'user' and isinstance(tur, dict) and tur.get('agentId') is not None:
                    aid = tur.get('agentId')
                    aids.add(str(aid))
                    err = next((bool(x.get('is_error')) for x in (content if isinstance(content, list) else ())
                                if isinstance(x, dict) and x.get('type') == 'tool_result'), False)
                    out.append(('local', dict(
                        k='a', f=rel, t=ts, aid=aid, st=tur.get('status'), m=tur.get('resolvedModel'),
                        ty=tur.get('agentType'), p=str(tur.get('prompt') or '')[:100], err=err)))
                elif typ == 'user':
                    txt = _msg_text(content)
                    if '<task-notification>' in txt:
                        for aid, st in re.findall(r'<task-id>([^<]+)</task-id>[\s\S]*?<status>([^<]+)</status>', txt):
                            out.append(('local', dict(k='n', f=rel, t=ts, aid=aid, st=st)))
                elif typ == 'assistant' and isinstance(content, list):
                    for block in content:
                        if isinstance(block, dict) and block.get('type') == 'tool_use' and block.get('name') == 'SendMessage':
                            inp = block.get('input') or {}
                            to = str(inp.get('to') or inp.get('recipient') or '')
                            if re.fullmatch(r'a[0-9a-f]{15,}', to):
                                out.append(('local', dict(k='s', f=rel, t=ts, aid=to)))
            sdir = f.with_suffix('') / 'subagents'
            if aids and sdir.is_dir():
                for aid in sorted(aids):
                    sf = sdir / f'agent-{aid}.jsonl'
                    try:
                        sbytes = sf.read_bytes()
                    except OSError:
                        continue
                    for sraw in sbytes.splitlines():
                        if b'"assistant"' not in sraw:
                            continue
                        try:
                            sd = json.loads(sraw)
                        except ValueError:
                            continue
                        if isinstance(sd, dict) and sd.get('type') == 'assistant':
                            t = sd.get('timestamp')
                            m = (sd.get('message') or {}).get('model')
                            if t and m and m != '<synthetic>':
                                out.append(('local', dict(k='m', f=rel, aid=aid, t=t, m=m)))
    return out


def collect(since):
    """[(host, row)] from both Macs."""
    days = (dt.date.today() - since).days + 2
    jq = "'" + JQ.replace("'", "'\\''") + "'"
    sub_awk = "'" + SUB_AWK.replace("'", "'\\''") + "'"
    out = []
    for host in dd.hosts():
        if not host:
            out.extend(_collect_local(days))
            continue
        for line in dd.sh(SCAN.format(days=days, jq=jq, sub_awk=sub_awk), host, timeout=1800).splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                out.append((host, row))
    return out


def _slice_majority_model(turns, end_ts, fallback):
    """Pick the canonical model that wrote the majority of replies in this job's slice."""
    counts = Counter()
    for when, model in turns:
        if end_ts is None or when <= end_ts:
            counts[model] += 1
    if counts:
        return counts.most_common(1)[0][0]
    return fallback


def tasks(rows, dirs, since, until):
    """[dict(unit, file, host, when, model, role, kind, key, verdict, reason)] for units in [since, until)."""
    finals = {}
    notifs = defaultdict(list)
    sends = defaultdict(list)
    sub_turns = defaultdict(list)
    for host, r in rows:
        path = str(r.get('f', ''))
        aid = r.get('aid')
        when = dd.utc(r.get('t'))
        if r.get('k') == 'n':
            finals[(host, aid)] = str(r.get('st', '')).lower()
            if when:
                notifs[(host, path, aid)].append((when, str(r.get('st', '')).lower()))
        elif r.get('k') == 's' and when:
            sends[(host, path, aid)].append(when)
        elif r.get('k') == 'm' and when:
            model = canon(r.get('m') or '')
            if model:
                sub_turns[(host, path, aid)].append((when, model))
    out = []
    for host, r in rows:
        when = dd.utc(r.get('t'))
        if not when or not (since <= when.date() < until):
            continue
        path = str(r.get('f', ''))
        unit = dd.unit_of(path, dirs) or path.removeprefix('./').split('/')[0]
        if r.get('k') == 'a':
            aid = r.get('aid')
            st_raw = str(r.get('st', '')).lower()
            cand_end = [t for t, _ in notifs[(host, path, aid)] if t >= when] + [t for t in sends[(host, path, aid)] if t > when]
            if st_raw != 'async_launched':
                cand_end.append(when)
            end_ts = min(cand_end) if cand_end else None
            model = _slice_majority_model(sub_turns.get((host, path, aid), ()), end_ts, canon(r.get('m') or ''))
            if not model:
                continue
            st = st_raw
            if st == 'async_launched':
                later = [(t, s) for t, s in notifs[(host, path, aid)] if t >= when]
                st = min(later, key=lambda x: x[0])[1] if later else finals.get((host, aid), 'unseen')
            if r.get('err') is True or st in ('failed', 'error'):
                verdict, reason = 'fail', 'subagent {}'.format(st if st != 'completed' else 'errored')
            elif st == 'completed':
                verdict, reason = 'pass', 'completed'
            elif st in ('killed', 'stopped', 'interrupted', 'cancelled'):
                verdict, reason = 'void: stopped by its session', st
            else:
                verdict, reason = 'void: outcome not seen', st
            out.append(dict(unit=unit, file=path, host=host, when=when, model=model, kind='agent',
                            role='mechanical' if r.get('ty') == 'web-fetch' else 'batch',
                            key=(host, path, r.get('ty'), r.get('p')), ident=(host, path, r.get('aid')),
                            verdict=verdict, reason='{} agent: {}'.format(r.get('ty') or 'general-purpose', reason)))
    redo(out)
    corrections(out, dd.corrections(), dirs)
    return out


def redo(units):
    """A completed task the same session dispatched again (same agent type and prompt start) soon after: fail."""
    by_key = defaultdict(list)
    for u in units:
        if u['kind'] == 'agent' and u['key'][3]:
            by_key[u['key']].append(u)
    for same in by_key.values():
        same.sort(key=lambda u: u['when'])
        for first, again in zip(same, same[1:]):
            if first['verdict'] == 'pass' and again['when'] - first['when'] <= REDO_WINDOW:
                first['verdict'], first['reason'] = 'fail', first['reason'] + '; dispatched again by its session'


def corrections(units, fixes, dirs):
    """Each Ricardo correction that names a model fails the latest unit of that model in its lane before it."""
    owner = {}
    for unit in set(dirs.values()):
        owner[unit] = unit
    for fix in fixes:
        model = canon(fix.get('model') or fix.get('producing_model') or '')
        when = dd.utc(fix.get('utc') or fix.get('date'))
        lane = str(fix.get('lane', ''))
        if not model or not when:
            continue
        before = [u for u in units if u['model'] == model and u['unit'] == owner.get(lane, lane)
                  and timedelta_ok(when - u['when'])]
        if before:
            u = max(before, key=lambda u: u['when'])
            u['verdict'], u['reason'] = 'fail', 'Ricardo correction: ' + str(fix.get('what', ''))[:80]


def timedelta_ok(gap):
    return dt.timedelta(0) <= gap <= FIX_WINDOW


def rows_for(days):
    live = dd.panes()
    dirs = dd.transcript_dirs(dd.units(live=live), live)
    found = tasks(collect(days[0]), dirs, days[0], days[-1] + dt.timedelta(days=1))
    rows = []
    for u in found:
        ident = 'session-' + hashlib.sha256(json.dumps(u['ident']).encode()).hexdigest()[:24]
        day = u['when'].date().isoformat()
        job = 'session-{}/{}/{}'.format(u['kind'], u['unit'], day)
        run_row = dict(run_id=ident, utc=u['when'].isoformat(), job=job, lane=u['unit'], model=u['model'],
                       effort='as run', role=u['role'], backend='claude-session', rc=None, purpose='session-task')
        grade_row = run_records.grade_fields(ident, job, u['model'], u['role'], u['verdict'], u['reason'])
        grade_row['date'] = day
        rows.append((run_row, grade_row))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--since', help='first day to grade (YYYY-MM-DD); default: the last three finished days')
    ap.add_argument('--dry-run', action='store_true', help='print a summary and the rows, write nothing')
    a = ap.parse_args(argv)
    today = dt.datetime.now(dt.timezone.utc).date()
    first = dt.date.fromisoformat(a.since) if a.since else today - dt.timedelta(days=3)
    stamp = run_records.runs_path().with_name('session-tasks.last')
    if not a.since and not a.dry_run:
        try:
            if stamp.read_text().strip() == today.isoformat():
                return 0
        except OSError:
            pass
    days = [first + dt.timedelta(days=i) for i in range((today - first).days)]
    if not days:
        return 0
    rows = rows_for(days)
    if a.dry_run:
        tally = defaultdict(lambda: defaultdict(int))
        for run_row, g in rows:
            tally[run_row['model']][g['grade'].split(':')[0]] += 1
        for model, counts in sorted(tally.items()):
            print(model, dict(counts))
        return 0
    runs = run_records.runs_path()
    runs.parent.mkdir(parents=True, exist_ok=True)
    added = 0
    with runs.with_name('session-tasks.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print('session-tasks: another run is grading; leaving it to that one')
            return 0
        try:
            pairs, _ = table(runs)
            seen = {run['run_id']: record[0] if record else {} for run, record in pairs}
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
    print('session-tasks: {} rows for {}..{}, {} new or changed'.format(len(rows), days[0], days[-1], added))
    return 0


if __name__ == '__main__':
    sys.exit(main())
