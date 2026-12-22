"""An unknown flag must fail: xlint used to lint the flag itself and print PASS for unchecked text."""
import subprocess
import sys
from pathlib import Path

XLINT = Path(__file__).resolve().parents[1] / 'skills/x-publish/scripts/xlint.py'


def run(*args):
    return subprocess.run([sys.executable, str(XLINT), *args], capture_output=True, text=True)


def test_unknown_flag_fails_in_either_position():
    for args in (('--video', 'some text'), ('some text', '--video')):
        r = run(*args)
        assert r.returncode != 0 and 'unknown flag --video' in r.stderr


def test_known_flag_still_lints_the_text():
    assert run('--reply', 'I checked it and the number holds.').returncode == 0
