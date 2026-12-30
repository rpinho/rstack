---
name: ideas-factory
description: Modular topic-sourcing and TAM-triage factory on the Universal Factory Chassis (`tools/factory_core.py`). Make sure to use this skill whenever the user wants to source new open-science or benchmark topics, triage X bookmarks or daily digests, score candidate ideas on empirical TAM and primary-data falsifiability, filter out low-signal or duplicate pitches, or update `state/ideas_backlog.json`. Don't use for simply summarizing an X feed without research triage (`x-ingest`) or executing an already-selected study (`research-factory`).
---

# `ideas-factory`: High-TAM Open-Science & Benchmark Topic Factory

Built on the 6-stage Universal Factory Chassis (`tools/factory_core.py`). Converts raw daily signal (bookmarks, community registries, scientific releases, and viral folklore claims) into ranked, falsifiable, primary-data-ready research candidates in `state/ideas_backlog.json`.

---

## 1. Intake
- **Saved X bookmarks & daily digests:** high-signal scientific leads, real public viral claims to test empirically (auditing genuine "creator folklore" on raw data rather than internal ops questions), and newly released public datasets.
- **Community registries (`state/community_registries.md`):** open tracks on PublicPaper, Skydex, Earthdex, Pastdex, and Tao Optimization Problems.
- **Historical engagement prior (`state/rpinho_sci_published_ledger.json` + `state/BACKTEST_TAM_MODEL_1227.md`):** empirical category medians (Universal Benchmarks > Space Discovery > Earth/History > Science Audits > Sports/AI-Science > Holiday/Niche).

## 2. Domain Line (`tools/assembly_line.py --status` + `eval_factory.py --item`)
Run deterministic topic-triage rules before spending compute on a lane, because compute spent on paywalled, non-falsifiable, or low-TAM topics cannot be recovered downstream:
1. **Primary-Data Gate:** Confirm an open, downloadable primary archive exists (FITS/HDF5/JATS XML/CSV/TAP/API). Secondary-blog rumors and paywalled abstracts fail reproducibility at Stage 1.
2. **Falsifiability & 1-Sentence Method Gate:** State the core test in 1 sentence with 1 concrete KPI and a negative control so blind referees can verify it cleanly.
3. **TAM & Follower-Graph Expansion Gate:** Score via `tools/backlog_ranker.py` (`auto_score_item` + `compute_x_score`) to favor topics with broad human interest, clear stakes, and QT-magnet potential beyond narrow niche bubbles.
4. **De-duplication & Anti-Noise Filter:** Filter out already-published duplicates, social/Slack drama, internal ops trivia, and abstract simulations lacking a concrete human hook.

## 3. Ground-Truth Calibration (`gold_set.json` + `scripts/eval_factory.py`)
Calibrated against real historical breakout hits (Gaia DR4 5-star system `236K` views, 31,545 clinical trials audit `182.6K` views, Partner-AI-Bench `1.2M` views, NASA Roman S3 Day-1 `81.2K` views, Kilauea 20/20 precursors, Ocean Station Papa 24.13m rogue wave) versus real historical underperformers and rejected noise (abstract simulated-body Olympiad `663` views, holiday-only trivia `1.6K` views, Slack drama, secondary-blog rumors, duplicate reruns). `eval_factory.py` invokes the live `backlog_ranker.py` scoring engine plus archive-URL, duplicate-slug, and anti-noise checks.

```bash
python3 skills/ideas-factory/scripts/eval_factory.py
python3 skills/ideas-factory/scripts/eval_factory.py --item candidate.json
```

## 4. Universal QA Gate
- Run `python3 tools/assembly_line.py --status` to verify ranked queue state against live ledger weights.
- Confirm no candidate IDs collide with `state/publish_backlog.json`.
- Run `egress-gate scan` before committing any public backlog or skill updates.

## 5. Compliance & Right-of-Reply
- Exclude Slack drama and non-public/embargoed datasets at intake so private material never enters research queues.
- Keep candidate slugs neutral and scientific so downstream hub directories remain professional and non-sensationalist.

## 6. Shipping Dock / Release Queue
- Approved top-ranked ideas graduate into `state/ideas_backlog.json` and dispatch to the matching domain factory (`literature-audit-factory`, `astronomy-earth-factory`, `benchmark-factory`, or `math-proof-factory`).
