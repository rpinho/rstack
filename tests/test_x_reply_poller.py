"""Unit tests for tools/x_reply_poller.py."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys

import pytest

from tools import x_reply_poller as poller

OWN_UID = "2112278721507864576"
OWN_CONV = "2139097021759857142"
OWN_REPLY1 = "2139097085584552043"
OTHER_CONV = "2139000000000000000"
NOW = 1798903200.0  # 2027-01-02T15:20:00Z


def _iso(offset_hours: float = -1.0) -> str:
    return datetime.fromtimestamp(NOW + offset_hours * 3600.0, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_receipt(tmp_path: Path) -> Path:
    # Fresh snowflake IDs near 2027-01-02 (within 180d of NOW).
    receipt = {
        "topic": "Open science empirical audit replies",
        "tone_notes": "Direct, plain-spoken first-person empirical scientist voice with concrete numbers and zero hype.",
        "draft_slop_score": 1,
        "benchmarks": [
            {
                "handle": "karpathy",
                "id": "2116957135661945283",
                "url": "https://x.com/karpathy/status/2116957135661945283",
                "text": "Weekend hack: filtered 43M comments to 6,454 videos that keep being recommended.",
                "slop_score": 1,
            },
            {
                "handle": "poteto",
                "id": "2134710370057244864",
                "url": "https://x.com/poteto/status/2134710370057244864",
                "text": "Hope you do not mind, I checked your profile and you should keep seeing replies on For You.",
                "slop_score": 1,
            },
        ],
    }
    p = tmp_path / "receipt.json"
    p.write_text(json.dumps(receipt), encoding="utf-8")
    return p


def _write_ledger(tmp_path: Path) -> Path:
    ledger = {
        "account": "@rpinho_sci",
        "tweets": [
            {
                "id": "2138000000000000001",
                "conversation_id": "2138000000000000001",
                "text": "I audited 100 clinical trials and found 14 with flipped p-values.",
            },
            {
                "id": "2138000000000000099",
                "conversation_id": OWN_CONV,
                "in_reply_to_user_id": "5555",
                "referenced_tweets": [{"type": "replied_to", "id": "2139370000000000001"}],
                "text": "Already answered this question earlier.",
            },
        ],
        "posts": [
            {
                "tweet_id": OWN_CONV,
                "kind": "root",
                "topic": "global_science_audit_2026_2027",
                "text": "I synthesized 52 open-science audits to estimate how much published science has errors.",
            },
            {
                "tweet_id": OWN_REPLY1,
                "kind": "self_reply",
                "in_reply_to_tweet_id": OWN_CONV,
                "text": "Code and full ledger: https://github.com/rpinho/science",
            },
        ],
    }
    p = tmp_path / "ledger.json"
    p.write_text(json.dumps(ledger), encoding="utf-8")
    return p


def _make_mention(
    mid: str,
    text: str,
    *,
    conv_id: str = OWN_CONV,
    author_id: str = "9001",
    in_reply_to_user_id: str = OWN_UID,
    replied_to_id: str = OWN_CONV,
    offset_hours: float = -1.0,
) -> dict:
    return {
        "id": mid,
        "author_id": author_id,
        "conversation_id": conv_id,
        "in_reply_to_user_id": in_reply_to_user_id,
        "created_at": _iso(offset_hours),
        "referenced_tweets": [{"type": "replied_to", "id": replied_to_id}],
        "text": text,
    }


def test_own_thread_filtering_and_deduplication(tmp_path: Path) -> None:
    ledger = json.loads(_write_ledger(tmp_path).read_text(encoding="utf-8"))
    idx = poller.index_own_threads(ledger, OWN_UID)
    assert OWN_CONV in idx["own_root_conv_ids"]
    assert OWN_REPLY1 in idx["own_thread_tweet_ids"]
    assert "2139370000000000001" in idx["already_replied_ids"]

    mentions = [
        _make_mention("1001", "@rpinho_sci How did you handle closed datasets?"),
        _make_mention("1002", "@rpinho_sci Already seen", conv_id=OWN_CONV),
        _make_mention("1003", "@rpinho_sci On someone else's thread", conv_id=OTHER_CONV, replied_to_id=OTHER_CONV),
        _make_mention("1004", "@rpinho_sci Self mention", author_id=OWN_UID),
        _make_mention("1005", "@rpinho_sci Too old mention", offset_hours=-72.0),
        _make_mention("2139370000000000001", "@rpinho_sci Already answered in ledger"),
        _make_mention("1006", "@other @rpinho_sci Side chat", in_reply_to_user_id="7777", replied_to_id="8888"),
        _make_mention("1007", "@rpinho_sci Bot reply", author_id="9002"),
    ]
    users = {"9001": "researcher_a", "9002": "grok"}
    seen = {"1002": {"status": "replied"}}

    cands, auto_seen = poller.filter_own_thread_mentions(
        mentions, users, idx, seen, OWN_UID, now=NOW
    )
    assert [c["id"] for c in cands] == ["1001"]
    assert "2139370000000000001" in auto_seen
    assert "1006" in auto_seen
    assert "1007" in auto_seen


def test_skip_triage_on_thank_you_closure() -> None:
    called = False

    def fail_if_called(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("Decision API should not be needed for obvious thank-you closure")

    decision, reason = poller.triage_mention(
        "@rpinho_sci Thank you, Ricardo. Much appreciated.",
        "Parent thread context",
        author_handle="reader1",
        decide_fn=fail_if_called,
    )
    assert decision == "SKIP"
    assert "polite_closure" in reason
    assert not called


def test_triage_uses_gemini_decision_1() -> None:
    seen_calls = []

    def fake_decide(payload, questions, **kwargs):
        seen_calls.append(kwargs)
        return {"answers": {"reply_action": {"choice": "REPLY", "confidence": 0.94}}}

    decision, reason = poller.triage_mention(
        "@rpinho_sci How do you separate honest mistakes from deliberate fraud in the capture-recapture model?",
        "I synthesized 52 open-science audits.",
        author_handle="stats_prof",
        decide_fn=fake_decide,
    )
    assert decision == "REPLY"
    assert "gemini-decision-1" in reason
    assert seen_calls[0]["model"] == "gemini-decision-1"
    assert seen_calls[0]["provider"] == "gemini"


def test_xlint_safety_gate_blocks_em_dash_and_slop_and_passes_clean(tmp_path: Path) -> None:
    receipt = _write_receipt(tmp_path)

    ok_em, reasons_em = poller.validate_reply_safety(
        "Good question — I separated them using two independent datasets.",
        receipt_path=receipt,
    )
    assert not ok_em
    assert any("em dash" in r.lower() for r in reasons_em)

    ok_pol, reasons_pol = poller.validate_reply_safety(
        "This is obviously because of Trump and Democrats in Congress.",
        receipt_path=receipt,
    )
    assert not ok_pol
    assert any("political" in r.lower() for r in reasons_pol)

    ok_plural, reasons_plural = poller.validate_reply_safety(
        "We checked 52 audits and our code is on GitHub.",
        receipt_path=receipt,
    )
    assert not ok_plural
    assert any("first-person plural" in r.lower() for r in reasons_plural)

    ok_clean, reasons_clean = poller.validate_reply_safety(
        "I separated honest errors from intentional misconduct by comparing self-report surveys against image-duplication screens.",
        receipt_path=receipt,
    )
    assert ok_clean, f"Expected clean reply to pass xlint, got: {reasons_clean}"


def test_dry_run_makes_zero_posts_and_no_state_writes(tmp_path: Path) -> None:
    ledger_path = _write_ledger(tmp_path)
    seen_path = tmp_path / "seen.json"
    telemetry_path = tmp_path / "telemetry.jsonl"
    receipt_path = _write_receipt(tmp_path)

    seen_path.write_text(json.dumps({"user_id": OWN_UID, "username": "rpinho_sci", "seen": {}}), encoding="utf-8")
    post_calls: list[list[str]] = []

    def fake_runner(cmd, **kwargs):
        if any("xlint.py" in str(c) for c in cmd):
            return subprocess.run(cmd, **kwargs)
        if "POST" in cmd:
            post_calls.append(cmd)
            raise AssertionError("dry-run must NEVER call POST /2/tweets")
        if "/mentions" in " ".join(cmd):
            resp = {
                "data": [
                    _make_mention("2001", "@rpinho_sci Thank you, Ricardo. Much appreciated.", offset_hours=-2.0),
                    _make_mention("2002", "@rpinho_sci Did you check whether closed datasets behave differently?", offset_hours=-1.0),
                ],
                "includes": {"users": [{"id": "9001", "username": "reader_a"}]},
            }
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(resp), stderr="")
        raise AssertionError(f"Unexpected cmd: {cmd}")

    def fake_decide(payload, questions, **kwargs):
        return {"answers": {"reply_action": {"choice": "REPLY", "confidence": 0.92}}}

    def fake_draft(mention_text, author_handle, parent_context, lint_feedback=""):
        return "Closed datasets are the hardest part. I bounded that gap with a Monte Carlo sensitivity range across open and closed rates."

    summary = poller.run_once(
        ledger_path=ledger_path,
        seen_path=seen_path,
        telemetry_path=telemetry_path,
        receipt_path=receipt_path,
        dry_run=True,
        now=NOW,
        runner=fake_runner,
        decide_fn=fake_decide,
        draft_fn=fake_draft,
        allow_vx_fallback=False,
    )

    assert post_calls == []
    assert summary["dry_run"] is True
    assert summary["skipped"] == 1
    assert summary["replied"] == 1
    assert not telemetry_path.exists()
    assert json.loads(seen_path.read_text(encoding="utf-8"))["seen"] == {}


def test_live_run_posts_solicited_with_spacing_cap_and_retry(tmp_path: Path) -> None:
    ledger_path = _write_ledger(tmp_path)
    seen_path = tmp_path / "seen.json"
    telemetry_path = tmp_path / "telemetry.jsonl"
    receipt_path = _write_receipt(tmp_path)

    seen_path.write_text(json.dumps({"user_id": OWN_UID, "username": "rpinho_sci", "seen": {}}), encoding="utf-8")

    posted: list[tuple[dict, dict]] = []
    sleeps: list[float] = []
    draft_attempts: dict[str, int] = {}

    def fake_runner(cmd, **kwargs):
        if any("xlint.py" in str(c) for c in cmd):
            return subprocess.run(cmd, **kwargs)
        if "/mentions" in " ".join(cmd):
            resp = {
                "data": [
                    _make_mention("3001", "@rpinho_sci Thank you, Ricardo. Much appreciated.", offset_hours=-4.0),
                    _make_mention("3002", "@rpinho_sci How big was the sample in your synthesis?", offset_hours=-3.0),
                    _make_mention("3003", "@rpinho_sci Are the scripts public so I can rerun them?", offset_hours=-2.0),
                    _make_mention("3004", "@rpinho_sci What about non-English journals?", offset_hours=-1.0),
                ],
                "includes": {"users": [{"id": "9001", "username": "scientist_x"}]},
            }
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(resp), stderr="")
        if "POST" in cmd and "/2/tweets" in cmd:
            env = kwargs.get("env") or {}
            data_idx = cmd.index("-d") + 1
            payload = json.loads(cmd[data_idx])
            posted.append((payload, env))
            return subprocess.CompletedProcess(
                cmd, 0, stdout=json.dumps({"data": {"id": f"999000{len(posted)}"}}), stderr=""
            )
        raise AssertionError(f"Unexpected cmd: {cmd}")

    def fake_decide(payload, questions, **kwargs):
        return {"answers": {"reply_action": {"choice": "REPLY", "confidence": 0.91}}}

    def fake_draft(mention_text, author_handle, parent_context, lint_feedback=""):
        key = mention_text[:30]
        draft_attempts[key] = draft_attempts.get(key, 0) + 1
        if "How big" in mention_text and draft_attempts[key] == 1:
            # First attempt fails xlint (em dash + plural), second attempt succeeds!
            return "Great point — we checked 52 audits."
        return "I pooled 52 open-science audits in the ledger and linked the exact scripts in the repo so anyone can rerun them."

    summary = poller.run_once(
        ledger_path=ledger_path,
        seen_path=seen_path,
        telemetry_path=telemetry_path,
        receipt_path=receipt_path,
        max_replies=2,
        spacing_s=12.0,
        dry_run=False,
        now=NOW,
        runner=fake_runner,
        decide_fn=fake_decide,
        draft_fn=fake_draft,
        sleep_fn=sleeps.append,
        allow_vx_fallback=False,
    )

    assert summary["skipped"] == 1
    assert summary["replied"] == 2  # capped at max_replies=2; 3004 deferred
    assert len(posted) == 2
    assert all(env.get("XURL_SCI_SOLICITED") == "1" for _, env in posted)
    assert len(sleeps) == 1 and sleeps[0] > 0

    # Verify seen state updated for skipped + replied, and NOT for deferred 3004
    seen_data = json.loads(seen_path.read_text(encoding="utf-8"))["seen"]
    assert seen_data["3001"]["status"] == "skipped"
    assert seen_data["3002"]["status"] == "replied"
    assert seen_data["3003"]["status"] == "replied"
    assert "3004" not in seen_data

    # Verify ledger got 2 appended posts
    updated_ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    poller_posts = [p for p in updated_ledger["posts"] if p.get("method") == "x_reply_poller"]
    assert len(poller_posts) == 2

    # Verify telemetry JSONL written
    lines = [json.loads(ln) for ln in telemetry_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    events = [ln["event"] for ln in lines]
    assert events.count("skip") == 1
    assert events.count("replied") == 2
    assert "poll_summary" in events
