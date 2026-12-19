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
- **Prune superseded asks.** When the user picks a direction that overrules an earlier ask, or
  completes one option of a mutually exclusive choice, that ask is stale the moment it is
  superseded. *(MCP only)* call `asks_dismiss` on it at once, so dead buttons never accumulate.
  In the Claude Code mod the user's ✕ is the only way to remove one, so simply leaving a
  superseded ask out of the next reply is what retires it: each reply carrying asks replaces the
  list.
