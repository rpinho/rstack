"""Compatibility of the draft gate with existing research link requirements."""

from tools.launch_postflight_gate import check_draft_text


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
