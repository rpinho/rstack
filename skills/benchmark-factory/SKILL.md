---
name: benchmark-factory
description: Modular multi-model AI benchmark factory on the Universal Factory Chassis (`tools/factory_core.py`). Make sure to use this skill whenever the user wants to design, run, backfill, or audit a multi-model AI benchmark or leaderboard, check for silent API model substitutions, `<75%` error-as-zero padding, ceiling saturation, weak canaries, within-family inversions, or judge truncation bias (`benchmark_sanity_gate.py`), or verify single-source-of-truth parity across JSON, site HTML, and launch cards. Don't use for single-paper scientific audits (`literature-audit-factory`) or drafting X launch copy (`outreach-factory`).
---

# `benchmark-factory`: Multi-Model AI Benchmark Factory

Built on the 6-stage Universal Factory Chassis (`tools/factory_core.py`). Produces unsaturated, leak-free, single-source-of-truth AI leaderboards across up to 44 canonical models while catching silent API substitutions, error-as-zero padding, and judge bias before publication.

---

## 1. Intake
- **Canonical model roster:** `docs/canonical_models.json` (tracked in repo; local overrides in `config/canonical_models.json` — US frontier, prior-gen, weak canaries, and non-US/open-weight models).
- **Cost-first routing:**
  1. `$0` native CLIs (`claude -p`, `codex exec -c model_reasoning_effort="high"`, `agy`) + included free org API credits for US labs.
  2. OpenRouter strictly for non-US / open-weight models (US-lab exclusion + monthly budget cap via OpenRouter Guardrails).
- **1-Token Silent-Substitution Probe:** Before backfilling any model via `$0` CLIs, send a 1-token probe and verify the returned response JSON `model` / `modelUsage` matches the requested model ID. Providers occasionally route deprecated or busy aliases to a different tier (e.g., `gemini-4-argon -> gemini-4-carbon`, `claude-sonnet-4-5 -> claude-opus-4-6[1m]`); aborting as `null` prevents publishing misattributed scores.

## 2. Domain Line (Code-Gated Fairness & Sanity)
1. **Closed-Book & Zero Error-as-Zero Padding:** Score `{}` as `0.0%` only on genuine model failure. Network timeouts and incomplete runs (`< 75%` finished calls) belong as `null` (`Not tested`) rather than `0.0`, because padding outages as zero silently fabricates model failures. Track `False-Refusal Count` separately so safety-filter spikes don't masquerade as capability drops.
2. **Leaderboard Sanity Gate (`tools/benchmark_sanity_gate.py`):**
   - Ceiling saturation: `#1 < 92.0%` (above 92%, headroom collapses into grading noise)
   - Top-10 spread: `(#1 - #10) >= 8.0 pts`
   - Separation: `(#1 - #2) >= 0.5 pts`
   - Weak-canary exclusion: `0` weak canaries in Top 10 (a weak canary in Top 10 signals a broken or leaky rubric)
   - Within-family inversion detector: triggers Red/Blue RCA (fix only objective harness/leakage defects, never tune to force an expected ranking)
   - Judge hygiene (`--audit-judge`): zero transcript truncation (`< 4000 chars`), Bradley-Terry bounds `>= +-12`, Leave-Own-Lab-Out (LOLO) + length-bias checks.
3. **3-Way Missing-Data Audit & SSOT:** Keep models with `< 60%` coverage or `>= 3`-rank drift visible with a `Provisional` badge and no rank. Verify `0` mismatches across JSON, `pareto_frontier_v1.json`, `site/index.html`, `X_THREAD_DRAFT.md`, and every launch card (using the benchmark repo's SSOT verifier and `eval_factory.py --item`).
4. **Warm Editorial Light Mode Site:** Default to Light Mode (`Light` / `Dark` toggle), open every tab with a clear "why you should care" headline, keep custom weighting presets genuinely distinct with live rank-shift badges, and compare labs by Lab Best + Top-3 Current-Gen.

## 3. Ground-Truth Calibration (`gold_set.json` + `scripts/eval_factory.py`)
Calibrated on **defect detection** (positive class = known real harness/leaderboard bugs that should be blocked before launch). `eval_factory.py` runs the live `tools/benchmark_sanity_gate.py` (`audit_rows` + AST `audit_judge_script`) on real 10-model leaderboard fixtures, real judge Python scripts, real 1-token probe response JSONs, completion/zero-padding tallies, and cross-artifact SSOT parity dictionaries:
- Real defects caught: Astra CLI false-refusal spike, Qwen4-Max `< 75%` padded as `0.0`, `gemini-4-argon -> gemini-4-carbon` and `claude-sonnet-4-5 -> claude-opus-4-6[1m]` silent substitutions, GOAT-Bench Factor 4 within-family inversion, ceiling saturation `#1 >= 92%`, weak canary in Top 10, judge transcript truncation (`resp[:1500]`), narrow BT bounds `(-6, 6)`, and JSON/HTML/card SSOT drift.
- Clean controls: verified passing runs across Partner-AI-Bench v5, Sleep-Bench v1, New-Year-Gym-Bench v1, GOAT-Bench NBA, Science-Bench, and Cipher-Bench (including realistic near-misses like a weak canary at `#11` and a clean `bounds=(-15, 15)` judge).

```bash
python3 skills/benchmark-factory/scripts/eval_factory.py
```

## 4. Universal QA Gate
- Run `python3 tools/benchmark_sanity_gate.py <leaderboard.json>` and `--audit-judge <judge.py>`.
- Run Playwright `check_site.py` + HTTP-200 analytics check.
- Run a fresh independent session (separate from the builder) executing `ricardo-review` with 2 other-lab reviewers and ship at `0 P0 / 0 P1`.
- Run `egress-gate scan <repo_dir>` -> `PASS`.

## 5. Compliance & Right-of-Reply
- Keep meta-benchmark repos private until explicit launch approval.
- Cross-check any external or subagent review claim against raw on-disk JSON before changing a score.

## 6. Shipping Dock / Release Queue
- Push clean public hub updates, mint a Zenodo DOI (`CC-BY-4.0`, HTTP 200), and register via `python3 tools/backlog_ranker.py --register <study.json> --check-preempt`.
