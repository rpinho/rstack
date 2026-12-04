"""Pipe every deployed gate, always with a local fake xurl. No X API calls."""
import concurrent.futures
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import outreach
import rh
import x_gate
import x_route
from test_outreach import cli

@pytest.fixture(autouse=True)
def _legacy_one_post_quota(monkeypatch):
    """No gap and no daily cap in most tests (both are tested explicitly; 11-28 cap is 1 a day by default)."""
    monkeypatch.setenv('RH_X_MIN_GAP_MINUTES', '0')
    monkeypatch.setenv('RH_X_ORIGINALS_PER_DAY', '0')


@pytest.fixture(autouse=True)
def _before_the_reply_rules(monkeypatch):
    """These tests predate reply spacing and per-round reply approval (11-08) and post replies
    back to back under the standing approval; test_x_growth.py tests those rules' defaults."""
    defaults = outreach.x_defaults
    monkeypatch.setattr(outreach, 'x_defaults', lambda: dict(
        defaults(), x_reply_gap_minutes=0, x_reply_human_approval=False))


HARNESS = Path(rh.__file__).resolve().parent
# The PreToolUse hook that calls x_gate.hook_decision is installed outside this repository
# (it brings its own shell tokenizer). Point RH_X_HOOK at it to pipe the hook tests; unset, they skip.
HOOK = os.environ.get('RH_X_HOOK', '')
TEXT = 'Which landmark would you measure?\n'


@pytest.fixture
def local(tmp_path, monkeypatch):
    root = tmp_path / 'harness'
    (root / 'lanes/test').mkdir(parents=True)
    replied = tmp_path / 'replied.json'
    replied.write_text('[]')
    monkeypatch.setattr(outreach, 'REPLIED', replied)
    monkeypatch.setenv('RH_X_REPLIED', str(replied))
    monkeypatch.setenv('RH_OUTREACH_ROOT', str(root))
    monkeypatch.setenv('RH_X_GATE_LOG', str(tmp_path / 'x-gate.jsonl'))
    monkeypatch.setenv('RSTACK_STATE_DIR', str(tmp_path / 'state'))
    monkeypatch.setenv('X_ENGAGE_LOG', str(tmp_path / 'log.jsonl'))
    monkeypatch.delenv('RH_X_GROK_POST', raising=False)
    monkeypatch.delenv('X_ROUTE_NO_GROK', raising=False)
    monkeypatch.delenv('RH_X_GATE', raising=False)
    binpath = tmp_path / 'bin'
    binpath.mkdir()
    fake = binpath / 'xurl'
    # The only xurl that can execute in this test is this local stand-in.
    fake.write_text('#!' + sys.executable + '\n' + '''import json, os, sys
from pathlib import Path
Path(os.environ['XURL_TEST_RECORD']).write_text(json.dumps(sys.argv[1:]))
print(json.dumps({'data': {'id': '987654321'}}))
sys.exit(int(os.environ.get('XURL_TEST_EXIT', '0')))
''')
    fake.chmod(0o700)
    # xr is a thin launcher around x_gate.wrapper; this one runs the code under test.
    xr = binpath / 'xr'
    xr.write_text('#!' + sys.executable + '\nimport sys\nsys.path.insert(0, ' + repr(str(HARNESS)) +
                  ')\nfrom x_gate import wrapper\nsys.exit(wrapper(sys.argv[1:]))\n')
    xr.chmod(0o700)
    monkeypatch.setenv('RH_X_ACCOUNT', 'test_account')
    monkeypatch.setenv('XURL_TEST_RECORD', str(tmp_path / 'called.json'))
    monkeypatch.setenv('PATH', str(binpath) + os.pathsep + os.environ['PATH'])
    assert shutil.which('xurl') == str(fake)
    return root


def approve(root, channel='x_reply', text=TEXT, **metadata):
    draft = root / 'body.txt'
    draft.write_text(text)
    args = ['draft', 'test', '--to', '@anna', '--channel', channel, '--purpose', 'Ask about staging', '--file', draft]
    if channel == 'x_reply':
        args += ['--in-reply-to', 'https://x.com/anna/status/12345']
    for key, val in metadata.items():
        args += ['--' + key.replace('_', '-'), str(val)]
    result = cli(root, *args)
    assert result[0] == 0, result
    ident = result[1].strip()
    result = cli(root, 'lint', 'test', ident)
    assert result[0] == 0, result
    result = cli(root, 'approve', 'test', ident, '--quote', outreach.STANDING_APPROVAL)
    assert result[0] == 0, result
    return outreach.current(root / 'lanes/test', rh)[ident]


def update(root, row, **extra):
    row = dict(row, **extra)
    rh.append(root / 'lanes/test/OUTREACH.jsonl', row)
    return row


def payload(text=TEXT, reply='12345'):
    value = {'text': text}
    if reply:
        value['reply'] = {'in_reply_to_tweet_id': reply}
    return value


def event(path, value=None, summary=None):
    if path == 'bash':
        words = ['xurl', '-X', 'POST', '/2/tweets', '-d', json.dumps(value or payload())]
        return dict(tool_name='Bash', tool_input=dict(command=shlex.join(words)))
    item = dict(action='left_click', action_summary=summary or 'Click Reply to post the reply on X')
    # A browser reply comes after a failed first route (x_route.browser_allowed); start past that.
    ledger = Path(os.environ['RSTACK_STATE_DIR']) / 'x-route.jsonl'
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open('a') as stream:
        stream.write(json.dumps(dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
                                     kind='reply', target='12345', route='grok', ok=False, detail='test')) + '\n')
    if path == 'batch':
        return dict(tool_name='mcp__claude-in-chrome__browser_batch', tool_input={'actions': [{'name': 'mcp__claude-in-chrome__computer', 'input': item}]})
    return dict(tool_name='mcp__claude-in-chrome__computer', tool_input=item)


def hook_pipe(root, ev, mode='enforce'):
    if not HOOK or not Path(HOOK).is_file():
        pytest.skip('RH_X_HOOK not set to an installed hook')
    env = dict(os.environ)
    if mode is None:
        env.pop('RH_X_GATE', None)
    else:
        env['RH_X_GATE'] = mode
    # Pre-import this repository's x_gate so the hook's own `import x_gate` reuses it.
    shim = ('import sys, runpy; sys.path.insert(0, ' + repr(str(HARNESS)) + '); import x_gate; '
            'sys.argv = [' + repr(HOOK) + ']; runpy.run_path(' + repr(HOOK) + ", run_name='__main__')")
    run = subprocess.run([sys.executable, '-c', shim], input=json.dumps(ev), capture_output=True, text=True, env=env, timeout=10)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout) if run.stdout else None


def xr_pipe(root, value, mode='enforce', args=None):
    env = dict(os.environ)
    if mode is None:
        env.pop('RH_X_GATE', None)
    else:
        env['RH_X_GATE'] = mode
    expected = Path(env['XURL_TEST_RECORD']).parent / 'bin/xurl'
    assert Path(shutil.which('xurl', path=env['PATH'])) == expected
    # JSON tweet is piped into xr -d - as it would be from a local file. Deny network where the OS allows it.
    sandbox = ['/usr/bin/sandbox-exec', '-p', '(version 1)(allow default)(deny network*)'] if Path('/usr/bin/sandbox-exec').exists() else []
    return subprocess.run(sandbox + [str(expected.parent / 'xr'), *(args or ['-X', 'POST', '/2/tweets', '-d', '-'])],
                          input=json.dumps(value), capture_output=True, text=True, env=env, timeout=10)


def logs():
    p = Path(os.environ['RH_X_GATE_LOG'])
    return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []


@pytest.mark.parametrize('value, refused', [(None, True), ('', True), ('enforce', True), ('nonsense', True),
                                             ('warn', False)])
def test_the_gate_is_enforced_unless_warn_is_explicit(local, value, refused):
    """11-09: with RH_X_GATE unset, xr warned and posted a link self-reply that had no approved row."""
    run = xr_pipe(local, payload('Unapproved words.'), value)
    assert Path(os.environ['XURL_TEST_RECORD']).exists() == (not refused)
    assert run.returncode == (2 if refused else 0) and ('REFUSED' if refused else 'WARNING') in run.stderr


@pytest.mark.parametrize('mode', ['warn', 'enforce'])
def test_xr_pipe_requires_exact_approved_text(local, mode):
    run = xr_pipe(local, payload('Unapproved words.'), mode)
    called = Path(os.environ['XURL_TEST_RECORD']).exists()
    assert called == (mode == 'warn')
    assert run.returncode == (0 if mode == 'warn' else 2)
    assert 'rh outreach draft' in run.stderr and 'rh outreach lint' in run.stderr and 'rh outreach approve' in run.stderr
    assert len(logs()) == 1 and logs()[0]['path'] == 'xr' and logs()[0]['would_block']
    assert 'Unapproved words' not in Path(os.environ['RH_X_GATE_LOG']).read_text()


@pytest.mark.parametrize('mode', ['warn', 'enforce'])
def test_xr_pipe_approved_pass_preserves_account_and_records_sent(local, mode):
    row = approve(local)
    run = xr_pipe(local, payload(), mode)
    assert run.returncode == 0, run.stderr
    words = json.loads(Path(os.environ['XURL_TEST_RECORD']).read_text())
    assert words[:2] == ['-u', 'test_account']
    latest = outreach.current(local / 'lanes/test', rh)[row['id']]
    assert latest['status'] == 'sent' and latest['sent']['message_id'] == '987654321'
    assert logs() == []


def test_xr_default_enforces(local):
    run = xr_pipe(local, payload('No approval.'), None)
    assert run.returncode == 2 and 'REFUSED' in run.stderr and logs()[0]['mode'] == 'enforce'


@pytest.mark.parametrize('path', ['bash', 'browser', 'batch'])
@pytest.mark.parametrize('mode', ['warn', 'enforce'])
def test_hook_paths_pipe_unapproved(local, path, mode):
    result = hook_pipe(local, event(path), mode)
    if mode == 'warn':
        assert 'WARNING' in result['systemMessage'] and 'permissionDecision' not in json.dumps(result)
    else:
        assert result['hookSpecificOutput']['permissionDecision'] == 'deny'
    assert logs()[0]['path'] == ('bash-xurl' if path == 'bash' else 'browser')
    assert not Path(os.environ['XURL_TEST_RECORD']).exists()


@pytest.mark.parametrize('path', ['bash', 'browser', 'batch'])
@pytest.mark.parametrize('mode', ['warn', 'enforce'])
def test_hook_paths_pipe_approved(local, path, mode):
    row = approve(local)
    assert hook_pipe(local, event(path), mode) is None
    latest = outreach.current(local / 'lanes/test', rh)[row['id']]
    assert latest['gate_attempt']['path'] == ('bash-xurl' if path == 'bash' else 'browser')
    assert logs() == [] and not Path(os.environ['XURL_TEST_RECORD']).exists()


def test_hook_default_warn(local):
    assert 'WARNING' in hook_pipe(local, event('bash'), None)['systemMessage']
    assert logs()[0]['mode'] == 'warn'


@pytest.mark.parametrize('status', ['drafted', 'linted', 'sent', 'dropped', 'closed'])
def test_nonapproved_latest_status_refused(local, status):
    row = approve(local)
    update(local, row, status=status)
    assert hook_pipe(local, event('bash'))['hookSpecificOutput']['permissionDecision'] == 'deny'


@pytest.mark.parametrize('change', ['text', 'disk', 'hash', 'lint', 'channel', 'target'])
def test_exact_payload_and_approval_binding(local, change):
    row = approve(local)
    value = payload()
    if change == 'text':
        value['text'] = TEXT.strip() + ' Or two?'
    elif change == 'disk':
        Path(row['draft_path']).write_text('Changed disk bytes.')
    elif change == 'hash':
        update(local, row, approval=dict(row['approval'], sha256='f' * 64))
    elif change == 'lint':
        update(local, row, lint=dict(ok=False, sha256=row['lint']['sha256']))
    elif change == 'channel':
        update(local, row, channel='email')
    elif change == 'target':
        value['reply']['in_reply_to_tweet_id'] = '124'
    assert hook_pipe(local, event('bash', value))['hookSpecificOutput']['permissionDecision'] == 'deny'


@pytest.mark.parametrize('minutes,allowed', [(19, True), (21, False), (-1, False)])
def test_browser_20_minute_freshness(local, minutes, allowed):
    row = approve(local)
    stamp = (dt.datetime.now(outreach.UTC) - dt.timedelta(minutes=minutes)).isoformat()
    update(local, row, approval=dict(row['approval'], utc=stamp))
    result = hook_pipe(local, event('browser'))
    assert (result is None) == allowed


def test_freshness_exact_20_minute_boundary(local):
    row = approve(local)
    clock = dt.datetime.now(outreach.UTC)
    update(local, row, approval=dict(row['approval'], utc=(clock - dt.timedelta(minutes=20)).isoformat()))
    assert list(x_gate.candidates(local, browser=True, clock=clock))
    assert not list(x_gate.candidates(local, browser=True, clock=clock + dt.timedelta(microseconds=1)))


def test_browser_original_approval_does_not_authorize_reply(local):
    approve(local, channel='x_post', text='The table now has a certificate.')
    assert hook_pipe(local, event('browser'))['hookSpecificOutput']['permissionDecision'] == 'deny'


def test_api_original_and_self_reply_are_bound_to_payload_kind(local):
    row = approve(local, channel='x_post', text='The table now has a certificate.')
    assert hook_pipe(local, event('bash', payload('The table now has a certificate.', '12345')))['hookSpecificOutput']['permissionDecision'] == 'deny'
    assert hook_pipe(local, event('bash', payload('The table now has a certificate.', None))) is None


def test_link_self_reply_gate(local):
    text = 'The certificate is at https://github.com/example/results.'
    approve(local, channel='x_post', text=text, self_reply_to='111')
    assert hook_pipe(local, event('bash', payload(text, '111'))) is None


def test_a_post_without_the_drafts_trailing_newline_still_matches(local):
    """11-27 math/7a76024bfff54db9: the draft file ends with a newline, the xurl POST does not; it was refused."""
    text = 'Here it is. https://github.com/example/results/tree/abc\n'
    approve(local, channel='x_post', text=text, self_reply_to='111')
    assert hook_pipe(local, event('bash', payload(text.rstrip('\n'), '111'))) is None


def test_replied_registry_rechecked_after_approval(local):
    approve(local)
    Path(os.environ['RH_X_REPLIED']).write_text('["12345"]')
    assert hook_pipe(local, event('bash'))['hookSpecificOutput']['permissionDecision'] == 'deny'


def test_no_daily_limit_at_posting_gate_when_the_cap_is_off(local):
    """RH_X_ORIGINALS_PER_DAY=0 (this file's default) turns the 11-28 daily cap off; then a 4th original passes."""
    approve(local, channel='x_post', text='A checked certificate is ready.')
    other = local / 'lanes/other'
    other.mkdir()
    for n in range(3):
        stamp = (dt.datetime.now(outreach.UTC) - dt.timedelta(minutes=30 + 20 * n)).isoformat()
        rh.append(other / 'OUTREACH.jsonl', dict(id='past{}'.format(n), lane='other', channel='x_post',
                                                 text='A previous original {}.'.format(n), status='sent', sent={'utc': stamp}))
    assert hook_pipe(local, event('bash', payload('A checked certificate is ready.', None))) is None


@pytest.mark.parametrize('gap, refused', [('', False), ('120', True), ('30', False), ('0', False)])
def test_posting_gate_honours_the_gap_override(local, monkeypatch, gap, refused):
    """11-17: the xr gate must apply RH_X_MIN_GAP_MINUTES the way lint and approve do (default 5 min since 11-27)."""
    approve(local, channel='x_post', text='A checked certificate is ready.')
    other = local / 'lanes/other'
    other.mkdir()
    hour_ago = (dt.datetime.now(outreach.UTC) - dt.timedelta(minutes=60)).isoformat()
    rh.append(other / 'OUTREACH.jsonl', dict(id='past', lane='other', channel='x_post', text='A previous original.',
                                             status='sent', sent={'utc': hour_ago}))
    monkeypatch.setenv('RH_X_MIN_GAP_MINUTES', gap)
    run = xr_pipe(local, payload('A checked certificate is ready.', None))
    assert Path(os.environ['XURL_TEST_RECORD']).exists() == (not refused), run.stderr
    if refused:
        assert 'within 120 min of another original: other/past' in run.stderr


def test_one_approval_cannot_be_reused(local):
    approve(local)
    assert hook_pipe(local, event('browser')) is None
    assert hook_pipe(local, event('browser'))['hookSpecificOutput']['permissionDecision'] == 'deny'


def test_concurrent_commands_cannot_borrow_one_approval(local):
    approve(local)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(hook_pipe, local, event('browser')) for _ in range(2)]
        results = [j.result(timeout=10) for j in jobs]
    assert sum(r is None for r in results) == 1
    assert len(logs()) == 1


@pytest.mark.parametrize('args', [
    ['-XPOST', '/2/tweets', '-d', '-'],
    ['--request=POST', 'https://api.x.com/2/tweets', '--data', '-'],
    ['--request', 'POST', 'https://api.twitter.com/2/tweets', '--data=-'],
])
def test_xr_method_and_endpoint_forms(local, args):
    assert xr_pipe(local, payload('No approval.'), args=args).returncode == 2


def test_literal_data_file_bash_gate(local):
    approve(local)
    file = local / 'payload.json'
    file.write_text(json.dumps(payload()))
    ev = dict(tool_name='Bash', cwd=str(local), tool_input=dict(command="xurl -X POST /2/tweets --data @payload.json"))
    assert hook_pipe(local, ev) is None


def test_xr_data_file_gate(local):
    approve(local)
    file = local / 'payload.json'
    file.write_text(json.dumps(payload()))
    assert xr_pipe(local, payload(), args=['-X', 'POST', '/2/tweets', '-d', '@' + str(file)]).returncode == 0


@pytest.mark.parametrize('command', [
    'xurl -X POST /2/tweets -d "$TWEET"',
    'cat body.json | xurl -X POST /2/tweets -d -',
    'xurl -X POST /2/tweets -d invalid',
    'xurl -X POST /2/tweets',
    'xurl -X POST /2/tweets -d \'{"text":"One"}\' --data \'{"text":"Two"}\'',
])
def test_opaque_and_ambiguous_payloads_fail_enforce(local, command):
    ev = dict(tool_name='Bash', tool_input={'command': command})
    assert hook_pipe(local, ev)['hookSpecificOutput']['permissionDecision'] == 'deny'
    assert logs()


@pytest.mark.parametrize('command', [
    'xurl -X POST /2/users/1/likes -d \'{"tweet_id":"12345"}\'',
    'xurl -X POST /2/users/1/following -d \'{"target_user_id":"12345"}\'',
    'xurl -X POST /2/dm_conversations/with/1/messages -d \'{"text":"hi"}\'',
    'xurl -X GET /2/tweets/12345',
    'echo \'xurl -X POST /2/tweets -d invalid\'',
    "cat <<'EOF'\nxurl -X POST /2/tweets -d invalid\nEOF\n",
])
def test_bash_nonposting_paths_unchanged(local, command):
    assert hook_pipe(local, dict(tool_name='Bash', tool_input={'command': command})) is None
    assert logs() == []


@pytest.mark.parametrize('summary', ['Like the post on X', 'Follow the author on X', 'Send a DM on X', 'Open the reply composer on X', 'Post the reply in Gmail'])
def test_browser_nonposting_paths_unchanged(local, summary):
    assert hook_pipe(local, event('browser', summary=summary)) is None
    assert logs() == []


@pytest.mark.parametrize('summary', ['Post a reply on Twitter', 'Click Reply to submit on x.com', 'Send the reply on X', 'Posting a reply on X'])
def test_browser_reply_wording(local, summary):
    assert hook_pipe(local, event('browser', summary=summary))['hookSpecificOutput']['permissionDecision'] == 'deny'


@pytest.mark.parametrize('kind,path,body', [
    ('like', '/2/users/1/likes', {'tweet_id': '12345'}),
    ('follow', '/2/users/1/following', {'target_user_id': '42'}),
    ('dm', '/2/dm_conversations/with/42/messages', {'text': 'fixture'}),
])
def test_xr_engagement_sends_require_local_evidence(local, monkeypatch, kind, path, body):
    engage = local / 'engage'
    engage.mkdir()
    monkeypatch.setenv('X_ENGAGE_DIR', str(engage))
    monkeypatch.setenv('X_ENGAGE_LOG', str(engage / 'log.jsonl'))
    monkeypatch.setenv('X_HOT_STATE', str(engage / 'hot'))
    monkeypatch.setenv('X_ROUTE_LEDGER', str(engage / 'routes.jsonl'))
    monkeypatch.setenv('RH_X_GATE', 'warn')  # tweet reach mode cannot override an engagement hard line
    words = ['-X', 'POST', path, '-d', json.dumps(body)]
    assert x_gate.wrapper(words) == 2
    assert not Path(os.environ['XURL_TEST_RECORD']).exists()
    row, = (json.loads(line) for line in (engage / 'log.jsonl').read_text().splitlines())
    assert row['action'] == kind + '_refused'
    (engage / 'mentions.jsonl').write_text(json.dumps({'id': '12345', 'from': 'someone', 'author_id': '42'}) + '\n')
    assert x_gate.wrapper(words) == 0
    assert Path(os.environ['XURL_TEST_RECORD']).exists()
    assert logs() == []


@pytest.mark.parametrize('words', [['-X', 'DELETE', '/2/tweets/12345'], ['-X', 'POST', '/2/users/1/blocking'], ['-X', 'POST', '/2/users/1/bookmarks']])
def test_existing_xr_forbidden_operations_still_blocked(local, words):
    assert xr_pipe(local, {}, args=words).returncode == 2
    assert not Path(os.environ['XURL_TEST_RECORD']).exists()


def test_invalid_mode_enforces(local):
    assert xr_pipe(local, payload(), mode='typo').returncode == 2


def test_malformed_ledger_logged_and_blocked(local):
    (local / 'lanes/test/OUTREACH.jsonl').write_text('not json\n')
    assert hook_pipe(local, event('bash'))['hookSpecificOutput']['permissionDecision'] == 'deny'
    assert logs()


def test_failed_transport_keeps_attempt_for_conservative_duplicate_protection(local, monkeypatch):
    row = approve(local)
    monkeypatch.setenv('XURL_TEST_EXIT', '7')
    assert xr_pipe(local, payload()).returncode == 7
    latest = outreach.current(local / 'lanes/test', rh)[row['id']]
    assert latest['status'] == 'approved' and latest['gate_attempt']
    assert xr_pipe(local, payload()).returncode == 2


@pytest.mark.parametrize('wrap', [
    lambda command: 'bash -c ' + shlex.quote(command),
    lambda command: '/bin/zsh -lc ' + shlex.quote(command),
    lambda command: '/usr/bin/env -i ' + command,
    lambda command: 'command ' + command,
    lambda command: 'sudo -u someone ' + command,
])
@pytest.mark.parametrize('mode', ['warn', 'enforce'])
def test_literal_shell_wrappers_cannot_bypass_hook(local, wrap, mode):
    ev = event('bash')
    ev['tool_input']['command'] = wrap(ev['tool_input']['command'])
    result = hook_pipe(local, ev, mode)
    if mode == 'warn':
        assert 'WARNING' in result['systemMessage']
    else:
        assert result['hookSpecificOutput']['permissionDecision'] == 'deny'
    assert logs() and not Path(os.environ['XURL_TEST_RECORD']).exists()


def test_xr_forwards_the_checked_json_snapshot(local):
    approve(local)
    file = local / 'payload.json'
    file.write_text(json.dumps(payload()))
    assert xr_pipe(local, payload(), args=['-X', 'POST', '/2/tweets', '-d', '@' + str(file)]).returncode == 0
    words = json.loads(Path(os.environ['XURL_TEST_RECORD']).read_text())
    assert '@' + str(file) not in words
    assert json.loads(words[words.index('--data') + 1]) == payload()


def test_browser_receipt_can_be_recorded_after_registry_update(local):
    row = approve(local)
    assert hook_pipe(local, event('browser')) is None
    replied = Path(os.environ['RH_X_REPLIED'])
    replied.write_text('["12345"]')
    before = replied.read_bytes()
    result = cli(local, 'sent', 'test', row['id'], '--message-id', '456', '--via', 'browser')
    assert result[0] == 0, result
    assert outreach.current(local / 'lanes/test', rh)[row['id']]['status'] == 'sent'
    assert replied.read_bytes() == before


def test_xr_refuses_to_post_without_a_configured_account(local, monkeypatch):
    approve(local)
    monkeypatch.delenv('RH_X_ACCOUNT')
    run = xr_pipe(local, payload())
    assert run.returncode == 2 and 'RH_X_ACCOUNT' in run.stderr
    assert not Path(os.environ['XURL_TEST_RECORD']).exists()


def x_log(rows):
    path = Path(os.environ['RH_X_REPLIED']).parent / 'log.jsonl'
    path.write_text(''.join(json.dumps(r) + '\n' for r in rows))


NOW = dt.datetime.now(dt.timezone.utc).isoformat()
LIKE = dict(utc=NOW, action='like', target_url='https://x.com/i/status/12345')
ANSWER = dict(utc=NOW, action='answer_recorded', target_url='https://x.com/i/status/12345')


def lint_reply(root):
    draft = root / 'body.txt'
    draft.write_text(TEXT)
    result = cli(root, 'draft', 'test', '--to', '@anna', '--channel', 'x_reply', '--purpose', 'Thank them',
                 '--file', draft, '--in-reply-to', 'https://x.com/anna/status/12345')
    assert result[0] == 0, result
    return cli(root, 'lint', 'test', result[1].strip())


def test_a_liked_answer_in_replied_json_does_not_block_the_thanks(local):
    """general, 11-09: the drafting round added a post to replied.json when it liked an answer, so the
    thanks it drafted under the same post was refused as already replied and could never post."""
    Path(os.environ['RH_X_REPLIED']).write_text('["12345"]')
    x_log([LIKE, ANSWER, dict(utc=NOW, action='draft_reply', target_url='https://x.com/i/status/12345')])
    assert outreach.only_liked('12345')
    result = lint_reply(local)
    assert result[0] == 0, result
    assert 'shows only a like' in ''.join(map(str, result))


@pytest.mark.parametrize('rows', [
    [],                                                                       # no evidence: replied.json stands
    [LIKE, dict(action='reply', target_url='https://x.com/rpinho_sci/status/9', in_reply_to='https://x.com/a/status/12345')],
    [LIKE, dict(action='reply_failed_403', target_url='https://x.com/a/status/12345')],   # unknown: binding
    [dict(utc=NOW, action='conversation_read', target_url='https://x.com/i/status/12345')],  # no like or answer
    # Before 11-07 a reply could be logged with only our URL, so an old like proves nothing.
    [dict(LIKE, utc='2026-10-22T13:56:25Z')],
    [dict(LIKE, utc='not a time')],
])
def test_replied_json_still_binds_without_proof_of_a_like_only(local, rows):
    Path(os.environ['RH_X_REPLIED']).write_text('["12345"]')
    x_log(rows)
    assert not outreach.only_liked('12345')
    result = lint_reply(local)
    assert result[0] != 0 and 'already replied to this post' in ''.join(map(str, result)), result



def grok_stub(tmp_path, monkeypatch, rc, output='Verified: https://x.com/test_account/status/555'):
    stub = tmp_path / 'grok-post'
    stub.write_text('#!' + sys.executable + '\nimport json, os, sys\nfrom pathlib import Path\n'
                    'Path(os.environ["GROK_TEST_RECORD"]).write_text(json.dumps(sys.argv[1:]))\n'
                    'print(' + repr(output) + ')\nsys.exit(' + str(rc) + ')\n')
    stub.chmod(0o700)
    monkeypatch.setenv('RH_X_GROK_POST', str(stub))
    monkeypatch.setenv('GROK_TEST_RECORD', str(tmp_path / 'grok.json'))
    return tmp_path / 'grok.json'


def route_rows(tmp_path):
    p = tmp_path / 'state/x-route.jsonl'
    return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []


def test_xr_sends_a_text_reply_through_grok_first(local, tmp_path, monkeypatch):
    """11-19 route order: Grok before the API; the API is not called when Grok posted and verified."""
    row = approve(local)
    record = grok_stub(tmp_path, monkeypatch, 0)
    run = xr_pipe(local, payload(), 'enforce')
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout)['data']['id'] == '555'
    argv = json.loads(record.read_text())
    assert argv[:2] == ['--rh', 'test/' + row['id']] and argv[-2:] == ['--reply-to', 'https://x.com/i/status/12345']
    assert not Path(os.environ['XURL_TEST_RECORD']).exists()
    assert [(r['route'], r['ok']) for r in route_rows(tmp_path)] == [('grok', True)]


def test_xr_holds_a_recent_reply_without_claiming_approval(local, tmp_path, monkeypatch):
    row = approve(local)
    grok = grok_stub(tmp_path, monkeypatch, 0)
    x_route.log('reply', '54321', 'grok', True)
    run = xr_pipe(local, payload(), 'enforce')
    assert run.returncode == 11 and 'three minutes between X replies' in run.stderr
    assert not grok.exists() and not Path(os.environ['XURL_TEST_RECORD']).exists()
    after = outreach.current(local / 'lanes/test', rh)[row['id']]
    assert after['status'] == 'approved' and not after.get('gate_attempt')


def test_xr_falls_back_to_the_api_only_when_grok_sent_nothing(local, tmp_path, monkeypatch):
    approve(local)
    grok_stub(tmp_path, monkeypatch, 3, 'grok-post: timeout')
    run = xr_pipe(local, payload(), 'enforce')
    assert run.returncode == 0, run.stderr
    assert Path(os.environ['XURL_TEST_RECORD']).exists()
    assert [(r['route'], r['ok']) for r in route_rows(tmp_path)] == [('grok', False), ('api', True)]


def test_xr_never_retries_an_uncertain_grok_post(local, tmp_path, monkeypatch):
    approve(local)
    grok_stub(tmp_path, monkeypatch, 5, 'grok-post: verification failed')
    run = xr_pipe(local, payload(), 'enforce')
    assert run.returncode == 5
    assert not Path(os.environ['XURL_TEST_RECORD']).exists()
    assert route_rows(tmp_path)[-1]['uncertain'] is True


def test_xr_accepts_a_post_grok_post_recovered_on_the_timeline(local, tmp_path, monkeypatch):
    # 11-26 14:46: grok-post found the post on the timeline and exited 0, but xr logged it uncertain.
    approve(local)
    grok_stub(tmp_path, monkeypatch, 0, 'Verified on timeline after: timeout\n'
              'Verified: https://x.com/test_account/status/555')
    run = xr_pipe(local, payload(), 'enforce')
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout)['data']['id'] == '555'
    assert not Path(os.environ['XURL_TEST_RECORD']).exists()
    assert [(r['route'], r['ok']) for r in route_rows(tmp_path)] == [('grok', True)]


def test_xr_keeps_media_posts_on_the_api(local, tmp_path, monkeypatch):
    record = grok_stub(tmp_path, monkeypatch, 0)
    value = dict(payload(), media={'media_ids': ['1']})
    xr_pipe(local, value, 'enforce')
    assert not record.exists()


def test_browser_claim_waits_for_the_first_route(local, tmp_path):
    # 11-26: a click the route gate refused used up the approval, then grok-post refused the row.
    row = approve(local)
    _, message = x_gate.check(local, 'browser', browser=True)
    assert message and 'run x-route reply first' in message
    assert not outreach.current(local / 'lanes/test', rh)[row['id']].get('gate_attempt')


def test_a_stale_bash_claim_with_no_post_in_the_xurl_ledger_is_released(local, monkeypatch, tmp_path):
    """11-27 math/7a76024bfff54db9: claimed at 13:45:56, the command failed before xurl ran, no POST was logged,
    and the approval stayed used up. After 10 minutes with no allowed tweet POST the claim no longer blocks."""
    text = 'Here it is. https://github.com/example/results/tree/abc'
    row = approve(local, channel='x_post', text=text, self_reply_to='111')
    ledger = tmp_path / 'xurl-ledger.jsonl'
    ledger.write_text('')
    monkeypatch.setenv('RH_XURL_LEDGER', str(ledger))
    claimed = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=11)).isoformat()
    update(local, row, gate_attempt={'utc': claimed, 'path': 'bash-xurl'})
    assert hook_pipe(local, event('bash', payload(text, '111'))) is None          # nothing reached X: reusable
    row = approve(local, channel='x_post', text=text + ' Again.', self_reply_to='112')
    update(local, row, gate_attempt={'utc': claimed, 'path': 'bash-xurl'})
    ledger.write_text(json.dumps({'utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'decision': 'ALLOW',
                                  'method': 'POST', 'path': '/2/tweets'}) + '\n')
    assert hook_pipe(local, event('bash', payload(text + ' Again.', '112')))['hookSpecificOutput']['permissionDecision'] == 'deny'


def test_second_original_in_one_et_day_is_refused_at_the_posting_gate(local, monkeypatch):
    """11-28 Ricardo, "replies first": 1 original per ET day again, enforced where xr posts too."""
    monkeypatch.delenv('RH_X_ORIGINALS_PER_DAY')
    approve(local, channel='x_post', text='A checked certificate is ready.')
    other = local / 'lanes/other'
    other.mkdir()
    stamp = (dt.datetime.now(outreach.UTC) - dt.timedelta(minutes=1)).isoformat()
    rh.append(other / 'OUTREACH.jsonl', dict(id='past', lane='other', channel='x_post', text='A previous original.',
                                             status='sent', sent={'utc': stamp}))
    result = hook_pipe(local, event('bash', payload('A checked certificate is ready.', None)))
    assert result['hookSpecificOutput']['permissionDecision'] == 'deny' and 'already posted today' in str(result)


def test_the_daily_budget_waits_before_xurl_and_leaves_the_approval_unused(local, monkeypatch):
    """11-29: at the budget xr prints WAIT and exits 11 before grok-post or the API; no gate_attempt, the same
    approved row posts once the window has room."""
    monkeypatch.setenv('RH_X_DAILY_WRITES', '2')
    stamp = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=4)).isoformat()
    ledger = x_route.ledger_path()
    ledger.parent.mkdir(parents=True, exist_ok=True)
    for target in ('11111', '22222'):
        rh.append(ledger, dict(utc=stamp, kind='reply', target=target, route='grok', ok=True))
    row = approve(local)
    run = xr_pipe(local, payload())
    assert run.returncode == 11 and 'WAIT until' in run.stderr and '2/2' in run.stderr
    assert not Path(os.environ['XURL_TEST_RECORD']).exists()
    assert 'gate_attempt' not in outreach.current(local / 'lanes/test', rh)[row['id']]
    monkeypatch.setenv('RH_X_DAILY_WRITES', '3')
    run = xr_pipe(local, payload())
    assert run.returncode == 0, run.stderr
    assert outreach.current(local / 'lanes/test', rh)[row['id']]['status'] == 'sent'
