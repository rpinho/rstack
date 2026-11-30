"""Remember that Codex is out of quota, so jobs skip it until the reset (Ricardo 11-29: "If Codex runs out ... you
should just rotate"). launch.sh records it when a Codex attempt fails on its usage limit; worker_models.runnable()
leaves Codex out while the mark holds. Codex prints its reset ("try again at Dec 1st, 2026 8:05 PM", local time);
without one the mark holds for an hour.

  codex_quota.py record LOG    write the mark from a failed attempt's log
  codex_quota.py status        print the mark, if it still holds
"""
import datetime as dt
import json
import os
from pathlib import Path
import re
import sys

RESET = re.compile(r'try again at ([A-Z][a-z]{2})[a-z]* (\d{1,2})(?:st|nd|rd|th)?,? (\d{4}),? (\d{1,2}:\d{2}) ?([AP]M)', re.I)


def path():
    return Path(os.path.expanduser(os.environ.get('RH_CODEX_QUOTA', '~/.local/state/rstack/codex-quota.json')))


def reset_from(text, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    found = RESET.findall(text or '')
    if found:
        mon, day, year, hm, ampm = found[-1]
        try:
            local = dt.datetime.strptime(f'{mon} {day} {year} {hm} {ampm.upper()}', '%b %d %Y %I:%M %p')
            return local.astimezone().astimezone(dt.timezone.utc)
        except ValueError:
            pass
    return now + dt.timedelta(hours=1)


def record(text, now=None):
    until = reset_from(text, now)
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({'until': until.isoformat(timespec='seconds')}) + '\n')
    return until


def closed(now=None):
    """The reset time while Codex is out of quota, else None. Fail-open: an unreadable mark is no mark."""
    now = now or dt.datetime.now(dt.timezone.utc)
    try:
        until = dt.datetime.fromisoformat(json.loads(path().read_text())['until'])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return until if until > now else None


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == 'record':
        try:
            text = Path(sys.argv[2]).read_text(errors='replace')[-20000:]
        except OSError:
            text = ''
        print('codex out of quota until', record(text).isoformat(timespec='minutes'))
    elif sys.argv[1:] == ['status']:
        c = closed()
        print('codex out of quota until ' + c.isoformat(timespec='minutes') if c else 'codex open')
    else:
        sys.exit(__doc__)
