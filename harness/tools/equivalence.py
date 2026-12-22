#!/usr/bin/env python3
"""equivalence: a referee of another family compares SOURCE.md to the result's own statement.

Reads two statements and nothing else. Writes EQUIVALENCE.json beside SOURCE.md (see statement_fidelity.py).
The referee comes from the existing review pick (worker_models.select('review', made_by=producer)), so it is
never the producer's family, and is called through auto_grade.ask like the return-time grader.

    equivalence.py run RESULT_DIR --statement FILE --producer-model MODEL [--scope equivalent|instance|range|bound]
                       [--lane L] [--roles-file F]
    equivalence.py check RESULT_DIR      # what log-result and the publish gate will say
FILE is a file holding the result's statement: the Lean theorem statement, or the CLAIM.md or REPORT headline.
"""
import argparse
import datetime as dt
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import statement_fidelity as sf

LIMIT = 12000
PROMPT = ('You are checking STATEMENT EQUIVALENCE, nothing else. A proof checker proves what was written, not what '
          'was asked, so compare the two statements below. A: the primary-source statement, verbatim. B: the '
          'statement of our result. Is B the same mathematical statement as A? Look for a weaker hypothesis, a '
          'changed or reordered quantifier, a narrower range of n, a special case, a changed constant, a different '
          'definition, a swapped inequality or an added assumption. Answer on the first line with exactly one word: '
          'PASS (equivalent, or B is at least as strong as A) or FAIL. On FAIL list each specific mismatch as a '
          'line starting "- ". On PASS give one line saying what you compared.\n\n--- A: SOURCE.md ---\n{}\n\n'
          '--- B: RESULT STATEMENT ---\n{}\n')

# 11-29 (math, PR(C4,K9)=26): many results are one case of a stated conjecture or theorem, a finite range of it, or a
# bound on the same quantity. Asked "is B the same as A or stronger", those always FAIL (narrower range). A scoped run
# asks whether B is EXACTLY that part of A, and the scope is recorded, so the claim says "the t=9 case", never more.
SCOPES = {
    'instance': 'B claims ONE INSTANCE of A: A with its free parameters set to specific values (say which).',
    'range': 'B claims A only on a stated FINITE RANGE of its parameters (say which range).',
    'bound': 'B claims a BOUND on the same quantity A is about: same objects and definitions, same direction of '
             'inequality, possibly a different constant (say which bound).',
}
SCOPED_PROMPT = ('You are checking STATEMENT FIDELITY, nothing else. A proof checker proves what was written, not what '
                 'was asked, so compare the two statements below. A: the primary-source statement, verbatim. B: the '
                 'statement of our result. ' + '{scope}' + ' Is B exactly that part of A, with the same definitions, '
                 'objects, quantifiers and constants (other than the parameters it fixes), and no added assumption, '
                 'swapped inequality or changed definition? Answer on the first line with exactly one word: PASS or '
                 'FAIL. On PASS give one line naming the instance, range or bound of A that B is. On FAIL list each '
                 'specific mismatch as a line starting "- ".\n\n--- A: SOURCE.md ---\n{a}\n\n--- B: RESULT STATEMENT '
                 '---\n{b}\n')


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')


def judge(text):
    """(verdict, reasons) from the referee's answer; no PASS or FAIL on the first line is a FAIL."""
    lines = text.strip().splitlines()
    found = re.search(r'\b(PASS|FAIL)\b', lines[0]) if lines else None
    if not found:
        return 'FAIL', ['referee gave no PASS or FAIL on its first line: ' + ' '.join(text.split())[:300]]
    rest = [l.strip('- ').strip() for l in lines[1:] if l.strip()]
    return found.group(1), rest or ([] if found.group(1) == 'PASS' else ['no mismatch listed'])


def write(result_dir, statement, producer_model, referee_model, verdict, reasons, scope='equivalent'):
    d = Path(result_dir).expanduser()
    statement = Path(statement).expanduser().resolve()
    try:
        rel = statement.relative_to(d.resolve()).as_posix()
    except ValueError:
        raise ValueError('the statement file must sit inside {} so the hash can be checked later'.format(d))
    row = dict(verdict=verdict, referee_model=referee_model, referee_family=sf.maker(referee_model),
               producer_model=producer_model, producer_family=sf.maker(producer_model),
               source_sha256=sf.sha256(d / sf.SOURCE), statement_file=rel, statement_sha256=sf.sha256(statement),
               utc=now(), reasons=reasons, scope=scope)
    (d / sf.EQUIVALENCE).write_text(json.dumps(row, indent=1) + '\n')
    return row


def run(result_dir, statement, producer_model, lane='', roles_file=None, scope='equivalent'):
    import auto_grade
    import worker_models as wm
    d = Path(result_dir).expanduser().resolve()   # 11-29 (math): a relative result_dir failed the codex referee
    statement = Path(statement).expanduser().resolve()
    bad = sf.source_errors((d / sf.SOURCE).read_text()) if (d / sf.SOURCE).is_file() else ['no ' + sf.SOURCE]
    if bad:
        raise ValueError('; '.join(bad))
    pick = wm.select('review', 'codex', path=roles_file, made_by=producer_model, job=d.name + '-equivalence',
                     lane=lane, pin='statement equivalence')
    referee = pick.get('route_model') or pick['model']
    if sf.maker(referee) == sf.maker(producer_model):
        raise ValueError('the referee pick {} is the producer\'s family; not running'.format(referee))
    a_text, b_text = (d / sf.SOURCE).read_text(), Path(statement).read_text()
    for name, text in ((sf.SOURCE, a_text), (statement.name, b_text)):
        if len(text) > LIMIT:   # a verdict on a cut statement would not cover the rest of it
            raise ValueError('{} is {} characters; the referee sees at most {}'.format(name, len(text), LIMIT))
    if scope == 'equivalent':
        prompt = PROMPT.format(a_text, b_text)
    elif scope in SCOPES:
        prompt = SCOPED_PROMPT.format(scope=SCOPES[scope], a=a_text, b=b_text)
    else:
        raise ValueError('scope must be equivalent, ' + ', '.join(SCOPES))
    text, rc = auto_grade.ask(pick, prompt, d, d.name + '-equivalence')
    if text is None or rc:
        raise ValueError('referee {} did not answer: {}'.format(referee, rc if text is None else 'exit %s' % rc))
    verdict, reasons = judge(text)
    return write(d, statement, producer_model, referee, verdict, reasons, scope)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('run')
    r.add_argument('result_dir')
    r.add_argument('--statement', required=True)
    r.add_argument('--producer-model', required=True)
    r.add_argument('--lane', default='')
    r.add_argument('--roles-file')
    r.add_argument('--scope', default='equivalent', choices=('equivalent', *SCOPES),
                   help='equivalent (default): B is A or stronger; instance / range / bound: B is exactly that part of A')
    c = sub.add_parser('check')
    c.add_argument('result_dir')
    a = p.parse_args(argv)
    if a.cmd == 'check':
        errors, unreadable = sf.check(a.result_dir)
        for e in errors + unreadable:
            print(e, file=sys.stderr)
        print('FAIL' if errors else 'PASS')
        return 2 if errors else 0
    try:
        row = run(a.result_dir, a.statement, a.producer_model, a.lane, a.roles_file, a.scope)
    except (OSError, ValueError) as exc:
        print('equivalence: ' + str(exc), file=sys.stderr)
        return 2
    print(json.dumps(row, indent=1))
    return 0 if row['verdict'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
