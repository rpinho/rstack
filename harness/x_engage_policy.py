"""Local eligibility for the November 28 X engagement audit cuts."""
import datetime as dt
import json
import os
from pathlib import Path
from posixpath import normpath
import re
import sys
from urllib.parse import unquote

import harness_blocks
import x_engage_log
import x_route

REASONS = {
    'like': 'discovery like (11-28 audit cut): like only a post we reply to, a mention or reply to us, or an answer',
    'follow': 'follow-first follow (11-28 audit cut)',
    'dm': 'cold DM (11-28 audit cut)',
}
FIXES = {
    'like': 'Reply first, or skip.',
    'follow': 'Wait for recorded engagement from this account, or skip.',
    'dm': 'Wait for a recorded public reply or mention from this account, or skip.',
}
ANSWER_ENTRY = re.compile(r'^[-*] \d{4}-\d{2}-\d{2}\s*\|\s*', re.M)
POST_URL = re.compile(r'https?://(?:www\.)?(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})/status/(\d{5,25})\b', re.I)
HANDLE = r'[A-Za-z0-9_]{1,15}'
NEW_SCAN = re.compile(r'^New (?:since \d{2}:\d{2}Z:\s*|followers?\s*:?\s*(?=@))', re.I)
NEW_LIST = re.compile(r'@' + HANDLE + r'\b(?:(?:,\s*(?:and\s+)?|\s+and\s+)@' + HANDLE + r'\b)*', re.I)
NEW_BARE = re.compile(r'(' + HANDLE + r')\s+(?=\(|followed back\b)', re.I)
FOLLOWED_BACK = re.compile(r'^@?(' + HANDLE + r') followed back\b', re.I)


class Evidence:
    def __init__(self, engage_dir, route_path):
        self.directory = Path(engage_dir).expanduser() if engage_dir is not None else x_engage_log.engagement_dir()
        self.log = self.directory / 'log.jsonl' if engage_dir is not None else x_engage_log.default_log()
        self.replied = self.directory / 'replied.json' if engage_dir is not None else x_engage_log.default_replied()
        self.route = Path(route_path) if route_path is not None else x_route.ledger_path()
        self.errors = []
        self.readable = False

    def read(self, path, *, engagement=True):
        try:
            raw = path.read_text(encoding='utf-8')
        except FileNotFoundError:
            return ''
        except (OSError, UnicodeError) as exc:
            if engagement:
                self.errors.append('{} ({})'.format(path.name, type(exc).__name__))
            return ''
        self.readable |= engagement
        return raw

    def rows(self, path, *, engagement=True):
        for line in self.read(path, engagement=engagement).splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                yield row


def answer_posts(text):
    """Use answer permalinks and same-author follow-ups within dated answer entries."""
    for entry in ANSWER_ENTRY.split(text)[1:]:
        first = POST_URL.match(entry)
        if first:
            author = first[1].casefold()
            for line in re.split(r'\n(?=[#-])', entry, maxsplit=1)[0].splitlines():
                for handle, post in POST_URL.findall(re.split(r'Our question:', line, maxsplit=1, flags=re.I)[0]):
                    if handle.casefold() == author:
                        yield author, post


def follower_handles(rows):
    for row in rows:
        action = row.get('action')
        if action not in ('follow', 'follow_back_check', 'follow_back_scan'):
            continue
        text = str(row.get('text') or '').strip()
        target = x_route.target_key('follow', row.get('target_url'))
        if target and (action == 'follow' and re.match(r'^follow[ -]back:', text, re.I)
                       or action != 'follow' and re.match(r'^new follower(?:\s*[:.!]|$)', text, re.I)):
            yield target
        if action in ('follow_back_scan', 'follow_back_check'):
            match = NEW_SCAN.match(text)
            if match:
                names = NEW_LIST.match(text, match.end())
                bare = NEW_BARE.match(text, match.end())
                if names:
                    yield from (name.casefold() for name in re.findall('@(' + HANDLE + ')', names[0]))
                elif bare:
                    yield bare[1].casefold()
                for sentence in text.split('. ')[1:]:
                    followed = FOLLOWED_BACK.match(sentence)
                    if followed:
                        yield followed[1].casefold()


def recent(row, now):
    try:
        stamp = dt.datetime.fromisoformat(str(row['utc']).replace('Z', '+00:00'))
        return dt.timedelta(0) <= now - stamp <= dt.timedelta(hours=6)
    except (KeyError, ValueError, TypeError):
        return False


def like_evidence(key, evidence, now):
    for row in evidence.rows(evidence.log):
        if row.get('action') in x_engage_log.REPLY_ACTIONS and x_engage_log.reply_target(row) == key:
            return 'reply receipt'
    raw = evidence.read(evidence.replied)
    try:
        replied = json.loads(raw)
    except ValueError:
        replied = []
    if isinstance(replied, list) and any(x_route.target_key('like', post) == key for post in replied):
        return 'replied.json'
    for row in evidence.rows(evidence.route):
        if row.get('kind') == 'reply' and x_route.target_key('reply', row.get('target')) == key and recent(row, now):
            return 'reply attempted in the last 6 hours'
    for row in evidence.rows(evidence.directory / 'mentions.jsonl'):
        if x_route.target_key('like', row.get('id')) == key:
            return 'mention or reply to us'
    hot_state = Path(os.environ.get('X_HOT_STATE') or '~/.local/state/x-hot-watch').expanduser()
    for row in evidence.rows(hot_state / 'mentions.jsonl'):
        if x_route.target_key('like', row.get('post_id')) == key:
            return 'hot-watch reply or mention push'
    if any(post == key for _, post in answer_posts(evidence.read(evidence.directory / 'ANSWERS.md'))):
        return 'answer to our question'
    return ''


def person_evidence(kind, key, evidence, now, numeric):
    mentions = list(evidence.rows(evidence.directory / 'mentions.jsonl'))
    if numeric:
        if any(str(row.get('author_id')) == key and x_route.target_key(kind, row.get('from')) for row in mentions):
            return 'public mention receipt with matching author ID'
        # A lookup identifies the recipient. The lookup alone never proves they engaged.
        lookups = evidence.rows(evidence.route, engagement=False)
        key = next((x_route.target_key(kind, row.get('target')) for row in reversed(list(lookups))
                    if row.get('kind') == 'identity' and row.get('route') == 'grok' and row.get('ok') is True
                    and str(row.get('user_id')) == key and recent(row, now)), '')
        if not key:
            return ''
    if any(x_route.target_key(kind, row.get('from')) == key for row in mentions):
        return 'public mention receipt'
    if kind == 'follow':
        if key in follower_handles(evidence.rows(evidence.log)):
            return 'new follower receipt'
        if any(handle == key for handle, _ in answer_posts(evidence.read(evidence.directory / 'ANSWERS.md'))):
            return 'answered our question'
    return ''


def eligible(kind, target, engage_dir=None, now=None, *, route_path=None, numeric=False):
    """Return whether local evidence permits this action, and why. No network calls."""
    evidence = Evidence(engage_dir, route_path)
    now = now or dt.datetime.now(dt.timezone.utc)
    key = x_route.target_key(kind, target)
    if numeric:
        key = str(target) if re.fullmatch(r'[0-9]{1,25}', str(target)) else ''
    if key:
        why = like_evidence(key, evidence, now) if kind == 'like' else person_evidence(kind, key, evidence, now, numeric)
        if why:
            return True, why
    if evidence.errors and not evidence.readable:
        why = 'could not read X engagement evidence: ' + ', '.join(evidence.errors)
        gate = 'x-engage.' + kind
        fix = 'Restore readable X engagement evidence.'
        harness_blocks.record(gate, harness_blocks.gate_class(gate), why, outcome='warn', fix=fix)
        print('[{}] WARNING (fail-open): {}. {}'.format(gate, why, fix), file=sys.stderr)
        return True, why
    return False, REASONS[kind]


def admit(kind, target, **kwargs):
    """Apply eligibility at a send boundary and write one engagement receipt for a denial."""
    allowed, reason = eligible(kind, target, **kwargs)
    if not allowed:
        gate = 'x-engage.' + kind
        if not harness_blocks.gate(gate, reason, FIXES[kind]):
            return True, reason
        log = Evidence(kwargs.get('engage_dir'), kwargs.get('route_path')).log
        try:
            log.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            url = receipt_target(kind, target, kwargs.get('numeric', False))
            x_engage_log.append(log, dict(action=kind + '_refused', target_url=url, text=reason))
        except (OSError, UnicodeError) as exc:
            print('x-log: WARNING: could not write engagement receipt ({})'.format(type(exc).__name__), file=sys.stderr)
    return allowed, reason


def receipt_target(kind, target, numeric):
    text = str(target or '').strip()
    key = x_route.target_key(kind, text)
    if text.startswith(('https://x.com/', 'https://twitter.com/')):
        return text
    if numeric and re.fullmatch(r'[0-9]{1,25}', text):
        return 'https://x.com/i/user/' + text
    if key:
        return ('https://x.com/i/status/' if kind == 'like' else 'https://x.com/') + key
    return ''


# Both API boundaries must agree on the endpoint and the payload that actually goes out.
API_VALUES = {'-H', '--header', '-F', '--file', '-o', '--output', '--auth', '-u', '--username', '--app'}
API_DATA = ('-d', '--data', '--json', '--data-file')
API_METHOD = ('-X', '--request', '--method')


class ApiRequest:
    def __init__(self, words):
        self.method = 'GET'
        self.explicit = False
        self.paths = []
        self.data = []
        self.files = False
        args = iter(enumerate(words))
        for index, word in args:
            if word == '--':
                self.paths.extend(arg for _, arg in args)
                break
            if word in API_VALUES:
                self.files |= word in ('-F', '--file')
                if next(args, None) is None:
                    raise ValueError('option needs a value')
                continue
            if word.startswith(('--file=', '-F')):
                self.files = True
                continue
            for name in (*API_METHOD, *API_DATA):
                if word == name:
                    value = next(args, None)
                    if value is None:
                        raise ValueError('option needs a value')
                    end, raw = value[0] + 1, value[1]
                elif word.startswith(name + '='):
                    end, raw = index + 1, word[len(name) + 1:]
                elif len(name) == 2 and word.startswith(name):
                    end, raw = index + 1, word[2:]
                else:
                    continue
                if name in API_METHOD:
                    self.method, self.explicit = raw.upper(), True
                else:
                    self.data.append((index, end, raw, name == '--data-file'))
                break
            else:
                if not word.startswith('-'):
                    self.paths.append(word)
        self.body = self.files or bool(self.data)
        path = self.paths[0] if self.paths else ''
        self.path = re.sub(r'^https?://api\.(?:x|twitter)\.com(?=/)', '', path, flags=re.I)
        self.endpoint = self.path.split('?', 1)[0].rstrip('/')
        self.engagement_endpoint = normpath('/' + unquote(self.endpoint).lstrip('/'))

    def engagement_kind(self):
        if self.method != 'POST':
            return None
        match = re.fullmatch(r'/2/users/[0-9]+/(likes|following)', self.engagement_endpoint)
        if match:
            return 'like' if match[1] == 'likes' else 'follow'
        if self.engagement_endpoint.startswith('/2/dm_conversations'):
            return 'dm'
        return None

    def checked_payload(self, words):
        if len(self.data) != 1 or self.files:
            raise ValueError('expected one JSON payload')
        start, end, raw, is_file = self.data[0]
        pin = is_file or raw.startswith('@') or raw == '-'
        if raw in ('-', '@-'):
            raw = sys.stdin.read()
        elif is_file or raw.startswith('@'):
            raw = Path(raw.removeprefix('@')).expanduser().read_text(encoding='utf-8')
        body = json.loads(raw)
        if not isinstance(body, dict):
            raise ValueError('expected a JSON object')
        # Use the inspected bytes even if a file gets edited before the transport starts.
        return body, ([*words[:start], '--data=' + raw, *words[end:]] if pin else words)


def dm_recipient(endpoint, sender):
    direct = re.fullmatch(r'/2/dm_conversations/with/([0-9]+)/messages', endpoint)
    if direct:
        return direct[1]
    pair = re.fullmatch(r'/2/dm_conversations/([0-9]+)-([0-9]+)/messages', endpoint)
    if pair and sender in pair.groups() and pair[1] != pair[2]:
        return pair[2] if sender == pair[1] else pair[1]
    return ''


def configured_sender():
    sender = os.environ.get('XURL_ENGAGE_ID') or os.environ.get('X_ROUTE_ACCOUNT_ID')
    if sender:
        return sender
    path = Path(os.environ.get('XURL_POLICY_CONFIG') or '~/.config/rstack/xurl-policy.json').expanduser()
    try:
        return str(json.loads(path.read_text()).get('engage_id') or '')
    except (OSError, ValueError, AttributeError):
        return ''


def check_api(kind, request, words, sender=None):
    """Check a recognized engagement POST and return the checked argv for forwarding."""
    target = ''
    forwarded = words
    if kind == 'dm':
        endpoint = request.engagement_endpoint
        if sender is None:
            sender = '' if endpoint.startswith('/2/dm_conversations/with/') else configured_sender()
        target = dm_recipient(endpoint, sender)
    else:
        try:
            payload, forwarded = request.checked_payload(words)
        except (OSError, ValueError):
            pass
        else:
            value = payload.get('tweet_id' if kind == 'like' else 'target_user_id')
            if re.fullmatch(r'[0-9]{1,25}', str(value)):
                target = str(value)
    allowed, reason = admit(kind, target, numeric=kind != 'like')
    return allowed, reason, forwarded
