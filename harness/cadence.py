"""CADENCE.toml reading and lane enumeration; `rh lanes upstream`.

11-30 cull: the liveness check is gone (delivery evidence, public GitHub activity, WARN/STALLED statuses, the
lint failure, the alerts and `rh lanes cadence`). The one outcome number is harness/tools/published/published.py.
What stays: load() validates CADENCE.toml (sweep reads window_closes from it) and lanes() lists lanes.
"""
import datetime as dt
import json
import math
from pathlib import Path
import re

UTC = dt.timezone.utc
NAME = re.compile(r'[a-z0-9][a-z0-9_-]*')
FIELDS = frozenset(('deliverable', 'every_hours', 'warn_hours', 'window_opens',
                    'window_closes', 'evidence_root', 'evidence_globs',
                    'evidence_jsonl', 'timestamp_field', 'success_field', 'owner_session'))


def stamp(value):
    if not isinstance(value, str):
        raise ValueError('timestamp must be an ISO UTC string')
    result = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None or result.utcoffset() != dt.timedelta(0):
        raise ValueError('timestamp must be ISO UTC')
    return result.astimezone(UTC)


def text_field(value):
    return (isinstance(value, str) and bool(value.strip())
            and len(value) <= 160 and all(c.isprintable() for c in value))


def load(lane, rh):
    cfg = rh.config(lane / 'CADENCE.toml')
    if set(cfg) - FIELDS:
        raise ValueError('unknown CADENCE field')
    for key in ('deliverable', 'owner_session'):
        if not text_field(cfg.get(key)):
            raise ValueError('invalid ' + key)
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}', cfg['owner_session']):
        raise ValueError('invalid owner_session')
    every = cfg.get('every_hours')
    if type(every) not in (int, float) or not math.isfinite(every) or every <= 0:
        raise ValueError('invalid every_hours')
    cfg.setdefault('warn_hours', every * .7)
    warn = cfg['warn_hours']
    if type(warn) not in (int, float) or not math.isfinite(warn) or not 0 <= warn < every:
        raise ValueError('invalid warn_hours')
    for key in ('window_opens', 'window_closes'):
        if key in cfg:
            stamp(cfg[key])
    if ('window_opens' in cfg and 'window_closes' in cfg
            and stamp(cfg['window_opens']) >= stamp(cfg['window_closes'])):
        raise ValueError('invalid window order')
    patterns = cfg.get('evidence_globs')
    if patterns is None and 'evidence_jsonl' in cfg:
        patterns = cfg['evidence_globs'] = []
    if (not isinstance(patterns, list) or (not patterns and 'evidence_jsonl' not in cfg)
            or any(not isinstance(p, str) or not p.strip() or '\0' in p for p in patterns)):
        raise ValueError('evidence_globs must be a path array (or configure evidence_jsonl)')
    if 'evidence_root' in cfg and (not isinstance(cfg['evidence_root'], str)
                                   or not cfg['evidence_root'].strip() or '\0' in cfg['evidence_root']):
        raise ValueError('invalid evidence_root')
    if 'evidence_jsonl' in cfg:
        for key in ('evidence_jsonl', 'timestamp_field'):
            if not isinstance(cfg.get(key), str) or not cfg[key].strip() or '\0' in cfg[key]:
                raise ValueError('invalid ' + key)
        if 'success_field' in cfg and not text_field(cfg['success_field']):
            raise ValueError('invalid success_field')
    elif 'timestamp_field' in cfg or 'success_field' in cfg:
        raise ValueError('timestamp_field and success_field require evidence_jsonl')
    return cfg


def lanes(root, name=None):
    from lane_paths import lane_dirs, resolve_lane
    if name is not None:
        return [root.expanduser() / 'lanes' / resolve_lane(root, name)]
    return list(lane_dirs(root))


def arguments(sub):
    actions = sub.add_parser('lanes', help='lane upstream status').add_subparsers(dest='action', required=True)
    up = actions.add_parser('upstream', help="what each lane's upstream repo has merged (lanes with UPSTREAM.json)")
    up.add_argument('--lane', help='limit to one lane')
    up.add_argument('--refresh', action='store_true', help='fetch the PR list with gh first (network)')
    up.add_argument('--json', action='store_true', help='machine-readable array')


def upstream_main(root, args):
    import upstream
    rows = []
    for lane in lanes(root, args.lane):
        if upstream.config(lane) is None:
            continue
        if args.refresh:
            upstream.refresh(lane)
        s = upstream.summary(lane)
        rows.append(dict(s or {}, lane=lane.name, missing=s is None))
    if args.json:
        print(json.dumps(rows, indent=2, sort_keys=True))
    for row in [] if args.json else rows:
        print('{}: {}'.format(row['lane'], 'no PR list yet; run with --refresh' if row['missing']
                              else upstream.line(row)))
    return 0


def main(root, args, rh):
    return upstream_main(root, args)
