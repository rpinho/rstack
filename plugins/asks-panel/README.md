# Asks Panel (MCP App Plugin)

Portable Asks side panel for Google Antigravity App, Codex Desktop, ChatGPT Desktop, and other MCP Apps-compatible hosts. It parses structured pending approvals ("asks") from assistant replies and renders them as one-click action buttons in a persistent side pane.

## Features

- **Standard asks:** `**🟣 Say "<phrase>"** → <short context>` renders a one-click send button.
- **Routed asks:** `**🟣 Say "<phrase>" → <target session>**` copies to clipboard and names the target session instead of auto-submitting into the wrong chat.
- **Multi-step safe:** `asks_push(..., { newTurn: false })` merges follow-up steps in the same turn without wiping earlier asks.
- **Persistent dismiss (`✕`):** Adds the phrase to a `dropped` set and sends `drop <phrase>` back to chat so it never resurfaces.
- **Latest + Earlier queues:** New turn asks appear under **Latest** (with `Send all (N)`), while unanswered prior asks rotate into **Earlier** (capped at 15).
- **Fast submit:** Chat sends clear the selected rows immediately. The panel suppresses repeat clicks and stale re-pushes of the same phrase for two minutes.
- **Prose replies:** Call `clear_asks` with resolved phrases, or omit `phrases` to clear all local asks. Routed asks stay available. Hosts with a prompt-submission hook can pass the submitted text to `asks_prompt_submitted` to match phrases automatically, including when followed immediately by a URL.

## Install

Copy or symlink this directory into your plugins folder and install dependencies:

```sh
cp -R plugins/asks-panel ~/.gemini/config/plugins/asks-panel
cd ~/.gemini/config/plugins/asks-panel
npm install
```

Enable the `asks-panel` plugin in Antigravity (or point your MCP Apps host at `server/index.mjs` with `--data-dir=<state-dir>`).

Note: `mcp_config.json` invokes `node` from `PATH`. If your host does not inherit your shell `PATH`, set `"command"` in your local copy to your Node binary path.

## Develop & Test

```sh
cd plugins/asks-panel
npm install
npm test
npm run build:ui
```

- `server/parser.mjs` & `server/parser.test.mjs`: Deterministic ask-line parser and unit tests.
- `server/index.mjs`: MCP stdio server serving `ui://asks/panel.html` (`text/html;profile=mcp-app`).
- `ui/panel.js` & `ui/build.mjs`: Bundles `@modelcontextprotocol/ext-apps` into single-file `ui/dist/panel.html`.
- `rules/AGENTS.md` & `skills/asks-panel/SKILL.md`: Agent contract and cross-harness usage guide.
