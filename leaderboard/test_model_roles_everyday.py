"""11-19 Ricardo: rank by everyday delegated work first; the bench is a second check and never ranks."""
import importlib.util
import json

import pytest
from pathlib import Path

spec = importlib.util.spec_from_file_location('model_roles', Path(__file__).with_name('model-roles.py'))
mr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mr)


def ev(**models):
    return {'batch': {m: dict(n=n, k=k, days={'2026-11-18', '2026-11-19'}) for m, (n, k) in models.items()}}


def test_models_with_everyday_data_rank_above_every_n_under_5_model_by_their_rate():
    sol, opus, terra = 'openai/gpt-6.2-sol', 'anthropic/claude-opus-5.5', 'openai/gpt-6.1-terra'
    order, _ = mr.rank('batch', ev(**{sol: (4, 4), opus: (100, 91), terra: (20, 12)}))
    # Opus and Terra have data (n>=5) and lead, best rate first; Sol, the first seed, has n<5 and follows.
    assert order[:3] == [opus, terra, sol]


def test_a_perfect_n_under_5_record_does_not_outrank_a_weaker_record_with_data():
    sol, sonnet = 'openai/gpt-6.2-sol', 'anthropic/claude-sonnet-5.5'
    order, _ = mr.rank('batch', ev(**{sol: (4, 4), sonnet: (5, 2)}))
    assert order.index(sonnet) < order.index(sol)


def test_without_everyday_data_the_seed_order_stands():
    order, _ = mr.rank('batch', {})
    assert order[:len(mr.SEED['batch'])] == mr.SEED['batch']


def test_bench_rows_never_rank_and_show_in_the_footnote(tmp_path, monkeypatch):
    ledger = tmp_path / 'ledger.jsonl'
    flash = mr.canon('gemini-3.8-flash-low')
    rows = [mr.obs('receipt-review', 'plant-%d' % i, flash, 'batch', 'held', '2026-11-19', ['fixture'], 'plants')
            for i in range(8)]
    rows = [dict(r, source='receipt-review') for r in rows]
    rows += [mr.obs('receipt-result', 'job-%d' % i, 'anthropic/claude-opus-5.5', 'batch',
                    'held' if i < 5 else 'partial', '2026-11-19', ['fixture'], 'everyday') for i in range(6)]
    ledger.write_text(''.join(json.dumps(r) + '\n' for r in rows))
    monkeypatch.setattr(mr, 'LEDGER', ledger)
    monkeypatch.delenv('RH_LAUNCH_RECEIPTS', raising=False)
    assert flash not in mr.evidence()['batch'] and mr.bench_evidence()['batch'][flash]['n'] == 8
    data = mr.recompute(write=False)
    assert data['roles']['batch'][0] == 'claude-opus-5-5'
    assert data['evidence']['batch']['claude-opus-5-5']['rate'] == round(5.5 / 6, 3)  # a partial counts half
    page = tmp_path / 'LEADERBOARD.md'
    mr.public(data, page)
    text = page.read_text()
    assert '| Model | Rank (Ricardo: taste + cost) |' in text
    assert '| batch | claude-opus-5-5 | 1 | - |' in text  # unchanged routing
    assert 'gemini-3.8-flash-low / batch 1.0 (n=8)' in text
    assert '| Bench passed |' not in text


def test_neon_is_the_judgment_candidate_hydrogen_the_batch_one_and_argon_is_in_no_pool():
    # 11-20 (Ricardo): Neon main Gemini at medium for judgment roles; Hydrogen cheap/fast for batch and
    # mechanical; 11-23: both at high or medium, never low. Argon dropped from every role; Carbon (Ultra only) never a candidate.
    for role, pool in mr.CANDIDATES.items():
        assert not any('argon' in m or 'carbon' in m for m in pool), role
        gemini4 = [m for m in pool if 'gemini-4' in m]
        if role in ('batch', 'mechanical', 'cheap'):
            assert gemini4 == ['google/gemini-4-hydrogen-high', 'google/gemini-4-hydrogen-medium'], role
        else:
            assert gemini4 == ['google/gemini-4-neon-high', 'google/gemini-4-neon-medium'], role
        assert not any(m.endswith('-low') for m in pool), role       # 11-23: no Gemini below medium


def test_neon_session_feed_counts_under_high_and_renders_without_changing_run_counts(tmp_path, monkeypatch):
    monkeypatch.setattr(mr, 'LEDGER', tmp_path / 'ledger.jsonl')
    monkeypatch.setattr(mr, 'now', lambda: mr.dt.datetime(2026, 12, 6, tzinfo=mr.dt.timezone.utc))
    monkeypatch.delenv('RH_LAUNCH_RECEIPTS', raising=False)
    feed = tmp_path / 'laptop.tsv'
    feed.write_text('date\tmachine\tmodel\ttask_class\trole\tverdict\tharness_fail\n'
                    '2026-12-04\tlaptop\tgemini-4-neon-session\teveryday\tsession\tpass\t0\n'
                    '2026-12-04\tlaptop\tgemini-4-neon-session\tbench\tsession\tpass\t0\n'
                    '2026-12-04\tlaptop\tgemini-4-neon-session\teveryday\tsession\tfail\t1\n')
    monkeypatch.setenv('MODEL_GRADES_FEED', str(feed))
    data = mr.recompute(write=False)
    assert 'gemini-4-neon-session' not in data.get('feed_skipped', {})
    assert data['evidence']['builder']['gemini-4-neon-high']['feed']['laptop'] == {'n': 1, 'k': 1.0}
    assert data['bench']['builder']['gemini-4-neon-high']['feed']['laptop']['n'] == 1
    page = tmp_path / 'LEADERBOARD.md'
    monkeypatch.delenv('MODEL_PUBLIC_FEED', raising=False)
    mr.public(data, page)
    assert '| gemini-4-neon-high | everyday |' not in page.read_text()
    monkeypatch.setenv('MODEL_PUBLIC_FEED', '1')
    mr.public(data, page)
    assert '| gemini-4-neon-high | everyday | 1 | 0 | 0 |' in page.read_text()
    assert '| gemini-4-neon-high | bench | 1 | 0 | 0 |' in page.read_text()
    assert not mr.snapshot_rows(page)[4]
    assert mr.bootstrap(page)['roles']


def test_argon_is_never_ranked_in_any_role_even_with_graded_history(tmp_path, monkeypatch):
    monkeypatch.setattr(mr, 'LEDGER', tmp_path / 'ledger.jsonl')
    monkeypatch.delenv('RH_LAUNCH_RECEIPTS', raising=False)
    history = {role: {'google/gemini-4-argon-medium': {'n': 8, 'k': 8, 'days': {'a', 'b'}}} for role in mr.ROLES}
    monkeypatch.setattr(mr, 'evidence', lambda: history)
    data = mr.recompute(write=False)
    for role, order in data['roles'].items():
        assert not any('argon' in m for m in order), (role, order)


def test_a_bench_row_cannot_move_a_rank(tmp_path, monkeypatch):
    # Plants, known-answer reproductions and matched mini-tasks are smoke tests that a route works.
    monkeypatch.delenv('RH_LAUNCH_RECEIPTS', raising=False)
    ledger = tmp_path / 'ledger.jsonl'
    everyday = [mr.obs('receipt-result', 'job-%d' % i, 'anthropic/claude-opus-5.5', 'batch', 'held', '2026-11-19',
                       ['fixture'], 'everyday') for i in range(6)]
    ledger.write_text(''.join(json.dumps(r) + '\n' for r in everyday))
    monkeypatch.setattr(mr, 'LEDGER', ledger)
    before = mr.recompute(write=False)
    hydrogen = mr.canon('gemini-4-hydrogen-low')
    bench = [dict(mr.obs('receipt-review', 'plant-%d' % i, hydrogen, role, 'held', '2026-11-19', ['fixture'], 'plants'),
                  source='receipt-review') for i in range(50) for role in mr.ROLES]
    bench += [dict(mr.obs('known-answer', 'repro-%d' % i, 'anthropic/claude-opus-5.5', 'batch', 'overturned',
                          '2026-11-19', ['fixture'], 'bench'), bench=True) for i in range(50)]
    ledger.write_text(''.join(json.dumps(r) + '\n' for r in everyday + bench))
    after = mr.recompute(write=False)
    assert after['roles'] == before['roles'] and after['evidence'] == before['evidence']
    assert after['bench']['batch']['gemini-4-hydrogen-low']['n'] == 50


def test_no_role_serves_grok_4_7_over_4_6(monkeypatch):
    newer = mr.canon('x-ai/grok-4.7')
    monkeypatch.setattr(mr, 'evidence', lambda: {r: {newer: dict(n=50, k=50, days={'a', 'b'})} for r in mr.ROLES})
    monkeypatch.setattr(mr, 'bench_evidence', lambda: {})
    data = mr.recompute(write=False)
    assert all('grok' not in m for order in data['roles'].values() for m in order)


def sol_ledger(tmp_path, monkeypatch, old_n, new_n, new_held=None):
    monkeypatch.delenv('RH_LAUNCH_RECEIPTS', raising=False)
    ledger = tmp_path / 'ledger.jsonl'
    rows = [mr.obs('receipt-result', 'old-%d' % i, 'openai/gpt-6.1-sol', 'batch', 'held', '2026-11-1%d' % (i % 9),
                   ['fixture'], 'everyday') for i in range(old_n)]
    held = new_n if new_held is None else new_held
    rows += [mr.obs('receipt-result', 'new-%d' % i, 'openai/gpt-6.2-sol', 'batch', 'held' if i < held else 'overturned',
                    '2026-11-19', ['fixture'], 'everyday') for i in range(new_n)]
    ledger.write_text(''.join(json.dumps(r) + '\n' for r in rows))
    monkeypatch.setattr(mr, 'LEDGER', ledger)
    return mr.recompute(write=False)


def test_a_successor_ranks_on_its_predecessors_record_while_its_own_n_is_smaller(tmp_path, monkeypatch):
    # Ricardo 11-19: "6.2 should inherit the scores of 6.1 in the rank until we get a larger sample size."
    data = sol_ledger(tmp_path, monkeypatch, 25, 3, new_held=0)
    assert 'gpt-6.1-sol' not in data['roles']['batch'] and data['roles']['batch'][0] == 'gpt-6.2-sol'
    row = data['evidence']['batch']['gpt-6.2-sol']
    assert row['n'] == 3 and row['inherited'] == {'from': 'gpt-6.1-sol', 'n': 25, 'rate': 1.0}
    page = tmp_path / 'LEADERBOARD.md'
    mr.public(data, page)
    text = page.read_text()
    assert '| batch | gpt-6.2-sol | 1 | - |' in text  # routing still inherits
    assert 'inherited from' not in text  # public pass rates never inherit
    assert mr.bootstrap(page)['roles']['batch'][0] == 'gpt-6.2-sol'


def test_the_inheritance_drops_when_its_own_n_reaches_the_predecessors(tmp_path, monkeypatch):
    data = sol_ledger(tmp_path, monkeypatch, 6, 6, new_held=3)
    row = data['evidence']['batch']['gpt-6.2-sol']
    assert 'inherited' not in row and (row['n'], row['rate']) == (6, 0.5)
    # ranked on its own record now: a seed with no data does not pass it, and its 0.5 is what is shown
    page = tmp_path / 'LEADERBOARD.md'
    mr.public(data, page)
    assert '| batch | gpt-6.2-sol | 1 | - |' in page.read_text()


def test_there_is_no_inheritance_across_families():
    with pytest.raises(ValueError, match='across families'):
        mr.check_inherits({'anthropic/claude-sonnet-5.5': 'openai/gpt-6.1-sol'})
    e = {'openai/gpt-6.1-sol': {'n': 25, 'k': 25}}
    assert mr.effective('anthropic/claude-sonnet-5.5', e) == (0, 0, None)
    assert mr.effective('openai/gpt-6.2-sol', e) == (25, 25, 'openai/gpt-6.1-sol')
