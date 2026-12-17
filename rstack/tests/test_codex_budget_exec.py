"""Unit tests for scripts/codex-budget-exec (rolling 24h token cap + effort guard)."""

from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "codex-budget-exec"


def _make_mock_codex(
    bin_dir: Path,
    *,
    tokens_out: str = "12,345",
    stream: str = "stderr",
    exit_code: int = 0,
    stdout_body: str = "hello from mock codex\n",
) -> Path:
    """Create a fake `codex` executable that logs its argv and emits token usage."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    log_file = bin_dir / "mock_codex_calls.jsonl"
    codex_path = bin_dir / "codex"
    code = f"""#!{sys.executable}
import json, sys
with open({str(log_file)!r}, "a", encoding="utf-8") as fh:
    fh.write(json.dumps(sys.argv[1:]) + "\\n")
sys.stdout.write({stdout_body!r})
sys.stdout.flush()
footer = "tokens used\\n{tokens_out}\\n"
if {stream!r} == "stderr":
    sys.stderr.write(footer)
    sys.stderr.flush()
else:
    sys.stdout.write(footer)
    sys.stdout.flush()
sys.exit({exit_code})
"""
    codex_path.write_text(code, encoding="utf-8")
    codex_path.chmod(codex_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return log_file


def _run_wrapper(
    args: list[str],
    *,
    state_dir: Path,
    bin_dir: Path,
    extra_env: dict[str, str] | None = None,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["RSTACK_STATE_DIR"] = str(state_dir)
    env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
    env.pop("CODEX_DAILY_TOKEN_CAP", None)
    env.pop("CODEX_BUDGET_OVERRIDE", None)
    env.pop("CODEX_BIN", None)
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [str(SCRIPT), *args],
        cwd=str(cwd or state_dir.parent),
        env=env,
        capture_output=True,
        text=True,
    )


def _write_ledger(state_dir: Path, entries: list[dict[str, object]]) -> Path:
    state_dir.mkdir(parents=True, exist_ok=True)
    ledger = state_dir / "codex-exec-ledger.jsonl"
    ledger.write_text(
        "\n".join(json.dumps(e) for e in entries) + "\n",
        encoding="utf-8",
    )
    return ledger


def test_default_medium_effort_injection_and_ledger_recording(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    bin_dir = tmp_path / "bin"
    calls_log = _make_mock_codex(bin_dir, tokens_out="12,345", stream="stderr")

    res = _run_wrapper(["--skip-git-repo-check", "summarize this"], state_dir=state_dir, bin_dir=bin_dir)

    assert res.returncode == 0, res.stderr
    assert "hello from mock codex" in res.stdout
    assert "tokens used" in res.stderr

    calls = [json.loads(line) for line in calls_log.read_text().splitlines()]
    assert calls == [
        ["exec", "-c", "model_reasoning_effort=medium", "--skip-git-repo-check", "summarize this"]
    ]

    ledger = state_dir / "codex-exec-ledger.jsonl"
    assert ledger.exists()
    records = [json.loads(line) for line in ledger.read_text().splitlines()]
    assert len(records) == 1
    rec = records[0]
    assert rec["effort"] == "medium"
    assert rec["tokens"] == 12345
    assert rec["exit_code"] == 0
    assert rec["cwd"] == str(tmp_path)
    assert rec["ts"].endswith("Z")


def test_high_flag_strips_and_injects_high_effort(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    bin_dir = tmp_path / "bin"
    calls_log = _make_mock_codex(bin_dir, tokens_out="98,765")

    res = _run_wrapper(["--high", "referee this proof"], state_dir=state_dir, bin_dir=bin_dir)

    assert res.returncode == 0, res.stderr
    calls = [json.loads(line) for line in calls_log.read_text().splitlines()]
    assert calls == [["exec", "-c", "model_reasoning_effort=high", "referee this proof"]]

    records = [json.loads(line) for line in (state_dir / "codex-exec-ledger.jsonl").read_text().splitlines()]
    assert records[0]["effort"] == "high"
    assert records[0]["tokens"] == 98765


def test_respects_existing_caller_reasoning_effort_override(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    bin_dir = tmp_path / "bin"
    calls_log = _make_mock_codex(bin_dir, tokens_out="4,200")

    res = _run_wrapper(
        ["-c", "model_reasoning_effort=low", "quick check"],
        state_dir=state_dir,
        bin_dir=bin_dir,
    )

    assert res.returncode == 0, res.stderr
    calls = [json.loads(line) for line in calls_log.read_text().splitlines()]
    assert calls == [["exec", "-c", "model_reasoning_effort=low", "quick check"]]

    records = [json.loads(line) for line in (state_dir / "codex-exec-ledger.jsonl").read_text().splitlines()]
    assert records[0]["effort"] == "low"
    assert records[0]["tokens"] == 4200


def test_parses_tokens_from_stdout_and_preserves_nonzero_exit(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    bin_dir = tmp_path / "bin"
    _make_mock_codex(bin_dir, tokens_out="1,234,567", stream="stdout", exit_code=3)

    res = _run_wrapper(["fail loudly"], state_dir=state_dir, bin_dir=bin_dir)

    assert res.returncode == 3
    records = [json.loads(line) for line in (state_dir / "codex-exec-ledger.jsonl").read_text().splitlines()]
    assert records[0]["tokens"] == 1234567
    assert records[0]["exit_code"] == 3


def test_hard_blocks_when_rolling_24h_reaches_cap(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    bin_dir = tmp_path / "bin"
    calls_log = _make_mock_codex(bin_dir, tokens_out="500")

    now = dt.datetime.now(dt.timezone.utc)
    recent_ts = (now - dt.timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    stale_ts = (now - dt.timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    _write_ledger(
        state_dir,
        [
            {"ts": stale_ts, "effort": "high", "tokens": 9_000_000, "exit_code": 0, "cwd": "/tmp"},
            {"ts": recent_ts, "effort": "medium", "tokens": 60_000, "exit_code": 0, "cwd": "/tmp"},
            {"ts": recent_ts, "effort": "high", "tokens": 45_000, "exit_code": 0, "cwd": "/tmp"},
        ],
    )

    res = _run_wrapper(
        ["should be blocked"],
        state_dir=state_dir,
        bin_dir=bin_dir,
        extra_env={"CODEX_DAILY_TOKEN_CAP": "100000"},
    )

    assert res.returncode != 0
    assert not calls_log.exists(), "mock codex should not have been invoked when over cap"
    assert "105,000" in res.stderr
    assert "100,000" in res.stderr
    assert "CODEX_BUDGET_OVERRIDE" in res.stderr


def test_stale_entries_older_than_24h_do_not_block(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    bin_dir = tmp_path / "bin"
    calls_log = _make_mock_codex(bin_dir, tokens_out="2,500")

    stale_ts = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=25)).strftime("%Y-%m-%dT%H:%M:%SZ")
    _write_ledger(
        state_dir,
        [{"ts": stale_ts, "effort": "high", "tokens": 5_000_000, "exit_code": 0, "cwd": "/tmp"}],
    )

    res = _run_wrapper(
        ["fresh window"],
        state_dir=state_dir,
        bin_dir=bin_dir,
        extra_env={"CODEX_DAILY_TOKEN_CAP": "100000"},
    )

    assert res.returncode == 0, res.stderr
    assert calls_log.exists()


def test_budget_override_bypasses_cap_and_records_usage(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    bin_dir = tmp_path / "bin"
    calls_log = _make_mock_codex(bin_dir, tokens_out="7,777")

    recent_ts = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%SZ")
    _write_ledger(
        state_dir,
        [{"ts": recent_ts, "effort": "high", "tokens": 250_000, "exit_code": 0, "cwd": "/tmp"}],
    )

    res = _run_wrapper(
        ["--high", "urgent referee"],
        state_dir=state_dir,
        bin_dir=bin_dir,
        extra_env={"CODEX_DAILY_TOKEN_CAP": "100000", "CODEX_BUDGET_OVERRIDE": "1"},
    )

    assert res.returncode == 0, res.stderr
    assert calls_log.exists()
    records = [json.loads(line) for line in (state_dir / "codex-exec-ledger.jsonl").read_text().splitlines()]
    assert len(records) == 2
    assert records[-1]["effort"] == "high"
    assert records[-1]["tokens"] == 7777


def test_status_prints_rolling_burn_without_launching_codex(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    bin_dir = tmp_path / "bin"
    calls_log = _make_mock_codex(bin_dir, tokens_out="999")

    recent_ts = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    _write_ledger(
        state_dir,
        [
            {"ts": recent_ts, "effort": "medium", "tokens": 150_000, "exit_code": 0, "cwd": "/tmp"},
            {"ts": recent_ts, "effort": "high", "tokens": 50_000, "exit_code": 0, "cwd": "/tmp"},
        ],
    )

    res = _run_wrapper(
        ["--status"],
        state_dir=state_dir,
        bin_dir=bin_dir,
        extra_env={"CODEX_DAILY_TOKEN_CAP": "2000000"},
    )

    assert res.returncode == 0, res.stderr
    assert not calls_log.exists(), "--status must never launch codex"
    assert "200,000 / 2,000,000" in res.stdout
    assert "10.0%" in res.stdout
    assert "OK" in res.stdout
    assert "runs in last 24h:   2" in res.stdout
