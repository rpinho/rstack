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
    findings, _, _ = rc.check(src, out, changed)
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


# ---- 12-15 second pass: unshipped inputs, declared scrubs, email and card false positives ----

def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def add_sums(root, entries):
    w(root, 'inputs.sha256', ''.join('{}  {}\n'.format(h, p) for p, h in entries))


def test_unshipped_inputs_fail_without_the_flag_and_are_info_with_it(pair, tmp_path):
    src, out = pair
    raw = 'raw download\n'
    # raw/a.csv: fetched by script, absent from SRC too. raw/b.csv: in SRC but not shipped, and in no manifest.
    w(src, 'raw/b.csv', 'x,y\n1,2\n')
    for root in (src, out):
        add_sums(root, [('raw/a.csv', sha(raw)), ('raw/b.csv', sha('x,y\n1,2\n'))])
    f = kinds(src, out)
    assert {m.split(': ', 1)[1] for k, r, m in f if k == 'checksum'} == {'raw/a.csv is missing', 'raw/b.csv is missing'}
    findings, _, infos = rc.check(src, out, allow_unshipped=True)
    assert [m for k, r, m in findings if k == 'checksum'] == ['inputs.sha256:2: raw/b.csv is missing']
    assert [(k, w_) for k, w_, _ in infos] == [('unshipped', 'inputs.sha256:1')]
    fetch = w(tmp_path, 'FETCH.tsv', 'path\turl\nraw/b.csv\thttps://example.org/b.csv\n')
    findings, _, infos = rc.check(src, out, allow_unshipped=True, fetch_manifests=[fetch])
    assert not findings and len(infos) == 2
    r = run(src, out, '--allow-unshipped', '--fetch-manifest', str(fetch))
    assert r.returncode == 0 and 'INFO 2 unshipped' in r.stdout, r.stdout
    # a shipped file with a wrong hash still fails under the flag
    w(out, 'raw/a.csv', 'tampered\n')
    findings, _, _ = rc.check(src, out, changed_list=w(tmp_path, 'c.txt', 'raw/a.csv\n'), allow_unshipped=True,
                              fetch_manifests=[fetch])
    assert any(k == 'checksum' and 'raw/a.csv does not match' in m for k, r, m in findings)


def scrub_pair(src, out):
    before = 'P = "<scrubbed-later>/x.fits"\nprint(P)\n'
    after = 'P = "data/x.fits"\nprint(P)\n'
    w(src, 'src/paths.py', before)
    w(out, 'src/paths.py', after)
    for root in (src, out):
        add_sums(root, [('src/paths.py', sha(before))])      # the sums were made on the source tree
    return before, after


def test_a_declared_scrub_passes_only_with_the_source_hash(pair, tmp_path):
    src, out = pair
    before, after = scrub_pair(src, out)
    assert any(k == 'checksum' for k, _, _ in kinds(src, out, w(tmp_path, 'none.txt', '# nothing\n')))
    changed = w(tmp_path, 'c.txt', 'src/paths.py\n')
    findings, _, infos = rc.check(src, out, changed)
    assert not findings and [k for k, _, _ in infos] == ['scrubbed']
    # the recorded hash is not the source's: still a finding
    for root in (src, out):
        add_sums(root, [('src/paths.py', sha('something else\n'))])
    assert any(k == 'checksum' for k, _, _ in kinds(src, out, changed))


def test_staging_changes_tsv_pins_both_hashes(pair, tmp_path):
    src, out = pair
    before, after = scrub_pair(src, out)
    good = 'path\tsource_sha256\tstaged_sha256\nsrc/paths.py\t{}\t{}\n'.format(sha(before), sha(after))
    w(out, 'STAGING_CHANGES.tsv', good)                    # picked up from OUT, and not itself "new"
    findings, _, infos = rc.check(src, out)
    assert not findings, findings
    assert [k for k, _, _ in infos] == ['scrubbed']
    # OUT drifted after staging: the staged hash no longer matches
    w(out, 'src/paths.py', 'P = "data/y.fits"\nprint(P)\n')
    assert any(k == 'checksum' for k, _, _ in kinds(src, out))
    # a staging file that names a different source hash: still a finding
    w(out, 'src/paths.py', after)
    w(out, 'STAGING_CHANGES.tsv', 'src/paths.py\t{}\t{}\n'.format(sha('other'), sha(after)))
    assert any(k == 'checksum' for k, _, _ in kinds(src, out))
    staging = w(tmp_path, 'S.tsv', good)
    (out / 'STAGING_CHANGES.tsv').unlink()
    (out / 'MANIFEST.sha256').unlink()                     # the earlier pass listed the staging file
    findings, _, _ = rc.check(src, out, staging_changes=staging)
    assert not findings
    assert run(src, out, '--staging-changes', str(staging)).returncode == 0


def test_code_is_not_an_email(pair):
    src, out = pair
    code = ('x = B' + '@np.linalg.lstsq(A, y)[0]\nz = W' + '@self.weights.T\nq = a' + '@b.reshape(3)\n'
            'r = M' + '@torch.eye(3)\n')
    w(src, 'src/mm.py', code)
    w(out, 'src/mm.py', code)
    assert not kinds(src, out)
    w(src, 'notes.md', 'mail ' + MAIL + '\n')
    w(out, 'notes.md', 'mail ' + MAIL + '\n')
    assert any(k == 'leak' and m.startswith('email') for k, r, m in kinds(src, out))


def test_card_patterns_need_luhn_an_issuer_and_no_hex_run(pair, tmp_path, monkeypatch):
    src, out = pair
    pats = w(tmp_path, 'p.txt', 'card\t(?<![\\d.,])(?:\\d[ -]?){12,18}\\d(?![\\d.,])\n')
    monkeypatch.setenv('RSTACK_RELEASE_CHECK_PATTERNS', str(pats))
    visa = ['4012', '8888', '8888', '1881']                # the published Visa test number, split for the gate
    h = 'ab' + ''.join(visa) + 'cd' + '0' * 30             # Luhn-valid, but inside a hash
    benign = 'shape 4096 4096 4096 4096\nsha {}\nid 1234 5678 9012 3456\n'.format(h)
    w(src, 'notes.txt', benign)
    w(out, 'notes.txt', benign)
    assert not kinds(src, out)
    card = 'card ' + ' '.join(visa) + '\n'
    w(src, 'pay.txt', card)
    w(out, 'pay.txt', card)
    assert any(k == 'leak' and r == 'pay.txt' and m.startswith('card') for k, r, m in kinds(src, out))
    assert rc.luhn(''.join(visa)) and not rc.luhn(''.join(visa)[:-1] + '2')


def test_json_content_keys_of_lf_normalized_crlf_files_verify_as_info(pair):
    src, out = pair
    crlf = b'a,b\r\n1,2\r\n'
    keys = json.dumps({"results": {"data/k.csv": sha(crlf.replace(b'\r\n', b'\n'))}})
    for root in (src, out):
        w(root, 'data/k.csv', crlf)
        w(root, 'expected.json', keys)
    findings, _, infos = rc.check(src, out)
    assert not findings, findings
    assert [k for k, _, _ in infos] == ['lf-normalized']
    # a hash that matches neither the bytes nor the LF-normalized content still fails
    for root in (src, out):
        w(root, 'expected.json', json.dumps({"results": {"data/k.csv": sha(b'other')}}))
    assert any(k == 'checksum' and r == 'expected.json' for k, r, _ in kinds(src, out))
    # sha256sum files stay byte-exact
    for root in (src, out):
        (root / 'expected.json').unlink()
        add_sums(root, [('data/k.csv', sha(crlf.replace(b'\r\n', b'\n')))])
    assert any(k == 'checksum' and r == 'inputs.sha256' for k, r, _ in kinds(src, out))


def npy_raw(descr, payload, shape='(1,)'):
    hdr = "{{'descr': '{}', 'fortran_order': False, 'shape': {}, }}".format(descr, shape)
    hdr = hdr + ' ' * (118 - len(hdr) - 1) + '\n'
    return b'\x93NUMPY\x01\x00' + struct.pack('<H', len(hdr)) + hdr.encode() + payload


def test_numeric_npy_payloads_are_not_scanned_as_text(pair):
    src, out = pair
    noise = (b'\x01R' + b'@' + b'i.Rh\x02' + (U + '/x').encode() + b'\x00') * 4   # bytes that read as text
    numeric = npy_raw('<f8', noise + b'\0' * (8 - len(noise) % 8))
    for root in (src, out):
        w(root, 'data/f.npy', numeric)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('f.npy', numeric)
    for root in (src, out):
        w(root, 'data/arrs.npz', buf.getvalue())
    assert not kinds(src, out)
    # a str (UTF-32) array and an object array are text: still scanned
    text = npy_raw('<U20', (U + '/dev/x').ljust(20).encode('utf-32-le'))
    for root in (src, out):
        w(root, 'data/s.npy', text)
    assert any(k == 'leak' and r == 'data/s.npy' for k, r, _ in kinds(src, out))


def test_a_big_numeric_npz_scans_fast(pair):
    import time
    src, out = pair
    big = npy_raw('<f8', os.urandom(20 * 1024 * 1024), '(2621440,)')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_STORED) as z:
        z.writestr('window.npy', big)
    for root in (src, out):
        w(root, 'data/window.npz', buf.getvalue())
    t = time.time()
    kinds(src, out)
    assert time.time() - t < 20


def test_a_ragged_csv_identical_to_src_is_info(pair):
    src, out = pair
    archive = '# query: archive x\n# rows: 2\nra,dec,mag\n1,2,3\n4,5,6\n'
    for root in (src, out):
        w(root, 'data/q.csv', archive)
    assert not kinds(src, out)          # same raggedness as SRC: the export did not change the columns
    # a parse failure the export did not cause (identical bytes) is INFO, not a finding
    for root in (src, out):
        w(root, 'results/broken.json', '{"truncated upstream": \n')
    findings, _, infos = rc.check(src, out)
    assert not findings and [k for k, _, _ in infos] == ['parse-unchanged']
    for root in (src, out):
        (root / 'results/broken.json').unlink()
    (out / 'MANIFEST.sha256').unlink()             # written by the pass above
    # changed but keeping the same raggedness as SRC: a declared edit passes
    w(out, 'data/q.csv', archive.replace('archive x', 'archive y'))
    assert not kinds(src, out, w(out.parent, 'c.txt', 'data/q.csv\n'))
    # an export that breaks the columns still fails
    w(out, 'data/q.csv', '# query: archive x\n# rows: 2\nra,dec,mag\n1,2\n4,5,6\n')
    assert any(k == 'parse' for k, _, _ in kinds(src, out, out.parent / 'c.txt'))


def test_a_bytes_array_of_headers_is_scanned_as_text(pair):
    src, out = pair
    card = ('HISTORY made in ' + U + '/dev/x').ljust(80).encode() + b'\0' * 160
    for root in (src, out):
        w(root, 'data/headers.npy', npy_raw('|S240', card))
    assert any(k == 'leak' and r == 'data/headers.npy' and m.startswith('home-path') for k, r, m in kinds(src, out))
