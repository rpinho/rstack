import test from "node:test";
import assert from "node:assert/strict";
import {
  parseAsksFromText,
  createEmptyState,
  mergeAsks,
  dismissAsk,
  completeAsk,
  completeAllCurrent,
  createPendingClicks,
  matchSubmittedAsks,
  MAX_EARLIER,
} from "./parser.mjs";

test("parses standard and inline-bolded ask lines, ignores code blocks, blockquotes, and inline code", () => {
  const md = [
    'Here is an example in prose: `**🟣 Say "ignore me"** → inline backticks`',
    '> **🟣 Say "quoted"** → should be ignored',
    "```markdown",
    '**🟣 Say "fenced"** → inside code fence',
    "```",
    '- **🟣 Say "ship pr"** → merge PR #613 into main',
    '**🟣 Say "approve deploy" → laptop session**',
    '**🟣 Say “push release”** -> tag v1.2.0',
  ].join("\n");

  const asks = parseAsksFromText(md);
  assert.equal(asks.length, 3);
  assert.equal(asks[0].phrase, "ship pr");
  assert.equal(asks[0].context, "merge PR #613 into main");
  assert.equal(asks[0].routed, false);

  assert.equal(asks[1].phrase, "approve deploy");
  assert.equal(asks[1].routed, true);
  assert.equal(asks[1].routeTo, "laptop");

  assert.equal(asks[2].phrase, "push release");
  assert.equal(asks[2].context, "tag v1.2.0");
});

test("clicked phrases are suppressed case-insensitively and can reappear at 120 seconds", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const pending = createPendingClicks();
  const merge = () => mergeAsks(createEmptyState(), [{ phrase: "Review" }], { isPending: pending.has });
  assert.equal(pending.add("review"), true);
  assert.equal(pending.add("REVIEW"), false);
  t.mock.timers.tick(119_999);
  assert.deepEqual(merge().current, []);
  t.mock.timers.tick(1);
  assert.equal(merge().current[0].phrase, "Review");
  assert.equal(pending.add("Review"), true);
});

test("typed submissions match exact phrases and allowed suffixes without matching routed asks", () => {
  const state = mergeAsks(createEmptyState(), [
    { phrase: "confirm action" },
    { phrase: "remote", routed: true },
  ]);
  for (const suffix of ["", " now", ", please", "http://example.com", "https://example.com"]) {
    assert.deepEqual(matchSubmittedAsks(state, ` CONFIRM ACTION${suffix}\nremote `), ["confirm action"]);
  }
  assert.deepEqual(matchSubmittedAsks(state, "confirm actionable\nconfirm action!"), []);
});

test("state machine: multi-step same-turn merge, Earlier rotation, persistent dismiss, Send all skips routed", () => {
  let state = createEmptyState();

  // Turn 1, step 1
  state = mergeAsks(state, [{ phrase: "ship pr", context: "merge #613" }], { newTurn: true });
  // Turn 1, step 2 (e.g., validator follow-up in same turn) -> does not wipe step 1
  state = mergeAsks(state, [{ phrase: "run tests", context: "verify suite" }], { newTurn: false });
  assert.equal(state.current.length, 2);
  assert.equal(state.earlier.length, 0);

  // Turn 2 -> rotates Turn 1 into Earlier
  state = mergeAsks(
    state,
    [
      { phrase: "post tweet", context: "publish thread" },
      { phrase: "confirm in laptop session", context: "only works in laptop session" },
    ],
    { newTurn: true }
  );
  assert.equal(state.current.length, 2);
  assert.equal(state.earlier.length, 2);
  assert.equal(state.current[1].routed, true);

  // Send all clears non-routed current asks only
  state = completeAllCurrent(state);
  assert.equal(state.current.length, 1);
  assert.equal(state.current[0].phrase, "confirm in laptop session");

  // Dismiss persists across future pushes
  state = dismissAsk(state, "run tests");
  assert.equal(state.earlier.length, 1);
  state = mergeAsks(state, [{ phrase: "Run Tests", context: "re-suggested" }], { newTurn: true });
  assert.equal(state.current.some((a) => a.phrase.toLowerCase() === "run tests"), false);

  // Complete removes single ask
  state = completeAsk(state, "ship pr");
  assert.equal(state.earlier.length, 0);
});

test("Earlier queue caps at MAX_EARLIER", () => {
  let state = createEmptyState();
  for (let i = 0; i < MAX_EARLIER + 5; i++) {
    state = mergeAsks(state, [{ phrase: `ask ${i}`, context: `ctx ${i}` }], { newTurn: true });
  }
  assert.equal(state.current.length, 1);
  assert.equal(state.earlier.length, MAX_EARLIER);
});
