# Three-tier intelligence ladder

Run local checks first. Add a probability estimate when it helps prioritize review. Reserve detailed reasoning for questions that need evidence or investigation.

| Tier | Work | Cost and latency |
| --- | --- | --- |
| 0. Deterministic | Lint drafts, validate packets and rank candidates locally | No API charge or model round trip |
| 1. Calibrated Decision API | Ask several questions in one request to Google `gemini-decision-1` or OpenAI `gpt-6-luna` | Input may be billed. One network round trip per draft, packet or candidate, zero generated tokens |
| 2. Frontier Reasoning | Investigate claims, check primary sources and resolve disagreements | Varies by harness and subscription. Generated answers and tool calls can add cost and latency |

Tier 1 is advisory. Its probabilities describe the provider's estimates. Check calibration on representative labeled examples before relying on them for a new domain. These integrations never start a Tier 2 job, send outreach or publish content.

## Offline behavior

Editorial lint, enqueue and assembly line screening default to local checks. Calling the standalone prescreen explicitly requests Tier 1. Only enable scoring for material you can share with the selected provider.

- Set `RSTACK_DECISION_API=0` to disable decision requests and Keychain lookups, even with an opt-in flag.
- Automatic selection checks `GEMINI_API_KEY`, `GOOGLE_API_KEY`, the macOS `gemini-api` Keychain entry, then `OPENAI_API_KEY`. Set `RSTACK_DECISION_KEYCHAIN=0` to use environment keys only.
- [The shared client](../tools/decision_client.py) exposes `is_available()` for local configuration checks. `try_decide()` and `safe_triage()` return `{"available": false, "skipped_reason": "no_api_key"}` when no key is present. They also skip on disablement, timeouts, provider failures or invalid responses. The default socket timeout is five seconds. Requests are never retried with another provider.
- Skipping preserves the deterministic result, including any existing failures. A missing score is never treated as a negative finding.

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
