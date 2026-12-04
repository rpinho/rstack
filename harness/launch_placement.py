"""Choose a prepared fallback host for a declared compute job."""

import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time

import settings


GIB = 1024 ** 3
PEAK = re.compile(r'^\s*Peak RSS:\s*([0-9]+(?:\.[0-9]+)?)\s*Gi?B\b', re.I | re.M)
ALIAS = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,62}')


def command(argv):
    return subprocess.check_output(argv, text=True, timeout=8, stderr=subprocess.DEVNULL).strip()


def head(workdir):
    if (workdir / '.git').exists():
        return command(['git', '-C', str(workdir), 'rev-parse', 'HEAD'])
    return None


def probe(workdir):
    """Report resources and the guard actually running on the execution host."""
    heartbeat = Path.home() / '.local/state/mem-guard/heartbeat'
    guard = json.loads(heartbeat.read_text())
    os.kill(int(guard['pid']), 0)
    physical = int(command(['sysctl', '-n', 'hw.memsize']))
    pressure = command(['memory_pressure', '-Q'])
    free = int(re.search(r'System-wide memory free percentage: (\d+)%', pressure).group(1))
    return dict(cores=os.cpu_count(), load=os.getloadavg()[1], head=head(workdir),
                disk=shutil.disk_usage(workdir).free, free=physical * free / 100,
                guard_age=time.time() - heartbeat.stat().st_mtime,
                job_cap=guard['job_cap_bytes'], total_cap=guard['total_cap_bytes'])


def usable(remote, peak, local_head, disk_floor):
    return (remote['load'] + 1 <= remote['cores'] and remote['head'] == local_head
            and remote['free'] >= peak and remote['disk'] >= disk_floor
            and 0 <= remote['guard_age'] <= 30
            and peak <= remote['job_cap'] <= 8 * GIB
            and remote['job_cap'] <= remote['total_cap'] < 12 * GIB)


def fits(registry, host, peak, budget):
    """Count only live automatic placements in the launcher's existing registry."""
    reserved = 0
    for filename in [*registry.glob('*.job'), *registry.glob('paths/*.job')]:
        try:
            row = dict(line.split('=', 1) for line in filename.read_text().splitlines() if '=' in line)
            if row.get('host') != host or 'placement_bytes' not in row:
                continue
            pid, size = int(row['pid']), int(row['placement_bytes'])
            if pid <= 0 or size <= 0:
                continue
            os.kill(pid, 0)
            reserved += size
        except (OSError, ValueError, KeyError):
            continue
    return reserved + peak <= budget


def choose(workdir, spec):
    host = os.environ.get('RH_LAUNCH_FALLBACK_HOST', '')
    if not ALIAS.fullmatch(host) or os.getloadavg()[1] <= (os.cpu_count() or 1):
        return None
    match = PEAK.search(spec.read_text())
    if not match:
        return None
    peak = round(float(match.group(1)) * GIB)
    if not 0 < peak <= 8 * GIB:
        return None
    disk_floor = float(os.environ.get('LAUNCH_DISK_FLOOR_GB', '30')) * GIB
    ssh = shlex.split(os.environ.get('LAUNCH_SSH', 'ssh'))
    remote_command = ('test -d {path} && '
                      '/usr/bin/python3 "$HOME/.local/share/research-harness/launch_placement.py" '
                      'probe {path}').format(path=shlex.quote(str(workdir)))
    remote = json.loads(command(ssh + ['-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5',
                                       host, remote_command]))
    if usable(remote, peak, head(workdir), disk_floor):
        return host, peak, int(min(remote['total_cap'], remote['free']))
    return None


def main(argv):
    mode, path, *rest = argv
    try:
        if mode == 'probe':
            print(json.dumps(probe(Path(path))))
        elif mode == 'fits':
            host, peak, budget = rest
            return 0 if fits(Path(path), host, int(peak), int(budget)) else 1
        else:
            choice = choose(Path(path), Path(rest[0]))
            if choice:
                print(*choice, sep='\n')
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, AttributeError):
        if mode != 'pick':
            return 1
        # An unavailable fallback leaves the launch on its normal host.
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
