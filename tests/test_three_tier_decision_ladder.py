"""Offline integration tests for optional decision scoring."""

import io
import json
import sys
from unittest.mock import Mock, patch

import pytest

from tools import assembly_line, decision_client as client, editorial_lint
from tools import factory_decision_prescreen as factory, publish_queue as queue


PACKET = {
    "id": "sample",
    "post1_text": "I counted 12 rows in a table that reported 15.",
    "reply1_text": "Three entries were duplicates.",
    "no_github": True,
    "no_zenodo": True,
}
USAGE = {"total_input_tokens": 47, "total_output_tokens": 0, "total_tokens": 47}


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("RSTACK_DECISION_KEYCHAIN", "0")
    monkeypatch.delenv("RSTACK_USE_DECISION_API", raising=False)
    monkeypatch.delenv("RSTACK_DECISION_API", raising=False)
    with patch.object(client, "_post", side_effect=AssertionError("unexpected request")) as post:
        yield post


def configure_gemini(monkeypatch, post, **probabilities):
    monkeypatch.setenv("GOOGLE_API_KEY", "test-google")

    def respond(host, path, headers, payload, timeout):
        assert host == "generativelanguage.googleapis.com" and timeout == 5
        answers = {}
        for name in payload["questions"]:
            p = probabilities.get(name, 0.4)
            answers[name] = {"type": "noul", "noul": p, "confidence": max(p, 1 - p)}
        return {"answers": answers, "usage": USAGE}

    post.side_effect = respond


def enqueue(tmp_path, monkeypatch, capsys, *flags):
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(PACKET)))
    assert queue.main(["--state-dir", str(tmp_path), "enqueue", "--packet", "-",
                       "--json", *flags]) == 0
    return json.loads(capsys.readouterr().out)


@pytest.mark.parametrize("reason", ["no_api_key", "disabled", "decision_error"])
def test_fallback_across_pipelines(reason, offline, monkeypatch, capsys, tmp_path):
    if reason == "disabled":
        monkeypatch.setenv("RSTACK_DECISION_API", "0")
        monkeypatch.setenv("GEMINI_API_KEY", "test-google")
        monkeypatch.setattr(client, "_gemini_key", Mock(side_effect=AssertionError("key lookup")))
    elif reason == "decision_error":
        monkeypatch.setenv("OPENROUTER_API_KEY", "test-router")
        offline.side_effect = TimeoutError("private details")
    if reason != "decision_error":
        assert client.is_available() == (False, reason)

    expected = {"available": False, "skipped_reason": reason}
    assert client.safe_triage("draft") == expected
    assert client.try_decide("candidate", factory.QUESTIONS) == expected
    assert editorial_lint.main(["--text", PACKET["post1_text"], "--json", "--use-decision-api"]) == 0
    out = capsys.readouterr()
    review = json.loads(out.out)
    assert review["status"] == "PASS" and review["violation_count"] == 0
    assert review["decision_api"] == [{"source": "<text>", **expected}]
    assert "decision_api: skipped (no key)" in out.err if reason == "no_api_key" else reason in out.err

    result = enqueue(tmp_path, monkeypatch, capsys, "--use-decision-api")
    assert result["peer_outreach_advisory"] == expected
    assert "[PEER_OUTREACH_UNCHECKED]" in result["peer_outreach_warning"]
    [packet] = queue.load_queue(tmp_path)["packets"]
    assert packet["peer_outreach"] is None and packet["peer_outreach_advisory"] == expected

    assert factory.main(["--title", "Study", "--abstract", "12 rows"]) == 0
    screen = json.loads(capsys.readouterr().out)
    assert not screen["available"] and screen["skipped_reason"] == reason
    assert screen["worth_frontier_audit"] is True and screen["fallback"] == "tier0"
    assert screen["priority_score"] is None
    if reason != "decision_error":
        with patch.object(factory, "_with_images", side_effect=AssertionError("media read")):
            assert factory.prescreen_candidate("Study", "", media_paths=["example.png"]) == screen
        offline.assert_not_called()


def test_auto_selection_and_strict_offline(offline, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai")
    assert client.is_available() == (False, "no_api_key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-router")
    assert client.is_available() == (True, "openrouter")
    assert client.is_available("gemini") == (False, "no_api_key")
    monkeypatch.setenv("GEMINI_API_KEY", "test-google")
    assert client.is_available() == (True, "gemini")
    assert client.is_available("openai") == (True, "openai")
    monkeypatch.setenv("RSTACK_DECISION_API", "0")
    with pytest.raises(client.DecisionError):
        client.decide("study", factory.QUESTIONS)
    offline.assert_not_called()


def test_keychain_selection_and_timeout(monkeypatch, offline):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.delenv("RSTACK_DECISION_KEYCHAIN")
    with patch.object(client.subprocess, "run", return_value=Mock(stdout=b"test-keychain")) as run:
        assert client.is_available() == (True, "gemini")
        run.side_effect = client.subprocess.TimeoutExpired("security", 5)
        assert client.is_available() == (False, "no_api_key")
    offline.assert_not_called()


@pytest.mark.parametrize("slop,clear,flags", [
    (0.8, 0.25, {"DECISION_API_SLOP": 0.8, "DECISION_API_ELI5_LOW": 0.25}),
    (0.79999, 0.25001, {}),
    (0.912345, 0.9, {"DECISION_API_SLOP": 0.912345}),
])
def test_editorial_probabilities_are_advisory(offline, monkeypatch, capsys, slop, clear, flags):
    configure_gemini(monkeypatch, offline, has_ai_slop=slop, is_eli5_clear=clear)
    monkeypatch.setenv("RSTACK_USE_DECISION_API", "1")
    monkeypatch.setattr(sys, "stdin", io.StringIO("Only 12 rows matched."))
    assert editorial_lint.main(["--json", "-"]) == 0
    out = capsys.readouterr()
    report = json.loads(out.out)
    assert report["violations"] == []
    [review] = report["decision_api"]
    assert review["has_ai_slop"] == slop and review["is_eli5_clear"] == clear
    assert review["warnings"] == flags
    for rule, p in flags.items():
        assert f"[{rule}] probability={p}" in out.err
    offline.assert_called_once()


def test_tier_zero_first_and_defaults(offline, monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "test-google")
    assert editorial_lint.main(["--text", "Clean draft.", "--json"]) == 0
    assert "decision_api" not in json.loads(capsys.readouterr().out)
    good, bad = tmp_path / "good", tmp_path / "bad"
    good.write_text("Clean draft.")
    bad.write_text("Bad -- draft.")
    assert editorial_lint.main([str(good), str(bad), "--use-decision-api"]) == 1
    capsys.readouterr()
    assert "peer_outreach_advisory" not in enqueue(tmp_path, monkeypatch, capsys)
    strict = queue.enqueue_packet(PACKET, state_dir=tmp_path, require_peer_outreach_check=True,
                                  use_decision_api=True)
    assert not strict["ok"] and "[PEER_OUTREACH_UNCHECKED]" in strict["errors"][0]
    checked = enqueue(tmp_path, monkeypatch, capsys, "--replace", "--use-decision-api",
                      "--peer-outreach-skip-reason", "Own dataset")
    assert "peer_outreach_advisory" not in checked
    offline.assert_not_called()


@pytest.mark.parametrize("probability,recommended", [(0.5, True), (0.499, False)])
def test_peer_advice_survives_approval(offline, monkeypatch, capsys, tmp_path, probability, recommended):
    configure_gemini(monkeypatch, offline, needs_peer_outreach=probability)
    monkeypatch.setenv("RSTACK_USE_DECISION_API", "1")
    with patch.object(queue.subprocess, "run", wraps=queue.subprocess.run) as run:
        result = enqueue(tmp_path, monkeypatch, capsys)
        for call in run.call_args_list:
            if str(queue.EDITORIAL_LINT_SCRIPT) in call.args[0]:
                assert call.kwargs["env"]["RSTACK_USE_DECISION_API"] == "0"
    offline.assert_called_once()
    advisory = {"available": True, "probability": probability, "recommended": recommended}
    assert result["peer_outreach_advisory"] == advisory
    status = queue.get_status(state_dir=tmp_path, ledger_path=None)
    assert status["ready_queue"][0]["peer_outreach_advisory"] == advisory
    queue.tick_queue(state_dir=tmp_path, ledger_path=None)
    [signal] = queue.pop_signals(state_dir=tmp_path)
    assert signal["peer_outreach"] is None and signal["peer_outreach_advisory"] == advisory
    assert "[PEER_OUTREACH_UNCHECKED]" in signal["peer_outreach_warning"]


def test_single_pass_factory(offline, monkeypatch, tmp_path):
    configure_gemini(monkeypatch, offline, has_verifiable_numeric_claim=0.95,
                     likely_data_integrity_issue=0.23, worth_frontier_audit=0.49)
    image = tmp_path / "figure.png"
    image.write_bytes(b"test-image")
    screen = factory.prescreen_candidate("Study", "12 rows", media_paths=[image])
    assert screen == {"available": True, "provider": "gemini", "has_verifiable_numeric_claim": 0.95,
                      "likely_data_integrity_issue": 0.23, "worth_frontier_audit": False,
                      "priority_score": 0.49}
    offline.assert_called_once()
    payload = offline.call_args.args[3]
    assert payload["questions"] == factory.QUESTIONS
    assert payload["input"][1]["mime_type"] == "image/png"
    assert str(image) not in json.dumps(payload)


def test_openai_factory_and_reject_generated_tokens(offline, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai")
    monkeypatch.setenv("RSTACK_DECISION_PROVIDER", "openai")
    offline.side_effect = None
    offline.return_value = {
        "answers": [{"name": name, "type": "predicate", "probability": 0.82} for name in factory.QUESTIONS],
        "usage": {"input_tokens": 47, "output_tokens": 0, "total_tokens": 47},
    }
    screen = factory.prescreen_candidate("Study", "12 rows")
    assert screen["worth_frontier_audit"] and screen["priority_score"] == 0.82
    assert screen["provider"] == "openai" and offline.call_args.args[0] == "api.openai.com"
    offline.return_value["usage"]["output_tokens"] = 1
    assert factory.prescreen_candidate("Study", "")["skipped_reason"] == "unexpected_output_tokens"
    offline.return_value = {}
    assert factory.prescreen_candidate("Study", "")["fallback"] == "tier0"


def test_assembly_prescreen_is_optional_and_bounded(offline, monkeypatch, capsys, tmp_path):
    for name in ("IDEAS_RUNNER_LATEST", "VELOCITY_PATH", "LEDGER_PATH", "PUBLISH_BACKLOG_PATH",
                 "IDEAS_BACKLOG_PATH", "ASSEMBLY_STATE_DIR", "STATE_DIR"):
        monkeypatch.setattr(assembly_line, name, tmp_path / name)
    ideas = [{"id": i, "title": f"Study {i}", "hook": "12 rows", "x_score": i} for i in range(7)]
    assembly_line.IDEAS_BACKLOG_PATH.write_text(json.dumps({"items": ideas}))

    def top_five(*flags):
        monkeypatch.setattr(sys, "argv", ["assembly_line", "--status", "--json", *flags])
        assert assembly_line.main() == 0
        return json.loads(capsys.readouterr().out)["stage1_ideas"]["top5"]

    baseline = top_five()
    assert all("decision_prescreen" not in item for item in baseline)
    skipped = top_five("--use-decision-prescreen")
    assert all(item["decision_prescreen"]["skipped_reason"] == "no_api_key" for item in skipped)
    configure_gemini(monkeypatch, offline, worth_frontier_audit=0.1)
    scored = top_five("--use-decision-prescreen")
    assert offline.call_count == len(scored) == 5
    assert all(item.pop("decision_prescreen")["priority_score"] == 0.1 for item in scored)
    assert scored == baseline
