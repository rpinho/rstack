"""Tests for architectural reply-guy campaign queueing (harness/x_reply_guy.py & x_gate.py)."""
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'harness'))

import x_gate  # noqa: E402
import x_reply_guy  # noqa: E402


def _make_fake_xurl(bin_dir, tweet_id='2100000000000000001'):
    xurl = bin_dir / 'xurl'
    xurl.write_text(
        '#!/bin/sh\n'
        f'printf \'{{"data":{{"id":"{tweet_id}","text":"ok"}}}}\\n\'\n'
        'exit 0\n'
    )
    xurl.chmod(0o755)
    return xurl


def test_original_post_auto_enqueues_campaign(tmp_path, monkeypatch):
    engage = tmp_path / 'x-engage'
    engage.mkdir()
    state = tmp_path / 'state'
    state.mkdir()
    fake_bin = tmp_path / 'bin'
    fake_bin.mkdir()
    _make_fake_xurl(fake_bin, tweet_id='2100000000000000123')

    monkeypatch.setenv('X_ENGAGE_DIR', str(engage))
    monkeypatch.setenv('RSTACK_STATE_DIR', str(state))
    monkeypatch.setenv('RH_X_GATE', 'warn')
    monkeypatch.setenv('RH_X_GATE_LOG', str(state / 'x-gate.jsonl'))
    monkeypatch.setenv('RH_X_ACCOUNT', 'rpinho_sci')
    monkeypatch.setenv('RH_X_DAILY_WRITES', '100')
    monkeypatch.setenv('RH_X_BUDGET_LEDGER_ONLY', '1')
    monkeypatch.setenv('X_ROUTE_NO_GROK', '1')
    monkeypatch.setenv('PATH', f'{fake_bin}:{os.environ.get("PATH", "")}')

    rc = x_gate.wrapper(['-X', 'POST', '/2/tweets', '-d', '{"text":"New counterexample verified in Lean."}'])
    assert rc == 0

    pending = x_reply_guy.pending_campaigns()
    assert len(pending) == 1
    row = pending[0]
    assert row['tweet_id'] == '2100000000000000123'
    assert row['post_url'] == 'https://x.com/rpinho_sci/status/2100000000000000123'
    assert row['text'] == 'New counterexample verified in Lean.'
    assert row['target_replies'] == 5
    assert row['posted_replies'] == []
    assert row['status'] == 'pending'
    assert row['utc'].endswith('Z')


def test_reply_post_does_not_trigger_campaign(tmp_path, monkeypatch):
    engage = tmp_path / 'x-engage'
    engage.mkdir()
    state = tmp_path / 'state'
    state.mkdir()
    fake_bin = tmp_path / 'bin'
    fake_bin.mkdir()
    _make_fake_xurl(fake_bin, tweet_id='2100000000000000456')

    monkeypatch.setenv('X_ENGAGE_DIR', str(engage))
    monkeypatch.setenv('RSTACK_STATE_DIR', str(state))
    monkeypatch.setenv('RH_X_GATE', 'warn')
    monkeypatch.setenv('RH_X_GATE_LOG', str(state / 'x-gate.jsonl'))
    monkeypatch.setenv('RH_X_ACCOUNT', 'rpinho_sci')
    monkeypatch.setenv('RH_X_DAILY_WRITES', '100')
    monkeypatch.setenv('RH_X_BUDGET_LEDGER_ONLY', '1')
    monkeypatch.setenv('X_ROUTE_NO_GROK', '1')
    monkeypatch.setenv('PATH', f'{fake_bin}:{os.environ.get("PATH", "")}')

    payload = json.dumps({'text': 'Concrete follow-up detail.', 'reply': {'in_reply_to_tweet_id': '2099999999999999999'}})
    rc = x_gate.wrapper(['-X', 'POST', '/2/tweets', '-d', payload])
    assert rc == 0
    assert x_reply_guy.pending_campaigns() == []
    assert not (engage / 'REPLY_GUY_QUEUE.jsonl').exists()


def test_record_replies_marks_campaign_done_at_three(tmp_path):
    queue = tmp_path / 'REPLY_GUY_QUEUE.jsonl'
    url = 'https://x.com/rpinho_sci/status/2100000000000000789'
    entry = x_reply_guy.enqueue_original(url, '2100000000000000789', 'Refereed bound post', path=queue)
    assert entry['status'] == 'pending'
    # Idempotent enqueue on same tweet_id does not duplicate
    x_reply_guy.enqueue_original(url, '2100000000000000789', 'Refereed bound post', path=queue)
    assert len(x_reply_guy.load_campaigns(queue)) == 1

    r1 = x_reply_guy.record_reply_guy(url, 'https://x.com/rpinho_sci/status/3000000000000000001', path=queue)
    assert r1['status'] == 'pending'
    assert len(r1['posted_replies']) == 1

    # Duplicate reply URL does not double-count
    r1_dup = x_reply_guy.record_reply_guy(url, 'https://x.com/rpinho_sci/status/3000000000000000001', path=queue)
    assert len(r1_dup['posted_replies']) == 1
    assert r1_dup['status'] == 'pending'

    r2 = x_reply_guy.record_reply_guy('2100000000000000789', 'https://x.com/rpinho_sci/status/3000000000000000002', path=queue)
    assert r2['status'] == 'pending'
    assert len(r2['posted_replies']) == 2
    assert len(x_reply_guy.pending_campaigns(queue)) == 1

    r3 = x_reply_guy.record_reply_guy(url, 'https://x.com/rpinho_sci/status/3000000000000000003', path=queue)
    assert r3['status'] == 'done'
    assert len(r3['posted_replies']) == 3
    assert x_reply_guy.pending_campaigns(queue) == []


def test_fail_open_on_bad_json_and_unwritable_queue(tmp_path, monkeypatch, capsys):
    queue = tmp_path / 'REPLY_GUY_QUEUE.jsonl'
    valid = {
        'utc': '2026-12-07T19:00:00Z',
        'post_url': 'https://x.com/rpinho_sci/status/2100000000000000999',
        'tweet_id': '2100000000000000999',
        'text': 'Good row',
        'target_replies': 5,
        'posted_replies': [],
        'status': 'pending',
    }
    queue.write_text('{bad json\n"just a string"\n' + json.dumps(valid) + '\n\n', encoding='utf-8')
    pending = x_reply_guy.pending_campaigns(queue)
    assert len(pending) == 1
    assert pending[0]['tweet_id'] == '2100000000000000999'

    # Unwritable queue (directory path) fails open and does not block x_gate.wrapper
    bad_dir = tmp_path / 'queue_is_a_dir'
    bad_dir.mkdir()
    assert x_reply_guy.enqueue_original(valid['post_url'], valid['tweet_id'], 'text', path=bad_dir) is None
    assert 'WARNING' in capsys.readouterr().err

    state = tmp_path / 'state'
    state.mkdir()
    fake_bin = tmp_path / 'bin'
    fake_bin.mkdir()
    _make_fake_xurl(fake_bin, tweet_id='2100000000000000888')
    monkeypatch.setenv('RH_X_REPLY_GUY_QUEUE', str(bad_dir))
    monkeypatch.setenv('RSTACK_STATE_DIR', str(state))
    monkeypatch.setenv('RH_X_GATE', 'warn')
    monkeypatch.setenv('RH_X_GATE_LOG', str(state / 'x-gate.jsonl'))
    monkeypatch.setenv('RH_X_ACCOUNT', 'rpinho_sci')
    monkeypatch.setenv('RH_X_DAILY_WRITES', '100')
    monkeypatch.setenv('RH_X_BUDGET_LEDGER_ONLY', '1')
    monkeypatch.setenv('X_ROUTE_NO_GROK', '1')
    monkeypatch.setenv('PATH', f'{fake_bin}:{os.environ.get("PATH", "")}')

    rc = x_gate.wrapper(['-X', 'POST', '/2/tweets', '-d', '{"text":"Still posts even if queue fails."}'])
    assert rc == 0


def test_cli_pending_and_record(tmp_path, capsys):
    queue = tmp_path / 'REPLY_GUY_QUEUE.jsonl'
    url = 'https://x.com/rpinho_sci/status/2100000000000000555'
    assert x_reply_guy.main(['--queue', str(queue), 'enqueue', url, '2100000000000000555', 'CLI test post']) == 0
    capsys.readouterr()

    assert x_reply_guy.main(['--queue', str(queue), 'pending', '--prompt']) == 0
    prompt_out = capsys.readouterr().out
    assert 'PENDING REPLY-GUY CAMPAIGNS' in prompt_out
    assert url in prompt_out

    for i in range(1, 4):
        assert x_reply_guy.main(['--queue', str(queue), 'record', url, f'https://x.com/rpinho_sci/status/310000000000000000{i}']) == 0
    capsys.readouterr()

    assert x_reply_guy.main(['--queue', str(queue), 'pending', '--json']) == 0
    assert json.loads(capsys.readouterr().out) == []
