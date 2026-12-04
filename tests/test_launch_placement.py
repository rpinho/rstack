import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'harness'))
import launch_placement as placement


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    spec = tmp_path / 'job.md'
    spec.write_text('Peak RSS: 6 GB\n')
    monkeypatch.setenv('RH_LAUNCH_FALLBACK_HOST', 'm4')
    monkeypatch.setenv('LAUNCH_DISK_FLOOR_GB', '30')
    monkeypatch.setattr(placement.os, 'cpu_count', lambda: 18)
    monkeypatch.setattr(placement.os, 'getloadavg', lambda: (15, 20, 25))
    remote = dict(cores=10, load=2.5, head=None, disk=38 * placement.GIB,
                  free=9 * placement.GIB, guard_age=3, job_cap=8 * placement.GIB,
                  total_cap=11 * placement.GIB)

    def probe(argv):
        assert argv[-2] == 'm4'
        assert 'test -d ' in argv[-1] and 'launch_placement.py' in argv[-1]
        return json.dumps(remote)

    monkeypatch.setattr(placement, 'command', probe)
    return spec, remote


def test_an_overloaded_controller_uses_a_prepared_fallback(tmp_path, prepared):
    spec, _ = prepared
    assert placement.choose(tmp_path, spec) == ('m4', 6 * placement.GIB, 9 * placement.GIB)


@pytest.mark.parametrize('change', [
    {'load': 10}, {'head': 'different-commit'}, {'disk': 0}, {'free': 0},
    {'guard_age': 31}, {'job_cap': 9 * placement.GIB}, {'total_cap': 12 * placement.GIB},
])
def test_an_unprepared_or_full_fallback_leaves_work_local(tmp_path, prepared, change):
    spec, remote = prepared
    remote.update(change)
    assert placement.choose(tmp_path, spec) is None


def test_a_healthy_controller_or_oversize_job_avoids_ssh(tmp_path, prepared, monkeypatch):
    spec, _ = prepared
    def unexpected(_):
        pytest.fail('no fallback probe was needed')
    monkeypatch.setattr(placement, 'command', unexpected)
    monkeypatch.setattr(placement.os, 'getloadavg', lambda: (20, 18, 20))
    assert placement.choose(tmp_path, spec) is None
    monkeypatch.setattr(placement.os, 'getloadavg', lambda: (20, 19, 20))
    spec.write_text('Peak RSS: 8.1 GB\n')
    assert placement.choose(tmp_path, spec) is None


def test_an_unreachable_fallback_does_not_stop_the_job(tmp_path, prepared, monkeypatch, capsys):
    spec, _ = prepared
    def unreachable(argv):
        raise subprocess.CalledProcessError(255, argv)
    monkeypatch.setattr(placement, 'command', unreachable)
    assert placement.main(['pick', str(tmp_path), str(spec)]) == 0
    assert not capsys.readouterr().out


def test_live_job_reservations_fit_under_the_total_cap(tmp_path):
    cost = placement.GIB
    (tmp_path / 'running.job').write_text(f'pid={os.getpid()}\nhost=m4\nplacement_bytes={8 * cost}\n')
    (tmp_path / 'finished.finished').write_text(f'pid={os.getpid()}\nhost=m4\nplacement_bytes={6 * cost}\n')
    (tmp_path / 'local.job').write_text(f'pid={os.getpid()}\n')
    assert placement.fits(tmp_path, 'm4', 3 * cost, 11 * cost)
    assert not placement.fits(tmp_path, 'm4', 4 * cost, 11 * cost)
