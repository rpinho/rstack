import type { On } from 'claude-code'
import { expect, mock, test } from 'claude-code/testing'

import type { Engine } from 'claude-code/testing'

import { parseAsks } from '../hooks/register'

test('parses 🟣 ask lines and skips quotes and code', async () => {
  const answer = [
    'Some prose.',
    '**🟣 Say "send dm"**: posts the DM.',
    '> **🟣 Say "quoted"**: ignored',
    '```',
    '**🟣 Say "in code"**',
    '```',
    'Example in inline code: `**🟣 Say "inline"** → ignored`',
    '**🟣 Say “send all”**: sends both.',
  ].join('\n')
  const asks = parseAsks(answer, 't1')
  expect(asks.map(a => a.phrase)).toEqual(['send dm', 'send all'])
  expect(asks[0]?.desc).toBe('posts the DM.')
})

test('parses → arrow syntax and inline routed asks', async () => {
  const answer = [
    '**🟣 Say "ship pr"** → merges and tags the release',
    '- **🟣 Say "run checks"** -> runs `pytest` locally',
    '**🟣 Say "restart daemon" → laptop session**',
    '**🟣 Say "deploy prod" → ops chat** — triggers rollout',
  ].join('\n')
  const asks = parseAsks(answer, 't2')
  expect(asks).toEqual([
    { phrase: 'ship pr', desc: 'merges and tags the release', turnId: 't2' },
    { phrase: 'run checks', desc: 'runs `pytest` locally', turnId: 't2' },
    { phrase: 'restart daemon', desc: 'laptop session', turnId: 't2' },
    { phrase: 'deploy prod', desc: 'ops chat — triggers rollout', turnId: 't2' },
  ])
})

const pane = {
  plugin: 'asks-pane',
  component: 'Pane',
  surface: 'desktop',
  requestId: 'asks',
  props: {
    title: 'Asks',
    isFocused: false,
    bodyColumns: 42,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 20 },
    view: {},
  },
} as const

const ask = (phrase: string) => `**🟣 Say "${phrase}"** → Review the change`
const reply = (...phrases: string[]) => ['The review is ready.', ...phrases.map(ask)].join('\n')

function mockHost(on: On) {
  const sent: string[] = []
  const drafts: string[] = []
  const clock = mock.clock(on)
  on('turn.start', (_, e) => ({ turnId: e.turnId }))
  on('turn.complete', (_, e) => ({ text: e.answer }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('prompt.submit', (_, e) => {
    if (e.origin.kind !== 'peer') sent.push(e.text)
    return { text: e.text }
  })
  on('prompt.read', () => ({ value: { text: 'Existing draft', cursor: 14 } }))
  on('prompt.fill', (_, e) => {
    drafts.push(e.text)
    return { isFilled: true }
  })
  return { sent, drafts, clock }
}

const start = ($: Engine, turnId: string) => $.turn.start({ text: 'Continue', turnId })
const complete = ($: Engine, turnId: string, answer: string) =>
  $.turn.complete({ turnId, answer, durationMs: 0, reason: 'answer', isAborted: false })
const step = ($: Engine, turnId: string, index: number, agentId?: string) =>
  $.turn.step({ turnId, index, model: 'example', messageCount: 1, agentId })

function streamReplies(on: On, chunks: string[][]) {
  on('turn.step', async function* (_, e) {
    const parts = chunks[e.index] ?? []
    for (const text of parts) yield { kind: 'text', index: 0, text }
    return { turnId: e.turnId, index: e.index, answer: parts.join(''), toolUses: [], stopReason: null, usage: null }
  })
}

test('streams complete ask lines before yielding them and ignores subagents and fenced examples', async ($, on) => {
  mockHost(on)
  streamReplies(on, [['```\n', ask('code') + '\n', '```\n**🟣 Say "rev', 'iew"** → Review\n', ask('tail')]])
  await start($, 't1')
  const ui = await $.ui.mount(pane)
  const child = step($, 'child', 0, 'worker')
  for await (const _ of child) {}
  expect(await ui.find({ key: 'say:review' })).toBeUndefined()
  const stream = step($, 't1', 0)
  for (let i = 0; i < 3; i++) await stream.next()
  expect(await ui.find({ key: 'say:review' })).toBeUndefined()
  await stream.next()
  expect(await ui.find({ key: 'say:review' })).toBeDefined()
  expect(await ui.find({ key: 'say:code' })).toBeUndefined()
  for await (const _ of stream) {}
  expect(await ui.find({ key: 'say:tail' })).toBeUndefined()
  await complete($, 't1', '')
  expect(await ui.find({ key: 'say:tail' })).toBeDefined()
})

test('handles first presses in an unfocused pane, cancels items, and fills the draft without submitting', async ($, on) => {
  const { sent, drafts, clock } = mockHost(on)
  await complete($, 't1', reply('first', 'second', 'third'))
  await start($, 't2')
  const ui = await $.ui.mount(pane)
  await ui.press({ key: 'send-all' })
  expect(await ui.find({ key: 'cancel:first' })).toBeDefined()
  expect(sent).toEqual([])
  await ui.press({ key: 'cancel:first' })
  await ui.press({ key: 'fill:second' })
  expect(drafts).toEqual(['\nsecond'])
  expect(await ui.find({ key: 'fill:second' })).toBeUndefined()
  await ui.press({ key: 'cancel-all' })
  await complete($, 't2', reply('first', 'second', 'third'))
  await clock.advance(500)
  expect(sent).toEqual([])
  expect(await ui.find({ key: 'say:first' })).toBeUndefined()
  expect(await ui.find({ key: 'cancel:third' })).toBeUndefined()
})

test('flushes a queued click once after 500 ms of idle and cancels the drain when a new turn starts', async ($, on) => {
  const { sent, clock } = mockHost(on)
  await complete($, 't1', reply('review'))
  await start($, 't2')
  const ui = await $.ui.mount(pane)
  await ui.press({ key: 'say:review' })
  await $.prompt.submit({ text: 'review', origin: { kind: 'peer' }, wait: true })
  expect(await ui.find({ key: 'cancel:review' })).toBeDefined()
  await clock.advance(18 * 60 * 1000)
  await complete($, 't2', reply('review'))
  expect(await ui.find({ key: 'say:review' })).toBeUndefined()
  await clock.advance(499)
  expect(sent).toEqual([])
  await start($, 't3')
  await clock.advance(501)
  expect(sent).toEqual([])
  await complete($, 't3', reply('review'))
  await clock.advance(500)
  await clock.advance(500)
  expect(sent).toEqual(['review'])
  expect(await ui.find({ key: 'say:review' })).toBeUndefined()
})

test('clear_asks removes exact phrases and clears both asks and queued clicks', async ($, on) => {
  const { sent, clock } = mockHost(on)
  const registered: string[] = []
  on('command.register', (_, e) => ({ value: { command: e.name } }))
  on('tool.register', (_, e) => {
    registered.push(e.name)
    return { value: { tool: `mcp__asks-pane__${e.name}` } }
  })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
  expect(registered).toEqual(['clear_asks'])
  await complete($, 't1', reply('review', 'review later', 'verify'))
  await start($, 't2')
  const ui = await $.ui.mount(pane)
  await ui.press({ key: 'say:review' })
  const tool = 'mcp__asks-pane__clear_asks'
  await $.tool.run({ tool, tool_use_id: 'clear-1', phrases: ['REVIEW'] })
  expect(await ui.find({ key: 'cancel:review' })).toBeUndefined()
  expect(await ui.find({ key: 'say:review later' })).toBeDefined()
  await ui.press({ key: 'say:verify' })
  await $.tool.run({ tool, tool_use_id: 'clear-2' })
  expect(await ui.find({ key: 'say:review later' })).toBeUndefined()
  expect(await ui.find({ key: 'cancel:verify' })).toBeUndefined()
  await complete($, 't2', reply('review', 'review later', 'verify'))
  await clock.advance(500)
  expect(sent).toEqual([])
  expect(await ui.find({ key: 'say:review' })).toBeUndefined()
})

test('typed URL-glued phrases stay cleared during an 18-minute turn', async ($, on) => {
  const { sent, clock } = mockHost(on)
  await complete($, 't1', reply('confirm action'))
  await start($, 't2')
  const ui = await $.ui.mount(pane)
  await $.prompt.submit({ text: 'CONFIRM ACTIONhttps://example.com/', origin: { kind: 'composer' }, wait: true })
  await clock.advance(18 * 60 * 1000)
  await complete($, 't2', reply('confirm action'))
  expect(await ui.find({ key: 'say:confirm action' })).toBeUndefined()
  expect(sent).toHaveLength(1)
  await start($, 't3')
  await complete($, 't3', reply('confirm action'))
  expect(await ui.find({ key: 'say:confirm action' })).toBeDefined()
})

test('reconciles a Stop-hook replacement and clears stale asks on a substantive reply with zero asks', async ($, on) => {
  mockHost(on)
  streamReplies(on, [[ask('rejected') + '\n'], [ask('replacement')]])
  await complete($, 'prior', reply('still open'))
  await start($, 't1')
  const ui = await $.ui.mount(pane)
  for await (const _ of step($, 't1', 0)) {}
  expect(await ui.find({ key: 'say:rejected' })).toBeDefined()
  for await (const _ of step($, 't1', 1)) {}
  await complete($, 't1', reply('rejected', 'replacement'))
  expect(await ui.find({ key: 'say:rejected' })).toBeUndefined()
  expect(await ui.find({ key: 'say:replacement' })).toBeDefined()
  expect(await ui.find({ key: 'say:still open' })).toBeDefined()
  await start($, 't2')
  await complete($, 't2', 'All checks are complete.')
  expect(await ui.find({ key: 'say:replacement' })).toBeUndefined()
  expect(await ui.find({ key: 'say:still open' })).toBeUndefined()
})

test('uses an earlier step when the final step has no asks', async ($, on) => {
  mockHost(on)
  streamReplies(on, [[ask('earlier')], ['The check completed.']])
  await start($, 't1')
  for await (const _ of step($, 't1', 0)) {}
  for await (const _ of step($, 't1', 1)) {}
  await complete($, 't1', 'The check completed.')
  const ui = await $.ui.mount(pane)
  expect(await ui.find({ key: 'say:earlier' })).toBeDefined()
})
