"""rstack/hooks/science-publish-gate.py: markdown in a heredoc is text, not a command to refuse."""
import json
import os
from pathlib import Path
import subprocess
import sys

HOOK = Path(__file__).resolve().parents[1] / 'rstack/hooks/science-publish-gate.py'
HARNESS = Path(__file__).resolve().parents[1] / 'harness'


def decide(command, tmp_path):
    event = {'tool_name': 'Bash', 'tool_input': {'command': command}, 'cwd': str(tmp_path)}
    env = dict(os.environ, SCIENCE_GATE_HARNESS=str(HARNESS), HOME=str(tmp_path))
    run = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True, text=True,
                         env=env, timeout=60)
    out = run.stdout.strip()
    return json.loads(out)['hookSpecificOutput']['permissionDecision'] if out else 'allow'


def test_a_markdown_review_written_by_heredoc_is_not_refused(tmp_path):
    # 12-02 (math): a review mentioning gh pr create, with `the referee's bound` and $...$ math, crashed the hook.
    command = ('cat > review.md <<EOF\n# Review\nThe proof uses `the referee\'s bound` and $k = \\\\lceil r/p \\\\rceil$.\n'
               'Before gh pr create, check it.\nEOF\n')
    assert decide(command, tmp_path) == 'allow'


def test_an_unparseable_substitution_that_names_a_publication_still_refuses(tmp_path):
    command = 'echo `gh pr create --body "it\'s done`\n'
    assert decide(command, tmp_path) == 'deny'


def test_a_heredoc_span_naming_a_publication_is_still_checked(tmp_path):
    command = 'cat > notes.md <<EOF\nrun `gh pr create --body "it\'s done` later\nEOF\n'
    assert decide(command, tmp_path) == 'deny'
