# Lane yield: a report of what a lane yielded

11-30 cull (general, for Ricardo: "So we keep getting in the way of ourselves"): `lane-yield` no longer fails or holds anything. The BURNING, DRY_ROUNDS, RUBBER_STAMP, DRY_STREAK and UNSURFACED fails, the `YIELD_HOLD` file and its decision cards are deleted. Rule #0: a check stays only while it changes an outcome, and these never did.

What is left:

- `harness/tools/lane-yield/log_result.py` (`log-result`) writes each lane's `RESULTS.jsonl`, the record of refereed new results.
- `harness/tools/lane-yield/lane_yield.py` prints, per lane over a rolling window, job-hours, refereed new results (`new_yes`), verdicts and the referee's pass share. It exits 0. `--act` is accepted and ignored.
- The one outcome number is `harness/tools/published/published.py`: things published in the last 24 h per lane. `--alarm` pushes general once per 6 h for a lane that ran model jobs and published nothing.

Config: `~/.config/lane-yield.json`, mapping each lane to `{logs, claims, results, upstream, window_hours}`. Tests: `tests/test_lane_yield.py`, `tests/test_upstream.py`.

**Shipped means merged.** A lane whose results are PRs to someone else's repo has `lanes/LANE/UPSTREAM.json` (`{"repo": "owner/name", "author": "github-login"}`) and `"upstream": "<that lane dir>"` here. Its results rows then count only when their `link` is a merged PR or a commit in that repo; a push or an opened PR is activity. `rh lanes upstream [--lane L] [--refresh]` shows open-unmerged N and the oldest one's age.tell-general refuses a report that calls an unmerged PR "live" or "on Tao's table": say "PR updated, not merged".

A lane can narrow what counts with `lanes/<lane>/RESULT_GATES.json`, for example `{"paper_since": "2025-01-01", "novelty": ["new-science"]}` (friends, 11-11). log-result then refuses a `--new yes` row whose novelty (`--novelty`, or the claim's `Novelty:` line) is not listed or whose source paper (`--paper-date`, or `Paper date:`) is older; lane-yield counts only rows and claims that pass, and reports `gated_holds_7d`, the passing HOLDS in the last seven days; and `rh outreach` refuses a paper email whose claims do not pass. An unreadable gate file counts nothing.

