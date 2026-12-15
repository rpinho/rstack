"""Put new heavy output on the scratch volume (RH_SCRATCH_ROOT), keeping its usual path.

12-02 (owner: "Why are people not using my external drive?"): the m5's internal disk was at 17 GB free
while its external drive had 3.3 TB. RH_SCRATCH_ROOT (host env, e.g. /Volumes/<drive>/home) mirrors $HOME:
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


def target(path, *, output=False):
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
    if not rel.parts or (not output and rel.parts[0].startswith('.') and rel.parts[0] != '.worktrees'):
        return None  # Only explicit output callers may place work under dot-directories.
    if not mounted(base):
        return None
    dest = base / rel
    if output and not dest.parent.resolve().is_relative_to(base.resolve()):
        # A Scratch mirror can link back to an internal lane's authoritative metadata.
        dest = base / 'lane-outputs' / rel
        if not dest.parent.resolve().is_relative_to(base.resolve()):
            return None
    return dest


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


def place(path, *, output=False):
    """Make a not-yet-existing PATH a symlink to a fresh scratch directory. Returns PATH."""
    path = Path(os.path.abspath(os.path.expanduser(str(path))))
    try:
        if path.exists() or path.is_symlink():
            return path
        dest = target(path, output=output)
        if dest is None or (dest.exists() and (not output or not dest.is_dir() or dest.is_symlink())):
            return path
        dest.mkdir(parents=True, exist_ok=output)
        path.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(dest, path)
    except Exception as exc:  # RULE #1: the caller gets an ordinary directory instead
        print('scratch: kept {} internal ({})'.format(path, exc), file=sys.stderr)
    return path


def output_link(path, resolved):
    """Whether a configured output resolves to its own path under the Scratch mirror."""
    base = root()
    home = Path.home().resolve()
    if base is None or not path.is_relative_to(home) or not mounted(base) or not resolved.is_relative_to(base.resolve()):
        return False
    rel = path.relative_to(home)
    return any((prefix / rel).resolve() == resolved for prefix in (base, base / 'lane-outputs'))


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
            return place(path, output=True)
        if (path / 'LANE.json').exists() or not small(path):
            return path  # a lane or real work: the offload job moves idle ones
        dest = target(path, output=True)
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
    """Return a real Scratch destination for a new or already moved pod harvest."""
    try:
        base = root()
        if not dest or base is None or not mounted(base):
            return dest
        canonical = base.resolve()
        path = Path(dest)
        real = path.resolve()
        if real.is_relative_to(canonical):
            return str(real)
        pod = path / name
        if pod.exists():
            snapshot = pod.resolve()
            if snapshot.name == name and snapshot.is_relative_to(canonical):
                return str(snapshot.parent)
            return dest  # An existing harvest stays together until it is moved.
        moved = target(dest, output=True)
        if moved is None:
            return dest
        print('scratch: pod {} harvests to {}'.format(name, moved), file=sys.stderr)
        return str(moved.resolve())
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
