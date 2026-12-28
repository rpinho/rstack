#!/usr/bin/env python3
"""PreToolUse hook for email tools: configurable voice check, paper-cut check and exact-byte outreach approval.

Paper-cut (voice_cuts.py, 11-08): when voice banks are configured (RH_VOICE_BANKS), a body must either
match an approved outreach draft, whose lint ran the paper-cut check, or have passed `rh voice-cuts`
as exactly this text in the last 24 hours. Like the voice check, this denies in both gate modes, and
it refuses rather than allows when the check cannot run.
"""
import argparse
import html
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import shlex
import sys

VOICE_COMMAND = shlex.split(os.environ.get('RH_VOICE_COMMAND', 'voice-check'))
BODY_KEYS = ('body', 'text', 'plainText', 'plain_text', 'message', 'content', 'htmlBody', 'html_body', 'html')
RECIPIENT_KEYS = ('to', 'To', 'recipient', 'recipients', 'cc', 'Cc', 'bcc', 'Bcc')
PHD_SIGNATURE = 'Ricardo Pinho, PhD'
ACADEMIC_DOMAIN_LABELS = frozenset((
    'noaa', 'ucsd', 'gatech', 'harvard', 'mit', 'stanford', 'uvic',
    'oxford', 'ethz', 'cnrs', 'mpg', 'cern', 'nasa', 'usgs',
))
ACADEMIC_DOMAIN_PATTERNS = ('cam.ac', 'cwi.nl', 'simulation.science')
KNOWN_HEADER_RE = re.compile(
    r'^(to|from|cc|bcc|subject|date|reply-to|message-id|in-reply-to|references):\s*(.*)$',
    re.IGNORECASE,
)
EMAIL_DOMAIN_RE = re.compile(r'@([a-z0-9.-]+)')
HARNESS = Path(os.environ.get('RH_OUTREACH_ROOT', str(Path(__file__).resolve().parents[1] / '.runtime')))
CODE = Path(os.environ.get('RH_HARNESS_CODE', str(Path(__file__).resolve().parents[1] / 'harness')))


def cuts_refusal(tool_input, text):
    """None when the paper-cut rule is met or off; otherwise the reason to deny."""
    try:
        sys.path.insert(0, str(CODE))
        import voice_cuts   # imports settings, which reads the host env file
    except Exception:
        return 'voice-cuts unavailable' if os.environ.get('RH_VOICE_BANKS') else None
    if not os.environ.get('RH_VOICE_BANKS'):
        return None
    if approved_body(tool_input):
        return None
    try:
        if voice_cuts.passed(text):
            return None
    except Exception:
        return 'voice-cuts unavailable'
    return ('no voice-cuts PASS for this text: cut it from the author\'s own messages, list the bank lines '
            'in DRAFT.cuts, run `rh voice-cuts DRAFT`, then send exactly that text')


def approved_body(tool_input, root=None):
    """Match exact submitted UTF-8 bytes; voice's history/HTML cleanup is not approval."""
    values = [tool_input[k] for k in BODY_KEYS if isinstance(tool_input.get(k), str) and tool_input[k].strip()]
    if len(values) != 1:
        return False
    digest = hashlib.sha256(values[0].encode('utf-8')).hexdigest()
    for ledger in (root or HARNESS).glob('lanes/*/OUTREACH.jsonl'):
        try:
            latest = {}
            for line in ledger.read_text().splitlines():
                if line.strip():
                    row = json.loads(line)
                    latest[row['id']] = row
            for row in latest.values():
                approval = row.get('approval') or {}
                if row.get('status') == 'approved' and approval.get('sha256') == digest and approval.get('quote'):
                    if hashlib.sha256(Path(row['draft_path']).read_bytes()).hexdigest() == digest:
                        return True
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return False


def decision(reason, deny=True):
    if deny:
        print(json.dumps({'hookSpecificOutput': {
            'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': reason}}))
    else:
        print(json.dumps({'systemMessage': 'WARNING: ' + reason}))


def strip_quoted_history(text):
    if '<' in text and '>' in text:
        text = html.unescape(re.sub(r'<[^>]+>', ' ', text))
    # Quoted history ("On ... wrote:" and "> " lines) is someone else's text, not ours.
    text = re.split(r'\n\s*On .{0,200}wrote:\s*\n', text, maxsplit=1)[0]
    return '\n'.join(l for l in text.splitlines() if not l.lstrip().startswith('>')).strip()


def body_of(tool_input):
    parts = []
    for key in BODY_KEYS:
        value = tool_input.get(key)
        if isinstance(value, str) and value.strip():
            parts.append(value)
    return strip_quoted_history('\n'.join(parts))


def split_email_headers(raw_text):
    """Extract leading RFC-style To:/Cc: headers and return (recipients, body)."""
    lines = raw_text.splitlines()
    recipients = []
    idx = 0
    last_header = None
    while idx < len(lines):
        line = lines[idx]
        match = KNOWN_HEADER_RE.match(line)
        if match:
            name, value = match.group(1).lower(), match.group(2).strip()
            last_header = name
            if name in ('to', 'cc') and value:
                recipients.append(value)
            idx += 1
        elif last_header and line[:1] in (' ', '\t'):
            if last_header in ('to', 'cc') and line.strip():
                recipients.append(line.strip())
            idx += 1
        else:
            break
    if idx > 0:
        while idx < len(lines) and not lines[idx].strip():
            idx += 1
        return recipients, '\n'.join(lines[idx:])
    return recipients, raw_text


def _flatten_recipients(value):
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, (list, tuple, set)):
        out = []
        for item in value:
            out.extend(_flatten_recipients(item))
        return out
    if isinstance(value, dict):
        out = []
        for k in ('email', 'address', 'value'):
            if isinstance(value.get(k), str) and value[k].strip():
                out.append(value[k])
        return out
    return []


def recipients_of(tool_input):
    found = []
    for key in RECIPIENT_KEYS:
        if key in tool_input:
            found.extend(_flatten_recipients(tool_input[key]))
    return found


def is_academic_recipient(recipient_text):
    """Return True if recipient_text targets an academic, university, or research institution."""
    if not recipient_text:
        return False
    lowered = recipient_text.lower()
    domains = EMAIL_DOMAIN_RE.findall(lowered)
    if not domains:
        domains = [tok.strip('<>()[]"\',;:. ') for tok in re.split(r'[\s,;]+', lowered) if tok.strip()]
    for domain in domains:
        domain = domain.strip().rstrip('.')
        if not domain:
            continue
        if (domain.endswith('.edu') or '.edu.' in domain
                or '.ac.' in domain
                or domain.endswith('.gov') or '.gov.' in domain):
            return True
        if any(label in ACADEMIC_DOMAIN_LABELS for label in domain.split('.')):
            return True
        padded = '.' + domain + '.'
        if any(('.' + pat + '.') in padded for pat in ACADEMIC_DOMAIN_PATTERNS):
            return True
    return False


def check_phd_signature(body_text, recipients=(), academic=False, reply_casual=False):
    """Return an error message if a cold academic recipient lacks the exact PhD signature, else None."""
    if reply_casual:
        return None
    if not academic and not any(is_academic_recipient(r) for r in recipients):
        return None
    if PHD_SIGNATURE in strip_quoted_history(body_text):
        return None
    return f'PHD_SIGNATURE_MISSING: cold academic/institution email must contain exact signature "{PHD_SIGNATURE}"'


def run_cli(argv):
    parser = argparse.ArgumentParser(
        description='Check email drafts for academic PhD signature requirements.'
    )
    parser.add_argument('file', nargs='?', help='Path to email draft file (reads stdin if omitted or -).')
    parser.add_argument('--file', dest='file_opt', help='Path to email draft file.')
    parser.add_argument('--to', action='append', default=[], help='Recipient email address or To: header.')
    parser.add_argument('--academic', action='store_true', help='Require the exact academic PhD signature.')
    parser.add_argument('--reply-casual', action='store_true', help='Warm reply reciprocating a casual correspondent sign-off (e.g. "cheers, Francesco").')
    args = parser.parse_args(argv)
    path = args.file_opt or args.file
    if path and path != '-':
        raw_text = Path(path).read_text(encoding='utf-8')
    else:
        raw_text = sys.stdin.read()
    header_recipients, body_text = split_email_headers(raw_text)
    all_recipients = list(args.to) + header_recipients
    err = check_phd_signature(body_text, all_recipients, academic=args.academic, reply_casual=args.reply_casual)
    if err:
        print(f'FAIL: {err}', file=sys.stderr)
        return 1
    print('PASS: email-voice-gate')
    return 0


def main(argv=None):
    if argv:
        return run_cli(argv)
    # Every tool this hook is wired to sends mail, so input it cannot read is still a send: refuse it.
    # (A crash or exit 0 here would let the send through, which is what an audit of malformed events found.)
    try:
        event = json.load(sys.stdin)
    except ValueError:
        decision('Email voice gate: the hook could not read this tool call (unparseable input); refusing the send.')
        return 0
    if not isinstance(event, dict) or not isinstance(event.get('tool_input') or {}, dict):
        decision('Email voice gate: the tool call is not the shape this hook reads; refusing the send.')
        return 0
    tool_input = event.get('tool_input') or {}
    text = body_of(tool_input)
    header_recipients, body_only = split_email_headers(text)
    phd_err = check_phd_signature(body_only, recipients_of(tool_input) + header_recipients)
    if phd_err:
        decision('Email voice gate: ' + phd_err + '.')
        return 0
    try:
        # 12-02: --doc, an email is not an X post; xlint's X reach rules (receipt posts, question posts) stay off.
        run = subprocess.run(VOICE_COMMAND + ['--doc'], input=text, capture_output=True, text=True, timeout=30)
        fails = [l[5:].strip() for l in run.stdout.splitlines() if l.startswith('FAIL:')]
        if run.returncode and not fails:
            fails = ['voice checker unavailable']
    except (OSError, subprocess.TimeoutExpired):
        fails = ['voice checker unavailable']
    if fails:
        decision('Email voice gate (xlint): ' + '; '.join(fails)
                 + '. Rewrite and run the configured voice checker and retry.')
        return 0
    refusal = cuts_refusal(tool_input, text)
    if refusal:
        decision('Email voice gate (paper-cut): ' + refusal + '.')
        return 0
    if not approved_body(tool_input):
        decision('Outreach body has no current exact-byte approval. Run: '
                 'rh outreach draft LANE --to NAME --channel email --purpose "what to learn" --file PATH; '
                 'rh outreach lint LANE ID; Operator reads it; '
                 'rh outreach approve LANE ID --quote "his own words". '
                 'After sending, run rh outreach sent LANE ID --message-id M --via api|browser.',
                 deny=os.environ.get('RH_OUTREACH_GATE', 'warn') != 'warn')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as exc:   # a guard refuses, never crashes: a crash would let the send through
        if len(sys.argv) > 1:
            print('FAIL: email-voice-gate error ({}): {}'.format(type(exc).__name__, exc), file=sys.stderr)
            sys.exit(1)
        decision('Email voice gate failed ({}); refusing the send.'.format(type(exc).__name__))
        sys.exit(0)
