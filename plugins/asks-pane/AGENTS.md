# Asks Side Panel Contract

One contract, two implementations. `plugins/asks-panel` is the portable MCP App (Antigravity,
Codex, Cursor): the agent pushes asks with tool calls. `plugins/asks-pane` is the Claude Code mod:
it parses the reply itself, so no tool call is needed there. Everything below applies to both; the
lines marked *(MCP only)* have no equivalent in the mod.

When proposing concrete follow-up approvals or actions to the user:

- Format each ask line as: `**🟣 Say "<phrase>"** → <short context>` (or
  `**🟣 Say "<phrase>" → <target session>**` when it must be typed in a different session).
  Both implementations find asks by this exact shape; an ask written as prose reaches no panel.
- Offer **one** best action. A wall of buttons is a menu, not a recommendation.
- *(MCP only)* Call `asks_push` with the reply text (or structured `asks` array) so the **Asks**
  side panel updates with one-click buttons. Use `newTurn: false` when adding asks from a follow-up
  step within the same turn so prior asks from that turn are not wiped.
- **Never repeat an ask phrase after the user says `drop <phrase>`,** anywhere in the reply:
  neither as an ask line nor in prose. `drop <phrase>` is an exact instruction, not an ambiguous
  message; act on it without asking the user to confirm. The ✕ button sends it for them.
- **Prune superseded asks.** When the user overrules an earlier ask or completes one of several
  mutually exclusive choices, call `clear_asks` with the superseded phrases. The Claude Code mod
  also cancels matching queued clicks. The MCP App preserves routed asks.

## Editing watched plugins

With `CLAUDE_CODE_PLUGIN_DIR_WATCH=1`, stage multi-edit changes in a temporary file on the same
filesystem. Move the completed file into place with `mv` so the watcher reloads the whole file
atomically.
