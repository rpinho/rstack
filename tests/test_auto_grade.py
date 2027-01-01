"""A returned delegated job is graded at return by its own checks, else by the lane's reviewing model."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'harness'))
import auto_grade  # noqa: E402

REPO = Path(__file__).resolve().parents[1]


def returned(tmp_path, rc=0, report='Shipped: the table', status='You asked: a table. I will: build it.',
             spec='Build the table.\nCheck: test -f out.txt\n', model='gemini-4-argon-low'):
    work = tmp_path / 'work'; work.mkdir(exist_ok=True)
    (work / 'REPORT.md').write_text(report + '\n')
    (work / 'STATUS.md').write_text(status + '\n')
    (work / 'out.txt').write_text('ok')
    receipt = tmp_path / 'job.log.selection.json'
    receipt.write_text(json.dumps(dict(selection_id='sid1', job='job', lane='lane-a', role='batch', model=model,
                                       source='delegate')))
    log = tmp_path / 'job.log'
    log.write_text('MODEL_OUTCOME ' + json.dumps(dict(selection_id='sid1', exit_code=rc)) + '\n')
    (tmp_path / 'job.md').write_text(spec)
    return receipt, log, work, tmp_path / 'job.md'


def graded(tmp_path):
    return json.loads((tmp_path / 'everyday-grades.jsonl').read_text().splitlines()[-1])


def test_a_returned_job_with_passing_checks_is_graded_pass_with_no_session_step(tmp_path):
    receipt, log, work, spec = returned(tmp_path)
    assert auto_grade.main(['--receipt', str(receipt), '--log', str(log), '--dir', str(work), '--spec', str(spec)]) == 0
    row = graded(tmp_path)
    assert (row['grade'], row['producer'], row['grader'], row['auto']) == ('pass', 'google/gemini-4-argon-low', 'checks', True)
    assert 'MODEL_GRADE' in log.read_text()


def test_a_failed_check_is_partial_and_no_exit_0_or_no_shipped_line_is_fail(tmp_path):
    receipt, log, work, spec = returned(tmp_path, spec='Check: grep -qx different out.txt\n')
    auto_grade.main(['--receipt', str(receipt), '--log', str(log), '--dir', str(work), '--spec', str(spec)])
    assert graded(tmp_path)['grade'] == 'partial'
    receipt, log, work, spec = returned(tmp_path, rc=1)
    auto_grade.main(['--receipt', str(receipt), '--log', str(log), '--dir', str(work), '--spec', str(spec)])
    assert graded(tmp_path)['grade'] == 'fail'
    receipt, log, work, spec = returned(tmp_path, report='Working on it.')
    auto_grade.main(['--receipt', str(receipt), '--log', str(log), '--dir', str(work), '--spec', str(spec)])
    assert graded(tmp_path)['grade'] == 'fail'


def test_without_checks_the_lanes_reviewing_model_grades_and_is_recorded(tmp_path, monkeypatch):
    receipt, log, work, spec = returned(tmp_path, spec='Write a short review of the paper.\n')
    roles = tmp_path / 'roles.json'
    roles.write_text(json.dumps({'roles': {'review': ['claude-opus-5-5']},
                                 'routes': {'claude-opus-5-5': {'cli': 'claude', 'canonical': 'anthropic/claude-opus-5.5'}}}))
    fake = tmp_path / 'fake-claude'
    fake.write_text('#!' + sys.executable + '\nimport json\n'
                    'print(json.dumps({"is_error": False, "subtype": "success", "result": "PARTIAL\\nhalf of it"}))\n')
    fake.chmod(0o755)
    monkeypatch.setenv('LAUNCH_CLAUDE', str(fake))
    auto_grade.main(['--receipt', str(receipt), '--log', str(log), '--dir', str(work), '--spec', str(spec),
                     '--roles-file', str(roles)])
    row = graded(tmp_path)
    # Stale routing snapshots resolve retired model IDs to their current successor.
    assert (row['grade'], row['grader'], row['producer']) == ('partial', 'claude-opus-5-6', 'google/gemini-4-argon-low')


def test_a_grader_that_cannot_answer_leaves_the_job_ungraded(tmp_path, monkeypatch):
    receipt, log, work, spec = returned(tmp_path, spec='Write a short review.\n')
    roles = tmp_path / 'roles.json'
    roles.write_text(json.dumps({'roles': {'review': ['claude-opus-5-5']},
                                 'routes': {'claude-opus-5-5': {'cli': 'claude', 'canonical': 'anthropic/claude-opus-5.5'}}}))
    monkeypatch.setenv('LAUNCH_CLAUDE', str(tmp_path / 'absent-claude'))
    monkeypatch.setenv('RSTACK_STATE_DIR', str(tmp_path / 'state'))
    auto_grade.main(['--receipt', str(receipt), '--log', str(log), '--dir', str(work), '--spec', str(spec),
                     '--roles-file', str(roles)])
    assert graded(tmp_path)['grade'] == 'void: grader gave no verdict (exit 1)'


def test_the_launcher_grades_a_returned_delegated_job_by_itself(tmp_path):
    jobs = tmp_path / 'jobs'; jobs.mkdir()
    (jobs / 'fixture.md').write_text('Write out.txt and the report.\nCheck: test -f out.txt\n')
    roles = tmp_path / 'roles.json'
    roles.write_text(json.dumps({'roles': {'batch': ['claude-opus-5-5']}, 'routes': {
        'claude-opus-5-5': {'cli': 'claude', 'canonical': 'anthropic/claude-opus-5.5'},
        'gpt-6.2-sol': {'cli': 'codex', 'canonical': 'openai/gpt-6.2-sol'}}}))
    fake = tmp_path / 'fake-codex'
    fake.write_text('#!' + sys.executable + '\nfrom pathlib import Path\nimport sys\n'
                    'Path("out.txt").write_text("ok")\nPath("REPORT.md").write_text("Shipped: out.txt\\n")\n'
                    'Path("STATUS.md").write_text("You asked: out.txt. I will: write it.\\n")\n'
                    'Path(sys.argv[sys.argv.index("-o") + 1]).write_text("done")\n')
    fake.chmod(0o755)
    work = tmp_path / 'work'; work.mkdir()
    env = dict(os.environ, AGENT_BACKEND='claude', LAUNCH_CODEX=str(fake), LAUNCH_ARTIFACT_DIR=str(jobs),
               LAUNCH_STATE=str(tmp_path / 'registry'), RH_ROLES_FILE=str(roles), FORCE_LAUNCH='1',
               RSTACK_STATE_DIR=str(tmp_path / 'state'), RH_CLAUDE_DELEGATE_DEFAULT='1', RH_AGY_CLOSED='test')
    proc = subprocess.run(['zsh', str(REPO / 'tools/launch.sh'), 'fixture', str(work)], env=env,
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    receipt = json.loads((jobs / 'fixture.log.selection.json').read_text())
    assert receipt['source'] == 'delegate' and receipt['model'] == 'gpt-6.2-sol'
    row = json.loads((jobs / 'everyday-grades.jsonl').read_text().splitlines()[-1])
    assert (row['grade'], row['grader'], row['producer']) == ('pass', 'checks', 'openai/gpt-6.2-sol')


def test_overlapping_launches_grade_their_own_attempts(tmp_path):
    jobs = tmp_path / 'jobs'
    jobs.mkdir()
    (jobs / 'fixture.md').write_text('Write the report.\nCheck: test -s REPORT.md\n')
    roles = tmp_path / 'roles.json'
    roles.write_text(json.dumps({'roles': {'batch': ['gpt-6.2-sol']},
                                 'routes': {'gpt-6.2-sol': {'cli': 'codex', 'canonical': 'openai/gpt-6.2-sol'}}}))
    fake = tmp_path / 'fake-codex'
    fake.write_text('#!' + sys.executable + '\n' + '''from pathlib import Path
import sys
import time

Path("STATUS.md").write_text("You asked: a report. I will: write it.\\n")
Path("REPORT.md").write_text("Shipped: fixture report\\n")
Path("ready").touch()
deadline = time.monotonic() + 20
while not Path("release").exists():
    if time.monotonic() >= deadline:
        raise SystemExit("fixture release timed out")
    time.sleep(0.02)
Path(sys.argv[sys.argv.index("-o") + 1]).write_text("done")
''')
    fake.chmod(0o755)
    first, second = tmp_path / 'first', tmp_path / 'second'
    first.mkdir()
    second.mkdir()
    runs = tmp_path / 'model-runs.jsonl'
    env = dict(HOME=str(tmp_path), PATH=os.environ['PATH'], AGENT_BACKEND='codex',
               LAUNCH_CODEX=str(fake), LAUNCH_ARTIFACT_DIR=str(jobs), LAUNCH_NO_SCRATCH='1',
               LAUNCH_STATE=str(tmp_path / 'registry'), LAUNCH_DISK_FLOOR_GB='0', LAUNCH_TIMEOUT_SECONDS='25',
               RH_ROLES_FILE=str(roles), RH_MODEL_RUNS_LOG=str(runs), RH_LAUNCHER_EXECUTORS='codex',
               RSTACK_STATE_DIR=str(tmp_path / 'state'), RH_HEADROOM_ROUTING='0')

    def launch(work):
        return subprocess.Popen(['zsh', str(REPO / 'tools/launch.sh'), 'fixture', str(work)],
                                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    procs = []
    try:
        for work in (first, second):
            proc = launch(work)
            procs.append(proc)
            deadline = time.monotonic() + 10
            while not (work / 'ready').exists():
                assert proc.poll() is None, proc.communicate()
                assert time.monotonic() < deadline, f'{work.name} attempt did not reach the executor'
                time.sleep(0.02)
        # Both receipts have been written. Return the first executor while the second is still blocked.
        for work, proc in zip((first, second), procs):
            (work / 'release').touch()
            stdout, stderr = proc.communicate(timeout=10)
            assert proc.returncode == 0, stdout + stderr
    finally:
        for work, proc in zip((first, second), procs):
            (work / 'release').touch()
            if proc.poll() is None:
                proc.communicate(timeout=30)

    log = (jobs / 'fixture.log').read_text().splitlines()

    def events(name):
        return [json.loads(line.split(' ', 1)[1]) for line in log if line.startswith(name + ' ')]

    attempts = events('MODEL_ATTEMPT')
    assert len(attempts) == 2
    assert len({row['launch_group'] for row in attempts}) == 2
    ids = [row['run_id'] for row in attempts]
    assert len(set(ids)) == 2
    assert [row['workdir'] for row in attempts] == [str(first), str(second)]
    assert [(row['run_id'], row['selection_id'], row['launch_group'], row['exit_code'])
            for row in events('MODEL_OUTCOME')] == [
                (row['run_id'], row['selection_id'], row['launch_group'], 0) for row in attempts]
    grades = events('MODEL_GRADE')
    assert [(row['run_id'], row['grade_dir'], row['grade']) for row in grades] == [
        (run_id, str(work), 'pass') for run_id, work in zip(ids, (first, second))]
    assert list(auto_grade.run_records.read_jsonl(jobs / 'everyday-grades.jsonl')) == grades
    closed = [row for row in auto_grade.run_records.read_jsonl(runs) if row['closed_at']]
    assert [(row['run_id'], row['rc']) for row in closed] == [(run_id, 0) for run_id in ids]
    grade_commands = [shlex.split(line) for line in log if line.startswith('GRADE ON RETURN:')]
    receipts = [Path(cmd[cmd.index('--receipt') + 1]) for cmd in grade_commands]
    assert [json.loads(path.read_text()) for path in receipts] == attempts
    latest = json.loads((jobs / 'fixture.log.selection.json').read_text())
    assert latest == attempts[-1]


def test_the_launcher_grades_an_interrupted_no_lease_codex_run(tmp_path):
    jobs = tmp_path / 'jobs'
    jobs.mkdir()
    (jobs / 'fixture.md').write_text('Write an exact result.\n')
    work = tmp_path / 'work'
    work.mkdir()
    roles = tmp_path / 'roles.json'
    roles.write_text(json.dumps({'roles': {'batch': ['gpt-6.2-sol']}, 'routes': {
        'gpt-6.2-sol': {'cli': 'codex', 'canonical': 'openai/gpt-6.2-sol'}}}))
    # Terminate the launch shell during the executor pipeline. The fake Codex
    # child returns a signal-style exit code, as in the LTS close records.
    fake = tmp_path / 'fake-codex'
    fake.write_text('#!' + sys.executable + '\nimport os, signal\nfrom pathlib import Path\n'
                    'registry = Path(os.environ["LAUNCH_STATE"]) / "fixture.job"\n'
                    'launcher = int(next(line[4:] for line in registry.read_text().splitlines() if line.startswith("pid=")))\n'
                    'os.kill(launcher, signal.SIGTERM)\nraise SystemExit(143)\n')
    fake.chmod(0o755)
    guard = tmp_path / 'launch-guard.py'
    guard.write_text('')
    env = dict(os.environ, AGENT_BACKEND='codex', LAUNCH_CODEX=str(fake), LAUNCH_ARTIFACT_DIR=str(jobs),
               LAUNCH_STATE=str(tmp_path / 'registry'), FORCE_LAUNCH='1', LAUNCH_GUARD=str(guard),
               RH_MODEL_RUNS_LOG=str(tmp_path / 'model-runs.jsonl'), RSTACK_STATE_DIR=str(tmp_path / 'state'),
               RH_ROLES_FILE=str(roles), RH_HEADROOM_ROUTING='0')
    result = subprocess.run(['zsh', str(REPO / 'tools/launch.sh'), 'fixture', str(work),
                             '--model', 'gpt-6.2-sol', '--model-override', 'fixture fast lane'],
                            env=env, capture_output=True, text=True, timeout=60)
    assert result.returncode == 143, result.stderr + (jobs / 'fixture.log').read_text()
    receipt = json.loads((jobs / 'fixture.log.selection.json').read_text())
    assert receipt['source'] == 'override' and not receipt.get('lease')
    grade, = [json.loads(line) for line in (jobs / 'everyday-grades.jsonl').read_text().splitlines()]
    assert (grade['run_id'], grade['grade']) == (receipt['run_id'], 'void: launcher interrupted')
    assert 'MODEL_GRADE ' in (jobs / 'fixture.log').read_text()


def test_a_host_jobs_checks_run_on_the_host_where_its_outputs_are(tmp_path, monkeypatch):
    # 11-20: jobs run on the m5 from the M4 wrote out.txt there; the M4 has only STATUS.md and REPORT.md back, and
    # a reviewer reading the M4's copy graded all three fail.
    receipt, log, work, spec = returned(tmp_path)
    (work / 'out.txt').unlink()   # the controller's copy has no outputs
    host_side = tmp_path / 'host'
    (host_side / work.relative_to('/')).mkdir(parents=True)
    (host_side / work.relative_to('/') / 'out.txt').write_text('ok')
    (host_side / work.relative_to('/') / 'STATUS.md').write_text('You asked: a table. I will: build it.\n')
    (host_side / work.relative_to('/') / 'REPORT.md').write_text('Shipped: the table\n')
    ssh = tmp_path / 'fake-ssh'
    ssh.write_text('#!/bin/sh\nwhile [ "$1" = "-o" ]; do shift 2; done\necho "$1" >> ' + str(tmp_path / 'hosts') +
                   '\nshift\ncd ' + str(host_side) + ' && exec sh -c "$(echo "$*" | sed "s|cd |cd ' + str(host_side) + '|")"\n')
    ssh.chmod(0o755)
    monkeypatch.setenv('LAUNCH_SSH', str(ssh))
    auto_grade.main(['--receipt', str(receipt), '--log', str(log), '--dir', str(work), '--spec', str(spec), '--host', 'm5'])
    row = graded(tmp_path)
    assert (row['grade'], row['grader']) == ('pass', 'checks') and (tmp_path / 'hosts').read_text().splitlines() == ['m5', 'm5']
    assert row['grade_host'] == 'm5' and row['grade_dir'] == str(work)
    assert 'cd ' in (REPO / 'tools/launch.sh').read_text() and '--host} ${LAUNCH_HOST:+$LAUNCH_HOST}' in \
        (REPO / 'tools/launch.sh').read_text()


def test_an_executor_that_is_not_installed_is_a_harness_error_not_a_fail(tmp_path):
    # 11-22 (general): ddbench_scan_1122 was routed to agy on the M4, which has no agy, and graded FAIL for Hydrogen.
    receipt, log, work, spec = returned(tmp_path, rc=1, report='nothing', status='nothing', model='gemini-4-hydrogen-medium')
    log.write_text('MODEL_SELECTION ' + json.dumps(dict(selection_id='sid1')) + '\n'
                   "FileNotFoundError: [Errno 2] No such file or directory: 'agy'\n"
                   'MODEL_OUTCOME ' + json.dumps(dict(selection_id='sid1', exit_code=1)) + '\n')
    assert auto_grade.main(['--receipt', str(receipt), '--log', str(log), '--dir', str(work), '--spec', str(spec)]) == 0
    row = graded(tmp_path)
    assert (row['grade'], row['grader']) == ('harness_fail', 'harness') and 'agy' in row['note']


def test_files_missing_from_the_jobs_own_dir_are_the_models_result(tmp_path):
    """11-27: cyvcf2/cperm/cskew exited 1 or 124 with no REPORT.md in their own dir. That is a fail, not a gap."""
    receipt, log, work, spec = returned(tmp_path, rc=124, spec='Check: grep -q ok "nested/out file.txt"\n')
    (work / 'REPORT.md').unlink()
    row = auto_grade.grade(receipt, log, work, spec)
    assert row['grade'] == 'fail' and 'not shipped: REPORT.md, nested/out file.txt' in row['reason']
    assert not row.get('missing_files')
    receipt, log, work, spec = returned(tmp_path, spec='Check: test -f missing.txt\n')
    row = auto_grade.grade(receipt, log, work, spec)
    assert row['grade'] == 'partial' and 'missing: missing.txt' in row['reason']


def test_an_unreachable_workdir_stays_ungraded_without_running_the_checks(tmp_path):
    receipt, log, work, spec = returned(tmp_path, rc=1, spec='Check: grep -q ok "nested/out file.txt"\n')
    gone = tmp_path / 'not-here'
    row = auto_grade.grade(receipt, log, gone, spec)
    assert row['grade'] == 'harness_fail'
    assert row['reason'].startswith('workdir incomplete: STATUS.md, REPORT.md')
    assert row['missing_files'][:2] == ['STATUS.md', 'REPORT.md']
    assert row['grade_dir'] == str(gone) and row['grade_host']


def test_a_sweep_stage_without_status_or_report_is_void(tmp_path):
    stage = tmp_path / 'lanes/planets/sweep-work/runs/r1'
    stage.mkdir(parents=True)
    receipt, log, work, spec = returned(stage)
    (work / 'REPORT.md').unlink(); (work / 'STATUS.md').unlink()
    row = auto_grade.grade(receipt, log, work, spec)
    assert row['grade'] == 'void: sweep stage' and not row.get('missing_files')


def test_shipped_at_the_end_of_the_final_response_counts(tmp_path):
    """11-27 sourmash/pairtools: the spec asks for 'Shipped:' at the end of the final response."""
    receipt, log, work, spec = returned(tmp_path, report='# Mixed-scale containment')
    Path(str(spec)[:-3] + '.last.md').write_text(json.dumps({'result': 'Done.\nShipped: fix.patch, REPORT.md'}))
    row = auto_grade.grade(receipt, log, work, spec)
    assert row['grade'] == 'pass', row


def test_an_earlier_attempts_quota_output_is_not_charged_to_the_next_model(tmp_path):
    """11-27 (M4 harness): attempt 1 (neon) hit the quota, attempt 2 (sol) failed before writing .last.md; the stale
    quota text in .last.md made sol's grade void: quota."""
    receipt, log, work, spec = returned(tmp_path, rc=1, report='Working.')
    Path(str(spec)[:-3] + '.last.md').write_text(json.dumps({'error': 'Individual quota reached. Resets in 2h.'}))
    row = auto_grade.grade(receipt, log, work, spec)
    assert row['grade'] == 'fail', row


def test_agy_json_response_field_is_read_for_shipped(tmp_path):
    """11-27 pairtools: agy's .last.md is {"status": "SUCCESS", "response": "... Shipped: ...\\n"}."""
    receipt, log, work, spec = returned(tmp_path, report='# Fix')
    Path(str(spec)[:-3] + '.last.md').write_text(json.dumps({'status': 'SUCCESS', 'response': 'Fixed #279.\nShipped: fix.patch\n'}))
    assert auto_grade.grade(receipt, log, work, spec)['grade'] == 'pass'


def test_a_lost_launcher_exit_uses_the_executors_own_rc(tmp_path):
    receipt, log, work, spec = returned(tmp_path)
    data = json.loads(receipt.read_text()); data['run_id'] = 'r1'; receipt.write_text(json.dumps(data))
    log.write_text('EXECUTOR_RUN ' + json.dumps({'run_id': 'r1', 'rc': 0}) + '\nexit stopped by signal\n')
    assert auto_grade.grade(receipt, log, work, spec)['grade'] == 'pass'


def test_a_closed_override_run_can_be_graded_with_only_its_run_record(tmp_path, monkeypatch):
    monkeypatch.setenv('RH_MODEL_RUNS_LOG', str(tmp_path / 'model-runs.jsonl'))
    receipt, log, work, spec = returned(tmp_path, model='gpt-6.2-sol')
    data = json.loads(receipt.read_text())
    data.update(run_id='r1', source='override', executor='codex')
    receipt.write_text(json.dumps(data))
    log.write_text('MODEL_ATTEMPT ' + json.dumps(data) + '\nexit stopped by signal\n')
    auto_grade.run_records.open_run(dict(run_id='r1', utc=auto_grade.run_records.utc_now()))
    auto_grade.run_records.close_run('r1', rc=0)
    assert auto_grade.grade(receipt, log, work, spec, launcher_exit=True)['grade'] == 'pass'
    assert auto_grade.grade(receipt, log, work, spec, launcher_exit=True)['grade'] == 'pass'
    assert len((tmp_path / 'everyday-grades.jsonl').read_text().splitlines()) == 1


def test_a_lost_exit_code_on_a_shipped_job_is_the_harnesss(tmp_path):
    receipt, log, work, spec = returned(tmp_path)
    log.write_text('exit stopped by signal Thu Nov 26 20:25:55 EST 2026\n')
    row = auto_grade.grade(receipt, log, work, spec)
    assert row['grade'] == 'harness_fail' and 'exit unknown' in row['reason']


def test_a_provider_safety_refusal_is_void_not_the_models_fail(tmp_path):
    receipt, log, work, spec = returned(tmp_path, rc=1, report='Working.')
    log.write_text('MODEL_SELECTION ' + json.dumps(dict(selection_id='sid1')) + '\n'
                   'ERROR: This content was flagged for possible cybersecurity risk. If this seems wrong, try rephrasing.\n'
                   'MODEL_OUTCOME ' + json.dumps(dict(selection_id='sid1', exit_code=1)) + '\n')
    row = auto_grade.grade(receipt, log, work, spec)
    assert row['grade'] == 'void: provider refused'


def test_grade_persists_executor_cost_and_fails_open(tmp_path, monkeypatch):
    records = auto_grade.run_records
    monkeypatch.setenv('RH_MODEL_RUNS_LOG', str(tmp_path / 'model-runs.jsonl'))
    receipt, log, work, spec = returned(tmp_path, model='gpt-6.2-sol')
    data = json.loads(receipt.read_text())
    data.update(run_id='cost-run', executor='codex')
    receipt.write_text(json.dumps(data))
    records.open_run(dict(run_id='cost-run', utc=records.utc_now(), model='gpt-6.2-sol', backend='codex'))
    tokens = dict(input=200, cached_input=100, cache_write=0, output=30, reasoning=10, source='fixture')
    log.write_text('EXECUTOR_RUN ' + json.dumps(dict(run_id='cost-run', rc=0, token_usage=tokens)) + '\n')
    row = auto_grade.grade(receipt, log, work, spec)
    assert row['grade'] == 'pass'
    assert row['cost_usd']['tokens'] == tokens
    assert row['cost_usd']['api'] == 0.00051
    assert graded(tmp_path)['cost_usd'] == row['cost_usd']

    def unavailable(*args, **kwargs):
        raise OSError('synthetic telemetry error')

    monkeypatch.setattr(records.run_costs, 'cost_for', unavailable)
    row = auto_grade.grade(receipt, log, work, spec)
    assert row['grade'] == 'pass' and row['cost_usd']['api'] == 'unknown'
    assert row['cost_usd']['tokens']['reason'] == 'grade cost failed (OSError)'


def test_ask_passes_an_absolute_directory_to_the_executor(tmp_path, monkeypatch):
    """11-29 (math): from a relative result_dir the codex referee exited 1 at once ("No such file or directory")."""
    import subprocess as sp
    seen = {}
    def fake(cmd, **kw):
        seen['dir'] = cmd[cmd.index('--directory') + 1]
        return sp.CompletedProcess(cmd, 0, 'VERDICT: PASS', '')
    (tmp_path / 'pairs2/a1').mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(auto_grade.subprocess, 'run', fake)
    text, rc = auto_grade.ask({'model': 'gpt-6.2-astra', 'executor': 'codex'}, 'prompt', 'pairs2/a1', 'job')
    assert rc == 0 and seen['dir'] == str((tmp_path / 'pairs2/a1').resolve())


def test_a_timeout_after_shipping_is_partial_with_the_checks_named(tmp_path):
    """11-29 (ideas): ideas_mathnew_1129 shipped and passed its checks, then the launcher's clock fired (exit 124)."""
    receipt, log, work, spec = returned(tmp_path, rc=124)
    auto_grade.main(['--receipt', str(receipt), '--log', str(log), '--dir', str(work), '--spec', str(spec)])
    row = graded(tmp_path)
    assert row['grade'] == 'partial' and 'timed out (exit 124) after shipping; checks 1/1 pass' in row['note']
    receipt, log, work, spec = returned(tmp_path, rc=124, report='Working on it.')
    auto_grade.main(['--receipt', str(receipt), '--log', str(log), '--dir', str(work), '--spec', str(spec)])
    assert graded(tmp_path)['grade'] == 'fail'                     # not shipped is still the model's


def test_a_verdict_line_before_shipped_still_counts(tmp_path, monkeypatch):
    """12-01 math_c47urel1_1201: REPORT.md opened 'RESULT: yes' then 'Shipped: ...' and was graded fail."""
    report = 'RESULT: yes\nShipped: the release package\n\nDid this job find something new? No.'
    receipt, log, work, spec = returned(tmp_path, report=report)
    auto_grade.main(['--receipt', str(receipt), '--log', str(log), '--dir', str(work), '--spec', str(spec)])
    assert graded(tmp_path)['grade'] == 'pass'
    receipt, log, work, spec = returned(tmp_path, report='RESULT: no\nDid this job find something new? No.')
    auto_grade.main(['--receipt', str(receipt), '--log', str(log), '--dir', str(work), '--spec', str(spec)])
    assert graded(tmp_path)['grade'] == 'fail'
    receipt, log, work, spec = returned(tmp_path, report=report)
    ssh = tmp_path / 'fake-ssh'
    ssh.write_text('#!/bin/sh\nwhile [ "$1" = "-o" ]; do shift 2; done\nshift\nexec sh -c "$*"\n')
    ssh.chmod(0o755)
    monkeypatch.setenv('LAUNCH_SSH', str(ssh))
    auto_grade.main(['--receipt', str(receipt), '--log', str(log), '--dir', str(work), '--spec', str(spec), '--host', 'm5'])
    assert graded(tmp_path)['grade'] == 'pass'


def capped_log(log, line, rc):
    """The log of one attempt whose executor printed LINE before it stopped."""
    log.write_text('MODEL_SELECTION {"selection_id": "sid1"}\n' + line + '\nMODEL_OUTCOME '
                   + json.dumps(dict(selection_id='sid1', exit_code=rc)) + '\n')


def test_a_spend_cap_is_labelled_and_never_scored_against_the_model(tmp_path):
    """Ricardo, 12-21: a $1 cap is the harness's limit. Shipped or not, the run is void, not a fail."""
    for report in ('Working on it.', 'Shipped: the table'):
        receipt, log, work, spec = returned(tmp_path, rc=1, report=report)
        capped_log(log, 'spend cap of $1.00 reached; stopped', 1)
        auto_grade.main(['--receipt', str(receipt), '--log', str(log), '--dir', str(work), '--spec', str(spec)])
        row = graded(tmp_path)
        assert (row['grade'], row['grader'], row['capped']) == ('void: spend cap', 'harness', 'spend')


def test_a_clock_cap_is_labelled_but_keeps_its_grade(tmp_path):
    receipt, log, work, spec = returned(tmp_path, rc=124, report='Working on it.')
    capped_log(log, 'wall-clock cap of 5400s reached; stopped', 124)
    auto_grade.main(['--receipt', str(receipt), '--log', str(log), '--dir', str(work), '--spec', str(spec)])
    row = graded(tmp_path)
    assert (row['grade'], row['capped']) == ('fail', 'wall-clock')


def test_the_grader_is_told_when_text_was_cut():
    assert auto_grade.clip('short') == 'short'
    cut = auto_grade.clip('x' * (auto_grade.PROMPT_CHARS + 7))
    assert cut.endswith('[cut here: 7 more characters are not shown]')
