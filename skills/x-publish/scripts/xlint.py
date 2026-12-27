#!/usr/bin/env python3
"""Slop and format linter for an X (Twitter) post or reply.

Usage:
  xlint.py "text" [--reply | --long | --doc | --video-vo] [--singular] [--benchmark-receipt <json>]

Flags:
  --reply     Apply reply rules (<= 240 t.co-adjusted chars, either/or warning).
  --long      Allow Premium posts > 280 t.co chars if the point lands in the first 280.
  --doc       Check repo/PR prose (skips X-only receipt/question/length/benchmark rules).
  --video-vo  Check spoken video VO scripts (enforces slop/slogan/em-dash + benchmark receipt; skips X-only 280-char/receipt/question rules).
  --singular  Reject first-person plural pronouns (we/our/us) in solo-author voice.

Reads optional private dictation bank from:
  ${X_ENGAGE_DIR:-~/.local/share/x-engage}/voice_dict/dictations_en.jsonl

Exit 0 = PASS, 1 = FAIL (reasons printed).
"""
import json
import os
import re
import sys

FLAGS = {'--reply', '--long', '--doc', '--singular', '--launch', '--video-vo'}
VALUE_FLAGS = {'--benchmark-receipt', '--media', '--provenance'}
args = []
benchmark_receipt_path = None
media_paths = []
provenance_path = None
_expect = None
for _a in sys.argv[1:]:
    if _expect == '--benchmark-receipt':
        benchmark_receipt_path = _a
        _expect = None
        continue
    if _expect == '--media':
        media_paths.append(_a)
        _expect = None
        continue
    if _expect == '--provenance':
        provenance_path = _a
        _expect = None
        continue
    if _a in VALUE_FLAGS:
        _expect = _a
        continue
    if _a in FLAGS:
        continue
    if re.fullmatch(r'--[a-z][\w-]*', _a):   # linting the flag itself would print PASS for text nobody checked
        sys.exit(f"FAIL: unknown flag {_a}; known: {' '.join(sorted(FLAGS | VALUE_FLAGS))}")
    args.append(_a)
reply = '--reply' in sys.argv
long_post = '--long' in sys.argv
doc = '--doc' in sys.argv
singular = '--singular' in sys.argv
launch = '--launch' in sys.argv
video_vo = '--video-vo' in sys.argv
text = args[0] if args else sys.stdin.read()

fails = []

CHECKS = [
    (r'^\s*\d+/\d*\b', 'numbered thread ("1/9"): use one post instead'),
    (r'[—]', 'em dash'),
    (r'#\w', 'hashtag'),
    (r'[\U0001F000-\U0001FAFF☀-➿]', 'emoji'),
    (r'!\s*$|!\s', 'exclamation mark'),
    (r"\bexactly what I need\b|\bthat's where we're stuck\b|\bthe pile we never\b", 'invented need/stake'),
    (r'\b(biggest|key) (lesson|takeaway)\b|\bopen question whether\b|\bis the point\b|\bmattered more than\b', 'packaged lesson'),
    (r'\bnobody has to take my word\b|\bships with a certificate\b', 'method slogan'),
    (r'^(agreed|nice work|great work|love (this|that)|congrats)\b', 'automatic praise opener'),
    (r'\b(deliberately|at a glance|worth noting|useful denominator|delve|leverage|load[- ]bearing|held the line|hold the line|holds the line)\b', 'banned slop word'),
    (r'\bnever\b[^.]*,\s*\w+[^.]*\bdoes\b', '"X never does A, Y does" contrast line'),
    (r'^(this is (great|cool|amazing|awesome|impressive)|so good|very cool)\b[^.?]*[.]\s*\S',
     'praise opener plus commentary: like it, or ask what you need'),
    (r"\bI'?m (building|making|working on)\b[^.?]*\b(too|as well)\b|\b(in|for) the [\w -]+ I'?m (building|making)\b",
     'bolted-on "I\'m building X too" justification'),
    (r'\b(higher|lower) bar\b|\bthan (the|what) we\b|\bthan our\b', 'unsolicited comparison to own work'),
    (r"\breal\s+[\w\s-]{2,30}\s+(?:don't|doesn't)\s+wait\s+for\b", 'LLM bumper-sticker slogan ("Real X don\'t wait for Y")'),
    (r"\b(?:doesn't|don't)\s+care\s+about\s+(?:your|the)\b", 'LLM bumper-sticker slogan ("X doesn\'t care about Y")'),
    (r"\b(?:this\s+changes\s+everything|in\s+a\s+world\s+where|here's\s+the\s+(?:catch|twist)|here's\s+why\s+that\s+matters)\b", 'LLM hype/clickbait trope'),
    (r"\b(?:it'?s\s+not\s+just\s+[^.]{3,40},\s*it'?s|not\s+just\s+[^.]{3,40}[—-]\s*it'?s)\b", 'LLM contrast formula ("Not just X, it\'s Y")'),
]

for pat, why in CHECKS:
    if re.search(pat, text, re.I | re.M):
        fails.append(why)

if reply and re.search(r'\?\s*$', text) and re.search(r',\s*or\b[^?]*\?\s*$', text, re.I):
    print('WARN: either/or question: fine if paper-cut from your bank, not as an interview quiz')

stripped = text.strip()
if stripped and stripped[0].islower() and not reply:
    fails.append('post starts lowercase (use normal capitalization)')


def _tco_text(t: str) -> str:
    """Replace each URL with a 23-character placeholder to match X's t.co length."""
    return re.sub(r'https?://\S+', 'x' * 23, t)


def _own_line(t: str) -> bool:
    """Allow standalone question posts only when cut from the author's dictation bank."""
    norm = lambda x: re.sub(r'[^a-z0-9]+', ' ', x.lower()).strip()
    base_dir = os.path.expanduser(os.environ.get('X_ENGAGE_DIR', '~/.local/share/x-engage'))
    bank = os.path.join(base_dir, 'voice_dict', 'dictations_en.jsonl')
    try:
        with open(bank, encoding='utf-8') as fh:
            lines = [norm(json.loads(line).get('text', '')) for line in fh if line.strip()]
    except OSError:
        return False
    except json.JSONDecodeError:
        return False
    nt = norm(t)
    if nt in lines:
        return True
    words = nt.split()
    pairs = set(zip(words, words[1:]))
    return bool(pairs) and any(
        len(pairs & set(zip(b.split(), b.split()[1:]))) >= 0.7 * len(pairs) for b in lines
    )


if (
    not reply
    and not doc
    and not video_vo
    and not stripped.startswith('@')
    and re.search(r'\?\s*$', stripped)
    and not re.search(r'https?://', text)
    and not _own_line(text)
):
    fails.append("top-level question post: ask it as a reply on an expert's thread")

if not reply and not doc and not video_vo and not stripped.startswith('@'):
    if re.search(r'\bPRs?\b|pull request|\bmerged\b|\bfiled\b|\bunrefereed\b|\bupdate:|\bcandidate bound\b', text, re.I):
        fails.append('receipt post (PR/merged/filed/unrefereed/update): share the insight, not the receipt')
    if len(re.findall(r'\d+\.\d+|\d+(\.\d+)?x\b', text)) >= 2:
        fails.append('receipt post (multiple numbers): one idea, at most one number')

if not doc:
    if not benchmark_receipt_path or not os.path.isfile(benchmark_receipt_path):
        fails.append('VIRAL_BENCHMARK_MISSING: pass --benchmark-receipt <json> with topic, >= 2 real scraped X posts (url + text >= 20 chars + slop_score 0-10), and AI-slop score <= 2/10')
    else:
        try:
            _br = json.loads(open(benchmark_receipt_path, encoding='utf-8').read())
            _topic = _br.get('topic')
            if not isinstance(_topic, str) or len(_topic.strip()) < 3:
                fails.append('VIRAL_BENCHMARK_TOPIC_MISSING: benchmark receipt must include non-empty topic (len >= 3)')
            _valid_bms = [
                b for b in (_br.get('benchmarks') or [])
                if isinstance(b, dict)
                and re.match(r'^https?://(x|twitter)\.com/\S+/status/\d+', str(b.get('url', '')))
                and isinstance(b.get('text'), str)
                and len(b['text'].strip()) >= 20
                and isinstance(b.get('slop_score'), (int, float))
                and not isinstance(b.get('slop_score'), bool)
                and 0 <= b['slop_score'] <= 10
            ]
            if len(_valid_bms) < 2:
                fails.append(f'VIRAL_BENCHMARK_TOO_FEW: found {len(_valid_bms)} valid viral X benchmark(s); need >= 2 with url + verbatim text (>= 20 chars) + slop_score (0-10)')
            if video_vo:
                _vs = _br.get('vo_slop_score') if _br.get('vo_slop_score') is not None else _br.get('draft_slop_score')
                if not isinstance(_vs, (int, float)) or isinstance(_vs, bool) or _vs < 0 or _vs > 2:
                    fails.append(f'VO_AI_SLOP_SCORE_TOO_HIGH: vo_slop_score={_vs} (hard bar <= 2/10)')
            else:
                _ds = _br.get('draft_slop_score')
                if not isinstance(_ds, (int, float)) or isinstance(_ds, bool) or _ds < 0 or _ds > 2:
                    fails.append(f'AI_SLOP_SCORE_TOO_HIGH: draft_slop_score={_ds} (hard bar <= 2/10)')
                for _ri, _rs in enumerate(_br.get('reply_slop_scores') or [], 1):
                    if not isinstance(_rs, (int, float)) or isinstance(_rs, bool) or _rs < 0 or _rs > 2:
                        fails.append(f'REPLY_AI_SLOP_TOO_HIGH: Reply {_ri} slop_score={_rs} (hard bar <= 2/10)')
            _lb = _br.get('leaderboard_json')
            if _lb:
                try:
                    sys.path.insert(0, os.path.expanduser('~/dev/ai-research-tools/tools'))
                    import benchmark_sanity_gate as _bsg
                    _rows = _bsg.extract_rows(json.loads(open(os.path.expanduser(_lb), encoding='utf-8').read()), _br.get('leaderboard_score_key'))
                    _bf, _bw = _bsg.audit_rows(_rows)
                    for _f in _bf:
                        fails.append(f'BENCHMARK_SANITY_FAIL: {_f}')
                    if _bw and not _br.get('rca_approved'):
                        fails.append(f'BENCHMARK_INVERSION_RCA_REQUIRED: {_bw[0]}')
                except Exception as _be:
                    fails.append(f'BENCHMARK_SANITY_ERROR: {_be}')
        except Exception as _e:
            fails.append(f'VIRAL_BENCHMARK_INVALID: could not parse {benchmark_receipt_path}: {_e}')
    if launch:
        _mp4s = [m for m in media_paths if m.lower().endswith('.mp4')]
        if _mp4s or provenance_path:
            try:
                _tools_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'tools'))
                if _tools_dir not in sys.path:
                    sys.path.insert(0, _tools_dir)
                import video_pace_gate as _vpg
                _checked = set()
                for _mp4 in _mp4s:
                    _pp = _vpg.resolve_provenance_path(_mp4, provenance_path)
                    if _pp and _pp not in _checked:
                        _checked.add(_pp)
                        fails.extend(_vpg.check_provenance(_pp))
                if not _mp4s and provenance_path:
                    fails.extend(_vpg.check_provenance(os.path.expanduser(provenance_path)))
            except Exception as _pe:
                fails.append(f'AI_BROLL_BANNED: provenance check error: {_pe}')

if not doc and not video_vo:
    tco = _tco_text(stripped)
    if reply:
        has_url = bool(re.search(r'https?://', text))
        reply_checks = [
            (r"^\s*(?:agree|agreed|same here|same thing|matches my|this matches|ran into a similar|exact same|good call|fair point|great point|spot on|couldn't agree more)\b",
             'AI-slop relate/mirror opener: start with your actual thought or question'),
            (r'\b(?:worth watching|worth keeping an eye|works well in practice|half the job|caught real bugs|the biggest surprise for me|in my research harness)\b',
             'AI-slop tidy takeaway or QA-narrator phrase: stop when the concrete thought is done'),
        ]
        if not has_url:
            reply_checks.append(
                (r'\b(?:just submitted|blind referee(?:ing)?|blind AI referee)\b',
                 'unsolicited QA/result plug in conversational reply: engage their point or ask a concrete question')
            )
        for rpat, rwhy in reply_checks:
            if re.search(rpat, text, re.I | re.M):
                fails.append(rwhy)
        if len(tco) > 240:
            fails.append(f'reply longer than 240 characters (t.co-adjusted: {len(tco)})')
        elif not has_url and len(tco) > 160:
            fails.append(f'conversational reply too long ({len(tco)} chars > 160): keep replies short and direct')
    elif not reply:
        if long_post:
            if len(tco) > 280 and not re.search(r'[.?]', tco[:280]):
                fails.append('the point is not inside the first 280 characters (t.co-adjusted)')
        elif len(tco) > 280:
            fails.append(f'post exceeds 280 characters (t.co-adjusted: {len(tco)}; pass --long for Premium)')

if singular:
    # Reject lowercase/titlecase we/our/us while allowing uppercase "US" (the country).
    if re.search(r'\b(?:[Ww]e|[Oo]ur|[Uu]s)\b', text):
        fails.append('first-person plural (we/our/us): use singular "I" for solo-author voice')

for f in fails:
    print('FAIL:', f)
print('PASS' if not fails else f'{len(fails)} problem(s)')
sys.exit(1 if fails else 0)
