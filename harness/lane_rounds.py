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
    prompt = prompt.replace('OMA_AGENT=claude-code OMA_MODEL=claude-opus-5-5',
                            f'OMA_AGENT={LABEL[backend]} OMA_MODEL={model}')
    prompt = prompt.replace('claude-code (claude-opus-5-5)', f'{LABEL[backend]} ({model})')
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
            idle_round = True
            for backend, model in routes:
                if not active(root, name, workdir):
                    return
                if backend == 'agy' and agy_quota.blocked_until(model):
                    continue
                if backend == 'claude' and claude_cap.projection_main(95):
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
