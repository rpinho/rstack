---
name: learn
description: Distill reusable behaviors, guardrails, or workflows from recent corrections, overrides, or hard-won fixes into Claude Code rules (CLAUDE.md / .claude/rules/), skills (~/.claude/skills/), or hooks — always proposing exact diffs for approval before editing.
---

# `/learn` — Persist Reusable Behaviors

Use this skill when the user invokes `/learn` or asks to remember/persist a correction, workflow fix, or behavioral guardrail for future sessions.

## 1. Identify What to Learn
1. **Analyze recent user messages:** Prioritize explicit corrections, constraints, overrides, or pointers (e.g., "no", "instead", "never do X", "that failed").
2. **Isolate the pivotal fix:** Compare failed attempts with the resolution that worked.
3. **Determine root cause & scope:** Address the underlying failure mode, not a one-off surface symptom. Decide whether the learning is global (all projects) or project-specific.
4. **Verify learning is warranted:** If the session did not reveal any new reusable behavior or constraint, say so plainly and exit without proposing edits.

## 2. Classify the Target Layer (Enforceability Hierarchy)
Follow `architecture > compiler > CI/lint/hook > rule > prose`:
1. **Hook / Script (`~/.claude/hooks/` or repo CI/lint):** Whenever a recurring constraint can be enforced mechanically in code (e.g., lint gate, egress check, cap check), propose a hook or lint check rather than prose alone.
2. **Rule (`~/.claude/CLAUDE.md`, project `CLAUDE.md`, or `.claude/rules/*.md`):** Universal behavioral guardrails, strict constraints, editorial/communication standards, or invariants that must apply every turn.
3. **Skill (`~/.claude/skills/<name>/SKILL.md` or project `.claude/skills/`):** Actionable multi-step tool chains, runbooks, flag combinations, or domain workflows loaded on demand.

## 3. Update Existing (Prefer) vs. Create New
- **Inspect existing config first:** Read the target `CLAUDE.md`, `.claude/rules/*.md`, or relevant `SKILL.md` before proposing anything.
- **Prefer updating** an existing rule or skill if it was used but failed, missed an edge case, or drifted.
- **Watch context/size budgets:** Keep `CLAUDE.md` lean and scannable. If adding to a file would bloat it, propose condensing existing bullets or splitting into a scoped `.claude/rules/<topic>.md` or on-demand skill instead of blindly appending.
- **Create new** only for a genuinely distinct domain/workflow or when splitting an oversized file.

## 4. Mandatory Proposal Workflow (Never Edit Unapproved)
**Do NOT modify `CLAUDE.md`, rules, skills, or hooks immediately.**
1. Present a concise, structured **Learning Proposal** covering:
   - **Target file(s)** and classification (`Hook` / `Rule` / `Skill`, `Update` vs `Create`).
   - **Root cause** from the recent interaction (1–2 sentences).
   - **Exact text addition / diff** to apply.
   - **Verification check** (file size/budget, syntax/frontmatter, or test command).
2. Wait for explicit user approval (`Proceed` / `yes` / edits) before writing any configuration file.
3. After approval, apply the exact edits, run the verification check, and report the updated file path(s) and final line/byte count.
