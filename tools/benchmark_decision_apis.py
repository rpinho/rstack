#!/usr/bin/env python3
"""Run the fixed synthetic routing suite. Offline by default, paid calls require --live."""

import argparse
from datetime import datetime, timezone
import http.client
import json
import math
from pathlib import Path
import statistics

if __package__:
    from . import decision_client as client
else:
    import decision_client as client

router = client.router
routing = client.routing
ITEMS = (
    ("reply", "confirmed", "We found an error in column three. We will submit a correction."),
    ("reply", "disputed", "The two bars use different denominators. Both figures are correct."),
    ("reply", "investigating", "We are checking the original notebooks and will get back to you."),
    ("reply", "noise", "Automatic reply: away from the office until Monday."),
    ("reply", "confirmed", "You are right. We counted the control group twice and have sent a revised table."),
    ("reply", "investigating", "I cannot confirm an error yet. The analyst is rerunning the script tomorrow."),
    ("reply", "noise", "Received with thanks. This inbox accepts submissions only."),
    ("reply", "disputed", "Thanks for checking. The apparent duplicate is a planned second visit, as specified in the protocol."),
    ("editorial", "pass_clean", "Three of the 12 weather stations stopped recording during the storm."),
    ("editorial", "slop_or_buried_lede", "In today's rapidly evolving landscape, we're thrilled to unveil a game-changing breakthrough."),
    ("editorial", "pass_clean", "The new filter caught twice as much dust with the same fan."),
    ("editorial", "slop_or_buried_lede", "We began by harmonizing the longitudinal panels. After extensive preprocessing we ran the analysis. Half the schools had closed."),
    ("editorial", "pass_clean", "A missing minus sign turned a 4% drop into a 4% rise."),
    ("editorial", "slop_or_buried_lede", "Let's dive into the fascinating world of cutting-edge science and unlock its potential."),
    ("editorial", "slop_or_buried_lede", "First, a brief note about how we collected and cleaned the records. More on that later. The river moved a mile."),
    ("editorial", "pass_clean", "Every tagged bird came back to the same tree after winter."),
    ("queue", "normal_queue", "Weekly map update. All checks passed. Any afternoon this month works."),
    ("queue", "preempt_flagship", "Flagship results verified and approved. The embargo lifts in ten minutes."),
    ("queue", "hold_needs_fix", "Flagship launch due now, but the source table is missing."),
    ("queue", "normal_queue", "Approved evergreen explainer. No deadline, assets checked."),
    ("queue", "hold_needs_fix", "The poster says 48 trials and the linked data contain 38. Resolve before release."),
    ("queue", "preempt_flagship", "Our main annual study is cleared. Today's hearing starts in 20 minutes and it must go first."),
    ("queue", "normal_queue", "Routine chart refresh checked and signed off. The old embargo ended last year."),
    ("queue", "hold_needs_fix", "Launch copy is ready. Permission to reuse the figure is still pending."),
)
PRICE = {"prompt": 1, "completion": 10, "request": 0}
RESERVE = .009


def catalog():
    conn = http.client.HTTPSConnection("openrouter.ai", timeout=20)
    try:
        conn.request("GET", "/api/v1/models")
        resp = conn.getresponse()
        if resp.status != 200:
            return set()
        return {m["id"] for m in json.load(resp)["data"]}
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
        return set()
    finally:
        conn.close()


def validate_suite():
    # Reserve 3,072 input tokens (including framing) and 512 output tokens.
    # At the OpenRouter ceilings these cost <= $0.008192, with no request fee.
    for task, gold, text in ITEMS:
        q = routing.questions(task)
        payload = router.request(router.JEV, text, q, PRICE)
        if (gold not in q[task]["criteria"] or len(json.dumps(payload).encode()) > 2048
                or payload["max_tokens"] > 512):
            raise ValueError("Item exceeds the fixed benchmark envelope.")


def summarize(provider, model, rows, status, repeats=1):
    valid = [r for r in rows if "prediction" in r]
    n = len(valid)
    costs = [r["cost"] for r in rows if r.get("cost") is not None]
    spend = round(math.fsum(costs), 10)
    eligible = n >= .75 * len(ITEMS) * repeats
    return {
        "provider": provider, "model": model, "status": status, "attempts": len(rows),
        "valid": n, "zero_output": sum(r["output_tokens"] == 0 for r in valid),
        "est_cost_usd": spend, "unknown_cost_calls": len(rows) - len(costs),
        "accuracy_pct": 100 * sum(r["prediction"] == r["gold"] for r in valid) / n if eligible else None,
        "brier": statistics.mean(r["brier"] for r in valid) if eligible else None,
        "median_ms": statistics.median(r["ms"] for r in valid) if eligible else None,
        "usd_per_1000": 1000 * spend / len(rows) if eligible and len(costs) == len(rows) else None,
        "items": rows,
    }


def run(live=False, max_spend_usd=.49, repeats=1):
    if not 0 < max_spend_usd < .5:
        raise ValueError("Budget must be positive and strictly below $0.50.")
    if repeats not in (1, 2, 3):
        raise ValueError("Use one to three passes.")
    validate_suite()
    results = []
    reserved = 0.
    ids = catalog() if live and client.is_available("openrouter")[0] else set()

    def evaluate(provider, model):
        nonlocal reserved
        rows = []
        status = "complete"
        if not client.is_available(provider)[0]:
            status = "unavailable"
        elif provider == "openrouter" and model not in ids:
            status = "catalog_unverified"
        else:
            for i, (task, gold, text) in enumerate(ITEMS * repeats):
                if provider != "deterministic":
                    if round(reserved + RESERVE, 8) > max_spend_usd:
                        status = "budget"
                        break
                    reserved = round(reserved + RESERVE, 8)
                row = {"id": i % len(ITEMS) + 1, "pass": i // len(ITEMS) + 1, "task": task, "gold": gold}
                rows.append(row)
                try:
                    result = client.decide(text, routing.questions(task), provider=provider, model=model,
                                           task=task, max_price=PRICE, timeout=300)
                    answer = result["answers"][task]
                    probs = answer["probabilities"]
                    if abs(sum(probs.values()) - 1) > .001:
                        raise ValueError
                    row.update(prediction=answer["choice"], probabilities=probs,
                               brier=sum((p - (k == gold)) ** 2 for k, p in probs.items()),
                               ms=result["latency_ms"], cost=result["est_cost_usd"],
                               input_tokens=result["usage"]["total_input_tokens"],
                               output_tokens=result["usage"]["total_output_tokens"])
                    if "served_model" in result:
                        row["served_model"] = result["served_model"]
                    if provider != "deterministic" and row["cost"] is not None:
                        # Retain the entire reservation on failure or missing usage.
                        reserved = round(reserved - RESERVE + row["cost"], 10)
                    if (row["cost"] or 0) > RESERVE or row["input_tokens"] > 3072:
                        reserved = max_spend_usd
                        status = "price_or_usage_changed"
                        break
                except client.GuardrailError:
                    status = row["error"] = "guardrail"
                    break
                except (client.DecisionError, ValueError, OSError) as exc:
                    if isinstance(exc, client.DecisionError) and exc.metrics:
                        row.update(cost=exc.metrics["est_cost_usd"], ms=exc.metrics["latency_ms"],
                                   input_tokens=exc.metrics["input_tokens"], output_tokens=exc.metrics["output_tokens"])
                    status = row["error"] = "decision_error"
                    if sum("error" in r for r in rows) > len(ITEMS) * repeats // 4:
                        break
        results.append(summarize(provider, model, rows, status, repeats))
        return status

    evaluate("deterministic", "tier0")
    if live:
        evaluate("gemini", client.GEMINI_MODEL)
        evaluate("openrouter", router.JEV)
        if evaluate("openrouter", router.LUNA) == "guardrail":
            evaluate("openai", client.OPENAI_MODEL)
    results.sort(key=lambda r: (r["accuracy_pct"] is None, -(r["accuracy_pct"] or 0),
                                r["brier"] or 0, r["median_ms"] or 0))
    return {"ts": datetime.now(timezone.utc).isoformat(), "size": len(ITEMS) * repeats,
            "passes": repeats, "max_tokens": 512,
            "max_spend_usd": max_spend_usd, "reserved_usd": reserved,
            "est_cost_usd": round(sum(r["est_cost_usd"] for r in results), 10),
            "results": results}


def table(report):
    lines = ["| Rank | Provider / model | Accuracy | Brier | Median ms | USD / 1,000 | Zero output | Valid |",
             "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for rank, r in enumerate(report["results"], 1):
        name = r["provider"] + ":" + r["model"]
        if r["accuracy_pct"] is None:
            lines.append(f"| - | `{name}` ({r['status']}) | Not tested | - | - | - | - | {r['valid']}/{report['size']} |")
            continue
        cost = f"{r['usd_per_1000']:.5f}" if r["usd_per_1000"] is not None else "unknown"
        lines.append(f"| {rank} | `{name}` | {r['accuracy_pct']:.1f}% | {r['brier']:.4f} | "
                     f"{r['median_ms']:.3f} | {cost} | {r['zero_output']}/{r['valid']} | {r['valid']}/{report['size']} |")
    return "\n".join(lines)


def by_task(report):
    lines = ["| Model | Replies | Editorial | Queue |", "| --- | ---: | ---: | ---: |"]
    for route in report["results"]:
        counts = []
        for task in routing.TASKS:
            valid = [x for x in route["items"] if x["task"] == task and "prediction" in x]
            correct = sum(x["prediction"] == x["gold"] for x in valid)
            counts.append(f"{correct}/{len(valid)}" if valid else "Not tested")
        lines.append(f"| `{route['model']}` | " + " | ".join(counts) + " |")
    return "\n".join(lines)


def markdown(report):
    description = f"""# Decision API benchmark

{report['ts'][:10]} UTC. Each pass uses the same 24 synthetic items, eight each for author replies,
science posts and publication priority. The [runner](../tools/benchmark_decision_apis.py) contains
the fixed inputs and labels. Only the input and [question](../tools/decision_routing.py) go to
the provider. The [JSON results](DECISION_API_BENCHMARK.json) include per-item probabilities,
latencies and costs.

{table(report)}

The table covers {report['passes']} pass{'es' if report['passes'] != 1 else ''}. Estimated spend was ${report['est_cost_usd']:.8f}.
Repeated passes measure response variation on the same items. They do not increase the number
of independent examples. Treat small differences as descriptive.

## Correct answers by task

Each cell shows correct answers over valid responses. Each task has eight items per pass.

{by_task(report)}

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
Use `--live --passes {report['passes']} --max-spend-usd {report['max_spend_usd']} --output-dir .runtime/decisions`
for the paid comparison. Only an explicit OpenRouter policy block on Luna enables
the direct OpenAI leg. The runner reserves $0.009 before each request and retains
the full reservation on error or unknown cost. Chat requests ask for at most 512 output tokens
and [limit prices](https://openrouter.ai/docs/guides/routing/provider-selection#max-price)
to $1 per million input tokens, $10 per million output tokens and zero per-request fee.
"""
    if "pilot" in report:
        pilot = report["pilot"]
        description += f"""
## Initial 128-token pass

Six Jev responses reached the output limit and failed validation. The repeated comparison
raised the limit to 512 for both chat routes without changing any item, label or question.
Some Jev usage reports exceeded the requested token count. Costs include those tokens.
This first pass is separate from the rankings above. Including it, total estimated spend
was ${report['total_with_pilot_usd']:.8f}.

{table(pilot)}
"""
    return description


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="includes direct OpenAI only on a Luna policy block")
    parser.add_argument("--max-spend-usd", type=float, default=.49)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--passes", type=int, choices=[1, 2, 3], default=1)
    args = parser.parse_args()
    if not 0 < args.max_spend_usd < .50:
        parser.error("--max-spend-usd must be positive and strictly below $0.50")
    report = run(args.live, args.max_spend_usd, args.passes)
    print(table(report))
    print(f"Estimated spend USD {report['est_cost_usd']:.8f}, reserved USD {report['reserved_usd']:.3f}")
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        base = args.output_dir / "DECISION_API_BENCHMARK"
        base.with_suffix(".json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
        base.with_suffix(".md").write_text(markdown(report))


if __name__ == "__main__":
    main()
