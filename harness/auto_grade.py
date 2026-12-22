#!/usr/bin/env python3
"""Grade an executor attempt using the original job directory and checks.

launch.sh calls this when an attempt ends. The grade comes from the job's own acceptance checks first:
  - the executor's exit code for this selection (0 needed),
  - REPORT.md opens with "Shipped:" and STATUS.md with "You asked:" (the hard-rule lines),
  - every "Check: COMMAND" line in the spec, run in the work dir with a time limit.
All pass: pass. No exit 0 or no Shipped line: fail. Shipped but a check failed: partial. When the spec has no
Check lines, the call needs judgment, so the lane's reviewing model (the leaderboard's review pick, from
another family than the producer, never delegated) reads the spec and REPORT.md and answers
PASS, PARTIAL or FAIL. If that cannot be had, the job gets "void: <reason>" (counted, outside the rate).
An executor run that hit its quota is "void: quota" before any of this: infrastructure, not the model.
The row records the producer model and the grader (checks, or the reviewing model).

  auto_grade.py --receipt JOB.log.selection.json --log JOB.log --dir WORKDIR --spec JOB.md
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import shlex
import socket
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from shell_commands import command_argv, shell_commands  # noqa: E402
import worker_models as wm
import run_records
import score_verdicts
from model_slugs import canon  # noqa: E402

PROVIDER_REFUSAL = re.compile(r'flagged for possible cybersecurity risk|content was flagged|violates our usage polic', re.I)
CHECK = re.compile(r'^[ \t]*[-*]?[ \t]*check:[ \t]*(\S.*)$', re.I | re.M)
VERDICT = re.compile(r'\b(PASS|PARTIAL|FAIL)\b')
CHECK_SECONDS = 600
CAPPED = re.compile(r'^(wall-clock|spend) cap of \S+ reached; stopped', re.M)   # agent_executor's own lines
PROMPT_CHARS = 12000


def clip(text, limit=PROMPT_CHARS):
    """TEXT for the grader's prompt, saying so when it is cut."""
    return text if len(text) <= limit else '{}\n[cut here: {} more characters are not shown]'.format(
        text[:limit], len(text) - limit)


VERDICT_LINE = re.compile(r'\s*(RESULT|Verdict):')


def first_line(path):
    """First line that is not blank, a heading or a standalone verdict line ("RESULT: yes", which the effort floor
    accepts): 12-01 math_c47urel1_1201 opened REPORT.md with "RESULT: yes" then "Shipped:" and was graded fail."""
    try:
        for line in Path(path).read_text(errors='replace').splitlines():
            if line.strip() and not line.lstrip().startswith('#') and not VERDICT_LINE.match(line):
                return line.strip()
    except OSError:
        pass
    return ''


def exit_code(log, selection_id, run_id=None):
    try:
        lines = Path(log).read_text(errors='replace').splitlines()
    except OSError:
        return None
    for line in reversed(lines):
        if line.startswith(('MODEL_OUTCOME ', 'MODEL_ATTEMPT_OUTCOME ')):
            try:
                row = json.loads(line.split(' ', 1)[1])
            except ValueError:
                continue
            if row.get('selection_id') == selection_id and (not run_id or row.get('run_id') == run_id):
                return row.get('exit_code')
    return None


# RULE #1 (11-20): a run the harness refused never reached the model, so it is never pass, partial or fail.
# math_huntfree_1120 was graded 'fail' for a refusal (exit 75). Exit 75 (tempfail) and 78 (config) are the
# launcher's refusal codes; the patterns are their refusal lines.
HARNESS_EXITS = (75, 78)
HARNESS_LINES = re.compile(r'^(?:launch\.sh (?:REFUSED|refused).*|'
                           r'launch-guard: REFUSED.*|\[[\w.-]+\] REFUSED \(.*|agent_executor refused: .*|'
                           # 11-22: the executor CLI is not installed where the job ran (ddbench_scan_1122, agy on the M4)
                           r"FileNotFoundError: \[Errno 2\] No such file or directory: '(?:[^']*/)?(?:agy|codex|claude)'|"
                           r'(?:zsh|bash|sh): (?:\d+: )?command not found: (?:agy|codex|claude)|'
                           r'(?:zsh|bash|sh): (?:\d+: )?(?:agy|codex|claude): command not found)$', re.M)


def selection_text(log, selection_id, run_id=None):
    """The log between this selection's MODEL_SELECTION and its MODEL_OUTCOME (the attempt's own output)."""
    try:
        lines = Path(log).read_text(errors='replace').splitlines()
    except OSError:
        return ''
    inside, part = False, []
    for line in lines:
        if line.startswith(('MODEL_SELECTION ', 'MODEL_ATTEMPT ', 'MODEL_OUTCOME ', 'MODEL_ATTEMPT_OUTCOME ')):
            try:
                row = json.loads(line.split(' ', 1)[1])
                mine = row.get('selection_id') == selection_id
            except (ValueError, AttributeError):
                mine = False
            if mine and line.startswith('MODEL_SELECTION '):
                inside = not run_id
            elif mine and row.get('run_id') == run_id:
                if line.startswith(('MODEL_OUTCOME ', 'MODEL_ATTEMPT_OUTCOME ')):
                    break
                inside, part = True, []
            continue
        if inside:
            part.append(line)
    return '\n'.join(part)


def harness_refusal(log, receipt, rc):
    """'harness: <reason>' when the wrapper or the launcher refused this run, else None."""
    found = HARNESS_LINES.findall(selection_text(log, receipt.get('selection_id'), receipt.get('run_id')))
    if found:
        return 'harness: ' + ' '.join(found[-1].split())[:300]
    if rc in HARNESS_EXITS:
        return 'harness: exit {} (a wrapper or launcher refusal code; the model did not run to completion)'.format(rc)
    return None


# Literal paths in acceptance checks. File-test operands can also be extensionless.
FILE_WORD = re.compile(r'(?:[~/]|\.{1,2}/|[^ /]+/|[^/]*\.[A-Za-z][A-Za-z0-9_-]*\Z)')
FILE_INPUTS = {'cat', 'cmp', 'diff', 'head', 'tail', 'wc', 'shasum', 'sha256sum'}
FILE_TESTS = {'-e', '-f', '-d', '-s', '-r', '-w', '-x', '-h', '-L', '-nt', '-ot', '-ef'}


def required_files(spec_text):
    paths = dict.fromkeys(('STATUS.md', 'REPORT.md'))
    for command in CHECK.findall(spec_text):
        for raw, _ in shell_commands(command):
            argv = command_argv(raw)
            if not argv:
                continue
            head = Path(argv[0]).name
            operands = argv if argv[0].startswith(('./', '../', '/')) else argv[1:]
            previous = ''
            for word in operands:
                token = word.strip('`[],;').split('::', 1)[0]
                if token.startswith('$PWD/'):
                    token = token[len('$PWD/'):]
                path_test = head in ('test', '[', '[[') and previous in FILE_TESTS
                named_path = FILE_WORD.fullmatch(token) or (
                    FILE_WORD.match(token) and ('/' in token or token.startswith('~')))
                if (token and not token.startswith(('-', '>')) and not any(c in token for c in '$*?<>|')
                        and '://' not in token and (path_test or previous == '<' or named_path
                                                       or (head in FILE_INPUTS and not token.isdigit()))):
                    paths[token] = None
                previous = word
    return list(paths)


def ssh_command(host, command):
    return shlex.split(os.environ.get('LAUNCH_SSH') or 'ssh') + [
        '-o', 'BatchMode=yes', host, command]


def inspect_workdir(workdir, files, host=''):
    if not host:
        missing = [name for name in files if not (
            (workdir / Path(name).expanduser()).is_file() if name in ('STATUS.md', 'REPORT.md')
            else (workdir / Path(name).expanduser()).exists())]
        return missing, first_line(workdir / 'STATUS.md'), first_line(workdir / 'REPORT.md')

    def check(name):
        # Permit the remote shell to expand its own home, without evaluating other substitutions.
        path = ('"$HOME"/' + shlex.quote(name[2:])) if name.startswith('~/') else shlex.quote(name)
        predicate = '-f' if name in ('STATUS.md', 'REPORT.md') else '-e'
        return 'test {} {} || printf "missing %s\\n" {}'.format(predicate, path, shlex.quote(name))

    commands = [check(name) for name in files]
    for field, name in [('status', 'STATUS.md'), ('report', 'REPORT.md')]:
        commands.append("awk -v tag='{} ' '/^[[:space:]]*($|#|RESULT:|Verdict:)/ {{next}} {{print tag $0; exit}}' "
                        "{} 2>/dev/null || :".format(field, name))
    try:
        result = subprocess.run(ssh_command(host, 'cd {} && {{ {}; }}'.format(
            shlex.quote(str(workdir)), '; '.join(commands))), capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return ['directory unavailable'], '', ''
    if result.returncode:
        return ['directory unavailable'], '', ''
    missing, headers = [], {}
    for line in result.stdout.splitlines():
        key, _, value = line.partition(' ')
        if key == 'missing':
            missing.append(value)
        else:
            headers[key] = value.strip()
    return missing, headers.get('status', ''), headers.get('report', '')


def run_checks(spec_text, workdir, host=''):
    """(command, passed) per Check: line. A --host job's outputs stay on the host (only STATUS.md, REPORT.md and
    a few small files come back), so its checks run there, in the same work dir, over ssh. 11-20: three jobs
    run on the m5 from the M4 shipped out.txt there and were graded fail by a reviewer reading the M4's copy."""
    results = []
    for command in CHECK.findall(spec_text or ''):
        try:
            if host:
                argv = ssh_command(host, 'cd {} && {}'.format(shlex.quote(str(workdir)), command))
                done = subprocess.run(argv, capture_output=True, timeout=CHECK_SECONDS)
            else:
                done = subprocess.run(command, shell=True, cwd=workdir, capture_output=True, timeout=CHECK_SECONDS)
            results.append((command, done.returncode == 0))
        except subprocess.TimeoutExpired:
            results.append((command, False))
    return results


def ask(pick, prompt, workdir, job):
    """(text, exit code) from the reviewing model PICK answering PROMPT once, at low effort; (None, why) if it did not
    run. The one place a referee-role call is made: review() and tools/equivalence.py both go through it."""
    model, backend = pick.get('route_model') or pick['model'], pick['executor']
    executable = {'codex': os.environ.get('LAUNCH_CODEX', 'codex'), 'claude': os.environ.get('LAUNCH_CLAUDE', 'claude'),
                  'agy': os.environ.get('LAUNCH_AGY', 'agy')}[backend]
    with tempfile.TemporaryDirectory(prefix='rh-grade-') as box:
        out = Path(box) / 'grade.out'
        try:
            done = subprocess.run([sys.executable, str(HERE / 'agent_executor.py'), '--backend', backend,
                                   '--executable', executable,
                                   # 11-29 (math): codex exits 1 at once on a relative --directory ("No such file or
                                   # directory"); claude tolerated it. Always pass an absolute path.
                                   '--directory', str(Path(workdir).expanduser().resolve()), '--model', model,
                                   '--allowed-tools', 'Read,Glob,Grep',   # a grader reads the job, never edits it
                                   '--effort', 'low', '--output', str(out), '--timeout-seconds', '900'],
                                  env={**{k: v for k, v in os.environ.items() if not k.startswith('RH_LAUNCH_')},
                                       'RH_JOB': job, 'RSTACK_CALL_ROLE': 'review'},
                                  input=prompt, capture_output=True, text=True, timeout=1000)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return None, str(exc)
        text = out.read_text(errors='replace') if out.exists() else done.stdout
    try:
        data = json.loads(text)
        text = str(data.get('result') or data.get('response') or text) if isinstance(data, dict) else text
    except ValueError:
        pass
    return text, done.returncode


def review(receipt, spec_text, workdir, roles_file=None):
    """(verdict, grader model, reason) from the lane's reviewing model, or (None, model, why)."""
    pick = wm.select('review', 'codex', path=roles_file, made_by=receipt.get('route_model') or receipt['model'],
                     job=receipt.get('job', '') + '-grade', lane=receipt.get('lane', ''), pin='auto-grade at return')
    model = pick.get('route_model') or pick['model']
    report = ''
    try:
        report = clip((Path(workdir) / 'REPORT.md').read_text(errors='replace'))
    except OSError:
        pass
    prompt = ('You grade a finished job. Read its spec and its REPORT.md below, and check the work dir {} if you '
              'need to. Answer on the first line with exactly one word: PASS (it shipped what the spec asked), '
              'PARTIAL (some of it) or FAIL (not usable), then explain why. Include CONTROLS, CONTRADICTING, '
              'LABELS and CLEAN_ROOM with the file, command, count or line you checked for each.\n\n--- SPEC ---\n{}\n\n'
              '--- REPORT.md ---\n{}\n').format(workdir, clip(spec_text or ''), report)
    text, rc = ask(pick, prompt, workdir, receipt.get('job', '') + '-grade')
    if text is None:
        return None, model, 'grader did not run: {}'.format(rc)
    found = VERDICT.search(text.strip().splitlines()[0] if text.strip() else '')
    if rc or not found:
        return None, model, 'grader gave no verdict (exit {})'.format(rc)
    return found.group(1).lower(), model, ' '.join(text.split())[:300]


def final_response(spec, host=''):
    """The job's final response (<spec>.last.md), as text: agy/claude JSON results are unwrapped. '' if unavailable."""
    if not spec:
        return ''
    path = Path(str(spec)[:-3] + '.last.md') if str(spec).endswith('.md') else Path(str(spec) + '.last.md')
    text = ''
    if host:
        # The executor writes .last.md where it ran; a controller's copy can be an earlier attempt's (11-27 sourmash).
        try:
            result = subprocess.run(ssh_command(host, 'cat ' + shlex.quote(str(path))), capture_output=True,
                                    text=True, timeout=30)
            text = result.stdout if result.returncode == 0 else ''
        except (OSError, subprocess.TimeoutExpired):
            text = ''
    if not text:
        try:
            text = path.read_text(errors='replace')
        except OSError:
            return ''
    try:
        data = json.loads(text)
        if isinstance(data, dict):   # claude: result; agy: response; both: error
            text = '\n'.join(str(data.get(k) or '') for k in ('result', 'response', 'error'))
    except ValueError:
        pass
    return text


def shipped_in_response(text):
    """11-27: some lanes' specs ask for "Shipped: ..." at the end of the final response, not in REPORT.md."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return bool(lines) and lines[-1].startswith('Shipped:')


def grade(receipt_path, log, workdir, spec, roles_file=None, no_checks=False, host='', retried=False,
          launcher_exit=False):
    receipt = json.loads(Path(receipt_path).read_text())
    workdir = Path(workdir).absolute()
    spec_text = Path(spec).read_text(errors='replace') if spec and Path(spec).is_file() else ''
    model = receipt.get('route_model') or receipt['model']
    model = canon(model) or model
    run_id = receipt.get('run_id')
    grade_id = 'grade-' + (run_id or receipt['selection_id'])
    ledger = Path(receipt_path).with_name('everyday-grades.jsonl')
    if launcher_exit:
        existing = next((row for row in run_records.read_jsonl(ledger) if row.get('id') == grade_id), None)
        if existing:
            return existing
    rc = exit_code(log, receipt.get('selection_id'), run_id)
    closed = None
    if run_id:
        try:
            metrics = {'rc': rc}
            lines = Path(log).read_text(errors='replace').splitlines() if Path(log).exists() else []
            for line in lines:
                if line.startswith('EXECUTOR_RUN '):
                    try:
                        summary = json.loads(line[len('EXECUTOR_RUN '):])
                        if summary.get('run_id') == run_id:
                            metrics = {key: summary[key] for key in ('closed_at', 'wall_seconds', 'tokens', 'cost_usd',
                                                                     'token_usage', 'rc')
                                       if key in summary}
                    except (ValueError, AttributeError):
                        continue
            closed = run_records.close_run(run_id, **metrics)
            if rc is None:
                # An executor can close its run even when the launcher loses its outcome or log output.
                rc = metrics.get('rc')
                if rc is None and closed:
                    rc = closed.get('rc')
        except OSError as exc:
            run_records.warn(exc)
    quota = wm.quota_failure(log, receipt)
    if not quota and closed and closed.get('reason') == 'quota':
        quota = 'quota'
    cached = []

    def response():   # read once, and only when the log and REPORT.md do not settle it (an ssh call for host jobs)
        if not cached:
            cached.append(final_response(spec, host))
        return cached[0]

    capped = CAPPED.search(selection_text(log, receipt.get('selection_id'), run_id))
    refused = harness_refusal(log, receipt, rc)
    missing = []
    if run_records.is_probe(receipt) or os.environ.get('RH_RUN_PURPOSE') == 'probe':
        result, grader, reason = 'void: probe', 'probe', 'probe'
    elif rc != 0 and PROVIDER_REFUSAL.search(selection_text(log, receipt.get('selection_id'), run_id)):
        # 11-27 lean-svm round2: OpenAI's filter stopped three audits in 5-45 s; the model never worked on them.
        result, grader, reason = 'void: provider refused', 'harness', 'provider safety filter refused the spec'
    elif quota:
        result, grader, reason = 'ungraded', 'quota', quota
    elif refused:
        result, grader, reason = 'ungraded', 'harness', refused
    elif capped and capped[1] == 'spend':
        # Ricardo, 12-21: the dollar cap is the harness's limit, so stopping on it never counts for or against the
        # model. A timeout before shipping is still the model's (11-27).
        result, grader, reason = 'void: spend cap', 'harness', capped[0]
    elif rc in (-15, -2, -1, 129, 130, 143) or (launcher_exit and rc is None):
        result, grader, reason = 'void: launcher interrupted', 'launcher', 'launcher interrupted (exit {})'.format(
            rc if rc is not None else 'unknown')
    elif retried and rc == 0:
        result, grader, reason = 'ungraded', 'launcher', 'attempt continued before grading'
    else:
        missing, status, report = inspect_workdir(workdir, required_files(spec_text), host)
        shipped = report.startswith('Shipped:') or shipped_in_response(response())
        restated = status.startswith('You asked:')
        grader = 'checks'
        unreachable = 'directory unavailable' in missing or (not host and not workdir.is_dir())
        if missing and unreachable:
            # The only harness gap: the files may exist where the job ran, but this grader cannot see them.
            result, grader, reason = 'ungraded', 'harness', 'workdir incomplete: ' + ', '.join(missing)
        elif missing and '/sweep-work/runs/' in str(Path(log).absolute()):
            # 11-27: a sweep stage writes its stage output, not STATUS.md/REPORT.md; the sweep reports it.
            result, grader, reason, missing = 'void: sweep stage', 'harness', 'sweep stage: graded by its sweep', []
        elif missing:
            # 11-27: the job's own dir, on the host it ran on, has no REPORT.md (or a checked file): the model did
            # not ship it. That is the model's result (fail, or partial via the failed check), not a harness gap.
            reason_missing, missing = ', '.join(missing), []
            if rc != 0 or not shipped:
                result, reason = 'fail', 'exit {}; not shipped: {}'.format(rc, reason_missing)
            else:
                result, reason = 'partial', 'Shipped, but missing: ' + reason_missing
        elif rc is None and shipped:
            # 11-27 sourmash: the executor finished (rc 0 on its host) but the launcher's link to it was stopped by a
            # signal, so no exit code reached the log. A job that shipped is not failed for the harness's lost exit.
            result, grader, reason = 'ungraded', 'harness', 'exit unknown: the launcher lost the executor; shipped'
        elif rc == 124 and shipped:
            # 11-29 (ideas): the launcher's clock (exit 124) stopped a job after it shipped and its checks passed.
            # The clock is the harness's; what shipped is graded, at most partial.
            checks = [] if no_checks else run_checks(spec_text, workdir, host)
            ok = sum(1 for _, good in checks if good)
            result = 'partial'
            reason = 'timed out (exit 124) after shipping; checks {}/{} pass'.format(ok, len(checks)) if checks \
                else 'timed out (exit 124) after shipping'
        elif rc != 0 or not shipped:
            result, reason = 'fail', 'exit {}; Shipped line {}'.format(rc, 'yes' if shipped else 'no')
        else:
            checks = [] if no_checks else run_checks(spec_text, workdir, host)
            if checks:
                result = 'pass' if restated and all(ok for _, ok in checks) else 'partial'
                notes = ['You asked line ' + ('yes' if restated else 'no')]
                notes.extend('check {}: {}'.format('ok' if ok else 'FAILED', command[:80]) for command, ok in checks)
                reason = '; '.join(notes)
            elif host:
                result, grader, reason = 'ungraded', 'harness', 'review requires access to the execution host'
            elif receipt.get('source') != 'delegate':
                result, reason = 'ungraded', 'no acceptance checks or downstream review'
            else:
                result, grader, reason = review(receipt, spec_text, workdir, roles_file)
                result = result or 'ungraded'
    result = score_verdicts.migrate(result, dict(reason='quota' if quota else reason, grader=grader))
    row = dict(id=grade_id, date=dt.date.today().isoformat(),
               source_kind='everyday', job=receipt.get('job'), grade=result, model=model, producer=model,
               grader=grader, role=receipt.get('role'), auto=True, note=reason[:500],
               reason='quota' if quota else reason, grade_host=host or socket.gethostname(),
               grade_dir=str(workdir), missing_files=missing)
    if capped:
        row['capped'] = capped[1]   # stopped by the harness's own limit, whatever the grade
    served = ((closed or {}).get('token_usage') or {}).get('served_models')
    if served:
        row['served_models'] = served   # can differ from `model` after a refusal fallback
    if run_id:
        row['run_id'] = run_id
        row['cost_usd'] = run_records.grade_cost(run_id, closed, local=not host)
    wm.log_record(ledger, '', row)
    wm.log_record(log, 'MODEL_GRADE', row)
    if result.startswith('void:') and receipt.get('source') == 'delegate' and grader not in ('harness', 'quota', 'launcher', 'probe'):
        wm.morning_report([(row['job'], receipt.get('lane'), model)], reason=reason)
    return row


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--receipt', type=Path, required=True)
    p.add_argument('--log', type=Path, required=True)
    p.add_argument('--dir', type=Path, required=True)
    p.add_argument('--spec', type=Path)
    p.add_argument('--roles-file', type=Path)
    p.add_argument('--no-checks', action='store_true', help='skip Check: commands')
    p.add_argument('--host', default='', help='the work ran on this ssh host: run the Check: commands there')
    p.add_argument('--retried', action='store_true')
    p.add_argument('--launcher-exit', action='store_true', help='grade an attempt left pending when the launcher exited')
    a = p.parse_args(argv)
    try:
        if a.host and not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,62}', a.host):
            raise ValueError('--host must be an ssh alias')
        row = grade(a.receipt, a.log, a.dir, a.spec, a.roles_file, a.no_checks, a.host, a.retried, a.launcher_exit)
        print('auto-graded {} {} (producer {}, grader {})'.format(row['job'], row['grade'], row['producer'],
                                                                  row['grader']))
        return 0
    except (OSError, ValueError, KeyError) as exc:
        print('auto_grade: ' + str(exc), file=sys.stderr)
        return 0   # never fails the job; --record-ungraded after it still records the return


if __name__ == '__main__':
    raise SystemExit(main())
