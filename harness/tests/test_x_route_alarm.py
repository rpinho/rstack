"""12-11: three X sends failed in a row for three hours and only the route ledger knew."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import x_route


def test_third_failure_in_a_row_pages_once_and_waits_do_not_count(tmp_path, monkeypatch):
    sent = tmp_path / 'sent.txt'
    notify = tmp_path / 'notify'
    notify.write_text('#!/bin/sh\necho "$1" >> {}\n'.format(sent))
    notify.chmod(0o755)
    monkeypatch.setenv('X_ROUTE_LEDGER', str(tmp_path / 'x-route.jsonl'))
    monkeypatch.setenv('X_ROUTE_NOTIFY', str(notify))
    x_route.log('reply', '111111', 'grok', True, 'https://x.com/a/status/1')
    x_route.log('reply', '222222', 'grok', False, 'grok-post exit 2: timeout')
    x_route.log('reply', '222222', 'spacing', False, 'WAIT', wait=True)
    x_route.log('reply', '333333', 'grok', False, 'grok-post exit 2: timeout')
    assert not sent.exists()
    x_route.log('post', 'new', 'grok', False, 'invalid lane name\ngrok-post: expected one Grok page')
    x_route.log('reply', '444444', 'grok', False, 'grok-post exit 2: timeout')   # still the same streak
    lines = sent.read_text().splitlines()
    assert len(lines) == 1 and '3 X sends failed in a row' in lines[0] and 'expected one Grok page' in lines[0]
    x_route.log('reply', '555555', 'grok', True, 'https://x.com/a/status/5')    # a success ends the streak
    for n in range(3):
        x_route.log('reply', '66666' + str(n), 'grok', False, 'timeout')
    assert len(sent.read_text().splitlines()) == 2


def test_a_test_ledger_never_pages_the_real_phone(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setenv('X_ROUTE_LEDGER', str(tmp_path / 'x-route.jsonl'))
    monkeypatch.delenv('X_ROUTE_NOTIFY', raising=False)
    monkeypatch.setattr('subprocess.run', lambda *a, **k: calls.append(a))
    for n in range(3):
        x_route.log('reply', '77777' + str(n), 'grok', False, 'timeout')
    assert calls == []
