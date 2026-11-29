"""Statement fidelity: a math result is published only against its verbatim source, checked by another family.

Why (2026-11-28): Lean proves what was written, not what was asked. Lean Golf and "Solved One" were wrong
statements (a weaker hypothesis, a changed quantifier, a narrower n-range, a special case), and no checker,
Lean's included, can see that. So each math result dir holds two files:

  SOURCE.md        the primary-source statement copied word for word, with its URL, version (arXiv vN, page
                   revision or commit, plus the retrieval date YYYY-MM-DD) and locator (theorem number, page,
                   line). Fields are lines `Source URL:`, `Version:`, `Locator:`; the statement is a fenced
                   block or `>` quote. Pinned by sha256, the way spec.py pins a challenge capture.
  EQUIVALENCE.json written by tools/equivalence.py: a referee of another family than the producer read SOURCE.md
                   and the result's own statement and said PASS or FAIL, with both hashes.

log-result (`--new yes`) refuses a result in a math lane (name starts with "math", or SWEEP.toml says
`source_statement = true`) without a current PASS, and the science-publish gate reaches the same check through
verification.publication_errors. The fast lane's `checker = ...` does not excuse it: a checker cannot check fidelity.
Registered in rstack/gates.json as a hard line (what goes out under his name). A missing file or a readable FAIL
refuses; a file that cannot be read or parsed fails OPEN with a loud warning, as RULE #1 asks.
"""
import hashlib
import json
from pathlib import Path
import re

import harness_blocks

try:
    from bug_verdicts import maker
except ImportError:                      # installed layouts without the bug-hunt module
    def maker(*names):
        return re.sub(r'[^a-z0-9]+', '', str(names[0] if names else '').casefold())

GATE = 'statement-fidelity'
SOURCE, EQUIVALENCE = 'SOURCE.md', 'EQUIVALENCE.json'
FIX = ('write SOURCE.md (verbatim statement, Source URL, Version with retrieval date, Locator), then run '
       '`equivalence.py run RESULT_DIR --statement FILE --producer-model MODEL` for a cross-family PASS')


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def required(lane_dir):
    """True for a math lane: its name starts with "math", or its SWEEP.toml says `source_statement = true`."""
    lane_dir = Path(lane_dir).expanduser()
    if lane_dir.name.startswith('math'):
        return True
    try:
        return bool(re.search(r'^\s*source_statement\s*=\s*true\b', (lane_dir / 'SWEEP.toml').read_text(), re.M))
    except OSError:
        return False


def source_errors(text):
    """What is missing from a SOURCE.md. The text cannot be checked against the web here; the referee reads it."""
    out = []
    if not re.search(r'^\s*[-*]?\s*\**Source URL\**\s*:\s*(?:https?://|doi:|10\.\d{4,9}/|arxiv:)', text, re.I | re.M):
        out.append('SOURCE.md has no `Source URL:` line with a link')
    if not re.search(r'^\s*[-*]?\s*\**Version\**\s*:.*\d{4}-\d{2}-\d{2}', text, re.I | re.M):
        out.append('SOURCE.md has no `Version:` line with a retrieval date YYYY-MM-DD')
    if not re.search(r'^\s*[-*]?\s*\**Locator\**\s*:\s*\S', text, re.I | re.M):
        out.append('SOURCE.md has no `Locator:` line (theorem number, page or line)')
    if not (re.search(r'^```[^\n]*\n\s*\S[\s\S]*?^```', text, re.M) or re.search(r'^>\s*\S', text, re.M)):
        out.append('SOURCE.md has no verbatim statement (a fenced block or `>` quote)')
    return out


def check(result_dir):
    """(errors, unreadable): errors refuse; unreadable are files that could not be read or parsed (fail open)."""
    d = Path(result_dir).expanduser()
    src, eq = d / SOURCE, d / EQUIVALENCE
    if not src.is_file():
        return ['{} has no {}: the primary-source statement, verbatim'.format(d, SOURCE)], []
    try:
        errors = source_errors(src.read_text())
    except (OSError, ValueError) as exc:
        return [], ['{} unreadable: {}'.format(src, exc)]
    if not eq.is_file():
        return errors + ['{} has no {}: a cross-family referee has not compared it to SOURCE.md'.format(d, EQUIVALENCE)], []
    try:
        row = json.loads(eq.read_text())
        if not isinstance(row, dict):
            raise ValueError('not a JSON object')
    except (OSError, ValueError) as exc:
        return errors, ['{} unreadable: {}'.format(eq, exc)]
    if row.get('verdict') != 'PASS':
        why = row.get('reasons')
        why = '; '.join(map(str, why)) if isinstance(why, list) else str(why or 'no reasons recorded')
        errors.append('{} verdict is {!r}, not PASS: {}'.format(EQUIVALENCE, row.get('verdict'), why[:600]))
    if row.get('source_sha256') != sha256(src):
        errors.append('{} was written for a different SOURCE.md (hash differs): run the referee again'.format(EQUIVALENCE))
    statement = d / str(row.get('statement_file') or '')
    try:
        if not row.get('statement_file') or not statement.is_file():
            errors.append('{} names no readable statement_file: the result statement the referee read'.format(EQUIVALENCE))
        elif row.get('statement_sha256') != sha256(statement):
            errors.append('the result statement {} changed after the referee PASS: run the referee again'.format(statement.name))
    except OSError as exc:
        return errors, ['{} unreadable: {}'.format(statement, exc)]
    producer, referee = maker(row.get('producer_model')), maker(row.get('referee_model'))
    if not row.get('producer_model') or not row.get('referee_model'):
        errors.append('{} does not name both the producer and the referee model'.format(EQUIVALENCE))
    elif producer == referee:
        errors.append('the referee ({}) is the same family as the producer ({}): another family has to check it'.format(
            row.get('referee_model'), row.get('producer_model')))
    return errors, []


def scope(result_dir):
    """What the referee PASS covers: 'equivalent' (B is A or stronger), or 'instance' / 'range' / 'bound' of A."""
    try:
        row = json.loads((Path(result_dir).expanduser() / EQUIVALENCE).read_text())
        return str(row.get('scope') or 'equivalent') if isinstance(row, dict) else 'equivalent'
    except (OSError, ValueError):
        return 'equivalent'


def refusals(result_dir, lane=''):
    """The reasons to refuse (registered gate: a hard line, so [] only when the work may go on). Never raises."""
    try:
        errors, unreadable = check(result_dir)
        for text in unreadable:
            harness_blocks.warn(GATE, text + '; not checked, the work goes on', fix=FIX, lane=lane)
        if errors and harness_blocks.gate(GATE, '; '.join(errors), fix=FIX, lane=lane):
            return errors
    except Exception as exc:                          # a gate that crashes must not stop the work
        harness_blocks.warn(GATE, 'statement-fidelity crashed: {!r}; not checked'.format(exc), lane=lane)
    return []


def publication_errors(file):
    """For the science-publish gate: check the result dir that holds FILE (SOURCE.md or EQUIVALENCE.json within
    four parents, stopping at a git root), or demand one when FILE lives under a lanes/math* directory."""
    path = Path(file).expanduser().resolve()
    for d in list(path.parents)[:4]:
        if (d / SOURCE).exists() or (d / EQUIVALENCE).exists():
            return ['statement-fidelity: ' + e for e in refusals(d, d.name)]
        if (d / '.git').exists():
            break
    parts = path.parts
    if any(a == 'lanes' and b.startswith('math') for a, b in zip(parts, parts[1:])):
        return ['statement-fidelity: ' + e for e in refusals(path.parent, 'math')]
    return []
