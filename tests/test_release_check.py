"""release-check: the post-export check, driven by the adversarial tree from the 12-15 scrubber audit.

On 12-14 a scrubber deleted to the end of the line at a marker and a release shipped 48 broken files.
The audit's adversarial tree (escaped quotes, CRLF, latin-1, UTF-16, quoted commas, npy/npz/zip/png/pickle
payloads, case and encoding variants, rewritten checksums) is rebuilt here, synthetic: the home and the
addresses below are invented, and every leak literal is split so this file never matches the gate itself.
"""
import gzip
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import pickle
import shutil
import struct
import subprocess
import sys
import zipfile
import zlib

import pytest

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / 'rstack/tools/release-check'

U = '/Us' + 'ers/alice'                       # a synthetic home
MAIL = 'Alice.Example' + '@' + 'mailhost.net'
PROMPT = 'alice' + '@' + 'Alices-Mac-mini ~ % ls'
EMBARGO = 'HARD TOPIC ' + 'SOC' + 'IAL EMBARGO - local only'
VOL = '/Vol' + 'umes/Scratch/runs/x.fits'
TMP = '/priv' + 'ate/tm' + 'p/claude-501/s/1/scratchpad/x'


def load():
    loader = importlib.machinery.SourceFileLoader('release_check', str(TOOL))
    spec = importlib.util.spec_from_loader('release_check', loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


rc = load()


@pytest.fixture(autouse=True)
def no_private_patterns(tmp_path, monkeypatch):
    """The suite never reads the owner's private pattern files."""
    monkeypatch.setenv('RSTACK_RELEASE_CHECK_PATTERNS', str(tmp_path / 'no-such-patterns'))
    monkeypatch.setenv('RSTACK_EGRESS_DIR', str(tmp_path / 'no-egress-dir'))


def run(src, out, *extra):
    env = dict(os.environ)
    return subprocess.run([sys.executable, str(TOOL), str(src), str(out), *extra],
                          capture_output=True, text=True, env=env)


def w(root, rel, data):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data if isinstance(data, bytes) else data.encode())
    return p


def png_with_text(text):
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 0, 0, 0, 0))
            + chunk(b'tEXt', b'Software\x00' + text.encode()) + chunk(b'IDAT', zlib.compress(b'\x00\x00'))
            + chunk(b'IEND', b''))


def png_with_ztxt(text):
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'zTXt', b'Comment\x00\x00' + zlib.compress(text.encode()))
            + chunk(b'IEND', b''))


def npy_object(payload):
    hdr = "{'descr': '|O', 'fortran_order': False, 'shape': (1,), }"
    hdr = hdr + ' ' * (118 - len(hdr) - 1) + '\n'
    return b'\x93NUMPY\x01\x00' + struct.pack('<H', len(hdr)) + hdr.encode() + pickle.dumps([payload])


def zipped(name, text):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(name, text)
    return b.getvalue()


def clean_tree(root):
    """A small release with every structured type, clean of leaks."""
    w(root, 'src/run.py', 'import json\nMETA = {"n": 1}\nprint(json.dumps(META))\n')
    w(root, 'src/run.sh', '#!/bin/sh\nset -e\npython3 src/run.py "$@"\n')
    w(root, 'results/summary.json', json.dumps({"cmd": "python \"src/run.py\" --fast", "n": 1}) + '\n')
    w(root, 'results/nb.ipynb', json.dumps({"cells": [], "metadata": {}, "nbformat": 4, "nbformat_minor": 5}))
    w(root, 'data/crlf.csv', 'a,b\r\n1,2\r\n3,4\r\n')
    w(root, 'data/latin1.csv', 'name,v\ncaf\xe9,1\n'.encode('latin-1'))
    w(root, 'data/comma.csv', 'id,path\n1,"data/a,b/x.csv"\n')
    w(root, 'data/t.tsv', 'a\tb\n1\t2\n')
    w(root, 'data/arr.npz', zipped('meta.txt', 'units: m\n'))
    w(root, 'results/fig.png', png_with_text('matplotlib 3.9'))
    w(root, 'README.md', 'Contact: open an issue. Bot commits by noreply' + '@' + 'anthropic.com. Icon icon@2x.png\n')
    w(root, '.gitignore', '__pycache__/\n')
    lines = []
    for p in sorted(Path(root).rglob('*')):
        if p.is_file():
            lines.append('{}  {}'.format(hashlib.sha256(p.read_bytes()).hexdigest(), p.relative_to(root).as_posix()))
    w(root, 'SHA256SUMS', '\n'.join(lines) + '\n')
    w(root, 'results/manifest.json', json.dumps(
        {"inputs": {"data/crlf.csv": hashlib.sha256(Path(root, 'data/crlf.csv').read_bytes()).hexdigest()}}))


@pytest.fixture
def pair(tmp_path):
    src, out = tmp_path / 'src', tmp_path / 'out'
    clean_tree(src)
    shutil.copytree(src, out, symlinks=True)
    return src, out


def kinds(src, out, changed=None):
    findings, _ = rc.check(src, out, changed)
    return findings


def test_a_clean_export_passes_and_writes_the_manifest(pair):
    src, out = pair
    r = run(src, out)
    assert r.returncode == 0, r.stdout + r.stderr
    manifest = (out / 'MANIFEST.sha256').read_text().splitlines()
    assert any(line.endswith('  src/run.py') for line in manifest)
    for line in manifest:
        h, rel = line.split('  ', 1)
        assert hashlib.sha256((out / rel).read_bytes()).hexdigest() == h
    assert not any(line.endswith('MANIFEST.sha256') for line in manifest)
    # a second run verifies its own manifest and still passes
    assert run(src, out).returncode == 0


# ---- the 12-14 bug and the audit's structural damage ----

def test_truncation_at_a_marker_breaks_parse_and_is_caught(pair):
    src, out = pair
    w(src, 'src/a.py', 'META = {"embargo": "X", "n": 1}\nprint(META)\n')
    w(out, 'src/a.py', 'META = {"embargo": "\nprint(META)\n')                   # deleted to end of line
    w(src, 'results/b.json', '{"policy": "X: private", "n": 1}\n')
    w(out, 'results/b.json', '{"policy": "\n')
    w(src, 'data/s.csv', 'id,note,value\n1,X,42\n')
    w(out, 'data/s.csv', 'id,note,value\n1,\n')
    w(src, 'src/d.sh', '#!/bin/sh\nif true; then echo "a"; fi\n')
    w(out, 'src/d.sh', '#!/bin/sh\nif true; then echo "\n')
    changed = w(out.parent, 'changed.txt', 'src/a.py\nresults/b.json\ndata/s.csv\nsrc/d.sh\n')
    f = kinds(src, out, changed)
    parse = {rel for k, rel, _ in f if k == 'parse'}
    assert parse == {'src/a.py', 'results/b.json', 'data/s.csv', 'src/d.sh'}
    assert run(src, out, '--changed-list', str(changed)).returncode == 2


def test_escaped_quote_damage_breaks_json(pair):
    src, out = pair
    w(src, 'results/c.json', '{"cmd": "python \\"<HOME>/run.py\\" --fast", "n": 1}\n')
    w(out, 'results/c.json', '{"cmd": "python \\"<HOME>/run.py" --fast", "n": 1}\n')   # staging regex ate a backslash
    f = kinds(src, out, w(out.parent, 'c.txt', 'results/c.json\n'))
    assert ('parse', 'results/c.json') in {(k, r) for k, r, _ in f}


def test_undeclared_changes_fail_and_name_crlf(pair):
    src, out = pair
    w(out, 'data/crlf.csv', 'a,b\n1,2\n3,4\n')
    w(out, 'src/run.py', 'import json\nMETA = {"n": 2}\nprint(json.dumps(META))\n')
    f = kinds(src, out)
    msgs = {r: m for k, r, m in f if k == 'changed'}
    assert 'CRLF->LF only' in msgs['data/crlf.csv']
    assert 'src/run.py' in msgs


def test_a_new_file_must_be_declared(pair):
    src, out = pair
    w(out, 'REFEREE.md', 'verdict\n')
    assert ('changed', 'REFEREE.md') in {(k, r) for k, r, _ in kinds(src, out)}
    assert not kinds(src, out, w(out.parent, 'c.txt', '# new\nREFEREE.md\n'))


def test_a_declared_change_keeps_lines_endings_and_encoding(pair):
    src, out = pair
    for root in (src, out):        # the declared edits below would (rightly) make these sums stale
        (root / 'SHA256SUMS').unlink()
        (root / 'results/manifest.json').unlink()
    changed = w(out.parent, 'c.txt', 'data/*.csv\nsrc/run.py\n')
    w(out, 'src/run.py', 'import json\nMETA = {"n": 2}\nprint(json.dumps(META))\n')       # same shape: fine
    assert not kinds(src, out, changed)
    w(out, 'data/crlf.csv', 'a,b\n1,2\n3,4\n')                                              # endings changed
    w(out, 'data/latin1.csv', 'name,v\ncafé,1\n'.encode('utf-8'))                           # re-encoded
    w(out, 'data/comma.csv', 'id,path\n1,"data/a,b/x.csv"\n2,"y"\n')                         # a line added
    f = {(r, m.split(' ')[0]) for k, r, m in kinds(src, out, changed) if k == 'declared'}
    assert ('data/crlf.csv', 'line') in f
    assert ('data/latin1.csv', 'encoding') in f
    assert ('data/comma.csv', 'line') in f


def test_a_binary_never_differs_even_when_declared(pair):
    src, out = pair
    w(out, 'data/arr.npz', zipped('meta.txt', 'units: km\n'))
    f = kinds(src, out, w(out.parent, 'c.txt', 'data/arr.npz\n'))
    assert any(k == 'declared' and 'binary' in m for k, r, m in f)


def test_csv_columns_must_match_src_and_be_constant(pair):
    src, out = pair
    w(out, 'data/comma.csv', 'id,path\n1,data/a,b/x.csv\n')     # quoting lost: 3 columns in a 2-column file
    f = kinds(src, out, w(out.parent, 'c.txt', 'data/comma.csv\n'))
    assert any(k == 'parse' and r == 'data/comma.csv' for k, r, _ in f)
    w(src, 'data/w.tsv', 'a\tb\tc\n1\t2\t3\n')
    w(out, 'data/w.tsv', 'a\tb\n1\t2\n')                         # constant but narrower than SRC
    f = kinds(src, out, w(out.parent, 'c2.txt', 'data/w.tsv\ndata/comma.csv\n'))
    assert any(k == 'parse' and r == 'data/w.tsv' and 'SRC' in m for k, r, m in f)


# ---- checksums: verified, never rewritten ----

def test_a_rewritten_or_stale_checksum_fails(pair):
    src, out = pair
    w(src, 'src/run.py', 'import json\nprint(1)\n')    # SRC moved on; OUT kept the old file and the old sums
    w(out, 'src/run.py', 'import json\nprint(2)\n')
    f = kinds(src, out, w(out.parent, 'c.txt', 'src/run.py\n'))
    assert any(k == 'checksum' and 'src/run.py does not match' in m for k, r, m in f)
    before = (out / 'SHA256SUMS').read_bytes()
    run(src, out, '--changed-list', str(out.parent / 'c.txt'))
    assert (out / 'SHA256SUMS').read_bytes() == before, 'release-check must never rewrite a checksum'


def test_a_missing_checksummed_file_and_a_json_manifest_hash_fail(pair):
    src, out = pair
    (out / 'results/fig.png').unlink()
    f = kinds(src, out)
    assert any(k == 'checksum' and 'results/fig.png is missing' in m for k, r, m in f)
    w(src, 'data/crlf.csv', 'a,b\n1,2\n3,4\n')
    w(out, 'data/crlf.csv', 'a,b\n1,2\n3,4\n')       # CRLF normalized upstream; manifest.json still has the old hash
    f = kinds(src, out)
    assert any(k == 'checksum' and r == 'results/manifest.json' for k, r, _ in f)


def test_bsd_style_checksum_lines_are_checked(pair):
    src, out = pair
    w(src, 'checksums.txt', 'SHA256 (src/run.py) = ' + '0' * 64 + '\n')
    shutil.copy(src / 'checksums.txt', out / 'checksums.txt')
    assert any(k == 'checksum' for k, _, _ in kinds(src, out))


# ---- layout ----

def test_git_dotfiles_and_outside_symlinks_fail(pair, tmp_path):
    src, out = pair
    w(out, '.git/HEAD', 'ref: refs/heads/main\n')
    w(src, '.env', 'TOKEN=abc\n')
    w(out, '.env', 'TOKEN=abc\n')
    w(src, 'sub/.DS_Store', b'\0\0')
    w(out, 'sub/.DS_Store', b'\0\0')
    outside = w(tmp_path, 'outside.txt', 'x\n')
    os.symlink(str(outside), str(out / 'link.txt'))
    os.symlink('src/run.py', str(out / 'inside.py'))
    f = {(k, r) for k, r, _ in kinds(src, out, w(tmp_path, 'c.txt', 'link.txt\ninside.py\n'))}
    assert {('layout', '.git'), ('layout', '.env'), ('layout', 'sub/.DS_Store'), ('layout', 'link.txt')} <= f
    assert ('layout', 'inside.py') not in f
    assert ('layout', '.gitignore') not in f


# ---- leaks: every form the audit found a scrubber missing ----

LEAKS = [
    ('src/e_space.py', 'P = "{}/My Secret Project/data.npz"\nH = "{}"\n'.format(U, U), 'home-path'),
    ('src/bare_home.py', 'H = "{}"\n'.format(U), 'home-path'),
    ('notes/case.txt', U.lower().replace('alice', 'ALICE') + '/dev/x\n', 'home-path'),
    ('notes/win.txt', 'C:\\Us' + 'ers\\alice\\dev\n', 'home-path'),
    ('results/jsonesc.json', json.dumps({"p": U + '/dev/x'}).replace('/', '\\/') + '\n', 'home-path'),
    ('results/urlenc.txt', U.replace('/', '%2F') + '%2Fdev\n', 'home-path'),
    ('results/urlenc_lower.txt', U.replace('/', '%2f') + '%2fdev\n', 'home-path'),
    ('notes/mail.txt', 'write to ' + MAIL.lower() + '\n', 'email'),
    ('notes/MAIL.txt', 'write to ' + MAIL.upper() + '\n', 'email'),
    ('notes/prompt.txt', PROMPT + '\n', 'shell-prompt'),
    ('notes/volumes.txt', 'data at ' + VOL + '\n', 'volumes-path'),
    ('notes/scratch.txt', 'see ' + TMP + '\n', 'scratch-path'),
    ('src/embargo.md', 'Result is null (' + EMBARGO + ') and p = 0.4.\n', 'embargo-marker'),
    ('src/embargo_lower.md', EMBARGO.lower() + '\n', 'embargo-marker'),
    ('data/utf16.txt', ('path {}/dev/x\n'.format(U)).encode('utf-16'), 'home-path'),
    ('data/utf16le_nobom.txt', ('path {}/dev/x\n'.format(U)).encode('utf-16-le'), 'home-path'),
    ('data/obj.npy', npy_object({'src': U + '/dev/x.fits'}), 'home-path'),
    ('data/m.npz', zipped('meta.txt', U + '/dev/x'), 'home-path'),
    ('data/nested.zip', zipped('inner.zip', zipped('deep.txt', MAIL)), 'email'),
    ('data/member_name.zip', zipped(U.strip('/') + '/x.txt', 'ok'), 'home-path'),
    ('results/fig.png', png_with_text(U + '/dev/plot.py'), 'home-path'),
    ('results/figz.png', png_with_ztxt('made by ' + MAIL), 'email'),
    ('results/q.pkl', pickle.dumps({'p': U + '/dev/x'}), 'home-path'),
    ('data/u.csv.gz', gzip.compress(('id,p\n1,{}/x\n'.format(U)).encode()), 'home-path'),
    ('results/n.ipynb', json.dumps({"cells": [{"cell_type": "code", "outputs": [{"text": [U + "/dev/x\n"]}],
                                               "source": ["1"]}], "metadata": {}, "nbformat": 4,
                                    "nbformat_minor": 5}), 'home-path'),
    ('results/exif.jpg', b'\xff\xd8\xff\xe1\x00\x40Exif\x00\x00MM\x00*\x00' + (U + '/Pictures').encode() + b'\x00\xff\xd9',
     'home-path'),
]


@pytest.mark.parametrize('rel,data,label', LEAKS, ids=[x[0] for x in LEAKS])
def test_every_leak_form_is_found(pair, rel, data, label):
    src, out = pair
    w(src, rel, data)
    w(out, rel, data)                      # identical to SRC: only the leak scan can catch it
    f = kinds(src, out)
    assert any(k == 'leak' and r == rel and m.startswith(label) for k, r, m in f), f


def test_placeholders_and_public_addresses_pass(pair):
    src, out = pair
    text = ('cd /Us' + 'ers/you/project; ls /ho' + 'me/runner/work; /Us' + 'ers/Shared; /Us' + 'ers/<name>/x\n'
            'xurl /2/us' + 'ers/1001/likes; https://api.github.com/us' + 'ers/octocat; /Us' + 'ers/x/dev\n'
            'Co-Authored-By: Claude <noreply' + '@' + 'anthropic.com>\nsee user' + '@' + 'example.com\n')
    w(src, 'docs/ok.md', text)
    w(out, 'docs/ok.md', text)
    assert not kinds(src, out)


def test_private_patterns_come_from_a_local_file(pair, tmp_path, monkeypatch):
    src, out = pair
    w(src, 'src/kb.py', 'KB = "~/codename-vault"\n')
    w(out, 'src/kb.py', 'KB = "~/codename-vault"\n')
    assert not kinds(src, out)
    pats = w(tmp_path, 'private.patterns', '# local only\nprivate-path\tcodename-vault\nallow\tnothing-here\n')
    monkeypatch.setenv('RSTACK_RELEASE_CHECK_PATTERNS', str(pats))
    assert any(k == 'leak' and m.startswith('private-path') for k, r, m in kinds(src, out))
    w(src, 'src/kb.py', 'KB = "~/CODENAME-VAULT"\n')
    w(out, 'src/kb.py', 'KB = "~/CODENAME-VAULT"\n')
    assert any(k == 'leak' for k, r, m in kinds(src, out)), 'private patterns are case-insensitive'
    # the egress-gate pattern file is read too
    egress = tmp_path / 'egress'
    w(egress, 'patterns.txt', 'machine-id\tmy-box-name\n')
    monkeypatch.setenv('RSTACK_EGRESS_DIR', str(egress))
    w(src, 'notes.txt', 'built on MY-BOX-NAME\n')
    w(out, 'notes.txt', 'built on MY-BOX-NAME\n')
    assert any(k == 'leak' and r == 'notes.txt' for k, r, m in kinds(src, out))


def test_no_private_pattern_is_in_the_repo():
    text = TOOL.read_text()
    assert 'ricardo' not in text.lower()
    assert not (REPO / 'rstack/tools/release-check.patterns').exists()


def test_an_unreadable_container_fails_closed(pair):
    src, out = pair
    bad = b'PK\x03\x04' + b'\0' * 40
    w(src, 'data/bad.zip', bad)
    w(out, 'data/bad.zip', bad)
    assert any(k == 'leak' and 'cannot scan' in m for k, r, m in kinds(src, out))


def test_usage_errors_are_nonzero(tmp_path):
    (tmp_path / 'a').mkdir()
    assert run(tmp_path / 'a', tmp_path / 'missing').returncode != 0
    assert run(tmp_path / 'a', tmp_path / 'a').returncode != 0
