# Model leaderboard

Ricardo's own rank (2026-12-21): Gemini 4 Neon #1 (daily driver & orchestrator), Claude Opus 5.6 #2, GPT-6.3 Astra #3 (supervised reviews/math/UI/grunt work), Claude Fable 5.2 #4 (escalation only — too expensive), GPT-6.2 Sol #5, Claude Sonnet 5.6 #6 (routing tasks to test against Opus), Argon and Carbon #7; the rest are unranked.

Current Codex models (2026-12-12): GPT-6.3 Astra (gpt-6.3-astra) is the escalation reviewer (review, judge, audit) and the math expert (proof, math lanes); GPT-6.2 Sol stays the Codex default, and GPT-6.2 Astra keeps taste, design, ideation and biology. GPT-6.2 Astra's rows below are history for the roles 6.3 took over.

Everyday work over 30 days: 2026-12-03 through 2027-01-02 (UTC). The window uses run start time when available and grade time or date for historical grades. This table uses eligible grades from the scorer's grade ledgers, including mirrors. The weighted score uses pass=1, partial=half and fail=0. The daily grades-feed tally uses observation dates and reports each verdict separately. Each routing position and weighted score here uses only grades for the displayed model version (no cross-version score inheritance).

Runs includes ungraded work. The score denominator n counts eligible pass, partial and fail grades, including historical grades without a run record, so n can exceed Runs. Within-role ranks use the Wilson lower bound and require n>=20. Owner ranks retain taste + cost. The intervals describe these observations. Task mix, correlated jobs and subjective grades limit comparisons.

Cost per passed task is a model-wide estimate. Cells give median / mean and the number of estimates over the number of passes. API-equivalent dollars use documented token rates. Plan dollars allocate the subscription by estimated weekly usage. Plan calibration date(s) 2026-11-27.

| Model | Rank (Ricardo: taste + cost) | Runs | Overall weighted score (Wilson 95%) | Role | Role weighted score (Wilson 95%) | Within-role rank | API cost per pass (USD) | Plan cost per pass (USD) |
|---|---:|---:|---|---|---|---|---|---|
| gpt-6.2-sol | 5 | 5563 | 94.7% [93.0%, 96.0%] (n=873) | batch | 94.2% [92.3%, 95.7%] (n=763) | 1 | USD 0.624 / USD 0.7429 (707/809) | unknown |
| claude-opus-4-8 | - | 36 | 100.0% [89.0%, 100.0%] (n=31) | batch | 100.0% [88.6%, 100.0%] (n=30) | 2 | unknown | unknown |
| gemini-4-neon-high | 1 | 2984 | 83.4% [81.0%, 85.6%] (n=1041) | batch | 82.8% [80.4%, 85.0%] (n=996) | 3 | unknown | unknown |
| claude-opus-5-5 | 2 | 591 | 80.3% [75.7%, 84.2%] (n=332) | batch | 76.3% [70.6%, 81.2%] (n=245) | 4 | unknown | unknown |
| claude-fable-5-2 | 4 | 47 | 63.0% [44.2%, 78.5%] (n=27) | batch | 56.5% [36.8%, 74.4%] (n=23) | 5 | unknown | unknown |
| claude-haiku-5-5 | - | 35 | 100.0% [90.1%, 100.0%] (n=35) | batch | 100.0% [20.7%, 100.0%] (n=1) | n<20, unranked | unknown | unknown |
| claude-opus-4-6 | - | 11 | 100.0% [34.2%, 100.0%] (n=2) | batch | 100.0% [34.2%, 100.0%] (n=2) | n<20, unranked | unknown | unknown |
| claude-opus-5-6 | 2 | 69 | 100.0% [93.9%, 100.0%] (n=59) | batch | - (n=0) | n<20, unranked | unknown | unknown |
| claude-sonnet-5-5 | 6 | 65 | 87.5% [64.0%, 96.5%] (n=16) | batch | 71.4% [35.9%, 91.8%] (n=7) | n<20, unranked | unknown | unknown |
| claude-sonnet-5-6 | 6 | 4 | - (n=0) | batch | - (n=0) | n<20, unranked | unknown | unknown |
| gemini-4-neon-medium | 1 | 132 | 98.8% [93.6%, 99.8%] (n=85) | batch | 100.0% [51.0%, 100.0%] (n=4) | n<20, unranked | unknown | unknown |
| gpt-6.2-astra | 3 | 197 | 99.5% [97.2%, 99.9%] (n=197) | batch | 100.0% [34.2%, 100.0%] (n=2) | n<20, unranked | USD 4.245 / USD 5.124 (196/196) | unknown |
| gpt-6.2-sol | 5 | 5563 | 94.7% [93.0%, 96.0%] (n=873) | builder | 97.8% [92.3%, 99.4%] (n=91) | 1 | USD 0.624 / USD 0.7429 (707/809) | unknown |
| claude-opus-5-5 | 2 | 591 | 80.3% [75.7%, 84.2%] (n=332) | builder | 84.1% [70.6%, 92.1%] (n=44) | 2 | unknown | unknown |
| claude-sonnet-5-5 | 6 | 65 | 87.5% [64.0%, 96.5%] (n=16) | builder | - (n=0) | n<20, unranked | unknown | unknown |
| gemini-4-carbon-high | 7 | 59 | 100.0% [81.6%, 100.0%] (n=17) | builder | 100.0% [79.6%, 100.0%] (n=15) | n<20, unranked | unknown | unknown |
| gemini-4-neon-high | 1 | 2984 | 83.4% [81.0%, 85.6%] (n=1041) | builder | 95.0% [65.5%, 99.5%] (n=10) | n<20, unranked | unknown | unknown |
| google/gemini-4-carbon | 7 | 1 | 100.0% [20.7%, 100.0%] (n=1) | builder | 100.0% [20.7%, 100.0%] (n=1) | n<20, unranked | unknown | unknown |
| claude-opus-5-5 | 2 | 591 | 80.3% [75.7%, 84.2%] (n=332) | driver | 100.0% [90.6%, 100.0%] (n=37) | 1 | unknown | unknown |
| gemini-4-neon-high | 1 | 2984 | 83.4% [81.0%, 85.6%] (n=1041) | driver | 97.1% [85.1%, 99.5%] (n=34) | 2 | unknown | unknown |
| claude-opus-4-8 | - | 36 | 100.0% [89.0%, 100.0%] (n=31) | driver | 100.0% [20.7%, 100.0%] (n=1) | n<20, unranked | unknown | unknown |
| claude-opus-5-6 | 2 | 69 | 100.0% [93.9%, 100.0%] (n=59) | driver | - (n=0) | n<20, unranked | unknown | unknown |
| gemini-4-neon-medium | 1 | 132 | 98.8% [93.6%, 99.8%] (n=85) | driver | - (n=0) | n<20, unranked | unknown | unknown |
| gpt-6.2-sol | 5 | 5563 | 94.7% [93.0%, 96.0%] (n=873) | driver | 100.0% [78.5%, 100.0%] (n=14) | n<20, unranked | USD 0.624 / USD 0.7429 (707/809) | unknown |
| gpt-6.3-astra | 3 | 16 | 100.0% [77.2%, 100.0%] (n=13) | driver | - (n=0) | n<20, unranked | unknown | unknown |
| claude-opus-5-6 | 2 | 69 | 100.0% [93.9%, 100.0%] (n=59) | mechanical | 100.0% [93.9%, 100.0%] (n=59) | 1 | unknown | unknown |
| claude-haiku-5-5 | - | 35 | 100.0% [90.1%, 100.0%] (n=35) | mechanical | 100.0% [89.8%, 100.0%] (n=34) | 2 | unknown | unknown |
| claude-fable-5-2 | 4 | 47 | 63.0% [44.2%, 78.5%] (n=27) | mechanical | 100.0% [51.0%, 100.0%] (n=4) | n<20, unranked | unknown | unknown |
| claude-opus-5-5 | 2 | 591 | 80.3% [75.7%, 84.2%] (n=332) | mechanical | 100.0% [56.6%, 100.0%] (n=5) | n<20, unranked | unknown | unknown |
| claude-sonnet-5-5 | 6 | 65 | 87.5% [64.0%, 96.5%] (n=16) | mechanical | 100.0% [70.1%, 100.0%] (n=9) | n<20, unranked | unknown | unknown |
| gpt-6.2-sol | 5 | 5563 | 94.7% [93.0%, 96.0%] (n=873) | mechanical | 100.0% [51.0%, 100.0%] (n=4) | n<20, unranked | USD 0.624 / USD 0.7429 (707/809) | unknown |
| gpt-6.2-astra | 3 | 197 | 99.5% [97.2%, 99.9%] (n=197) | proof | 99.5% [97.2%, 99.9%] (n=195) | 1 | USD 4.245 / USD 5.124 (196/196) | unknown |
| gemini-4-carbon-high | 7 | 59 | 100.0% [81.6%, 100.0%] (n=17) | referee | 100.0% [34.2%, 100.0%] (n=2) | n<20, unranked | unknown | unknown |
| gemini-4-neon-medium | 1 | 132 | 98.8% [93.6%, 99.8%] (n=85) | review | 98.8% [93.3%, 99.8%] (n=81) | 1 | unknown | unknown |
| claude-opus-5-5 | 2 | 591 | 80.3% [75.7%, 84.2%] (n=332) | review | 50.0% [5.5%, 94.5%] (n=1) | n<20, unranked | unknown | unknown |
| gemini-4-neon-high | 1 | 2984 | 83.4% [81.0%, 85.6%] (n=1041) | review | 100.0% [20.7%, 100.0%] (n=1) | n<20, unranked | unknown | unknown |
| gpt-6.3-astra | 3 | 16 | 100.0% [77.2%, 100.0%] (n=13) | review | 100.0% [77.2%, 100.0%] (n=13) | n<20, unranked | unknown | unknown |
| gpt-6.2-sol | 5 | 5563 | 94.7% [93.0%, 96.0%] (n=873) | verifier | 100.0% [20.7%, 100.0%] (n=1) | n<20, unranked | USD 0.624 / USD 0.7429 (707/809) | unknown |

Dropped 7836 grade rows: harness failure=2, probe=782, quota=704, void=6348. Ungraded runs remain in Runs; probes and bench runs are omitted.

Driver-session work (most Gemini Neon use) is ungraded until driver outputs are scored; 1000/2863 driver outputs have a grade.

Everyday work ranks models, never synthetic. Bench (saturated): claude-opus-5-5 / builder 0.75 (n=2); gemini-4-neon-high / builder 1.0 (n=6); gemini-4-neon-medium / builder 0.95 (n=30); google/gemini-4-argon / builder 1.0 (n=6); google/gemini-4-carbon / builder 1.0 (n=6); google/gemini-4-hydrogen / builder 1.0 (n=6); gpt-6.2-astra / builder 1.0 (n=6); claude-fable-5-1 / mechanical 1.0 (n=14); claude-fable-5-2 / mechanical 1.0 (n=16); claude-opus-5-5 / mechanical 1.0 (n=19); claude-sonnet-5-5 / mechanical 0.972 (n=18); deepseek/deepseek-v4.1-flash.1017 / mechanical 0.929 (n=14); gemini-4-neon-high / mechanical 1.0 (n=19); google/gemini-4-argon / mechanical 1.0 (n=16); google/gemini-4-carbon / mechanical 1.0 (n=5); google/gemini-4-hydrogen / mechanical 0.95 (n=20); gpt-6.2-astra / mechanical 1.0 (n=19); gpt-6.2-sol / mechanical 1.0 (n=18); gpt-6.3-astra / mechanical 1.0 (n=16); moonshotai/kimi-k3.1-pro / mechanical 0.974 (n=19); x-ai/grok-4.6 / mechanical 1.0 (n=14); x-ai/grok-4.7 / mechanical 0.969 (n=16); z-ai/glm-5.3-flash / mechanical 0.8 (n=15); claude-fable-5-2 / review 1.0 (n=2); claude-opus-5-5 / review 1.0 (n=29); claude-sonnet-5-5 / review 1.0 (n=4); gemini-3.8-flash-high / review 1.0 (n=1); gemini-3.8-flash-low / review 1.0 (n=1); gemini-3.8-flash-medium / review 1.0 (n=1); gemini-4-argon-low / review 1.0 (n=1); gemini-4-argon-medium / review 1.0 (n=6); gemini-4-hydrogen-medium / review 1.0 (n=1); gemini-4-neon-high / review 1.0 (n=7); gemini-4-neon-medium / review 1.0 (n=3); google/gemini-4-argon / review 1.0 (n=1); google/gemini-4-hydrogen / review 0.5 (n=2); gpt-5.6-sol / review 0.667 (n=3); gpt-6-astra / review 1.0 (n=3); gpt-6.2-astra / review 0.977 (n=43); gpt-6.2-sol / review 1.0 (n=1); gpt-6.3-astra / review 1.0 (n=3); moonshotai/kimi-k3.1-pro / review 1.0 (n=2).

Carbon (10-28) replaced Argon; model versions and effort tiers keep their own records.

## Grades received from the other machine

Counts by observation date, 2026-12-03 through 2027-01-02 (UTC). These aggregate records also inform routing.

| Model | Evidence | Pass | Partial | Fail |
|---|---|---:|---:|---:|
| claude-fable-5-2 | bench | 2 | 0 | 0 |
| claude-fable-5-2 | everyday | 2 | 0 | 1 |
| claude-opus-5-5 | everyday | 2 | 0 | 0 |
| claude-opus-5-6 | everyday | 15 | 7 | 0 |
| gemini-4-neon-high | bench | 5 | 0 | 0 |
| gemini-4-neon-high | everyday | 277 | 20 | 5 |
| gemini-4-neon-medium | bench | 30 | 1 | 1 |
| gemini-4-neon-medium | everyday | 421 | 15 | 17 |
| gpt-6.2-astra | everyday | 1 | 0 | 0 |
| gpt-6.2-sol | bench | 1 | 0 | 0 |
| gpt-6.2-sol | everyday | 9 | 2 | 0 |
| gpt-6.3-astra | bench | 19 | 0 | 0 |
| gpt-6.3-astra | everyday | 7 | 0 | 0 |

<details>
<summary>Routing snapshots (positions are routing preferences)</summary>

| Role | Model | Routing order | Cost per pass | Date |
|---|---|---:|---:|---|
| taste | claude-opus-5-5 | 1 | - | 2026-11-03 |
| taste | claude-fable-5-1 | 2 | - | 2026-11-03 |
| taste | deepseek/deepseek-v4.1-flash-1017 | - | - | 2026-11-03 |
| taste | gpt-6.1-sol | - | - | 2026-11-03 |
| review | claude-opus-5-5 | 1 | - | 2026-11-03 |
| review | gpt-6-astra | 2 | - | 2026-11-03 |
| review | claude-fable-5-1 | 3 | - | 2026-11-03 |
| review | gpt-6.1-sol | 4 | - | 2026-11-03 |
| mechanical | gpt-6.1-sol | 1 | - | 2026-11-03 |
| mechanical | deepseek/deepseek-v4.1-flash-1017 | 2 | - | 2026-11-03 |
| builder | claude-opus-5-5 | 1 | - | 2026-11-03 |
| builder | gpt-6.1-sol | 2 | - | 2026-11-03 |
| builder | deepseek/deepseek-v4.1-flash-1017 | - | - | 2026-11-03 |
| cheap | deepseek/deepseek-v4.1-flash-1017 | 1 | - | 2026-11-03 |
| cheap | z-ai/glm-5.3-flash | 2 | - | 2026-11-03 |
| biology | moonshotai/kimi-k3.1-pro | 1 | - | 2026-11-03 |
| batch | gpt-6.1-sol | 1 | - | 2026-11-03 |
| batch | deepseek/deepseek-v4.1-flash-1017 | 2 | - | 2026-11-03 |
| writing | claude-opus-5-5 | 1 | - | 2026-11-03 |
| ideation | claude-opus-5-5 | 1 | - | 2026-11-03 |
| ideation | gpt-6-astra | 2 | - | 2026-11-03 |
| ideation | moonshotai/kimi-k3.1-pro | 3 | - | 2026-11-03 |
| taste | claude-opus-5-5 | 1 | - | 2026-11-14 |
| taste | claude-fable-5-2 | 2 | - | 2026-11-14 |
| review | claude-opus-5-5 | 1 | - | 2026-11-14 |
| review | gpt-6-astra | 2 | - | 2026-11-14 |
| review | claude-fable-5-2 | 3 | - | 2026-11-14 |
| review | gpt-6.1-sol | 4 | - | 2026-11-14 |
| review | gpt-5.6-sol | 5 | - | 2026-11-14 |
| review | moonshotai/kimi-k3.1-pro | 6 | - | 2026-11-14 |
| review | google/gemini-4-argon | 7 | - | 2026-11-14 |
| review | claude-sonnet-5-5 | 8 | - | 2026-11-14 |
| mechanical | gpt-6.1-sol | 1 | - | 2026-11-14 |
| mechanical | deepseek/deepseek-v4.1-flash-1017 | 2 | - | 2026-11-14 |
| builder | claude-opus-5-5 | 1 | - | 2026-11-14 |
| builder | gpt-6.1-sol | 2 | - | 2026-11-14 |
| cheap | deepseek/deepseek-v4.1-flash-1017 | 1 | - | 2026-11-14 |
| cheap | z-ai/glm-5.3-flash | 2 | - | 2026-11-14 |
| biology | moonshotai/kimi-k3.1-pro | 1 | - | 2026-11-14 |
| batch | gpt-6.1-sol | 1 | - | 2026-11-14 |
| batch | deepseek/deepseek-v4.1-flash-1017 | 2 | - | 2026-11-14 |
| batch | gpt-6-astra | 3 | - | 2026-11-14 |
| writing | claude-opus-5-5 | 1 | - | 2026-11-14 |
| ideation | claude-opus-5-5 | 1 | - | 2026-11-14 |
| ideation | gpt-6-astra | 2 | - | 2026-11-14 |
| ideation | moonshotai/kimi-k3.1-pro | 3 | - | 2026-11-14 |
| ideation | claude-fable-5-2 | 4 | - | 2026-11-14 |
| ideation | gpt-6.1-sol | 5 | - | 2026-11-14 |
| design | claude-opus-5-5 | 1 | - | 2026-11-14 |
| design | claude-fable-5-2 | 2 | - | 2026-11-14 |
| design | gpt-6.1-sol | 3 | - | 2026-11-14 |
| judge | claude-opus-5-5 | 1 | - | 2026-11-14 |
| judge | gpt-6-astra | 2 | - | 2026-11-14 |
| judge | claude-fable-5-2 | 3 | - | 2026-11-14 |
| judge | gpt-6.1-sol | 4 | - | 2026-11-14 |
| taste | claude-opus-5-5 | 1 | - | 2026-11-15 |
| taste | claude-fable-5-2 | 2 | - | 2026-11-15 |
| review | claude-opus-5-5 | 1 | - | 2026-11-15 |
| review | gpt-6-astra | 2 | - | 2026-11-15 |
| review | claude-fable-5-2 | 3 | - | 2026-11-15 |
| review | gpt-6.1-sol | 4 | - | 2026-11-15 |
| review | gpt-5.6-sol | 5 | - | 2026-11-15 |
| review | moonshotai/kimi-k3.1-pro | 6 | - | 2026-11-15 |
| review | google/gemini-4-argon | 7 | - | 2026-11-15 |
| review | claude-sonnet-5-5 | 8 | - | 2026-11-15 |
| mechanical | gpt-6.1-sol | 1 | - | 2026-11-15 |
| mechanical | deepseek/deepseek-v4.1-flash-1017 | 2 | - | 2026-11-15 |
| builder | claude-opus-5-5 | 1 | - | 2026-11-15 |
| builder | gpt-6.1-sol | 2 | - | 2026-11-15 |
| cheap | deepseek/deepseek-v4.1-flash-1017 | 1 | - | 2026-11-15 |
| cheap | z-ai/glm-5.3-flash | 2 | - | 2026-11-15 |
| biology | moonshotai/kimi-k3.1-pro | 1 | - | 2026-11-15 |
| batch | gpt-6.1-sol | 1 | - | 2026-11-15 |
| batch | deepseek/deepseek-v4.1-flash-1017 | 2 | - | 2026-11-15 |
| batch | gpt-6-astra | 3 | - | 2026-11-15 |
| writing | claude-opus-5-5 | 1 | - | 2026-11-15 |
| ideation | claude-opus-5-5 | 1 | - | 2026-11-15 |
| ideation | gpt-6-astra | 2 | - | 2026-11-15 |
| ideation | moonshotai/kimi-k3.1-pro | 3 | - | 2026-11-15 |
| ideation | claude-fable-5-2 | 4 | - | 2026-11-15 |
| ideation | gpt-6.1-sol | 5 | - | 2026-11-15 |
| design | claude-opus-5-5 | 1 | - | 2026-11-15 |
| design | claude-fable-5-2 | 2 | - | 2026-11-15 |
| design | gpt-6.1-sol | 3 | - | 2026-11-15 |
| judge | claude-opus-5-5 | 1 | - | 2026-11-15 |
| judge | gpt-6-astra | 2 | - | 2026-11-15 |
| judge | claude-fable-5-2 | 3 | - | 2026-11-15 |
| judge | gpt-6.1-sol | 4 | - | 2026-11-15 |
| taste | claude-opus-5-5 | 1 | - | 2026-11-16 |
| taste | claude-fable-5-2 | 2 | - | 2026-11-16 |
| taste | gpt-6-astra | 3 | - | 2026-11-16 |
| review | claude-opus-5-5 | 1 | - | 2026-11-16 |
| review | gpt-6-astra | 2 | - | 2026-11-16 |
| review | claude-fable-5-2 | 3 | - | 2026-11-16 |
| review | gpt-6.1-sol | 4 | - | 2026-11-16 |
| review | google/gemini-4-carbon | 5 | - | 2026-11-16 |
| review | google/gemini-4-hydrogen | 6 | - | 2026-11-16 |
| review | gpt-5.6-sol | 7 | - | 2026-11-16 |
| review | moonshotai/kimi-k3.1-pro | 8 | - | 2026-11-16 |
| review | google/gemini-4-argon | 9 | - | 2026-11-16 |
| review | claude-sonnet-5-5 | 10 | - | 2026-11-16 |
| mechanical | gpt-6.1-sol | 1 | - | 2026-11-16 |
| mechanical | deepseek/deepseek-v4.1-flash-1017 | 2 | - | 2026-11-16 |
| mechanical | google/gemini-4-carbon | 3 | - | 2026-11-16 |
| mechanical | google/gemini-4-hydrogen | 4 | - | 2026-11-16 |
| builder | claude-opus-5-5 | 1 | - | 2026-11-16 |
| builder | gpt-6.1-sol | 2 | - | 2026-11-16 |
| cheap | deepseek/deepseek-v4.1-flash-1017 | 1 | - | 2026-11-16 |
| cheap | z-ai/glm-5.3-flash | 2 | - | 2026-11-16 |
| biology | moonshotai/kimi-k3.1-pro | 1 | - | 2026-11-16 |
| batch | gpt-6.1-sol | 1 | - | 2026-11-16 |
| batch | deepseek/deepseek-v4.1-flash-1017 | 2 | - | 2026-11-16 |
| batch | google/gemini-4-carbon | 3 | - | 2026-11-16 |
| batch | google/gemini-4-hydrogen | 4 | - | 2026-11-16 |
| batch | gpt-6-astra | 5 | - | 2026-11-16 |
| writing | claude-opus-5-5 | 1 | - | 2026-11-16 |
| ideation | claude-opus-5-5 | 1 | - | 2026-11-16 |
| ideation | gpt-6-astra | 2 | - | 2026-11-16 |
| ideation | moonshotai/kimi-k3.1-pro | 3 | - | 2026-11-16 |
| ideation | google/gemini-4-carbon | 4 | - | 2026-11-16 |
| ideation | google/gemini-4-hydrogen | 5 | - | 2026-11-16 |
| ideation | claude-fable-5-2 | 6 | - | 2026-11-16 |
| ideation | gpt-6.1-sol | 7 | - | 2026-11-16 |
| design | claude-opus-5-5 | 1 | - | 2026-11-16 |
| design | claude-fable-5-2 | 2 | - | 2026-11-16 |
| design | google/gemini-4-carbon | 3 | - | 2026-11-16 |
| design | google/gemini-4-hydrogen | 4 | - | 2026-11-16 |
| design | gpt-6.1-sol | 5 | - | 2026-11-16 |
| judge | claude-opus-5-5 | 1 | - | 2026-11-16 |
| judge | gpt-6-astra | 2 | - | 2026-11-16 |
| judge | claude-fable-5-2 | 3 | - | 2026-11-16 |
| judge | gpt-6.1-sol | 4 | - | 2026-11-16 |
| judge | google/gemini-4-carbon | 5 | - | 2026-11-16 |
| judge | google/gemini-4-hydrogen | 6 | - | 2026-11-16 |
| taste | claude-opus-5-5 | 1 | - | 2026-11-17 |
| taste | claude-fable-5-2 | 2 | - | 2026-11-17 |
| taste | gpt-6-astra | 3 | - | 2026-11-17 |
| review | claude-opus-5-5 | 1 | - | 2026-11-17 |
| review | gpt-6-astra | 2 | - | 2026-11-17 |
| review | claude-fable-5-2 | 3 | - | 2026-11-17 |
| review | gpt-6.1-sol | 4 | - | 2026-11-17 |
| review | google/gemini-4-carbon | 5 | - | 2026-11-17 |
| review | google/gemini-4-hydrogen | 6 | - | 2026-11-17 |
| review | gpt-5.6-sol | 7 | - | 2026-11-17 |
| review | moonshotai/kimi-k3.1-pro | 8 | - | 2026-11-17 |
| review | google/gemini-4-argon | 9 | - | 2026-11-17 |
| review | gpt-6.2-astra | 10 | - | 2026-11-17 |
| review | claude-sonnet-5-5 | 11 | - | 2026-11-17 |
| mechanical | gpt-6.1-sol | 1 | - | 2026-11-17 |
| mechanical | deepseek/deepseek-v4.1-flash-1017 | 2 | - | 2026-11-17 |
| mechanical | google/gemini-4-carbon | 3 | - | 2026-11-17 |
| mechanical | google/gemini-4-hydrogen | 4 | - | 2026-11-17 |
| builder | claude-opus-5-5 | 1 | - | 2026-11-17 |
| builder | gpt-6.1-sol | 2 | - | 2026-11-17 |
| cheap | deepseek/deepseek-v4.1-flash-1017 | 1 | - | 2026-11-17 |
| cheap | z-ai/glm-5.3-flash | 2 | - | 2026-11-17 |
| biology | moonshotai/kimi-k3.1-pro | 1 | - | 2026-11-17 |
| batch | gpt-6.1-sol | 1 | - | 2026-11-17 |
| batch | deepseek/deepseek-v4.1-flash-1017 | 2 | - | 2026-11-17 |
| batch | google/gemini-4-carbon | 3 | - | 2026-11-17 |
| batch | google/gemini-4-hydrogen | 4 | - | 2026-11-17 |
| batch | gpt-6-astra | 5 | - | 2026-11-17 |
| writing | claude-opus-5-5 | 1 | - | 2026-11-17 |
| ideation | claude-opus-5-5 | 1 | - | 2026-11-17 |
| ideation | gpt-6-astra | 2 | - | 2026-11-17 |
| ideation | moonshotai/kimi-k3.1-pro | 3 | - | 2026-11-17 |
| ideation | google/gemini-4-carbon | 4 | - | 2026-11-17 |
| ideation | google/gemini-4-hydrogen | 5 | - | 2026-11-17 |
| ideation | claude-fable-5-2 | 6 | - | 2026-11-17 |
| ideation | gpt-6.1-sol | 7 | - | 2026-11-17 |
| design | claude-opus-5-5 | 1 | - | 2026-11-17 |
| design | claude-fable-5-2 | 2 | - | 2026-11-17 |
| design | google/gemini-4-carbon | 3 | - | 2026-11-17 |
| design | google/gemini-4-hydrogen | 4 | - | 2026-11-17 |
| design | gpt-6.1-sol | 5 | - | 2026-11-17 |
| judge | claude-opus-5-5 | 1 | - | 2026-11-17 |
| judge | gpt-6-astra | 2 | - | 2026-11-17 |
| judge | claude-fable-5-2 | 3 | - | 2026-11-17 |
| judge | gpt-6.1-sol | 4 | - | 2026-11-17 |
| judge | google/gemini-4-carbon | 5 | - | 2026-11-17 |
| judge | google/gemini-4-hydrogen | 6 | - | 2026-11-17 |
| judge | gpt-6.2-astra | 7 | - | 2026-11-17 |
| taste | claude-opus-5-5 | 1 | - | 2026-11-18 |
| taste | claude-fable-5-2 | 2 | - | 2026-11-18 |
| review | claude-opus-5-5 | 1 | - | 2026-11-18 |
| review | gpt-6.2-astra | 2 | - | 2026-11-18 |
| review | claude-fable-5-2 | 3 | - | 2026-11-18 |
| review | gpt-6.2-sol | 4 | - | 2026-11-18 |
| review | gpt-5.6-sol | 5 | - | 2026-11-18 |
| review | moonshotai/kimi-k3.1-pro | 6 | - | 2026-11-18 |
| review | claude-sonnet-5-5 | 7 | - | 2026-11-18 |
| review | gpt-6-astra | 8 | - | 2026-11-18 |
| review | gpt-6.1-sol | 9 | - | 2026-11-18 |
| review | google/gemini-4-argon | - | - | 2026-11-18 |
| review | google/gemini-4-hydrogen | - | - | 2026-11-18 |
| mechanical | gpt-6.2-sol | 1 | - | 2026-11-18 |
| mechanical | deepseek/deepseek-v4.1-flash-1017 | 2 | - | 2026-11-18 |
| mechanical | gpt-6.1-sol | 3 | - | 2026-11-18 |
| builder | claude-opus-5-5 | 1 | - | 2026-11-18 |
| builder | gpt-6.2-sol | 2 | - | 2026-11-18 |
| builder | gpt-6.1-sol | 3 | - | 2026-11-18 |
| cheap | deepseek/deepseek-v4.1-flash-1017 | 1 | - | 2026-11-18 |
| cheap | z-ai/glm-5.3-flash | 2 | - | 2026-11-18 |
| biology | moonshotai/kimi-k3.1-pro | 1 | - | 2026-11-18 |
| batch | gpt-6.2-sol | 1 | - | 2026-11-18 |
| batch | deepseek/deepseek-v4.1-flash-1017 | 2 | - | 2026-11-18 |
| batch | gpt-6.1-sol | 3 | - | 2026-11-18 |
| writing | claude-opus-5-5 | 1 | - | 2026-11-18 |
| ideation | claude-opus-5-5 | 1 | - | 2026-11-18 |
| ideation | gpt-6.2-astra | 2 | - | 2026-11-18 |
| ideation | moonshotai/kimi-k3.1-pro | 3 | - | 2026-11-18 |
| ideation | claude-fable-5-2 | 4 | - | 2026-11-18 |
| ideation | gpt-6-astra | 5 | - | 2026-11-18 |
| design | claude-opus-5-5 | 1 | - | 2026-11-18 |
| design | claude-fable-5-2 | 2 | - | 2026-11-18 |
| judge | claude-opus-5-5 | 1 | - | 2026-11-18 |
| judge | gpt-6.2-astra | 2 | - | 2026-11-18 |
| judge | claude-fable-5-2 | 3 | - | 2026-11-18 |
| judge | gpt-6.2-sol | 4 | - | 2026-11-18 |
| judge | gpt-6-astra | 5 | - | 2026-11-18 |
| judge | gpt-6.1-sol | 6 | - | 2026-11-18 |
| taste | claude-opus-5-5 | 1 | - | 2026-11-19 |
| taste | claude-fable-5-2 | 2 | - | 2026-11-19 |
| review | claude-opus-5-5 | 1 | - | 2026-11-19 |
| review | gpt-6.2-astra | 2 | - | 2026-11-19 |
| review | claude-fable-5-2 | 3 | - | 2026-11-19 |
| review | gpt-6.2-sol | 4 | - | 2026-11-19 |
| review | gpt-5.6-sol | 5 | - | 2026-11-19 |
| review | moonshotai/kimi-k3.1-pro | 6 | - | 2026-11-19 |
| review | claude-sonnet-5-5 | 7 | - | 2026-11-19 |
| review | gpt-6-astra | 8 | - | 2026-11-19 |
| review | gpt-6.1-sol | 9 | - | 2026-11-19 |
| review | google/gemini-4-argon | - | - | 2026-11-19 |
| review | google/gemini-4-hydrogen | - | - | 2026-11-19 |
| mechanical | gpt-6.2-sol | 1 | - | 2026-11-19 |
| mechanical | deepseek/deepseek-v4.1-flash-1017 | 2 | - | 2026-11-19 |
| mechanical | gpt-6.1-sol | 3 | - | 2026-11-19 |
| builder | claude-opus-5-5 | 1 | - | 2026-11-19 |
| builder | gpt-6.2-sol | 2 | - | 2026-11-19 |
| builder | gpt-6.1-sol | 3 | - | 2026-11-19 |
| cheap | deepseek/deepseek-v4.1-flash-1017 | 1 | - | 2026-11-19 |
| cheap | z-ai/glm-5.3-flash | 2 | - | 2026-11-19 |
| biology | moonshotai/kimi-k3.1-pro | 1 | - | 2026-11-19 |
| batch | gpt-6.2-sol | 1 | - | 2026-11-19 |
| batch | deepseek/deepseek-v4.1-flash-1017 | 2 | - | 2026-11-19 |
| batch | gpt-6.1-sol | 3 | - | 2026-11-19 |
| writing | claude-opus-5-5 | 1 | - | 2026-11-19 |
| ideation | claude-opus-5-5 | 1 | - | 2026-11-19 |
| ideation | gpt-6.2-astra | 2 | - | 2026-11-19 |
| ideation | moonshotai/kimi-k3.1-pro | 3 | - | 2026-11-19 |
| ideation | claude-fable-5-2 | 4 | - | 2026-11-19 |
| ideation | gpt-6-astra | 5 | - | 2026-11-19 |
| design | claude-opus-5-5 | 1 | - | 2026-11-19 |
| design | claude-fable-5-2 | 2 | - | 2026-11-19 |
| judge | claude-opus-5-5 | 1 | - | 2026-11-19 |
| judge | gpt-6.2-astra | 2 | - | 2026-11-19 |
| judge | claude-fable-5-2 | 3 | - | 2026-11-19 |
| judge | gpt-6.2-sol | 4 | - | 2026-11-19 |
| judge | gpt-6-astra | 5 | - | 2026-11-19 |
| judge | gpt-6.1-sol | 6 | - | 2026-11-19 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-11-19 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-11-19 |
| taste | gemini-3.8-flash-low | 5 | - | 2026-11-19 |
| taste | gemini-4-neon-low | 6 | - | 2026-11-19 |
| taste | gemini-4-neon-medium | 7 | - | 2026-11-19 |
| taste | gemini-4-argon-low | 8 | - | 2026-11-19 |
| taste | gemini-4-argon-medium | 9 | - | 2026-11-19 |
| taste | gemini-4-hydrogen-low | 10 | - | 2026-11-19 |
| taste | gemini-4-hydrogen-medium | 11 | - | 2026-11-19 |
| review | gemini-3.8-flash-high | 5 | - | 2026-11-19 |
| review | gemini-3.8-flash-medium | 6 | - | 2026-11-19 |
| review | gemini-3.8-flash-low | 7 | - | 2026-11-19 |
| review | gemini-4-neon-low | 8 | - | 2026-11-19 |
| review | gemini-4-neon-medium | 9 | - | 2026-11-19 |
| review | gemini-4-argon-low | 10 | - | 2026-11-19 |
| review | gemini-4-argon-medium | 11 | - | 2026-11-19 |
| review | gemini-4-hydrogen-low | 12 | - | 2026-11-19 |
| review | gemini-4-hydrogen-medium | 13 | - | 2026-11-19 |
| review | gpt-5.6-sol | 14 | - | 2026-11-19 |
| review | claude-sonnet-5-5 | 15 | - | 2026-11-19 |
| review | moonshotai/kimi-k3.1-pro | - | - | 2026-11-19 |
| mechanical | claude-sonnet-5-5 | 2 | - | 2026-11-19 |
| mechanical | gemini-3.8-flash-high | 3 | - | 2026-11-19 |
| mechanical | gemini-3.8-flash-medium | 4 | - | 2026-11-19 |
| mechanical | gemini-3.8-flash-low | 5 | - | 2026-11-19 |
| mechanical | gemini-4-neon-low | 6 | - | 2026-11-19 |
| mechanical | gemini-4-neon-medium | 7 | - | 2026-11-19 |
| mechanical | gemini-4-argon-low | 8 | - | 2026-11-19 |
| mechanical | gemini-4-argon-medium | 9 | - | 2026-11-19 |
| mechanical | gemini-4-hydrogen-low | 10 | - | 2026-11-19 |
| mechanical | gemini-4-hydrogen-medium | 11 | - | 2026-11-19 |
| builder | gemini-3.8-flash-high | 3 | - | 2026-11-19 |
| builder | gemini-3.8-flash-medium | 4 | - | 2026-11-19 |
| builder | gemini-3.8-flash-low | 5 | - | 2026-11-19 |
| builder | gemini-4-neon-low | 6 | - | 2026-11-19 |
| builder | gemini-4-neon-medium | 7 | - | 2026-11-19 |
| builder | gemini-4-argon-low | 8 | - | 2026-11-19 |
| builder | gemini-4-argon-medium | 9 | - | 2026-11-19 |
| builder | gemini-4-hydrogen-low | 10 | - | 2026-11-19 |
| builder | gemini-4-hydrogen-medium | 11 | - | 2026-11-19 |
| cheap | gpt-6-luna | 1 | - | 2026-11-19 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-11-19 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-11-19 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-11-19 |
| cheap | gemini-3.8-flash-low | 5 | - | 2026-11-19 |
| cheap | gemini-4-neon-low | 6 | - | 2026-11-19 |
| cheap | gemini-4-neon-medium | 7 | - | 2026-11-19 |
| cheap | gemini-4-argon-low | 8 | - | 2026-11-19 |
| cheap | gemini-4-argon-medium | 9 | - | 2026-11-19 |
| cheap | gemini-4-hydrogen-low | 10 | - | 2026-11-19 |
| cheap | gemini-4-hydrogen-medium | 11 | - | 2026-11-19 |
| biology | claude-opus-5-5 | 1 | - | 2026-11-19 |
| biology | gpt-6.2-astra | 2 | - | 2026-11-19 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-11-19 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-11-19 |
| biology | gemini-3.8-flash-low | 5 | - | 2026-11-19 |
| biology | gemini-4-neon-low | 6 | - | 2026-11-19 |
| biology | gemini-4-neon-medium | 7 | - | 2026-11-19 |
| biology | gemini-4-argon-low | 8 | - | 2026-11-19 |
| biology | gemini-4-argon-medium | 9 | - | 2026-11-19 |
| biology | gemini-4-hydrogen-low | 10 | - | 2026-11-19 |
| biology | gemini-4-hydrogen-medium | 11 | - | 2026-11-19 |
| batch | claude-sonnet-5-5 | 2 | - | 2026-11-19 |
| batch | gemini-3.8-flash-high | 3 | - | 2026-11-19 |
| batch | gemini-3.8-flash-medium | 4 | - | 2026-11-19 |
| batch | gemini-3.8-flash-low | 5 | - | 2026-11-19 |
| batch | gemini-4-neon-low | 6 | - | 2026-11-19 |
| batch | gemini-4-neon-medium | 7 | - | 2026-11-19 |
| batch | gemini-4-argon-low | 8 | - | 2026-11-19 |
| batch | gemini-4-argon-medium | 9 | - | 2026-11-19 |
| batch | gemini-4-hydrogen-low | 10 | - | 2026-11-19 |
| batch | gemini-4-hydrogen-medium | 11 | - | 2026-11-19 |
| batch | gpt-6.1-sol | - | - | 2026-11-19 |
| ideation | claude-fable-5-2 | 1 | - | 2026-11-19 |
| ideation | claude-opus-5-5 | 3 | - | 2026-11-19 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-11-19 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-11-19 |
| ideation | gemini-3.8-flash-low | 6 | - | 2026-11-19 |
| ideation | gemini-4-neon-low | 7 | - | 2026-11-19 |
| ideation | gemini-4-neon-medium | 8 | - | 2026-11-19 |
| ideation | gemini-4-argon-low | 9 | - | 2026-11-19 |
| ideation | gemini-4-argon-medium | 10 | - | 2026-11-19 |
| ideation | gemini-4-hydrogen-low | 11 | - | 2026-11-19 |
| ideation | gemini-4-hydrogen-medium | 12 | - | 2026-11-19 |
| design | gemini-3.8-flash-high | 3 | - | 2026-11-19 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-11-19 |
| design | gemini-3.8-flash-low | 5 | - | 2026-11-19 |
| design | gemini-4-neon-low | 6 | - | 2026-11-19 |
| design | gemini-4-neon-medium | 7 | - | 2026-11-19 |
| design | gemini-4-argon-low | 8 | - | 2026-11-19 |
| design | gemini-4-argon-medium | 9 | - | 2026-11-19 |
| design | gemini-4-hydrogen-low | 10 | - | 2026-11-19 |
| design | gemini-4-hydrogen-medium | 11 | - | 2026-11-19 |
| judge | gemini-3.8-flash-high | 5 | - | 2026-11-19 |
| judge | gemini-3.8-flash-medium | 6 | - | 2026-11-19 |
| judge | gemini-3.8-flash-low | 7 | - | 2026-11-19 |
| judge | gemini-4-neon-low | 8 | - | 2026-11-19 |
| judge | gemini-4-neon-medium | 9 | - | 2026-11-19 |
| judge | gemini-4-argon-low | 10 | - | 2026-11-19 |
| judge | gemini-4-argon-medium | 11 | - | 2026-11-19 |
| judge | gemini-4-hydrogen-low | 12 | - | 2026-11-19 |
| judge | gemini-4-hydrogen-medium | 13 | - | 2026-11-19 |
| taste | claude-opus-5-5 | 1 | - | 2026-11-20 |
| taste | claude-fable-5-2 | 2 | - | 2026-11-20 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-11-20 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-11-20 |
| taste | gemini-3.8-flash-low | 5 | - | 2026-11-20 |
| taste | gemini-4-neon-medium | 6 | - | 2026-11-20 |
| review | claude-sonnet-5-5 | 1 | - | 2026-11-20 |
| review | claude-opus-5-5 | 2 | - | 2026-11-20 |
| review | gpt-6.2-astra | 3 | - | 2026-11-20 |
| review | claude-fable-5-2 | 4 | - | 2026-11-20 |
| review | gpt-6.2-sol | 5 | - | 2026-11-20 |
| review | gemini-3.8-flash-high | 6 | - | 2026-11-20 |
| review | gemini-3.8-flash-medium | 7 | - | 2026-11-20 |
| review | gemini-3.8-flash-low | 8 | - | 2026-11-20 |
| review | gemini-4-neon-medium | 9 | - | 2026-11-20 |
| review | gemini-4-hydrogen-medium | 10 | - | 2026-11-20 |
| review | gpt-5.6-sol | 11 | - | 2026-11-20 |
| review | gemini-4-argon-low | - | - | 2026-11-20 |
| review | gemini-4-argon-medium | - | - | 2026-11-20 |
| review | google/gemini-4-argon | - | - | 2026-11-20 |
| review | google/gemini-4-hydrogen | - | - | 2026-11-20 |
| review | moonshotai/kimi-k3.1-pro | - | - | 2026-11-20 |
| mechanical | gpt-6.2-sol | 1 | - | 2026-11-20 |
| mechanical | claude-sonnet-5-5 | 2 | - | 2026-11-20 |
| mechanical | gemini-3.8-flash-high | 3 | - | 2026-11-20 |
| mechanical | gemini-3.8-flash-medium | 4 | - | 2026-11-20 |
| mechanical | gemini-3.8-flash-low | 5 | - | 2026-11-20 |
| mechanical | gemini-4-hydrogen-low | 6 | - | 2026-11-20 |
| mechanical | gemini-4-hydrogen-medium | 7 | - | 2026-11-20 |
| builder | claude-opus-5-5 | 1 | - | 2026-11-20 |
| builder | gpt-6.2-sol | 2 | - | 2026-11-20 |
| builder | gemini-3.8-flash-high | 3 | - | 2026-11-20 |
| builder | gemini-3.8-flash-medium | 4 | - | 2026-11-20 |
| builder | gemini-3.8-flash-low | 5 | - | 2026-11-20 |
| builder | gemini-4-neon-medium | 6 | - | 2026-11-20 |
| builder | claude-sonnet-5-5 | 7 | - | 2026-11-20 |
| builder | gemini-4-hydrogen-low | 8 | - | 2026-11-20 |
| builder | gpt-6.2-astra | 9 | - | 2026-11-20 |
| builder | gemini-4-argon-medium | - | - | 2026-11-20 |
| cheap | gpt-6-luna | 1 | - | 2026-11-20 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-11-20 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-11-20 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-11-20 |
| cheap | gemini-3.8-flash-low | 5 | - | 2026-11-20 |
| cheap | gemini-4-hydrogen-low | 6 | - | 2026-11-20 |
| cheap | gemini-4-hydrogen-medium | 7 | - | 2026-11-20 |
| biology | claude-opus-5-5 | 1 | - | 2026-11-20 |
| biology | gpt-6.2-astra | 2 | - | 2026-11-20 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-11-20 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-11-20 |
| biology | gemini-3.8-flash-low | 5 | - | 2026-11-20 |
| biology | gemini-4-neon-medium | 6 | - | 2026-11-20 |
| batch | gpt-6.2-sol | 1 | - | 2026-11-20 |
| batch | gpt-6.2-astra | 2 | - | 2026-11-20 |
| batch | claude-sonnet-5-5 | 3 | - | 2026-11-20 |
| batch | gemini-3.8-flash-high | 4 | - | 2026-11-20 |
| batch | gemini-3.8-flash-medium | 5 | - | 2026-11-20 |
| batch | gemini-3.8-flash-low | 6 | - | 2026-11-20 |
| batch | gemini-4-hydrogen-low | 7 | - | 2026-11-20 |
| batch | gemini-4-hydrogen-medium | 8 | - | 2026-11-20 |
| batch | gemini-4-argon-medium | - | - | 2026-11-20 |
| batch | gpt-6.1-sol | - | - | 2026-11-20 |
| writing | claude-opus-5-5 | 1 | - | 2026-11-20 |
| ideation | claude-fable-5-2 | 1 | - | 2026-11-20 |
| ideation | gpt-6.2-astra | 2 | - | 2026-11-20 |
| ideation | claude-opus-5-5 | 3 | - | 2026-11-20 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-11-20 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-11-20 |
| ideation | gemini-3.8-flash-low | 6 | - | 2026-11-20 |
| ideation | gemini-4-neon-medium | 7 | - | 2026-11-20 |
| design | claude-opus-5-5 | 1 | - | 2026-11-20 |
| design | claude-fable-5-2 | 2 | - | 2026-11-20 |
| design | gemini-3.8-flash-high | 3 | - | 2026-11-20 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-11-20 |
| design | gemini-3.8-flash-low | 5 | - | 2026-11-20 |
| design | gemini-4-neon-medium | 6 | - | 2026-11-20 |
| judge | claude-opus-5-5 | 1 | - | 2026-11-20 |
| judge | gpt-6.2-astra | 2 | - | 2026-11-20 |
| judge | claude-fable-5-2 | 3 | - | 2026-11-20 |
| judge | gpt-6.2-sol | 4 | - | 2026-11-20 |
| judge | gemini-3.8-flash-high | 5 | - | 2026-11-20 |
| judge | gemini-3.8-flash-medium | 6 | - | 2026-11-20 |
| judge | gemini-3.8-flash-low | 7 | - | 2026-11-20 |
| judge | gemini-4-neon-medium | 8 | - | 2026-11-20 |
| taste | claude-opus-5-5 | 1 | - | 2026-11-21 |
| taste | claude-fable-5-2 | 2 | - | 2026-11-21 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-11-21 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-11-21 |
| taste | gemini-3.8-flash-low | 5 | - | 2026-11-21 |
| taste | gemini-4-neon-medium | 6 | - | 2026-11-21 |
| review | gpt-6.2-astra | 1 | - | 2026-11-21 |
| review | claude-sonnet-5-5 | 2 | - | 2026-11-21 |
| review | claude-opus-5-5 | 3 | - | 2026-11-21 |
| review | claude-fable-5-2 | 4 | - | 2026-11-21 |
| review | gpt-6.2-sol | 5 | - | 2026-11-21 |
| review | gemini-3.8-flash-high | 6 | - | 2026-11-21 |
| review | gemini-3.8-flash-medium | 7 | - | 2026-11-21 |
| review | gemini-3.8-flash-low | 8 | - | 2026-11-21 |
| review | gemini-4-neon-medium | 9 | - | 2026-11-21 |
| review | gemini-4-hydrogen-medium | 10 | - | 2026-11-21 |
| review | gpt-5.6-sol | 11 | - | 2026-11-21 |
| review | gemini-4-argon-low | - | - | 2026-11-21 |
| review | gemini-4-argon-medium | - | - | 2026-11-21 |
| review | google/gemini-4-argon | - | - | 2026-11-21 |
| review | google/gemini-4-hydrogen | - | - | 2026-11-21 |
| review | moonshotai/kimi-k3.1-pro | - | - | 2026-11-21 |
| mechanical | gpt-6.2-sol | 1 | - | 2026-11-21 |
| mechanical | claude-sonnet-5-5 | 2 | - | 2026-11-21 |
| mechanical | gemini-3.8-flash-high | 3 | - | 2026-11-21 |
| mechanical | gemini-3.8-flash-medium | 4 | - | 2026-11-21 |
| mechanical | gemini-3.8-flash-low | 5 | - | 2026-11-21 |
| mechanical | gemini-4-hydrogen-low | 6 | - | 2026-11-21 |
| mechanical | gemini-4-hydrogen-medium | 7 | - | 2026-11-21 |
| builder | claude-opus-5-5 | 1 | - | 2026-11-21 |
| builder | gemini-4-neon-medium | 2 | - | 2026-11-21 |
| builder | gpt-6.2-sol | 3 | - | 2026-11-21 |
| builder | gemini-3.8-flash-high | 4 | - | 2026-11-21 |
| builder | gemini-3.8-flash-medium | 5 | - | 2026-11-21 |
| builder | gemini-3.8-flash-low | 6 | - | 2026-11-21 |
| builder | claude-sonnet-5-5 | 7 | - | 2026-11-21 |
| builder | gemini-4-hydrogen-low | 8 | - | 2026-11-21 |
| builder | gpt-6.2-astra | 9 | - | 2026-11-21 |
| builder | gemini-4-argon-medium | - | - | 2026-11-21 |
| cheap | gpt-6-luna | 1 | - | 2026-11-21 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-11-21 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-11-21 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-11-21 |
| cheap | gemini-3.8-flash-low | 5 | - | 2026-11-21 |
| cheap | gemini-4-hydrogen-low | 6 | - | 2026-11-21 |
| cheap | gemini-4-hydrogen-medium | 7 | - | 2026-11-21 |
| biology | claude-opus-5-5 | 1 | - | 2026-11-21 |
| biology | gpt-6.2-astra | 2 | - | 2026-11-21 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-11-21 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-11-21 |
| biology | gemini-3.8-flash-low | 5 | - | 2026-11-21 |
| biology | gemini-4-neon-medium | 6 | - | 2026-11-21 |
| batch | gpt-6.2-sol | 1 | - | 2026-11-21 |
| batch | gpt-6.2-astra | 2 | - | 2026-11-21 |
| batch | claude-sonnet-5-5 | 3 | - | 2026-11-21 |
| batch | gemini-3.8-flash-high | 4 | - | 2026-11-21 |
| batch | gemini-3.8-flash-medium | 5 | - | 2026-11-21 |
| batch | gemini-3.8-flash-low | 6 | - | 2026-11-21 |
| batch | gemini-4-hydrogen-low | 7 | - | 2026-11-21 |
| batch | gemini-4-hydrogen-medium | 8 | - | 2026-11-21 |
| batch | gemini-4-argon-medium | - | - | 2026-11-21 |
| batch | gpt-6.1-sol | - | - | 2026-11-21 |
| writing | claude-opus-5-5 | 1 | - | 2026-11-21 |
| ideation | claude-fable-5-2 | 1 | - | 2026-11-21 |
| ideation | gpt-6.2-astra | 2 | - | 2026-11-21 |
| ideation | claude-opus-5-5 | 3 | - | 2026-11-21 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-11-21 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-11-21 |
| ideation | gemini-3.8-flash-low | 6 | - | 2026-11-21 |
| ideation | gemini-4-neon-medium | 7 | - | 2026-11-21 |
| design | claude-opus-5-5 | 1 | - | 2026-11-21 |
| design | claude-fable-5-2 | 2 | - | 2026-11-21 |
| design | gemini-3.8-flash-high | 3 | - | 2026-11-21 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-11-21 |
| design | gemini-3.8-flash-low | 5 | - | 2026-11-21 |
| design | gemini-4-neon-medium | 6 | - | 2026-11-21 |
| judge | claude-opus-5-5 | 1 | - | 2026-11-21 |
| judge | gpt-6.2-astra | 2 | - | 2026-11-21 |
| judge | claude-fable-5-2 | 3 | - | 2026-11-21 |
| judge | gpt-6.2-sol | 4 | - | 2026-11-21 |
| judge | gemini-3.8-flash-high | 5 | - | 2026-11-21 |
| judge | gemini-3.8-flash-medium | 6 | - | 2026-11-21 |
| judge | gemini-3.8-flash-low | 7 | - | 2026-11-21 |
| judge | gemini-4-neon-medium | 8 | - | 2026-11-21 |
| taste | claude-opus-5-5 | 1 | - | 2026-11-22 |
| taste | claude-fable-5-2 | 2 | - | 2026-11-22 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-11-22 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-11-22 |
| taste | gemini-3.8-flash-low | 5 | - | 2026-11-22 |
| taste | gemini-4-neon-medium | 6 | - | 2026-11-22 |
| review | gpt-6.2-astra | 1 | - | 2026-11-22 |
| review | claude-sonnet-5-5 | 2 | - | 2026-11-22 |
| review | claude-opus-5-5 | 3 | - | 2026-11-22 |
| review | claude-fable-5-2 | 4 | - | 2026-11-22 |
| review | gpt-6.2-sol | 5 | - | 2026-11-22 |
| review | gemini-3.8-flash-high | 6 | - | 2026-11-22 |
| review | gemini-3.8-flash-medium | 7 | - | 2026-11-22 |
| review | gemini-3.8-flash-low | 8 | - | 2026-11-22 |
| review | gemini-4-neon-medium | 9 | - | 2026-11-22 |
| review | gemini-4-hydrogen-medium | 10 | - | 2026-11-22 |
| review | gpt-5.6-sol | 11 | - | 2026-11-22 |
| review | gemini-4-argon-low | - | - | 2026-11-22 |
| review | gemini-4-argon-medium | - | - | 2026-11-22 |
| review | google/gemini-4-argon | - | - | 2026-11-22 |
| review | google/gemini-4-hydrogen | - | - | 2026-11-22 |
| review | moonshotai/kimi-k3.1-pro | - | - | 2026-11-22 |
| mechanical | gpt-6.2-sol | 1 | - | 2026-11-22 |
| mechanical | claude-sonnet-5-5 | 2 | - | 2026-11-22 |
| mechanical | gemini-3.8-flash-high | 3 | - | 2026-11-22 |
| mechanical | gemini-3.8-flash-medium | 4 | - | 2026-11-22 |
| mechanical | gemini-3.8-flash-low | 5 | - | 2026-11-22 |
| mechanical | gemini-4-hydrogen-low | 6 | - | 2026-11-22 |
| mechanical | gemini-4-hydrogen-medium | 7 | - | 2026-11-22 |
| builder | claude-opus-5-5 | 1 | - | 2026-11-22 |
| builder | gemini-4-neon-medium | 2 | - | 2026-11-22 |
| builder | gpt-6.2-sol | 3 | - | 2026-11-22 |
| builder | gemini-3.8-flash-high | 4 | - | 2026-11-22 |
| builder | gemini-3.8-flash-medium | 5 | - | 2026-11-22 |
| builder | gemini-3.8-flash-low | 6 | - | 2026-11-22 |
| builder | claude-sonnet-5-5 | 7 | - | 2026-11-22 |
| builder | gemini-4-hydrogen-low | 8 | - | 2026-11-22 |
| builder | gpt-6.2-astra | 9 | - | 2026-11-22 |
| builder | gemini-4-argon-medium | - | - | 2026-11-22 |
| cheap | gpt-6-luna | 1 | - | 2026-11-22 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-11-22 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-11-22 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-11-22 |
| cheap | gemini-3.8-flash-low | 5 | - | 2026-11-22 |
| cheap | gemini-4-hydrogen-low | 6 | - | 2026-11-22 |
| cheap | gemini-4-hydrogen-medium | 7 | - | 2026-11-22 |
| biology | claude-opus-5-5 | 1 | - | 2026-11-22 |
| biology | gpt-6.2-astra | 2 | - | 2026-11-22 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-11-22 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-11-22 |
| biology | gemini-3.8-flash-low | 5 | - | 2026-11-22 |
| biology | gemini-4-neon-medium | 6 | - | 2026-11-22 |
| batch | gpt-6.2-sol | 1 | - | 2026-11-22 |
| batch | gpt-6.2-astra | 2 | - | 2026-11-22 |
| batch | claude-sonnet-5-5 | 3 | - | 2026-11-22 |
| batch | gemini-3.8-flash-high | 4 | - | 2026-11-22 |
| batch | gemini-3.8-flash-medium | 5 | - | 2026-11-22 |
| batch | gemini-3.8-flash-low | 6 | - | 2026-11-22 |
| batch | gemini-4-hydrogen-low | 7 | - | 2026-11-22 |
| batch | gemini-4-hydrogen-medium | 8 | - | 2026-11-22 |
| batch | gemini-4-argon-medium | - | - | 2026-11-22 |
| batch | gpt-6.1-sol | - | - | 2026-11-22 |
| writing | claude-opus-5-5 | 1 | - | 2026-11-22 |
| ideation | claude-fable-5-2 | 1 | - | 2026-11-22 |
| ideation | gpt-6.2-astra | 2 | - | 2026-11-22 |
| ideation | claude-opus-5-5 | 3 | - | 2026-11-22 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-11-22 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-11-22 |
| ideation | gemini-3.8-flash-low | 6 | - | 2026-11-22 |
| ideation | gemini-4-neon-medium | 7 | - | 2026-11-22 |
| design | claude-opus-5-5 | 1 | - | 2026-11-22 |
| design | claude-fable-5-2 | 2 | - | 2026-11-22 |
| design | gemini-3.8-flash-high | 3 | - | 2026-11-22 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-11-22 |
| design | gemini-3.8-flash-low | 5 | - | 2026-11-22 |
| design | gemini-4-neon-medium | 6 | - | 2026-11-22 |
| judge | claude-opus-5-5 | 1 | - | 2026-11-22 |
| judge | gpt-6.2-astra | 2 | - | 2026-11-22 |
| judge | claude-fable-5-2 | 3 | - | 2026-11-22 |
| judge | gpt-6.2-sol | 4 | - | 2026-11-22 |
| judge | gemini-3.8-flash-high | 5 | - | 2026-11-22 |
| judge | gemini-3.8-flash-medium | 6 | - | 2026-11-22 |
| judge | gemini-3.8-flash-low | 7 | - | 2026-11-22 |
| judge | gemini-4-neon-medium | 8 | - | 2026-11-22 |
| taste | claude-opus-5-5 | 1 | - | 2026-11-23 |
| taste | claude-fable-5-2 | 2 | - | 2026-11-23 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-11-23 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-11-23 |
| taste | gemini-4-neon-high | 5 | - | 2026-11-23 |
| taste | gemini-4-neon-medium | 6 | - | 2026-11-23 |
| review | gpt-6.2-astra | 1 | - | 2026-11-23 |
| review | claude-sonnet-5-5 | 2 | - | 2026-11-23 |
| review | claude-opus-5-5 | 3 | - | 2026-11-23 |
| review | claude-fable-5-2 | 4 | - | 2026-11-23 |
| review | gpt-6.2-sol | 5 | - | 2026-11-23 |
| review | gemini-3.8-flash-high | 6 | - | 2026-11-23 |
| review | gemini-3.8-flash-medium | 7 | - | 2026-11-23 |
| review | gemini-4-neon-high | 8 | - | 2026-11-23 |
| review | gemini-4-neon-medium | 9 | - | 2026-11-23 |
| review | gemini-4-hydrogen-medium | 10 | - | 2026-11-23 |
| review | gpt-5.6-sol | 11 | - | 2026-11-23 |
| review | gemini-3.8-flash-low | - | - | 2026-11-23 |
| review | gemini-4-argon-low | - | - | 2026-11-23 |
| review | gemini-4-argon-medium | - | - | 2026-11-23 |
| review | google/gemini-4-argon | - | - | 2026-11-23 |
| review | google/gemini-4-hydrogen | - | - | 2026-11-23 |
| review | google/gemini-4-neon | - | - | 2026-11-23 |
| review | gpt-6.1-sol | - | - | 2026-11-23 |
| review | moonshotai/kimi-k3.1-pro | - | - | 2026-11-23 |
| mechanical | gpt-6.2-sol | 1 | - | 2026-11-23 |
| mechanical | claude-sonnet-5-5 | 2 | - | 2026-11-23 |
| mechanical | gemini-3.8-flash-high | 3 | - | 2026-11-23 |
| mechanical | gemini-3.8-flash-medium | 4 | - | 2026-11-23 |
| mechanical | gemini-4-hydrogen-high | 5 | - | 2026-11-23 |
| mechanical | gemini-4-hydrogen-medium | 6 | - | 2026-11-23 |
| mechanical | claude-opus-5-5 | 7 | - | 2026-11-23 |
| mechanical | claude-fable-5-1 | - | - | 2026-11-23 |
| mechanical | claude-fable-5-2 | - | - | 2026-11-23 |
| mechanical | google/gemini-4-argon | - | - | 2026-11-23 |
| mechanical | google/gemini-4-carbon | - | - | 2026-11-23 |
| mechanical | google/gemini-4-hydrogen | - | - | 2026-11-23 |
| mechanical | google/gemini-4-neon | - | - | 2026-11-23 |
| mechanical | gpt-6.1-sol | - | - | 2026-11-23 |
| mechanical | gpt-6.2-astra | - | - | 2026-11-23 |
| mechanical | moonshotai/kimi-k3.1-pro | - | - | 2026-11-23 |
| mechanical | x-ai/grok-4.6 | - | - | 2026-11-23 |
| mechanical | z-ai/glm-5.3-flash | - | - | 2026-11-23 |
| builder | claude-opus-5-5 | 1 | - | 2026-11-23 |
| builder | gemini-4-neon-medium | 2 | - | 2026-11-23 |
| builder | gpt-6.2-sol | 3 | - | 2026-11-23 |
| builder | gemini-3.8-flash-high | 4 | - | 2026-11-23 |
| builder | gemini-3.8-flash-medium | 5 | - | 2026-11-23 |
| builder | gemini-4-neon-high | 6 | - | 2026-11-23 |
| builder | claude-sonnet-5-5 | 7 | - | 2026-11-23 |
| builder | gpt-6.2-astra | 8 | - | 2026-11-23 |
| builder | claude-fable-5-1 | 9 | - | 2026-11-23 |
| builder | claude-fable-5-2 | 10 | - | 2026-11-23 |
| builder | gemini-4-argon-medium | - | - | 2026-11-23 |
| builder | gemini-4-hydrogen-low | - | - | 2026-11-23 |
| builder | google/gemini-4-argon | - | - | 2026-11-23 |
| builder | google/gemini-4-carbon | - | - | 2026-11-23 |
| builder | google/gemini-4-hydrogen | - | - | 2026-11-23 |
| builder | google/gemini-4-neon | - | - | 2026-11-23 |
| builder | gpt-6-astra | - | - | 2026-11-23 |
| builder | gpt-6.1-sol | - | - | 2026-11-23 |
| builder | moonshotai/kimi-k3.1-pro | - | - | 2026-11-23 |
| cheap | gpt-6-luna | 1 | - | 2026-11-23 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-11-23 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-11-23 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-11-23 |
| cheap | gemini-4-hydrogen-high | 5 | - | 2026-11-23 |
| cheap | gemini-4-hydrogen-medium | 6 | - | 2026-11-23 |
| biology | claude-opus-5-5 | 1 | - | 2026-11-23 |
| biology | gpt-6.2-astra | 2 | - | 2026-11-23 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-11-23 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-11-23 |
| biology | gemini-4-neon-high | 5 | - | 2026-11-23 |
| biology | gemini-4-neon-medium | 6 | - | 2026-11-23 |
| batch | gpt-6.2-sol | 1 | - | 2026-11-23 |
| batch | gpt-6.2-astra | 2 | - | 2026-11-23 |
| batch | gemini-4-hydrogen-medium | 3 | - | 2026-11-23 |
| batch | claude-sonnet-5-5 | 4 | - | 2026-11-23 |
| batch | gemini-3.8-flash-high | 5 | - | 2026-11-23 |
| batch | gemini-3.8-flash-medium | 6 | - | 2026-11-23 |
| batch | gemini-4-hydrogen-high | 7 | - | 2026-11-23 |
| batch | gemini-4-argon-medium | - | - | 2026-11-23 |
| batch | gpt-6.1-sol | - | - | 2026-11-23 |
| writing | claude-opus-5-5 | 1 | - | 2026-11-23 |
| ideation | claude-fable-5-2 | 1 | - | 2026-11-23 |
| ideation | gpt-6.2-astra | 2 | - | 2026-11-23 |
| ideation | claude-opus-5-5 | 3 | - | 2026-11-23 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-11-23 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-11-23 |
| ideation | gemini-4-neon-high | 6 | - | 2026-11-23 |
| ideation | gemini-4-neon-medium | 7 | - | 2026-11-23 |
| design | claude-opus-5-5 | 1 | - | 2026-11-23 |
| design | claude-fable-5-2 | 2 | - | 2026-11-23 |
| design | gemini-3.8-flash-high | 3 | - | 2026-11-23 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-11-23 |
| design | gemini-4-neon-high | 5 | - | 2026-11-23 |
| design | gemini-4-neon-medium | 6 | - | 2026-11-23 |
| judge | claude-opus-5-5 | 1 | - | 2026-11-23 |
| judge | gpt-6.2-astra | 2 | - | 2026-11-23 |
| judge | claude-fable-5-2 | 3 | - | 2026-11-23 |
| judge | gpt-6.2-sol | 4 | - | 2026-11-23 |
| judge | gemini-3.8-flash-high | 5 | - | 2026-11-23 |
| judge | gemini-3.8-flash-medium | 6 | - | 2026-11-23 |
| judge | gemini-4-neon-high | 7 | - | 2026-11-23 |
| judge | gemini-4-neon-medium | 8 | - | 2026-11-23 |
| taste | claude-opus-5-5 | 1 | - | 2026-11-24 |
| taste | claude-fable-5-2 | 2 | - | 2026-11-24 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-11-24 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-11-24 |
| taste | gemini-4-neon-high | 5 | - | 2026-11-24 |
| taste | gemini-4-neon-medium | 6 | - | 2026-11-24 |
| review | gpt-6.2-astra | 1 | - | 2026-11-24 |
| review | claude-sonnet-5-5 | 2 | - | 2026-11-24 |
| review | claude-opus-5-5 | 3 | - | 2026-11-24 |
| review | claude-fable-5-2 | 4 | - | 2026-11-24 |
| review | gpt-6.2-sol | 5 | - | 2026-11-24 |
| review | gemini-3.8-flash-high | 6 | - | 2026-11-24 |
| review | gemini-3.8-flash-medium | 7 | - | 2026-11-24 |
| review | gemini-4-neon-high | 8 | - | 2026-11-24 |
| review | gemini-4-neon-medium | 9 | - | 2026-11-24 |
| review | gemini-4-hydrogen-medium | 10 | - | 2026-11-24 |
| review | gpt-5.6-sol | 11 | - | 2026-11-24 |
| review | gemini-3.8-flash-low | - | - | 2026-11-24 |
| review | gemini-4-argon-low | - | - | 2026-11-24 |
| review | gemini-4-argon-medium | - | - | 2026-11-24 |
| review | google/gemini-4-argon | - | - | 2026-11-24 |
| review | google/gemini-4-hydrogen | - | - | 2026-11-24 |
| review | google/gemini-4-neon | - | - | 2026-11-24 |
| review | gpt-6.1-sol | - | - | 2026-11-24 |
| review | moonshotai/kimi-k3.1-pro | - | - | 2026-11-24 |
| mechanical | gpt-6.2-sol | 1 | - | 2026-11-24 |
| mechanical | claude-sonnet-5-5 | 2 | - | 2026-11-24 |
| mechanical | gemini-3.8-flash-high | 3 | - | 2026-11-24 |
| mechanical | gemini-3.8-flash-medium | 4 | - | 2026-11-24 |
| mechanical | gemini-4-hydrogen-high | 5 | - | 2026-11-24 |
| mechanical | gemini-4-hydrogen-medium | 6 | - | 2026-11-24 |
| mechanical | claude-opus-5-5 | 7 | - | 2026-11-24 |
| mechanical | claude-fable-5-1 | - | - | 2026-11-24 |
| mechanical | claude-fable-5-2 | - | - | 2026-11-24 |
| mechanical | google/gemini-4-argon | - | - | 2026-11-24 |
| mechanical | google/gemini-4-carbon | - | - | 2026-11-24 |
| mechanical | google/gemini-4-hydrogen | - | - | 2026-11-24 |
| mechanical | google/gemini-4-neon | - | - | 2026-11-24 |
| mechanical | gpt-6.1-sol | - | - | 2026-11-24 |
| mechanical | gpt-6.2-astra | - | - | 2026-11-24 |
| mechanical | moonshotai/kimi-k3.1-pro | - | - | 2026-11-24 |
| mechanical | x-ai/grok-4.6 | - | - | 2026-11-24 |
| mechanical | z-ai/glm-5.3-flash | - | - | 2026-11-24 |
| builder | claude-opus-5-5 | 1 | - | 2026-11-24 |
| builder | gemini-4-neon-medium | 2 | - | 2026-11-24 |
| builder | gemini-4-neon-high | 3 | - | 2026-11-24 |
| builder | gpt-6.2-sol | 4 | - | 2026-11-24 |
| builder | gemini-3.8-flash-high | 5 | - | 2026-11-24 |
| builder | gemini-3.8-flash-medium | 6 | - | 2026-11-24 |
| builder | claude-sonnet-5-5 | 7 | - | 2026-11-24 |
| builder | gpt-6.2-astra | 8 | - | 2026-11-24 |
| builder | claude-fable-5-1 | 9 | - | 2026-11-24 |
| builder | claude-fable-5-2 | 10 | - | 2026-11-24 |
| builder | gemini-4-argon-medium | - | - | 2026-11-24 |
| builder | gemini-4-hydrogen-low | - | - | 2026-11-24 |
| builder | google/gemini-4-argon | - | - | 2026-11-24 |
| builder | google/gemini-4-carbon | - | - | 2026-11-24 |
| builder | google/gemini-4-hydrogen | - | - | 2026-11-24 |
| builder | google/gemini-4-neon | - | - | 2026-11-24 |
| builder | gpt-6-astra | - | - | 2026-11-24 |
| builder | gpt-6.1-sol | - | - | 2026-11-24 |
| builder | moonshotai/kimi-k3.1-pro | - | - | 2026-11-24 |
| cheap | gpt-6-luna | 1 | - | 2026-11-24 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-11-24 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-11-24 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-11-24 |
| cheap | gemini-4-hydrogen-high | 5 | - | 2026-11-24 |
| cheap | gemini-4-hydrogen-medium | 6 | - | 2026-11-24 |
| biology | claude-opus-5-5 | 1 | - | 2026-11-24 |
| biology | gpt-6.2-astra | 2 | - | 2026-11-24 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-11-24 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-11-24 |
| biology | gemini-4-neon-high | 5 | - | 2026-11-24 |
| biology | gemini-4-neon-medium | 6 | - | 2026-11-24 |
| batch | gpt-6.2-sol | 1 | - | 2026-11-24 |
| batch | gpt-6.2-astra | 2 | - | 2026-11-24 |
| batch | gemini-4-hydrogen-medium | 3 | - | 2026-11-24 |
| batch | gemini-4-hydrogen-high | 4 | - | 2026-11-24 |
| batch | claude-sonnet-5-5 | 5 | - | 2026-11-24 |
| batch | gemini-3.8-flash-high | 6 | - | 2026-11-24 |
| batch | gemini-3.8-flash-medium | 7 | - | 2026-11-24 |
| batch | gemini-4-argon-medium | - | - | 2026-11-24 |
| batch | gpt-6.1-sol | - | - | 2026-11-24 |
| writing | claude-opus-5-5 | 1 | - | 2026-11-24 |
| ideation | claude-fable-5-2 | 1 | - | 2026-11-24 |
| ideation | gpt-6.2-astra | 2 | - | 2026-11-24 |
| ideation | claude-opus-5-5 | 3 | - | 2026-11-24 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-11-24 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-11-24 |
| ideation | gemini-4-neon-high | 6 | - | 2026-11-24 |
| ideation | gemini-4-neon-medium | 7 | - | 2026-11-24 |
| design | claude-opus-5-5 | 1 | - | 2026-11-24 |
| design | claude-fable-5-2 | 2 | - | 2026-11-24 |
| design | gemini-3.8-flash-high | 3 | - | 2026-11-24 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-11-24 |
| design | gemini-4-neon-high | 5 | - | 2026-11-24 |
| design | gemini-4-neon-medium | 6 | - | 2026-11-24 |
| judge | claude-opus-5-5 | 1 | - | 2026-11-24 |
| judge | gpt-6.2-astra | 2 | - | 2026-11-24 |
| judge | claude-fable-5-2 | 3 | - | 2026-11-24 |
| judge | gpt-6.2-sol | 4 | - | 2026-11-24 |
| judge | gemini-3.8-flash-high | 5 | - | 2026-11-24 |
| judge | gemini-3.8-flash-medium | 6 | - | 2026-11-24 |
| judge | gemini-4-neon-high | 7 | - | 2026-11-24 |
| judge | gemini-4-neon-medium | 8 | - | 2026-11-24 |
| taste | claude-opus-5-5 | 1 | - | 2026-11-25 |
| taste | claude-fable-5-2 | 2 | - | 2026-11-25 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-11-25 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-11-25 |
| taste | gemini-4-neon-high | 5 | - | 2026-11-25 |
| taste | gemini-4-neon-medium | 6 | - | 2026-11-25 |
| review | gpt-6.2-astra | 1 | - | 2026-11-25 |
| review | claude-sonnet-5-5 | 2 | - | 2026-11-25 |
| review | claude-opus-5-5 | 3 | - | 2026-11-25 |
| review | claude-fable-5-2 | 4 | - | 2026-11-25 |
| review | gpt-6.2-sol | 5 | - | 2026-11-25 |
| review | gemini-3.8-flash-high | 6 | - | 2026-11-25 |
| review | gemini-3.8-flash-medium | 7 | - | 2026-11-25 |
| review | gemini-4-neon-high | 8 | - | 2026-11-25 |
| review | gemini-4-neon-medium | 9 | - | 2026-11-25 |
| review | gemini-4-hydrogen-medium | 10 | - | 2026-11-25 |
| review | gpt-5.6-sol | 11 | - | 2026-11-25 |
| review | gemini-3.8-flash-low | - | - | 2026-11-25 |
| review | gemini-4-argon-low | - | - | 2026-11-25 |
| review | gemini-4-argon-medium | - | - | 2026-11-25 |
| review | google/gemini-4-argon | - | - | 2026-11-25 |
| review | google/gemini-4-hydrogen | - | - | 2026-11-25 |
| review | google/gemini-4-neon | - | - | 2026-11-25 |
| review | gpt-6.1-sol | - | - | 2026-11-25 |
| review | moonshotai/kimi-k3.1-pro | - | - | 2026-11-25 |
| mechanical | gpt-6.2-sol | 1 | - | 2026-11-25 |
| mechanical | claude-sonnet-5-5 | 2 | - | 2026-11-25 |
| mechanical | gemini-3.8-flash-high | 3 | - | 2026-11-25 |
| mechanical | gemini-3.8-flash-medium | 4 | - | 2026-11-25 |
| mechanical | gemini-4-hydrogen-high | 5 | - | 2026-11-25 |
| mechanical | gemini-4-hydrogen-medium | 6 | - | 2026-11-25 |
| mechanical | claude-opus-5-5 | 7 | - | 2026-11-25 |
| mechanical | claude-fable-5-1 | - | - | 2026-11-25 |
| mechanical | claude-fable-5-2 | - | - | 2026-11-25 |
| mechanical | google/gemini-4-argon | - | - | 2026-11-25 |
| mechanical | google/gemini-4-carbon | - | - | 2026-11-25 |
| mechanical | google/gemini-4-hydrogen | - | - | 2026-11-25 |
| mechanical | google/gemini-4-neon | - | - | 2026-11-25 |
| mechanical | gpt-6.1-sol | - | - | 2026-11-25 |
| mechanical | gpt-6.2-astra | - | - | 2026-11-25 |
| mechanical | moonshotai/kimi-k3.1-pro | - | - | 2026-11-25 |
| mechanical | x-ai/grok-4.6 | - | - | 2026-11-25 |
| mechanical | z-ai/glm-5.3-flash | - | - | 2026-11-25 |
| builder | claude-opus-5-5 | 1 | - | 2026-11-25 |
| builder | gemini-4-neon-medium | 2 | - | 2026-11-25 |
| builder | gpt-6.2-sol | 3 | - | 2026-11-25 |
| builder | gemini-4-neon-high | 4 | - | 2026-11-25 |
| builder | gemini-3.8-flash-high | 5 | - | 2026-11-25 |
| builder | gemini-3.8-flash-medium | 6 | - | 2026-11-25 |
| builder | claude-sonnet-5-5 | 7 | - | 2026-11-25 |
| builder | gpt-6.2-astra | 8 | - | 2026-11-25 |
| builder | claude-fable-5-1 | 9 | - | 2026-11-25 |
| builder | claude-fable-5-2 | 10 | - | 2026-11-25 |
| builder | gemini-4-argon-medium | - | - | 2026-11-25 |
| builder | gemini-4-hydrogen-low | - | - | 2026-11-25 |
| builder | google/gemini-4-argon | - | - | 2026-11-25 |
| builder | google/gemini-4-carbon | - | - | 2026-11-25 |
| builder | google/gemini-4-hydrogen | - | - | 2026-11-25 |
| builder | google/gemini-4-neon | - | - | 2026-11-25 |
| builder | gpt-6-astra | - | - | 2026-11-25 |
| builder | gpt-6.1-sol | - | - | 2026-11-25 |
| builder | moonshotai/kimi-k3.1-pro | - | - | 2026-11-25 |
| cheap | gpt-6-luna | 1 | - | 2026-11-25 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-11-25 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-11-25 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-11-25 |
| cheap | gemini-4-hydrogen-high | 5 | - | 2026-11-25 |
| cheap | gemini-4-hydrogen-medium | 6 | - | 2026-11-25 |
| biology | claude-opus-5-5 | 1 | - | 2026-11-25 |
| biology | gpt-6.2-astra | 2 | - | 2026-11-25 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-11-25 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-11-25 |
| biology | gemini-4-neon-high | 5 | - | 2026-11-25 |
| biology | gemini-4-neon-medium | 6 | - | 2026-11-25 |
| batch | gpt-6.2-sol | 1 | - | 2026-11-25 |
| batch | gpt-6.2-astra | 2 | - | 2026-11-25 |
| batch | gemini-4-hydrogen-medium | 3 | - | 2026-11-25 |
| batch | gemini-4-hydrogen-high | 4 | - | 2026-11-25 |
| batch | claude-sonnet-5-5 | 5 | - | 2026-11-25 |
| batch | gemini-3.8-flash-high | 6 | - | 2026-11-25 |
| batch | gemini-3.8-flash-medium | 7 | - | 2026-11-25 |
| batch | gemini-4-argon-medium | - | - | 2026-11-25 |
| batch | gpt-6.1-sol | - | - | 2026-11-25 |
| writing | claude-opus-5-5 | 1 | - | 2026-11-25 |
| ideation | claude-fable-5-2 | 1 | - | 2026-11-25 |
| ideation | gpt-6.2-astra | 2 | - | 2026-11-25 |
| ideation | claude-opus-5-5 | 3 | - | 2026-11-25 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-11-25 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-11-25 |
| ideation | gemini-4-neon-high | 6 | - | 2026-11-25 |
| ideation | gemini-4-neon-medium | 7 | - | 2026-11-25 |
| design | claude-opus-5-5 | 1 | - | 2026-11-25 |
| design | claude-fable-5-2 | 2 | - | 2026-11-25 |
| design | gemini-3.8-flash-high | 3 | - | 2026-11-25 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-11-25 |
| design | gemini-4-neon-high | 5 | - | 2026-11-25 |
| design | gemini-4-neon-medium | 6 | - | 2026-11-25 |
| judge | claude-opus-5-5 | 1 | - | 2026-11-25 |
| judge | gpt-6.2-astra | 2 | - | 2026-11-25 |
| judge | claude-fable-5-2 | 3 | - | 2026-11-25 |
| judge | gpt-6.2-sol | 4 | - | 2026-11-25 |
| judge | gemini-3.8-flash-high | 5 | - | 2026-11-25 |
| judge | gemini-3.8-flash-medium | 6 | - | 2026-11-25 |
| judge | gemini-4-neon-high | 7 | - | 2026-11-25 |
| judge | gemini-4-neon-medium | 8 | - | 2026-11-25 |
| taste | claude-opus-5-5 | 1 | - | 2026-11-26 |
| taste | claude-fable-5-2 | 2 | - | 2026-11-26 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-11-26 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-11-26 |
| taste | gemini-4-neon-high | 5 | - | 2026-11-26 |
| taste | gemini-4-neon-medium | 6 | - | 2026-11-26 |
| review | gpt-6.2-astra | 1 | - | 2026-11-26 |
| review | gemini-4-neon-high | 2 | - | 2026-11-26 |
| review | claude-sonnet-5-5 | 3 | - | 2026-11-26 |
| review | claude-opus-5-5 | 4 | - | 2026-11-26 |
| review | claude-fable-5-2 | 5 | - | 2026-11-26 |
| review | gpt-6.2-sol | 6 | - | 2026-11-26 |
| review | gemini-3.8-flash-high | 7 | - | 2026-11-26 |
| review | gemini-3.8-flash-medium | 8 | - | 2026-11-26 |
| review | gemini-4-neon-medium | 9 | - | 2026-11-26 |
| review | gemini-4-hydrogen-medium | 10 | - | 2026-11-26 |
| review | gemini-4-carbon-high | 11 | - | 2026-11-26 |
| review | claude-fable-5-1 | 12 | - | 2026-11-26 |
| review | gpt-5.6-sol | 13 | - | 2026-11-26 |
| review | gemini-3.8-flash-low | - | - | 2026-11-26 |
| review | gemini-4-argon-low | - | - | 2026-11-26 |
| review | gemini-4-argon-medium | - | - | 2026-11-26 |
| review | google/gemini-4-argon | - | - | 2026-11-26 |
| review | google/gemini-4-hydrogen | - | - | 2026-11-26 |
| review | google/gemini-4-neon | - | - | 2026-11-26 |
| review | gpt-6.1-sol | - | - | 2026-11-26 |
| review | moonshotai/kimi-k3.1-pro | - | - | 2026-11-26 |
| mechanical | gpt-6.2-sol | 1 | - | 2026-11-26 |
| mechanical | claude-sonnet-5-5 | 2 | - | 2026-11-26 |
| mechanical | gemini-3.8-flash-high | 3 | - | 2026-11-26 |
| mechanical | gemini-3.8-flash-medium | 4 | - | 2026-11-26 |
| mechanical | gemini-4-hydrogen-high | 5 | - | 2026-11-26 |
| mechanical | gemini-4-hydrogen-medium | 6 | - | 2026-11-26 |
| mechanical | claude-opus-5-5 | 7 | - | 2026-11-26 |
| mechanical | claude-fable-5-1 | - | - | 2026-11-26 |
| mechanical | claude-fable-5-2 | - | - | 2026-11-26 |
| mechanical | google/gemini-4-argon | - | - | 2026-11-26 |
| mechanical | google/gemini-4-carbon | - | - | 2026-11-26 |
| mechanical | google/gemini-4-hydrogen | - | - | 2026-11-26 |
| mechanical | google/gemini-4-neon | - | - | 2026-11-26 |
| mechanical | gpt-6.1-sol | - | - | 2026-11-26 |
| mechanical | gpt-6.2-astra | - | - | 2026-11-26 |
| mechanical | moonshotai/kimi-k3.1-pro | - | - | 2026-11-26 |
| mechanical | x-ai/grok-4.6 | - | - | 2026-11-26 |
| mechanical | x-ai/grok-4.7 | - | - | 2026-11-26 |
| mechanical | z-ai/glm-5.3-flash | - | - | 2026-11-26 |
| builder | claude-opus-5-5 | 1 | - | 2026-11-26 |
| builder | gemini-4-neon-high | 2 | - | 2026-11-26 |
| builder | gemini-4-neon-medium | 3 | - | 2026-11-26 |
| builder | gpt-6.2-sol | 4 | - | 2026-11-26 |
| builder | gemini-3.8-flash-high | 5 | - | 2026-11-26 |
| builder | gemini-3.8-flash-medium | 6 | - | 2026-11-26 |
| builder | claude-sonnet-5-5 | 7 | - | 2026-11-26 |
| builder | gpt-6.2-astra | 8 | - | 2026-11-26 |
| builder | claude-fable-5-1 | 9 | - | 2026-11-26 |
| builder | claude-fable-5-2 | 10 | - | 2026-11-26 |
| builder | gemini-4-argon-medium | - | - | 2026-11-26 |
| builder | gemini-4-hydrogen-low | - | - | 2026-11-26 |
| builder | google/gemini-4-argon | - | - | 2026-11-26 |
| builder | google/gemini-4-carbon | - | - | 2026-11-26 |
| builder | google/gemini-4-hydrogen | - | - | 2026-11-26 |
| builder | google/gemini-4-neon | - | - | 2026-11-26 |
| builder | gpt-6-astra | - | - | 2026-11-26 |
| builder | gpt-6.1-sol | - | - | 2026-11-26 |
| builder | moonshotai/kimi-k3.1-pro | - | - | 2026-11-26 |
| builder | x-ai/grok-4.7 | - | - | 2026-11-26 |
| cheap | gpt-6-luna | 1 | - | 2026-11-26 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-11-26 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-11-26 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-11-26 |
| cheap | gemini-4-hydrogen-high | 5 | - | 2026-11-26 |
| cheap | gemini-4-hydrogen-medium | 6 | - | 2026-11-26 |
| biology | claude-opus-5-5 | 1 | - | 2026-11-26 |
| biology | gpt-6.2-astra | 2 | - | 2026-11-26 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-11-26 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-11-26 |
| biology | gemini-4-neon-high | 5 | - | 2026-11-26 |
| biology | gemini-4-neon-medium | 6 | - | 2026-11-26 |
| batch | gpt-6.2-astra | 1 | - | 2026-11-26 |
| batch | gemini-4-carbon-high | 2 | - | 2026-11-26 |
| batch | gpt-6.2-sol | 3 | - | 2026-11-26 |
| batch | gemini-4-hydrogen-medium | 4 | - | 2026-11-26 |
| batch | gemini-4-hydrogen-high | 5 | - | 2026-11-26 |
| batch | claude-sonnet-5-5 | 6 | - | 2026-11-26 |
| batch | gemini-3.8-flash-high | 7 | - | 2026-11-26 |
| batch | gemini-3.8-flash-medium | 8 | - | 2026-11-26 |
| batch | gemini-4-argon-medium | - | - | 2026-11-26 |
| batch | gpt-6.1-sol | - | - | 2026-11-26 |
| writing | claude-opus-5-5 | 1 | - | 2026-11-26 |
| ideation | claude-fable-5-2 | 1 | - | 2026-11-26 |
| ideation | gpt-6.2-astra | 2 | - | 2026-11-26 |
| ideation | claude-opus-5-5 | 3 | - | 2026-11-26 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-11-26 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-11-26 |
| ideation | gemini-4-neon-high | 6 | - | 2026-11-26 |
| ideation | gemini-4-neon-medium | 7 | - | 2026-11-26 |
| design | claude-opus-5-5 | 1 | - | 2026-11-26 |
| design | claude-fable-5-2 | 2 | - | 2026-11-26 |
| design | gemini-3.8-flash-high | 3 | - | 2026-11-26 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-11-26 |
| design | gemini-4-neon-high | 5 | - | 2026-11-26 |
| design | gemini-4-neon-medium | 6 | - | 2026-11-26 |
| design | gpt-6.2-sol | 7 | - | 2026-11-26 |
| design | gpt-6.2-astra | 8 | - | 2026-11-26 |
| judge | claude-opus-5-5 | 1 | - | 2026-11-26 |
| judge | gpt-6.2-astra | 2 | - | 2026-11-26 |
| judge | claude-fable-5-2 | 3 | - | 2026-11-26 |
| judge | gpt-6.2-sol | 4 | - | 2026-11-26 |
| judge | gemini-3.8-flash-high | 5 | - | 2026-11-26 |
| judge | gemini-3.8-flash-medium | 6 | - | 2026-11-26 |
| judge | gemini-4-neon-high | 7 | - | 2026-11-26 |
| judge | gemini-4-neon-medium | 8 | - | 2026-11-26 |
| taste | claude-opus-5-5 | 1 | - | 2026-11-27 |
| taste | claude-fable-5-2 | 2 | - | 2026-11-27 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-11-27 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-11-27 |
| taste | gemini-4-neon-high | 5 | - | 2026-11-27 |
| taste | gemini-4-neon-medium | 6 | - | 2026-11-27 |
| review | gpt-6.2-astra | 1 | - | 2026-11-27 |
| review | gemini-4-neon-high | 2 | - | 2026-11-27 |
| review | claude-opus-5-5 | 3 | - | 2026-11-27 |
| review | claude-sonnet-5-5 | 4 | - | 2026-11-27 |
| review | gemini-4-carbon-high | 5 | - | 2026-11-27 |
| review | claude-fable-5-2 | 6 | - | 2026-11-27 |
| review | gpt-6.2-sol | 7 | - | 2026-11-27 |
| review | gemini-3.8-flash-high | 8 | - | 2026-11-27 |
| review | gemini-3.8-flash-medium | 9 | - | 2026-11-27 |
| review | gemini-4-neon-medium | 10 | - | 2026-11-27 |
| review | gemini-4-hydrogen-medium | 11 | - | 2026-11-27 |
| review | claude-fable-5-1 | 12 | - | 2026-11-27 |
| review | gpt-5.6-sol | 13 | - | 2026-11-27 |
| mechanical | gpt-6.2-sol | 1 | - | 2026-11-27 |
| mechanical | claude-sonnet-5-5 | 2 | - | 2026-11-27 |
| mechanical | gemini-3.8-flash-high | 3 | - | 2026-11-27 |
| mechanical | gemini-3.8-flash-medium | 4 | - | 2026-11-27 |
| mechanical | gemini-4-hydrogen-high | 5 | - | 2026-11-27 |
| mechanical | gemini-4-hydrogen-medium | 6 | - | 2026-11-27 |
| mechanical | claude-opus-5-5 | 7 | - | 2026-11-27 |
| mechanical | gemini-4-neon-high | 8 | - | 2026-11-27 |
| builder | claude-opus-5-5 | 1 | - | 2026-11-27 |
| builder | gemini-4-neon-high | 2 | - | 2026-11-27 |
| builder | gpt-6.2-sol | 3 | - | 2026-11-27 |
| builder | gemini-4-neon-medium | 4 | - | 2026-11-27 |
| builder | gemini-3.8-flash-high | 5 | - | 2026-11-27 |
| builder | gemini-3.8-flash-medium | 6 | - | 2026-11-27 |
| builder | claude-sonnet-5-5 | 7 | - | 2026-11-27 |
| builder | gpt-6.2-astra | 8 | - | 2026-11-27 |
| builder | claude-fable-5-1 | 9 | - | 2026-11-27 |
| builder | claude-fable-5-2 | 10 | - | 2026-11-27 |
| cheap | gpt-6-luna | 1 | - | 2026-11-27 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-11-27 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-11-27 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-11-27 |
| cheap | gemini-4-hydrogen-high | 5 | - | 2026-11-27 |
| cheap | gemini-4-hydrogen-medium | 6 | - | 2026-11-27 |
| biology | claude-opus-5-5 | 1 | - | 2026-11-27 |
| biology | gpt-6.2-astra | 2 | - | 2026-11-27 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-11-27 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-11-27 |
| biology | gemini-4-neon-high | 5 | - | 2026-11-27 |
| biology | gemini-4-neon-medium | 6 | - | 2026-11-27 |
| batch | gemini-4-neon-high | 1 | - | 2026-11-27 |
| batch | gpt-6.2-astra | 2 | - | 2026-11-27 |
| batch | gpt-6.2-sol | 3 | - | 2026-11-27 |
| batch | gemini-4-carbon-high | 4 | - | 2026-11-27 |
| batch | gemini-4-hydrogen-medium | 5 | - | 2026-11-27 |
| batch | gemini-4-hydrogen-high | 6 | - | 2026-11-27 |
| batch | claude-sonnet-5-5 | 7 | - | 2026-11-27 |
| batch | gemini-3.8-flash-high | 8 | - | 2026-11-27 |
| batch | gemini-3.8-flash-medium | 9 | - | 2026-11-27 |
| writing | claude-opus-5-5 | 1 | - | 2026-11-27 |
| ideation | claude-fable-5-2 | 1 | - | 2026-11-27 |
| ideation | gpt-6.2-astra | 2 | - | 2026-11-27 |
| ideation | claude-opus-5-5 | 3 | - | 2026-11-27 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-11-27 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-11-27 |
| ideation | gemini-4-neon-high | 6 | - | 2026-11-27 |
| ideation | gemini-4-neon-medium | 7 | - | 2026-11-27 |
| design | claude-opus-5-5 | 1 | - | 2026-11-27 |
| design | claude-fable-5-2 | 2 | - | 2026-11-27 |
| design | gemini-3.8-flash-high | 3 | - | 2026-11-27 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-11-27 |
| design | gemini-4-neon-high | 5 | - | 2026-11-27 |
| design | gemini-4-neon-medium | 6 | - | 2026-11-27 |
| design | gpt-6.2-astra | 7 | - | 2026-11-27 |
| design | gpt-6.2-sol | 8 | - | 2026-11-27 |
| judge | gpt-6.2-astra | 1 | - | 2026-11-27 |
| judge | claude-opus-5-5 | 2 | - | 2026-11-27 |
| judge | claude-fable-5-2 | 3 | - | 2026-11-27 |
| judge | gpt-6.2-sol | 4 | - | 2026-11-27 |
| judge | gemini-3.8-flash-high | 5 | - | 2026-11-27 |
| judge | gemini-3.8-flash-medium | 6 | - | 2026-11-27 |
| judge | gemini-4-neon-high | 7 | - | 2026-11-27 |
| judge | gemini-4-neon-medium | 8 | - | 2026-11-27 |
| taste | claude-opus-5-5 | 1 | - | 2026-11-28 |
| taste | claude-fable-5-2 | 2 | - | 2026-11-28 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-11-28 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-11-28 |
| taste | gemini-4-neon-high | 5 | - | 2026-11-28 |
| taste | gemini-4-neon-medium | 6 | - | 2026-11-28 |
| review | gpt-6.2-astra | 1 | - | 2026-11-28 |
| review | claude-opus-5-5 | 2 | - | 2026-11-28 |
| review | gemini-4-neon-high | 3 | - | 2026-11-28 |
| review | claude-sonnet-5-5 | 4 | - | 2026-11-28 |
| review | gemini-4-carbon-high | 5 | - | 2026-11-28 |
| review | claude-fable-5-2 | 6 | - | 2026-11-28 |
| review | gpt-6.2-sol | 7 | - | 2026-11-28 |
| review | gemini-3.8-flash-high | 8 | - | 2026-11-28 |
| review | gemini-3.8-flash-medium | 9 | - | 2026-11-28 |
| review | gemini-4-neon-medium | 10 | - | 2026-11-28 |
| review | gemini-4-hydrogen-medium | 11 | - | 2026-11-28 |
| review | claude-fable-5-1 | 12 | - | 2026-11-28 |
| review | gpt-5.6-sol | 13 | - | 2026-11-28 |
| mechanical | gpt-6.2-sol | 1 | - | 2026-11-28 |
| mechanical | claude-sonnet-5-5 | 2 | - | 2026-11-28 |
| mechanical | gemini-3.8-flash-high | 3 | - | 2026-11-28 |
| mechanical | gemini-3.8-flash-medium | 4 | - | 2026-11-28 |
| mechanical | gemini-4-hydrogen-high | 5 | - | 2026-11-28 |
| mechanical | gemini-4-hydrogen-medium | 6 | - | 2026-11-28 |
| mechanical | claude-opus-5-5 | 7 | - | 2026-11-28 |
| mechanical | gemini-4-neon-high | 8 | - | 2026-11-28 |
| builder | claude-opus-5-5 | 1 | - | 2026-11-28 |
| builder | gemini-4-neon-high | 2 | - | 2026-11-28 |
| builder | gpt-6.2-sol | 3 | - | 2026-11-28 |
| builder | gemini-4-neon-medium | 4 | - | 2026-11-28 |
| builder | claude-sonnet-5-5 | 5 | - | 2026-11-28 |
| builder | gemini-3.8-flash-high | 6 | - | 2026-11-28 |
| builder | gemini-3.8-flash-medium | 7 | - | 2026-11-28 |
| builder | gpt-6.2-astra | 8 | - | 2026-11-28 |
| builder | claude-fable-5-1 | 9 | - | 2026-11-28 |
| builder | claude-fable-5-2 | 10 | - | 2026-11-28 |
| cheap | gpt-6-luna | 1 | - | 2026-11-28 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-11-28 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-11-28 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-11-28 |
| cheap | gemini-4-hydrogen-high | 5 | - | 2026-11-28 |
| cheap | gemini-4-hydrogen-medium | 6 | - | 2026-11-28 |
| biology | claude-opus-5-5 | 1 | - | 2026-11-28 |
| biology | gpt-6.2-astra | 2 | - | 2026-11-28 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-11-28 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-11-28 |
| biology | gemini-4-neon-high | 5 | - | 2026-11-28 |
| biology | gemini-4-neon-medium | 6 | - | 2026-11-28 |
| batch | gemini-4-neon-high | 1 | - | 2026-11-28 |
| batch | gpt-6.2-astra | 2 | - | 2026-11-28 |
| batch | gpt-6.2-sol | 3 | - | 2026-11-28 |
| batch | gemini-4-carbon-high | 4 | - | 2026-11-28 |
| batch | gemini-4-hydrogen-medium | 5 | - | 2026-11-28 |
| batch | gemini-4-hydrogen-high | 6 | - | 2026-11-28 |
| batch | claude-sonnet-5-5 | 7 | - | 2026-11-28 |
| batch | gemini-3.8-flash-high | 8 | - | 2026-11-28 |
| batch | gemini-3.8-flash-medium | 9 | - | 2026-11-28 |
| writing | claude-opus-5-5 | 1 | - | 2026-11-28 |
| ideation | claude-fable-5-2 | 1 | - | 2026-11-28 |
| ideation | gpt-6.2-astra | 2 | - | 2026-11-28 |
| ideation | claude-opus-5-5 | 3 | - | 2026-11-28 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-11-28 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-11-28 |
| ideation | gemini-4-neon-high | 6 | - | 2026-11-28 |
| ideation | gemini-4-neon-medium | 7 | - | 2026-11-28 |
| design | claude-opus-5-5 | 1 | - | 2026-11-28 |
| design | claude-fable-5-2 | 2 | - | 2026-11-28 |
| design | gemini-3.8-flash-high | 3 | - | 2026-11-28 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-11-28 |
| design | gemini-4-neon-high | 5 | - | 2026-11-28 |
| design | gemini-4-neon-medium | 6 | - | 2026-11-28 |
| design | gpt-6.2-astra | 7 | - | 2026-11-28 |
| design | gpt-6.2-sol | 8 | - | 2026-11-28 |
| judge | gpt-6.2-astra | 1 | - | 2026-11-28 |
| judge | claude-opus-5-5 | 2 | - | 2026-11-28 |
| judge | claude-fable-5-2 | 3 | - | 2026-11-28 |
| judge | gpt-6.2-sol | 4 | - | 2026-11-28 |
| judge | gemini-3.8-flash-high | 5 | - | 2026-11-28 |
| judge | gemini-3.8-flash-medium | 6 | - | 2026-11-28 |
| judge | gemini-4-neon-high | 7 | - | 2026-11-28 |
| judge | gemini-4-neon-medium | 8 | - | 2026-11-28 |
| taste | claude-opus-5-5 | 1 | - | 2026-12-06 |
| taste | claude-fable-5-2 | 2 | - | 2026-12-06 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-12-06 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-12-06 |
| taste | gemini-4-neon-high | 5 | - | 2026-12-06 |
| taste | gemini-4-neon-medium | 6 | - | 2026-12-06 |
| review | gpt-6.2-astra | 1 | - | 2026-12-06 |
| review | gemini-4-neon-high | 2 | - | 2026-12-06 |
| review | claude-opus-5-5 | 3 | 0.82% wk | 2026-12-06 |
| review | claude-sonnet-5-5 | 4 | - | 2026-12-06 |
| review | gemini-4-carbon-high | 5 | - | 2026-12-06 |
| review | claude-fable-5-2 | 6 | - | 2026-12-06 |
| review | gpt-6.2-sol | 7 | - | 2026-12-06 |
| review | gemini-3.8-flash-high | 8 | - | 2026-12-06 |
| review | gemini-3.8-flash-medium | 9 | - | 2026-12-06 |
| review | gemini-4-neon-medium | 10 | - | 2026-12-06 |
| review | gemini-4-hydrogen-medium | 11 | - | 2026-12-06 |
| review | claude-fable-5-1 | 12 | - | 2026-12-06 |
| review | gpt-5.6-sol | 13 | - | 2026-12-06 |
| mechanical | claude-haiku-5-5 | 1 | - | 2026-12-06 |
| mechanical | gpt-6.2-sol | 2 | - | 2026-12-06 |
| mechanical | claude-opus-5-5 | 3 | - | 2026-12-06 |
| mechanical | claude-sonnet-5-5 | 4 | - | 2026-12-06 |
| mechanical | gemini-3.8-flash-high | 5 | - | 2026-12-06 |
| mechanical | gemini-3.8-flash-medium | 6 | - | 2026-12-06 |
| mechanical | gemini-4-hydrogen-high | 7 | - | 2026-12-06 |
| mechanical | gemini-4-hydrogen-medium | 8 | - | 2026-12-06 |
| mechanical | gemini-4-neon-high | 9 | - | 2026-12-06 |
| builder | gemini-4-neon-high | 1 | - | 2026-12-06 |
| builder | claude-opus-5-5 | 2 | 1.73% wk | 2026-12-06 |
| builder | gpt-6.2-sol | 3 | - | 2026-12-06 |
| builder | gemini-4-neon-medium | 4 | - | 2026-12-06 |
| builder | claude-sonnet-5-5 | 5 | - | 2026-12-06 |
| builder | gemini-3.8-flash-high | 6 | - | 2026-12-06 |
| builder | gemini-3.8-flash-medium | 7 | - | 2026-12-06 |
| builder | gpt-6.2-astra | 8 | - | 2026-12-06 |
| builder | claude-fable-5-1 | 9 | - | 2026-12-06 |
| builder | claude-fable-5-2 | 10 | - | 2026-12-06 |
| cheap | gpt-6-luna | 1 | - | 2026-12-06 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-12-06 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-12-06 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-12-06 |
| cheap | gemini-4-hydrogen-high | 5 | - | 2026-12-06 |
| cheap | gemini-4-hydrogen-medium | 6 | - | 2026-12-06 |
| biology | claude-opus-5-5 | 1 | - | 2026-12-06 |
| biology | gpt-6.2-astra | 2 | - | 2026-12-06 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-12-06 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-12-06 |
| biology | gemini-4-neon-high | 5 | - | 2026-12-06 |
| biology | gemini-4-neon-medium | 6 | - | 2026-12-06 |
| batch | claude-opus-4-6 | 1 | - | 2026-12-06 |
| batch | gpt-6.2-astra | 2 | - | 2026-12-06 |
| batch | claude-opus-5-5 | 3 | - | 2026-12-06 |
| batch | gemini-4-neon-high | 4 | - | 2026-12-06 |
| batch | gemini-4-neon-medium | 5 | - | 2026-12-06 |
| batch | claude-haiku-5-5 | 6 | - | 2026-12-06 |
| batch | gpt-6.2-sol | 7 | - | 2026-12-06 |
| batch | claude-sonnet-5-5 | 8 | - | 2026-12-06 |
| batch | gemini-4-carbon-high | 9 | - | 2026-12-06 |
| batch | claude-fable-5-1 | 10 | - | 2026-12-06 |
| batch | claude-fable-5-2 | 11 | - | 2026-12-06 |
| batch | gemini-4-hydrogen-medium | 12 | - | 2026-12-06 |
| batch | gemini-4-hydrogen-high | 13 | - | 2026-12-06 |
| batch | gemini-3.8-flash-high | 14 | - | 2026-12-06 |
| batch | gemini-3.8-flash-medium | 15 | - | 2026-12-06 |
| batch | claude-opus-4-8 | 16 | - | 2026-12-06 |
| writing | claude-opus-5-5 | 1 | - | 2026-12-06 |
| ideation | claude-fable-5-2 | 1 | - | 2026-12-06 |
| ideation | gpt-6.2-astra | 2 | - | 2026-12-06 |
| ideation | claude-opus-5-5 | 3 | - | 2026-12-06 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-12-06 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-12-06 |
| ideation | gemini-4-neon-high | 6 | - | 2026-12-06 |
| ideation | gemini-4-neon-medium | 7 | - | 2026-12-06 |
| design | claude-opus-5-5 | 1 | - | 2026-12-06 |
| design | claude-fable-5-2 | 2 | - | 2026-12-06 |
| design | gemini-3.8-flash-high | 3 | - | 2026-12-06 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-12-06 |
| design | gemini-4-neon-high | 5 | - | 2026-12-06 |
| design | gemini-4-neon-medium | 6 | - | 2026-12-06 |
| design | gpt-6.2-sol | 7 | - | 2026-12-06 |
| design | gpt-6.2-astra | 8 | - | 2026-12-06 |
| judge | claude-opus-5-5 | 1 | - | 2026-12-06 |
| judge | gpt-6.2-astra | 2 | - | 2026-12-06 |
| judge | gemini-4-neon-medium | 3 | - | 2026-12-06 |
| judge | claude-fable-5-2 | 4 | - | 2026-12-06 |
| judge | gpt-6.2-sol | 5 | - | 2026-12-06 |
| judge | gemini-3.8-flash-high | 6 | - | 2026-12-06 |
| judge | gemini-3.8-flash-medium | 7 | - | 2026-12-06 |
| judge | gemini-4-neon-high | 8 | - | 2026-12-06 |
| taste | claude-opus-5-5 | 1 | - | 2026-12-07 |
| taste | claude-fable-5-2 | 2 | - | 2026-12-07 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-12-07 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-12-07 |
| taste | gemini-4-neon-high | 5 | - | 2026-12-07 |
| taste | gemini-4-neon-medium | 6 | - | 2026-12-07 |
| review | gpt-6.2-astra | 1 | - | 2026-12-07 |
| review | gemini-4-neon-high | 2 | - | 2026-12-07 |
| review | claude-opus-5-5 | 3 | 0.82% wk | 2026-12-07 |
| review | claude-sonnet-5-5 | 4 | - | 2026-12-07 |
| review | gemini-4-carbon-high | 5 | - | 2026-12-07 |
| review | claude-fable-5-2 | 6 | - | 2026-12-07 |
| review | gpt-6.2-sol | 7 | - | 2026-12-07 |
| review | gemini-3.8-flash-high | 8 | - | 2026-12-07 |
| review | gemini-3.8-flash-medium | 9 | - | 2026-12-07 |
| review | gemini-4-neon-medium | 10 | - | 2026-12-07 |
| review | gemini-4-hydrogen-medium | 11 | - | 2026-12-07 |
| review | claude-fable-5-1 | 12 | - | 2026-12-07 |
| review | gpt-5.6-sol | 13 | - | 2026-12-07 |
| mechanical | claude-haiku-5-5 | 1 | - | 2026-12-07 |
| mechanical | gpt-6.2-sol | 2 | - | 2026-12-07 |
| mechanical | claude-opus-5-5 | 3 | - | 2026-12-07 |
| mechanical | claude-sonnet-5-5 | 4 | - | 2026-12-07 |
| mechanical | gemini-3.8-flash-high | 5 | - | 2026-12-07 |
| mechanical | gemini-3.8-flash-medium | 6 | - | 2026-12-07 |
| mechanical | gemini-4-hydrogen-high | 7 | - | 2026-12-07 |
| mechanical | gemini-4-hydrogen-medium | 8 | - | 2026-12-07 |
| mechanical | gemini-4-neon-high | 9 | - | 2026-12-07 |
| builder | gemini-4-neon-high | 1 | - | 2026-12-07 |
| builder | claude-opus-5-5 | 2 | 1.73% wk | 2026-12-07 |
| builder | gpt-6.2-sol | 3 | - | 2026-12-07 |
| builder | gemini-4-neon-medium | 4 | - | 2026-12-07 |
| builder | claude-sonnet-5-5 | 5 | - | 2026-12-07 |
| builder | gemini-3.8-flash-high | 6 | - | 2026-12-07 |
| builder | gemini-3.8-flash-medium | 7 | - | 2026-12-07 |
| builder | gpt-6.2-astra | 8 | - | 2026-12-07 |
| builder | claude-fable-5-1 | 9 | - | 2026-12-07 |
| builder | claude-fable-5-2 | 10 | - | 2026-12-07 |
| cheap | gpt-6-luna | 1 | - | 2026-12-07 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-12-07 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-12-07 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-12-07 |
| cheap | gemini-4-hydrogen-high | 5 | - | 2026-12-07 |
| cheap | gemini-4-hydrogen-medium | 6 | - | 2026-12-07 |
| biology | claude-opus-5-5 | 1 | - | 2026-12-07 |
| biology | gpt-6.2-astra | 2 | - | 2026-12-07 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-12-07 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-12-07 |
| biology | gemini-4-neon-high | 5 | - | 2026-12-07 |
| biology | gemini-4-neon-medium | 6 | - | 2026-12-07 |
| batch | claude-opus-4-6 | 1 | - | 2026-12-07 |
| batch | gpt-6.2-astra | 2 | - | 2026-12-07 |
| batch | claude-opus-5-5 | 3 | - | 2026-12-07 |
| batch | gemini-4-neon-high | 4 | - | 2026-12-07 |
| batch | gemini-4-neon-medium | 5 | - | 2026-12-07 |
| batch | claude-haiku-5-5 | 6 | - | 2026-12-07 |
| batch | gpt-6.2-sol | 7 | - | 2026-12-07 |
| batch | claude-sonnet-5-5 | 8 | - | 2026-12-07 |
| batch | gemini-4-carbon-high | 9 | - | 2026-12-07 |
| batch | claude-fable-5-1 | 10 | - | 2026-12-07 |
| batch | claude-fable-5-2 | 11 | - | 2026-12-07 |
| batch | gemini-4-hydrogen-medium | 12 | - | 2026-12-07 |
| batch | gemini-4-hydrogen-high | 13 | - | 2026-12-07 |
| batch | gemini-3.8-flash-high | 14 | - | 2026-12-07 |
| batch | gemini-3.8-flash-medium | 15 | - | 2026-12-07 |
| batch | claude-opus-4-8 | 16 | - | 2026-12-07 |
| writing | claude-opus-5-5 | 1 | - | 2026-12-07 |
| ideation | claude-fable-5-2 | 1 | - | 2026-12-07 |
| ideation | gpt-6.2-astra | 2 | - | 2026-12-07 |
| ideation | claude-opus-5-5 | 3 | - | 2026-12-07 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-12-07 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-12-07 |
| ideation | gemini-4-neon-high | 6 | - | 2026-12-07 |
| ideation | gemini-4-neon-medium | 7 | - | 2026-12-07 |
| design | claude-opus-5-5 | 1 | - | 2026-12-07 |
| design | claude-fable-5-2 | 2 | - | 2026-12-07 |
| design | gemini-3.8-flash-high | 3 | - | 2026-12-07 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-12-07 |
| design | gemini-4-neon-high | 5 | - | 2026-12-07 |
| design | gemini-4-neon-medium | 6 | - | 2026-12-07 |
| design | gpt-6.2-sol | 7 | - | 2026-12-07 |
| design | gpt-6.2-astra | 8 | - | 2026-12-07 |
| judge | claude-opus-5-5 | 1 | - | 2026-12-07 |
| judge | gpt-6.2-astra | 2 | - | 2026-12-07 |
| judge | gemini-4-neon-medium | 3 | - | 2026-12-07 |
| judge | claude-fable-5-2 | 4 | - | 2026-12-07 |
| judge | gpt-6.2-sol | 5 | - | 2026-12-07 |
| judge | gemini-3.8-flash-high | 6 | - | 2026-12-07 |
| judge | gemini-3.8-flash-medium | 7 | - | 2026-12-07 |
| judge | gemini-4-neon-high | 8 | - | 2026-12-07 |
| taste | claude-opus-5-5 | 1 | - | 2026-12-14 |
| taste | claude-fable-5-2 | 2 | - | 2026-12-14 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-12-14 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-12-14 |
| taste | gemini-4-neon-high | 5 | - | 2026-12-14 |
| taste | gemini-4-neon-medium | 6 | - | 2026-12-14 |
| review | gpt-6.2-astra | 1 | - | 2026-12-14 |
| review | gemini-4-neon-high | 2 | - | 2026-12-14 |
| review | claude-opus-5-5 | 3 | 1.00% wk | 2026-12-14 |
| review | claude-sonnet-5-5 | 4 | - | 2026-12-14 |
| review | gemini-4-carbon-high | 5 | - | 2026-12-14 |
| review | claude-fable-5-2 | 6 | - | 2026-12-14 |
| review | gpt-6.2-sol | 7 | - | 2026-12-14 |
| review | gemini-3.8-flash-high | 8 | - | 2026-12-14 |
| review | gemini-3.8-flash-medium | 9 | - | 2026-12-14 |
| review | gemini-4-neon-medium | 10 | - | 2026-12-14 |
| review | gemini-4-hydrogen-medium | 11 | - | 2026-12-14 |
| review | claude-fable-5-1 | 12 | - | 2026-12-14 |
| review | gpt-5.6-sol | 13 | - | 2026-12-14 |
| mechanical | claude-haiku-5-5 | 1 | - | 2026-12-14 |
| mechanical | gpt-6.2-sol | 2 | - | 2026-12-14 |
| mechanical | claude-opus-5-5 | 3 | - | 2026-12-14 |
| mechanical | claude-sonnet-5-5 | 4 | - | 2026-12-14 |
| mechanical | gemini-3.8-flash-high | 5 | - | 2026-12-14 |
| mechanical | gemini-3.8-flash-medium | 6 | - | 2026-12-14 |
| mechanical | gemini-4-hydrogen-high | 7 | - | 2026-12-14 |
| mechanical | gemini-4-hydrogen-medium | 8 | - | 2026-12-14 |
| mechanical | gemini-4-neon-high | 9 | - | 2026-12-14 |
| mechanical | gemini-4-neon-medium | 10 | - | 2026-12-14 |
| builder | gemini-4-neon-high | 1 | - | 2026-12-14 |
| builder | claude-opus-5-5 | 2 | - | 2026-12-14 |
| builder | gpt-6.2-sol | 3 | - | 2026-12-14 |
| builder | gemini-4-carbon-high | 4 | - | 2026-12-14 |
| builder | gemini-4-neon-medium | 5 | - | 2026-12-14 |
| builder | claude-sonnet-5-5 | 6 | - | 2026-12-14 |
| builder | gemini-3.8-flash-high | 7 | - | 2026-12-14 |
| builder | gemini-3.8-flash-medium | 8 | - | 2026-12-14 |
| builder | gpt-6.2-astra | 9 | - | 2026-12-14 |
| builder | claude-fable-5-1 | 10 | - | 2026-12-14 |
| builder | claude-fable-5-2 | 11 | - | 2026-12-14 |
| cheap | gpt-6-luna | 1 | - | 2026-12-14 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-12-14 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-12-14 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-12-14 |
| cheap | gemini-4-hydrogen-high | 5 | - | 2026-12-14 |
| cheap | gemini-4-hydrogen-medium | 6 | - | 2026-12-14 |
| biology | claude-opus-5-5 | 1 | - | 2026-12-14 |
| biology | gpt-6.2-astra | 2 | - | 2026-12-14 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-12-14 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-12-14 |
| biology | gemini-4-neon-high | 5 | - | 2026-12-14 |
| biology | gemini-4-neon-medium | 6 | - | 2026-12-14 |
| batch | claude-opus-4-6 | 1 | - | 2026-12-14 |
| batch | gpt-6.2-astra | 2 | - | 2026-12-14 |
| batch | gemini-4-neon-high | 3 | - | 2026-12-14 |
| batch | gemini-4-neon-medium | 4 | - | 2026-12-14 |
| batch | claude-opus-5-5 | 5 | - | 2026-12-14 |
| batch | claude-haiku-5-5 | 6 | - | 2026-12-14 |
| batch | gpt-6.2-sol | 7 | - | 2026-12-14 |
| batch | claude-sonnet-5-5 | 8 | - | 2026-12-14 |
| batch | gemini-4-carbon-high | 9 | - | 2026-12-14 |
| batch | claude-fable-5-1 | 10 | - | 2026-12-14 |
| batch | claude-fable-5-2 | 11 | - | 2026-12-14 |
| batch | gemini-4-hydrogen-medium | 12 | - | 2026-12-14 |
| batch | gemini-4-hydrogen-high | 13 | - | 2026-12-14 |
| batch | gemini-3.8-flash-high | 14 | - | 2026-12-14 |
| batch | gemini-3.8-flash-medium | 15 | - | 2026-12-14 |
| batch | claude-opus-4-8 | 16 | - | 2026-12-14 |
| writing | claude-opus-5-5 | 1 | - | 2026-12-14 |
| ideation | claude-fable-5-2 | 1 | - | 2026-12-14 |
| ideation | gpt-6.2-astra | 2 | - | 2026-12-14 |
| ideation | claude-opus-5-5 | 3 | - | 2026-12-14 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-12-14 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-12-14 |
| ideation | gemini-4-neon-high | 6 | - | 2026-12-14 |
| ideation | gemini-4-neon-medium | 7 | - | 2026-12-14 |
| design | claude-opus-5-5 | 1 | - | 2026-12-14 |
| design | claude-fable-5-2 | 2 | - | 2026-12-14 |
| design | gemini-3.8-flash-high | 3 | - | 2026-12-14 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-12-14 |
| design | gemini-4-neon-high | 5 | - | 2026-12-14 |
| design | gemini-4-neon-medium | 6 | - | 2026-12-14 |
| design | gpt-6.2-sol | 7 | - | 2026-12-14 |
| design | gpt-6.2-astra | 8 | - | 2026-12-14 |
| judge | claude-opus-5-5 | 1 | - | 2026-12-14 |
| judge | gpt-6.2-astra | 2 | - | 2026-12-14 |
| judge | gemini-4-neon-medium | 3 | - | 2026-12-14 |
| judge | claude-fable-5-2 | 4 | - | 2026-12-14 |
| judge | gpt-6.2-sol | 5 | - | 2026-12-14 |
| judge | gemini-3.8-flash-high | 6 | - | 2026-12-14 |
| judge | gemini-3.8-flash-medium | 7 | - | 2026-12-14 |
| judge | gemini-4-neon-high | 8 | - | 2026-12-14 |
| judge | claude-opus-5-5 | 1 | - | 2026-12-20 |
| judge | gpt-6.2-astra | 2 | - | 2026-12-20 |
| judge | gemini-4-neon-medium | 3 | - | 2026-12-20 |
| judge | claude-fable-5-2 | 4 | - | 2026-12-20 |
| judge | gpt-6.2-sol | 5 | - | 2026-12-20 |
| judge | gemini-3.8-flash-high | 6 | - | 2026-12-20 |
| judge | gemini-3.8-flash-medium | 7 | - | 2026-12-20 |
| judge | gemini-4-neon-high | 8 | - | 2026-12-20 |
| builder | gemini-4-neon-high | 1 | - | 2026-12-20 |
| builder | gemini-4-neon-medium | 2 | - | 2026-12-20 |
| builder | claude-opus-5-5 | 3 | - | 2026-12-20 |
| builder | gpt-6.2-sol | 4 | - | 2026-12-20 |
| builder | gemini-4-carbon-high | 5 | - | 2026-12-20 |
| builder | claude-sonnet-5-5 | 6 | - | 2026-12-20 |
| builder | gemini-3.8-flash-high | 7 | - | 2026-12-20 |
| builder | gemini-3.8-flash-medium | 8 | - | 2026-12-20 |
| builder | gpt-6.2-astra | 9 | - | 2026-12-20 |
| builder | openai/gpt-6 | 10 | - | 2026-12-20 |
| builder | gpt-6.3-astra | 11 | - | 2026-12-20 |
| builder | claude-fable-5-1 | 12 | - | 2026-12-20 |
| builder | claude-fable-5-2 | 13 | - | 2026-12-20 |
| writing | claude-opus-5-5 | 1 | - | 2026-12-20 |
| design | claude-opus-5-5 | 1 | - | 2026-12-20 |
| design | claude-fable-5-2 | 2 | - | 2026-12-20 |
| design | gemini-3.8-flash-high | 3 | - | 2026-12-20 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-12-20 |
| design | gemini-4-neon-high | 5 | - | 2026-12-20 |
| design | gemini-4-neon-medium | 6 | - | 2026-12-20 |
| design | gpt-6.2-sol | 7 | - | 2026-12-20 |
| design | gpt-6.2-astra | 8 | - | 2026-12-20 |
| cheap | gpt-6-luna | 1 | - | 2026-12-20 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-12-20 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-12-20 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-12-20 |
| cheap | gemini-4-hydrogen-high | 5 | - | 2026-12-20 |
| cheap | gemini-4-hydrogen-medium | 6 | - | 2026-12-20 |
| review | gpt-6.2-astra | 1 | - | 2026-12-20 |
| review | gpt-6.3-astra | 2 | - | 2026-12-20 |
| review | gemini-4-neon-high | 3 | - | 2026-12-20 |
| review | claude-opus-5-5 | 4 | - | 2026-12-20 |
| review | claude-sonnet-5-5 | 5 | - | 2026-12-20 |
| review | gemini-4-carbon-high | 6 | - | 2026-12-20 |
| review | claude-fable-5-2 | 7 | - | 2026-12-20 |
| review | gpt-6.2-sol | 8 | - | 2026-12-20 |
| review | gemini-3.8-flash-high | 9 | - | 2026-12-20 |
| review | gemini-3.8-flash-medium | 10 | - | 2026-12-20 |
| review | gemini-4-neon-medium | 11 | - | 2026-12-20 |
| review | gemini-4-hydrogen-medium | 12 | - | 2026-12-20 |
| review | claude-fable-5-1 | 13 | - | 2026-12-20 |
| review | gpt-5.6-sol | 14 | - | 2026-12-20 |
| taste | claude-opus-5-5 | 1 | - | 2026-12-20 |
| taste | claude-fable-5-2 | 2 | - | 2026-12-20 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-12-20 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-12-20 |
| taste | gemini-4-neon-high | 5 | - | 2026-12-20 |
| taste | gemini-4-neon-medium | 6 | - | 2026-12-20 |
| biology | claude-opus-5-5 | 1 | - | 2026-12-20 |
| biology | gpt-6.2-astra | 2 | - | 2026-12-20 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-12-20 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-12-20 |
| biology | gemini-4-neon-high | 5 | - | 2026-12-20 |
| biology | gemini-4-neon-medium | 6 | - | 2026-12-20 |
| batch | gpt-6.2-sol | 1 | - | 2026-12-20 |
| batch | claude-opus-4-6 | 2 | - | 2026-12-20 |
| batch | gpt-6.2-astra | 3 | - | 2026-12-20 |
| batch | gemini-4-neon-high | 4 | - | 2026-12-20 |
| batch | gemini-4-neon-medium | 5 | - | 2026-12-20 |
| batch | claude-opus-5-5 | 6 | - | 2026-12-20 |
| batch | claude-haiku-5-5 | 7 | - | 2026-12-20 |
| batch | claude-sonnet-5-5 | 8 | - | 2026-12-20 |
| batch | gemini-4-carbon-high | 9 | - | 2026-12-20 |
| batch | claude-fable-5-2 | 10 | - | 2026-12-20 |
| batch | claude-fable-5-1 | 11 | - | 2026-12-20 |
| batch | gemini-4-hydrogen-medium | 12 | - | 2026-12-20 |
| batch | gemini-4-hydrogen-high | 13 | - | 2026-12-20 |
| batch | gemini-3.8-flash-high | 14 | - | 2026-12-20 |
| batch | gemini-3.8-flash-medium | 15 | - | 2026-12-20 |
| batch | claude-opus-4-8 | 16 | - | 2026-12-20 |
| ideation | claude-fable-5-2 | 1 | - | 2026-12-20 |
| ideation | gpt-6.2-astra | 2 | - | 2026-12-20 |
| ideation | claude-opus-5-5 | 3 | - | 2026-12-20 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-12-20 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-12-20 |
| ideation | gemini-4-neon-high | 6 | - | 2026-12-20 |
| ideation | gemini-4-neon-medium | 7 | - | 2026-12-20 |
| mechanical | claude-haiku-5-5 | 1 | - | 2026-12-20 |
| mechanical | gpt-6.2-sol | 2 | - | 2026-12-20 |
| mechanical | claude-opus-5-5 | 3 | - | 2026-12-20 |
| mechanical | claude-sonnet-5-5 | 4 | - | 2026-12-20 |
| mechanical | gemini-4-neon-medium | 5 | - | 2026-12-20 |
| mechanical | gemini-3.8-flash-high | 6 | - | 2026-12-20 |
| mechanical | gemini-3.8-flash-medium | 7 | - | 2026-12-20 |
| mechanical | gemini-4-hydrogen-high | 8 | - | 2026-12-20 |
| mechanical | gemini-4-hydrogen-medium | 9 | - | 2026-12-20 |
| mechanical | gemini-4-neon-high | 10 | - | 2026-12-20 |
| taste | claude-opus-5-6 | 1 | - | 2026-12-26 |
| taste | claude-fable-5-2 | 2 | - | 2026-12-26 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-12-26 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-12-26 |
| taste | gemini-4-neon-high | 5 | - | 2026-12-26 |
| taste | gemini-4-neon-medium | 6 | - | 2026-12-26 |
| review | gpt-6.2-astra | 1 | - | 2026-12-26 |
| review | gpt-6.3-astra | 2 | - | 2026-12-26 |
| review | gemini-4-neon-medium | 3 | - | 2026-12-26 |
| review | gemini-4-neon-high | 4 | - | 2026-12-26 |
| review | claude-opus-5-6 | 5 | - | 2026-12-26 |
| review | claude-sonnet-5-6 | 6 | - | 2026-12-26 |
| review | gpt-6.2-sol | 7 | - | 2026-12-26 |
| review | gemini-4-carbon-high | 8 | - | 2026-12-26 |
| review | claude-fable-5-2 | 9 | - | 2026-12-26 |
| review | gemini-3.8-flash-high | 10 | - | 2026-12-26 |
| review | gemini-3.8-flash-medium | 11 | - | 2026-12-26 |
| review | gemini-4-hydrogen-medium | 12 | - | 2026-12-26 |
| review | claude-fable-5-1 | 13 | - | 2026-12-26 |
| review | gpt-5.6-sol | 14 | - | 2026-12-26 |
| mechanical | claude-haiku-5-5 | 1 | - | 2026-12-26 |
| mechanical | gpt-6.2-sol | 2 | - | 2026-12-26 |
| mechanical | claude-opus-5-6 | 3 | - | 2026-12-26 |
| mechanical | claude-sonnet-5-6 | 4 | - | 2026-12-26 |
| mechanical | gemini-4-neon-medium | 5 | - | 2026-12-26 |
| mechanical | gemini-3.8-flash-high | 6 | - | 2026-12-26 |
| mechanical | gemini-3.8-flash-medium | 7 | - | 2026-12-26 |
| mechanical | gemini-4-hydrogen-high | 8 | - | 2026-12-26 |
| mechanical | gemini-4-hydrogen-medium | 9 | - | 2026-12-26 |
| mechanical | claude-fable-5-2 | 10 | - | 2026-12-26 |
| mechanical | gemini-4-neon-high | 11 | - | 2026-12-26 |
| builder | gemini-4-neon-high | 1 | - | 2026-12-26 |
| builder | gemini-4-neon-medium | 2 | - | 2026-12-26 |
| builder | gpt-6.3-astra | 3 | - | 2026-12-26 |
| builder | claude-opus-5-6 | 4 | - | 2026-12-26 |
| builder | gpt-6.2-sol | 5 | - | 2026-12-26 |
| builder | gemini-4-carbon-high | 6 | - | 2026-12-26 |
| builder | claude-sonnet-5-6 | 7 | - | 2026-12-26 |
| builder | gemini-3.8-flash-high | 8 | - | 2026-12-26 |
| builder | gemini-3.8-flash-medium | 9 | - | 2026-12-26 |
| builder | gpt-6.2-astra | 10 | - | 2026-12-26 |
| builder | openai/gpt-6 | 11 | - | 2026-12-26 |
| builder | claude-fable-5-1 | 12 | - | 2026-12-26 |
| builder | claude-fable-5-2 | 13 | - | 2026-12-26 |
| cheap | gpt-6-luna | 1 | - | 2026-12-26 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-12-26 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-12-26 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-12-26 |
| cheap | gemini-4-hydrogen-high | 5 | - | 2026-12-26 |
| cheap | gemini-4-hydrogen-medium | 6 | - | 2026-12-26 |
| biology | claude-opus-5-6 | 1 | - | 2026-12-26 |
| biology | gpt-6.2-astra | 2 | - | 2026-12-26 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-12-26 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-12-26 |
| biology | gemini-4-neon-high | 5 | - | 2026-12-26 |
| biology | gemini-4-neon-medium | 6 | - | 2026-12-26 |
| batch | gpt-6.2-sol | 1 | - | 2026-12-26 |
| batch | claude-opus-4-6 | 2 | - | 2026-12-26 |
| batch | gpt-6.2-astra | 3 | - | 2026-12-26 |
| batch | gemini-4-neon-high | 4 | - | 2026-12-26 |
| batch | gemini-4-neon-medium | 5 | - | 2026-12-26 |
| batch | claude-opus-5-6 | 6 | - | 2026-12-26 |
| batch | claude-haiku-5-5 | 7 | - | 2026-12-26 |
| batch | claude-sonnet-5-6 | 8 | - | 2026-12-26 |
| batch | gemini-4-carbon-high | 9 | - | 2026-12-26 |
| batch | claude-fable-5-2 | 10 | - | 2026-12-26 |
| batch | claude-fable-5-1 | 11 | - | 2026-12-26 |
| batch | gemini-4-hydrogen-medium | 12 | - | 2026-12-26 |
| batch | gemini-4-hydrogen-high | 13 | - | 2026-12-26 |
| batch | gemini-3.8-flash-high | 14 | - | 2026-12-26 |
| batch | gemini-3.8-flash-medium | 15 | - | 2026-12-26 |
| batch | claude-opus-4-8 | 16 | - | 2026-12-26 |
| writing | claude-opus-5-6 | 1 | - | 2026-12-26 |
| ideation | claude-fable-5-2 | 1 | - | 2026-12-26 |
| ideation | gpt-6.2-astra | 2 | - | 2026-12-26 |
| ideation | claude-opus-5-6 | 3 | - | 2026-12-26 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-12-26 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-12-26 |
| ideation | gemini-4-neon-high | 6 | - | 2026-12-26 |
| ideation | gemini-4-neon-medium | 7 | - | 2026-12-26 |
| design | claude-opus-5-6 | 1 | - | 2026-12-26 |
| design | claude-fable-5-2 | 2 | - | 2026-12-26 |
| design | gemini-3.8-flash-high | 3 | - | 2026-12-26 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-12-26 |
| design | gemini-4-neon-high | 5 | - | 2026-12-26 |
| design | gemini-4-neon-medium | 6 | - | 2026-12-26 |
| design | gpt-6.2-astra | 7 | - | 2026-12-26 |
| design | gpt-6.2-sol | 8 | - | 2026-12-26 |
| judge | claude-opus-5-6 | 1 | - | 2026-12-26 |
| judge | gpt-6.2-astra | 2 | - | 2026-12-26 |
| judge | gemini-4-neon-medium | 3 | - | 2026-12-26 |
| judge | claude-fable-5-2 | 4 | - | 2026-12-26 |
| judge | claude-sonnet-5-6 | 5 | - | 2026-12-26 |
| judge | gpt-6.2-sol | 6 | - | 2026-12-26 |
| judge | gemini-3.8-flash-high | 7 | - | 2026-12-26 |
| judge | gemini-3.8-flash-medium | 8 | - | 2026-12-26 |
| judge | gemini-4-neon-high | 9 | - | 2026-12-26 |
| taste | claude-opus-5-6 | 1 | - | 2026-12-27 |
| taste | claude-fable-5-2 | 2 | - | 2026-12-27 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-12-27 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-12-27 |
| taste | gemini-4-neon-high | 5 | - | 2026-12-27 |
| taste | gemini-4-neon-medium | 6 | - | 2026-12-27 |
| review | gpt-6.2-astra | 1 | - | 2026-12-27 |
| review | gpt-6.3-astra | 2 | - | 2026-12-27 |
| review | gemini-4-neon-medium | 3 | - | 2026-12-27 |
| review | gemini-4-neon-high | 4 | - | 2026-12-27 |
| review | claude-opus-5-6 | 5 | - | 2026-12-27 |
| review | claude-sonnet-5-6 | 6 | - | 2026-12-27 |
| review | gpt-6.2-sol | 7 | - | 2026-12-27 |
| review | gemini-4-carbon-high | 8 | - | 2026-12-27 |
| review | claude-fable-5-2 | 9 | - | 2026-12-27 |
| review | gemini-3.8-flash-high | 10 | - | 2026-12-27 |
| review | gemini-3.8-flash-medium | 11 | - | 2026-12-27 |
| review | gemini-4-hydrogen-medium | 12 | - | 2026-12-27 |
| review | claude-fable-5-1 | 13 | - | 2026-12-27 |
| review | gpt-5.6-sol | 14 | - | 2026-12-27 |
| mechanical | claude-haiku-5-5 | 1 | - | 2026-12-27 |
| mechanical | gpt-6.2-sol | 2 | - | 2026-12-27 |
| mechanical | claude-opus-5-6 | 3 | - | 2026-12-27 |
| mechanical | claude-sonnet-5-6 | 4 | - | 2026-12-27 |
| mechanical | gemini-4-neon-medium | 5 | - | 2026-12-27 |
| mechanical | gemini-3.8-flash-high | 6 | - | 2026-12-27 |
| mechanical | gemini-3.8-flash-medium | 7 | - | 2026-12-27 |
| mechanical | gemini-4-hydrogen-high | 8 | - | 2026-12-27 |
| mechanical | gemini-4-hydrogen-medium | 9 | - | 2026-12-27 |
| mechanical | claude-fable-5-2 | 10 | - | 2026-12-27 |
| mechanical | gemini-4-neon-high | 11 | - | 2026-12-27 |
| builder | gemini-4-neon-high | 1 | - | 2026-12-27 |
| builder | gemini-4-neon-medium | 2 | - | 2026-12-27 |
| builder | gpt-6.3-astra | 3 | - | 2026-12-27 |
| builder | claude-opus-5-6 | 4 | - | 2026-12-27 |
| builder | gpt-6.2-sol | 5 | - | 2026-12-27 |
| builder | gemini-4-carbon-high | 6 | - | 2026-12-27 |
| builder | claude-sonnet-5-6 | 7 | - | 2026-12-27 |
| builder | gemini-3.8-flash-high | 8 | - | 2026-12-27 |
| builder | gemini-3.8-flash-medium | 9 | - | 2026-12-27 |
| builder | gpt-6.2-astra | 10 | - | 2026-12-27 |
| builder | openai/gpt-6 | 11 | - | 2026-12-27 |
| builder | claude-fable-5-1 | 12 | - | 2026-12-27 |
| builder | claude-fable-5-2 | 13 | - | 2026-12-27 |
| cheap | gpt-6-luna | 1 | - | 2026-12-27 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-12-27 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-12-27 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-12-27 |
| cheap | gemini-4-hydrogen-high | 5 | - | 2026-12-27 |
| cheap | gemini-4-hydrogen-medium | 6 | - | 2026-12-27 |
| biology | claude-opus-5-6 | 1 | - | 2026-12-27 |
| biology | gpt-6.2-astra | 2 | - | 2026-12-27 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-12-27 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-12-27 |
| biology | gemini-4-neon-high | 5 | - | 2026-12-27 |
| biology | gemini-4-neon-medium | 6 | - | 2026-12-27 |
| batch | gpt-6.2-sol | 1 | - | 2026-12-27 |
| batch | claude-opus-4-6 | 2 | - | 2026-12-27 |
| batch | gpt-6.2-astra | 3 | - | 2026-12-27 |
| batch | gemini-4-neon-high | 4 | - | 2026-12-27 |
| batch | gemini-4-neon-medium | 5 | - | 2026-12-27 |
| batch | claude-opus-5-6 | 6 | - | 2026-12-27 |
| batch | claude-haiku-5-5 | 7 | - | 2026-12-27 |
| batch | claude-sonnet-5-6 | 8 | - | 2026-12-27 |
| batch | gemini-4-carbon-high | 9 | - | 2026-12-27 |
| batch | claude-fable-5-2 | 10 | - | 2026-12-27 |
| batch | claude-fable-5-1 | 11 | - | 2026-12-27 |
| batch | gemini-4-hydrogen-medium | 12 | - | 2026-12-27 |
| batch | gemini-4-hydrogen-high | 13 | - | 2026-12-27 |
| batch | gemini-3.8-flash-high | 14 | - | 2026-12-27 |
| batch | gemini-3.8-flash-medium | 15 | - | 2026-12-27 |
| batch | claude-opus-4-8 | 16 | - | 2026-12-27 |
| writing | claude-opus-5-6 | 1 | - | 2026-12-27 |
| ideation | claude-fable-5-2 | 1 | - | 2026-12-27 |
| ideation | gpt-6.2-astra | 2 | - | 2026-12-27 |
| ideation | claude-opus-5-6 | 3 | - | 2026-12-27 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-12-27 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-12-27 |
| ideation | gemini-4-neon-high | 6 | - | 2026-12-27 |
| ideation | gemini-4-neon-medium | 7 | - | 2026-12-27 |
| design | claude-opus-5-6 | 1 | - | 2026-12-27 |
| design | claude-fable-5-2 | 2 | - | 2026-12-27 |
| design | gemini-3.8-flash-high | 3 | - | 2026-12-27 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-12-27 |
| design | gemini-4-neon-high | 5 | - | 2026-12-27 |
| design | gemini-4-neon-medium | 6 | - | 2026-12-27 |
| design | gpt-6.2-astra | 7 | - | 2026-12-27 |
| design | gpt-6.2-sol | 8 | - | 2026-12-27 |
| judge | claude-opus-5-6 | 1 | - | 2026-12-27 |
| judge | gpt-6.2-astra | 2 | - | 2026-12-27 |
| judge | gemini-4-neon-medium | 3 | - | 2026-12-27 |
| judge | claude-fable-5-2 | 4 | - | 2026-12-27 |
| judge | claude-sonnet-5-6 | 5 | - | 2026-12-27 |
| judge | gpt-6.2-sol | 6 | - | 2026-12-27 |
| judge | gemini-3.8-flash-high | 7 | - | 2026-12-27 |
| judge | gemini-3.8-flash-medium | 8 | - | 2026-12-27 |
| judge | gemini-4-neon-high | 9 | - | 2026-12-27 |
| taste | claude-opus-5-6 | 1 | - | 2026-12-28 |
| taste | claude-fable-5-2 | 2 | - | 2026-12-28 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-12-28 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-12-28 |
| taste | gemini-4-neon-high | 5 | - | 2026-12-28 |
| taste | gemini-4-neon-medium | 6 | - | 2026-12-28 |
| review | gpt-6.2-astra | 1 | - | 2026-12-28 |
| review | gpt-6.3-astra | 2 | - | 2026-12-28 |
| review | gemini-4-neon-medium | 3 | - | 2026-12-28 |
| review | gemini-4-neon-high | 4 | - | 2026-12-28 |
| review | claude-opus-5-6 | 5 | - | 2026-12-28 |
| review | gpt-6.2-sol | 6 | - | 2026-12-28 |
| review | claude-sonnet-5-6 | 7 | - | 2026-12-28 |
| review | gemini-4-carbon-high | 8 | - | 2026-12-28 |
| review | claude-fable-5-2 | 9 | - | 2026-12-28 |
| review | gemini-3.8-flash-high | 10 | - | 2026-12-28 |
| review | gemini-3.8-flash-medium | 11 | - | 2026-12-28 |
| review | gemini-4-hydrogen-medium | 12 | - | 2026-12-28 |
| review | claude-fable-5-1 | 13 | - | 2026-12-28 |
| review | gpt-5.6-sol | 14 | - | 2026-12-28 |
| mechanical | claude-haiku-5-5 | 1 | - | 2026-12-28 |
| mechanical | claude-opus-5-6 | 2 | - | 2026-12-28 |
| mechanical | gpt-6.2-sol | 3 | - | 2026-12-28 |
| mechanical | claude-sonnet-5-6 | 4 | - | 2026-12-28 |
| mechanical | gemini-4-neon-medium | 5 | - | 2026-12-28 |
| mechanical | gemini-3.8-flash-high | 6 | - | 2026-12-28 |
| mechanical | gemini-3.8-flash-medium | 7 | - | 2026-12-28 |
| mechanical | gemini-4-hydrogen-high | 8 | - | 2026-12-28 |
| mechanical | gemini-4-hydrogen-medium | 9 | - | 2026-12-28 |
| mechanical | claude-fable-5-2 | 10 | - | 2026-12-28 |
| mechanical | gemini-4-neon-high | 11 | - | 2026-12-28 |
| builder | gemini-4-neon-high | 1 | - | 2026-12-28 |
| builder | gemini-4-neon-medium | 2 | - | 2026-12-28 |
| builder | gpt-6.3-astra | 3 | - | 2026-12-28 |
| builder | claude-opus-5-6 | 4 | - | 2026-12-28 |
| builder | gpt-6.2-sol | 5 | - | 2026-12-28 |
| builder | gemini-4-carbon-high | 6 | - | 2026-12-28 |
| builder | claude-sonnet-5-6 | 7 | - | 2026-12-28 |
| builder | gemini-3.8-flash-high | 8 | - | 2026-12-28 |
| builder | gemini-3.8-flash-medium | 9 | - | 2026-12-28 |
| builder | gpt-6.2-astra | 10 | - | 2026-12-28 |
| builder | openai/gpt-6 | 11 | - | 2026-12-28 |
| builder | claude-fable-5-1 | 12 | - | 2026-12-28 |
| builder | claude-fable-5-2 | 13 | - | 2026-12-28 |
| cheap | gpt-6-luna | 1 | - | 2026-12-28 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-12-28 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-12-28 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-12-28 |
| cheap | gemini-4-hydrogen-high | 5 | - | 2026-12-28 |
| cheap | gemini-4-hydrogen-medium | 6 | - | 2026-12-28 |
| biology | claude-opus-5-6 | 1 | - | 2026-12-28 |
| biology | gpt-6.2-astra | 2 | - | 2026-12-28 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-12-28 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-12-28 |
| biology | gemini-4-neon-high | 5 | - | 2026-12-28 |
| biology | gemini-4-neon-medium | 6 | - | 2026-12-28 |
| batch | gpt-6.2-sol | 1 | - | 2026-12-28 |
| batch | claude-opus-4-6 | 2 | - | 2026-12-28 |
| batch | gpt-6.2-astra | 3 | - | 2026-12-28 |
| batch | gemini-4-neon-high | 4 | - | 2026-12-28 |
| batch | gemini-4-neon-medium | 5 | - | 2026-12-28 |
| batch | claude-opus-5-6 | 6 | - | 2026-12-28 |
| batch | claude-haiku-5-5 | 7 | - | 2026-12-28 |
| batch | claude-sonnet-5-6 | 8 | - | 2026-12-28 |
| batch | gemini-4-carbon-high | 9 | - | 2026-12-28 |
| batch | claude-fable-5-2 | 10 | - | 2026-12-28 |
| batch | claude-fable-5-1 | 11 | - | 2026-12-28 |
| batch | gemini-4-hydrogen-medium | 12 | - | 2026-12-28 |
| batch | gemini-4-hydrogen-high | 13 | - | 2026-12-28 |
| batch | gemini-3.8-flash-high | 14 | - | 2026-12-28 |
| batch | gemini-3.8-flash-medium | 15 | - | 2026-12-28 |
| batch | claude-opus-4-8 | 16 | - | 2026-12-28 |
| writing | claude-opus-5-6 | 1 | - | 2026-12-28 |
| ideation | claude-fable-5-2 | 1 | - | 2026-12-28 |
| ideation | gpt-6.2-astra | 2 | - | 2026-12-28 |
| ideation | claude-opus-5-6 | 3 | - | 2026-12-28 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-12-28 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-12-28 |
| ideation | gemini-4-neon-high | 6 | - | 2026-12-28 |
| ideation | gemini-4-neon-medium | 7 | - | 2026-12-28 |
| design | claude-opus-5-6 | 1 | - | 2026-12-28 |
| design | claude-fable-5-2 | 2 | - | 2026-12-28 |
| design | gemini-3.8-flash-high | 3 | - | 2026-12-28 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-12-28 |
| design | gemini-4-neon-high | 5 | - | 2026-12-28 |
| design | gemini-4-neon-medium | 6 | - | 2026-12-28 |
| design | gpt-6.2-astra | 7 | - | 2026-12-28 |
| design | gpt-6.2-sol | 8 | - | 2026-12-28 |
| judge | claude-opus-5-6 | 1 | - | 2026-12-28 |
| judge | gpt-6.2-astra | 2 | - | 2026-12-28 |
| judge | gemini-4-neon-medium | 3 | - | 2026-12-28 |
| judge | claude-fable-5-2 | 4 | - | 2026-12-28 |
| judge | claude-sonnet-5-6 | 5 | - | 2026-12-28 |
| judge | gpt-6.2-sol | 6 | - | 2026-12-28 |
| judge | gemini-3.8-flash-high | 7 | - | 2026-12-28 |
| judge | gemini-3.8-flash-medium | 8 | - | 2026-12-28 |
| judge | gemini-4-neon-high | 9 | - | 2026-12-28 |
| taste | claude-opus-5-6 | 1 | - | 2026-12-29 |
| taste | claude-fable-5-2 | 2 | - | 2026-12-29 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-12-29 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-12-29 |
| taste | gemini-4-neon-high | 5 | - | 2026-12-29 |
| taste | gemini-4-neon-medium | 6 | - | 2026-12-29 |
| review | gpt-6.2-astra | 1 | - | 2026-12-29 |
| review | gemini-4-neon-medium | 2 | - | 2026-12-29 |
| review | gpt-6.3-astra | 3 | - | 2026-12-29 |
| review | gemini-4-neon-high | 4 | - | 2026-12-29 |
| review | gpt-6.2-sol | 5 | - | 2026-12-29 |
| review | claude-fable-5-2 | 6 | - | 2026-12-29 |
| review | gemini-4-carbon-high | 7 | - | 2026-12-29 |
| review | claude-opus-5-6 | 8 | - | 2026-12-29 |
| review | claude-sonnet-5-6 | 9 | - | 2026-12-29 |
| review | gemini-3.8-flash-high | 10 | - | 2026-12-29 |
| review | gemini-3.8-flash-medium | 11 | - | 2026-12-29 |
| review | gemini-4-hydrogen-medium | 12 | - | 2026-12-29 |
| review | claude-fable-5-1 | 13 | - | 2026-12-29 |
| review | gpt-5.6-sol | 14 | - | 2026-12-29 |
| mechanical | claude-haiku-5-5 | 1 | - | 2026-12-29 |
| mechanical | claude-opus-5-6 | 2 | - | 2026-12-29 |
| mechanical | gpt-6.2-sol | 3 | - | 2026-12-29 |
| mechanical | gemini-4-neon-medium | 4 | - | 2026-12-29 |
| mechanical | claude-sonnet-5-6 | 5 | - | 2026-12-29 |
| mechanical | gemini-3.8-flash-high | 6 | - | 2026-12-29 |
| mechanical | gemini-3.8-flash-medium | 7 | - | 2026-12-29 |
| mechanical | gemini-4-hydrogen-high | 8 | - | 2026-12-29 |
| mechanical | gemini-4-hydrogen-medium | 9 | - | 2026-12-29 |
| mechanical | claude-fable-5-2 | 10 | - | 2026-12-29 |
| mechanical | gemini-4-neon-high | 11 | - | 2026-12-29 |
| builder | gemini-4-neon-high | 1 | - | 2026-12-29 |
| builder | gemini-4-neon-medium | 2 | - | 2026-12-29 |
| builder | gpt-6.2-sol | 3 | - | 2026-12-29 |
| builder | gemini-4-carbon-high | 4 | - | 2026-12-29 |
| builder | claude-opus-5-6 | 5 | - | 2026-12-29 |
| builder | claude-sonnet-5-6 | 6 | - | 2026-12-29 |
| builder | gemini-3.8-flash-high | 7 | - | 2026-12-29 |
| builder | gemini-3.8-flash-medium | 8 | - | 2026-12-29 |
| builder | gpt-6.2-astra | 9 | - | 2026-12-29 |
| builder | gpt-6.3-astra | 10 | - | 2026-12-29 |
| builder | openai/gpt-6 | 11 | - | 2026-12-29 |
| builder | claude-fable-5-1 | 12 | - | 2026-12-29 |
| builder | claude-fable-5-2 | 13 | - | 2026-12-29 |
| cheap | gpt-6-luna | 1 | - | 2026-12-29 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-12-29 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-12-29 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-12-29 |
| cheap | gemini-4-hydrogen-high | 5 | - | 2026-12-29 |
| cheap | gemini-4-hydrogen-medium | 6 | - | 2026-12-29 |
| biology | claude-opus-5-6 | 1 | - | 2026-12-29 |
| biology | gpt-6.2-astra | 2 | - | 2026-12-29 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-12-29 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-12-29 |
| biology | gemini-4-neon-high | 5 | - | 2026-12-29 |
| biology | gemini-4-neon-medium | 6 | - | 2026-12-29 |
| batch | gpt-6.2-sol | 1 | - | 2026-12-29 |
| batch | claude-opus-4-8 | 2 | - | 2026-12-29 |
| batch | claude-opus-4-6 | 3 | - | 2026-12-29 |
| batch | gpt-6.2-astra | 4 | - | 2026-12-29 |
| batch | gemini-4-neon-high | 5 | - | 2026-12-29 |
| batch | claude-haiku-5-5 | 6 | - | 2026-12-29 |
| batch | gemini-4-neon-medium | 7 | - | 2026-12-29 |
| batch | gemini-4-carbon-high | 8 | - | 2026-12-29 |
| batch | claude-fable-5-2 | 9 | - | 2026-12-29 |
| batch | claude-fable-5-1 | 10 | - | 2026-12-29 |
| batch | gemini-4-hydrogen-medium | 11 | - | 2026-12-29 |
| batch | gemini-4-hydrogen-high | 12 | - | 2026-12-29 |
| batch | claude-sonnet-5-6 | 13 | - | 2026-12-29 |
| batch | gemini-3.8-flash-high | 14 | - | 2026-12-29 |
| batch | gemini-3.8-flash-medium | 15 | - | 2026-12-29 |
| batch | claude-opus-5-6 | 16 | - | 2026-12-29 |
| batch | claude-haiku-4-5-20251001 | 17 | - | 2026-12-29 |
| writing | claude-opus-5-6 | 1 | - | 2026-12-29 |
| ideation | claude-fable-5-2 | 1 | - | 2026-12-29 |
| ideation | gpt-6.2-astra | 2 | - | 2026-12-29 |
| ideation | claude-opus-5-6 | 3 | - | 2026-12-29 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-12-29 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-12-29 |
| ideation | gemini-4-neon-high | 6 | - | 2026-12-29 |
| ideation | gemini-4-neon-medium | 7 | - | 2026-12-29 |
| design | claude-opus-5-6 | 1 | - | 2026-12-29 |
| design | claude-fable-5-2 | 2 | - | 2026-12-29 |
| design | gemini-3.8-flash-high | 3 | - | 2026-12-29 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-12-29 |
| design | gemini-4-neon-high | 5 | - | 2026-12-29 |
| design | gemini-4-neon-medium | 6 | - | 2026-12-29 |
| design | gpt-6.2-astra | 7 | - | 2026-12-29 |
| design | gpt-6.2-sol | 8 | - | 2026-12-29 |
| judge | gpt-6.2-astra | 1 | - | 2026-12-29 |
| judge | gemini-4-neon-medium | 2 | - | 2026-12-29 |
| judge | claude-opus-5-6 | 3 | - | 2026-12-29 |
| judge | claude-fable-5-2 | 4 | - | 2026-12-29 |
| judge | claude-sonnet-5-6 | 5 | - | 2026-12-29 |
| judge | gpt-6.2-sol | 6 | - | 2026-12-29 |
| judge | gemini-3.8-flash-high | 7 | - | 2026-12-29 |
| judge | gemini-3.8-flash-medium | 8 | - | 2026-12-29 |
| judge | gemini-4-neon-high | 9 | - | 2026-12-29 |
| taste | claude-opus-5-6 | 1 | - | 2026-12-30 |
| taste | claude-fable-5-2 | 2 | - | 2026-12-30 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-12-30 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-12-30 |
| taste | gemini-4-neon-high | 5 | - | 2026-12-30 |
| taste | gemini-4-neon-medium | 6 | - | 2026-12-30 |
| review | gpt-6.2-astra | 1 | - | 2026-12-30 |
| review | gemini-4-neon-medium | 2 | - | 2026-12-30 |
| review | gpt-6.3-astra | 3 | - | 2026-12-30 |
| review | gemini-4-neon-high | 4 | - | 2026-12-30 |
| review | gpt-6.2-sol | 5 | - | 2026-12-30 |
| review | claude-fable-5-2 | 6 | - | 2026-12-30 |
| review | gemini-4-carbon-high | 7 | - | 2026-12-30 |
| review | claude-opus-5-6 | 8 | - | 2026-12-30 |
| review | claude-sonnet-5-6 | 9 | - | 2026-12-30 |
| review | gemini-3.8-flash-high | 10 | - | 2026-12-30 |
| review | gemini-3.8-flash-medium | 11 | - | 2026-12-30 |
| review | gemini-4-hydrogen-medium | 12 | - | 2026-12-30 |
| review | claude-fable-5-1 | 13 | - | 2026-12-30 |
| review | gpt-5.6-sol | 14 | - | 2026-12-30 |
| mechanical | claude-haiku-5-5 | 1 | - | 2026-12-30 |
| mechanical | claude-opus-5-6 | 2 | - | 2026-12-30 |
| mechanical | gpt-6.2-sol | 3 | - | 2026-12-30 |
| mechanical | gemini-4-neon-medium | 4 | - | 2026-12-30 |
| mechanical | claude-sonnet-5-6 | 5 | - | 2026-12-30 |
| mechanical | gemini-3.8-flash-high | 6 | - | 2026-12-30 |
| mechanical | gemini-3.8-flash-medium | 7 | - | 2026-12-30 |
| mechanical | gemini-4-hydrogen-high | 8 | - | 2026-12-30 |
| mechanical | gemini-4-hydrogen-medium | 9 | - | 2026-12-30 |
| mechanical | claude-fable-5-2 | 10 | - | 2026-12-30 |
| mechanical | gemini-4-neon-high | 11 | - | 2026-12-30 |
| builder | gemini-4-neon-high | 1 | - | 2026-12-30 |
| builder | gemini-4-neon-medium | 2 | - | 2026-12-30 |
| builder | gpt-6.2-sol | 3 | - | 2026-12-30 |
| builder | gemini-4-carbon-high | 4 | - | 2026-12-30 |
| builder | claude-opus-5-6 | 5 | - | 2026-12-30 |
| builder | claude-sonnet-5-6 | 6 | - | 2026-12-30 |
| builder | gemini-3.8-flash-high | 7 | - | 2026-12-30 |
| builder | gemini-3.8-flash-medium | 8 | - | 2026-12-30 |
| builder | gpt-6.2-astra | 9 | - | 2026-12-30 |
| builder | gpt-6.3-astra | 10 | - | 2026-12-30 |
| builder | openai/gpt-6 | 11 | - | 2026-12-30 |
| builder | claude-fable-5-1 | 12 | - | 2026-12-30 |
| builder | claude-fable-5-2 | 13 | - | 2026-12-30 |
| cheap | gpt-6-luna | 1 | - | 2026-12-30 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-12-30 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-12-30 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-12-30 |
| cheap | gemini-4-hydrogen-high | 5 | - | 2026-12-30 |
| cheap | gemini-4-hydrogen-medium | 6 | - | 2026-12-30 |
| biology | claude-opus-5-6 | 1 | - | 2026-12-30 |
| biology | gpt-6.2-astra | 2 | - | 2026-12-30 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-12-30 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-12-30 |
| biology | gemini-4-neon-high | 5 | - | 2026-12-30 |
| biology | gemini-4-neon-medium | 6 | - | 2026-12-30 |
| batch | gpt-6.2-sol | 1 | - | 2026-12-30 |
| batch | claude-opus-4-8 | 2 | - | 2026-12-30 |
| batch | claude-opus-4-6 | 3 | - | 2026-12-30 |
| batch | gpt-6.2-astra | 4 | - | 2026-12-30 |
| batch | gemini-4-neon-high | 5 | - | 2026-12-30 |
| batch | claude-haiku-5-5 | 6 | - | 2026-12-30 |
| batch | gemini-4-neon-medium | 7 | - | 2026-12-30 |
| batch | gemini-4-carbon-high | 8 | - | 2026-12-30 |
| batch | claude-fable-5-2 | 9 | - | 2026-12-30 |
| batch | claude-fable-5-1 | 10 | - | 2026-12-30 |
| batch | gemini-4-hydrogen-medium | 11 | - | 2026-12-30 |
| batch | gemini-4-hydrogen-high | 12 | - | 2026-12-30 |
| batch | claude-sonnet-5-6 | 13 | - | 2026-12-30 |
| batch | gemini-3.8-flash-high | 14 | - | 2026-12-30 |
| batch | gemini-3.8-flash-medium | 15 | - | 2026-12-30 |
| batch | claude-opus-5-6 | 16 | - | 2026-12-30 |
| batch | claude-haiku-4-5-20251001 | 17 | - | 2026-12-30 |
| writing | claude-opus-5-6 | 1 | - | 2026-12-30 |
| ideation | claude-fable-5-2 | 1 | - | 2026-12-30 |
| ideation | gpt-6.2-astra | 2 | - | 2026-12-30 |
| ideation | claude-opus-5-6 | 3 | - | 2026-12-30 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-12-30 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-12-30 |
| ideation | gemini-4-neon-high | 6 | - | 2026-12-30 |
| ideation | gemini-4-neon-medium | 7 | - | 2026-12-30 |
| design | claude-opus-5-6 | 1 | - | 2026-12-30 |
| design | claude-fable-5-2 | 2 | - | 2026-12-30 |
| design | gemini-3.8-flash-high | 3 | - | 2026-12-30 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-12-30 |
| design | gemini-4-neon-high | 5 | - | 2026-12-30 |
| design | gemini-4-neon-medium | 6 | - | 2026-12-30 |
| design | gpt-6.2-astra | 7 | - | 2026-12-30 |
| design | gpt-6.2-sol | 8 | - | 2026-12-30 |
| judge | gpt-6.2-astra | 1 | - | 2026-12-30 |
| judge | gemini-4-neon-medium | 2 | - | 2026-12-30 |
| judge | claude-opus-5-6 | 3 | - | 2026-12-30 |
| judge | claude-fable-5-2 | 4 | - | 2026-12-30 |
| judge | claude-sonnet-5-6 | 5 | - | 2026-12-30 |
| judge | gpt-6.2-sol | 6 | - | 2026-12-30 |
| judge | gemini-3.8-flash-high | 7 | - | 2026-12-30 |
| judge | gemini-3.8-flash-medium | 8 | - | 2026-12-30 |
| judge | gemini-4-neon-high | 9 | - | 2026-12-30 |
| taste | claude-opus-5-6 | 1 | - | 2026-12-31 |
| taste | claude-fable-5-2 | 2 | - | 2026-12-31 |
| taste | gemini-3.8-flash-high | 3 | - | 2026-12-31 |
| taste | gemini-3.8-flash-medium | 4 | - | 2026-12-31 |
| taste | gemini-4-neon-high | 5 | - | 2026-12-31 |
| taste | gemini-4-neon-medium | 6 | - | 2026-12-31 |
| review | gemini-4-neon-medium | 1 | - | 2026-12-31 |
| review | gpt-6.2-astra | 2 | - | 2026-12-31 |
| review | gpt-6.3-astra | 3 | - | 2026-12-31 |
| review | gemini-4-neon-high | 4 | - | 2026-12-31 |
| review | gpt-6.2-sol | 5 | - | 2026-12-31 |
| review | claude-fable-5-2 | 6 | - | 2026-12-31 |
| review | gemini-4-carbon-high | 7 | - | 2026-12-31 |
| review | claude-opus-5-6 | 8 | - | 2026-12-31 |
| review | claude-sonnet-5-6 | 9 | - | 2026-12-31 |
| review | gemini-3.8-flash-high | 10 | - | 2026-12-31 |
| review | gemini-3.8-flash-medium | 11 | - | 2026-12-31 |
| review | gemini-4-hydrogen-medium | 12 | - | 2026-12-31 |
| review | claude-fable-5-1 | 13 | - | 2026-12-31 |
| review | gpt-5.6-sol | 14 | - | 2026-12-31 |
| mechanical | claude-haiku-5-5 | 1 | - | 2026-12-31 |
| mechanical | claude-opus-5-6 | 2 | - | 2026-12-31 |
| mechanical | gpt-6.2-sol | 3 | - | 2026-12-31 |
| mechanical | gemini-4-neon-medium | 4 | - | 2026-12-31 |
| mechanical | claude-sonnet-5-6 | 5 | - | 2026-12-31 |
| mechanical | gemini-3.8-flash-high | 6 | - | 2026-12-31 |
| mechanical | gemini-3.8-flash-medium | 7 | - | 2026-12-31 |
| mechanical | gemini-4-hydrogen-high | 8 | - | 2026-12-31 |
| mechanical | gemini-4-hydrogen-medium | 9 | - | 2026-12-31 |
| mechanical | claude-fable-5-2 | 10 | - | 2026-12-31 |
| mechanical | gemini-4-neon-high | 11 | - | 2026-12-31 |
| builder | gemini-4-neon-high | 1 | - | 2026-12-31 |
| builder | gemini-4-neon-medium | 2 | - | 2026-12-31 |
| builder | gpt-6.2-sol | 3 | - | 2026-12-31 |
| builder | gemini-4-carbon-high | 4 | - | 2026-12-31 |
| builder | claude-opus-5-6 | 5 | - | 2026-12-31 |
| builder | claude-sonnet-5-6 | 6 | - | 2026-12-31 |
| builder | gemini-3.8-flash-high | 7 | - | 2026-12-31 |
| builder | gemini-3.8-flash-medium | 8 | - | 2026-12-31 |
| builder | gpt-6.2-astra | 9 | - | 2026-12-31 |
| builder | gpt-6.3-astra | 10 | - | 2026-12-31 |
| builder | openai/gpt-6 | 11 | - | 2026-12-31 |
| builder | claude-fable-5-1 | 12 | - | 2026-12-31 |
| builder | claude-fable-5-2 | 13 | - | 2026-12-31 |
| cheap | gpt-6-luna | 1 | - | 2026-12-31 |
| cheap | claude-haiku-5-5 | 2 | - | 2026-12-31 |
| cheap | gemini-3.8-flash-high | 3 | - | 2026-12-31 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2026-12-31 |
| cheap | gemini-4-hydrogen-high | 5 | - | 2026-12-31 |
| cheap | gemini-4-hydrogen-medium | 6 | - | 2026-12-31 |
| biology | claude-opus-5-6 | 1 | - | 2026-12-31 |
| biology | gpt-6.2-astra | 2 | - | 2026-12-31 |
| biology | gemini-3.8-flash-high | 3 | - | 2026-12-31 |
| biology | gemini-3.8-flash-medium | 4 | - | 2026-12-31 |
| biology | gemini-4-neon-high | 5 | - | 2026-12-31 |
| biology | gemini-4-neon-medium | 6 | - | 2026-12-31 |
| batch | claude-opus-4-8 | 1 | - | 2026-12-31 |
| batch | gpt-6.2-sol | 2 | - | 2026-12-31 |
| batch | claude-opus-4-6 | 3 | - | 2026-12-31 |
| batch | gpt-6.2-astra | 4 | - | 2026-12-31 |
| batch | gemini-4-neon-high | 5 | - | 2026-12-31 |
| batch | claude-haiku-5-5 | 6 | - | 2026-12-31 |
| batch | gemini-4-neon-medium | 7 | - | 2026-12-31 |
| batch | gemini-4-carbon-high | 8 | - | 2026-12-31 |
| batch | claude-fable-5-2 | 9 | - | 2026-12-31 |
| batch | claude-fable-5-1 | 10 | - | 2026-12-31 |
| batch | gemini-4-hydrogen-medium | 11 | - | 2026-12-31 |
| batch | gemini-4-hydrogen-high | 12 | - | 2026-12-31 |
| batch | claude-sonnet-5-6 | 13 | - | 2026-12-31 |
| batch | gemini-3.8-flash-high | 14 | - | 2026-12-31 |
| batch | gemini-3.8-flash-medium | 15 | - | 2026-12-31 |
| batch | claude-opus-5-6 | 16 | - | 2026-12-31 |
| batch | claude-haiku-4-5-20251001 | 17 | - | 2026-12-31 |
| writing | claude-opus-5-6 | 1 | - | 2026-12-31 |
| ideation | claude-fable-5-2 | 1 | - | 2026-12-31 |
| ideation | gpt-6.2-astra | 2 | - | 2026-12-31 |
| ideation | claude-opus-5-6 | 3 | - | 2026-12-31 |
| ideation | gemini-3.8-flash-high | 4 | - | 2026-12-31 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2026-12-31 |
| ideation | gemini-4-neon-high | 6 | - | 2026-12-31 |
| ideation | gemini-4-neon-medium | 7 | - | 2026-12-31 |
| design | claude-opus-5-6 | 1 | - | 2026-12-31 |
| design | claude-fable-5-2 | 2 | - | 2026-12-31 |
| design | gemini-3.8-flash-high | 3 | - | 2026-12-31 |
| design | gemini-3.8-flash-medium | 4 | - | 2026-12-31 |
| design | gemini-4-neon-high | 5 | - | 2026-12-31 |
| design | gemini-4-neon-medium | 6 | - | 2026-12-31 |
| design | gpt-6.2-astra | 7 | - | 2026-12-31 |
| design | gpt-6.2-sol | 8 | - | 2026-12-31 |
| judge | gpt-6.2-astra | 1 | - | 2026-12-31 |
| judge | gemini-4-neon-medium | 2 | - | 2026-12-31 |
| judge | claude-opus-5-6 | 3 | - | 2026-12-31 |
| judge | claude-fable-5-2 | 4 | - | 2026-12-31 |
| judge | claude-sonnet-5-6 | 5 | - | 2026-12-31 |
| judge | gpt-6.2-sol | 6 | - | 2026-12-31 |
| judge | gemini-3.8-flash-high | 7 | - | 2026-12-31 |
| judge | gemini-3.8-flash-medium | 8 | - | 2026-12-31 |
| judge | gemini-4-neon-high | 9 | - | 2026-12-31 |
| taste | claude-opus-5-6 | 1 | - | 2027-01-01 |
| taste | claude-fable-5-2 | 2 | - | 2027-01-01 |
| taste | gemini-3.8-flash-high | 3 | - | 2027-01-01 |
| taste | gemini-3.8-flash-medium | 4 | - | 2027-01-01 |
| taste | gemini-4-neon-high | 5 | - | 2027-01-01 |
| taste | gemini-4-neon-medium | 6 | - | 2027-01-01 |
| review | gemini-4-neon-medium | 1 | - | 2027-01-01 |
| review | gpt-6.2-astra | 2 | - | 2027-01-01 |
| review | gpt-6.3-astra | 3 | - | 2027-01-01 |
| review | gpt-6.2-sol | 4 | - | 2027-01-01 |
| review | gemini-4-neon-high | 5 | - | 2027-01-01 |
| review | claude-fable-5-2 | 6 | - | 2027-01-01 |
| review | gemini-4-carbon-high | 7 | - | 2027-01-01 |
| review | claude-opus-5-6 | 8 | - | 2027-01-01 |
| review | claude-sonnet-5-6 | 9 | - | 2027-01-01 |
| review | gemini-3.8-flash-high | 10 | - | 2027-01-01 |
| review | gemini-3.8-flash-medium | 11 | - | 2027-01-01 |
| review | gemini-4-hydrogen-medium | 12 | - | 2027-01-01 |
| review | claude-fable-5-1 | 13 | - | 2027-01-01 |
| review | gpt-5.6-sol | 14 | - | 2027-01-01 |
| mechanical | claude-haiku-5-5 | 1 | - | 2027-01-01 |
| mechanical | claude-opus-5-6 | 2 | - | 2027-01-01 |
| mechanical | gpt-6.2-sol | 3 | - | 2027-01-01 |
| mechanical | gemini-4-neon-medium | 4 | - | 2027-01-01 |
| mechanical | claude-sonnet-5-6 | 5 | - | 2027-01-01 |
| mechanical | gemini-3.8-flash-high | 6 | - | 2027-01-01 |
| mechanical | gemini-3.8-flash-medium | 7 | - | 2027-01-01 |
| mechanical | gemini-4-hydrogen-high | 8 | - | 2027-01-01 |
| mechanical | gemini-4-hydrogen-medium | 9 | - | 2027-01-01 |
| mechanical | claude-fable-5-2 | 10 | - | 2027-01-01 |
| mechanical | gemini-4-neon-high | 11 | - | 2027-01-01 |
| mechanical | gpt-6.3-astra | 12 | - | 2027-01-01 |
| builder | gemini-4-neon-high | 1 | - | 2027-01-01 |
| builder | gemini-4-neon-medium | 2 | - | 2027-01-01 |
| builder | gpt-6.2-sol | 3 | - | 2027-01-01 |
| builder | gemini-4-carbon-high | 4 | - | 2027-01-01 |
| builder | claude-opus-5-6 | 5 | - | 2027-01-01 |
| builder | claude-sonnet-5-6 | 6 | - | 2027-01-01 |
| builder | gemini-3.8-flash-high | 7 | - | 2027-01-01 |
| builder | gemini-3.8-flash-medium | 8 | - | 2027-01-01 |
| builder | gpt-6.2-astra | 9 | - | 2027-01-01 |
| builder | gpt-6.3-astra | 10 | - | 2027-01-01 |
| builder | openai/gpt-6 | 11 | - | 2027-01-01 |
| builder | claude-fable-5-1 | 12 | - | 2027-01-01 |
| builder | claude-fable-5-2 | 13 | - | 2027-01-01 |
| cheap | gpt-6-luna | 1 | - | 2027-01-01 |
| cheap | claude-haiku-5-5 | 2 | - | 2027-01-01 |
| cheap | gemini-3.8-flash-high | 3 | - | 2027-01-01 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2027-01-01 |
| cheap | gemini-4-hydrogen-high | 5 | - | 2027-01-01 |
| cheap | gemini-4-hydrogen-medium | 6 | - | 2027-01-01 |
| biology | claude-opus-5-6 | 1 | - | 2027-01-01 |
| biology | gpt-6.2-astra | 2 | - | 2027-01-01 |
| biology | gemini-3.8-flash-high | 3 | - | 2027-01-01 |
| biology | gemini-3.8-flash-medium | 4 | - | 2027-01-01 |
| biology | gemini-4-neon-high | 5 | - | 2027-01-01 |
| biology | gemini-4-neon-medium | 6 | - | 2027-01-01 |
| batch | gpt-6.2-sol | 1 | - | 2027-01-01 |
| batch | claude-opus-4-8 | 2 | - | 2027-01-01 |
| batch | claude-opus-4-6 | 3 | - | 2027-01-01 |
| batch | gpt-6.2-astra | 4 | - | 2027-01-01 |
| batch | gemini-4-neon-high | 5 | - | 2027-01-01 |
| batch | claude-haiku-5-5 | 6 | - | 2027-01-01 |
| batch | gemini-4-neon-medium | 7 | - | 2027-01-01 |
| batch | gemini-4-carbon-high | 8 | - | 2027-01-01 |
| batch | claude-fable-5-2 | 9 | - | 2027-01-01 |
| batch | claude-fable-5-1 | 10 | - | 2027-01-01 |
| batch | gemini-4-hydrogen-medium | 11 | - | 2027-01-01 |
| batch | gemini-4-hydrogen-high | 12 | - | 2027-01-01 |
| batch | claude-sonnet-5-6 | 13 | - | 2027-01-01 |
| batch | gemini-3.8-flash-high | 14 | - | 2027-01-01 |
| batch | gemini-3.8-flash-medium | 15 | - | 2027-01-01 |
| batch | claude-opus-5-6 | 16 | - | 2027-01-01 |
| batch | claude-haiku-4-5-20251001 | 17 | - | 2027-01-01 |
| writing | claude-opus-5-6 | 1 | - | 2027-01-01 |
| ideation | claude-fable-5-2 | 1 | - | 2027-01-01 |
| ideation | gpt-6.2-astra | 2 | - | 2027-01-01 |
| ideation | claude-opus-5-6 | 3 | - | 2027-01-01 |
| ideation | gemini-3.8-flash-high | 4 | - | 2027-01-01 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2027-01-01 |
| ideation | gemini-4-neon-high | 6 | - | 2027-01-01 |
| ideation | gemini-4-neon-medium | 7 | - | 2027-01-01 |
| design | claude-opus-5-6 | 1 | - | 2027-01-01 |
| design | claude-fable-5-2 | 2 | - | 2027-01-01 |
| design | gemini-3.8-flash-high | 3 | - | 2027-01-01 |
| design | gemini-3.8-flash-medium | 4 | - | 2027-01-01 |
| design | gemini-4-neon-high | 5 | - | 2027-01-01 |
| design | gemini-4-neon-medium | 6 | - | 2027-01-01 |
| design | gpt-6.2-astra | 7 | - | 2027-01-01 |
| design | gpt-6.2-sol | 8 | - | 2027-01-01 |
| judge | gpt-6.2-astra | 1 | - | 2027-01-01 |
| judge | gemini-4-neon-medium | 2 | - | 2027-01-01 |
| judge | claude-opus-5-6 | 3 | - | 2027-01-01 |
| judge | claude-fable-5-2 | 4 | - | 2027-01-01 |
| judge | claude-sonnet-5-6 | 5 | - | 2027-01-01 |
| judge | gpt-6.2-sol | 6 | - | 2027-01-01 |
| judge | gemini-3.8-flash-high | 7 | - | 2027-01-01 |
| judge | gemini-3.8-flash-medium | 8 | - | 2027-01-01 |
| judge | gemini-4-neon-high | 9 | - | 2027-01-01 |
| taste | claude-opus-5-6 | 1 | - | 2027-01-02 |
| taste | claude-fable-5-2 | 2 | - | 2027-01-02 |
| taste | gemini-3.8-flash-high | 3 | - | 2027-01-02 |
| taste | gemini-3.8-flash-medium | 4 | - | 2027-01-02 |
| taste | gemini-4-neon-high | 5 | - | 2027-01-02 |
| taste | gemini-4-neon-medium | 6 | - | 2027-01-02 |
| review | gemini-4-neon-medium | 1 | - | 2027-01-02 |
| review | gpt-6.2-astra | 2 | - | 2027-01-02 |
| review | gpt-6.3-astra | 3 | - | 2027-01-02 |
| review | gpt-6.2-sol | 4 | - | 2027-01-02 |
| review | gemini-4-neon-high | 5 | - | 2027-01-02 |
| review | claude-fable-5-2 | 6 | - | 2027-01-02 |
| review | gemini-4-carbon-high | 7 | - | 2027-01-02 |
| review | claude-opus-5-6 | 8 | - | 2027-01-02 |
| review | claude-sonnet-5-6 | 9 | - | 2027-01-02 |
| review | gemini-3.8-flash-high | 10 | - | 2027-01-02 |
| review | gemini-3.8-flash-medium | 11 | - | 2027-01-02 |
| review | gemini-4-hydrogen-medium | 12 | - | 2027-01-02 |
| review | claude-fable-5-1 | 13 | - | 2027-01-02 |
| review | gpt-5.6-sol | 14 | - | 2027-01-02 |
| mechanical | claude-haiku-5-5 | 1 | - | 2027-01-02 |
| mechanical | claude-opus-5-6 | 2 | - | 2027-01-02 |
| mechanical | gpt-6.2-sol | 3 | - | 2027-01-02 |
| mechanical | gemini-4-neon-medium | 4 | - | 2027-01-02 |
| mechanical | claude-sonnet-5-6 | 5 | - | 2027-01-02 |
| mechanical | gemini-3.8-flash-high | 6 | - | 2027-01-02 |
| mechanical | gemini-3.8-flash-medium | 7 | - | 2027-01-02 |
| mechanical | gemini-4-hydrogen-high | 8 | - | 2027-01-02 |
| mechanical | gemini-4-hydrogen-medium | 9 | - | 2027-01-02 |
| mechanical | claude-fable-5-2 | 10 | - | 2027-01-02 |
| mechanical | gemini-4-neon-high | 11 | - | 2027-01-02 |
| mechanical | gpt-6.3-astra | 12 | - | 2027-01-02 |
| builder | gemini-4-neon-high | 1 | - | 2027-01-02 |
| builder | gemini-4-neon-medium | 2 | - | 2027-01-02 |
| builder | gpt-6.2-sol | 3 | - | 2027-01-02 |
| builder | gemini-4-carbon-high | 4 | - | 2027-01-02 |
| builder | claude-opus-5-6 | 5 | - | 2027-01-02 |
| builder | claude-sonnet-5-6 | 6 | - | 2027-01-02 |
| builder | gemini-3.8-flash-high | 7 | - | 2027-01-02 |
| builder | gemini-3.8-flash-medium | 8 | - | 2027-01-02 |
| builder | gpt-6.2-astra | 9 | - | 2027-01-02 |
| builder | gpt-6.3-astra | 10 | - | 2027-01-02 |
| builder | openai/gpt-6 | 11 | - | 2027-01-02 |
| builder | claude-fable-5-1 | 12 | - | 2027-01-02 |
| builder | claude-fable-5-2 | 13 | - | 2027-01-02 |
| cheap | gpt-6-luna | 1 | - | 2027-01-02 |
| cheap | claude-haiku-5-5 | 2 | - | 2027-01-02 |
| cheap | gemini-3.8-flash-high | 3 | - | 2027-01-02 |
| cheap | gemini-3.8-flash-medium | 4 | - | 2027-01-02 |
| cheap | gemini-4-hydrogen-high | 5 | - | 2027-01-02 |
| cheap | gemini-4-hydrogen-medium | 6 | - | 2027-01-02 |
| biology | claude-opus-5-6 | 1 | - | 2027-01-02 |
| biology | gpt-6.2-astra | 2 | - | 2027-01-02 |
| biology | gemini-3.8-flash-high | 3 | - | 2027-01-02 |
| biology | gemini-3.8-flash-medium | 4 | - | 2027-01-02 |
| biology | gemini-4-neon-high | 5 | - | 2027-01-02 |
| biology | gemini-4-neon-medium | 6 | - | 2027-01-02 |
| batch | gpt-6.2-sol | 1 | - | 2027-01-02 |
| batch | claude-opus-4-8 | 2 | - | 2027-01-02 |
| batch | claude-opus-4-6 | 3 | - | 2027-01-02 |
| batch | gpt-6.2-astra | 4 | - | 2027-01-02 |
| batch | gemini-4-neon-high | 5 | - | 2027-01-02 |
| batch | claude-haiku-5-5 | 6 | - | 2027-01-02 |
| batch | gemini-4-neon-medium | 7 | - | 2027-01-02 |
| batch | gemini-4-carbon-high | 8 | - | 2027-01-02 |
| batch | claude-fable-5-2 | 9 | - | 2027-01-02 |
| batch | claude-fable-5-1 | 10 | - | 2027-01-02 |
| batch | gemini-4-hydrogen-medium | 11 | - | 2027-01-02 |
| batch | gemini-4-hydrogen-high | 12 | - | 2027-01-02 |
| batch | claude-sonnet-5-6 | 13 | - | 2027-01-02 |
| batch | gemini-3.8-flash-high | 14 | - | 2027-01-02 |
| batch | gemini-3.8-flash-medium | 15 | - | 2027-01-02 |
| batch | claude-opus-5-6 | 16 | - | 2027-01-02 |
| batch | claude-haiku-4-5-20251001 | 17 | - | 2027-01-02 |
| writing | claude-opus-5-6 | 1 | - | 2027-01-02 |
| ideation | claude-fable-5-2 | 1 | - | 2027-01-02 |
| ideation | gpt-6.2-astra | 2 | - | 2027-01-02 |
| ideation | claude-opus-5-6 | 3 | - | 2027-01-02 |
| ideation | gemini-3.8-flash-high | 4 | - | 2027-01-02 |
| ideation | gemini-3.8-flash-medium | 5 | - | 2027-01-02 |
| ideation | gemini-4-neon-high | 6 | - | 2027-01-02 |
| ideation | gemini-4-neon-medium | 7 | - | 2027-01-02 |
| design | claude-opus-5-6 | 1 | - | 2027-01-02 |
| design | claude-fable-5-2 | 2 | - | 2027-01-02 |
| design | gemini-3.8-flash-high | 3 | - | 2027-01-02 |
| design | gemini-3.8-flash-medium | 4 | - | 2027-01-02 |
| design | gemini-4-neon-high | 5 | - | 2027-01-02 |
| design | gemini-4-neon-medium | 6 | - | 2027-01-02 |
| design | gpt-6.2-astra | 7 | - | 2027-01-02 |
| design | gpt-6.2-sol | 8 | - | 2027-01-02 |
| judge | gpt-6.2-astra | 1 | - | 2027-01-02 |
| judge | gemini-4-neon-medium | 2 | - | 2027-01-02 |
| judge | claude-opus-5-6 | 3 | - | 2027-01-02 |
| judge | claude-fable-5-2 | 4 | - | 2027-01-02 |
| judge | claude-sonnet-5-6 | 5 | - | 2027-01-02 |
| judge | gpt-6.2-sol | 6 | - | 2027-01-02 |
| judge | gemini-3.8-flash-high | 7 | - | 2027-01-02 |
| judge | gemini-3.8-flash-medium | 8 | - | 2027-01-02 |
| judge | gemini-4-neon-high | 9 | - | 2027-01-02 |

</details>

<details>
<summary>Historical held-outcome scores (before 2026-11-19)</summary>

| Role | Model | Routing order | Held score | Wilson lower score | Date |
|---|---|---:|---:|---:|---|
| taste | claude-opus-5-5 | 1 | 0.333 | 0.097 | 2026-11-03 |
| taste | claude-fable-5-1 | 2 | - | - | 2026-11-03 |
| taste | deepseek/deepseek-v4.1-flash-1017 | - | 0.0 | 0.0 | 2026-11-03 |
| taste | gpt-6.1-sol | - | 0.0 | 0.0 | 2026-11-03 |
| review | claude-opus-5-5 | 1 | - | - | 2026-11-03 |
| review | gpt-6-astra | 2 | 1.0 | 0.342 | 2026-11-03 |
| review | claude-fable-5-1 | 3 | - | - | 2026-11-03 |
| review | gpt-6.1-sol | 4 | - | - | 2026-11-03 |
| mechanical | gpt-6.1-sol | 1 | 1.0 | 0.207 | 2026-11-03 |
| mechanical | deepseek/deepseek-v4.1-flash-1017 | 2 | 1.0 | 0.438 | 2026-11-03 |
| builder | claude-opus-5-5 | 1 | 1.0 | 0.207 | 2026-11-03 |
| builder | gpt-6.1-sol | 2 | 1.0 | 0.342 | 2026-11-03 |
| builder | deepseek/deepseek-v4.1-flash-1017 | - | 0.0 | 0.0 | 2026-11-03 |
| cheap | deepseek/deepseek-v4.1-flash-1017 | 1 | - | - | 2026-11-03 |
| cheap | z-ai/glm-5.3-flash | 2 | - | - | 2026-11-03 |
| biology | moonshotai/kimi-k3.1-pro | 1 | - | - | 2026-11-03 |
| batch | gpt-6.1-sol | 1 | 0.824 | 0.748 | 2026-11-03 |
| batch | deepseek/deepseek-v4.1-flash-1017 | 2 | - | - | 2026-11-03 |
| writing | claude-opus-5-5 | 1 | 1.0 | 0.51 | 2026-11-03 |
| ideation | claude-opus-5-5 | 1 | 0.5 | 0.268 | 2026-11-03 |
| ideation | gpt-6-astra | 2 | 0.933 | 0.702 | 2026-11-03 |
| ideation | moonshotai/kimi-k3.1-pro | 3 | - | - | 2026-11-03 |
| taste | claude-opus-5-5 | 1 | - | - | 2026-11-14 |
| taste | claude-fable-5-2 | 2 | - | - | 2026-11-14 |
| review | claude-opus-5-5 | 1 | 1.0 | 0.207 | 2026-11-14 |
| review | gpt-6-astra | 2 | - | - | 2026-11-14 |
| review | claude-fable-5-2 | 3 | - | - | 2026-11-14 |
| review | gpt-6.1-sol | 4 | - | - | 2026-11-14 |
| review | gpt-5.6-sol | 5 | - | - | 2026-11-14 |
| review | moonshotai/kimi-k3.1-pro | 6 | - | - | 2026-11-14 |
| review | google/gemini-4-argon | 7 | - | - | 2026-11-14 |
| review | claude-sonnet-5-5 | 8 | - | - | 2026-11-14 |
| mechanical | gpt-6.1-sol | 1 | - | - | 2026-11-14 |
| mechanical | deepseek/deepseek-v4.1-flash-1017 | 2 | - | - | 2026-11-14 |
| builder | claude-opus-5-5 | 1 | - | - | 2026-11-14 |
| builder | gpt-6.1-sol | 2 | - | - | 2026-11-14 |
| cheap | deepseek/deepseek-v4.1-flash-1017 | 1 | - | - | 2026-11-14 |
| cheap | z-ai/glm-5.3-flash | 2 | - | - | 2026-11-14 |
| biology | moonshotai/kimi-k3.1-pro | 1 | - | - | 2026-11-14 |
| batch | gpt-6.1-sol | 1 | 1.0 | 0.867 | 2026-11-14 |
| batch | deepseek/deepseek-v4.1-flash-1017 | 2 | - | - | 2026-11-14 |
| batch | gpt-6-astra | 3 | - | - | 2026-11-14 |
| writing | claude-opus-5-5 | 1 | - | - | 2026-11-14 |
| ideation | claude-opus-5-5 | 1 | - | - | 2026-11-14 |
| ideation | gpt-6-astra | 2 | - | - | 2026-11-14 |
| ideation | moonshotai/kimi-k3.1-pro | 3 | - | - | 2026-11-14 |
| ideation | claude-fable-5-2 | 4 | 1.0 | 0.741 | 2026-11-14 |
| ideation | gpt-6.1-sol | 5 | - | - | 2026-11-14 |
| design | claude-opus-5-5 | 1 | - | - | 2026-11-14 |
| design | claude-fable-5-2 | 2 | 1.0 | 0.342 | 2026-11-14 |
| design | gpt-6.1-sol | 3 | - | - | 2026-11-14 |
| judge | claude-opus-5-5 | 1 | - | - | 2026-11-14 |
| judge | gpt-6-astra | 2 | - | - | 2026-11-14 |
| judge | claude-fable-5-2 | 3 | 0.0 | 0.0 | 2026-11-14 |
| judge | gpt-6.1-sol | 4 | - | - | 2026-11-14 |
| taste | claude-opus-5-5 | 1 | - | - | 2026-11-15 |
| taste | claude-fable-5-2 | 2 | - | - | 2026-11-15 |
| review | claude-opus-5-5 | 1 | 1.0 | 0.207 | 2026-11-15 |
| review | gpt-6-astra | 2 | - | - | 2026-11-15 |
| review | claude-fable-5-2 | 3 | - | - | 2026-11-15 |
| review | gpt-6.1-sol | 4 | - | - | 2026-11-15 |
| review | gpt-5.6-sol | 5 | - | - | 2026-11-15 |
| review | moonshotai/kimi-k3.1-pro | 6 | - | - | 2026-11-15 |
| review | google/gemini-4-argon | 7 | - | - | 2026-11-15 |
| review | claude-sonnet-5-5 | 8 | - | - | 2026-11-15 |
| mechanical | gpt-6.1-sol | 1 | - | - | 2026-11-15 |
| mechanical | deepseek/deepseek-v4.1-flash-1017 | 2 | - | - | 2026-11-15 |
| builder | claude-opus-5-5 | 1 | - | - | 2026-11-15 |
| builder | gpt-6.1-sol | 2 | - | - | 2026-11-15 |
| cheap | deepseek/deepseek-v4.1-flash-1017 | 1 | - | - | 2026-11-15 |
| cheap | z-ai/glm-5.3-flash | 2 | - | - | 2026-11-15 |
| biology | moonshotai/kimi-k3.1-pro | 1 | - | - | 2026-11-15 |
| batch | gpt-6.1-sol | 1 | 1.0 | 0.867 | 2026-11-15 |
| batch | deepseek/deepseek-v4.1-flash-1017 | 2 | - | - | 2026-11-15 |
| batch | gpt-6-astra | 3 | - | - | 2026-11-15 |
| writing | claude-opus-5-5 | 1 | - | - | 2026-11-15 |
| ideation | claude-opus-5-5 | 1 | - | - | 2026-11-15 |
| ideation | gpt-6-astra | 2 | - | - | 2026-11-15 |
| ideation | moonshotai/kimi-k3.1-pro | 3 | - | - | 2026-11-15 |
| ideation | claude-fable-5-2 | 4 | 1.0 | 0.741 | 2026-11-15 |
| ideation | gpt-6.1-sol | 5 | - | - | 2026-11-15 |
| design | claude-opus-5-5 | 1 | - | - | 2026-11-15 |
| design | claude-fable-5-2 | 2 | 1.0 | 0.438 | 2026-11-15 |
| design | gpt-6.1-sol | 3 | - | - | 2026-11-15 |
| judge | claude-opus-5-5 | 1 | - | - | 2026-11-15 |
| judge | gpt-6-astra | 2 | - | - | 2026-11-15 |
| judge | claude-fable-5-2 | 3 | 0.0 | 0.0 | 2026-11-15 |
| judge | gpt-6.1-sol | 4 | - | - | 2026-11-15 |
| taste | claude-opus-5-5 | 1 | - | - | 2026-11-16 |
| taste | claude-fable-5-2 | 2 | - | - | 2026-11-16 |
| taste | gpt-6-astra | 3 | - | - | 2026-11-16 |
| review | claude-opus-5-5 | 1 | 1.0 | 0.207 | 2026-11-16 |
| review | gpt-6-astra | 2 | - | - | 2026-11-16 |
| review | claude-fable-5-2 | 3 | - | - | 2026-11-16 |
| review | gpt-6.1-sol | 4 | - | - | 2026-11-16 |
| review | google/gemini-4-carbon | 5 | - | - | 2026-11-16 |
| review | google/gemini-4-hydrogen | 6 | - | - | 2026-11-16 |
| review | gpt-5.6-sol | 7 | - | - | 2026-11-16 |
| review | moonshotai/kimi-k3.1-pro | 8 | - | - | 2026-11-16 |
| review | google/gemini-4-argon | 9 | - | - | 2026-11-16 |
| review | claude-sonnet-5-5 | 10 | - | - | 2026-11-16 |
| mechanical | gpt-6.1-sol | 1 | - | - | 2026-11-16 |
| mechanical | deepseek/deepseek-v4.1-flash-1017 | 2 | - | - | 2026-11-16 |
| mechanical | google/gemini-4-carbon | 3 | - | - | 2026-11-16 |
| mechanical | google/gemini-4-hydrogen | 4 | - | - | 2026-11-16 |
| builder | claude-opus-5-5 | 1 | - | - | 2026-11-16 |
| builder | gpt-6.1-sol | 2 | - | - | 2026-11-16 |
| cheap | deepseek/deepseek-v4.1-flash-1017 | 1 | - | - | 2026-11-16 |
| cheap | z-ai/glm-5.3-flash | 2 | - | - | 2026-11-16 |
| biology | moonshotai/kimi-k3.1-pro | 1 | - | - | 2026-11-16 |
| batch | gpt-6.1-sol | 1 | 1.0 | 0.867 | 2026-11-16 |
| batch | deepseek/deepseek-v4.1-flash-1017 | 2 | - | - | 2026-11-16 |
| batch | google/gemini-4-carbon | 3 | - | - | 2026-11-16 |
| batch | google/gemini-4-hydrogen | 4 | - | - | 2026-11-16 |
| batch | gpt-6-astra | 5 | - | - | 2026-11-16 |
| writing | claude-opus-5-5 | 1 | - | - | 2026-11-16 |
| ideation | claude-opus-5-5 | 1 | 1.0 | 0.342 | 2026-11-16 |
| ideation | gpt-6-astra | 2 | - | - | 2026-11-16 |
| ideation | moonshotai/kimi-k3.1-pro | 3 | - | - | 2026-11-16 |
| ideation | google/gemini-4-carbon | 4 | - | - | 2026-11-16 |
| ideation | google/gemini-4-hydrogen | 5 | - | - | 2026-11-16 |
| ideation | claude-fable-5-2 | 6 | 1.0 | 0.741 | 2026-11-16 |
| ideation | gpt-6.1-sol | 7 | - | - | 2026-11-16 |
| design | claude-opus-5-5 | 1 | - | - | 2026-11-16 |
| design | claude-fable-5-2 | 2 | 1.0 | 0.438 | 2026-11-16 |
| design | google/gemini-4-carbon | 3 | - | - | 2026-11-16 |
| design | google/gemini-4-hydrogen | 4 | - | - | 2026-11-16 |
| design | gpt-6.1-sol | 5 | - | - | 2026-11-16 |
| judge | claude-opus-5-5 | 1 | - | - | 2026-11-16 |
| judge | gpt-6-astra | 2 | - | - | 2026-11-16 |
| judge | claude-fable-5-2 | 3 | 0.0 | 0.0 | 2026-11-16 |
| judge | gpt-6.1-sol | 4 | - | - | 2026-11-16 |
| judge | google/gemini-4-carbon | 5 | - | - | 2026-11-16 |
| judge | google/gemini-4-hydrogen | 6 | - | - | 2026-11-16 |
| taste | claude-opus-5-5 | 1 | - | - | 2026-11-17 |
| taste | claude-fable-5-2 | 2 | - | - | 2026-11-17 |
| taste | gpt-6-astra | 3 | - | - | 2026-11-17 |
| review | claude-opus-5-5 | 1 | 1.0 | 0.207 | 2026-11-17 |
| review | gpt-6-astra | 2 | 0.6 | 0.231 | 2026-11-17 |
| review | claude-fable-5-2 | 3 | - | - | 2026-11-17 |
| review | gpt-6.1-sol | 4 | 0.8 | 0.376 | 2026-11-17 |
| review | google/gemini-4-carbon | 5 | - | - | 2026-11-17 |
| review | google/gemini-4-hydrogen | 6 | - | - | 2026-11-17 |
| review | gpt-5.6-sol | 7 | - | - | 2026-11-17 |
| review | moonshotai/kimi-k3.1-pro | 8 | - | - | 2026-11-17 |
| review | google/gemini-4-argon | 9 | - | - | 2026-11-17 |
| review | gpt-6.2-astra | 10 | - | - | 2026-11-17 |
| review | claude-sonnet-5-5 | 11 | - | - | 2026-11-17 |
| mechanical | gpt-6.1-sol | 1 | - | - | 2026-11-17 |
| mechanical | deepseek/deepseek-v4.1-flash-1017 | 2 | - | - | 2026-11-17 |
| mechanical | google/gemini-4-carbon | 3 | - | - | 2026-11-17 |
| mechanical | google/gemini-4-hydrogen | 4 | - | - | 2026-11-17 |
| builder | claude-opus-5-5 | 1 | - | - | 2026-11-17 |
| builder | gpt-6.1-sol | 2 | - | - | 2026-11-17 |
| cheap | deepseek/deepseek-v4.1-flash-1017 | 1 | - | - | 2026-11-17 |
| cheap | z-ai/glm-5.3-flash | 2 | - | - | 2026-11-17 |
| biology | moonshotai/kimi-k3.1-pro | 1 | - | - | 2026-11-17 |
| batch | gpt-6.1-sol | 1 | 1.0 | 0.867 | 2026-11-17 |
| batch | deepseek/deepseek-v4.1-flash-1017 | 2 | - | - | 2026-11-17 |
| batch | google/gemini-4-carbon | 3 | - | - | 2026-11-17 |
| batch | google/gemini-4-hydrogen | 4 | - | - | 2026-11-17 |
| batch | gpt-6-astra | 5 | - | - | 2026-11-17 |
| writing | claude-opus-5-5 | 1 | - | - | 2026-11-17 |
| ideation | claude-opus-5-5 | 1 | 1.0 | 0.342 | 2026-11-17 |
| ideation | gpt-6-astra | 2 | - | - | 2026-11-17 |
| ideation | moonshotai/kimi-k3.1-pro | 3 | - | - | 2026-11-17 |
| ideation | google/gemini-4-carbon | 4 | - | - | 2026-11-17 |
| ideation | google/gemini-4-hydrogen | 5 | - | - | 2026-11-17 |
| ideation | claude-fable-5-2 | 6 | 1.0 | 0.741 | 2026-11-17 |
| ideation | gpt-6.1-sol | 7 | - | - | 2026-11-17 |
| design | claude-opus-5-5 | 1 | - | - | 2026-11-17 |
| design | claude-fable-5-2 | 2 | 1.0 | 0.438 | 2026-11-17 |
| design | google/gemini-4-carbon | 3 | - | - | 2026-11-17 |
| design | google/gemini-4-hydrogen | 4 | - | - | 2026-11-17 |
| design | gpt-6.1-sol | 5 | - | - | 2026-11-17 |
| judge | claude-opus-5-5 | 1 | - | - | 2026-11-17 |
| judge | gpt-6-astra | 2 | 1.0 | 0.61 | 2026-11-17 |
| judge | claude-fable-5-2 | 3 | 0.0 | 0.0 | 2026-11-17 |
| judge | gpt-6.1-sol | 4 | 0.833 | 0.436 | 2026-11-17 |
| judge | google/gemini-4-carbon | 5 | - | - | 2026-11-17 |
| judge | google/gemini-4-hydrogen | 6 | - | - | 2026-11-17 |
| judge | gpt-6.2-astra | 7 | - | - | 2026-11-17 |
| taste | claude-opus-5-5 | 1 | - | - | 2026-11-18 |
| taste | claude-fable-5-2 | 2 | - | - | 2026-11-18 |
| review | claude-opus-5-5 | 1 | 1.0 | 0.566 | 2026-11-18 |
| review | gpt-6.2-astra | 2 | - | - | 2026-11-18 |
| review | claude-fable-5-2 | 3 | - | - | 2026-11-18 |
| review | gpt-6.2-sol | 4 | - | - | 2026-11-18 |
| review | gpt-5.6-sol | 5 | - | - | 2026-11-18 |
| review | moonshotai/kimi-k3.1-pro | 6 | - | - | 2026-11-18 |
| review | claude-sonnet-5-5 | 7 | - | - | 2026-11-18 |
| review | gpt-6-astra | 8 | - | - | 2026-11-18 |
| review | gpt-6.1-sol | 9 | - | - | 2026-11-18 |
| review | google/gemini-4-argon | - | - | - | 2026-11-18 |
| review | google/gemini-4-hydrogen | - | - | - | 2026-11-18 |
| mechanical | gpt-6.2-sol | 1 | - | - | 2026-11-18 |
| mechanical | deepseek/deepseek-v4.1-flash-1017 | 2 | - | - | 2026-11-18 |
| mechanical | gpt-6.1-sol | 3 | - | - | 2026-11-18 |
| builder | claude-opus-5-5 | 1 | - | - | 2026-11-18 |
| builder | gpt-6.2-sol | 2 | - | - | 2026-11-18 |
| builder | gpt-6.1-sol | 3 | - | - | 2026-11-18 |
| cheap | deepseek/deepseek-v4.1-flash-1017 | 1 | - | - | 2026-11-18 |
| cheap | z-ai/glm-5.3-flash | 2 | - | - | 2026-11-18 |
| biology | moonshotai/kimi-k3.1-pro | 1 | - | - | 2026-11-18 |
| batch | gpt-6.2-sol | 1 | - | - | 2026-11-18 |
| batch | deepseek/deepseek-v4.1-flash-1017 | 2 | - | - | 2026-11-18 |
| batch | gpt-6.1-sol | 3 | 1.0 | 0.867 | 2026-11-18 |
| writing | claude-opus-5-5 | 1 | - | - | 2026-11-18 |
| ideation | claude-opus-5-5 | 1 | 1.0 | 0.342 | 2026-11-18 |
| ideation | gpt-6.2-astra | 2 | - | - | 2026-11-18 |
| ideation | moonshotai/kimi-k3.1-pro | 3 | - | - | 2026-11-18 |
| ideation | claude-fable-5-2 | 4 | 1.0 | 0.741 | 2026-11-18 |
| ideation | gpt-6-astra | 5 | - | - | 2026-11-18 |
| design | claude-opus-5-5 | 1 | - | - | 2026-11-18 |
| design | claude-fable-5-2 | 2 | 1.0 | 0.438 | 2026-11-18 |
| judge | claude-opus-5-5 | 1 | - | - | 2026-11-18 |
| judge | gpt-6.2-astra | 2 | - | - | 2026-11-18 |
| judge | claude-fable-5-2 | 3 | 0.0 | 0.0 | 2026-11-18 |
| judge | gpt-6.2-sol | 4 | - | - | 2026-11-18 |
| judge | gpt-6-astra | 5 | - | - | 2026-11-18 |
| judge | gpt-6.1-sol | 6 | - | - | 2026-11-18 |
| taste | claude-opus-5-5 | 1 | - | - | 2026-11-19 |
| taste | claude-fable-5-2 | 2 | - | - | 2026-11-19 |
| review | claude-opus-5-5 | 1 | 1.0 | 0.566 | 2026-11-19 |
| review | gpt-6.2-astra | 2 | - | - | 2026-11-19 |
| review | claude-fable-5-2 | 3 | - | - | 2026-11-19 |
| review | gpt-6.2-sol | 4 | - | - | 2026-11-19 |
| review | gpt-5.6-sol | 5 | - | - | 2026-11-19 |
| review | moonshotai/kimi-k3.1-pro | 6 | - | - | 2026-11-19 |
| review | claude-sonnet-5-5 | 7 | - | - | 2026-11-19 |
| review | gpt-6-astra | 8 | - | - | 2026-11-19 |
| review | gpt-6.1-sol | 9 | - | - | 2026-11-19 |
| review | google/gemini-4-argon | - | - | - | 2026-11-19 |
| review | google/gemini-4-hydrogen | - | - | - | 2026-11-19 |
| mechanical | gpt-6.2-sol | 1 | - | - | 2026-11-19 |
| mechanical | deepseek/deepseek-v4.1-flash-1017 | 2 | - | - | 2026-11-19 |
| mechanical | gpt-6.1-sol | 3 | - | - | 2026-11-19 |
| builder | claude-opus-5-5 | 1 | - | - | 2026-11-19 |
| builder | gpt-6.2-sol | 2 | - | - | 2026-11-19 |
| builder | gpt-6.1-sol | 3 | - | - | 2026-11-19 |
| cheap | deepseek/deepseek-v4.1-flash-1017 | 1 | - | - | 2026-11-19 |
| cheap | z-ai/glm-5.3-flash | 2 | - | - | 2026-11-19 |
| biology | moonshotai/kimi-k3.1-pro | 1 | - | - | 2026-11-19 |
| batch | gpt-6.2-sol | 1 | - | - | 2026-11-19 |
| batch | deepseek/deepseek-v4.1-flash-1017 | 2 | - | - | 2026-11-19 |
| batch | gpt-6.1-sol | 3 | 1.0 | 0.867 | 2026-11-19 |
| writing | claude-opus-5-5 | 1 | - | - | 2026-11-19 |
| ideation | claude-opus-5-5 | 1 | 1.0 | 0.342 | 2026-11-19 |
| ideation | gpt-6.2-astra | 2 | - | - | 2026-11-19 |
| ideation | moonshotai/kimi-k3.1-pro | 3 | - | - | 2026-11-19 |
| ideation | claude-fable-5-2 | 4 | 1.0 | 0.741 | 2026-11-19 |
| ideation | gpt-6-astra | 5 | - | - | 2026-11-19 |
| design | claude-opus-5-5 | 1 | - | - | 2026-11-19 |
| design | claude-fable-5-2 | 2 | 1.0 | 0.438 | 2026-11-19 |
| judge | claude-opus-5-5 | 1 | - | - | 2026-11-19 |
| judge | gpt-6.2-astra | 2 | - | - | 2026-11-19 |
| judge | claude-fable-5-2 | 3 | 0.0 | 0.0 | 2026-11-19 |
| judge | gpt-6.2-sol | 4 | - | - | 2026-11-19 |
| judge | gpt-6-astra | 5 | - | - | 2026-11-19 |
| judge | gpt-6.1-sol | 6 | - | - | 2026-11-19 |

</details>

## Recorded observation scores

Historical 0–4 labels; these are not the pass rates above.

| Role | Model | Scores | Date |
|---|---|---|---|
| batch | gpt-6.1-sol | 0, 0, 4, 4, 4, 4 | 2026-10-19 |
| batch | gpt-6.1-sol | 4, 4, 4 | 2026-10-20 |
| batch | gpt-6.1-sol | 4, 4, 4, 4 | 2026-10-22 |
| batch | gpt-6.1-sol | 0, 0, 0 | 2026-10-25 |
| batch | gpt-6.1-sol | 0, 4 | 2026-10-26 |
| batch | gpt-6.1-sol | 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 4, 4, 4, 4 | 2026-10-30 |
| batch | gpt-6.1-sol | 4, 4, 4 | 2026-10-31 |
| batch | gpt-6.1-sol | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-01 |
| batch | gpt-6.1-sol | 0, 0, 0, 0, 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-02 |
| batch | gpt-6.1-sol | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-03 |
| builder | claude-opus-5-5 | 4 | 2026-10-15 |
| builder | deepseek/deepseek-v4.1-flash-1017 | 1, 2 | 2026-10-25 |
| builder | gpt-6.1-sol | 2, 3, 4 | 2026-10-25 |
| ideation | claude-opus-5-5 | 0, 0, 0, 0, 0, 0, 0, 4, 4, 4, 4, 4, 4, 4 | 2026-11-02 |
| ideation | gpt-6-astra | 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-02 |
| mechanical | deepseek/deepseek-v4.1-flash-1017 | 3, 4, 4 | 2026-10-25 |
| mechanical | gpt-6.1-sol | 4 | 2026-10-25 |
| review | gpt-6-astra | 3 | 2026-10-25 |
| review | gpt-6-astra | 4 | 2026-11-02 |
| taste | claude-opus-5-5 | 0, 0, 4, 4 | 2026-11-02 |
| taste | claude-opus-5-5 | 0, 0 | 2026-11-03 |
| taste | deepseek/deepseek-v4.1-flash-1017 | 1 | 2026-10-25 |
| taste | gpt-6.1-sol | 1 | 2026-10-25 |
| writing | claude-opus-5-5 | 4, 4, 4, 4 | 2026-11-02 |
| judge | gpt-6-astra | 4, 4, 4, 4, 4, 4 | 2026-11-17 |
| judge | gpt-6.1-sol | 0, 4, 4, 4, 4, 4 | 2026-11-17 |
| judge | gpt-6.2-astra | 4, 4, 4, 4, 4, 4 | 2026-11-17 |
| review | gpt-6-astra | 0, 0, 4, 4, 4 | 2026-11-17 |
| review | gpt-6.1-sol | 0, 4, 4, 4, 4 | 2026-11-17 |
| review | gpt-6.2-astra | 4, 4, 4, 4, 4 | 2026-11-17 |
| review | gemini-3.8-flash-high | 0 | 2026-11-23 |
| review | gemini-3.8-flash-low | 0 | 2026-11-23 |
| review | gemini-3.8-flash-medium | 0 | 2026-11-23 |
| review | gemini-4-argon-medium | 0 | 2026-11-23 |
| review | gemini-4-hydrogen-medium | 0 | 2026-11-23 |
| review | gemini-4-neon-medium | 0 | 2026-11-23 |
| review | google/gemini-4-hydrogen | 0, 0 | 2026-11-23 |
| review | claude-sonnet-5-5 | 0 | 2026-11-23 |
| builder | gemini-4-neon-high | 2 | 2026-11-27 |
| builder | gpt-6.3-astra | 4 | 2026-12-20 |
| builder | gpt-6.3-astra | 4, 4, 4 | 2026-12-22 |
| builder | gpt-6.3-astra | 4 | 2026-12-23 |
| builder | gpt-6.3-astra | 4 | 2026-12-24 |
| builder | gpt-6.3-astra | 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-25 |
| builder | gpt-6.3-astra | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-26 |
| builder | gpt-6.3-astra | 4 | 2026-12-27 |
| builder | openai/gpt-6 | 4 | 2026-12-19 |
| batch | claude-fable-5-1 | 4 | 2026-10-22 |
| batch | claude-fable-5-1 | 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-02 |
| batch | claude-fable-5-2 | 4 | 2026-11-12 |
| batch | claude-fable-5-2 | 4 | 2026-11-27 |
| batch | claude-fable-5-2 | 0, 0, 0, 0, 4 | 2026-12-01 |
| batch | claude-fable-5-2 | 0, 0, 4 | 2026-12-02 |
| batch | claude-fable-5-2 | 4, 4, 4, 4, 4 | 2026-12-15 |
| batch | claude-fable-5-2 | 0, 0, 0, 0, 0, 0, 0, 0, 0, 4, 4, 4, 4 | 2026-12-16 |
| batch | claude-fable-5-2 | 0, 4, 4, 4, 4 | 2026-12-19 |
| batch | claude-haiku-4-5-20251001 | 0 | 2026-08-12 |
| batch | claude-haiku-5-5 | 4 | 2026-10-21 |
| batch | claude-haiku-5-5 | 4 | 2026-10-22 |
| batch | claude-haiku-5-5 | 4 | 2026-10-28 |
| batch | claude-haiku-5-5 | 4, 4 | 2026-10-30 |
| batch | claude-haiku-5-5 | 4 | 2026-11-01 |
| batch | claude-haiku-5-5 | 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-02 |
| batch | claude-haiku-5-5 | 4 | 2026-11-04 |
| batch | claude-haiku-5-5 | 4 | 2026-11-09 |
| batch | claude-haiku-5-5 | 4 | 2026-11-16 |
| batch | claude-haiku-5-5 | 4 | 2026-12-04 |
| batch | claude-opus-4-6 | 4, 4, 4, 4, 4, 4 | 2026-11-03 |
| batch | claude-opus-4-6 | 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-04 |
| batch | claude-opus-4-6 | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-05 |
| batch | claude-opus-4-6 | 4, 4 | 2026-12-30 |
| batch | claude-opus-4-8 | 4 | 2026-11-26 |
| batch | claude-opus-4-8 | 4 | 2026-11-28 |
| batch | claude-opus-4-8 | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-17 |
| batch | claude-opus-5-5 | 4, 4, 4, 4, 4 | 2026-10-21 |
| batch | claude-opus-5-5 | 2, 4, 4, 4 | 2026-10-22 |
| batch | claude-opus-5-5 | 4, 4 | 2026-10-27 |
| batch | claude-opus-5-5 | 4 | 2026-11-01 |
| batch | claude-opus-5-5 | 0, 0, 0, 0, 0, 0, 4, 4, 4, 4, 4, 4, 4 | 2026-11-02 |
| batch | claude-opus-5-5 | 4 | 2026-11-04 |
| batch | claude-opus-5-5 | 0, 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-05 |
| batch | claude-opus-5-5 | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-06 |
| batch | claude-opus-5-5 | 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-07 |
| batch | claude-opus-5-5 | 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-08 |
| batch | claude-opus-5-5 | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-09 |
| batch | claude-opus-5-5 | 0, 0, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-10 |
| batch | claude-opus-5-5 | 0, 4, 4, 4, 4, 4, 4, 4 | 2026-11-11 |
| batch | claude-opus-5-5 | 4, 4 | 2026-11-12 |
| batch | claude-opus-5-5 | 4, 4, 4, 4, 4, 4, 4 | 2026-11-13 |
| batch | claude-opus-5-5 | 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-14 |
| batch | claude-opus-5-5 | 4 | 2026-11-15 |
| batch | claude-opus-5-5 | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-16 |
| batch | claude-opus-5-5 | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-17 |
| batch | claude-opus-5-5 | 0, 0, 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-18 |
| batch | claude-opus-5-5 | 0, 0, 0, 0, 0, 0, 0, 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-19 |
| batch | claude-opus-5-5 | 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-20 |
| batch | claude-opus-5-5 | 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-22 |
| batch | claude-opus-5-5 | 4, 4, 4 | 2026-11-23 |
| batch | claude-opus-5-5 | 4, 4 | 2026-11-25 |
| batch | claude-opus-5-5 | 0, 0, 0, 2, 4, 4, 4, 4 | 2026-11-26 |
| batch | claude-opus-5-5 | 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-27 |
| batch | claude-opus-5-5 | 4, 4, 4, 4, 4 | 2026-11-28 |
| batch | claude-opus-5-5 | 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-29 |
| batch | claude-opus-5-5 | 4, 4, 4, 4, 4 | 2026-11-30 |
| batch | claude-opus-5-5 | 0, 0, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-01 |
| batch | claude-opus-5-5 | 0, 4, 4, 4, 4, 4 | 2026-12-02 |
| batch | claude-opus-5-5 | 4 | 2026-12-04 |
| batch | claude-opus-5-5 | 4, 4, 4 | 2026-12-10 |
| batch | claude-opus-5-5 | 0, 0, 0, 0, 0, 0, 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-12 |
| batch | claude-opus-5-5 | 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-13 |
| batch | claude-opus-5-5 | 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-14 |
| batch | claude-opus-5-5 | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-15 |
| batch | claude-opus-5-5 | 4 | 2026-12-16 |
| batch | claude-opus-5-5 | 0, 0, 0, 0, 0, 0, 0, 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-17 |
| batch | claude-sonnet-5-5 | 0, 0, 0, 0, 0, 0, 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-06 |
| batch | claude-sonnet-5-5 | 4, 4, 4, 4 | 2026-11-09 |
| batch | claude-sonnet-5-5 | 4 | 2026-11-10 |
| batch | claude-sonnet-5-5 | 4 | 2026-11-13 |
| batch | claude-sonnet-5-5 | 0, 4, 4, 4, 4, 4, 4 | 2026-11-14 |
| batch | claude-sonnet-5-5 | 4 | 2026-11-15 |
| batch | claude-sonnet-5-5 | 4, 4, 4, 4 | 2026-11-18 |
| batch | claude-sonnet-5-5 | 2, 4, 4, 4, 4, 4, 4 | 2026-11-20 |
| batch | claude-sonnet-5-5 | 4, 4 | 2026-11-21 |
| batch | claude-sonnet-5-5 | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-22 |
| batch | claude-sonnet-5-5 | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-23 |
| batch | claude-sonnet-5-5 | 4, 4, 4, 4, 4, 4, 4 | 2026-11-24 |
| batch | claude-sonnet-5-5 | 4, 4 | 2026-11-25 |
| batch | claude-sonnet-5-5 | 4, 4 | 2026-11-26 |
| batch | claude-sonnet-5-5 | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-27 |
| batch | claude-sonnet-5-5 | 4, 4, 4 | 2026-11-28 |
| batch | claude-sonnet-5-5 | 0, 4, 4, 4, 4, 4, 4 | 2026-11-29 |
| batch | claude-sonnet-5-5 | 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-30 |
| batch | claude-sonnet-5-5 | 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 4, 4, 4 | 2026-12-01 |
| batch | claude-sonnet-5-5 | 4, 4, 4, 4, 4 | 2026-12-02 |
| batch | claude-sonnet-5-5 | 4, 4, 4 | 2026-12-03 |
| batch | claude-sonnet-5-5 | 0, 0, 4 | 2026-12-14 |
| batch | claude-sonnet-5-5 | 4 | 2026-12-15 |
| batch | gemini-4-argon-medium | 4 | 2026-11-20 |
| batch | gemini-4-carbon-high | 4, 4, 4, 4 | 2026-11-25 |
| batch | gemini-4-carbon-high | 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-26 |
| batch | gemini-4-carbon-high | 0, 2 | 2026-11-27 |
| batch | gemini-4-hydrogen-high | 0, 0, 0, 0, 0, 4, 4 | 2026-11-23 |
| batch | gemini-4-hydrogen-high | 0, 0, 0, 0, 0, 0 | 2026-11-24 |
| batch | gemini-4-hydrogen-high | 0, 0, 0 | 2026-11-25 |
| batch | gemini-4-hydrogen-medium | 0, 2, 2, 4, 4 | 2026-11-20 |
| batch | gemini-4-hydrogen-medium | 0, 0, 0, 0, 0, 0, 0 | 2026-11-22 |
| batch | gemini-4-neon-high | 4, 4, 4, 4, 4 | 2026-11-25 |
| batch | gemini-4-neon-high | 0, 0, 0, 0, 0, 0, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-26 |
| batch | gemini-4-neon-high | 0, 0, 0, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-27 |
| batch | gemini-4-neon-high | 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4 | 2026-11-28 |
| batch | gemini-4-neon-high | 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-29 |
| batch | gemini-4-neon-high | 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-30 |
| batch | gemini-4-neon-high | 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-01 |
| batch | gemini-4-neon-high | 0, 0, 0, 0, 0, 0, 0, 0, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-02 |
| batch | gemini-4-neon-high | 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-03 |
| batch | gemini-4-neon-high | 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-04 |
| batch | gemini-4-neon-high | 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-05 |
| batch | gemini-4-neon-high | 2, 4, 4 | 2026-12-06 |
| batch | gemini-4-neon-high | 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-07 |
| batch | gemini-4-neon-high | 2, 4, 4 | 2026-12-08 |
| batch | gemini-4-neon-high | 4, 4, 4, 4, 4, 4 | 2026-12-10 |
| batch | gemini-4-neon-high | 0, 0, 0, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-12 |
| batch | gemini-4-neon-high | 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-13 |
| batch | gemini-4-neon-high | 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-15 |
| batch | gemini-4-neon-high | 0, 0, 0, 0, 0, 0, 0, 0, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-16 |
| batch | gemini-4-neon-high | 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-17 |
| batch | gemini-4-neon-high | 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-18 |
| batch | gemini-4-neon-high | 0, 0, 0, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-19 |
| batch | gemini-4-neon-high | 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-20 |
| batch | gemini-4-neon-high | 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-21 |
| batch | gemini-4-neon-high | 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-24 |
| batch | gemini-4-neon-high | 0, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-25 |
| batch | gemini-4-neon-high | 0, 0, 0, 0, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-26 |
| batch | gemini-4-neon-high | 0, 0, 0, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-27 |
| batch | gemini-4-neon-high | 0, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-28 |
| batch | gemini-4-neon-high | 0, 0, 0, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-29 |
| batch | gemini-4-neon-high | 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-30 |
| batch | gemini-4-neon-high | 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-31 |
| batch | gemini-4-neon-high | 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2027-01-01 |
| batch | gemini-4-neon-high | 2 | 2027-01-02 |
| batch | gemini-4-neon-medium | 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-30 |
| batch | gemini-4-neon-medium | 0, 0, 0, 0, 0, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-01 |
| batch | gemini-4-neon-medium | 4, 4, 4, 4 | 2026-12-07 |
| batch | gpt-6.1-sol | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-04 |
| batch | gpt-6.1-sol | 4, 4 | 2026-11-05 |
| batch | gpt-6.1-sol | 2, 4, 4, 4, 4, 4 | 2026-11-26 |
| batch | gpt-6.2-astra | 2, 4, 4, 4, 4, 4 | 2026-11-20 |
| batch | gpt-6.2-astra | 4 | 2026-11-22 |
| batch | gpt-6.2-astra | 4, 4 | 2026-11-23 |
| batch | gpt-6.2-astra | 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-26 |
| batch | gpt-6.2-astra | 4 | 2026-11-27 |
| batch | gpt-6.2-astra | 2, 2, 2, 2, 4 | 2026-11-28 |
| batch | gpt-6.2-astra | 0, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-29 |
| batch | gpt-6.2-astra | 4, 4, 4, 4, 4, 4 | 2026-12-01 |
| batch | gpt-6.2-astra | 0, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-02 |
| batch | gpt-6.2-sol | 0, 4, 4 | 2026-11-20 |
| batch | gpt-6.2-sol | 0, 0 | 2026-11-21 |
| batch | gpt-6.2-sol | 0, 0, 0, 2, 2, 4, 4 | 2026-11-22 |
| batch | gpt-6.2-sol | 2, 4, 4, 4, 4, 4 | 2026-11-23 |
| batch | gpt-6.2-sol | 4, 4, 4, 4, 4 | 2026-11-24 |
| batch | gpt-6.2-sol | 0, 0, 0, 0, 0, 0, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-25 |
| batch | gpt-6.2-sol | 2, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-26 |
| batch | gpt-6.2-sol | 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-27 |
| batch | gpt-6.2-sol | 0, 0, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-28 |
| batch | gpt-6.2-sol | 2, 2, 4, 4, 4, 4, 4, 4 | 2026-11-29 |
| batch | gpt-6.2-sol | 0 | 2026-12-01 |
| batch | gpt-6.2-sol | 0, 0, 0, 4, 4 | 2026-12-02 |
| batch | gpt-6.2-sol | 2, 2, 2, 4, 4 | 2026-12-03 |
| batch | gpt-6.2-sol | 2, 2, 2, 2, 2, 2, 4, 4 | 2026-12-04 |
| batch | gpt-6.2-sol | 4 | 2026-12-05 |
| batch | gpt-6.2-sol | 0, 0, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-15 |
| batch | gpt-6.2-sol | 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-16 |
| batch | gpt-6.2-sol | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-17 |
| batch | gpt-6.2-sol | 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-18 |
| batch | gpt-6.2-sol | 0, 0, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-19 |
| batch | gpt-6.2-sol | 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-20 |
| batch | gpt-6.2-sol | 0, 0, 0, 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-24 |
| batch | gpt-6.2-sol | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-25 |
| batch | gpt-6.2-sol | 0, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-26 |
| batch | gpt-6.2-sol | 0, 0, 0, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-27 |
| batch | gpt-6.2-sol | 0, 0, 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-28 |
| batch | gpt-6.2-sol | 0, 0, 0, 0, 0, 0, 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-29 |
| batch | gpt-6.2-sol | 0, 0, 0, 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-30 |
| batch | gpt-6.2-sol | 0, 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-31 |
| batch | gpt-6.2-sol | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2027-01-01 |
| builder | claude-fable-5-1 | 4 | 2026-10-21 |
| builder | claude-fable-5-1 | 2, 4 | 2026-10-22 |
| builder | claude-opus-5-5 | 4, 4, 4, 4 | 2026-10-20 |
| builder | claude-opus-5-5 | 4, 4, 4, 4, 4, 4 | 2026-10-21 |
| builder | claude-opus-5-5 | 2, 4, 4, 4, 4 | 2026-10-22 |
| builder | claude-opus-5-5 | 4 | 2026-10-29 |
| builder | claude-opus-5-5 | 2, 4, 4, 4 | 2026-11-07 |
| builder | claude-opus-5-5 | 0, 0, 2, 2, 2, 4, 4, 4, 4, 4, 4 | 2026-11-08 |
| builder | claude-opus-5-5 | 4, 4, 4, 4, 4 | 2026-11-09 |
| builder | claude-opus-5-5 | 4, 4, 4 | 2026-11-18 |
| builder | claude-opus-5-5 | 0, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-19 |
| builder | claude-opus-5-5 | 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-20 |
| builder | claude-opus-5-5 | 4 | 2026-11-21 |
| builder | claude-opus-5-5 | 4, 4, 4, 4, 4, 4 | 2026-11-22 |
| builder | claude-opus-5-5 | 2, 4 | 2026-11-23 |
| builder | claude-opus-5-5 | 4 | 2026-11-25 |
| builder | claude-opus-5-5 | 4, 4, 4 | 2026-11-26 |
| builder | claude-opus-5-5 | 2, 2, 4, 4, 4, 4, 4, 4 | 2026-11-27 |
| builder | claude-opus-5-5 | 2, 4, 4, 4, 4 | 2026-11-28 |
| builder | claude-opus-5-5 | 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-29 |
| builder | claude-opus-5-5 | 0, 4, 4, 4, 4, 4, 4 | 2026-11-30 |
| builder | claude-opus-5-5 | 4, 4, 4, 4 | 2026-12-01 |
| builder | claude-opus-5-5 | 4 | 2026-12-04 |
| builder | claude-opus-5-5 | 2, 4 | 2026-12-12 |
| builder | claude-opus-5-5 | 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-13 |
| builder | claude-opus-5-5 | 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-14 |
| builder | claude-opus-5-5 | 4, 4 | 2026-12-15 |
| builder | claude-sonnet-5-5 | 2, 2, 4, 4, 4 | 2026-11-20 |
| builder | claude-sonnet-5-5 | 4 | 2026-11-25 |
| builder | claude-sonnet-5-5 | 2 | 2026-11-27 |
| builder | claude-sonnet-5-5 | 4 | 2026-11-28 |
| builder | gemini-4-argon-medium | 4 | 2026-11-20 |
| builder | gemini-4-carbon-high | 4, 4, 4, 4 | 2026-12-09 |
| builder | gemini-4-carbon-high | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-10 |
| builder | gemini-4-hydrogen-low | 2 | 2026-11-19 |
| builder | gemini-4-hydrogen-low | 2 | 2026-11-20 |
| builder | gemini-4-neon-high | 4, 4, 4, 4, 4 | 2026-11-23 |
| builder | gemini-4-neon-high | 4 | 2026-11-24 |
| builder | gemini-4-neon-high | 0, 4, 4, 4, 4, 4, 4, 4 | 2026-11-25 |
| builder | gemini-4-neon-high | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-26 |
| builder | gemini-4-neon-high | 4, 4, 4 | 2026-11-30 |
| builder | gemini-4-neon-high | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-01 |
| builder | gemini-4-neon-high | 2, 4, 4, 4 | 2026-12-06 |
| builder | gemini-4-neon-high | 4, 4, 4, 4, 4, 4 | 2026-12-07 |
| builder | gemini-4-neon-medium | 4 | 2026-11-19 |
| builder | gemini-4-neon-medium | 4, 4, 4, 4 | 2026-11-20 |
| builder | gemini-4-neon-medium | 4 | 2026-11-21 |
| builder | gemini-4-neon-medium | 4, 4, 4, 4, 4, 4 | 2026-11-22 |
| builder | gemini-4-neon-medium | 0, 4 | 2026-11-30 |
| builder | gemini-4-neon-medium | 0, 4, 4 | 2026-12-01 |
| builder | google/gemini-4-carbon | 4 | 2026-12-10 |
| builder | gpt-6.2-astra | 4 | 2026-11-20 |
| builder | gpt-6.2-sol | 0 | 2026-11-19 |
| builder | gpt-6.2-sol | 2, 4 | 2026-11-20 |
| builder | gpt-6.2-sol | 4 | 2026-11-21 |
| builder | gpt-6.2-sol | 2, 4 | 2026-11-22 |
| builder | gpt-6.2-sol | 2, 4, 4, 4, 4, 4, 4 | 2026-11-23 |
| builder | gpt-6.2-sol | 4 | 2026-11-24 |
| builder | gpt-6.2-sol | 0, 4, 4, 4, 4, 4 | 2026-11-25 |
| builder | gpt-6.2-sol | 4, 4, 4, 4 | 2026-11-26 |
| builder | gpt-6.2-sol | 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-27 |
| builder | gpt-6.2-sol | 4, 4, 4, 4, 4, 4, 4 | 2026-11-28 |
| builder | gpt-6.2-sol | 4 | 2026-11-29 |
| builder | gpt-6.2-sol | 2, 4, 4 | 2026-12-02 |
| builder | gpt-6.2-sol | 2, 2, 4, 4, 4 | 2026-12-03 |
| builder | gpt-6.2-sol | 2, 4 | 2026-12-04 |
| builder | gpt-6.2-sol | 4, 4 | 2026-12-05 |
| builder | gpt-6.2-sol | 4, 4, 4, 4, 4, 4, 4 | 2026-12-06 |
| builder | gpt-6.2-sol | 2, 4 | 2026-12-07 |
| builder | gpt-6.2-sol | 4 | 2026-12-08 |
| builder | gpt-6.2-sol | 4 | 2026-12-17 |
| builder | gpt-6.2-sol | 4, 4 | 2026-12-18 |
| builder | gpt-6.2-sol | 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-19 |
| builder | gpt-6.2-sol | 4, 4, 4, 4, 4 | 2026-12-20 |
| builder | gpt-6.2-sol | 4, 4, 4 | 2026-12-22 |
| builder | gpt-6.2-sol | 4 | 2026-12-23 |
| builder | gpt-6.2-sol | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-24 |
| builder | gpt-6.2-sol | 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-25 |
| builder | gpt-6.2-sol | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-26 |
| builder | gpt-6.2-sol | 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-27 |
| builder | gpt-6.2-sol | 4, 4 | 2026-12-28 |
| builder | gpt-6.2-sol | 4, 4 | 2026-12-30 |
| design | claude-fable-5-2 | 4, 4 | 2026-11-13 |
| design | claude-fable-5-2 | 4 | 2026-11-14 |
| design | gemini-4-neon-medium | 4 | 2026-12-24 |
| design | gpt-6.2-astra | 4, 4, 4 | 2026-12-24 |
| ideation | claude-fable-5-2 | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-13 |
| ideation | claude-fable-5-2 | 4 | 2026-11-14 |
| ideation | claude-opus-5-5 | 4, 4 | 2026-11-16 |
| judge | claude-fable-5-2 | 0, 0 | 2026-11-13 |
| judge | claude-opus-5-5 | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-01 |
| judge | gemini-4-neon-medium | 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-01 |
| judge | gpt-6.2-astra | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-26 |
| mechanical | claude-fable-5-2 | 4, 4, 4, 4 | 2026-12-21 |
| mechanical | claude-haiku-5-5 | 0 | 2026-10-21 |
| mechanical | claude-haiku-5-5 | 4, 4, 4 | 2026-10-22 |
| mechanical | claude-haiku-5-5 | 2 | 2026-10-30 |
| mechanical | claude-haiku-5-5 | 0, 0, 0, 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-02 |
| mechanical | claude-haiku-5-5 | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-03 |
| mechanical | claude-haiku-5-5 | 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-04 |
| mechanical | claude-haiku-5-5 | 4, 4, 4, 4, 4, 4 | 2026-11-05 |
| mechanical | claude-haiku-5-5 | 4, 4, 4 | 2026-11-06 |
| mechanical | claude-haiku-5-5 | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-07 |
| mechanical | claude-haiku-5-5 | 4, 4, 4, 4, 4 | 2026-11-08 |
| mechanical | claude-haiku-5-5 | 4, 4 | 2026-11-09 |
| mechanical | claude-haiku-5-5 | 4, 4 | 2026-11-10 |
| mechanical | claude-haiku-5-5 | 4 | 2026-11-11 |
| mechanical | claude-haiku-5-5 | 2, 4 | 2026-11-15 |
| mechanical | claude-haiku-5-5 | 4 | 2026-11-16 |
| mechanical | claude-haiku-5-5 | 4, 4, 4 | 2026-11-17 |
| mechanical | claude-haiku-5-5 | 4, 4, 4, 4, 4 | 2026-11-18 |
| mechanical | claude-haiku-5-5 | 4, 4, 4, 4, 4, 4 | 2026-11-19 |
| mechanical | claude-haiku-5-5 | 4, 4, 4, 4, 4 | 2026-11-20 |
| mechanical | claude-haiku-5-5 | 4 | 2026-11-21 |
| mechanical | claude-haiku-5-5 | 4, 4, 4, 4 | 2026-11-22 |
| mechanical | claude-haiku-5-5 | 4, 4 | 2026-11-23 |
| mechanical | claude-haiku-5-5 | 4, 4, 4, 4, 4 | 2026-11-25 |
| mechanical | claude-haiku-5-5 | 4 | 2026-11-26 |
| mechanical | claude-haiku-5-5 | 4 | 2026-11-27 |
| mechanical | claude-haiku-5-5 | 4, 4, 4, 4 | 2026-11-29 |
| mechanical | claude-haiku-5-5 | 4, 4 | 2026-12-01 |
| mechanical | claude-haiku-5-5 | 4, 4, 4, 4 | 2026-12-02 |
| mechanical | claude-haiku-5-5 | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-11 |
| mechanical | claude-haiku-5-5 | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-12 |
| mechanical | claude-haiku-5-5 | 4, 4, 4, 4, 4, 4 | 2026-12-13 |
| mechanical | claude-haiku-5-5 | 4, 4, 4, 4, 4 | 2026-12-14 |
| mechanical | claude-haiku-5-5 | 4 | 2026-12-17 |
| mechanical | claude-opus-5-5 | 4 | 2026-10-21 |
| mechanical | claude-opus-5-5 | 4 | 2026-11-06 |
| mechanical | claude-opus-5-5 | 4, 4 | 2026-11-10 |
| mechanical | claude-opus-5-5 | 4 | 2026-11-30 |
| mechanical | claude-opus-5-5 | 4, 4 | 2026-12-02 |
| mechanical | claude-opus-5-5 | 4, 4 | 2026-12-04 |
| mechanical | claude-opus-5-5 | 4 | 2026-12-10 |
| mechanical | claude-opus-5-5 | 4, 4 | 2026-12-27 |
| mechanical | claude-opus-5-6 | 4, 4, 4, 4, 4 | 2026-12-23 |
| mechanical | claude-opus-5-6 | 4, 4, 4, 4 | 2026-12-24 |
| mechanical | claude-opus-5-6 | 4, 4, 4, 4, 4, 4 | 2026-12-27 |
| mechanical | claude-opus-5-6 | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-28 |
| mechanical | claude-opus-5-6 | 4 | 2026-12-30 |
| mechanical | claude-opus-5-6 | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-31 |
| mechanical | claude-opus-5-6 | 4 | 2027-01-01 |
| mechanical | claude-sonnet-5-5 | 4 | 2026-12-01 |
| mechanical | claude-sonnet-5-5 | 4 | 2026-12-02 |
| mechanical | claude-sonnet-5-5 | 4, 4 | 2026-12-03 |
| mechanical | claude-sonnet-5-5 | 4, 4, 4, 4, 4, 4, 4 | 2026-12-05 |
| mechanical | gpt-6.2-sol | 4, 4 | 2026-12-03 |
| mechanical | gpt-6.2-sol | 4, 4 | 2026-12-04 |
| review | claude-fable-5-1 | 4 | 2026-10-24 |
| review | claude-fable-5-1 | 4 | 2026-10-30 |
| review | claude-fable-5-1 | 4 | 2026-11-02 |
| review | claude-fable-5-2 | 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-01 |
| review | claude-fable-5-2 | 4, 4, 4 | 2026-12-02 |
| review | claude-opus-5-5 | 4 | 2026-11-01 |
| review | claude-opus-5-5 | 2, 4, 4, 4 | 2026-11-02 |
| review | claude-opus-5-5 | 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-05 |
| review | claude-opus-5-5 | 4, 4 | 2026-11-07 |
| review | claude-opus-5-5 | 2, 2, 2, 4, 4, 4, 4, 4, 4, 4 | 2026-11-08 |
| review | claude-opus-5-5 | 4, 4 | 2026-11-09 |
| review | claude-opus-5-5 | 4, 4, 4 | 2026-11-10 |
| review | claude-opus-5-5 | 4, 4 | 2026-11-12 |
| review | claude-opus-5-5 | 2, 4 | 2026-11-14 |
| review | claude-opus-5-5 | 4, 4, 4 | 2026-11-17 |
| review | claude-opus-5-5 | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-18 |
| review | claude-opus-5-5 | 4, 4, 4, 4, 4 | 2026-11-19 |
| review | claude-opus-5-5 | 4, 4, 4 | 2026-11-20 |
| review | claude-opus-5-5 | 2, 2, 4, 4, 4 | 2026-11-26 |
| review | claude-opus-5-5 | 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-27 |
| review | claude-opus-5-5 | 4, 4, 4, 4, 4 | 2026-11-28 |
| review | claude-opus-5-5 | 4 | 2026-11-30 |
| review | claude-opus-5-5 | 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-01 |
| review | claude-opus-5-5 | 0, 0, 0, 4, 4, 4, 4 | 2026-12-02 |
| review | claude-opus-5-5 | 2 | 2026-12-03 |
| review | claude-sonnet-5-5 | 4, 4 | 2026-11-19 |
| review | claude-sonnet-5-5 | 0, 4, 4, 4, 4, 4, 4 | 2026-11-20 |
| review | claude-sonnet-5-5 | 4, 4 | 2026-11-25 |
| review | claude-sonnet-5-5 | 4 | 2026-11-26 |
| review | claude-sonnet-5-5 | 4, 4 | 2026-12-02 |
| review | gemini-3.8-flash-high | 4 | 2026-11-19 |
| review | gemini-3.8-flash-high | 4 | 2026-11-25 |
| review | gemini-3.8-flash-low | 4 | 2026-11-19 |
| review | gemini-3.8-flash-low | 4 | 2026-11-25 |
| review | gemini-3.8-flash-medium | 4 | 2026-11-19 |
| review | gemini-3.8-flash-medium | 4 | 2026-11-25 |
| review | gemini-4-argon-low | 4 | 2026-11-19 |
| review | gemini-4-argon-low | 4 | 2026-11-20 |
| review | gemini-4-argon-medium | 4, 4, 4 | 2026-11-19 |
| review | gemini-4-argon-medium | 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-20 |
| review | gemini-4-argon-medium | 4 | 2026-11-25 |
| review | gemini-4-carbon-high | 4 | 2026-11-25 |
| review | gemini-4-carbon-high | 0, 0, 2, 4, 4, 4, 4, 4 | 2026-11-26 |
| review | gemini-4-carbon-high | 0, 0 | 2026-11-27 |
| review | gemini-4-hydrogen-medium | 4 | 2026-11-19 |
| review | gemini-4-hydrogen-medium | 4 | 2026-11-25 |
| review | gemini-4-neon-high | 4 | 2026-11-24 |
| review | gemini-4-neon-high | 4, 4, 4, 4, 4 | 2026-11-25 |
| review | gemini-4-neon-high | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-26 |
| review | gemini-4-neon-high | 4 | 2026-11-30 |
| review | gemini-4-neon-high | 4 | 2026-12-07 |
| review | gemini-4-neon-medium | 4 | 2026-11-19 |
| review | gemini-4-neon-medium | 4 | 2026-11-25 |
| review | gemini-4-neon-medium | 4, 4, 4, 4, 4 | 2026-12-24 |
| review | gemini-4-neon-medium | 4, 4, 4, 4, 4 | 2026-12-25 |
| review | gemini-4-neon-medium | 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-26 |
| review | gemini-4-neon-medium | 0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-27 |
| review | gemini-4-neon-medium | 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-28 |
| review | gemini-4-neon-medium | 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-29 |
| review | gemini-4-neon-medium | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-30 |
| review | gemini-4-neon-medium | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-31 |
| review | gemini-4-neon-medium | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2027-01-01 |
| review | google/gemini-4-argon | 4 | 2026-11-10 |
| review | google/gemini-4-argon | 0 | 2026-11-23 |
| review | google/gemini-4-hydrogen | 0, 4 | 2026-11-16 |
| review | google/gemini-4-hydrogen | 4, 4 | 2026-11-25 |
| review | gpt-5.6-sol | 0, 4, 4 | 2026-11-10 |
| review | gpt-6-astra | 4, 4, 4 | 2026-11-18 |
| review | gpt-6.2-astra | 4 | 2026-11-19 |
| review | gpt-6.2-astra | 4, 4, 4, 4, 4 | 2026-11-20 |
| review | gpt-6.2-astra | 4, 4, 4, 4 | 2026-11-21 |
| review | gpt-6.2-astra | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-22 |
| review | gpt-6.2-astra | 4, 4, 4 | 2026-11-23 |
| review | gpt-6.2-astra | 4 | 2026-11-24 |
| review | gpt-6.2-astra | 2, 4, 4, 4, 4, 4, 4 | 2026-11-25 |
| review | gpt-6.2-astra | 0, 0, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-26 |
| review | gpt-6.2-astra | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-11-27 |
| review | gpt-6.2-astra | 4 | 2026-11-28 |
| review | gpt-6.2-astra | 0, 0, 4, 4, 4 | 2026-12-01 |
| review | gpt-6.2-astra | 2, 4, 4, 4, 4 | 2026-12-02 |
| review | gpt-6.2-sol | 4 | 2026-12-01 |
| review | gpt-6.2-sol | 4 | 2026-12-02 |
| review | gpt-6.3-astra | 4, 4, 4, 4, 4, 4, 4, 4, 4, 4 | 2026-12-16 |
| review | gpt-6.3-astra | 4, 4 | 2026-12-29 |
| review | gpt-6.3-astra | 4 | 2026-12-31 |
| review | moonshotai/kimi-k3.1-pro | 4, 4 | 2026-11-10 |
| review | moonshotai/kimi-k3.1-pro | 0 | 2026-11-27 |

Ranking method and limits: [leaderboard/README.md](leaderboard/README.md).
