#!/usr/bin/env python3
"""Lean, deterministic, vendor-neutral skill evaluation harness.

Implements three core evaluation layers using pure Python 3 stdlib:
1. Deterministic graders (external scripts, regex, length, punctuation).
2. Mutation self-testing (--self-test) to prove every grader catches real bugs.
3. Live A/B testing (--suite + --runner) comparing baseline (Arm A) against
   skill-augmented prompts (Arm B) to decide KEEP, TRIM, or DELETE.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SUITES_DIR = Path(__file__).resolve().parent / "suites"
DEFAULT_RESULTS_DIR = Path(__file__).resolve().parent / "results"
DEFAULT_TRIM_OVERHEAD_CHARS = 1500
EM_DASH = "\u2014"


def _tco_length(text: str) -> int:
    """Return X/Twitter t.co-adjusted character length (URLs count as 23 chars)."""
    return len(re.sub(r"https?://\S+", "x" * 23, text.strip()))


def _parse_regex_flags(flag_str: str) -> int:
    flags = 0
    for ch in flag_str.lower():
        if ch == "i":
            flags |= re.IGNORECASE
        elif ch == "m":
            flags |= re.MULTILINE
        elif ch == "s":
            flags |= re.DOTALL
        else:
            raise ValueError(f"Unsupported regex flag: {ch!r}")
    return flags


def run_check(check: dict[str, Any], output: str, repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Run a single deterministic check against candidate output text."""
    check_type = check["type"]
    label = check.get("label") or check_type

    if check_type == "no_em_dash":
        passed = EM_DASH not in output
        detail = "ok" if passed else "found forbidden em dash"
        return {"type": check_type, "label": label, "passed": passed, "detail": detail}

    if check_type == "max_chars":
        limit = int(check["value"])
        length = _tco_length(output) if check.get("tco") else len(output.strip())
        passed = length <= limit
        detail = f"len={length} <= {limit}" if passed else f"len={length} > {limit}"
        return {"type": check_type, "label": label, "passed": passed, "detail": detail}

    if check_type == "min_chars":
        limit = int(check["value"])
        length = len(output.strip())
        passed = length >= limit
        detail = f"len={length} >= {limit}" if passed else f"len={length} < {limit}"
        return {"type": check_type, "label": label, "passed": passed, "detail": detail}

    if check_type == "regex_must_match":
        pattern = check["pattern"]
        flags = _parse_regex_flags(check.get("flags", ""))
        matched = re.search(pattern, output, flags) is not None
        detail = f"matched /{pattern}/" if matched else f"missing /{pattern}/"
        return {"type": check_type, "label": label, "passed": matched, "detail": detail}

    if check_type == "regex_must_not_match":
        pattern = check["pattern"]
        flags = _parse_regex_flags(check.get("flags", ""))
        m = re.search(pattern, output, flags)
        passed = m is None
        detail = "clean" if passed else f"matched forbidden /{pattern}/ ({m.group(0)!r})"
        return {"type": check_type, "label": label, "passed": passed, "detail": detail}

    if check_type == "cmd":
        raw_cmd = check["command"]
        if isinstance(raw_cmd, str):
            raw_cmd = shlex.split(raw_cmd)
        if not isinstance(raw_cmd, list) or not raw_cmd:
            raise ValueError("cmd check requires a non-empty list or string in 'command'")

        uses_placeholder = any("{output}" in part for part in raw_cmd)
        cmd = [part.replace("{output}", output) for part in raw_cmd]
        expect_exit = int(check.get("expect_exit", 0))
        timeout = int(check.get("timeout", 15))
        stdin_text = None if uses_placeholder else output

        try:
            proc = subprocess.run(
                cmd,
                input=stdin_text,
                text=True,
                capture_output=True,
                cwd=str(repo_root),
                timeout=timeout,
            )
            passed = proc.returncode == expect_exit
            combined = (proc.stdout + "\n" + proc.stderr).strip()
            short = combined.splitlines()[0] if combined else f"exit={proc.returncode}"
            detail = f"exit={proc.returncode}: {short}"
        except subprocess.TimeoutExpired:
            passed = False
            detail = f"timed out after {timeout}s"
        except OSError as exc:
            passed = False
            detail = f"os error: {exc}"
        return {"type": check_type, "label": label, "passed": passed, "detail": detail}

    raise ValueError(f"Unknown check type: {check_type!r}")


def grade_output(checks: list[dict[str, Any]], output: str, repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Evaluate all checks for a task output."""
    results = [run_check(c, output, repo_root=repo_root) for c in checks]
    passed = all(r["passed"] for r in results)
    return {"passed": passed, "checks": results}


def load_suite(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        suite = json.load(fh)
    for key in ("name", "skill_path", "tasks"):
        if key not in suite:
            raise ValueError(f"Suite {path} missing required field: {key!r}")
    return suite


def discover_suites(suites_dir: Path = DEFAULT_SUITES_DIR) -> list[Path]:
    return sorted(suites_dir.glob("*.json"))


def _normalize_fixtures(raw: Any) -> list[tuple[str, str]]:
    """Normalize a string, list of strings, or list of {label, text} dicts."""
    if isinstance(raw, str):
        return [("fixture", raw)]
    if isinstance(raw, list):
        items: list[tuple[str, str]] = []
        for idx, item in enumerate(raw):
            if isinstance(item, str):
                items.append((f"case_{idx + 1}", item))
            elif isinstance(item, dict) and "text" in item:
                items.append((str(item.get("label", f"case_{idx + 1}")), str(item["text"])))
            else:
                raise ValueError(f"Invalid fixture entry: {item!r}")
        return items
    raise ValueError(f"Invalid fixture container: {type(raw).__name__}")


def run_self_test(suite_paths: list[Path], repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Mutation self-test: golden_pass must 100% PASS, mutated_fail must 100% FAIL."""
    suite_reports: list[dict[str, Any]] = []
    total_golden = 0
    passed_golden = 0
    total_mutated = 0
    caught_mutated = 0
    errors: list[str] = []

    for spath in suite_paths:
        suite = load_suite(spath)
        skill_file = repo_root / suite["skill_path"]
        skill_exists = skill_file.is_file()
        if not skill_exists:
            errors.append(f"{suite['name']}: skill_path not found: {suite['skill_path']}")

        s_golden_total = 0
        s_golden_pass = 0
        s_mutated_total = 0
        s_mutated_caught = 0
        failures: list[str] = []

        for task in suite["tasks"]:
            tid = task["id"]
            checks = task["checks"]

            for flabel, ftext in _normalize_fixtures(task["golden_pass"]):
                s_golden_total += 1
                total_golden += 1
                res = grade_output(checks, ftext, repo_root=repo_root)
                if res["passed"]:
                    s_golden_pass += 1
                    passed_golden += 1
                else:
                    failed_details = [f"{c['label']} ({c['detail']})" for c in res["checks"] if not c["passed"]]
                    failures.append(f"{tid} golden[{flabel}] FAILED: {', '.join(failed_details)}")

            for flabel, ftext in _normalize_fixtures(task["mutated_fail"]):
                s_mutated_total += 1
                total_mutated += 1
                res = grade_output(checks, ftext, repo_root=repo_root)
                if not res["passed"]:
                    s_mutated_caught += 1
                    caught_mutated += 1
                else:
                    failures.append(f"{tid} mutated[{flabel}] ESCAPED (unexpectedly passed all checks)")

        ok = skill_exists and (s_golden_pass == s_golden_total) and (s_mutated_caught == s_mutated_total)
        suite_reports.append(
            {
                "suite": suite["name"],
                "path": str(spath),
                "skill_exists": skill_exists,
                "golden_passed": s_golden_pass,
                "golden_total": s_golden_total,
                "mutated_caught": s_mutated_caught,
                "mutated_total": s_mutated_total,
                "ok": ok,
                "failures": failures,
            }
        )

    all_ok = (
        not errors
        and total_golden > 0
        and total_mutated > 0
        and passed_golden == total_golden
        and caught_mutated == total_mutated
        and all(r["ok"] for r in suite_reports)
    )
    return {
        "ok": all_ok,
        "golden_passed": passed_golden,
        "golden_total": total_golden,
        "mutated_caught": caught_mutated,
        "mutated_total": total_mutated,
        "errors": errors,
        "suites": suite_reports,
    }


def compute_verdict(
    arm_a_pass_rate: float,
    arm_b_pass_rate: float,
    overhead_chars: int,
    trim_overhead_chars: int = DEFAULT_TRIM_OVERHEAD_CHARS,
) -> str:
    """Decide KEEP, TRIM, or DELETE from Arm A vs Arm B pass rates and prompt overhead.

    Rules:
    - KEEP: Arm B strictly improves pass rate over Arm A (lift > 0).
    - DELETE: Arm B hurts pass rate (lift < 0), OR zero lift when both arms score 0%
      or overhead is below the trim threshold.
    - TRIM: Tie (lift == 0) with positive baseline pass rate and high skill overhead
      (>= trim_overhead_chars), indicating the skill can be shortened or dropped.
    """
    lift = arm_b_pass_rate - arm_a_pass_rate
    if lift > 0:
        return "KEEP"
    if lift < 0:
        return "DELETE"
    if arm_a_pass_rate > 0 and overhead_chars >= trim_overhead_chars:
        return "TRIM"
    return "DELETE"


def _est_tokens(text: str) -> int:
    return (len(text) + 3) // 4


def invoke_runner(
    runner_template: str,
    prompt: str,
    timeout: int = 45,
    cwd: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Run an external CLI harness command with the given prompt.

    Supports three substitution styles:
    - `{prompt}` in runner_template: replaced with shell-quoted prompt string.
    - `{prompt_file}` in runner_template: replaced with path to a temp file containing prompt.
    - Neither placeholder: prompt is piped via stdin.
    """
    start = time.monotonic()
    temp_path: str | None = None
    try:
        if "{prompt_file}" in runner_template:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as tf:
                tf.write(prompt)
                temp_path = tf.name
            cmd_str = runner_template.replace("{prompt_file}", shlex.quote(temp_path))
            stdin_data = None
        elif "{prompt}" in runner_template:
            cmd_str = runner_template.replace("{prompt}", shlex.quote(prompt))
            stdin_data = None
        else:
            cmd_str = runner_template
            stdin_data = prompt

        proc = subprocess.run(
            cmd_str,
            shell=True,
            input=stdin_data,
            text=True,
            capture_output=True,
            cwd=str(cwd),
            timeout=timeout,
            env=os.environ.copy(),
        )
        elapsed = round(time.monotonic() - start, 3)
        return {
            "returncode": proc.returncode,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
            "latency_s": elapsed,
            "timed_out": False,
        }
    except subprocess.TimeoutExpired as exc:
        elapsed = round(time.monotonic() - start, 3)
        out = exc.stdout.decode("utf-8", errors="replace").strip() if isinstance(exc.stdout, bytes) else (exc.stdout or "").strip()
        return {
            "returncode": 124,
            "stdout": out,
            "stderr": f"Runner timed out after {timeout}s",
            "latency_s": elapsed,
            "timed_out": True,
        }
    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.unlink(temp_path)
            except OSError:
                pass


def build_treatment_prompt(skill_text: str, task_prompt: str) -> str:
    return (
        "Follow the skill instructions below carefully when completing the task.\n\n"
        "<SKILL>\n"
        f"{skill_text.strip()}\n"
        "</SKILL>\n\n"
        "<TASK>\n"
        f"{task_prompt.strip()}\n"
        "</TASK>\n"
    )


def run_ab_eval(
    suite_path: Path,
    runner_template: str,
    repo_root: Path = REPO_ROOT,
    results_dir: Path = DEFAULT_RESULTS_DIR,
    timeout: int = 45,
    task_filter: set[str] | None = None,
    trim_overhead_chars: int = DEFAULT_TRIM_OVERHEAD_CHARS,
) -> dict[str, Any]:
    """Run Arm A (baseline) vs Arm B (with skill) on a suite and write a JSON report."""
    suite = load_suite(suite_path)
    skill_file = repo_root / suite["skill_path"]
    if not skill_file.is_file():
        raise FileNotFoundError(f"Skill file not found: {skill_file}")
    skill_text = skill_file.read_text(encoding="utf-8")

    tasks = suite["tasks"]
    if task_filter:
        tasks = [t for t in tasks if t["id"] in task_filter]
        if not tasks:
            raise ValueError(f"No tasks matched filter: {sorted(task_filter)}")

    task_records: list[dict[str, Any]] = []
    arm_a_passes = 0
    arm_b_passes = 0
    arm_a_latencies: list[float] = []
    arm_b_latencies: list[float] = []
    overhead_chars_list: list[int] = []

    for task in tasks:
        tid = task["id"]
        prompt_a = task["prompt"]
        prompt_b = build_treatment_prompt(skill_text, task["prompt"])
        overhead_chars = len(prompt_b) - len(prompt_a)
        overhead_chars_list.append(overhead_chars)

        run_a = invoke_runner(runner_template, prompt_a, timeout=timeout, cwd=repo_root)
        grade_a = grade_output(task["checks"], run_a["stdout"], repo_root=repo_root)
        if run_a["returncode"] != 0:
            grade_a["passed"] = False

        run_b = invoke_runner(runner_template, prompt_b, timeout=timeout, cwd=repo_root)
        grade_b = grade_output(task["checks"], run_b["stdout"], repo_root=repo_root)
        if run_b["returncode"] != 0:
            grade_b["passed"] = False

        arm_a_passes += int(grade_a["passed"])
        arm_b_passes += int(grade_b["passed"])
        arm_a_latencies.append(run_a["latency_s"])
        arm_b_latencies.append(run_b["latency_s"])

        task_records.append(
            {
                "id": tid,
                "overhead_chars": overhead_chars,
                "overhead_est_tokens": _est_tokens(prompt_b) - _est_tokens(prompt_a),
                "arm_a": {
                    "prompt_chars": len(prompt_a),
                    "prompt_est_tokens": _est_tokens(prompt_a),
                    "output_chars": len(run_a["stdout"]),
                    "output_est_tokens": _est_tokens(run_a["stdout"]),
                    "latency_s": run_a["latency_s"],
                    "returncode": run_a["returncode"],
                    "timed_out": run_a["timed_out"],
                    "output": run_a["stdout"],
                    "stderr": run_a["stderr"],
                    "passed": grade_a["passed"],
                    "checks": grade_a["checks"],
                },
                "arm_b": {
                    "prompt_chars": len(prompt_b),
                    "prompt_est_tokens": _est_tokens(prompt_b),
                    "output_chars": len(run_b["stdout"]),
                    "output_est_tokens": _est_tokens(run_b["stdout"]),
                    "latency_s": run_b["latency_s"],
                    "returncode": run_b["returncode"],
                    "timed_out": run_b["timed_out"],
                    "output": run_b["stdout"],
                    "stderr": run_b["stderr"],
                    "passed": grade_b["passed"],
                    "checks": grade_b["checks"],
                },
            }
        )

    n = len(tasks)
    arm_a_rate = arm_a_passes / n if n else 0.0
    arm_b_rate = arm_b_passes / n if n else 0.0
    avg_overhead_chars = int(round(sum(overhead_chars_list) / n)) if n else 0
    avg_overhead_tokens = (avg_overhead_chars + 3) // 4
    verdict = compute_verdict(
        arm_a_rate,
        arm_b_rate,
        avg_overhead_chars,
        trim_overhead_chars=trim_overhead_chars,
    )

    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report: dict[str, Any] = {
        "timestamp_utc": ts,
        "suite": suite["name"],
        "suite_path": str(suite_path),
        "skill_path": suite["skill_path"],
        "skill_chars": len(skill_text),
        "skill_est_tokens": _est_tokens(skill_text),
        "runner": runner_template,
        "tasks_count": n,
        "arm_a": {
            "passed": arm_a_passes,
            "total": n,
            "pass_rate": round(arm_a_rate, 4),
            "avg_latency_s": round(sum(arm_a_latencies) / n, 3) if n else 0.0,
        },
        "arm_b": {
            "passed": arm_b_passes,
            "total": n,
            "pass_rate": round(arm_b_rate, 4),
            "avg_latency_s": round(sum(arm_b_latencies) / n, 3) if n else 0.0,
        },
        "lift": round(arm_b_rate - arm_a_rate, 4),
        "avg_overhead_chars": avg_overhead_chars,
        "avg_overhead_est_tokens": avg_overhead_tokens,
        "verdict": verdict,
        "tasks": task_records,
    }

    results_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", suite["name"])
    out_file = results_dir / f"{safe_name}-{ts}.json"
    out_file.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    report["report_path"] = str(out_file)
    return report


def format_self_test_markdown(result: dict[str, Any]) -> str:
    lines = [
        "| Suite | Skill Exists | Golden Pass | Mutated Caught | Status |",
        "| --- | :---: | :---: | :---: | :---: |",
    ]
    for s in result["suites"]:
        status = "PASS" if s["ok"] else "FAIL"
        lines.append(
            f"| {s['suite']} | {'yes' if s['skill_exists'] else 'NO'} "
            f"| {s['golden_passed']}/{s['golden_total']} "
            f"| {s['mutated_caught']}/{s['mutated_total']} | {status} |"
        )
    for err in result["errors"]:
        lines.append(f"\nERROR: {err}")
    for s in result["suites"]:
        for fail in s["failures"]:
            lines.append(f"\nFAIL [{s['suite']}]: {fail}")
    overall = "PASS" if result["ok"] else "FAIL"
    lines.append(
        f"\nSelf-test {overall}: golden {result['golden_passed']}/{result['golden_total']}, "
        f"mutated caught {result['mutated_caught']}/{result['mutated_total']}"
    )
    return "\n".join(lines)


def format_ab_markdown(report: dict[str, Any]) -> str:
    a = report["arm_a"]
    b = report["arm_b"]
    lines = [
        f"### A/B Eval: `{report['suite']}` (`{report['skill_path']}`)",
        "",
        "| Arm | Pass Rate | Avg Latency | Prompt Overhead |",
        "| --- | :---: | :---: | :---: |",
        f"| Arm A (baseline) | {a['passed']}/{a['total']} ({a['pass_rate'] * 100:.0f}%) | {a['avg_latency_s']:.2f}s | 0 chars (~0 tok) |",
        f"| Arm B (with skill) | {b['passed']}/{b['total']} ({b['pass_rate'] * 100:.0f}%) | {b['avg_latency_s']:.2f}s | +{report['avg_overhead_chars']} chars (~{report['avg_overhead_est_tokens']} tok) |",
        "",
        "| Task | Arm A | Arm B | Notes |",
        "| --- | :---: | :---: | --- |",
    ]
    for t in report["tasks"]:
        sa = "PASS" if t["arm_a"]["passed"] else "FAIL"
        sb = "PASS" if t["arm_b"]["passed"] else "FAIL"
        notes: list[str] = []
        if not t["arm_a"]["passed"]:
            fa = [c["label"] for c in t["arm_a"]["checks"] if not c["passed"]]
            notes.append(f"A failed: {', '.join(fa) or 'runner error'}")
        if not t["arm_b"]["passed"]:
            fb = [c["label"] for c in t["arm_b"]["checks"] if not c["passed"]]
            notes.append(f"B failed: {', '.join(fb) or 'runner error'}")
        lines.append(f"| `{t['id']}` | {sa} | {sb} | {'; '.join(notes) if notes else 'both clean'} |")

    lift_pct = report["lift"] * 100
    lines.append("")
    lines.append(
        f"**Verdict: `{report['verdict']}`** (lift: {lift_pct:+.0f}%, "
        f"overhead: +{report['avg_overhead_chars']} chars / ~{report['avg_overhead_est_tokens']} tok)"
    )
    if "report_path" in report:
        lines.append(f"Report: `{report['report_path']}`")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic skill evaluation harness.")
    parser.add_argument("--self-test", action="store_true", help="Run mutation self-test on golden/mutated fixtures.")
    parser.add_argument("--suite", type=Path, help="Path to a single suite JSON file.")
    parser.add_argument("--suites-dir", type=Path, default=DEFAULT_SUITES_DIR, help="Directory of suite JSON files.")
    parser.add_argument("--runner", type=str, help="CLI runner command template for live A/B evaluation.")
    parser.add_argument("--tasks", type=str, help="Comma-separated subset of task IDs to run in A/B mode.")
    parser.add_argument("--timeout", type=int, default=45, help="Per-call runner timeout in seconds (default: 45).")
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS_DIR, help="Directory for JSON A/B reports.")
    parser.add_argument(
        "--trim-overhead-chars",
        type=int,
        default=DEFAULT_TRIM_OVERHEAD_CHARS,
        help="Overhead char threshold for TRIM verdict on ties (default: 1500).",
    )
    args = parser.parse_args(argv)

    if args.self_test:
        paths = [args.suite] if args.suite else discover_suites(args.suites_dir)
        if not paths:
            print(f"No suite files found in {args.suites_dir}", file=sys.stderr)
            return 1
        result = run_self_test(paths, repo_root=REPO_ROOT)
        print(format_self_test_markdown(result))
        return 0 if result["ok"] else 1

    if args.suite and args.runner:
        task_filter = {t.strip() for t in args.tasks.split(",") if t.strip()} if args.tasks else None
        report = run_ab_eval(
            suite_path=args.suite,
            runner_template=args.runner,
            repo_root=REPO_ROOT,
            results_dir=args.results_dir,
            timeout=args.timeout,
            task_filter=task_filter,
            trim_overhead_chars=args.trim_overhead_chars,
        )
        print(format_ab_markdown(report))
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
