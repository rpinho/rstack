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
