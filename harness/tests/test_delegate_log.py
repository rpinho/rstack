"""Tests for delegate_log transcript-model verification."""
import json
import os
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT))
import delegate_log as dl  # noqa: E402


def test_codex_rollout_overrides_misclaimed_model_and_bare_family(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('RH_MODEL_RUNS_LOG', str(tmp_path / 'model-runs.jsonl'))
    monkeypatch.setenv('RH_EVERYDAY_GRADES', str(tmp_path / 'everyday-grades.jsonl'))
    tid = '01a2a897-b547-7011-a3d8-6b12e6a16ba6'
    sessions = tmp_path / '.codex/sessions/2026/12/27'
    sessions.mkdir(parents=True)
    rollout = sessions / f'rollout-2026-12-27T10-00-00-{tid}.jsonl'
    rollout.write_text('\n'.join([
        json.dumps({'type': 'session_meta', 'payload': {'id': tid}}),
        json.dumps({'type': 'turn_context', 'payload': {'model': 'gpt-6.2-sol'}}),
        json.dumps({'type': 'turn_context', 'payload': {'model': 'gpt-6.2-sol'}}),
    ]) + '\n')
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('CODEX_THREAD_ID', tid)
    assert dl.main([
        '--model', 'gpt-6.3-astra', '--task', 'ideas-watch-1', '--verdict', 'pass',
        '--asked', 'a', '--did', 'b', '--shipped', 'c', '--source', 'session',
        '--session', 'codex-ideas', '--run-id', 'run-1',
    ]) == 0
    err = capsys.readouterr().err
    assert 'overridden by transcript model openai/gpt-6.2-sol' in err
    run_row = json.loads((tmp_path / 'model-runs.jsonl').read_text())
    grade_row = json.loads((tmp_path / 'everyday-grades.jsonl').read_text())
    assert run_row['model'] == 'openai/gpt-6.2-sol'
    assert grade_row['model'] == 'openai/gpt-6.2-sol'


def test_codex_db_cwd_fallback_catches_wrong_model_without_thread_env(tmp_path, monkeypatch):
    monkeypatch.setenv('RH_MODEL_RUNS_LOG', str(tmp_path / 'model-runs.jsonl'))
    monkeypatch.setenv('RH_EVERYDAY_GRADES', str(tmp_path / 'everyday-grades.jsonl'))
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.delenv('CODEX_THREAD_ID', raising=False)
    monkeypatch.delenv('CLAUDE_CODE_SESSION_ID', raising=False)
    work = tmp_path / 'ideas'
    work.mkdir()
    monkeypatch.chdir(work)
    db = tmp_path / '.codex/state_5.sqlite'
    db.parent.mkdir(parents=True)
    conn = sqlite3.connect(db)
    conn.execute('CREATE TABLE threads (id TEXT, cwd TEXT, model TEXT, rollout_path TEXT, updated_at INTEGER)')
    import time
    conn.execute('INSERT INTO threads VALUES (?, ?, ?, ?, ?)', ('t1', str(work), 'gpt-6.2-sol', '', int(time.time())))
    conn.commit()
    conn.close()
    assert dl.main([
        '--model', 'openai/gpt-6', '--task', 't', '--verdict', 'pass',
        '--asked', 'a', '--did', 'b', '--shipped', 'c', '--source', 'session',
        '--session', 'codex-ideas', '--run-id', 'run-2',
    ]) == 0
    run_row = json.loads((tmp_path / 'model-runs.jsonl').read_text())
    assert run_row['model'] == 'openai/gpt-6.2-sol'


def test_bare_family_without_transcript_is_refused(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('RH_MODEL_RUNS_LOG', str(tmp_path / 'model-runs.jsonl'))
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.delenv('CODEX_THREAD_ID', raising=False)
    monkeypatch.delenv('CLAUDE_CODE_SESSION_ID', raising=False)
    assert dl.main([
        '--model', 'openai/gpt-6', '--task', 't', '--verdict', 'pass',
        '--asked', 'a', '--did', 'b', '--shipped', 'c', '--source', 'session',
        '--run-id', 'run-3',
    ]) == 0
    assert 'unknown or unversioned model' in capsys.readouterr().err
    assert not (tmp_path / 'model-runs.jsonl').exists()
