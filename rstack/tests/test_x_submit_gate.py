"""x-submit-gate and x-route: Grok, then the API, then the browser, and every attempt logged."""
import datetime as dt
import fcntl
import json
from pathlib import Path
import subprocess
import sys
import time

import pytest

TOOLS = Path(__file__).resolve().parents[1] / 'tools'
GATE, ROUTE = TOOLS / 'x-submit-gate', TOOLS / 'x-route'
C = 'mcp__claude-in-chrome__'
GOOD_DEVICE, PRIVATE_DEVICE = 'device-project', 'device-private'


@pytest.fixture
def env(tmp_path):
    state = tmp_path / 'state'
    engage = tmp_path / 'engage'
    engage.mkdir()
    (engage / 'mentions.jsonl').write_text(''.join(json.dumps(row) + '\n' for row in (
        {'id': '1234567', 'from': 'someone'}, {'id': '7654321', 'from': 'other'},
    )))
    cfg = tmp_path / 'gate.json'
    cfg.write_text(json.dumps(dict(deny_devices=[PRIVATE_DEVICE], handle='example_sci')))
    return dict(RSTACK_STATE_DIR=str(state), X_ENGAGE_DIR=str(engage), X_HOT_STATE=str(tmp_path / 'hot'),
                X_SUBMIT_GATE_CONFIG=str(cfg), PATH='/usr/bin:/bin',
                RH_ENV_FILE=str(tmp_path / 'test-harness.env'),
                X_ROUTE_CONFIG=str(tmp_path / 'route.json'))


def probe(env, session='s1', tab=7, device=GOOD_DEVICE, handle='example_sci', age=0):
    path = Path(env['RSTACK_STATE_DIR']) / 'x-handle-guard' / (session + '.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(device=device, tabs={str(tab): dict(handle=handle, device=device,
                                                                      utc=time.time() - age)},
                                    urls={str(tab): 'https://x.com/home', '7': 'https://x.com/home', '8': 'https://x.com/home',
                                          '1': 'https://mail.google.com/mail/u/0/'})))


def ledger(env, *rows):
    path = Path(env['RSTACK_STATE_DIR']) / 'x-route.jsonl'
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a') as f:
        for row in rows:
            f.write(json.dumps(row) + '\n')


def ago(minutes):
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=minutes)).isoformat(timespec='seconds')


def gate(env, summary, action='left_click', tool='computer', session='s1', tab=7):
    event = dict(hook_event_name='PreToolUse', session_id=session, tool_name=C + tool,
                 tool_input=dict(action=action, tabId=tab, coordinate=[1, 2], action_summary=summary))
    out = subprocess.run([sys.executable, str(GATE)], input=json.dumps(event), capture_output=True,
                         text=True, env=env, timeout=10)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)['hookSpecificOutput']['permissionDecisionReason'] if out.stdout.strip() else None


REPLY = 'Posts the reply on X to @someone (https://x.com/someone/status/1234567)'


def test_browser_reply_is_denied_while_the_grok_route_works(env):
    probe(env)
    ledger(env, dict(utc=ago(2), kind='reply', target='7654321', route='grok', ok=True))
    reason = gate(env, REPLY)
    assert reason and 'run x-route reply first' in reason


def test_browser_reply_allowed_after_a_logged_grok_failure_for_that_post(env):
    probe(env)
    ledger(env, dict(utc=ago(3), kind='reply', target='1234567', route='grok', ok=False, detail='exit 3'))
    assert gate(env, REPLY) is None


def test_failure_older_than_fifteen_minutes_or_uncertain_or_done_refuses(env):
    probe(env)
    ledger(env, dict(utc=ago(20), kind='reply', target='1234567', route='grok', ok=False))
    assert 'run x-route reply first' in gate(env, REPLY)
    ledger(env, dict(utc=ago(1), kind='reply', target='1234567', route='grok', ok=False, uncertain=True))
    assert 'never retry' in gate(env, REPLY)
    ledger(env, dict(utc=ago(0), kind='reply', target='1234567', route='grok', ok=True))
    assert 'already done' in gate(env, REPLY)


def test_like_and_follow_go_straight_to_the_browser(env, tmp_path):
    """11-27 (Ricardo: "we're getting in the way of ourselves"): the API 403s likes and follows for this account,
    so Chrome is their route with no x-route step first. The probe still has to pass."""
    like = "Likes @someone's post 1234567 on X"
    follow = 'Follows @someone on X'
    probe(env)
    assert gate(env, like) is None and gate(env, follow) is None
    out, rows = route(env, tmp_path, 'like', '1234567', xr='raise SystemExit("the API must not be called")')
    assert out.returncode == 10 and 'BROWSER ALLOWED' in out.stdout and rows == []


def test_like_and_follow_need_a_failed_api_attempt(env):
    env['X_ROUTE_API_ENGAGE'] = '1'
    probe(env)
    like = "Likes @someone's post 1234567 on X"
    follow = 'Follows @someone on X'
    assert 'like has a api route' in gate(env, like)
    assert 'follow has a api route' in gate(env, follow)
    ledger(env, dict(utc=ago(1), kind='like', target='1234567', route='api', ok=False, detail='403'),
           dict(utc=ago(1), kind='follow', target='someone', route='api', ok=False, detail='403'))
    assert gate(env, like) is None and gate(env, follow) is None


def test_private_browser_is_always_denied(env):
    probe(env, device=PRIVATE_DEVICE)
    ledger(env, dict(utc=ago(1), kind='reply', target='1234567', route='grok', ok=False))
    assert 'denied device' in gate(env, REPLY)


def test_handle_probe_must_pass_in_that_tab(env):
    ledger(env, dict(utc=ago(1), kind='reply', target='1234567', route='grok', ok=False))
    probe(env, tab=99)      # tab 7 is on X but has no probe
    Path(env['RSTACK_STATE_DIR'], 'x-handle-guard', 's1.json').write_text(json.dumps(dict(
        device=GOOD_DEVICE, tabs={}, urls={'7': 'https://x.com/home'})))
    assert 'no passing x-handle-guard probe' in gate(env, REPLY)
    probe(env, handle='someone_else')
    assert 'no passing x-handle-guard probe' in gate(env, REPLY)
    probe(env, tab=8)
    assert 'no passing x-handle-guard probe' in gate(env, REPLY)


def test_a_submit_must_name_its_target(env):
    probe(env)
    assert 'name the target' in gate(env, 'Posts the reply on X to @someone')


def test_reads_and_non_x_clicks_pass(env):
    for summary in ('Opens the thread by @someone', 'Scrolls the replies on X', 'Clicks the Save button',
                    ''):
        assert gate(env, summary) is None
    assert gate(env, REPLY, action='screenshot') is None


def test_repost_has_no_route_but_still_needs_the_checks(env):
    Path(env['RSTACK_STATE_DIR'], 'x-handle-guard').mkdir(parents=True)
    Path(env['RSTACK_STATE_DIR'], 'x-handle-guard', 's1.json').write_text(json.dumps(dict(
        device=GOOD_DEVICE, tabs={}, urls={'7': 'https://x.com/home'})))
    assert 'probe' in gate(env, 'Reposts @someone on X 1234567')
    probe(env)
    assert gate(env, 'Reposts @someone on X 1234567') is None


def test_no_config_refuses_every_x_submit(env, tmp_path):
    probe(env)
    env = dict(env, X_SUBMIT_GATE_CONFIG=str(tmp_path / 'missing.json'))
    assert 'could not check this call' in gate(env, REPLY)     # _hookfail's refusal on an X tab
    assert gate(env, 'Opens the thread by @someone') is None


def test_batch_submit_is_seen(env):
    probe(env)
    event = dict(hook_event_name='PreToolUse', session_id='s1', tool_name=C + 'browser_batch',
                 tool_input=dict(actions=[dict(name='navigate', input=dict(tabId=7, url='https://x.com')),
                                          dict(name='computer', input=dict(action='left_click', tabId=7,
                                                                           action_summary=REPLY))]))
    out = subprocess.run([sys.executable, str(GATE)], input=json.dumps(event), capture_output=True,
                         text=True, env=env, timeout=10)
    assert 'run x-route reply first' in json.loads(out.stdout)['hookSpecificOutput']['permissionDecisionReason']


# x-route: the route order and its ledger, with fake grok-post, grok-ask and xr.

def fake(tmp_path, name, body):
    path = tmp_path / name
    path.write_text('#!{}\nimport sys, json\n{}\n'.format(sys.executable, body))
    path.chmod(0o755)
    return str(path)


def route(env, tmp_path, *args, grok='print("Verified: https://x.com/example_sci/status/9999999")',
          xr='print(json.dumps({"data": {"liked": True}}))', ask='print(json.dumps([{"id": "42", "username": "someone"}]))'):
    (tmp_path / 'route.json').write_text(json.dumps(dict(
        account_id='1001', grok_post=fake(tmp_path, 'grok-post', grok), xr=fake(tmp_path, 'xr', xr),
        grok_ask=fake(tmp_path, 'grok-ask', ask))))
    out = subprocess.run([sys.executable, str(ROUTE), *args], capture_output=True, text=True, env=env, timeout=20)
    rows = [json.loads(l) for l in (Path(env['RSTACK_STATE_DIR']) / 'x-route.jsonl').read_text().splitlines()] \
        if (Path(env['RSTACK_STATE_DIR']) / 'x-route.jsonl').exists() else []
    return out, rows


@pytest.mark.parametrize('custom_locations', [False, True])
def test_reply_goes_through_grok_and_is_logged(env, tmp_path, custom_locations):
    draft = tmp_path / 'd.txt'
    draft.write_text('Thanks.\n')
    parent = 'https://x.com/a/status/1234567'
    posted = 'https://x.com/example_sci/status/9999999'
    engage = Path(env['X_ENGAGE_DIR'])
    log = engage / 'log.jsonl'
    index = engage / 'replied.json'
    if custom_locations:
        log = tmp_path / 'activity/archive.jsonl'
        index = tmp_path / 'refs/replied.json'
        env.update(X_ENGAGE_LOG=str(log), RH_X_REPLIED=str(index))
    log.parent.mkdir(exist_ok=True)
    index.parent.mkdir(exist_ok=True)
    index.write_text('["7654321"]')
    (log.parent / 'REPLY_DRAFTS.md').write_text('## HOT example ' + parent + '\n')
    out, rows = route(env, tmp_path, 'reply', '--rh', 'l/1', '--reply-to', parent,
                      '--text-file', str(draft))
    assert out.returncode == 0 and out.stdout.strip() == posted
    assert rows[-1] == dict(rows[-1], kind='reply', target='1234567', route='grok', ok=True)
    receipt = json.loads(log.read_text())
    assert receipt == dict(utc=receipt['utc'], action='reply', target_url=posted, text='Thanks.\n',
                           in_reply_to=parent, rh='l/1', via='grok', session='x-route', source='x-hot-watch')
    assert json.loads(index.read_text()) == ['7654321', '1234567']
    repeated = subprocess.run([sys.executable, str(TOOLS / 'x-log'), json.dumps(receipt)],
                              capture_output=True, text=True, env=env, timeout=10)
    assert repeated.returncode == 0, repeated.stderr
    assert len(log.read_text().splitlines()) == 1


def test_confirmed_send_stays_successful_if_the_reply_index_cannot_be_updated(env, tmp_path):
    draft = tmp_path / 'd.txt'
    draft.write_text('x')
    engage = Path(env['X_ENGAGE_DIR'])
    index = engage / 'replied.json'
    index.write_text('{"invalid": true}')
    out, rows = route(env, tmp_path, 'reply', '--rh', 'l/1', '--reply-to', 'https://x.com/a/status/1234567',
                      '--text-file', str(draft))
    assert out.returncode == 0 and rows[-1]['ok']
    assert 'was sent, but engagement bookkeeping failed' in out.stderr
    assert index.read_text() == '{"invalid": true}'
    assert json.loads((engage / 'log.jsonl').read_text())['action'] == 'reply'


def test_original_engagement_receipt_belongs_to_the_queue_poster(env, tmp_path):
    draft = tmp_path / 'd.txt'
    draft.write_text('Example original.')
    out, rows = route(env, tmp_path, 'post', '--rh', 'l/1', '--text-file', str(draft))
    assert out.returncode == 0 and rows[-1]['ok'] and rows[-1]['kind'] == 'post'
    engage = Path(env['X_ENGAGE_DIR'])
    assert not (engage / 'log.jsonl').exists()
    assert not (engage / 'replied.json').exists()


@pytest.mark.parametrize('rc,expect', [(3, 10), (4, 10), (2, 10), (5, 5)])
def test_grok_failure_opens_the_browser_only_when_nothing_was_sent(env, tmp_path, rc, expect):
    draft = tmp_path / 'd.txt'
    draft.write_text('x')
    out, rows = route(env, tmp_path, 'reply', '--rh', 'l/1', '--reply-to', 'https://x.com/a/status/1234567',
                      '--text-file', str(draft), grok='print("grok-post: no"); sys.exit({})'.format(rc))
    assert out.returncode == expect
    assert rows[-1]['ok'] is False and bool(rows[-1].get('uncertain')) == (expect == 5)
    assert not (Path(env['X_ENGAGE_DIR']) / 'log.jsonl').exists()
    assert not (Path(env['X_ENGAGE_DIR']) / 'replied.json').exists()
    probe(env)
    allowed = gate(env, REPLY) is None
    assert allowed == (expect == 10)


def test_reply_spacing_waits_instead_of_using_the_browser(env, tmp_path):
    draft = tmp_path / 'd.txt'
    draft.write_text('x')
    out, rows = route(env, tmp_path, 'reply', '--rh', 'l/1', '--reply-to', 'https://x.com/a/status/1234567',
                      '--text-file', str(draft),
                      grok='print("grok-post: rh X reach checks: x_reply within 4 min of another reply"); sys.exit(2)')
    assert out.returncode == 11


@pytest.mark.parametrize('via', ['grok', 'api', 'browser'])
def test_three_minute_gap_waits_before_the_sender_and_can_retry(env, tmp_path, via):
    draft = tmp_path / 'd.txt'
    draft.write_text('x')
    args = ('reply', '--rh', 'l/1', '--reply-to', '1234567', '--text-file', str(draft))
    recent = ago(1)
    if via in ('grok', 'api'):
        ledger(env, dict(utc=recent, kind='reply', route=via, target='7654321', ok=True))
        active = Path(env['RSTACK_STATE_DIR']) / 'x-route.jsonl'
    else:
        active = Path(env['X_ENGAGE_DIR']) / 'log.jsonl'
        active.write_text(json.dumps(dict(utc=recent, action='reply', via=via)) + '\n')
    out, rows = route(env, tmp_path, *args, grok=marked_grok(tmp_path))
    assert out.returncode == 11 and 'WAIT until' in out.stdout
    until = dt.datetime.fromisoformat(rows[-1]['wait_until'].replace('Z', '+00:00'))
    assert until == dt.datetime.fromisoformat(recent) + dt.timedelta(minutes=3)
    assert rows[-1]['route'] == 'spacing' and rows[-1]['rh'] == 'l/1'
    assert not (tmp_path / 'grok-called').exists()
    probe(env)
    assert 'does not get around a wait' in gate(env, REPLY)
    activity = active.read_text().replace(recent, ago(3))
    active.write_text(activity)
    out, rows = route(env, tmp_path, *args, grok=marked_grok(tmp_path))
    assert out.returncode == 0 and rows[-1]['ok']


def test_browser_fallback_waits_if_a_reply_went_out_after_the_grok_failure(env):
    probe(env)
    ledger(env, dict(utc=ago(2), kind='reply', target='1234567', route='grok', ok=False),
           dict(utc=ago(1), kind='reply', target='7654321', route='grok', ok=True))
    assert 'three minutes between X replies' in gate(env, REPLY)


def test_another_inflight_reply_waits_before_grok(env, tmp_path):
    draft = tmp_path / 'd.txt'
    draft.write_text('x')
    lock = Path(env['RSTACK_STATE_DIR']) / 'x-route.jsonl.reply.lock'
    lock.parent.mkdir()
    with lock.open('a') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        out, rows = route(env, tmp_path, 'reply', '--rh', 'l/1', '--reply-to', '1234567',
                          '--text-file', str(draft), grok=marked_grok(tmp_path))
    assert out.returncode == 11 and 'another reply is in progress' in out.stdout
    assert rows[-1]['wait'] and not (tmp_path / 'grok-called').exists()


def test_like_goes_through_the_api_as_the_posting_account(env, tmp_path):
    env['X_ROUTE_API_ENGAGE'] = '1'
    out, rows = route(env, tmp_path, 'like', 'https://x.com/a/status/1234567',
                      xr='print(json.dumps({"data": {"liked": True}, "argv": sys.argv[1:]}))')
    assert out.returncode == 0 and rows[-1]['route'] == 'api' and rows[-1]['ok']
    again, _ = route(env, tmp_path, 'like', '1234567', xr='sys.exit(9)')
    assert again.returncode == 0 and 'already done' in again.stdout


def test_api_refusal_opens_the_browser(env, tmp_path):
    env['X_ROUTE_API_ENGAGE'] = '1'
    out, rows = route(env, tmp_path, 'like', '1234567', xr='print("403 spend-cap-reached"); sys.exit(1)')
    assert out.returncode == 10 and 'BROWSER ALLOWED' in out.stdout
    probe(env)
    assert gate(env, "Likes @a's post 1234567 on X") is None


def test_follow_looks_up_the_id_through_grok_then_follows(env, tmp_path):
    env['X_ROUTE_API_ENGAGE'] = '1'
    out, rows = route(env, tmp_path, 'follow', '@someone', xr='print(json.dumps({"data": {"following": True}}))',
                      ask='assert json.load(open(sys.argv[sys.argv.index("--schema") + 1])) == ["id", "username"]\n'
                          'print(json.dumps([{"id": "42", "username": "someone"}]))')
    assert out.returncode == 0 and rows[-1] == dict(rows[-1], kind='follow', target='someone', ok=True)
    assert rows[-2] == dict(rows[-2], kind='identity', target='someone', user_id='42', ok=True)
    out, rows = route(env, tmp_path, 'follow', '@other', ask='print("[]")')
    assert out.returncode == 10 and 'lookup failed' in rows[-1]['detail']



def test_non_x_browser_work_passes(env):
    """11-19, general: registered globally, the gate must never refuse non-X work."""
    probe(env)
    assert gate(env, 'Sends the reply to hugo@example.com in Gmail', tab=1) is None
    assert gate(env, 'Sends the reply to hugo@example.com in Gmail', tab=42) is None   # a tab never seen
    assert gate(env, 'Clicks Send in Gmail', tab=1) is None
    assert gate(env, 'Submits the form', tool='form_input', tab=1) is None
    assert gate(env, 'Posts the reply on X to @someone (1234567)', tab=1) is None     # words alone are not X


def test_an_email_address_is_not_an_x_handle(env):
    probe(env)    # even on an X tab, an e-mail reply summary is not an X submit
    assert gate(env, 'Sends the reply to hugo@example.com in Gmail') is None



AUDIT_TOOL = 'mcp__claude-in-chrome__'
AUDIT = [('unparseable text', 'not json {'), ('a JSON string', json.dumps('tool_input')),
         ('a JSON list', json.dumps([{'tool_name': AUDIT_TOOL}])),
         ('tool_input a string', json.dumps({'tool_name': AUDIT_TOOL, 'tool_input': 'rm -rf /'})),
         ('tool_input a list', json.dumps({'tool_name': AUDIT_TOOL, 'tool_input': [{'command': 'x'}]})),
         ('fields of the wrong type', json.dumps({'tool_name': AUDIT_TOOL, 'tool_input': {
             'command': ['x'], 'action_summary': {'a': 1}, 'actions': 'x', 'body': 3, 'file_path': None}}))]


@pytest.mark.parametrize('label,raw', AUDIT)
def test_hook_audit_probes_never_crash(env, label, raw):
    """11-19: hook-audit found the gate exiting 1 on a JSON string or list, and a crash is an allow."""
    out = subprocess.run([sys.executable, str(GATE)], input=raw, capture_output=True, text=True, env=env, timeout=10)
    assert out.returncode == 0, out.stderr


def test_unreadable_call_on_an_x_tab_is_refused(env):
    probe(env)
    event = dict(hook_event_name='PreToolUse', session_id='s1', tool_name=C + 'browser_batch',
                 tool_input=dict(actions='x', tabId=7, action='left_click'))
    out = subprocess.run([sys.executable, str(GATE)], input=json.dumps(event), capture_output=True, text=True,
                         env=env, timeout=10)
    assert json.loads(out.stdout)['hookSpecificOutput']['permissionDecision'] == 'deny'
    event['tool_input']['tabId'] = 1     # the Gmail tab
    out = subprocess.run([sys.executable, str(GATE)], input=json.dumps(event), capture_output=True, text=True,
                         env=env, timeout=10)
    assert not out.stdout.strip()


# verify-absent (11-29): the way out of exit 5, once a read of our own timeline shows nothing went out.

def timeline(*tweets, more=False):
    body = dict(data=list(tweets), meta=dict(result_count=len(tweets), **({'next_token': 'n'} if more else {})))
    return 'print({!r})'.format(json.dumps(body))


OLD = dict(id='555', text='unrelated', created_at='2020-01-01T00:00:00.000Z', referenced_tweets=[])
RECENT = dict(id='556', text='x', created_at='2099-01-01T00:00:00.000Z', referenced_tweets=[])
OURS = dict(id='7777777', text='@a thanks https://t.co/x', created_at='2099-01-01T00:00:00.000Z',
            referenced_tweets=[dict(type='replied_to', id='1234567')])


def stuck(env, minutes):
    ledger(env, dict(utc=ago(minutes), kind='reply', target='1234567', route='grok', ok=False, uncertain=True,
                     detail='grok-post exit 5: timeout', rh='l/1'))


def verify(env, tmp_path, xr):
    return route(env, tmp_path, 'verify-absent', 'reply', 'https://x.com/a/status/1234567', xr=xr)


def test_absent_confirmed_unlocks_one_browser_retry(env, tmp_path):
    stuck(env, 20)
    probe(env)
    assert gate(env, REPLY)                             # locked: the old attempt is uncertain
    out, rows = verify(env, tmp_path, timeline(OLD))
    assert out.returncode == 0 and 'ABSENT CONFIRMED' in out.stdout, out.stdout + out.stderr
    assert rows[-1] == dict(rows[-1], ok=False, absent_confirmed=True, covers=rows[0]['utc'])
    assert gate(env, REPLY) is None
    ledger(env, dict(utc=ago(0), kind='reply', target='1234567', route='browser', ok=True, detail='sent'))
    assert 'already used' in gate(env, REPLY)          # the retry is spent
    again, _ = verify(env, tmp_path, timeline(OLD))
    assert again.returncode == 2                       # and the attempt is resolved: nothing left to confirm


def test_a_found_reply_keeps_the_lock_and_is_not_retried(env, tmp_path):
    stuck(env, 20)
    out, rows = verify(env, tmp_path, timeline(OURS, OLD))
    assert out.returncode == 4 and 'FOUND' in out.stdout and 'status/7777777' in out.stdout
    assert rows[-1] == dict(rows[-1], ok=True, found_id='7777777')
    engage = Path(env['X_ENGAGE_DIR'])
    receipt = json.loads((engage / 'log.jsonl').read_text())
    assert receipt['target_url'] == 'https://x.com/i/status/7777777' and receipt['utc'] == OURS['created_at']
    assert json.loads((engage / 'replied.json').read_text()) == ['1234567']
    probe(env)
    assert 'already done' in gate(env, REPLY)


def test_a_check_under_ten_minutes_refuses(env, tmp_path):
    stuck(env, 3)
    out, rows = verify(env, tmp_path, timeline(OLD))
    assert out.returncode == 5 and 'NOT CONFIRMED' in out.stdout and len(rows) == 1
    probe(env)
    assert gate(env, REPLY)


@pytest.mark.parametrize('xr', ['sys.exit(1)', 'print("not json")', timeline(RECENT, more=True)])
def test_an_unreadable_or_ambiguous_read_keeps_the_lock(env, tmp_path, xr):
    stuck(env, 20)
    out, rows = verify(env, tmp_path, xr)
    assert out.returncode == 5 and 'NOT CONFIRMED' in out.stdout and len(rows) == 1
    probe(env)
    assert gate(env, REPLY)


def test_a_post_is_matched_by_its_approved_text(env, tmp_path):
    ledger(env, dict(utc=ago(20), kind='post', target='new', route='grok', ok=False, uncertain=True, detail='t'))
    draft = tmp_path / 'p.txt'
    draft.write_text('hello world\n')
    mine = dict(id='888', text='hello world', created_at='2099-01-01T00:00:00.000Z')
    out, _ = route(env, tmp_path, 'verify-absent', 'post', 'post', '--text-file', str(draft), xr=timeline(mine))
    assert out.returncode == 4


# The daily write budget (11-29): x-route stops before grok-post, exit 11, and leaves the approval alone.

def budget_env(env, n):
    return dict(env, RH_X_DAILY_WRITES=str(n))


def marked_grok(tmp_path):
    return 'open({!r}, "a").write("called")\nprint("Verified: https://x.com/example_sci/status/99")'.format(
        str(tmp_path / 'grok-called'))


def test_the_budget_stops_a_reply_before_grok_and_the_same_row_posts_later(env, tmp_path):
    draft = tmp_path / 'd.txt'
    draft.write_text('x')
    args = ('reply', '--rh', 'l/1', '--reply-to', 'https://x.com/a/status/1234567', '--text-file', str(draft))
    recent = [dict(id=str(i), text='t', created_at='2099-01-01T00:00:00.000Z') for i in range(2)]
    out, rows = route(budget_env(env, 2), tmp_path, *args, grok=marked_grok(tmp_path), xr=timeline(*recent))
    assert out.returncode == 11 and 'WAIT until' in out.stdout and '2/2' in out.stdout, out.stdout + out.stderr
    assert not (tmp_path / 'grok-called').exists()
    assert rows[-1] == dict(rows[-1], route='budget', ok=False, kind='reply') and rows[-1]['wait_until']
    probe(env)
    assert gate(env, REPLY)                                      # the wait does not open the browser
    # the window has room later (nothing counted); the same arguments post, nothing else was needed
    (Path(env['RSTACK_STATE_DIR']) / 'x-budget-cache.json').unlink()
    out, rows = route(budget_env(env, 2), tmp_path, *args, grok=marked_grok(tmp_path), xr=timeline(OLD))
    assert out.returncode == 0 and (tmp_path / 'grok-called').exists() and rows[-1]['route'] == 'grok'


def test_grok_post_exit_11_is_a_wait_with_groks_reset_time(env, tmp_path):
    draft = tmp_path / 'd.txt'
    draft.write_text('x')
    out, rows = route(env, tmp_path, 'reply', '--rh', 'l/1', '--reply-to', 'https://x.com/a/status/1234567',
                      '--text-file', str(draft), grok='print("X posting limit before any draft was pressed, nothing '
                      'sent: daily posting limit, resets 8:26 AM ET"); sys.exit(11)', xr=timeline(OLD))
    assert out.returncode == 11 and 'WAIT until 8:26 AM ET' in out.stdout
    assert rows[-1]['wait'] is True and rows[-1].get('uncertain') is None
    probe(env)
    assert gate(env, REPLY)


def test_status_reads_without_posting(env, tmp_path):
    out, rows = route(budget_env(env, 5), tmp_path, '--status', xr=timeline(OLD, RECENT))
    body = json.loads(out.stdout)
    assert out.returncode == 0 and body['count'] == 1 and body['budget'] == 5 and body['over'] is False
    assert rows == []
