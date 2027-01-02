"""Offline factory integration tests using synthetic local paper artifacts."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

import pytest

from tools import assembly_line as line
from tools import cosmic_wishlist_factory as cosmic
from tools import disease_rct_factory as rct


@pytest.fixture
def assembly(tmp_path, monkeypatch):
    for name in ("IDEAS_BACKLOG_PATH", "PUBLISH_BACKLOG_PATH", "IDEAS_RUNNER_LATEST",
                 "VELOCITY_PATH", "LEDGER_PATH"):
        monkeypatch.setattr(line, name, tmp_path / name)
    monkeypatch.setattr(line, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(line, "STATE_DIR", tmp_path)
    monkeypatch.setattr(line, "ASSEMBLY_STATE_DIR", tmp_path)
    monkeypatch.setattr(line, "RSTATE_TOOL", tmp_path / "unused")
    monkeypatch.setattr(line, "_refresh_ideas_loop", lambda **kw: ({}, "test"))
    monkeypatch.setattr(line, "_log_heartbeat_if_changed", lambda *a: False)
    monkeypatch.setattr(line._br, "save_backlog", lambda *a, **kw: None)
    return tmp_path


def test_assembly_all_detectors_and_gate(assembly, monkeypatch):
    paper = assembly / "trial"
    paper.mkdir()
    (paper / "text.xml").write_text("<article>p = 0.042. Marginally significant.</article>")
    for i in range(2):
        (paper / f"table{i}.csv").write_text("a,b\n1,2\n2,3\n")
        (paper / f"panel{i}.pgm").write_bytes(b"P5\n32 32\n255\n" + bytes(range(256)) * 4)
    (assembly / "bad_SEED.md").write_text("# No review")
    (assembly / "good_SEED.md").write_text("**Refereed by:** Claude + Codex\n## Quality Gate\n## Cuts")
    row = dict(title="Synthetic trial", status="READY", paper_dir="trial")
    items = [dict(row, id="a", seed_path="bad_SEED.md"),
             dict(row, id="b", source="missing_SEED.md"),
             dict(row, id="c", seed_file="good_SEED.md")]
    for path in (line.IDEAS_BACKLOG_PATH, line.PUBLISH_BACKLOG_PATH):
        path.write_text(json.dumps({"items": items}))
    monkeypatch.setattr(sys, "argv", ["assembly_line", "--run", "--json"])
    assert line.main() == 0
    manifest = json.loads((assembly / "latest.json").read_text())
    ideas = manifest["stage1_ideas"]["top5"]
    studies = manifest["stage2_story"]["ready_studies"]
    assert [i["id"] for i in ideas] == [i["id"] for i in studies] == ["c"]
    screen = ideas[0]["sleuth_arsenal"]
    assert screen == studies[0]["sleuth_arsenal"]
    assert screen["image_dup"] > 0
    assert screen["max_severity"] in ("Major", "Fatal")
    assert all(isinstance(screen[k], int) for k in
               ("p_hacking", "statcheck_grim", "papermill_synthetic", "carlisle_rng"))
    assert str(assembly) not in json.dumps(screen)


def test_registration_rejects_whole_batch(assembly, monkeypatch):
    batch = assembly / "batch.json"
    batch.write_text(json.dumps([{"id": "a"}, {"id": "b", "seed_path": "unknown_SEED.md"}]))
    monkeypatch.setattr(sys, "argv", ["assembly_line", "--register-result", str(batch)])
    monkeypatch.setattr(line._br, "load_backlog", lambda: {"items": []})
    monkeypatch.setattr(line._br, "register_or_update_item", lambda *a, **kw: pytest.fail())
    assert line.main() == 46


def test_cosmic_refuses_before_probe(tmp_path, monkeypatch):
    seed = tmp_path / "bad_SEED.md"
    seed.write_text("# Unreviewed")
    monkeypatch.setattr(cosmic, "SEED", seed)
    with pytest.raises(ValueError, match="UNREFEREED_FACTORY_SEED"):
        cosmic.run_probe(tmp_path / "state")
    assert not (tmp_path / "state").exists()


def test_failed_and_inapplicable_scans(tmp_path, monkeypatch):
    (tmp_path / "paper.txt").write_text("text")

    def timeout(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, kw["timeout"])

    monkeypatch.setattr(subprocess, "run", timeout)
    for path in ("paper.txt", "absent.xml", ".", "../outside", 42):
        screen = line.screen_paper({"paper_path": path}, tmp_path, {}, confined=True)
        assert len(screen) == 6 and all(v is None for v in screen.values())


def test_rct_run_screens_before_filter_and_reuses_paper(tmp_path, monkeypatch):
    for name in ("FACTORY_STATE_DIR", "STATE_FILE", "LOCK_FILE", "RUNS_DIR", "WORK_DIR"):
        monkeypatch.setattr(rct, name, tmp_path / name)
    registered = []
    monkeypatch.setattr(rct, "_run_backlog_register", lambda rows, path: registered.extend(rows) or {})
    monkeypatch.setattr(rct, "_enqueue_verified_factory_run", lambda *a: [])
    monkeypatch.setattr(rct, "_run_rstate_sync", lambda **kw: {})
    run = subprocess.run
    scans = []

    def worker(cmd, **kwargs):
        if "--input" in cmd:
            scans.append(cmd[-1])
            return run(cmd, **kwargs)
        work = Path(cmd[cmd.index("-C") + 1])
        assert "paper_dir" in cmd[-1]
        paper = work / "papers" / "example"
        paper.mkdir(parents=True)
        (paper / "text.txt").write_text("No significant difference.")
        rows = [dict(paper_dir="papers/example", severity="Not an error"),
                dict(paper_dir="papers/example", verified=True, severity="Major"),
                dict(severity="Minor")]
        (work / "result.json").write_text(json.dumps({"findings": rows}))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(subprocess, "run", worker)
    args = argparse.Namespace(slice=None, model="offline", reasoning_effort="high",
                              skip_preflight=True, timeout=30)
    assert rct.cmd_run(args) == 0
    record = json.loads(next(rct.RUNS_DIR.glob("*.json")).read_text())
    clean, major, missing = record["parsed_result"]["findings"]
    assert len(scans) == len(registered) == 1
    assert clean["sleuth_arsenal"] == major["sleuth_arsenal"] == registered[0]["sleuth_arsenal"]
    assert clean["sleuth_arsenal"] == dict(p_hacking=0, statcheck_grim=0, carlisle_rng=None,
                                          papermill_synthetic=0, image_dup=None, max_severity="None")
    assert missing["sleuth_arsenal"]["max_severity"] is None


def test_existing_screen_carries_only_compact_fields(assembly):
    prior = {"max_severity": "Major", "image_dup": 2, "input_path": "private",
             "p_hacking": {"findings": ["raw"]}}
    row = {"id": "a", "status": "READY", "title": "Trial", "sleuth_arsenal": prior}
    line.PUBLISH_BACKLOG_PATH.write_text(json.dumps({"items": [row]}))
    story, _ = line.run_stage2_story()
    assert story["ready_studies"][0]["sleuth_arsenal"] == dict(
        p_hacking=None, statcheck_grim=None, carlisle_rng=None, papermill_synthetic=None,
        image_dup=2, max_severity="Major",
    )
