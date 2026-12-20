#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
import {
  parseAsksFromText,
  createEmptyState,
  sanitizeState,
  mergeAsks,
  dismissAsk,
  clearAllAsks,
  clearLocalAsks,
  createPendingClicks,
  matchSubmittedAsks,
} from "./parser.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PLUGIN_ROOT = path.resolve(__dirname, "..");
const APP_URI = "ui://asks/panel.html";
const APP_MIME = "text/html;profile=mcp-app";
const pendingClicked = createPendingClicks();

// Parse --data-dir=... argument (from ${PLUGIN_DATA})
function getDataDir() {
  for (const arg of process.argv.slice(2)) {
    if (arg.startsWith("--data-dir=")) {
      const val = arg.slice("--data-dir=".length).trim();
      if (val) return val;
    }
  }
  return path.join(PLUGIN_ROOT, ".data");
}

const DATA_DIR = getDataDir();
const STATE_FILE = path.join(DATA_DIR, "asks-state.json");
const PANEL_HTML_PATH =
  process.env.ASKS_APP_HTML || path.join(PLUGIN_ROOT, "ui", "dist", "panel.html");

function loadState() {
  try {
    if (!fs.existsSync(STATE_FILE)) return createEmptyState();
    const raw = JSON.parse(fs.readFileSync(STATE_FILE, "utf8"));
    return sanitizeState(raw);
  } catch {
    return createEmptyState();
  }
}

function saveState(state) {
  fs.mkdirSync(DATA_DIR, { recursive: true });
  const tmp = `${STATE_FILE}.tmp.${process.pid}`;
  fs.writeFileSync(tmp, JSON.stringify(state, null, 2) + "\n", "utf8");
  fs.renameSync(tmp, STATE_FILE);
}

function formatPlainSummary(state) {
  const lines = [];
  if (state.current.length === 0 && state.earlier.length === 0) {
    return "No pending asks.";
  }
  if (state.current.length > 0) {
    lines.push(`Current asks (${state.current.length}):`);
    for (const a of state.current) {
      const tag = a.routed ? ` [routed -> ${a.routeTo || "other session"}]` : "";
      lines.push(`- Say "${a.phrase}" -> ${a.context || "(no context)"}${tag}`);
    }
  }
  if (state.earlier.length > 0) {
    lines.push(`Earlier unanswered (${state.earlier.length}):`);
    for (const a of state.earlier) {
      const tag = a.routed ? ` [routed -> ${a.routeTo || "other session"}]` : "";
      lines.push(`- Say "${a.phrase}" -> ${a.context || "(no context)"}${tag}`);
    }
  }
  return lines.join("\n");
}

// Dual-host UI metadata: Google Antigravity App (aux_pane + global) + Codex/ChatGPT Desktop (thread)
const PANE_META = {
  ui: { resourceUri: APP_URI },
  "ui/resourceUri": APP_URI,
  "com.google.antigravity/ui": {
    entrypoints: [
      { type: "aux_pane", title: "Asks" },
      { type: "global", title: "Asks" },
    ],
  },
  "openai/ui": {
    entrypoints: [{ type: "thread" }],
  },
};

const PUSH_META = {
  ui: { resourceUri: APP_URI },
  "ui/resourceUri": APP_URI,
  "com.google.antigravity/ui": {
    entrypoints: [{ type: "aux_pane", title: "Asks" }],
  },
  "openai/ui": {
    entrypoints: [{ type: "thread" }],
  },
};

const APP_ONLY_META = {
  ui: { visibility: ["app"] },
};

const server = new McpServer(
  { name: "asks-panel", version: "1.0.0" },
  { capabilities: { resources: {}, tools: {} } }
);

// 1. UI resource (re-read on each open for live UI iteration)
server.registerResource(
  "asks-panel-ui",
  APP_URI,
  {
    title: "Asks Side Panel",
    description: "Interactive Asks side panel for one-click approvals, Send all, Earlier queue, and dismiss.",
    mimeType: APP_MIME,
    _meta: { ui: { prefersBorder: false } },
  },
  async () => {
    const html = fs.readFileSync(PANEL_HTML_PATH, "utf8");
    return {
      contents: [
        {
          uri: APP_URI,
          mimeType: APP_MIME,
          text: html,
        },
      ],
    };
  }
);

// 2. Open / refresh the Asks side panel (all args optional; entrypoint calls with {})
server.registerTool(
  "open_asks",
  {
    title: "Asks",
    description: "Open or refresh the Asks side panel showing pending approvals and actions.",
    inputSchema: {},
    _meta: PANE_META,
  },
  async () => {
    const state = loadState();
    return {
      content: [{ type: "text", text: formatPlainSummary(state) }],
      structuredContent: state,
    };
  }
);

// 3. Push asks from assistant markdown text or structured items -> updates side pane
server.registerTool(
  "asks_push",
  {
    title: "Push Asks to Side Panel",
    description:
      'Extract **🟣 Say "<phrase>"** → <context> lines from text (or accept structured asks), merge into Current/Earlier while respecting dropped phrases, persist, and update the Asks side panel.',
    inputSchema: {
      text: z.string().optional().describe("Assistant markdown reply containing **🟣 Say \"...\"** → ... lines"),
      asks: z
        .array(
          z.object({
            phrase: z.string(),
            context: z.string().optional(),
            routed: z.boolean().optional(),
            routeTo: z.string().optional(),
          })
        )
        .optional()
        .describe("Explicit structured ask items"),
      newTurn: z
        .boolean()
        .optional()
        .default(true)
        .describe("True rotates prior current asks to Earlier; false appends within the same turn"),
    },
    _meta: PUSH_META,
  },
  async ({ text, asks, newTurn }) => {
    const parsed = text ? parseAsksFromText(text) : [];
    const combined = [...parsed, ...(asks || [])];
    const next = mergeAsks(loadState(), combined, {
      newTurn: newTurn ?? true,
      isPending: pendingClicked.has,
    });
    saveState(next);
    return {
      content: [{ type: "text", text: formatPlainSummary(next) }],
      structuredContent: next,
    };
  }
);

server.registerTool(
  "clear_asks",
  {
    title: "Clear Resolved Asks",
    description: "Clear resolved local asks by exact phrase (case-insensitive), or all local asks if omitted. Keeps routed asks.",
    inputSchema: { phrases: z.array(z.string()).optional() },
    _meta: PUSH_META,
  },
  async ({ phrases }) => {
    const next = clearLocalAsks(loadState(), phrases);
    saveState(next);
    return {
      content: [{ type: "text", text: formatPlainSummary(next) }],
      structuredContent: next,
    };
  }
);

server.registerTool(
  "asks_prompt_submitted",
  {
    title: "Match Submitted Prompt",
    description: "Apply text the user has already submitted to the panel's local asks.",
    inputSchema: { text: z.string() },
    _meta: PUSH_META,
  },
  async ({ text }) => {
    const state = loadState();
    const phrases = matchSubmittedAsks(state, text);
    const next = completeLocalAsks(state, phrases);
    return {
      content: [{ type: "text", text: formatPlainSummary(next) }],
      structuredContent: next,
    };
  }
);

function completeLocalAsks(state, phrases) {
  if (phrases.length === 0) return state;
  const next = clearLocalAsks(state, phrases);
  saveState(next);
  for (const phrase of phrases) pendingClicked.add(phrase);
  return next;
}

// 4. Plain-text list for headless clients / model inspection
server.registerTool(
  "asks_list",
  {
    title: "List Pending Asks",
    description: "Return current and earlier pending asks as plain text and structured JSON.",
    inputSchema: {},
  },
  async () => {
    const state = loadState();
    return {
      content: [{ type: "text", text: formatPlainSummary(state) }],
      structuredContent: state,
    };
  }
);

// 5. Dismiss an ask permanently (usable by both model and app UI)
server.registerTool(
  "asks_dismiss",
  {
    title: "Dismiss Ask",
    description: "Remove an ask phrase and add it to the persistent dropped list so it never resurfaces.",
    inputSchema: {
      phrase: z.string().describe("The ask phrase to dismiss"),
    },
  },
  async ({ phrase }) => {
    const next = dismissAsk(loadState(), phrase);
    saveState(next);
    return {
      content: [{ type: "text", text: `Dismissed "${phrase}".\n${formatPlainSummary(next)}` }],
      structuredContent: next,
    };
  }
);

// 6. App-only: fetch current persisted state
server.registerTool(
  "asks_get_state",
  {
    title: "Get Asks State",
    description: "App-only: read current persisted asks state.",
    inputSchema: {},
    _meta: APP_ONLY_META,
  },
  async () => {
    const state = loadState();
    return {
      content: [{ type: "text", text: formatPlainSummary(state) }],
      structuredContent: state,
    };
  }
);

// 7. App-only: mark single ask or all current non-routed asks completed
server.registerTool(
  "asks_complete",
  {
    title: "Complete Ask",
    description: "App-only: claim open local asks before submitting them to chat.",
    inputSchema: {
      phrase: z.string().optional(),
      allCurrent: z.boolean().optional(),
      phrases: z.array(z.string()).optional(),
    },
    _meta: APP_ONLY_META,
  },
  async ({ phrase, allCurrent, phrases }) => {
    const prev = loadState();
    const candidates = allCurrent ? prev.current : [...prev.current, ...prev.earlier];
    const requested = phrases ?? (allCurrent ? candidates.map((ask) => ask.phrase) : phrase === undefined ? [] : [phrase]);
    const open = new Map(candidates.filter((ask) => !ask.routed).map((ask) => [ask.phrase.toLowerCase(), ask.phrase]));
    const alreadyQueued = requested.some(pendingClicked.has);
    const accepted = [];
    for (const key of new Set(requested.map((item) => item.toLowerCase()))) {
      if (open.has(key) && !pendingClicked.has(key)) accepted.push(open.get(key));
    }
    const next = completeLocalAsks(prev, accepted);
    return {
      content: [{ type: "text", text: formatPlainSummary(next) }],
      structuredContent: { ...next, accepted, alreadyQueued },
    };
  }
);

// 8. App-only: clear all pending asks (keeps dropped list)
server.registerTool(
  "asks_clear_all",
  {
    title: "Clear Pending Asks",
    description: "App-only: clear all pending current and earlier asks.",
    inputSchema: {},
    _meta: APP_ONLY_META,
  },
  async () => {
    const next = clearAllAsks(loadState());
    saveState(next);
    return {
      content: [{ type: "text", text: "Cleared all pending asks." }],
      structuredContent: next,
    };
  }
);

const transport = new StdioServerTransport();
await server.connect(transport);
