"""Route order for X actions, and the ledger every attempt is written to (11-19).

Ricardo, 11-19: "Why are you replying using Chrome instead of Grokbot?" and then "Are you sure about
these? How can we make them use it?" Grok Bot's X connector can post and reply but has no like or
follow tool (its 101 tool names were read from the app, 11-19). So each action kind has one first
route, a second where one exists, and the browser last:

  reply, post   grok (grok-post)            then browser
  like, follow  api  (xurl, posting account) then browser

Every attempt, success or failure, is one JSON line in the route ledger. A browser submit is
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

# 11-27 (Ricardo: "we are getting in the way of ourselves"): the API answers 403 to likes and follows for this account
# (403, unsupported authentication), so they go straight to the browser; X_ROUTE_API_ENGAGE=1 restores the API first.
ROUTES = {'reply': ('grok',), 'post': ('grok', 'api')}
if os.environ.get('X_ROUTE_API_ENGAGE') == '1':
    ROUTES.update(like=('api',), follow=('api',))
BROWSER_WINDOW = 15
ABSENT_AFTER = 10   # minutes an uncertain attempt must age before verify-absent may read
REPLY_GAP = dt.timedelta(minutes=3)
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
    if not row['ok'] and not extra.get('wait'):
        failure_alarm(path, row)
    return row


FAIL_ALARM = 3


def failure_alarm(path, row):
    """Page Ricardo once when the route has failed FAIL_ALARM times in a row (waits do not count).

    12-11 (Ricardo: "why didn't anyone catch the broken route?"): every reply failed for three hours after a
    Grok Bot update and only this ledger knew. It fires once, on the third failure of a streak; a success
    ends the streak. Only the real ledger pages, unless X_ROUTE_NOTIFY names a command (tests).
    """
    command = os.environ.get('X_ROUTE_NOTIFY')
    if not command and (os.environ.get('X_ROUTE_LEDGER') or os.environ.get('RSTACK_STATE_DIR')):
        return
    streak = 0
    for r in reversed(rows(path)):
        if r.get('wait'):
            continue
        if r.get('ok'):
            break
        streak += 1
    if streak != FAIL_ALARM:
        return
    lines = [l.strip() for l in str(row.get('detail', '')).splitlines() if l.strip()]
    why = (lines[-1] if lines else 'no detail')[:140]
    message = 'x-route: {} X sends failed in a row, latest {} {} at {}: {}'.format(
        streak, row.get('kind'), row.get('route'), row.get('utc', '')[11:16] + 'Z', why)
    try:
        import subprocess
        subprocess.run([command or os.path.expanduser('~/.local/bin/notify-ricardo'), message, 'X route failing', '4'],
                       capture_output=True, timeout=30)
    except Exception as exc:   # the ledger row is written; a failed page must not fail the caller
        print('x-route: could not send the failure alarm ({})'.format(type(exc).__name__), file=sys.stderr)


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
    """Serialize sends that run through x-route or xr until their receipt is written."""
    path = path or ledger_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        lock = path.with_name(path.name + '.reply.lock').open('a')
    except OSError as exc:
        print('x-route: WARNING: reply lock unavailable ({})'.format(type(exc).__name__), file=sys.stderr)
        yield True
        return
    with lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        except OSError as exc:
            print('x-route: WARNING: reply lock unavailable ({})'.format(type(exc).__name__), file=sys.stderr)
            yield True
        else:
            yield True


def reply_spacing_message(available, now=None, path=None):
    if not available:
        return 'WAIT: another reply is in progress. Retry after it returns.', None
    ready = reply_ready_at(now, path)
    if ready is None:
        return None, None
    until = ready.isoformat().replace('+00:00', 'Z')
    return 'WAIT until {}: three minutes between X replies. Leave this reply ready and retry then.'.format(until), until


@contextmanager
def reply_send(target, *, rh=None, stream=None):
    """Report a pacing wait before claiming approval, or hold the slot through the send."""
    with reply_lock() as available:
        message, until = reply_spacing_message(available)
        if message:
            print(message, file=stream or sys.stdout)
            try:
                log('reply', target, 'spacing', False, message, rh=rh, wait=True, wait_until=until)
            except OSError as exc:
                print('x-route: WARNING: could not record reply wait ({})'.format(type(exc).__name__), file=sys.stderr)
        yield WAIT if message else None


def browser_allowed(kind, target, now=None, path=None):
    """Check engagement eligibility, route order and reply spacing for Chrome."""
    import x_engage_policy
    if kind in x_engage_policy.REASONS:
        allowed, reason = x_engage_policy.admit(kind, target, now=now, route_path=path)
        if not allowed:
            return False, reason
    allowed, reason = browser_route_allowed(kind, target, now, path)
    if allowed and kind == 'reply':
        with reply_lock(path) as available:
            message, _ = reply_spacing_message(available, now, path)
        if message:
            return False, message
    return allowed, reason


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
