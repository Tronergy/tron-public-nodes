// Returns the first node whose newest block is fresh. Works in Node.js 18+ and in the browser.
export const NODES = [
  'https://api.trongrid.io',
  'https://tron-rpc.publicnode.com',
  'https://api.tronstack.io',
]

export async function liveNode(nodes = NODES, maxAgeSeconds = 30) {
  for (const node of nodes) {
    try {
      const answer = await fetch(`${node}/wallet/getblock`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: '{"detail":false}',
        signal: AbortSignal.timeout(5000),
      })
      const block = await answer.json()
      const age = Date.now() - block.block_header.raw_data.timestamp
      if (answer.ok && age < maxAgeSeconds * 1000) return node
    } catch {}
  }
  throw new Error('No TRON node with a fresh block')
}
