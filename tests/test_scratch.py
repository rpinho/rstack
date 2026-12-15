import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'harness'))
import scratch  # noqa: E402


@pytest.fixture
def env(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    vol = tmp_path / 'vol' / 'home'
    trash = tmp_path / 'trash'
    for d in (home, vol, trash):
        d.mkdir(parents=True)
    mover = tmp_path / 'fake-trash'
    mover.write_text('#!/bin/sh\nmv "$1" "%s/"\n' % trash)
    mover.chmod(0o755)
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('RH_SCRATCH_ROOT', str(vol))
    monkeypatch.setenv('RH_TRASH_COMMAND', str(mover))
    return home, vol, trash


def test_place_links_a_new_dir_to_scratch(env):
    home, vol, _ = env
    out = scratch.place(home / 'jobs' / 'j1')
    assert out.is_symlink() and os.readlink(out) == str(vol / 'jobs' / 'j1')
    (out / 'big.bin').write_bytes(b'x')
    assert (vol / 'jobs' / 'j1' / 'big.bin').exists()


def test_adopt_moves_a_fresh_small_dir_and_trashes_the_verified_original(env):
    home, vol, trash = env
    job = home / 'dev' / 'os' / 'c1_r1'
    job.mkdir(parents=True)
    (job / 'JOB.md').write_text('spec')
    scratch.adopt(job)
    assert job.is_symlink() and (vol / 'dev' / 'os' / 'c1_r1' / 'JOB.md').read_text() == 'spec'
    assert [p.name.startswith('c1_r1.scratch-moved-') for p in trash.iterdir()] == [True]


@pytest.mark.parametrize('kind', ['git', 'lane', 'big'])
def test_adopt_leaves_real_work_where_it_is(env, kind):
    home, vol, _ = env
    d = home / 'dev' / kind
    d.mkdir(parents=True)
    if kind == 'git':
        (d / '.git').mkdir()
    elif kind == 'lane':
        (d / 'LANE.json').write_text('{}')
    else:
        (d / 'data.bin').write_bytes(b'0' * (scratch.ADOPT_MAX_BYTES + 1))
    scratch.adopt(d)
    assert d.is_dir() and not d.is_symlink() and not (vol / 'dev' / kind).exists()


def test_adopt_skips_a_dir_a_process_is_working_in(env):
    home, vol, _ = env
    d = home / 'jobs' / 'busy'
    d.mkdir(parents=True)
    proc = subprocess.Popen(['/bin/sleep', '30'], cwd=d)
    try:
        time.sleep(0.3)
        scratch.adopt(d)
    finally:
        proc.kill()
    assert not d.is_symlink() and not (vol / 'jobs' / 'busy').exists()


def test_nothing_moves_without_a_scratch_root_or_outside_home(env, monkeypatch, tmp_path):
    home, vol, _ = env
    outside = tmp_path / 'elsewhere' / 'j'
    assert not scratch.place(outside).exists()
    assert scratch.target(home / '.local' / 'state' / 'x') is None
    monkeypatch.setenv('RH_SCRATCH_ROOT', '')
    assert not scratch.place(home / 'jobs' / 'j2').is_symlink()


def test_an_unmounted_volume_keeps_paths_internal(env, monkeypatch, tmp_path):
    home, _, _ = env
    monkeypatch.setenv('RH_SCRATCH_ROOT', '/Vol' + 'umes/NoSuchDrive-rh-test/home')
    assert scratch.target(home / 'jobs' / 'j3') is None
    assert not scratch.place(home / 'jobs' / 'j3').is_symlink()


def test_new_pods_harvest_to_the_real_scratch_path(env):
    home, vol, _ = env
    dest = home / 'dev' / 'os' / 'lane' / 'pod-harvest'
    assert scratch.harvest_dest(str(dest), 'p1') == str(vol / 'dev' / 'os' / 'lane' / 'pod-harvest')
    (dest / 'p0').mkdir(parents=True)
    assert scratch.harvest_dest(str(dest), 'p0') == str(dest)  # its snapshots stay where they are
    linked = home / 'dev' / 'offloaded'
    (vol / 'dev' / 'offloaded').mkdir(parents=True)
    linked.symlink_to(vol / 'dev' / 'offloaded')
    assert scratch.harvest_dest(str(linked / 'h'), 'p2') == str(vol / 'dev' / 'offloaded' / 'h')


def test_new_and_moved_harvests_under_the_lane_state_use_scratch(env):
    home, vol, _ = env
    relative = Path('.local/share/research-harness/lanes/example/results')
    dest, external = home / relative, vol / relative
    assert scratch.harvest_dest(str(dest), 'pod1') == str(external)
    dest.mkdir(parents=True)
    (external / 'pod2').mkdir(parents=True)
    (dest / 'pod2').symlink_to(external / 'pod2')
    assert scratch.harvest_dest(str(dest), 'pod2') == str(external)


def test_outputs_bypass_a_scratch_mirror_that_links_back_to_the_lane(env):
    home, vol, _ = env
    relative = Path('.local/share/research-harness/lanes/example')
    lane, mirror = home / relative, vol / relative
    lane.mkdir(parents=True)
    mirror.parent.mkdir(parents=True)
    mirror.symlink_to(lane)
    external = vol / 'lane-outputs' / relative
    runs = scratch.place(lane / 'runs', output=True)
    assert runs.resolve() == external / 'runs'
    assert scratch.output_link(runs, runs.resolve())
    assert scratch.harvest_dest(str(lane / 'results'), 'pod1') == str(external / 'results')


def test_launch_sh_adopts_its_work_dir():
    src = (Path(__file__).resolve().parents[1] / 'tools' / 'launch.sh').read_text()
    adopt = src.index('scratch.py" adopt "$dir"')
    assert adopt < src.index('cd "$dir" || exit 1')
