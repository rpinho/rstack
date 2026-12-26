---
name: rstack-doctor
description: Audit cross-harness instruction/rule byte budgets, duplicate or drifted skills, and stale provider API key/config backups using tools/doctor.py. Use when checking config hygiene, compacting oversized AGENTS.md or rule files, or cleaning up cross-harness skill drift.
---

# `rstack-doctor`: Cross-Harness Config & Hygiene Auditor

Use this skill to run a zero-token audit of instruction budgets, cross-harness skill parity, and provider config hygiene across Antigravity, Claude Code, Codex, and workspace `AGENTS.md` files.

## 1. Run the Read-Only Audit

```bash
python3 tools/doctor.py
```

Useful flags:
- `--json`: machine-readable report for CI, scripts, or orchestrators.
- `--workspace PATH`: audit an additional repo or `AGENTS.md` (repeatable; current directory and git root are included automatically).
- `--strict`: exit non-zero on `WARN` as well as `FAIL`.
- `--trash-stale --dry-run`: preview stale backup/exhausted files under `~/.config/` that can be moved to Trash.
- `--trash-stale`: move matched stale backup/exhausted files to Trash (never uses destructive `rm`; respects `RH_TRASH_COMMAND` on Linux).

## 2. Interpret Budgets & Warnings

| Check | Warn | Fail | Action |
|---|---|---|---|
| Per rule file (`~/.gemini/config/rules/*.md`) | `> 6 KB` | `> 12 KB` | Split playbooks into a conditional rule (`trigger: model_decision`) or an on-demand skill. |
| Total always-on rules per harness | `> 12 KB` | `> 20 KB` | Compact redundant prose; keep only universal invariants always-on. |
| Workspace `AGENTS.md` | `> 15 KB` | `> 24 KB` | Tighten phrasing while preserving 100% of hard rules, links, and routing rows (target `~9-11 KB`). |
| `DUPLICATE_IN_HARNESS` | Any | n/a | Remove duplicate copies inside the same harness so only one canonical symlink remains. |
| `CONTENT_DRIFT` | Any | n/a | Compare `SKILL.md` variants across harnesses, merge the latest improvements into the canonical repo skill, and symlink all harnesses to it. |
| `BROKEN_SYMLINK` | Any | n/a | Repoint the symlink to the canonical skill directory or move the dangling link to Trash. |
| `STALE_BACKUP` / `MULTIPLE_ACTIVE_KEYS` | Config `.bak*` | Stale/duplicate API keys | Keep strictly one active key file per provider directory. Preview with `--trash-stale --dry-run` and trash stale backups. `doctor.py` inspects filenames only and never reads or prints secret values. |

## 3. Safe Rule-Compaction Workflow

When compacting an oversized `AGENTS.md`, `CLAUDE.md`, or rule file:
1. Inventory every distinct constraint, numeric threshold, file/code link, and routing row before editing.
2. Delete only redundant phrasing, repeated clauses, and verbose narrative; never drop a concrete guardrail or enforcement link.
3. Move detailed domain playbooks or multi-step checklists into conditional rules (`trigger: model_decision`) or on-demand skills.
4. Re-run `python3 tools/doctor.py` to verify budgets are `PASS`, then run `egress-gate scan` before committing or pushing public repos.
