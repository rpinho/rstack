"""Local fixtures for launchd, real hook subprocesses, and one optional Gemini smoke test."""

import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
from unittest.mock import Mock

import pytest

from tools import daemon_health_audit as audit
from tools import decision_client


PREFIX = "org.example."
LABEL = PREFIX + "job"
NOW = 50000
CLASSES = {"transient_network", "auth_expired", "code_bug", "benign_warning"}


@pytest.fixture(autouse=True)
def isolate_defaults(monkeypatch):
    monkeypatch.delenv("DAEMON_AUDIT_PREFIX", raising=False)
    monkeypatch.delenv("DAEMON_AUDIT_USE_DECISION_API", raising=False)


def write_job(directory, label=LABEL, **settings):
    plist = {"Label": label, "ProgramArguments": [sys.executable, "-c", "pass"], **settings}
    path = directory / (label + ".plist")
    path.write_bytes(plistlib.dumps(plist))
    return path


def launchctl(listing, runs=None):
    def run(command, **kwargs):
        assert kwargs["timeout"] == 5
        if command == ["launchctl", "list"]:
            return subprocess.CompletedProcess(command, 0, "PID\tStatus\tLabel\n" + listing)
        assert command[:2] == ["launchctl", "print"]
        label = command[2].split("/")[-1]
        assert command[2] == f"gui/{os.getuid()}/{label}"
        assert label in listing
        output = f"\truns = {runs}\n" if runs is not None else ""
        return subprocess.CompletedProcess(command, 0, output)
    return Mock(side_effect=run)


def job_status(directory, code=0, runs=None, **kwargs):
    runner = launchctl(f"- {code} {LABEL}", runs)
    row, = audit.audit_daemons(directory, PREFIX, runner=runner, now=NOW, **kwargs)
    return row


def test_launchctl_list_and_print(tmp_path):
    err = tmp_path / "err"
    err.write_text("Traceback (most recent call last)\nPermission denied\n")
    write_job(tmp_path, KeepAlive=True, StandardErrorPath=str(err))
    for label in ("fail", "idle", "offline"):
        write_job(tmp_path, PREFIX + label)
    write_job(tmp_path, "other.job")
    runner = launchctl(f"789\t-15\t{LABEL}\n- 2 {PREFIX}fail\n- 0 {PREFIX}idle\n", 4)
    rows = {r["label"]: r for r in audit.audit_daemons(tmp_path, PREFIX, runner=runner)}
    assert {k: v["status"] for k, v in rows.items()} == {
        LABEL: "healthy", PREFIX + "fail": "failing",
        PREFIX + "idle": "healthy", PREFIX + "offline": "unloaded",
    }
    assert rows[LABEL]["pid"] == 789 and rows[LABEL]["last_exit_code"] == -15
    assert rows[LABEL]["runs"] == 4
    assert rows[LABEL]["stderr_errors"] == ["Traceback", "Permission denied"]
    assert runner.call_count == 4


def test_launchctl_unavailable_and_invalid_plist(tmp_path):
    write_job(tmp_path)
    (tmp_path / (PREFIX + "bad.plist")).write_bytes(b"bad plist")
    rows = audit.audit_daemons(tmp_path, PREFIX, runner=Mock(side_effect=FileNotFoundError))
    assert {r["status"] for r in rows} == {"broken", "unknown"}


def test_print_supplies_missing_exit_code(tmp_path):
    write_job(tmp_path)
    runner = Mock(side_effect=[
        subprocess.CompletedProcess([], 0, f"- - {LABEL}\n"),
        subprocess.CompletedProcess([], 0, "runs = 2\nlast exit code = 17\n"),
    ])
    row, = audit.audit_daemons(tmp_path, PREFIX, runner=runner)
    assert row["last_exit_code"] == 17 and row["status"] == "failing"


@pytest.mark.parametrize("argv", [
    ["missing-executable-for-test"], [sys.executable, "-u", "absent.py"],
    ["/bin/bash", "absent.sh"], ["/bin/sh", "absent.sh"],
    ["/usr/bin/env", "python3", "absent.py"], ["/usr/bin/env", "missing-executable-for-test"],
])
def test_broken_commands(tmp_path, argv):
    write_job(tmp_path, ProgramArguments=argv, WorkingDirectory=str(tmp_path))
    row = job_status(tmp_path)
    assert row["status"] == "broken" and argv[-1] in row["problem"]


def test_program_and_node(tmp_path):
    node = tmp_path / "node"
    node.touch()
    assert audit.command_problem({"Program": str(node)})
    node.chmod(0o755)
    assert audit.command_problem({"Program": str(node)}) is None
    write_job(tmp_path, ProgramArguments=["/usr/bin/env", "node", "app.js"],
              EnvironmentVariables={"PATH": str(tmp_path)}, WorkingDirectory=str(tmp_path))
    assert job_status(tmp_path)["status"] == "broken"
    (tmp_path / "app.js").touch()
    assert job_status(tmp_path)["status"] == "healthy"


@pytest.mark.parametrize("argv", [
    ["/bin/zsh", "-c", "python3 /path/to/script.py"],
    ["/bin/bash", "-lc", "python3 /path/to/script.py"],
    ["/usr/bin/env", "sh", "-c", "echo inline"],
    [sys.executable, "-m", "json.tool", "input.json"],
])
def test_inline_commands_are_not_scripts(tmp_path, argv, monkeypatch):
    if not Path(argv[0]).exists():
        monkeypatch.setattr(shutil, "which", lambda binary, path: binary)
    write_job(tmp_path, ProgramArguments=argv)
    assert job_status(tmp_path)["status"] == "healthy"


@pytest.mark.parametrize("interval,age,runs,keep_alive,expected", [
    (60, 3600, None, False, False), (60, 3601, None, False, True),
    (1800, 5400, None, False, False), (1800, 5401, None, False, True),
    (60, 1, 0, False, True), (60, 8000, 3, False, False),
    (60, 8000, 0, True, False), (None, 8000, 0, False, False),
    (60, None, None, False, False), (60, None, 0, False, True),
])
def test_stale_threshold(interval, age, runs, keep_alive, expected):
    stamp = NOW - age if age is not None else None
    assert audit.is_daemon_stale(interval, stamp, NOW, runs, keep_alive) is expected


def test_interval_activity_and_exit_code(tmp_path):
    out, err = tmp_path / "out", tmp_path / "err"
    for log in (out, err):
        log.touch()
        os.utime(log, (1, 1))
    write_job(tmp_path, StartInterval=120, StandardOutPath=str(out), StandardErrorPath=str(err))
    assert job_status(tmp_path, runs=0)["status"] == "stale"
    assert job_status(tmp_path)["status"] == "healthy"
    assert job_status(tmp_path, code=1, runs=5)["stale"] is False
    failed = job_status(tmp_path, code=1)
    assert failed["status"] == "failing" and failed["stale"]
    state = tmp_path / "state.json"
    state.write_text("{}")
    os.utime(state, (NOW, NOW))
    assert not job_status(tmp_path, code=1, state_paths={LABEL: state})["stale"]
    for log in (out, err):
        os.utime(log, (NOW, NOW))
        assert not job_status(tmp_path, code=1)["stale"]
        os.utime(log, (1, 1))
    os.utime(out, (NOW, NOW))
    mapping = {LABEL: err}
    assert job_status(tmp_path, runs=5, state_paths=mapping)["status"] == "healthy"
    os.utime(out, (1, 1))
    assert job_status(tmp_path, runs=5, state_paths=mapping)["status"] == "stale"
    write_job(tmp_path, StartInterval=120, KeepAlive=True)
    assert job_status(tmp_path, runs=0, state_paths=mapping)["status"] == "healthy"


def test_stderr_signatures_and_limits(tmp_path):
    path = tmp_path / "stderr.log"
    patterns = ["Traceback", "Error:", "Exception", "CalledProcessError", "FATAL", "CRITICAL",
                "Permission denied", "No such file", "command not found", "Poll failed",
                "HTTP 401", "HTTP 403", "HTTP 503", "no space left"]
    path.write_text("\n".join(patterns))
    assert audit.scan_stderr(path) == patterns
    path.write_bytes(b"FATAL" + b"x" * 4096 + b"\nWARNING\xff")
    assert audit.scan_stderr(path) == ["WARNING"]
    path.write_text("Error:\n" + "info\n" * 20)
    assert audit.scan_stderr(path) == []


def test_hook_execution_syntax_warnings_and_skips(tmp_path):
    scripts = {
        "pass.sh": "cat >/dev/null\nexit 0\n",
        "pass.py": "import sys\nsys.stdin.read()\n",
        "bad.sh": "if then\n",
        "bad.py": "if :\n",
        "crash.py": "import json, sys\njson.loads(sys.stdin.read() or '{}')\n",
        "empty.sh": 'test -n "$(cat)"\n',
        "_helper.py": "raise RuntimeError\n",
        "_invalid.py": "if :\n",
        "hooks.json": "{}",
        "bad.json": "{",
    }
    for name, body in scripts.items():
        (tmp_path / name).write_text(body)
    (tmp_path / "pass.sh").chmod(0o755)
    (tmp_path / "pass.py").chmod(0o644)
    for directory in ("__pycache__", "backups", "tests", ".hidden", "dir.bak1"):
        (tmp_path / directory).mkdir()
        (tmp_path / directory / "fail.sh").write_text("exit 1")
    for filename in (".ignore.py", "ignore.bak2.py", "ignored.sh.bak"):
        (tmp_path / filename).write_text("raise RuntimeError")
    rows = {Path(row["path"]).name: row for row in audit.audit_hooks([tmp_path])}
    assert rows.keys() == scripts.keys()
    for name in ("pass.sh", "pass.py", "hooks.json", "_helper.py"):
        assert rows[name]["status"] == "healthy"
        assert rows[name]["warnings"] == (["not executable"] if name == "pass.py" else [])
    for name in ("bad.py", "bad.sh", "bad.json", "_invalid.py"):
        assert rows[name]["errors"][0].startswith("syntax")
    assert rows["crash.py"]["errors"] == ["malformed stdin: exit 1"]
    assert rows["empty.sh"]["errors"] == ["empty stdin: exit 1"]


def test_hook_timeout(tmp_path, monkeypatch):
    script = tmp_path / "slow.sh"
    script.touch()
    run = Mock(side_effect=[subprocess.CompletedProcess([], 0), subprocess.TimeoutExpired([], 5),
                            subprocess.CompletedProcess([], 0)])
    monkeypatch.setattr(subprocess, "run", run)
    assert audit.audit_hook(script)["errors"] == ["empty stdin: timeout"]
    assert [c.kwargs["timeout"] for c in run.call_args_list] == [5, 5, 5]


@pytest.mark.parametrize("suffix,body,age,status", [
    ("json", None, 0, "missing"), ("json", "{", 0, "invalid"), ("json", " ", 0, "empty"),
    ("json", "{}", 0, "healthy"), ("json", "[]", 61, "stale"),
    ("jsonl", "{}\n[]\n", 0, "healthy"), ("jsonl", "{}\n{", 0, "invalid"),
    ("jsonl", "\n", 0, "empty"),
])
def test_state_files(tmp_path, suffix, body, age, status):
    path = tmp_path / ("data." + suffix)
    if body is not None:
        path.write_text(body)
        os.utime(path, (NOW - age, NOW - age))
    assert audit.check_state_file(path, NOW, max_age=60)["status"] == status


def cli_args(directory):
    return ["--json", "--prefix", PREFIX, "--launch-agents-dir", str(directory),
            "--hooks-dirs", "--state-files", "--no-telemetry"]


def test_telemetry_and_state_mapping(tmp_path, capsys):
    write_job(tmp_path, StartInterval=60)
    state = tmp_path / "state.json"
    state.write_text("{}")
    os.utime(state, (1, 1))
    telemetry = tmp_path / "new" / "audit.jsonl"
    args = cli_args(tmp_path)[:-1] + [f"{LABEL}={state}", "--telemetry-path", str(telemetry)]
    runner = launchctl(f"- 0 {LABEL}", 3)
    for _ in range(2):
        assert audit.main(args + ["--strict"], runner=runner) == 0
        report = json.loads(capsys.readouterr().out)
        assert report["stale_count"] == report["state_files_unhealthy"] == 1
    rows = [json.loads(line) for line in telemetry.read_text().splitlines()]
    assert len(rows) == 2 and rows[-1] == report
    assert set("""timestamp host prefix healthy_count failing_count stale_count broken_count
                  unloaded_count hooks_total hooks_failing state_files_checked state_files_unhealthy
                  decision_triage_count latency_ms daemons hooks state_files""".split()) <= rows[0].keys()
    assert audit.main(args + ["--no-telemetry"], runner=runner) == 0
    assert len(telemetry.read_text().splitlines()) == 2


@pytest.mark.parametrize("problem", ["daemon", "binary", "hook"])
def test_strict_mode(tmp_path, problem):
    runner = launchctl(f"- {int(problem == 'daemon')} {LABEL}", 1)
    write_job(tmp_path, ProgramArguments=["absent-binary"] if problem == "binary" else [sys.executable])
    if problem == "hook":
        (tmp_path / "broken.sh").write_text("exit 1")
    args = cli_args(tmp_path) + ["--hooks-dirs", str(tmp_path)]
    assert audit.main(args, runner=runner) == 0
    assert audit.main(args + ["--strict"], runner=runner) == 1


def test_direct_script_import_and_default_prefix(tmp_path):
    result = subprocess.run([sys.executable, audit.__file__, "--launch-agents-dir", str(tmp_path),
                             "--hooks-dirs", "--state-files", "--json", "--no-telemetry"],
                            cwd=tmp_path, capture_output=True, text=True, check=True, timeout=10)
    assert json.loads(result.stdout)["prefix"] == f"com.{Path.home().name}."


def test_default_state_files_and_alternate_queue(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(audit, "REPO", tmp_path)
    root = tmp_path / ".local/state"
    paths, mapping = audit.state_targets(PREFIX, None)
    assert set(paths) == {
        root / "publish-queue/queue.json", root / "disease-rct-factory/state.json",
        root / "rstack/science_gmail_seen.json", root / "model-scorer/evaluations.jsonl",
        tmp_path / "state/trend_heat.json",
        tmp_path / "state/offline_algorithm_snapshot.json",
    }
    assert mapping[PREFIX + "science-gmail-poller"] == root / "rstack/science_gmail_seen.json"
    alternate = root / "rstack/publish_queue.json"
    alternate.parent.mkdir(parents=True)
    alternate.write_text("{}")
    assert alternate in audit.state_targets(PREFIX, None)[0]


@pytest.mark.parametrize("choice", sorted(CLASSES))
def test_triage_classes(choice, monkeypatch):
    decide = Mock(return_value={"answers": {"failure_class": {"choice": choice}}})
    monkeypatch.setattr(decision_client, "decide", decide)
    assert audit.triage_daemon_issue("HTTP 503", provider="gemini") == {"failure_class": choice}
    decide.assert_called_once_with("HTTP 503", audit.DAEMON_TRIAGE_QUESTIONS,
                                   provider="gemini", task="triage", timeout=15)
    question = audit.DAEMON_TRIAGE_QUESTIONS["failure_class"]
    assert question["type"] == "choice" and set(question["criteria"]) == CLASSES


@pytest.mark.parametrize("enable", ["flag", "env"])
def test_decision_triggers_and_fail_open(tmp_path, monkeypatch, capsys, enable):
    log = tmp_path / "err"
    log.write_text("WARNING private-data HTTP 401")
    write_job(tmp_path, StandardErrorPath=str(log))
    write_job(tmp_path, PREFIX + "ok")
    write_job(tmp_path, PREFIX + "restarted", KeepAlive=True)
    runner = launchctl(f"- 0 {LABEL}\n- 0 {PREFIX}ok\n100 -15 {PREFIX}restarted")
    decide = Mock(side_effect=[decision_client.DecisionError("private-data"), RuntimeError()])
    monkeypatch.setattr(decision_client, "decide", decide)
    args = cli_args(tmp_path) + ["--strict", "--decision-provider", "gemini"]
    assert audit.main(args, runner=runner) == 0
    assert not decide.called
    capsys.readouterr()
    if enable == "env":
        monkeypatch.setenv("DAEMON_AUDIT_USE_DECISION_API", "1")
    else:
        args.append("--use-decision-api")
    assert audit.main(args, runner=runner) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["healthy_count"] == 3
    assert report["decision_triage_count"] == decide.call_count == 2
    assert [d.get("triage_error") for d in report["daemons"]] == ["DecisionError", None, "RuntimeError"]
    assert "private-data" not in str(decide.call_args_list) + str(report)
    assert all(c.kwargs["provider"] == "gemini" for c in decide.call_args_list)


def test_unavailable_client(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "decision_client", None)
    write_job(tmp_path)
    row = job_status(tmp_path, code=1, use_decision_api=True)
    assert row["status"] == "failing" and row["triage_error"]


def test_successful_decision_does_not_override_exit_status(tmp_path, monkeypatch, capsys):
    write_job(tmp_path)
    decide = Mock(return_value={"answers": {"failure_class": {"choice": "benign_warning"}}})
    monkeypatch.setattr(decision_client, "decide", decide)
    args = cli_args(tmp_path) + ["--strict", "--use-decision-api"]
    assert audit.main(args, runner=launchctl(f"- -15 {LABEL}")) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["decision_triage_count"] == report["failing_count"] == 1
    assert report["daemons"][0]["failure_class"] == "benign_warning"
    assert decide.call_args.kwargs["provider"] == "auto"


@pytest.mark.skipif(not decision_client.is_available("gemini")[0], reason="Gemini unavailable")
def test_live_gemini_triage(tmp_path, monkeypatch):
    monkeypatch.setenv("RSTACK_DECISION_LOG_PATH", str(tmp_path / "decisions.jsonl"))
    result = audit.triage_daemon_issue("Poll failed: HTTP 503 upstream busy", provider="gemini")
    if result.get("triage_error") in {"DecisionError", "_Unavailable", "TimeoutError", "OSError"}:
        pytest.skip("Gemini request unavailable")
    assert result["failure_class"] in CLASSES
