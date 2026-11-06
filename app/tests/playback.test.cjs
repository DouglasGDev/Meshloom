const test = require('node:test')
const assert = require('node:assert')
const { createSeekQueue } = require('../electron/playback.cjs')

const deferred = () => {
  let resolve
  const promise = new Promise((done) => {
    resolve = done
  })
  return { promise, resolve }
}

test('um quadro parado dispara uma única chamada de set_frame', async () => {
  const calls = []
  const seeks = createSeekQueue(async (frame) => {
    calls.push(frame)
    return { ok: true, data: { frame } }
  })
  const result = await seeks.seek(12)
  assert.deepEqual(calls, [12])
  assert.deepEqual(result, { ok: true })
  assert.equal(seeks.pending, null)
  assert.equal(seeks.running, false)
})

test('quadros enviados durante uma chamada viram só o mais recente', async () => {
  const calls = []
  const gate = deferred()
  const seeks = createSeekQueue(async (frame) => {
    calls.push(frame)
    if (calls.length === 1) await gate.promise
    return { ok: true, data: { frame } }
  })
  const first = seeks.seek(1)
  assert.deepEqual(await seeks.seek(2), { ok: true, coalesced: true })
  assert.deepEqual(await seeks.seek(3), { ok: true, coalesced: true })
  assert.equal(seeks.pending, 3)
  gate.resolve()
  const result = await first
  assert.deepEqual(calls, [1, 3], 'o quadro 2 foi engolido pelo 3')
  assert.deepEqual(result, { ok: true })
})

test('uma chamada recusada limpa a fila e devolve o erro', async () => {
  const calls = []
  const seeks = createSeekQueue(async (frame) => {
    calls.push(frame)
    if (calls.length === 1) {
      seeks.seek(9)
      throw new Error('Blender desconectado.')
    }
    return { ok: true, data: { frame } }
  })
  const result = await seeks.seek(1)
  assert.deepEqual(result, { ok: false, error: 'Blender desconectado.' })
  assert.deepEqual(calls, [1], 'não retenta o quadro engolido depois da falha')
  assert.equal(seeks.pending, null)
})

test('a fila continua aceitando buscas depois de um erro', async () => {
  const calls = []
  let fail = true
  const seeks = createSeekQueue(async (frame) => {
    calls.push(frame)
    if (fail) {
      fail = false
      throw new Error('Timeout de 4000 ms em set_frame.')
    }
    return { ok: true, data: { frame } }
  })
  assert.deepEqual(await seeks.seek(1), { ok: false, error: 'Timeout de 4000 ms em set_frame.' })
  assert.deepEqual(await seeks.seek(5), { ok: true })
  assert.deepEqual(calls, [1, 5])
})

test('a linha do tempo vem do digest e é corrigida pelo estado ao vivo', async () => {
  const { playbackView } = await import('../src/state.js')
  const fromDigest = playbackView({
    blender: { connected: true },
    scene: { frame: 4, frameRange: [1, 48], fps: 24 },
    playback: null,
  })
  assert.equal(fromDigest.frame, 4)
  assert.equal(fromDigest.frameStart, 1)
  assert.equal(fromDigest.frameEnd, 48)
  assert.equal(fromDigest.frames, 48)
  assert.equal(fromDigest.fps, 24)
  assert.equal(fromDigest.playing, false)
  assert.equal(fromDigest.live, false)
  assert.equal(fromDigest.at, 3 / 24)
  assert.equal(fromDigest.seconds, 47 / 24)

  const fromLive = playbackView({
    blender: { connected: true },
    scene: { frame: 4, frameRange: [1, 48], fps: 24 },
    playback: { playing: true, frame: 10, frame_start: 5, frame_end: 25, fps: 30 },
  })
  assert.equal(fromLive.frame, 10)
  assert.equal(fromLive.frameStart, 5)
  assert.equal(fromLive.frameEnd, 25)
  assert.equal(fromLive.fps, 30)
  assert.equal(fromLive.playing, true)
  assert.equal(fromLive.live, true)

  const clamped = playbackView({
    blender: { connected: true },
    scene: { frame: 4, frameRange: [1, 48], fps: 24 },
    playback: { playing: true, frame: 999, frame_start: 1, frame_end: 48 },
  })
  assert.equal(clamped.frame, 48, 'um quadro fora da faixa não estoura a barra')

  const midPlay = playbackView({
    blender: { connected: true },
    scene: { frame: 30, frameRange: [1, 48], fps: 24, playing: true },
    playback: null,
  })
  assert.equal(midPlay.playing, true, 'app conectado no meio do play mostra o play')

  const pausedLive = playbackView({
    blender: { connected: true },
    scene: { frame: 30, frameRange: [1, 48], fps: 24, playing: true },
    playback: { playing: false, frame: 30, frame_start: 1, frame_end: 48, fps: 24 },
  })
  assert.equal(pausedLive.playing, false, 'o estado ao vivo vence o digest')
})

test('sem Blender, sem cena ou sem animação não há linha do tempo', async () => {
  const { playbackView } = await import('../src/state.js')
  assert.equal(
    playbackView({ blender: { connected: false }, scene: { frameRange: [1, 48], fps: 24 } }),
    null
  )
  assert.equal(playbackView({ blender: { connected: true }, scene: null }), null)
  assert.equal(
    playbackView({ blender: { connected: true }, scene: { frame: 1, frameRange: [7, 7], fps: 24 } }),
    null,
    'um único quadro não tem o que reproduzir'
  )
  assert.equal(
    playbackView({ blender: { connected: true }, scene: { frame: 1, fps: 24 } }),
    null,
    'digest sem frame_range'
  )
})

test('scene.playback entra no estado sem poluir o feed', async () => {
  const { applyEvent, createInitialState } = await import('../src/state.js')
  let state = createInitialState()
  state = applyEvent(state, {
    type: 'scene.playback',
    ts: 1000,
    data: { playing: true, frame: 12, frame_start: 1, frame_end: 48, fps: 24, rev: 7 },
  })
  assert.equal(state.playback.frame, 12)
  assert.equal(state.playback.playing, true)
  assert.equal(state.feed.length, 0)
  assert.equal(state.thread.length, 0)
})

test('a duração sai em segundos e em minutos', async () => {
  const { fmtDuration } = await import('../src/lib/format.js')
  assert.equal(fmtDuration(0), '0 s')
  assert.equal(fmtDuration(4.833), '4,8 s')
  assert.equal(fmtDuration(12), '12 s')
  assert.equal(fmtDuration(59.96), '1:00')
  assert.equal(fmtDuration(75), '1:15')
  assert.equal(fmtDuration(-3), '0 s')
  assert.equal(fmtDuration(undefined), '—')
})

test('o bridge entrega o estado de reprodução ao app', () => {
  const { Bridge } = require('../electron/bridge.cjs')
  const bridge = new Bridge()
  const seen = []
  for (const name of ['stats', 'plan', 'artifact', 'sceneDiff', 'playback']) {
    bridge.on(name, (data) => seen.push([name, data]))
  }
  bridge.stopped = true
  bridge.handleMessage({ type: 'event', event: 'playback', data: { playing: true, frame: 12 } })
  bridge.handleMessage({ type: 'event', event: 'stats', data: { mirror_fps: 20 } })
  bridge.handleMessage({ type: 'event', event: 'scene.diff', data: { rev: 3 } })
  bridge.handleMessage({ type: 'event', event: 'plan.updated', data: { items: [] } })
  bridge.handleMessage({ type: 'event', event: 'artifact.created', data: { id: 'a' } })
  bridge.handleMessage({ type: 'event', event: 'não-existe', data: { x: 1 } })
  assert.deepEqual(seen, [
    ['playback', { playing: true, frame: 12 }],
    ['stats', { mirror_fps: 20 }],
    ['sceneDiff', { rev: 3 }],
    ['plan', { items: [] }],
    ['artifact', { type: 'event', event: 'artifact.created', data: { id: 'a' } }],
  ])
})
