"""Peer outreach decisions at enqueue, approval, and draft preflight."""

import json

import pytest

from tools import launch_postflight_gate as launch
from tools import publish_queue as queue


WARNING = "[PEER_OUTREACH_UNCHECKED]"
REASON = "solo comedy benchmark, no external datasets"
PACKET = {
    "id": "comedy",
    "post1_text": "I tested 12 models on 50 jokes I wrote.",
    "github_url": "https://github.com/rpinho/science",
    "zenodo_doi": "10.5281/zenodo.1234567",
}


@pytest.mark.parametrize("decision", [
    None,
    "contacted",
    {"status": "unchecked", "reason": REASON},
    {"status": "contacted", "contacts": []},
    {"status": "contacted", "contacts": "Ada"},
    {"status": "contacted", "contacts": [None]},
    {"status": "contacted", "contacts": ["\u00a0"]},
    {"status": "not_needed", "reason": "  "},
])
def test_required_packet_gate_rejects_incomplete_decisions(decision):
    ok, errors, _ = queue.run_packet_gates(
        {**PACKET, "peer_outreach": decision}, require_peer_outreach_check=True,
    )
    assert not ok
    assert any(WARNING in error for error in errors)


def test_packet_can_require_outreach_without_cli_flag(tmp_path):
    packet = {**PACKET, "require_peer_outreach_check": True}
    result = queue.enqueue_packet(packet, state_dir=tmp_path)
    assert not result["ok"]
    assert WARNING in result["errors"][0]
    assert queue.load_queue(tmp_path)["packets"] == []

    packet["peer_outreach"] = {"status": "contacted", "contacts": ["Ada"]}
    assert queue.enqueue_packet(packet, state_dir=tmp_path)["ok"]
    assert queue.get_status(state_dir=tmp_path, ledger_path=None)["warnings"] == []


def test_enqueue_rejects_conflicting_decisions(capsys):
    with pytest.raises(SystemExit) as exc:
        queue.main(["enqueue", "--packet", "-", "--peer-outreach-contacted", "Ada",
                    "--peer-outreach-skip-reason", REASON])
    assert exc.value.code == 2
    assert "--peer-outreach-skip-reason" in capsys.readouterr().err


@pytest.mark.parametrize(("flags", "expected"), [
    ([], None),
    (["--peer-outreach-contacted", " Ada,  Grace "],
     {"status": "contacted", "contacts": ["Ada", "Grace"], "reason": ""}),
    (["--peer-outreach-skip-reason", REASON],
     {"status": "not_needed", "contacts": [], "reason": REASON}),
])
def test_enqueue_cli_and_approval_signal(tmp_path, capsys, flags, expected):
    path = tmp_path / "packet.json"
    path.write_text(json.dumps(PACKET), encoding="utf-8")
    args = ["--state-dir", str(tmp_path), "enqueue", "--packet", str(path),
            "--require-peer-outreach-check", "--json", *flags]
    rc = queue.main(args)
    result = json.loads(capsys.readouterr().out)
    if expected is None:
        assert rc == 1 and WARNING in result["errors"][0]
        assert queue.load_queue(tmp_path)["packets"] == []
        return

    assert rc == 0, result
    queue.tick_queue(state_dir=tmp_path, ledger_path=None)
    [signal] = queue.pop_signals(state_dir=tmp_path)
    assert signal["require_peer_outreach_check"] is True
    assert signal["peer_outreach"] == expected
    assert "peer_outreach_warning" not in signal


def test_legacy_packets_warn_before_and_during_approval(tmp_path, capsys):
    state = queue.default_queue_state()
    state["packets"] = [
        {**PACKET, "id": status.lower(), "status": status}
        for status in ("READY", "HELD", "PUBLISHED", "REJECTED")
    ]
    queue.save_queue(tmp_path, state)
    args = ["--state-dir", str(tmp_path), "--ledger", str(tmp_path / "unused.json")]
    assert queue.main([*args, "status"]) == 0
    out = capsys.readouterr().out
    assert out.count(WARNING) == 2
    assert f"ready: {WARNING}" in out and f"held: {WARNING}" in out

    assert queue.main([*args, "pop-signals", "--json"]) == 0
    output = capsys.readouterr()
    assert json.loads(output.out) == []
    assert output.err.count(WARNING) == 2

    queue.tick_queue(state_dir=tmp_path, ledger_path=None)
    assert queue.main([*args, "status", "--json"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert any(f"ready: {WARNING}" in warning for warning in status["warnings"])
    assert queue.main([*args, "pop-signals"]) == 0
    [signal] = json.loads(capsys.readouterr().out)
    assert signal["id"] == "ready"
    assert WARNING in signal["peer_outreach_warning"]
    assert "peer_outreach_warning" not in queue.load_signals(tmp_path)[0]


@pytest.mark.parametrize(("flags", "expected_rc"), [
    ([], 1),
    (["--peer-outreach-status", "unchecked", "--peer-outreach-note", REASON], 1),
    (["--peer-outreach-status", "contacted"], 1),
    (["--peer-outreach-status", "contacted", "--peer-outreach-note", " , "], 1),
    (["--peer-outreach-status", "not_needed", "--peer-outreach-note", "  "], 1),
    (["--peer-outreach-status", "contacted", "--peer-outreach-note", "Ada, Grace"], 0),
    (["--peer-outreach-status", "not_needed", "--peer-outreach-note", REASON], 0),
])
def test_draft_cli_requires_decision_and_note(tmp_path, capsys, flags, expected_rc):
    draft = tmp_path / "draft.txt"
    draft.write_text(PACKET["post1_text"], encoding="utf-8")
    rc = launch.main(["--draft-text", str(draft), "--no-github", "--no-zenodo",
                      "--require-peer-outreach", *flags])
    assert rc == expected_rc
    assert ("PEER_OUTREACH_UNCHECKED" in capsys.readouterr().out) == (expected_rc == 1)
