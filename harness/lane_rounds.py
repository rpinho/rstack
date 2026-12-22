"""Run a canonical lane's recurring prompt through the shared executor."""
import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
import uuid

import agy_quota
import claude_cap
import codex_quota
import lane_registry
import run_records
import scratch
from agent_executor import _kill_tree
from lane_paths import resolve_lane

HERE = Path(__file__).resolve().parent
LABEL = {'agy': 'antigravity', 'claude': 'claude-code', 'codex': 'codex'}
IDLE = re.compile(r'^IDLE: .+', re.M)
SCOPE = (
    'Use public information and the existing lane approvals for submissions and contact. '
    'Keep private data local. Work within benign research, maintenance and defensive review. '
    'Skip vulnerability exploitation or reproduction, attack development, hazardous biological '
    'or chemical work, and synthesis screening evasion. Keep item, venue and task-level holds. '
    'External submissions and contact require the applicable standing or exact approval and normal egress gates.'
)


def quiet(lane):
    try:
        with (lane / 'QUIET').open(encoding='utf-8') as marker:
            line = marker.readline().strip()
    except FileNotFoundError:
        return False
    except (OSError, UnicodeError):
        return True
    match = re.fullmatch(r'until (\S+) by .+: .+', line)
    try:
        expires = datetime.fromisoformat(match[1].replace('Z', '+00:00')) if match else None
    except ValueError:
        expires = None
    return expires is None or expires.tzinfo != timezone.utc or expires > datetime.now(timezone.utc)


def dry_streak_exceeded(lane, limit=None):
    """Refuse to burn rounds when the last `limit` RESULTS.jsonl rows all have new=false."""
    if limit is None:
        limit = int(os.environ.get('RH_MAX_DRY_STREAK', '3'))
    if limit <= 0:
        return False
    results_path = lane / 'RESULTS.jsonl'
    if not results_path.is_file():
        return False
    rows = []
    try:
        with results_path.open(encoding='utf-8', errors='replace') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                if isinstance(obj, dict):
                    rows.append(obj)
    except OSError:
        return False
    if len(rows) < limit:
        return False
    return all(r.get('new') is False for r in rows[-limit:])


def _budget_path():
    custom = os.environ.get('RH_CODEX_BUDGET_PATH')
    if custom:
        return Path(custom)
    return Path.home() / '.local/state/research-harness/codex-daily-budget.json'


def _notify_cap(title, message):
    if os.environ.get('RH_DISABLE_NOTIFY') == '1':
        return
    if shutil.which('osascript'):
        script = f'display notification {json.dumps(message)} with title {json.dumps(title)}'
        try:
            subprocess.run(['osascript', '-e', script], check=False, timeout=5,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass


def codex_budget_check(name, *, record=False):
    """Enforce per-lane and global daily Codex background round caps with alert."""
    lane_cap = int(os.environ.get('RH_CODEX_LANE_DAILY_CAP', '6'))
    global_cap = int(os.environ.get('RH_CODEX_GLOBAL_DAILY_CAP', '24'))
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    path = _budget_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_suffix('.lock')
    with lock_path.open('a') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        data = {'date': today, 'total': 0, 'by_lane': {}, 'alerted': False}
        if path.is_file():
            try:
                loaded = json.loads(path.read_text(encoding='utf-8'))
                if isinstance(loaded, dict) and loaded.get('date') == today:
                    data = loaded
                    data.setdefault('by_lane', {})
                    data.setdefault('total', 0)
                    data.setdefault('alerted', False)
            except (ValueError, OSError):
                pass
        lane_count = int(data['by_lane'].get(name, 0))
        total_count = int(data.get('total', 0))
        if lane_cap > 0 and lane_count >= lane_cap:
            reason = f'lane daily codex cap ({lane_count}/{lane_cap})'
            if not data.get('alerted'):
                data['alerted'] = True
                path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
                _notify_cap('Research Harness Codex Cap', f'{name}: {reason}')
            return True, reason
        if global_cap > 0 and total_count >= global_cap:
            reason = f'global daily codex cap ({total_count}/{global_cap})'
            if not data.get('alerted'):
                data['alerted'] = True
                path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
                _notify_cap('Research Harness Codex Cap', reason)
            return True, reason
        if record:
            data['by_lane'][name] = lane_count + 1
            data['total'] = total_count + 1
            path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
        return False, ''


def active(root, name, workdir):
    lanes = root / 'lanes'
    lane = lanes / name
    registry = lane_registry.load(lanes)
    return (name in registry.lanes and registry.status(name) == 'active'
            and not (lane / 'HOLD').exists() and not (workdir / 'STOP.md').exists()
            and not quiet(lane))


def say(log, text):
    log.write((text + '\n').encode())
    log.flush()


def interrupted(run_id, code, reason):
    row = run_records.close_run(run_id, rc=code, reason=reason)
    if row and row.get('reason') == reason:
        grade = run_records.grade_fields(run_id, row['job'], row['model'], row['role'],
                                        'void: ' + reason, reason)
        run_records.append(run_records.grades_path(), grade)


def bounded(argv, workdir, env, prompt, log, timeout, run_id):
    """Keep Codex's subprocess group bounded alongside the executor's own caps."""
    with subprocess.Popen(argv, cwd=workdir, env=env, stdin=subprocess.PIPE,
                          stdout=log, stderr=subprocess.STDOUT, start_new_session=True) as process:
        def stop(signum, _frame):
            _kill_tree(process)
            interrupted(run_id, 128 + signum, 'launcher interrupted')
            raise SystemExit(128 + signum)

        previous = {sig: signal.signal(sig, stop) for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT)}
        try:
            process.communicate(input=prompt.encode(), timeout=timeout)
            return process.returncode
        except subprocess.TimeoutExpired:
            _kill_tree(process)
            interrupted(run_id, 124, 'launcher timeout')
            return 124
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)


def attempt(name, lane, workdir, backend, model, runs, log, timeout):
    executable = shutil.which(backend)
    if executable is None:
        say(log, f'== lane {backend} unavailable {run_records.utc_now()}')
        return True, False
    run_id = uuid.uuid4().hex
    output = runs / f'{run_id}.last'
    prompt = (lane / 'PROMPT.md').read_text()
    # Any Claude model the lane's prompt names, so the credit line always states what this round runs on.
    prompt = re.sub(r'OMA_AGENT=claude-code OMA_MODEL=claude-[a-z0-9-]+',
                    lambda _: f'OMA_AGENT={LABEL[backend]} OMA_MODEL={model}', prompt)
    prompt = re.sub(r'claude-code \(claude-[a-z0-9-]+\)', lambda _: f'{LABEL[backend]} ({model})', prompt)
    if backend == 'codex':
        prompt = prompt.replace('🤖 Generated with [Claude Code](https://claude.com/claude-code)',
                                'Generated with OpenAI Codex')
    env = dict(os.environ, RSTACK_LANE=name, RH_JOB=f'{name}-round', RH_LAUNCH_RUN_ID=run_id,
               RH_EXECUTOR_STANDALONE='1', RH_LAUNCH_DRIVER=name, RSTACK_CALL_ROLE='builder',
               RSTACK_UNATTENDED='1', LAUNCH_CODEX_SANDBOX='bypass', LAUNCH_PROVIDER='')
    argv = [sys.executable, str(HERE / 'agent_executor.py'), '--backend', backend, '--executable', executable,
            '--model', model, '--effort', 'medium', '--directory', str(workdir), '--output', str(output),
            '--allowed-tools', 'Read,Write,Edit,Bash,Glob,Grep', '--timeout-seconds', str(timeout)]
    say(log, f'== plain start {run_records.utc_now()} {backend} {model}')
    offset = log.seek(0, os.SEEK_END)
    context = (f'Canonical harness lane: {name}. Use its existing result ledger for verified outcomes. '
               'For lane-wide execution use the current canonical registry, QUIET, HOLD and STOP controls; '
               'they supersede old fleet-pause entries in the work log. Keep independently recorded item and venue holds. '
               'Keep reports local or use tell-general fyi for the existing conductor inbox. '
               f'This round uses {LABEL[backend]}; no additional model calls or alternate providers.')
    rc = bounded(argv, workdir, env, SCOPE + '\n' + context + '\n\n' + prompt, log, timeout + 15, run_id)
    end = log.seek(0, os.SEEK_END)
    log.seek(max(offset, end - 32768))
    tail = log.read().decode(errors='replace')
    say(log, f'== plain exit {rc} {run_records.utc_now()} {backend}')
    quota = rc != 0 and f'EXECUTOR_QUOTA {run_id}' in tail.splitlines()
    if quota:
        say(log, f'== plain quota {backend} {run_records.utc_now()}')
        if backend == 'codex':
            until = codex_quota.record(tail)
            say(log, f'== plain codex-quota-recorded {until.isoformat(timespec="minutes")}')
    result = output.read_text(errors='replace') if output.is_file() else ''
    if backend != 'codex' and result:
        try:
            result = json.loads(result).get('response' if backend == 'agy' else 'result', '') or ''
        except (ValueError, AttributeError):
            pass
    return quota, bool(IDLE.search(result))


def run(root, name, *, backend_only=None, once=False):
    lane = root / 'lanes' / resolve_lane(root, name)
    name = lane.name
    workdir = (lane / 'worktree').resolve(strict=True)
    config = json.loads((lane / 'ROUNDS.json').read_text())
    routes = [entry.split(':', 1) for entry in config['chain']]
    delay, cap, timeout = (int(config[k]) for k in ('seconds', 'idle_max', 'timeout'))
    if not routes or min(delay, cap, timeout) <= 0 or any(b not in LABEL or not model for b, model in routes):
        raise ValueError('invalid lane round settings')
    if backend_only:
        routes = [route for route in routes if route[0] == backend_only]
        if not routes:
            raise ValueError(f'no {backend_only} route for {name}')
    if not active(root, name, workdir):
        return
    runs = scratch.place(lane / 'runs', output=True)
    runs.mkdir(exist_ok=True)
    idle = 0
    with (lane / '.rounds.lock').open('a') as lock, (lane / 'contrib.log').open('a+b') as log:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        while active(root, name, workdir):
            if dry_streak_exceeded(lane):
                say(log, f'== plain dry-streak-stop {run_records.utc_now()} {name}')
                return
            idle_round = True
            for backend, model in routes:
                if not active(root, name, workdir):
                    return
                if backend == 'agy' and agy_quota.blocked_until(model):
                    continue
                if backend == 'claude' and claude_cap.projection_main(95):
                    continue
                if backend == 'codex':
                    closed_until = codex_quota.closed()
                    if closed_until:
                        say(log, f'== plain codex-quota-skip {run_records.utc_now()} {name} until {closed_until.isoformat(timespec="minutes")}')
                        continue
                    capped, reason = codex_budget_check(name, record=True)
                    if capped:
                        say(log, f'== plain codex-budget-cap {run_records.utc_now()} {name} {reason}')
                        continue
                fallback, idle_round = attempt(name, lane, workdir, backend, model, runs, log, timeout)
                if not fallback:
                    break
            if once:
                return
            idle = min(idle + 1, 6) if idle_round else 0
            time.sleep(min(cap, delay * (1 << idle)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lane')
    parser.add_argument('--root', type=Path, default=Path(os.environ.get(
        'RH_ROOT', Path.home() / '.local/share/research-harness')))
    parser.add_argument('--backend-only', choices=LABEL, help='use only this lane-configured backend')
    parser.add_argument('--once', action='store_true', help='run one round and return')
    args = parser.parse_args()
    run(args.root.expanduser(), args.lane, backend_only=args.backend_only, once=args.once)


if __name__ == '__main__':
    main()
