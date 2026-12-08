#!/usr/bin/env python3
"""Unit tests for the deterministic skill evaluation harness."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

EVALS_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVALS_DIR.parent
if str(EVALS_DIR) not in sys.path:
    sys.path.insert(0, str(EVALS_DIR))

import run_eval  # noqa: E402


class TestDeterministicChecks(unittest.TestCase):
    def test_no_em_dash(self) -> None:
        self.assertTrue(run_eval.run_check({"type": "no_em_dash"}, "plain text - ok")["passed"])
        self.assertFalse(run_eval.run_check({"type": "no_em_dash"}, "bad \u2014 dash")["passed"])

    def test_max_chars_plain_and_tco(self) -> None:
        self.assertTrue(run_eval.run_check({"type": "max_chars", "value": 10}, "1234567890")["passed"])
        self.assertFalse(run_eval.run_check({"type": "max_chars", "value": 10}, "12345678901")["passed"])
        long_url = "Check https://example.com/very/long/path/that/exceeds/twenty/three/characters"
        # "Check " (6) + 23 = 29 chars under t.co
        self.assertTrue(run_eval.run_check({"type": "max_chars", "value": 30, "tco": True}, long_url)["passed"])
        self.assertFalse(run_eval.run_check({"type": "max_chars", "value": 30, "tco": False}, long_url)["passed"])

    def test_min_chars(self) -> None:
        self.assertTrue(run_eval.run_check({"type": "min_chars", "value": 5}, "hello")["passed"])
        self.assertFalse(run_eval.run_check({"type": "min_chars", "value": 5}, "  hi  ")["passed"])

    def test_regex_must_match_and_must_not_match(self) -> None:
        must = {"type": "regex_must_match", "pattern": r"^hello\s+world$", "flags": "im"}
        self.assertTrue(run_eval.run_check(must, "line1\nHello   World\nline3")["passed"])
        self.assertFalse(run_eval.run_check(must, "goodbye")["passed"])

        must_not = {"type": "regex_must_not_match", "pattern": r"\bdelve\b", "flags": "i"}
        self.assertTrue(run_eval.run_check(must_not, "plain prose")["passed"])
        self.assertFalse(run_eval.run_check(must_not, "Let us DELVE into it")["passed"])

    def test_cmd_stdin_and_placeholder(self) -> None:
        stdin_check = {
            "type": "cmd",
            "command": [sys.executable, ".claude/skills/x-publish/scripts/xlint.py", "--reply"],
        }
        self.assertTrue(run_eval.run_check(stdin_check, "Does this handle streaming inputs?")["passed"])
        self.assertFalse(run_eval.run_check(stdin_check, "Nice work! #AI")["passed"])

        arg_check = {
            "type": "cmd",
            "command": [sys.executable, "-c", "import sys; sys.exit(0 if 'OK' in sys.argv[1] else 1)", "{output}"],
        }
        self.assertTrue(run_eval.run_check(arg_check, "status OK")["passed"])
        self.assertFalse(run_eval.run_check(arg_check, "status BAD")["passed"])

    def test_unknown_check_raises(self) -> None:
        with self.assertRaises(ValueError):
            run_eval.run_check({"type": "not_a_real_check"}, "text")


class TestMutationSelfTest(unittest.TestCase):
    def _write_temp_suite(self, tmp: Path, suite_obj: dict) -> Path:
        p = tmp / "suite.json"
        p.write_text(json.dumps(suite_obj), encoding="utf-8")
        return p

    def test_self_test_passes_when_golden_passes_and_mutated_fails(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            skill = tmp / "SKILL.md"
            skill.write_text("no em dashes", encoding="utf-8")
            spath = self._write_temp_suite(
                tmp,
                {
                    "name": "demo",
                    "skill_path": "SKILL.md",
                    "tasks": [
                        {
                            "id": "t1",
                            "prompt": "write plain text",
                            "checks": [{"type": "no_em_dash"}],
                            "golden_pass": "plain text",
                            "mutated_fail": ["bad \u2014 text"],
                        }
                    ],
                },
            )
            res = run_eval.run_self_test([spath], repo_root=tmp)
            self.assertTrue(res["ok"])
            self.assertEqual(res["golden_passed"], 1)
            self.assertEqual(res["mutated_caught"], 1)

    def test_self_test_fails_when_mutated_escapes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "SKILL.md").write_text("skill", encoding="utf-8")
            spath = self._write_temp_suite(
                tmp,
                {
                    "name": "leaky",
                    "skill_path": "SKILL.md",
                    "tasks": [
                        {
                            "id": "t1",
                            "prompt": "p",
                            "checks": [{"type": "no_em_dash"}],
                            "golden_pass": "clean",
                            "mutated_fail": ["also clean, should escape"],
                        }
                    ],
                },
            )
            res = run_eval.run_self_test([spath], repo_root=tmp)
            self.assertFalse(res["ok"])
            self.assertEqual(res["mutated_caught"], 0)

    def test_self_test_fails_when_golden_fails(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "SKILL.md").write_text("skill", encoding="utf-8")
            spath = self._write_temp_suite(
                tmp,
                {
                    "name": "broken_golden",
                    "skill_path": "SKILL.md",
                    "tasks": [
                        {
                            "id": "t1",
                            "prompt": "p",
                            "checks": [{"type": "no_em_dash"}],
                            "golden_pass": "has \u2014 dash",
                            "mutated_fail": ["also \u2014 dash"],
                        }
                    ],
                },
            )
            res = run_eval.run_self_test([spath], repo_root=tmp)
            self.assertFalse(res["ok"])
            self.assertEqual(res["golden_passed"], 0)


class TestVerdictAndABRunner(unittest.TestCase):
    def test_verdict_logic(self) -> None:
        # Positive lift -> KEEP
        self.assertEqual(run_eval.compute_verdict(0.0, 0.5, 4000), "KEEP")
        self.assertEqual(run_eval.compute_verdict(0.33, 1.0, 500), "KEEP")
        # Tie with positive baseline and high overhead -> TRIM
        self.assertEqual(run_eval.compute_verdict(1.0, 1.0, 2000, trim_overhead_chars=1500), "TRIM")
        # Negative lift -> DELETE
        self.assertEqual(run_eval.compute_verdict(1.0, 0.5, 500), "DELETE")
        # Zero lift with 0% pass rate on both arms -> DELETE
        self.assertEqual(run_eval.compute_verdict(0.0, 0.0, 3000, trim_overhead_chars=1500), "DELETE")
        # Zero lift with tiny overhead -> DELETE
        self.assertEqual(run_eval.compute_verdict(1.0, 1.0, 200, trim_overhead_chars=1500), "DELETE")

    def test_ab_eval_with_mock_runner(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "SKILL.md").write_text("ALWAYS_INCLUDE_MAGIC_TOKEN", encoding="utf-8")
            suite_path = tmp / "mock.json"
            suite_path.write_text(
                json.dumps(
                    {
                        "name": "mock-skill",
                        "skill_path": "SKILL.md",
                        "tasks": [
                            {
                                "id": "t1",
                                "prompt": "emit answer",
                                "checks": [{"type": "regex_must_match", "pattern": "MAGIC_OK"}],
                                "golden_pass": "MAGIC_OK",
                                "mutated_fail": ["NOPE"],
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            # Mock CLI: emits MAGIC_OK only when the skill content was prepended
            mock_cmd = (
                f"{sys.executable} -c "
                "\"import sys; data = sys.stdin.read(); "
                "print('MAGIC_OK' if 'ALWAYS_INCLUDE_MAGIC_TOKEN' in data else 'BASELINE_ONLY')\""
            )
            results_dir = tmp / "results"
            report = run_eval.run_ab_eval(
                suite_path=suite_path,
                runner_template=mock_cmd,
                repo_root=tmp,
                results_dir=results_dir,
            )
            self.assertEqual(report["arm_a"]["passed"], 0)
            self.assertEqual(report["arm_b"]["passed"], 1)
            self.assertEqual(report["verdict"], "KEEP")
            self.assertTrue(Path(report["report_path"]).is_file())


class TestCLISmoke(unittest.TestCase):
    def test_cli_self_test_all_suites(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(EVALS_DIR / "run_eval.py"), "--self-test"],
            cwd=str(REPO_ROOT),
            text=True,
            capture_output=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + "\n" + proc.stderr)
        self.assertIn("Self-test PASS", proc.stdout)


if __name__ == "__main__":
    unittest.main()
