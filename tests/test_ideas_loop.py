"""The bookmark loop uses current idea states and counts each ID once per lane."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / 'harness/tools/ideas-loop'
sys.path.insert(0, str(REPO / 'harness'))



def write_ledger(lane, *rows):
    lane.mkdir(parents=True, exist_ok=True)
    (lane / 'IDEAS.jsonl').write_text('\n'.join(json.dumps(row, ensure_ascii=False) for row in rows))


def idea(key, created, **fields):
    return dict(dict(id=key, session='digest', status='new', created=created,
                     claim='A new idea', source_url='https://example.invalid/idea'), **fields)


def cli(*args, env=None):
    return subprocess.run([str(TOOL), *map(str, args)], capture_output=True, text=True, check=True, env=env)


def test_mirror_and_backup_lane_dirs_are_not_lanes(tmp_path):
    now = datetime.now(timezone.utc).isoformat()
    write_ledger(tmp_path / 'math', idea('a', now))
    write_ledger(tmp_path / 'math.m5-mirror-1127', idea('b', now))
    assert cli('--root', tmp_path).stdout == 'Ideas loop 7d: math in 1 / tested 0 / closed with result 0\n'


def test_counts_use_creation_window_and_union_latest_events_across_roots(tmp_path):
    left, right = tmp_path / 'left', tmp_path / 'right'
    now = datetime.now(timezone.utc)
    recent = (now - timedelta(days=2)).isoformat()
    shared = idea('shared', recent)
    empty = idea('empty', recent, status='testing')
    write_ledger(left / 'math', shared, dict(shared, status='testing', revised=(now - timedelta(days=1)).isoformat()),
                 idea('active', recent, status='testing'), empty, dict(empty, status='closed'),
                 idea('shipped', recent, status='shipped', result_path='result.md'),
                 idea('queued', recent, result_path='ignored.md'),
                 idea('older', (now - timedelta(days=8)).isoformat(), status='testing'),
                 idea('future', (now + timedelta(days=1)).isoformat()),
                 idea('manual', recent, session='manual'))
    write_ledger(right / 'math', shared, dict(shared, status='closed', result_path='result.md',
                                             revised=(now - timedelta(minutes=10)).isoformat()),
                 idea('mirror-only', recent))
    write_ledger(left / 'lean-golf', idea('golf', recent))
    (left / 'math-alias').symlink_to('math', target_is_directory=True)
    assert cli('--root', left, '--root', right).stdout == (
        'Ideas loop 7d: math in 6 / tested 3 / closed with result 2 · lean-golf 1/0/0\n')
    assert json.loads(cli('--json', '--root', right, '--root', left).stdout) == {
        'days': 7, 'lanes': [{'lane': 'math', 'in': 6, 'tested': 3, 'closed_with_result': 2},
                            {'lane': 'lean-golf', 'in': 1, 'tested': 0, 'closed_with_result': 0}]}
    assert cli('--days', 1, '--root', left, '--root', right).stdout == 'Ideas loop 1d: no digest ideas\n'


def test_ssh_reads_each_hosts_ledgers_and_preserves_lane_names_and_updates(tmp_path):
    now = datetime.now(timezone.utc)
    recent = (now - timedelta(days=1)).isoformat()
    shared = idea('shared', recent)
    root = 'ledgers with spaces'
    write_ledger(tmp_path / 'alpha' / root / 'math', shared)
    write_ledger(tmp_path / 'alpha' / root / 'lean-golf', idea('golf', recent))
    write_ledger(tmp_path / 'beta' / root / 'math', shared, dict(shared, status='testing', revised=now.isoformat()),
                 idea('beta-only', recent))
    fake_ssh = tmp_path / 'ssh'
    fake_ssh.write_text(f'#!{sys.executable}\nimport os, sys\n'
                        'host, command = sys.argv[-2:]\n'
                        'assert sys.argv[-3] == "--"\n'
                        'if host == "offline": sys.exit(255)\n'
                        f'os.environ["HOME"] = os.path.join({str(tmp_path)!r}, host)\n'
                        'os.execl("/bin/sh", "sh", "-c", command)\n')
    fake_ssh.chmod(0o755)
    env = dict(os.environ, PATH=str(tmp_path) + os.pathsep + os.environ['PATH'])
    result = cli('--root', '~/' + root, '--host', 'beta', '--host', 'offline', '--host', 'alpha', env=env)
    assert result.stdout == 'Ideas loop 7d: math in 2 / tested 1 / closed with result 0 · lean-golf 1/0/0\n'
    assert 'offline:' in result.stderr and 'exited 255' in result.stderr
