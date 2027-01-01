# Three-tier intelligence ladder

Run local checks first. Add a probability estimate when it helps prioritize review. Reserve detailed reasoning for questions that need evidence or investigation.

| Tier | Work | Cost and latency |
| --- | --- | --- |
| 0. Deterministic | Lint drafts, validate packets and rank candidates locally | No API charge or model round trip |
| 1. Decision API | Ask several questions in one request to Gemini, OpenRouter or explicitly selected OpenAI | Native decisions bill input. OpenRouter chat generates structured output and can bill reasoning tokens. |
| 2. Frontier Reasoning | Investigate claims, check primary sources and resolve disagreements | Varies by harness and subscription. Generated answers and tool calls can add cost and latency |

Tier 1 is advisory. Its probabilities describe the provider's estimates. Check calibration on representative labeled examples before relying on them for a new domain. These integrations never start a Tier 2 job, send outreach or publish content.

## Offline behavior

Editorial lint, enqueue and assembly line screening default to local checks. Calling the standalone prescreen explicitly requests Tier 1. Only enable scoring for material you can share with the selected provider.

- Set `RSTACK_DECISION_API=0` to disable decision requests and Keychain lookups, even with an opt-in flag.
- Automatic selection prefers Gemini (`GEMINI_API_KEY`, `GOOGLE_API_KEY`, then the macOS `gemini-api` Keychain entry), followed by OpenRouter, then local rules. Set `RSTACK_DECISION_KEYCHAIN=0` to skip Keychain.
- Direct OpenAI requires `--provider openai`, `provider="openai"` or `RSTACK_DECISION_PROVIDER=openai`. Its key comes from `OPENAI_API_KEY` or `~/.config/openai/api_key`. Having that paid key alone leaves automatic routing offline.
- The [client](../tools/decision_client.py) supports local reply, editorial and queue [choices](../tools/decision_routing.py). Run `python3 tools/decision_client.py reply --provider deterministic --text "We will investigate."` to force local classification. A local label is a hard rule, with no measured probability of correctness.
- For arbitrary questions without credentials, `try_decide()` and `safe_triage()` return `{"available": false, "skipped_reason": "no_api_key"}`. This preserves the calling tool's existing checks, warnings and eligibility decisions. `is_available()` checks live scoring without a network request. Optional calls default to a five-second timeout.

## OpenRouter / Work-Laptop Setup

Set `OPENROUTER_API_KEY` through your approved secret manager or use the existing
`~/.config/openrouter/key` file. With only that key, auto selects `openai/gpt-6-luna`
through OpenRouter. The direct OpenAI account is separate. Check the local selection
without sending anything, then try a synthetic example.

```sh
python3 tools/decision_client.py detect
python3 tools/decision_client.py triage --text "Three of the twelve sites lost power."
```

To pin a route on a machine that also has Gemini, set both variables.

```sh
export RSTACK_DECISION_PROVIDER=openrouter
export RSTACK_DECISION_OPENROUTER_MODEL=typesafe/jev-router
python3 tools/decision_client.py list-providers
```

Use `--provider openrouter --model openai/gpt-6-luna-pro` for a single override.
OpenRouter needs a route that supports strict JSON Schema. Jev may choose a different
downstream model for each request. Check organizational restrictions before sending
any material. Detection checks configuration only. An account guardrail returns a
safe error or a `guardrail` skip. Production calls never retry through another account.
Only the explicitly requested live benchmark can try direct Luna on a policy block.

## Measured routing performance

Gemini and OpenRouter Luna both classified every item correctly across three passes.
Gemini was faster and cheaper. Luna had the lower Brier score, the first tiebreaker.
Jev failed validation on four of the eight queue items in every pass. Its accuracy
covers valid answers only. These are 24 distinct synthetic examples, so the comparison
is a routing check with limited evidence about production traffic.

| Rank | Provider / model | Accuracy | Brier | Median ms | USD / 1,000 | Zero output | Valid |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | `openrouter:openai/gpt-6-luna` | 100.0% | 0.0007 | 1204.227 | 0.05218 | 0/72 | 72/72 |
| 2 | `gemini:gemini-decision-1` | 100.0% | 0.0036 | 503.002 | 0.01570 | 72/72 | 72/72 |
| 3 | `openrouter:typesafe/jev-router` | 96.7% | 0.0742 | 1623.715 | 0.05439 | 0/60 | 60/72 |
| 4 | `deterministic:tier0` | 54.2% | 0.9167 | 0.015 | 0.00000 | 72/72 | 72/72 |

See the [benchmark report](DECISION_API_BENCHMARK.md) for costs, the initial pass,
scoring and reproduction instructions.

## Local scorecard

Each live attempt appends one JSON line to `~/.local/state/rstack/decision_api_log.jsonl`.
Set `RSTACK_DECISION_LOG_PATH` to redirect it. Logs contain only routing metadata, a
primary label and confidence, timing, token counts, estimated USD, fallback flag and
error code. Custom choice names become indices. For multi-question calls the primary
answer is the reply category, filler flag, outreach flag, audit priority or first answer.
A failed call marks fallback to local handling. Offline work makes no entry.

Run `python3 tools/decision_client.py stats` to see totals, cost, missing costs, median
and nearest-rank p95 latency in milliseconds, errors and fallback fraction by model
and task. Unreadable rows are counted separately. An unwritable log never blocks a
decision. Treat costs as estimates because provider discounts and free tiers vary.

## Examples

```sh
python3 tools/editorial_lint.py --mode post1 --use-decision-api --json draft.txt
python3 tools/publish_queue.py enqueue --packet packet.json --use-decision-api --json
python3 tools/factory_decision_prescreen.py --title "Survey counts" --text "The table lists 12 of 15 sites."
python3 tools/assembly_line.py --status --use-decision-prescreen --json
RSTACK_DECISION_API=0 python3 tools/editorial_lint.py --use-decision-api --text "Twelve sites replied."
```

`RSTACK_USE_DECISION_API=1` also enables the first two integrations.

**Editorial lint** checks the entire batch locally before sending any draft. Each source gets a `decision_api` entry in JSON. Warnings go to stderr with the exact probability. `DECISION_API_SLOP` triggers at P(filler) >= 0.80 and `DECISION_API_ELI5_LOW` at P(clear) <= 0.25. Neither changes the exit code.

**Publish queue** sends only the first post and reply after packet checks pass, and only if the outreach decision is missing. `peer_outreach_advisory.recommended` is true at P(outreach needed) >= 0.50. The advisory leaves `[PEER_OUTREACH_UNCHECKED]` in place. A required outreach check still needs a recorded decision.

**Factory prescreen** accepts text from stdin with `--text -` and optional local images with repeated `--media` flags (PNG, JPEG or WebP). One request estimates whether a numeric claim is checkable, whether an integrity issue is likely and whether further review is worthwhile. The last probability is `priority_score`, with `worth_frontier_audit` true at 0.50 or higher. A skip returns `fallback="tier0"`, null scores and `worth_frontier_audit=true` to keep the candidate eligible. The assembly line annotates the top five idea titles and hooks without changing their order.
