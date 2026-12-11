"""Route order for X actions, and the ledger every attempt is written to (11-19).

Ricardo, 11-19: "Why are you replying using Chrome instead of Grokbot?" and then "Are you sure about
these? How can we make them use it?" Grok Bot's X connector can post and reply but has no like or
follow tool (its 101 tool names were read from the app, 11-19). So each action kind has one first
route, a second where one exists, and the browser last:

  reply, post   grok (grok-post)            then browser
  like, follow  api  (xurl, posting account) then browser

Every attempt, success or failure, is one JSON line in the route ledger. Replies are serialized and
spaced by a short pause (REPLY_GAP), slept in place. A browser submit is
allowed only for a kind with no first route, or after a failed first-route attempt for the same
target in the last BROWSER_WINDOW minutes (x-submit-gate reads this). No network here.
"""
from contextlib import contextmanager
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import re
import sys
import time

# 11-27 (Ricardo: "we are getting in the way of ourselves"): the API answers 403 to likes and follows for this account
# (403, unsupported authentication), so they go straight to the browser; X_ROUTE_API_ENGAGE=1 restores the API first.
ROUTES = {'reply': ('grok',), 'post': ('grok', 'api')}
if os.environ.get('X_ROUTE_API_ENGAGE') == '1':
    ROUTES.update(like=('api',), follow=('api',))
BROWSER_WINDOW = 15
ABSENT_AFTER = 10   # minutes an uncertain attempt must age before verify-absent may read
# 12-11 (Ricardo via general, one sweep of the X gates): replies are spaced by a short pause, slept
# in place, never a WAIT to retry. X's own rate-limit error is the only stop.
REPLY_GAP = dt.timedelta(seconds=20)
WAIT = 11


def ledger_path():
    root = os.environ.get('RSTACK_STATE_DIR') or str(
        Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state') / 'rstack')
    return Path(os.environ.get('X_ROUTE_LEDGER') or Path(root).expanduser() / 'x-route.jsonl').expanduser()


def target_key(kind, target):
    """A post ID for reply/like/post, a lowercased handle for people; '' when it cannot be read."""
    text = str(target or '').strip()
    if kind in ('follow', 'dm', 'identity'):
        m = re.fullmatch(r'(?:https?://(?:www\.)?(?:x|twitter)\.com/)?@?([A-Za-z0-9_]{1,15})/?', text, re.I)
        return m[1].casefold() if m else ''
    m = re.search(r'(?:/status/)(\d{5,25})', text) or re.fullmatch(r'(\d{5,25})', text)
    return m[1] if m else ('new' if kind == 'post' and text in ('', 'post', 'new') else '')


def log(kind, target, route, ok, detail='', **extra):
    row = dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'), kind=kind,
               target=target_key(kind, target), route=route, ok=bool(ok), detail=str(detail)[-400:], **extra)
    path = ledger_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open('a') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        stream.write(json.dumps(row, ensure_ascii=False) + '\n')
    return row


def rows(path=None):
    path = path or ledger_path()
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


# 12-11 live: Grok's own posting tool has a quota ("you've hit the 24-hour rate limit of 20 posts for X's posting
# tool"; "X's 24-hour posting limit won't reset until tomorrow, December 12, at 10:02 AM EST"). That is the Grok
# route's limit, not the account's: the browser still posts. grok-post reports it after a press (exit 5, uncertain,
# verify-absent is the way out for that one); every later send skips Grok until the reset and goes to the browser.
GROK_QUOTA = re.compile(r"posting tool|24-hour (?:rate |posting )?limit|limit of \d+ posts", re.I)
GROK_RESET = re.compile(r"(January|February|March|April|May|June|July|August|September|October|November|December)"
                        r"\s+(\d{1,2}),?\s+(?:at\s+)?(\d{1,2}):(\d{2})\s*([AP]M)", re.I)


def grok_quota_until(now=None, path=None):
    """When Grok's posting-tool quota lifts, per the newest ledger row that reports it, if that is still ahead; else
    None. A row with no stated reset holds for 24 h."""
    from zoneinfo import ZoneInfo
    now = now or dt.datetime.now(dt.timezone.utc)
    until = []
    for row in rows(path):
        if (row.get('route') != 'grok' or row.get('ok') or row.get('grok_quota_until')
                or not GROK_QUOTA.search(str(row.get('detail', '')))):
            continue
        try:
            stamp = dt.datetime.fromisoformat(str(row['utc']).replace('Z', '+00:00'))
        except (KeyError, ValueError):
            continue
        if not stamp.tzinfo or now - stamp > dt.timedelta(hours=24):
            continue
        end = stamp + dt.timedelta(hours=24)
        found = GROK_RESET.search(str(row.get('detail', '')))
        if found:
            month, day, hour, minute, half = found.groups()
            try:
                local = dt.datetime.strptime('{} {} {} {}:{} {}'.format(stamp.year, month, day, hour, minute, half),
                                             '%Y %B %d %I:%M %p').replace(tzinfo=ZoneInfo('America/New_York'))
                if local < stamp - dt.timedelta(days=1):
                    local = local.replace(year=local.year + 1)
                end = local.astimezone(dt.timezone.utc)
            except ValueError:
                pass
        until.append((stamp, end))
    latest = max(until, default=None)   # Grok's newest word on the reset wins
    return latest[1] if latest and latest[1] > now else None


def reply_ready_at(now=None, path=None):
    """Use recent route attempts and engagement receipts, including browser replies."""
    import x_engage_log

    now = now or dt.datetime.now(dt.timezone.utc)
    deadlines = []
    sources = (
        (path or ledger_path(), lambda row: row.get('kind') == 'reply'
         and (row.get('ok') or row.get('uncertain')) and not row.get('found_id')),
        (x_engage_log.default_log(), lambda row: row.get('action') in x_engage_log.REPLY_ACTIONS),
    )
    for source, is_reply in sources:
        try:
            for row in rows(source):
                if not is_reply(row):
                    continue
                try:
                    stamp = dt.datetime.fromisoformat(str(row['utc']).replace('Z', '+00:00'))
                    if stamp.tzinfo and now - REPLY_GAP < stamp <= now:
                        deadlines.append(stamp + REPLY_GAP)
                except (KeyError, ValueError):
                    continue
        except (OSError, UnicodeError) as exc:
            print('x-route: WARNING: could not read {} for reply spacing ({})'.format(source.name, type(exc).__name__),
                  file=sys.stderr)
    return max(deadlines, default=None)


@contextmanager
def reply_lock(path=None):
    """Serialize sends that run through x-route or xr until their receipt is written (blocks, never refuses)."""
    path = path or ledger_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        lock = path.with_name(path.name + '.reply.lock').open('a')
    except OSError as exc:
        print('x-route: WARNING: reply lock unavailable ({})'.format(type(exc).__name__), file=sys.stderr)
        yield
        return
    with lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX)
        except OSError as exc:
            print('x-route: WARNING: reply lock unavailable ({})'.format(type(exc).__name__), file=sys.stderr)
        yield


def reply_pause(path=None, now=None, sleep=time.sleep):
    """Sleep out the short pause since the last reply; never refuses."""
    ready = reply_ready_at(now, path)
    now = now or dt.datetime.now(dt.timezone.utc)
    if ready is not None and ready > now:
        sleep((ready - now).total_seconds())


@contextmanager
def reply_send(target, *, rh=None, stream=None):
    """Hold the reply slot through the send, after a short pause. Yields None (kept for callers)."""
    with reply_lock():
        reply_pause()
        yield None


def browser_allowed(kind, target, now=None, path=None):
    """Route order for Chrome: the browser is last (see browser_route_allowed)."""
    return browser_route_allowed(kind, target, now, path)


def browser_route_allowed(kind, target, now=None, path=None):
    """The browser is last: only with no first route, or after a logged failure."""
    if kind not in ROUTES:
        return True, 'no grok or api route for ' + kind
    key = target_key(kind, target)
    if not key:
        return False, 'name the target (post URL or ID, or @handle) so the route ledger can be checked'
    now = now or dt.datetime.now(dt.timezone.utc)
    browser_after = False
    for row in reversed(rows(path)):
        if row.get('kind') == kind and row.get('target') == key and row.get('route') == 'browser':
            browser_after = True
        if row.get('kind') != kind or row.get('target') != key or row.get('route') == 'browser':
            continue
        if row.get('absent_confirmed') and browser_after:
            return False, 'the one browser retry after absent-confirmed ({}) was already used'.format(row['utc'])
        try:
            stamp = dt.datetime.fromisoformat(str(row['utc']).replace('Z', '+00:00'))
        except (KeyError, ValueError):
            continue
        if now - stamp > dt.timedelta(minutes=BROWSER_WINDOW):
            break
        if row.get('ok'):
            return False, '{} already done through {} at {}'.format(kind, row.get('route'), row['utc'])
        if row.get('uncertain'):
            return False, '{} through {} may have gone out unverified; never retry it'.format(kind, row.get('route'))
        if row.get('wait'):
            return False, '{} is waiting ({}); the browser does not get around a wait'.format(kind, row.get('route'))
        return True, '{} failed at {}: {}'.format(row.get('route'), row['utc'], row.get('detail', ''))
    return False, ('{} has a {} route and no failed attempt for {} in the last {} min; run x-route {} first'
                   .format(kind, ' then '.join(ROUTES[kind]), key, BROWSER_WINDOW, kind))


def open_attempt(kind, key, path=None):
    """The newest uncertain row for this target that nothing later resolved (ok, or absent-confirmed), else None."""
    for row in reversed(rows(path)):
        if row.get('kind') != kind or row.get('target') != key or row.get('route') == 'browser':
            continue
        if row.get('uncertain'):
            return row
        if row.get('ok') or row.get('absent_confirmed'):
            return None
    return None


def absence(kind, key, tweets, complete, text=None):
    """(verdict, detail, post_id) from the account's own recent posts. verdict is 'found', 'absent' or 'unknown'.

    A reply is matched by the post it answers (in_reply_to, never by text: Grok's replies carry t.co links), a
    post by its exact approved text. 'absent' needs the read to reach back past the attempt (`complete`)."""
    for tweet in tweets:
        replied = [r.get('id') for r in tweet.get('referenced_tweets') or [] if r.get('type') == 'replied_to']
        if kind == 'reply' and key in replied:
            return 'found', 'our reply {} to {} exists'.format(tweet.get('id'), key), str(tweet.get('id'))
        if kind == 'post' and not replied and text is not None and \
                tweet.get('text', '').replace('\r\n', '\n').strip() == text.replace('\r\n', '\n').strip():
            return 'found', 'our post {} has the approved text'.format(tweet.get('id')), str(tweet.get('id'))
    if not complete:
        return 'unknown', 'the read did not reach back past the attempt', None
    return 'absent', 'none of our {} recent posts is a {} for {}'.format(len(tweets), kind, key), None
