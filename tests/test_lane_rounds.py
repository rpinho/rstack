import datetime as dt
import importlib.util
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'harness'))

import lane_rounds
import run_records


def test_round_uses_canonical_executor_ledger(tmp_path, monkeypatch):
    lane = tmp_path / 'lanes' / 'example'
    worktree = tmp_path / 'worktree'
    runs = lane / 'runs'
    runs.mkdir(parents=True)
    worktree.mkdir()
    (lane / 'PROMPT.md').write_text('Example lane prompt.')
    executable = tmp_path / 'codex'
    executable.write_text(
        "#!/bin/sh\n"
        'while [ "$1" != -o ]; do shift; done\n'
        'printf "IDLE: example\\n" > "$2"\n'
    )
    executable.chmod(0o700)
    monkeypatch.setenv('PATH', str(tmp_path) + os.pathsep + os.environ['PATH'])
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('RH_MODEL_RUNS_LOG', str(tmp_path / 'runs.jsonl'))
    monkeypatch.delenv('RSTACK_UNATTENDED', raising=False)

    log_path = lane / 'contrib.log'
    log_path.write_text('Existing log.\n')
    with log_path.open('a+b') as log:
        assert lane_rounds.attempt(lane.name, lane, worktree, 'codex', 'test-model', runs, log, 10) == (False, True)

    row, = {r['run_id']: r for r in run_records.read_jsonl(run_records.runs_path())}.values()
    assert row['lane'] == lane.name
    assert row['workdir'] == str(worktree.resolve())
    assert row['rc'] == 0
    assert log_path.read_text().startswith('Existing log.\n== plain start ')

    tool = Path(lane_rounds.__file__).parent / 'tools' / 'published' / 'published.py'
    spec = importlib.util.spec_from_file_location('published_rounds_test', tool)
    published = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(published)
    assert published.worked(lane.name, dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=1))


def test_round_honors_future_quiet_and_expired_marker(tmp_path, monkeypatch):
    lane = tmp_path / 'lanes' / 'example'
    lane.mkdir(parents=True)
    worktree = tmp_path / 'worktree'
    worktree.mkdir()
    registry = lane_rounds.lane_registry.LaneRegistry({'lanes': {'example': {'status': 'active'}}})
    monkeypatch.setattr(lane_rounds.lane_registry, 'load', lambda _path: registry)
    marker = lane / 'QUIET'
    marker.write_text('until 2099-01-01T00:00:00Z by general: maintenance\n')
    assert not lane_rounds.active(tmp_path, 'example', worktree)
    marker.write_text('until 2000-01-01T00:00:00Z by general: finished\n')
    assert lane_rounds.active(tmp_path, 'example', worktree)
    (lane / 'HOLD').touch()
    assert not lane_rounds.active(tmp_path, 'example', worktree)


def test_codex_round_has_no_provider_fallback(tmp_path, monkeypatch):
    lane = tmp_path / 'lanes' / 'example'
    lane.mkdir(parents=True)
    worktree = tmp_path / 'worktree'
    worktree.mkdir()
    (lane / 'worktree').symlink_to(worktree, target_is_directory=True)
    (lane / 'ROUNDS.json').write_text(
        '{"chain":["agy:fast","codex:plain","claude:last"],"seconds":1,"idle_max":1,"timeout":1}'
    )
    monkeypatch.setattr(lane_rounds, 'resolve_lane', lambda *_: 'example')
    monkeypatch.setattr(lane_rounds, 'active', lambda *_: True)
    monkeypatch.setattr(lane_rounds.scratch, 'place', lambda path, **_: path)
    attempts = []

    def quota(_name, _lane, _workdir, backend, model, *_):
        attempts.append((backend, model))
        return True, False

    monkeypatch.setattr(lane_rounds, 'attempt', quota)
    lane_rounds.run(tmp_path, 'example', backend_only='codex', once=True)
    assert attempts == [('codex', 'plain')]


def test_the_credit_line_names_the_model_that_runs(tmp_path, monkeypatch):
    """A prompt that names any Claude model is credited to this round's route, not only one naming Opus 5.5."""
    lane = tmp_path / 'lane'
    lane.mkdir()
    sent = []
    monkeypatch.setattr(lane_rounds.shutil, 'which', lambda _: '/bin/true')
    monkeypatch.setattr(lane_rounds, 'bounded', lambda _argv, _dir, _env, prompt, *_: sent.append(prompt) or 0)
    for written in ('claude-opus-5-5', 'claude-opus-5-6'):
        (lane / 'PROMPT.md').write_text(
            f'Run OMA_AGENT=claude-code OMA_MODEL={written} tools/oma.sh. Sign as claude-code ({written}).')
        with (tmp_path / 'log').open('a+b') as log:
            lane_rounds.attempt('example', lane, tmp_path, 'codex', 'gpt-6.2-sol', tmp_path, log, 1)
        assert 'OMA_AGENT=codex OMA_MODEL=gpt-6.2-sol tools/oma.sh. Sign as codex (gpt-6.2-sol).' in sent[-1]
