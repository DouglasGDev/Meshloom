const test = require('node:test')
const assert = require('node:assert')
const { Agent } = require('../electron/agent.cjs')

function makeAgent(call) {
  const bridge = { connected: true, call }
  const agent = new Agent({
    bridge,
    emit: () => {},
    getConfig: () => ({}),
    session: { id: 's' },
  })
  return { agent, bridge }
}

test('getDigest repete depois de um timeout e devolve o segundo resultado', async () => {
  const timeouts = []
  let attempts = 0
  const { agent } = makeAgent(async (tool, args, timeoutMs) => {
    attempts += 1
    timeouts.push(timeoutMs)
    if (attempts === 1) throw new Error(`Timeout de ${timeoutMs} ms em ${tool}.`)
    return { ok: true, sceneRev: 7, data: { objects: [] } }
  })
  const digest = await agent.getDigest()
  assert.equal(attempts, 2)
  assert.deepEqual(timeouts, [15000, 25000])
  assert.equal(digest.sceneRev, 7)
})

test('getDigest desiste depois de duas falhas', async () => {
  let attempts = 0
  const { agent } = makeAgent(async () => {
    attempts += 1
    throw new Error('Timeout.')
  })
  const digest = await agent.getDigest()
  assert.equal(attempts, 2)
  assert.equal(digest, null)
})

test('getDigest não repete quando o Blender desconectou', async () => {
  let attempts = 0
  const { agent, bridge } = makeAgent(async () => {
    attempts += 1
    bridge.connected = false
    throw new Error('Timeout.')
  })
  const digest = await agent.getDigest()
  assert.equal(attempts, 1)
  assert.equal(digest, null)
})
