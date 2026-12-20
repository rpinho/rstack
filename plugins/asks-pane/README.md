# asks-pane

**Is it a mod or a panel? Both.** The mod is the plugin code in this folder. What it draws is a pane: the panel
that sits beside the chat. So "the asks mod" and "the asks panel" are the same thing seen from two sides.

## What it does

- After each main-loop reply, it scans the reply for ask lines of the form

  ```
  **🟣 Say "<phrase>"** → <short context>
  ```

  (also accepts `:` or `->`, and inline routed asks like `**🟣 Say "<phrase>" → <target session>**`) and lists each one in a "🟣 Asks" pane as a button (the phrase) with its description under it.
- Two or more asks from the latest reply get a **Send all (N)** button on top.
- Clicking a button submits that phrase as if you typed it. Typing the phrase yourself (one per line is fine) clears
  it too.
- **✕** drops an ask: it leaves the list for good, and the session gets `drop <phrase>` so it stops re-listing it.
  Typing `drop <phrase>` does the same.
- Each new reply that carries asks replaces the list (an ask it leaves out is stale). A reply made of nothing but
  ask lines (a stop-hook correction) merges into the current list instead.
- Ask lines inside code fences or blockquotes are ignored. Older asks show under "Earlier".
- `/asks` reopens the pane if you closed it.

It pairs with `hooks/ask-format-guard.py` (in this handoff): a Stop hook that sends a reply back once if it contains
an ask that isn't in the bold 🟣 format, so every ask reaches the pane.

## Install

1. Copy this folder to `~/.claude/mods/asks-pane/`.
2. Add it to the plugin folders Claude Code loads at start, in `~/.claude/settings.json`:

   ```json
   "env": {
     "CLAUDE_CODE_PLUGIN_DIRS": "~/.claude/mods/asks-pane:~/.claude/mods/orchestrator"
   }
   ```

   (colon-separated; keep any folders already listed). For a one-off try: `claude --plugin-dir ~/.claude/mods/asks-pane`.
3. Start a new session. The pane opens by itself; `/asks` reopens it.
4. Teach the orchestrator session the format (a line in its CLAUDE.md or skill): every ask to the operator is one
   line `**🟣 Say "<phrase>"** → <short context>` (or `:`), and two or more asks also get `**🟣 Say "send all"**`.

Checks: `claude plugin validate ~/.claude/mods/asks-pane` and `claude plugin test ~/.claude/mods/asks-pane`.
`tsconfig.json` extends `.claude-plugin/types/tsconfig.json`, which the engine writes the first time it loads the
mod, so `tsc -p` works only after one load.

## Files

- `.claude-plugin/plugin.json`: manifest.
- `hooks/hooks.json`: points at the module.
- `hooks/register.tsx`: parsing, streaming, and pane interaction.
- `types/index.d.ts`: the pane and queue state.
- `tests/asks.test.tsx`: parser, turn, and interaction regression tests.

## The agent-side contract

`AGENTS.md` beside this file describes the shared ask line shape and when to retire an ask.
The pane only renders asks written
in that shape, so a session whose instructions do not carry the contract shows an empty pane even
though the mod is working. If the pane looks broken, check the session's own rules first.

## During a turn

Complete ask lines appear as the reply streams. Clicks while the model is busy wait in the pane
until the session has been idle for 500 ms. Use **Fill box** to edit or submit a queued phrase
manually, **✕ Cancel** to remove one queued click, or **Cancel all** to empty the queue.

The assistant can call `clear_asks` with an array of resolved phrases, matched case-insensitively.
Omitting the array clears all visible asks and queued clicks.
