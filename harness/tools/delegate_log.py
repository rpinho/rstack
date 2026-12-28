#!/usr/bin/env python3
"""Record one driver session's shipped unit in the executor/scorer ledgers."""
import argparse
import collections
import datetime as dt
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model_slugs import canon
import run_records
import score_verdicts

BARE_FAMILY = re.compile(r'^(?:openai/gpt-\d+|anthropic/claude-(?:opus|sonnet|haiku|fable)-\d+)$')


def _read_lines(path):
    p = Path(path).expanduser()
    if not p.is_file():
        return []
    if p.suffix == '.zst':
        r = subprocess.run(['zstd', '-dc', str(p)], capture_output=True, text=True, timeout=30)
        return r.stdout.splitlines() if r.returncode == 0 else []
    return p.read_text(errors='replace').splitlines()


def codex_rollout_model(path):
    """Majority canonical model from a Codex rollout (.jsonl or .jsonl.zst)."""
    counts = collections.Counter()
    fallback = collections.Counter()
    for line in _read_lines(path):
        if '"model"' not in line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        rtype = row.get('type')
        payload = row.get('payload') or {}
        raw = payload.get('model') or row.get('model')
        model = canon(raw) if isinstance(raw, str) else None
        if not model or BARE_FAMILY.match(model):
            continue
        if rtype == 'turn_context':
            counts[model] += 1
        else:
            fallback[model] += 1
    chosen = counts or fallback
    return chosen.most_common(1)[0][0] if chosen else None


def claude_transcript_model(path):
    """Majority canonical assistant model from a Claude Code transcript (.jsonl)."""
    counts = collections.Counter()
    for line in _read_lines(path):
        if '"assistant"' not in line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get('type') != 'assistant':
            continue
        raw = (row.get('message') or {}).get('model') or ''
        if not raw or raw == '<synthetic>':
            continue
        model = canon(raw)
        if model and not BARE_FAMILY.match(model):
            counts[model] += 1
    return counts.most_common(1)[0][0] if counts else None


def _codex_db_thread(db_path, *, thread_id=None, cwd=None, max_age_seconds=900):
    if not db_path.is_file():
        return None, None
    try:
        conn = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True, timeout=5)
    except sqlite3.Error:
        return None, None
    try:
        if thread_id:
            row = conn.execute('SELECT model, rollout_path FROM threads WHERE id = ?', (thread_id,)).fetchone()
            return row if row else (None, None)
        if cwd:
            cutoff = int(dt.datetime.now(dt.timezone.utc).timestamp()) - max_age_seconds
            rows = conn.execute(
                'SELECT model, rollout_path FROM threads WHERE cwd = ? AND updated_at >= ? '
                'ORDER BY updated_at DESC LIMIT 2',
                (str(cwd), cutoff),
            ).fetchall()
            if len(rows) == 1:
                return rows[0]
    except sqlite3.Error:
        pass
    finally:
        conn.close()
    return None, None


def transcript_model(transcript=None, session='', cwd=None, env=None, home=None):
    """Resolve the actual answering model from the active session transcript when discoverable."""
    env = os.environ if env is None else env
    home = Path(home or Path.home()).expanduser()
    cwd = Path(cwd or os.getcwd())
    if transcript:
        p = Path(transcript).expanduser()
        if p.is_file():
            return claude_transcript_model(p) or codex_rollout_model(p)

    tid = env.get('CODEX_THREAD_ID', '').strip()
    if tid:
        sessions_dir = home / '.codex/sessions'
        if sessions_dir.is_dir():
            matches = sorted(sessions_dir.rglob(f'*{tid}.jsonl*'))
            if matches:
                found = codex_rollout_model(matches[-1])
                if found:
                    return found
        db_model, rollout_path = _codex_db_thread(home / '.codex/state_5.sqlite', thread_id=tid)
        if rollout_path and Path(rollout_path).is_file():
            found = codex_rollout_model(rollout_path)
            if found:
                return found
        if db_model:
            return canon(db_model)

    csid = (env.get('CLAUDE_CODE_SESSION_ID') or env.get('CLAUDE_SESSION_ID') or '').strip()
    if csid and re.fullmatch(r'[A-Za-z0-9-]+', csid):
        for p in sorted((home / '.claude/projects').glob(f'*/{csid}.jsonl')):
            found = claude_transcript_model(p)
            if found:
                return found

    if session.startswith('codex-') or any(k.startswith('CODEX_') for k in env):
        db_model, rollout_path = _codex_db_thread(home / '.codex/state_5.sqlite', cwd=cwd)
        if rollout_path and Path(rollout_path).is_file():
            found = codex_rollout_model(rollout_path)
            if found:
                return found
        if db_model:
            return canon(db_model)

    if session.startswith('claude-'):
        encoded = re.sub(r'[^A-Za-z0-9-]', '-', str(cwd))
        proj_dir = home / '.claude/projects' / encoded
        if proj_dir.is_dir():
            cutoff = dt.datetime.now(dt.timezone.utc).timestamp() - 900
            recent = [p for p in proj_dir.glob('*.jsonl') if p.stat().st_mtime >= cutoff]
            if len(recent) == 1:
                return claude_transcript_model(recent[0])
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('model', 'task', 'verdict', 'asked', 'did', 'shipped'):
        parser.add_argument('--' + key, required=True)
    parser.add_argument('--source', choices=['session'], required=True)
    parser.add_argument('--role', default='builder')
    parser.add_argument('--session', default='', help='agy-<lane> or claude-<lane> session name')
    parser.add_argument('--run-id', default='', help='stable unit id for retrying the same wrap-up')
    parser.add_argument('--transcript', default='', help='optional session transcript path for model verification')
    args = parser.parse_args(argv)
    try:
        verdict = score_verdicts.validate(args.verdict)
        requested = canon(args.model)
        actual = transcript_model(args.transcript or None, args.session)
        if actual:
            if requested != actual:
                print(f'delegate-log: --model {args.model!r} overridden by transcript model {actual}', file=sys.stderr)
            model = actual
        else:
            if not requested or BARE_FAMILY.match(requested):
                raise ValueError('unknown or unversioned model: ' + args.model)
            model = requested
        ident = args.run_id or 'delegate-' + uuid.uuid4().hex
        row = dict(run_id=ident, utc=run_records.utc_now(), job=args.task, model=model,
                   effort='as run', role=args.role, backend='session', source=args.source,
                   driver=args.session, asked=args.asked, did=args.did, shipped=args.shipped)
        if not any(r.get('run_id') == ident for r in run_records.read_jsonl(run_records.runs_path())):
            run_records.append(run_records.runs_path(), dict(row, started_at=row['utc'], closed_at=row['utc'],
                                                           wall_seconds=None, tokens=None, cost_usd=None, rc=None))
        grade = run_records.grade_fields(ident, args.task, model, args.role, verdict, args.shipped,
                                        asked=args.asked, did=args.did, shipped=args.shipped, source=args.source)
        existing = any(r.get('run_id') == ident for r in run_records.read_jsonl(run_records.grades_path()))
        if not existing:
            run_records.append(run_records.grades_path(), grade)
        print(f'{ident}: {model} {verdict}')
    except (ValueError, OSError) as exc:
        # Refuse only this write. A wrap-up never fails the driver's completed work.
        print('delegate-log: ' + str(exc), file=sys.stderr)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
