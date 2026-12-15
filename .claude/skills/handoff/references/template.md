# Handoff template

Copy this into `docs/handoffs/<topic>-from-<author-harness>.md`. Replace every
angle-bracket placeholder. Delete a section's placeholder text, never the
section heading; an empty section with "none" tells the reader the state was
considered.

```markdown
# <Topic>: handoff from <author harness>

Last updated <YYYY-MM-DD HH:MM UTC, from `date -u`>

## 1. Start here

- Workstream: <short name>
- Goal: <one sentence>
- Done when: <the check that proves it is finished>
- Ledger line: `<workstream> | <status> | <owner or worker> | <PR/ticket/doc link> | next: <step> | waiting on the user: yes/no`

<Current state in two to six sentences. What is published, merged, or live.
Exact paths. Sizes or hashes where a reader needs to confirm identity.>

Last decision: <the most recent decision taken and by whom (user or agent).>

## 2. What the user wanted and the decisions that stand

1. <Original request, in one sentence.>
2. <Preference or decision that still applies, with its date and reason when known.>
3. <Rejection, as a dated fact: "The user rejected putting X back on <date> because <reason>.">
4. <Reversed decision, marked "(reversed on <date>: <reason>)".>

## 3. Evidence and verification completed, with receipts

| Claim | Receipt |
|---|---|
| <what was verified> | <file path, command or query, PR number, commit SHA, check name and result> |
| <unverified claim> | unverified: <why it could not be checked> |

Gotchas learned:
- <trap that cost time, and how to avoid it>

## 4. Live state to re-verify first

- Repo and worktree: `<absolute worktree path>` on branch `<branch>`
- `git status`: <clean, or the list of uncommitted paths>
- `git log -1`: `<sha> <subject>`
- Hosted URLs: <PR URL, shared page URL>
- Running processes or open sessions: <none, or what and where>

## 5. Next step as the author saw it, blockers, and open questions

Next step: <the step you would have taken next, with the command or edit.>

Finished: <what is done>. Remaining: <what is left>.

Blockers and waiting on others:
- <what> (waiting on: <role or team>; check back: <date or time>)

Decisions for the user:
- <decision needed, with the options as you saw them>

Open questions:
- <question> (answerable by: <user | owner | check X>)

## 6. Files and artifact map

| Path | Role |
|---|---|
| `<path>` | <what it is and whether it is final, draft, or generated> |

## 7. Pending communications

| Destination | Content | Status |
|---|---|---|
| <channel, PR, ticket, person by role> | <one-line summary or path to the draft> | <unsent; awaiting approval; approved to send; sent at <time>> |

## 8. History pointer

- <link to older or superseded handoff, one line on what it covered>
- <link to `<topic>-history-through-<YYYY-MM-DD>-from-<harness>.md` after a consolidation>
```

## Reconstructed briefs

When reconstructing a handoff from a session record instead of live context, add
this block directly under the "Last updated" line and mark every inferred item
as inferred:

```yaml
reconstructed_from_session_record: true
source_harness: <claude|codex|cursor|conductor|pi>
source_session: <local id or record path>
```
