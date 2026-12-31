"""Tests for the general worktree hook, using local subprocess payloads only."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import pytest

GATE = Path(__file__).resolve().parents[2] / 'tools/email-voice-gate.py'
spec = importlib.util.spec_from_file_location('outreach_gate_under_test', GATE)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


@pytest.fixture
def ledger(tmp_path):
    lane = tmp_path / 'lanes/test'
    lane.mkdir(parents=True)
    draft = tmp_path / 'draft.txt'
    draft.write_text('Which landmark would you measure?\n')
    digest = hashlib.sha256(draft.read_bytes()).hexdigest()
    row = dict(id='approved-one', status='approved', draft_path=str(draft), approval=dict(sha256=digest, quote='Send this one'))
    path = lane / 'OUTREACH.jsonl'
    path.write_text(json.dumps(row) + '\n')
    return tmp_path, path, draft, row


def pipe(root, text, mode='warn', **extra):
    env = dict(os.environ, RH_OUTREACH_ROOT=str(root), RH_OUTREACH_GATE=mode)
    payload = {'tool_input': dict(body=text, **extra)}
    run = subprocess.run([sys.executable, str(GATE)], input=json.dumps(payload), text=True, capture_output=True, env=env, timeout=10)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout) if run.stdout else None


def test_pipe_allows_approved_exact_body(ledger):
    root, _, draft, _ = ledger
    assert pipe(root, draft.read_text(), 'enforce') is None


def test_pipe_warns_unknown_by_default(ledger, monkeypatch):
    root, _, _, _ = ledger
    monkeypatch.delenv('RH_OUTREACH_GATE', raising=False)
    event = io.StringIO(json.dumps({'tool_input': {'body': 'A different question?'}}))
    out = io.StringIO()
    with patch.object(gate, 'HARNESS', root), patch.object(sys, 'stdin', event), contextlib.redirect_stdout(out):
        assert gate.main() == 0
    result = json.loads(out.getvalue())
    assert 'WARNING' in result['systemMessage'] and 'rh outreach approve' in result['systemMessage']
    assert 'permissionDecision' not in out.getvalue()


def test_pipe_denies_unknown_in_enforce(ledger):
    root, _, _, _ = ledger
    result = pipe(root, 'A different question?', 'enforce')
    assert result['hookSpecificOutput']['permissionDecision'] == 'deny'
    assert 'rh outreach lint' in result['hookSpecificOutput']['permissionDecisionReason']


@pytest.mark.parametrize('mode', ['warn', 'enforce'])
def test_pipe_denies_xlint_fail_in_both_modes(ledger, mode):
    root, _, _, _ = ledger
    result = pipe(root, 'Hello! Can you help?', mode)
    assert result['hookSpecificOutput']['permissionDecision'] == 'deny'
    assert 'xlint' in result['hookSpecificOutput']['permissionDecisionReason']


def test_changed_file_and_changed_payload_invalidate_approval(ledger):
    root, _, draft, _ = ledger
    original = draft.read_text()
    assert not gate.approved_body({'body': original.strip()}, root)
    assert not gate.approved_body({'body': original + 'More.'}, root)
    draft.write_text('Changed on disk.')
    assert not gate.approved_body({'body': original}, root)


@pytest.mark.parametrize('status', ['sent', 'drafted', 'linted', 'closed', 'dropped'])
def test_latest_row_wins_gate(ledger, status):
    root, path, draft, row = ledger
    with path.open('a') as f:
        f.write(json.dumps(dict(row, status=status)) + '\n')
    assert not gate.approved_body({'body': draft.read_text()}, root)


def test_gate_does_not_approve_normalized_history_html_or_multiple_bodies(ledger):
    root, _, draft, _ = ledger
    original = draft.read_text()
    for payload in ({'htmlBody': '<p>' + original + '</p>'}, {'body': original + '\n> history'},
                    {'body': original, 'text': 'different body'}):
        assert not gate.approved_body(payload, root)


def test_voice_failure_denies_even_approved_hash(ledger):
    root, path, draft, row = ledger
    draft.write_text('Hello! Can you help?')
    row['approval']['sha256'] = hashlib.sha256(draft.read_bytes()).hexdigest()
    path.write_text(json.dumps(row) + '\n')
    assert pipe(root, draft.read_text(), 'enforce')['hookSpecificOutput']['permissionDecision'] == 'deny'


def test_missing_xlint_fails_closed(ledger):
    root, _, draft, _ = ledger
    event = io.StringIO(json.dumps({'tool_input': {'body': draft.read_text()}}))
    out = io.StringIO()
    with patch.object(gate, 'VOICE_COMMAND', [str(root / 'missing-checker')]), patch.object(sys, 'stdin', event), contextlib.redirect_stdout(out):
        assert gate.main() == 0
    assert json.loads(out.getvalue())['hookSpecificOutput']['permissionDecision'] == 'deny'


def paper_cut_env(tmp_path, root):
    bank = tmp_path / 'bank.jsonl'
    bank.write_text(json.dumps({'text': 'thanks, that makes sense'}) + '\n')
    spec = tmp_path / 'banks.json'
    spec.write_text(json.dumps({'v2': {'path': str(bank), 'lang': 'en'}}))
    state = tmp_path / 'cuts-state'
    return dict(os.environ, RH_OUTREACH_ROOT=str(root), RH_OUTREACH_GATE='warn', RH_VOICE_BANKS=str(spec),
                RH_VOICE_CUTS_STATE=str(state), RH_ENV_FILE=os.devnull), state


def run_gate(env, text):
    run = subprocess.run([sys.executable, str(GATE)], input=json.dumps({'tool_input': {'body': text}}),
                         text=True, capture_output=True, env=env, timeout=10)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout) if run.stdout else None


def test_with_banks_a_body_needs_a_paper_cut_pass_or_an_approved_draft(ledger, tmp_path):
    root, _, draft, _ = ledger
    env, state = paper_cut_env(tmp_path, root)
    denied = run_gate(env, 'thanks, that makes sense')
    assert denied['hookSpecificOutput']['permissionDecision'] == 'deny' and 'paper-cut' in str(denied)
    assert run_gate(env, draft.read_text()) is None, 'an approved draft already passed lint'
    sys.path.insert(0, str(GATE.parents[1] / 'harness'))
    import voice_cuts
    voice_cuts.record_pass(tmp_path / 'x.txt', 'thanks, that makes sense', {'cuts': 1}, state=state)
    result = run_gate(env, 'thanks,  that makes sense\n\nOn Mon, someone wrote:\n> old')
    assert result is None or 'permissionDecision' not in str(result)


def test_without_banks_the_paper_cut_rule_is_off(ledger, tmp_path):
    root, _, _, _ = ledger
    env, _ = paper_cut_env(tmp_path, root)
    del env['RH_VOICE_BANKS']
    result = run_gate(env, 'A different question?')
    assert result is None or 'paper-cut' not in str(result)


@pytest.mark.parametrize('payload', ['not json', '"a string"', '[1, 2]', '{"tool_input": "text"}'])
def test_unreadable_input_is_refused_not_allowed(ledger, payload):
    """11-08 hook audit: a send gate that crashes or exits 0 on input it cannot read lets the send through."""
    root, _, _, _ = ledger
    env = dict(os.environ, RH_OUTREACH_ROOT=str(root), RH_ENV_FILE=os.devnull)
    run = subprocess.run([sys.executable, str(GATE)], input=payload, text=True, capture_output=True, env=env, timeout=10)
    assert run.returncode == 0 and json.loads(run.stdout)['hookSpecificOutput']['permissionDecision'] == 'deny'


def test_the_email_gate_checks_email_as_prose_not_as_an_x_post(ledger):
    """12-02: --doc keeps xlint's X reach rules (receipt posts, question posts) off email."""
    root, _, draft, _ = ledger
    seen = root / 'argv.txt'
    script = root / 'xlint-stub.py'
    script.write_text('import sys\nopen({!r}, "w").write(" ".join(sys.argv[1:]))\n'.format(str(seen)))
    event = io.StringIO(json.dumps({'tool_input': {'body': draft.read_text()}}))
    with patch.object(gate, 'VOICE_COMMAND', [sys.executable, str(script)]), patch.object(sys, 'stdin', event), \
            contextlib.redirect_stdout(io.StringIO()):
        gate.main()
    assert seen.read_text() == '--doc'


def test_academic_phd_signature_cli_to_flag_fails_without_phd(tmp_path):
    draft = tmp_path / 'email_no_phd.txt'
    draft.write_text('Hi Prof. Fedele,\n\nQuick question on wave crests.\n\nBest,\nRicardo\n')
    run = subprocess.run(
        [sys.executable, str(GATE), '--to', 'researcher@example.edu', str(draft)],
        text=True, capture_output=True, timeout=10,
    )
    assert run.returncode == 1
    assert 'PHD_SIGNATURE_MISSING' in (run.stderr + run.stdout)


def test_academic_phd_signature_cli_to_flag_passes_with_phd(tmp_path):
    draft = tmp_path / 'email_with_phd.txt'
    draft.write_text('Hi Prof. Fedele,\n\nQuick question on wave crests.\n\nBest,\nRicardo Pinho, PhD\n')
    run = subprocess.run(
        [sys.executable, str(GATE), '--to', 'researcher@example.edu', str(draft)],
        text=True, capture_output=True, timeout=10,
    )
    assert run.returncode == 0
    assert 'PASS' in run.stdout


def test_academic_phd_signature_auto_inspects_to_header(tmp_path):
    bad = tmp_path / 'header_no_phd.txt'
    bad.write_text('To: Francesco Fedele <researcher@example.edu>\nSubject: Wave crests\n\nBest,\nRicardo\n')
    r_bad = subprocess.run([sys.executable, str(GATE), str(bad)], text=True, capture_output=True, timeout=10)
    assert r_bad.returncode == 1
    assert 'PHD_SIGNATURE_MISSING' in (r_bad.stderr + r_bad.stdout)

    good = tmp_path / 'header_with_phd.txt'
    good.write_text('To: Francesco Fedele <researcher@example.edu>\nSubject: Wave crests\n\nBest,\nRicardo Pinho, PhD\n')
    r_good = subprocess.run([sys.executable, str(GATE), str(good)], text=True, capture_output=True, timeout=10)
    assert r_good.returncode == 0


def test_academic_phd_signature_flag_and_non_academic_domains(tmp_path):
    draft = tmp_path / 'casual.txt'
    draft.write_text('Hey!\n\nBest,\nRicardo\n')
    r_casual = subprocess.run(
        [sys.executable, str(GATE), '--to', 'friend@gmail.com', str(draft)],
        text=True, capture_output=True, timeout=10,
    )
    assert r_casual.returncode == 0
    r_smith = subprocess.run(
        [sys.executable, str(GATE), '--to', 'alice@smith.com', str(draft)],
        text=True, capture_output=True, timeout=10,
    )
    assert r_smith.returncode == 0
    r_forced = subprocess.run(
        [sys.executable, str(GATE), '--academic', str(draft)],
        text=True, capture_output=True, timeout=10,
    )
    assert r_forced.returncode == 1
    assert 'PHD_SIGNATURE_MISSING' in (r_forced.stderr + r_forced.stdout)


@pytest.mark.parametrize('addr', [
    'a@mit.edu', 'a@ox.ac.uk', 'a@noaa.gov', 'a@ucsd.edu', 'a@gatech.edu',
    'a@harvard.edu', 'a@stanford.edu', 'a@uvic.ca', 'a@oxford.ac.uk',
    'a@cam.ac.uk', 'a@ethz.ch', 'a@cnrs.fr', 'a@mpg.de', 'a@cern.ch',
    'a@nasa.gov', 'a@usgs.gov', 'a@cwi.nl', 'a@simulation.science',
])
def test_academic_domain_detector_covers_all_institutions(addr):
    assert gate.is_academic_recipient(addr)


def test_hook_mode_denies_academic_email_missing_phd_signature(ledger):
    root, _, _, _ = ledger
    result = pipe(root, 'Which landmark would you measure?\n\nBest,\nRicardo\n', 'warn', to='researcher@example.edu')
    assert result['hookSpecificOutput']['permissionDecision'] == 'deny'
    assert 'PHD_SIGNATURE_MISSING' in result['hookSpecificOutput']['permissionDecisionReason']
