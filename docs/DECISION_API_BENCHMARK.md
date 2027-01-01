# Decision API benchmark

2027-01-01 UTC. Each pass uses the same 24 synthetic items, eight each for author replies,
science posts and publication priority. The [runner](../tools/benchmark_decision_apis.py) contains
the fixed inputs and labels. Only the input and [question](../tools/decision_routing.py) go to
the provider. The [JSON results](DECISION_API_BENCHMARK.json) include per-item probabilities,
latencies and costs.

| Rank | Provider / model | Accuracy | Brier | Median ms | USD / 1,000 | Zero output | Valid |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | `openrouter:openai/gpt-6-luna` | 100.0% | 0.0007 | 1204.227 | 0.05218 | 0/72 | 72/72 |
| 2 | `gemini:gemini-decision-1` | 100.0% | 0.0036 | 503.002 | 0.01570 | 72/72 | 72/72 |
| 3 | `openrouter:typesafe/jev-router` | 96.7% | 0.0742 | 1623.715 | 0.05439 | 0/60 | 60/72 |
| 4 | `deterministic:tier0` | 54.2% | 0.9167 | 0.015 | 0.00000 | 72/72 | 72/72 |

The table covers 3 passes. Estimated spend was $0.00880370.
Repeated passes measure response variation on the same items. They do not increase the number
of independent examples. Treat small differences as descriptive.

## Correct answers by task

Each cell shows correct answers over valid responses. Each task has eight items per pass.

| Model | Replies | Editorial | Queue |
| --- | ---: | ---: | ---: |
| `openai/gpt-6-luna` | 24/24 | 24/24 | 24/24 |
| `gemini-decision-1` | 24/24 | 24/24 | 24/24 |
| `typesafe/jev-router` | 24/24 | 22/24 | 12/12 |
| `tier0` | 12/24 | 12/24 | 15/24 |

## Scoring

Rank by exact accuracy, then lower multiclass Brier score, then lower median latency.
Brier is the mean sum of squared differences between the predicted probabilities and
the one-hot label. Zero is best. The deterministic baseline uses hard predictions from
the local reply classifier, post lint and queue keyword rules. Chat probabilities are
self-reported. They have no independent calibration guarantee.

Accuracy, Brier and latency use valid answers. Zero output counts valid answers with
zero generated tokens. Valid counts structurally complete answers against all scheduled
items. Below 75% coverage, quality metrics are null. There is no automatic retry or
replacement of failed answers with local predictions.

OpenRouter costs use reported usage including billed malformed answers. Native estimates
use standard input rates of $0.10 per million tokens for these short requests
([Gemini](https://ai.google.dev/gemini-api/docs/pricing#gemini-decision),
[Luna](https://developers.openai.com/api/docs/models/gpt-6-luna)). Cost per 1,000 divides
by attempted calls, including failures, and is unknown if any call lacks pricing.
The benchmark verifies the [OpenRouter catalog](https://openrouter.ai/api/v1/models)
before calling Jev or Luna. Jev can select different downstream models per request.

## Reproduce

Run `python3 tools/benchmark_decision_apis.py` for the offline baseline.
Use `--live --passes 3 --max-spend-usd 0.44 --output-dir .runtime/decisions`
for the paid comparison. Only an explicit OpenRouter policy block on Luna enables
the direct OpenAI leg. The runner reserves $0.009 before each request and retains
the full reservation on error or unknown cost. Chat requests ask for at most 512 output tokens
and [limit prices](https://openrouter.ai/docs/guides/routing/provider-selection#max-price)
to $1 per million input tokens, $10 per million output tokens and zero per-request fee.

## Initial 128-token pass

Six Jev responses reached the output limit and failed validation. The repeated comparison
raised the limit to 512 for both chat routes without changing any item, label or question.
Some Jev usage reports exceeded the requested token count. Costs include those tokens.
This first pass is separate from the rankings above. Including it, total estimated spend
was $0.01122280.

| Rank | Provider / model | Accuracy | Brier | Median ms | USD / 1,000 | Zero output | Valid |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | `openrouter:openai/gpt-6-luna` | 100.0% | 0.0012 | 1281.481 | 0.05302 | 0/24 | 24/24 |
| 2 | `gemini:gemini-decision-1` | 100.0% | 0.0036 | 505.679 | 0.01570 | 24/24 | 24/24 |
| 3 | `openrouter:typesafe/jev-router` | 88.9% | 0.1453 | 1572.620 | 0.03207 | 0/18 | 18/24 |
| 4 | `deterministic:tier0` | 54.2% | 0.9167 | 0.022 | 0.00000 | 24/24 | 24/24 |
