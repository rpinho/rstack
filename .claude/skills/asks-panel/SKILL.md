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
- Standard ask: `**🟣 Say "<phrase>"** → <short context>`
- Inline bolded destination / routed ask: `**🟣 Say "<phrase>" → <target session>**`
- Never repeat a dropped phrase anywhere in your reply (neither as an ask line nor in prose) after the user says `drop <phrase>`.
- Parser MUST ignore fenced code blocks (` ``` ` / `~~~`), blockquotes (`>`), and inline backtick spans (`` `...` ``) so examples never spawn buttons.

## 2. State Machine Invariants

1. **Multi-step turns:** Capture every model step in a turn (`asks_push(..., { newTurn: false })` on follow-up steps) so post-response validators never wipe asks from the main reply.
2. **Merge, don't wipe:** New turn asks appear under **Latest** (covered by `Send all (N)`); unanswered prior asks rotate into **Earlier** (capped at 15).
3. **Persistent dismiss (`✕`):** Dismissing a phrase adds it to `dropped` so re-listing it later never resurfaces it; clicking `✕` also sends `drop <phrase>` back to chat.
4. **Routed asks:** If an ask targets another session (e.g., `laptop session`, `another chat`), clicking copies the phrase to clipboard and shows a toast naming the target session — never auto-submits into the wrong chat, and `Send all` skips routed asks.
5. **Submit cleanup:** Clicking an ask or `Send all` immediately clears matching asks via `asks_complete` before submitting the text to chat.

## 3. Installed Plugin Location (Portable MCP App)

Installed at `~/.gemini/config/plugins/asks-panel/`:
- `plugin.json` & `mcp_config.json` (auto-discovered by Antigravity App; `${PLUGIN_DATA}/asks-state.json` persists state).
- `server/index.mjs` & `server/parser.mjs` — MCP stdio server serving `ui://asks/panel.html` (`text/html;profile=mcp-app`) with dual host metadata:
  - Antigravity App: `_meta["com.google.antigravity/ui"].entrypoints: [{ type: "aux_pane", title: "Asks" }, { type: "global", title: "Asks" }]`
  - Codex Desktop & ChatGPT Desktop: `_meta["openai/ui"].entrypoints: [{ type: "thread" }]`
- `ui/panel.js` & `ui/build.mjs` -> bundles `@modelcontextprotocol/ext-apps` into single-file `ui/dist/panel.html`.
- `rules/AGENTS.md` — concise agent rule for the ask-line format.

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
