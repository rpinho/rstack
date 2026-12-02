#!/usr/bin/env python3
"""PreToolUse science publication gate. No network or shell command execution.

Use gh --body-file FILE; for gh ready/default body supply
SCIENCE_PUBLISH_FILE=FILE. Browser click inputs must include
science_publish: {file: FILE, target: VENUE_ID}, or file=FILE target=VENUE_ID
in action_summary. A batch validates every publication click.
"""
import io
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _hookfail  # noqa: E402


def substitutions(text, heredoc=False):
    """Find executable $(...) and backticks without treating single-quoted examples as code."""
    found, quote, i = [], None, 0
    while i < len(text):
        c = text[i]
        if c == '\\':
            i += 2
            continue
        if not heredoc and c == "'" and quote != '"':
            quote = None if quote == "'" else "'"
            i += 1
            continue
        if quote == "'":
            i += 1
            continue
        if not heredoc and c == '"':
            quote = None if quote == '"' else '"'
        if text.startswith('$(', i):
            start, j, depth, inner = i + 2, i + 2, 1, None
            while j < len(text) and depth:
                ch = text[j]
                if ch == '\\':
                    j += 2
                    continue
                if ch in ('"', "'"):
                    if inner is None:
                        inner = ch
                    elif inner == ch:
                        inner = None
                elif inner is None:
                    depth += (ch == '(') - (ch == ')')
                j += 1
            if depth == 0:
                found.append(text[start:j - 1])
                i = j
                continue
        elif c == '`':
            j = i + 1
            while j < len(text) and text[j] != '`':
                j += 2 if text[j] == '\\' else 1
            if j < len(text):
                found.append(text[i + 1:j])
                i = j + 1
                continue
        i += 1
    return found


def runnable(text):
    """Whether a substitution found in a heredoc body is worth checking as a command.

    12-02 (math): markdown in an unquoted heredoc (`the referee's bound`, $...$ math) reads as a backtick
    substitution that no shell can parse, so it can run nothing; the hook crashed on it and refused the write. Text
    that names a publication is still checked (and still refuses if it cannot be read): that is the hard line."""
    try:
        shlex.split(text)
        return True
    except ValueError:
        return any(t.lower() in text.lower() for t in PUBLISH_TEXT)


def without_heredocs(command):
    """Ignore literal heredoc bodies, retaining commands on their opening/closing lines."""
    pending, output = [], []
    for line in command.splitlines(keepends=True):
        if pending:
            delimiter, tabs, expand = pending[0]
            candidate = line.rstrip('\r\n')
            if (candidate.lstrip('\t') if tabs else candidate) == delimiter:
                pending.pop(0)
            elif expand:
                output.extend('\n' + s + '\n' for s in substitutions(line, heredoc=True) if runnable(s))
            continue
        output.append(line)
        # Preserve quotes so echo '<<' cannot masquerade as a heredoc operator.
        lex = shlex.shlex(line, posix=False, punctuation_chars='<>')
        lex.whitespace_split = True
        try:
            words = list(lex)
        except ValueError:
            continue
        for n, word in enumerate(words[:-1]):
            if word == '<<':
                delimiter = words[n + 1]
                tabs = delimiter.startswith('-')
                delimiter = delimiter[1:] if tabs else delimiter
                parts = shlex.split(delimiter)
                pending.append((parts[0] if parts else delimiter, tabs, not any(c in delimiter for c in "'\"\\")))
    return ''.join(output)


def segments(command):
    command = without_heredocs(command)
    nested = substitutions(command)
    for body in nested:
        try:
            yield from list(segments(body))
        except ValueError:
            # 12-02 (math): markdown in an unquoted heredoc (`the referee's bound`) reads as a backtick substitution
            # whose text no shell can parse, so it can run nothing; the hook used to crash and refuse the write.
            # A body naming a publication still refuses: that is the hard line this gate holds.
            if any(t.lower() in body.lower() for t in PUBLISH_TEXT):
                raise
    lex = shlex.shlex(command, posix=True, punctuation_chars=';&|()\n')
    lex.whitespace = ' \t\r'
    lex.whitespace_split = True
    chunk = []
    for token in lex:
        if token and all(c in ';&|()\n' for c in token):
            if chunk:
                yield chunk
            chunk = []
        else:
            chunk.append(token)
    if chunk:
        yield chunk


def option(words, *names):
    value = None
    for n, word in enumerate(words):
        for name in names:
            if word == name and n + 1 < len(words):
                value = words[n + 1]
            if word.startswith(name + '='):
                value = word[len(name) + 1:]
            elif name.startswith('-') and not name.startswith('--') and word.startswith(name) and len(word) > len(name):
                value = word[len(name):]
    return value


def resolve_file(file, cwd):
    if not file or file == '-' or '$' in file or '`' in file:
        return None
    path = Path(file).expanduser()
    return str((Path(cwd) / path).resolve())


def pr_argument(words):
    """Find gh's positional PR even when value-taking options precede it."""
    values = {'-R', '--repo', '-F', '--body-file', '-b', '--body', '-t', '--title',
              '-B', '--base', '-m', '--milestone', '--add-assignee', '--add-label',
              '--add-project', '--add-reviewer', '--remove-assignee', '--remove-label',
              '--remove-project', '--remove-reviewer'}
    i = 0
    while i < len(words):
        word = words[i]
        if word == '--':
            return words[i + 1] if i + 1 < len(words) else None
        if word in values:
            i += 2
            continue
        if word.startswith('-'):
            i += 1
            continue
        return word
    return None


def local_repo(cwd):
    try:
        result = subprocess.run(['git', '-C', str(cwd), 'config', '--get', 'remote.origin.url'],
                                capture_output=True, text=True, timeout=3)
        match = re.search(r'(teorth/[\w.-]+?)(?:\.git)?\s*$', result.stdout, re.I)
        return match[1].lower() if match else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def bash_attempts(inp, cwd, depth=0, shell_env=None):
    if depth > 8:
        raise ValueError('shell nesting is too deep to validate')
    shell_env = dict(shell_env or {})
    for words in segments(inp.get('command', '')):
        if words and words[0] == 'unset':
            for key in words[1:]:
                shell_env[key] = None
            continue
        if words and words[0] == 'export':
            for word in words[1:]:
                if re.match(r'^\w+=', word):
                    key, value = word.split('=', 1)
                    shell_env[key] = value
            continue
        env = dict(shell_env)
        while words:
            if re.match(r'^\w+=', words[0]):
                token = words.pop(0)
                k, v = token.split('=', 1)
                env[k] = v
                continue
            if Path(words[0]).name not in ('env', 'command', 'exec', 'sudo'):
                break
            wrapper = Path(words[0]).name
            words.pop(0)
            while words and words[0].startswith('-'):
                flag = words.pop(0)
                if flag == '--':
                    break
                if wrapper == 'env' and flag in ('-i', '--ignore-environment'):
                    env.update(GH_REPO=None, SCIENCE_PUBLISH_FILE=None)
                elif wrapper == 'env' and flag.startswith('--unset='):
                    env[flag.split('=', 1)[1]] = None
                if flag in ('-u', '--unset', '-g', '--group', '--user', '-a') and words:
                    value = words.pop(0)
                    if wrapper == 'env' and flag in ('-u', '--unset'):
                        env[value] = None
                elif flag in ('-C', '--chdir') and words:
                    cwd = str((Path(cwd) / Path(words.pop(0)).expanduser()).resolve())
        if not words:
            shell_env.update(env)
            continue
        if Path(words[0]).name in ('bash', 'zsh', 'sh', 'dash', 'ksh'):
            for n, word in enumerate(words[1:], 1):
                if word.startswith('-') and not word.startswith('--') and 'c' in word and n + 1 < len(words):
                    yield from bash_attempts({'command': words[n + 1]}, cwd, depth + 1, env)
                    break
            continue
        if words[0] == 'cd' and len(words) == 2:
            cwd = str((Path(cwd) / Path(words[1]).expanduser()).resolve())
            continue
        if Path(words[0]).name != 'gh':
            continue
        # gh supports global --repo before or after pr.
        pos = next((n for n in range(1, len(words) - 1)
                    if words[n] == 'pr' and words[n + 1] in ('create', 'edit', 'ready')), None)
        if pos is None:
            continue
        verb = words[pos + 1]
        tail = words[pos + 2:]
        pr = pr_argument(tail) if verb in ('edit', 'ready') else None
        url_pr = re.fullmatch(r'https://github.com/(teorth/[^/]+)/pull/(\d+)', pr or '', re.I)
        inherited_repo = env.get('GH_REPO') if 'GH_REPO' in env else os.environ.get('GH_REPO')
        repo = ((url_pr[1] if url_pr else None) or option(words, '-R', '--repo') or inherited_repo or local_repo(cwd))
        if repo:
            repo = re.sub(r'^(?:https://)?github\.com/', '', repo, flags=re.I).removesuffix('.git').rstrip('/').lower()
        if not repo or not (repo.startswith('teorth/') or repo == 'optimizationproblems'):
            # A named optimizationproblems worktree still gates unresolved repo calls.
            if not repo and 'optimizationproblems' in str(cwd):
                repo = 'teorth/optimizationproblems'
            else:
                continue
        if repo == 'optimizationproblems':
            repo = 'teorth/optimizationproblems'
        if url_pr:
            pr = url_pr[2]
        target = repo + ('#' + pr if pr and pr.isdecimal() else '')
        if verb in ('edit', 'ready') and not (pr and pr.isdecimal()):
            # Without the PR number the self-reference check cannot be bound to
            # the actual edit. Require explicit numeric PR/URL, without network.
            target += '#<PR_NUMBER_REQUIRED>'
        inherited_file = env.get('SCIENCE_PUBLISH_FILE') if 'SCIENCE_PUBLISH_FILE' in env else os.environ.get('SCIENCE_PUBLISH_FILE')
        file = option(words, '-F', '--body-file') or inherited_file
        # Inline body is a distinct byte source and cannot borrow a body-file receipt.
        if option(words, '-b', '--body') is not None:
            file = None
        yield ('teorth-pr', target, resolve_file(file, cwd))


def browser_attempts(name, inp, cwd):
    items = [inp] if name.endswith('__computer') else [a.get('input', {}) for a in inp.get('actions', [])
                                                     if a.get('name', '').endswith('computer')]
    for item in items:
        summary = item.get('action_summary', '')
        if item.get('action') != 'left_click' or not re.search(r'\b(submit|post|publish|upload)', summary, re.I):
            continue
        for action in ('arxiv', 'exofop', 'zenodo', 'hexagon', 'aas'):
            pattern = r'\b(?:aas|rnaas)\b' if action == 'aas' else r'\b' + action + r'\b'
            if not re.search(pattern, summary, re.I):
                continue
            metadata = item.get('science_publish', {})
            if not isinstance(metadata, dict):
                metadata = {}
            # Also works with browser tools whose schema only admits action_summary.
            fields = dict(re.findall(r'\b(file|target)=("[^"]*"|\S+)', summary))
            file = metadata.get('file') or fields.get('file', '').strip('"')
            target = metadata.get('target') or fields.get('target', '').strip('"') or '<VENUE_ID>'
            yield action, target, resolve_file(file, cwd)


def deny(action, target, file, reason='No matching fresh receipt for these bytes'):
    command = '~/.local/bin/science-publish-gate ' + shlex.quote(file or 'FILE')
    command += ' --action ' + action + ' --target ' + shlex.quote(target)
    detail = '' if file else ' Bind the artifact with gh --body-file FILE (ready: SCIENCE_PUBLISH_FILE=FILE), or browser science_publish {file, target} / action_summary file=FILE target=ID.'
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
          'permissionDecisionReason': reason + '. Run: ' + command +
          ' (each required review needs accept/pass/holds and its own matching sha256).' + detail}}))


HARNESS = os.environ.get('SCIENCE_GATE_HARNESS') or str(Path(__file__).resolve().parents[2] / '.local/share/research-harness')
# Substring triage on the raw payload (11-11, general's hookfail brief): if the gate itself breaks, only
# calls that look like a publication are held; every other shell command and click goes through, loudly.
# Before this the gate denied on ANY internal error, and it is wired to Bash and every Chrome click, so
# one broken harness import would have refused every command and click on both Macs.
PUBLISH_TEXT = ('gh pr', 'gh release', 'gh api', '--body-file', 'SCIENCE_PUBLISH_FILE', 'science_publish',
                'xurl', 'arxiv', 'exofop', 'zenodo', 'hexagon', 'rnaas', 'aas.org', 'x.com', 'twitter.com')
GUARDS = 'science publications (gh PR/release, X, venue clicks)'


def triage(raw, event):
    low = raw.lower()
    return any(t.lower() in low for t in PUBLISH_TEXT)


def body(event):
    name, inp = event.get('tool_name', ''), event.get('tool_input', {})
    if not isinstance(inp, dict):
        raise ValueError('tool_input is not an object')
    cwd = event.get('cwd') or str(Path.cwd())
    # X has its own warn/enforce rollout; existing publication gates retain their policy.
    sys.path.insert(0, HARNESS)
    x_gate = _hookfail.lookup('research-harness x_gate', __import__, 'x_gate')
    x_decision = x_gate.hook_decision(event, segments)
    if x_decision:
        if x_decision.get('hookSpecificOutput', {}).get('permissionDecision') == 'deny':
            print(json.dumps(x_decision))
            return 0
    if name == 'Bash':
        attempts = list(bash_attempts(inp, cwd))
    elif name.endswith('__computer') or name.endswith('__browser_batch'):
        attempts = list(browser_attempts(name, inp, cwd))
    else:
        attempts = []
    if not attempts:
        if x_decision:
            print(json.dumps(x_decision))
        return 0
    gate = _hookfail.lookup('the science-publish-gate receipts tool', runpy.run_path,
                            str(Path.home() / '.local/bin/science-publish-gate'))
    receipts = _hookfail.lookup('the science-publish receipts', gate['read_receipts'], gate['stamp_path']())
    for action, target, file in attempts:
        if target.endswith('#<PR_NUMBER_REQUIRED>'):
            deny(action, target, file, 'Specify a numeric PR or full PR URL for gh pr edit/ready so publish-lint can check self-reference')
            break
        if file:
            verifier = _hookfail.lookup('research-harness verification', runpy.run_path,
                                        str(Path(HARNESS) / 'verification.py'))
            failures = verifier['publication_errors'](file)
            if failures:
                deny(action, target, file, '; '.join(failures))
                break
        if not gate['matching_receipt'](receipts, action, target, file):
            deny(action, target, file)
            break
        if action == 'teorth-pr':
            publish_lint = _hookfail.lookup('research-harness publish_lint', __import__, 'publish_lint')
            # 11-16: reached only after matching_receipt() above, so a packet-less corollary/record PR may
            # pass on its declaration (publish_lint.no_packet_errors); a PR with a publish-lint receipt is checked in full.
            failures = publish_lint.publication_errors(file, target, science_receipt_matched=True)
            if failures:
                deny(action, target, file, '; '.join(failures))
                break
    else:
        if x_decision:
            print(json.dumps(x_decision))
    return 0


def main():
    raw = sys.stdin.read()
    # A broken gate holds a Bash publication (deny) but puts a click to the owner (ask), so a gate
    # that cannot run never freezes the browser.
    on_error = 'ask' if '"mcp__claude-in-chrome__' in raw and '"Bash"' not in raw else 'deny'
    sys.stdin = io.StringIO(raw)
    return _hookfail.run('science-publish-gate.py', body, triage, guards=GUARDS, on_error=on_error)


if __name__ == '__main__':
    sys.exit(main())
