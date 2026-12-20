/**
 * Shared Ask-Line Parser & State Machine
 *
 * Contract:
 *   **🟣 Say "<phrase>"** → <short context>
 *   **🟣 Say "<phrase>" → <dest>**
 *
 * Ignores fenced code blocks, blockquotes (>), and inline backtick spans.
 */

export const MAX_EARLIER = 15;
export const CLICK_TTL_MS = 120_000;

export function createPendingClicks() {
  const pendingClicked = new Map();
  return {
    has: (phrase) => pendingClicked.has(phrase.toLowerCase()),
    add(phrase) {
      const key = phrase.toLowerCase();
      if (pendingClicked.has(key)) return false;
      const timer = setTimeout(() => pendingClicked.delete(key), CLICK_TTL_MS);
      timer?.unref?.();
      pendingClicked.set(key, timer);
      return true;
    },
    delete(phrase) {
      const key = phrase.toLowerCase();
      clearTimeout(pendingClicked.get(key));
      pendingClicked.delete(key);
    },
  };
}

export function clearLocalAsks(state, phrases, now = new Date().toISOString()) {
  const keys = phrases && new Set(phrases.map((phrase) => phrase.toLowerCase()));
  const keep = (ask) => ask.routed || (keys && !keys.has(ask.phrase.toLowerCase()));
  return {
    ...state,
    current: state.current.filter(keep),
    earlier: state.earlier.filter(keep),
    updatedAt: now,
  };
}

export function matchSubmittedAsks(state, text) {
  const lines = text.toLowerCase().split("\n").map((line) => line.trim());
  const sendAll = lines.includes("send all");
  return [...state.current, ...state.earlier].filter((ask) => {
    if (ask.routed) return false;
    if (sendAll && state.current.includes(ask)) return true;
    const p = ask.phrase.toLowerCase();
    return lines.some((line) =>
      line === p || [" ", ",", "http://", "https://"].some((suffix) => line.startsWith(p + suffix))
    );
  }).map((ask) => ask.phrase);
}

export function normalizePhrase(phrase) {
  return String(phrase || "")
    .trim()
    .replace(/\s+/g, " ")
    .toLowerCase();
}

function stripInlineCode(line) {
  return line.replace(/`[^`]*`/g, "");
}

function detectRouteTarget(context) {
  if (!context) return null;
  const patterns = [
    /\b(?:in|on)\s+(?:the\s+)?([A-Za-z0-9._ -]{2,32}?)\s+(?:session|chat|window|app)\b/i,
    /^\s*(?:the\s+)?([A-Za-z0-9._ -]{2,32}?)\s+(?:session|chat|window)\b/i,
    /\b(?:type|say|run)\s+(?:this\s+)?in\s+([A-Za-z0-9._ -]{2,32})\b/i,
    /\broute(?:d)?\s*(?:to|:)\s*([A-Za-z0-9._ -]{2,32})\b/i,
  ];
  for (const re of patterns) {
    const m = context.match(re);
    if (m && m[1]) {
      const target = m[1].trim();
      if (!/^(this|current)$/i.test(target)) return target;
    }
  }
  return null;
}

/**
 * Extract structured asks from markdown assistant text.
 * Ignores fenced code blocks (``` or ~~~), blockquotes (>), and inline `...` spans.
 */
export function parseAsksFromText(markdown) {
  if (!markdown || typeof markdown !== "string") return [];
  const lines = markdown.split(/\r?\n/);
  const asks = [];
  let inFence = false;
  let fenceChar = "";

  // Matches:
  //   **🟣 Say "phrase"** → context
  //   **🟣 Say "phrase" → dest**
  // Supports straight or curly quotes, → or ->, optional list prefix (-, *, 1.)
  const reSplitBold =
    /^\s*(?:[-*+]|\d+\.)?\s*\*\*🟣\s*Say\s+["“]([^"”]+)["”]\*\*\s*(?:→|->)\s*(.+?)\s*$/i;
  const reInlineBold =
    /^\s*(?:[-*+]|\d+\.)?\s*\*\*🟣\s*Say\s+["“]([^"”]+)["”]\s*(?:→|->)\s*([^*]+?)\*\*(?:\s*[—–:-]?\s*(.*))?\s*$/i;

  for (const rawLine of lines) {
    const trimmed = rawLine.trim();

    // Track fenced code blocks
    const fenceMatch = trimmed.match(/^(`{3,}|~{3,})/);
    if (fenceMatch) {
      const ch = fenceMatch[1][0];
      if (!inFence) {
        inFence = true;
        fenceChar = ch;
      } else if (ch === fenceChar) {
        inFence = false;
        fenceChar = "";
      }
      continue;
    }
    if (inFence) continue;

    // Ignore blockquotes
    if (trimmed.startsWith(">")) continue;

    // Strip inline backtick spans so prose examples never spawn buttons
    const cleanLine = stripInlineCode(rawLine);

    let phrase = null;
    let context = "";
    let destination;

    const m1 = cleanLine.match(reSplitBold);
    if (m1) {
      phrase = m1[1].trim();
      context = m1[2].trim();
    } else {
      const m2 = cleanLine.match(reInlineBold);
      if (m2) {
        phrase = m2[1].trim();
        destination = m2[2].trim();
        const rest = (m2[3] || "").trim();
        context = rest ? `${destination} — ${rest}` : destination;
      }
    }

    if (phrase) {
      const routeTo = detectRouteTarget(context) || destination;
      asks.push({
        phrase,
        context,
        routed: Boolean(routeTo),
        routeTo: routeTo || undefined,
      });
    }
  }

  return asks;
}

export function createEmptyState() {
  return {
    current: [],
    earlier: [],
    dropped: [],
    updatedAt: new Date().toISOString(),
  };
}

export function sanitizeState(raw) {
  const base = createEmptyState();
  if (!raw || typeof raw !== "object") return base;
  return {
    current: Array.isArray(raw.current) ? raw.current : [],
    earlier: Array.isArray(raw.earlier) ? raw.earlier.slice(0, MAX_EARLIER) : [],
    dropped: Array.isArray(raw.dropped) ? raw.dropped : [],
    updatedAt: typeof raw.updatedAt === "string" ? raw.updatedAt : base.updatedAt,
  };
}

/**
 * Merge newly captured asks into state.
 * - Respects persistent `dropped` set (never resurfaces dismissed phrases).
 * - If `newTurn` is true and there are new non-dropped asks, rotates previous `current` into `earlier` (capped at MAX_EARLIER).
 * - If `newTurn` is false (same turn, multiple model steps), appends to `current` without wiping prior asks from the same turn.
 */
export function mergeAsks(state, incoming, { newTurn = true, now = new Date().toISOString(), isPending = () => false } = {}) {
  const s = sanitizeState(state);
  const droppedSet = new Set(s.dropped.map(normalizePhrase));

  // Filter incoming by dropped & deduplicate within incoming
  const seenIncoming = new Set();
  const filtered = [];
  for (const item of incoming || []) {
    if (!item || !item.phrase) continue;
    const key = normalizePhrase(item.phrase);
    if (!key || droppedSet.has(key) || seenIncoming.has(key)) continue;
    const context = String(item.context || "").trim();
    const routeTo = item.routeTo || detectRouteTarget(context) || undefined;
    const routed = Boolean(item.routed || routeTo);
    if (!routed && isPending(String(item.phrase).trim())) continue;
    seenIncoming.add(key);
    filtered.push({
      phrase: String(item.phrase).trim(),
      context,
      routed,
      routeTo,
      addedAt: item.addedAt || now,
    });
  }

  if (filtered.length === 0) {
    return s;
  }

  let nextCurrent;
  let nextEarlier;

  if (newTurn) {
    // Move existing current into earlier, deduplicating against incoming
    const incomingKeys = new Set(filtered.map((a) => normalizePhrase(a.phrase)));
    const combinedEarlier = [];
    const seenEarlier = new Set();
    for (const item of [...s.current, ...s.earlier]) {
      const k = normalizePhrase(item.phrase);
      if (!k || droppedSet.has(k) || incomingKeys.has(k) || seenEarlier.has(k)) continue;
      seenEarlier.add(k);
      combinedEarlier.push(item);
      if (combinedEarlier.length >= MAX_EARLIER) break;
    }
    nextCurrent = filtered;
    nextEarlier = combinedEarlier;
  } else {
    // Same turn: keep existing current, append new ones (updating context if repeated)
    const byKey = new Map();
    for (const item of s.current) {
      byKey.set(normalizePhrase(item.phrase), item);
    }
    for (const item of filtered) {
      byKey.set(normalizePhrase(item.phrase), item);
    }
    nextCurrent = Array.from(byKey.values());
    const currentKeys = new Set(nextCurrent.map((a) => normalizePhrase(a.phrase)));
    nextEarlier = s.earlier
      .filter((a) => !currentKeys.has(normalizePhrase(a.phrase)) && !droppedSet.has(normalizePhrase(a.phrase)))
      .slice(0, MAX_EARLIER);
  }

  return {
    current: nextCurrent,
    earlier: nextEarlier,
    dropped: s.dropped,
    updatedAt: now,
  };
}

export function dismissAsk(state, phrase, now = new Date().toISOString()) {
  const s = sanitizeState(state);
  const key = normalizePhrase(phrase);
  if (!key) return s;
  const droppedSet = new Set(s.dropped.map(normalizePhrase));
  const nextDropped = droppedSet.has(key) ? s.dropped : [...s.dropped, String(phrase).trim()];
  return {
    current: s.current.filter((a) => normalizePhrase(a.phrase) !== key),
    earlier: s.earlier.filter((a) => normalizePhrase(a.phrase) !== key),
    dropped: nextDropped,
    updatedAt: now,
  };
}

export function completeAsk(state, phrase, now = new Date().toISOString()) {
  const s = sanitizeState(state);
  const key = normalizePhrase(phrase);
  if (!key) return s;
  return {
    current: s.current.filter((a) => normalizePhrase(a.phrase) !== key),
    earlier: s.earlier.filter((a) => normalizePhrase(a.phrase) !== key),
    dropped: s.dropped,
    updatedAt: now,
  };
}

export function completeAllCurrent(state, now = new Date().toISOString()) {
  const s = sanitizeState(state);
  // Keep routed asks in current (never auto-submit routed asks)
  return {
    current: s.current.filter((a) => a.routed),
    earlier: s.earlier,
    dropped: s.dropped,
    updatedAt: now,
  };
}

export function clearAllAsks(state, now = new Date().toISOString()) {
  const s = sanitizeState(state);
  return {
    current: [],
    earlier: [],
    dropped: s.dropped,
    updatedAt: now,
  };
}
