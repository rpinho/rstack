"""Local paper screens. Counts are null for unavailable checks, zero for clean checks."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

WORKER = Path(__file__).resolve()
VENV_PYTHON = WORKER.parents[1] / ".venv" / "bin" / "python"
MODULES = ("phacking", "statcheck_grim", "carlisle_rng", "papermill_synthetic", "image_dup")
PAPER_FIELDS = ("paper_dir", "paper_path", "xml_path", "full_text_path", "source_path")
SUPPORTED = {".xml", ".nxml", ".md", ".txt", ".html", ".htm", ".csv", ".tsv"}


def _summary(receipt):
    counts = {}
    for name in MODULES:
        report = receipt.get("module_reports", {}).get(name)
        reports = report if isinstance(report, list) else [report]
        key = "p_hacking" if name == "phacking" else name
        counts[key] = sum(len(r["findings"]) for r in reports) if report is not None else None
    counts["max_severity"] = receipt.get("severity_summary", {}).get("max_severity")
    return counts


def _carried_summary(item):
    # RCT backlog entries already have a screen. Never copy raw receipts into manifests.
    summary = _summary({})
    prior = item.get("sleuth_arsenal")
    if isinstance(prior, dict):
        for key in summary:
            value = prior.get(key)
            if key == "max_severity":
                if value in ("None", "Info", "Minor", "Major", "Fatal"):
                    summary[key] = value
            elif type(value) is int and value >= 0:
                summary[key] = value
    return summary


def screen_paper(item, root: Path, cache: dict, *, confined=False):
    """Use a dedicated paper directory for figures and supplements, never a shared parent."""
    field = next((k for k in PAPER_FIELDS if item.get(k)), None)
    if field is None:
        return _summary({}) if confined else _carried_summary(item)
    try:
        root = root.resolve()
        target = (root / item[field]).resolve()
        if confined and not target.is_relative_to(root):
            return _summary({})
        if target.is_dir():
            if field not in ("paper_dir", "paper_path") or root.is_relative_to(target):
                return _summary({})
        elif target.suffix.lower() not in SUPPORTED or not target.is_file():
            return _summary({})
        if target not in cache:
            # Bound expensive image comparisons and isolate optional numpy imports.
            cache[target] = _summary({})
            proc = subprocess.run(
                [str(VENV_PYTHON) if VENV_PYTHON.is_file() else sys.executable,
                 str(WORKER), "--input", str(target)],
                capture_output=True, timeout=10, check=True,
            )
            cache[target] = json.loads(proc.stdout)
        return cache[target]
    except (OSError, ValueError, TypeError, RuntimeError, KeyError, subprocess.SubprocessError):
        return _summary({})


if __name__ == "__main__":
    # Only the isolated child imports numpy or handles full forensic receipts.
    sys.path.insert(0, str(WORKER.parents[1]))
    from tools.sleuth_arsenal.scan import scan_target

    if len(sys.argv) != 3 or sys.argv[1] != "--input":
        raise SystemExit("Usage: factory_arsenal.py --input PATH")
    target = Path(sys.argv[2])
    if target.is_dir() and any(p.is_symlink() for p in target.rglob("*")):
        raise SystemExit("Use a self-contained paper directory")
    print(json.dumps(_summary(scan_target(target))))
