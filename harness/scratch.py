"""Put new heavy output on the scratch volume (RH_SCRATCH_ROOT), keeping its usual path.

12-02 (owner: "Why are people not using my external drive?"): the m5's internal disk was at 17 GB free
while /Volumes/Scratch had 3.3 TB. RH_SCRATCH_ROOT (host env, e.g. /Volumes/Scratch/home) mirrors $HOME:
~/jobs/x lives at $RH_SCRATCH_ROOT/jobs/x with a symlink back, the layout the idle-folder offload uses.

  place(path)   a path that does not exist yet becomes a symlink to a new scratch directory
  adopt(path)   the same for a directory that already exists but is fresh and small (a job dir holding
                only its spec): its contents move, then the symlink replaces it
  target(path)  where a path under $HOME goes on scratch (pod harvests record this real path)

RULE #1: this never stops anything. With no RH_SCRATCH_ROOT, the volume unmounted or unwritable, a path
outside $HOME, or any error, the path stays where it was and the caller carries on.

CLI: python3 scratch.py place|adopt|target PATH  (prints the path to use; exit 0 unless misused)
"""
import os
import shutil
import sys
import time
from pathlib import Path

ADOPT_MAX_BYTES = 5 * 1024 * 1024
ADOPT_MAX_FILES = 200


def root():
    value = os.environ.get('RH_SCRATCH_ROOT')
    if value is None:
        try:
            import settings  # loads the host env file into os.environ
            value = os.environ.get('RH_SCRATCH_ROOT')
        except Exception:
            value = None
    if not value:
        return None
    path = Path(value).expanduser()
    return path if path.is_absolute() else None


def target(path):
    """The scratch location for PATH, or None when it does not belong there."""
    base = root()
    if base is None:
        return None
    path = Path(os.path.abspath(os.path.expanduser(str(path))))
    home = Path(os.path.realpath(Path.home()))
    try:
        rel = Path(os.path.realpath(path.parent)).relative_to(home) / path.name
    except ValueError:
        return None  # outside $HOME, or already on scratch through a linked parent
    if not rel.parts or rel.parts[0].startswith('.') and rel.parts[0] not in ('.worktrees',):
        return None  # $HOME itself and its config/state dot-dirs stay internal
    if not mounted(base):
        return None
    return base / rel


def mounted(base):
    """The volume holding BASE is mounted and writable (an unplugged drive leaves an empty /Volumes dir)."""
    probe = base
    while not probe.exists():
        probe = probe.parent
    try:
        if Path(probe).resolve().parts[:2] == ('/', 'Volumes') and len(Path(probe).resolve().parts) >= 3:
            volume = Path(*Path(probe).resolve().parts[:3])
            if not os.path.ismount(volume):
                return False
        return os.access(probe, os.W_OK)
    except OSError:
        return False


def place(path):
    """Make a not-yet-existing PATH a symlink to a fresh scratch directory. Returns PATH."""
    path = Path(os.path.abspath(os.path.expanduser(str(path))))
    try:
        if path.exists() or path.is_symlink():
            return path
        dest = target(path)
        if dest is None or dest.exists():
            return path
        dest.mkdir(parents=True)
        path.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(dest, path)
    except Exception as exc:  # RULE #1: the caller gets an ordinary directory instead
        print('scratch: kept {} internal ({})'.format(path, exc), file=sys.stderr)
    return path


def small(path):
    files = size = 0
    for parent, dirs, names in os.walk(path):
        if '.git' in dirs or '.lake' in dirs:
            return False
        for name in names:
            files += 1
            try:
                size += os.lstat(os.path.join(parent, name)).st_size
            except OSError:
                return False
            if files > ADOPT_MAX_FILES or size > ADOPT_MAX_BYTES:
                return False
    return True


def adopt(path):
    """Move a fresh, small, real directory to scratch and link it back. Returns PATH."""
    path = Path(os.path.abspath(os.path.expanduser(str(path))))
    try:
        if path.is_symlink() or not path.is_dir():
            return place(path)
        if (path / 'LANE.json').exists() or not small(path):
            return path  # a lane or real work: the offload job moves idle ones
        dest = target(path)
        if dest is None or dest.exists() or in_use(path):
            return path
        stage = dest.with_name(dest.name + '.adopting-{}'.format(os.getpid()))
        stage.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(path, stage, symlinks=True)
        if listing(stage) != listing(path):
            raise OSError('copy on scratch differs from the original')
        aside = path.with_name(path.name + '.scratch-moved-{}'.format(int(time.time())))
        os.rename(path, aside)
        try:
            os.rename(stage, dest)
            os.symlink(dest, path)
        except Exception:
            os.rename(aside, path)
            raise
    except Exception as exc:
        print('scratch: kept {} internal ({})'.format(path, exc), file=sys.stderr)
        return path
    try:
        import storage
        storage.trash(aside)  # the verified original goes to the Trash, never a permanent delete
    except Exception as exc:
        print('scratch: {} is on scratch; the original stays at {} ({})'.format(path, aside, exc), file=sys.stderr)
    return path



def harvest_dest(dest, name):
    """Where a NEW pod's harvest goes: the scratch copy of DEST, as a real path. The harvest will not follow symlinked
    parents (harvest.local_path), so a pod records the scratch path itself, not a link to it. A pod whose
    snapshots already exist under DEST keeps DEST."""
    try:
        base = root()
        if not dest or base is None or not mounted(base) or (Path(dest) / name).exists():
            return dest
        real = os.path.realpath(dest)
        if real == str(base) or real.startswith(str(base) + os.sep):
            return real  # already on scratch through a linked parent
        moved = target(dest)
        if moved is None:
            return dest
        print('scratch: pod {} harvests to {}'.format(name, moved), file=sys.stderr)
        return str(moved)
    except Exception:
        return dest


def listing(path):
    """Relative path, type, size and bytes of every entry: the copy check (the dirs are small)."""
    out = []
    for parent, dirs, names in os.walk(path):
        for name in sorted(dirs + names):
            full = os.path.join(parent, name)
            st = os.lstat(full)
            body = None
            if os.path.islink(full):
                body = os.readlink(full)
            elif os.path.isfile(full):
                with open(full, 'rb') as handle:
                    body = handle.read()
            out.append((os.path.relpath(full, path), st.st_mode & 0o170000, st.st_size, body))
    return sorted(out)


def in_use(path):
    """A process has its cwd or an open file in PATH: moving it would strand that process. Unknown counts as in use."""
    try:
        import subprocess
        found = subprocess.run(['/usr/sbin/lsof', '-t', '+d', str(path)], capture_output=True, text=True, timeout=30)
        return bool(found.stdout.strip()) or found.returncode not in (0, 1)
    except Exception:
        return True


def main(argv):
    if len(argv) != 2 or argv[0] not in ('place', 'adopt', 'target'):
        print(__doc__.strip().splitlines()[-1], file=sys.stderr)
        return 2
    if argv[0] == 'target':
        print(target(argv[1]) or '')
    else:
        print(globals()[argv[0]](argv[1]))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
