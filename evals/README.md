# Skill Evals

Lean, deterministic, vendor-neutral evaluation harness for `rstack` skills. Pure Python 3 stdlib, zero external dependencies.

Three layers:
1. **Deterministic graders**: every task is graded by repo scripts (`cmd`), regex assertions, character limits, and punctuation checks. No LLM-as-judge drift.
2. **Mutation self-testing (`--self-test`)**: every task includes `golden_pass` and `mutated_fail` fixtures. Self-test fails unless 100% of golden fixtures pass and 100% of mutated fixtures are caught.
3. **Live A/B skill testing**: runs Arm A (baseline: prompt only) against Arm B (skill text prepended + prompt) through any CLI harness, then reports pass rate, latency, prompt overhead, and a verdict:
   - `KEEP`: Arm B strictly beats Arm A (`lift > 0`).
   - `TRIM`: Arm A and Arm B tie with positive pass rate and high skill overhead (`>= 1500` chars by default).
   - `DELETE`: Arm B regresses (`lift < 0`), or zero lift with 0% pass rate / low overhead.

## Quick start

Run unit tests:

```sh
python3 -m unittest discover -s evals -v
```

Run mutation self-test across all suites in `evals/suites/`:

```sh
python3 evals/run_eval.py --self-test
```

## Live A/B runs

Pass any CLI command to `--runner`. If `--runner` contains `{prompt}` or `{prompt_file}`, the prompt is substituted there; otherwise it is piped over stdin.

Claude Code:

```sh
python3 evals/run_eval.py \
  --suite evals/suites/asks_panel.json \
  --runner "claude -p --model haiku" \
  --timeout 45
```

Codex CLI:

```sh
python3 evals/run_eval.py \
  --suite evals/suites/x_publish.json \
  --runner "codex exec --skip-git-repo-check -" \
  --timeout 45
```

Gemini CLI:

```sh
python3 evals/run_eval.py \
  --suite evals/suites/author_voice.json \
  --runner "gemini -p {prompt}" \
  --timeout 45
```

Optional flags:
- `--tasks id1,id2`: run a subset of tasks in the suite.
- `--trim-overhead-chars 1500`: char threshold for `TRIM` verdicts on ties.
- `--results-dir evals/results`: output directory for JSON reports (gitignored).

## Suite format

Each JSON file in `evals/suites/` defines:
- `name`: suite identifier.
- `skill_path`: path to the skill file relative to repo root.
- `tasks`: list of `{id, prompt, checks, golden_pass, mutated_fail}`.

Supported check types:
- `cmd`: run a command (uses `{output}` arg substitution if present, otherwise passes candidate output on stdin; checks `expect_exit`, default `0`).
- `regex_must_match`: regex `pattern` with optional `flags` (`i`, `m`, `s`).
- `regex_must_not_match`: forbidden regex `pattern` with optional `flags`.
- `max_chars`: integer `value`, optional `"tco": true` for X 23-char URL counting.
- `min_chars`: integer `value`.
- `no_em_dash`: fails if U+2014 appears anywhere in the output.
