"""published.py (11-30 cull): one outcome number per lane, and one alarm for work with nothing published."""
import datetime as dt
import json
from pathlib import Path
import runpy
import types

TOOL = Path(__file__).resolve().parents[1] / 'harness/tools/published/published.py'
NOW = dt.datetime(2026, 11, 30, 12, tzinfo=dt.timezone.utc)


def ago(hours):
    return (NOW - dt.timedelta(hours=hours)).isoformat()


def load(tmp_path, monkeypatch):
    root = tmp_path / 'rh'
    for lane in ('math', 'planets', 'math.m5-mirror-1127'):
        (root / 'lanes' / lane).mkdir(parents=True)
    (root / 'lanes/math/RESULTS.jsonl').write_text(json.dumps(dict(utc=ago(2))) + '\n' + json.dumps(dict(utc=ago(30))) + '\n')
    (root / 'lanes/math/IDEAS.jsonl').write_text(json.dumps(dict(id='a', event='close', result_path='/r', revised=ago(1))) + '\n'
                                                 + json.dumps(dict(id='b', event='close', closed_reason='no', revised=ago(1))) + '\n')
    (root / 'lanes/math.m5-mirror-1127/RESULTS.jsonl').write_text(json.dumps(dict(utc=ago(1))) + '\n')
    xlog = tmp_path / 'x.jsonl'
    xlog.write_text(json.dumps(dict(action='reply', utc=ago(3))) + '\n' + json.dumps(dict(action='like', utc=ago(3))) + '\n')
    runs = tmp_path / 'runs.jsonl'
    runs.write_text(json.dumps(dict(lane='planets', started_at=ago(2), purpose='')) + '\n')
    cfg = tmp_path / 'published.json'
    cfg.write_text(json.dumps(dict(login='me', repos={'lts': ['o/agents']})))
    for k, v in dict(RH_ROOT=root, RH_X_LOG=xlog, RH_MODEL_RUNS_LOG=runs, RSTACK_PUBLISHED_CONFIG=cfg,
                     RSTACK_STATE_DIR=tmp_path / 'state').items():
        monkeypatch.setenv(k, str(v))
    return runpy.run_path(str(TOOL))


def gh(argv, **kw):
    found = [{'repository': {'nameWithOwner': 'o/agents'}, 'number': 1},
             {'repository': {'nameWithOwner': 'x/other'}, 'number': 2}]
    return types.SimpleNamespace(returncode=0, stdout=json.dumps(found if '--created' in argv else []))


def test_one_number_per_lane_from_results_prs_and_posts(tmp_path, monkeypatch):
    m = load(tmp_path, monkeypatch)
    table = m['tally'](24, run=gh, now=NOW)
    assert table['math'] == {'results': 2} and table['lts'] == {'PRs': 1} and table['x'] == {'replies': 1}
    assert table['planets'] == {} and 'math.m5-mirror-1127' not in table
    assert m['line'](table).startswith('Published 24h: math 2 (results 2) · lts 1 (PRs 1) · x 1 (replies 1) · planets 0')


def test_work_with_nothing_published_pushes_general_once_per_6h(tmp_path, monkeypatch):
    m = load(tmp_path, monkeypatch)
    told = []
    assert m['alarm'](run=gh, now=NOW, tell=told.append) == ['planets']
    assert m['alarm'](run=gh, now=NOW + dt.timedelta(hours=1), tell=told.append) == []
    assert len(told) == 1 and 'planets' in told[0]


def shared_board(tmp_path, monkeypatch, receipt_age=2, field='created'):
    m = load(tmp_path, monkeypatch)
    repo = 'lefttosolve2/open-math-agents'
    (tmp_path / 'published.json').write_text(json.dumps(dict(login='me', repos={'lts': [repo]})))
    lanes = tmp_path / 'rh/lanes'
    (lanes / 'lts').mkdir()
    (lanes / 'problem-lists').mkdir()
    receipt = dict(utc=ago(receipt_age), kind='note', job='problem-lists-round',
                   link=f'https://github.com/{repo}/pull/188776')
    (lanes / 'problem-lists/RESULTS.jsonl').write_text(json.dumps(receipt) + '\n')
    (tmp_path / 'runs.jsonl').write_text(json.dumps(dict(lane='lts', started_at=ago(2))) + '\n')

    def search(argv, **kw):
        found = [{'repository': {'nameWithOwner': repo}, 'number': 188776}]
        return types.SimpleNamespace(returncode=0, stdout=json.dumps(found if f'--{field}' in argv else []))

    return m, search


def test_shared_board_pr_counts_only_for_the_receipt_lane(tmp_path, monkeypatch):
    m, search = shared_board(tmp_path, monkeypatch)
    table = m['tally'](24, run=search, now=NOW)
    assert (table['problem-lists'], table['lts']) == ({'results': 1}, {})
    told = []
    assert m['alarm'](run=search, now=NOW, tell=told.append) == ['lts']
    assert m['alarm'](run=search, now=NOW + dt.timedelta(hours=1), tell=told.append) == []
    assert len(told) == 1 and 'lane lts ' in told[0]


def test_created_and_merged_searches_count_the_same_pr_once(tmp_path, monkeypatch):
    m = load(tmp_path, monkeypatch)

    def overlap(argv, **kw):
        return gh(['--created'], **kw)

    assert m['tally'](24, run=overlap, now=NOW)['lts'] == {'PRs': 1}


def test_shared_board_receipt_counts_when_github_is_unavailable(tmp_path, monkeypatch):
    m, _ = shared_board(tmp_path, monkeypatch)

    def unavailable(argv, **kw):
        raise FileNotFoundError('gh')

    table = m['tally'](24, run=unavailable, now=NOW)
    assert (table['problem-lists'], table['lts']) == ({'results': 1}, {})


def test_old_receipt_attributes_a_recent_merge_without_adding_a_result(tmp_path, monkeypatch):
    m, search = shared_board(tmp_path, monkeypatch, receipt_age=12, field='merged')
    six = m['tally'](6, run=search, now=NOW)
    assert (six['problem-lists'], six['lts']) == ({'PRs': 1}, {})
    day = m['tally'](24, run=search, now=NOW)
    assert (day['problem-lists'], day['lts']) == ({'results': 1}, {})
