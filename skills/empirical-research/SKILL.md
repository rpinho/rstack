---
name: empirical-research
description: Repeatable 4-step workflow to empirically evaluate any new idea, research question, benchmark design, or content angle against design-principles and project-goals before building or shipping.
---

# `empirical-research`: Pre-Build & Pre-Ship Evaluation Workflow

Run this 4-step empirical loop before investing heavy compute, building a full pipeline, or shipping a public claim. Evaluate every candidate against `design-principles` and `project-goals`.

## Step 1: Prior-Art & Primary-Source Pull
Never guess from memory or rely on secondary `search_web` summaries alone.
1. **Check prior art first:** Search GitHub, arXiv, and domain archives for existing implementations, datasets, and refutations so we do not rediscover known results.
2. **Download primary sources:** Pull raw public datasets and official registries directly into `raw_sources/` (e.g., ClinicalTrials.gov, USGS, HUD, MAST, Zenodo, official PDFs, primary CSV/FITS/JSON).
3. **Scrape real external corpora:** For benchmark design, naming, or content angles, scrape live user language and discussions (`grok-ask`, `fxtwitter`, Reddit, HN) to verify what real people care about and the exact vocabulary they use.

## Step 2: Falsification & Controls
Try to break the finding or design before polishing it.
1. **Run matched controls & null tests:** Build negative controls, synthetic injection/recovery checks, permutation tests, or video-clustered / Leave-One-Out (LOO) stability checks.
2. **Audit external claims (`SCIENCE-BENCH`):** When evaluating published studies or RCTs, verify primary PDFs against registry records for arithmetic consistency, pre-registration alignment, ITT vs. conditional denominators, and differential attrition.
3. **Stress-test benchmarks:** Run `benchmark_sanity_gate.py` early on a pilot slice (closed-book `{}` baseline `0.0%`, canary separation, ceiling headroom, length-bias/LOLO judge checks) and run PCA/correlation checks (`r <= 0.80`) before locking multi-spoke rubrics.
4. **Record raw numbers:** Save machine-readable artifacts under `results/` so every downstream chart and claim traces directly to code output.

## Step 3: Cross-Lab Adversarial Audit
Subject both the substance and the public framing to independent scrutiny.
1. **Blue / Red / Blind Arbiter:** For any refutation or non-trivial claim, run an independent cross-lab review pairing distinct model families (`Claude` + `GPT`).
2. **Verify the compressed artifact:** Pass the exact 280-character Post 1, Card 1, or video script through the adversarial reviewer alongside the underlying data so simplification never flips meaning or drops a load-bearing caveat.
3. **Resolve every blocking defect:** Fix objective harness, math, or provenance bugs immediately and re-verify; never tune rubrics merely to force a desired ranking.

## Step 4: Explicit Gate Decision (`SHIP` / `REVISE` / `PARK`)
Score the candidate explicitly against `project-goals` and emit one clear verdict:

| Verdict | Criteria | Next Action |
|---|---|---|
| **`SHIP`** | Passes primary-source verification, falsification controls, cross-lab `ACCEPT`, applicable gates (`benchmark_sanity_gate.py`, `story_gate.py`, `video_pace_gate.py`, `egress-gate`), and the 2-second "So what?" test. | Mint DOI / package complete launch bundle and queue via `backlog_ranker.py`. |
| **`REVISE`** | Core signal is real, but a concrete defect remains (missing control, ceiling saturation, jargon in Post 1, visual density `< 0.72`, or failing gate). | Fix the specific gap and re-run Steps 2-4. |
| **`PARK`** | Effect collapses under controls, prior art already solved it identically, or the result fails the 2-second "So what?" test despite valid math. | Archive cleanly in the domain repo with an honest null/summary note; do not force weak stories onto social feeds. |
