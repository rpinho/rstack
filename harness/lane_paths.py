"""Canonical lane names and enumeration; directory symlinks are aliases."""
from pathlib import Path
import re
import sys


def resolve_lane(root, name, *, must_exist=True):
    """Return the canonical name of an existing lane under root/lanes.

    Alias chains are allowed, but must end at a direct child of this lanes root.
    Broken links and loops are ordinary command errors, not tracebacks.
    must_exist=False also accepts historical labels whose directories are gone.
    """
    if not isinstance(name, str) or not re.fullmatch(r'[a-z0-9][a-z0-9_-]*', name):
        raise ValueError('invalid lane name')
    base = Path(root).expanduser() / 'lanes'
    lane = base / name
    if lane.is_symlink():
        try:
            target = lane.resolve(strict=True)
        except FileNotFoundError:
            raise ValueError('dangling lane alias: ' + str(lane)) from None
        except (OSError, RuntimeError) as exc:
            raise ValueError('invalid lane alias {}: {}'.format(lane, exc)) from None
        if target.parent != base.resolve() or not target.is_dir():
            raise ValueError('lane alias must target a lane directory in {}: {}'.format(base, lane))
        if not re.fullmatch(r'[a-z0-9][a-z0-9_-]*', target.name):
            raise ValueError('invalid lane name: ' + target.name)
        return target.name
    if must_exist and not lane.is_dir():
        raise ValueError('lane directory missing: ' + str(lane))
    return name


def lane_dirs(root):
    """Yield real lane directories once, sorted; report unusable aliases to stderr."""
    base = Path(root).expanduser() / 'lanes'
    if not base.is_dir():
        return
    for lane in sorted(base.iterdir()):
        if not re.fullmatch(r'[a-z0-9][a-z0-9_-]*', lane.name):
            # 12-11: the 11-30 Scratch move left the mirror copies as symlinks (friends.m5-mirror-1116), and
            # every rh call printed "invalid lane name" for each; x-route logged it as the cause of the
            # Grok failures. A name that cannot be a lane is not one: skip it quietly, as for directories.
            continue
        if lane.is_symlink():
            try:
                resolve_lane(root, lane.name)
            except ValueError as exc:
                print(str(exc), file=sys.stderr)
        elif lane.is_dir() and re.fullmatch(r'[a-z0-9][a-z0-9_-]*', lane.name):
            # 11-29: copies kept beside a lane (math.m5-mirror-1127, open-source.m5-pre-cut-1130) are not lanes;
            # they doubled `rh ideas show` matches and stopped `rh lanes cadence` at 'unsafe lane name'.
            yield lane
