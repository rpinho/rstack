#!/usr/bin/env python3
"""Pure-stdlib OOXML (.xlsx) tampering & provenance forensics scanner.

Parses raw `.xlsx` ZIP members (`xl/workbook.xml`, `xl/_rels/workbook.xml.rels`,
`xl/worksheets/sheet*.xml`, `xl/styles.xml`, `xl/calcChain.xml`) using only
Python's standard library (`zipfile` + `xml.etree.ElementTree`, zero external
dependencies).

Detectors:
  1. OOXML_VOLATILE_FORMULA     Live volatile/random Excel formulas (`RAND(`,
                                `RANDBETWEEN(`, `RANDARRAY(`, `NORM.INV(`,
                                `NORMINV(`) inside worksheet `<f>` tags.
  2. OOXML_HIDDEN_SHEET         Hidden scratch sheets: always flags
                                `state="veryHidden"` (programmatically hidden),
                                and flags `state="hidden"` when the hidden sheet
                                contains numeric data tables (`>= 6` numeric cells).
  3. OOXML_STYLE_FRACTURE       Isolated outlier cell style/font indices (`s="..."`)
                                inside an otherwise uniform numeric data column
                                (`>= 15` numeric data rows, dominant style `>= 85%`,
                                `1..3` outlier cells), indicative of manual
                                hand-editing or pasting from another workbook.
  4. OOXML_CALCCHAIN_ANOMALY    Non-monotonic out-of-order late-appended or
                                prepended cells inside an otherwise sequential
                                `xl/calcChain.xml` formula column block
                                (`N >= 8`, `1 <= N - max(LIS, LDS) <= 3`,
                                displacement `>= 3` rows).

Usage:
  python3 ooxml_forensics.py supplement.xlsx
  python3 ooxml_forensics.py supplement.xlsx --json
"""

from __future__ import annotations

import argparse
import bisect
import json
import math
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

_CELL_REF_RE = re.compile(r"^([A-Za-z]+)(\d+)$")
_NUM_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")

_VOLATILE_FUNC_RE = re.compile(
    r"(?<![A-Z0-9_.])(?:_xlfn\.)?(RAND|RANDBETWEEN|RANDARRAY|NORM\.INV|NORMINV)\s*\(",
    re.IGNORECASE,
)
_STRICT_RANDOM_FUNCS = {"RAND", "RANDBETWEEN", "RANDARRAY"}

_SUMMARY_LABEL_RE = re.compile(
    r"\b(?:total|totals|sum|mean|average|avg|median|sd|sem|std|overall|summary|grand\s+total)\b",
    re.IGNORECASE,
)


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _col_to_excel(col_idx: int) -> str:
    n = col_idx + 1
    chars: list[str] = []
    while n > 0:
        n, rem = divmod(n - 1, 26)
        chars.append(chr(ord("A") + rem))
    return "".join(reversed(chars))


def _excel_to_col(letters: str) -> int:
    idx = 0
    for ch in letters.upper():
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def _is_numeric_text(raw: str) -> bool:
    s = raw.strip()
    if not s or not _NUM_RE.match(s):
        return False
    try:
        return math.isfinite(float(s))
    except ValueError:
        return False


def _parse_styles_map(zf: zipfile.ZipFile, names: set[str]) -> dict[str, tuple[str, str, str, str]]:
    """Map cellXfs index string -> (fontId, numFmtId, fillId, borderId) if xl/styles.xml exists."""
    if "xl/styles.xml" not in names:
        return {}
    try:
        root = ET.fromstring(zf.read("xl/styles.xml"))
    except ET.ParseError:
        return {}
    out: dict[str, tuple[str, str, str, str]] = {}
    for elem in root.iter():
        if _local_tag(elem.tag) == "cellXfs":
            idx = 0
            for child in elem:
                if _local_tag(child.tag) != "xf":
                    continue
                out[str(idx)] = (
                    child.attrib.get("fontId", "0"),
                    child.attrib.get("numFmtId", "0"),
                    child.attrib.get("fillId", "0"),
                    child.attrib.get("borderId", "0"),
                )
                idx += 1
            break
    return out


def _parse_shared_strings(zf: zipfile.ZipFile, names: set[str]) -> list[str]:
    if "xl/sharedStrings.xml" not in names:
        return []
    try:
        root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    except ET.ParseError:
        return []
    out: list[str] = []
    for si in root:
        if _local_tag(si.tag) != "si":
            continue
        out.append("".join(el.text or "" for el in si.iter() if _local_tag(el.tag) == "t"))
    return out


def _parse_workbook_sheets(
    zf: zipfile.ZipFile,
    names: set[str],
) -> list[dict[str, str]]:
    """Return list of {name, sheetId, state, target} for every sheet in workbook.xml."""
    rels_map: dict[str, str] = {}
    if "xl/_rels/workbook.xml.rels" in names:
        try:
            rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            for rel in rels_root:
                if _local_tag(rel.tag) == "Relationship":
                    rid = rel.attrib.get("Id", "")
                    target = rel.attrib.get("Target", "")
                    if rid and target:
                        target = target.lstrip("/")
                        if not target.startswith("xl/"):
                            target = "xl/" + target
                        rels_map[rid] = target
        except ET.ParseError:
            pass

    sheets: list[dict[str, str]] = []
    if "xl/workbook.xml" in names:
        try:
            wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
            for elem in wb_root.iter():
                if _local_tag(elem.tag) != "sheet":
                    continue
                sname = elem.attrib.get("name", "Sheet")
                sheet_id = elem.attrib.get("sheetId", "")
                state = elem.attrib.get("state", "visible")
                rid = ""
                for k, v in elem.attrib.items():
                    if k == "id" or k.endswith("}id"):
                        rid = v
                        break
                target = rels_map.get(rid, "")
                sheets.append({
                    "name": sname,
                    "sheetId": sheet_id,
                    "state": state,
                    "target": target if target in names else "",
                })
        except ET.ParseError:
            pass

    if not sheets:
        ws_files = sorted(n for n in names if re.match(r"^xl/worksheets/sheet\d+\.xml$", n))
        for idx, wf in enumerate(ws_files, start=1):
            sheets.append({
                "name": Path(wf).stem,
                "sheetId": str(idx),
                "state": "visible",
                "target": wf,
            })
    return sheets


def _lis_indices(seq: list[int]) -> set[int]:
    """Return indices belonging to one longest strictly increasing subsequence."""
    n = len(seq)
    if n == 0:
        return set()
    tails: list[int] = []
    tail_idx: list[int] = []
    prev = [-1] * n
    for i, x in enumerate(seq):
        pos = bisect.bisect_left(tails, x)
        if pos == len(tails):
            tails.append(x)
            tail_idx.append(i)
        else:
            tails[pos] = x
            tail_idx[pos] = i
        if pos > 0:
            prev[i] = tail_idx[pos - 1]
    res: set[int] = set()
    cur = tail_idx[-1]
    while cur != -1:
        res.add(cur)
        cur = prev[cur]
    return res


def _scan_calc_chain(
    zf: zipfile.ZipFile,
    names: set[str],
    sheet_id_to_name: dict[str, str],
) -> list[dict[str, Any]]:
    """Detect non-monotonic late-edited cells in otherwise sequential calcChain.xml blocks."""
    if "xl/calcChain.xml" not in names:
        return []
    try:
        root = ET.fromstring(zf.read("xl/calcChain.xml"))
    except ET.ParseError:
        return []

    # Group by (sheetId, column_letters) preserving calcChain order
    col_chains: dict[tuple[str, str], list[tuple[int, str, int]]] = defaultdict(list)
    current_sheet_id = "1"
    for pos, elem in enumerate(root.iter()):
        if _local_tag(elem.tag) != "c":
            continue
        if "i" in elem.attrib and elem.attrib["i"]:
            current_sheet_id = elem.attrib["i"]
        ref = elem.attrib.get("r", "")
        m = _CELL_REF_RE.match(ref)
        if not m:
            continue
        col_letters = m.group(1).upper()
        row_num = int(m.group(2))
        col_chains[(current_sheet_id, col_letters)].append((row_num, ref, pos))

    findings: list[dict[str, Any]] = []
    for (sid, col_letters), entries in sorted(col_chains.items()):
        # Deduplicate repeated refs keeping last occurrence
        seen_rows: set[int] = set()
        uniq_entries: list[tuple[int, str, int]] = []
        for row_num, ref, pos in entries:
            if row_num not in seen_rows:
                seen_rows.add(row_num)
                uniq_entries.append((row_num, ref, pos))

        n = len(uniq_entries)
        if n < 8:
            continue

        rows_seq = [r for r, _, _ in uniq_entries]
        inc_keep = _lis_indices(rows_seq)
        dec_keep = _lis_indices([-r for r in rows_seq])

        if len(inc_keep) >= len(dec_keep):
            keep = inc_keep
            direction = "ascending"
            sorted_rows = sorted(rows_seq)
        else:
            keep = dec_keep
            direction = "descending"
            sorted_rows = sorted(rows_seq, reverse=True)

        n_outliers = n - len(keep)
        if not (1 <= n_outliers <= 3):
            continue

        # Verify displaced cells have a non-trivial row/position jump (>= 3)
        expected_pos = {r: i for i, r in enumerate(sorted_rows)}
        displaced: list[dict[str, Any]] = []
        for idx, (row_num, ref, chain_pos) in enumerate(uniq_entries):
            if idx not in keep:
                pos_shift = abs(idx - expected_pos[row_num])
                if pos_shift >= 3:
                    displaced.append({
                        "cell": ref,
                        "row": row_num,
                        "chain_index": idx,
                        "expected_index": expected_pos[row_num],
                        "position_shift": pos_shift,
                    })

        if not displaced:
            continue

        sname = sheet_id_to_name.get(sid, f"sheetId={sid}")
        cell_list = ", ".join(d["cell"] for d in displaced[:5])
        findings.append({
            "detector": "OOXML_CALCCHAIN_ANOMALY",
            "severity": "suspicious",
            "sheet": sname,
            "column": col_letters,
            "direction": direction,
            "chain_length": n,
            "n_displaced": len(displaced),
            "displaced_cells": displaced[:5],
            "quote": (
                f"{sname}!{col_letters}: {len(displaced)} out-of-order calcChain cell(s) "
                f"({cell_list}) inside {direction} {n}-cell formula block"
            ),
        })

    return findings


def scan_xlsx_forensics(path: Path, paper_id: str = "") -> list[dict[str, Any]]:
    """Run all 4 OOXML tampering & provenance checks on a single `.xlsx` file."""
    if not path.name.lower().endswith(".xlsx"):
        return []

    findings: list[dict[str, Any]] = []
    with zipfile.ZipFile(path, "r") as zf:
        names = set(zf.namelist())
        styles_map = _parse_styles_map(zf, names)
        shared_strings = _parse_shared_strings(zf, names)
        sheets = _parse_workbook_sheets(zf, names)
        sheet_id_to_name = {s["sheetId"]: s["name"] for s in sheets if s["sheetId"]}

        for sinfo in sheets:
            sname = sinfo["name"]
            state = sinfo["state"]
            target = sinfo["target"]

            volatile_hits: list[dict[str, str]] = []
            # col_idx -> list of (row_1based, cell_ref, style_key, has_formula)
            col_num_cells: dict[int, list[tuple[int, str, str, bool]]] = defaultdict(list)
            row_labels: dict[int, str] = {}
            n_numeric_cells = 0

            if target and target in names:
                try:
                    ws_root = ET.fromstring(zf.read(target))
                except ET.ParseError:
                    ws_root = None

                if ws_root is not None:
                    auto_r = 1
                    for row_el in ws_root.iter():
                        if _local_tag(row_el.tag) != "row":
                            continue
                        r_attr = row_el.attrib.get("r")
                        r_num = int(r_attr) if (r_attr and r_attr.isdigit()) else auto_r
                        auto_r = r_num + 1

                        auto_c = 0
                        for c_el in row_el:
                            if _local_tag(c_el.tag) != "c":
                                continue
                            ref = c_el.attrib.get("r", "")
                            m = _CELL_REF_RE.match(ref)
                            if m:
                                c_idx = _excel_to_col(m.group(1))
                                r_cell = int(m.group(2))
                            else:
                                c_idx = auto_c
                                r_cell = r_num
                                ref = f"{_col_to_excel(c_idx)}{r_cell}"
                            auto_c = c_idx + 1

                            ctype = c_el.attrib.get("t", "")
                            style_idx = c_el.attrib.get("s", "0")

                            f_el = next((ch for ch in c_el if _local_tag(ch.tag) == "f"), None)
                            v_el = next((ch for ch in c_el if _local_tag(ch.tag) == "v"), None)
                            has_formula = f_el is not None and bool((f_el.text or "").strip())

                            # 1. Volatile/random formula check
                            if has_formula:
                                ftext = (f_el.text or "").strip()
                                funcs = sorted({fm.group(1).upper() for fm in _VOLATILE_FUNC_RE.finditer(ftext)})
                                if funcs:
                                    volatile_hits.append({
                                        "cell": f"{sname}!{ref}",
                                        "functions": ",".join(funcs),
                                        "formula": ftext[:120],
                                    })

                            # Track text labels in first 2 columns for summary-row guard
                            if c_idx <= 1:
                                txt = ""
                                if ctype == "inlineStr":
                                    txt = "".join(t.text or "" for t in c_el.iter() if _local_tag(t.tag) == "t")
                                elif ctype == "s" and v_el is not None and (v_el.text or "").isdigit():
                                    si = int(v_el.text or "0")
                                    if 0 <= si < len(shared_strings):
                                        txt = shared_strings[si]
                                if txt.strip():
                                    row_labels[r_cell] = (row_labels.get(r_cell, "") + " " + txt.strip()).strip()

                            # Track numeric cells for hidden-sheet & style-fracture checks
                            if ctype in ("", "n") and v_el is not None and _is_numeric_text(v_el.text or ""):
                                n_numeric_cells += 1
                                # Resolve semantic style signature when styles.xml is present
                                if styles_map and style_idx in styles_map:
                                    s_key = f"s={style_idx}|xf={styles_map[style_idx]}"
                                else:
                                    s_key = f"s={style_idx}"
                                col_num_cells[c_idx].append((r_cell, ref, style_idx, has_formula))

            # Emit Check 1: OOXML_VOLATILE_FORMULA
            if volatile_hits:
                all_funcs = sorted({fn for h in volatile_hits for fn in h["functions"].split(",")})
                is_strict_rand = any(fn in _STRICT_RANDOM_FUNCS for fn in all_funcs)
                findings.append({
                    "detector": "OOXML_VOLATILE_FORMULA",
                    "severity": "high" if is_strict_rand else "suspicious",
                    "sheet": sname,
                    "n_cells": len(volatile_hits),
                    "functions": all_funcs,
                    "examples": volatile_hits[:5],
                    "quote": (
                        f"{sname}: {len(volatile_hits)} cell(s) contain live random/volatile "
                        f"formula(s) ({', '.join(all_funcs)}; e.g. {volatile_hits[0]['cell']} = {volatile_hits[0]['formula']})"
                    ),
                })

            # Emit Check 2: OOXML_HIDDEN_SHEET
            if state == "veryHidden":
                findings.append({
                    "detector": "OOXML_HIDDEN_SHEET",
                    "severity": "high",
                    "sheet": sname,
                    "sheet_state": state,
                    "n_numeric_cells": n_numeric_cells,
                    "quote": (
                        f"Sheet '{sname}' has state='veryHidden' (programmatically hidden from "
                        f"Excel Unhide UI; {n_numeric_cells} numeric cell(s))"
                    ),
                })
            elif state == "hidden" and n_numeric_cells >= 6:
                findings.append({
                    "detector": "OOXML_HIDDEN_SHEET",
                    "severity": "suspicious",
                    "sheet": sname,
                    "sheet_state": state,
                    "n_numeric_cells": n_numeric_cells,
                    "quote": (
                        f"Sheet '{sname}' has state='hidden' with {n_numeric_cells} numeric cell(s) "
                        f"(check for hidden scratch/staging data)"
                    ),
                })

            # Emit Check 3: OOXML_STYLE_FRACTURE
            for c_idx, entries in sorted(col_num_cells.items()):
                # Filter out obvious summary/total rows at the bottom of the column
                data_entries = [
                    e for e in entries
                    if not _SUMMARY_LABEL_RE.search(row_labels.get(e[0], ""))
                ]
                if len(data_entries) < 15:
                    continue

                # Map each cell's style_idx to its semantic signature (if styles.xml exists)
                def _sem_sig(s_idx: str) -> Any:
                    if styles_map and s_idx in styles_map:
                        return styles_map[s_idx]
                    return s_idx

                sig_counts = Counter(_sem_sig(s_idx) for _, _, s_idx, _ in data_entries)
                if len(sig_counts) < 2:
                    continue
                dom_sig, dom_count = sig_counts.most_common(1)[0]
                n_total = len(data_entries)
                n_outliers = n_total - dom_count

                if (dom_count / n_total) < 0.85 or not (1 <= n_outliers <= 3):
                    continue

                outliers = [
                    {"cell": f"{sname}!{ref}", "row": r_cell, "style_index": s_idx}
                    for r_cell, ref, s_idx, has_f in data_entries
                    if _sem_sig(s_idx) != dom_sig and not has_f
                ]
                if not (1 <= len(outliers) <= 3):
                    continue

                col_letters = _col_to_excel(c_idx)
                dom_s_indices = Counter(
                    s_idx for _, _, s_idx, _ in data_entries if _sem_sig(s_idx) == dom_sig
                ).most_common(1)[0][0]
                out_cells_str = ", ".join(o["cell"] for o in outliers)
                findings.append({
                    "detector": "OOXML_STYLE_FRACTURE",
                    "severity": "suspicious",
                    "sheet": sname,
                    "column": col_letters,
                    "n_numeric_rows": n_total,
                    "dominant_style_index": dom_s_indices,
                    "dominant_fraction": round(dom_count / n_total, 4),
                    "outlier_cells": outliers,
                    "quote": (
                        f"{sname}!{col_letters}: {len(outliers)}/{n_total} numeric cell(s) "
                        f"({out_cells_str}) have outlier style index vs dominant s={dom_s_indices} "
                        f"({dom_count}/{n_total} rows)"
                    ),
                })

        # Check 4: OOXML_CALCCHAIN_ANOMALY
        findings.extend(_scan_calc_chain(zf, names, sheet_id_to_name))

    if paper_id:
        for f in findings:
            f["paper_id"] = paper_id
    return findings


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Pure-stdlib OOXML (.xlsx) tampering & provenance forensics scanner."
    )
    ap.add_argument("target", help="Path to an .xlsx workbook")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    args = ap.parse_args()

    target = Path(args.target)
    if not target.is_file():
        print(f"ERROR: file not found: {target}", file=sys.stderr)
        return 2
    if not target.name.lower().endswith(".xlsx"):
        print(f"ERROR: expected .xlsx file, got: {target.name}", file=sys.stderr)
        return 2

    flags = scan_xlsx_forensics(target, paper_id=target.stem)
    payload = {
        "paper_id": target.stem,
        "path": str(target),
        "status": "FLAGGED" if flags else "CLEAN",
        "n_flags": len(flags),
        "detectors": sorted({f["detector"] for f in flags}),
        "flags": flags,
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"{payload['paper_id']}: {payload['status']} ({payload['n_flags']} flags)")
        for fl in flags:
            print(f"  - [{fl['detector']}] ({fl['severity']}) {fl['quote']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
