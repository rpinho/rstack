"""Compatibility of the draft gate and strict circular cross-link enforcement."""

import json

from tools.launch_postflight_gate import check_draft_text, check_launch


def test_draft_outreach_is_opt_in(tmp_path):
    draft = tmp_path / "draft.txt"
    draft.write_text("https://github.com/rpinho/science https://zenodo.org/records/1234567")
    assert check_draft_text(draft) == (True, [])


def test_outreach_note_cannot_supply_missing_public_links(tmp_path):
    draft = tmp_path / "draft.txt"
    draft.write_text("I tested 12 models on 50 jokes I wrote.")
    ok, failures = check_draft_text(
        draft,
        require_peer_outreach=True,
        peer_outreach_status="not_needed",
        peer_outreach_note="Own work at https://github.com/rpinho/science https://zenodo.org/records/1234567",
    )
    assert not ok
    assert {failure.split()[0] for failure in failures} == {"MISSING_GITHUB_LINK", "MISSING_ZENODO_DOI"}


def test_circular_crosslinks_enforce_both_directions_on_tweets_schema(tmp_path):
    ledger = tmp_path / "ledger.json"
    base_tweets = [
        {"id": "100", "text": "Prior astronomy discovery"},
        {"id": "200", "text": "New astronomy discovery"},
        {
            "id": "201",
            "reply_to": "200",
            "text": "https://github.com/rpinho/space https://doi.org/10.5281/zenodo.9999999",
        },
        # Unrelated crosslink elsewhere in ledger must NOT falsely satisfy backward link
        {
            "id": "999",
            "reply_to": "888",
            "type": "own_thread_crosslink",
            "text": "https://x.com/rpinho_sci/status/777",
        },
    ]
    ledger.write_text(json.dumps({"tweets": base_tweets}))
    ok, failures = check_launch(ledger, "200", prior_same_topic_id="100")
    assert not ok
    codes = {f.split()[0] for f in failures}
    assert "MISSING_FORWARD_CROSSLINK" in codes
    assert "MISSING_BACKWARD_CROSSLINK" in codes

    # Add only backward link -> still fails on forward
    base_tweets.append(
        {"id": "202", "reply_to": "201", "type": "own_thread_crosslink", "text": "https://x.com/rpinho_sci/status/100"}
    )
    ledger.write_text(json.dumps({"tweets": base_tweets}))
    ok, failures = check_launch(ledger, "200", prior_same_topic_id="100")
    assert not ok
    assert {f.split()[0] for f in failures} == {"MISSING_FORWARD_CROSSLINK"}

    # Add forward link from prior thread 100 -> 200 -> PASS
    base_tweets.append(
        {"id": "203", "reply_to": "100", "type": "own_thread_crosslink", "text": "https://x.com/rpinho_sci/status/200"}
    )
    ledger.write_text(json.dumps({"tweets": base_tweets}))
    ok, failures = check_launch(ledger, "200", prior_same_topic_id="100")
    assert ok, failures
    assert failures == []


def test_crosslink_subtopic_mismatch_fails_and_match_passes(tmp_path):
    ledger = tmp_path / "ledger.json"
    # Mismatch: Aliens/Dyson spheres (200) linked to Black-Hole TDE flare (100)
    mismatched_tweets = [
        {"id": "100", "text": "We audited 14 black hole tidal disruption flare candidates in NEOWISE."},
        {"id": "101", "reply_to": "100", "text": "https://x.com/rpinho_sci/status/200"},
        {"id": "200", "text": "Are we alone? We checked 500,000 stars for Dyson spheres and SETI technosignatures."},
        {
            "id": "201",
            "reply_to": "200",
            "text": "https://github.com/rpinho/space https://doi.org/10.5281/zenodo.9999999",
        },
        {"id": "202", "reply_to": "201", "text": "https://x.com/rpinho_sci/status/100"},
    ]
    ledger.write_text(json.dumps({"tweets": mismatched_tweets}))
    ok, failures = check_launch(ledger, "200", prior_same_topic_id="100")
    assert not ok
    assert any(f.startswith("CROSSLINK_SUBTOPIC_MISMATCH") for f in failures), failures

    # Same subtopic: Aliens/SETI (200) linked to Aliens/K2-18b biosignatures (300) -> PASS
    matched_tweets = [
        {"id": "300", "text": "We re-checked K2-18b biosignature spectra and alien technosignatures."},
        {"id": "301", "reply_to": "300", "text": "https://x.com/rpinho_sci/status/200"},
        {"id": "200", "text": "Are we alone? We checked 500,000 stars for Dyson spheres and SETI technosignatures."},
        {
            "id": "201",
            "reply_to": "200",
            "text": "https://github.com/rpinho/space https://doi.org/10.5281/zenodo.9999999",
        },
        {"id": "202", "reply_to": "201", "text": "https://x.com/rpinho_sci/status/300"},
    ]
    ledger.write_text(json.dumps({"tweets": matched_tweets}))
    ok, failures = check_launch(ledger, "200", prior_same_topic_id="300")
    assert ok, failures
    assert failures == []
