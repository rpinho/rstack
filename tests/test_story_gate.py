"""Unit tests for tools/story_gate.py and its integration in tools/lede_audit.py."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORY_GATE = ROOT / "tools" / "story_gate.py"
LEDE_AUDIT = ROOT / "tools" / "lede_audit.py"

sys.path.insert(0, str(ROOT / "tools"))
import story_gate  # noqa: E402


# --- Real past FAIL examples ---
OLD_VORTICES_FAIL = (
    "Vortices span 31 orders of magnitude, from helium atoms to galaxies, "
    "tracking Gamma ~ R^1.18 across 31 orders with Rossby transition Ro = 1. "
    "At one angstrom, quantum helium hits 277 miles per hour. "
    "Past bacteria swarms and bathtub drains, Jupiter's Red Spot and spiral galaxies turn."
)

OLD_LAQUILA_COLD_OPEN_FAIL = (
    "After 21 years of Italian earthquake data, 0/7 radon stations beat weather or chance, "
    "and L'Aquila's foreshock pattern fired 4 false alarms for every 1 hit. "
    "Across 15,561 radon station-days and 257,387 INGV quakes, the same swarm rule also missed Amatrice 2016."
)

OLD_HOMELESSNESS_JARGON_FAIL = (
    "Across 408 US regions (2007-2025), city+year fixed effects turn the naive permanent-bed "
    "link (+0.12) to null (+0.02, p=0.26). Regression R^2 = 0.41 and log1p(spending) shows no effect."
)

# --- Real past PASS examples ---
HOMELESSNESS_SCORECARD_PASS = (
    "Does homelessness spending actually work? I audited 18 years of US data, 5 randomized trials "
    "(6,037 people), and California's $24B audit. Here is the scorecard of what works and what doesn't:\n\n"
    "WORKS:\n"
    "- Permanent housing + vouchers: 71%-86% housed; 46%-69% of costs offset in ER, shelter & jail bills.\n"
    "- Veteran vouchers: veteran homelessness fell 55.7% since 2009.\n\n"
    "FAILS:\n"
    "- Temporary shelters: 86% of CA placements, only 13% reached permanent homes.\n"
    "- Social workers without housing: zero lasting effect in the VA trial.\n"
    "- Untracked budgets: $24B spent, 2 of 5 audited programs cost-effective.\n\n"
    "US homelessness still hit 745,652 despite doubling beds."
)

LAQUILA_UNIFIED_PASS = (
    "After the 2009 L'Aquila quake, Italy convicted 6 scientists of manslaughter (later acquitted) "
    "while an amateur claimed radon gas predicted it.\n\n"
    "Can anyone actually predict big earthquakes? I checked 575,000+ real quakes across Italy and "
    "7 global regions. The answer is still no.\n\n"
    "Radon is a radioactive gas seeping from rock (tested in basements). Across 15,561 Italian "
    "sensor-days, weather explained 60% of the spikes and radon failed at all 7 stations.\n\n"
    "Globally (317,648 USGS quakes), b-value drops failed 0/200 tests, migration failed, and "
    "foreshock spikes still gave 33-80% false alarms."
)

VORTICES_V3_BLOATED_FAIL = (
    "Do we live inside a spinning black hole? Viral headlines claim the universe spins one way inside a black hole, "
    "and people still argue if Earth's spin controls bathtubs and tornadoes. I checked 750,000 real vortices "
    "to test every one. Bathtub drains: myth, 10,000 times too weak. Seventy-one thousand tornadoes: myth, "
    "too fast. At 25 miles wide, hurricanes and ocean eddies split 634-fold, with 99 percent of ocean eddies "
    "locked to Earth's spin. And 667,944 galaxies spin 50-50: black hole universe, myth."
)

VORTICES_SINGLE_STORY_PASS = (
    "People still argue if Earth's spin controls bathtub drains and tornadoes. "
    "I checked 75,000 real Earth vortices to find where planetary spin actually kicks in. "
    "Bathtub drains: myth, 10,000 times too weak. Seventy-one thousand tornadoes: myth, too fast. "
    "But once a storm or giant ocean whirlpool (an ocean eddy) reaches 25 miles wide, Earth's spin wins: "
    "99 percent lock to their hemisphere."
)

SPECIALIST_NOUN_UNGLOSSED_FAIL = (
    "Can seafloor depth explain coastal quakes? I audited 12,000 real quakes across 4 ocean trenches. "
    "Most people blamed bathymetry and karst rock near the hypocenter, but real data shows the link fails."
)

SPECIALIST_NOUN_GLOSSED_PASS = (
    "Can ocean floor depth explain coastal quakes? I audited 12,000 real quakes across 4 ocean trenches. "
    "People blamed bathymetry (the seafloor map) and karst limestone caves near the hypocenter "
    "(the underground quake origin), but real data shows the claim fails."
)

BLOATED_NUT_GRAF_FAIL = (
    "After the 2009 L'Aquila quake, Italy convicted 6 scientists of manslaughter while an amateur claimed radon predicted it.\n\n"
    "Can anyone predict big earthquakes? I checked 575,000+ real quakes across Italy and 7 global regions. "
    "I also reviewed 14 historical fault catalogs from 1950 to 2025. "
    "Then I compared seasonal barometric pressure against groundwater temperatures in 9 valleys. "
    "The answer is still no."
)


def run_cli(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True)


def test_old_vortices_fails():
    res = story_gate.evaluate_story(OLD_VORTICES_FAIL)
    assert res["verdict"] == "STORY_FAIL"
    assert not res["checks"]["q1_single_takeaway"]["pass"]
    assert not res["checks"]["q3_what_did_i_do"]["pass"]
    assert not res["checks"]["q4_tension_abt"]["pass"]
    assert not res["checks"]["q5_plain_verdict_no_jargon"]["pass"]
    assert not res["checks"]["q6_context_before_jargon"]["pass"]


def test_old_laquila_cold_open_fails():
    res = story_gate.evaluate_story(OLD_LAQUILA_COLD_OPEN_FAIL)
    assert res["verdict"] == "STORY_FAIL"
    assert not res["checks"]["q3_what_did_i_do"]["pass"]
    assert not res["checks"]["q6_context_before_jargon"]["pass"]


def test_old_homelessness_jargon_fails():
    res = story_gate.evaluate_story(OLD_HOMELESSNESS_JARGON_FAIL)
    assert res["verdict"] == "STORY_FAIL"
    assert not res["checks"]["q3_what_did_i_do"]["pass"]
    assert not res["checks"]["q5_plain_verdict_no_jargon"]["pass"]
    jargon = res["checks"]["q5_plain_verdict_no_jargon"]["jargon_found"]
    assert "fixed effects" in jargon
    assert "p-value" in jargon
    assert "R^2" in jargon
    assert "log1p" in jargon


def test_homelessness_scorecard_passes():
    res = story_gate.evaluate_story(HOMELESSNESS_SCORECARD_PASS)
    assert res["verdict"] == "STORY_PASS", res
    assert res["passed_count"] == 7
    assert res["total_questions"] == 7
    assert res["hygiene_issues"] == []


def test_laquila_unified_post1_passes():
    res = story_gate.evaluate_story(LAQUILA_UNIFIED_PASS)
    assert res["verdict"] == "STORY_PASS", res
    assert res["passed_count"] == 7
    assert res["total_questions"] == 7
    assert res["hygiene_issues"] == []


def test_vortices_v3_bloated_and_unglossed_eddies_fails():
    res = story_gate.evaluate_story(VORTICES_V3_BLOATED_FAIL, mode="video")
    assert res["verdict"] == "STORY_FAIL"
    assert not res["checks"]["q6_context_before_jargon"]["pass"]
    assert any("eddy/eddies" in issue for issue in res["checks"]["q6_context_before_jargon"]["issues"])
    assert not res["checks"]["q7_single_story_anti_bloat"]["pass"]
    domains = res["checks"]["q7_single_story_anti_bloat"]["domains_detected"]
    assert "cosmology" in domains and "earth_coriolis_weather" in domains


def test_vortices_single_story_with_plain_gloss_passes():
    res = story_gate.evaluate_story(VORTICES_SINGLE_STORY_PASS, mode="video")
    assert res["verdict"] == "STORY_PASS", res
    assert res["passed_count"] == 7
    assert res["hygiene_issues"] == []


def test_specialist_nouns_require_plain_english_gloss():
    res_fail = story_gate.evaluate_story(SPECIALIST_NOUN_UNGLOSSED_FAIL)
    assert res_fail["verdict"] == "STORY_FAIL"
    assert not res_fail["checks"]["q6_context_before_jargon"]["pass"]
    issues = " ".join(res_fail["checks"]["q6_context_before_jargon"]["issues"])
    assert "bathymetry" in issues
    assert "karst" in issues
    assert "hypocenter" in issues

    res_pass = story_gate.evaluate_story(SPECIALIST_NOUN_GLOSSED_PASS)
    assert res_pass["verdict"] == "STORY_PASS", res_pass
    assert res_pass["passed_count"] == 7


def test_bloated_nut_graf_fails_q7():
    res = story_gate.evaluate_story(BLOATED_NUT_GRAF_FAIL)
    assert res["verdict"] == "STORY_FAIL"
    assert not res["checks"]["q7_single_story_anti_bloat"]["pass"]
    assert any("Nut Graf" in issue for issue in res["checks"]["q7_single_story_anti_bloat"]["issues"])


def test_hygiene_blocks_em_dash_and_hashtags():
    with_em_dash = VORTICES_SINGLE_STORY_PASS.replace(": myth,", " \u2014 myth,")
    res_em = story_gate.evaluate_story(with_em_dash)
    assert res_em["verdict"] == "STORY_FAIL"
    assert any("Em dash" in issue for issue in res_em["hygiene_issues"])

    with_hashtag = HOMELESSNESS_SCORECARD_PASS + " #science"
    res_ht = story_gate.evaluate_story(with_hashtag)
    assert res_ht["verdict"] == "STORY_FAIL"
    assert any("Hashtag" in issue for issue in res_ht["hygiene_issues"])


def test_cli_strict_exit_codes_and_json(tmp_path: Path):
    fail_proc = run_cli(STORY_GATE, "--draft-text", OLD_HOMELESSNESS_JARGON_FAIL, "--strict", "--json")
    assert fail_proc.returncode == 2
    fail_data = json.loads(fail_proc.stdout)
    assert fail_data["verdict"] == "STORY_FAIL"

    thread_json = tmp_path / "x_thread.json"
    thread_json.write_text(
        json.dumps({"post_1": {"text": HOMELESSNESS_SCORECARD_PASS}}),
        encoding="utf-8",
    )
    pass_proc = run_cli(STORY_GATE, "--draft-json", str(thread_json), "--strict", "--json")
    assert pass_proc.returncode == 0, pass_proc.stdout + pass_proc.stderr
    pass_data = json.loads(pass_proc.stdout)
    assert pass_data["verdict"] == "STORY_PASS"
    assert pass_data["passed_count"] == 7


def test_lede_audit_wires_story_gate(tmp_path: Path):
    fail_proc = run_cli(LEDE_AUDIT, "--draft-text", OLD_VORTICES_FAIL, "--strict", "--json")
    assert fail_proc.returncode == 2
    data = json.loads(fail_proc.stdout)
    assert data["draft_audit"]["verdict"] == "BURIED_LEDE"
    assert data["draft_audit"]["story_gate"]["verdict"] == "STORY_FAIL"

    pass_proc = run_cli(LEDE_AUDIT, "--draft-text", HOMELESSNESS_SCORECARD_PASS, "--strict", "--json")
    assert pass_proc.returncode == 0, pass_proc.stdout + pass_proc.stderr
    pdata = json.loads(pass_proc.stdout)
    assert pdata["draft_audit"]["verdict"] == "LEDE_PASS"
    assert pdata["draft_audit"]["story_gate"]["verdict"] == "STORY_PASS"


def test_unexplained_card_abbreviations_fail_q6():
    draft_with_abbrevs = (
        "Does homelessness spending actually work? I audited 5 randomized trials (6,037 people). "
        "Permanent housing beat usual care by +42 pp for mod. need adults, "
        "QoL was NS (not sig.), and shelter programs counted interim exits as success, but the claim fails."
    )
    res = story_gate.evaluate_story(draft_with_abbrevs)
    assert res["verdict"] == "STORY_FAIL"
    assert not res["checks"]["q6_context_before_jargon"]["pass"]
    issues = " ".join(res["checks"]["q6_context_before_jargon"]["issues"])
    for token in ("'pp'", "'NS'", "'QoL'", "'mod.'", "'not sig.'", "'interim exits'"):
        assert token in issues, f"Expected {token} in Q6 issues: {issues}"


def test_plain_english_card_replacements_pass_q6():
    draft_plain = (
        "Does homelessness spending actually work? I audited 5 randomized trials (6,037 people). "
        "Permanent housing housed 2.4x MORE moderate-need adults vs usual care, "
        "but quality of life was UNCLEAR (inconclusive) and temporary shelter programs still fail."
    )
    res = story_gate.evaluate_story(draft_plain)
    assert res["verdict"] == "STORY_PASS", res
    assert res["passed_count"] == 7
