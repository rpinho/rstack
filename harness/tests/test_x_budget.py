"""One daily X write budget (11-29): the count, the cache, the fallbacks, and the stop in front of xr."""
import datetime as dt
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import x_budget
import x_route

NOW = dt.datetime.now(dt.timezone.utc)


def ago(hours):
    return (NOW - dt.timedelta(hours=hours)).isoformat()


@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.setenv('RSTACK_STATE_DIR', str(tmp_path / 'state'))
    monkeypatch.setenv('RH_X_DAILY_WRITES', '3')
    monkeypatch.setenv('X_ROUTE_CONFIG', str(tmp_path / 'route.json'))
    monkeypatch.delenv('X_ROUTE_ACCOUNT_ID', raising=False)
    return tmp_path


def xr(tmp_path, hours, fail=False):
    """A fake xr that serves a timeline of posts created `hours` ago and counts its calls."""
    body = json.dumps(dict(data=[dict(id=str(i), created_at=ago(h)) for i, h in enumerate(hours, 1)],
                           meta=dict(result_count=len(hours))))
    script = tmp_path / 'xr'
    script.write_text('#!{}\nimport sys\nopen({!r}, "a").write("x")\n{}\n'.format(
        sys.executable, str(tmp_path / 'calls'), 'sys.exit(1)' if fail else 'print({!r})'.format(body)))
    script.chmod(0o755)
    (tmp_path / 'route.json').write_text(json.dumps(dict(account_id='1001', xr=str(script))))


def calls(tmp_path):
    p = tmp_path / 'calls'
    return len(p.read_text()) if p.exists() else 0


def test_under_budget_goes_on_and_over_waits_until_the_oldest_leaves(state):
    xr(state, [1, 2])
    assert x_budget.gate('reply', '123') is None
    xr(state, [1, 2, 23])
    x_budget.cache_path().unlink()
    info = x_budget.count()
    assert info['over'] and info['count'] == 3
    assert info['wait_until'] == (NOW - dt.timedelta(hours=23) + dt.timedelta(hours=24)).strftime('%Y-%m-%dT%H:%MZ')


def test_the_window_is_24_hours_and_old_posts_do_not_count(state):
    xr(state, [1, 25, 30])
    assert x_budget.count()['count'] == 1


def test_the_timeline_is_cached_for_ten_minutes_and_sends_since_are_added(state):
    xr(state, [1, 2])
    assert x_budget.count()['count'] == 2
    assert x_budget.count()['source'] == 'timeline (cached)'
    assert calls(state) == 1
    x_route.log('reply', '123', 'grok', True, 'done')
    x_route.log('reply', '124', 'grok', False, 'x', uncertain=True)
    x_route.log('reply', '125', 'grok', False, 'refused before a send')      # nothing sent: not counted
    x_route.log('like', '126', 'browser', True, 'liked')                     # likes never count
    assert x_budget.count()['count'] == 4 and calls(state) == 1
    assert x_budget.gate('reply', '127') == 11                               # over, still from the cache
    cache = json.loads(x_budget.cache_path().read_text())
    cache['read_utc'] = ago(0.2)                                             # 12 min old: read again
    x_budget.cache_path().write_text(json.dumps(cache))
    x_budget.count()
    assert calls(state) == 2


def test_an_unreadable_timeline_falls_back_to_the_ledger_count(state):
    xr(state, [], fail=True)
    for i in range(3):
        x_route.log('reply', str(100 + i), 'grok', True, 'done')
    info = x_budget.count()
    assert info['source'] == 'ledger' and info['count'] == 3 and info['over']


def test_both_unreadable_posts_with_a_warning(state, monkeypatch, capsys):
    xr(state, [], fail=True)
    monkeypatch.setattr(x_route, 'rows', lambda *a: (_ for _ in ()).throw(OSError('unreadable')))
    assert x_budget.gate('reply', '123') is None
    assert 'WARNING' in capsys.readouterr().err


def test_a_stop_logs_a_budget_row_and_never_opens_the_browser(state):
    xr(state, [1, 2, 3])
    assert x_budget.gate('reply', 'https://x.com/a/status/1234567') == 11
    row = x_route.rows()[-1]
    assert row['route'] == 'budget' and row['ok'] is False and row['wait_until'] and row['target'] == '1234567'
    allowed, why = x_route.browser_route_allowed('reply', '1234567')
    assert not allowed and 'waiting' in why
    assert x_budget.count()['count'] == 3                                    # the stop itself is not a write


def test_reset_text_reads_groks_own_words():
    assert x_budget.reset_text("X's daily posting limit is still in effect (resets 8:26 AM ET).") == '8:26 AM ET'
    assert x_budget.reset_text('nothing here') == ''
