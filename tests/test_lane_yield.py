import importlib.util, json, os, time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('lane_yield', ROOT / 'harness/tools/lane-yield/lane_yield.py')
ly = importlib.util.module_from_spec(spec); spec.loader.exec_module(ly)


def write_log(p, hours):
    p.write_text('=== run 1 model m Tue Nov  3 00:00:00 EST 2026\nwork\n'
                 f'exit 0 Tue Nov  3 {hours:02d}:00:00 EST 2026\n')


def claim(d, new, verdict, when):
    d.mkdir(parents=True)
    head = ('NEW: yes\nPrinted: 1.0 in https://arxiv.org/abs/2601.00001\nOurs: 1.1\nCited by: 0 papers since 2026 (OpenAlex W1, checked 2026-11-04); closest: none\nKind: value\n' if new else 'NEW: no\n')
    (d / 'CLAIM.md').write_text(head + 'Standard method: x\nDeviations: none\n')
    (d / 'VERDICT.md').write_text(verdict + '\n')
    os.utime(d / 'VERDICT.md', (when, when))


def test_parse_launcher_stamps():
    assert ly.parse_stamp('exit 0 Wed Nov  4 02:23:40 EST 2026') is not None
    assert ly.parse_stamp('=== attempt 2 model gpt Wed Nov  4 02:23:40 EST 2026') is not None
    assert ly.parse_stamp('exit') is None


def test_a_stopped_job_closes_its_run():
    """The exit reason is free text. 'exit stopped by job-stop' used to parse as nothing, so the
    run never closed and job_hours counted it as running until now (216 h for three VE jobs)."""
    for reason in ('0', '137', 'stopped by job-stop', 'stopped by signal', 'stopped by operator'):
        line = f'exit {reason} Mon Nov  2 16:48:56 EST 2026'
        assert ly.parse_stamp(line) is not None, line


def test_job_hours_does_not_count_a_stopped_job_as_still_running(tmp_path):
    log = tmp_path / 've.log'
    log.write_text('=== attempt 1 model gpt-6.1-sol Mon Nov  2 16:48:13 EST 2026\nwork\n'
                   'exit stopped by job-stop Mon Nov  2 16:48:47 EST 2026\n'
                   'exit stopped by signal Mon Nov  2 16:48:56 EST 2026\n')
    start = ly.parse_stamp('exit 0 Mon Nov  2 00:00:00 EST 2026')
    end = ly.parse_stamp('exit 0 Wed Nov  4 00:00:00 EST 2026')  # two days later, nothing running
    hours = ly.job_hours([str(log)], start, end)
    assert hours < 0.02, hours  # the real run was 34 seconds


def test_results_ledger_counts_refereed_new_results(tmp_path):
    log = tmp_path / 'math_a.log'; write_log(log, 23)
    now = ly.parse_stamp('exit 0 Tue Nov  3 23:30:00 EST 2026')
    ledger = tmp_path / 'RESULTS.jsonl'
    cfg = {'logs': [str(log)], 'results': [str(ledger)]}
    assert ly.check_lane('m', cfg, now)['new_yes'] == 0
    utc = ly.datetime.fromtimestamp(now - 3600).astimezone().isoformat()
    ledger.write_text(json.dumps({'utc': utc, 'new': True, 'kind': 'value', 'referee': 'NONE'}) + '\n')
    assert ly.check_lane('m', cfg, now)['new_yes'] == 0  # unrefereed does not count
    ledger.write_text(json.dumps({'utc': utc, 'new': True, 'kind': 'value', 'referee': 'HOLDS'}) + '\n')
    assert ly.check_lane('m', cfg, now)['new_yes'] == 1


def outreach(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'a') as f:
        for row in rows:
            f.write(json.dumps(row) + '\n')


def test_a_rerun_row_is_not_counted_as_yield(tmp_path):
    """A reproduction is not a new result, and the friends ledger has a rerun row counted as
    one. log-result refuses new rerun rows from 11-06; history still holds them.
    """
    now = time.time()
    led = tmp_path / 'RESULTS.jsonl'
    stamp = datetime.fromtimestamp(now - 600, tz=timezone.utc).isoformat()
    led.write_text('\n'.join(json.dumps(r) for r in [
        dict(utc=stamp, new=True, kind='rerun', what='reproduced it', link='x', referee='HOLDS'),
    ]) + '\n')
    cfg = dict(logs=[], claims=[], results=[str(led)], hold=str(tmp_path / 'HOLD'),
               max_job_hours_without_new=20, max_attempts_without_new=1)
    r = ly.check_lane('f', cfg, now)
    assert r['attempts'] == 1, 'it still counts as an attempt'
    assert r['new_yes'] == 0, 'but not as yield'
    # A real new row in the same ledger does count.
    with open(led, 'a') as f:
        f.write(json.dumps(dict(utc=stamp, new=True, kind='value', what='a bound',
                                link='https://github.com/t/p/pull/9', referee='HOLDS')) + '\n')
    assert ly.check_lane('f', cfg, now)['new_yes'] == 1

