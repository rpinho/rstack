"""Offline routing, privacy, telemetry and budget regression tests."""

from collections import Counter
import json
from unittest.mock import Mock

import pytest

from tools import benchmark_decision_apis as bench
from tools import decision_client as client
from tools import factory_decision_prescreen as factory


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("RSTACK_DECISION_KEYCHAIN", "0")
    post = Mock(wraps=client._post, side_effect=AssertionError("unexpected network request"))
    monkeypatch.setattr(client, "_post", post)
    return post


def chat(data, model=client.OPENROUTER_MODEL):
    return {"model": model, "choices": [{"message": {"content": json.dumps(data)}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 55, "completion_tokens": 12, "total_tokens": 67, "cost": .00009}}


def test_no_keys_cli_and_paid_file_only(offline, tmp_path, capsys, monkeypatch):
    assert client.main(["reply", "--text", "We are checking."]) == 0
    answer = json.loads(capsys.readouterr().out)
    assert answer["provider"] == "deterministic"
    assert answer["answers"]["reply"]["choice"] == "investigating"
    key = tmp_path / ".config/openai/api_key"
    key.parent.mkdir(parents=True)
    key.write_text("test-credential")
    assert client.main(["detect"]) == 0
    config = json.loads(capsys.readouterr().out)
    assert config["selected"] == "deterministic" and config["providers"]["openai"]["configured"]
    assert client.safe_triage("message") == {"available": False, "skipped_reason": "no_api_key"}
    assert client.is_available("openai") == (True, "openai")
    monkeypatch.setenv("RSTACK_DECISION_PROVIDER", "openai")
    assert client.is_available() == (True, "openai")
    offline.assert_not_called()
    assert not client.telemetry.path().exists()


def test_router_auto_and_factory_media(monkeypatch, offline, tmp_path, capsys):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-router")
    assert client.main(["list-providers"]) == 0
    out = capsys.readouterr().out
    assert "test-router" not in out and json.loads(out)["selected"] == "openrouter"
    image = tmp_path / "photo.png"
    image.write_bytes(b"image")
    offline.side_effect = None
    offline.return_value = chat({k: {"yes": .75, "no": .25} for k in factory.QUESTIONS})
    assert factory.prescreen_candidate("study", "data", media_paths=[image])["priority_score"] == .75
    host, path, headers, payload, timeout = offline.call_args.args
    assert (host, path, timeout) == ("openrouter.ai", "/api/v1/chat/completions", 5)
    assert headers["Authorization"] == "Bearer test-router"
    assert payload["response_format"]["json_schema"]["strict"] is True
    assert payload["model"] == client.OPENROUTER_MODEL
    assert payload["messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")
    assert client.telemetry.stats()["by_task"]["factory"]["calls"] == 1


def test_scorecard_and_private_errors(monkeypatch, offline, capsys):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-router")
    model = "openai/gpt-6-luna-pro"
    monkeypatch.setenv("RSTACK_DECISION_OPENROUTER_MODEL", model)
    q = {"custom": {"type": "choice", "instructions": "pick", "criteria": {"sensitive": "x", "b": "y"}},
         "rating": {"type": "score", "instructions": "rate", "criteria": ["low", "high"]}}
    offline.side_effect = [
        chat({"custom": {"sensitive": .8, "b": .2}, "rating": {"0": .25, "1": .75}}, model),
        {"error": {"message": "Blocked by guardrail test-router sensitive"}},
        TimeoutError("sensitive"),
    ]
    result = client.try_decide("sensitive", q)
    assert result["answers"]["custom"]["choice"] == "sensitive"
    assert result["answers"]["rating"]["score"] == .75
    assert client.try_decide("sensitive", q)["skipped_reason"] == "guardrail"
    assert client.try_decide("sensitive", q)["skipped_reason"] == "decision_error"
    assert offline.call_count == 3
    path = client.telemetry.path()
    assert path.stat().st_mode & 0o777 == 0o600
    log = path.read_text()
    assert "sensitive" not in log and "test-router" not in log
    first = json.loads(log.splitlines()[0])
    assert first["label"] == "choice_0" and first["confidence"] == .8
    assert first["input_tokens"] == 55 and first["output_tokens"] == 12
    assert set(first) == set("ts task provider model label confidence latency_ms input_tokens "
                             "output_tokens est_cost_usd fallback_used error".split())
    with path.open("a") as stream:
        stream.write("truncated")
    assert client.main(["stats"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["invalid_rows"] == 1 and summary["unknown_cost_calls"] == 2
    assert summary["calls"] == 3 and summary["fallback_rate"] == pytest.approx(2 / 3)
    assert summary["by_provider_model"]["openrouter:" + model]["est_cost_usd"] == .00009
    assert summary["p95_ms"] >= summary["p50_ms"] >= 0


@pytest.mark.parametrize("data", [{}, {"bad": 1}, {"no": 1, "yes": .2}, {"no": 0, "yes": True}])
def test_invalid_router_responses(monkeypatch, offline, data):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-router")
    offline.side_effect = None
    offline.return_value = chat({"check": data})
    assert not client.try_decide("text", {"check": client._noul("check")})["available"]
    assert client.telemetry.stats()["est_cost_usd"] == .00009


def test_guardrail_http(monkeypatch, offline):
    offline.side_effect = None
    connection = Mock()
    monkeypatch.setattr(client.http.client, "HTTPSConnection", connection)
    response = connection.return_value.getresponse.return_value
    response.status = 403
    response.read.return_value = b'{"error":{"message":"Guardrail denied route"}}'
    with pytest.raises(client.GuardrailError):
        client._post("openrouter.ai", "/", {}, {}, 5)
    response.read.return_value = b'{"error":{"message":"Invalid key"}}'
    with pytest.raises(client.DecisionError) as exc:
        client._post("openrouter.ai", "/", {}, {}, 5)
    assert not isinstance(exc.value, client.GuardrailError)


def test_benchmark_offline(offline):
    assert Counter(t for t, _, _ in bench.ITEMS) == {"reply": 8, "editorial": 8, "queue": 8}
    report = bench.run()
    assert report["est_cost_usd"] == 0 and report["results"][0]["valid"] == 24
    assert "tier0" in bench.table(report)
    offline.assert_not_called()
    with pytest.raises(ValueError):
        bench.run(True, .5)


@pytest.mark.parametrize("blocked", [False, True])
def test_benchmark_conditional_paid_leg(monkeypatch, blocked):
    monkeypatch.setattr(client, "is_available", lambda p: (True, p))
    monkeypatch.setattr(bench, "catalog", lambda: {bench.router.JEV, bench.router.LUNA})
    calls = Counter()

    def decide(text, questions, *, task, provider, model, max_price, timeout):
        assert max_price == bench.PRICE and timeout >= 300
        calls[model] += 1
        if model == bench.router.LUNA and blocked:
            raise client.GuardrailError()
        result = client._local(text, questions)
        if provider != "deterministic":
            result["est_cost_usd"] = .001
        return result

    monkeypatch.setattr(client, "decide", decide)
    report = bench.run(live=True)
    assert calls[client.OPENAI_MODEL] == (24 if blocked else 0)
    assert calls[bench.router.LUNA] == (1 if blocked else 24)
    assert report["reserved_usd"] < .50
    assert all(r["brier"] == pytest.approx(2 * (1 - r["accuracy_pct"] / 100))
               for r in report["results"] if r["valid"])
    calls.clear()
    report = bench.run(live=True, max_spend_usd=.01)
    assert sum(calls.values()) == 26
    assert all(r["accuracy_pct"] is None for r in report["results"] if r["valid"] < 18)


def test_checked_in_results_match_both_docs_and_default():
    docs = bench.Path(bench.__file__).resolve().parents[1] / "docs"
    report = json.loads((docs / "DECISION_API_BENCHMARK.json").read_text())
    assert bench.markdown(report) == (docs / "DECISION_API_BENCHMARK.md").read_text()
    assert bench.table(report) in (docs / "THREE_TIER_INTELLIGENCE.md").read_text()
    top = next(row for row in report["results"] if row["provider"] == "openrouter")
    assert top["model"] == client.OPENROUTER_MODEL
    for run in (report, report["pilot"]):
        for r in run["results"]:
            assert r == bench.summarize(r["provider"], r["model"], r["items"], r["status"], run["passes"])
            for item in r["items"]:
                task, gold, _ = bench.ITEMS[item["id"] - 1]
                assert (item["task"], item["gold"]) == (task, gold)
                if "prediction" in item:
                    probs = item["probabilities"]
                    assert probs.keys() == bench.routing.TASKS[task][1].keys()
                    assert item["brier"] == pytest.approx(sum((p - (k == gold)) ** 2 for k, p in probs.items()))
    assert report["total_with_pilot_usd"] < .50


def test_no_direct_retry_or_unknown_cost_padding(offline, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-router")
    monkeypatch.setenv("OPENAI_API_KEY", "test-direct")
    monkeypatch.setattr(bench, "catalog", lambda: {bench.router.JEV, bench.router.LUNA})
    offline.side_effect = client.DecisionError("failed")
    report = bench.run(True, .01)
    assert offline.call_count == 1
    assert all(r["provider"] != "openai" for r in report["results"])
    assert report["reserved_usd"] == bench.RESERVE
    assert client.telemetry.stats()["unknown_cost_calls"] == 1
