"""Lean proves what was written, not what was asked (11-28): a math lane's result needs a verbatim SOURCE.md and a
current PASS from a referee of another family. log-result and the publish gate refuse without it."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'harness'))
import statement_fidelity as sf  # noqa: E402
import verification  # noqa: E402


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


lr = load('lr_fidelity', 'harness/tools/lane-yield/log_result.py')
eq = load('eq_fidelity', 'harness/tools/equivalence.py')
SOURCE = ('# Source\nSource URL: https://arxiv.org/abs/2601.00001\nVersion: arXiv v2, retrieved 2026-11-28\n'
          'Locator: Theorem 1.3, p. 4\n\n## Statement (verbatim)\n> For every n >= 3 and all reals x, f(n, x) <= 2.\n')
STATEMENT = 'theorem t (n : Nat) (h : 3 <= n) (x : Real) : f n x <= 2 := by sorry\n'
ARGS = ['--new', 'yes', '--kind', 'value', '--what', 'a bound', '--link', 'https://github.com/t/p/pull/9',
        '--referee', 'NONE']


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setenv('RSTACK_STATE_DIR', str(tmp_path / 'state'))


def lane(tmp_path, name='math'):
    d = tmp_path / 'lanes' / name
    d.mkdir(parents=True)
    (d / 'RESULTS.jsonl').touch()
    return d


def result(tmp_path, verdict='PASS', referee='claude-opus-5', producer='gpt-6.2-astra', source=True):
    d = tmp_path / 'res'
    d.mkdir(exist_ok=True)
    (d / 'STATEMENT.md').write_text(STATEMENT)
    if source:
        (d / 'SOURCE.md').write_text(SOURCE)
        eq.write(d, d / 'STATEMENT.md', producer, referee, verdict, [] if verdict == 'PASS' else ['n >= 3 became n >= 5'])
    return d


def log(lane_dir, res, *extra):
    rc = lr.main(['--ledger', str(lane_dir / 'RESULTS.jsonl'), *ARGS, '--statement-dir', str(res), *extra])
    return rc, [l for l in (lane_dir / 'RESULTS.jsonl').read_text().splitlines() if l]


def test_no_source_is_refused(tmp_path, capsys):
    res = result(tmp_path, source=False)
    rc, rows = log(lane(tmp_path), res)
    assert rc == 2 and rows == [] and 'SOURCE.md' in capsys.readouterr().err


def test_source_without_a_pass_is_refused(tmp_path, capsys):
    res = result(tmp_path)
    (res / 'EQUIVALENCE.json').unlink()
    rc, rows = log(lane(tmp_path), res)
    assert rc == 2 and rows == [] and 'EQUIVALENCE.json' in capsys.readouterr().err


def test_a_fail_is_refused_and_names_the_mismatch(tmp_path, capsys):
    rc, rows = log(lane(tmp_path), result(tmp_path, verdict='FAIL'))
    assert rc == 2 and rows == [] and 'n >= 3 became n >= 5' in capsys.readouterr().err


def test_a_stale_pass_is_refused(tmp_path, capsys):
    res = result(tmp_path)
    (res / 'SOURCE.md').write_text(SOURCE.replace('n >= 3', 'n >= 2'))
    rc, rows = log(lane(tmp_path), res)
    assert rc == 2 and rows == [] and 'different SOURCE.md' in capsys.readouterr().err
    res = result(tmp_path)
    (res / 'STATEMENT.md').write_text(STATEMENT.replace('3 <= n', '5 <= n'))
    assert log(lane(tmp_path, 'math2'), res)[0] == 2


def test_a_same_family_pass_is_refused(tmp_path, capsys):
    rc, rows = log(lane(tmp_path), result(tmp_path, referee='gpt-5.5'))
    assert rc == 2 and rows == [] and 'same family' in capsys.readouterr().err


def test_a_valid_pass_is_accepted(tmp_path):
    rc, rows = log(lane(tmp_path), result(tmp_path))
    assert rc == 0 and len(rows) == 1
    assert eq.sf.check(tmp_path / 'res') == ([], [])


def test_the_equivalence_file_records_both_models_and_hashes(tmp_path):
    row = json.loads((result(tmp_path) / 'EQUIVALENCE.json').read_text())
    assert (row['referee_family'], row['producer_family']) == ('anthropic', 'openai')
    assert row['source_sha256'] == sf.sha256(tmp_path / 'res/SOURCE.md') and len(row['statement_sha256']) == 64 and row['utc']


def test_a_math_result_with_no_dir_asks_for_one(tmp_path, capsys):
    ld = lane(tmp_path)
    assert lr.main(['--ledger', str(ld / 'RESULTS.jsonl'), *ARGS]) == 2
    assert '--statement-dir' in capsys.readouterr().err


def test_a_non_math_lane_is_unaffected(tmp_path):
    rc, rows = log(lane(tmp_path, 'friends'), result(tmp_path, source=False))
    assert rc == 0 and len(rows) == 1


def test_a_checker_lane_still_needs_it(tmp_path):
    ld = lane(tmp_path)
    (ld / 'SWEEP.toml').write_text('checker = "lean-ci"\n')
    assert log(ld, result(tmp_path, source=False))[0] == 2


def test_source_statement_flag_makes_any_lane_a_math_lane(tmp_path):
    ld = lane(tmp_path, 'golf')
    (ld / 'SWEEP.toml').write_text('source_statement = true\n')
    assert log(ld, result(tmp_path, source=False))[0] == 2


def test_an_unreadable_equivalence_file_fails_open_with_a_warning(tmp_path, capsys):
    res = result(tmp_path)
    (res / 'EQUIVALENCE.json').write_text('{not json')
    rc, rows = log(lane(tmp_path), res)
    assert rc == 0 and len(rows) == 1 and 'WARNING (fail-open' in capsys.readouterr().err


def test_a_non_claim_row_is_not_gated(tmp_path):
    rc = lr.main(['--ledger', str(lane(tmp_path) / 'RESULTS.jsonl'), '--new', 'no', '--kind', 'note',
                  '--what', 'x', '--link', 'x', '--referee', 'NONE'])
    assert rc == 0


def test_source_needs_url_version_date_locator_and_a_quote():
    assert sf.source_errors(SOURCE) == []
    assert len(sf.source_errors('Source URL: arXiv\nVersion: v2\n')) == 4


def test_publication_gate_checks_the_result_dir(tmp_path):
    res = result(tmp_path)
    body = res / 'PR.md'
    body.write_text('A bound.\n')
    assert verification.publication_errors(str(body)) == []
    (res / 'SOURCE.md').write_text(SOURCE + 'edited\n')
    assert any('statement-fidelity' in e for e in verification.publication_errors(str(body)))


def test_publication_under_a_math_lane_demands_a_source(tmp_path):
    claim = lane(tmp_path) / 'claims' / 'c1'
    claim.mkdir(parents=True)
    (claim / 'PR.md').write_text('A bound.\n')
    assert any('SOURCE.md' in e for e in verification.publication_errors(str(claim / 'PR.md')))


def test_referee_answer_parsing():
    assert eq.judge('PASS\nsame statement') == ('PASS', ['same statement'])
    assert eq.judge('FAIL\n- n range narrower\n- extra hypothesis') == ('FAIL', ['n range narrower', 'extra hypothesis'])
    assert eq.judge('I think it is fine')[0] == 'FAIL'


def test_an_instance_scope_asks_the_scoped_question_and_labels_the_logged_row(tmp_path, monkeypatch):
    """11-29 (math, PR(C4,K9)=26): one case of a stated conjecture always FAILed "same as A or stronger". A scoped run
    asks whether B is exactly that instance of A, records the scope, and log-result labels the row with it."""
    import auto_grade
    import worker_models
    asked = {}
    monkeypatch.setattr(worker_models, 'select', lambda *a, **k: {'model': 'claude-opus-5', 'executor': 'claude'})
    def ask(pick, prompt, workdir, job):
        asked['prompt'] = prompt
        return 'PASS\nB is A at t=9', 0
    monkeypatch.setattr(auto_grade, 'ask', ask)
    d = tmp_path / 'res'
    d.mkdir()
    (d / 'SOURCE.md').write_text(SOURCE)
    (d / 'STATEMENT.md').write_text(STATEMENT)
    row = eq.run(d, d / 'STATEMENT.md', 'gpt-6.2-astra', scope='instance')
    assert row['scope'] == 'instance' and row['verdict'] == 'PASS'
    assert 'ONE INSTANCE of A' in asked['prompt'] and 'at least as strong' not in asked['prompt']
    rc, rows = log(lane(tmp_path), d)
    assert rc == 0 and json.loads(rows[-1])['statement_scope'] == 'instance'
    with pytest.raises(ValueError):
        eq.run(d, d / 'STATEMENT.md', 'gpt-6.2-astra', scope='vibes')


def test_an_equivalent_pass_logs_no_scope_label(tmp_path):
    rc, rows = log(lane(tmp_path), result(tmp_path))
    assert rc == 0 and 'statement_scope' not in json.loads(rows[-1])


def test_a_statement_too_long_to_show_whole_is_refused_before_the_referee_runs(tmp_path, monkeypatch):
    """A verdict on the first 12,000 characters would say nothing about the rest."""
    import auto_grade
    import worker_models as wm
    d = result(tmp_path)
    monkeypatch.setattr(wm, 'select', lambda *_, **__: dict(model='claude-opus-5-6', executor='claude'))
    monkeypatch.setattr(auto_grade, 'ask', lambda *_: pytest.fail('the referee ran on a cut statement'))
    statement = tmp_path / 'long.lean'
    statement.write_text('x' * (eq.LIMIT + 1))
    with pytest.raises(ValueError, match='long.lean is 12001 characters'):
        eq.run(d, statement, 'gpt-6.2-sol')
