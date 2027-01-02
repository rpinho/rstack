#!/usr/bin/env python3
"""Unified CLI Orchestrator for the 52-Sleuth Open-Science Forensic Arsenal.

Usage:
  python3 tools/sleuth_arsenal/scan.py --input <xml_or_text_or_csv_or_dir> [--output receipt.json]
  python3 tools/sleuth_arsenal/scan.py --input paper.xml --detectors phacking,statcheck,papermill

Runs deterministically with zero API keys and zero network calls.
Safe under `python3 -O` (`ast.Assert == 0`).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

# Allow direct script execution (`python3 tools/sleuth_arsenal/scan.py`) as well as package import
if __package__ in (None, ""):
    _repo_root = Path(__file__).resolve().parents[2]
    if str(_repo_root) not in sys.path:
        sys.path.insert(0, str(_repo_root))
    from tools.sleuth_arsenal.carlisle_rng import analyze_carlisle_rng
    from tools.sleuth_arsenal.image_dup import IMAGE_EXTENSIONS, scan_image_directory
    from tools.sleuth_arsenal.papermill_synthetic import analyze_papermill_synthetic
    from tools.sleuth_arsenal.phacking import analyze_phacking
    from tools.sleuth_arsenal.statcheck_grim import analyze_statcheck_grim
else:
    from .carlisle_rng import analyze_carlisle_rng
    from .image_dup import IMAGE_EXTENSIONS, scan_image_directory
    from .papermill_synthetic import analyze_papermill_synthetic
    from .phacking import analyze_phacking
    from .statcheck_grim import analyze_statcheck_grim

ALL_DETECTORS: tuple[str, ...] = (
    "phacking",
    "statcheck",
    "carlisle",
    "papermill",
    "image",
)
SEVERITY_RANK: dict[str, int] = {
    "None": 0,
    "Info": 1,
    "Minor": 2,
    "Major": 3,
    "Fatal": 4,
}
TEXT_EXTENSIONS: frozenset[str] = frozenset({".xml", ".nxml", ".md", ".txt", ".html", ".htm"})
CSV_EXTENSIONS: frozenset[str] = frozenset({".csv", ".tsv"})

_P_CELL_RE = re.compile(r"^(?:p\s*=\s*)?(0?\.\d+|1(?:\.0+)?)$", re.I)


def extract_jats_xml(xml_path: Path) -> tuple[str, list[float]]:
    """Extract clean full text and Table 1 baseline p-values (if present) from PMC JATS XML."""
    raw = xml_path.read_text(encoding="utf-8", errors="replace")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        cleaned = re.sub(r"<[^>]+>", " ", raw)
        return re.sub(r"\s+", " ", cleaned).strip(), []

    full_text = " ".join("".join(root.itertext()).split())
    baseline_ps: list[float] = []

    for tw in root.iter():
        if not tw.tag.endswith("table-wrap"):
            continue
        label_txt = " ".join("".join(tw.itertext()).split())[:220].lower()
        if not any(kw in label_txt for kw in ("table 1", "baseline", "demographic", "characteristics")):
            continue
        for table in tw.iter():
            if not table.tag.endswith("table"):
                continue
            headers: list[str] = []
            for thead in table:
                if thead.tag.endswith("thead"):
                    for th in thead.iter():
                        if th.tag.endswith(("th", "td")):
                            headers.append(" ".join("".join(th.itertext()).split()).lower())
            p_col_idx = None
            for idx, h in enumerate(headers):
                if h in ("p", "p-value", "p value", "p_value"):
                    p_col_idx = idx
                    break
            if p_col_idx is None:
                continue
            for tbody in table:
                if not tbody.tag.endswith("tbody"):
                    continue
                for tr in tbody:
                    if not tr.tag.endswith("tr"):
                        continue
                    cells = [
                        " ".join("".join(td.itertext()).split())
                        for td in tr
                        if td.tag.endswith(("td", "th"))
                    ]
                    if p_col_idx < len(cells):
                        m = _P_CELL_RE.match(cells[p_col_idx].strip())
                        if m:
                            val = float(m.group(1))
                            if 0.0 <= val <= 1.0:
                                baseline_ps.append(val)
    return full_text, baseline_ps


def _summarize_findings(findings: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {"Fatal": 0, "Major": 0, "Minor": 0, "Info": 0}
    max_sev = "None"
    for f in findings:
        sev = str(f.get("severity", "Info"))
        if sev in counts:
            counts[sev] += 1
        if SEVERITY_RANK.get(sev, 0) > SEVERITY_RANK.get(max_sev, 0):
            max_sev = sev
    return {
        **counts,
        "total_findings": len(findings),
        "max_severity": max_sev,
    }


def scan_target(
    input_path: str | Path,
    detectors: tuple[str, ...] | list[str] = ALL_DETECTORS,
) -> dict[str, Any]:
    """Run all applicable sleuth detectors on a file (XML/MD/TXT/CSV) or directory."""
    target = Path(input_path).resolve()
    if not target.exists():
        raise FileNotFoundError(f"Input path does not exist: {target}")

    enabled = set(detectors)
    findings: list[dict[str, Any]] = []
    module_reports: dict[str, Any] = {}
    detectors_run: list[str] = []

    text_chunks: list[str] = []
    baseline_ps: list[float] = []
    csv_files: list[Path] = []
    has_images = False

    if target.is_file():
        ext = target.suffix.lower()
        if ext in (".xml", ".nxml"):
            input_type = "pmc_xml"
            txt, bps = extract_jats_xml(target)
            text_chunks.append(txt)
            baseline_ps.extend(bps)
        elif ext in CSV_EXTENSIONS:
            input_type = "csv"
            csv_files.append(target)
        elif ext in IMAGE_EXTENSIONS:
            input_type = "image_dir"
            has_images = True
        else:
            input_type = "text"
            text_chunks.append(target.read_text(encoding="utf-8", errors="replace"))
    else:
        input_type = "directory"
        for child in sorted(target.rglob("*")):
            if not child.is_file():
                continue
            ext = child.suffix.lower()
            if ext in (".xml", ".nxml"):
                txt, bps = extract_jats_xml(child)
                text_chunks.append(txt)
                baseline_ps.extend(bps)
            elif ext in TEXT_EXTENSIONS:
                text_chunks.append(child.read_text(encoding="utf-8", errors="replace"))
            elif ext in CSV_EXTENSIONS:
                csv_files.append(child)
            elif ext in IMAGE_EXTENSIONS:
                has_images = True

    combined_text = "\n\n".join(text_chunks)

    if combined_text.strip():
        if "phacking" in enabled:
            res = analyze_phacking(combined_text)
            module_reports["phacking"] = res
            detectors_run.append("phacking")
            findings.extend(res["findings"])

        if "statcheck" in enabled:
            res = analyze_statcheck_grim(combined_text)
            module_reports["statcheck_grim"] = res
            detectors_run.append("statcheck_grim")
            findings.extend(res["findings"])

        if "papermill" in enabled:
            res = analyze_papermill_synthetic(combined_text)
            module_reports["papermill_synthetic"] = res
            detectors_run.append("papermill_synthetic")
            findings.extend(res["findings"])

    if "carlisle" in enabled and (csv_files or baseline_ps):
        carlisle_reports: list[dict[str, Any]] = []
        if csv_files:
            for cf in csv_files:
                raw_csv = cf.read_text(encoding="utf-8", errors="replace")
                if cf.suffix.lower() == ".tsv":
                    raw_csv = raw_csv.replace("\t", ",")
                res = analyze_carlisle_rng(csv_text=raw_csv, baseline_p_values=baseline_ps if cf == csv_files[0] else None)
                res["source_file"] = cf.name
                carlisle_reports.append(res)
                findings.extend(res["findings"])
        else:
            res = analyze_carlisle_rng(baseline_p_values=baseline_ps)
            carlisle_reports.append(res)
            findings.extend(res["findings"])
        module_reports["carlisle_rng"] = carlisle_reports[0] if len(carlisle_reports) == 1 else carlisle_reports
        detectors_run.append("carlisle_rng")

    if "image" in enabled and has_images:
        img_dir = target if target.is_dir() else target.parent
        res = scan_image_directory(img_dir)
        module_reports["image_dup"] = res
        detectors_run.append("image_dup")
        findings.extend(res["findings"])

    return {
        "schema_version": "sleuth_arsenal.v1",
        "input_path": str(target),
        "input_type": input_type,
        "detectors_run": detectors_run,
        "severity_summary": _summarize_findings(findings),
        "findings": findings,
        "module_reports": module_reports,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the 52-Sleuth Open-Science Forensic Arsenal on a paper, CSV, or directory."
    )
    parser.add_argument("--input", required=True, help="Path to PMC XML, text/Markdown, CSV, or directory.")
    parser.add_argument("--output", default="", help="Optional JSON output file path.")
    parser.add_argument(
        "--detectors",
        default="all",
        help="Comma-separated subset of detectors: all or phacking,statcheck,carlisle,papermill,image",
    )
    args = parser.parse_args(argv)

    if args.detectors.strip().lower() == "all":
        selected = ALL_DETECTORS
    else:
        selected = tuple(d.strip().lower() for d in args.detectors.split(",") if d.strip())

    receipt = scan_target(args.input, detectors=selected)
    rendered = json.dumps(receipt, indent=2, sort_keys=False)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
