import os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / 'scripts/install-skills.py'
NAMES = {d.name for d in (ROOT / 'skills').iterdir() if (d / 'SKILL.md').is_file()}


def run(home, *args, priv=None, excl=None):
    env = dict(os.environ, HOME=str(home), RSTACK_PRIVATE_SKILLS=str(priv or home / 'none'),
               RSTACK_SKILLS_EXCLUDE=str(excl or home / 'none.txt'))
    return subprocess.run([sys.executable, str(SCRIPT), *args], env=env, capture_output=True, text=True, check=True).stdout


def test_links_into_claude_and_agents_and_is_idempotent(tmp_path):
    run(tmp_path)
    for d in (tmp_path / '.claude/skills', tmp_path / '.agents/skills'):
        assert {p.name for p in d.iterdir()} == NAMES
        assert all((d / n).is_symlink() for n in NAMES)
    assert not (tmp_path / '.cursor').exists()
    assert ' link ' not in run(tmp_path)               # second run changes nothing


def test_uses_codex_folder_and_antigravity_plugin_without_duplicates(tmp_path):
    (tmp_path / '.codex/skills').mkdir(parents=True)
    plugin = tmp_path / '.gemini/config/plugins/rstack-harness'
    (plugin / 'skills').mkdir(parents=True)
    (plugin / 'plugin.json').write_text('{}')
    standalone = tmp_path / '.gemini/config/skills/voice'
    standalone.mkdir(parents=True)
    run(tmp_path)
    assert {p.name for p in (tmp_path / '.codex/skills').iterdir()} == NAMES
    assert not (tmp_path / '.agents').exists()
    assert {p.name for p in (plugin / 'skills').iterdir()} == NAMES - {'voice'}
    assert [p.name for p in (tmp_path / '.gemini/config/skills').iterdir()] == ['voice']


def test_leaves_foreign_entries_alone_and_private_wins(tmp_path):
    claude = tmp_path / '.claude/skills'
    (claude / 'orchestrator').mkdir(parents=True)
    (claude / 'orchestrator/SKILL.md').write_text('mine')
    priv = tmp_path / 'private'
    (priv / 'voice').mkdir(parents=True)
    (priv / 'voice/SKILL.md').write_text('---\nname: voice\ndescription: private\n---\n')
    out = run(tmp_path, priv=priv)
    assert 'skip orchestrator' in out
    assert (claude / 'orchestrator/SKILL.md').read_text() == 'mine'
    assert os.path.realpath(claude / 'voice') == str((priv / 'voice').resolve())


def test_dry_run_writes_nothing(tmp_path):
    run(tmp_path, '--dry-run')
    assert not (tmp_path / '.claude').exists() and not (tmp_path / '.agents').exists()


def test_exclude_file(tmp_path):
    excl = tmp_path / 'ex.txt'
    excl.write_text('voice  # replaced by my own\n')
    run(tmp_path, excl=excl)
    assert {p.name for p in (tmp_path / '.claude/skills').iterdir()} == NAMES - {'voice'}
