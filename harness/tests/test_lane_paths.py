"""lane_dirs lists lanes only: 11-29, copies beside a lane doubled `rh ideas show` and broke `rh lanes cadence`."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lane_paths import lane_dirs


def test_dotted_copies_beside_a_lane_are_not_lanes(tmp_path):
    for name in ('math', 'math.m5-mirror-1127', 'open-source', 'open-source.m5-pre-cut-1130', 'lean-svm'):
        (tmp_path / 'lanes' / name).mkdir(parents=True)
    assert [p.name for p in lane_dirs(tmp_path)] == ['lean-svm', 'math', 'open-source']
