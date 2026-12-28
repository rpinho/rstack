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
    assert dd.grade([(at(9), OPUS)], [(at(10), 1, None, 'referee HOLDS: x')])[OPUS][0] == 'pass'
    assert dd.grade([(at(9), OPUS)], [(at(10), 1, None, 'a'), (at(11), -1, None, 'b')])[OPUS][0] == 'partial'
    assert dd.grade([(at(9), OPUS)], [(at(10), -1, None, 'referee FAILS: y')])[OPUS][0] == 'fail'
    assert dd.grade([(at(9), OPUS)], [])[OPUS][0].startswith('void:')
    assert dd.grade([], [(at(10), 1, None, 'a')]) == {}           # nobody drove and no model named: no row


def test_an_outcome_naming_its_model_makes_a_row_on_a_quiet_day():
    assert dd.grade([], [(at(10), 1, OPUS, 'a/x#1 merged')]) == {OPUS: ('pass', '1 positive, 0 negative: a/x#1 merged')}


def test_two_drivers_in_a_day_each_get_their_own_outcomes():
    turns = [(at(2), NEON), (at(3), NEON), (at(20), OPUS)]
    found = [(at(3), 1, None, 'referee HOLDS: early'), (at(21), -1, None, 'referee FAILS: late'),
             (at(4), -1, NEON, 'Ricardo correction: named model')]
    out = dd.grade(turns, found)
    assert out[NEON][0] == 'partial' and out[OPUS][0] == 'fail'


def lanes_fixture(tmp_path, monkeypatch):
    monkeypatch.setattr(dd, 'ROOT', tmp_path)
    for lane in ('math', 'open-source'):
        (tmp_path / 'lanes' / lane).mkdir(parents=True)
    (tmp_path / 'lanes/REGISTRY.json').write_text(json.dumps({'lanes': {
        'math': {'status': 'active', 'sessions': ['math']},
        'open-source': {'status': 'active', 'sessions': ['open-source', 'bio'], 'aliases': ['bio']}}}))
    (tmp_path / 'lanes/bio').mkdir()
    return dd.units(live=[('claude-ideas', '/w/ideas'), ('claude-math', '/w/math'), ('agy-math', '/w/math')])


def test_units_are_registry_lanes_plus_claude_sessions_that_drive_no_lane(tmp_path, monkeypatch):
    units = lanes_fixture(tmp_path, monkeypatch)
    assert sorted(units) == ['ideas', 'math', 'open-source']          # bio is open-source's alias
    dirs = dd.transcript_dirs(units, [('claude-ideas', '/w/ideas'), ('claude-harness', '/w/repo')])
    assert dirs[dd.encode('/w/ideas')] == 'ideas' and dd.encode('/w/repo') not in dirs


def test_outcomes_read_results_ideas_github_and_corrections(tmp_path, monkeypatch):
    units = lanes_fixture(tmp_path, monkeypatch)
    lane = tmp_path / 'lanes/math'
    rows = [dict(utc='2026-11-30T10:00:00Z', kind='value', what='bound', referee='HOLDS (Astra)'),
            dict(utc='2026-11-30T11:00:00Z', kind='value', what='other', referee='FAILS'),
            dict(utc='2026-11-30T12:00:00Z', kind='correction', what='retract the bound', referee='NONE'),
            dict(utc='2026-11-29T10:00:00Z', kind='value', what='yesterday', referee='HOLDS'),
            dict(utc='2026-11-30T13:00:00Z', kind='note', what='no referee', referee='NONE')]
    (lane / 'RESULTS.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
    github = [(at(15), 'teorth/optimizationproblems', 501, 'teorth/optimizationproblems#501 merged')]
    credit = {('teorth/optimizationproblems', 501): ('math', None)}
    fixes = [dict(utc='2026-11-30T16:00:00Z', lane='math', model='claude-opus-5-5', what='wrong margin')]
    found = dd.outcomes(units, [DAY], github, credit, fixes)[('math', DAY)]
    signs = sorted((s, t.split(':')[0]) for _, s, _, t in found)
    assert signs == [(-1, 'Ricardo correction'), (-1, 'referee FAILS'), (-1, 'retraction'),
                     (1, 'referee HOLDS'), (1, 'teorth/optimizationproblems#501 merged')]
    assert [m for _, _, m, t in found if t.startswith('Ricardo')] == [OPUS]


def test_an_idea_result_goes_to_the_session_that_recorded_it_not_the_jobs_producer(tmp_path, monkeypatch):
    """12-01 ideas: Neon produced ideas_bioplm_1130 (graded as its own job); the ideas session, on Opus, recorded
    the result in open-source. Old events name no recorder: a bookmark idea's result is the ideas session's."""
    units = lanes_fixture(tmp_path, monkeypatch)
    events = [dict(event='result', id='3b10bd8c', revised='2026-11-30T22:30:08Z', session='digest',
                   result_path='/x/ideas_1130/bioplm/REPORT.md'),
              dict(event='result', id='new', revised='2026-11-30T22:40:00Z', recorded_session='claude-ideas',
                   recorded_by='claude-opus-5-5', result_path='/x/r.md'),
              dict(event='result', id='lane', revised='2026-11-30T23:00:00Z', session='math', result_path='/x/m.md'),
              # 12-01 ideas: a digest idea the lane tested itself stays the lane's
              dict(event='result', id='ivanov', revised='2026-11-30T02:14:36Z', session='digest',
                   result_path='/x/math_wave_1030/ivanov/REPORT.md')]
    (tmp_path / 'lanes/open-source/IDEAS.jsonl').write_text(''.join(json.dumps(e) + '\n' for e in events))
    found = dd.outcomes(units, [DAY], [], {}, [])
    assert [t for _, _, _, t in found[('ideas', DAY)]] == ['idea result (open-source): 3b10bd8c',
                                                            'idea result (open-source): new']
    assert [m for _, _, m, _ in found[('ideas', DAY)]] == [None, OPUS]
    assert sorted(t for _, _, _, t in found[('open-source', DAY)]) == ['idea result (open-source): ivanov',
                                                                         'idea result (open-source): lane']


def test_a_github_item_goes_to_the_unit_whose_transcripts_mention_it(tmp_path, monkeypatch):
    """12-01 ideas: its merged unsolved-science PR counted nowhere because ideas is not a lane."""
    units = lanes_fixture(tmp_path, monkeypatch)
    github = [(at(21), 'Okidoki9903/unsolved-science', 2710, 'Okidoki9903/unsolved-science#2710 merged'),
              (at(19), 'other/repo', 5, 'other/repo#5 answered')]
    credit = {('Okidoki9903/unsolved-science', 2710): ('ideas', OPUS)}
    found = dd.outcomes(units, [DAY], github, credit, [])
    assert found[('ideas', DAY)] == [(at(21), 1, OPUS, 'Okidoki9903/unsolved-science#2710 merged')]
    assert ('math', DAY) not in found and ('open-source', DAY) not in found    # unmapped repo: dropped


class Gh:
    def __init__(self, answers):
        self.answers = answers

    def __call__(self, argv, **kw):
        key = ' '.join(argv[1:4])
        out = next((v for k, v in self.answers.items() if key.startswith(k)), [])
        return type('R', (), dict(returncode=0, stdout=json.dumps(out)))()


def test_github_counts_merged_prs_and_answers_by_someone_else_only():
    run = Gh({'search prs --author': [dict(repository=dict(nameWithOwner='a/X'), number=1, closedAt='2026-11-30T09:00:00Z')],
              'search issues --author': [dict(repository=dict(nameWithOwner='b/y'), number=2),
                                         dict(repository=dict(nameWithOwner='b/y'), number=3),
                                         dict(repository=dict(nameWithOwner='c/z'), number=4)],
              'api repos/b/y/issues/2/comments': [dict(user=dict(login='maintainer'), created_at='2026-11-30T12:00:00Z')],
              'api repos/b/y/issues/3/comments': [dict(user=dict(login='rpinho'), created_at='2026-11-30T12:00:00Z'),
                                                 dict(user=dict(login='codecov[bot]'), created_at='2026-11-30T12:00:00Z')]})
    out = dd.github_items('2026-11-30', '2026-11-30', run)
    assert sorted(t for _, _, _, t in out if not t.startswith('c/')) == ['a/X#1 merged', 'b/y#2 answered']


def test_an_unreadable_github_grades_nothing_rather_than_empty_days():
    """12-01: a rate-limited search read as 'no outcomes' turned two pass days into void."""
    failed = lambda argv, **kw: type('R', (), dict(returncode=1, stdout=''))()
    assert dd.github_items('2026-11-29', '2026-11-30', failed) is None


def test_an_earlier_answer_counts_on_its_own_day_even_after_a_later_update():
    run = Gh({'search prs --author': [],
              'search issues --author': [dict(repository=dict(nameWithOwner='b/y'), number=2)],
              'api repos/b/y/issues/2/comments': [dict(user=dict(login='m'), created_at='2026-11-29T12:00:00Z'),
                                                 dict(user=dict(login='m'), created_at='2026-12-01T12:00:00Z')]})
    out = dd.github_items('2026-11-29', '2026-11-30', run)
    assert [(w.date().isoformat(), t) for w, _, _, t in out] == [('2026-11-29', 'b/y#2 answered')]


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


def test_transcript_turns_and_item_mentions_are_read_from_the_units_own_transcripts(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setattr(dd, 'REMOTE', '')
    work = tmp_path / 'w/ideas'
    project = tmp_path / '.claude/projects' / dd.encode(work)
    project.mkdir(parents=True)
    turn = {'type': 'assistant', 'timestamp': '2026-11-30T21:00:00.000Z',
            'message': {'model': 'claude-opus-5-5', 'content': [{'type': 'text', 'text':
                        'Opened https://github.com/Okidoki9903/unsolved-science/pull/2710 and saw #27101 too'}]}}
    (project / 's.jsonl').write_text(json.dumps(turn, separators=(',', ':')) + '\n')
    dirs = {dd.encode(work): 'ideas'}
    turns, file_model = dd.claude_turns(dirs, DAY)
    assert turns[('ideas', DAY)] == [(at(21), OPUS)]
    items = [(at(21), 'Okidoki9903/unsolved-science', 2710, 'merged'), (at(21), 'Okidoki9903/unsolved-science', 271, 'x')]
    credit = dd.mentions(items, dirs, DAY, file_model)
    assert credit == {('Okidoki9903/unsolved-science', 2710): ('ideas', OPUS)}       # #271 is not #2710


def test_a_regrade_voids_a_row_it_no_longer_finds(tmp_path, monkeypatch):
    monkeypatch.setenv('RH_MODEL_RUNS_LOG', str(tmp_path / 'model-runs.jsonl'))

    def pair(model, ident):
        run = dict(run_id=ident, utc='2026-11-30T23:59:00+00:00', job='driver-day/open-source/2026-11-30',
                   lane='open-source', model=model, effort='as run', role='driver', backend='driver-day', rc=None,
                   purpose='driver-day')
        return run, dd.run_records.grade_fields(ident, run['job'], model, 'driver', 'pass', 'idea result')
    monkeypatch.setattr(dd, 'rows_for', lambda days: [pair(NEON, 'driverday-neon'), pair(OPUS, 'driverday-opus')])
    assert dd.main(['--since', '2026-11-30']) == 0
    monkeypatch.setattr(dd, 'rows_for', lambda days: [pair(OPUS, 'driverday-opus')])
    assert dd.main(['--since', '2026-11-30']) == 0
    assert dd.main(['--since', '2026-11-30']) == 0
    grades = [json.loads(l) for l in (tmp_path / 'everyday-grades.jsonl').read_text().splitlines()]
    assert [(g['run_id'], g['grade']) for g in grades] == [('driverday-neon', 'pass'), ('driverday-opus', 'pass'),
                                                            ('driverday-neon', 'void: regraded away')]


def test_show_prints_the_stored_rows_of_one_unit_without_regrading(tmp_path, monkeypatch, capsys):
    """12-01 ideas: a dry run printed nothing (it takes minutes) and the ledger path was nowhere in --help."""
    monkeypatch.setenv('RH_MODEL_RUNS_LOG', str(tmp_path / 'model-runs.jsonl'))
    rows = []
    for unit, ident in (('ideas', 'driverday-a'), ('math', 'driverday-b')):
        run = dict(run_id=ident, utc='2026-11-30T23:59:00+00:00', job='driver-day/{}/2026-11-30'.format(unit),
                   lane=unit, model=OPUS, effort='as run', role='driver', backend='driver-day', rc=None,
                   purpose='driver-day')
        rows.append((run, dd.run_records.grade_fields(ident, run['job'], OPUS, 'driver', 'pass', 'r ' + unit)))
    monkeypatch.setattr(dd, 'rows_for', lambda days: rows)
    assert dd.main(['--since', '2026-11-30']) == 0
    capsys.readouterr()
    monkeypatch.setattr(dd, 'rows_for', lambda days: (_ for _ in ()).throw(AssertionError('regraded')))
    assert dd.main(['--show', 'ideas']) == 0
    out = capsys.readouterr()
    assert out.out == '2026-11-30\tideas\t{}\tpass\tr ideas\n'.format(OPUS) and '1 driver-day row(s) for ideas' in out.err
    try:
        dd.main(['--help'])
    except SystemExit:
        pass
    assert str(tmp_path / 'everyday-grades.jsonl') in capsys.readouterr().out


def test_codex_turns_and_verified_idea_recorder_prevent_misattributed_recorded_by(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setattr(dd, 'REMOTE', '')
    work = tmp_path / 'w/ideas'
    rollout = tmp_path / '.codex/sessions/2026/11/30'
    rollout.mkdir(parents=True)
    (rollout / 'rollout-2026-11-30T10-00-00-abc.jsonl').write_text(
        json.dumps({'type': 'turn_context', 'timestamp': '2026-11-30T22:30:00.000Z',
                    'payload': {'cwd': str(work), 'model': 'gpt-6.2-sol'}}, separators=(',', ':')) + '\n'
    )
    dirs = {dd.encode(work): 'ideas'}
    turns = dd.codex_turns(dirs, DAY)
    assert turns[('ideas', DAY)] == [(dt.datetime(2026, 11, 30, 22, 30, tzinfo=dt.timezone.utc), 'openai/gpt-6.2-sol')]
    units = lanes_fixture(tmp_path, monkeypatch)
    (tmp_path / 'lanes/open-source/IDEAS.jsonl').write_text(json.dumps(dict(
        event='result', id='bad1', revised='2026-11-30T22:40:00Z', recorded_session='codex-ideas',
        recorded_by='gpt-6.3-astra', result_path='/x/r.md')) + '\n')
    found = dd.outcomes(units, [DAY], [], {}, [], turns=turns)
    assert found[('ideas', DAY)][0][2] == 'openai/gpt-6.2-sol'
