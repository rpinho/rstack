#!/usr/bin/env python3
"""lane-yield: a report of what a lane yielded, not a check (11-30 cull).

For each configured lane, over a rolling window (default 48 h) it prints:
  job_hours   wall-clock hours of agent jobs, from launcher logs ("=== run/attempt ... <date>" .. "exit ... <date>")
  new_yes     claims that say NEW: yes, pass result-lint and have a HOLDS verdict (something new and refereed),
              plus lines in the lane's results ledgers (`results`: JSONL written by log_result.py) with
              new=true and a refereed verdict. With `upstream` (the lane dir holding UPSTREAM.json) such a row
              counts only once its link is a merged PR or a commit in that repo; upstream_open and
              upstream_oldest_days report our open-unmerged PRs there.
  verdicts    referee verdicts written in the window, and the share that pass
It no longer fails a lane. BURNING, DRY_ROUNDS, RUBBER_STAMP, DRY_STREAK and UNSURFACED, the YIELD_HOLD file and the
decision cards were deleted on 11-30 (general: "So we keep getting in the way of ourselves"); the only alarm is
harness/tools/published/published.py --alarm (work done, nothing published for 6 h). --act is accepted and ignored.
Exit 0, or 2 on a config error.
"""
import argparse, glob, json, os, re, sys, time
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve()
# result_lint sits beside this tool's directory in BOTH layouts: harness/tools in the
# repo, tools/ in the install. Before 11-06 this was parents[3]/'tools'/'result-lint',
# which only resolved in the repo, so ~/.local/bin/lane-yield had to symlink to the
# working tree and the installed copy could not even import. A yield test that fails
# to start is a dry lane spinning instead of being told to change direction.
LINT = HERE.parents[1]
sys.path.insert(0, str(LINT))
from result_lint import lint  # noqa: E402

DEFAULTS = dict(window_hours=48)
# The exit reason is free text, not one token: the launcher writes "exit 0", "exit stopped by
# job-stop" and "exit stopped by signal"; a run a human or a job-stop ended must still close.
STAMP = re.compile(r'^(?:=== (?:run|attempt) .*?|exit .*?)([A-Z][a-z]{2} [A-Z][a-z]{2} +\d+ \d\d:\d\d:\d\d) \S+ (\d{4})\s*$')


def parse_stamp(line):
    m = STAMP.match(line)
    if not m:
        return None
    return datetime.strptime(f'{" ".join(m.group(1).split())} {m.group(2)}', '%a %b %d %H:%M:%S %Y').timestamp()


def job_hours(paths, start, end):
    total = 0.0
    for p in paths:
        open_at = None
        try:
            lines = open(p, errors='replace').read().splitlines()
        except OSError:
            continue
        for line in lines:
            t = parse_stamp(line)
            if t is None:
                continue
            if line.startswith('==='):
                open_at = t
            elif open_at is not None:
                total += max(0.0, min(t, end) - max(open_at, start))
                open_at = None
        if open_at is not None and open_at < end:
            total += max(0.0, end - max(open_at, start))  # still running
    return total / 3600


def verdict_head(d):
    try:
        return next((l.strip() for l in open(d / 'VERDICT.md', errors='replace') if l.strip()), '')
    except OSError:
        return None


def _within(r, start, end):
    try:
        t = datetime.fromisoformat(str(r['utc']).replace('Z', '+00:00')).timestamp()
    except (KeyError, ValueError):
        return False
    return start <= t <= end


def check_lane(name, cfg, now):
    c = {**DEFAULTS, **cfg}
    # A row, log line or verdict written in the same second as this run is inside the window.
    # Float seconds round to the nearest microsecond on the way into a timestamp, so an exact
    # `t <= now` comparison drops the newest row about half the time.
    end = now + 1
    start = now - c['window_hours'] * 3600
    logs = [p for g in c.get('logs', []) for p in glob.glob(os.path.expanduser(g))]
    hours = job_hours(logs, start, end)
    claims = [Path(p) for g in c.get('claims', []) for p in glob.glob(os.path.expanduser(g)) if Path(p).is_dir()]
    verdicts = passes = new_yes = 0
    sys.path.insert(0, str(HERE.parents[2]))   # harness/ in the repo, the install root installed
    import result_gates
    lane_gates = None
    for g in c.get('results', []):
        for p in glob.glob(os.path.expanduser(g)):
            try:
                lane_gates = lane_gates or result_gates.load(Path(p).parent)
            except (OSError, ValueError):
                lane_gates = dict(paper_since='9999-12-31', novelty=[])
    for d in claims:
        v = d / 'VERDICT.md'
        if v.is_file() and start <= v.stat().st_mtime <= end:
            verdicts += 1
            head = verdict_head(d) or ''
            ok = head.upper().startswith('HOLDS')
            passes += ok
            if ok and not lint(d, new_only=True) and not result_gates.errors(lane_gates, *result_gates.claim_fields(d)):
                new_yes += 1
    attempts = 0
    up_lane, up = None, None
    if c.get('upstream'):
        sys.path.insert(0, str(HERE.parents[2]))   # harness/ in the repo, the install root installed
        import upstream
        up_lane = Path(os.path.expanduser(c['upstream']))
        data = upstream.cached(up_lane)
        if data is None or upstream.age_hours(data) > upstream.MAX_AGE_H:
            try:
                upstream.refresh(up_lane)
            except Exception:   # an old list still judges; a missing one counts nothing as shipped
                pass
        up = upstream.summary(up_lane)
    gated_week, unrefereed = None, {}
    for g in c.get('results', []):
        for p in glob.glob(os.path.expanduser(g)):
            try:
                rows = [json.loads(l) for l in open(p, errors='replace') if l.strip()]
            except (OSError, json.JSONDecodeError):
                continue
            # 11-11, friends: a lane with RESULT_GATES.json counts only results of the novelty it names
            # (new science from 2025+ papers), and reports how many of those held in the last 7 days.
            try:
                gates = result_gates.load(Path(p).parent)
            except (OSError, ValueError):
                gates = dict(paper_since='9999-12-31', novelty=[])   # unreadable gates count nothing
            if gates:
                gated_week = (gated_week or 0) + sum(
                    1 for r in rows if r.get('new') is True and str(r.get('referee', '')).upper().startswith('HOLDS')
                    and result_gates.counts(gates, r) and _within(r, now - 7 * 86400, end))
            # 11-27 fast lane: a submission the venue's checker accepted is logged `--referee NONE` and
            # refereed after merge; it stays listed here until a later row on the same link has a verdict.
            for r in rows:
                if r.get('new') is True and r.get('kind') != 'rerun':
                    unrefereed[r.get('link')] = str(r.get('referee', '')).upper() == 'NONE'
            for r in rows:
                try:
                    t = datetime.fromisoformat(str(r['utc']).replace('Z', '+00:00')).timestamp()
                except (KeyError, ValueError):
                    continue
                if not (start <= t <= end):
                    continue
                attempts += 1
                # A reproduction is not a new result (LANE_RULES_COMMON.md, FRONT.md rule 3), and
                # the referee never sees this ledger. log-result refuses `--new yes --kind rerun`
                # from 11-06, but rows written before that are still in the ledgers, so skip them
                # here too rather than count history as yield.
                if (r.get('new') is True and r.get('kind') != 'rerun'
                        and str(r.get('referee', '')).upper().startswith('HOLDS')
                        and (not gates or result_gates.counts(gates, r))
                        and (up_lane is None or not upstream.targets(up_lane, r.get('link'))
                             or upstream.taken(up_lane, r.get('link')))):
                    new_yes += 1
    share = passes / verdicts if verdicts else 0.0
    row = dict(lane=name, as_of=datetime.fromtimestamp(now).isoformat(timespec='minutes'), job_hours=round(hours, 1),
               attempts=attempts, new_yes=new_yes, verdicts=verdicts, pass_share=round(share, 3), status='REPORT', fails=[])
    if gated_week is not None:
        row['gated_holds_7d'] = gated_week
    if any(unrefereed.values()):
        row['awaiting_referee'] = sorted(k for k, v in unrefereed.items() if v)
    if c.get('upstream'):
        row.update(upstream_open=up['open_unmerged'] if up else None,
                   upstream_oldest_days=up['oldest_open_days'] if up else None,
                   upstream_merged=up['merged'] if up else None)
    return row


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--config', default=os.path.expanduser('~/.config/lane-yield.json'))
    p.add_argument('--as-of', help='ISO time to evaluate at (backtest), default now')
    p.add_argument('--lane', action='append')
    p.add_argument('--act', action='store_true', help='ignored (11-30 cull: lane-yield only reports)')
    p.add_argument('--json', action='store_true')
    a = p.parse_args(argv)
    try:
        conf = json.load(open(a.config))
    except (OSError, json.JSONDecodeError) as e:
        print(f'config error: {e}', file=sys.stderr)
        return 2
    now = datetime.fromisoformat(a.as_of).timestamp() if a.as_of else time.time()
    rows = [check_lane(n, c, now) for n, c in conf.items() if not a.lane or n in a.lane]
    for r in rows:
        if a.json:
            print(json.dumps(r))
        else:
            print(f'{r["status"]} {r["lane"]} @{r["as_of"]}: {r["job_hours"]} job-h, {r["new_yes"]} new, '
                  f'{r["verdicts"]} verdicts ({r["pass_share"]:.0%} pass)' + ''.join(f'\n  - {f}' for f in r['fails']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
