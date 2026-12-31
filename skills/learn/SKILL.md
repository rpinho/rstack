---
name: learn
description: Distill reusable behaviors, guardrails, or workflows from recent corrections, overrides, or hard-won fixes using the Shift-Left Inverse Pyramid (Architecture/Code -> Deterministic Linter/Test/Hook -> Minimal Prose only with explicit justification). Always propose exact diffs for approval before editing.
---

# `/learn` — Shift-Left Learning Protocol (Inverse Pyramid)

Use this skill whenever the user invokes `/learn`, says "learn this", or asks to persist a correction, workflow fix, or behavioral guardrail for future sessions.

**Core Principle (Shift Left):** Prose rules are the **last resort**, never the default. Agents routinely miss prose under load; deterministic architecture, linters, tests, and hooks never forget.

## 1. Identify What to Learn
1. **Analyze recent user messages:** Prioritize explicit corrections, constraints, overrides, or misses (e.g., "no", "why did you miss X", "never do Y", "that failed").
2. **Isolate the root cause:** Identify the structural failure mode that allowed the miss, not just the surface wording.
3. **Apply the 3-Part Quality Bar:** A learning earns persistence ONLY if it is **high-signal** (the agent would reliably get it wrong without it), **high-frequency** (recurs across sessions/tasks), or **high-impact** (getting it wrong causes real damage or wasted work). Otherwise decline and exit cleanly.

## 2. Mandatory Shift-Left Classification (Inverse Pyramid)

Evaluate layers strictly **top-to-bottom** and stop at the highest layer that can enforce the constraint:

1. **Tier 1 — Architecture / Code Change (Best):** Change the code, schema, default argument, or tool wrapper so the wrong path is impossible or the right path is automatic (e.g., making a CLI enforce a flag, reading a config file instead of hardcoding, removing an obsolete adapter).
2. **Tier 2 — Deterministic Gate / Linter / Test / Hook (0-LLM):** Encode the miss as a fast deterministic check that exits non-zero on violation (e.g., `tools/editorial_lint.py`, `tools/visual_lint.py`, `tools/reply_target_gate.py`, `tools/launch_postflight_gate.py`, a `pytest` regression test, or a `SessionStart`/`PreToolUse` hook).
3. **Tier 3 — Minimal Prose Rule or Skill (Last Resort ONLY):** Edit `AGENTS.md`, `CLAUDE.md`, `rules/*.md`, or `SKILL.md` ONLY for genuine judgment calls that cannot be checked mechanically in code.

**Hard Anti-Prose-Default Gate:**
- A `/learn` proposal that ONLY edits prose (`.md` rules/skills) is **INVALID** unless it includes an explicit **`Why Tier 1 & Tier 2 cannot enforce this:`** line proving no script, linter, test, or hook can check the constraint.
- Whenever you add a Tier 1/2 code gate, keep any accompanying prose note to **1 line pointing to the enforcing tool** (subtract obsolete prose instead of bloating rules).

## 3. Update Existing (Prefer) vs. Create New
- **Inspect existing tools & rules first:** Prefer adding a check to an existing linter (`editorial_lint.py`, `visual_lint.py`, `reply_target_gate.py`, `launch_postflight_gate.py`) or tightening an existing rule over creating redundant files.
- **Subtract before you add:** When moving a prose rule into code/hooks, delete or condense the redundant prose lines to protect context budgets.

## 4. Mandatory Proposal Workflow (Never Edit Config Unapproved)
**Do NOT modify global rules, skills, or hooks without approval.**
1. Present a concise **Shift-Left Learning Proposal** covering:
   - **Root cause** (1-2 sentences).
   - **Chosen Tier** (`Tier 1: Architecture/Code` | `Tier 2: Linter/Test/Hook` | `Tier 3: Minimal Prose` + mandatory `Why Tier 1 & Tier 2 cannot enforce this:` justification if Tier 3).
   - **Target file(s)** and exact code/test/diff to apply (plus any obsolete prose to delete).
   - **Verification command** (exact `pytest` / linter / `egress-gate` check that proves the new gate catches the failure).
2. Wait for explicit user approval (`Proceed` / `yes` / edits) before writing.
3. After approval, apply the edits, run the verification command to prove the new gate catches the exact miss, and report the updated paths and test output.
