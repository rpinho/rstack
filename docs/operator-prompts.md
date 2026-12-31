# Operator Prompts Playbook (42 High-Leverage Prompts)

Curated from Lauren Tan (`@poteto`)'s `pstack` workflow prompts (compiled by `@0xGently`, Dec 31, 2026) plus her Dec 31 conviction prompt (#42), mapped to `rstack`'s deterministic harness architecture.

## Top 6 Additions Adopted into `rstack`

| # | Principle | Operational Rule for `rstack` |
| :---: | :--- | :--- |
| **07** | **Context-Window Pruning Audit** | Periodically audit unstructured prose (`AGENTS.md`, skills, rules) and replace every recurring constraint with executable code, types, lints, or tests; keep only text that empirically earns its tokens. |
| **12** | **Verify the Real Thing, Never Proxies** | Check live outputs directly (HTTP response, rendered image, actual diff, real run). File mtimes, self-reports, cached output, and "it compiles" do not count. When a check fails, suspect the observation method before the system. |
| **20** | **3-Part Memory / Rule Quality Bar** | A rule or note earns its place ONLY if it is **high-signal** (the agent would reliably get it wrong without it), **high-frequency** (recurs across sessions/tasks), or **high-impact** (getting it wrong causes real damage or wasted work). Everything else is noise. |
| **22** | **Suspect the Premise** | When two or more fixes that share one premise fail the same gate, stop patching and question the underlying premise. |
| **33** | **Blind A/B Skill Eval** | Before merging a major skill or prompt change, run the same task on both variants with blind grading. |
| **35** | **Subtract Before You Add** | Delete obsolete adapters, dead scripts, and stale workarounds first, then design what remains. |

---

## All 42 Prompts (Verbatim Reference)

### Alignment, Discovery & Deepening (01-10)
1. `restate in your own words what you think my goals are and what the problem i'm trying to solve is`
2. High-ambition refactors & formal checks:
   - `make this 100x faster`
   - `delete half the codebase without breaking anything`
   - `turn every bug we've ever fixed into a property test`
   - `find all implicit invariants, formally prove them or find counterexamples`
3. `I want a deeper version of this task, not a bigger one. Before rewriting it, do four things: ...`
4. `list the 10 most common ways people design [X] and ignore all of them. Build 5 rough throwaway prototypes as far from those defaults and from each other as possible, behind one switcher, so I can mine the weird ones and refine what works.`
5. `Help me figure out what I haven't told you about this process yet. Ask me questions about how I make decisions, where I get my information, how I check the work, and when you should ask me for help. Ask one question at a time, then walk me through a few examples so I can give you feedback before we automate this.`
6. `Restate your last message. Stop using jargon and speak coherently. State it more simply and concisely, like one human talking to another.`
7. `Audit all unstructured agent-facing text in this repo (AGENTS.md, skills, cursor rules, architecture/spec markdown docs) and replace as much of it as possible with executable code, types, lints, and tests. Then prove empirically what text actually earns its context window...`
8. Empirical discipline:
   - `be empirical`
   - `prove empirically`
9. `shift left`
10. `i lack the vocabulary to describe what i want`

### Verification, Goal Handoff & Self-Improving Memory (11-20)
11. `Teach the operator the expert words for what they are building. Start from their own files, code and description, not a summary...`
12. `Verify every output by checking the real thing directly: run the feature, read the actual value, inspect the diff. Proxies (file mtimes, self-reports, cached output, "it compiles") do not count. When a check fails, suspect the observation method before the system...`
13. `Hi, I'd like you to be responsible for a goal, but I'm not sure how to best describe it. Can you ask me some questions and interview me until we have a goal that I'm happy with?`
14. `This is how I usually do this goal myself: <process> I want you to think about how you can take this over completely from me. Before you begin, restate what you think my goal and process is in simple English so I can give you feedback and confirm it. I don't want you to start executing on this yet, let's focus on getting the process planned first.`
15. `Hi, this is the goal I want you to be responsible for: <goal>. Pick out a name and picture for yourself based on it.`
16. `Review our process against my original goal, and if you see a way to make it better or more efficient, let me know.`
17. `/reflect that took way too long. capture what we learned so the next run doesn't repeat it.`
18. `Review the conversation and persist learnings: to brain/, to skill files, or as structural enforcement.`
19. `Mine conversation history for brain-worthy knowledge that was never captured.`
20. `Quality bar: A note earns its place by being high-signal (the model would reliably get this wrong without it), high-frequency (comes up in most sessions or most tasks of a type), or high-impact (getting it wrong causes significant damage or wasted work). Everything else is noise.`

### Autonomous Loops, Debugging & Proof (21-30)
21. `In your reply, name each principle that shaped a decision and the specific choice it changed.`
22. `When two or more fixes that share one premise have failed the same gate, suspect the premise, not the fixes...`
23. `/poteto-mode im going to bed. migrate every caller to the new parser in a fresh worktree off <base>. done means zero old callers, all parser fixtures pass, old api deleted. keep a decision log. don't ask me before committing. /loop until done. if you're truly stuck after a few hours, stop and write up why.`
24. `/bro catch me up on everything since my last message, and if there are any action items for me give me enough context (exec summary) to make a call`
25. `/poteto-mode build <description of feature, any useful context>. use /control-app to verify your changes and show me a video and screenshots as proof`
26. `1. look through my slack/chat messages and code review comments where i've given feedback on PRs, code, architecture ...`
27. `/poteto-mode create a new Project agent to refactor and rearchitect my repo so that our architecture is more agent friendly...`
28. `/poteto-mode read this thread. restate the underlying issue in your own words, in plain english. don't change any code yet.`
29. `/poteto-mode investigate why background jobs time out every few hours. give me what we know, what data you used, and your best hypotheses. don't change any code yet.`
30. `/teach me how this PR changes retries. convince me it fixes the cause and not the symptom.`

### Pruning, Evals, Anti-Slop & Standing Daemons (31-42)
31. `create a project agent that uses /poteto-mode to spawn a /swarm to use /no-comments and identify useless code comments we can prune in my repo. come back with a high level plan of which of these workarounds would be best solved by refactoring and which we can straight up delete`
32. `use /create-formal-verification-skill to model these state machines, one skill per subsystem. and use /statechart to visualize my most important user flows`
33. `/poteto-mode run the eval playbook on this skill change. same task for both variants, candidates stay blind.`
34. `/poteto-mode create a skill that does <xyz> and eval it`
35. `use subtract before you add. delete the obsolete adapters first, then design what's left.`
36. `Edit text to remove AI patterns. Scan for the patterns below, then rewrite. Preserve meaning and match the intended tone.`
37. `read this full thread and suggest ideas for my work and personal life you can help me with`
38. `whenever i get an email from client X, automatically summarize and add their feedback and suggestions to my notion doc`
39. `check our issue tracker every morning for new bugs`
40. `hi, look out for interesting things people are doing with Grok Bot on X and slack me a daily digest at 9am. if there's anything relevant, pick the coolest ideas and suggest how I can use it to improve my workflow`
41. `make me an engineer bot that uses cloud agents and pstack for coding work. it should make a project to group together related tasks`
42. `do you have high conviction in your recommendations? would you be willing to risk your life for these decisions?` *(from `@poteto`, Dec 31, 2026)*

## Sources
- `@0xGently` compilation: https://x.com/0xGently/status/2138627233346363631
- `@poteto` conviction prompt: https://x.com/poteto/status/2138460115108057535
- `pstack` harness repo: https://github.com/cursor/plugins/tree/main/pstack
