import { expect, test } from 'claude-code/testing'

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
