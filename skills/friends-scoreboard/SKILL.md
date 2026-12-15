---
name: friends-scoreboard
description: Hunt for real, refereed improvements to a researcher's published numbers, treating their papers like Tao's table of constants. Use when asked to improve on a researcher's or collaborator's published results, find small improvements in their publications, or run a long-lived portfolio of such targets per person.
---

# Scoreboard: improving a researcher's published numbers

If `~/.config/rstack/friends-scoreboard.local.md` exists, read it first: it holds this machine's private additions and overrides and wins where it differs.

The method lives in the [`paper-innovate`](../paper-innovate/SKILL.md) skill (their code goes to
[`bug-hunt`](../bug-hunt/SKILL.md)), both reporting through `rh outreach`. Load `paper-innovate` for
the method; when the two disagree, it and its lint codes win. This skill adds how to run it as a
standing portfolio across many people and months.

Treat a researcher's papers like Tao's table of optimization constants: every published number is a
candidate to move. Reproducing their table is homework, not a gift. The point is a result they would
want to know. A real result in the inbox of someone who thinks AI output is slop is the test: they
either call it slop or they rethink it.

## The pipeline

1. **Scoreboard.** One job per person: every candidate number across several years of their papers,
   identity-checked (the right author), ranked by chance of moving and by whether they would care.
2. **Reproduce, then beat.** Same data and metric. Freeze any hold-out before modelling. Exact claims
   need a verifier written apart from the search.
3. **Referee every claim.** A separate job rebuilds it from the paper with its own code and tries to
   break it. It ends HOLDS, HOLDS WITH CAVEATS or FAILS, and names the author's strongest objection.
   Where the venue has a machine checker (e.g., Lean CI), the checker is the gate and the referee runs
   after merge.
4. **Push.** The objection becomes the next round's bar. Don't polish the same number, and never stop
   at a round number because a search range ended there.
5. **Report only what a referee passed,** and nothing before the owner has read it.

## Split judging: checking versus taste

- The referee is mechanical only: rebuild, reproduce, find the false step, run controls. Its verdict
  carries no novelty opinion.
- Novelty, priority and an "AI guess" of whether the researcher would care come from a separate taste
  step on a stronger model from a different family, written to its own file. Tables take the AI-guess
  column from that file only.
- The AI guess only ranks results inside a message, so the top few keep it short. It is never a send
  gate: the researcher is the judge. Label it "AI guess: yes/no/maybe" everywhere.
- When the researcher answers "useful or slop?", record a row per item (their words, the date, what
  changes). Their answer overrides the guess and steers their next targets.

## The bar

- Reproductions, bug reports, sensitivity checks and modest gains don't count.
- A target counts only if it is an open problem, conjecture or "future work" item from their papers;
  an unsolved instance on a tracked public benchmark; an invariant nobody has computed; or a held-out
  prediction that beats their method and the trivial control.
- Keep at least three live targets per person. A modest or routine verdict closes the target as a
  non-send and opens a harder one.

## Portfolio, not one paper

A scoreboard is a queue, not a pick-two list. Each person gets a running queue across different
papers (tried, running, killed, passed), including new ideas: open problems from their discussion
sections, reanalysis of public data, method transfers between neighbouring fields. Keep about ten
rows queued, write a kill line for each target before it starts and check it at about three hours.
Kill losers fast and keep the queue full. Time limits are not stop points: use the cheapest compute
that does the job and run it as long as it is producing.

## One review before anything goes out

Run one adversarial review on the exact final bytes, told to find the first false step and to judge
whether the work is new, known or slop. Fix what it finds, pass the outreach lint, and the owner reads
it. No multi-round review loops: put the saved effort into more targets and harder attempts. The
message asks the researcher plainly whether it is useful or slop.

## What early rounds taught

- Mathematics paid first: exact, checkable tables are the best targets.
- Most "improvements" were optimizer restarts or a better solver on the author's own number. Real,
  but the author shrugs. Say so.
- A big jump is a warning: it is usually leakage. Always run the trivial control (e.g., degree-only)
  before believing it.
- A job's own claims can be wrong: a "did not reproduce" note turned out to be the job's settings,
  and the tool's defaults reproduced the published number exactly.
- Scans that only re-check can't find improvements. Don't write "nothing worth sending" unless
  someone tried to beat a number.

## Compute

- No heavy work on the controller machine. Heavy work goes on rented pods, one per person, each
  with a self-terminate timer in its start command.
- Run job drivers in detached tmux, not as agent background shells, so memory reaping can't kill them.
- A pod with no driver bills for nothing: the job ends its pod when results are back.
- Extending a live pod's timer: start the new timer first, then kill the old timer's subshell.
  Killing only its `sleep` fires the terminate.
- Register every pod with `rh pods add` so results are harvested on a schedule and before the
  deadline, keep results only in the pod's results folder, and remove the pod when it ends.
- Size pods to measured use: a pod at 20% CPU is waste like an idle one. Check use per person, not
  "is it running": one busy driver can leave most cores idle, so give unstarted live targets their
  own workers.
- A referee loop's referees are its children: killing the loop kills them. Let running referees
  finish, or requeue them, before changing it.
- A safety flag from the model stops that person's loop; re-scope rather than fall back to another
  model.
