"""Tests for rstack/tools/swarm-watchdog (cross-harness persistent swarm watchdog)."""
import importlib.machinery
import importlib.util
import os
from pathlib import Path


def _load_watchdog():
    p = Path(__file__).resolve().parents[1] / "tools" / "swarm-watchdog"
    loader = importlib.machinery.SourceFileLoader("swarm_watchdog", str(p))
    spec = importlib.util.spec_from_loader("swarm_watchdog", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def test_classifies_done_active_and_stalled(tmp_path):
    wd = _load_watchdog()
    now = 1_700_000_000.0

    # 1. DONE lane (GRIEF.md + FRESH_CLONE_EXACT_MATCH in STATUS.md, even if old)
    done = tmp_path / "lane_done"
    done.mkdir()
    (done / "FREEZE.md").write_text("frozen")
    (done / "ASSUMPTIONS.md").write_text("assumptions")
    (done / "GRIEF.md").write_text("grief")
    (done / "STATUS.md").write_text("COMPLETE\nFRESH_CLONE_EXACT_MATCH=OK\n")
    for p in list(done.iterdir()) + [done]:
        os.utime(p, (now - 7200, now - 7200))

    # 2. ACTIVE lane (recent mtime)
    active = tmp_path / "lane_active"
    active.mkdir()
    (active / "FREEZE.md").write_text("frozen")
    for p in list(active.iterdir()) + [active]:
        os.utime(p, (now - 300, now - 300))

    # 3. STALLED lane (old mtime, has FREEZE, no DONE marker)
    stalled = tmp_path / "lane_stalled"
    stalled.mkdir()
    (stalled / "FREEZE.md").write_text("frozen")
    for p in list(stalled.iterdir()) + [stalled]:
        os.utime(p, (now - 5400, now - 5400))

    # 4. NO_FREEZE_STALLED lane
    nofreeze = tmp_path / "lane_nofreeze"
    nofreeze.mkdir()
    (nofreeze / "notes.txt").write_text("hi")
    for p in list(nofreeze.iterdir()) + [nofreeze]:
        os.utime(p, (now - 5400, now - 5400))

    res = {r["lane"]: r for r in wd.scan_root(tmp_path, now_ts=now, stale_mins=45.0)}
    assert res["lane_done"]["state"] == "DONE"
    assert res["lane_active"]["state"] == "ACTIVE"
    assert res["lane_stalled"]["state"] == "STALLED"
    assert res["lane_nofreeze"]["state"] == "NO_FREEZE_STALLED"


def test_main_exit_code_zero_when_healthy(tmp_path):
    wd = _load_watchdog()
    lane = tmp_path / "healthy"
    lane.mkdir()
    (lane / "FREEZE.md").write_text("frozen")
    assert wd.main(["--root", str(tmp_path), "--stale-mins", "60"]) == 0


def test_only_current_lanes_and_skips_data(tmp_path):
    wd = _load_watchdog()
    now = 1_700_000_000.0
    old = tmp_path / "old_lane_1101"
    old.mkdir()
    (old / "STATUS.md").write_text("x")
    for p in list(old.iterdir()) + [old]:
        os.utime(p, (now - 30 * 86400, now - 30 * 86400))
    cur = tmp_path / "cur_lane_1213"
    cur.mkdir()
    (cur / "FREEZE.md").write_text("frozen")
    data = cur / "data"
    data.mkdir()
    (data / "huge.bin").write_text("x")
    os.utime(data / "huge.bin", (now, now))  # fresh data file must NOT count as lane activity
    for p in [cur / "FREEZE.md", cur]:
        os.utime(p, (now - 3600, now - 3600))
    os.utime(data, (now - 3600, now - 3600))
    ref = tmp_path / "cur_lane_1213_referee"
    ref.mkdir()
    (ref / "x.md").write_text("x")

    res = {r["lane"]: r for r in wd.scan_root(tmp_path, now_ts=now, stale_mins=45.0)}
    assert set(res) == {"cur_lane_1213"}            # old lane and referee sibling excluded
    assert res["cur_lane_1213"]["state"] == "STALLED"  # data/ activity ignored

    res = wd.scan_root(tmp_path, now_ts=now, stale_mins=45.0, match=["old_*"])
    assert [r["lane"] for r in res] == ["old_lane_1101"]
    res = wd.scan_root(tmp_path, now_ts=now, stale_mins=45.0, lanes={"cur_lane_1213_referee"})
    assert [r["lane"] for r in res] == ["cur_lane_1213_referee"]
