---
name: create-factory
description: Meta-skill for turning any recurring open-science, benchmark, math, or outreach workflow into a modular, ground-truth-calibrated `skills/<name>-factory/` skill on the Universal Factory Chassis (`tools/factory_core.py`). Use whenever the user wants to turn a repeating workflow into a factory, scaffold a new `*-factory` skill, build a realistic `gold_set.json`, or run a Precision/Recall hill-climbing loop on domain detectors—even if they don't explicitly name `factory_core.py`. Don't use for running the existing 24/7 research assembly line (`research-factory`) or creating generic non-factory skills (`skill-creator`).
---

# `create-factory`: Universal Factory Builder & Hill-Climbing Meta-Skill

Factories in the real world do not reinvent the conveyor belt for every product. They share a **universal chassis** and swap in a **domain-specific production line** calibrated against real ground truth.

Use this skill whenever a workflow repeats weekly or daily and needs deterministic screening, measurable Precision/Recall calibration, universal QA gating, and a clean handoff to the Release Queue.

---

## The 6-Stage Universal Factory Chassis (`tools/factory_core.py`)

Every `skills/<name>-factory/` implements the same 6 stages:

```text
1. Intake
   └─ Primary data, bookmarks, archives, registries, or release-queue items
2. Domain Line
   └─ Deterministic scanners, solvers, verifiers, or renderers (code > prose)
3. Ground-Truth Precision/Recall Calibration (`gold_set.json` + `skills/<domain>-factory/scripts/eval_factory.py`)
   └─ Scored via `factory_core.eval_precision_recall()` on real past hits + clean controls
4. Universal QA Gate (`factory_core.qa_gate()`)
   └─ Cross-lab blind referee (2+ independent labs `ACCEPT`) + `egress-gate` + `editorial_review_gate.py`
5. Compliance & Right-of-Reply
   └─ Neutral naming, Fatal-error 2-day author right-of-reply (`tools/author_notify.py`), embargo & velocity guards
6. Shipping Dock / Release Queue
   └─ Hub repo push + Zenodo DOI + Registry PR (`skydex`/`earthdex`/`pastdex`/`teorth`) + `backlog_ranker.py --register --check-preempt`
```

---

## Modular Factory Catalog

| Factory Skill | Domain | Primary Intake | Ground-Truth Calibration Target |
|---|---|---|---|
| `ideas-factory` | Topic sourcing & TAM triage | Bookmarks, digests, registries, published ledger | Historical top-performing studies vs. low-signal/ungrounded noise |
| `literature-audit-factory` | Clinical trials & academic papers | Primary JATS XML, PMC, ClinicalTrials.gov v2 | Confirmed paper/RCT errors + synthetic XML mutations vs. clean controls |
| `astronomy-earth-factory` | Space & Earth primary archives | NASA Roman, Gaia DR4, CALIPSO, GOES, USGS, NOAA | Verified TNOs, eruptions, star systems, lenses vs. verified nulls & failed controls |
| `benchmark-factory` | Multi-model AI benchmarks | Native `$0` CLIs, free org credits, OpenRouter non-US | Known harness bugs, silent substitutions, inversions vs. clean passing runs |
| `math-proof-factory` | Open math constants & Lean 4 | Tao Optimization Problems, Erdős problems, Lean 4 | Merged Tao PRs & verified Lean proofs vs. invalid/leaky submissions |
| `outreach-factory` | Editorial, video, cards & distribution | Release Queue (`publish_backlog.json`) | Empirical backtest winners vs. real editorial, B-roll, & formatting defects |

---

## How to Convert a Recurring Workflow into a Factory

### Step 1: Scaffold the Factory Directory

Run the scaffolder (use `--dry-run` first to preview):

```bash
python3 skills/create-factory/scripts/scaffold_factory.py \
  --name <domain> \
  --domain "<short domain label>"
```

This creates:
- `skills/<domain>-factory/SKILL.md`
- `skills/<domain>-factory/gold_set.json`
- `skills/<domain>-factory/scripts/eval_factory.py`

### Step 2: Seed `gold_set.json` from Real History (Never Toy Placeholders)

Populate `positives` and `negatives` from **actual historical cases**:
- **Positives:** confirmed discoveries, merged PRs, breakout launches, or **confirmed defects/bugs** (for QA/audit factories where catching a failure is the positive class).
- **Negatives:** verified clean controls, verified nulls, rejected low-signal ideas, or known-good passing runs.
- Keep `positives` and `negatives` strictly disjoint (enforced by `factory_core.eval_precision_recall()`).
- Keep every record **100% egress-clean** (no absolute local home or external volume paths, no private names or credentials).

### Step 3: Wire Deterministic Rules in `skills/<domain>-factory/scripts/eval_factory.py`

Implement `predict_positive(item: dict) -> tuple[bool, list[str]]` using the real deterministic checks from your domain tools (never hardcode IDs!). Return both the boolean decision and human-readable trigger reasons so every False Positive and False Negative is immediately diagnosable.

### Step 4: Run the Precision/Recall Hill-Climbing Loop

```bash
# 1. Run single-factory calibration
python3 skills/<domain>-factory/scripts/eval_factory.py

# 2. Run fleet-wide calibration across all factories
python3 tools/factory_core.py --eval-all
```

Hill-climb on a tight loop:
1. Inspect the exact `False Negatives` (missed hits/defects) and `False Positives` (false alarms).
2. Add or refine a **general, physical/statistical/code rule** (never overfit to a single item ID).
3. Re-run `eval_factory.py` and verify Precision >= `target_precision` and Recall >= `target_recall`.
4. Add newly discovered edge cases from live production runs back into `gold_set.json` as permanent regression tests.

### Step 5: Universal QA Gate & Blind Cross-Lab Review

Before promoting any factory change or shipping a factory output:
1. Run `egress-gate scan skills/<domain>-factory/` -> must exit `0` (`PASS`).
2. Run `python3 tools/doctor.py` -> verify zero broken symlinks or byte-budget regressions.
3. Run an **independent cross-lab blind review** (2+ labs, e.g., Claude + Codex) on the factory's `SKILL.md`, `gold_set.json`, and `eval_factory.py` to catch leakage, circularity, or missing failure modes.
4. For public launches, run `independent-launch-review` in a fresh session (0 P0 / 0 P1) before shipping.
