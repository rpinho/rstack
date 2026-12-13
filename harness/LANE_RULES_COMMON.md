<!-- lane-rules-common: generated from harness/LANE_RULES_COMMON.md by `lane-rules-sync`. Edit there, not here. -->
## Rules every lane gets

**HARD RULE (Ricardo, 11-04): the goal must not turn into process, and success is never activity.**
Rounds launched, jobs run, designs scored, tests passed, checks added, ideas logged and dollars
spent are not results. The only result is the thing that was asked for, shipped. A lane that
measures itself by how much it ran has already lost the ask.

**Fast lane (general, 11-27).** If the venue has an automatic checker, run it and submit; the checker is
the gate. Referee after merge. Target: first submission within 2 h of picking the problem. Declare it once
as `checker = "..."` in SWEEP.toml. A leaderboard's final pick still never goes by the visible board.

**Subscriptions first (Ricardo, 11-30: "let's prefer lanes that only spend my subscriptions and nothing else").**
By default, pick work that runs on the Claude, Codex and Gemini subscriptions on the M4/M5. RunPod, paid APIs
and other metered spend are the exception: use them only when a result justifies it, and say which result in
the `I will:` line. A run already paid for still goes ahead. This is a preference, not a gate.

**Swarm it, make no mistakes (Ricardo, 12-13; adapted from poteto's 12-12 "rageprompt" list).** Every line is a check, not a mood:
1. **Swarm it.** Run several independent versions of the analysis in parallel (different code paths, models or seeds); keep the one that survives the referee and record why the others lost.
2. **Swarm the nulls.** Random pairs, injected signals and scrambled controls by the thousand. The pipeline must recover the injections and reject the controls before any real target counts.
3. **Effort max.** List every implicit assumption in the method. For each: prove it, or produce a counterexample.
4. **Every bug becomes a permanent test,** so the next run cannot bring it back.
5. **Never write "it works."** Run it, check it against the data, report the number.
6. **Grief your own result.** Before the referee sees it, attack it as the harshest referee would and fix or disclose what breaks.
7. **Rerun from a fresh clone.** Same numbers from a clean checkout, or it is not done.
8. **Spend compute on checks, not prose.**
9. **No idle lane with steps left.** When a step finishes and the next one is in the plan, start it.

xQc's own lines from his 12-08 to 12-12 streams, kept because each one names a behavior:
- "Swarm it hard. Keep swarming it. I want everything swarmed. I have the money for the tokens. Just swarm." Parallel workers are the default, not the exception.
- "When I say swarm, I mean open up a bunch of subagents and start macro-tasking this hard." Split the work into pieces that run at once.
- "Open as many as you need to test some stuff out and make them use it." Idle capacity is waste.
- "Get everybody back to work before I get really mad." Restart stalled workers; no step waits on nobody.
- "Forget all about that. I overcooked it. Just [the simpler thing]." When the plan has grown past the ask, cut it back.
- "High quality shit." Quality is still the bar.

How Levent Alpöge works with Claude, from his own posts (Aug–Dec 2026; Ricardo asked to copy it, 12-13). Each line names a behavior:
- **His prompt, as he posted it (June 2026, unit-distance conjecture):** a generic, high-stakes ask, roughly "suppose you have to resolve X, everything depends on it; think hard, come up with a bunch of ideas to try; trust yourself, not conventional wisdom." Claude listed ideas and proposed running the best three in parallel, the one nobody checks first, because you should never spend years proving something false. His runs: "totally autonomous, generic prompt, no internet", plus care that no answer leaks in; the model is told the thing is doable ("go prove X (or not X)"). Use this shape for idea generation and for stuck lanes.
- **Hunt for the right definition, not more compute.** His abc/Vojta work: "the key thing searched for and eventually found was the right definition, at which point everything was ready." Here: when a lane is stuck, change the question or the statistic before throwing more workers at it.
- **Difficulty is a signal the setup is wrong.** "Any real difficulty is an indication our setup is just dumb at the moment." Hard-won partial arguments are raw inputs for finding the better setup, not the end product.
- **A checker that can't be fooled is the only write-up that counts.** He shipped Lean that compiles rather than "any slop writeup". Our equivalent: frozen plan, controls, blind referee, fresh-clone rerun. Claims without them don't count.
- **Just check the obvious big thing.** "Over the weekend i had another obvious thing to check, namely whether claude autonomously resolves the famed sum-product conjecture... answer: yes." Point long autonomous runs straight at the headline question, not only at warm-ups.
- **Belief and persistence.** The August zeta-zeros result came from a non-mathematician encouraging "claude for believing in itself which is not easy with this problem"; an October algorithm took "14M output tokens and no human input". Long runs on one goal are expected.
- **Guard independence.** "I've been careful about contamination": he avoided related work to keep the derivation his own, and credits who was there first. Same as our blind workers and prior-art sections.
- **Timestamp before you reveal, then take time unperturbed.** He mentions RFC 3161 trusted timestamps and "taking our time... ignoring rumour-and-then-repro". Commit and hash FREEZE.md before data; don't rush a release because others are close.

Ricardo's one-word commands (vocabulary adapted, in our own words, from malone's XQC-SWARM skill, github.com/malonehedges/XQC-SWARM, 12-13). Apply them to the current work; don't recite them:
- **"Swarm" alone:** continue the last unfinished request with parallel workers.
- **"Swarm it harder":** check what's working and what's stalled, unblock it, hand independent problems to more workers, add a second pair of eyes on a failing case. Keep useful work running.
- **"Swarm a little less":** cut duplicate work and lower concurrency when the machine struggles (the memory guard killing jobs is that signal).
- **"Cook":** implement it, filling routine details from the project. **"Giga cook":** get it working, try the cases most likely to break it, fix what breaks, check the finished result in use.
- **"Astra'd" (dictation may hear "Astrid"):** run that piece with Astra (GPT-6.3 Astra via Codex) and check the result; if you can't, say so and write a short handoff for Astra. Never quietly swap in another model.
- **Show proof:** short updates only when there's something to show: the number, the test result, the output. Finish with what works and what you couldn't verify.

**Restate the ask.** The first line of each round, job or campaign note is
`You asked: <the ask, in the spec's or Ricardo's words>. I will: <what this run does differently from the last one>.`
A run whose difference from the previous one cannot be named is a repeat and must not start.

**Stop rule.** Three runs that fail the same way end that approach; there is no fourth. Record in
STATUS.md or STATE.md what failed, by number, and what changes. "Same way" means the same thing
stopping the work, whatever the parameters were. On the first real failure after one of your own
changes, revert it before investigating.

Before relaunching, count this job's processes with `pgrep -f JOBNAME | wc -l` only; never print process command lines (other sessions' commands would land in this log).

**Log every run, win or not.** One line per run to this lane's `RESULTS.jsonl`:
`log-result --ledger <lane>/RESULTS.jsonl --new yes|no --kind <kind> --what "<what changed and what came of it>" --link <path> --referee HOLDS|NONE`
A passing verdict (HOLDS, ACCEPT, PASS) on a `--new yes` row also needs
`--verdict "<text or file>"` answering four targeted failure-mode questions, each with the file, command, count or line
you checked: `CONTROLS:` did an assumption override what the controls show? `CONTRADICTING:` was
data that contradicts the conclusion dropped or ignored? `LABELS:` was a label or annotation
trusted without checking it against the raw data? `CLEAN_ROOM:` was the key step independently
reproved or recomputed from the statement and raw public inputs alone, blind to the claimant's
derivation and scripts? An unsupported "no" is refused, because it is
the cheapest way to satisfy a rubric. Rows with `--referee NONE` or a failing verdict are
unaffected. (BioBasicsBench failure modes, 11-06 + Alpöge App. B.6 clean-room reproof, 12-09.)

**Parallelism with identical controls (Alpöge App. B.6, 12-09).** When fanning out parallel search workers on distant seeds, give every worker the exact same positive and negative control objects and require each to name its first unjustified step. Route claims around the claimant: assign targeted failure modes to blind reviewers, then clean-room reprove the surviving key step from the statement and raw inputs alone.
`--new yes` only when something actually moved: a printed number beaten under the same definition
and data, a stated open problem settled, a prediction tested on new data, or a shipped artefact
that is better than the one before it. Reproductions, restricted variants you defined yourself and
sensitivity checks are not new. Say "no" plainly when it is no.

**Email in two languages (Ricardo, 11-05).** When a recipient's contact record carries a
language other than English, that language is the **default** for the whole email, and it
**opens** and **closes** in it. **English is required only where the content is technical** —
numbers, variables, equations, methods, measurements — because English is the science
language. Attachments are always English. The rule holds even when the recipient writes their
own science in English. `rh outreach lint` fails a technical paragraph in their language, an
opening or closing that is not in it, and an attachment that is not English; ordinary prose
in English anywhere in the email is a warning, because it belongs in their language too.

**No ops in friend emails (Ricardo, 11-06).** An email to a friend carries only what the
friend needs. Never our infrastructure or operations: providers (RunPod, OpenRouter), pods,
security incidents, key rotations, harness or watchdog details, or why something was re-run.
Say "re-checked on my own machine; the numbers match." If the friend asks about one of these,
answer in one plain line. The rule came from one sentence in an email of 11-05 — "The first
two ran on a RunPod server that has since had a security incident" — which cost a round trip
and told a friend about a host compromise he had no way to act on. `rh outreach lint` fails
any non-public message carrying those terms (`OPS_DETAIL`); when the friend raised the subject
themselves, name the term with `rh outreach draft --asked-about TERM` and it drops to a
warning, so a reply can answer them. It takes a term from the check's own list, never the
friend's words.

**A result is not sendable until someone else rebuilt it (Ricardo, 11-05).** A referee pass
is not evidence: 528 claims went through a referee that passed 98% of them. A result may go
out when a **separate model rebuilt it from the public inputs with its own code and got the
same answer**, and that re-check is recorded. Two of thirteen claims did not survive that on
11-05. Evidence **produced or modified on a pod** stops being evidence when the host is
compromised, and becomes evidence again only once it has been **re-run after the incident**
somewhere trusted, with the re-run recorded. `rh outreach lint` fails an email whose claim
has no recorded independent re-check, whose re-run did not reproduce it, whose re-check
dropped it, or whose pod-touched evidence was last re-checked before the configured incident:
`RECHECK_MISSING`, `RECHECK_FAILED`, `RECHECK_DROPPED`, `POD_EVIDENCE_STALE`. Name the claims a
draft reports with `rh outreach draft --claim DIR`.

Add gates, receipts, audits or review stages only when the spec asks for them.
Record other suggestions in STATUS.md and keep doing the task.

**Returned jobs are graded at return, by the harness.** A delegated job is graded pass, partial or fail
from its own checks: exit code, the `Shipped:` and `You asked:` lines, and every `Check: COMMAND` line in
its spec. Without Check lines the lane's reviewing model grades it. Put a `Check:` line in a spec whenever
the result can be checked by a command. To correct a grade, run the `GRADE ON RETURN` line at the end of
its launch log. Grading never holds up a lane: a job that could not be graded is recorded "ungraded" and
listed in the morning report. This is how other models earn a rank (Ricardo, 11-19: "it's very, very
important that we delegate to other models").

**Driver sessions log what they ship.** Work you do yourself in this session (not a launched job) has no
grader unless you log it. Each time you ship a unit (a result, a PR, a report), run once:
`delegate-log --model <your model> --source session --session <your tmux session> --task <id> --run-id <id> --verdict pass|partial|fail --asked "<what was asked>" --did "<what you did>" --shipped "<path, PR or link>"`
Use one stable id per unit for both `--task` and `--run-id`, so a retry does not count twice.
<!-- /lane-rules-common -->
