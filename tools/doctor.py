#!/usr/bin/env python3
"""Cross-harness configuration, skill-drift, and stale-key auditor for rstack.

Zero-token, read-only by default. Audits:
1. Instruction / rule file byte budgets across Antigravity, Claude, Codex, and
   workspace AGENTS.md files.
2. Duplicate skill names, cross-harness SKILL.md content drift, and broken
   symlinks across Antigravity plugins/skills, Claude skills, and Codex skills.
3. Multiple active API key files or stale backup/exhausted files under
   ~/.config provider directories (prints ONLY filenames and metadata, NEVER
   reads or prints secret contents).

Optional `--trash-stale` moves matched stale backup/exhausted files to Trash
(never uses destructive delete).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

# Default byte-size thresholds
DEFAULT_RULE_WARN_BYTES = 6 * 1024        # 6 KB per rule file
DEFAULT_RULE_FAIL_BYTES = 12 * 1024       # 12 KB per rule file
DEFAULT_ALWAYS_ON_WARN_BYTES = 12 * 1024  # 12 KB total always-on rules
DEFAULT_ALWAYS_ON_FAIL_BYTES = 20 * 1024  # 20 KB total always-on rules
DEFAULT_AGENTS_WARN_BYTES = 15 * 1024     # 15 KB per AGENTS.md / CLAUDE.md
DEFAULT_AGENTS_FAIL_BYTES = 24 * 1024     # 24 KB per AGENTS.md / CLAUDE.md

STALE_NAME_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"\.bak($|[._-])", re.IGNORECASE),
    re.compile(r"exhausted", re.IGNORECASE),
    re.compile(r"\.(old|orig|disabled)$", re.IGNORECASE),
    re.compile(r"\.pre-[a-z0-9._-]+$", re.IGNORECASE),
    re.compile(r"~$"),
)

KEY_FILE_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"^key$", re.IGNORECASE),
    re.compile(r"^api[_-]?key", re.IGNORECASE),
    re.compile(r"[_-]key(\.|$)", re.IGNORECASE),
    re.compile(r"\.key$", re.IGNORECASE),
    re.compile(r"^token(\.|$)", re.IGNORECASE),
    re.compile(r"[_-]token(\.|$)", re.IGNORECASE),
)

DEFAULT_PROVIDER_DIRS: Tuple[str, ...] = (
    "openrouter",
    "rstack",
    "model-leaderboard",
    "anthropic",
    "openai",
    "gemini",
    "zenodo",
    "lambda",
    "runpod",
)

IGNORED_SKILL_ENTRIES = {".system", ".trash", "__pycache__", ".DS_Store"}


@dataclass
class RuleAuditItem:
    harness: str
    path: str
    kind: str  # "always-on", "conditional", "agents-md", "claude-md"
    bytes: int
    status: str  # "PASS", "WARN", "FAIL"
    note: str = ""


@dataclass
class SkillInstance:
    harness: str
    source: str
    path: str
    realpath: str
    is_symlink: bool
    broken: bool
    sha256: Optional[str]


@dataclass
class SkillFinding:
    skill: str
    kind: str  # "DUPLICATE_IN_HARNESS", "CONTENT_DRIFT", "BROKEN_SYMLINK"
    status: str  # "WARN", "FAIL"
    detail: str
    paths: List[str] = field(default_factory=list)


@dataclass
class ConfigFileFinding:
    directory: str
    filename: str
    path: str
    kind: str  # "STALE_BACKUP", "MULTIPLE_ACTIVE_KEYS"
    status: str  # "WARN", "FAIL"
    bytes: int
    detail: str


def format_kb(num_bytes: int) -> str:
    return f"{num_bytes / 1024:.1f} KB"


def display_path(path: Path, home: Path) -> str:
    try:
        rel = path.relative_to(home)
        return f"~/{rel.as_posix()}"
    except ValueError:
        return str(path)


def is_conditional_rule(path: Path) -> bool:
    """Return True if YAML frontmatter declares trigger: model_decision."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    if not text.startswith("---"):
        return False
    parts = text.split("---", 2)
    if len(parts) < 3:
        return False
    frontmatter = parts[1]
    return bool(re.search(r"^\s*trigger\s*:\s*model_decision\b", frontmatter, re.MULTILINE))


def sha256_file(path: Path) -> Optional[str]:
    try:
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def find_git_root(start: Path) -> Optional[Path]:
    cur = start.resolve()
    for parent in (cur, *cur.parents):
        if (parent / ".git").exists():
            return parent
    return None


def audit_rules(
    home: Path,
    workspaces: Sequence[Path],
    rule_warn: int,
    rule_fail: int,
    always_on_warn: int,
    always_on_fail: int,
    agents_warn: int,
    agents_fail: int,
) -> Tuple[List[RuleAuditItem], Dict[str, int], List[str]]:
    items: List[RuleAuditItem] = []
    always_on_totals: Dict[str, int] = {}
    suggestions: List[str] = []

    # 1. Antigravity rules (~/.gemini/config/rules/*.md)
    ag_rules_dir = home / ".gemini" / "config" / "rules"
    if ag_rules_dir.is_dir():
        ag_always_on = 0
        for md in sorted(ag_rules_dir.glob("*.md")):
            if not md.is_file():
                continue
            size = md.stat().st_size
            conditional = is_conditional_rule(md)
            kind = "conditional" if conditional else "always-on"
            if not conditional:
                ag_always_on += size
            if size > rule_fail:
                status = "FAIL"
                note = f"> {format_kb(rule_fail)} per-file limit"
                suggestions.append(
                    f"Compact or split {display_path(md, home)} ({format_kb(size)}) to <= {format_kb(rule_warn)}."
                )
            elif size > rule_warn:
                status = "WARN"
                note = f"> {format_kb(rule_warn)} per-file budget"
                suggestions.append(
                    f"Trim {display_path(md, home)} ({format_kb(size)}) or move playbooks into a conditional rule/skill."
                )
            else:
                status = "PASS"
                note = "ok"
            items.append(RuleAuditItem("antigravity", display_path(md, home), kind, size, status, note))
        always_on_totals["antigravity"] = ag_always_on
        if ag_always_on > always_on_fail:
            suggestions.append(
                f"Antigravity always-on rules total {format_kb(ag_always_on)} (> {format_kb(always_on_fail)}); demote verbose playbooks to trigger: model_decision."
            )
        elif ag_always_on > always_on_warn:
            suggestions.append(
                f"Antigravity always-on rules total {format_kb(ag_always_on)} (> {format_kb(always_on_warn)}); compact rules to reclaim prompt budget."
            )

    # 2. Claude global (~/.claude/CLAUDE.md)
    claude_md = home / ".claude" / "CLAUDE.md"
    if claude_md.is_file():
        size = claude_md.stat().st_size
        always_on_totals["claude"] = size
        if size > agents_fail:
            status, note = "FAIL", f"> {format_kb(agents_fail)} limit"
            suggestions.append(f"Compact {display_path(claude_md, home)} ({format_kb(size)}) to <= {format_kb(always_on_warn)}.")
        elif size > always_on_warn:
            status, note = "WARN", f"> {format_kb(always_on_warn)} always-on budget"
            suggestions.append(f"Compact {display_path(claude_md, home)} ({format_kb(size)}) to <= {format_kb(always_on_warn)}.")
        else:
            status, note = "PASS", "ok"
        items.append(RuleAuditItem("claude", display_path(claude_md, home), "claude-md", size, status, note))

    # 3. Codex global (~/.codex/AGENTS.md)
    codex_md = home / ".codex" / "AGENTS.md"
    if codex_md.is_file():
        size = codex_md.stat().st_size
        always_on_totals["codex"] = size
        if size > agents_fail:
            status, note = "FAIL", f"> {format_kb(agents_fail)} limit"
            suggestions.append(f"Compact {display_path(codex_md, home)} ({format_kb(size)}) to <= {format_kb(always_on_warn)}.")
        elif size > always_on_warn:
            status, note = "WARN", f"> {format_kb(always_on_warn)} always-on budget"
            suggestions.append(f"Compact {display_path(codex_md, home)} ({format_kb(size)}) to <= {format_kb(always_on_warn)}.")
        else:
            status, note = "PASS", "ok"
        items.append(RuleAuditItem("codex", display_path(codex_md, home), "agents-md", size, status, note))

    # 4. Workspace AGENTS.md files (deduplicated by resolved path)
    seen_agents: set[Path] = set()
    for ws in workspaces:
        cand = (ws / "AGENTS.md") if ws.is_dir() else ws
        if not cand.is_file():
            continue
        resolved = cand.resolve()
        if resolved in seen_agents:
            continue
        seen_agents.add(resolved)
        size = resolved.stat().st_size
        if size > agents_fail:
            status, note = "FAIL", f"> {format_kb(agents_fail)} limit"
            suggestions.append(f"Compact {display_path(resolved, home)} ({format_kb(size)}) to <= {format_kb(agents_warn)}.")
        elif size > agents_warn:
            status, note = "WARN", f"> {format_kb(agents_warn)} budget"
            suggestions.append(f"Compact {display_path(resolved, home)} ({format_kb(size)}) to ~9-11 KB (<= {format_kb(agents_warn)}).")
        else:
            status, note = "PASS", "ok"
        items.append(RuleAuditItem("workspace", display_path(resolved, home), "agents-md", size, status, note))

    return items, always_on_totals, suggestions


def collect_skill_roots(home: Path) -> List[Tuple[str, str, Path]]:
    roots: List[Tuple[str, str, Path]] = []
    plugins_dir = home / ".gemini" / "config" / "plugins"
    if plugins_dir.is_dir():
        for plugin in sorted(plugins_dir.iterdir()):
            skills_dir = plugin / "skills"
            if skills_dir.is_dir():
                roots.append(("antigravity", f"plugin:{plugin.name}", skills_dir))
    ag_skills = home / ".gemini" / "config" / "skills"
    if ag_skills.is_dir():
        roots.append(("antigravity", "user-skills", ag_skills))
    claude_skills = home / ".claude" / "skills"
    if claude_skills.is_dir():
        roots.append(("claude", "claude-skills", claude_skills))
    codex_skills = home / ".codex" / "skills"
    if codex_skills.is_dir():
        roots.append(("codex", "codex-skills", codex_skills))
    return roots


def audit_skills(home: Path) -> Tuple[Dict[str, List[SkillInstance]], List[SkillFinding], List[str]]:
    by_skill: Dict[str, List[SkillInstance]] = {}
    findings: List[SkillFinding] = []
    suggestions: List[str] = []

    for harness, source, root in collect_skill_roots(home):
        for entry in sorted(root.iterdir()):
            name = entry.name
            if name in IGNORED_SKILL_ENTRIES or name.startswith("."):
                continue
            is_link = entry.is_symlink()
            if is_link and not entry.exists():
                inst = SkillInstance(
                    harness=harness,
                    source=source,
                    path=display_path(entry, home),
                    realpath=str(os.readlink(entry)),
                    is_symlink=True,
                    broken=True,
                    sha256=None,
                )
                by_skill.setdefault(name, []).append(inst)
                findings.append(
                    SkillFinding(
                        skill=name,
                        kind="BROKEN_SYMLINK",
                        status="WARN",
                        detail=f"Broken symlink in {harness} ({source}) -> {inst.realpath}",
                        paths=[inst.path],
                    )
                )
                suggestions.append(f"Repair or trash broken skill symlink {inst.path}.")
                continue
            if not entry.is_dir():
                continue
            skill_md = entry / "SKILL.md"
            if not skill_md.is_file():
                continue
            inst = SkillInstance(
                harness=harness,
                source=source,
                path=display_path(entry, home),
                realpath=display_path(entry.resolve(), home),
                is_symlink=is_link,
                broken=False,
                sha256=sha256_file(skill_md),
            )
            by_skill.setdefault(name, []).append(inst)

    for skill, instances in sorted(by_skill.items()):
        live = [i for i in instances if not i.broken]
        if len(live) <= 1:
            continue

        # 1. Duplicate definitions within the SAME harness
        by_harness: Dict[str, List[SkillInstance]] = {}
        for inst in live:
            by_harness.setdefault(inst.harness, []).append(inst)
        for harness, h_list in sorted(by_harness.items()):
            if len(h_list) > 1:
                distinct_targets = {i.realpath for i in h_list}
                detail = (
                    f"{len(h_list)} entries for '{skill}' inside {harness} "
                    f"({', '.join(i.source for i in h_list)})"
                )
                if len(distinct_targets) > 1:
                    detail += " pointing to different targets"
                findings.append(
                    SkillFinding(
                        skill=skill,
                        kind="DUPLICATE_IN_HARNESS",
                        status="WARN",
                        detail=detail,
                        paths=[i.path for i in h_list],
                    )
                )
                suggestions.append(
                    f"Deduplicate '{skill}' inside {harness}: keep one canonical symlink ({', '.join(i.path for i in h_list)})."
                )

        # 2. Content drift across harnesses (different SKILL.md hashes)
        hashes = {i.sha256 for i in live if i.sha256}
        if len(hashes) > 1:
            harnesses = sorted({i.harness for i in live})
            findings.append(
                SkillFinding(
                    skill=skill,
                    kind="CONTENT_DRIFT",
                    status="WARN",
                    detail=f"SKILL.md content differs across {', '.join(harnesses)} ({len(hashes)} variants)",
                    paths=[f"{i.path} -> {i.realpath}" if i.is_symlink else i.path for i in live],
                )
            )
            suggestions.append(
                f"Unify drifted skill '{skill}' across {', '.join(harnesses)} by symlinking to one canonical source."
            )

    return by_skill, findings, suggestions


def is_stale_filename(name: str) -> bool:
    return any(p.search(name) for p in STALE_NAME_PATTERNS)


def is_key_filename(name: str) -> bool:
    return any(p.search(name) for p in KEY_FILE_PATTERNS)


def audit_config_keys(
    home: Path,
    extra_dirs: Sequence[Path],
) -> Tuple[List[ConfigFileFinding], List[Path], List[str]]:
    """Audit provider config dirs for stale backups and duplicate active key files.

    NEVER reads file contents. Inspects filenames and stat metadata only.
    """
    findings: List[ConfigFileFinding] = []
    stale_paths: List[Path] = []
    suggestions: List[str] = []

    dirs_to_scan: List[Path] = []
    config_root = home / ".config"
    for name in DEFAULT_PROVIDER_DIRS:
        d = config_root / name
        if d.is_dir():
            dirs_to_scan.append(d)
    for d in extra_dirs:
        if d.is_dir() and d not in dirs_to_scan:
            dirs_to_scan.append(d)

    for directory in dirs_to_scan:
        active_key_files: List[Path] = []
        for entry in sorted(directory.iterdir()):
            if entry.name.startswith(".") or not entry.is_file():
                continue
            size = entry.stat().st_size
            if is_stale_filename(entry.name):
                is_key = is_key_filename(entry.name) or "exhausted" in entry.name.lower()
                status = "FAIL" if is_key else "WARN"
                detail = (
                    "Stale/exhausted key backup file (never keep backup keys on disk)"
                    if is_key
                    else "Stale backup config file"
                )
                findings.append(
                    ConfigFileFinding(
                        directory=display_path(directory, home),
                        filename=entry.name,
                        path=display_path(entry, home),
                        kind="STALE_BACKUP",
                        status=status,
                        bytes=size,
                        detail=detail,
                    )
                )
                stale_paths.append(entry)
            elif is_key_filename(entry.name):
                active_key_files.append(entry)

        if len(active_key_files) > 1:
            names = ", ".join(p.name for p in active_key_files)
            findings.append(
                ConfigFileFinding(
                    directory=display_path(directory, home),
                    filename=names,
                    path=display_path(directory, home),
                    kind="MULTIPLE_ACTIVE_KEYS",
                    status="FAIL",
                    bytes=sum(p.stat().st_size for p in active_key_files),
                    detail=f"{len(active_key_files)} active key files present ({names}); keep strictly 1 active key per provider",
                )
            )
            suggestions.append(
                f"Keep strictly 1 active key in {display_path(directory, home)} (found: {names})."
            )

    if stale_paths:
        key_stale = [p for p in stale_paths if is_key_filename(p.name) or "exhausted" in p.name.lower()]
        if key_stale:
            suggestions.append(
                f"Trash {len(key_stale)} stale/exhausted key file(s) immediately (`python3 tools/doctor.py --trash-stale`)."
            )
        other_stale = len(stale_paths) - len(key_stale)
        if other_stale:
            suggestions.append(
                f"Prune {other_stale} stale `.bak*` / `.pre-*` config backup(s) under ~/.config/ (`python3 tools/doctor.py --trash-stale --dry-run` to preview)."
            )

    return findings, stale_paths, suggestions


def move_to_trash(path: Path, home: Path, dry_run: bool = False) -> Tuple[bool, str]:
    """Move a file to Trash safely; never calls unlink/rm."""
    if dry_run:
        return True, f"[dry-run] would move to Trash: {display_path(path, home)}"

    trash_cmd = os.environ.get("RH_TRASH_COMMAND")
    if trash_cmd:
        res = subprocess.run([trash_cmd, str(path)], capture_output=True, text=True, check=False)
        if res.returncode == 0:
            return True, f"Trashed via RH_TRASH_COMMAND: {display_path(path, home)}"
        return False, f"RH_TRASH_COMMAND failed for {display_path(path, home)}: {res.stderr.strip()}"

    trash_dir = home / ".Trash"
    if not trash_dir.is_dir():
        xdg_trash = Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share")) / "Trash" / "files"
        if xdg_trash.is_dir():
            trash_dir = xdg_trash
        else:
            return False, f"Refused: no Trash directory found and RH_TRASH_COMMAND unset ({display_path(path, home)})"

    dest = trash_dir / path.name
    if dest.exists():
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dest = trash_dir / f"{path.name}.{stamp}"
    shutil.move(str(path), str(dest))
    return True, f"Moved to Trash: {display_path(path, home)} -> {display_path(dest, home)}"


def overall_status(
    rule_items: Sequence[RuleAuditItem],
    always_on_totals: Dict[str, int],
    always_on_warn: int,
    always_on_fail: int,
    skill_findings: Sequence[SkillFinding],
    config_findings: Sequence[ConfigFileFinding],
) -> str:
    statuses: List[str] = [r.status for r in rule_items]
    for total in always_on_totals.values():
        if total > always_on_fail:
            statuses.append("FAIL")
        elif total > always_on_warn:
            statuses.append("WARN")
    statuses.extend(s.status for s in skill_findings)
    statuses.extend(c.status for c in config_findings)
    if "FAIL" in statuses:
        return "FAIL"
    if "WARN" in statuses:
        return "WARN"
    return "PASS"


def print_human_report(
    summary_status: str,
    rule_items: Sequence[RuleAuditItem],
    always_on_totals: Dict[str, int],
    always_on_warn: int,
    always_on_fail: int,
    skill_count: int,
    skill_findings: Sequence[SkillFinding],
    config_findings: Sequence[ConfigFileFinding],
    suggestions: Sequence[str],
    trash_log: Sequence[str],
) -> None:
    print(f"=== rstack-doctor: {summary_status} ===\n")

    print("1. Instruction & Rule Budgets")
    print(f"   {'STATUS':<6} {'HARNESS':<12} {'KIND':<12} {'SIZE':>8}  PATH")
    for item in rule_items:
        note = f"  ({item.note})" if item.note and item.note != "ok" else ""
        print(
            f"   {item.status:<6} {item.harness:<12} {item.kind:<12} "
            f"{format_kb(item.bytes):>8}  {item.path}{note}"
        )
    if always_on_totals:
        print("   Always-on totals:")
        for harness, total in sorted(always_on_totals.items()):
            st = "FAIL" if total > always_on_fail else ("WARN" if total > always_on_warn else "PASS")
            print(f"     - {harness:<12} {format_kb(total):>8}  [{st}] (warn > {format_kb(always_on_warn)})")
    print()

    print(f"2. Cross-Harness Skills ({skill_count} unique skills scanned)")
    if not skill_findings:
        print("   PASS   No duplicate in-harness skills, content drift, or broken symlinks.")
    else:
        for f in skill_findings:
            print(f"   {f.status:<6} [{f.kind}] {f.skill}: {f.detail}")
            for p in f.paths:
                print(f"            - {p}")
    print()

    print("3. Provider Config & Key Hygiene (filenames only; zero secret reads)")
    if not config_findings:
        print("   PASS   No stale backup/exhausted files or duplicate active keys found.")
    else:
        stale_by_dir: Dict[str, List[ConfigFileFinding]] = {}
        for f in config_findings:
            if f.kind == "STALE_BACKUP":
                stale_by_dir.setdefault(f.directory, []).append(f)
            else:
                print(f"   {f.status:<6} [{f.kind}] {f.directory}: {f.detail}")
        for directory, items in sorted(stale_by_dir.items()):
            worst = "FAIL" if any(i.status == "FAIL" for i in items) else "WARN"
            sample = ", ".join(i.filename for i in items[:5])
            extra = f" (+{len(items) - 5} more)" if len(items) > 5 else ""
            print(f"   {worst:<6} [STALE_BACKUP] {directory}: {len(items)} file(s): {sample}{extra}")
    print()

    if trash_log:
        print("4. Trash-Only Cleanup")
        for line in trash_log:
            print(f"   - {line}")
        print()

    if suggestions:
        print("Suggested Actions")
        seen: set[str] = set()
        for s in suggestions:
            if s not in seen:
                seen.add(s)
                print(f"   - {s}")
    else:
        print("Suggested Actions\n   - None. All checked budgets, skills, and config dirs are clean.")


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Audit cross-harness rule budgets, skill drift, and stale provider key/config backups."
    )
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON.")
    parser.add_argument(
        "--workspace",
        action="append",
        default=[],
        help="Workspace directory (or AGENTS.md path) to include. Repeatable. Defaults to cwd/git root.",
    )
    parser.add_argument(
        "--config-dir",
        action="append",
        default=[],
        help="Additional provider config directory to audit for stale/duplicate keys.",
    )
    parser.add_argument("--rule-warn-kb", type=float, default=DEFAULT_RULE_WARN_BYTES / 1024)
    parser.add_argument("--always-on-warn-kb", type=float, default=DEFAULT_ALWAYS_ON_WARN_BYTES / 1024)
    parser.add_argument("--agents-warn-kb", type=float, default=DEFAULT_AGENTS_WARN_BYTES / 1024)
    parser.add_argument(
        "--trash-stale",
        action="store_true",
        help="Move matched stale backup/exhausted files under ~/.config/ to Trash (never rm).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview --trash-stale actions without moving any files.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 on WARN as well as FAIL.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    home = Path.home()

    workspaces: List[Path] = [Path(w).expanduser() for w in args.workspace]
    cwd = Path.cwd()
    workspaces.append(cwd)
    git_root = find_git_root(cwd)
    if git_root is not None:
        workspaces.append(git_root)

    rule_warn = int(args.rule_warn_kb * 1024)
    rule_fail = max(DEFAULT_RULE_FAIL_BYTES, rule_warn * 2)
    always_on_warn = int(args.always_on_warn_kb * 1024)
    always_on_fail = max(DEFAULT_ALWAYS_ON_FAIL_BYTES, int(always_on_warn * 1.67))
    agents_warn = int(args.agents_warn_kb * 1024)
    agents_fail = max(DEFAULT_AGENTS_FAIL_BYTES, int(agents_warn * 1.6))

    rule_items, always_on_totals, rule_sugg = audit_rules(
        home, workspaces, rule_warn, rule_fail, always_on_warn, always_on_fail, agents_warn, agents_fail
    )
    skills_map, skill_findings, skill_sugg = audit_skills(home)
    extra_cfg = [Path(p).expanduser() for p in args.config_dir]
    config_findings, stale_paths, cfg_sugg = audit_config_keys(home, extra_cfg)

    trash_log: List[str] = []
    if args.trash_stale and stale_paths:
        for sp in stale_paths:
            _, msg = move_to_trash(sp, home, dry_run=args.dry_run)
            trash_log.append(msg)

    status = overall_status(
        rule_items, always_on_totals, always_on_warn, always_on_fail, skill_findings, config_findings
    )
    suggestions = rule_sugg + skill_sugg + cfg_sugg

    if args.json:
        payload = {
            "status": status,
            "thresholds_bytes": {
                "rule_warn": rule_warn,
                "rule_fail": rule_fail,
                "always_on_warn": always_on_warn,
                "always_on_fail": always_on_fail,
                "agents_warn": agents_warn,
                "agents_fail": agents_fail,
            },
            "rules": [asdict(r) for r in rule_items],
            "always_on_totals_bytes": always_on_totals,
            "skills_scanned": len(skills_map),
            "skill_findings": [asdict(f) for f in skill_findings],
            "config_findings": [asdict(c) for c in config_findings],
            "trash_log": trash_log,
            "suggestions": list(dict.fromkeys(suggestions)),
        }
        print(json.dumps(payload, indent=2))
    else:
        print_human_report(
            status,
            rule_items,
            always_on_totals,
            always_on_warn,
            always_on_fail,
            len(skills_map),
            skill_findings,
            config_findings,
            suggestions,
            trash_log,
        )

    if status == "FAIL":
        return 1
    if status == "WARN" and args.strict:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
