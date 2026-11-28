"""Shared writer for X engagement receipts."""
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import sys

from x_route import target_key

REPLY_ACTIONS = ('reply', 'reply_uncertain')
HOT_HEADING = re.compile(r'^## HOT [^\n]*?https?://(?:www\.)?(?:x|twitter)\.com/[^\s]+/status/(\d{5,25})\b', re.M)


def engagement_dir():
    return Path(os.environ.get('X_ENGAGE_DIR') or '~/.local/share/x-engage').expanduser()


def default_log():
    return Path(os.environ.get('X_ENGAGE_LOG') or engagement_dir() / 'log.jsonl').expanduser()


def clean_row(row):
    """The row to append, or raise ValueError for invalid input."""
    if not isinstance(row, dict):
        raise ValueError('a log row must be a JSON object')
    action = row.get('action')
    if not isinstance(action, str) or not action.strip():
        raise ValueError('a log row needs a non-empty string "action"')
    row = dict(row)
    url = row.get('target_url')
    if url is None:
        row['target_url'] = ''
    elif not isinstance(url, str):
        raise ValueError('target_url must be a string ("" when there is no URL), not '
                         + type(url).__name__)
    if not row.get('utc'):
        row['utc'] = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    return row


def reply_target(row):
    # New receipts put our own reply in target_url. Old receipts put the parent there.
    return target_key('reply', row.get('in_reply_to') or row.get('target_url'))


def hot_ids(path):
    try:
        return set(HOT_HEADING.findall((path.parent / 'REPLY_DRAFTS.md').read_text(encoding='utf-8')))
    except FileNotFoundError:
        return set()
    except (OSError, UnicodeError) as exc:
        print('x-log: WARNING: could not read REPLY_DRAFTS.md ({})'.format(type(exc).__name__), file=sys.stderr)
        return set()


def tag_hot(row, ids):
    if row.get('action') in REPLY_ACTIONS and 'source' not in row and reply_target(row) in ids:
        row['source'] = 'x-hot-watch'
        return True
    return False


@contextmanager
def log_lock(path):
    # Lock a separate inode so the lock also covers x-log --repair's atomic replacement.
    path = Path(path)
    with path.with_name(path.name + '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def append(path, row):
    row = clean_row(row)
    if row['action'] in REPLY_ACTIONS and 'source' not in row:
        tag_hot(row, hot_ids(Path(path)))
    with log_lock(path):
        with open(path, 'a', encoding='utf-8') as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')
    return row
