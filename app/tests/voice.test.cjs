const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')

const {
  readWavInfo,
  readMp3Info,
  generateVoice,
  sapiCatalog,
  runVoiceTool,
  listVoices,
  loadCast,
  saveCast,
  pickCastVoice,
} = require('../electron/voice.cjs')
const { v2Token, secMsGec, buildSsml, fetchEdgeVoices } = require('../electron/edge.cjs')
const { TOOLS } = require('../electron/toolschemas.cjs')
const { Agent, appToolKind, missingSteps } = require('../electron/agent.cjs')
const { buildStatePrompt, buildSystemPrompt } = require('../electron/prompt.cjs')

// Windows em outro idioma (o do GitHub é em inglês) não traz voz brasileira: serve a que houver.
async function installedLocale(t) {
  const voices = await sapiCatalog()
  if (!voices.length) t.skip('este Windows não tem voz instalada')
  const found = voices.find((voice) => voice.locale.toLowerCase().startsWith('pt')) || voices[0]
  return found && found.locale
}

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

// MPEG2 Layer III, 24 kHz, 48 kbps, mono — o mesmo formato que o Edge devolve.
function mp3Buffer(frames = 100) {
  const frameLength = 144
  const buffer = Buffer.alloc(frameLength * frames)
  const header = Buffer.from([0xff, 0xf3, 0x64, 0xc0])
  for (let index = 0; index < frames; index += 1) {
    header.copy(buffer, index * frameLength)
  }
  return buffer
}

test('readWavInfo lê taxa, canais e duração', () => {
  const info = readWavInfo(wavBuffer({ seconds: 0.5 }))
  assert.equal(info.sample_rate, 22050)
  assert.equal(info.channels, 1)
  assert.equal(info.duration_s, 0.5)
  assert.equal(readWavInfo(Buffer.from('nao e wav')), null)
})

test('readMp3Info mede MP3 do Edge e pula ID3v2', () => {
  const raw = mp3Buffer(100)
  const info = readMp3Info(raw)
  assert.equal(info.sample_rate, 24000)
  assert.equal(info.channels, 1)
  assert.equal(info.bitrate_kbps, 48)
  assert.equal(info.frames, 100)
  assert.equal(info.duration_s, 2.4)
  const id3 = Buffer.alloc(10)
  id3.write('ID3', 0, 'ascii')
  id3[3] = 4
  const tagged = readMp3Info(Buffer.concat([id3, raw]))
  assert.equal(tagged.duration_s, 2.4)
  assert.equal(readMp3Info(Buffer.from('nao e mp3')), null)
})

test('token v2 do Edge bate com o vetor conhecido', () => {
  const vector = v2Token('1340108000000000006A5AA1D4EAFF4E9FB37E23D68491D6F4')
  assert.equal(
    vector,
    '81611DD14E49B480-18778858511B77DCF561FE41EBA43498A3B3D44A550D3FA0857AB7B1C9AB9BC0'
  )
  const drift = secMsGec(1761936000000 + 60000)
  const stable = secMsGec(1761936000000)
  assert.match(drift, /^[0-9A-F]{16}-[0-9A-F]{64}$/)
  assert.equal(drift, stable)
})

test('buildSsml escapa o texto e converte rate, pitch e volume', () => {
  const ssml = buildSsml({
    text: 'A & B <fala> "final"',
    voice: 'pt-BR-FranciscaNeural',
    rate: -2,
    pitch: 1,
    volume: 80,
  })
  assert.match(ssml, /<voice name='pt-BR-FranciscaNeural'>/)
  assert.match(ssml, /xml:lang='pt-BR'/)
  assert.match(ssml, /pitch='\+4Hz'/)
  assert.match(ssml, /rate='-20%'/)
  assert.match(ssml, /volume='-20%'/)
  assert.match(ssml, /A &amp; B &lt;fala&gt; &quot;final&quot;/)
  assert.doesNotMatch(ssml, /<fala>/)
})

test('catálogo Edge filtra vozes inválidas e obsoletas', async () => {
  const fetchImpl = async () => ({
    ok: true,
    json: async () => [
      {
        ShortName: 'pt-BR-FranciscaNeural',
        Locale: 'pt-BR',
        Gender: 'Female',
        Status: 'GA',
      },
      {
        ShortName: 'pt-BR-AntonioNeural',
        Locale: 'pt-BR',
        Gender: 'Male',
        Status: 'GA',
      },
      { ShortName: 'pt-BR-VelhaNeural', Locale: 'pt-BR', Gender: 'Female', Status: 'Deprecated' },
      { ShortName: 'invalida', Locale: 'pt-BR', Gender: 'Female', Status: 'GA' },
    ],
  })
  const voices = await fetchEdgeVoices({ fetchImpl })
  assert.deepEqual(
    voices.map((voice) => voice.name),
    ['pt-BR-AntonioNeural', 'pt-BR-FranciscaNeural']
  )
  assert.equal(voices[0].gender, 'male')
  await assert.rejects(
    fetchEdgeVoices({ fetchImpl: async () => ({ ok: false, status: 503 }) }),
    (error) => error.code === 'VOICE_CATALOG_FAILED'
  )
})

test('elenco: escolha determinística, menos usada, e gravação atômica', () => {
  const candidates = [{ name: 'voz-a' }, { name: 'voz-b' }]
  const first = pickCastVoice(candidates, 'Sofia', [])
  assert.equal(pickCastVoice(candidates, 'Sofia', []).name, first.name)
  const other = pickCastVoice(candidates, 'Sofia', [first.name])
  assert.notEqual(other.name, first.name)
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-cast-'))
  const castFile = path.join(dir, 'voice-cast.json')
  assert.deepEqual(loadCast(castFile), { characters: {} })
  saveCast({ characters: { Sofia: { voice: 'voz-a', provider: 'edge', rate: 0, pitch: 0 } } }, castFile)
  const loaded = loadCast(castFile)
  assert.equal(loaded.characters.Sofia.voice, 'voz-a')
  fs.writeFileSync(castFile, '{ quebrado')
  assert.deepEqual(loadCast(castFile), { characters: {} })
  fs.rmSync(dir, { recursive: true, force: true })
})

test('list_voices junta catálogo Edge e SAPI com o elenco', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-voices-'))
  const castFile = path.join(dir, 'voice-cast.json')
  saveCast({ characters: { Sofia: { voice: 'pt-BR-FranciscaNeural', provider: 'edge' } } }, castFile)
  const fetchImpl = async () => ({
    ok: true,
    json: async () => [
      { ShortName: 'pt-BR-FranciscaNeural', Locale: 'pt-BR', Gender: 'Female', Status: 'GA' },
      { ShortName: 'pt-BR-AntonioNeural', Locale: 'pt-BR', Gender: 'Male', Status: 'GA' },
    ],
  })
  const result = await listVoices({ locale: 'pt-BR', fetchImpl, force: true, castFile })
  assert.equal(result.edge_total, 2)
  assert.ok(result.voices.some((voice) => voice.name === 'pt-BR-FranciscaNeural'))
  assert.equal(result.cast.Sofia.voice, 'pt-BR-FranciscaNeural')
  const tool = await runVoiceTool(
    'list_voices',
    { locale: 'pt-BR', gender: 'female' },
    { fetchImpl, force: true, castFile }
  )
  assert.equal(tool.ok, true)
  assert.match(tool.summary, /pt-BR-FranciscaNeural \(F, edge\)/)
  assert.match(tool.summary, /Elenco atual: Sofia → pt-BR-FranciscaNeural/)
  fs.rmSync(dir, { recursive: true, force: true })
})

test('generate_voice recusa texto vazio, longo, rate e provider inválidos', async () => {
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
  await assert.rejects(
    generateVoice({ text: 'oi', provider: 'vozes' }),
    (error) => error.code === 'INVALID_PARAM'
  )
})

test('generate_voice grava WAV real pelo SAPI do Windows', async (t) => {
  const locale = await installedLocale(t)
  if (!locale) return
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-voice-test-'))
  const result = await generateVoice({
    text: 'Teste de voz do Meshloom. Uma frase curta para validar o áudio.',
    rate: -2,
    provider: 'sapi',
    locale,
    dir,
    castFile: path.join(dir, 'voice-cast.json'),
  })
  assert.ok(result.path.startsWith(dir))
  const buffer = fs.readFileSync(result.path)
  assert.equal(buffer.toString('ascii', 0, 4), 'RIFF')
  assert.equal(buffer.toString('ascii', 8, 12), 'WAVE')
  assert.ok(buffer.length > 2000, `bytes: ${buffer.length}`)
  assert.ok(result.duration_s > 0.2, `duração: ${result.duration_s}`)
  assert.ok(result.sample_rate >= 8000)
  assert.equal(result.rate, -2)
  assert.equal(result.assigned_provider, 'sapi')
  assert.equal(result.pitch_applied, false)
  assert.ok(result.voice.length > 0)
  const info = readWavInfo(buffer)
  assert.equal(info.sample_rate, result.sample_rate)
  fs.rmSync(dir, { recursive: true, force: true })
})

test('runVoiceTool devolve o caminho e o próximo passo add_audio', async (t) => {
  const locale = await installedLocale(t)
  if (!locale) return
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-voice-tool-'))
  const castFile = path.join(dir, 'voice-cast.json')
  const result = await runVoiceTool(
    'generate_voice',
    { text: 'Olá, cena.', provider: 'sapi', locale },
    { dir, castFile }
  )
  assert.equal(result.ok, true)
  assert.match(result.summary, /SAPI do Windows/)
  assert.match(result.summary, /add_audio/)
  assert.ok(fs.existsSync(result.data.path))
  const missing = await runVoiceTool('generate_voice', { text: '' }, { dir, castFile })
  assert.equal(missing.ok, false)
  assert.equal(missing.error.code, 'INVALID_PARAM')
  const unknown = await runVoiceTool('falar', {}, { dir, castFile })
  assert.equal(unknown.ok, false)
  assert.equal(unknown.error.code, 'UNSUPPORTED')
  fs.rmSync(dir, { recursive: true, force: true })
})

test('personagem reusa a voz fixada no elenco entre chamadas', async (t) => {
  const locale = await installedLocale(t)
  if (!locale) return
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-cast-synth-'))
  const castFile = path.join(dir, 'voice-cast.json')
  const options = {
    text: 'Sou a Sofia desta cena.',
    character: 'Sofia',
    provider: 'sapi',
    locale,
    dir,
    castFile,
  }
  const first = await generateVoice(options)
  assert.equal(first.cast_source, 'cast')
  const stored = loadCast(castFile).characters.Sofia
  assert.equal(stored.voice, first.assigned_voice)
  assert.equal(stored.provider, 'sapi')
  const second = await generateVoice({
    ...options,
    text: 'Ainda sou eu, a mesma voz.',
  })
  assert.equal(second.cast_source, 'stored')
  assert.equal(second.assigned_voice, first.assigned_voice)
  fs.rmSync(dir, { recursive: true, force: true })
})

test('catálogo anuncia câmera, luz, cena, render, áudio, voz e listagem', () => {
  const names = TOOLS.map((tool) => tool.function.name)
  for (const name of [
    'add_camera',
    'add_light',
    'configure_scene',
    'render_camera',
    'add_audio',
    'generate_voice',
    'list_voices',
  ]) {
    assert.ok(names.includes(name), `faltou ${name}`)
  }
  const camera = TOOLS.find((tool) => tool.function.name === 'add_camera').function
  assert.deepEqual(camera.parameters.properties.look_at.type, ['string', 'array'])
  const render = TOOLS.find((tool) => tool.function.name === 'render_camera').function
  assert.ok(render.description.includes('artifact'))
  const audio = TOOLS.find((tool) => tool.function.name === 'add_audio').function
  assert.deepEqual(audio.parameters.required, ['path'])
  const voice = TOOLS.find((tool) => tool.function.name === 'generate_voice').function
  assert.deepEqual(voice.parameters.required, ['text'])
  assert.deepEqual(voice.parameters.properties.provider.enum, ['auto', 'edge', 'sapi'])
  assert.equal(appToolKind('generate_voice'), 'voice')
  assert.equal(appToolKind('list_voices'), 'voice')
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

test('tools de voz só aparecem com add_audio no addon', () => {
  const withAudio = agentWith(['scene_digest', 'add_audio'])
    .getTools()
    .map((tool) => tool.function.name)
  assert.ok(withAudio.includes('generate_voice'))
  assert.ok(withAudio.includes('list_voices'))
  const withoutAudio = agentWith(['scene_digest', 'add_camera'])
    .getTools()
    .map((tool) => tool.function.name)
  assert.ok(!withoutAudio.includes('generate_voice'))
  assert.ok(!withoutAudio.includes('list_voices'))
})

const emptyTurn = { captures: 0, played: false, playbackActive: false }

test('pedido de fala cobra generate_voice e add_audio', () => {
  const available = ['scene_digest', 'add_audio', 'generate_voice', 'list_voices']
  const gaps = missingSteps({
    request: 'Duble o personagem com uma fala de apresentação.',
    digest: { data: { objects: [], audio: [] } },
    turn: emptyTurn,
    available,
  })
  assert.ok(gaps.some((gap) => /generate_voice/.test(gap) && /add_audio/.test(gap)), gaps)
  const done = missingSteps({
    request: 'Duble o personagem com uma fala de apresentação.',
    digest: { data: { objects: [], audio: [{ name: 'SN_Voz_Sofia', path: 'voz.mp3' }] } },
    turn: emptyTurn,
    available,
  })
  assert.ok(!done.some((gap) => /generate_voice/.test(gap)), done)
})

// O turno ao vivo de 2026-10-31: o add_audio falhou no nome acentuado, o modelo seguiu
// em frente e o turn.end saiu com gaps: [] — o áudio nunca chegou à timeline.
const FALA_AO_VIVO =
  'Crie um rosto humano realista com add_face. Depois gere uma voz pt-BR dizendo "Olá! Eu sou o Meshloom e esta é a minha boca falando." com generate_voice, sincronize os lábios com lip_sync no fps da cena, coloque o áudio na timeline com add_audio, crie uma câmera de retrato focando o rosto e renderize um frame em que a boca esteja aberta. Confira com inspect_face antes de encerrar.'

test('o pedido do turno ao vivo cobra o add_audio que não chegou na timeline', () => {
  const available = ['scene_digest', 'add_audio', 'generate_voice', 'list_voices', 'lip_sync']
  const semFaixa = missingSteps({
    request: FALA_AO_VIVO,
    digest: { data: { objects: [], audio: [] } },
    turn: emptyTurn,
    available,
  })
  assert.ok(semFaixa.some((gap) => /add_audio/.test(gap)), semFaixa)
  const comFaixa = missingSteps({
    request: FALA_AO_VIVO,
    digest: { data: { objects: [], audio: [{ name: 'SN_Voz_Narração' }] } },
    turn: emptyTurn,
    available,
  })
  assert.ok(!comFaixa.some((gap) => /add_audio/.test(gap)), comFaixa)
})

test('sem áudio no pedido não cobra fala; "muda a cor" também não silencia o gate', () => {
  const available = ['scene_digest', 'add_audio', 'generate_voice', 'list_voices']
  const mudo = missingSteps({
    request: 'Faça o personagem acenar, sem áudio.',
    digest: { data: { objects: [], audio: [] } },
    turn: emptyTurn,
    available,
  })
  assert.ok(!mudo.some((gap) => /add_audio/.test(gap)), mudo)
  const comVoz = missingSteps({
    request: 'muda a cor do rosto e dá voz ao personagem',
    digest: { data: { objects: [], audio: [] } },
    turn: emptyTurn,
    available,
  })
  assert.ok(comVoz.some((gap) => /add_audio/.test(gap)), comVoz)
})

test('prompt ensina o elenco neural quando as tools de voz existem', () => {
  const tools = [
    'scene_digest',
    'add_audio',
    'generate_voice',
    'list_voices',
    'keyframe_object',
  ]
  const digest = { data: { rev: 1, object_count: 0, objects: [], audio: [] } }
  const state = buildStatePrompt({
    digest,
    plan: [],
    config: { model: 'teste' },
    tools,
    voiceCast: {
      characters: {
        Sofia: { voice: 'pt-BR-FranciscaNeural', provider: 'edge', gender: 'female', pitch: 1, rate: 0 },
      },
    },
  })
  assert.match(state, /ELENCO DE VOZES/)
  assert.match(state, /- Sofia: pt-BR-FranciscaNeural \(edge, female, pitch 1\)/)
  const system = buildSystemPrompt({
    config: { model: 'teste' },
    tools,
  })
  assert.match(system, /VOZ NATURAL E ELENCO/)
  assert.match(system, /list_voices/)
  assert.match(system, /provider "auto" usa o Edge neural/)
  const without = buildSystemPrompt({
    config: { model: 'teste' },
    tools: ['scene_digest', 'keyframe_object'],
  })
  assert.doesNotMatch(without, /VOZ NATURAL E ELENCO/)
  assert.doesNotMatch(
    buildStatePrompt({ digest, plan: [], config: { model: 'teste' }, tools: ['scene_digest', 'keyframe_object'] }),
    /ELENCO DE VOZES/,
  )
})

test(
  'síntese Edge neural ao vivo',
  { skip: process.env.MESHLOOM_EDGE_LIVE !== '1' },
  async () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-edge-live-'))
    const result = await generateVoice({
      text: 'Teste neural do Meshloom ao vivo.',
      character: 'EdgeLive',
      provider: 'edge',
      dir,
      castFile: path.join(dir, 'voice-cast.json'),
      timeoutMs: 45000,
    })
    assert.equal(result.assigned_provider, 'edge')
    const buffer = fs.readFileSync(result.path)
    assert.ok(buffer.length > 2000, `bytes: ${buffer.length}`)
    const info = readMp3Info(buffer)
    assert.ok(info, 'MP3 inválido')
    assert.equal(info.sample_rate, 24000)
    assert.ok(info.duration_s > 0.3, `duração: ${info.duration_s}`)
    fs.rmSync(dir, { recursive: true, force: true })
  }
)

test('o card da voz decide se há clipe para reproduzir', async () => {
  const { voiceClip } = await import('../src/lib/format.js')
  const ok = {
    tool: 'generate_voice',
    status: 'ok',
    result: { data: { path: 'E:/x/.meshloom/audio/voz_Maria.wav', duration_s: 2.44 } },
  }
  assert.deepEqual(voiceClip(ok), { path: ok.result.data.path, seconds: 2.44 })
  assert.equal(voiceClip({ ...ok, result: { data: { path: 'E:/x/audio/voz.mp3' } } }).seconds, null)
  assert.equal(voiceClip({ ...ok, status: 'running' }), null)
  assert.equal(voiceClip({ ...ok, tool: 'add_audio' }), null)
  assert.equal(voiceClip({ ...ok, result: { data: { path: 'E:/x/audio/cena.blend' } } }), null)
  assert.equal(voiceClip({ ...ok, result: {} }), null)
  assert.equal(voiceClip(null), null)
})

test('mimeForPath serve áudio ao renderer', () => {
  const { mimeForPath } = require('../electron/references.cjs')
  assert.equal(mimeForPath('a/voz.wav'), 'audio/wav')
  assert.equal(mimeForPath('a/voz.MP3'), 'audio/mpeg')
  assert.equal(mimeForPath('a/voz.ogg'), 'audio/ogg')
  assert.equal(mimeForPath('a/shot.png'), 'image/png')
  assert.equal(mimeForPath('a/cena.blend'), '')
})
