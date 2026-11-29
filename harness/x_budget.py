"""One daily X write budget (11-29), shared by x-reply-review, the Lean Golf campaign, x-engage and general.

X's own daily posting limit hit @rpinho_sci twice on 11-29 (01:29Z, 11:49Z) after 38 and 34 sent replies/posts in the
24 h before. The cap is at most 34, so the budget is 20% under it: RH_X_DAILY_WRITES (default 27) posts plus replies per
rolling 24 h. Likes and follows do not count.

One source sees every path: the posting account's own timeline (GET /2/users/<id>/tweets, last 100), cached ~10 min in
the state dir, plus the sends logged in x-route.jsonl since that read (ok or uncertain). If the read fails, the ledger's
ok/uncertain reply/post rows of the last 24 h stand in. If both fail, warn and go on (RULE #1). Over budget is a WAIT,
exit 11, before grok-post or the API is called: no gate_attempt, the rh approval stays usable.
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys

import x_route

DEFAULT, WINDOW, CACHE_TTL = 27, dt.timedelta(hours=24), dt.timedelta(minutes=10)
WAIT = 11
RESET = re.compile(r"resets?\s+(?:at\s+)?([^.\n]{3,40})", re.I)


def reset_text(said):
    """Grok's own words for when X's limit lifts ('8:26 AM ET'), or ''."""
    m = RESET.search(said or '')
    return m[1].strip(' ,;)(') if m else ''


def budget():
    try:
        return max(1, int(os.environ.get('RH_X_DAILY_WRITES') or DEFAULT))
    except ValueError:
        return DEFAULT


def when(text):
    return dt.datetime.fromisoformat(str(text).replace('Z', '+00:00'))


def cache_path():
    return x_route.ledger_path().with_name('x-budget-cache.json')


def account():
    path = os.path.expanduser(os.environ.get('X_ROUTE_CONFIG') or '~/.config/rstack/x-route.json')
    try:
        cfg = json.load(open(path))
    except (OSError, ValueError):
        cfg = {}
    return (str(os.environ.get('X_ROUTE_ACCOUNT_ID') or cfg.get('account_id') or ''),
            cfg.get('xr') or os.environ.get('X_ROUTE_XR') or 'xr')


def timeline():
    """Creation times of the account's last 100 posts, or None."""
    ident, xr = account()
    if not ident.isdigit():
        return None
    try:
        r = subprocess.run([xr, '/2/users/{}/tweets?max_results=100&tweet.fields=created_at'.format(ident)],
                           capture_output=True, text=True, timeout=45, stdin=subprocess.DEVNULL)
        body = json.loads(r.stdout)
        data = body['data'] if 'data' in body else []
        if r.returncode == 0 and isinstance(data, list) and (data or body.get('meta', {}).get('result_count') == 0):
            return [when(t['created_at']).isoformat() for t in data]
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        pass
    return None


def sends(since):
    """Times of reply/post attempts logged since `since` that went out or may have (ok or uncertain)."""
    out = []
    for row in x_route.rows():
        if row.get('kind') in ('reply', 'post') and (row.get('ok') or row.get('uncertain')) \
                and not row.get('found_id') and when(row['utc']) >= since.replace(microsecond=0):   # a found row repeats its uncertain one
            out.append(row['utc'])
    return out


def count(now=None, fresh=False):
    """dict(count, budget, source, times, wait_until, over). Never raises; source 'none' = both reads failed."""
    now = now or dt.datetime.now(dt.timezone.utc)
    floor = now - WINDOW
    times, source = None, 'none'
    try:
        cached = json.load(open(cache_path()))
        read_at = when(cached['read_utc'])
        if not fresh and now - read_at < CACHE_TTL:
            times, source = cached['times'], 'timeline (cached)'
    except (OSError, ValueError, KeyError, TypeError):
        pass
    if times is None:
        times = timeline()
        if times is not None:
            read_at, source = now, 'timeline'
            try:
                cache_path().parent.mkdir(parents=True, exist_ok=True)
                cache_path().write_text(json.dumps(dict(read_utc=now.isoformat(), times=times)))
            except OSError:
                pass
    try:
        if times is not None:
            times = list(times) + sends(read_at)
        else:
            times, source = sends(floor), 'ledger'
    except (OSError, ValueError, KeyError, TypeError):
        times = None
    if times is None:
        print('x-budget: WARNING: neither the timeline nor x-route.jsonl could be read; posting without a budget '
              'check', file=sys.stderr)
        return dict(count=0, budget=budget(), source='none', times=[], wait_until=None, over=False)
    live = sorted(t for t in (when(t) for t in times) if t > floor)
    over = len(live) >= budget()
    # the write that frees a slot: the oldest of those still counted once we are at the budget
    free = live[len(live) - budget()] if over else None
    return dict(count=len(live), budget=budget(), source=source, times=[t.isoformat() for t in live], over=over,
                wait_until=(free + WINDOW).strftime('%Y-%m-%dT%H:%MZ') if free else None)


def line(info):
    return '{}/{} writes in the last 24 h (source: {}; RH_X_DAILY_WRITES={})'.format(
        info['count'], info['budget'], info['source'], info['budget'])


def gate(kind, target, stream=None):
    """None when the write may go on; else WAIT (11) after printing it and logging a 'budget' route row.
    Before any send: nothing is claimed and no rh approval is used. Any failure here goes on (RULE #1)."""
    try:
        info = count()
        if not info['over']:
            return None
        print('WAIT until {}: {}. The oldest counted write leaves the 24 h window then; leave this one ready and '
              'try again after.'.format(info['wait_until'], line(info)), file=stream or sys.stdout)
        x_route.log(kind, target, 'budget', False, line(info), wait_until=info['wait_until'], wait=True)
        return WAIT
    except Exception as exc:   # fail open
        print('x-budget: WARNING: budget check failed ({}); posting without it'.format(exc), file=sys.stderr)
        return None
