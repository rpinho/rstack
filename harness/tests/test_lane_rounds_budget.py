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
