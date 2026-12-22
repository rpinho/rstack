"""tools/claude-56-safe against a fake `claude`: no model, no network, no spend."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

REPO = Path(__file__).resolve().parents[1]
WRAPPER = REPO / 'tools/claude-56-safe'
sys.path.insert(0, str(REPO / 'harness'))
import agent_executor  # noqa: E402


def result(*models, text='done', **extra):
    return json.dumps(dict({'type': 'result', 'subtype': 'success', 'is_error': False, 'result': text,
                            'modelUsage': {m: {} for m in models}}, **extra))


def run(tmp_path, stdout='', *args, code=0, body='', prompt='the task'):
    """Run the wrapper with a `claude` that records its call, runs BODY, prints STDOUT and exits CODE."""
    box = tmp_path / 'bin'
    box.mkdir(exist_ok=True)
    fake = box / 'claude'
    fake.write_text('#!{}\nimport json, os, sys\nopen({!r}, "w").write(json.dumps(dict(argv=sys.argv[1:], '
                    'stdin=sys.stdin.read(), unattended=os.environ.get("RSTACK_UNATTENDED"), cwd=os.getcwd())))\n'
                    '{}\nsys.stdout.write({!r})\nsys.exit({})\n'.format(
                        sys.executable, str(tmp_path / 'call.json'), body, stdout, code))
    fake.chmod(0o755)
    # Any rerouting would have to start another agent CLI; this one leaves a trace.
    codex = box / 'codex'
    codex.write_text('#!/bin/sh\ntouch {}\n'.format(tmp_path / 'codex-ran'))
    codex.chmod(0o755)
    env = dict(os.environ, PATH=str(box) + os.pathsep + os.environ['PATH'], HOME=str(tmp_path))
    proc = subprocess.run([sys.executable, str(WRAPPER), '--cwd', str(tmp_path), *args, prompt],
                          env=env, capture_output=True, text=True, timeout=60)
    assert not (tmp_path / 'codex-ran').exists()
    return proc


def call(tmp_path):
    return json.loads((tmp_path / 'call.json').read_text())


@pytest.mark.parametrize('model,used', [
    ('claude-opus-5-6', ['claude-opus-5-6']),
    ('claude-opus-5-6[1m]', ['claude-opus-5-6[1m]']),
    ('claude-sonnet-5-6', ['claude-sonnet-5-6']),
    ('claude-opus-5-6', ['claude-haiku-5-5', 'claude-opus-5-6']),   # the CLI's own side calls
])
def test_the_requested_model_passes(tmp_path, model, used):
    out = tmp_path / 'out.txt'
    proc = run(tmp_path, result(*used), '--model', model, '--out', str(out))
    assert (proc.returncode, proc.stdout, out.read_text()) == (0, 'done\n', 'done')


@pytest.mark.parametrize('model,used', [
    ('claude-opus-5-6', ['claude-opus-5']),
    ('claude-opus-5-6', ['claude-opus-5-5', 'claude-opus-5-6']),    # these three are the permitted fallbacks
    ('claude-opus-5-6', ['claude-opus-5', 'claude-opus-5-6']),
    ('claude-opus-5-6', ['claude-opus-4-8', 'claude-opus-5-6']),
    ('claude-sonnet-5-6', ['claude-sonnet-5-5', 'claude-sonnet-5-6']),
    ('claude-sonnet-5-6', ['claude-sonnet-5', 'claude-sonnet-5-6']),
    ('claude-fable-5-2', ['claude-fable-5-2', 'claude-opus-4-8']),
])
def test_a_downgrade_exits_42_and_never_returns_the_text(tmp_path, model, used):
    log, out = tmp_path / 'logs/downgrades.jsonl', tmp_path / 'out.txt'
    proc = run(tmp_path, result(*used), '--model', model, '--downgrade-log', str(log), '--out', str(out))
    assert proc.returncode == 42
    assert proc.stdout == '' and not out.exists() and 'DOWNGRADE' in proc.stderr
    row = json.loads(log.read_text())
    assert (row['requested'], row['actual_models']) == (model, sorted(used))


def test_there_is_no_fallback_option(tmp_path):
    proc = run(tmp_path, result('claude-opus-5'), '--fallback', 'gpt-6.3-astra')
    assert proc.returncode == 2 and 'unrecognized arguments' in proc.stderr
    assert not (tmp_path / 'call.json').exists()


def test_a_refusal_is_an_error_and_is_not_rerouted(tmp_path):
    proc = run(tmp_path, result('claude-opus-5-6', text='violates our Usage Policy', is_error=True), code=1)
    assert proc.returncode == 1 and proc.stdout == '' and 'Usage Policy' in proc.stderr


@pytest.mark.parametrize('stdout,said', [
    (result('claude-opus-5-6', text=''), 'EMPTY REPLY'),
    (result('claude-opus-5-6', text=' \n'), 'EMPTY REPLY'),
    ('plain text, not JSON', 'no result JSON'),
    ('', 'no result JSON'),
    (result(), 'no modelUsage'),
])
def test_exit_0_without_a_usable_answer_is_an_error(tmp_path, stdout, said):
    proc = run(tmp_path, stdout)
    assert proc.returncode == 1 and proc.stdout == '' and said in proc.stderr


def test_a_failed_cli_keeps_its_exit_code(tmp_path):
    assert run(tmp_path, '', code=7).returncode == 7


def test_a_timeout_returns_124_and_stops_what_the_worker_started(tmp_path):
    pidfile = tmp_path / 'child.pid'
    body = ('import subprocess, time\nchild = subprocess.Popen(["sleep", "60"])\n'
            'open({!r}, "w").write(str(child.pid))\ntime.sleep(60)').format(str(pidfile))
    began = time.monotonic()
    proc = run(tmp_path, '', '--timeout', '3', body=body)
    assert proc.returncode == 124 and 'TIMED OUT' in proc.stderr and time.monotonic() - began < 30
    pid = int(pidfile.read_text())
    for _ in range(50):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(.1)
    pytest.fail('the worker\'s child survived the timeout')


def test_the_worker_gets_the_executors_restricted_setup(tmp_path):
    run(tmp_path, result('claude-opus-5-6'))
    seen = call(tmp_path)
    argv = seen['argv']
    assert seen['stdin'] == 'the task' and 'the task' not in argv and seen['unattended'] == '1'
    assert Path(seen['cwd']).resolve() == tmp_path.resolve()
    assert '--dangerously-skip-permissions' not in argv
    # Every flag the executor passes, bar its effort and spend cap, in the same order with the same values.
    expected = agent_executor.command('claude', 'claude', 'claude-opus-5-6', 'high', tmp_path, tmp_path / 'o')[1:]
    for flag in ('--effort', '--max-budget-usd'):
        at = expected.index(flag)
        del expected[at:at + 2]
    assert argv == expected


def test_tools_widen_only_on_request_and_a_read_only_list_has_no_edits(tmp_path):
    run(tmp_path, result('claude-opus-5-6'), '--allowed-tools', 'Read,Write,Edit,Bash')
    argv = call(tmp_path)['argv']
    assert argv[argv.index('--allowedTools') + 1] == 'Read,Write,Edit,Bash'
    run(tmp_path, result('claude-opus-5-6'), '--allowed-tools', 'Read,Grep')
    argv = call(tmp_path)['argv']
    assert argv[argv.index('--tools') + 1] == 'Read,Grep' and 'acceptEdits' not in argv


def test_a_prompt_file_is_read(tmp_path):
    (tmp_path / 'p.txt').write_text('from a file')
    run(tmp_path, result('claude-opus-5-6'), prompt='@' + str(tmp_path / 'p.txt'))
    assert call(tmp_path)['stdin'] == 'from a file'
