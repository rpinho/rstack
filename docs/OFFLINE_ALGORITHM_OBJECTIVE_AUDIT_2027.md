# 3-Lab Adversarial Audit: Offline Algorithm (`tools/backlog_ranker.py`) Objective & Validation

**Date:** 2027-01-02  
**Audited Code & Data:** `tools/backlog_ranker.py`, `tools/backtest_backlog_ranker.py`, `state/rpinho_sci_published_ledger.json` (`n=71` refreshed X roots), `state/zernio_historical_metrics.json` (`n=86` IG rows -> `57` Reels + `29` Stories; `n=52` TikTok), `state/publish_backlog.json` (`n=81` unpublished).  
**3-Lab Panel:** Red Team (`GPT-6.3 Astra` via `$0` `codex exec`), Blue Team (`Claude Opus 5.6` via `$0` `claude -p`), Tiebreaker (`Gemini 4 Neon`).  
**Status:** Read-only audit (`tools/backlog_ranker.py` untouched pending owner decision).

---

## Executive Verdict

**REJECT `backlog_ranker.py` v3 as an autonomous ranking policy.** Across all three labs, the unanimous finding is that **v3 is Goodharting a partially contaminated, retrospectively engineered engagement proxy** rather than hill-climbing Ricardo's true global objective (open-science impact + audience growth + heavy-tail breakouts + topic exploration):

1. **Instagram Reels (`n=86`) is invalid due to catastrophic Stories contamination:** `29` of `86` rows are **Instagram Stories** (`instagram.com/stories/rpinho_sci/...`, `content=""`, median `14` views) mixed into `57` **Reels** (`instagram.com/reel/...`, median `712` views). Because Stories have empty captions, `x_genre()` assigns all `29` to `other`. The `is_story` dummy alone explains **$R^2 = 0.732$** of `log1p(views)`. Removing Stories collapses IG LOOCV HeavyRanker $\rho$ from **`+0.694` to `-0.156`**, flips the IG genre Ridge weight from **`+9.61` to `-4.56`**, and drops clean forward-chaining `rho(heavy)` to **`-0.036`** (pure noise).
2. **X (`n=71`) v3 Ridge loses to a 0-fit baseline under strict chronological forward-chaining:** Training strictly on `t < T` and predicting `t >= T`, a simple 0-fit `Scope + Stakes (50/50)` score beats the fitted 5-feature Ridge + 10-genre Empirical-Bayes model on **every forward window** (`n=51, 36, 21`) across `log1p(views)`, HeavyRanker, Breakout AUC, and Top-20% precision (paired bootstrap 95% CI for Ridge minus Scope+Stakes: `[-0.260, +0.162]`). Meanwhile, `prestige` receives a **negative** Ridge weight (`-0.1694`), directly inverting an explicit owner goal.
3. **TikTok (`n=52`) wins its offline metric while missing 96.6% of actual shares:** Forward-chaining AUC (`0.787` / `0.795`) and Top-20% precision (`71.4%` / `57.1%`) look strong on paper, **yet the top-7 predicted posts capture `0 / 201` actual shares** — ranking the #1 breakout (NBA GOAT: `10,453` views, `198` shares = `60.9%` of all views and `96.6%` of all shares) 9th–11th. Percentile-rank training compresses extreme tail upside (`1st` vs `2nd` differs by just `1.92` points), while disabling retrospective winner-noun flags (`_motion_story_bonus`, `is_visual_discovery_story`) collapses TikTok forward HeavyRanker $\rho$ from `+0.460` to `+0.202`.
4. **Hardcoded quality floor & double-counted offsets actively starve exploration:** `MIN_READY_SCORE = 65.0` filters out almost every non-`space`/non-`medical` ready item (only **2** strictly-ready X items clear 65, both `space`; even the `243,752`-view #1 IG Reel predicted `64.2`), while `_predict_video_ridge` double-counts `+4.0 / -14.0 / -8.0 / -10.0` post-fit offsets (of which `-8` and `-10` fired **zero times** in 76 forward video rows).

---

## 1. Strict Chronological Forward-Chaining Backtest (No Future Leakage)

All models below were refit strictly on `posts[:t]` to predict `posts[t]` (`t >= min_train`), comparing **4 target objectives**:
1. **Mean `log1p(views)`** (Spearman $\rho$)
2. **Breakout / Tail Hit** (`P(top 20% views)` ROC-AUC & Top-20% precision + actual shares captured)
3. **High-Signal Engagement** (`log1p(bookmarks + retweets + quotes + replies)` on X; `log1p(shares + saves + comments)` on IG/TikTok; plus HeavyRanker composite)
4. **Confounder Variance Decomposition** ($R^2$ from `is_story`, `is_aigc`, time trend, `matched` flag, and retention outcomes)

### A. X (`n=71` refreshed roots, 2026-12-07 to 2026-12-29)

| Validation Regime | Model | eval n | $\rho(\text{views})$ | $\rho(\text{high\_sig})$ | $\rho(\text{heavy})$ | Breakout AUC | Top-20% Prec |
|---|---|---:|---:|---:|---:|---:|---:|
| Leaky LOOCV (current) | Heuristic (0-fit) | 71 | +0.263 | +0.299 | +0.262 | 0.590 | 14.3% (2/14) |
| Leaky LOOCV (current) | v3 Ridge | 71 | +0.419 | +0.456 | +0.443 | 0.760 | 50.0% (7/14) |
| **Strict Forward (`min_train=20`)** | **Scope+Stakes 50/50 (0-fit)** | **51** | **+0.347** | **+0.356** | **+0.371** | **0.716** | **50.0% (5/10)** |
| Strict Forward (`min_train=20`) | Heuristic (0-fit) | 51 | +0.334 | +0.351 | +0.317 | 0.574 | 20.0% (2/10) |
| Strict Forward (`min_train=20`) | EB Genre Prior only | 51 | +0.236 | +0.345 | +0.300 | 0.541 | 10.0% (1/10) |
| Strict Forward (`min_train=20`) | v3 Ridge (forward) | 51 | +0.308 | +0.356 | +0.329 | 0.702 | 40.0% (4/10) |
| **Strict Forward (`min_train=35`)** | **Scope+Stakes 50/50 (0-fit)** | **36** | **+0.329** | **+0.401** | **+0.421** | **0.768** | **42.9% (3/7)** |
| Strict Forward (`min_train=35`) | v3 Ridge (forward) | 36 | +0.311 | +0.433 | +0.396 | 0.768 | 28.6% (2/7) |
| **Strict Forward (`min_train=50`)** | **Scope+Stakes 50/50 (0-fit)** | **21** | **+0.213** | **+0.356** | **+0.327** | **0.725** | **50.0% (2/4)** |
| Strict Forward (`min_train=50`) | v3 Ridge (forward) | 21 | +0.070 | +0.337 | +0.201 | 0.688 | 25.0% (1/4) |

- **X Confounders:** Time alone $R^2 = 0.014$; `matched_in_backlog` alone $R^2 = 0.004$ (`14/71` matched, `57/71` reconstructed); Genre dummies (9 df) $R^2 = 0.177$ (adjusted $\approx 0.06$, near noise). HeavyRanker composite has $\rho = 0.961$ with plain views.
- **Caveat (Blue Team):** `compute_scope_signal` and `compute_stakes_novelty` were committed on 2027-01-02 *after* all 71 X roots and contain winner nouns (`mid ir flare`, `great dimmings`, `dyson`). Stripping those nouns preserves the generic core (`rho +0.370 vs +0.313` on local ledger), making the generic core the only part worth keeping prospectively.

### B. Instagram Reels (`n=86` polluted vs `n=57` clean Reels-only)

| Dataset & Regime | Model | eval n | $\rho(\text{views})$ | $\rho(\text{high\_sig})$ | $\rho(\text{heavy})$ | Breakout AUC | Top-20% Prec |
|---|---|---:|---:|---:|---:|---:|---:|
| Polluted `n=86` (57 Reels + 29 Stories) LOOCV | v3 Ridge+Offsets | 86 | +0.684 | +0.487 | +0.694 | 0.677 | 17.6% (3/17) |
| Polluted `n=86` Forward (`min_train=20`) | v3 Ridge RAW | 66 | +0.711 | +0.498 | +0.700 | 0.843 | 46.2% (6/13) |
| **Clean Reels-only `n=57` LOOCV** | Heuristic (0-fit) | 57 | -0.060 | -0.075 | -0.072 | 0.423 | 18.2% (2/11) |
| **Clean Reels-only `n=57` LOOCV** | v3 Ridge+Offsets | 57 | +0.010 | -0.281 | -0.156 | 0.636 | 27.3% (3/11) |
| **Clean Reels-only Forward (`min_train=18`)** | Heuristic (0-fit) | 39 | +0.016 | -0.137 | -0.068 | 0.498 | 12.5% (1/8) |
| **Clean Reels-only Forward (`min_train=18`)** | EB Genre Prior only | 39 | -0.215 | -0.039 | -0.111 | 0.260 | 12.5% (1/8) |
| **Clean Reels-only Forward (`min_train=18`)** | v3 Ridge RAW | 39 | -0.014 | -0.225 | -0.178 | 0.615 | 25.0% (2/8) |
| **Clean Reels-only Forward (`min_train=18`)** | v3 Ridge+Offsets | 39 | +0.114 | -0.158 | -0.036 | 0.675 | 25.0% (2/8) |

- **IG Confounders:** All `86` IG rows have `media_type = "video"`, so filtering by `media_type` misses the `29` Stories (`url` contains `/stories/`). Removing Stories drops Genre $R^2$ from **`0.767` to `0.223`** (`is_story` alone = `0.732`).
- **Execution > Topic on Reels:** On clean Reels (`n=57`), **post-publish retention mechanics** strongly correlate with views — `skip_rate` ($\rho = -0.615$) and `avg_watch_time_ms` ($\rho = +0.526$) — whereas pre-publish topic/visual heuristics have $\rho \approx 0$. (These are outcomes, not pre-publish features: optimize hooks/edits, not topic regression.)
- **Taxonomy bug:** The `243,752`-view #1 Reel (`Coital-Bench` / biomechanics arena) was misclassified as `medical` instead of `ai_benchmark`.

### C. TikTok (`n=52`, 2026-12-08 to 2027-01-02)

| Validation Regime | Model | eval n | $\rho(\text{views})$ | $\rho(\text{high\_sig})$ | $\rho(\text{heavy})$ | Breakout AUC | Top-20% Prec | Shares Captured |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| LOOCV | Heuristic (0-fit) | 52 | +0.397 | +0.335 | +0.399 | 0.695 | 50.0% (5/10) | — |
| LOOCV | v3 Ridge+Offsets | 52 | +0.314 | +0.390 | +0.381 | 0.729 | 60.0% (6/10) | — |
| Strict Forward (`min_train=15`) | Heuristic (0-fit) | 37 | +0.368 | +0.228 | +0.331 | 0.776 | 57.1% (4/7) | — |
| Strict Forward (`min_train=15`) | EB Genre Prior only | 37 | +0.153 | +0.068 | +0.119 | 0.565 | 28.6% (2/7) | — |
| Strict Forward (`min_train=15`) | v3 Ridge RAW | 37 | +0.381 | +0.426 | +0.435 | 0.787 | 71.4% (5/7) | **0 / 201** |
| Strict Forward (`min_train=15`) | v3 Ridge+Offsets | 37 | +0.399 | +0.442 | +0.460 | 0.795 | 57.1% (4/7) | **0 / 201** |

- **TikTok Confounders:** (1) `is_ai_generated` is silently set to `False` for `52/52` rows because Zernio `/analytics` omits `isAiGenerated` — blinding the model to the documented `-40%` `is_aigc` association (`N=49`, `p=0.0029`, `0/20` vs `6/29` breakouts). (2) At least `7/52` TikToks and `9/57` Reels were `<48h` old when scraped (immature views). (3) `ufc`/`mma` is missing from `x_genre()`, misclassifying the #5 TikTok (`276` views) as `ai_benchmark` instead of `sports`.

---

## 2. 3-Lab Adversarial Panel Summary

### Red Team (`GPT-6.3 Astra`) — Key Attacks
- **Tail-Capture Failure (Fatal):** TikTok forward AUC `0.795` hides `0/201` shares captured because percentile-rank targets treat a `151`-view post and a `10,453`-view post as identical breakouts.
- **Synthetic Adversarial Gaming:** Appending `"not hidden"` to `"Results black hole"` jumps `x_score` from `61.9` to `78.6` (crossing the 65 floor without changing evidence); `"no video"` gets the exact same bonus as `"video"`.
- **Reproducibility Drift:** None of the three deployed coefficient vectors (`X_RIDGE_MODEL`, `IG_REELS_RIDGE_MODEL`, `TIKTOK_RIDGE_MODEL`) currently reproduce from full-data refits.
- **Policy Fragmentation:** Global MMR includes blocked items, preemption uses raw `x_score`, and the ready-only view clips at `65.0`.
- **Prescription:** Delete Ridge/offsets/floor/winner-nouns; track 3 separate outcomes (Scientific Impact, Fixed-Horizon Tail & High-Signal Audience Growth, Exploration); allocate a **20% randomized exploration budget** with logged selection probabilities `p_i`.

### Blue Team (`Claude Opus 5.6`) — Key Defenses & Simplifications
- **What Actually Generalizes:** Weak generic `Scope + Stakes` signal on X (`rho +0.37` even after removing winner nouns); zero validated topic signal on clean Reels (`rho ≈ 0`); unestablished signal on TikTok once winner nouns are removed (`rho +0.207`, 95% CI `[-0.12, +0.51]`).
- **What NOT to Over-Engineer:** Do **not** replace Ridge with UCB/Thompson sampling or a new ML model at `n=52..71` (where 1–2 outlier posts = `61%–86%` of total views, so bandits will chase noise). Do **not** tune composite HeavyRanker weights (`rho = 0.961` with plain views).
- **Prescription:** One fixed 0-fit X score (`0.5 * generic_scope + 0.5 * generic_stakes`, 3/4 exploit + **1/4 deterministic least-represented genre exploration slot** ranked by `prestige`), one shared least-recently-posted-genre rotation queue for Reels + TikTok (`visual_cinema` tie-break only), and freeze for `>= 85` new 7-day-matured posts.

---

## 3. Tiebreaker Verdict (`Gemini 4 Neon`): Top 3 Concrete Changes

Red and Blue agree on **90%+ of the diagnosis and deletions**. Their only subtle divergence is **deterministic 1-in-4 genre rotation (Blue)** vs **randomized 20% exploration with logged propensities (Red)** — which combine cleanly into one simple mechanism.

### Change #1 — Quarantine Invalid Models, Fix Data Hygiene, & Delete Magic Offsets (P0)
- **Filter IG ingestion strictly to `/reel/` URLs** (excluding `/stories/`) in `tools/backtest_backlog_ranker.py`; store missing Zernio `is_ai_generated` as `None` (never `False`); exclude posts `< 7 days` old from backtest metrics.
- **Fix `x_genre()`:** add `ufc|mma` to `sports`, classify `Coital-Bench`/biomechanics arena as `ai_benchmark` (not `medical`).
- **Delete:** `X_RIDGE_MODEL`, `IG_REELS_RIDGE_MODEL`, `TIKTOK_RIDGE_MODEL`, the 4 double-counted post-fit video offsets (`+4.0`, `-14.0`, `-8.0`, `-10.0`), `MIN_READY_SCORE = 65.0`, duplicate `topic_diversity_penalty` (keep one diversity rule), unvalidated `trend_heat_boost`, and retrospective winner-noun regexes (`kilauea`, `rogue wave`, `dyson`, `mid ir flare`, `great dimmings`, plus negation-blind `"hidden"`/`"video"` matches).

### Change #2 — Replace with a Parsimonious, Mission-Aligned Dual-Track Queue (P1)
- **Quality gate (no numeric floor):** Keep existing readiness, dual-lab referee, and author-right-of-reply gates.
- **X Queue (3/4 Exploit + 1/4 Explore):**
  - **Slots 1–3 of 4 (Exploit):** Highest `0.5 * generic_scope + 0.5 * generic_stakes` (generic corpus scale, novelty flag, fatal reversal, author confirmation — zero winner nouns, zero genre priors), subject to `genre != last_root_genre`, tie-break by `prestige`.
  - **Slot 4 of 4 (Explore — fuses Blue's guarantee + Red's propensity log):** Select from the least-represented eligible genre(s) over the last 20 roots (giving `earth`, `sports`, `formal`, and `other` guaranteed airtime), choosing uniformly at random among the top-prestige eligible candidates in that bucket and logging `(slot_type, selection_prob, pre_publish_score, candidate_set_size)` before posting.
- **IG Reels & TikTok (One Shared Rotation Queue):**
  - Rotate by **least recently posted genre** across eligible video-ready items, using `visual_cinema` strictly as an editorial tie-breaker (not a forecast). Shift video optimization effort from topic regression to **first-2s hook / `skip_rate` editing**.

### Change #3 — Freeze, Log Pre-Publish Forecasts, & Lock In 6 Invariant Tests (P2)
- **Prospective evaluation protocol:** Freeze the simplified ranker, log pre-publish scores + `selection_prob` before launch, and evaluate at a **fixed 7-day maturity horizon** on **3 uncollapsed metrics**: (1) **Tail Capture** (actual shares & views captured by top-k, plus Top-20% AUC), (2) **7-Day High-Signal Engagement** (`bookmarks + shares + replies`), and (3) **Scientific Impact / Prestige coverage**. Do not refit any ML/bandit model until `>= 85` new prospective posts accumulate.
- **Add 6 deterministic pytest invariants in `tests/test_backlog_ranker.py`:**
  1. *Story isolation:* appending `/stories/` rows cannot change any Reel metric or rank.
  2. *Strict temporal isolation:* mutating future rows `t >= T` cannot alter predictions for `t < T`.
  3. *Missing AIGC hygiene:* missing `isAiGenerated` parses as `None`, never `False`.
  4. *Negation & adjective invariance:* `"not hidden"` / `"no video"` cannot boost scores.
  5. *Queue consistency:* adding a blocked `100`-score item cannot reorder eligible ready challengers.
  6. *Exploration support:* every ready non-blocked genre has positive selection probability (zero `65`-floor starvation).
