"""12-11: anyone may be liked, followed or messaged; the x-log repair still works. Stub transports only."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from test_x_submit_gate import gate, probe, route

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'harness'))

POST = '1234567'
PARENT = 'https://x.com/someone/status/' + POST
OUR_REPLY = 'https://x.com/project/status/7654321'


@pytest.fixture
def evidence(tmp_path, monkeypatch):
    engage, state, hot = [tmp_path / n for n in ('engage', 'state', 'hot')]
    for path in (engage, state, hot):
        path.mkdir()
    for key, path in dict(X_ENGAGE_DIR=engage, RSTACK_STATE_DIR=state, X_HOT_STATE=hot,
                          X_ROUTE_LEDGER=state / 'x-route.jsonl', X_ENGAGE_LOG=engage / 'log.jsonl').items():
        monkeypatch.setenv(key, str(path))
    return engage, state, hot


def write_rows(path, *rows):
    with path.open('a') as stream:
        for row in rows:
            stream.write(json.dumps(row) + '\n')


def read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def hook_env(evidence):
    engage, state, hot = evidence
    cfg = state / 'submit.json'
    cfg.write_text(json.dumps(dict(handle='example_sci')))
    return dict(X_ENGAGE_DIR=str(engage), X_HOT_STATE=str(hot), RSTACK_STATE_DIR=str(state),
                X_SUBMIT_GATE_CONFIG=str(cfg), X_ROUTE_CONFIG=str(engage.parent / 'route.json'), PATH='/usr/bin:/bin')


@pytest.mark.parametrize('summary', ['Sends a DM to @someone', 'Sends a message to @someone',
                                     "Likes @someone's post " + POST + ' on X', 'Follows @someone on X'])
def test_the_browser_may_like_follow_or_message_anyone(evidence, summary):
    env = hook_env(evidence)
    probe(env)
    assert gate(env, summary) is None
    assert not (evidence[0] / 'log.jsonl').exists()


@pytest.mark.parametrize('kind,target', [('like', PARENT), ('follow', '@someone')])
def test_x_route_sends_any_like_or_follow_to_the_browser(evidence, tmp_path, kind, target):
    out, _ = route(hook_env(evidence), tmp_path, kind, target, xr='raise AssertionError("API ran")',
                   ask='raise AssertionError("Lookup ran")')
    assert out.returncode == 10 and 'BROWSER ALLOWED' in out.stdout, out.stderr


def test_x_log_hot_reply_tagging_and_repair(evidence):
    engage = evidence[0]
    (engage / 'REPLY_DRAFTS.md').write_text(
        '## HOT 2026-11-28T16:00:00Z @someone ' + PARENT + '\nStatus: posted\n'
        '> Quoted text https://x.com/other/status/2222222\n'
        '## READY 2026-11-28T16:00:00Z @other https://x.com/other/status/3333333\n')
    log = engage / 'log.jsonl'
    old_rows = [dict(action='reply_uncertain', target_url=PARENT),
                dict(action='reply', target_url=PARENT, source='existing'),
                dict(action='reply', target_url=OUR_REPLY),
                dict(action='reply', target_url='https://x.com/other/status/2222222'),
                dict(action='reply', target_url='https://x.com/other/status/3333333'),
                dict(action='like', target_url=PARENT)]
    write_rows(log, *old_rows)
    tool = [sys.executable, str(ROOT / 'rstack/tools/x-log')]
    append = subprocess.run(tool + [json.dumps(dict(action='reply', target_url=OUR_REPLY, in_reply_to=PARENT))],
                            capture_output=True, text=True, timeout=5)
    assert append.returncode == 0, append.stderr
    assert read_rows(log)[-1]['source'] == 'x-hot-watch'
    repair = subprocess.run(tool + ['--repair'], capture_output=True, text=True, timeout=5)
    assert repair.returncode == 0 and 'repaired 1 row' in repair.stdout
    rows = read_rows(log)
    assert rows[0]['source'] == 'x-hot-watch' and rows[1:6] == old_rows[1:]
    again = subprocess.run(tool + ['--repair'], capture_output=True, text=True, timeout=5)
    assert again.returncode == 0 and 'repaired 0 row' in again.stdout
