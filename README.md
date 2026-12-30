![rstack: the stack for AI research agents](assets/banner.jpg)

# rstack

**The stack I run AI research agents on: the map, the principles, and the machinery, in one place.**

New to coding agents? Install the plugin and type `/onboard`.

Looking for the clinical-trial and literature auditing pipeline? See the [Open-Science Audit Factory](docs/open-science-audit-factory.md) and published studies in [rpinho/science](https://github.com/rpinho/science).

## Pointing AI agents at public data?

rstack is the harness I run research agents on, where one agent searches, a separate one referees, and a result is reported only after an independent check. I think with public data this is mostly a data problem, not a modelling one.

What it gives you that a plain agent loop doesn't:

- **A blind CLEAN_ROOM referee.** A second agent, on a different model, gets only the claim and the raw public data and checks it again with its own scripts. It does not get the code, the notes or the reasoning of the agent that found it. Run it under [`clean-room`](rstack/tools/clean-room), an empty identity with none of your context. Its verdict has to answer four questions, each with the file, command or count it checked: `CONTROLS`, `CONTRADICTING`, `LABELS` and `CLEAN_ROOM` (was the key step recomputed from the raw inputs alone?). A bare "no" is refused. [Referee prompt](harness/templates/paper_referee.md), [rubric](harness/verdict_rubric.py).
- **Frozen criteria with positive controls.** `rh lane new` writes the problem, metric, test and pass bar to `LANE.json` before the first result, and lint fails if they change later. A changed assumption is a new lane. The test includes known objects the search has to find again blind: [planet-hunt](https://github.com/rpinho/planet-hunt) re-found 48 of 60 known TESS planet candidates (TOIs) used as controls, and the Gaia quintuple had 0 false positives in 500 quasar nulls.
- **Credit and prior-art checks.** `rh lane new` searches GitHub, papers (OpenAlex, Semantic Scholar, Europe PMC, arXiv, Crossref) and leaderboards and writes what it finds to `OVERLAP.json`. A result needs a [prior-art receipt](docs/prior-art.md), and `rh publish-lint` checks credit before anything goes out. This one came from a real miss: three of four candidate reports from one lane had already been published by other people. The star systems were also crossmatched against other people's Skydex findings.
- **A route to a citable result.** The [science-publish](skills/science-publish/SKILL.md) skill goes blind referee ACCEPT, then [`release-check`](rstack/tools/release-check) on the exported tree and [`egress-gate`](rstack/tools/egress-gate) scan, then a Zenodo deposit with a version and concept DOI, your ORCID on the record and a truthful AI disclosure. Mine reads: "AI agents under my direction prepared the analysis, certificate, second verifier, referee passes and text; I have not checked them line by line." Status stays one of candidate, unrefereed, independently checked or expert-reviewed.
- **A 3-agent Blue Team vs. Red Team Court.** Before publishing any refutation or "overstated" claim against another lab or paper, three separate agents run: a Blue Team (Author's Defense Counsel) trying to break the criticism, a Red Team saving every decisive number as a permanent non-prose artifact under `results/`, and a cross-model Final Arbiter ruling whether the criticism survives, softens, or withdraws. Enforced in code by [`criticism-trace-gate.py`](rstack/tools/criticism-trace-gate.py).
- **A map of the layers.** When a rule keeps breaking it moves up a layer, from prose to a check that refuses. [The layer map](#the-layers-and-what-lives-here) is below.

### What I found with it this month

All of these are candidates from public data, unrefereed by a human expert. The referee is an AI.

| Repo | What |
|---|---|
| [claude-conjectures](https://github.com/rpinho/claude-conjectures) | Raw-data verification hub and [interactive explorer](https://rpinho.github.io/claude-conjectures/) for Anthropic's 270 Claude Conjectures in molecular biology — including CRO wet-lab economics, Blue/Red Court verdicts, and an 8-species chelicerate trans-splicing extension (`c/297`, 144 inter-chromosomal BTB–ZF junctions across 160M reads extending into deer tick *Ixodes scapularis*). |
| [claude-crypto-notes](https://github.com/rpinho/claude-crypto-notes) | Independent Lean 4 kernel replay & claim audit of `anthropics/crypto-notes` plus 5 original zero-`sorry` protocol formalizations (Ethereum Casper FFG, Solana Tower BFT, Starknet FRI, Hyperliquid HotStuff, Monero RingCT). |
| [rct-arithmetic-consistency-audit-2026](https://github.com/rpinho/rct-arithmetic-consistency-audit-2026) | Audited 31,545 recent clinical trials and 994 *Nature* Portfolio Excel workbooks for arithmetic and data-duplication errors; 0 false flags in 10k simulations and 3-model blind audit. |
| [planet-hunt](https://github.com/rpinho/planet-hunt) | Two five-star systems and a dark-companion candidate in Gaia DR4, plus two NASA TESS Director's Discretionary Time (DDT) 2-minute cadence exoplanet approvals (`TIC 106734003` Sector 113 & `TIC 205067995` Sector 118). |
| [exotic-star-multiples-2026](https://github.com/rpinho/exotic-star-multiples-2026) | 18 hidden multi-star systems in ESA Gaia DR4, including a six-to-eight-star system (PM J10251-3245) 184 light-years away. Blind referee ACCEPT, [DOI 10.5281/zenodo.25075218](https://doi.org/10.5281/zenodo.25075218). |
| [eso-planet-eating-twins-2026](https://github.com/rpinho/eso-planet-eating-twins-2026) | ESO archive spectra of the wide twin stars TYC 6068-1392-1 / TYC 6068-1401-1: a +0.11 dex per 1000 K refractory-element gradient between the two, 0 of 54 nulls as strong. |
| [spherex-hephaistos](https://github.com/rpinho/spherex-hephaistos) | NASA SPHEREx and 293 archive queries on the Project Hephaistos Dyson-sphere candidates: candidate B is an AGN, candidate F is still unresolved. |
| [mh370](https://github.com/rpinho/mh370) & [aliens](https://github.com/rpinho/aliens) | Open-science hub repos indexing blind null controls, self-falsifications, and reproducible seabed sonar / technosignature audits. |

They are also on Skydex: [skydex.org/u/rpinho](https://skydex.org/u/rpinho).

### Quickstart (5 minutes, no API key)

Python 3.9 or later. Nothing here calls a model or spends money; step 2 searches public paper indexes.

```sh
git clone https://github.com/rpinho/rstack && cd rstack
scripts/bootstrap.sh && . .venv/bin/activate

# 1. a toy lane, end to end, offline
python3 examples/toy_demo.py --root .runtime/toy

# 2. freeze your own problem before the first result (also runs the prior-art search)
python3 harness/rh.py --root .runtime lane new gaia-multiples \
  --problem "Find uncataloged 5+ star systems in Gaia DR4" \
  --metric "candidates that pass every vetting cut" \
  --dev-set "known multiples from the catalog, found again blind as positive controls" \
  --hidden-test "a sky region not looked at while tuning" \
  --split-reason "tune on known systems, judge on new sky" \
  --sealed-set-id region-b --split source \
  --submission-rules "Zenodo DOI after a blind referee ACCEPT" \
  --deadline-days 14 --submissions 1 \
  --test "find every positive control again, 0 false positives on quasar nulls" \
  --bar "at least one candidate a blind referee accepts"
python3 harness/rh.py --root .runtime lint gaia-multiples
cat .runtime/lanes/gaia-multiples/OVERLAP.json      # who already worked on this

# 3. watch the referee rubric refuse a pass with no evidence
python3 harness/tools/lane-yield/log_result.py --new-ledger \
  --ledger .runtime/lanes/gaia-multiples/RESULTS.jsonl \
  --new yes --kind value --what "5-star system" --link doi:10.5281/zenodo.1 \
  --referee HOLDS --verdict "CONTROLS: no. CONTRADICTING: no. LABELS: no. CLEAN_ROOM: no."

# 4. scan before anything leaves your machine
rstack/tools/egress-gate scan .runtime
```

Step 3 exits 2 with four `RUBRIC_UNSUPPORTED` lines. That is the point. Then open the repo in Claude Code or Codex and have it read [AGENTS.md](AGENTS.md). Running real workers needs your own login; see [the harness quickstart](harness/README.md#quickstart).

Can you point your agents at this? I just want to see if it works. [Issues](https://github.com/rpinho/rstack/issues) are open.

## Rule #0: rstack's goal is to delete itself

> "We should have a process, which is to remove process... rstack should not be trying to survive. rstack should be trying to kill itself." (Ricardo, 11-21)

rstack is like an NGO whose goal is to solve the problem and close. The model is actually smarter than the harness, and each new model release closes more of the gap. So the default answer to a new hook, gate, lint, skill or launcher step is no. Before picking a layer from poteto's hierarchy (architecture > compiler > CI/lint > bot rules > prose), check level 0: can the model just decide? Knowledge stays (the wiki, the lessons) and process goes. The hard lines below are exempt.

- Every gate in [rstack/gates.json](rstack/gates.json) has `added`, `why` and `sunset`. `harness_blocks.py sunset --days 14` lists the ones that changed no outcome in 14 days.
- A weekly [net-deletion](rstack/tools/net-deletion) line says whether rstack shrank: lines, hooks, skills, memories and gates removed against added.
- On each new model release, an [ablation pass](docs/ablation.md) turns every sunset gate off for a day of real work and keeps only what measurably hurt.
- First pass, [920fdbe](https://github.com/rpinho/rstack/commit/920fdbe): 7 hooks and 1,290 lines removed (net -141 with the sunset tools), gates 90 to 83. Principle: [rstack-deletes-itself](rstack/principles/rstack-deletes-itself.md).

Prior art: Georgios Konstantopoulos, [Effective Swarm Riding for Engineers](https://www.paradigm.xyz/writing/swarms) ("Each new model cycle obliterates customization over the last cycle, so less is more"); Lauren Tan ([@poteto](https://x.com/poteto)), the pstack v0.15.46 pruning and the enforcement hierarchy.

## Rule #1: the harness never gets in the way

> "Make sure the harness is not getting in our way. That should be rule number one of the harness or rstack." (Ricardo, 11-20)

Every gate, hook, lint, launcher check and grader fails open: it warns, logs, and the work continues. Only six hard lines may refuse: money, sign-ins and credentials, sends or posts in my name, permanent deletes, privacy/IP egress, and unsandboxed third-party code. A refusal names the fix.

- Each gate has a class in [rstack/gates.json](rstack/gates.json), and [gates_lint.py](rstack/tools/gates_lint.py) fails any gate without one.
- Every refusal and warning is one line in `harness-blocks.jsonl` ([harness_blocks.py](harness/harness_blocks.py)). A block that was later rerun, overridden or retracted counts as a harness bug in the daily report.
- [test_fail_open_gates.py](tests/test_fail_open_gates.py) runs each fail-open gate on real work input and on its own crash path. Principle: [harness-never-in-the-way](rstack/principles/harness-never-in-the-way.md).

**Install it in Claude Code, one line:**

```
/plugin install rstack --marketplace rpinho/rstack
```

Or in two steps, which works on older versions: `/plugin marketplace add rpinho/rstack`, then
`/plugin install rstack@rstack`. From a shell: `claude plugin marketplace add rpinho/rstack && claude plugin install rstack@rstack`.
The plugin gives you `/rstack:onboard`, the orchestrator and voice skills, and the guard hooks in
[`rstack/hooks/`](rstack/hooks/README.md) (each refuses with a reason; none sends anything anywhere). The
research harness itself is a clone and an install script, below.

**Skills in every harness.** The skills live in [`skills/`](skills/). From a clone,
`python3 scripts/install-skills.py` symlinks them into `~/.claude/skills` (Claude Code, which Cursor
also reads), `~/.codex/skills` or `~/.agents/skills` (Codex), and Antigravity's
`~/.gemini/config/plugins/rstack-harness/skills/` when that plugin is installed, skipping any name
already in `~/.gemini/config/skills` so nothing loads twice. Because they are links, a `git pull`
updates every harness. Keep your own private skills in `~/.config/rstack/skills` (or set
`RSTACK_PRIVATE_SKILLS`); the script links those too, and a private skill with the same name replaces
the public one. It never replaces anything that isn't already a link to one of these folders.
Skill names listed in `~/.config/rstack/skills-exclude.txt` are not installed. `--dry-run` shows what would change.

**New to coding agents?** You will not trust the AI from day one, so you have to start small. At first it does stuff bad, and then it starts doing stuff better, and your trust meter goes up. rstack is the harness I built over time around how I work: text files, Python scripts, shell scripts and hooks, with a yes or no gate for a lot of stuff that I do. They're not perfect, but you teach the AI how to catch itself. Most of this repo is more than you need. Install the plugin, or clone the repo and run `claude` in it, and
type `/onboard` (`/rstack:onboard` from the plugin). It asks whether you're a beginner, intermediate or advanced, checks that with three
questions, and walks you through the part that fits: [beginner](docs/onboarding/beginner.md),
[intermediate](docs/onboarding/intermediate.md), [advanced](docs/onboarding/advanced.md).

Agents that do real work accumulate machinery. Guards, schedulers, linters, memory, publishing
steps. The failure mode is not ignorance; it is changing the wrong part of the
system: adding a note when what was needed was an automatic check, editing an installed copy when
the source is a repository, writing a rule in prose when the same sentence could be a program that
refuses. rstack says which layer is responsible for a problem, and keeps an honest account of which
rules have something enforcing them and which are still only prose.

It has produced real results, and the short list is near the bottom.

How it works, what it found and what still doesn't work, with a source for every number: [PAPER.md](PAPER.md).

Named after, and owed to, **pstack**, which is where the idea of a single stack-wide entry point
came from.

## The layers, and what lives here

| Layer | What it owns |
|---|---|
| Orchestration | one conductor, many workers; a wake is a deliberate decision, not a side effect |
| Guards | a guard refuses rather than crashes, and ships with the test that proves it |
| Outbound communication | linted before it leaves, approved as the exact bytes that will be sent |
| The work itself | frozen tests, independent scoring, a yield check, baselines you can run |
| Publishing and egress | nothing leaves unscanned; an agent whose output leaves has an empty identity |
| Memory | a worktree per session, then land; one fact per file, with an index |
| Scheduled jobs | wait on an event instead of polling; heavy compute goes elsewhere |
| Session mechanics | context limits and written handoffs instead of silent compaction |

Three parts of that live in this repository. Until recently they were three repositories.

- **[`harness/`](harness/README.md)**: bounded agents on open research problems. It lets you fix
  the test and the pass mark before the first result, keep final scoring away from the agent doing the searching,
  make reviewers answer a set list of questions with evidence, stop a line of work that spends
  without finding anything, and require a published result to be reproduced by a command before it
  counts as a baseline. Several checks are opt-in and the isolation is yours to supply, not the
  harness's to create; [its Limits section](harness/README.md#limits) says which.
  A lane can require a [Claude Science](https://support.claude.com/en/articles/16563838-get-started-with-claude-science)
  review before a result counts (`claude_science_required`), and [`harness/cs.py`](harness/CLAUDE_SCIENCE.md)
  drives Claude Science from the command line so agents can send it proofs, certificates and plans to referee.
- **[`kb/`](kb/README.md)**: a file-based knowledge base an agent maintains over years. Each session
  works in its own copy of the repository and merges when it is done, so two agents never fight over
  the same file. The memory is the filesystem, not a context window.
- **[`SKILL.md`](SKILL.md)** and **[`rstack/`](rstack/)**: the map itself. The layer manifest, the
  principles, and two scripts: `inventory.py` lists what exists, and `coverage.py` checks the map
  and the enforcement claims in it.
- **[`rstack/hooks/`](rstack/hooks/README.md)** and **[`rstack/tools/`](rstack/tools/README.md)**:
  the guards and tools themselves, made generic. Seven hooks that refuse rather than crash, an
  event waiter that replaces polling, a relay that wakes the conductor only for decisions, an
  egress scan, a clean-identity runner and a lint for the files every session rereads. Each ships
  with the test that proves it refuses what it should. None ships a term list; you supply yours.

**[`rstack/STACK.md`](rstack/STACK.md) is the system they came from**, counted on 13 November 2026:
503 items across 25 hooks, 80 launch agents, 23 lints, 19 skills and 348 memory rules, every one
mapped to a layer. 131 of the 356 rules have something enforcing them; 225 are still prose, and
the page lists the ones broken most. It also goes through the main hooks and scheduled jobs with the
failure that made each necessary.

![When a rule keeps breaking, move it up: architecture, then compiler and tests, then CI and lint, then bot rules, then prose](assets/rule-ladder.png)

When a rule keeps breaking, it moves up a rung, after poteto's hierarchy. See
[architecture, not prose](rstack/principles/architecture-not-prose.md).

## Using it

Point a coding agent at [`SKILL.md`](SKILL.md); that is the entry point and it explains how to route
a task to a layer. Run `python3 rstack/coverage.py --config rstack/layers.skills.json` from the
repository root to check the bundled skills. Each skill has an explicit rule in that file.
When adding or renaming a skill, update its rule and the relevant private installation maps.

For a map of your own setup, start from the synthetic example below. Keep the resulting
manifest private because it names your jobs, notes and rules.

```sh
python3 rstack/coverage.py  --config rstack/layers.example.json   # see it work on the example
cp rstack/layers.example.json layers.json                         # then edit `sources` and `layers`
python3 rstack/inventory.py --config layers.json                  # what exists, names only
python3 rstack/coverage.py  --config layers.json                  # mapped? enforced? FAILs if not
python3 rstack/coverage.py  --config layers.json --top 10          # the prose-to-checks queue
```

With the synthetic example, `coverage.py` exits 1 with exactly one failure, an example guard that no rule claims.
That failure is the tool doing its job on the example configuration. It also
refuses a catch-all rule, a rule that matches nothing, and a rule pointing at an enforcer that does
not exist, because each of those is how a map starts lying.

`inventory.py` reads disk and has no opinions. `coverage.py` has all of them. Keeping those apart is
deliberate: a map written by the same pass that grades it cannot be checked.

## The principles

One file each in [`rstack/principles/`](rstack/principles/), with the evidence behind it and the
mechanism that enforces it, or an admission that there isn't one.

- [**Results, not activity**](rstack/principles/results-not-activity.md): every easy check measures
  activity instead. One line of work ran 38 workers for two days, wrote 528 claims, had its reviewer pass
  98% of them, and produced nothing worth sending, with every check green.
- [**The producer never grades itself**](rstack/principles/the-producer-never-grades-itself.md): a
  search that can see the scorer optimises the scorer.
- [**Prior art first, and run it**](rstack/principles/prior-art-first.md): reproduce the published
  number with a command; do not quote it. Three of four candidate reports from one lane had already
  been published by other people.
- [**Every deletion is reversible**](rstack/principles/reversible-deletes.md): trash, not delete;
  verify a copy exists before removing anything you did not just create.
- [**Architecture, not prose**](rstack/principles/architecture-not-prose.md): when a rule is broken
  twice, build a mechanism, not a firmer sentence.
- [**rstack deletes itself**](rstack/principles/rstack-deletes-itself.md): anything that is not a hard
  line stays only while it changes an outcome; [an ablation pass](docs/ablation.md) on each new model.
- [**Short asks to the human**](rstack/principles/short-asks.md): a question they can answer, where
  they actually read.
- [**The goal must not become process**](rstack/principles/goal-not-process.md): gates counted as
  progress. The word cap meant to prevent this got it wrong twice in one day.
- [**Build a guard only after a real failure that cost something**](rstack/principles/guards-need-a-real-failure.md)
 : not a hole someone could imagine using. This one names its own incident: a patch of mine that
  answered two things which had never happened.
- [**A guard must refuse, not crash**](rstack/principles/a-guard-must-refuse-not-crash.md): most
  hook systems block only on a specific exit code, so a guard that raises is no guard, and it fails
  silently. Five of twelve audited guards did exactly that.
- [**A session's context is a resource**](rstack/principles/context-is-a-resource.md): content that
  breaks a session, written into the files that session rereads, breaks it again on every start.
  Compaction does not help, because the summary is rebuilt from those same files.
- [**A failed read is never all clear**](rstack/principles/a-failed-read-is-not-all-clear.md): a
  watchdog that cannot read a source says so loudly. One read failed for eight hours and every lane
  read as fine.
- [**A failure that only reaches a log has not been reported**](rstack/principles/failures-must-reach-a-person.md):
  a step crashed every round for two days and only its log knew; engagement fell from 77 likes a day to 5.
  `job-health` puts failed jobs and stale outputs in front of the conductor.
- [**Degrade, never suppress**](rstack/principles/degrade-never-suppress.md): ship a flagged partial
  result, never nothing. Prose for now.
- [**Verify before a destructive claim**](rstack/principles/verify-before-destructive-claims.md):
  "unused" cites the check that showed it, or says it is an assumption.
- [**Close every loop**](rstack/principles/close-every-loop.md): name the consumer before building
  the producer, and measure a loop by what reached its end. Lane reports now cannot stop at the conductor.
- [**Reports outlive sessions**](rstack/principles/reports-outlive-sessions.md): a result is a file the
  sweep reads, not a message a live session was going to send.
- [**Refresh inputs before acting**](rstack/principles/refresh-inputs-before-acting.md): a snapshot older
  than a day, or than the last change to what it describes, is re-read from its source first.
- [**Revert first, then reorder**](rstack/principles/revert-first-then-reorder.md): after three forward
  fixes on one target, go back to what worked and run the proven path first. Prose for now.
- [**Autonomous subsystems refill themselves**](rstack/principles/autonomous-subsystems-refill-themselves.md):
  one alert when every automatic source is empty, never a routine ask. Prose here; the laptop checks it.
- [**Change direction after a dry streak**](rstack/principles/change-direction-after-a-dry-streak.md):
  three tries with nothing usable, then a different method and the dead end written down.
- [**Reciprocate**](rstack/principles/reciprocate.md): a reply mirrors the message it answers,
  in length, greeting, warmth, questions and language. The outreach lint checks each one.
- [**Instructions name only what exists**](rstack/principles/instructions-name-only-what-exists.md):
  agents follow a stale instruction file over the code about 90% of the time, so every path, link,
  command and option an instruction file names is resolved by a test.

The last two cost the most to learn. Read them before adding anything.

## What it has produced

All of it unrefereed by a human expert unless stated. Earlier November 2026 logs live in [harness/README.md](harness/README.md#what-it-has-produced-as-of-2026-11-06).

- **Computational biology & raw-data audits.** Verified and cataloged Anthropic's 270 Claude Conjectures with CRO wet-lab economics, Blue/Red Court verdicts, and an 8-species chelicerate trans-splicing extension (`c/297`, extending into deer tick *Ixodes scapularis*): [claude-conjectures](https://github.com/rpinho/claude-conjectures) ([interactive explorer](https://rpinho.github.io/claude-conjectures/)). Also audited 31,545 clinical trials and 994 *Nature* Portfolio Excel Source Data workbooks ([rct-arithmetic-consistency-audit-2026](https://github.com/rpinho/rct-arithmetic-consistency-audit-2026), [nature-sourcedata-consistency-audit-2026](https://github.com/rpinho/nature-sourcedata-consistency-audit-2026)).
- **Formal verification (Lean 4) & mathematics.** Independent Lean 4 kernel replay & audit of `anthropics/crypto-notes` plus 5 original zero-`sorry` protocol formalizations (Casper FFG, Tower BFT, Starknet FRI, Hyperliquid HotStuff, Monero RingCT) in [claude-crypto-notes](https://github.com/rpinho/claude-crypto-notes). Six extremal bounds merged into Terence Tao's [public table of constants](https://github.com/teorth/optimizationproblems) ([math-certificates](https://github.com/rpinho/math-certificates)).
- **Astronomy & exoplanets.** Two NASA TESS Director's Discretionary Time (DDT) 2-minute cadence approvals (`TIC 106734003` Sector 113 & `TIC 205067995` Sector 118), 18 hidden multi-star systems in ESA Gaia DR4 ([DOI 10.5281/zenodo.25075218](https://doi.org/10.5281/zenodo.25075218)), and ESO twin-star spectra ([planet-hunt](https://github.com/rpinho/planet-hunt), [exotic-star-multiples-2026](https://github.com/rpinho/exotic-star-multiples-2026), [eso-planet-eating-twins-2026](https://github.com/rpinho/eso-planet-eating-twins-2026)).
- **Coding theory.** Six linear codes over GF(5) and GF(9) above the previous lower bound, submitted to [codetables.de](https://www.codetables.de/).
- **Domain hubs.** [ai-biology](https://github.com/rpinho/ai-biology), [ai-physics](https://github.com/rpinho/ai-physics), [mh370](https://github.com/rpinho/mh370), and [aliens](https://github.com/rpinho/aliens) index ongoing scans, verified nulls, and refereed bug reports on open-source scientific software.
- **The negative results were the useful ones.** In two protein design challenges the structure prediction models' own confidence scores could not rank designs; in a cell biology challenge a local score ranked two candidates in the opposite order to the official scorer; and one-sided red-teaming overturned 4/4 initial "myth-bust" claims once we added a Blue Team Defense Counsel.

## References

rstack is not built from scratch. What each source gave it:

- Lauren Tan (@poteto), **pstack** — [github.com/cursor/plugins/tree/main/pstack](https://github.com/cursor/plugins/tree/main/pstack) and her guides to it ([post](https://x.com/poteto/status/2102050467505430555)): the single stack-wide entry point, and the instinct to make a rule a lint rule instead of prose. rstack is named after it.
- Lilian Weng, [Harness Engineering for Self-Improvement](https://lilianweng.github.io/posts/2026-07-04-harness/) (2026) — the field's literature review, and the open challenges the harness docs answer: negative results, weak evaluators, context lifecycle.
- Cynthia Dwork et al., [Generalization in Adaptive Data Analysis and Holdout Reuse](https://arxiv.org/abs/1506.02629) (2015) — why a reused holdout stops being evidence; the harness records a holdout disposition.
- Avrim Blum and Moritz Hardt, [The Ladder](https://arxiv.org/abs/1502.04585) (2015) — how repeated public feedback overfits a leaderboard.
- Google DeepMind, [AlphaEvolve](https://arxiv.org/abs/2506.13131) (2025) — related work on proposing programs and scoring them automatically.
- Owen Queen, Evan Gorrell and coauthors, **DiscoveryAgent** ([paper](https://arxiv.org/abs/2611.21950), [code](https://github.com/evangorrell/DiscoveryAgent-app), MIT) (2026) — the audit agent: `rh audit LANE "question"` answers questions about a lane's work from its own reports, code and evidence.
- Edwin B. Wilson (1927), [the score interval](https://doi.org/10.1080/01621459.1927.10502953) — the role ranker ranks on its lower endpoint, z = 1.96.
- Hugo Fernandes (2026-11-03) — the ten anti-overfitting practices mapped in [docs/overfitting.md](docs/overfitting.md).
- Comparable systems, as related work rather than inputs: [AI Scientist](https://sakana.ai/ai-scientist/), [aviary](https://github.com/Future-House/aviary), [ScienceAgentBench](https://github.com/OSU-NLP-Group/ScienceAgentBench), [MLE-bench](https://github.com/openai/mle-bench), [CORE-bench](https://github.com/siegelz/core-bench).
- The external tables its results were merged into: [Tao's table of optimization constants](https://github.com/teorth/optimizationproblems) and [codetables.de](https://www.codetables.de/).

[docs/credits.md](docs/credits.md) states at length what is and is not implemented here.

## License

[MIT](LICENSE). The design owes a debt to published work on holdout reuse and leaderboard
reliability; [sources and attribution](docs/credits.md) describe the relationship, and
[harness/README.md](harness/README.md#credit-and-license) credits the specific papers.
