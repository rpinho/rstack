"""Shared writer for X engagement receipts."""
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import sys
import tempfile

import settings
from x_route import target_key

REPLY_ACTIONS = ('reply', 'reply_uncertain')
HOT_HEADING = re.compile(r'^## HOT [^\n]*?https?://(?:www\.)?(?:x|twitter)\.com/[^\s]+/status/(\d{5,25})\b', re.M)


def engagement_dir():
    return Path(os.environ.get('X_ENGAGE_DIR') or '~/.local/share/x-engage').expanduser()


def default_log():
    return Path(os.environ.get('X_ENGAGE_LOG') or engagement_dir() / 'log.jsonl').expanduser()


def default_replied():
    return settings.path('RH_X_REPLIED', engagement_dir() / 'replied.json')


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


def already_logged(path, action, post_id, parent_id):
    try:
        with path.open(encoding='utf-8') as stream:
            for line in stream:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if (isinstance(row, dict) and row.get('action') == action
                        and target_key(action, row.get('target_url')) == post_id
                        and (action != 'reply' or target_key('reply', row.get('in_reply_to')) == parent_id)):
                    return True
    except FileNotFoundError:
        pass
    return False


def remember_reply(path, parent_id):
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with log_lock(path):
        try:
            replied = json.loads(path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            replied = []
        if not isinstance(replied, list):
            raise ValueError('replied.json must contain a list of post IDs')
        if any(target_key('reply', value) == parent_id for value in replied):
            return
        with tempfile.TemporaryDirectory(dir=path.parent) as directory:
            replacement = Path(directory) / path.name
            replacement.write_text(json.dumps([*replied, parent_id], indent=2) + '\n', encoding='utf-8')
            if path.exists():
                replacement.chmod(path.stat().st_mode & 0o777)
            os.replace(replacement, path)


def append(path, row, *, replied_path=None):
    path = Path(path)
    row = clean_row(row)
    action = row['action']
    if action in REPLY_ACTIONS and 'source' not in row:
        tag_hot(row, hot_ids(path))
    post_id = target_key('reply', row['target_url']) if action in ('post', 'reply') else ''
    parent_id = target_key('reply', row.get('in_reply_to')) if action == 'reply' else ''
    confirmed_reply = bool(post_id and parent_id and post_id != parent_id)
    deduplicate = post_id and (action == 'post' or confirmed_reply)
    with log_lock(path):
        if not deduplicate or not already_logged(path, action, post_id, parent_id):
            with path.open('a', encoding='utf-8') as stream:
                stream.write(json.dumps(row, ensure_ascii=False) + '\n')
        if confirmed_reply:
            remember_reply(replied_path or path.with_name('replied.json'), parent_id)
    return row
