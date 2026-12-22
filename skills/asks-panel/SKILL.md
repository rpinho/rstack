---
name: asks-panel
description: >-
  Cross-harness Asks side panel skill for Google Antigravity App, Codex Desktop,
  ChatGPT Desktop, Claude Code, and Cursor. Use when pushing pending approvals
  to the Asks side panel, maintaining the portable MCP App server, or porting
  the Asks panel pattern to another coding harness.
---

# Asks Side Panel (Cross-Harness Skill)

A persistent side panel beside an AI agent chat that extracts structured pending approvals/actions ("asks") from assistant replies and renders them as one-click buttons (`Send`, `Send all (N)`, `Earlier`, copy-only routed asks, and persistent dismiss `✕`).

## 1. Shared Ask-Line Contract

Use the exact same format across every harness:
- Standard ask: `**🟣 Say "<phrase>"** → <short context>` (parsers also accept `->` or `:`)
- Inline bolded destination / routed ask: `**🟣 Say "<phrase>" → <target session>**` (optional `— <extra context>`)
- Never repeat a dropped phrase anywhere in your reply (neither as an ask line nor in prose) after the user says `drop <phrase>`.
- Parser MUST ignore fenced code blocks (` ``` ` / `~~~`), blockquotes (`>`), and inline backtick spans (`` `...` ``) so examples never spawn buttons.

## 2. State Machine Invariants

1. **Live mid-turn push vs. post-turn hooks:** Harnesses with MCP App tool support push asks live mid-turn via `asks_push` (so the panel updates instantly without waiting for turn completion), while hook-based harnesses (such as Claude Code mods) parse asks on `turn.complete`.
2. **Multi-step turns:** Capture every model step in a turn (`asks_push(..., { newTurn: false })` on follow-up steps) so post-response validators never wipe asks from the main reply.
3. **Merge, don't wipe:** New turn asks appear under **Latest** (covered by `Send all (N)`); unanswered prior asks rotate into **Earlier** (capped at 15).
4. **Persistent dismiss (`✕`) & auto-pruning:** Dismissing a phrase adds it to `dropped` so re-listing it later never resurfaces it; clicking `✕` also sends `drop <phrase>` back to chat. When the user chooses a direction that supersedes earlier asks, immediately call `asks_dismiss` on those obsolete phrases so stale buttons never accumulate.
5. **Routed asks:** If an ask targets another session (e.g., `laptop session`, `another chat`), clicking copies the phrase to clipboard and shows a toast naming the target session — never auto-submits into the wrong chat, and `Send all` skips routed asks.
6. **Zero-lag submit cleanup:** Clicking an ask, `Send all`, or `✕` MUST clear the local panel state FIRST (`asks_complete` / `asks_dismiss`, or `update($, asks, ...)` in Claude Code) before submitting the text to chat, so buttons disappear immediately with zero perceived lag.

## 3. Portable MCP App Server Pattern (Antigravity, Codex, ChatGPT)

Standard layout under `~/.gemini/config/plugins/asks-panel/` (or any local plugin path):
- `plugin.json` & `mcp_config.json` — plugin manifest and MCP stdio server wiring (`${PLUGIN_DATA}/asks-state.json` persists state).
- `server/index.mjs` & `server/parser.mjs` — MCP stdio server exposing `open_asks`, `asks_push`, `asks_list`, `asks_dismiss`, `asks_complete` and serving `ui://asks/panel.html` (`text/html;profile=mcp-app`) with dual host metadata:
  - Antigravity App: `_meta["com.google.antigravity/ui"].entrypoints: [{ type: "aux_pane", title: "Asks" }, { type: "global", title: "Asks" }]`
  - Codex Desktop & ChatGPT Desktop: `_meta["openai/ui"].entrypoints: [{ type: "thread" }]`
- `ui/panel.js` & `ui/build.mjs` — bundles `@modelcontextprotocol/ext-apps` into a single-file `ui/dist/panel.html`.
- `rules/AGENTS.md` — concise agent rule enforcing the ask-line format, live `asks_push`, and auto-pruning via `asks_dismiss`.

### Rebuild & Test Commands
```bash
cd ~/.gemini/config/plugins/asks-panel
npm run build:ui
npm test
```

### Reload Server Live in Antigravity
```bash
curl -sf -H "Content-Type: application/json" \
  -H "x-codeium-csrf-token: ${ANTIGRAVITY_CSRF_TOKEN}" \
  -d '{"serverName": "asks-panel_asks"}' \
  "http://${ANTIGRAVITY_LS_ADDRESS:-localhost:5387}/exa.language_server_pb.LanguageServerService/RefreshMcpServers"
```

### Reuse in Codex Desktop / ChatGPT Desktop
Point the MCP client at the exact same server command (expanding `$HOME` to your home directory in JSON config):
```json
{
  "command": "$HOME/.local/bin/node",
  "args": ["$HOME/.gemini/config/plugins/asks-panel/server/index.mjs", "--data-dir=$HOME/.local/share/asks-panel"]
}
```

## 4. Claude Code `asks-pane` Mod Setup

For Claude Code (`~/.claude/mods/asks-pane/`):
- **Unified `ASK` regex (`~/.claude/mods/asks-pane/hooks/register.tsx`):** Match all three forms in one pattern — `**🟣 Say "phrase"**: desc`, `**🟣 Say "phrase"** → desc` (and `->`), and inline routed `**🟣 Say "phrase" → target**` (with optional `— extra`) — while skipping fenced code blocks, blockquotes, and inline backtick examples.
- **Fast-click ordering:** In both `say()` and `drop()` click handlers, call `void update($, asks, ...)` (and `dropped` for `drop`) and `$.ui.toast(...)` **before** `void $.prompt.submit({ text, asUser: true })`. Because `$.prompt.submit` waits for the session to go idle, updating UI state first removes the clicked button immediately.
- **Validate & test:**
  ```bash
  claude plugin validate ~/.claude/mods/asks-pane
  claude plugin test ~/.claude/mods/asks-pane
  ```
