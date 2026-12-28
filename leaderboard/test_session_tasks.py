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


def test_job_slice_majority_model_overrides_resolved_model_without_leaking_followup_switch():
    rows = [
        ('local', dict(k='a', f=F, t='2026-12-01T10:00:00Z', aid='x1', st='async_launched', m='claude-opus-5-5',
                       ty='general-purpose', p='Job 1', err=False)),
        ('local', dict(k='n', f=F, t='2026-12-01T10:15:00Z', aid='x1', st='completed')),
        ('local', dict(k='s', f=F, t='2026-12-01T10:16:00Z', aid='x1')),
        ('local', dict(k='m', f=F, t='2026-12-01T10:02:00Z', aid='x1', m='claude-opus-5-5')),
        ('local', dict(k='m', f=F, t='2026-12-01T10:05:00Z', aid='x1', m='claude-opus-4-8')),
        ('local', dict(k='m', f=F, t='2026-12-01T10:08:00Z', aid='x1', m='claude-opus-4-8')),
        # Follow-up turns after 10:16 do not affect initial job x1 (and vice versa)
        ('local', dict(k='a', f=F, t='2026-12-01T11:00:00Z', aid='x2', st='async_launched', m='claude-opus-5-5',
                       ty='general-purpose', p='Job 2', err=False)),
        ('local', dict(k='n', f=F, t='2026-12-01T11:10:00Z', aid='x2', st='completed')),
        ('local', dict(k='s', f=F, t='2026-12-01T11:11:00Z', aid='x2')),
        ('local', dict(k='m', f=F, t='2026-12-01T11:05:00Z', aid='x2', m='claude-opus-5-5')),
        ('local', dict(k='m', f=F, t='2026-12-01T11:15:00Z', aid='x2', m='claude-opus-4-8')),
        ('local', dict(k='m', f=F, t='2026-12-01T11:16:00Z', aid='x2', m='claude-opus-4-8')),
    ]
    got = grade(rows)
    assert got['x1'][:2] == ('pass', st.canon('claude-opus-4-8'))
    assert got['x2'][:2] == ('pass', st.canon('claude-opus-5-5'))


def test_collect_local_extracts_agent_sendmessage_and_subagent_turns(tmp_path):
    import json
    proj = tmp_path / '-home-user-lanes-math'
    sub = proj / 's1' / 'subagents'
    sub.mkdir(parents=True)
    aid = 'a1234567890abcdef'
    parent = proj / 's1.jsonl'
    parent.write_text('\n'.join([
        json.dumps({'type': 'user', 'timestamp': '2026-12-01T10:00:00Z',
                    'message': {'content': [{'type': 'tool_result', 'is_error': False}]},
                    'toolUseResult': {'agentId': aid, 'status': 'async_launched', 'resolvedModel': 'claude-opus-5-5', 'agentType': 'Explore', 'prompt': 'Check X'}}),
        json.dumps({'type': 'user', 'timestamp': '2026-12-01T10:15:00Z',
                    'message': {'content': f'<task-notification><task-id>{aid}</task-id><status>completed</status></task-notification>'}}),
        json.dumps({'type': 'assistant', 'timestamp': '2026-12-01T10:16:00Z',
                    'message': {'content': [{'type': 'tool_use', 'name': 'SendMessage', 'input': {'to': aid, 'message': 'Now switch'}}]}}),
    ]) + '\n')
    (sub / f'agent-{aid}.jsonl').write_text('\n'.join([
        json.dumps({'type': 'assistant', 'timestamp': '2026-12-01T10:02:00Z', 'message': {'model': 'claude-opus-4-8'}}),
        json.dumps({'type': 'assistant', 'timestamp': '2026-12-01T10:04:00Z', 'message': {'model': 'claude-opus-4-8'}}),
        json.dumps({'type': 'assistant', 'timestamp': '2026-12-01T10:20:00Z', 'message': {'model': 'claude-opus-5-5'}}),
    ]) + '\n')
    rows = st._collect_local(5, root=tmp_path)
    got = grade(rows)
    assert got[aid][:2] == ('pass', st.canon('claude-opus-4-8'))
