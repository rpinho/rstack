---
name: orchestrator
description: Run one long session that talks to the owner and delegates bounded work to cheaper workers, waits on events instead of polling, and saves state before compacting. Use when planning to hand work to another model or agent CLI, when a long session nears its context limit, or when setting up watchers for background jobs.
---

# Orchestrator: running a long session that delegates

If `~/.config/rstack/orchestrator.local.md` exists, read it first: it holds this machine's private
additions and overrides (paths, launchers, schedules, local decisions) and wins where it differs.

## The goal must not turn into process

The usual failure is not a quiet monitor. The ask gets reframed into gates, receipts, audits and
validation layers, and then activity (tests, checks, ideas, verdicts) is counted as success. Have
every job spec open with `You asked: ... I will: ...` and every report with `Shipped: ...`, keep specs
short, and read those two lines first when reviewing a long run. When a lane drifts, cut its rules
back to its goal file (written in the owner's own words, never edited by agents) instead of adding
more.

## Delegate bounded work

- Keep owner-facing decisions, writing, signed-in browser actions and final review in the
  main session. Delegate self-contained, checkable work above roughly 20 tool turns.
- Use the cheapest capable worker or a second vendor's CLI. Reserve consultation-grade
  models for second opinions, reviews and plans, never long-running builders: a top-tier builder
  that waits hours on builds spends a week's allowance mostly waiting. Check file ownership
  before launch.
- Pick judgment-role models (review, judge, audit) from logged outcomes, not by name in a
  message, and keep reviewers in a different model family from the producer. Through
  OpenRouter, reasoning models spend reasoning tokens first: a `max_tokens` under about 200
  returns empty content, so use 4000+. An HTTP 402 there means the prepaid credit ran out.
- Use the [job spec template](references/job-spec-template.md). Name the job, isolated
  output directory, inputs, allowed writes, budget, deadline, checkpoints and acceptance
  test. Frame open-ended optimization or discovery prompts ambitiously (e.g., assert a
  5–10x speedup or deeper signal may exist and ask the worker to find it or prove the
  bound) rather than prescribing a single small tweak — while keeping acceptance tests and
  independent referees strict so ambition never becomes fabrication. Start non-interactive
  workers with stdin from `/dev/null`. The runner owns retries and resumptions.
- Give workers zero sends or publication authority. Keep credentials at their configured
  source and minimize private extracts. Escalate money, sign-ins, sends in the owner's name,
  irreversible actions, privacy or egress, and unsandboxed third-party code. Keep decisions
  awaiting the owner in the state file.
- Use an independent referee for science claims, with final selection targets outside the
  producer's reach. Follow the [science job rules](../../tools/RULES.md).
- The [launcher](../../tools/launch.sh) limits the job, and records the first lines of
  `STATUS.md` and `REPORT.md`.
  Check the unattended-routing override's actual expiry
  before a batch. Respect permission denials and safety stops when routing work.

## Wait on completion events

Run multi-hour builds as bounded background shell jobs. Let the agent exit and resume
from the result when ready. Use [event-watch](../../rstack/tools/event-watch) or a
scheduled script to wake an agent on a result marker, a stale log, a matching log pattern,
a process exit or the deadline. Keep the terminal `quiet` result so silence can be checked.

A runner that retries writes an exit line after each attempt, so an early `exit 1` is not
completion while a retry or fallback is still running. Never watch a job log for a completion
regex: tool output echoed into the log fires early. Watch for the job's own `.done` or report
file, and treat a launch with no exit record as a failed launch, not a job to wait on forever.

"Running" means progress, not a PID. Idle orphan workers can keep a killed job's PIDs alive
for hours. Before reporting a job as running, check that its log moved in the last ~15 minutes
or its output count is rising, and look for memory-guard kills. Have a watchdog resume jobs that
died without an exit record, with a per-job retry cap and none under memory pressure.

Before relaunch, count jobs with `pgrep -f JOBNAME | wc -l`. Process checks must keep
other sessions' command lines out of output. On completion, verify the harvest and inspect
ownership and parentage before stopping any leftover worker.

## Lanes are tested on yield, not activity

- Run the standard method and trivial baselines before any predictive claim, and have every
  result say whether it is new (yes or no).
- Flag a lane that is burning (about 20 job-hours in 48 h with no refereed new result) or
  rubber-stamping (referee passes 90%+ of its claims), and review its goal with the owner. Every green activity check
  can coexist with a drifted goal and nothing worth sending.
- Referee rounds converge: at most three blind rounds. A later round blocks only on FATAL (the
  core claim is wrong, already known, an artefact, or does not reproduce); anything else ships
  as a stated limitation.
- A lane that sits idle is the harness's job: a scheduled nudge types a resume prompt into any
  lane idle for an hour with nothing running, at most once per two hours per lane. Detection
  without delivery is prose.

## Keep long runs cheap

- Waiting is the expensive part: every wake re-reads the whole context. Cut turns, not context;
  with few wakes a large context is cheap and buys quality.
- Run long browser sessions in a small fresh session, not inside a 200-300k context.
- Never poll from a big session. Monitors are scheduled scripts that notify the owner directly
  and start a small agent only on a real event.
- Measure turns from the transcript, not from a session's own report or a broad regex.

## Save before compaction

Keep the full context window and reduce wakes. See [cost math](references/cost-math.md).

1. Set up [fleet-context-watch](../../rstack/tools/fleet-context-watch) with the session
   threshold and skip list. The reference configuration checks every 15 minutes and requests
   a state save at 500k tokens.
2. Write enough durable state for a fresh context and reply `SAVED <path>`.
3. The watcher uses any `SAVED` reply after the request. After two quiet minutes, it types
   `/compact Full saved state is in <path>` into the terminal. It re-asks after two hours and
   resets below 300k. Inter-session messages cannot run the compaction command.

Check the watcher, don't assume it: if its log shows a session asked twice with no compaction
sent, look at that session's pane tail (never its context). Sessions outside the watcher's
coverage save state at a good moment and ask the owner to compact.

Report the shipped result, evidence and limitations from `REPORT.md`. Surface new owner
decisions once and preserve the durable queue across compaction.

## Fleet of sessions

- One session talks to the owner. Each long workstream gets its own session with a
  self-contained brief: goal, done-when, sources, what it may touch, and who it reports to.
- Sessions ask the orchestrator, not the owner. It answers what its rules settle and relays the
  rest word for word. When two sessions contradict each other on shared state, send the second
  the first one's evidence and have it re-check live state.
- Save turns write first, then reply briefly, because compaction can start as soon as the turn
  answers. A repeated save must be harmless.
- Never send one notification per item, and never repeat an unchanged queue in every reply.
  Batch waiting questions into one push, by session name and age only.
- Big attachments go to disk through a worker, never into the orchestrator's context.

## Persistent loop with a deadline

The equivalent of a "persistent reasoning" mode (work on one goal for up to 24 hours, retrying and checking progress until a cutoff), built from Claude Code parts:

- Start `/loop` with no interval, so it paces itself. Put the goal and an absolute UTC deadline in the prompt: `/loop Orchestrate <goal> until <YYYY-MM-DDTHH:MMZ>; check date -u each round and stop after it. Each round: read worker reports, restart stalled workers, start the next piece when one finishes, move verified results forward, update the handoff file, report only results or decisions.`
- The clock is `date -u`. Because the deadline is written in the prompt, it survives compaction. At the deadline, stop with `ScheduleWakeup` `stop: true`.
- Worker reports and background-task notifications wake the loop. `ScheduleWakeup` at 1200–1800 s is only a fallback heartbeat; don't poll.
- Steering is an ordinary chat message and doesn't change the deadline. To set a new deadline, start a new `/loop`.
- Keep durable state in a handoff file, not in the transcript.
- Each round can start with `rstack/tools/swarm-watchdog --root <lanes dir> --lanes-file <list>` (or `--match '*_1213'`; by default only lanes active in the last 48 h, data folders skipped): it classifies each lane as DONE, ACTIVE or STALLED from its FREEZE, GRIEF and STATUS files, and exits 2 when any lane is stalled.

## Stateless crons, multi-route fallbacks, and cross-harness promotion

- **Stateless, disk-backed, harness-agnostic crons:** Never tie recurring pipelines or scheduled jobs to persistent interactive tmux sessions (`claude-*`, `codex-*`, `agy-*`). Keep all durable state on disk (files, ledgers, `processed.json`, reports) and invoke fresh non-interactive CLI runs with automatic failover across harnesses/subscriptions (`codex exec` -> `claude -p` -> `gemini`) on any login, quota, or credit error. Periodically prune dead tmux sessions and stale scheduled agents ("less is more").
- **Multi-route web and API fallback hierarchy:** Never block or ask the owner to manually copy-paste after a single route fails. Always traverse the cheapest, fastest, non-blocking route first and fail over down the chain: (1) Official API / CLI; (2) Headless / dedicated automation route (e.g. `rh outreach` + `x-route` / `grok-post` when API replies are restricted or the owner is away from desk); (3) Built-in browser subagent; (4) Delegated browser-capable CLI (`codex` / `claude`) as last resort. A guard's refusal, a sign-in page, a CAPTCHA or an uncertain send is not a failed route: stop there and report it.
- **Supervised visual / animation delegation:** Delegate tightly scoped visual rendering briefs (e.g., 16:9 vector/Cairo editorial animations) to the strongest visual model under orchestrator supervision; always visually inspect extracted keyframes, cross-check every rendered number against the raw data, lead with the concrete finding/contribution in sentence 1 / second 1 (never bury the lede — enforced by launch lint), and include clean, unhurried 1.0x voiceover narration on launch videos (enforced by an `ffprobe` audio-stream lint gate so silent MP4s cannot ship).
- **Promote harness-agnostic learnings to `rstack`:** Never leave reusable operating rules buried inside a single harness's private config folder (`.gemini/`, `.claude/`, `.codex/`). Always promote genericized, egress-clean rules into `rstack` so every harness shares the exact same behavior and memory.
- **Dual-layer failover for autonomous outreach crons:** Separate (1) stateless LLM drafting with **model failover** (`codex` -> `claude` -> `gemini`) from (2) deterministic code-gated dispatch (lint + voice check + dedup + anti-spam batch diversity: `<= 5` replies/round, `>= 3 min` spacing across all routes including browser failover, distinct 5-word openings, `<= 3` identical URLs/round) with **interface failover** (headless automation route -> official API -> browser hook; never retry unverified sends or rate-limit exits). Never leave a scheduled engagement cron silently stuck in a dead-end draft-only mode.
- **High-signal open-science publishing mechanics:** Optimize for bookmarks and profile conversion — lead line 1 with a trivially checkable single artifact (exact number, discrepancy, raw-read count, or counterexample) rather than preamble, and keep the profile bio and pinned post updated to the single strongest verifiable result. Match media to category: use single/multi-image raw receipts (original figures, spreadsheets, or crisp publication-style tables; avoid dark-mode text-box cards) for paper audits, math, and biology audits, and reserve motion videos/simulations for astronomy, physics, and physical-world demos.
- **Hard write-account lock on social/API CLIs:** Enforce an unbypassable configured `write_username` lock in the CLI policy wrapper so no agent or cron can ever mutate or post to a personal/non-designated account, and verify the returned author handle after every post.
- **Zero-token idle watchers:** Never poll email, feeds, or status endpoints using a recurring LLM conversation timer. Use deterministic OS-scheduled scripts (`launchd`/`cron` + local `seen.json`) that spend zero tokens while idle and only trigger an alert or event-driven wakeup when a brand-new item arrives.
- **Fail-fast preflight & circuit breakers for batch/swarm orchestrators (`architecture > prose`):** Never rely on prompt prose to catch missing network, credentials, or sandbox capabilities before fanning out N workers. Every network-dependent `codex exec -s workspace-write` orchestrator must pass `-c sandbox_workspace_write.network_access=true`, run `tools/codex-net-preflight` before queuing workers, and enforce a code-level circuit breaker that aborts immediately if `CODEX_SANDBOX_NETWORK_DISABLED` appears in a worker log instead of silently falling back to synthetic stubs. Wire multi-stage pipelines as stateless, disk-backed DAGs (direct stage chaining or filesystem/event triggers — never wall-clock guessing or forever-living tmux sessions).
- **Mandatory Blue Team vs. Red Team court before publishing criticisms:** One-sided red-team referees systematically over-criticize (mistaking incomplete replications, proxy rescores, or missing upstream files for falsifications). Before publishing any public refutation, "myth-bust," or "overstated" finding against another lab or paper, run a 3-agent adversarial court: (1) Blue Team (author's defense counsel trying to break our criticism), (2) Red Team (traceable re-verifier saving every decisive number as a permanent non-prose file under `results/`, never `tmp/`), and (3) an independent cross-model Final Arbiter ruling `CRITICISM_SURVIVES_BULLETPROOF`, `SOFTEN_CRITICISM`, or `WITHDRAW_CRITICISM`. Gate every release with `tools/criticism-trace-gate.py`, and never leak private colleague/friend names into public metric labels, JSON schemas, or posts.
