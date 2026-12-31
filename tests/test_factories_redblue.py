#!/usr/bin/env python3
"""Permanent Red/Blue adversarial regression test suite for all 7 factory skills + chassis.

Every test case below corresponds to a real P0 or P1 exploit discovered during
the independent cross-lab blind review (Claude Opus 5.6 + GPT-6.3 Astra).
"""

from __future__ import annotations

import importlib.util
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import backlog_ranker as br  # noqa: E402
import benchmark_sanity_gate as bsg  # noqa: E402
import editorial_review_gate as erg  # noqa: E402
import factory_core as fc  # noqa: E402
import gtm_launch_packet as gtm  # noqa: E402


def _load_mod(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


scaffold = _load_mod("scaffold_factory", "skills/create-factory/scripts/scaffold_factory.py")
ideas_eval = _load_mod("ideas_eval", "skills/ideas-factory/scripts/eval_factory.py")
astro_eval = _load_mod("astro_eval", "skills/astronomy-earth-factory/scripts/eval_factory.py")
bench_eval = _load_mod("bench_eval", "skills/benchmark-factory/scripts/eval_factory.py")
math_eval = _load_mod("math_eval", "skills/math-proof-factory/scripts/eval_factory.py")
outreach_eval = _load_mod("outreach_eval", "skills/outreach-factory/scripts/eval_factory.py")
screen_paper = _load_mod("screen_paper", "skills/literature-audit-factory/scripts/screen_paper.py")
lit_eval = _load_mod("lit_eval", "skills/literature-audit-factory/scripts/eval_recall_precision.py")
prng_fp = _load_mod("prng_fingerprint", "skills/literature-audit-factory/scripts/prng_fingerprint.py")
ooxml_for = _load_mod("ooxml_forensics", "skills/literature-audit-factory/scripts/ooxml_forensics.py")


class TestFactoryCoreRedBlue(unittest.TestCase):
    def test_qa_gate_fails_closed_on_empty_or_missing_inputs(self):
        self.assertFalse(fc.qa_gate()["overall_pass"])
        self.assertFalse(fc.qa_gate(run_editorial=True, run_register=True)["overall_pass"])

    def test_qa_gate_rejects_same_lab_aliases(self):
        for bad in ({"claude": "ACCEPT", "claude-2": "ACCEPT"}, {"lab": "ACCEPT", " LAB ": "ACCEPT"}, {"": "ACCEPT", " ": "ACCEPT"}):
            ok, _, _ = fc.check_referee_consensus(bad)
            self.assertFalse(ok, f"Should reject same-lab/blank dict: {bad}")

    def test_qa_gate_never_registers_after_prior_failure(self):
        with mock.patch.object(fc, "_run_cmd") as m_cmd:
            res = fc.qa_gate(
                referee_verdicts={"claude": "REVISE", "codex": "ACCEPT"},
                run_egress=False,
                run_register=True,
                study_json_path="fake.json",
            )
            self.assertFalse(res["overall_pass"])
            m_cmd.assert_not_called()

    def test_eval_precision_recall_rejects_bad_thresholds_and_dupes(self):
        with self.assertRaises(ValueError):
            fc.eval_precision_recall(["p"], ["n"], [], target_precision=False, target_recall=False)
        with self.assertRaises(ValueError):
            fc.eval_precision_recall(["x", "x"], ["n"], ["x"])
        with self.assertRaises(ValueError):
            fc.eval_precision_recall(["p"], [], ["p"])
        with self.assertRaises(ValueError):
            fc.eval_precision_recall(["p"], ["n"], ["p", "unknown"])

    def test_stderr_warning_does_not_corrupt_json_eval(self):
        with mock.patch.object(fc, "discover_factories", return_value=[{"factory_id": "x-factory", "path": "/tmp/x", "has_eval_script": True}]):
            valid_json = json.dumps({
                "factory_id": "x-factory",
                "status": "PASS",
                "calibration": {"tp": 2, "fp": 0, "fn": 0, "tn": 2, "precision": 1.0, "recall": 1.0, "f1": 1.0, "meets_targets": True},
            })
            with mock.patch.object(fc, "_run_cmd", return_value=(0, valid_json, "SyntaxWarning: invalid escape")):
                rows = fc.run_all_factory_evals()
                self.assertEqual(rows[0]["status"], "PASS")
                self.assertTrue(fc._row_passed(rows[0]))


class TestScaffoldRedBlue(unittest.TestCase):
    def test_reserved_and_invalid_slugs_rejected(self):
        for bad in ("create", "research", "", "!!!", "é"):
            with self.assertRaises(ValueError):
                scaffold._slugify(bad)

    def test_yaml_description_handles_colons_and_rejects_newlines(self):
        md = scaffold.build_skill_md("demo-factory", "Space: Lenses")
        self.assertIn('description: "Modular Space: Lenses factory', md)
        with self.assertRaises(ValueError):
            scaffold.build_skill_md("demo-factory", "Bad\nallowed-tools: Bash")

    def test_fresh_scaffold_fails_closed(self):
        code = scaffold.build_eval_py("demo-factory")
        ns = {"__file__": str(REPO_ROOT / "skills/demo-factory/scripts/eval_factory.py")}
        exec(compile(code, "demo_eval.py", "exec"), ns)
        with self.assertRaises(NotImplementedError):
            ns["predict_positive"]({"id": "x"})


class TestIdeasRedBlue(unittest.TestCase):
    def setUp(self):
        self.base = json.loads((REPO_ROOT / "skills/ideas-factory/gold_set.json").read_text())["positives"][0]

    def test_adversarial_bypasses_rejected(self):
        for mut in (
            {"primary_archive_url": "https://"},
            {"primary_archive_url": "http://127.0.0.1/data.csv"},
            {"archive_format": "not CSV"},
            {"method_1_sentence": "x x x x x x x x x x"},
            {"kpi": None},
            {"has_negative_control": "false"},
            {"slug": None},
        ):
            cand = {**self.base, **mut}
            ok, _ = ideas_eval.score_idea(cand, published_slugs=["gaia-dr4-5star-system-2026"])
            self.assertFalse(ok, f"Should reject mutation: {mut}")

    def test_legitimate_urls_and_words_not_falsely_rejected(self):
        cand = {
            **self.base,
            "primary_archive_url": "https://data.example.org/x.com.csv",
            "title": "Seasonal variation in Gaia stellar motion",
        }
        ok, reasons = ideas_eval.score_idea(cand)
        self.assertTrue(ok, f"Should accept legitimate research: {reasons}")

    def test_backlog_ranker_word_boundaries_and_opaque_id(self):
        s1 = br.auto_score_item({"id": "q", "title": "Cloud layers", "category": "Weather"})
        s2 = br.auto_score_item({"id": "ai", "title": "Cloud layers", "category": "Weather"})
        self.assertEqual(s1["tam"], s2["tam"])
        s_cat = br.auto_score_item({"title": "Why my cat naps again on the chair", "category": "Pets"})
        self.assertLess(s_cat["tam"], 74)


class TestAstroRedBlue(unittest.TestCase):
    def setUp(self):
        self.base = json.loads((REPO_ROOT / "skills/astronomy-earth-factory/gold_set.json").read_text())["positives"][0]

    def test_adversarial_mutations_rejected_without_crash(self):
        for mut in (
            {"independent_sensors": "Gaia"},
            {"independent_sensors": ["Gaia DR4", "ESA Gaia DR4"]},
            {"independent_sensors": [None, False]},
            {"mc_exceedances": -5},
            {"neg_control_false_alarms": -1},
            {"injection_recovered": 101, "injection_total": 100},
            {"surviving_candidates": True},
            {"mc_trials": None},
            {"raw_sha256_entries": ["0" * 64, "bad"]},
            {"pixel_or_waveform_summary": "No pixels were ever inspected"},
            {"referee_verdicts": {"claude": "ACCEPT", "claude-2": "ACCEPT"}},
        ):
            ok, _ = astro_eval.verify_discovery_candidate({**self.base, **mut})
            self.assertFalse(ok, f"Should reject: {mut}")


class TestBenchmarkRedBlue(unittest.TestCase):
    def setUp(self):
        self.clean = json.loads((REPO_ROOT / "skills/benchmark-factory/gold_set.json").read_text())["negatives"][0]

    def test_adversarial_defects_caught(self):
        for mut in (
            {"probe_response_json": {}},
            {"probe_requested": "claude-opus-5-6", "probe_response_json": {"model": "claude-haiku-4-5", "modelUsage": {"claude-opus-5-6": {}}}},
            {"leaderboard_rows": [["A", 90 - j] for j in range(10)]},
            {"leaderboard_rows": [["x", float("nan")]] + [[f"m{j}", 100 - j] for j in range(9)]},
            {"judge_source": "def ("},
            {"judge_source": "def pairwise(resp_a, resp_b):\n    n = 1500\n    return resp_a[:n]\n"},
            {"ssot_values": {"json_top1": 1.0, "html_top1": 1.0, "card_top1": 1.0}},
            {"false_refusals": 30, "false_refusal_tracked_separately": "false"},
        ):
            has_defect, _ = bench_eval.detect_benchmark_defect({**self.clean, **mut})
            self.assertTrue(has_defect, f"Should flag defect: {mut}")

    def test_null_not_tested_row_clean(self):
        item = {**self.clean, "leaderboard_rows": self.clean["leaderboard_rows"] + [["Qwen Incomplete", None]]}
        has_defect, reasons = bench_eval.detect_benchmark_defect(item)
        self.assertFalse(has_defect, f"Null row should be clean, got: {reasons}")


class TestMathRedBlue(unittest.TestCase):
    def setUp(self):
        gold = json.loads((REPO_ROOT / "skills/math-proof-factory/gold_set.json").read_text())
        self.tao = gold["positives"][0]
        self.lean = gold["positives"][2]

    def test_math_bypasses_rejected(self):
        for mut in (
            {"verifier_a_source": "pass", "verifier_b_source": "pass"},
            {"verifier_a_source": None, "verifier_b_source": None},
            {"verifier_a_source": "from . import shared\ndef f(x):\n    if x > 0: return True\n    return False", "verifier_b_source": "from . import shared\ndef g(x):\n    if x > 1: return True\n    return False"},
            {"new_bound": None},
            {"new_bound": float("-inf")},
            {"check_pages_output": "142 pages. 0 warnings, 2 errors. FAILED."},
            {"kind": "TAO_CONSTANT"},
        ):
            ok, _ = math_eval.certify_math_submission({**self.tao, **mut})
            self.assertFalse(ok, f"Should reject Tao mutation: {mut}")

    def test_exact_integer_bound_precision(self):
        ok, reasons = math_eval.certify_math_submission({
            **self.tao,
            "old_bound": 9007199254740993,
            "new_bound": 9007199254740992,
        })
        self.assertTrue(ok, f"Exact integer improvement should certify: {reasons}")

    def test_lean_bypasses_rejected(self):
        for mut in (
            {"lean_source": "theorem t : 1 = 2 := sorryAx _ false", "print_axioms_output": ""},
            {"lean_source": "private axiom bad : False\ntheorem fake : False := bad", "print_axioms_output": "'good' depends on axioms: [propext]\n'fake' depends on axioms: [bad]"},
            {"lean_source": "theorem t : True := by decide +native", "print_axioms_output": "'t' does not depend on any axioms"},
            {"lean_source": 'def a := "/-"\ntheorem bad : False := by sorry\ndef b := "-/"', "print_axioms_output": "'bad' does not depend on any axioms"},
            {"lake_build_exit_code": False},
        ):
            ok, _ = math_eval.certify_math_submission({**self.lean, **mut})
            self.assertFalse(ok, f"Should reject Lean mutation: {mut}")


class TestOutreachRedBlue(unittest.TestCase):
    def setUp(self):
        gold = json.loads((REPO_ROOT / "skills/outreach-factory/gold_set.json").read_text())
        self.clean = gold["negatives"][0]
        self.reply = gold["negatives"][5]

    def test_outreach_bypasses_caught(self):
        for item in (
            {"is_reply_only": "false"},
            {**self.clean, "editorial_review": None},
            {**self.clean, "editorial_review": {**self.clean["editorial_review"], "lede_score": float("nan")}},
            {**self.clean, "tiktok_is_aigc": "false"},
            {**self.clean, "vo_script_text": "... " * 25},
            {**self.clean, "png_bytes": 999999, "jpg_q85_bytes": 0},
            {**self.clean, "post1_text": "We checked trials &mdash; wild results."},
            {**self.clean, "post1_text": "We found an RS\u200bAM spike in the volcano."},
            {**self.reply, "reply_target_age_hours": None, "reply_parent_depth": 2},
            {**self.reply, "reply_gap_minutes": 2, "cold_replies_24h": 30},
        ):
            has_defect, _ = outreach_eval.detect_outreach_defect(item)
            self.assertTrue(has_defect, f"Should catch outreach defect: {item.get('post1_text', item)}")

    def test_gtm_launch_packet_defines_backlog_path_and_dt(self):
        self.assertTrue(hasattr(gtm, "BACKLOG_PATH"))
        self.assertTrue(hasattr(gtm, "dt"))


class TestLiteratureRedBlue(unittest.TestCase):
    def test_invalid_xml_not_counted_as_tn(self):
        with tempfile.TemporaryDirectory() as td:
            bad_xml = Path(td) / "bad.xml"
            bad_xml.write_text("<", encoding="utf-8")
            manifest = Path(td) / "m.json"
            manifest.write_text(json.dumps([{"pmcid": "A", "label": "negative", "xml_path": str(bad_xml)}]))
            out = lit_eval.run_manifest(manifest)
            self.assertEqual(out["tn"], 0)
            self.assertEqual(out["n_scan_errors"], 1)

    def test_overflow_p_value_preserves_earlier_ci_finding(self):
        with tempfile.TemporaryDirectory() as td:
            xml = Path(td) / "p.xml"
            xml.write_text("<article><body><p>HR 9.0, 95% CI 1.0 to 2.0. t(20) = 0.20, p = 10^309</p></body></article>")
            res = screen_paper.scan_file(xml)
            self.assertIn("CI_OUTSIDE", res["detectors"])

    def test_english_word_or_does_not_false_trigger_ratio_ci(self):
        with tempfile.TemporaryDirectory() as td:
            xml = Path(td) / "p.xml"
            xml.write_text("<article><body><p>Change was 0.2 or -0.5 (95% CI -1.2 to 0.3).</p></body></article>")
            res = screen_paper.scan_file(xml)
            self.assertEqual(res["n_flags"], 0)

    def test_carlisle_invariant_to_filename(self):
        xml_body = (
            "<article><body><table-wrap><label>Table 1</label><caption><p>Baseline (mean ± SD)</p></caption>"
            "<table><thead><tr><th>Var</th><th>A (n=50)</th><th>B (n=50)</th></tr></thead><tbody>"
            "<tr><td>X1</td><td>1.00 ± 1.00</td><td>1.43 ± 1.00</td></tr>"
            "<tr><td>X2</td><td>2.00 ± 1.00</td><td>2.43 ± 1.00</td></tr>"
            "<tr><td>X3</td><td>3.00 ± 1.00</td><td>3.43 ± 1.00</td></tr>"
            "<tr><td>X4</td><td>4.00 ± 1.00</td><td>4.43 ± 1.00</td></tr>"
            "</tbody></table></table-wrap></body></article>"
        )
        with tempfile.TemporaryDirectory() as td:
            p0 = Path(td) / "0.xml"
            p1 = Path(td) / "1.xml"
            p0.write_text(xml_body)
            p1.write_text(xml_body)
            r0 = screen_paper.scan_file(p0, enable_carlisle=True)
            r1 = screen_paper.scan_file(p1, enable_carlisle=True)
            self.assertEqual(r0["detectors"], r1["detectors"])

    def test_prng_fingerprint_affine_invariance_and_zero_fp(self):
        import random
        import numpy as np

        idx = prng_fp.get_default_index()
        # Positive: Python random.Random(12345).random() under y = 4.2*x - 11.5
        rng = random.Random(12345)
        py_vals = [4.2 * rng.random() - 11.5 for _ in range(14)]
        hit = idx.match_series(py_vals)
        self.assertIsNotNone(hit)
        self.assertEqual(hit["generator"], "py_random_uniform")
        self.assertEqual(hit["seed"], 12345)
        self.assertGreater(hit["r_squared"], 0.999999)

        # Positive: NumPy MT19937 RandomState(42).randn() under y = 2.5*x + 100.0
        mt_vals = (2.5 * np.random.RandomState(42).randn(16) + 100.0).tolist()
        hit_mt = idx.match_series(mt_vals)
        self.assertIsNotNone(hit_mt)
        self.assertEqual(hit_mt["generator"], "np_mt19937_normal")
        self.assertEqual(hit_mt["seed"], 42)
        self.assertGreater(hit_mt["r_squared"], 0.999999)

        # Positive: NumPy PCG64 default_rng(9999).random() under y = 10.0*x + 5.0
        pcg_vals = (10.0 * np.random.default_rng(9999).random(12) + 5.0).tolist()
        hit_pcg = idx.match_series(pcg_vals)
        self.assertIsNotNone(hit_pcg)
        self.assertEqual(hit_pcg["generator"], "np_pcg64_uniform")
        self.assertEqual(hit_pcg["seed"], 9999)
        self.assertGreater(hit_pcg["r_squared"], 0.999999)

        # Positive with exact tie handling (rounded to 3 decimals causing a tie)
        pcg_tied = [round(v, 4) for v in pcg_vals]
        self.assertIsNotNone(idx.match_series(pcg_tied))

        # Negative: short series (< 10), constant series, and non-indexed unseeded series
        self.assertIsNone(idx.match_series(py_vals[:9]))
        self.assertIsNone(idx.match_series([1.0] * 15))
        rng_clean = random.Random(77777777)
        self.assertIsNone(idx.match_series([rng_clean.gauss(50.0, 10.0) for _ in range(20)]))

    def test_ooxml_forensics_negative_and_positive_edge_cases(self):
        import zipfile

        ns_m = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        ns_r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        ns_p = "http://schemas.openxmlformats.org/package/2006/relationships"

        with tempfile.TemporaryDirectory() as td:
            # 1. Hidden sheet with numeric table (>= 6 numeric cells) MUST flag
            p_hid = Path(td) / "hidden_table.xlsx"
            rows = "".join(f'<row r="{i}"><c r="A{i}"><v>{i * 1.37}</v></c></row>' for i in range(1, 9))
            with zipfile.ZipFile(p_hid, "w") as zf:
                zf.writestr(
                    "xl/workbook.xml",
                    f'<workbook xmlns="{ns_m}" xmlns:r="{ns_r}"><sheets>'
                    f'<sheet name="Main" sheetId="1" r:id="rId1"/>'
                    f'<sheet name="HiddenData" sheetId="2" state="hidden" r:id="rId2"/>'
                    f'</sheets></workbook>',
                )
                zf.writestr(
                    "xl/_rels/workbook.xml.rels",
                    f'<Relationships xmlns="{ns_p}">'
                    f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
                    f'<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
                    f'</Relationships>',
                )
                zf.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{ns_m}"><sheetData/></worksheet>')
                zf.writestr("xl/worksheets/sheet2.xml", f'<worksheet xmlns="{ns_m}"><sheetData>{rows}</sheetData></worksheet>')
            flags = ooxml_for.scan_xlsx_forensics(p_hid)
            self.assertEqual([f["detector"] for f in flags], ["OOXML_HIDDEN_SHEET"])

            # 2. Non-volatile formula like GRAND(A1) or SUM(A1:A10) must NOT trigger OOXML_VOLATILE_FORMULA
            p_clean_f = Path(td) / "clean_formula.xlsx"
            with zipfile.ZipFile(p_clean_f, "w") as zf:
                zf.writestr(
                    "xl/workbook.xml",
                    f'<workbook xmlns="{ns_m}" xmlns:r="{ns_r}"><sheets><sheet name="S1" sheetId="1" r:id="rId1"/></sheets></workbook>',
                )
                zf.writestr(
                    "xl/_rels/workbook.xml.rels",
                    f'<Relationships xmlns="{ns_p}"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
                )
                zf.writestr(
                    "xl/worksheets/sheet1.xml",
                    f'<worksheet xmlns="{ns_m}"><sheetData>'
                    f'<row r="1"><c r="A1"><f>SUM(B1:B10)</f><v>10</v></c></row>'
                    f'<row r="2"><c r="A2"><f>GRAND(B1)</f><v>5</v></c></row>'
                    f'</sheetData></worksheet>',
                )
            self.assertEqual(ooxml_for.scan_xlsx_forensics(p_clean_f), [])

            # 3. Reverse-order (descending) clean calcChain must NOT false-trigger
            p_desc_cc = Path(td) / "desc_calcchain.xlsx"
            desc_cc = "".join(f'<c r="B{r}"' + (' i="1"' if r == 15 else "") + "/>" for r in range(15, 1, -1))
            with zipfile.ZipFile(p_desc_cc, "w") as zf:
                zf.writestr(
                    "xl/workbook.xml",
                    f'<workbook xmlns="{ns_m}" xmlns:r="{ns_r}"><sheets><sheet name="S1" sheetId="1" r:id="rId1"/></sheets></workbook>',
                )
                zf.writestr(
                    "xl/_rels/workbook.xml.rels",
                    f'<Relationships xmlns="{ns_p}"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
                )
                zf.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{ns_m}"><sheetData/></worksheet>')
                zf.writestr("xl/calcChain.xml", f'<calcChain xmlns="{ns_m}">{desc_cc}</calcChain>')
            self.assertEqual(ooxml_for.scan_xlsx_forensics(p_desc_cc), [])


class TestAllSkillFrontmattersAndCLI(unittest.TestCase):
    def test_all_7_skill_frontmatters_have_valid_yaml(self):
        skills = [
            "create-factory",
            "literature-audit-factory",
            "ideas-factory",
            "astronomy-earth-factory",
            "benchmark-factory",
            "math-proof-factory",
            "outreach-factory",
        ]
        for s in skills:
            text = (REPO_ROOT / "skills" / s / "SKILL.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\n"), f"{s}/SKILL.md missing frontmatter")
            fm = text.split("---\n", 2)[1]
            # Validate with ruby's stdlib YAML parser if available, else check no unquoted `: ` inside description
            proc = subprocess.run(
                ["ruby", "-ryaml", "-e", "d = YAML.safe_load(STDIN.read); raise 'bad' unless d['name'] && d['description']"],
                input=fm,
                text=True,
                capture_output=True,
            )
            self.assertEqual(proc.returncode, 0, f"{s}/SKILL.md invalid YAML: {proc.stderr}")


if __name__ == "__main__":
    unittest.main()
