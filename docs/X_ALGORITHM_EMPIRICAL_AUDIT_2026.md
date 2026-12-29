# X Algorithm Empirical & Code Audit (2026)

*Permanent reference backed by live `xai-org/x-algorithm` (`2026-12-23` param sync), `twitter/the-algorithm`, and **Wave 3 Settlement Audit** (`159` active accounts, `140` normalized KOLs across all 6 research niches + personal graph, `14,838` raw tweets, `6,484` mature KOL roots with 2,000x within-author permutation tests, BH-FDR/Bonferroni corrections, 200x split-half replication, LOAO/LONO stability, and 3 placebo controls; plus Wave 1/2 `122` `@rpinho_sci` roots).*

## 1. Confirmed in Open-Source Code (`xai-org/x-algorithm` & `twitter/the-algorithm`)

- **No Daily Post Cap (`AuthorDiversity` is per-request batch only):**
  - `xai-value-model/scoring.rs:394-415` & `vm-ranker/params.rs:286-303`:
    `mult(k) = (1 - 0.25) * 0.5^k + 0.25` (`k=0 -> 1.0`, `k=1 -> 0.625`, `k=2 -> 0.4375`, floor `0.25`) over `author_pool_counts` **within a single For You feed batch**.
  - `ImpressedAuthorDecayRescoringProvider` in `twitter/the-algorithm` (`ScoredTweetsParam.scala:744-748`) defaults to `false`.
- **Production Engagement Weights (`vm-ranker/params.rs:4-269`, multiply predicted `P(action)`):**
  - **Top positive:** `post_video = +25.0`, `share_via_copy_link = +20.0`, `reply (mutual follow) = +20.0` (`5.0 + 15.0` boost), `quote = +7.0`, `reply = +5.0`, `share_via_dm = +5.0`, `follow_author = +4.0`, `share = +2.118`, `retweet = +1.0`, `favorite = +0.708`, `cont_click_dwell_time = +0.385/s`, `click = +0.274`, `open_link = +0.20`, `photo_expand = +0.05`, `dwell = +0.05`.
  - **Top negative:** `report = -234.0`, `not_interested = -61.8`, `mute_author = -58.8`, `block_author = -31.2`, `not_dwelled = -0.02`.
  - **OON & Replies:** `oon_weight_factor = 0.75` (`topic_oon_weight_factor = 0.5`); `ReplyScaleFactorParam = 0.75`.
- **Filters & Cutoffs:**
  - `AgeFilter` (`home-mixer/params/config.rs:42`): **`MAX_POST_AGE = 48h`**. No explicit half-life decay formula in `xai-value-model/scoring.rs`.
  - `NonNsfwConsumerSoftNsfwFilter` (`home-mixer/filters/non_nsfw_consumer_soft_nsfw_filter.rs:9-36`): hard-drops OON `soft_nsfw == true` posts for non-NSFW viewers.
  - `OutOfNetworkCompetitorURLFilter` (`twitter/the-algorithm`): only explicit URL filter; **no general external-link penalty exists in code** (`open_link = +0.20`).
  - `GrokSlopScoreRescorer` (`twitter/the-algorithm`): optional multiplicative decay for AI-slop-flagged posts.

## 2. Wave 3 Settled Empirical Signal vs Noise (`140` KOLs, `14,838` Tweets, `6,484` Mature Roots)

### Tier-1 Confirmed Signals (`perm_p <= 0.0015`, `BH_q <= 0.0036`, `Bonf_p < 0.03`, `100%` Split-Half, `0` LOAO/LONO Flips)
- **Self-Reply Thread (`>=1` vs `0`):** **`+0.345z` (`1.253x`)**, `perm_p = 0.0005`, `100.0%` split-half *(partially endogenous to viral follow-ups + higher dwell)*.
- **Link in Reply 1 vs Link in Post 1:** **`+0.270z` (`1.176x`)**, `perm_p = 0.0005`, `100.0%` split-half (`Link in Post 1 vs No Link`: `-0.045z`, `perm_p = 0.021`, `86.5%` split-half).
- **Native Video (vs non-video):** **`+0.267z` (`1.137x`)**, `perm_p = 0.0005`, `100.0%` split-half (`1.92x` on `@rpinho_sci`).
- **Long-form (`>280` vs `<=280` chars):** **`+0.169z` (`1.083x`)**, `perm_p = 0.0005`, `100.0%` split-half (`1.49x` on `@rpinho_sci`).
- **Any Media vs Text-Only:** **`+0.111z` (`1.031x`)**, `perm_p = 0.0005`, `100.0%` split-half (`Single Image vs Text-Only`: `+0.057z`, `perm_p = 0.023`, `88.5%` split-half; `1.61x` vs `0.25x` text-only on `@rpinho_sci`).
- **Inter-Post Spacing (`<3h` batch-collision dip):** **`<3h` vs `>=3h` = `-0.105z` (`0.972x`)**, `perm_p = 0.0005`, `100.0%` split-half; **`<1h` vs `>=6h` = `-0.122z` (`0.961x`)**, `perm_p = 0.0005`, `100.0%` split-half; 5-bin `F = 4.35`, `perm_p = 0.0015`, `BH_q = 0.0036` (`<1h: -0.083z`, `1-3h: -0.059z`, `3-6h: -0.005z`, `6-12h: +0.040z`, `>12h: +0.039z`). Saturates completely by `6h`.
- **Reply-Guy Paired Media Lift (`42` paired KOL authors, `219` media vs `4,533` text replies):** **`1.592x` median paired lift** (`mean = 6.343x`, `29/42 = 69.0%` of authors `> 1.0x`).

### Settled Noise / Nulls (Do NOT Optimize For These)
- **Daily Post Cap (`4th+` vs `1st-3rd` when `gap >= 3h`):** **`+0.015z` (`1.022x`), `perm_p = 0.8381`, `16.5%` split-half** (ZERO daily cap! The uncontrolled `-0.079z` dip on `4th+` posts is 100% explained by `<3h` spacing collisions in `AuthorDiversityScorer`).
- **Posting Hour Block (6 ET bins):** **`F = 1.07`, `perm_p = 0.2974`, `BH_q = 0.3766`, `6.0%` split-half `#1` winner match** (vs `16.7%` chance; `mean_rho = 0.04`). Publish whenever ready and `>=3h` after your prior root post.
- **Multi-Image Carousels (vs Text-Only):** `+0.028z`, `perm_p = 0.7036` (NULL; stick to 1 clean image or native video).
- **Hashtags:** `-0.058z`, `perm_p = 0.0705` (borderline negative; `5.9%` in `>10x` viral posts vs `10.8%` in ordinary posts).
- **All 3 Placebos passed cleanly as null:** `odd_tweet_id` (`p = 0.578`), `non_zero_even_second` (`p = 0.157`), `random_6bin_hash` (`F = 0.42`, `p = 0.834`, `16.0%` top-1 vs `16.7%` chance).

### Viral Outlier Anatomy (`>10x` Author Median, `n = 187` vs Ordinary `0.5-2x`, `n = 4,562`)
- Native video `19.3%` vs `10.0%` (`1.93x`), single image `31.6%` vs `28.3%`, text-only `44.4%` vs `56.4%`, long-form `>280` `37.4%` vs `26.9%`, self-reply thread `34.8%` vs `14.1%` (`2.47x`), link in Reply 1 `14.4%` vs `5.5%` (`2.62x`), hashtags `5.9%` vs `10.8%`, `BM/Like` `0.193` vs `0.119` (`1.62x`), `Quote/Like` `0.025` vs `0.009` (`2.78x`).

## 5. Reply-Guy Throttling — Settled Two-Regime Audit (`6,070` KOL Roots + `VFFilter`)

- **Open-Source Code (`xai-org/x-algorithm` `303c941` + `twitter/the-algorithm` `c54bec0`):**
  - Zero reply-volume or reply-to-root-ratio penalty on root posts anywhere in `home-mixer/`, `vm-ranker/`, or `phoenix/` (`ReplyScaleFactorParam = 0.75` scales reply candidates only, never root posts).
  - Hard anti-spam visibility gate (`home-mixer/filters/vf_filter.rs:1-56`; `visibilitylib/.../UserLabelRules.scala:166-210`): accounts flagged `EngagementSpammer` / `DoNotAmplify` hit `EngagementSpammerNonFollowerWithUqfRule -> Drop(Unspecified)` for all non-followers with Quality Filter enabled (default ON), clamping reach strictly to followers.
- **Empirical Two Regimes (`140` KOLs, `6,070` window-observable roots, 2,000x within-author permutations + author-clustered FE OLS):**
  - **Normal human reply-guying (`<= 15` replies/24h, `>= 10` min gaps):** **NULL throttle** on root posts after controlling for same-day root volume (`log1p(rep_pre24)`: `beta = -0.071`, `95% CI [-0.159, +0.017]`, `p = 0.121`; `log1p(rep_pre3)`: `p = 0.472`; next-day lag: `p = 0.151`; 0-like vs 5+-like replies: `p = 0.78-0.96`). Across creators, heavy human reply-guys (`>=40%` replies) earn **3.4x higher median views/follower** (`p = 0.0005`).
  - **Bot-velocity blitzes (`50-80` replies/day, `21`/hr, `<60s` median gaps):** Only `0.08%` of KOL roots ever had `>=50` trailing-24h replies; rapid-fire blitzes trip `VFFilter` non-follower drop (`8x-12x` reach cliff) for `24-72h`.
- **Architectural Enforcement:** `~/.local/bin/xurl-sci` enforces `>= 10 min` spacing and `<= 15` external replies per rolling 24h (self-replies to own threads/cross-links are exempt).
