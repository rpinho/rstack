"""Unit tests for the backend-neutral `rh launch` subcommand."""
import contextlib
import io
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import launch
import rh


class RhLaunchTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / 'installed-root'
        self.root.mkdir()
        self.work = self.base / 'workspace'
        self.work.mkdir()

    def _make_stub_launcher(self, path, exit_code=0, capture_file=None):
        path.parent.mkdir(parents=True, exist_ok=True)
        write_block = (
            f'open({str(capture_file)!r}, "w").write(json.dumps(out, sort_keys=True))\n'
            if capture_file else 'print(json.dumps(out, sort_keys=True))\n'
        )
        path.write_text(
            '#!/bin/zsh\n'
            'python3 - "$@" <<\'PY\'\n'
            'import json, os, sys\n'
            'out = {"argv": sys.argv[1:], "env": {k: v for k, v in os.environ.items() if k.startswith("LAUNCH_") or k == "AGENT_BACKEND"}}\n'
            + write_block +
            'PY\n'
            f'exit {exit_code}\n'
        )
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
        return path

    def _cli(self, *args, env=None):
        out, err = io.StringIO(), io.StringIO()
        clean_env = {k: v for k, v in os.environ.items() if not k.startswith('LAUNCH_') and k != 'AGENT_BACKEND'}
        if env:
            clean_env.update(env)
        with patch.dict('os.environ', clean_env, clear=True):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = rh.main(['--root', str(self.root)] + list(args))
        return code, out.getvalue(), err.getvalue()

    def test_help_exits_zero_and_documents_flags_and_env(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as cm:
                rh.main(['launch', '--help'])
        self.assertEqual(cm.exception.code, 0)
        text = out.getvalue()
        for token in ('job', 'workdir', '--backend', '--role', '--host', '--dry-run',
                      'LAUNCH_WORK_ROOT', 'LAUNCH_ARTIFACT_DIR', 'LAUNCH_DETACH', 'LAUNCH_PREAMBLE'):
            self.assertIn(token, text)

    def test_find_launcher_prefers_target_then_installed_then_repo(self):
        installed = self._make_stub_launcher(self.root / 'launcher/launch.sh')
        self.assertEqual(launch.find_launcher(self.root, env={}).resolve(), installed.resolve())

        custom = self._make_stub_launcher(self.base / 'custom/launch.sh')
        self.assertEqual(launch.find_launcher(self.root, env={'LAUNCH_TARGET': str(custom)}).resolve(), custom.resolve())

        with self.assertRaises(ValueError):
            launch.find_launcher(self.root, env={'LAUNCH_TARGET': str(self.base / 'missing.sh')})

        # Checkout root falls back to repo tools/launch.sh
        repo_launch = launch.find_launcher(ROOT, env={})
        self.assertEqual(repo_launch.resolve(), (ROOT.parent / 'tools/launch.sh').resolve())

    def test_dry_run_prints_command_and_defaults_without_running(self):
        marker = self.base / 'should_not_exist'
        stub = self.root / 'launcher/launch.sh'
        stub.parent.mkdir(parents=True)
        stub.write_text(f'#!/bin/zsh\ntouch {marker}\n')
        stub.chmod(0o755)

        codex_dir = self.work / '_codex'
        codex_dir.mkdir()
        front = codex_dir / 'FRONT.md'
        front.write_text('# rules\n')

        code, out, err = self._cli(
            'launch', 'demo_job', 'subdir',
            '--backend', 'agy', '--role', 'builder', '--host', 'm5', '--dry-run',
            env={'LAUNCH_WORK_ROOT': str(self.work)},
        )
        self.assertEqual(code, 0, err)
        self.assertFalse(marker.exists())
        self.assertIn(str(stub), out)
        self.assertIn('demo_job subdir --role builder --host m5', out)
        self.assertIn('LAUNCH_BACKEND=agy', out)
        self.assertIn('LAUNCH_DETACH=tmux', out)
        self.assertIn(f'LAUNCH_WORK_ROOT={self.work}', out)
        self.assertIn(f'LAUNCH_ARTIFACT_DIR={codex_dir}', out)
        self.assertIn(f'LAUNCH_LANE_ROOT={self.root.resolve()}', out)
        self.assertIn(f'LAUNCH_PREAMBLE={front}', out)

    def test_caller_env_overrides_and_opt_outs_win(self):
        stub = self._make_stub_launcher(self.root / 'launcher/launch.sh')
        codex_dir = self.work / '_codex'
        codex_dir.mkdir()
        (codex_dir / 'FRONT.md').write_text('# rules\n')

        custom_state = self.base / 'custom-state'
        custom_artifacts = self.base / 'custom-artifacts'
        code, out, err = self._cli(
            'launch', 'demo_job', str(self.work), '--dry-run',
            env={
                'LAUNCH_WORK_ROOT': str(self.work),
                'LAUNCH_ARTIFACT_DIR': str(custom_artifacts),
                'LAUNCH_STATE': str(custom_state),
                'LAUNCH_DETACH': '',
                'LAUNCH_PREAMBLE': '',
                'LAUNCH_NOTIFY_COMMAND': '',
                'LAUNCH_CODEX_SANDBOX': 'workspace-write',
            },
        )
        self.assertEqual(code, 0, err)
        self.assertIn(str(stub), out)
        self.assertIn(f'LAUNCH_ARTIFACT_DIR={custom_artifacts}', out)
        self.assertIn(f'LAUNCH_STATE={custom_state}', out)
        self.assertIn('LAUNCH_DETACH=\n', out)
        self.assertIn('LAUNCH_PREAMBLE=\n', out)
        self.assertIn('LAUNCH_NOTIFY_COMMAND=\n', out)
        self.assertIn('LAUNCH_CODEX_SANDBOX=workspace-write', out)

    def test_claude_backend_defaults_role_to_builder_and_detects_disagreement(self):
        self._make_stub_launcher(self.root / 'launcher/launch.sh')
        code, out, err = self._cli('launch', 'demo_job', str(self.work), '--backend', 'claude', '--dry-run')
        self.assertEqual(code, 0, err)
        self.assertIn('LAUNCH_BACKEND=claude', out)
        self.assertIn('LAUNCH_ROLE=builder', out)

        # Explicit LAUNCH_ROLE is preserved
        code, out, err = self._cli(
            'launch', 'demo_job', str(self.work), '--backend', 'claude', '--dry-run',
            env={'LAUNCH_ROLE': 'referee'},
        )
        self.assertEqual(code, 0, err)
        self.assertIn('LAUNCH_ROLE=referee', out)

        # Disagreement between AGENT_BACKEND and --backend fails cleanly
        code, _, err = self._cli(
            'launch', 'demo_job', str(self.work), '--backend', 'agy', '--dry-run',
            env={'AGENT_BACKEND': 'claude'},
        )
        self.assertEqual(code, 2)
        self.assertIn('disagree', err)

    def test_friends_job_appends_friends_goal_to_preamble(self):
        self._make_stub_launcher(self.root / 'launcher/launch.sh')
        codex_dir = self.work / '_codex'
        codex_dir.mkdir()
        front = codex_dir / 'FRONT.md'
        front.write_text('# front\n')
        goal = self.work / 'friends_queue/GOAL.md'
        goal.parent.mkdir()
        goal.write_text('# goal\n')

        code, out, err = self._cli(
            'launch', 'friends_new_demo', 'repo', '--dry-run',
            env={'LAUNCH_WORK_ROOT': str(self.work)},
        )
        self.assertEqual(code, 0, err)
        self.assertIn(f'LAUNCH_PREAMBLE={front}:{goal}', out)

    def test_forwards_arguments_and_exit_code_to_launcher(self):
        captured = self.base / 'captured.json'
        self._make_stub_launcher(self.root / 'launcher/launch.sh', exit_code=0, capture_file=captured)
        code, _, err = self._cli(
            'launch', 'job1', 'dir1',
            '--backend', 'codex',
            '--lane', 'math',
            '--role', 'referee',
            '--made-by', 'claude-opus-5-5',
            '--explore', 'gpt-6.2',
            '--model', 'gpt-6.2',
            '--model-override', 'targeted check',
            '--host', 'm4',
            env={'LAUNCH_WORK_ROOT': str(self.work)},
        )
        self.assertEqual(code, 0, err)
        payload = json.loads(captured.read_text())
        self.assertEqual(payload['argv'], [
            'job1', 'dir1',
            '--role', 'referee',
            '--made-by', 'claude-opus-5-5',
            '--explore', 'gpt-6.2',
            '--model', 'gpt-6.2',
            '--model-override', 'targeted check',
            '--host', 'm4',
        ])
        self.assertEqual(payload['env']['LAUNCH_BACKEND'], 'codex')
        self.assertEqual(payload['env']['LAUNCH_LANE'], 'math')
        self.assertEqual(payload['env']['LAUNCH_DETACH'], 'tmux')

        # Non-zero exit code from launcher propagates directly
        self._make_stub_launcher(self.root / 'launcher/launch.sh', exit_code=75)
        code, _, _ = self._cli('launch', 'job1', 'dir1', env={'LAUNCH_WORK_ROOT': str(self.work)})
        self.assertEqual(code, 75)


if __name__ == '__main__':
    unittest.main()
