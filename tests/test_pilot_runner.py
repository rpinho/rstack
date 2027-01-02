#!/usr/bin/env python3
"""Unit tests for tools/pilot_runner.py verdict parsing and backlog registration."""

from __future__ import annotations

import json
from pathlib import Path

from tools.pilot_runner import parse_pilot_verdict, register_pilot_to_backlog


def test_parse_pilot_verdict(tmp_path: Path):
    go_md = tmp_path / "go.md"
    go_md.write_text("# Pilot\nVerdict: **GO**\nPrimary data downloaded.\n", encoding="utf-8")
    assert parse_pilot_verdict(go_md) == "GO"

    nogo_md = tmp_path / "nogo.md"
    nogo_md.write_text("# Pilot\nVerdict: NO-GO (paywalled dataset)\n", encoding="utf-8")
    assert parse_pilot_verdict(nogo_md) == "NO-GO"

    assert parse_pilot_verdict(tmp_path / "missing.md") == "UNKNOWN"


def test_register_pilot_to_backlog(tmp_path: Path):
    backlog = tmp_path / "publish_backlog.json"
    backlog.write_text(json.dumps({"schema_version": 2, "items": []}), encoding="utf-8")
    work_dir = tmp_path / "pilots" / "test-pilot"
    work_dir.mkdir(parents=True)

    ok = register_pilot_to_backlog(
        {"id": "k2-18b-recheck", "title": "K2-18b Spectra Pilot", "hub_repo": "rpinho/space"},
        work_dir,
        backlog_path=backlog,
    )
    assert ok is True
    data = json.loads(backlog.read_text(encoding="utf-8"))
    assert len(data["items"]) == 1
    item = data["items"][0]
    assert item["id"] == "pilot-k2-18b-recheck"
    assert item["status"] == "PILOT_GO"
    assert item["ready_to_publish"] == "NO"
    assert item["source"] == "pilot_runner"
