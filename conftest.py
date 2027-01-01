"""Hermetic collection and offline tests, including child interpreters.

HOME is replaced before module collection. The original home is never read by the
suite. Socket guards forbid Internet connections while permitting local Unix IPC.
"""
import os
from pathlib import Path
import shlex
import socket
import sys
import tempfile

import pytest

_TEST_HOME = tempfile.TemporaryDirectory(prefix='ai-research-tests-')
os.environ['HOME'] = _TEST_HOME.name
os.environ['XDG_CONFIG_HOME'] = str(Path(_TEST_HOME.name) / '.config')
os.environ['XDG_STATE_HOME'] = str(Path(_TEST_HOME.name) / '.local/state')
# Child launchers must not inherit the real job's host, notifier or tmux settings.
for key in tuple(os.environ):
    if key.startswith(('LAUNCH_', 'RSTACK_DECISION_')) or key in {
        'OPENROUTER_API_KEY', 'GEMINI_API_KEY', 'GOOGLE_API_KEY', 'OPENAI_API_KEY',
        'AGENT_JOB', 'RH_JOB', 'RH_LAUNCHER_EXECUTORS', 'RSTACK_CALL_ROLE', 'RSTACK_LANE',
        'RSTACK_STATE_DIR', 'TMUX', 'TMUX_PANE', 'UV_CACHE_DIR', 'PIP_CACHE_DIR', 'npm_config_cache',
    }:
        os.environ.pop(key)
os.environ['RH_POD_LANES'] = 'team,theory,orbits,toy-evolution'
os.environ['RH_POLICY_EXCLUDED'] = 'restricted-a,restricted-b'
# `rh lane new` runs a live overlap search; child interpreters have no socket guard, and gh is a
# subprocess. Tests that exercise the search clear this and stub it.
os.environ['RH_OVERLAP'] = 'off'
# The launcher's disk floor reads the real disk; tests that exercise it set their own.
os.environ['LAUNCH_DISK_FLOOR_GB'] = '0'
# The pod gate's RunPod month cap reads the provider's billing; tests never call a provider.
os.environ['RH_RUNPOD_MONTH_CAP_USD'] = 'off'
# 11-23: the Claude budget line and the Codex/Gemini default change most selections; their own tests turn them on.
os.environ['RH_CLAUDE_BUDGET_LINE'] = '0'
os.environ['RH_CLAUDE_DELEGATE_DEFAULT'] = '0'
os.environ['RH_REAP_EXCLUDED'] = 'restricted-a,restricted-b'
for key in ('RH_ROLES_FILE', 'RH_MODEL_OVERRIDE_LOG', 'MODEL_OVERRIDE_REASON', 'LAUNCH_MADE_BY',
            'RH_CONTACTS', 'RH_DECIDED_BY', 'CLAUDE_CODE_SESSION_ID', 'RH_EVIDENCE_ROOT',
            'RH_SELECTION_GATE', 'RH_LAUNCH_RECEIPTS', 'MODEL_OUTCOMES_ROOT', 'MODEL_UPSTREAM_ROOT',
            'MODEL_OVERRIDES', 'MODEL_REVIEW_ROOT', 'MODEL_DRAFTS_LOG', 'MODEL_STATE', 'MODEL_LEDGER', 'RH_ROOT', 'LAUNCH_BACKEND', 'LAUNCH_SELECTOR', 'LAUNCH_ARTIFACT_DIR', 'LAUNCH_IDEA', 'LAUNCH_IDEA_ROOT',
            'RH_TRANSCRIPTS_ROOT', 'RH_CS_DB_ROOT', 'RH_HARVEST_STATE', 'RH_POD_GATE_CONFIG', 'RH_POD_GATE_AUDIT', 'LAUNCH_MODEL', 'LAUNCH_MODEL_OVERRIDE',
            'RH_OWNER_ALIASES', 'RH_DISK_FLOOR_BYTES', 'RH_ENV_FILE', 'RH_INTAKE_LANES', 'RH_RUNPOD_KEY_FILE', 'RUNPOD_API_KEY',
            'RH_OPENALEX_KEY_FILE',
            'RH_X_ACCOUNT', 'RH_X_GATE', 'RH_X_GATE_LOG', 'RH_X_REPLIED', 'RH_OUTREACH_ROOT',
            'RH_XLINT', 'RH_SIGNATURE_NAMES', 'RH_X_ORIGINALS_PER_DAY', 'RH_X_MIN_GAP_MINUTES',
            'RH_CONTACT_UPDATES', 'RH_LANE_REGISTRY', 'RH_EVERYDAY_GRADES', 'RH_MODEL_RUNS_LOG',
            'RH_LAUNCH_RUN_ID', 'RH_LAUNCH_DRIVER', 'RH_LAUNCH_GRADE_LEDGER', 'RH_LAUNCH_GROUP', 'RH_RUN_PURPOSE', 'RH_CLAUDE_CEILING_PERCENT', 'RH_CLAUDE_CEILING_UNTIL'):
    os.environ.pop(key, None)
# 11-23: the real OpenAlex key lives at the default path on these Macs; a test that forgets to set its own
# file must never read it (it could land in a failure message), so tests default to a path that does not exist.
os.environ['RH_OPENALEX_KEY_FILE'] = '/nonexistent/rstack-tests/openalex-key'
_RUNTIME = Path(_TEST_HOME.name) / 'runtime'
_RUNTIME.mkdir()
os.environ['RH_ROOT'] = str(_RUNTIME)
os.environ['AGENT_BACKEND'] = 'codex'
# Test drafts live under the system temp dir, which outreach refuses for real drafts.
os.environ['RH_DRAFT_TEMP_OK'] = '1'
FIXTURE = Path(__file__).parent / 'tests/fixtures/check.py'
os.environ['RH_VOICE_COMMAND'] = shlex.join([sys.executable, str(FIXTURE), 'voice'])
os.environ['RH_SCIENCE_CHECK_COMMAND'] = shlex.join([sys.executable, str(FIXTURE), 'science'])


@pytest.fixture(autouse=True)
def no_internet(monkeypatch, tmp_path):
    monkeypatch.setenv("RSTACK_DECISION_LOG_PATH", str(tmp_path / "decision.jsonl"))
    monkeypatch.setenv('RH_MODEL_RUNS_LOG', str(tmp_path / '.local/state/model-runs.jsonl'))
    # 11-27: the launcher's concurrency guard counted this host's real Codex job-* sessions, so a launch.sh fixture
    # queued (and timed out) whenever the machine was busy. Tests never wait on real jobs.
    monkeypatch.setenv('LAUNCH_MAX_CONCURRENT', '100000')
    # 11-29: a real Codex usage-limit mark on this host would close Codex in every routing test
    monkeypatch.setenv('RH_CODEX_QUOTA', str(tmp_path / '.local/state/rstack/codex-quota.json'))
    # 11-27 (Ricardo): Gemini is Neon only and OpenRouter is cut. The older routing tests exercise the per-role
    # Gemini picks and the OpenRouter routes, so they run with both switched back; the defaults have their own test.
    monkeypatch.setenv('RH_GEMINI_ONLY', '')
    monkeypatch.setenv('RH_OPENROUTER_CUT', '0')
    connect, connect_ex = socket.socket.connect, socket.socket.connect_ex
    def guarded(self, address):
        if self.family in (socket.AF_INET, socket.AF_INET6):
            raise AssertionError('network is disabled in tests')
        return connect(self, address)
    def guarded_ex(self, address):
        if self.family in (socket.AF_INET, socket.AF_INET6):
            raise AssertionError('network is disabled in tests')
        return connect_ex(self, address)
    monkeypatch.setattr(socket.socket, 'connect', guarded)
    monkeypatch.setattr(socket.socket, 'connect_ex', guarded_ex)
