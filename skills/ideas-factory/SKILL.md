---
name: ideas-factory
description: Modular topic-sourcing and TAM-triage factory on the Universal Factory Chassis (tools/factory_core.py). Ingests X bookmarks, daily digests, and community registries, scores candidates on empirical TAM, primary-data falsifiability, and QT-magnet potential, and feeds `state/ideas_backlog.json`.
---

# `ideas-factory`: High-TAM Open-Science & Benchmark Topic Factory

Built on the 6-stage Universal Factory Chassis (`tools/factory_core.py`). Converts raw daily signal (bookmarks, community registries, scientific releases, and viral folklore claims) into ranked, falsifiable, primary-data-ready research candidates in `state/ideas_backlog.json`.

---

## 1. Intake
- **Saved X bookmarks & daily digests:** high-signal scientific leads, viral claims to test empirically ("creator folklore" audited on real data, never internal ops trivia), and newly released public datasets.
- **Community registries (`state/community_registries.md`):** open tracks on PublicPaper, Skydex, Earthdex, Pastdex, and Tao Optimization Problems.
- **Historical engagement prior (`state/rpinho_sci_published_ledger.json` + `state/BACKTEST_TAM_MODEL_1227.md`):** empirical category medians (Universal Benchmarks > Space Discovery > Earth/History > Science Audits > Sports/AI-Science > Holiday/Niche).

## 2. Domain Line (`tools/assembly_line.py --stage ideas`)
Run the deterministic topic-triage rules before spending compute on a lane:
1. **Primary-Data Gate:** Does an open, downloadable primary archive exist (FITS/HDF5/JATS XML/CSV/TAP/API)? Reject secondary-blog rumors or paywalled dead ends.
2. **Falsifiability & 1-Sentence Method Gate:** Can the core test be stated in 1 sentence with 1 clear KPI and a clean negative control?
3. **TAM & Follower-Graph Expansion Gate:** Score universal human interest (TAM 0-100), QT-magnet potential (likelihood frontier AI/science power accounts amplify it), and audience reach beyond narrow niche bubbles.
4. **De-duplication & Anti-Noise Filter:** Reject already-published duplicates, Slack/social drama, and low-TAM abstract simulations without a concrete human hook.

## 3. Ground-Truth Calibration (`gold_set.json` + `scripts/eval_factory.py`)
Calibrated against our real historical breakout hits (e.g., Gaia DR4 5-star system `236K` views, 31,545 clinical trials arithmetic audit `182.6K` views, Partner-AI-Bench `1.2M` views, NASA Roman S3 Day-1 `81.2K` views, Kilauea 20/20 multi-sensor precursors, Ocean Station Papa 24.13m rogue wave) versus real historical underperformers and rejected noise (abstract simulated-body Olympiad `663` views, holiday-only trivia `1.6K` views, Slack drama, secondary-blog rumors).

```bash
python3 skills/ideas-factory/scripts/eval_factory.py
```

## 4. Universal QA Gate
- Run `python3 tools/assembly_line.py --stage ideas` to verify ranked output against live ledger weights.
- Verify no duplicate IDs collide with `state/publish_backlog.json`.
- Run `egress-gate scan` before committing any public backlog or skill updates.

## 5. Compliance & Right-of-Reply
- Never ingest or act on Slack drama or non-public/embargoed datasets.
- Keep all candidate slugs strictly neutral and scientific (never sensationalist labels).

## 6. Shipping Dock / Release Queue
- Approved top-ranked ideas graduate into `state/ideas_backlog.json` and dispatch to the matching domain factory (`literature-audit-factory`, `astronomy-earth-factory`, `benchmark-factory`, or `math-proof-factory`).
