import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'

import type { Ask } from '../types'

const PANE = 'asks'
const TITLE = '🟣 Asks'
// An ask line:
//   **🟣 Say "phrase"** → what it does  (or -> or :)
//   **🟣 Say "phrase" → target session** [— extra]
const ASK =
  /\*\*🟣\s*Say\s+["“]([^"”]+)["”](?:\*\*\s*(?:→|->|[:—–-])?\s*(.*)|\s*(?:→|->)\s*([^*]+?)\*\*(?:\s*[:—–-]?\s*(.*))?)$/i

const asks = atom({ plugin: 'asks-pane', key: 'asks' } as const, [], { shape: 'asks-1' })
const latestTurn = atom({ plugin: 'asks-pane', key: 'latestTurn' } as const, '')
// Phrases the operator dropped with ✕ ("I don't want to do it"). A later reply that re-lists one doesn't bring it back.
const dropped = atom({ plugin: 'asks-pane', key: 'dropped' } as const, [] as string[])

export function parseAsks(answer: string, turnId: string): Ask[] {
  const out: Ask[] = []
  let inCode = false
  for (const raw of answer.split('\n')) {
    const line = raw.trim()
    if (line.startsWith('```')) {
      inCode = !inCode
      continue
    }
    if (inCode || line.startsWith('>')) continue
    if (!ASK.test(line.replace(/`[^`]*`/g, ''))) continue
    const m = ASK.exec(line)
    if (m) {
      const phrase = (m[1] ?? "").trim()
      const desc = m[3]
        ? [m[3].trim(), (m[4] ?? "").trim()].filter(Boolean).join(' — ')
        : (m[2] ?? "").trim()
      if (phrase && !out.some(a => a.phrase.toLowerCase() === phrase.toLowerCase())) {
        out.push({ phrase, desc, turnId })
      }
    }
  }
  return out
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'asks', description: 'Show the open 🟣 asks pane' })
    return next(e)
  })

  on('command.run', { command: 'asks' }, async $ => {
    await $.ui.open({ id: PANE, title: TITLE })
    return { text: 'Asks pane opened.' }
  })

  on('turn.complete', async ($, e, next) => {
    if (e.agentId === undefined && !e.isAborted) {
      const answer = e.answer ?? ''
      const gone = new Set(((await read($, dropped)) ?? []).map(p => p.toLowerCase()))
      // "send all" is the Send all button, never a row of its own.
      const fresh = parseAsks(answer, e.turnId).filter(a => {
        const p = a.phrase.toLowerCase()
        return p !== 'send all' && !gone.has(p)
      })
      if (fresh.length > 0) {
        // Opens only when a reply carries asks (the owner, 12-11: no pane without asks).
        void $.ui.open({ id: PANE, title: TITLE })
        // Every reply re-lists all open asks, so it replaces the list: an ask it leaves out is stale.
        // A stop-hook correction (ask-format-guard) is nothing but ask lines; that one merges instead of wiping the rest.
        const lines = answer.split('\n').map(l => l.trim()).filter(Boolean)
        const replaces = !lines.every(l => ASK.test(l))
        if (replaces) {
          await update($, asks, () => fresh)
          await update($, latestTurn, () => e.turnId)
        } else {
          // Merged asks join the current group, so "Send all" still covers the full reply's asks.
          const turn = (await read($, latestTurn)) || e.turnId
          const joined = fresh.map(a => ({ ...a, turnId: turn }))
          const lower = new Set(joined.map(a => a.phrase.toLowerCase()))
          await update($, asks, list => [...joined, ...list.filter(a => !lower.has(a.phrase.toLowerCase()))].slice(0, 30))
          await update($, latestTurn, () => turn)
        }
      }
    }
    return next(e)
  })

  // Typed or clicked: an ask the person answered leaves the list; "send all" answers the latest reply's asks.
  on('prompt.submit', async ($, e, next) => {
    // One message can answer several asks, one per line ("rename daily task\ndraft the questions").
    const lines = (e.text ?? '').toLowerCase().split('\n').map(l => l.trim()).filter(Boolean)
    if (lines.length > 0) {
      // A typed "drop <phrase>" declines it the same way ✕ does.
      const drops = lines.filter(l => l.startsWith('drop ')).map(l => l.slice(5).trim()).filter(Boolean)
      if (drops.length > 0) {
        await update($, dropped, l => [...(l ?? []).filter(p => !drops.includes(p.toLowerCase())), ...drops].slice(-100))
        await update($, asks, l => l.filter(a => !drops.includes(a.phrase.toLowerCase())))
      }
      const turn = await read($, latestTurn)
      await update($, asks, list =>
        list.filter(a => {
          const p = a.phrase.toLowerCase()
          if (lines.some(l => l === p || l.startsWith(p + ' ') || l.startsWith(p + ','))) return false
          if (lines.some(l => /^send all\b/.test(l)) && a.turnId === turn) return false
          return true
        }),
      )
    }
    return next(e)
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Button } = $.ui.resolve(e)
    const list = await read($, asks)
    const turn = await read($, latestTurn)
    const current = list.filter(a => a.turnId === turn)
    const older = list.filter(a => a.turnId !== turn)
    // Fire and forget: prompt.submit resolves only once the session is idle and the turn has run, which can take
    // far longer than a press handler's 10s budget (an early live click was skipped for that reason).
    // The mod's own prompt.submit hook never sees its own submission, so a click clears its ask here.
    const say = (text: string) => () => {
      const all = text === 'send all'
      void update($, asks, l => l.filter(a => (all ? a.turnId !== turn : a.phrase !== text)))
      $.ui.toast(`Sent: ${text}`)
      void $.prompt.submit({ text, asUser: true })
    }
    // ✕ declines the ask: it leaves the list for good and the session is told, so it stops re-listing it.
    const drop = (phrase: string) => () => {
      void update($, asks, l => l.filter(a => a.phrase !== phrase))
      void update($, dropped, l => [...(l ?? []).filter(p => p.toLowerCase() !== phrase.toLowerCase()), phrase].slice(-100))
      $.ui.toast(`Dropped: ${phrase}`)
      void $.prompt.submit({ text: `drop ${phrase}`, asUser: true })
    }
    const row = (a: Ask) => (
      <Box key={a.phrase} flexDirection="column" marginBottom={1}>
        <Box>
          <Button key={'say-' + a.phrase} label={a.phrase} onPress={say(a.phrase)} />
          <Text> </Text>
          <Button key={'drop-' + a.phrase} label="✕" onPress={drop(a.phrase)} />
        </Box>
        {a.desc ? <Text dimColor>{a.desc}</Text> : null}
      </Box>
    )

    return (
      <Box flexDirection="column">
        {list.length === 0 && <Text dimColor>No open asks.</Text>}
        {current.length >= 2 && (
          <Box marginBottom={1}>
            <Button key="send-all" label={`Send all (${current.length})`} onPress={say('send all')} />
          </Box>
        )}
        {current.map(row)}
        {older.length > 0 && <Text bold>Earlier</Text>}
        {older.map(row)}
      </Box>
    )
  })
}
