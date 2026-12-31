"""egress-gate: the 12-15 audit's gaps, each pinned.

The gate missed home paths, external-volume paths, a hostname prompt and the embargo marker, skipped
images, .npy, .npz and .zip outright, read UTF-16 files as binary, and matched private patterns only
in their exact case and unescaped. Every case below runs the real CLI against a private config dir in
tmp (never the owner's), set up like the owner's: built-in secret shapes off and a skip list that names
the container suffixes. Leak literals are split so this file never matches the gate itself.
"""
import gzip
import io
import json
import os
from pathlib import Path
import pickle
import struct
import subprocess
import sys
import zipfile
import zlib

import pytest

REPO = Path(__file__).resolve().parents[1]
GATE = REPO / 'rstack/tools/egress-gate'

U = '/Us' + 'ers/alice'
VOL = '/Vol' + 'umes/Scratch/runs/x.fits'
PROMPT = 'alice' + '@' + 'Alices-Mac-mini ~ % ls'
MARKER = 'HARD TOPIC ' + 'SOC' + 'IAL EMBARGO - local only'
SETTINGS = """[egress]
builtin_shapes = false
require_patterns = true
skip_suffixes = .gif .ico .jpeg .jpg .mov .mp3 .mp4 .npy .npz .parquet .png .pt .wav .zip
"""


@pytest.fixture
def conf(tmp_path):
    d = tmp_path / 'egress'
    d.mkdir()
    (d / 'patterns.txt').write_text('machine-id\tbox-name-zz\n')
    (d / 'settings.ini').write_text(SETTINGS)
    return d


def gate(conf, *args, stdin='', cwd=None):
    env = dict(os.environ, RSTACK_EGRESS_DIR=str(conf), RSTACK_TELL_GENERAL='true')
    return subprocess.run([sys.executable, str(GATE), *args], input=stdin, capture_output=True,
                          text=True, env=env, cwd=cwd)


def put(root, rel, data):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data if isinstance(data, bytes) else data.encode())
    return p


def zipped(name, text):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(name, text)
    return b.getvalue()


def png_with_text(text):
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'tEXt', b'Software\x00' + text.encode())
            + chunk(b'zTXt', b'Comment\x00\x00' + zlib.compress(b'ok')) + chunk(b'IEND', b''))


def npy_object(payload):
    hdr = "{'descr': '|O', 'fortran_order': False, 'shape': (1,), }"
    hdr = hdr + ' ' * (118 - len(hdr) - 1) + '\n'
    return b'\x93NUMPY\x01\x00' + struct.pack('<H', len(hdr)) + hdr.encode() + pickle.dumps([payload])


CAUGHT = [
    ('home.py', 'P = "{}/My Project/data.npz"\n'.format(U), 'home-path'),
    ('bare_home.txt', 'H = {}\n'.format(U), 'home-path'),
    ('upper.txt', U.upper() + '/DEV\n', 'home-path'),
    ('win.txt', 'C:\\Us' + 'ers\\alice\\dev\n', 'home-path'),
    ('jsonesc.json', json.dumps({'p': U + '/dev/x'}).replace('/', '\\/') + '\n', 'home-path'),
    ('urlenc.txt', U.replace('/', '%2F') + '%2Fdev\n', 'home-path'),
    ('volumes.txt', 'data at ' + VOL + '\n', 'volumes-path'),
    ('scratch.txt', 'see /priv' + 'ate/tm' + 'p/claude-501/s/1/x\n', 'scratch-path'),
    ('prompt.txt', PROMPT + '\n', 'shell-prompt'),
    ('embargo.md', 'Result (' + MARKER + ').\n', 'embargo-marker'),
    ('embargo_lower.py', 'X = "' + MARKER.lower() + '"\n', 'embargo-marker'),
    ('utf16.txt', ('path {}/dev\n'.format(U)).encode('utf-16'), 'home-path'),
    ('m.npz', zipped('meta.txt', U + '/dev/x'), 'home-path'),
    ('bundle.zip', zipped('notes.txt', VOL), 'volumes-path'),
    ('names.zip', zipped(U.strip('/') + '/x.txt', 'ok'), 'home-path'),
    ('fig.png', png_with_text(U + '/dev/plot.py'), 'home-path'),
    ('obj.npy', npy_object({'src': U + '/dev/x.fits'}), 'home-path'),
    ('q.pkl', pickle.dumps({'p': U + '/dev/x'}), 'home-path'),
    ('u.csv.gz', gzip.compress('id,p\n1,{}/x\n'.format(U).encode()), 'home-path'),
    ('case.txt', 'built on BOX-NAME-ZZ\n', 'machine-id'),
]


@pytest.mark.parametrize('rel,data,label', CAUGHT, ids=[c[0] for c in CAUGHT])
def test_scan_catches_each_audit_gap(conf, tmp_path, rel, data, label):
    put(tmp_path / 'rel', rel, data)
    r = gate(conf, 'scan', str(tmp_path / 'rel'))
    assert r.returncode == 2, r.stdout + r.stderr
    assert '[{}]'.format(label) in r.stdout, r.stdout


def test_placeholders_api_paths_and_prose_pass(conf, tmp_path):
    put(tmp_path / 'rel', 'docs.md',
        'cd /Us' + 'ers/you/project; /ho' + 'me/runner/work; /Us' + 'ers/x/dev; /ho' + 'me/u/kb\n'
        'xurl -X POST /2/us' + 'ers/1001/likes; https://api.github.com/us' + 'ers/octocat\n'
        'Topic social embargoes hold posts until the owner says go.\n'
        'cleanup strips the /private prefix from /priv' + 'ate/tmp/ paths\n')
    put(tmp_path / 'rel', 'clean.npz', zipped('meta.txt', 'units: m'))
    put(tmp_path / 'rel', 'clean.png', png_with_text('matplotlib'))
    r = gate(conf, 'scan', str(tmp_path / 'rel'))
    assert r.returncode == 0, r.stdout


def test_ignore_case_can_be_turned_off(conf, tmp_path):
    (conf / 'settings.ini').write_text(SETTINGS + 'ignore_case = false\n')
    put(tmp_path / 'rel', 'case.txt', 'built on BOX-NAME-ZZ\n')
    assert gate(conf, 'scan', str(tmp_path / 'rel')).returncode == 0


def test_path_shapes_can_be_turned_off(conf, tmp_path):
    (conf / 'settings.ini').write_text(SETTINGS + 'builtin_paths = false\n')
    put(tmp_path / 'rel', 'v.txt', VOL + '\n')
    assert gate(conf, 'scan', str(tmp_path / 'rel')).returncode == 0


def test_a_scoped_allow_rule_passes_a_container_member(conf, tmp_path):
    rel = tmp_path / 'rel'
    put(rel, 'data/m.npz', zipped('meta.txt', U + '/dev/x'))
    assert gate(conf, 'scan', str(rel)).returncode == 2
    (conf / 'allow.txt').write_text('{}\thome-path\tdata/m.npz\tsynthetic fixture\n'.format(os.path.realpath(rel)))
    r = gate(conf, 'scan', str(rel))
    assert r.returncode == 0, r.stdout
    assert 'passed by scoped rules' in r.stdout


def test_an_unreadable_zip_blocks(conf, tmp_path):
    put(tmp_path / 'rel', 'bad.zip', b'PK\x03\x04' + b'\0' * 40)
    r = gate(conf, 'scan', str(tmp_path / 'rel'))
    assert r.returncode == 2 and '[unscannable]' in r.stdout


def test_check_text_and_self_test(conf):
    assert gate(conf, 'check-text', stdin='posted from ' + VOL).returncode == 2
    assert gate(conf, 'check-text', stdin='a plain post').returncode == 0
    assert gate(conf, 'self-test').returncode == 0


def test_pre_push_blocks_an_added_home_path(conf, tmp_path):
    repo, remote = tmp_path / 'repo', tmp_path / 'remote.git'
    subprocess.run(['git', 'init', '-q', '--bare', str(remote)], check=True)
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    g = ['git', '-C', str(repo), '-c', 'user.name=T', '-c', 'user.email=t@t.invalid']
    put(repo, 'a.txt', 'ok\n')
    subprocess.run(g + ['add', '.'], check=True)
    subprocess.run(g + ['commit', '-qm', 'one'], check=True)
    put(repo, 'run.sh', 'cd {}/dev/x\n'.format(U.lower()))
    subprocess.run(g + ['add', '.'], check=True)
    subprocess.run(g + ['commit', '-qm', 'two'], check=True)
    sha = subprocess.run(g + ['rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
    subprocess.run(g + ['remote', 'add', 'origin', str(remote)], check=True)
    r = gate(conf, 'pre-push', 'origin', str(remote), cwd=str(repo),
             stdin='refs/heads/main {} refs/heads/main {}\n'.format(sha, '0' * 40))
    assert r.returncode == 2, r.stdout + r.stderr
    assert '[home-path]' in r.stdout and 'run.sh' in r.stdout


def test_the_private_lists_are_not_in_the_repo():
    import socket
    text = GATE.read_text().lower()
    assert str(Path.home()).lower() not in text
    host = socket.gethostname().split('.')[0].lower()
    assert len(host) < 5 or host not in text
    assert not (REPO / 'rstack/tools/patterns.txt').exists() and not (REPO / 'rstack/tools/allow.txt').exists()


def test_a_digit_run_inside_a_hash_is_not_a_card(tmp_path):
    conf = tmp_path / 'egress'
    conf.mkdir()
    (conf / 'patterns.txt').write_text('card\t(?<![\\d.,])(?:\\d[ -]?){12,18}\\d(?![\\d.,])\n')
    (conf / 'settings.ini').write_text(SETTINGS)
    visa = ['4012', '8888', '8888', '1881']               # the published Visa test number, split for the gate
    digest = '6662ce7e7d6e2f28f4e3237a1fec3ebef' + ''.join(visa) + 'aa16009d308e85'
    put(tmp_path / 'rel', 'MANIFEST.sha256', digest + '  codex/search.py\n')
    assert gate(conf, 'scan', str(tmp_path / 'rel')).returncode == 0
    put(tmp_path / 'rel', 'pay.md', 'card ' + ' '.join(visa) + '\n')
    r = gate(conf, 'scan', str(tmp_path / 'rel'))
    assert r.returncode == 2 and '[card]' in r.stdout, r.stdout


def npy_raw(descr, payload):
    hdr = "{{'descr': '{}', 'fortran_order': False, 'shape': (1,), }}".format(descr)
    hdr = hdr + ' ' * (118 - len(hdr) - 1) + '\n'
    return b'\x93NUMPY\x01\x00' + struct.pack('<H', len(hdr)) + hdr.encode() + payload


def test_numeric_npy_payloads_are_numbers_but_str_arrays_are_scanned(conf, tmp_path):
    noise = (U + '/x').encode() + b'\x00' * 4
    put(tmp_path / 'rel', 'f.npy', npy_raw('<f8', noise + b'\0' * (8 - len(noise) % 8)))
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w', zipfile.ZIP_STORED) as z:
        z.writestr('f.npy', npy_raw('<i4', noise + b'\0' * (4 - len(noise) % 4)))
    put(tmp_path / 'rel', 'arrs.npz', b.getvalue())
    assert gate(conf, 'scan', str(tmp_path / 'rel')).returncode == 0
    put(tmp_path / 'rel', 's.npy', npy_raw('<U20', (U + '/dev/x').ljust(20).encode('utf-32-le')))
    r = gate(conf, 'scan', str(tmp_path / 'rel'))
    assert r.returncode == 2 and '[home-path]' in r.stdout


@pytest.mark.parametrize('rel,text,label', [
    ('paper.md', 'Corresponding author: jane.smith' + '@' + 'stanford.edu\n', 'email'),
    ('notes.txt', 'Personal contact: bob.jones' + '@' + 'gmail.com\n', 'email'),
    ('contact.md', 'Reach me at +1 (415) ' + '823-4910 anytime.\n', 'phone'),
    ('intl.md', 'Office line: +44 20 ' + '7946 0958\n', 'phone'),
    ('ctx.md', 'Mobile: 415-' + '823-4910\n', 'phone'),
])
def test_builtin_pii_catches_real_emails_and_phones(conf, tmp_path, rel, text, label):
    put(tmp_path / 'rel', rel, text)
    r = gate(conf, 'scan', str(tmp_path / 'rel'))
    assert r.returncode == 2, r.stdout + r.stderr
    assert '[{}]'.format(label) in r.stdout, r.stdout


def test_builtin_pii_negative_controls_have_zero_false_positives(conf, tmp_path):
    put(tmp_path / 'rel', 'readme.md',
        'Placeholder: alice' + '@' + 'example.edu, bob' + '@' + 'example.com, carol' + '@' + 'example.org\n'
        'GitHub: noreply' + '@' + 'github.com and 12345+user' + '@' + 'users.noreply.github.com\n'
        'Git SSH: git' + '@' + 'github.com:org/repo.git\n'
        'Python matmul: res = B@np.linalg.lstsq(A, b) and -B@np.linalg.pinv\n'
        'Asset: icon' + '@' + '2x.png and systemd foo' + '@' + 'bar.service\n'
        'ORCID: 0009-0006-2744-2599\n'
        'DOI: 10.5281/zenodo.18472910 and https://doi.org/10.1038/s41586-026-01234-5\n'
        'Timestamp: 2026-12-31T13:50:43+00:00 and 2026-12-31 13:50:43-05:00\n'
        '| id | ra | dec | flux | err | snr |\n'
        '| 101 | 214.823 | -12.491 | 1.234 | 0.012 | 98.4 |\n')
    put(tmp_path / 'rel', 'table.tsv',
        'id\ta\tb\tc\n1\t(415) ' + '823-4910\t2.5\t3.1\n')
    r = gate(conf, 'scan', str(tmp_path / 'rel'))
    assert r.returncode == 0, r.stdout + r.stderr


def test_builtin_pii_can_be_turned_off(conf, tmp_path):
    (conf / 'settings.ini').write_text(SETTINGS + 'builtin_pii = false\n')
    put(tmp_path / 'rel', 'p.md', 'jane.smith' + '@' + 'stanford.edu +1 (415) ' + '823-4910\n')
    assert gate(conf, 'scan', str(tmp_path / 'rel')).returncode == 0
