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
