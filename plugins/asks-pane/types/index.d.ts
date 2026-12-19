export type Ask = { phrase: string; desc: string; turnId: string }

declare module 'claude-code' {
  interface PluginState {
    'asks-pane': { asks: Shaped<Ask[]>; latestTurn: string; dropped: string[] }
  }
}
