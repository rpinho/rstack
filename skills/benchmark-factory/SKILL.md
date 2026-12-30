---
name: benchmark-factory
description: Modular multi-model AI benchmark factory on the Universal Factory Chassis (tools/factory_core.py). Runs 44-model rosters via $0 native CLIs + free org credits + non-US OpenRouter guardrails, enforces silent-substitution probes, <75% null coverage, benchmark_sanity_gate.py, SSOT parity, Light Mode sites, and fresh-session independent-launch-review.
---

# `benchmark-factory`: Multi-Model AI Benchmark Factory

Built on the 6-stage Universal Factory Chassis (`tools/factory_core.py`). Produces unsaturated, leak-free, single-source-of-truth AI leaderboards across up to 44 canonical models while preventing silent API substitutions, error-as-zero padding, and judge bias.

---

## 1. Intake
- **Canonical model roster:** `config/canonical_models.json` (US frontier, prior-gen, weak canaries, and non-US/open-weight models).
- **Cost-first routing:**
  1. `$0` native CLIs (`claude -p`, `codex exec -c model_reasoning_effort="high"`, `agy`) + included free org API credits for US labs.
  2. OpenRouter strictly for non-US / open-weight models (US-lab exclusion + monthly budget cap via OpenRouter Guardrails).
- **1-Token Silent-Substitution Probe (Mandatory before backfill):** Verify the response JSON `model` / `modelUsage` matches the requested model ID; abort as `null` on silent server-side substitutions (e.g., `gemini-4-argon -> gemini-4-carbon`, `claude-sonnet-4-5 -> claude-opus-4-6[1m]`).

## 2. Domain Line (Code-Gated Fairness & Sanity)
1. **Closed-Book & Zero Error-as-Zero Padding:** `{}` = `0.0%` only on genuine model failure. Never pad API timeouts/errors as `0.0`; blank incomplete runs (`< 75%` finished calls) as `null` (`Not tested`). Track `False-Refusal Count` separately.
2. **Leaderboard Sanity Gate (`tools/benchmark_sanity_gate.py`):**
   - Ceiling saturation: `#1 < 92.0%`
   - Top-10 spread: `(#1 - #10) >= 8.0 pts`
   - Separation: `(#1 - #2) >= 0.5 pts`
   - Weak-canary exclusion: `0` weak canaries in Top 10
   - Within-family inversion detector: triggers Red/Blue RCA (fix ONLY objective harness/leakage defects)
   - Judge hygiene (`--audit-judge`): zero transcript truncation (`< 4000 chars`), Bradley-Terry bounds `>= +-12`, Leave-Own-Lab-Out (LOLO) + length-bias checks.
3. **3-Way Missing-Data Audit & SSOT:** Models with `< 60%` coverage or `>= 3`-rank drift stay visible with a `Provisional` badge and no rank. Enforce `0` mismatches across JSON, `pareto_frontier_v1.json`, `site/index.html`, `X_THREAD_DRAFT.md`, and every launch card (`verify_single_source_of_truth.py`).
4. **Warm Editorial Light Mode Site:** Default Light Mode (`Light` / `Dark` toggle), bold opening headline on every tab, genuinely distinct custom weighting presets with live rank-shift badges, and Lab Best + Top-3 Current-Gen lab comparisons.

## 3. Ground-Truth Calibration (`gold_set.json` + `scripts/eval_factory.py`)
Calibrated on **defect detection** (positive class = known real harness/leaderboard bugs that MUST be caught before launch):
- Real defects caught: Astra CLI silent refusal / incomplete run, Qwen4-Max `< 75%` padded as `0.0`, `gemini-4-argon -> gemini-4-carbon` silent substitution, `claude-sonnet-4-5 -> claude-opus-4-6[1m]` silent substitution, GOAT-Bench Factor 4 within-family inversion, ceiling saturation `#1 >= 92%`, weak canary in Top 10, judge transcript truncation `< 4000 chars`.
- Clean controls: verified passing runs across Partner-AI-Bench v5, Sleep-Bench v1, New-Year-Gym-Bench v1, GOAT-Bench NBA, Science-Bench, and Cipher-Bench.

```bash
python3 skills/benchmark-factory/scripts/eval_factory.py
```

## 4. Universal QA Gate
- Run `python3 tools/benchmark_sanity_gate.py <leaderboard.json>` and `--audit-judge <judge.py>`.
- Run Playwright `check_site.py` + HTTP-200 analytics check.
- Run a **fresh independent session** (never the builder) executing `independent-launch-review` with 2 other-lab reviewers -> ship ONLY at `0 P0 / 0 P1`.
- Run `egress-gate scan <repo_dir>` -> `PASS`.

## 5. Compliance & Right-of-Reply
- Keep meta-benchmark repos strictly `PRIVATE` until explicit launch approval.
- Triple-check external/subagent review claims against raw on-disk JSON before accepting any score change.

## 6. Shipping Dock / Release Queue
- Push clean public hub updates, mint Zenodo DOI (`CC-BY-4.0`, HTTP 200), and register via `python3 tools/backlog_ranker.py --register <study.json> --check-preempt`.
