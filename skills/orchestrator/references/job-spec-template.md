You asked: <the owner's ask, in their words>
I will: <what this job delivers>

Read <RULES path> first and follow it.

# <Job title> (time box: ~N h)

Working dir: <dir> (write only here). Budget: <cores> cores, nice 10. Do NOT <submit/push/post/contact>.

Before relaunching, count this job's processes with `pgrep -f JOBNAME | wc -l` only; never print process command lines (other sessions' commands would land in this log).

## Context
<What exists already, with paths and numbers. What failed before and why.>

## Tasks
1. PRIOR_ART.md: <what to search: leaderboards, repos sorted by recency, papers, community>.
2. Reproduce the best existing method or baseline exactly.
3. <The improvement or the work itself, with explicit acceptance criteria.>
4. Independent verification: <a separate script or checker, never the search code>.

## Deliverable
REPORT.md (opens with `Shipped: ...`, then headline + verification status, reproduction commands, sources checked, next steps), STATUS.md checkpoints, and a short final message: the result, its evidence, and what is still unverified.
