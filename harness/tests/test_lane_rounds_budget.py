"""Tests for architectural dry-streak and daily Codex budget caps in lane_rounds."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lane_rounds


def test_dry_streak_refuses_after_consecutive_false(tmp_path, monkeypatch):
    monkeypatch.setenv('RH_MAX_DRY_STREAK', '3')
    results = tmp_path / 'RESULTS.jsonl'
    results.write_text(
        '\n'.join([
            json.dumps({'new': True, 'what': 'found something'}),
            json.dumps({'new': False, 'what': 'dry 1'}),
            json.dumps({'new': False, 'what': 'dry 2'}),
        ]) + '\n',
        encoding='utf-8',
    )
    assert not lane_rounds.dry_streak_exceeded(tmp_path)

    with results.open('a', encoding='utf-8') as fh:
        fh.write(json.dumps({'new': False, 'what': 'dry 3'}) + '\n')
    assert lane_rounds.dry_streak_exceeded(tmp_path)

    with results.open('a', encoding='utf-8') as fh:
        fh.write(json.dumps({'new': True, 'what': 'reset'}) + '\n')
    assert not lane_rounds.dry_streak_exceeded(tmp_path)


def test_codex_daily_lane_and_global_caps(tmp_path, monkeypatch):
    monkeypatch.setenv('RH_CODEX_BUDGET_PATH', str(tmp_path / 'budget.json'))
    monkeypatch.setenv('RH_CODEX_LANE_DAILY_CAP', '2')
    monkeypatch.setenv('RH_CODEX_GLOBAL_DAILY_CAP', '3')
    monkeypatch.setenv('RH_DISABLE_NOTIFY', '1')

    assert lane_rounds.codex_budget_check('celldata', record=True) == (False, '')
    assert lane_rounds.codex_budget_check('celldata', record=True) == (False, '')
    capped, reason = lane_rounds.codex_budget_check('celldata', record=True)
    assert capped and 'lane daily codex cap (2/2)' in reason

    assert lane_rounds.codex_budget_check('proofaudit', record=True) == (False, '')
    capped_g, reason_g = lane_rounds.codex_budget_check('proofaudit', record=True)
    assert capped_g and 'global daily codex cap (3/3)' in reason_g


def test_codex_quota_closed_auto_fails_over_to_claude(tmp_path, monkeypatch):
    """When Codex quota is closed, lane_rounds skips Codex and rotates automatically to Claude."""
    import datetime as dt
    quota_file = tmp_path / 'codex-quota.json'
    future = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=12)).isoformat(timespec='seconds')
    quota_file.write_text(json.dumps({'until': future}) + '\n', encoding='utf-8')
    monkeypatch.setenv('RH_CODEX_QUOTA', str(quota_file))
    monkeypatch.setenv('RH_CODEX_BUDGET_PATH', str(tmp_path / 'budget.json'))
    monkeypatch.setenv('RH_DISABLE_NOTIFY', '1')

    root = tmp_path / 'rh'
    lane = root / 'lanes' / 'demo'
    wt = lane / 'worktree'
    wt.mkdir(parents=True)
    (lane / 'ROUNDS.json').write_text(json.dumps({
        'chain': ['codex:gpt-6.2-sol', 'claude:claude-sonnet-5-5'],
        'seconds': 60,
        'idle_max': 120,
        'timeout': 60,
    }), encoding='utf-8')

    monkeypatch.setattr(lane_rounds, 'active', lambda *_a, **_kw: True)
    monkeypatch.setattr(lane_rounds.claude_cap, 'projection_main', lambda *_a, **_kw: False)
    monkeypatch.setattr(lane_rounds.scratch, 'place', lambda p, **_kw: p)

    called = []
    def fake_attempt(name, lane_p, workdir, backend, model, runs, log, timeout):
        called.append((backend, model))
        return False, False

    monkeypatch.setattr(lane_rounds, 'attempt', fake_attempt)
    lane_rounds.run(root, 'demo', once=True)

    assert called == [('claude', 'claude-sonnet-5-5')]
    assert 'codex-quota-skip' in (lane / 'contrib.log').read_text(encoding='utf-8')
