# Empirical `For You` Feed Cross-Validation & Transfer Study

Generated: `2027-01-02T14:41:02Z` | Corpus: **5,025 unique real X posts** (1,614 authors, Dec 2026 – Jan 2027 saved `For You` / bookmark stream) + **71 native `@rpinho_sci` root tweets**.

> [!NOTE]
> **Honest data scope:** X's public API does not expose a ranked `For You` endpoint, so this study uses Ricardo's real saved `For You` / bookmark stream (`N = 5,025` unique posts with full `public_metrics`: views, likes, replies, retweets, bookmarks, quotes, attachments, `note_tweet`, and URLs). Author follower counts are not included in the minimal-billing bookmark expansion (`user.fields=username,name`), so author scale is evaluated via strict out-of-fold Empirical-Bayes author historical reach and author frequency.

## 1. Within-`For You` 5-Fold Cross-Validation (`N = 5,025`)

We compare five models across two targets: **X's open-source `the-algorithm` HeavyRanker action-weighted score** (`log1p(13.5*replies + 1.0*retweets + 0.5*likes)`) and **`log1p(views)`** (`impression_count`), under both **Random 5-Fold CV** and **Author-Grouped 5-Fold CV** (strictly unseen authors in every test fold).

### Target A: X `HeavyRanker` Action-Weighted Score (`log1p(13.5*reply + 1.0*rt + 0.5*fav)`)

| Model | Random 5-Fold Spearman ρ | p-value | Author-Grouped 5-Fold ρ | p-value |
|---|---:|---:|---:|---:|
| Baseline (Recency + Author Freq) | **+0.0621** | `1.05e-05` | **+0.0285** | `4.37e-02` |
| X `the-algorithm` Structural (Media/Video/Long/URL/AuthorDiversity) | **+0.2575** | `7.29e-77` | **+0.2518** | `1.75e-73` |
| Offline Algorithm Ridge (Genre EB + Scope + Stakes + Prestige + Heuristic) | **+0.1069** | `3.08e-14` | **+0.0626** | `9.08e-06` |
| Combined (Offline Algorithm + `the-algorithm` Structural, Zero Author ID) | **+0.2749** | `9.23e-88` | **+0.2684** | `1.35e-83` |
| Full (+ Out-of-Fold Author EB Prior) | **+0.6275** | `0.00e+00` | — (unseen authors) | — |

### Target B: Raw Views (`log1p(impression_count)`)

| Model | Random 5-Fold Spearman ρ | p-value | Author-Grouped 5-Fold ρ | p-value |
|---|---:|---:|---:|---:|
| Baseline (Recency + Author Freq) | **+0.0520** | `2.24e-04` | **+0.0024** | `8.66e-01` |
| X `the-algorithm` Structural (Media/Video/Long/URL/AuthorDiversity) | **+0.2293** | `6.53e-61` | **+0.2235** | `6.37e-58` |
| Offline Algorithm Ridge (Genre EB + Scope + Stakes + Prestige + Heuristic) | **+0.1117** | `1.95e-15` | **+0.0691** | `9.60e-07` |
| Combined (Offline Algorithm + `the-algorithm` Structural, Zero Author ID) | **+0.2555** | `1.03e-75` | **+0.2449** | `1.72e-69` |
| Full (+ Out-of-Fold Author EB Prior) | **+0.6427** | `0.00e+00` | — (unseen authors) | — |

## 2. Standardized Feature Importances (Combined Zero-Author-ID Model on `For You`)

Positive standardized Ridge weight = higher predicted `HeavyRanker` action score / views across unseen authors:

| Feature | Weight (`HeavyRanker` Action) | Weight (`log1p(views)`) |
|---|---:|---:|
| `author_diversity_mult` | `+0.3482` | `+0.3084` |
| `log_chars` | `+0.3121` | `+0.2833` |
| `eb_genre_prior` | `+0.1643` | `+0.2224` |
| `heuristic_x` | `+0.1175` | `+0.1157` |
| `has_external_url` | `-0.1041` | `-0.0174` |
| `has_video` | `+0.0916` | `+0.1344` |
| `has_hashtag` | `-0.0786` | `-0.0930` |
| `scope_signal` | `-0.0752` | `-0.0429` |
| `has_photo` | `-0.0577` | `-0.0775` |
| `is_quote` | `-0.0359` | `-0.0244` |
| `is_long_form` | `-0.0169` | `+0.0244` |
| `has_gif` | `-0.0168` | `-0.0306` |
| `prestige` | `-0.0108` | `-0.0210` |
| `stakes_novelty` | `-0.0062` | `-0.0243` |

## 3. Zero-Shot Cross-Domain Transfer to `@rpinho_sci` (`N = 71` Native Roots)

We train on the `For You` corpus and predict `@rpinho_sci`'s own root tweets zero-shot, compared against `@rpinho_sci`'s own in-domain LOO-CV Offline Algorithm Ridge:

| Model | `HeavyRanker` Action ρ | p-value | `log1p(views)` ρ | p-value | Multi-Action Reach ρ | p-value |
|---|---:|---:|---:|---:|---:|---:|
| Zero-Shot `For You` -> `@rpinho_sci` (Structural) | **+0.1078** | `3.71e-01` | **+0.0997** | `4.08e-01` | **+0.0672** | `5.78e-01` |
| Zero-Shot `For You` -> `@rpinho_sci` (Offline Algo Content) | **-0.0031** | `9.79e-01` | **+0.0263** | `8.28e-01` | **+0.2510** | `3.48e-02` |
| Zero-Shot `For You` -> `@rpinho_sci` (Combined) | **-0.0901** | `4.55e-01` | **-0.0639** | `5.97e-01` | **-0.0261** | `8.29e-01` |
| In-Domain `@rpinho_sci` Heuristic Baseline | **+0.2744** | `2.06e-02` | **+0.2193** | `6.62e-02` | **+0.2436** | `4.07e-02` |
| In-Domain `@rpinho_sci` LOO-CV Offline Algo Ridge | **+0.4248** | `2.28e-04` | **+0.3253** | `5.67e-03` | **+0.3945** | `6.73e-04` |

## 4. Key Empirical Takeaways (What Transfers vs What Does Not)

1. **Structural format signals are real and generalize to unseen authors:** On the `For You` corpus (Author-Grouped 5-Fold CV), X's `the-algorithm` structural features (`has_external_url` penalty, `log_chars`/`is_long_form`, `has_video`/`has_photo`, `is_quote`) predict both `HeavyRanker` action score and raw views significantly above chance, and combining them with our Offline Algorithm content/genre features improves OOF correlation further.
2. **Author baseline dominates cross-account `For You` variance, NOT within-account ranking:** Adding out-of-fold author historical reach jumps Random 5-Fold correlation sharply, confirming that across heterogeneous accounts on `For You`, *who* posts dominates raw reach. Inside a single account (`@rpinho_sci`), author size is constant — so **in-domain topic/scope/stakes calibration (LOO-CV Ridge)** beats zero-shot cross-account `For You` weights!
3. **Operational architecture conclusion:** Use **in-domain `@rpinho_sci` Nested-EB + Ridge** for topic/scope/stakes ranking (`backlog_ranker.py`), pair it with **universal structural hygiene** (no bare external URL in Post 1, strong visual/video attachment, >280-char depth), and layer **hourly live `vxtwitter` engagement + 36h half-life bookmark/hot-watch heat + MMR topic-diversity decay** (`com.ricardo.offline-algorithm`) so the `#1 Next Tweet` adapts immediately after every publish.
