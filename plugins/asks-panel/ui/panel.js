import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from "@modelcontextprotocol/ext-apps";

const app = new App({ name: "Asks", version: "1.0.0" }, {});

let state = { current: [], earlier: [], dropped: [] };
let earlierOpen = true;
let canSendMessage = false;
let toastTimer = null;

function showToast(msg, isWarn = false) {
  const el = document.getElementById("toast");
  if (!el) return;
  el.textContent = msg;
  el.className = isWarn ? "toast show warn" : "toast show";
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.className = "toast";
  }, 3200);
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch {}
    document.body.removeChild(ta);
    return ok;
  }
}

async function submitToChat(text) {
  if (!canSendMessage) {
    await copyText(text);
    showToast(`Copied "${text}" (open in a chat side pane for 1-click send)`);
    return false;
  }
  await app.sendMessage({
    role: "user",
    content: [{ type: "text", text }],
  });
  return true;
}

async function handleAskClick(ask) {
  if (ask.routed) {
    await copyText(ask.phrase);
    const dest = ask.routeTo ? `the ${ask.routeTo} session` : "the target session";
    showToast(`Copied "${ask.phrase}" — paste in ${dest}`, true);
    return;
  }
  try {
    const res = await app.callServerTool({
      name: "asks_complete",
      arguments: { phrase: ask.phrase },
    });
    if (res?.structuredContent) state = res.structuredContent;
    render();
    await submitToChat(ask.phrase);
  } catch (err) {
    showToast(`Error: ${err?.message || err}`, true);
  }
}

async function handleDismiss(ask, ev) {
  ev.stopPropagation();
  try {
    const res = await app.callServerTool({
      name: "asks_dismiss",
      arguments: { phrase: ask.phrase },
    });
    if (res?.structuredContent) state = res.structuredContent;
    render();
    if (canSendMessage && !ask.routed) {
      await submitToChat(`drop ${ask.phrase}`);
    } else {
      showToast(`Dismissed "${ask.phrase}"`);
    }
  } catch (err) {
    showToast(`Dismiss failed: ${err?.message || err}`, true);
  }
}

async function handleCopy(ask, ev) {
  ev.stopPropagation();
  await copyText(ask.phrase);
  showToast(`Copied "${ask.phrase}"`);
}

async function handleSendAll() {
  const sendable = (state.current || []).filter((a) => !a.routed);
  if (sendable.length === 0) return;
  const combined = sendable.map((a) => a.phrase).join("\n");
  try {
    const res = await app.callServerTool({
      name: "asks_complete",
      arguments: { allCurrent: true },
    });
    if (res?.structuredContent) state = res.structuredContent;
    render();
    await submitToChat(combined);
  } catch (err) {
    showToast(`Send all failed: ${err?.message || err}`, true);
  }
}

async function handleRefresh() {
  try {
    const res = await app.callServerTool({ name: "asks_get_state", arguments: {} });
    if (res?.structuredContent) state = res.structuredContent;
    render();
  } catch (err) {
    showToast(`Refresh failed: ${err?.message || err}`, true);
  }
}

function makeCard(ask) {
  const card = document.createElement("div");
  card.className = ask.routed ? "card routed" : "card";
  card.title = ask.routed
    ? `Routed ask — click to copy "${ask.phrase}" for ${ask.routeTo || "another session"}`
    : canSendMessage
    ? `Click to send "${ask.phrase}"`
    : `Click to copy "${ask.phrase}"`;
  card.addEventListener("click", () => handleAskClick(ask));

  const main = document.createElement("div");
  main.className = "card-main";

  const top = document.createElement("div");
  top.className = "phrase-row";

  const dot = document.createElement("span");
  dot.className = ask.routed ? "dot routed-dot" : "dot";
  dot.textContent = ask.routed ? "↗" : "●";

  const phrase = document.createElement("span");
  phrase.className = "phrase";
  phrase.textContent = ask.phrase;

  top.append(dot, phrase);
  if (ask.routed) {
    const badge = document.createElement("span");
    badge.className = "badge";
    badge.textContent = ask.routeTo ? `→ ${ask.routeTo}` : "copy only";
    top.appendChild(badge);
  }

  main.appendChild(top);

  if (ask.context) {
    const ctx = document.createElement("div");
    ctx.className = "context";
    ctx.textContent = ask.context;
    main.appendChild(ctx);
  }

  const actions = document.createElement("div");
  actions.className = "actions";

  const copyBtn = document.createElement("button");
  copyBtn.className = "icon-btn";
  copyBtn.type = "button";
  copyBtn.title = "Copy phrase";
  copyBtn.textContent = "⧉";
  copyBtn.addEventListener("click", (ev) => handleCopy(ask, ev));

  const dismissBtn = document.createElement("button");
  dismissBtn.className = "icon-btn dismiss";
  dismissBtn.type = "button";
  dismissBtn.title = "Dismiss permanently";
  dismissBtn.textContent = "✕";
  dismissBtn.addEventListener("click", (ev) => handleDismiss(ask, ev));

  actions.append(copyBtn, dismissBtn);
  card.append(main, actions);
  return card;
}

function render() {
  const root = document.getElementById("root");
  if (!root) return;
  root.innerHTML = "";

  const current = state.current || [];
  const earlier = state.earlier || [];
  const sendableCount = current.filter((a) => !a.routed).length;
  const totalCount = current.length + earlier.length;

  const header = document.createElement("div");
  header.className = "header";

  const titleWrap = document.createElement("div");
  titleWrap.className = "title-wrap";
  const h1 = document.createElement("span");
  h1.className = "title";
  h1.textContent = "Asks";
  const count = document.createElement("span");
  count.className = "count";
  count.textContent = String(totalCount);
  titleWrap.append(h1, count);

  const hdrActions = document.createElement("div");
  hdrActions.className = "hdr-actions";

  if (sendableCount > 0) {
    const sendAllBtn = document.createElement("button");
    sendAllBtn.className = "send-all";
    sendAllBtn.type = "button";
    sendAllBtn.textContent = canSendMessage
      ? `Send all (${sendableCount})`
      : `Copy all (${sendableCount})`;
    sendAllBtn.addEventListener("click", handleSendAll);
    hdrActions.appendChild(sendAllBtn);
  }

  const refreshBtn = document.createElement("button");
  refreshBtn.className = "icon-btn";
  refreshBtn.type = "button";
  refreshBtn.title = "Refresh";
  refreshBtn.textContent = "↻";
  refreshBtn.addEventListener("click", handleRefresh);
  hdrActions.appendChild(refreshBtn);

  header.append(titleWrap, hdrActions);
  root.appendChild(header);

  if (totalCount === 0) {
    const empty = document.createElement("div");
    empty.className = "empty";
    empty.innerHTML = `
      <div class="empty-title">No pending asks</div>
      <div class="empty-sub">When the agent proposes an action using<br><code>**🟣 Say "phrase"** → context</code><br>and pushes it here, it appears as a one-click button.</div>
    `;
    root.appendChild(empty);
    return;
  }

  if (current.length > 0) {
    const sec = document.createElement("div");
    sec.className = "section";
    const lbl = document.createElement("div");
    lbl.className = "section-label";
    lbl.textContent = "Latest";
    sec.appendChild(lbl);
    for (const ask of current) sec.appendChild(makeCard(ask));
    root.appendChild(sec);
  }

  if (earlier.length > 0) {
    const sec = document.createElement("div");
    sec.className = "section";
    const toggle = document.createElement("button");
    toggle.className = "section-toggle";
    toggle.type = "button";
    toggle.textContent = `${earlierOpen ? "▾" : "▸"} Earlier (${earlier.length})`;
    toggle.addEventListener("click", () => {
      earlierOpen = !earlierOpen;
      render();
    });
    sec.appendChild(toggle);
    if (earlierOpen) {
      for (const ask of earlier) sec.appendChild(makeCard(ask));
    }
    root.appendChild(sec);
  }
}

// Register handlers BEFORE app.connect()
app.ontoolinput = () => {};
app.ontoolresult = (result) => {
  if (result?.structuredContent) {
    state = result.structuredContent;
    render();
  }
};
app.onhostcontextchanged = (ctx) => {
  if (ctx?.theme) applyDocumentTheme(ctx.theme);
  if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
};

async function init() {
  render();
  await app.connect();
  const ctx = app.getHostContext();
  if (ctx?.theme) applyDocumentTheme(ctx.theme);
  if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
  const caps = app.getHostCapabilities();
  canSendMessage = Boolean(caps?.message);
  await handleRefresh();
}

init().catch((err) => {
  showToast(`Init error: ${err?.message || err}`, true);
});
