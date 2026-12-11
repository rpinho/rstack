"""Growing a small account on X (docs/outreach.md): the parts the ledger can check.

11-08: the owner asked for Nikita Bier's advice to be part of the outreach rules. A greeting with
nothing in it is not posted. 12-11 (Ricardo via general, "We have so many gates"): no spacing between
originals and no per-round human approval for replies; the standing approval covers both.
These run against isolated ledgers and the real posting gate; no network.
"""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import outreach
from test_outreach import cli
from test_x_reach import draft, history, lint, state  # noqa: F401  (state is a fixture)

REPLY_TO = 'https://x.com/scientist/status/555'


def toml(state, text, lane='a'):
    (state[0] / 'lanes' / lane / 'OUTREACH.toml').write_text(text)


@pytest.mark.parametrize('text', ['gm', 'GM everyone!', 'Good morning, X', 'happy friday',
                                  'Hello world'])
def test_a_greeting_with_nothing_in_it_is_not_posted(state, text):
    ident, _ = draft(state, text=text)
    rc, out, _ = lint(state, ident)
    assert rc == 1 and 'filler post' in out


def test_a_greeting_with_something_real_is_fine(state):
    ident, _ = draft(state, text='Good morning. The C44 bound is now checked in Lean.')
    rc, out, _ = lint(state, ident)
    assert rc == 0, out


def test_a_standing_approval_sends_replies(state):
    ident, _ = draft(state, channel='x_reply', in_reply_to=REPLY_TO, text='Which split did you use?')
    assert lint(state, ident)[0] == 0
    assert cli(state[0], 'approve', 'a', ident, '--quote', outreach.STANDING_APPROVAL)[0] == 0


def test_a_lane_that_still_sets_the_old_keys_is_not_refused(state):
    toml(state, 'x_reply_human_approval = true\nx_original_gap_minutes = 90\nx_originals_per_day = 1\n')
    ident, _ = draft(state, channel='x_reply', in_reply_to=REPLY_TO, text='Which split did you use?')
    assert lint(state, ident)[0] == 0
    assert cli(state[0], 'approve', 'a', ident, '--quote', outreach.STANDING_APPROVAL)[0] == 0


def test_originals_standing_approval_is_unchanged(state):
    ident, _ = draft(state)
    assert lint(state, ident)[0] == 0
    assert cli(state[0], 'approve', 'a', ident, '--quote', outreach.STANDING_APPROVAL)[0] == 0


def test_originals_are_not_spaced_or_capped(state):
    for n in range(3):
        history(state, ident='earlier{}'.format(n), age=1 / 60)
    ident, _ = draft(state)
    rc, out, _ = lint(state, ident)
    assert rc == 0, out


def test_lint_and_approval_do_not_space_replies(state):
    """A round's replies are reviewed and approved together; only their sending is spaced."""
    ids = []
    texts = ['Which split did you use for the held-out set?', 'The second figure is lovely.',
             'Did the prior change much between seasons?']
    for n, text in enumerate(texts):
        ident, _ = draft(state, channel='x_reply', in_reply_to=REPLY_TO.replace('555', str(600 + n)),
                         text=text, batch='round')
        ids.append(ident)
    result = cli(state[0], 'lint', 'a', '--batch', 'round')
    assert result[0] == 0, result
    result = cli(state[0], 'approve', 'a', '--batch', 'round', '--quote', outreach.STANDING_APPROVAL)
    assert result[0] == 0, result

