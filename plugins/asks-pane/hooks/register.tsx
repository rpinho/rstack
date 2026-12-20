import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register, Timer } from 'claude-code'

import type { Ask } from '../types'

type QueuedAsk = { phrase: string; text: string }

const PANE = 'asks'
const TITLE = '🟣 Asks'
// An ask line:
//   **🟣 Say "phrase"** → what it does  (or -> or :)
//   **🟣 Say "phrase" → target session** [— extra]
const ASK =
  /\*\*🟣\s*Say\s+["“]([^"”]+)["”](?:\*\*\s*(?:→|->|[:—–-])?\s*(.*)|\s*(?:→|->)\s*([^*]+?)\*\*(?:\s*[:—–-]?\s*(.*))?)$/i

const asks = atom({ plugin: 'asks-pane', key: 'asks' } as const, [], { shape: 'asks-1' })
const queued = atom({ plugin: 'asks-pane', key: 'queued' } as const, [] as QueuedAsk[])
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

const key = (phrase: string) => phrase.toLowerCase()
// The host requires an onPress closure. ui.press handles the action by key.
const handledByKey = () => {}

function submit($: EngineInterface, items: QueuedAsk[], sendAll = false) {
  if (!items.length) return
  const text = sendAll ? 'send all' : items.map(item => item.text).join('\n')
  void $.prompt.submit({ text, asUser: true }).then(result => {
    if (result.drop) $.ui.toast(result.drop)
  }).catch(() => $.ui.toast('Could not submit asks'))
}

async function takeQueued($: EngineInterface, matches: (item: QueuedAsk) => boolean) {
  let taken: QueuedAsk[] = []
  await update($, queued, list => {
    taken = list.filter(matches)
    return list.filter(item => !taken.includes(item))
  })
  return taken
}

async function flush($: EngineInterface, isBusy: () => boolean) {
  const items = await takeQueued($, () => !isBusy())
  if (isBusy() && items.length) {
    await update($, queued, list => [...items, ...list])
  } else {
    submit($, items)
  }
}

async function dispatch($: EngineInterface, items: QueuedAsk[], shouldQueue: boolean, sendAll: boolean) {
  if (shouldQueue) {
    await update($, queued, list => [...list, ...items])
  } else {
    submit($, items, sendAll)
  }
}

async function publish($: EngineInterface, turnId: string, fresh: Ask[], mode: 'live' | 'replace' | 'merge', consumed: Set<string>) {
  const gone = new Set((await read($, dropped)).map(key))
  const waiting = new Set((await read($, queued)).map(item => key(item.phrase)))
  let hasOpenAsks = false
  await update($, asks, list => {
    const seen = new Set<string>()
    const open = fresh.filter(a => {
      const phrase = key(a.phrase)
      if (phrase === 'send all' || consumed.has(phrase) || gone.has(phrase) || waiting.has(phrase) || seen.has(phrase)) return false
      seen.add(phrase)
      return true
    })
    hasOpenAsks = open.length > 0
    if (mode === 'replace') return open
    const incoming = new Set(open.map(a => key(a.phrase)))
    const retained = list.filter(a => !incoming.has(key(a.phrase)) && (mode === 'live' || a.turnId !== turnId))
    return [...open, ...retained.map(a => mode === 'merge' ? { ...a, turnId } : a)].slice(0, 30)
  })
  if (hasOpenAsks || mode !== 'live') await update($, latestTurn, () => turnId)
  if (hasOpenAsks) void $.ui.open({ id: PANE, title: TITLE })
}

export const register: Register = on => {
  let busyTurn: string | undefined
  let idleTimer: Timer | undefined
  const stepAnswers = new Map<number, string>()
  // A turn can last much longer than a timer. Keep consumed phrases suppressed
  // until that turn finishes, including across Stop-hook retries.
  const consumed = new Set<string>()
  let actions = Promise.resolve()

  // Keep compound changes to asks and queued clicks in order while atom writes settle.
  function serialize<T>(action: () => Promise<T>): Promise<T> {
    const result = actions.then(action)
    actions = result.then(() => {}, () => {})
    return result
  }

  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'asks', description: 'Show the open 🟣 asks pane' })
    await $.tool.register({
      name: 'clear_asks',
      description: 'Clear resolved asks and cancel queued clicks by exact phrase (case-insensitive), or clear them all.',
      inputSchema: { type: 'object', properties: { phrases: { type: 'array', items: { type: 'string' } } } },
    })
    return next(e)
  })

  on('command.run', { command: 'asks' }, async $ => {
    await $.ui.open({ id: PANE, title: TITLE })
    return { text: 'Asks pane opened.' }
  })

  on('tool.run', { tool: 'mcp__asks-pane__clear_asks' }, ($, e) => serialize(async () => {
    const phrases = e.phrases
    if (phrases !== undefined && (!Array.isArray(phrases) || phrases.some(p => typeof p !== 'string'))) {
      return { result: 'phrases must be an array of strings', isError: true }
    }
    const keys = phrases && new Set(phrases.map(key))
    const matches = (item: { phrase: string }) => !keys || keys.has(key(item.phrase))
    for (const phrase of keys ?? []) consumed.add(phrase)
    await update($, asks, list => list.filter(a => {
      if (!matches(a)) return true
      consumed.add(key(a.phrase))
      return false
    }))
    const canceled = await takeQueued($, matches)
    for (const item of canceled) consumed.add(key(item.phrase))
    return { result: 'Cleared matching asks and queued clicks.' }
  }))

  on('turn.start', ($, e, next) => {
    if (e.agentId === undefined) {
      busyTurn = e.turnId
      idleTimer?.cancel()
      idleTimer = undefined
      stepAnswers.clear()
      consumed.clear()
    }
    return next(e)
  })

  on('turn.step', async function* ($, e, next) {
    if (e.agentId === undefined) busyTurn ??= e.turnId
    const stream = next(e)
    let answer = ''
    let parsedThrough = 0
    const emitted = new Set<string>()
    for await (const chunk of stream) {
      if (e.agentId === undefined && chunk.kind === 'text') {
        answer += chunk.text
        const through = answer.lastIndexOf('\n') + 1
        if (through > parsedThrough && busyTurn === e.turnId) {
          parsedThrough = through
          // Parse the entire completed prefix so a fence from an earlier chunk is still in scope.
          const fresh = parseAsks(answer.slice(0, through), e.turnId).filter(a => !emitted.has(key(a.phrase)))
          for (const ask of fresh) emitted.add(key(ask.phrase))
          if (fresh.length) await serialize(() => publish($, e.turnId, fresh, 'live', consumed))
        }
      }
      yield chunk
    }
    const result = await stream.result
    if (e.agentId === undefined && busyTurn === e.turnId) {
      stepAnswers.set(e.index, result.answer || answer)
    }
    return result
  })

  on('turn.complete', async ($, e, next) => {
    if (e.agentId !== undefined || (busyTurn !== undefined && busyTurn !== e.turnId)) return next(e)
    if (!e.isAborted) {
      const steps = [...stepAnswers.entries()].sort(([a], [b]) => b - a).map(([, answer]) => answer)
      const finalAnswer = steps.shift() ?? e.answer ?? ''
      const finalAsks = parseAsks(finalAnswer, e.turnId).filter(a => key(a.phrase) !== 'send all')
      const fresh = finalAsks.length ? finalAsks : steps.flatMap(answer => parseAsks(answer, e.turnId))
      const lines = finalAnswer.split('\n').map(l => l.trim()).filter(Boolean)
      if (fresh.length || lines.length || steps.some(answer => answer.trim())) {
        const correction = finalAsks.length > 0 && lines.every(line => ASK.test(line))
        await serialize(() => publish($, e.turnId, fresh, correction ? 'merge' : 'replace', consumed))
      }
    }
    const result = await next(e)
    if (busyTurn === undefined || busyTurn === e.turnId) {
      busyTurn = undefined
      stepAnswers.clear()
      idleTimer?.cancel()
      const scheduled = $.clock.after(500, () => {
        void serialize(async () => {
          if (idleTimer !== scheduled) return
          try {
            await flush($, () => busyTurn !== undefined || idleTimer !== scheduled)
          } finally {
            if (idleTimer === scheduled) idleTimer = undefined
          }
        }).catch(() => $.ui.toast('Could not flush queued asks'))
      })
      idleTimer = scheduled
    }
    return result
  })

  on('prompt.submit', async ($, e, next) => {
    const origin = e.origin
    const userPrompt = ['composer', 'bridge', 'sdk', 'slack-ping', 'unclassified'].includes(origin.kind) ||
      (origin.kind === 'plugin' && origin.asUser)
    if (e.isMeta || !userPrompt) return next(e)
    const lines = (e.text ?? '').toLowerCase().split('\n').map(l => l.trim()).filter(Boolean)
    if (lines.length) await serialize(async () => {
      const drops = lines.filter(l => l.startsWith('drop ')).map(l => l.slice(5).trim()).filter(Boolean)
      if (drops.length) {
        await update($, dropped, list => [...list.filter(p => !drops.includes(key(p))), ...drops].slice(-100))
      }
      const turn = await read($, latestTurn)
      const sendAll = lines.some(l => /^send all\b/.test(l))
      const matches = (phrase: string) => drops.includes(phrase) || lines.some(line =>
        line === phrase || [' ', ',', 'http://', 'https://'].some(suffix => line.startsWith(phrase + suffix))
      )
      await update($, asks, list => list.filter(a => {
        const phrase = key(a.phrase)
        if (!matches(phrase) && !(sendAll && a.turnId === turn)) return true
        consumed.add(phrase)
        return false
      }))
      const canceled = await takeQueued($, item => matches(key(item.phrase)))
      for (const item of canceled) consumed.add(key(item.phrase))
    })
    return next(e)
  })

  // Stable keys survive a pane focus redraw. Resolve actions against current
  // state here so stale button closures cannot send or queue a second copy.
  on('ui.press', { component: 'Pane' }, async ($, e, next) => {
    if (e.requestId !== PANE) return next(e)
    const [action, ...parts] = e.element.split(':')
    const phrase = parts.join(':')
    if (!['say', 'drop', 'send-all', 'fill', 'cancel', 'cancel-all'].includes(action ?? '')) return next(e)
    return serialize(async () => {
      if (action === 'fill' || action === 'cancel' || action === 'cancel-all') {
        const items = await takeQueued($, item => action === 'cancel-all' || key(item.phrase) === phrase)
        for (const item of items) consumed.add(key(item.phrase))
        if (action === 'fill' && items.length) {
          const draft = await $.prompt.read()
          const text = items.map(item => item.text).join('\n')
          const result = await $.prompt.fill({ text: draft.text && !draft.text.endsWith('\n') ? '\n' + text : text, mode: 'append' })
          if (!result.isFilled) $.ui.toast('Could not fill the prompt box')
        }
        return { element: e.element }
      }
      const turn = await read($, latestTurn)
      const list = await read($, asks)
      const picked = list.filter(a => !consumed.has(key(a.phrase)) &&
        (action === 'send-all' ? a.turnId === turn : key(a.phrase) === phrase))
      if (!picked.length) return { element: e.element }
      const keys = new Set(picked.map(a => key(a.phrase)))
      for (const pickedKey of keys) consumed.add(pickedKey)
      await update($, asks, current => current.filter(a => !keys.has(key(a.phrase))))
      if (action === 'drop') {
        await update($, dropped, current => [...current.filter(p => !keys.has(key(p))), ...keys].slice(-100))
      }
      await dispatch($, picked.map(a => ({
        phrase: a.phrase,
        text: action === 'drop' ? `drop ${a.phrase}` : a.phrase,
      })), busyTurn !== undefined || idleTimer !== undefined, action === 'send-all')
      return { element: e.element }
    })
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Button } = $.ui.resolve(e)
    const list = await read($, asks)
    const waiting = await read($, queued)
    const turn = await read($, latestTurn)
    const current = list.filter(a => a.turnId === turn)
    const older = list.filter(a => a.turnId !== turn)
    const row = (a: Ask) => (
      <Box key={a.phrase} flexDirection="column" marginBottom={1}>
        <Box>
          <Button onPress={handledByKey} key={'say:' + key(a.phrase)} label={a.phrase} />
          <Text> </Text>
          <Button onPress={handledByKey} key={'drop:' + key(a.phrase)} label="✕" />
        </Box>
        {a.desc ? <Text dimColor>{a.desc}</Text> : null}
      </Box>
    )

    return (
      <Box flexDirection="column">
        {waiting.length > 0 && (
          <Box flexDirection="column" marginBottom={1}>
            <Box><Text bold>Queued </Text><Button onPress={handledByKey} key="cancel-all" label="Cancel all" /></Box>
            {waiting.map(item => (
              <Box key={item.phrase}>
                <Text>{item.text} </Text>
                <Button onPress={handledByKey} key={'fill:' + key(item.phrase)} label="Fill box" />
                <Button onPress={handledByKey} key={'cancel:' + key(item.phrase)} label="✕ Cancel" />
              </Box>
            ))}
          </Box>
        )}
        {list.length === 0 && <Text dimColor>No open asks.</Text>}
        {current.length >= 2 && (
          <Box marginBottom={1}>
            <Button onPress={handledByKey} key="send-all" label={`Send all (${current.length})`} />
          </Box>
        )}
        {current.map(row)}
        {older.length > 0 && <Text bold>Earlier</Text>}
        {older.map(row)}
      </Box>
    )
  })
}
