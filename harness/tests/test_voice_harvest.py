"""Synthetic fixtures for the private voice harvester."""
import json
from pathlib import Path
import plistlib
import shlex
import subprocess
import sys
import zipfile

import pytest

HARNESS = Path(__file__).resolve().parents[1]
TOOL_DIR = HARNESS / 'tools' / 'voice-harvest'
sys.path.insert(0, str(HARNESS))
sys.path.insert(0, str(TOOL_DIR))
import voice_cuts
import voice_harvest

TIMESTAMP = '2026-01-15T18:42:00.000Z'
DATE = TIMESTAMP[:10]


def claude(content, **fields):
    return {
        'type': 'user', 'message': {'role': 'user', 'content': content},
        'timestamp': TIMESTAMP, 'entrypoint': 'cli',
        'origin': {'kind': 'human'}, 'promptSource': 'typed', 'turnOrigin': 'human',
        **fields,
    }


def codex(content, **fields):
    return {
        'type': 'response_item', 'timestamp': TIMESTAMP,
        'payload': {'type': 'message', 'role': 'user', 'content': [
            {'type': 'input_text', 'text': content},
        ], **fields},
    }


def session_meta(source='cli', originator='codex-tui'):
    return {'type': 'session_meta', 'payload': {
        'source': source, 'originator': originator, 'thread_source': 'user',
    }}


def jsonl(path, *rows, mode='w'):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open(mode, encoding='utf-8') as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')
    return path


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv('RH_VOICE_BANKS', raising=False)

    def run_command(*args):
        assert voice_harvest.main([str(arg) for arg in args]) == 0
        captured = capsys.readouterr()
        assert not captured.err
        return json.loads(captured.out)
    return run_command


@pytest.fixture
def extract(tmp_path, run):
    def read(*options, state=None, spool=None, codex_dir=None):
        return run('extract', '--claude-dir', tmp_path / 'claude',
                   '--codex-dir', codex_dir or tmp_path / 'codex',
                   '--since-state', state or tmp_path / 'state',
                   '--out', spool or tmp_path / 'spool.jsonl',
                   '--wispr-added', tmp_path / 'added.txt',
                   '--wispr-fixes', tmp_path / 'fixes.tsv', *options)
    return read


def test_dictated_turn_wispr_has_word_boundaries(tmp_path, extract):
    (tmp_path / 'added.txt').write_text('Sky Lab\nStarMap\nNorth-West\n')
    (tmp_path / 'fixes.tsv').write_text('star mat\tstar map\nrail sale\trail sail\n')
    jsonl(tmp_path / 'claude/project/talk.jsonl',
          claude("Can you check Skylab, star mat, and the n o r t h west rail sale? "
                 "The preskylab and rails stayed.", promptSource='dictated'),
          claude("I would also check SKY-LAB before lunch."))
    assert extract() == {'emitted': 2, 'drops': {}}
    assert rows(tmp_path / 'spool.jsonl') == [
        {'text': 'Can you check Sky Lab, StarMap, and the North-West rail sail? '
                 'The preskylab and rails stayed.',
         'lang': 'en', 'source': 'claude-prompt', 'audience': 'ai', 'register': 'spoken', 'date': DATE, 'ref': 'talk.jsonl:1'},
        {'text': 'I would also check Sky Lab before lunch.',
         'lang': 'en', 'source': 'claude-prompt', 'audience': 'ai', 'register': 'spoken', 'date': DATE, 'ref': 'talk.jsonl:2'},
    ]


def test_only_authored_words_survive_blocks_and_metadata(tmp_path, extract):
    jsonl(tmp_path / 'claude/project/talk.jsonl',
          claude('Could you <system-reminder>secret</system-reminder> check '
                 '<local-command-caveat>secret</local-command-caveat>'
                 '<command-name>/version</command-name>'
                 '<local-command-stdout>secret</local-command-stdout> this '
                 '<pasted_content filename="notes"><tool_result>secret</tool_result></pasted_content>'
                 'before lunch <hook-output>secret</hook-output> please?'),
          claude([{'type': 'text', 'text': 'I would like the blue one.'},
                  {'type': 'tool_result', 'content': 'secret'},
                  {'type': 'pasted_content', 'text': 'secret'},
                  {'type': 'image', 'data': 'secret'},
                  {'type': 'text', 'text': 'Could you bring it down?'}]),
          claude('<system-reminder>secret</system-reminder>'),
          claude('This session is being continued from an earlier conversation.'),
          claude('I should never be read by the harvester.', isCompactSummary=True),
          claude('I should never be read by the harvester.', isSidechain=True),
          claude('I should never be read by the harvester.', isMeta=True),
          claude('I should never be read by the harvester.', isHookOutput=True),
          claude([{'type': 'tool_result', 'content': 'secret'}], toolUseResult={'stdout': 'secret'}),
          claude('I should never be read by the harvester.', origin={'kind': 'agent'}),
          {'type': 'attachment', 'attachment': {'type': 'hook_success', 'stdout': 'secret'}},
          claude('Please keep the prefix <pasted_content>secret'))
    assert extract() == {
        'emitted': 3,
        'drops': {'system_reminder': 2, 'local_command': 3, 'pasted_block': 3,
                  'tool_result': 3, 'hook_output': 3, 'non_text_block': 1, 'empty': 1,
                  'compaction': 2, 'sidechain': 1, 'meta': 1, 'nonhuman': 1},
    }
    assert [row['text'] for row in rows(tmp_path / 'spool.jsonl')] == [
        'Could you check this before lunch please?',
        'I would like the blue one. Could you bring it down?',
        'Please keep the prefix',
    ]


@pytest.mark.parametrize('marker', [
    'general ->', 'general 11-', '-> harness', 'Context check from general',
    '<cross-session-message', '[Cross-session', 'You asked', 'I will:',
    'Done when:', 'Weekend hold', 'resume', 'DRIVER_STATUS', 'tell-general',
    'Continue the lane', 'tell-session', 'lane-nudge',
])
def test_each_agent_marker_is_a_drop(tmp_path, extract, marker):
    jsonl(tmp_path / 'claude/project/talk.jsonl',
          claude(f'A synthetic relay contains {marker.upper()} here in the middle.'))
    assert extract() == {'emitted': 0, 'drops': {'agent_marker': 1}}
    assert rows(tmp_path / 'spool.jsonl') == []


def test_structured_pastes_and_sentence_splitting(tmp_path, extract):
    en = ('I think the little greenhouse would stay warmer overnight if you close the top vent first '
          'and leave the yellow bucket in its usual place beside the watering can.')
    pt = ('Eu acho que não vale a pena mudar a caixa de lugar porque já está ao pé da porta, '
          'mas se você quiser eu posso levar tudo comigo amanhã de manhã antes de sair de casa.')
    pasted = [
        '/tmp/folders/one ~/work/thing.txt ./commands/send.py',
        'https://example.invalid/x https://example.invalid/yz',
        '~~~py\nx = 2\n~~~',
        '{"alpha": {"n": 12}}',
        '| alpha | beta |\n| --- | --- |\n| 2 | 3 |',
        '- item one\n- item two',
        '### Synthetic heading\n## Another heading',
    ]
    jsonl(tmp_path / 'claude/project/talk.jsonl',
          *(claude(text) for text in pasted),
          claude('\n'.join(f'2026-01-15 13:23:12 DEBUG sample log item {i:02d} with mock stack content'
                           for i in range(14))),
          claude(f'{en} {pt} Fine.'),
          claude('I can read the details at https://example.invalid/x and check the chart tomorrow.'))
    assert extract() == {'emitted': 3, 'drops': {'structured': 6, 'agent_marker': 1, 'pasted_long': 1, 'short_sentence': 1}}
    out = rows(tmp_path / 'spool.jsonl')
    assert [(row['text'], row['lang'], row['ref']) for row in out[:2]] == [
        (en, 'en', 'talk.jsonl:9'), (pt, 'pt', 'talk.jsonl:9'),
    ]
    assert out[2]['text'].endswith('check the chart tomorrow.')


def test_headless_injected_and_codex_clean_are_excluded(tmp_path, extract):
    jsonl(tmp_path / 'claude/p/sdk.jsonl',
          claude('Could you copy the yellow bookmark?', entrypoint='sdk-cli'),
          claude('Could you copy the orange bookmark?', entrypoint=None))
    jsonl(tmp_path / 'claude/p/no-label.jsonl',
          claude('I want to use the smaller bookmark.', promptSource=None, origin=None, turnOrigin=None),
          claude('This prompt has a human label but no known session type.', entrypoint=None,
                 isMeta=True))
    jsonl(tmp_path / 'codex/2026/rollout-a.jsonl', session_meta('exec'),
          codex('It is a headless batch despite its originator.'))
    jsonl(tmp_path / 'codex/2026/rollout-untyped.jsonl',
          codex('There is no session metadata for this text.'))
    jsonl(tmp_path / 'codex/2026/rollout-sdk.jsonl', session_meta('cli', 'codex-sdk'),
          codex('It is a headless batch despite its source.'))
    injected = codex('It belongs to the workspace instructions.',
                     internal_chat_message_metadata_passthrough={
                         'content_item_metadata': [{'provenance': {'type': 'agents_md'}}],
                     })
    hook = codex('It belongs to startup hook output.',
                 internal_chat_message_metadata_passthrough={
                     'content_item_metadata': [{'provenance': {'type': 'harness', 'hook': True}}],
                 })
    agent = codex('It came from another session and has no relay marker.')
    agent['metadata'] = {'client_authored': False}
    editable = tmp_path / 'codex/2026/rollout-b.jsonl'
    jsonl(editable, session_meta(), injected, hook, agent,
          {'type': 'event_msg', 'payload': {'type': 'task_started',
           'turn_attribution': {'turn_trigger': 'exec'}}},
          codex('It belongs to a batch turn.'),
          {'type': 'event_msg', 'payload': {'type': 'task_started',
           'turn_attribution': {'turn_trigger': 'user'}}},
          codex('I still think the red bookmark works better.'),
          {'type': 'response_item', 'payload': {'type': 'message', 'role': 'assistant',
           'content': [{'type': 'output_text', 'text': 'It might be better to use purple.'}]}})
    jsonl(tmp_path / '.codex-clean/2026/rollout-c.jsonl', session_meta(),
          codex('I should never come from the clean tree.'))
    symlink = tmp_path / 'codex/2026/rollout-linked.jsonl'
    symlink.symlink_to(tmp_path / '.codex-clean/2026/rollout-c.jsonl')
    assert extract() == {'emitted': 1, 'drops': {'unknown_author': 1, 'headless': 5,
                                                'unknown_session': 1, 'meta': 2,
                                                'hook_output': 1, 'empty': 2, 'nonhuman': 1}}
    assert rows(tmp_path / 'spool.jsonl') == [
        {'text': 'I still think the red bookmark works better.', 'lang': 'en',
         'source': 'codex-prompt', 'audience': 'ai', 'register': 'spoken', 'date': DATE, 'ref': 'rollout-b.jsonl:8'},
    ]
    assert extract(codex_dir=tmp_path / '.codex-clean')['emitted'] == 0
    jsonl(editable, codex('I would also take a spare one.'), mode='a')
    assert extract()['emitted'] == 1
    assert rows(tmp_path / 'spool.jsonl')[-1]['ref'] == 'rollout-b.jsonl:10'


def test_codex_user_event_and_response_representations_deduplicate(tmp_path, extract):
    prompt = 'I can check the lamp while it is plugged in.'
    event = {'type': 'event_msg', 'timestamp': TIMESTAMP, 'payload': {
        'type': 'item_completed', 'item': {'type': 'UserMessage', 'content': [
            {'type': 'text', 'text': prompt},
        ]},
    }}
    jsonl(tmp_path / 'codex/2026/rollout-a.jsonl',
          session_meta(None, 'codex_tui'), event, codex(prompt),
          {'type': 'event_msg', 'timestamp': TIMESTAMP, 'payload': {
              'type': 'user_message', 'message': 'I want to try the spare bulb too.',
          }})
    assert extract() == {'emitted': 2, 'drops': {'duplicate': 1}}
    assert [(row['text'], row['ref']) for row in rows(tmp_path / 'spool.jsonl')] == [
        (prompt, 'rollout-a.jsonl:2'),
        ('I want to try the spare bulb too.', 'rollout-a.jsonl:4'),
    ]


def test_casefolded_dedupe_against_manifest_run_and_existing_spool(tmp_path, monkeypatch, extract):
    jsonl(tmp_path / 'bank/stored.jsonl', {'text': 'I can try the older one.'})
    manifest = tmp_path / 'bank/list.json'
    manifest.write_text('{"old": {"path": "stored.jsonl", "lang": "en"}}')
    monkeypatch.setenv('RH_VOICE_BANKS', str(manifest))
    spool = jsonl(tmp_path / 'spool.jsonl', {'text': 'Please look at the tree.'})
    jsonl(tmp_path / 'claude/project/talk.jsonl',
          claude('i can TRY  the older one.'), claude('Please look at THE tree.'),
          claude('I think the forest is quiet.'))
    jsonl(tmp_path / 'codex/2026/rollout-a.jsonl', session_meta(), codex('I think the forest is quiet.'))
    assert extract() == {'emitted': 1, 'drops': {'duplicate': 3}}
    assert [row.get('source') for row in rows(spool)] == [None, 'claude-prompt']


def test_incremental_complete_lines_truncation_and_rotation(tmp_path, extract):
    path = jsonl(tmp_path / 'claude/project/talk.jsonl', claude('I would leave the first card there.'))
    prior = rows(path)[0]['message']['content']
    assert extract()['emitted'] == 1
    assert extract() == {'emitted': 0, 'drops': {}}
    line = json.dumps(claude('I would leave another card there.')).encode()
    with path.open('ab') as stream:
        stream.write(line[:40])
    assert extract()['emitted'] == 0
    with path.open('ab') as stream:
        stream.write(line[40:] + b'\n')
    assert extract() == {'emitted': 1, 'drops': {}}
    state = json.loads((tmp_path / 'state/state.json').read_text())
    assert state['files'][f'claude-prompt:{path}']['offset'] == path.stat().st_size
    assert prior not in json.dumps(state)
    jsonl(path, claude('I left the red card here.'))
    assert extract()['emitted'] == 1
    # Rewrite in place to a same-or-larger size before the next scan.
    jsonl(path, claude('I could put a much longer description of the card on the whiteboard.'),
          claude('I left the red card here.'))
    assert extract() == {'emitted': 1, 'drops': {'duplicate': 1}}
    rotated = path.with_suffix('.bak')
    path.rename(rotated)
    jsonl(path, claude('I would leave the first card there.'), claude('I moved the green card upstairs.'))
    assert extract() == {'emitted': 1, 'drops': {'duplicate': 1}}
    assert [row['ref'] for row in rows(tmp_path / 'spool.jsonl')] == [
        'talk.jsonl:1', 'talk.jsonl:2', 'talk.jsonl:1', 'talk.jsonl:1', 'talk.jsonl:2',
    ]


def test_whatsapp_text_zip_author_grouping_and_written_spelling(tmp_path, extract):
    directory = tmp_path / 'whatsapp'
    directory.mkdir()
    (tmp_path / 'added.txt').write_text('Sky Lab\n')
    (directory / 'messages.txt').write_text(
        '15/01/2026, 09:00 - Pat: Posso deixar isso aqui hoje.\n'
        'É perto da mesa.\n'
        '15/01/2026, 09:04 - Pat: Mas amanhã eu volto.\n'
        '15/01/2026, 09:05 - Casey: Other person text.\n'
        'Do not import the other person line either.\n'
        '15/01/2026, 09:06 - Pat: I can check Skylab with you.\n'
        '15/01/2026, 09:11 - Pat: I think the bell works.\n'
        '15/01/2026, 09:12 - Pat: <Media omitted>\n',
        encoding='utf-8',
    )
    with zipfile.ZipFile(directory / 'zipped.zip', 'w') as archive:
        archive.writestr('nested/archive.txt', '\u200e[01/16/26, 1:30:00\u202fPM] Pat: I have the key now.\n')
        archive.writestr('nested/photo.jpg', b'fixture')
    settings = ('--whatsapp-dir', directory, '--whatsapp-author', 'Pat')
    assert extract(*settings) == {'emitted': 3, 'drops': {'chat_bad_date': 1, 'chat_other_author': 1,
                                                          'chat_placeholder': 1}}
    assert extract(*settings, '--whatsapp-date-order', 'mdy', state=tmp_path / 'us-state',
                   spool=tmp_path / 'us.jsonl')['emitted'] == 1
    assert rows(tmp_path / 'us.jsonl')[0]['ref'] == 'archive.txt:1'
    assert extract(*settings) == {'emitted': 0, 'drops': {}}
    result = rows(tmp_path / 'spool.jsonl')
    assert [(row['text'], row['lang'], row['ref']) for row in result] == [
        ('Posso deixar isso aqui hoje. É perto da mesa. Mas amanhã eu volto.', 'pt', 'messages.txt:1'),
        ('I can check Skylab with you.', 'en', 'messages.txt:6'),
        ('I think the bell works.', 'en', 'messages.txt:7'),
    ]
    assert all(row['register'] == 'written' and row['source'] == 'whatsapp' for row in result)
    assert not (directory / 'nested').exists()
    with (directory / 'messages.txt').open('a') as stream:
        stream.write('15/01/2026, 23:59 - Pat: I can call in a minute.\n'
                     '16/01/2026, 00:03 - Pat: I have the time now.\n')
    assert extract(*settings) == {'emitted': 1, 'drops': {}}
    row = rows(tmp_path / 'spool.jsonl')[-1]
    assert (row['text'], row['date'], row['ref']) == (
        'I can call in a minute. I have the time now.', DATE, 'messages.txt:9',
    )


def test_telegram_html_authors_nested_text_and_joined_messages(tmp_path, extract):
    path = tmp_path / 'telegram/ChatExport_fixture/messages2.html'
    path.parent.mkdir(parents=True)
    path.write_text(
        '<div class="history">\n'
        '<div class="message default clearfix"><div class="body">\n'
        '<div class="pull_right date details" title="15.01.2026 09:00:00 UTC-05:00"></div>\n'
        '<div class="from_name">Pat &amp; Family</div>\n'
        '<div class="text">I can <strong>look</strong><br>today at noon.</div>\n'
        '<div class="reply_to"><div class="text">Other author quote.</div></div></div></div>\n'
        '<div class="message default clearfix joined"><div class="body">\n'
        '<div class="date details" title="15.01.2026 09:04:00 UTC-05:00"></div>\n'
        '<div class="text">Please bring the box too.</div></div></div>\n'
        '<div class="message default"><div class="date details" title="15.01.2026 09:05:00"></div>'
        '<div class="from_name">Casey</div><div class="text">Other author text.</div></div>\n'
        '<div class="message default joined"><div class="date details" title="15.01.2026 09:06:00"></div>'
        '<div class="text">Still other author text.</div></div>\n'
        '<div class="message default"><div class="date details" title="15.01.2026 09:07:00"></div>'
        '<div class="from_name">Pat &amp; Family</div><div class="forwarded body">'
        '<div class="from_name">Casey</div><div class="text">Other author forward.</div></div>'
        '<div class="text">Eu não posso ir hoje.</div></div></div>\n',
        encoding='utf-8',
    )
    options = ('--telegram-dir', tmp_path / 'telegram', '--telegram-author', 'Pat & Family')
    assert extract(*options) == {'emitted': 2, 'drops': {'chat_other_author': 2}}
    assert extract(*options) == {'emitted': 0, 'drops': {}}
    assert rows(tmp_path / 'spool.jsonl') == [
        {'text': 'I can look today at noon. Please bring the box too.', 'lang': 'en',
         'source': 'telegram', 'audience': 'person', 'register': 'written', 'date': DATE, 'ref': 'messages2.html:2'},
        {'text': 'Eu não posso ir hoje.', 'lang': 'pt', 'source': 'telegram', 'audience': 'person',
         'register': 'written', 'date': DATE, 'ref': 'messages2.html:12'},
    ]


def test_merge_is_append_only_sorted_and_accepted_by_voice_cuts(tmp_path, extract, run):
    old = 'I would take the gray notebook.'
    bank_dir = tmp_path / 'banks'
    bank_dir.mkdir()
    spoken = bank_dir / 'spoken_en.jsonl'
    before = json.dumps({'text': old, 'date': DATE, 'lang': 'en', 'source': 'codex-prompt', 'audience': 'ai',
                         'register': 'spoken', 'ref': 'synthetic.jsonl:3'}).encode()
    spoken.write_bytes(before)  # Valid older line with no trailing newline.
    draft = 'Does it work with the red notebook, or only the blue one?'
    jsonl(tmp_path / 'claude/project/talk.jsonl',
          claude('I would use the new cover first.', timestamp='2026-01-22T03:15:00Z'),
          claude(draft), claude(old), claude('Eu acho que não posso abrir isso agora.'))
    assert extract()['emitted'] == 4
    chats = jsonl(tmp_path / 'chat.jsonl',
                  {'text': 'I can bring the tea today.', 'date': DATE, 'lang': 'en',
                   'source': 'whatsapp', 'audience': 'person', 'register': 'written', 'ref': 'synthetic.txt:1'},
                  {'text': 'Eu posso fazer isso amanhã.', 'date': DATE, 'lang': 'pt',
                   'source': 'telegram', 'audience': 'person', 'register': 'written', 'ref': 'synthetic.html:1'})
    spool = tmp_path / 'spool.jsonl'
    assert run('merge', spool, chats, '--bank-dir', bank_dir) == {'appended': 5, 'duplicates': 1}
    assert spoken.read_bytes().startswith(before + b'\n')
    assert [row['text'] for row in rows(spoken)] == [old, draft, 'I would use the new cover first.']
    previous = {path: path.read_bytes() for path in bank_dir.glob('*.jsonl')}
    assert run('merge', spool, chats, '--bank-dir', bank_dir) == {'appended': 0, 'duplicates': 6}
    assert all(path.read_bytes() == content for path, content in previous.items())

    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps({
        path.stem: {'path': str(path.relative_to(tmp_path)), 'lang': path.stem[-2:]} for path in previous
    }))
    banks = voice_cuts.load_banks(manifest)
    assert set(banks) == {'spoken_en', 'spoken_pt', 'chat_en', 'chat_pt'}
    failures, scores = voice_cuts.check(draft, 'spoken_en:2', banks=banks, retired={})
    assert failures == []
    assert scores['word_cover'] == scores['pair_cover'] == 1

    assert run('stats', '--bank-dir', bank_dir, '--since-state', tmp_path / 'state') == {
        'total': 6, 'source': {'codex-prompt': 1, 'claude-prompt': 3, 'whatsapp': 1, 'telegram': 1},
        'lang': {'en': 4, 'pt': 2}, 'register': {'spoken': 4, 'written': 2}, 'drops': {},
    }


def test_stats_reports_last_drops_without_echoing_bank_text(tmp_path, extract, run):
    jsonl(tmp_path / 'claude/project/talk.jsonl', claude('Weekend hold applies to the toy example.'))
    assert extract()['drops'] == {'agent_marker': 1}
    bank_dir = tmp_path / 'banks'
    jsonl(bank_dir / 'chat_pt.jsonl', {'text': 'Os marcadores ficam em casa.'})
    assert run('stats', '--bank-dir', bank_dir, '--since-state', tmp_path / 'state') == {
        'total': 1, 'source': {'unknown': 1}, 'lang': {'pt': 1}, 'register': {'written': 1},
        'drops': {'agent_marker': 1},
    }


def test_cli_wrapper_and_scheduler(tmp_path):
    fake_env = tmp_path / 'env'
    fake_env.write_text('')
    result = subprocess.run([sys.executable, str(TOOL_DIR / 'voice-harvest'), '--help'],
                            env={'RH_ENV_FILE': str(fake_env)}, capture_output=True, text=True, check=True)
    assert 'extract' in result.stdout and 'merge' in result.stdout
    with (HARNESS.parent / 'docs/voice-harvest/com.ricardo.voice-harvest.plist').open('rb') as stream:
        job = plistlib.load(stream)
    assert job['StartCalendarInterval'] == {'Hour': 3, 'Minute': 40}
    shell = job['ProgramArguments'][-1]
    assert shell.index(' extract ') < shell.index(' merge ')
    assert 'voice_spoken' in shell
    home = tmp_path / 'home'
    installed = home / '.local/share/research-harness/tools/voice-harvest/voice-harvest'
    installed.parent.mkdir(parents=True)
    command = shlex.join([sys.executable, str(TOOL_DIR / 'voice-harvest')])
    installed.write_text(f'#!/bin/sh\nexec {command} "$@"\n')
    installed.chmod(0o700)
    jsonl(home / '.claude/projects/sample/talk.jsonl',
          claude('Can you check the synthetic kettle?'),
          claude('I would try the older kettle.'))
    old = jsonl(tmp_path / 'previous.jsonl', {'text': 'I would try the older kettle.'})
    spec = tmp_path / 'banks.json'
    spec.write_text(json.dumps({'old': {'path': old.name}}))
    fake_env.write_text(f'RH_VOICE_BANKS={spec}\n')
    subprocess.run(['/bin/sh', '-c', shell],
                   env={'HOME': str(home), 'RH_ENV_FILE': str(fake_env),
                        'PYTHONDONTWRITEBYTECODE': '1'},
                   capture_output=True, text=True, check=True)
    output = home / '.local/share/x-engage/voice_spoken/spoken_en.jsonl'
    assert [row['text'] for row in rows(output)] == ['Can you check the synthetic kettle?']
    state = home / '.local/state/voice-harvest'
    assert (state / 'launchd.err.log').read_text() == ''
    assert [json.loads(line) for line in (state / 'launchd.out.log').read_text().splitlines()] == [
        {'emitted': 1, 'drops': {'duplicate': 1}}, {'appended': 1, 'duplicates': 0},
    ]
