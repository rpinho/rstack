---
name: handoff
description: >-
  Write or update a same-machine handoff document that transfers ownership
  of this task to another agent session (Claude, Codex, Cursor, Conductor, Pi,
  or another session), which then owns it outright. Use when the user says
  "hand off" or "hand this off", wants a different agent or harness to continue
  the work, wants a long session's state saved for a later one, asks to update
  an existing handoff, or parks a session for an orchestrator.
---

# Handoff

If `~/.config/rstack/handoff.local.md` exists, read it first: it holds this machine's private additions and overrides and wins where it differs.

Write the document another agent session will read to take over this task. The
reader has none of your context: no memory, no transcript, no tool output. The
file has to stand on its own.

A handoff is a complete transfer of ownership, usually into a different harness.
The reader becomes the owner of the session's work. It is not a sub-agent, it
does not work for you, and you are not orchestrating it. Nothing comes back to
you: the reader works with the user directly from here on.

## Knowledge, not instructions

The document carries what you know, not orders for the reader.

- No guardrails or imperatives aimed at the reader: no "do not touch X",
  "check with me first", "report back", "stay within scope", "ask before
  merging". The new owner decides how to act, with the user.
- Record the user's decisions, preferences and rejections as facts, with the
  date and the reason when known: "The user rejected putting X back on Oct 14
  because Y", not "Do not put X back."
- The next step is the step as you saw it, offered as context, not a task
  assignment.

## Where the file lives and what it is called

- Location: `<workspace>/docs/handoffs/` (at the workspace root). When several workspaces
  share one machine, pick one shared handoffs directory that every local agent
  can read (some agents lack access to protected folders such as `~/Documents`)
  and keep orchestrator handoffs there. The takeover prompt uses
  the actual absolute handoff path. Asset references use absolute paths or name
  their original workspace explicitly when the handoff lives elsewhere.
- Layout: organized by project. One folder per project,
  one file per harness inside it: `docs/handoffs/<project>/<harness>.md`, for
  example `cli-cleanup/claude.md` or `api-refactor/codex.md`. A harness with more than
  one document for a project adds a suffix: `<harness>-<topic>.md`. The author
  is the harness writing the file, not the intended reader. One file never
  covers two projects: work on two projects gets two files in two folders.
  `<workspace>/docs/handoffs/README.md` lists the layout and, after a reorganization, maps
  old file names to their new paths.
- The `-to-<reader>` suffix is retired. Handoffs are self-contained and anyone
  reads them; only authorship matters. Never rename a pre-existing `-to-*` file;
  other sessions hold pointers to those names.
- The author owns the file. Never co-edit another agent's handoff. If you need
  to respond to one, write your own `<project>/<you>.md` and link to theirs.
- Living document: update the existing file in place. Do not create one file per
  update. Append new state, revise the "Start here" block, and keep the history
  at the bottom.
- Not committed to git. These are local working docs. Do not add them to a
  commit, a PR, or a repo doc index.
- First line under the title: `Last updated <UTC timestamp>`. Get the time from
  `date -u`; never guess it. Readers use this line and the file mtime to judge
  how stale the brief is.

## What never goes in a handoff

- Raw credentials, cookies, OAuth tokens, API keys, seed phrases, or anything
  from local secret files. Name the variable or the path where the reader can
  find it.
- Personal data about other people, including emails and chat user IDs.
- Unrelated conversation, full transcripts, or pasted tool output. Summarize and
  point at the file or query instead.
- Private notes from a personal knowledge base when there is any chance the doc
  is shared beyond the author.

## Required sections

Use [references/template.md](references/template.md). Every handoff carries these
eight sections in this order:

1. **Start here.** Opens with four lines: the workstream name, the goal in one
   sentence, **done when** (the check that proves the work is finished, for
   example "tests pass and the CLI prints the expected output"), and a
   **ledger line** an orchestrator can copy without reading further:
   `<workstream> | <status> | <owner or worker> | <PR/ticket/doc link> | next: <step> | waiting on the user: yes/no`.
   Then the current state and the last decision taken: what is published,
   merged, or live; exact paths; sizes or hashes where they matter. A reader who
   stops after this section should still know where things stand.
2. **What the user wanted and the decisions that stand.** Numbered facts about
   the user's goals, preferences and rejections, each with its date ("the user
   rejected em dashes", "the user chose main as the base on Oct 3"). Decisions
   that were reversed are noted as reversed, not deleted.
3. **Evidence and verification completed, with receipts.** File paths, commands
   or queries run, PR numbers and commit SHAs, check names and their results. A
   claim without a receipt is marked as unverified. End with **gotchas learned**:
   the traps that cost time (a flaky check, a misleading signal, a tool quirk),
   so the next owner does not pay for them again.
4. **Live state to re-verify first.** Git branch, worktree path, `git status`
   summary, hosted URLs, running processes. The reader checks these before
   changing anything.
5. **Next step as the author saw it, blockers, and open questions.** The
   concrete step you would have taken next; what is finished and what remains;
   blockers, and anything waiting on other people with whom it waits on and a
   check-back time; then the decisions that need the user and the questions
   that are still open, with who can answer them.
6. **Files and artifact map.** Every file the task touched or produced, with its
   role. Include generated images, reports, and draft messages.
7. **Pending communications.** Drafts not yet sent, approvals being held, review
   pings owed. State the exact destination and whether send authorization exists.
8. **History pointer.** Link older or superseded handoffs instead of restating
   them. One line per pointer.

## Writing the update

1. Run `date -u` and set the "Last updated" line.
2. If the file exists, read it fully before editing. Rewrite "Start here" so it
   describes the present, move the previous "Start here" into the history at the
   bottom, and revise the other sections in place.
3. Verify the live state you are writing down (`git status`, `git log -1`,
   `ls -la` on artifacts) rather than recalling it.
4. Re-read the finished file as the receiving session would: can it understand
   where things stand, find every file, and re-run every check without asking you
   anything? Remove any sentence that tells the reader what to do or not do and
   restate it as what the user decided or what you found.
5. End your turn by giving the user the prompt for the other session, exactly in
   this form, with the absolute path:

   Tell your other agent:

   ```text
   Read /absolute/path/to/docs/handoffs/<project>/<harness>.md and take over from there. Tell me its next step, and wait for my answer only if that step is external or irreversible.
   ```

   One sentence, nothing else in the block.

## Parking a session for an orchestrator

When one orchestrator session takes over several parallel sessions, each of those
sessions writes its handoff and then stops: it does no further work after the
file is written. Parallel sessions often share a harness, so each one uses its
workstream name as the suffix (`<project>/<harness>-<workstream>.md`). If another
file already holds that name for a different workstream, the suffix gets a
short distinguishing suffix (the ticket ID, or the first characters of the
session ID); an existing file is updated only when it is this workstream's own
handoff.

The orchestrator reads the handoff files, never the raw transcripts. The ledger
line and "done when" let it relaunch the workstream as a worker, or turn a
workstream that only waits on other people into a ledger entry with its
check-back time instead of an open session.

End a parking turn with the absolute path of the handoff and the line "This
session is parked; close it when ready." in place of the takeover prompt.

## Consolidation rule

When a handoff grows past roughly 40 KB, or when its body mixes superseded states
with current ones so that a reader cannot tell which is live, consolidate:

- write a fresh "Start here" and trim every section to the present state;
- move the accumulated history to
  `<project>/history/<harness>-through-<YYYY-MM-DD>.md`;
- leave a single pointer to that history file in section 8.

The live file stays small and current. The history file is never edited again.

## Reading a handoff

The receiving session now owns the work. Its first move is to tell the user the
handoff's next step. What it does next depends on that step:

- **External or irreversible** (sending, publishing, pushing, buying, deleting,
  or changing something other people use): ask whether the user still wants it
  ("The handoff's next step was X. Do you still want me to do that?") and wait
  for the answer.
- **Anything else**, such as local read-only checks or research: start, without
  waiting for an answer. Stop and ask when the work reaches an external or
  irreversible step.

If the handoff leaves it unsure what to do, it asks the user an open question
instead of guessing.

It starts from the live checkout, not from the brief's claims. Before changing
anything, it:

- reports the handoff's age to the user (file mtime and the "Last updated" line
  against `date -u` now);
- re-verifies every item in section 4 against the working tree, branches, and
  hosted URLs, and reports any drift;
- treats section 3 receipts as things to re-check when they gate its next step,
  not as settled fact.
