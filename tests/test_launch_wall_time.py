"""11-29 (ideas): a spec's 'Wall time: 3 hours' was killed by launch.sh's 90-minute default (exit 124) after it
shipped. The launcher's block that reads the spec's Wall time is run here as written in launch.sh."""
from pathlib import Path
import re
import subprocess

import pytest

BLOCK = re.search(r'^if \[\[ -z \$timeout_explicit.*?^fi$',
                  (Path(__file__).resolve().parents[1] / 'tools/launch.sh').read_text(), re.S | re.M).group(0)


@pytest.mark.parametrize('line,explicit,want', [
    ('Wall time: 3 hours.', '', 10800), ('Wall time: 2.5 h', '', 9000), ('Wall time: 45 minutes', '', 5400),
    ('Wall time: 200 min', '', 12000), ('no wall line', '', 5400), ('Wall time: 3 hours', '1', 5400)])
def test_the_specs_wall_time_is_the_clock_unless_set(tmp_path, line, explicit, want):
    spec = tmp_path / 'job.md'
    spec.write_text('Do it.\n' + line + '\n')
    script = f'LAUNCH_TIMEOUT_SECONDS=5400; spec={spec}; timeout_explicit={explicit}\n{BLOCK}\nprint -r -- $LAUNCH_TIMEOUT_SECONDS'
    out = subprocess.run(['zsh', '-c', script], capture_output=True, text=True, check=True).stdout.strip()
    assert int(out) == want
