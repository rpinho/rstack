"""Backend-neutral job launcher subcommand (`rh launch`). Python 3.9+, stdlib only.

Resolves the committed launcher (`launcher/launch.sh` in an installed root, or
`tools/launch.sh` in a repo checkout) and forwards arguments with sensible
defaults that always yield to caller environment variables (including values
loaded from ~/.config/research-harness/env by settings.py).
"""
import argparse
import os
from pathlib import Path
import shlex
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent
BACKENDS = ('codex', 'claude', 'agy')


def arguments(sub):
    a = sub.add_parser(
        'launch',
        help='launch a worker job via the committed launcher (codex, claude, or agy)',
        description=(
            'Backend-neutral wrapper around launcher/launch.sh. Sets sensible '
            'defaults for LAUNCH_WORK_ROOT, LAUNCH_ARTIFACT_DIR, LAUNCH_STATE, '
            'LAUNCH_LANE_ROOT, LAUNCH_YIELD_LEDGER, LAUNCH_DETACH=tmux, and '
            'LAUNCH_PREAMBLE while always yielding to caller environment variables.'
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            'Environment defaults (caller env always wins):\n'
            '  LAUNCH_TARGET          explicit path to launch.sh\n'
            '  LAUNCH_WORK_ROOT       $RH_WORK_ROOT, else current working directory\n'
            '  LAUNCH_ARTIFACT_DIR    $RH_ARTIFACT_DIR, else <work-root>/_codex if present, else <work-root>/.runtime/jobs\n'
            '  LAUNCH_STATE           ~/.local/state/jobs\n'
            '  LAUNCH_LANE_ROOT       $LAUNCH_IDEA_ROOT, else --root / $RH_ROOT\n'
            '  LAUNCH_YIELD_LEDGER    ~/.local/state/job-yield.jsonl\n'
            '  LAUNCH_DETACH          tmux (set empty or "none" to disable)\n'
            '  LAUNCH_PREAMBLE        <artifact-dir>/FRONT.md if present\n'
            '  AGENT_BACKEND          codex, claude, or agy (or pass --backend)\n'
        ),
    )
    a.add_argument('job', help='job name (spec stem in LAUNCH_ARTIFACT_DIR) or path to spec without .md')
    a.add_argument('workdir', help='working directory (absolute, or relative to LAUNCH_WORK_ROOT)')
    a.add_argument('--backend', choices=BACKENDS, help='executor backend (sets LAUNCH_BACKEND)')
    a.add_argument('--lane', help='explicit lane name (sets LAUNCH_LANE)')
    a.add_argument('--role', help='worker role forwarded to launch.sh --role')
    a.add_argument('--made-by', help='producer model forwarded to launch.sh --made-by')
    a.add_argument('--explore', help='explore model forwarded to launch.sh --explore')
    a.add_argument('--model', help='explicit model override forwarded to launch.sh --model')
    a.add_argument('--model-override', help='reason for --model override forwarded to launch.sh --model-override')
    a.add_argument('--host', help='ssh alias forwarded to launch.sh --host')
    a.add_argument('--dry-run', action='store_true',
                   help='print resolved launcher command and LAUNCH_* environment; do not run')
    return a


def find_launcher(root, env=None):
    env = os.environ if env is None else env
    explicit = env.get('LAUNCH_TARGET', '').strip()
    if explicit:
        target = Path(explicit).expanduser()
        if target.is_file():
            return target
        raise ValueError('launcher target missing: ' + str(target))

    root_dir = Path(root).expanduser().resolve()
    candidates = [root_dir / 'launcher/launch.sh']
    if root_dir.name == 'harness':
        candidates.append(root_dir.parent / 'tools/launch.sh')
    candidates.append(root_dir / 'tools/launch.sh')
    candidates.append(ROOT / 'launcher/launch.sh')
    if ROOT.name == 'harness':
        candidates.append(ROOT.parent / 'tools/launch.sh')

    seen = set()
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if candidate.is_file():
            return candidate
    raise ValueError('launcher missing under {}; run harness-sync'.format(root_dir))


def build_env(root, args, base_env=None, home=None, cwd=None):
    env = dict(os.environ if base_env is None else base_env)
    home_dir = Path.home() if home is None else Path(home)
    cwd_dir = Path.cwd() if cwd is None else Path(cwd)
    root_resolved = Path(root).expanduser().resolve()

    agent_backend = env.get('AGENT_BACKEND', '').strip()
    launch_backend = env.get('LAUNCH_BACKEND', '').strip()
    if args.backend:
        if agent_backend and agent_backend != args.backend:
            raise ValueError('AGENT_BACKEND={} and --backend {} disagree'.format(agent_backend, args.backend))
        env['LAUNCH_BACKEND'] = args.backend
        effective_backend = args.backend
    else:
        if agent_backend and launch_backend and agent_backend != launch_backend:
            raise ValueError('AGENT_BACKEND={} and LAUNCH_BACKEND={} disagree'.format(agent_backend, launch_backend))
        effective_backend = agent_backend or launch_backend or 'codex'

    if args.lane:
        env['LAUNCH_LANE'] = args.lane

    work_root = env.get('LAUNCH_WORK_ROOT') or env.get('RH_WORK_ROOT') or str(cwd_dir)
    env['LAUNCH_WORK_ROOT'] = work_root

    if not env.get('LAUNCH_ARTIFACT_DIR'):
        artifact_default = env.get('RH_ARTIFACT_DIR')
        if not artifact_default:
            codex_dir = Path(work_root) / '_codex'
            artifact_default = str(codex_dir) if codex_dir.is_dir() else str(Path(work_root) / '.runtime/jobs')
        env['LAUNCH_ARTIFACT_DIR'] = artifact_default

    if not env.get('LAUNCH_STATE'):
        env['LAUNCH_STATE'] = str(home_dir / '.local/state/jobs')

    if not env.get('LAUNCH_LANE_ROOT'):
        env['LAUNCH_LANE_ROOT'] = env.get('LAUNCH_IDEA_ROOT') or str(root_resolved)

    if not env.get('LAUNCH_YIELD_LEDGER'):
        env['LAUNCH_YIELD_LEDGER'] = str(home_dir / '.local/state/job-yield.jsonl')

    env.setdefault('LAUNCH_DETACH', 'tmux')

    if not env.get('LAUNCH_CODEX_SANDBOX'):
        env['LAUNCH_CODEX_SANDBOX'] = 'bypass'
    if not env.get('LAUNCH_CLAUDE_TOOLS'):
        env['LAUNCH_CLAUDE_TOOLS'] = 'Read,Write,Edit,Bash,Glob,Grep'
    if not env.get('LAUNCH_CLAUDE_BUDGET'):
        env['LAUNCH_CLAUDE_BUDGET'] = '5.00'

    if 'LAUNCH_NOTIFY_COMMAND' not in env:
        tg = env.get('RH_TELL_GENERAL') or shutil.which('tell-general')
        if not tg and (home_dir / '.local/bin/tell-general').is_file():
            tg = str(home_dir / '.local/bin/tell-general')
        if tg:
            env['LAUNCH_NOTIFY_COMMAND'] = tg + ' fyi'

    if 'LAUNCH_PREAMBLE' not in env:
        front = Path(env['LAUNCH_ARTIFACT_DIR']) / 'FRONT.md'
        if front.is_file():
            preambles = [str(front)]
            friends_goal = Path(work_root) / 'friends_queue/GOAL.md'
            if Path(args.job).name.startswith('friends_') and friends_goal.is_file():
                preambles.append(str(friends_goal))
            env['LAUNCH_PREAMBLE'] = ':'.join(preambles)

    # A Claude job's ranked role is builder (batch ranks a Codex model first).
    if effective_backend == 'claude' and not args.role and not env.get('LAUNCH_ROLE'):
        env['LAUNCH_ROLE'] = 'builder'

    return env


def build_command(launcher, args):
    zsh = '/bin/zsh' if Path('/bin/zsh').is_file() else (shutil.which('zsh') or 'zsh')
    cmd = [zsh, str(launcher), args.job, args.workdir]
    for flag, value in (
        ('--role', args.role),
        ('--made-by', args.made_by),
        ('--explore', args.explore),
        ('--model', args.model),
        ('--model-override', args.model_override),
        ('--host', args.host),
    ):
        if value is not None:
            cmd.extend([flag, value])
    return cmd


def main(root, args, harness=None):
    env = build_env(root, args)
    launcher = find_launcher(root, env)
    cmd = build_command(launcher, args)
    if args.dry_run:
        print(shlex.join(cmd))
        for key in sorted(env):
            if key == 'AGENT_BACKEND' or key.startswith('LAUNCH_'):
                print('{}={}'.format(key, env[key]))
        return 0
    return subprocess.run(cmd, env=env).returncode
