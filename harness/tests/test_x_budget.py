"""X's own posting limit is the only volume stop left (12-11): read Grok's stated reset time."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import x_budget


def test_reset_text_reads_groks_own_words():
    assert x_budget.reset_text("X's daily posting limit is still in effect (resets 8:26 AM ET).") == '8:26 AM ET'
    assert x_budget.reset_text('nothing here') == ''


def test_no_budget_of_our_own_is_left():
    assert not hasattr(x_budget, 'gate') and not hasattr(x_budget, 'count')
