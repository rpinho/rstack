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
    args = ['pr', 'create', '-R', repo, '--head', 'fork:topic', '--title', '--help']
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


@pytest.fixture
def explicit_queue(tmp_path, monkeypatch):
    state = tmp_path / 'queue'
    work = tmp_path / 'outside-worktree'
    work.mkdir()
    monkeypatch.chdir(work)
    monkeypatch.setenv('RSTACK_LANE', 'research')
    monkeypatch.delenv('GH_HOST', raising=False)
    monkeypatch.setattr(gate, 'git_head', lambda: [])
    monkeypatch.setattr(gate.harness_blocks, 'gate', lambda *args: True)
    count = [5]
    monkeypatch.setattr(gate, 'unanswered', lambda *_: count[0])
    branch = 'heads/research/topic'
    tip = ['a' * 40]
    requests = []

    def gh_output(gh, command, host_flag, host, endpoint):
        assert (gh, command, host_flag, host) == ('gh', 'api', '--hostname', 'github.com')
        requests.append(endpoint)
        if endpoint == 'repos/base/project':
            return json.dumps({'full_name': 'base/project'})
        if endpoint == 'repos/fork/project':
            return json.dumps({'full_name': 'fork/project', 'parent': {'full_name': 'base/project'}})
        assert endpoint == 'repos/fork/project/git/ref/heads/research/topic'
        if tip[0] is None:
            raise ValueError('HTTP 404')
        return json.dumps({'ref': f'refs/{branch}', 'object': {'type': 'commit', 'sha': tip[0]}})

    monkeypatch.setattr(gate, 'gh_output', gh_output)
    sent = []

    def create(args, **kwargs):
        assert tip[0] is not None
        sent.append((args, tip[0]))
        return 0

    monkeypatch.setattr(gate.subprocess, 'call', create)
    args = ['--repo', 'base/project', '-Hfork:research/topic', '-t', 'Topic', '-b', 'Body']
    assert gate.main('gh', state, ['pr', 'create', *args]) == gate.harness_blocks.REFUSE
    intent, = state.glob('*/create.json')
    count[0] = 4
    return state, intent, args, tip, sent, requests


def test_scheduled_retry_leaves_advanced_explicit_head_queued(explicit_queue, tmp_path, capsys):
    state, intent, _, tip, sent, _ = explicit_queue
    queued = intent.read_bytes()
    tip[0] = 'b' * 40
    lanes = tmp_path / 'lanes'
    lanes.mkdir()
    (lanes / 'REGISTRY.json').write_text(json.dumps({
        'lanes': {'research': {'status': 'active', 'since': '2026-12-03', 'why': 'test'}},
    }))
    assert gate.main('gh', state, ['pr', 'resume-queued', str(lanes)]) == 0
    assert sent == []
    assert intent.read_bytes() == queued
    assert not intent.with_name('submitted.json').exists()
    message = capsys.readouterr().err
    assert 'fork:research/topic' in message
    assert 'a' * 40 in message
    assert 'b' * 40 in message


def test_manual_retry_submits_matching_explicit_head_and_receipt(explicit_queue, monkeypatch):
    state, intent, args, tip, sent, requests = explicit_queue
    record = json.loads(intent.read_text())
    assert record['head_sha'] == tip[0]
    lookups = ['repos/base/project', 'repos/fork/project', 'repos/fork/project/git/ref/heads/research/topic']
    assert requests == lookups
    monkeypatch.setattr(gate, 'git_head', lambda: pytest.fail('explicit head needs no local HEAD'))
    assert gate.main('gh', state, ['pr', 'retry', str(intent)]) == 0
    assert requests == lookups * 2
    assert sent == [(['gh', 'pr', 'create', *args], tip[0])]
    assert not intent.exists()
    assert json.loads(intent.with_name('submitted.json').read_text()) == record


def test_manual_retry_leaves_legacy_explicit_head_queued(explicit_queue, capsys):
    state, intent, _, _, sent, requests = explicit_queue
    record = json.loads(intent.read_text())
    del record['head_sha']
    record['head'] = []
    intent.write_text(json.dumps(record))
    requests.clear()
    assert gate.main('gh', state, ['pr', 'retry', str(intent)]) == gate.harness_blocks.REFUSE
    assert sent == []
    assert requests == []
    assert json.loads(intent.read_text()) == record
    assert 'fork:research/topic has no historical commit pin' in capsys.readouterr().err


def test_manual_retry_leaves_unavailable_explicit_head_queued(explicit_queue, capsys):
    state, intent, _, tip, sent, _ = explicit_queue
    tip[0] = None
    assert gate.main('gh', state, ['pr', 'retry', str(intent)]) == gate.harness_blocks.REFUSE
    assert sent == []
    assert intent.is_file()
    assert 'Could not resolve explicit head fork:research/topic for base/project: HTTP 404' in capsys.readouterr().err


def test_initial_ref_lookup_failure_preserves_the_proposal(tmp_path, monkeypatch):
    state = tmp_path / 'queue'
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(gate, 'destination', lambda *_: ('github.com', 'base/project'))
    monkeypatch.setattr(gate, 'unanswered', lambda *_: 5)
    monkeypatch.setattr(gate, 'git_head', lambda: [])

    def unavailable(*_):
        raise ValueError('HTTP 404')

    notices = []
    monkeypatch.setattr(gate, 'api', unavailable)
    monkeypatch.setattr(gate.harness_blocks, 'gate', lambda _, __, fix: notices.append(fix) or True)
    monkeypatch.setattr(gate.subprocess, 'call', lambda *_, **__: pytest.fail('must not send'))
    args = ['-R', 'base/project', '--head', 'fork:topic', '-t', 'Topic', '-b', 'Preserve this body']
    assert gate.main('gh', state, ['pr', 'create', *args]) == gate.harness_blocks.REFUSE
    intent, = state.glob('*/create.json')
    record = json.loads(intent.read_text())
    assert record['args'] == args and not record.get('head_sha')
    assert 'Queued locally' in notices[0] and 'HTTP 404' in notices[0]
