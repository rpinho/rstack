"""Offline probes and an isolated end-to-end handoff to the real queue."""
import json
from pathlib import Path
import plistlib
import re
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import cosmic_wishlist_factory as factory
import decision_client


ORDER = ["mass-gap-bh", "d6-wd", "dippers", "exomoons", "etnos", "rogue-planets",
         "lisa-dwd", "little-red-dots", "interstellar", "fast-transients"]


def test_seed():
    catalog = factory.parse_seed()
    assert [catalog[k]["rank"] for k in ORDER] == [1, 3, 4, 2, 5, 6, 7, 8, 9, 10]
    assert len(catalog) == 10
    assert all(row["archives"] and row["question"] for row in catalog.values())
    assert factory.SEED.read_text().isascii()


def test_seed_missing_target(tmp_path):
    path = tmp_path / "broken.md"
    path.write_text(factory.SEED.read_text().replace("| 10 |", "| x |"))
    with pytest.raises(ValueError):
        factory.parse_seed(path)


def test_read_only_commands_and_launchd(tmp_path, capsys):
    for flag in ["--next-target", "--status", "--list-targets", "--launchd-plist"]:
        assert factory.main(["--state-dir", str(tmp_path), flag]) == 0
        text = capsys.readouterr().out
        if flag == "--next-target":
            assert text.strip() == ORDER[0]
        elif flag == "--status":
            assert json.loads(text)["sequence"] == 0
        elif flag == "--list-targets":
            assert len(json.loads(text)) == 10
        else:
            job = plistlib.loads(text.encode())
            assert job["RunAtLoad"] and job["StartInterval"] == 900
            assert "--tick" in job["ProgramArguments"]
    assert not list(tmp_path.iterdir())


@pytest.fixture
def reviewed_seed(tmp_path, monkeypatch):
    path = tmp_path / "TEST_SEED.md"
    path.write_text("**Refereed by:** Claude + Codex\n## Quality Gate\n## Cuts\n"
                    + factory.SEED.read_text())
    monkeypatch.setattr(factory, "SEED", path)


def test_rotation_and_archive_selection(tmp_path, monkeypatch, reviewed_seed):
    def empty(probe, query):
        return (probe.columns + "\n").encode()

    monkeypatch.setattr(factory, "fetch", empty)
    results = [factory.run_probe(tmp_path) for _ in range(11)]
    assert [r["target_id"] for r in results] == ORDER + ORDER[:1]
    assert results[-1]["archive"] == "Gaia DR3 NSS"
    assert results[-1]["next_target"] == ORDER[1]
    assert factory.load_state(tmp_path)["sequence"] == 11


def test_bounded_fetch_and_cursor(tmp_path, monkeypatch, reviewed_seed):
    calls = []

    def fake_run(cmd, **kwargs):
        assert cmd[:2] == ["curl", "-q"] and "--get" in cmd
        assert cmd[cmd.index("--max-time") + 1] == "30"
        assert kwargs["timeout"] == 30 and kwargs["check"]
        assert "MAXREC=50" in cmd and "SELECT TOP 50" in cmd[-1]
        calls.append(cmd[-1])
        page = "objid,obs_id,t_max,t_exptime\n"
        if len(calls) == 1:
            page += "".join(f"{i},test{i},60000,120\n" for i in range(50))
        return subprocess.CompletedProcess(cmd, 0, page.encode())

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert factory.main(["--state-dir", str(tmp_path), "--run-probe", "2"]) == 0
    first = factory.load_state(tmp_path)["targets"]["exomoons"]["archives"]["TESS"]
    assert first["last_success"]["last_archive_epoch"]["max_mjd"] == 60000
    assert first["cursor"] == "49"
    factory.run_probe(tmp_path, "exomoons")
    assert "objid > 49" in calls[1]
    assert factory.load_state(tmp_path)["targets"]["exomoons"]["archives"]["TESS"]["cursor"] is None


def test_live_error_keeps_previous_data(tmp_path, monkeypatch, reviewed_seed):
    def responses(probe, query):
        item = next(pages)
        if isinstance(item, Exception):
            raise item
        return item

    pages = iter([b"objid,obs_id,t_max,t_exptime\n1,s1,62000,20\n1,s1,62000,20\n2,s2,,20\n",
                  subprocess.TimeoutExpired("curl", 30), b"<VOTABLE>error</VOTABLE>"])
    monkeypatch.setattr(factory, "fetch", responses)
    args = ["--state-dir", str(tmp_path), "--run-probe", "lisa-dwd"]
    assert factory.main(args) == 0
    assert factory.main(args) == 1
    assert factory.main(args) == 1
    item = factory.load_state(tmp_path)["targets"]["lisa-dwd"]
    assert item["attempts"] == 3 and item["status"] == "error"
    page = item["archives"]["TESS"]["last_success"]
    assert page["survival_count"] == 1
    assert page["false_positive_vetoes"] == {"duplicate": 1, "missing_measurement": 1}
    assert page["last_archive_epoch"]["max_mjd"] == 62000


def test_failed_tick_rotates(tmp_path, monkeypatch, reviewed_seed):
    monkeypatch.setattr(factory, "fetch", lambda *args: b"")
    assert factory.run_probe(tmp_path)["status"] == "error"
    assert factory.next_target(factory.load_state(tmp_path)) == ORDER[1]


def test_d6_filters_and_zero_key_fallback(monkeypatch):
    probe = factory.PROBES["d6-wd"][0]
    rows = factory.parse_page(probe, (
        b"oid_catalog,pm,parallax,parallax_error,bp_rp\n"
        b"123,500,2,0.1,0.1\n124,101,2,0.2,0.3\n125,500,2,1,0.1\n"))
    page = factory.screen("d6-wd", probe, rows)
    assert page["survival_count"] == 1
    assert page["false_positive_vetoes"] == {"weak_parallax": 1, "low_tangential_speed": 1}
    calls = []
    monkeypatch.setattr(decision_client, "_key", lambda p: calls.append(p))
    monkeypatch.delenv("RSTACK_DECISION_PROVIDER", raising=False)
    monkeypatch.delenv("RSTACK_DECISION_API", raising=False)
    monkeypatch.setattr(decision_client, "_post", lambda *a: pytest.fail("API call"))
    expected = factory.prescreen("d6-wd", page)
    assert not calls and expected == {"tier": 0, "follow_up": True}
    assert factory.prescreen("d6-wd", page, True) == expected
    assert calls


def test_tier_one_advisory_only(monkeypatch):
    def advice(build_input, questions, **kwargs):
        assert "private" not in build_input("gemini")
        return {"available": True, "provider": "test",
                "answers": {q: {"noul": 0.1} for q in questions}}
    monkeypatch.setattr(decision_client, "try_decide", advice)
    page = dict(kind="source", rows=1, survival_count=1,
                false_positive_vetoes={}, survivors=["private"])
    result = factory.prescreen("d6-wd", page, True)
    assert result["tier"] == 1 and result["worth_frontier_audit"] is False
    assert page["survival_count"] == 1


@pytest.fixture
def packet():
    # Use the project's public repository link for the queue's host check.
    url = re.search(r"https://github\.com/[^/\s]+/rstack\b", (factory.ROOT / "README.md").read_text())[0]
    anchor = "Source 42, dip depth 8 percent"
    votes = [dict(lab=lab, blind=True, verdict="ACCEPT", doc_id="synthetic-42",
                  claim_id="dip-42", cell_anchor=anchor, verbatim_proof=anchor)
             for lab in ("North", "South")]
    return dict(id="synthetic-42", target_id="dippers", verified=True, claim_id="dip-42",
                cell_anchor=anchor, referees=votes, github_url=url, zenodo_doi="10.5281/zenodo.12345678",
                post1_text="I checked 120 simulated stars and found one that dimmed by 8 percent in a day.",
                verification=dict(novelty=True, pixel_vetting=True, independent_observations=True,
                                  injection_recovery=True, poisson_bounds=True, null_trials=100000))


@pytest.mark.parametrize("fault", ["unverified", "single", "dissent", "same_lab", "wrong_id",
                                   "wrong_cell", "no_proof", "low_trials", "override"])
def test_reject_before_queue(packet, fault, monkeypatch, tmp_path):
    vote = packet["referees"][1]
    if fault == "unverified":
        packet["verified"] = "true"
    elif fault == "single":
        packet["referees"].pop()
    elif fault == "dissent":
        vote["verdict"] = "REVISE"
    elif fault == "same_lab":
        vote["lab"] = " NORTH "
    elif fault == "wrong_id":
        vote["claim_id"] = "other"
    elif fault == "wrong_cell":
        vote["cell_anchor"] = "different source"
    elif fault == "no_proof":
        vote.pop("verbatim_proof")
    elif fault == "low_trials":
        packet["verification"]["null_trials"] = 99999
    else:
        packet["no_zenodo"] = True
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("unexpected handoff"))
    with pytest.raises(ValueError):
        factory.enqueue_verified(packet, tmp_path)
    assert not list(tmp_path.iterdir())


def test_real_queue_handoff_and_duplicate_rejection(tmp_path, packet, monkeypatch, capsys):
    monkeypatch.setenv("RSTACK_USE_DECISION_API", "1")
    path = tmp_path / "packet.json"
    path.write_text(json.dumps(packet))
    args = ["--state-dir", str(tmp_path), "--enqueue-verified", str(path)]
    assert factory.main(args) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "READY"
    queue = json.loads((tmp_path / "publish_queue.json").read_text())
    assert len(queue["packets"]) == 1
    saved = queue["packets"][0]
    assert saved["source_factory"] == "cosmic_wishlist" and saved["id"] == packet["id"]
    assert saved["gate_results"]["passed"] and "peer_outreach_advisory" not in saved
    assert factory.main(args) == 1
    assert "DUPLICATE_ID" in capsys.readouterr().err
    assert not (tmp_path / factory.STATE).exists()


def test_heasarc_text_and_truncated_rows():
    probe = factory.PROBES["fast-transients"][1]
    raw = (b"detuid  |end_time |source_extent\r\n"
           b"x_1     |59000.25 |  2.0\r\n\r\nNumber of rows: 1\r\nNumber of columns: 3\r\n")
    page = factory.screen("fast-transients", probe, factory.parse_page(probe, raw))
    assert page["false_positive_vetoes"] == {"extended_xray_source": 1}
    assert page["last_archive_epoch"]["max_mjd"] == 59000.25
    with pytest.raises(ValueError, match="Truncated"):
        factory.parse_page(probe, raw.replace(b"rows: 1", b"rows: 2"))


def test_mpc_control_epoch_and_cursor():
    probe = factory.PROBES["etnos"][0]
    rows = factory.parse_page(probe, (
        b"designation,semimaj_ax,eccentricity,orb_epoch,n_obs\n"
        b"0000001,300,0.6,2025.5,12\n"))
    page = factory.screen("etnos", probe, rows)
    assert page["kind"] == "known_orbit"
    assert page["last_archive_epoch"] == {"archive": "MPC", "max_julian_year": 2025.5}
    assert "designation > '0000001'" in probe.query("0000001")
    with pytest.raises(ValueError):
        probe.query("unsafe'cursor")


def test_consensus_cannot_pivot_to_another_cell(packet):
    for vote in packet["referees"]:
        vote["verbatim_proof"] = "Source 41, dip depth 9 percent"
    with pytest.raises(ValueError):
        factory.verify_packet(packet)
    for vote in packet["referees"]:
        vote["verbatim_proof"] = packet["cell_anchor"]
    packet["referees"][0]["rationale"] = "The original finding is benign."
    with pytest.raises(ValueError, match="consensus"):
        factory.verify_packet(packet)


def test_queue_missing_ack_is_an_error(monkeypatch, packet, tmp_path):
    def no_ack(cmd, **kwargs):
        if "enqueue" in cmd:
            assert cmd[-4:] == ["enqueue", "--packet", "-", "--json"]
            assert kwargs["env"]["RSTACK_USE_DECISION_API"] == "0"
        return subprocess.CompletedProcess(cmd, 0, '{"ok": true}')

    monkeypatch.setattr(subprocess, "run", no_ack)
    with pytest.raises(ValueError, match="acknowledgment"):
        factory.enqueue_verified(packet, tmp_path)
    assert not list(tmp_path.iterdir())
