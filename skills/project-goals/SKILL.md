---
name: project-goals
description: Measurable success criteria and hard release gates for open-science discoveries, AI benchmarks, public distribution, and operations hygiene. Use when scoping work, auditing readiness, or deciding whether to ship, revise, or park a project.
---

# `project-goals`: Measurable Success Criteria

Every project, benchmark, release, and operational workflow is judged against these concrete, machine-checkable criteria. If a mandatory gate fails, revise or park the work rather than shipping around it.

## 1. Open-Science Discoveries & Audits
- **Reproducible primary provenance:** Raw public archive files or primary PDFs/registries downloaded and referenced; analysis scripts reproduce all headline numbers from scratch.
- **Adversarial refereeing:** Independent cross-lab blind referee (`Claude` + `GPT` family, never sole same-lab review) returns `VERDICT: ACCEPT` on both methodology and compressed public copy.
- **Egress cleanliness:** `egress-gate scan` returns `PASS` with zero private paths, secrets, or personal data leaks.
- **Archival persistence:** Zenodo DOI minted (`CC-BY-4.0`, truthful AI disclosure), verified HTTP `200`, and badged in the repository README.
- **Clean hub routing:** New studies live inside an existing 1-word domain hub repository (`math`, `lean`, `biology`, `physics`, `space`, `science`, `earth`, `ocean`, `history`, `oss`, etc.) rather than spawning single-use repos.

## 2. AI Benchmarks
- **Leaderboard sanity (`benchmark_sanity_gate.py`):**
  - `#1 < 92%` (no ceiling saturation).
  - Top-10 spread `>= 8` points (meaningful discrimination).
  - `#1 - #2 >= 0.5` points (clear separation at the top).
  - `0` weak canary models in the Top 10.
  - Closed-book baseline `{}` scores `0.0%`; judge transcripts never truncated; length-bias and LOLO checks run.
- **Frontier shape diversity:** Composite radars cap at `<= 6` orthogonal FIFA-style spokes validated via PCA, pairwise correlation (no redundant pairs with `r > 0.80`), and Leave-One-Out frontier shape stability.
- **Strict missing-data hygiene:** Missing model scores remain `null` (strict zero-padding ban; never substitute `0` for unrun models).
- **Roster completeness:** Evaluate against the canonical 40+ model roster (`config/canonical_models.json`) using matched high reasoning effort across labs, tracking `False-Refusal Count` separately.

## 3. Publishing & Distribution
- **Text & voice gates:** `xlint.py` returns `PASS` (zero em dashes, AI-Slop `<= 2/10`, benchmark receipt attached with `>= 2` real scraped same-topic posts).
- **Story structure gate:** `story_gate.py` returns `7/7 STORY_PASS` (clear 2-second hook, concrete original finding, plain-English Post 1, zero buried lede).
- **Vertical video pacing gate:** `video_pace_gate.py` returns `PACE_PASS`:
  - Total runtime `<= 29.5s` (`9:16` native vertical cut).
  - Speech rate `140-166 WPM` with deadpan cadence and `silencedetect` tightening.
  - Visual density `active_height_ratio >= 0.72` and "So what?" landed in `<= 8s`.
- **Lossless visual assets:** Chart/UI PNGs quantized to 256-color indexed PNG (`pal256`, `dither=none`) with `png_bytes < 0.50 * Q85_JPG_bytes`, verified via live delivery check, plus `1280x640` `assets/social_preview.png`.
- **Empirical GTM prioritization:** Publish queue ranked and calibrated via `backlog_ranker.py` against real multi-platform engagement data rather than intuition.

## 4. Operations & Cost Hygiene
- **Zero-dollar native CLIs first:** Burn native CLI quotas (`claude`, `codex`, `agy`) before touching paid API routes.
- **Strict spend caps:** Maintain strictly one active OpenRouter key (Auto Top-Up OFF), verify credits before batch sweeps, and enforce `--max-spend-usd` in code.
- **Config & harness parity (`tools/doctor.py`):**
  - Total always-on rules `< 12.0 KB` per harness (`[PASS]`).
  - Zero cross-harness skill drift (`0` `DUPLICATE_IN_HARNESS`, `0` `CONTENT_DRIFT`, `0` `BROKEN_SYMLINK`).
  - Zero stale API key backups or duplicate active key files.
