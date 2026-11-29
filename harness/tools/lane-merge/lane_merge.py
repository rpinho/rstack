#!/usr/bin/env python3
"""Merge lane ledgers from another Mac into this one (the 11-30 M5 cut).

lane_merge.py --host m4 [--lane L ...] [--dry]
  pulls <root> from HOST with tar over ssh into a scratch dir, then for each lane:
  - a lane only on HOST is copied whole;
  - for a lane on both, each top-level *.jsonl ledger gets the HOST rows it lacks. IDEAS.jsonl is
    append-ordered (the latest event per id is its state), so a HOST event is appended only when it is
    newer than this Mac's latest event for that id; older ones are counted, never inserted;
  - a top-level file only on HOST is copied; other files that differ are listed, never touched;
  - --replace LANE: the lane's live copy is on HOST, so this Mac's copy is renamed to
    <lane>.<tag> and HOST's is copied whole.
Nothing on HOST changes. Run it again to pick up rows written since: it appends only what is missing.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = '~/.local/share/research-harness/lanes'


def rows(path):
    out = []
    for line in path.read_text(errors='replace').splitlines():
        line = line.strip()
        if line:
            try:
                out.append((line, json.loads(line)))
            except ValueError:
                out.append((line, None))
    return out


def key(line, row):
    return hashlib.sha256(json.dumps(row, sort_keys=True).encode() if row is not None else line.encode()).hexdigest()


def when(row):
    for k in ('revised', 'created', 'utc', 'at', 'ts', 'date'):
        v = row.get(k) if isinstance(row, dict) else None
        if v:
            try:
                t = dt.datetime.fromisoformat(str(v).replace('Z', '+00:00'))
                return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)
            except ValueError:
                continue
    return dt.datetime.min.replace(tzinfo=dt.timezone.utc)


def merge_ledger(src, dst, ideas):
    """Return (lines to append, older events skipped)."""
    have = rows(dst) if dst.exists() else []
    seen = {key(l, r) for l, r in have}
    latest = {}
    if ideas:
        for _, r in have:
            if isinstance(r, dict) and r.get('id'):
                latest[r['id']] = max(latest.get(r['id'], when({})), when(r))
    add, older = [], 0
    for line, r in rows(src):
        k = key(line, r)
        if k in seen:
            continue
        if ideas and isinstance(r, dict) and r.get('id') in latest and when(r) <= latest[r['id']]:
            older += 1
            continue
        add.append(line)
        seen.add(k)
        if ideas and isinstance(r, dict) and r.get('id'):
            latest[r['id']] = max(latest.get(r['id'], when({})), when(r))
    return add, older


def merge(src_root, dst_root, lanes=None, dry=False, out=print, replace=(), tag='m5-pre-cut-1130'):
    report = {}
    for lane in sorted(p for p in src_root.iterdir() if p.is_dir() and not p.is_symlink() and '.' not in p.name):
        if lanes and lane.name not in lanes:
            continue
        dst = dst_root / lane.name
        if dst.is_symlink():
            out(f'{lane.name}: skipped, {dst} is a symlink on this Mac')
            continue
        if lane.name in replace and dst.exists():
            aside = dst.with_name(f'{lane.name}.{tag}')
            out(f'{lane.name}: replaced by the source copy; this copy kept as {aside.name}')
            if not dry:
                dst.rename(aside)
                shutil.copytree(lane, dst, symlinks=True)
            report[lane.name] = 'replaced'
            continue
        if not dst.exists():
            out(f'{lane.name}: only on the source; copy whole')
            if not dry:
                shutil.copytree(lane, dst, symlinks=True)
            report[lane.name] = 'copied'
            continue
        counts, differ, copied = {}, [], []
        for f in sorted(lane.iterdir()):
            if f.is_file() and f.suffix == '.jsonl' and '.bak' not in f.name:
                add, older = merge_ledger(f, dst / f.name, f.name == 'IDEAS.jsonl')
                if add or older:
                    counts[f.name] = (len(add), older)
                if add and not dry:
                    text = (dst / f.name).read_text() if (dst / f.name).exists() else ''
                    with (dst / f.name).open('a') as h:
                        if text and not text.endswith('\n'):
                            h.write('\n')
                        h.write('\n'.join(add) + '\n')
            elif f.is_file() and '.bak' not in f.name and (dst / f.name).exists() \
                    and f.read_bytes() != (dst / f.name).read_bytes():
                differ.append(f.name)
            elif f.is_file() and not (dst / f.name).exists():
                copied.append(f.name)
                if not dry:
                    shutil.copy2(f, dst / f.name)
        parts = [f'{n} +{a}' + (f' ({o} older skipped)' if o else '') for n, (a, o) in counts.items()]
        out(f'{lane.name}: ' + (', '.join(parts) or 'ledgers already merged')
            + (f'; copied (only on source): {len(copied)} files' if copied else '')
            + (f'; differs, not touched: {", ".join(differ)}' if differ else ''))
        report[lane.name] = counts
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--host', help='pull the lanes root from this host over ssh')
    ap.add_argument('--source', help='a local lanes root to merge from instead of --host')
    ap.add_argument('--root', default=ROOT, help='lanes root, on both sides')
    ap.add_argument('--lane', action='append')
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--replace', action='append', default=[], help="a lane whose live copy is on the source")
    a = ap.parse_args(argv)
    dst = Path(os.path.expanduser(a.root))
    if a.source:
        return 0 if merge(Path(a.source).expanduser(), dst, a.lane, a.dry, replace=a.replace) is not None else 1
    if not a.host:
        ap.error('--host or --source')
    with tempfile.TemporaryDirectory(prefix='lane-merge-') as tmp:
        # Only what the merge reads: each lane's top-level files, plus whole dirs for lanes this Mac lacks
        # (the M4 root is 11 GB, nearly all sweep work that stays where it ran).
        remote = a.root.replace('~/', '"$HOME"/', 1)
        local = {p.name for p in dst.iterdir()} if dst.is_dir() else set()
        whole = ' '.join(sorted(local - set(a.replace))) or '-'
        script = (f'cd {remote} && for d in */; do d=${{d%/}}; [ -L "$d" ] && continue; case "$d" in *.*) continue;; esac; '
                  f'case " {whole} " in *" $d "*) find "$d" -maxdepth 1 -type f;; *) echo "$d";; esac; done '
                  '| tar -cf - -T -')
        ssh = subprocess.Popen(['ssh', '-o', 'BatchMode=yes', a.host, script], stdout=subprocess.PIPE)
        untar = subprocess.run(['tar', '-C', tmp, '-xf', '-'], stdin=ssh.stdout, timeout=900)
        if ssh.wait(timeout=60) or untar.returncode:
            print(f'lane-merge: ssh/tar from {a.host} exited {ssh.returncode}/{untar.returncode}', file=sys.stderr)
            return 1
        merge(Path(tmp), dst, a.lane, a.dry, replace=a.replace)
    return 0


if __name__ == '__main__':
    sys.exit(main())
