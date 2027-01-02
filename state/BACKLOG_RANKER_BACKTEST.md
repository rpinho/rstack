# X publication ranking, 1 January 2027

**The new score ranks the 71 refreshed roots better, but the gain is fragile.** Leave-one-out Spearman for views rose from **0.190 to 0.252**. Only 14 had saved backlog inputs. On those, the correlation rose from **-0.055 to 0.141**. Both scores ranked the 13 later posts poorly. Treat the scores as editorial priorities, with no guarantee of reach.

| Backlog item | Old X | New X | Old rank | New rank |
|---|---:|---:|---:|---:|
| Bermuda Triangle, four data sources | 85.8 | 51.5 | 20 | 48 |
| Satellite lightning and hurricanes | 84.3 | 51.1 | 41 | 51 |
| Sinkholes across four realms | 82.9 | 50.7 | 45 | 53 |
| Four-disease literature audit | 94.7 | 61.2 | 1 | 1 |
| AI advice benchmark | 90.6 | 60.1 | 12 | 12 |
| NBA GOAT | 88.7 | 59.7 | 13 | 13 |
| Tennis GOAT | 71.9 | 55.5 | 51 | 43 |

Ranks cover all 76 unpublished entries, including blocked work. These are prospective scores. None of the first three has a measured result in the sample.

## Why the old scores were high

The old formula assigned 30% each to X audience size and debate, 25% to quote potential and 15% to the visual hook. In that order, the saved inputs were 90/84/84/84 for Bermuda, 86/85/84/80 for lightning and 84/80/82/88 for sinkholes. The ranker retained filled fields on every run. Lightning had the AI default vector even though rebuilding from its current metadata gives 74.1. The original assignment history is unknown. Generic “audit” also takes precedence over Earth in the old keyword rules. The new genre check reads the subject, including the domain, before generic audit terms.

The previous 70 to 85 band suggested 10,000 to 100,000 views. **Zero of five** Earth roots reached 10,000. Their refreshed counts were 265, 728, 800, 1,677 and 8,669. The high one was a shipwreck discovery. The three sports posts had 2,114, 5,246 and 20,691 views. One AI benchmark reached 1,278,759 and dominates that mean. These small groups support caution about Earth scores, with little evidence about any specific hurricane or sinkhole story. The sports sample covers GOAT comparisons. It cannot establish a separate effect for biomechanics.

## X results by genre

Refreshed impressions for 7 to 29 December 2026, UTC. Averages use all included roots. Even medians average the middle pair.

| Genre | n | Median views | Mean views | Median likes | Mean likes | Fitted tier |
|---|---:|---:|---:|---:|---:|---:|
| Sports GOAT | 3 | 5,246 | 9,350.3 | 11 | 35.7 | 50 |
| Medical audits | 10 | 5,013.5 | 23,190.2 | 64.5 | 449.0 | 50 |
| AI benchmarks | 4 | 3,850 | 321,740.5 | 45.5 | 2,251.2 | 50 |
| Other science and policy audits | 7 | 3,080 | 11,901.9 | 41 | 87.4 | 50 |
| AI audits | 4 | 2,158.5 | 2,187.5 | 11.5 | 11.5 | 40 |
| Space | 26 | 2,034 | 17,421.7 | 42 | 213.0 | 50 |
| Holiday | 3 | 1,329 | 1,407.7 | 7 | 6.7 | 40 |
| Formal methods | 4 | 1,171 | 1,866.0 | 11 | 11.8 | 40 |
| Earth, ocean and weather | 5 | 800 | 2,427.8 | 10 | 44.4 | 40 |
| Other | 5 | 319 | 335.2 | 1 | 2.0 | 30 |

## Held-out checks

Each LOO prediction excludes that root from both the genre and account estimates. Spearman uses pooled predictions with average ranks for ties. A constant has undefined correlation. The original score needs no fitting.

| Sample | n | Views old | Views tier only | Views new | Likes old | Likes new |
|---|---:|---:|---:|---:|---:|---:|
| Refreshed LOO | 71 | 0.190 | 0.370 | 0.252 | 0.155 | 0.255 |
| Saved URL matches within that LOO | 14 | -0.055 | 0.473 | 0.141 | -0.042 | 0.142 |
| Reconstructed within that LOO | 57 | 0.232 | 0.336 | 0.277 | 0.181 | 0.284 |
| Refit excluding largest root | 70 | 0.173 | 0.445 | 0.331 | 0.137 | 0.355 |
| Earlier ledger counts, same roots | 71 | 0.160 | -0.023 | 0.000 | 0.120 | 0.060 |
| Later roots, fixed earlier fit | 13 | -0.309 | 0.228 | -0.116 | -0.410 | -0.232 |
| All roots pooled, refit LOO | 84 | 0.083 | 0.005 | -0.022 | 0.023 | 0.113 |
| Saved URL matches within pooled LOO | 18 | -0.052 | 0.160 | 0.025 | -0.047 | 0.092 |
| Fit and test only saved URL matches | 18 | -0.052 | -0.148 | -0.244 | -0.047 | -0.116 |

**Model choice.** The initial continuous log-views blend lost on the native ledger (0.007) and refreshed counts (0.108). The second approach uses the midpoint of each existing view band. Under 500 gets 7.5, then 500 gets 30, 2,000 gets 55, 10,000 gets 77.5 and 100,000 gets 95. Add five observations at the training account mean to each genre, divide by the augmented count and round to the nearest ten. Unseen genres use the pooled tier. The X score combines 75% tier and 25% original heuristic, rounded to one decimal. The tier alone ranked better on refreshed data but ties many entries. The blend keeps within-genre ordering. Intake thresholds still use the original scale.

**Limits.** The second approach was developed after seeing the first results. LOO excludes labels from fitting, but model choice was exploratory. A single post can move a small group across a rounding boundary. Views are cumulative snapshots at unequal ages. The later cohort included four more AI benchmarks with median 623 and mean 824, and one Earth root at 591. The later check tests transfer across post dates without a common observation window. It is not a prospective trial. No causal or statistically established improvement is claimed.

## Coverage and replay

The December 27 TAM report used 42 selected rows, separate model scores and an upper-middle median. Its 0.586 and the subsequent 0.745 claim do not measure this ranker on this sample.

The December 7 cutoff follows that report. Of 72 native original conversation roots, one repeated caption was dropped by retaining the earliest first 140 characters after URL removal. Replies, quotes, reposts and crosslinks were excluded. Public FxTwitter snapshots supplied higher counts for all 71 roots. For 14 additional roots, VxTwitter confirmed identity and conversation but omitted views. FxTwitter returned 13 counts and one unavailable post, excluded. Requests used 15-second timeouts. The script checks account, post and reply metadata. Raw responses stay local.

Of 23 published backlog entries, 18 had a matching original URL. Three lacked URLs, one linked a reply and one was unmatched. All 18 saved scores reproduced exactly from their components. Without a matching URL the legacy scorer receives the root text as title. Neither reconstructed nor stored inputs are guaranteed to be frozen pre-publication predictions.

Run `python3 tools/backtest_backlog_ranker.py --cache .runtime/backlog-backtest/raw_sources` with the local ledger and backlog. Omit the cache for the original ledger only. The printed fitted tiers can be compared with `X_PRIORS`. No network or live fitting occurs during normal ranking.

## Available vertical video snapshots

The backlog contains selected examples, including two caption variants of one AI post. The 35-row exports cited in legacy comments were unavailable in state and data. These descriptive numbers cannot validate the vertical ranking formulas, which remain unchanged.

| Genre | IG n | IG median views | IG mean views | TikTok n | TikTok median views | TikTok mean views |
|---|---:|---:|---:|---:|---:|---:|
| AI benchmarks, including both variants | 3 | 850 | 77,549 | 3 | 92 | 77 |
| Earth, rogue wave | 1 | 2,096 | 2,096 | 1 | 448 | 448 |
| Holiday | 1 | 3,205 | 3,205 | 0 | n/a | n/a |
| Medical audits | 1 | 593 | 593 | 1 | 61 | 61 |
| Sports, one reported comparison | 1 | 690 | 690 | 1 | 91 | 91 |

AI inputs were 231,677, 120 and 850 on IG and 92, 36 and 103 on TikTok. The sports comparison supplied one count per platform, with no attribution to either individual post.
