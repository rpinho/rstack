"""X's own daily posting limit: the only volume stop left on X writes (12-11).

11-29 to 12-11 this module also held our own daily write budget (RH_X_DAILY_WRITES, default 27, read from the
account timeline). Ricardo, 12-11 via general ("We have so many gates"): cut it. When X says its limit is in
effect, grok-post exits WAIT (11) before pressing send, and callers print X's own reset time from its words.
"""
import re

WAIT = 11
RESET = re.compile(r"resets?\s+(?:at\s+)?([^.\n]{3,40})", re.I)


def reset_text(said):
    """Grok's own words for when X's limit lifts ('8:26 AM ET'), or ''."""
    m = RESET.search(said or '')
    return m[1].strip(' ,;)(') if m else ''
