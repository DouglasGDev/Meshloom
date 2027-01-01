const test = require('node:test')
const assert = require('node:assert/strict')
const { exportVideo } = require('../electron/video.cjs')
const { ToolServer } = require('../electron/opencode.cjs')

const begun = { ok: true, summary: 'Vídeo começou.', data: { path: 'a.mp4', frames: 3 } }
const at = (done) => ({ ok: true, summary: `Renderizando: ${done} de 3 quadros.`, data: { done, total: 3, running: true } })
const ready = { ok: true, summary: 'Vídeo pronto: a.mp4.', data: { path: 'a.mp4', running: false } }

function blender(...answers) {
  const asked = []
  return { asked, ask: async (args) => (asked.push(args), answers.length > 1 ? answers.shift() : answers[0]) }
}
const pause = async () => {}

test('uma chamada espera o vídeo terminar e devolve o arquivo', async () => {
  const { asked, ask } = blender(begun, at(1), at(2), ready)
  const out = await exportVideo({ ask, args: { name: 'volta' }, pause })
  assert.equal(out, ready)
  assert.deepEqual(asked, [{ name: 'volta' }, {}, {}, {}])
})

test('recusa e cancelamento voltam na hora', async () => {
  const noCamera = { ok: false, error: { code: 'NO_CAMERA' } }
  assert.equal(await exportVideo({ ask: blender(noCamera).ask, pause }), noCamera)
  const cancel = blender({ ok: true, summary: 'Vídeo cancelado.', data: {} })
  await exportVideo({ ask: cancel.ask, args: { cancel: true }, pause })
  assert.equal(cancel.asked.length, 1)
  const broke = { ok: false, error: { code: 'RENDER_FAILED' } }
  assert.equal(await exportVideo({ ask: blender(begun, at(1), broke).ask, pause }), broke)
})

test('com outra chamada esperando, ou tempo demais, diz que continua gravando', async () => {
  let others = false
  const { asked, ask } = blender(begun, at(1))
  const out = await exportVideo({ ask, pause: async () => (others = asked.length > 1), hurry: () => others })
  assert.match(out.summary, /Renderizando: 1 de 3.*continua gravando sozinho/)
  const late = await exportVideo({ ask: blender(begun, at(1)).ask, pause, limitMs: 0 })
  assert.match(late.summary, /continua gravando sozinho/)
})

test('o servidor avisa quem espera que chegou outra chamada', async () => {
  const seen = []
  let release
  const server = new ToolServer({
    tools: [],
    callTool: async (name, _args, hurry) => {
      seen.push([name, hurry()])
      if (name === 'a') await new Promise((done) => (release = done))
      seen.push([name, hurry()])
      return {}
    },
  })
  const call = (name) => server.dispatch({ method: 'tools/call', params: { name } })
  const first = call('a')
  await new Promise(setImmediate)
  const second = call('b')
  release()
  await Promise.all([first, second])
  assert.deepEqual(seen, [['a', false], ['a', true], ['b', false], ['b', false]])
})
