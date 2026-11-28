"""Audit-cut evidence and real admission paths, with synthetic receipts and stub transports."""
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys

import pytest

from test_x_submit_gate import gate, probe, route

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'harness'))
import x_engage_policy as policy

NOW = dt.datetime(2026, 11, 28, 16, tzinfo=dt.timezone.utc)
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


def answer(engage):
    (engage / 'ANSWERS.md').write_text(
        '- 2026-11-28 | ' + PARENT + ' | someone | project: fixture\n'
        '  Answer: More details at https://x.com/someone/status/3333333.\n'
        '  A related example is https://x.com/other/status/4444444.\n'
        '  For us: Our question: https://x.com/project/status/5555555\n')


@pytest.mark.parametrize('action', ['reply', 'reply_uncertain'])
@pytest.mark.parametrize('legacy', [True, False])
def test_like_a_reply_parent(evidence, action, legacy):
    row = dict(action=action, target_url=PARENT) if legacy else dict(action=action, target_url=OUR_REPLY, in_reply_to=PARENT)
    write_rows(evidence[0] / 'log.jsonl', row)
    assert policy.eligible('like', POST)[0]
    assert not policy.eligible('like', OUR_REPLY)[0]


@pytest.mark.parametrize('source', ['replied', 'mention', 'hot', 'answer'])
def test_like_from_local_evidence(evidence, source):
    engage, _, hot = evidence
    if source == 'replied':
        (engage / 'replied.json').write_text(json.dumps([POST]))
    elif source == 'mention':
        write_rows(engage / 'mentions.jsonl', dict(id=POST, **{'from': 'other'}))
    elif source == 'hot':
        write_rows(hot / 'mentions.jsonl', dict(post_id=POST, notified_utc=NOW.isoformat()))
    else:
        answer(engage)
    assert policy.eligible('like', POST)[0]
    assert not policy.eligible('like', '9999999')[0]


def test_like_in_the_same_round_before_and_after_verified_reply(evidence):
    engage, state, _ = evidence
    assert not policy.eligible('like', POST, now=NOW)[0]
    # An attempt permits a like while a verified reply is still pending.
    write_rows(state / 'x-route.jsonl', dict(kind='reply', target=POST, ok=False, route='grok',
                                          utc=(NOW - dt.timedelta(hours=6)).isoformat()))
    assert policy.eligible('like', POST, now=NOW) == (True, 'reply attempted in the last 6 hours')
    later = NOW + dt.timedelta(seconds=1)
    assert not policy.eligible('like', POST, now=later)[0]
    write_rows(engage / 'log.jsonl', dict(action='reply', target_url=OUR_REPLY, in_reply_to=PARENT))
    assert policy.eligible('like', POST, now=later) == (True, 'reply receipt')


def test_like_ignores_future_attempts_and_nonreply_actions(evidence):
    engage, state, _ = evidence
    write_rows(state / 'x-route.jsonl', dict(kind='reply', target=POST, utc=(NOW + dt.timedelta(seconds=1)).isoformat()),
               dict(kind='like', target=POST, utc=NOW.isoformat()))
    write_rows(engage / 'log.jsonl', dict(action='draft_reply', target_url=PARENT))
    assert policy.eligible('like', POST, now=NOW) == (False, policy.REASONS['like'])


def test_mention_author_matches_follow_and_dm_case_insensitively(evidence):
    write_rows(evidence[0] / 'mentions.jsonl', {'id': POST, 'from': 'SomeOne', 'text': 'fixture'})
    for kind in ('follow', 'dm'):
        assert policy.eligible(kind, '@SOMEONE')[0]
        assert policy.eligible(kind, '@other') == (False, policy.REASONS[kind])


def test_follow_answer_author_but_not_other_accounts_cited_in_answers(evidence):
    answer(evidence[0])
    assert policy.eligible('follow', 'https://x.com/Someone')[0]
    assert policy.eligible('like', '3333333')[0]
    for post in ('4444444', '5555555'):
        assert not policy.eligible('like', post)[0]
    assert not policy.eligible('follow', '@other')[0]
    assert not policy.eligible('dm', '@someone')[0]


def test_follow_positive_follower_rows_and_ignore_negative_scan_and_generic_follows(evidence):
    write_rows(evidence[0] / 'log.jsonl',
               dict(action='follow_back_check', target_url='https://x.com/direct', text='new follower'),
               dict(action='follow_back_check', target_url=None, text='no new follower'),
               dict(action='follow_back_scan', target_url='https://x.com/project/followers',
                    text='New followers @one and @two already followed; @three was skipped in an earlier round.'),
               dict(action='follow_back_scan', target_url='https://x.com/project/followers',
                    text='New since 18:34Z: four (already following). five followed back. six already skipped.'),
               dict(action='follow_back_scan', target_url='https://x.com/project/followers',
                    text='No new followers since 16:00Z; unfollowed ones (seven) already skipped.'),
               dict(action='skip_follow_back', target_url='https://x.com/eight', text='not in our fields'),
               dict(action='follow', target_url='https://x.com/nine', text='follow back: works in our field'),
               dict(action='follow', target_url='https://x.com/ten', text='discovery follow'))
    for handle in ('direct', 'one', 'two', 'four', 'five', 'nine'):
        assert policy.eligible('follow', '@' + handle)[0], handle
        assert not policy.eligible('dm', '@' + handle)[0], handle
    for handle in ('project', 'three', 'six', 'seven', 'eight', 'ten'):
        assert not policy.eligible('follow', '@' + handle)[0], handle


@pytest.mark.parametrize('kind,target', [('like', POST), ('follow', '@someone'), ('dm', '@someone')])
def test_unreadable_evidence_fails_open_but_missing_target_does_not(evidence, capsys, kind, target):
    engage, state, _ = evidence
    assert policy.eligible(kind, target) == (False, policy.REASONS[kind])
    (engage / 'mentions.jsonl').mkdir()
    assert policy.admit(kind, target)[0]
    assert 'WARNING (fail-open)' in capsys.readouterr().err
    warning, = read_rows(state / 'harness-blocks.jsonl')
    assert warning['outcome'] == 'warn' and warning['gate'] == 'x-engage.' + kind
    assert not (engage / 'log.jsonl').exists()
    if kind != 'dm':
        (engage / 'ANSWERS.md').write_text('')  # one relevant source was readable
        assert not policy.eligible(kind, target)[0]


def assert_refusal(log, kind):
    row, = read_rows(log)
    assert row['action'] == kind + '_refused' and row['text'] == policy.REASONS[kind]
    assert isinstance(row['target_url'], str)


def hook_env(evidence):
    engage, state, hot = evidence
    cfg = state / 'submit.json'
    cfg.write_text(json.dumps(dict(handle='example_sci')))
    return dict(X_ENGAGE_DIR=str(engage), X_HOT_STATE=str(hot), RSTACK_STATE_DIR=str(state),
                X_SUBMIT_GATE_CONFIG=str(cfg), X_ROUTE_CONFIG=str(engage.parent / 'route.json'), PATH='/usr/bin:/bin')


@pytest.mark.parametrize('api_first', [False, True])
@pytest.mark.parametrize('kind,target', [('like', PARENT), ('follow', '@someone')])
def test_x_route_rejects_ineligible_engagement_before_any_route(evidence, tmp_path, api_first, kind, target):
    env = hook_env(evidence)
    if api_first:
        env['X_ROUTE_API_ENGAGE'] = '1'
    out, rows = route(env, tmp_path, kind, target, xr='raise AssertionError("API ran")',
                      ask='raise AssertionError("Lookup ran")')
    assert out.returncode == 2 and policy.FIXES[kind] in out.stderr
    assert 'BROWSER ALLOWED' not in out.stdout and rows == []
    assert_refusal(evidence[0] / 'log.jsonl', kind)


@pytest.mark.parametrize('kind,summary', [('dm', 'Sends a DM to @someone'), ('dm', 'Sends a message to @someone'),
                                          ('like', 'Likes @someone\'s post ' + POST + ' on X'),
                                          ('follow', 'Follows @someone on X')])
def test_x_submit_gate_rejects_ineligible_browser_sends(evidence, kind, summary):
    env = hook_env(evidence)
    probe(env)
    assert policy.REASONS[kind] in gate(env, summary)
    assert_refusal(evidence[0] / 'log.jsonl', kind)


def test_x_submit_gate_allows_dm_to_public_mention_author(evidence):
    env = hook_env(evidence)
    write_rows(evidence[0] / 'mentions.jsonl', {'id': POST, 'from': 'someone'})
    probe(env)
    assert gate(env, 'Sends a DM to @SomeOne') is None
    assert not (evidence[0] / 'log.jsonl').exists()


def test_browser_like_uses_the_post_id_instead_of_digits_in_handle(evidence):
    env = hook_env(evidence)
    write_rows(evidence[0] / 'mentions.jsonl', {'id': POST, 'from': 'user' + POST})
    probe(env)
    assert policy.REASONS['like'] in gate(env, "Likes @user{}'s post 7654321 on X".format(POST))
    receipt, = read_rows(evidence[0] / 'log.jsonl')
    assert receipt['target_url'] == 'https://x.com/i/status/7654321'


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
