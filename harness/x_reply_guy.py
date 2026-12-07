#!/usr/bin/env python3
"""Architectural reply-guy campaign queue for @rpinho_sci original tweets.

Whenever an original (non-reply) tweet is posted via x_gate / x-route, a pending
campaign entry is appended to REPLY_GUY_QUEUE.jsonl (fail-open so posting is never
blocked). Unattended x-engage rounds inject any pending campaigns into their prompt
and mark a campaign done once >= 3 replies land.
"""
import argparse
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
import x_engage_log

DEFAULT_TARGET_REPLIES = 5
DEFAULT_MIN_DONE = 3
STATUS_ID_RE = re.compile(r'/status/(\d{5,25})\b')


def default_queue():
    return settings.path('RH_X_REPLY_GUY_QUEUE', x_engage_log.engagement_dir() / 'REPLY_GUY_QUEUE.jsonl')


def extract_tweet_id(value):
    text = str(value or '').strip()
    if text.isdecimal():
        return text
    match = STATUS_ID_RE.search(text)
    return match.group(1) if match else ''


@contextmanager
def _queue_lock(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_name(path.name + '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def load_campaigns(path=None):
    """Read all valid JSON object rows from REPLY_GUY_QUEUE.jsonl (fail-open on bad JSON)."""
    queue_path = Path(path) if path is not None else default_queue()
    try:
        lines = queue_path.read_text(encoding='utf-8').splitlines()
    except OSError:
        return []
    rows = []
    for line in lines:
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def pending_campaigns(path=None):
    """Return campaigns with status == 'pending'."""
    return [row for row in load_campaigns(path) if row.get('status') == 'pending']


def _write_rows_atomic(queue_path, rows):
    queue_path = Path(queue_path)
    queue_path.parent.mkdir(parents=True, exist_ok=True)
    payload = ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows)
    with tempfile.TemporaryDirectory(dir=queue_path.parent) as directory:
        tmp = Path(directory) / queue_path.name
        tmp.write_text(payload, encoding='utf-8')
        if queue_path.exists():
            tmp.chmod(queue_path.stat().st_mode & 0o777)
        os.replace(tmp, queue_path)


def enqueue_original(post_url, tweet_id, text, *, target_replies=DEFAULT_TARGET_REPLIES,
                     path=None, utc=None, fail_open=True):
    """Append a pending reply-guy campaign for a newly posted original tweet.

    Idempotent by tweet_id. Fail-open by default so queue errors never block posting.
    """
    try:
        tid = extract_tweet_id(tweet_id) or extract_tweet_id(post_url)
        if not tid:
            raise ValueError('enqueue_original requires a valid numeric tweet_id or status URL')
        url = str(post_url or '').strip()
        if not url:
            account = os.environ.get('RH_X_ACCOUNT', '').strip().lstrip('@') or 'rpinho_sci'
            url = f'https://x.com/{account}/status/{tid}'
        queue_path = Path(path) if path is not None else default_queue()
        entry = {
            'utc': utc or datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'post_url': url,
            'tweet_id': tid,
            'text': str(text or '').strip(),
            'target_replies': int(target_replies),
            'posted_replies': [],
            'status': 'pending',
        }
        with _queue_lock(queue_path):
            existing = load_campaigns(queue_path)
            for row in existing:
                if extract_tweet_id(row.get('tweet_id') or row.get('post_url')) == tid:
                    return row
            with queue_path.open('a', encoding='utf-8') as stream:
                stream.write(json.dumps(entry, ensure_ascii=False) + '\n')
                stream.flush()
                os.fsync(stream.fileno())
        return entry
    except Exception as exc:
        if fail_open:
            print(f'x_reply_guy: WARNING: could not enqueue campaign ({type(exc).__name__}: {exc})',
                  file=sys.stderr)
            return None
        raise


def record_reply_guy(post_url, reply_url, *, min_done=DEFAULT_MIN_DONE, path=None):
    """Record a completed reply-guy reply for a campaign and mark it done at >= min_done replies."""
    queue_path = Path(path) if path is not None else default_queue()
    target_id = extract_tweet_id(post_url)
    target_url = str(post_url or '').strip()
    reply_str = str(reply_url or '').strip()
    if not reply_str:
        raise ValueError('reply_url must be non-empty')
    with _queue_lock(queue_path):
        rows = load_campaigns(queue_path)
        updated = None
        for row in rows:
            row_id = extract_tweet_id(row.get('tweet_id') or row.get('post_url'))
            if (target_id and row_id == target_id) or (target_url and row.get('post_url') == target_url):
                replies = row.get('posted_replies')
                if not isinstance(replies, list):
                    replies = []
                if reply_str not in replies:
                    replies.append(reply_str)
                row['posted_replies'] = replies
                if len(replies) >= int(min_done):
                    row['status'] = 'done'
                updated = row
                break
        if updated is not None:
            _write_rows_atomic(queue_path, rows)
        return updated


def format_prompt_block(campaigns):
    """Render pending reply-guy campaigns for injection into the x-engage prompt."""
    if not campaigns:
        return ''
    lines = [
        'PENDING REPLY-GUY CAMPAIGNS (execute first; 3-5 tailored, xlint-passing replies on relevant high-visibility threads linking each original post):',
    ]
    for c in campaigns:
        posted = c.get('posted_replies') if isinstance(c.get('posted_replies'), list) else []
        target = c.get('target_replies', DEFAULT_TARGET_REPLIES)
        snippet = ' '.join(str(c.get('text') or '').split())[:160]
        lines.append(
            f"- {c.get('post_url', '')} ({len(posted)}/{target} replies landed; id={c.get('tweet_id', '')}): {snippet}"
        )
    return '\n'.join(lines) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description='Manage @rpinho_sci reply-guy campaigns.')
    parser.add_argument('--queue', type=Path, default=None, help='Path to REPLY_GUY_QUEUE.jsonl')
    sub = parser.add_subparsers(dest='cmd', required=True)

    p_pending = sub.add_parser('pending', help='List pending reply-guy campaigns')
    p_pending.add_argument('--json', action='store_true', dest='as_json')
    p_pending.add_argument('--prompt', action='store_true', help='Output formatted prompt block for x-engage')

    p_record = sub.add_parser('record', help='Record a landed reply-guy post')
    p_record.add_argument('post_url', help='Original tweet URL or tweet ID')
    p_record.add_argument('reply_url', help='Landed reply URL')
    p_record.add_argument('--min-done', type=int, default=DEFAULT_MIN_DONE)

    p_enqueue = sub.add_parser('enqueue', help='Enqueue a new original tweet campaign')
    p_enqueue.add_argument('post_url', help='Original tweet URL')
    p_enqueue.add_argument('tweet_id', help='Original tweet ID')
    p_enqueue.add_argument('text', help='Original tweet text')
    p_enqueue.add_argument('--target-replies', type=int, default=DEFAULT_TARGET_REPLIES)

    args = parser.parse_args(argv)
    if args.cmd == 'pending':
        campaigns = pending_campaigns(args.queue)
        if args.as_json:
            print(json.dumps(campaigns, ensure_ascii=False))
        elif args.prompt:
            block = format_prompt_block(campaigns)
            if block:
                sys.stdout.write(block)
        else:
            for c in campaigns:
                posted = c.get('posted_replies') if isinstance(c.get('posted_replies'), list) else []
                print(f"{c.get('post_url', '')} [{len(posted)}/{c.get('target_replies', DEFAULT_TARGET_REPLIES)}] {c.get('status', '')}")
        return 0
    if args.cmd == 'record':
        updated = record_reply_guy(args.post_url, args.reply_url, min_done=args.min_done, path=args.queue)
        if updated is None:
            print(f'x_reply_guy: no campaign matching {args.post_url}', file=sys.stderr)
            return 1
        print(json.dumps(updated, ensure_ascii=False))
        return 0
    if args.cmd == 'enqueue':
        entry = enqueue_original(args.post_url, args.tweet_id, args.text,
                                 target_replies=args.target_replies, path=args.queue, fail_open=False)
        print(json.dumps(entry, ensure_ascii=False))
        return 0
    return 2


if __name__ == '__main__':
    sys.exit(main())
