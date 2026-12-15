#!/usr/bin/env python3
"""Install rstack's skills, plus an optional private skills folder, into every agent harness.

    python3 scripts/install-skills.py            install or update
    python3 scripts/install-skills.py --dry-run  show what would change

Sources (a private skill with the same name wins):
    <repo>/skills/            public skills in this repo
    $RSTACK_PRIVATE_SKILLS    optional private folder (default ~/.config/rstack/skills)
    $RSTACK_SKILLS_EXCLUDE    optional file of skill names not to install, one per line, e.g. a public
                              skill you replace with a differently named private one
                              (default ~/.config/rstack/skills-exclude.txt)

Each skill is symlinked, so a `git pull` updates every harness at once. Targets:
    Claude Code   ~/.claude/skills
    Codex         ~/.codex/skills if it exists, else ~/.agents/skills
    Antigravity   ~/.gemini/config/plugins/rstack-harness/skills/ when that plugin is installed, else
                  ~/.gemini/config/skills/ when ~/.gemini/config and ~/.codex/skills exist (when ~/.codex/skills
                  is absent, Codex targets ~/.agents/skills which Antigravity also reads).
                  A name already in ~/.gemini/config/skills is skipped in the plugin, so Antigravity
                  never loads two skills with one name.
    Cursor        reads ~/.claude/skills itself, so it gets no folder of its own (avoids duplicates).

An existing entry is replaced only if it is a symlink that already resolves to one of the sources
(or is dangling). Anything else with the same name is left alone and reported.
"""
import argparse, os, sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PUB = REPO / 'skills'
PRIV = Path(os.environ.get('RSTACK_PRIVATE_SKILLS', Path.home() / '.config/rstack/skills')).expanduser()
EXCL = Path(os.environ.get('RSTACK_SKILLS_EXCLUDE', Path.home() / '.config/rstack/skills-exclude.txt')).expanduser()


def sources():
    skip = set()
    if EXCL.is_file():
        skip = {l.split('#')[0].strip() for l in EXCL.read_text().splitlines()} - {''}
    out = {}
    for root in (PUB, PRIV):
        if root.is_dir():
            for d in sorted(root.iterdir()):
                if (d / 'SKILL.md').is_file() and d.name not in skip:
                    out[d.name] = d.resolve()
    return out


def targets(home):
    t = [('Claude Code', home / '.claude/skills', set())]
    agents = home / '.agents/skills'
    codex = home / '.codex/skills'
    t.append(('Codex', codex if codex.is_dir() else agents, set()))
    gem = home / '.gemini/config'
    plugin = gem / 'plugins/rstack-harness'
    if (plugin / 'plugin.json').is_file():
        standalone = gem / 'skills'
        skip = {p.name for p in standalone.iterdir()} if standalone.is_dir() else set()
        t.append(('Antigravity', plugin / 'skills', skip))
    elif gem.is_dir() and codex.is_dir():
        t.append(('Antigravity', gem / 'skills', set()))
    return t


def replaceable(p, real_sources, roots):
    if not p.is_symlink():
        return False
    real = Path(os.path.realpath(p))
    if not real.exists() or real in real_sources:
        return True
    return any(str(real).startswith(str(r) + os.sep) for r in roots)


def install(label, target, skip, src, dry):
    print(f'{label}: {target}')
    real_sources = set(src.values())
    roots = [r.resolve() for r in (PUB, PRIV) if r.exists()]
    if not dry:
        target.mkdir(parents=True, exist_ok=True)
    for name, path in src.items():
        if name in skip:
            print(f'  skip {name}: already a standalone skill there')
            continue
        dst = target / name
        if dst.exists() or dst.is_symlink():
            if not replaceable(dst, real_sources, roots):
                print(f'  skip {name}: exists and is not a link to an rstack source')
                continue
            if Path(os.path.realpath(dst)) == path:
                continue
            if not dry:
                dst.unlink()
        print(f'  {"would link" if dry else "link"} {name}')
        if not dry:
            dst.symlink_to(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    src = sources()
    if not src:
        sys.exit(f'no skills found in {PUB} or {PRIV}')
    for label, target, skip in targets(Path.home()):
        install(label, target, skip, src, a.dry_run)
    print(f'done: {len(src)} skills')


if __name__ == '__main__':
    main()
