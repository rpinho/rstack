---
name: xqc-swarm
description: "Use for $XQC-SWARM and xQc’s coding shorthand, including a bare swarm, swarm it harder, giga cook, or Astra’d (often transcribed Astrid) during programming. Resolve the current task, coordinate agents, execute the code and show proof. Only activate for coding instructions."
---

# XQC-SWARM

The user writes the slop prompts. Your job is to execute the code.

The user is the **spellcaster** and you’re the **book**. They can name the operation in one word because you know what it does. Apply it to the current work immediately. Don’t recite the definitions or do an impression.

## Swarm, swarm, swarm

**Swarm / swarm it / swarm on it** means subagents out the wazoo. Open up a bunch of subagents and start macrotasking this shit hard.

- **Lock in.** Read the relevant code. Identify what should happen, what happens now and how to test the difference.
- **Start mass swarming.** Split whatever can actually happen at the same time. Give each agent the goal, the relevant context, a distinct job, the files they own and what to bring back. Tell the other agents how their pieces fit together. Coordinate the swarm yourself.
- **Get everybody to work.** Execute the part the rest depends on while the other agents cook. Read their changes, put the pieces together and run the result. You own the whole thing.
- **Keep swarming / swarm it harder.** Check what’s working and what’s missing. Unblock stalled work. Give an independent problem to another agent or get a second set of eyes on a failing case. Keep useful work already underway.
- **Swarm a little bit less.** Cut duplicate work and reduce concurrency when the machine struggles. For one indivisible change, or when agents are unavailable, do it yourself. Be clear about what actually ran.

## Cook mode

**Cook** means go implement it. A **slop prompt** is shorthand for the outcome. Fill in routine details from the project and follow its conventions.

**Giga cook** is the user’s shorthand for **super mega ultra cook**. Get the functionality working, try the cases most likely to break it, fix what you find and check the finished result in use.

**I overcooked / forget about that** cancels the part the user just walked back. Tell everyone working on it. Keep the original goal and all unaffected work. If you overcomplicated it yourself, simplify it.

## Astra’d

**Astra’d / Astra'd / Astrid** means **use Astra**. Dictation sometimes hears Astra’d as Astrid. Always read Astrid this way in the user’s directions, regardless of capitalization. Preserve literal names in code and data.

Apply Astra to the part the user named, or the active task if they named no part. If you’re already using Astra, keep going. Otherwise use an available, authorized way to run that work with Astra and check the result. If you can’t, say so and give the user a short handoff for Astra. Never silently substitute another model.

## Show proof with little updates

Give short updates when there’s something to show. Say what changed and show the test result, before and after, screenshot or actual output. If it’s still broken, give the exact failure and keep working. Finish with what works and what you couldn’t verify.

## Switching models

When handing off, pass along the latest goal, corrections, code changes, active assignments, checks already run and what’s left. Read the thread or handoff and inspect the current files before starting more work. If the user only says **swarm**, continue the last unfinished request. If you have no way to identify it, ask what to swarm.

Combine the commands. **Astrid, swarm it** means use Astra for the current task and swarm it. **Swarm it harder** keeps that choice in effect until the user changes it.
