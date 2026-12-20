import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";

async function connectPanel(t) {
  const dataDir = await mkdtemp(join(tmpdir(), "asks-panel-test-"));
  const client = new Client({ name: "panel-test", version: "1.0.0" });
  t.after(async () => {
    await client.close();
    await rm(dataDir, { recursive: true });
  });
  await client.connect(new StdioClientTransport({
    command: process.execPath,
    args: [fileURLToPath(new URL("./index.mjs", import.meta.url)), `--data-dir=${dataDir}`],
  }));
  return async (name, args = {}) => {
    const result = await client.callTool({ name, arguments: args });
    assert.notEqual(result.isError, true, JSON.stringify(result.content));
    return result.structuredContent;
  };
}

const items = (...phrases) => phrases.map((phrase) => ({ phrase }));
const phrasesOf = (state) => [...state.current, ...state.earlier].map((ask) => ask.phrase);

test("single click claims once and an arriving turn cannot resurrect it", async (t) => {
  const call = await connectPanel(t);
  await call("asks_push", { asks: items("Review") });
  const [first, double] = await Promise.all([
    call("asks_complete", { phrases: ["Review"] }),
    call("asks_complete", { phrases: ["REVIEW"] }),
  ]);
  assert.deepEqual(first.accepted, ["Review"]);
  assert.deepEqual(phrasesOf(first), []);
  assert.deepEqual(double.accepted, []);
  assert.equal(double.alreadyQueued, true);

  // A turn can finish while the UI is still waiting for the host submission.
  const replay = await call("asks_push", { asks: items("REVIEW", "check") });
  assert.deepEqual(phrasesOf(replay), ["check"]);
});

test("bulk click claims the visible snapshot and suppresses every claimed phrase", async (t) => {
  const call = await connectPanel(t);
  const routed = { phrase: "switch session", routed: true };
  await call("asks_push", { asks: [...items("one", "two"), routed] });
  await call("asks_push", { asks: items("arrived later"), newTurn: false });
  const claimed = await call("asks_complete", { phrases: ["one", "two"] });
  assert.deepEqual(claimed.accepted, ["one", "two"]);
  assert.deepEqual(phrasesOf(claimed), ["switch session", "arrived later"]);
  const double = await call("asks_complete", { phrases: ["ONE", "TWO"] });
  assert.deepEqual(double.accepted, []);
  assert.equal(double.alreadyQueued, true);
  const replay = await call("asks_push", { asks: items("ONE", "TWO") });
  assert.deepEqual(phrasesOf(replay), ["switch session", "arrived later"]);
});

test("clear_asks removes exact case-insensitive local phrases and preserves routed asks", async (t) => {
  const call = await connectPanel(t);
  await call("asks_push", {
    asks: items("Review", "review later"),
    text: '**🟣 Say "route" → Secondary**',
  });
  await call("asks_push", { asks: items("confirm") });
  const selected = await call("clear_asks", { phrases: ["REVIEW", "ROUTE"] });
  assert.deepEqual(phrasesOf(selected), ["confirm", "route", "review later"]);
  const noop = await call("clear_asks", { phrases: [] });
  assert.deepEqual(phrasesOf(noop), phrasesOf(selected));
  const all = await call("clear_asks");
  assert.deepEqual(phrasesOf(all), ["route"]);
  assert.deepEqual(all.dropped, []);
});

test("reported typed submissions clear URL-glued matches before the next push", async (t) => {
  const call = await connectPanel(t);
  await call("asks_push", { asks: items("confirm action", "confirm other", "leave open") });
  const typed = await call("asks_prompt_submitted", {
    text: "CONFIRM ACTIONhttps://example.com/\nConfirm otherhttp://example.com/",
  });
  assert.deepEqual(phrasesOf(typed), ["leave open"]);
  const replay = await call("asks_push", { asks: items("confirm action", "confirm other") });
  assert.deepEqual(phrasesOf(replay), ["leave open"]);
});
