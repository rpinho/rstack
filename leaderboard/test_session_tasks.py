import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import session_tasks as st  # noqa: E402

D = dt.date(2026, 12, 1)
DIRS = {'-home-user-lanes-math': 'math'}
F = './-home-user-lanes-math/s1.jsonl'


def a(t, aid, st_, model='claude-opus-5-5', p='Referee the proof', ty='general-purpose', err=False):
    return ('local', dict(k='a', f=F, t='2026-12-01T{}:00Z'.format(t), aid=aid, st=st_, m=model, ty=ty, p=p, err=err))


def n(t, aid, st_):
    return ('local', dict(k='n', f=F, t='2026-12-01T{}:00Z'.format(t), aid=aid, st=st_))


def grade(rows, fixes=()):
    st.dd.corrections = lambda: list(fixes)
    return {u['ident'][2]: (u['verdict'], u['model'], u['unit'], u['role'])
            for u in st.tasks(rows, DIRS, D, D + dt.timedelta(days=1))}


def test_completed_failed_stopped_and_background_outcomes():
    got = grade([a('10:00', 'x1', 'completed'), a('10:01', 'x2', 'async_launched', p='Other task'),
                 n('10:30', 'x2', 'completed'), a('10:02', 'x3', 'async_launched', p='Third'), n('10:40', 'x3', 'failed'),
                 a('10:03', 'x4', 'async_launched', p='Fourth'), n('10:50', 'x4', 'killed'),
                 a('10:04', 'x5', 'async_launched', p='Fifth'),
                 a('10:05', 'x6', 'completed', model='claude-haiku-5-5', ty='web-fetch', p='Fetch')])
    assert got['x1'][:3] == ('pass', st.canon('claude-opus-5-5'), 'math')
    assert got['x2'][0] == 'pass' and got['x3'][0] == 'fail'
    assert got['x4'][0].startswith('void') and got['x5'][0].startswith('void')
    assert got['x6'][3] == 'mechanical'


def test_a_task_dispatched_again_fails_and_the_retry_is_graded_on_its_own():
    got = grade([a('10:00', 'x1', 'completed'), a('11:00', 'x2', 'completed')])
    assert got['x1'][0] == 'fail' and got['x2'][0] == 'pass'


def test_a_correction_fails_the_latest_task_of_that_model_in_that_lane():
    fixes = [dict(lane='math', model='claude-opus-5-5', utc='2026-12-01T12:00:00Z', what='wrong bound')]
    got = grade([a('09:00', 'x1', 'completed', p='A'), a('10:00', 'x2', 'completed', p='B'),
                 a('10:30', 'x3', 'completed', model='claude-sonnet-5-5', p='C')], fixes)
    assert got['x1'][0] == 'pass' and got['x2'][0] == 'fail' and got['x3'][0] == 'pass'


def test_days_outside_the_window_are_left_out():
    rows = [('local', dict(k='a', f=F, t='2026-11-20T10:00:00Z', aid='old', st='completed', m='claude-opus-5-5'))]
    assert grade(rows) == {}
