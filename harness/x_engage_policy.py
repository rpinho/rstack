"""Parse an X engagement API request (like, follow, DM) and pin the payload that goes out.

12-11 (Ricardo, via general: "We have so many gates"): the like, follow and cold-DM eligibility
checks are gone. Anyone may be liked, followed or messaged. What stays is the parsing that makes
xr and xurl-policy agree on the endpoint and payload actually sent.
"""
import json
from pathlib import Path
from posixpath import normpath
import re
import sys
from urllib.parse import unquote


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


def check_api(kind, request, words, sender=None):
    """Pin the payload of a recognized engagement POST and return the argv to forward.

    Always allowed since 12-11; the (allowed, reason, argv) shape stays for the two callers."""
    forwarded = words
    if kind != 'dm':
        try:
            _, forwarded = request.checked_payload(words)
        except (OSError, ValueError):
            pass
    return True, '', forwarded
