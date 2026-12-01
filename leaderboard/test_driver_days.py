"""12-01 (Ricardo via general and ideas): one driver-day grade per lane per day, for the model that drove it,
scored on outcomes; it reaches the grades feed as an everyday row with role `driver`."""
import datetime as dt
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'harness')]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


dd = load('driver_days', 'driver_days.py')
gf = load('grades_feed_dd', 'grades_feed.py')
DAY = dt.date(2026, 11, 30)
OPUS, NEON = 'anthropic/claude-opus-5.5', 'google/gemini-4-neon-high'


def at(hour):
    return dt.datetime(2026, 11, 30, hour, tzinfo=dt.timezone.utc)


def test_verdicts_follow_outcomes_and_an_idle_day_is_void():
    assert dd.grade('math', DAY, [(at(9), OPUS)], [(at(10), 1, None, 'referee HOLDS: x')])[OPUS][0] == 'pass'
    assert dd.grade('math', DAY, [(at(9), OPUS)], [(at(10), 1, None, 'a'), (at(11), -1, None, 'b')])[OPUS][0] == 'partial'
    assert dd.grade('math', DAY, [(at(9), OPUS)], [(at(10), -1, None, 'referee FAILS: y')])[OPUS][0] == 'fail'
    assert dd.grade('math', DAY, [(at(9), OPUS)], [])[OPUS][0].startswith('void:')
    assert dd.grade('math', DAY, [], [(at(10), 1, None, 'a')]) == {}       # nobody drove: no row


def test_two_drivers_in_a_day_each_get_their_own_outcomes():
    turns = [(at(2), NEON), (at(3), NEON), (at(20), OPUS)]
    found = [(at(3), 1, None, 'referee HOLDS: early'), (at(21), -1, None, 'referee FAILS: late'),
             (at(4), -1, NEON, 'Ricardo correction: named model')]
    out = dd.grade('math', DAY, turns, found)
    assert out[NEON][0] == 'partial' and out[OPUS][0] == 'fail'


def test_outcomes_read_results_ideas_github_and_corrections(tmp_path, monkeypatch):
    monkeypatch.setattr(dd, 'ROOT', tmp_path)
    lane = tmp_path / 'lanes/math'; lane.mkdir(parents=True)
    rows = [dict(utc='2026-11-30T10:00:00Z', kind='value', what='bound', referee='HOLDS (Astra)'),
            dict(utc='2026-11-30T11:00:00Z', kind='value', what='other', referee='FAILS'),
            dict(utc='2026-11-30T12:00:00Z', kind='correction', what='retract the bound', referee='NONE'),
            dict(utc='2026-11-29T10:00:00Z', kind='value', what='yesterday', referee='HOLDS'),
            dict(utc='2026-11-30T13:00:00Z', kind='note', what='no referee', referee='NONE')]
    (lane / 'RESULTS.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
    (lane / 'IDEAS.jsonl').write_text(json.dumps(dict(event='result', id='i1', revised='2026-11-30T14:00:00Z',
                                                      result_path='r.md')) + '\n')
    github = [(at(15), 'math', 'teorth/optimizationproblems#501 merged'), (at(15), 'planets', 'x#1 merged')]
    fixes = [dict(utc='2026-11-30T16:00:00Z', lane='math', model='claude-opus-5-5', what='wrong margin')]
    found = dd.outcomes('math', DAY, github, fixes)
    signs = sorted((s, t.split(':')[0]) for _, s, _, t in found)
    assert signs == [(-1, 'Ricardo correction'), (-1, 'referee FAILS'), (-1, 'retraction'),
                     (1, 'idea result'), (1, 'referee HOLDS'), (1, 'teorth/optimizationproblems#501 merged')]
    assert [m for _, _, m, t in found if t.startswith('Ricardo')] == [OPUS]


class Gh:
    def __init__(self, answers):
        self.answers = answers

    def __call__(self, argv, **kw):
        key = ' '.join(argv[1:4])
        out = next((v for k, v in self.answers.items() if key.startswith(k)), [])
        return type('R', (), dict(returncode=0, stdout=json.dumps(out)))()


def test_github_counts_merged_prs_and_answers_by_someone_else_only():
    repos = {'a/x': 'math', 'b/y': 'open-source'}
    run = Gh({'search prs --author': [dict(repository=dict(nameWithOwner='a/X'), number=1, closedAt='2026-11-30T09:00:00Z')],
              'search issues --author': [dict(repository=dict(nameWithOwner='b/y'), number=2),
                                         dict(repository=dict(nameWithOwner='b/y'), number=3),
                                         dict(repository=dict(nameWithOwner='c/z'), number=4)],
              'api repos/b/y/issues/2/comments': [dict(user=dict(login='maintainer'), created_at='2026-11-30T12:00:00Z')],
              'api repos/b/y/issues/3/comments': [dict(user=dict(login='rpinho'), created_at='2026-11-30T12:00:00Z'),
                                                 dict(user=dict(login='codecov[bot]'), created_at='2026-11-30T12:00:00Z')]})
    out = dd.github_outcomes('2026-11-30', '2026-11-30', repos, run)
    assert sorted(t for _, _, t in out) == ['a/X#1 merged', 'b/y#2 answered']


def test_an_unreadable_github_grades_nothing_rather_than_empty_days():
    """12-01: a rate-limited search read as 'no outcomes' turned two pass days into void."""
    failed = lambda argv, **kw: type('R', (), dict(returncode=1, stdout=''))()
    assert dd.github_outcomes('2026-11-29', '2026-11-30', {'a/x': 'math'}, failed) is None


def test_an_earlier_answer_counts_on_its_own_day_even_after_a_later_update():
    run = Gh({'search prs --author': [],
              'search issues --author': [dict(repository=dict(nameWithOwner='b/y'), number=2)],
              'api repos/b/y/issues/2/comments': [dict(user=dict(login='m'), created_at='2026-11-29T12:00:00Z'),
                                                 dict(user=dict(login='m'), created_at='2026-12-01T12:00:00Z')]})
    out = dd.github_outcomes('2026-11-29', '2026-11-30', {'b/y': 'math'}, run)
    assert [(w.date().isoformat(), t) for w, _, t in out] == [('2026-11-29', 'b/y#2 answered')]


def test_a_driver_day_reaches_the_feed_as_an_everyday_driver_row(tmp_path, monkeypatch):
    monkeypatch.setenv('RH_MODEL_RUNS_LOG', str(tmp_path / 'model-runs.jsonl'))
    monkeypatch.setenv('RH_EVERYDAY_GRADES', str(tmp_path / 'everyday-grades.jsonl'))
    pair = [(dict(run_id='driverday-1', utc='2026-11-30T23:59:00+00:00', job='driver-day/math/2026-11-30',
                  lane='math', model=OPUS, effort='as run', role='driver', backend='driver-day', rc=None,
                  purpose='driver-day'),
             dd.run_records.grade_fields('driverday-1', 'driver-day/math/2026-11-30', OPUS, 'driver', 'pass', 'r'))]
    monkeypatch.setattr(dd, 'rows_for', lambda days: pair)
    assert dd.main(['--since', '2026-11-30']) == 0
    assert dd.main(['--since', '2026-11-30']) == 0                   # rerun: nothing appended twice
    grades = [json.loads(l) for l in (tmp_path / 'everyday-grades.jsonl').read_text().splitlines()]
    assert len(grades) == 1 and grades[0]['role'] == 'driver'
    assert gf.ROLE_MAP['driver'] == 'driver'
    row = dict(date='2026-11-30', machine='mini', model=OPUS, task_class='everyday', role='driver', verdict='pass',
               harness_fail='0')
    assert gf.role_for(row) == 'driver' and gf.counts(row) == ('everyday', 1.0)


def test_the_feed_says_what_graded_tasks_count(tmp_path):
    tsv = tmp_path / 'g.tsv'
    tsv.write_text(gf.tsv([dict(date='2026-11-30', machine='mini', model=OPUS, task_class='everyday', role='driver',
                                verdict='pass', harness_fail='0')]))
    md = gf.stage(tsv, tmp_path / 'staging', 'mini', 'laptop')
    front = md.read_text().split('\n---', 1)[0]
    assert 'definition: graded tasks = delegated jobs + driver-days' in front
