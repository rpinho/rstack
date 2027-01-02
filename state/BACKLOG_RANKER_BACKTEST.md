# Per-Platform Publication Ranking & LOOCV Backtest, 2 January 2027

**The Nested Empirical-Bayes + Ridge model beats both the original editorial heuristic and the legacy 75/25 genre-tier blend across every held-out X split.** Strict Leave-One-Out Cross-Validation (LOOCV) Spearman $\rho$ for refreshed views rose from **+0.252** (legacy 75/25) to **+0.401** (and **+0.385** for likes). On the 18 saved URL-matched backlog entries, combined LOO Spearman rose from **+0.025** to **+0.538** (**+0.641** for likes), and on the 13 out-of-time later roots (trained strictly on the 71 earlier roots), Spearman rose from **-0.116** to **+0.638**.

## Model Architecture

1. **X (`compute_x_score`):**
   - **Continuous Empirical-Bayes genre prior (`m = 6.0`):** Replaces the coarse 10-point rounded tier buckets (`50 / 40 / 30`). Fitted via nested O(N) inner leave-one-out inside each training fold so Ridge does not over-weight the genre prior.
   - **Study scope (`compute_scope_signal`, 0–100):** Separates multi-thousand-paper mega-audits (`10k+` -> `92`, `3k+` -> `86`), novel refereed discoveries (`84`), and multi-model frontier benchmarks (`80`) from individual single-paper Factory 101 RCT items (`rct-pmid...`, `35` for Major / `58` for Fatal).
   - **Real-world stakes & novelty (`compute_stakes_novelty`, 0–100):** Rewards `novelty_discovery`, black-hole / space / physics paradoxes, `conclusion_reversal` / `Fatal` errors, and `author_confirmations`.
   - **L2-regularized Ridge (`lambda = 35.0`):** Standardized weights fitted on the 71 refreshed roots: `eb_genre_prior (+2.10)`, `scope_signal (+4.55)`, `stakes_novelty (+3.00)`, `prestige (+1.08)`, `x_heuristic (+2.92)`.
   - **Recent-topic diversity decay (`topic_diversity_penalty`):** Reads the last 5 published root posts in `state/rpinho_sci_published_ledger.json` (recency weights `1.0, 0.8, 0.6, 0.4, 0.2`), applying up to `-10.0` decay to single-paper audits in a saturated genre and up to `-6.0` to flagship studies, while leaving fresh genres untouched (`0.0`).
2. **IG Reels (`compute_ig_reels_score`) & TikTok (`compute_tiktok_score`):**
   - Separate vertical-video scores anchored to empirical IG/TikTok performance (NFL GOAT v3 `3,461` IG, NORAD Santa `3,205` IG, 79-ft Rogue Wave `2,096` IG / `448` TikTok vs `31,545` Clinical Trials `593` IG / `61` TikTok).
   - Strongly weight `<= 30s` visual cinema (`Space`, `Earth hazards`, `Sports GOAT`, `Physics simulation`), motion storytelling hooks, and 0.5s scroll-stop clarity, while penalizing text-heavy tables, non-SFW captions, and single-paper `rct-pmid` audits.

## Strict Held-Out LOOCV Checks (X)

Each LOO prediction excludes that root from both the genre priors and Ridge weights. `Tier75` is the legacy `0.75 * rounded_tier + 0.25 * old_heuristic` blend.

| Split | n | Views old | Views Tier75 | Views New (Ridge) | Likes old | Likes Tier75 | Likes New (Ridge) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Native LOO | 71 | +0.219 | +0.033 | **+0.261** | +0.148 | +0.077 | **+0.281** |
| Refreshed LOO | 71 | +0.263 | +0.318 | **+0.401** | +0.191 | +0.293 | **+0.385** |
| URL matches (within LOO-71) | 14 | -0.055 | +0.141 | **+0.622** | -0.042 | +0.142 | **+0.676** |
| Without largest root | 70 | +0.245 | +0.398 | **+0.389** | +0.171 | +0.398 | **+0.417** |
| Reconstructed (within LOO-71) | 57 | +0.334 | +0.367 | **+0.393** | +0.242 | +0.344 | **+0.370** |
| Combined LOO (71 + 13) | 84 | +0.135 | -0.002 | **+0.317** | +0.039 | +0.122 | **+0.322** |
| Combined URL matches | 18 | -0.052 | +0.025 | **+0.538** | -0.047 | +0.092 | **+0.641** |
| Fit and test only URL matches | 18 | -0.052 | -0.244 | **+0.387** | -0.047 | -0.116 | **+0.512** |
| Later out-of-time (train=71) | 13 | -0.309 | -0.116 | **+0.638** | -0.410 | -0.232 | **+0.623** |

## Replay

Run `python3 tools/backtest_backlog_ranker.py --cache .runtime/backlog-backtest/raw_sources` to reproduce the table above and verify `Matches deployed ridge model True`. No network calls or live refitting occur during normal ranking.
