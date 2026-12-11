"""Reach rules against isolated ledgers, local xlint, and a read-only replied fixture."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import outreach
import rh
from test_outreach import cli

@pytest.fixture(autouse=True)
def _legacy_one_post_quota(monkeypatch):
    """11-27: no daily cap on originals; these tests run on the default 5-minute burst gap."""


CLOCK = dt.datetime(2026, 11, 3, 19, 0, tzinfo=outreach.UTC)


@pytest.fixture
def state(tmp_path, monkeypatch):
    root = tmp_path / 'harness'
    for lane in ('a', 'b'):
        (root / 'lanes' / lane).mkdir(parents=True)
    replied = tmp_path / 'replied.json'
    replied.write_text('[]')
    monkeypatch.setattr(outreach, 'REPLIED', replied)
    monkeypatch.setattr(rh, 'now', lambda: CLOCK.isoformat())
    return root, replied


def draft(state, text='The table now has a checked bound.', channel='x_post', lane='a', **options):
    root, _ = state
    path = root / ('draft-' + str(len(list(root.glob('draft-*')))) + '.txt')
    path.write_text(text)
    args = ['draft', lane, '--to', '@scientist', '--channel', channel, '--purpose', 'Share a result', '--file', path]
    for key, value in options.items():
        for item in value if isinstance(value, list) else [value]:
            args.extend(['--' + key.replace('_', '-'), item])
    result = cli(root, *args)
    assert result[0] == 0, result
    return result[1].strip(), path


def history(state, ident='past', lane='b', text='An earlier result.', channel='x_post', age=1, status='sent', **extra):
    root, _ = state
    stamp = (CLOCK - dt.timedelta(hours=age)).isoformat()
    row = dict(id=ident, lane=lane, channel=channel, text=text, status=status,
               created=stamp, to_name='@another', to_key='@another', purpose='Historical test')
    if status == 'sent':
        row['sent'] = dict(utc=stamp, message_id='111', via='browser')
    elif status == 'approved':
        row['approval'] = dict(utc=stamp, sha256=hashlib.sha256(text.encode()).hexdigest(), quote=outreach.STANDING_APPROVAL)
    row.update(extra)
    rh.append(root / 'lanes' / lane / 'OUTREACH.jsonl', row)
    return row


def lint(state, ident, lane='a'):
    return cli(state[0], 'lint', lane, ident)


def approved(state, **kwargs):
    ident, path = draft(state, **kwargs)
    assert lint(state, ident, kwargs.get('lane', 'a'))[0] == 0
    assert cli(state[0], 'approve', kwargs.get('lane', 'a'), ident, '--quote', outreach.STANDING_APPROVAL)[0] == 0
    return ident, path


def test_original_pass_and_media_warning(state):
    ident, _ = draft(state)
    rc, out, _ = lint(state, ident)
    assert rc == 0 and 'PASS' in out and 'WARN: media recommended' in out


def test_media_suppresses_warning_and_records_path(state):
    media = state[0] / 'figure.png'
    media.write_bytes(b'local fixture')
    ident, _ = draft(state, media=media)
    result = lint(state, ident)
    assert result[0] == 0 and 'media recommended' not in result[1]
    assert outreach.current(state[0] / 'lanes/a', rh)[ident]['media'] == [str(media)]


def test_missing_media_fails(state):
    ident, _ = draft(state, media=state[0] / 'missing.png')
    assert 'media file missing' in lint(state, ident)[1]


def png_with_software(path, software):
    """A minimal PNG carrying the tEXt `Software` chunk that matplotlib's savefig writes."""
    import struct
    import zlib

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    ihdr = struct.pack('>IIBBBBB', 1, 1, 8, 0, 0, 0, 0)
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + chunk(b'tEXt', b'Software\0' + software)
                     + chunk(b'IDAT', zlib.compress(b'\0\0')) + chunk(b'IEND', b''))
    return path


def test_a_matplotlib_figure_never_leads_a_post_but_may_sit_in_a_reply(state):
    """12-11 Ricardo: "never lead a tweet, the main tweet, with a Matplotlib image." """
    figure = png_with_software(state[0] / 'figure.png', b'Matplotlib version3.9.2, https://matplotlib.org/')
    ident, _ = draft(state, media=figure)
    rc, out, _ = lint(state, ident)
    assert rc == 1 and 'matplotlib figure on a top-level post' in out
    photo = png_with_software(state[0] / 'photo.png', b'Adobe Photoshop')
    ident, _ = draft(state, media=photo)
    assert lint(state, ident)[0] == 0
    ident, _ = draft(state, channel='x_reply', in_reply_to='https://x.com/scientist/status/555',
                     text='The receipts, as a figure.', media=figure)
    rc, out, _ = lint(state, ident)
    assert 'matplotlib' not in out, out


def test_a_fourth_original_in_one_day_passes(state):
    """12-11: no daily cap and no gap between originals."""
    for n, age in enumerate((0.5, 1.0, 1.5)):
        history(state, ident='past{}'.format(n), text='Earlier result {}.'.format(n), age=age)
    ident, _ = draft(state)
    rc, out, _ = lint(state, ident)
    assert 'daily limit' not in out and 'within' not in out, out


@pytest.mark.parametrize('url', ['https://example.org/paper', 'http://github.com/a', 'github.com/a', 'www.example.org/a',
                                'https://x.com.evil.test/a', 'ftp://example.org/a', 'https://t.co/123'])
def test_links_go_in_the_main_post(state, url):
    # 11-28 Ricardo: "That's a stupid rule. I hate that rule." Links go in the main post, any site.
    ident, _ = draft(state, text='The result is here. ' + url)
    result = lint(state, ident)
    assert 'external URL' not in result[1] and 'user@host' not in result[1], result


@pytest.mark.parametrize('url', ['https://x.com@evil.test/a', 'https://owner@github.com/owner/a'])
def test_a_url_hiding_its_host_behind_user_at_still_fails(state, url):
    ident, _ = draft(state, text='The result is here. ' + url)
    result = lint(state, ident)
    # Refused either way: as an email-like string in the ledger (2) or by the main-post URL check (1).
    assert result[0] in (1, 2) and ('user@host' in result[1] or 'email address' in result[2]), result


def test_owner_approved_text_may_carry_a_link_in_the_main_post(state):
    ident, _ = draft(state, text='The result is here. https://example.org/paper', owner_wrote='approved in chat, exact text')
    assert 'external URL' not in lint(state, ident)[1]


@pytest.mark.parametrize('url', ['https://x.com/alice/status/123', 'x.com/alice/status/123'])
def test_x_com_link_allowed(state, url):
    ident, _ = draft(state, text='The result is here. ' + url)
    assert lint(state, ident)[0] == 0


def test_link_self_reply_lints_separately_and_is_not_daily_original(state):
    history(state)
    ident, _ = draft(state, text='The certificate: https://github.com/example/result', self_reply_to='111')
    result = lint(state, ident)
    assert result[0] == 0 and 'media recommended' not in result[1]
    assert cli(state[0], 'approve', 'a', ident, '--quote', outreach.STANDING_APPROVAL)[0] == 0


def test_expert_question_as_reply_passes(state):
    ident, _ = draft(state, text='Which landmark would you measure?', channel='x_reply', in_reply_to='https://x.com/anna/status/123')
    assert lint(state, ident)[0] == 0


def test_named_question_passes_with_credit_warning(state):
    ident, _ = draft(state, text='Which landmark would @anna measure?')
    result = lint(state, ident)
    assert result[0] == 0 and 'tagging for reach' in result[1]


def test_four_topics_pass_and_old_topics_ignored(state):
    for i in range(3):
        history(state, ident=str(i), text='C44 changed.', age=24 + i)
    history(state, ident='old', text='C44 changed.', age=49)
    ident, _ = draft(state, text='C44 now has another certificate.')
    assert lint(state, ident)[0] == 0


def test_different_constants_are_different_topics(state):
    for i in range(4):
        history(state, ident=str(i), text='C45 changed.', age=24 + i)
    ident, _ = draft(state, text='C44 now has another certificate.')
    assert lint(state, ident)[0] == 0


def test_reply_requires_post_url(state):
    ident, _ = draft(state, channel='x_reply')
    result = lint(state, ident)
    assert result[0] == 1 and 'requires --in-reply-to URL' in result[1]


def test_xlint_reply_specific_fail_and_pass(state):
    ident, _ = draft(state, text='a' * 241, channel='x_reply', in_reply_to='https://x.com/anna/status/123')
    assert 'reply longer' in lint(state, ident)[1]
    ident, _ = draft(state, text='which landmark would you measure?', channel='x_reply', in_reply_to='https://x.com/anna/status/123')
    assert lint(state, ident)[0] == 0


def test_old_reply_does_not_trigger_sameness(state):
    history(state, channel='x_reply', text='Which landmark would you measure?', age=24 * 15, in_reply_to='https://x.com/bob/status/222')
    ident, _ = draft(state, text='Which landmark would you measure?', channel='x_reply', in_reply_to='https://x.com/anna/status/123')
    assert lint(state, ident)[0] == 0


def test_distinct_reply_to_same_person_on_another_post_allowed(state):
    history(state, channel='x_reply', text='Which landmark would you measure?', age=1, to_name='@scientist', to_key='@scientist', in_reply_to='https://x.com/scientist/status/222')
    ident, _ = draft(state, text='The error bars shrink when the window grows.', channel='x_reply', in_reply_to='https://x.com/scientist/status/123')
    assert lint(state, ident)[0] == 0


@pytest.mark.parametrize('existing', [['123'], {'123': {'utc': '2026-01-01'}}])
def test_never_reply_twice_replied_json_is_read_only(state, existing):
    _, replied = state
    replied.write_text(json.dumps(existing))
    before = replied.read_bytes()
    ident, _ = draft(state, text='Which landmark?', channel='x_reply', in_reply_to='https://x.com/anna/status/123')
    result = lint(state, ident)
    assert result[0] == 1 and 'already replied' in result[1]
    assert replied.read_bytes() == before


def test_duplicate_target_from_ledger_ignores_age_and_url_handle(state):
    history(state, channel='x_reply', age=24 * 30, in_reply_to='https://twitter.com/anna/status/123')
    ident, _ = draft(state, channel='x_reply', in_reply_to='https://x.com/othername/status/123?s=20')
    assert 'already replied or reserved reply' in lint(state, ident)[1]


def test_unreadable_replied_fails_closed(state):
    state[1].write_text('invalid')
    ident, _ = draft(state, channel='x_reply', in_reply_to='https://x.com/anna/status/123')
    assert 'cannot read replied.json' in lint(state, ident)[1]


@pytest.mark.parametrize('options,warn', [({}, True), ({'credit': '@anna'}, False), ({'credit': '@bob'}, True)])
def test_real_credit_avoids_tagging_warning(state, options, warn):
    ident, _ = draft(state, text='The table uses @anna\'s method.', **options)
    result = lint(state, ident)
    assert result[0] == 0 and ('tagging for reach' in result[1]) == warn


def test_reply_to_mentioned_person_avoids_tagging_warning(state):
    ident, _ = draft(state, text='Does @anna have a staging control?', channel='x_reply', in_reply_to='https://x.com/anna/status/123')
    assert 'tagging for reach' not in lint(state, ident)[1]


def test_reply_to_someone_else_still_warns(state):
    ident, _ = draft(state, text='Does @anna have a staging control?', channel='x_reply', in_reply_to='https://x.com/bob/status/123')
    assert 'tagging for reach' in lint(state, ident)[1]


def test_public_x_standing_approval_and_email_dm_exclusion(state, monkeypatch):
    ident, _ = approved(state, channel='x_reply', in_reply_to='https://x.com/anna/status/123')
    row = outreach.current(state[0] / 'lanes/a', rh)[ident]
    assert row['approval']['quote'] == 'standing-approval-10-30'
    monkeypatch.setattr(outreach, 'contact_key', lambda name: name)
    for channel in ('email', 'x_dm'):
        ident, _ = draft(state, text='A separate thought about the graph.', channel=channel,
                         **({'kind': 'other'} if channel == 'email' else {}))
        assert lint(state, ident)[0] == 0
        assert cli(state[0], 'approve', 'a', ident, '--quote', outreach.STANDING_APPROVAL)[0] == 2
        assert cli(state[0], 'approve', 'a', ident, '--quote', 'Send this text')[0] == 0


def test_standing_does_not_bypass_failed_or_changed_lint(state):
    ident, _ = draft(state, text='Hello! Can you help?')
    assert lint(state, ident)[0] == 1
    assert cli(state[0], 'approve', 'a', ident, '--quote', outreach.STANDING_APPROVAL)[0] == 2
    ident, path = draft(state)
    assert lint(state, ident)[0] == 0
    path.write_text('A changed result.')
    assert cli(state[0], 'approve', 'a', ident, '--quote', outreach.STANDING_APPROVAL)[0] == 2



def test_only_a_sent_x_post_can_be_retracted(state, monkeypatch):
    monkeypatch.setattr(outreach, 'post_gone', lambda pid: True)
    history(state, ident='draft-only', status='approved')
    rc, _, err = cli(state[0], 'retract', 'b', 'draft-only', '--reason', 'x')
    assert rc != 0 and 'sent X post' in err
    history(state, ident='offline')
    assert cli(state[0], 'retract', 'b', 'offline', '--reason', 'x', '--deleted-confirmed', 'checked by hand: page says deleted')[0] == 0
    rc, _, err = cli(state[0], 'retract', 'b', 'offline', '--reason', 'x')
    assert rc != 0 and 'already retracted' in err


def test_dropped_row_releases_its_reply_reservation(state):
    # 11-26: a dropped row whose posting attempt sent nothing still blocked the retry row for the same post.
    history(state, ident='old', channel='x_reply', status='dropped', in_reply_to='https://x.com/anna/status/123',
            gate_attempt={'utc': CLOCK.isoformat(), 'path': 'browser'})
    ident, _ = draft(state, text='The error bars shrink when the window grows.', channel='x_reply',
                     in_reply_to='https://x.com/anna/status/123')
    assert 'already replied or reserved' not in lint(state, ident)[1]


REFEREED = dict(lane='math', purpose='Original post, cand c1: [refereed: referee HOLDS]',
                text='A new upper bound on problem 1\n\nLean-checked: https://github.com/example/certs/tree/abc/p1')


@pytest.fixture
def math_lane(state, tmp_path, monkeypatch):
    """11-26: refereed bare math results post with their link and no .cuts. Synthetic bank only."""
    (state[0] / 'lanes' / 'math').mkdir()
    (tmp_path / 'en.jsonl').write_text(json.dumps({'text': 'thanks, that makes sense'}) + '\n')
    (tmp_path / 'banks.json').write_text(json.dumps({'en': {'path': 'en.jsonl', 'lang': 'en'}}))
    monkeypatch.setenv('RH_VOICE_BANKS', str(tmp_path / 'banks.json'))
    return state


def test_a_refereed_math_result_needs_no_cuts_and_keeps_its_link(math_lane):
    ident, _ = draft(math_lane, **REFEREED)
    rc, out, _ = lint(math_lane, ident, 'math')
    assert rc == 0 and 'VOICE_CUTS' not in out and 'external URL' not in out, out


@pytest.mark.parametrize('change', [dict(purpose='Original post, cand c1'), dict(lane='a'),
                                    dict(text=REFEREED['text'].replace('Lean-checked', 'Proof'))])
def test_without_the_marker_math_lane_or_certificate_line_both_rules_hold(math_lane, change):
    row = dict(REFEREED, **change)
    ident, _ = draft(math_lane, **row)
    rc, out, _ = lint(math_lane, ident, row['lane'])
    assert rc == 1 and 'VOICE_CUTS_MISSING' in out, out


def test_a_refereed_math_result_still_says_i(math_lane):
    ident, _ = draft(math_lane, **dict(REFEREED, text='We prove it.\n\nCertificate: https://github.com/example/certs'))
    rc, out, _ = lint(math_lane, ident, 'math')
    assert rc == 1 and 'VOICE_PLURAL' in out and 'VOICE_CUTS_MISSING' not in out, out


