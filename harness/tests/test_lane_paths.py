"""lane_dirs lists lanes only: 11-29, copies beside a lane doubled `rh ideas show` and broke `rh lanes cadence`."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lane_paths import lane_dirs


def test_dotted_copies_beside_a_lane_are_not_lanes(tmp_path):
    for name in ('math', 'math.m5-mirror-1127', 'open-source', 'open-source.m5-pre-cut-1130', 'lean-svm'):
        (tmp_path / 'lanes' / name).mkdir(parents=True)
    assert [p.name for p in lane_dirs(tmp_path)] == ['lean-svm', 'math', 'open-source']


def test_dotted_copies_moved_to_scratch_as_symlinks_are_quiet(tmp_path, capsys):
    # 12-11: after the 11-30 Scratch move these copies are symlinks; each rh call printed "invalid lane name".
    (tmp_path / 'lanes' / 'math').mkdir(parents=True)
    (tmp_path / 'elsewhere').mkdir()
    (tmp_path / 'lanes' / 'math.m5-mirror-1127').symlink_to(tmp_path / 'elsewhere')
    assert [p.name for p in lane_dirs(tmp_path)] == ['math']
    assert capsys.readouterr().err == ''
