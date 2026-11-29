"""lane-merge (11-30 M5 cut): union ledgers without reordering an idea's state, copy M4-only lanes."""
import json
from pathlib import Path
import runpy

merge = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'harness/tools/lane-merge/lane_merge.py'))['merge']


def jl(path, *rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(r) + '\n' for r in rows))


def read(path):
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def test_merge_appends_missing_rows_and_never_an_older_idea_event(tmp_path):
    src, dst = tmp_path / 'm4', tmp_path / 'm5'
    old = dict(id='a', status='new', created='2026-11-20T00:00:00Z')
    closed = dict(old, status='closed', revised='2026-11-28T00:00:00Z')
    stale = dict(old, status='testing', revised='2026-11-25T00:00:00Z')
    jl(dst / 'math/IDEAS.jsonl', old, closed)
    jl(src / 'math/IDEAS.jsonl', old, stale, dict(id='b', status='new', created='2026-11-29T00:00:00Z'))
    jl(dst / 'math/RESULTS.jsonl', dict(utc='1', n=1))
    jl(src / 'math/RESULTS.jsonl', dict(utc='1', n=1), dict(utc='2', n=2))
    (src / 'math/RULES.md').write_text('m4'); (dst / 'math/RULES.md').write_text('m5')
    (src / 'math/NOTES.md').write_text('only m4')
    jl(src / 'lean-golf/IDEAS.jsonl', dict(id='g', status='new', created='2026-11-28T00:00:00Z'))
    jl(src / 'friends.moved-to-m5-1126/IDEAS.jsonl', dict(id='x'))
    lines = []
    merge(src, dst, out=lines.append, dry=True)
    assert not (dst / 'lean-golf').exists() and len(read(dst / 'math/IDEAS.jsonl')) == 2   # dry writes nothing
    merge(src, dst, out=lines.append)
    ideas = read(dst / 'math/IDEAS.jsonl')
    assert [r['id'] for r in ideas] == ['a', 'a', 'b'] and ideas[1]['status'] == 'closed'
    assert [r['n'] for r in read(dst / 'math/RESULTS.jsonl')] == [1, 2]
    assert (dst / 'math/RULES.md').read_text() == 'm5' and (dst / 'math/NOTES.md').read_text() == 'only m4'
    assert read(dst / 'lean-golf/IDEAS.jsonl')[0]['id'] == 'g'
    assert not (dst / 'friends.moved-to-m5-1126').exists()
    assert any('1 older skipped' in l for l in lines) and any('RULES.md' in l for l in lines)
    before = (dst / 'math/IDEAS.jsonl').read_text()
    merge(src, dst, out=lines.append)                                  # a rerun adds nothing
    assert (dst / 'math/IDEAS.jsonl').read_text() == before


def test_replace_keeps_this_copy_aside(tmp_path):
    src, dst = tmp_path / 'm4', tmp_path / 'm5'
    jl(src / 'open-source/IDEAS.jsonl', dict(id='live'))
    jl(dst / 'open-source/IDEAS.jsonl', dict(id='old'))
    merge(src, dst, out=lambda _: None, replace=('open-source',))
    assert read(dst / 'open-source/IDEAS.jsonl')[0]['id'] == 'live'
    assert read(dst / 'open-source.m5-pre-cut-1130/IDEAS.jsonl')[0]['id'] == 'old'
