"""Offline tests for both Decisions transports, CLI and opt-in Gmail triage."""

import base64
import io
import json
import subprocess
from unittest.mock import Mock, patch

import pytest

from tools import decision_client as client
from tools import science_gmail_poller as poller


QUESTION = {"ok": {"type": "noul", "instructions": "Is this OK?"}}
USAGE = {"total_input_tokens": 94, "total_output_tokens": 0, "total_tokens": 94}
FALLBACK = "CLARIFICATION_OR_DISPUTE"


def noul(p):
    return {"type": "noul", "noul": p, "confidence": max(p, 1 - p)}


def response(answers):
    return json.dumps({"answers": answers, "usage": USAGE}).encode()


def reply_answers(choice="confirmed_error", confidence=0.75):
    names = ["confirmed_error", "investigating", "disputed", "out_of_office", "other_or_noise"]
    return {
        "reply_category": {
            "type": "choice", "choice": choice, "confidence": confidence,
            "probabilities": {k: confidence if k == choice else (1 - confidence) / 4 for k in names},
        },
        "needs_owner_attention": noul(0.81),
        "likely_scam_or_phishing": noul(0.03),
    }


@pytest.fixture(autouse=True)
def http(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("SCIENCE_POLLER_USE_DECISION_API", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "fake-google")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with patch.object(client.http.client, "HTTPSConnection") as https:
        resp = https.return_value.getresponse.return_value
        resp.status = 200
        resp.read.return_value = response({"ok": noul(0.99)})
        yield https


def sent(http):
    method, path, body, headers = http.return_value.request.call_args.args
    assert method == "POST"
    assert headers["Content-Type"] == "application/json"
    return path, json.loads(body), headers


def test_google_request_and_env_precedence(http, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "fake-fallback")
    with patch.object(subprocess, "run") as run:
        result = client.decide("hello", QUESTION, timeout=7)
        http.assert_called_once_with("generativelanguage.googleapis.com", timeout=7)
        path, payload, headers = sent(http)
        assert path == "/v1beta/decisions"
        assert headers["x-goog-api-key"] == "fake-google"
        assert payload == {"model": "gemini-decision-1", "input": "hello", "questions": QUESTION}
        assert result["answers"]["ok"] == noul(0.99)
        assert result["usage"] == USAGE and result["latency_ms"] >= 0
        assert "fake-google" not in json.dumps(result)
        monkeypatch.delenv("GEMINI_API_KEY")
        client.decide("hello", QUESTION)
        assert sent(http)[2]["x-goog-api-key"] == "fake-fallback"
        run.assert_not_called()


@pytest.mark.parametrize("stored", [
    b"fake-local\n",
    b"go-keyring-base64:" + base64.b64encode(b"fake-local"),
    b"go-keyring-encoded:" + b"fake-local".hex().encode(),
])
def test_keychain(http, monkeypatch, stored):
    monkeypatch.delenv("GEMINI_API_KEY")
    monkeypatch.setattr(client.sys, "platform", "darwin")
    with patch.object(subprocess, "run", return_value=Mock(stdout=stored)) as run:
        client.decide("hello", QUESTION)
        run.assert_called_once_with(
            ["/usr/bin/security", "find-generic-password", "-s", "gemini-api", "-w"],
            capture_output=True, check=True, timeout=5,
        )
    assert sent(http)[2]["x-goog-api-key"] == "fake-local"


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_no_key_is_silent_and_offline(http, monkeypatch, platform):
    monkeypatch.delenv("GEMINI_API_KEY")
    monkeypatch.setattr(client.sys, "platform", platform)
    with patch.object(subprocess, "run", side_effect=OSError("private")) as run:
        with pytest.raises(client.DecisionError, match="GEMINI_API_KEY"):
            client.decide("hello", QUESTION)
        assert run.call_count == int(platform == "darwin")
    http.assert_not_called()


def test_multimodal_and_score(http):
    parts = [{"type": "text", "text": "Damage?"}, {"type": "image", "mime_type": "image/png", "data": "AA=="}]
    questions = {"damage": {"type": "score", "instructions": "Rate damage.", "criteria": ["None", "Major"]}}
    score = {"type": "score", "score": 0.8, "confidence": 0.8, "legend": {"0": "None", "1": "Major"},
             "probabilities": {"0": 0.2, "1": 0.8}}
    http.return_value.getresponse.return_value.read.return_value = response({"damage": score})
    result = client.decide(parts, questions)
    assert sent(http)[1]["input"] == parts
    assert result["answers"]["damage"] == score


def test_google_batch_limit(http):
    questions = {str(i): QUESTION["ok"] for i in range(1000)}
    http.return_value.getresponse.return_value.read.return_value = response({k: noul(0.8) for k in questions})
    assert len(client.decide("hello", questions)["answers"]) == 1000
    with pytest.raises(client.DecisionError):
        client.decide("hello", {**questions, **QUESTION})
    http.assert_called_once()


def test_openai_adapts_all_questions(http, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake-openai")
    questions = {
        **QUESTION,
        "topic": {"type": "choice", "instructions": "Topic?", "criteria": {"a": "Apples", "b": "Bread"}},
        "quality": {"type": "score", "instructions": "Quality?", "criteria": ["Bad", "Good"]},
    }
    http.return_value.getresponse.return_value.read.return_value = json.dumps({
        "model": "gpt-6-luna",
        "answers": [
            {"name": "topic", "type": "choice", "choice": "a", "confidence": 0.8,
             "probabilities": [{"value": "a", "probability": 0.8}, {"value": "b", "probability": 0.2}]},
            {"name": "ok", "type": "predicate", "probability": 0.1},
            {"name": "quality", "type": "score", "score": 0.8, "confidence": 0.8,
             "probabilities": [{"value": 0, "probability": 0.2}, {"value": 1, "probability": 0.8}]},
        ],
        "usage": {"input_tokens": 94, "output_tokens": 0, "total_tokens": 94},
    }).encode()
    result = client.decide("apple", questions, provider="openai")
    http.assert_called_once_with("api.openai.com", timeout=20)
    path, payload, headers = sent(http)
    assert path == "/v1/decisions" and payload["model"] == "gpt-6-luna"
    assert headers["Authorization"] == "Bearer fake-openai" and "x-goog-api-key" not in headers
    predicate, choice, score = payload["questions"]
    assert predicate == {"type": "predicate", "instructions": "Is this OK?", "name": "ok"}
    assert choice["choices"][0] == {"value": "a", "description": "Apples"}
    assert score["levels"][1] == {"label": "1", "description": "Good"}
    assert result["answers"]["ok"] == noul(0.1)
    assert result["answers"]["topic"]["probabilities"] == {"a": 0.8, "b": 0.2}
    assert result["answers"]["quality"]["legend"]["1"] == "Good"
    assert result["usage"] == USAGE


@pytest.mark.parametrize("provider", ["openai", "unsupported"])
def test_no_provider_fallback(http, provider):
    with pytest.raises(client.DecisionError):
        client.decide("hello", QUESTION, provider=provider)
    http.assert_not_called()


@pytest.mark.parametrize("body", [
    b"fake-google", b"{}", response({"ok": noul(1.5)}), response({"ok": noul(float("nan"))}),
    response({"ok": {"type": "refusal"}}),
    json.dumps({"model": "wrong-model", "answers": {"ok": noul(0.8)}, "usage": USAGE}),
    json.dumps({"answers": {"ok": noul(0.7)}, "usage": {"total_input_tokens": 20, "total_tokens": 20}}),
])
def test_reject_bad_responses_including_missing_output_counts(http, body):
    http.return_value.getresponse.return_value.read.return_value = body
    with pytest.raises(client.DecisionError) as exc:
        client.decide("hello", QUESTION)
    assert "fake-google" not in str(exc.value)
    assert exc.value.__context__ is None


@pytest.mark.parametrize("error", ["timeout", "http"])
def test_cli_errors_are_private(http, capsys, error):
    if error == "timeout":
        http.return_value.request.side_effect = TimeoutError("fake-google")
    else:
        resp = http.return_value.getresponse.return_value
        resp.status, resp.read.return_value = 403, b"fake-google"
    assert client.main(["triage", "--text", "private message"]) == 1
    out, err = capsys.readouterr()
    assert not out and "error" in json.loads(err)
    assert "fake-google" not in err and "private message" not in err
    http.return_value.close.assert_called_once()


def test_single_pass_reply_cli(http, capsys):
    answers = reply_answers()
    http.return_value.getresponse.return_value.read.return_value = response(answers)
    assert client.main(["reply", "--subject", "Table", "--text", "We counted twice."]) == 0
    assert json.loads(capsys.readouterr().out)["answers"] == answers
    http.assert_called_once()
    payload = sent(http)[1]
    assert set(payload["questions"]) == set(answers)
    assert json.loads(payload["input"])["subject"] == "Table"


def test_single_pass_triage_stdin(http, monkeypatch, capsys):
    names = ["needs_peer_outreach", "is_eli5_clear", "has_ai_slop", "likely_scam_or_phishing"]
    answers = {name: noul(0.7) for name in names}
    http.return_value.getresponse.return_value.read.return_value = response(answers)
    monkeypatch.setattr(client.sys, "stdin", io.StringIO("private message"))
    assert client.main(["triage", "--context", "DM"]) == 0
    http.assert_called_once()
    payload = sent(http)[1]
    assert list(payload["questions"]) == names
    assert json.loads(payload["input"]) == {"context": "DM", "text": "private message"}
    out = capsys.readouterr().out
    assert json.loads(out)["answers"] == answers
    assert "private message" not in out and "fake-google" not in out


def test_poller_only_ambiguous_once(http, tmp_path):
    http.return_value.getresponse.return_value.read.return_value = response(reply_answers())
    sender = "Author <author@example.org>"
    messages = [
        {"body": "I agree.\n> private history"},
        {"body": "We found an error."},
        {"body": "We will check."},
        {"body": "I am out of office."},
        {"body": "Urgent, please call."},
        {"body": "Hello", "from": "Bik"},
    ]
    ids = [str(i) for i in range(len(messages))]
    replies = [dict({"subject": "Table 1", "from": sender}, **m) for m in messages]
    with patch.object(poller, "gmail", side_effect=[ids, *replies, ids]):
        for _ in range(2):
            assert poller.main(["--once", "--use-decision-api"]) == 0
    http.assert_called_once()
    assert json.loads(sent(http)[1]["input"]) == {"subject": "Table 1", "sender": sender, "body": "I agree."}
    root = tmp_path / ".local/state/rstack"
    state = root / "science_gmail_decisions.json"
    assert state.stat().st_mode & 0o777 == 0o600
    assert json.loads(state.read_text()) == {"0": {
        "decision_api_used": True, "decision_confidence": 0.75, "label": "CONFIRMED",
        "reply_category": "confirmed_error", "needs_owner_attention": True, "likely_scam_or_phishing": False,
    }}
    assert json.loads((root / "science_gmail_seen.json").read_text()) == ids
    digest = (root / "science_gmail_latest.md").read_text()
    assert digest.count("## CONFIRMED") == 2
    assert "75.0% confidence" in digest and "Owner review yes" in digest


@pytest.mark.parametrize("label", ["replied_other", "UNKNOWN"])
def test_poller_alternate_ambiguous_labels(label):
    reply = (label, "Author", "Question", "Hello")
    with patch.object(client, "classify_author_reply", return_value={"answers": reply_answers()}):
        upgraded, metadata = poller.refine_reply(reply)
    assert upgraded[0] == "CONFIRMED" and metadata["decision_api_used"]


@pytest.mark.parametrize("category,confidence,expected", [
    ("confirmed_error", 0.749, FALLBACK), ("other_or_noise", 0.99, FALLBACK),
    ("investigating", 0.99, "INVESTIGATING"), ("out_of_office", 0.98, "OUT_OF_OFFICE"),
    ("disputed", 0.9, "DISPUTED"),
])
def test_poller_env_and_threshold(monkeypatch, tmp_path, capsys, category, confidence, expected):
    monkeypatch.setenv("SCIENCE_POLLER_USE_DECISION_API", "1")
    with patch.object(poller, "gmail", side_effect=[["a"], {"from": "Author", "body": "Hello"}]), \
            patch.object(client, "classify_author_reply", return_value={"answers": reply_answers(category, confidence)}):
        assert poller.main(["--dry-run"]) == 0
    assert f"## {expected}\n" in capsys.readouterr().out
    assert not (tmp_path / ".local").exists()


@pytest.mark.parametrize("mode", ["disabled", "no_key", "timeout", "invalid"])
def test_poller_fallback(http, monkeypatch, capsys, mode):
    if mode == "no_key":
        monkeypatch.delenv("GEMINI_API_KEY")
        monkeypatch.setattr(client.sys, "platform", "linux")
    elif mode == "timeout":
        http.return_value.request.side_effect = TimeoutError("fake-google")
    elif mode == "invalid":
        http.return_value.getresponse.return_value.read.return_value = b"{}"
    with patch.object(poller, "gmail", side_effect=[["m"], {"from": "Author", "body": "Hi"}]):
        assert poller.main(["--dry-run"] + ([] if mode == "disabled" else ["--use-decision-api"])) == 0
    out, err = capsys.readouterr()
    assert f"## {FALLBACK}" in out and not err and "fake-google" not in out
    assert ("Kept the local label" in out) == (mode != "disabled")
    assert http.call_count == int(mode in ("timeout", "invalid"))
