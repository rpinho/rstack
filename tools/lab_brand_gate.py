#!/usr/bin/env python3
"""Deterministic lab brand color gate for chart/leaderboard renderer scripts.

Reads config/lab_brands.json and scans Python/JS renderer scripts for lab-to-hex
mappings. Hard-fails (EXIT=1) if any mapped color deviates from the canonical
hex in lab_brands.json (e.g., OpenAI mapped to black/gray instead of #10A37F,
or xAI mapped to gray instead of #111827).
"""
import argparse
import json
import os
import re
import sys
from typing import Dict, List, Optional, Tuple

DEFAULT_CONFIG = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config", "lab_brands.json")
)

HEX_RE = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")


def normalize_hex(value: str) -> str:
    h = value.strip().upper()
    if not h.startswith("#"):
        h = "#" + h
    if len(h) == 4:  # #RGB -> #RRGGBB
        h = "#" + "".join(ch * 2 for ch in h[1:])
    return h


def load_lab_brands(config_path: str) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Return (canonical_hex_by_lab, alias_lower_to_lab)."""
    with open(config_path, encoding="utf-8") as fh:
        data = json.load(fh)
    labs = data.get("labs")
    if not isinstance(labs, dict) or not labs:
        raise ValueError(f"Invalid or empty 'labs' object in {config_path}")

    canonical: Dict[str, str] = {}
    alias_map: Dict[str, str] = {}
    for lab, info in labs.items():
        if not isinstance(info, dict) or "hex" not in info:
            continue
        hex_code = normalize_hex(str(info["hex"]))
        canonical[lab] = hex_code
        alias_map[lab.lower()] = lab
        for alias in info.get("aliases", []):
            if isinstance(alias, str) and alias.strip():
                alias_map[alias.strip().lower()] = lab
    return canonical, alias_map


def _strip_comment(line: str) -> str:
    """Remove full-line comments while preserving hex literals inside strings."""
    stripped = line.lstrip()
    if stripped.startswith("#") or stripped.startswith("//") or stripped.startswith("/*") or stripped.startswith("*"):
        return ""
    return line


def _build_patterns(alias_map: Dict[str, str]) -> Tuple[re.Pattern, re.Pattern, re.Pattern, re.Pattern]:
    # Sort longest aliases first to avoid partial matches
    escaped = [re.escape(k) for k in sorted(alias_map.keys(), key=len, reverse=True)]
    alt = "|".join(escaped)

    # 1. Dict / object / tuple / assignment on same line:
    #    "OpenAI": "#111827", 'xAI': '#6B7280', OpenAI: "#111827", ("OpenAI", "#111827")
    kv_re = re.compile(
        rf"""(?:(?P<q>["'])(?P<lab1>{alt})(?P=q)|(?<![A-Za-z0-9_])(?P<lab2>{alt})(?![A-Za-z0-9_]))"""
        rf"""\s*(?::|,|=)\s*(?:\{{[^}}]*?(?:["']?(?:hex|color|fill|stroke)["']?\s*:\s*))?"""
        rf"""["'](?P<hex>#[0-9a-fA-F]{{3}}(?:[0-9a-fA-F]{{3}})?)["']""",
        re.IGNORECASE,
    )

    # 2. Constant assignment: OPENAI_COLOR = "#111827", xai_hex = '#6B7280'
    const_re = re.compile(
        rf"""(?<![A-Za-z0-9_])(?P<lab>{alt})_(?:color|hex|brand|fill|bar|accent)\s*=\s*["'](?P<hex>#[0-9a-fA-F]{{3}}(?:[0-9a-fA-F]{{3}})?)["']""",
        re.IGNORECASE,
    )

    # 3. Record object on same line: {"lab": "OpenAI", ..., "color": "#111827"} or reversed
    rec_lab_re = re.compile(
        rf"""["']?(?:lab|provider|org|company|vendor|name)["']?\s*:\s*["'](?P<lab>{alt})["']""",
        re.IGNORECASE,
    )
    rec_hex_re = re.compile(
        rf"""["']?(?:hex|color|fill|stroke|bar_color)["']?\s*:\s*["'](?P<hex>#[0-9a-fA-F]{{3}}(?:[0-9a-fA-F]{{3}})?)["']""",
        re.IGNORECASE,
    )

    return kv_re, const_re, rec_lab_re, rec_hex_re


def _match_open_block_lab(line: str, alias_map: Dict[str, str]) -> Optional[str]:
    """Detect start of a multi-line dict like `"OpenAI": {` or `OpenAI: {`."""
    m = re.search(r"""(?:["'](?P<q>[^"']+)["']|(?P<bare>[A-Za-z][A-Za-z0-9_-]*))\s*:\s*\{\s*$""", line.strip())
    if not m:
        return None
    key = (m.group("q") or m.group("bare") or "").strip().lower()
    return alias_map.get(key)


def scan_file(
    path: str,
    canonical: Dict[str, str],
    alias_map: Dict[str, str],
) -> Tuple[int, List[Dict[str, object]]]:
    """Scan a script file and return (matches_checked, violations)."""
    with open(path, encoding="utf-8") as fh:
        lines = fh.readlines()

    kv_re, const_re, rec_lab_re, rec_hex_re = _build_patterns(alias_map)
    matches_checked = 0
    violations: List[Dict[str, object]] = []
    seen_on_line = set()

    active_block_lab: Optional[str] = None
    block_depth = 0

    for lineno, raw in enumerate(lines, start=1):
        line = _strip_comment(raw)
        if not line.strip():
            continue

        line_hits: List[Tuple[str, str, str]] = []  # (canonical_lab, raw_key, found_hex)

        # Pattern 1: direct key-value / tuple / inline nested dict
        for m in kv_re.finditer(line):
            raw_key = m.group("lab1") or m.group("lab2") or ""
            lab = alias_map.get(raw_key.lower())
            if lab:
                line_hits.append((lab, raw_key, normalize_hex(m.group("hex"))))

        # Pattern 2: constant assignment like OPENAI_COLOR = "#..."
        for m in const_re.finditer(line):
            raw_key = m.group("lab")
            lab = alias_map.get(raw_key.lower())
            if lab:
                line_hits.append((lab, raw_key, normalize_hex(m.group("hex"))))

        # Pattern 3: same-line record {"lab": "OpenAI", "color": "#..."}
        if not line_hits:
            ml = rec_lab_re.search(line)
            mh = rec_hex_re.search(line)
            if ml and mh:
                raw_key = ml.group("lab")
                lab = alias_map.get(raw_key.lower())
                if lab:
                    line_hits.append((lab, raw_key, normalize_hex(mh.group("hex"))))

        # Pattern 4: multi-line nested dict block `"OpenAI": {\n "hex": "#..." \n}`
        if active_block_lab is not None:
            mh = rec_hex_re.search(line)
            if mh and not line_hits:
                line_hits.append((active_block_lab, active_block_lab, normalize_hex(mh.group("hex"))))
            block_depth += line.count("{") - line.count("}")
            if block_depth <= 0:
                active_block_lab = None
                block_depth = 0
        else:
            opened = _match_open_block_lab(line, alias_map)
            if opened:
                active_block_lab = opened
                block_depth = line.count("{") - line.count("}")

        for lab, raw_key, found_hex in line_hits:
            sig = (lineno, lab, found_hex)
            if sig in seen_on_line:
                continue
            seen_on_line.add(sig)
            matches_checked += 1
            expected = canonical[lab]
            if found_hex != expected:
                violations.append({
                    "file": path,
                    "line": lineno,
                    "lab": lab,
                    "key": raw_key,
                    "found_hex": found_hex,
                    "expected_hex": expected,
                    "message": f"{path}:{lineno}: {lab} mapped to {found_hex}, expected canonical {expected}",
                })

    return matches_checked, violations


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Gate chart/leaderboard renderer scripts against canonical lab brand hex colors."
    )
    ap.add_argument("scripts", nargs="+", help="Path(s) to Python/JS renderer script(s) to scan")
    ap.add_argument("--config", default=DEFAULT_CONFIG, help="Path to lab_brands.json")
    ap.add_argument("--json", action="store_true", help="Emit machine-readable JSON output")
    args = ap.parse_args()

    try:
        canonical, alias_map = load_lab_brands(args.config)
    except Exception as exc:
        if args.json:
            print(json.dumps({"status": "ERROR", "error": str(exc)}))
        else:
            print(f"ERROR: failed to load {args.config}: {exc}", file=sys.stderr)
        return 1

    total_matches = 0
    all_violations: List[Dict[str, object]] = []
    missing_files: List[str] = []

    for script_path in args.scripts:
        if not os.path.isfile(script_path):
            missing_files.append(script_path)
            all_violations.append({
                "file": script_path,
                "line": 0,
                "lab": None,
                "key": None,
                "found_hex": None,
                "expected_hex": None,
                "message": f"{script_path}: file not found",
            })
            continue
        matches, violations = scan_file(script_path, canonical, alias_map)
        total_matches += matches
        all_violations.extend(violations)

    status = "FAIL" if all_violations else "PASS"
    payload = {
        "status": status,
        "config": args.config,
        "files_checked": len(args.scripts) - len(missing_files),
        "matches_checked": total_matches,
        "violations": all_violations,
    }

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        if all_violations:
            print(f"LAB_BRAND_FAIL: {len(all_violations)} violation(s) across {len(args.scripts)} file(s)")
            for v in all_violations:
                print(f"  FAIL: {v['message']}")
        else:
            print(
                f"LAB_BRAND_PASS: {total_matches} lab color mapping(s) verified across "
                f"{len(args.scripts)} file(s) against {os.path.basename(args.config)}"
            )

    return 1 if all_violations else 0


if __name__ == "__main__":
    sys.exit(main())
