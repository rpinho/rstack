"""Tests for xlint.py flag parsing and 4-step viral-benchmark / visual-slop gates."""
import json
import subprocess
import sys
import time
from pathlib import Path

XLINT = Path(__file__).resolve().parents[1] / 'skills/x-publish/scripts/xlint.py'
TWITTER_EPOCH_MS = 1288834974657


def make_snowflake(age_days: float) -> str:
    ts_ms = int((time.time() - age_days * 86400.0) * 1000)
    return str(((ts_ms - TWITTER_EPOCH_MS) << 22) | 42)


def make_receipt(tmp_path: Path, name: str = 'receipt.json', **overrides) -> Path:
    sid1 = make_snowflake(10)
    sid2 = make_snowflake(120)
    data = {
        'topic': 'space-science-open-data',
        'tone_notes': 'Short deadpan opener with one concrete number, no hype or filler.',
        'benchmarks': [
            {
                'handle': '@peer_one',
                'id': sid1,
                'url': f'https://x.com/peer_one/status/{sid1}',
                'text': 'We checked 400 archival plates and found two missed objects.',
                'slop_score': 1,
            },
            {
                'handle': '@peer_two',
                'id': sid2,
                'url': f'https://x.com/peer_two/status/{sid2}',
                'text': 'A single clean chart beat a ten-tweet thread on this result.',
                'slop_score': 2,
            },
        ],
        'draft_slop_score': 1,
        'reply_slop_scores': [1, 2],
    }
    data.update(overrides)
    p = tmp_path / name
    p.write_text(json.dumps(data), encoding='utf-8')
    return p


def run(*args):
    return subprocess.run([sys.executable, str(XLINT), *args], capture_output=True, text=True)


def test_unknown_flag_fails_in_either_position():
    for args in (('--video', 'some text'), ('some text', '--video')):
        r = run(*args)
        assert r.returncode != 0 and 'unknown flag --video' in r.stderr


def test_known_flag_still_lints_the_text(tmp_path):
    receipt = make_receipt(tmp_path)
    r = run('--reply', '--benchmark-receipt', str(receipt), 'I checked it and the number holds.')
    assert r.returncode == 0, r.stdout + r.stderr


def test_clean_external_receipt_with_30_to_180d_peer_passes(tmp_path):
    receipt = make_receipt(tmp_path)
    r = run('--benchmark-receipt', str(receipt), 'One clean observation from the dataset.')
    assert r.returncode == 0, r.stdout + r.stderr


def test_self_tweet_in_url_rejected(tmp_path):
    sid1 = make_snowflake(5)
    sid2 = make_snowflake(20)
    receipt = make_receipt(
        tmp_path,
        benchmarks=[
            {
                'url': f'https://x.com/rpinho_sci/status/{sid1}',
                'text': 'This is an old self tweet that must never be benchmarked.',
                'slop_score': 1,
            },
            {
                'handle': '@peer_two',
                'url': f'https://x.com/peer_two/status/{sid2}',
                'text': 'External peer post with plenty of concrete detail to compare.',
                'slop_score': 1,
            },
        ],
    )
    r = run('--reply', '--benchmark-receipt', str(receipt), 'I checked it and the number holds.')
    assert r.returncode != 0
    assert 'BENCHMARK_SELF_TWEET_BANNED' in r.stdout


def test_self_tweet_in_handle_rejected(tmp_path):
    sid1 = make_snowflake(5)
    sid2 = make_snowflake(20)
    receipt = make_receipt(
        tmp_path,
        benchmarks=[
            {
                'handle': '@rpinho_sci',
                'url': f'https://x.com/someone_else/status/{sid1}',
                'text': 'Self handle in metadata must be rejected even if URL differs.',
                'slop_score': 1,
            },
            {
                'handle': '@peer_two',
                'url': f'https://x.com/peer_two/status/{sid2}',
                'text': 'External peer post with plenty of concrete detail to compare.',
                'slop_score': 1,
            },
        ],
    )
    r = run('--reply', '--benchmark-receipt', str(receipt), 'I checked it and the number holds.')
    assert r.returncode != 0
    assert 'BENCHMARK_SELF_TWEET_BANNED' in r.stdout


def test_stale_tweet_over_180d_rejected_and_bypassed_only_with_test_flag(tmp_path):
    stale_id = make_snowflake(200)
    fresh_id = make_snowflake(15)
    receipt = make_receipt(
        tmp_path,
        benchmarks=[
            {
                'handle': '@peer_one',
                'id': stale_id,
                'url': f'https://x.com/peer_one/status/{stale_id}',
                'text': 'Stale benchmark tweet older than 180 days must be rejected.',
                'slop_score': 1,
            },
            {
                'handle': '@peer_two',
                'id': fresh_id,
                'url': f'https://x.com/peer_two/status/{fresh_id}',
                'text': 'Fresh external peer post with plenty of concrete detail.',
                'slop_score': 1,
            },
        ],
    )
    r = run('--reply', '--benchmark-receipt', str(receipt), 'I checked it and the number holds.')
    assert r.returncode != 0
    assert 'BENCHMARK_STALE_OVER_180D' in r.stdout

    r_ok = run('--reply', '--allow-stale-test', '--benchmark-receipt', str(receipt), 'I checked it and the number holds.')
    assert r_ok.returncode == 0, r_ok.stdout + r_ok.stderr


def test_tone_notes_required_and_imitation_notes_alias_accepted(tmp_path):
    missing = make_receipt(tmp_path, name='no_tone.json', tone_notes='')
    r = run('--reply', '--benchmark-receipt', str(missing), 'I checked it and the number holds.')
    assert r.returncode != 0
    assert 'BENCHMARK_TONE_NOTES_MISSING' in r.stdout

    alias = make_receipt(
        tmp_path,
        name='imitation.json',
        tone_notes='',
        imitation_notes='Direct spoken tone, plain units, zero hype.',
    )
    r2 = run('--reply', '--benchmark-receipt', str(alias), 'I checked it and the number holds.')
    assert r2.returncode == 0, r2.stdout + r2.stderr


def test_draft_and_reply_slop_scores_enforced(tmp_path):
    bad_draft = make_receipt(tmp_path, name='bad_draft.json', draft_slop_score=3)
    r = run('--reply', '--benchmark-receipt', str(bad_draft), 'I checked it and the number holds.')
    assert r.returncode != 0
    assert 'AI_SLOP_SCORE_TOO_HIGH' in r.stdout

    bad_reply = make_receipt(tmp_path, name='bad_reply.json', reply_slop_scores=[1, 3])
    r2 = run('--reply', '--benchmark-receipt', str(bad_reply), 'I checked it and the number holds.')
    assert r2.returncode != 0
    assert 'REPLY_AI_SLOP_TOO_HIGH' in r2.stdout


def test_media_requires_visual_slop_audit_on_launch_and_reply(tmp_path):
    img = tmp_path / 'card.png'
    img.write_bytes(b'\x89PNG\r\n\x1a\n')

    no_vis = make_receipt(tmp_path, name='no_vis.json')
    for mode in ('--launch', '--reply'):
        r = run(mode, '--media', str(img), '--benchmark-receipt', str(no_vis), 'I checked it and the number holds.')
        assert r.returncode != 0
        assert 'VISUAL_SLOP_AUDIT_MISSING' in r.stdout

    high_vis = make_receipt(tmp_path, name='high_vis.json', visual_slop_score=3, visual_readability_pass=True)
    r_hi = run('--launch', '--media', str(img), '--benchmark-receipt', str(high_vis), 'I checked it and the number holds.')
    assert r_hi.returncode != 0
    assert 'VISUAL_SLOP_TOO_HIGH' in r_hi.stdout

    unreadable = make_receipt(tmp_path, name='unreadable.json', visual_slop_score=1, visual_readability_pass=False)
    r_un = run('--reply', '--media', str(img), '--benchmark-receipt', str(unreadable), 'I checked it and the number holds.')
    assert r_un.returncode != 0
    assert 'VISUAL_SLOP_TOO_HIGH' in r_un.stdout

    clean_vis = make_receipt(tmp_path, name='clean_vis.json', visual_slop_score=1, visual_readability_pass=True)
    for mode in ('--launch', '--reply'):
        r_ok = run(mode, '--media', str(img), '--benchmark-receipt', str(clean_vis), 'I checked it and the number holds.')
        assert r_ok.returncode == 0, r_ok.stdout + r_ok.stderr


def test_original_research_opener_required_on_launch_and_video_vo(tmp_path):
    receipt = make_receipt(tmp_path, name='orig.json')
    explainer = 'Radon is a radioactive gas found underground. Scientists have debated whether it predicts earthquakes for decades.'
    for mode in ('--launch', '--video-vo'):
        r_fail = run(mode, '--benchmark-receipt', str(receipt), explainer)
        assert r_fail.returncode != 0
        assert 'ORIGINAL_RESEARCH_OPENER_MISSING' in r_fail.stdout

        r_override = run(mode, '--allow-explainer', '--benchmark-receipt', str(receipt), explainer)
        assert r_override.returncode == 0, r_override.stdout + r_override.stderr

    # Active original-research verb passes
    for mode in ('--launch', '--video-vo'):
        r_verb = run(mode, '--benchmark-receipt', str(receipt), 'I audited 575,000 real earthquakes and zero radon sensors beat a coin flip.')
        assert r_verb.returncode == 0, r_verb.stdout + r_verb.stderr

    # Concrete sample count N alone in first 2 sentences also passes
    r_count = run('--video-vo', '--benchmark-receipt', str(receipt), 'Across 575,000 quakes in Italy, radon gas gave no reliable warning.')
    assert r_count.returncode == 0, r_count.stdout + r_count.stderr


def test_launch_and_vo_jargon_banned_but_allowed_on_reply_and_override(tmp_path):
    receipt = make_receipt(tmp_path, name='jargon.json')
    jargon_auroc = 'I tested 7 radon sensors and the AUROC stayed near random chance.'
    jargon_log1p = 'I analyzed 100 stations using log1p transforms and fixed effects with p = 0.614.'

    for mode in ('--launch', '--video-vo'):
        r1 = run(mode, '--benchmark-receipt', str(receipt), jargon_auroc)
        assert r1.returncode != 0
        assert 'LAUNCH_JARGON_BANNED' in r1.stdout

        r2 = run(mode, '--benchmark-receipt', str(receipt), jargon_log1p)
        assert r2.returncode != 0
        assert 'LAUNCH_JARGON_BANNED' in r2.stdout

        r_ok = run(mode, '--allow-jargon', '--benchmark-receipt', str(receipt), jargon_auroc)
        assert r_ok.returncode == 0, r_ok.stdout + r_ok.stderr

    # Replies are where technical math belongs: must NOT trigger LAUNCH_JARGON_BANNED
    r_reply = run('--reply', '--benchmark-receipt', str(receipt), 'I tested 7 sensors: AUROC was 0.51 with log1p and TWFE fixed effects (p = 0.614).')
    assert r_reply.returncode == 0, r_reply.stdout + r_reply.stderr
