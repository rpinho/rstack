#!/usr/bin/env python3
"""Harvest private, attributable snippets. The CLI reports counts, never text."""
import argparse
from collections import Counter
from contextlib import contextmanager
import datetime as dt
import fcntl
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
import zipfile


AGENT_MARKERS = (
    'general ->', 'general 11-', '-> harness', 'Context check from general',
    '<cross-session-message', '[Cross-session', 'You asked', 'I will:',
    'Done when:', 'Weekend hold', 'resume', 'DRIVER_STATUS', 'tell-general',
    'Continue the lane', 'tell-session', 'lane-nudge',
)
# 11-28 first live run: on the M5 most "user" turns in lane sessions were general's relays typed in by tell-session
# ("From general: ...", "Your queue: ...", "harness (lane-liveness, via general): ..."). Dictated speech has no
# sender tags, backticks, Z times, paths, hashes or snake_case identifiers, so any of these marks an agent's text.
AGENT_PATTERNS = (
    r'\b(?:from|via) general\b', r'\bgeneral\s*[:(]', r'\(general\b', r'^\s*your (?:queue|first job|claude budget)\b',
    r'\bharness\s*\(', r'\bliveness\b', r'`', r'\b\d{1,2}:\d{2}\s?Z\b', r'\b\d{2}-\d{2}T\d', r'~/',
    r'\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b', r'\brh (?:ideas|lint|outreach|lanes|sweep|lane)\b',
    r'\b[a-z][a-z0-9]*_[a-z0-9_]+\b', r'\begress-gate\b', r'\bRicardo \d{1,2}-\d{2}\b', r'\bRicardo:',
)
AGENT_MARKER = re.compile('|'.join(
    [r'\bresume\b' if marker == 'resume' else re.escape(marker) for marker in AGENT_MARKERS] + list(AGENT_PATTERNS)
), re.I | re.M)

BLOCKS = {
    'tool_result': 'tool_result',
    'system-reminder': 'system_reminder',
    'local-command-caveat': 'local_command',
    'pasted_content': 'pasted_block',
    'pasted-content': 'pasted_block',
    'hook-output': 'hook_output',
    'hook_output': 'hook_output',
    'hook-success': 'hook_output',
    'hook_success': 'hook_output',
    'hook-error': 'hook_output',
    'hook_error': 'hook_output',
    'user_instructions': 'meta',
    'environment_context': 'meta',
}
BLOCK_TAG = re.compile(
    r'<(/?)(' + '|'.join(map(re.escape, BLOCKS))
    + r'|command-[\w-]+|local-command-[\w-]+)(?=[\s/>])[^>]*>', re.I
)
FENCE = re.compile(r'^(?:\x60{3}|~{3})')
WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")
PT = set(('não nao que de é e o a os as um uma para com também tambem está esta acho mas eu tu te teu tua '
          'isso isto já ja muito mais se quiseres fazer foi vai ser estou estás tens obrigado abraço '
          'beijinhos então você vocês pode hoje amanhã comigo porque quando queria ainda pelo pela').split())
EN = set(("the and is are i you it that to of in for with but not this was have just think it's i'm "
          "don't what so on at be my your can could would me how there want please let").split())
PT_ACCENT = re.compile(r'[ãõçáéíóúâêôà]', re.I)
SENTENCE_END = re.compile(r'''[.!?…]+["'”’»)]*(?=\s|$)''')
ABBREVIATION = re.compile(r'(?<!\w)(?:mr|mrs|ms|dr|sr|sra|prof|st|e\.g|i\.e|ex)\.$', re.I)
PATH_OR_URL = re.compile(
    r'(?:https?://|www\.|(?:~|\.\.?)?/|[A-Z]:\\|\\\\)\S+'
    r'|(?:[\w.-]+/)+[\w./-]+|[\w.-]+\.[A-Za-z][\w-]{0,5}',
    re.I,
)
MARKDOWN_LINE = re.compile(r'\s*(?:#{1,6}(?:\s|$)|[-+*>]\s|\d+[.)]\s|\|)')
LOG_LINE = re.compile(
    r'^\s*(?:\[?\d{4}-\d{2}-\d{2}[T ]\d\d:\d\d|\[?\d\d:\d\d:\d\d\b|'
    r'\[?(?:DEBUG|INFO|WARNING|WARN|ERROR|CRITICAL|FATAL)(?:\]|\s*:|\s+-)|'
    r'Traceback \(most recent call last\)|File "[^"]+", line \d+|at \S+\s+\([^)]*:\d+:\d+\))'
)
INTERACTIVE_CODEX = {'cli', 'tui', 'vscode'}
INTERACTIVE_ORIGINATORS = {'codex-tui', 'codex_tui', 'codex-vscode', 'codex_vscode'}
HEADLESS_ORIGINATOR = re.compile(r'(?:^|[-_ ])(?:exec|sdk|headless)(?:$|[-_ ])', re.I)
NONINTERACTIVE_TRIGGERS = {'exec', 'sdk', 'subagent', 'agent', 'automation', 'scheduled'}
HUMAN_PROMPTS = {'typed', 'dictated'}
SOURCE_REGISTER = {
    'claude-prompt': 'spoken', 'codex-prompt': 'spoken',
    'whatsapp': 'written', 'telegram': 'written',
}
# 11-28 (general 1128n, Ricardo: "not sure about this rank"): no source priority. Every line says who it was for
# (a person, or an AI session) and its register, so cover can be measured per bank and channel.
SOURCE_AUDIENCE = {'claude-prompt': 'ai', 'codex-prompt': 'ai', 'whatsapp': 'person', 'telegram': 'person'}
BANK_NAMES = ('spoken_en', 'spoken_pt', 'chat_en', 'chat_pt')
ROW_KEYS = ('text', 'lang', 'source', 'audience', 'register', 'date', 'ref')
ANCHOR_BYTES = 256
MAX_RECORD_BYTES = 8 * 1024 * 1024


class HarvestError(Exception):
    """An error with a message safe to put in the nightly log."""


def digest(value):
    return hashlib.sha256(value).hexdigest()


def text_hash(text):
    return digest(' '.join(text.casefold().split()).encode('utf-8'))


def optional_lines(path):
    try:
        return path.read_text(encoding='utf-8-sig').splitlines()
    except FileNotFoundError:
        return []


def replacements(pairs, spelling=False):
    rules = {}
    for before, after in sorted(pairs, key=lambda pair: -len(re.sub(r'[\s-]', '', pair[0]))):
        if spelling:
            key = re.sub(r'[\s-]', '', before)
            pattern = r'[ \t-]*'.join(map(re.escape, key))
        else:
            pattern = r'[ \t]+'.join(map(re.escape, before.split()))
        if pattern:
            rules.setdefault(pattern.casefold(), (pattern, after))
    if not rules:
        return lambda text: text
    patterns, values = zip(*rules.values())
    pattern = re.compile(r'(?<!\w)(?:' + '|'.join(f'({p})' for p in patterns) + r')(?!\w)', re.I)
    return lambda text: pattern.sub(lambda hit: values[hit.lastindex - 1], text)


def wispr_fixer(dictionary, tsv):
    entries = [line.strip() for line in optional_lines(dictionary) if line.strip()]
    pairs = []
    for number, line in enumerate(optional_lines(tsv), 1):
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        fields = [value.strip() for value in line.split('\t')]
        if len(fields) != 2 or not all(fields):
            raise HarvestError(f'invalid Wispr TSV at line {number}')
        pairs.append(tuple(fields))
    fix_typos = replacements(pairs)
    fix_spelling = replacements([(entry, entry) for entry in entries], spelling=True)
    return lambda text: fix_spelling(fix_typos(text))


def block_reason(kind):
    return BLOCKS.get(kind, 'local_command')


def strip_markup(text, drops):
    """Remove injected blocks, including an unclosed block at the end of a turn."""
    kept, stack, start = [], [], 0
    for tag in BLOCK_TAG.finditer(text):
        closing, kind = tag.group(1), tag.group(2).lower()
        if not stack:
            kept.append(text[start:tag.start()])
        if closing:
            if stack and kind == stack[-1]:
                stack.pop()
        else:
            drops[block_reason(kind)] += 1
            if not tag.group().endswith('/>'):
                stack.append(kind)
        if not stack:
            kept.append(' ')
            start = tag.end()
    if not stack:
        kept.append(text[start:])
    return ''.join(kept)


def provenance_reason(item):
    provenance = item.get('provenance') if isinstance(item, dict) else None
    if isinstance(provenance, dict):
        if provenance.get('hook'):
            return 'hook_output'
        provenance = provenance.get('type')
    if provenance in ('agents_md', 'harness', 'system', 'developer'):
        return 'meta'
    if provenance in ('agent', 'subagent', 'automation', 'tool'):
        return 'nonhuman'
    return None


def content_text(content, drops, metadata=()):
    reasons = [provenance_reason(item) for item in metadata]
    if isinstance(content, str):
        if any(reasons):
            drops[next(reason for reason in reasons if reason)] += 1
            return ''
        return content
    if not isinstance(content, list):
        drops['non_text_block'] += 1
        return ''
    if len(reasons) != len(content) and any(reasons):
        drops[next(reason for reason in reasons if reason)] += 1
        return ''
    parts = []
    for index, block in enumerate(content):
        kind = block.get('type', '') if isinstance(block, dict) else ''
        if index < len(reasons) and reasons[index]:
            drops[reasons[index]] += 1
        elif kind in ('text', 'input_text') and isinstance(block.get('text'), str):
            parts.append(block['text'])
        elif isinstance(kind, str) and (kind in BLOCKS or kind.startswith(('command-', 'local-command-'))):
            drops[block_reason(kind)] += 1
        else:
            drops['non_text_block'] += 1
    return '\n'.join(parts)


def looks_structured(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    fence = False
    structured = 0
    log_lines = 0
    for line in lines:
        if FENCE.match(line):
            fence = not fence
            structured += len(line)
        elif fence or MARKDOWN_LINE.match(line):
            structured += len(line)
        elif LOG_LINE.match(line):
            log_lines += 1
            structured += len(line)
        else:
            structured += sum(len(word) for word in line.split() if PATH_OR_URL.fullmatch(word.strip(',;()')))
    if text.startswith(('{', '[')) and text.endswith(('}', ']')):
        try:
            json.loads(text)
        except (ValueError, RecursionError):
            pass
        else:
            return 'structured'
    if len(text) > 600 and (len(lines) >= 8 or text.count('\n') >= 10 or log_lines):
        return 'pasted_long'
    if structured and 2 * structured >= sum(map(len, lines)):
        return 'structured'
    return None


def snippets(text, drops):
    if len(text) <= 300:
        yield text
        return
    start = 0
    for end in SENTENCE_END.finditer(text):
        part = text[start:end.end()].strip().lstrip('.,;:)]} ')   # no fragment starting with stray punctuation
        if ABBREVIATION.search(part):
            continue
        if len(WORD.findall(part)) >= 4:
            yield part
        elif part:
            drops['short_sentence'] += 1
        start = end.end()
    rest = text[start:].strip().lstrip('.,;:)]} ')
    if len(WORD.findall(rest)) >= 4:
        yield rest
    elif rest:
        drops['short_sentence'] += 1


def language(text):
    words = WORD.findall(text.casefold())
    pt = sum(word in PT for word in words) + sum(bool(PT_ACCENT.search(word)) for word in words)
    return 'pt' if pt > sum(word in EN for word in words) else 'en'


def calendar_date(value):
    if isinstance(value, str):
        try:
            return dt.date.fromisoformat(value[:10]).isoformat()
        except ValueError:
            pass
    return None


def claude_candidate(record, context, drops):
    entrypoint = record.get('entrypoint')
    if isinstance(entrypoint, str) and not record.get('isSidechain'):
        if entrypoint != 'cli' or 'entrypoint' not in context:
            context['entrypoint'] = entrypoint
    entrypoint = context.get('entrypoint')
    if record.get('type') == 'attachment':
        attachment = record.get('attachment')
        if isinstance(attachment, dict) and str(attachment.get('type', '')).startswith('hook'):
            drops['hook_output'] += 1
    if record.get('type') != 'user':
        return None
    message = record.get('message')
    if not isinstance(message, dict) or message.get('role') != 'user':
        return None
    origin = record.get('origin')
    origin = origin.get('kind') if isinstance(origin, dict) else origin
    turn = record.get('turnOrigin')
    prompt = record.get('promptSource')
    if record.get('isSidechain'):
        reason = 'sidechain'
    elif record.get('isCompactSummary'):
        reason = 'compaction'
    elif record.get('isHookOutput'):
        reason = 'hook_output'
    elif record.get('isMeta'):
        reason = 'meta'
    elif entrypoint != 'cli':
        reason = 'headless' if entrypoint else 'unknown_session'
    elif record.get('toolUseResult') is not None or record.get('sourceToolAssistantUUID'):
        reason = 'tool_result'
    elif (prompt is not None and (not isinstance(prompt, str) or prompt not in HUMAN_PROMPTS)
          or any(label not in (None, 'human') for label in (origin, turn))):
        reason = 'nonhuman'
    elif prompt not in HUMAN_PROMPTS and 'human' not in (origin, turn):
        # Older user blocks may still carry explicit injected block types.
        content = message.get('content')
        if isinstance(content, list):
            content_text(content, drops)
        reason = 'unknown_author'
    else:
        return content_text(message.get('content'), drops)
    drops[reason] += 1
    return None


def codex_candidate(record, context, drops):
    kind = record.get('type')
    payload = record.get('payload')
    if not isinstance(payload, dict):
        return None
    if kind == 'session_meta':
        source, originator = payload.get('source'), payload.get('originator')
        if isinstance(originator, str) and HEADLESS_ORIGINATOR.search(originator):
            interactive = False
        elif source is not None:
            interactive = isinstance(source, str) and source.lower() in INTERACTIVE_CODEX
        else:
            interactive = isinstance(originator, str) and originator.lower() in INTERACTIVE_ORIGINATORS
        context.update(interactive=interactive, noninteractive_turn=False)
    if kind == 'event_msg' and payload.get('type') == 'task_started':
        attribution = payload.get('turn_attribution')
        if isinstance(attribution, dict):
            trigger = attribution.get('turn_trigger')
            context['noninteractive_turn'] = (
                isinstance(trigger, str) and trigger.lower() in NONINTERACTIVE_TRIGGERS
                or bool(attribution.get('initiating_agent_path'))
            )
        else:
            context['noninteractive_turn'] = False
    metadata = record.get('metadata')
    if kind == 'response_item' and payload.get('type') == 'message' and payload.get('role') == 'user':
        content = payload.get('content')
    elif kind == 'event_msg' and payload.get('type') == 'item_completed':
        item = payload.get('item')
        if not isinstance(item, dict) or item.get('type') != 'UserMessage':
            return None
        payload, content = item, item.get('content')
    elif kind == 'event_msg' and payload.get('type') == 'user_message':
        content = payload.get('message')
    else:
        return None
    passthrough = payload.get('internal_chat_message_metadata_passthrough')
    if 'interactive' not in context:
        reason = 'unknown_session'
    elif not context['interactive'] or context.get('noninteractive_turn'):
        reason = 'headless'
    elif isinstance(metadata, dict) and metadata.get('client_authored') is False:
        reason = 'nonhuman'
    else:
        items = passthrough.get('content_item_metadata') if isinstance(passthrough, dict) else None
        return content_text(content, drops, items if isinstance(items, list) else ())
    drops[reason] += 1
    return None


def json_record(raw, drops):
    try:
        record = json.loads(raw)
        if isinstance(record, dict):
            return record
    except (ValueError, RecursionError):
        pass
    drops['malformed_record'] += 1
    return {}


def source_lines(stream, size, cursor, drops, allow_final_line=False):
    while stream.tell() < size:
        limit = min(MAX_RECORD_BYTES, size - stream.tell())
        raw = stream.readline(limit)
        if not raw:
            break
        if len(raw) == MAX_RECORD_BYTES and not raw.endswith(b'\n'):
            while raw and not raw.endswith(b'\n') and stream.tell() < size:
                raw = stream.readline(min(MAX_RECORD_BYTES, size - stream.tell()))
            if not raw.endswith(b'\n'):
                break
            drops['oversize_record'] += 1
        elif not raw.endswith(b'\n') and not allow_final_line:
            break
        else:
            yield cursor['line'] + 1, raw
        cursor['line'] += 1
        cursor['offset'] = stream.tell()


def transcript_messages(lines, name, cursor, candidate, drops):
    for number, raw in lines:
        item = json_record(raw, drops)
        text = candidate(item, cursor['context'], drops)
        if text is not None:
            date = calendar_date(item.get('timestamp'))
            if date:
                yield text, date, f'{name}:{number}'
            else:
                drops['missing_date'] += 1


WA_STAMP = re.compile(
    r'^(?:\[(?P<bracket>[^\]]+)\]\s*|(?P<dash>\d[^\n]*?)\s+-\s+)(?P<body>.*)$'
)
WA_DATE = re.compile(
    r'^(\d{1,4})[/.-](\d{1,2})[/.-](\d{1,4}),?\s+'
    r'(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(AM|PM)?$', re.I
)
TG_DATE = re.compile(r'^(\d{1,2}\.\d{1,2}\.\d{4}\s+\d{2}:\d{2}:\d{2})\b')
DIRECTION_MARKS = dict.fromkeys(map(ord, '\ufeff\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069'))
MEDIA_OMITTED = {
    '<media omitted>', 'media omitted', '<mídia oculta>', '<mídia omitida>',
    '<ficheiro multimédia omitido>', 'this message was deleted', 'esta mensagem foi apagada',
}


def whatsapp_date(stamp, order):
    match = WA_DATE.fullmatch(stamp.strip())
    if not match:
        return None
    first, second, third, hour, minute, seconds, period = match.groups()
    if len(first) == 4:
        year, month, day = map(int, (first, second, third))
    else:
        day, month, year = map(int, (first, second, third))
        if order == 'mdy':
            day, month = month, day
        if len(third) == 2:
            year += 2000
    hour = int(hour)
    if period:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if period.upper() == 'PM' else 0)
    try:
        return dt.datetime(year, month, day, hour, int(minute), int(seconds or '0'))
    except ValueError:
        return None


def whatsapp_messages(lines, name, author, order, drops):
    active = None
    prefix = author + ':'
    for number, raw in lines:
        try:
            line = raw.decode('utf-8').translate(DIRECTION_MARKS).rstrip('\r\n')
        except UnicodeDecodeError:
            if active:
                yield active[0], '\n'.join(active[1]), active[2]
                active = None
            drops['malformed_record'] += 1
            yield None, None, None
            continue
        match = WA_STAMP.match(line)
        if not match:
            if active:
                active[1].append(line)
            continue
        stamp = whatsapp_date(match['bracket'] or match['dash'], order)
        if not stamp:
            # A timestamp-shaped but invalid header still breaks author continuity.
            if not re.match(r'^\d{1,4}[/.-]\d', match['bracket'] or match['dash']):
                if active:
                    active[1].append(line)
                continue
            drops['chat_bad_date'] += 1
        if active:
            yield active[0], '\n'.join(active[1]), active[2]
            active = None
        message = match['body'].lstrip()
        own = message.startswith(prefix) and message[len(prefix):len(prefix) + 1] in (' ', '\t')
        body = message[len(prefix):].strip()
        if stamp and own and body.casefold() not in MEDIA_OMITTED:
            active = stamp, [body], f'{name}:{number}'
        else:
            if stamp:
                drops['chat_placeholder' if own else 'chat_other_author'] += 1
            yield None, None, None
    if active:
        yield active[0], '\n'.join(active[1]), active[2]


class TelegramExport(HTMLParser):
    """Parse Telegram Desktop message divs, including joined messages and inline text."""
    def __init__(self, name, author, drops):
        super().__init__()
        self.name = name
        self.author = author
        self.drops = drops
        self.depth = 0
        self.message = None
        self.capture = None
        self.ignored_depth = None
        self.previous_sender = None
        self.finished = []

    def handle_starttag(self, tag, attrs):
        if tag == 'br' and self.capture and self.capture[1] == 'text':
            self.message['text'].append('\n')
        if tag != 'div':
            return
        self.depth += 1
        attrs = dict(attrs)
        classes = set((attrs.get('class') or '').split())
        if self.message is None:
            if not ('message' in classes and ('default' in classes or 'service' in classes)):
                return
            self.message = {
                'depth': self.depth, 'line': self.getpos()[0], 'date': '',
                'service': 'service' in classes, 'joined': 'joined' in classes,
                'sender': [], 'text': [],
            }
        elif self.ignored_depth is None:
            if classes & {'forwarded', 'reply_to', 'media_wrap', 'reactions'}:
                self.ignored_depth = self.depth
            elif 'date' in classes and attrs.get('title'):
                self.message['date'] = attrs['title']
            elif self.capture is None and classes & {'from_name', 'text'}:
                self.capture = self.depth, 'sender' if 'from_name' in classes else 'text'

    def handle_endtag(self, tag):
        if tag != 'div':
            return
        if self.capture and self.capture[0] == self.depth:
            self.capture = None
        if self.ignored_depth == self.depth:
            self.ignored_depth = None
        if self.message and self.message['depth'] == self.depth:
            self.finish_message()
        self.depth = max(0, self.depth - 1)

    def handle_data(self, data):
        if self.capture and self.ignored_depth is None:
            self.message[self.capture[1]].append(data)

    def finish_message(self):
        message, self.message = self.message, None
        sender = ''.join(message['sender']).strip()
        if not sender and message['joined']:
            sender = self.previous_sender
        self.previous_sender = sender if not message['service'] else None
        text = ''.join(message['text']).strip()
        match = TG_DATE.match(message['date'])
        if message['service'] or sender != self.author:
            self.drops['chat_other_author'] += 1
        elif not text:
            self.drops['chat_placeholder'] += 1
        elif not match:
            self.drops['chat_bad_date'] += 1
        else:
            try:
                stamp = dt.datetime.strptime(match[1], '%d.%m.%Y %H:%M:%S')
            except ValueError:
                self.drops['chat_bad_date'] += 1
            else:
                self.finished.append((stamp, text, f"{self.name}:{message['line']}"))
                return
        self.finished.append((None, None, None))

    def messages(self, stream):
        for raw in stream:
            self.feed(raw.decode('utf-8-sig'))
            yield from self.finished
            self.finished.clear()
        self.close()
        yield from self.finished


def grouped_messages(messages):
    first = last = ref = None
    parts = []
    for stamp, text, where in messages:
        if parts and (stamp is None or not dt.timedelta(0) <= stamp - last <= dt.timedelta(minutes=4)):
            yield '\n'.join(parts), first.date().isoformat(), ref
            parts.clear()
        if stamp is not None:
            if not parts:
                first, ref = stamp, where
            parts.append(text)
            last = stamp
    if parts:
        yield '\n'.join(parts), first.date().isoformat(), ref


def chat_snapshot(path, stream, settings, drops):
    if path.suffix.lower() == '.zip':
        try:
            with zipfile.ZipFile(stream) as archive:
                for member in sorted(archive.infolist(), key=lambda item: item.filename):
                    if member.is_dir() or PurePosixPath(member.filename).suffix.lower() != '.txt':
                        continue
                    with archive.open(member) as exported:
                        messages = whatsapp_messages(
                            enumerate(exported, 1), PurePosixPath(member.filename).name,
                            settings.whatsapp_author, settings.whatsapp_date_order, drops,
                        )
                        yield from grouped_messages(messages)
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError):
            raise HarvestError('cannot read WhatsApp ZIP export') from None
    else:
        parser = TelegramExport(path.name, settings.telegram_author, drops)
        yield from grouped_messages(parser.messages(stream))


def files_under(root, pattern, codex=False):
    if codex and '.codex-clean' in root.absolute().parts:
        return
    root = root.resolve()
    for path in sorted(root.glob(pattern)):
        resolved = path.resolve()
        if (resolved.is_relative_to(root) and path.is_file()
                and not (codex and ('.codex-clean' in path.parts or '.codex-clean' in resolved.parts))):
            yield path


def sources(args):
    for path in files_under(args.claude_dir, '*/*.jsonl'):
        yield 'claude-prompt', path
    for path in files_under(args.codex_dir, '**/rollout-*.jsonl', codex=True):
        yield 'codex-prompt', path
    if args.whatsapp_dir:
        for path in files_under(args.whatsapp_dir, '*'):
            if path.suffix.lower() in ('.txt', '.zip'):
                yield 'whatsapp', path
    if args.telegram_dir:
        for path in files_under(args.telegram_dir, 'ChatExport_*/messages*.html'):
            yield 'telegram', path


def file_stamp(stat):
    return [stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns]


def anchors(stream, offset):
    """Sample both ends of the consumed prefix to spot an in-place truncate/regrow."""
    stream.seek(0)
    head = stream.read(min(offset, ANCHOR_BYTES))
    stream.seek(max(0, offset - ANCHOR_BYTES))
    tail = stream.read(min(offset, ANCHOR_BYTES))
    return digest(head), digest(tail)


def scan_file(source, path, files, args, drops):
    key = source + ':' + str(path)
    try:
        stream = path.open('rb')
    except FileNotFoundError:
        # A transcript can be rotated between discovery and open.
        return
    with stream:
        stamp = file_stamp(os.fstat(stream.fileno()))
        previous = files.get(key, {})
        options = None
        if source == 'whatsapp':
            options = digest((args.whatsapp_author + '\n' + args.whatsapp_date_order).encode('utf-8'))
        elif source == 'telegram':
            options = digest(args.telegram_author.encode('utf-8'))
        if previous.get('options') != options:
            previous = {}
        if previous.get('stamp') == stamp:
            return
        cursor = {'stamp': stamp, 'offset': 0, 'line': 0, 'context': {}, 'options': options}
        candidate = {'claude-prompt': claude_candidate, 'codex-prompt': codex_candidate}.get(source)
        plain_chat = source == 'whatsapp' and path.suffix.lower() == '.txt'
        if candidate or plain_chat:
            old_offset = previous.get('offset', 0)
            if (previous.get('stamp', [])[:2] == stamp[:2] and 0 < old_offset < stamp[2]
                    and previous.get('anchors') == list(anchors(stream, old_offset))
                    and os.pread(stream.fileno(), 1, old_offset - 1) == b'\n'):
                cursor.update(offset=old_offset, line=previous['line'], context=previous['context'])
            stream.seek(cursor['offset'])
            lines = source_lines(stream, stamp[2], cursor, drops, allow_final_line=plain_chat)
            if candidate:
                yield from transcript_messages(lines, path.name, cursor, candidate, drops)
            else:
                messages = whatsapp_messages(lines, path.name, args.whatsapp_author, args.whatsapp_date_order, drops)
                yield from grouped_messages(messages)
            cursor['anchors'] = list(anchors(stream, cursor['offset']))
        else:
            # Chat exports are snapshots. Reparse changed exports to recover whole groups.
            yield from chat_snapshot(path, stream, args, drops)
            cursor['offset'] = stamp[2]
        files[key] = cursor


@contextmanager
def locked(path):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def load_state(path):
    try:
        with path.open(encoding='utf-8') as stream:
            state = json.load(stream)
    except FileNotFoundError:
        return {'files': {}, 'emitted': [], 'drops': {}}
    if (not isinstance(state, dict) or not isinstance(state.get('files'), dict)
            or not isinstance(state.get('emitted'), list) or not isinstance(state.get('drops'), dict)):
        raise HarvestError('invalid state file')
    return state


def save_state(path, state):
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(state, stream, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            # Only this invocation's temporary file can remain after an interrupted save.
            temporary.unlink(missing_ok=True)


def bank_rows(path, missing=False):
    try:
        stream = path.open('rb')
    except FileNotFoundError:
        if missing:
            return
        raise
    with stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_SH)
        for line, raw in enumerate(stream, 1):
            if not raw.strip():
                continue
            try:
                row = json.loads(raw)
                if isinstance(row, dict) and isinstance(row.get('text'), str):
                    yield row
                    continue
            except (ValueError, RecursionError):
                pass
            raise HarvestError(f'invalid JSONL bank row at line {line}')


def configured_bank_paths():
    configured = os.environ.get('RH_VOICE_BANKS')
    if not configured:
        return []
    spec = Path(configured).expanduser()
    entries = json.loads(spec.read_text(encoding='utf-8'))
    if not isinstance(entries, dict):
        raise HarvestError('invalid RH_VOICE_BANKS manifest')
    paths = set()
    for entry in entries.values():
        if not isinstance(entry, dict) or not isinstance(entry.get('path'), str) or not entry['path']:
            raise HarvestError('invalid RH_VOICE_BANKS entry')
        paths.add((spec.parent / Path(entry['path']).expanduser()).resolve())
    return sorted(paths)


@contextmanager
def append_bank(path):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_APPEND | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'a+b') as stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        # Preserve the bytes and physical line number of a valid final row missing its newline.
        stream.seek(0, os.SEEK_END)
        needs_newline = stream.tell() > 0 and os.pread(stream.fileno(), 1, stream.tell() - 1) != b'\n'

        def append(row):
            nonlocal needs_newline
            encoded = (json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8')
            stream.write((b'\n' if needs_newline else b'') + encoded)
            needs_newline = False

        yield append
        stream.flush()
        os.fsync(stream.fileno())


def extract_rows(messages, source, fix, seen, emitted, drops):
    for text, date, ref in messages:
        text = text.strip()
        if source.endswith('-prompt'):
            text = strip_markup(text, drops).strip()
        if not text:
            drops['empty'] += 1
            continue
        if text.casefold().startswith('this session is being continued'):
            drops['compaction'] += 1
            continue
        if AGENT_MARKER.search(text):
            drops['agent_marker'] += 1
            continue
        reason = looks_structured(text)
        if reason:
            drops[reason] += 1
            continue
        if source.endswith('-prompt'):
            text = fix(text)
        text = ' '.join(text.split())
        for part in snippets(text, drops):
            hashed = text_hash(part)
            if hashed in seen:
                drops['duplicate'] += 1
                continue
            seen.add(hashed)
            emitted.add(hashed)
            yield {'text': part, 'lang': language(part), 'source': source,
                   'audience': SOURCE_AUDIENCE[source], 'register': SOURCE_REGISTER[source], 'date': date, 'ref': ref}


def extract(args):
    state_path = args.since_state / 'state.json'
    output = args.out.absolute()
    inputs = list(sources(args))
    existing = configured_bank_paths()
    reserved = [path for _, path in inputs] + existing + [
        state_path, args.since_state / 'extract.lock', args.wispr_added, args.wispr_fixes,
    ]
    if os.environ.get('RH_VOICE_BANKS'):
        reserved.append(Path(os.environ['RH_VOICE_BANKS']).expanduser())
    if any(output.resolve() == path.resolve() or
           (output.exists() and path.exists() and output.samefile(path)) for path in reserved):
        raise HarvestError('extract output must be a separate spool file')
    fix = wispr_fixer(args.wispr_added, args.wispr_fixes)
    drops = Counter()
    with locked(args.since_state / 'extract.lock'), locked(output.with_name(output.name + '.lock')):
        state = load_state(state_path)
        emitted = set(state['emitted'])
        seen = emitted.copy()
        for bank in [*existing, output]:
            seen.update(text_hash(row['text']) for row in bank_rows(bank, missing=True))
        count = 0
        with append_bank(output) as append:
            for source, path in inputs:
                messages = scan_file(source, path, state['files'], args, drops)
                for row in extract_rows(messages, source, fix, seen, emitted, drops):
                    append(row)
                    count += 1
        state.update(emitted=sorted(emitted), drops=dict(drops))
        save_state(state_path, state)
    return {'emitted': count, 'drops': dict(drops)}


def bank_name(row):
    source, lang = row.get('source'), row.get('lang')
    if (not isinstance(source, str) or source not in SOURCE_REGISTER or lang not in ('en', 'pt')
            or row.get('register') != SOURCE_REGISTER[source] or not row['text'].strip()
            or calendar_date(row.get('date')) != row.get('date') or not row.get('date')
            or not isinstance(row.get('ref'), str) or not row['ref']):
        raise HarvestError('invalid harvest row in merge input')
    prefix = 'spoken' if SOURCE_REGISTER[source] == 'spoken' else 'chat'
    return f'{prefix}_{lang}'


def merge(args):
    banks = {name: args.bank_dir / f'{name}.jsonl' for name in BANK_NAMES}
    with locked(args.bank_dir / '.merge.lock'):
        seen = {text_hash(row['text']) for path in banks.values() for row in bank_rows(path, missing=True)}
        pending = {name: [] for name in BANK_NAMES}
        duplicates = 0
        for path in args.inputs:
            for row in bank_rows(path):
                name = bank_name(row)
                hashed = text_hash(row['text'])
                if hashed in seen:
                    duplicates += 1
                else:
                    seen.add(hashed)
                    pending[name].append({key: row[key] for key in ROW_KEYS})
        for name, path in banks.items():
            with append_bank(path) as append:
                for row in sorted(pending[name], key=lambda item: item['date']):
                    append(row)
    return {'appended': sum(map(len, pending.values())), 'duplicates': duplicates}


def stats(args):
    counts = {key: Counter() for key in ('source', 'lang', 'register')}
    total = 0
    with locked(args.bank_dir / '.merge.lock'):
        for name in BANK_NAMES:
            prefix, lang = name.split('_')
            for row in bank_rows(args.bank_dir / f'{name}.jsonl', missing=True):
                source = row.get('source')
                register = SOURCE_REGISTER.get(source) if isinstance(source, str) else None
                counts['source'][source if register else 'unknown'] += 1
                counts['register']['spoken' if prefix == 'spoken' else 'written'] += 1
                counts['lang'][lang] += 1
                total += 1
    state = load_state(args.since_state / 'state.json')
    return {'total': total, **counts, 'drops': state['drops']}


def user_path(value):
    return Path(value).expanduser()


def parser():
    cli = argparse.ArgumentParser(prog='voice-harvest', description=__doc__)
    commands = cli.add_subparsers(dest='command', required=True)
    read = commands.add_parser('extract', help='append new rows to a private JSONL spool')
    read.add_argument('--out', type=user_path, required=True)
    read.add_argument('--claude-dir', type=user_path, default='~/.claude/projects')
    read.add_argument('--codex-dir', type=user_path, default='~/.codex/sessions')
    read.add_argument('--wispr-added', type=user_path, default='~/.local/state/wispr/added.txt')
    read.add_argument('--wispr-fixes', type=user_path, default='~/.config/voice-harvest/wispr-fixes.tsv')
    read.add_argument('--whatsapp-dir', type=user_path, help='directory of .txt and .zip exports')
    read.add_argument('--whatsapp-author')
    read.add_argument('--whatsapp-date-order', choices=('dmy', 'mdy'), default='dmy')
    read.add_argument('--telegram-dir', type=user_path, help='parent directory of ChatExport_* folders')
    read.add_argument('--telegram-author')
    write = commands.add_parser('merge', help='append deduplicated spool rows to the four banks')
    write.add_argument('inputs', metavar='FILE.jsonl', type=user_path, nargs='+')
    count = commands.add_parser('stats', help='report bank counts and last extraction drops')
    for command in (write, count):
        command.add_argument('--bank-dir', type=user_path, required=True)
    for command in (read, count):
        command.add_argument('--since-state', type=user_path, default='~/.local/state/voice-harvest')
    read.set_defaults(run=extract)
    write.set_defaults(run=merge)
    count.set_defaults(run=stats)
    return cli


def main(argv=None):
    cli = parser()
    args = cli.parse_args(argv)
    if args.command == 'extract':
        for service in ('whatsapp', 'telegram'):
            directory = getattr(args, service + '_dir')
            author = getattr(args, service + '_author')
            if bool(directory) != bool(author):
                cli.error(f'provide --{service}-dir and --{service}-author together')
            if directory and not directory.is_dir():
                cli.error(f'--{service}-dir is not a directory')
    previous_umask = os.umask(0o077)
    try:
        result = args.run(args)
    except HarvestError as error:
        print(f'voice-harvest: {error}', file=sys.stderr)
        return 1
    except (OSError, ValueError, RecursionError) as error:
        # Exceptions may contain paths or excerpts from private files.
        print(f'voice-harvest: {type(error).__name__} while running {args.command} '
              f'(errno {getattr(error, "errno", None)})', file=sys.stderr)
        return 1
    finally:
        os.umask(previous_umask)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
