const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')

const { readWavInfo, generateVoice, runVoiceTool } = require('../electron/voice.cjs')
const { TOOLS } = require('../electron/toolschemas.cjs')
const { Agent, appToolKind } = require('../electron/agent.cjs')

function wavBuffer({ seconds = 0.25, sampleRate = 22050, channels = 1 } = {}) {
  const dataSize = Math.round(sampleRate * seconds) * 2 * channels
  const buffer = Buffer.alloc(44 + dataSize)
  buffer.write('RIFF', 0, 'ascii')
  buffer.writeUInt32LE(36 + dataSize, 4)
  buffer.write('WAVE', 8, 'ascii')
  buffer.write('fmt ', 12, 'ascii')
  buffer.writeUInt32LE(16, 16)
  buffer.writeUInt16LE(1, 20)
  buffer.writeUInt16LE(channels, 22)
  buffer.writeUInt32LE(sampleRate, 24)
  buffer.writeUInt32LE(sampleRate * 2 * channels, 28)
  buffer.writeUInt16LE(2 * channels, 32)
  buffer.writeUInt16LE(16, 34)
  buffer.write('data', 36, 'ascii')
  buffer.writeUInt32LE(dataSize, 40)
  return buffer
}

test('readWavInfo lê taxa, canais e duração', () => {
  const info = readWavInfo(wavBuffer({ seconds: 0.5 }))
  assert.equal(info.sample_rate, 22050)
  assert.equal(info.channels, 1)
  assert.equal(info.duration_s, 0.5)
  assert.equal(readWavInfo(Buffer.from('nao e wav')), null)
})

test('generate_voice recusa texto vazio, longo e rate inválido', async () => {
  await assert.rejects(
    generateVoice({ text: '   ' }),
    (error) => error.code === 'INVALID_PARAM'
  )
  await assert.rejects(
    generateVoice({ text: 'x'.repeat(601) }),
    (error) => error.code === 'INVALID_PARAM'
  )
  await assert.rejects(
    generateVoice({ text: 'oi', rate: 11 }),
    (error) => error.code === 'INVALID_PARAM'
  )
})

test('generate_voice grava WAV real pelo SAPI do Windows', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-voice-test-'))
  const result = await generateVoice({
    text: 'Teste de voz do Meshloom. Uma frase curta para validar o áudio.',
    rate: -2,
    dir,
  })
  assert.ok(result.path.startsWith(dir))
  const buffer = fs.readFileSync(result.path)
  assert.equal(buffer.toString('ascii', 0, 4), 'RIFF')
  assert.equal(buffer.toString('ascii', 8, 12), 'WAVE')
  assert.ok(buffer.length > 2000, `bytes: ${buffer.length}`)
  assert.ok(result.duration_s > 0.2, `duração: ${result.duration_s}`)
  assert.ok(result.sample_rate >= 8000)
  assert.equal(result.rate, -2)
  assert.ok(result.voice.length > 0)
  const info = readWavInfo(buffer)
  assert.equal(info.sample_rate, result.sample_rate)
  fs.rmSync(dir, { recursive: true, force: true })
})

test('runVoiceTool devolve o caminho e o próximo passo add_audio', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-voice-tool-'))
  const result = await runVoiceTool('generate_voice', { text: 'Olá, cena.' }, { dir })
  assert.equal(result.ok, true)
  assert.match(result.summary, /add_audio/)
  assert.ok(fs.existsSync(result.data.path))
  const missing = await runVoiceTool('generate_voice', { text: '' }, { dir })
  assert.equal(missing.ok, false)
  assert.equal(missing.error.code, 'INVALID_PARAM')
  const unknown = await runVoiceTool('falar', {}, { dir })
  assert.equal(unknown.ok, false)
  assert.equal(unknown.error.code, 'UNSUPPORTED')
  fs.rmSync(dir, { recursive: true, force: true })
})

test('catálogo anuncia câmera, luz, cena, render, áudio e voz', () => {
  const names = TOOLS.map((tool) => tool.function.name)
  for (const name of [
    'add_camera',
    'add_light',
    'configure_scene',
    'render_camera',
    'add_audio',
    'generate_voice',
  ]) {
    assert.ok(names.includes(name), `faltou ${name}`)
  }
  const camera = TOOLS.find((tool) => tool.function.name === 'add_camera').function
  assert.deepEqual(camera.parameters.properties.look_at.type, ['string', 'array'])
  const render = TOOLS.find((tool) => tool.function.name === 'render_camera').function
  assert.ok(render.description.includes('artifact'))
  const audio = TOOLS.find((tool) => tool.function.name === 'add_audio').function
  assert.deepEqual(audio.parameters.required, ['path'])
  assert.equal(appToolKind('generate_voice'), 'voice')
  assert.equal(appToolKind('render_camera'), null)
})

function agentWith(tools) {
  return new Agent({
    bridge: { info: { tools } },
    emit: () => {},
    getConfig: () => ({ provider: 'ollama', model: 'gemma4:latest' }),
    session: { id: 'test' },
  })
}

test('generate_voice só aparece com add_audio no addon', () => {
  const withAudio = agentWith(['scene_digest', 'add_audio'])
    .getTools()
    .map((tool) => tool.function.name)
  assert.ok(withAudio.includes('generate_voice'))
  const withoutAudio = agentWith(['scene_digest', 'add_camera'])
    .getTools()
    .map((tool) => tool.function.name)
  assert.ok(!withoutAudio.includes('generate_voice'))
})
