"""Regression tests for tools/email-voice-gate.py (PhD signature, zero em dashes, and lede-first cold outreach)."""
import importlib.util
from pathlib import Path

GATE_PATH = Path(__file__).resolve().parents[1] / "tools" / "email-voice-gate.py"
spec = importlib.util.spec_from_file_location("email_voice_gate", GATE_PATH)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def test_buried_lede_fanelli_style_fails():
    buried = (
        "Dear Professor Fanelli,\n\n"
        "I put together an open-science meta-audit that triangulates 18 published meta-science sources "
        "and 52 automated audit projects to model sensitivity-adjusted ranges for deliberate fraud, "
        "serious honest errors, and non-reproducibility in published science:\n\n"
        "- Site: https://rpinho.github.io/science/\n\n"
        "Best regards,\nRicardo Pinho, PhD\n"
    )
    err = gate.check_opening_lede(buried, require_lede=True)
    assert err is not None and "BURIED_LEDE" in err


def test_lede_first_outreach_passes():
    lede_first = (
        "Dear Professor Fanelli,\n\n"
        "Our open-science meta-audit estimates ~3 in 100 published papers involve deliberate fraud "
        "and ~4 in 100 have serious honest bugs (~7% serious total, vs 0.25 per 100 annual retraction flow). "
        "Before sharing publicly, I would love a quick gut check on how we scaled Fanelli (2009).\n\n"
        "Best regards,\nRicardo Pinho, PhD\n"
    )
    assert gate.check_opening_lede(lede_first, require_lede=True) is None
    assert gate.check_zero_em_dash(lede_first) is None
    assert gate.check_phd_signature(lede_first, academic=True) is None


def test_bug_report_email_passes_without_false_positive():
    bug_report = (
        "Dear Dr. Smith,\n\n"
        "In Table 2 of your Nature Communications paper, we found that 99/99 rows in the source Excel "
        "sheet are shifted by +1.000 compared with the reported values.\n\n"
        "Best regards,\nRicardo Pinho, PhD\n"
    )
    assert gate.check_opening_lede(bug_report, require_lede=True) is None


def test_em_dash_blocked():
    draft = "Dear Dr. Smith,\n\nQuick note — we found a bug.\n\nBest regards,\nRicardo Pinho, PhD\n"
    err = gate.check_zero_em_dash(draft)
    assert err is not None and "EM_DASH_FORBIDDEN" in err


def test_reply_casual_bypasses_cold_lede_and_phd():
    casual = "Hey Dan,\n\nI just wrapped up the update on our side, thanks for the quick note!\n\nRicardo\n"
    assert gate.check_opening_lede(casual, require_lede=True, reply_casual=True) is None
    assert gate.check_phd_signature(casual, academic=True, reply_casual=True) is None


def test_cli_catches_buried_lede_and_passes_lede_first(tmp_path):
    bad = tmp_path / "bad.txt"
    bad.write_text(
        "Dear Dr. Bik,\n\nI compiled an open-science meta-audit to bound deliberate misconduct.\n\n"
        "Best regards,\nRicardo Pinho, PhD\n",
        encoding="utf-8",
    )
    assert gate.run_cli(["--academic", str(bad)]) == 1

    good = tmp_path / "good.txt"
    good.write_text(
        "Dear Dr. Bik,\n\nOur meta-audit estimates ~3 in 100 papers involve deliberate fraud and ~4 in 100 "
        "serious honest bugs (vs 0.25 per 100 annual retraction flow). Quick check on Bik (2016)?\n\n"
        "Best regards,\nRicardo Pinho, PhD\n",
        encoding="utf-8",
    )
    assert gate.run_cli(["--academic", str(good)]) == 0
