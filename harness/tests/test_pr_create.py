import importlib.machinery
import importlib.util
import json
from pathlib import Path

import pytest


HERE = Path(__file__).resolve()
loader = importlib.machinery.SourceFileLoader('pr_create', str(HERE.parents[1] / 'tools/pr-create/pr-create'))
spec = importlib.util.spec_from_loader(loader.name, loader)
gate = importlib.util.module_from_spec(spec)
loader.exec_module(gate)


def person(login, kind='User'):
    return {'login': login, 'type': kind}


def pr(number, login='rpinho', state='open'):
    return {'number': number, 'user': person(login), 'state': state}


def answer(login, association='COLLABORATOR', kind='User', state='COMMENTED'):
    return {'user': person(login, kind), 'author_association': association, 'state': state}


def test_only_maintainer_responses_free_slots(monkeypatch):
    responses = {
        'pulls?state=open&per_page=100': [pr(n) for n in range(1, 11)] + [
            pr(11, 'other'), pr(12, state='closed'), pr(1)],
        'pulls/1/reviews': [answer('maintainer')],
        'issues/2/comments': [answer('maintainer', 'OWNER')],
        'pulls/3/comments': [answer('maintainer', 'MEMBER')],
        'pulls/4/reviews': [answer('maintainer', state='PENDING')],
        'issues/5/comments': [answer('rpinho', 'OWNER'), answer('stranger', 'CONTRIBUTOR')],
        'issues/6/comments': [answer('app[bot]', 'MEMBER', 'Bot')],
        'issues/8/events': [{'event': 'closed', 'actor': person('rpinho')}],
        'issues/9/events': [{'event': 'closed', 'actor': person('maintainer')}],
        'issues/10/events': [{'event': 'merged', 'actor': person('maintainer')}],
    }

    def api(_gh, _host, endpoint, paginated):
        assert paginated
        route = endpoint.removeprefix('repos/o/r/')
        return responses.get(route, responses.get(route.split('?')[0], []))

    monkeypatch.setattr(gate, 'api', api)
    assert gate.unanswered('gh', 'github.com', 'o/r') == 5
    responses['issues/4/comments'] = [answer('maintainer')]
    assert gate.unanswered('gh', 'github.com', 'o/r') == 4


def test_fifth_allowed_and_next_stays_queued_until_maintainer_replies(tmp_path, monkeypatch):
    pending = tmp_path / 'queue'
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(gate, 'git_head', lambda: ['frozen-commit', 'topic'])
    monkeypatch.setattr(gate, 'destination', lambda *_: ('github.com', 'o/r'))
    monkeypatch.setattr(gate.harness_blocks, 'gate', lambda *args: True)
    count = [4]
    monkeypatch.setattr(gate, 'unanswered', lambda *_: count[0])
    sent = []
    monkeypatch.setattr(gate.subprocess, 'call', lambda args, **kwargs: sent.append(args) or 0)

    assert gate.main('gh', pending, ['pr', 'create', '-R', 'o/r', '-t', 'First']) == 0
    count[0] = 5
    body = tmp_path / 'body.md'
    body.write_text('Exact text\n\nSecond paragraph.\n')
    assert gate.main('gh', pending, ['-Ro/r', 'pr', 'new', '-t', 'Second', '-F', str(body)]) == 3
    assert len(sent) == 1
    intent, = pending.glob('*/create.json')
    record = json.loads(intent.read_text())
    body.write_text('Edited after queueing.\n')
    assert Path(record['args'][-1]).read_text() == 'Exact text\n\nSecond paragraph.\n'
    assert gate.main('gh', pending, ['pr', 'retry', str(intent)]) == 3
    assert len(sent) == 1
    count[0] = 4
    assert gate.main('gh', pending, ['pr', 'retry', str(intent)]) == 0
    assert len(sent) == 2
    assert sent[-1][-1] == record['args'][-1]
    assert intent.with_name('submitted.json').is_file()


@pytest.mark.parametrize('repo', ['LEFTTOSOLVE2/open-math-agents', 'Okidoki9903/unsolved-science'])
def test_submission_boards_skip_count(tmp_path, monkeypatch, repo):
    monkeypatch.setattr(gate, 'api', lambda *_: pytest.fail('board needs no capacity lookup'))
    monkeypatch.setattr(gate.subprocess, 'call', lambda args: args)
    args = ['pr', 'create', '-R', repo, '--title', '--help']
    assert gate.main('gh', tmp_path, args) == ['gh', *args]


def test_unknown_capacity_refuses_before_create(tmp_path, monkeypatch):
    def unavailable(*_):
        raise ValueError('HTTP 502')

    monkeypatch.setattr(gate, 'api', unavailable)
    monkeypatch.setattr(gate.harness_blocks, 'gate', lambda *args: True)
    monkeypatch.setattr(gate.subprocess, 'call', lambda *_: pytest.fail('must not attempt a create'))
    assert gate.main('gh', tmp_path, ['pr', 'create', '--repo=o/r', '--dry-run=false']) == 3


@pytest.mark.parametrize('args', [['pr', 'create', '--help'], ['pr', 'create', '--dry-run'], ['pr', 'list']])
def test_non_creating_commands_pass_through(tmp_path, monkeypatch, args):
    monkeypatch.setattr(gate, 'api', lambda *_: pytest.fail('no capacity lookup expected'))
    monkeypatch.setattr(gate.subprocess, 'call', lambda command: command)
    assert gate.main('gh', tmp_path, args) == ['gh', *args]


def test_unconfigured_repo_uses_current_gh_repository(monkeypatch):
    monkeypatch.delenv('GH_REPO', raising=False)
    monkeypatch.setattr(gate, 'gh_output', lambda gh, cmd, sub, *args:
                        '' if sub == 'set-default' else '{"url":"https://github.com/o/r"}')
    monkeypatch.setattr(gate, 'api', lambda gh, host, endpoint: {'full_name': 'o/r'})
    assert gate.destination('gh', {}) == ('github.com', 'o/r')


def test_scheduled_retry_requires_active_lane_and_the_queued_head(tmp_path, monkeypatch):
    state = tmp_path / 'queue'
    lanes = tmp_path / 'lanes'
    lanes.mkdir()
    work = tmp_path / 'work'
    work.mkdir()
    monkeypatch.chdir(work)
    monkeypatch.setenv('RSTACK_LANE', 'research')
    head = ['commit', 'branch']
    monkeypatch.setattr(gate, 'git_head', lambda: head[:])
    monkeypatch.setattr(gate, 'destination', lambda *_: ('github.com', 'o/r'))
    monkeypatch.setattr(gate.harness_blocks, 'gate', lambda *args: True)
    count = [5]
    monkeypatch.setattr(gate, 'unanswered', lambda *_: count[0])
    sent = []
    monkeypatch.setattr(gate.subprocess, 'call', lambda args, **kwargs: sent.append(args) or 0)
    assert gate.main('gh', state, ['pr', 'create', '-R', 'o/r', '-t', 'Topic', '-b', 'Body']) == 3

    registry = {'lanes': {'research': {'status': 'held', 'since': '2026-12-03', 'why': 'test'}}}
    registry_path = lanes / 'REGISTRY.json'
    registry_path.write_text(json.dumps(registry))
    gate.resume_queued('gh', state, lanes)
    assert sent == []

    registry['lanes']['research']['status'] = 'active'
    registry_path.write_text(json.dumps(registry))
    gate.resume_queued('gh', state, lanes)
    assert sent == []
    count[0] = 4
    head[0] = 'changed-commit'
    gate.resume_queued('gh', state, lanes)
    assert sent == []
    head[0] = 'commit'
    gate.resume_queued('gh', state, lanes)
    assert len(sent) == 1
    assert not list(state.glob('*/create.json'))
