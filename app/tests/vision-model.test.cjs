const test = require('node:test')
const assert = require('node:assert')
const fs = require('node:fs')
const http = require('node:http')
const os = require('node:os')
const path = require('node:path')
const { execFileSync } = require('node:child_process')
const { parseCapabilities, modelCapabilities, DEFAULTS, VISION_KEEP_ALIVE } = require('../electron/config.cjs')
const { isFreeModel } = require('../electron/opencode.cjs')
const { streamChat } = require('../electron/provider.cjs')
const { buildSystemPrompt } = require('../electron/prompt.cjs')
const { Agent } = require('../electron/agent.cjs')

const CAPS = {
  'seer:4b': ['completion', 'vision', 'tools'],
  'blind:3b': ['completion', 'tools'],
  'thinker:8b': ['completion', 'vision', 'tools', 'thinking'],
}

function digestFixture() {
  return {
    sceneRev: 4,
    data: {
      rev: 4,
      object_count: 0,
      objects: [],
      frame: 1,
      frame_range: [1, 24],
      fps: 24,
      material_details: [],
      materials: [],
    },
  }
}

async function withShowServer(handler) {
  let shows = 0
  const server = http.createServer((req, res) => {
    let body = ''
    req.on('data', (chunk) => {
      body += chunk
    })
    req.on('end', () => {
      if (req.url !== '/api/show') {
        res.writeHead(404)
        res.end('{}')
        return
      }
      shows += 1
      const model = JSON.parse(body || '{}').model
      const caps = CAPS[model]
      if (!caps) {
        res.writeHead(404, { 'content-type': 'application/json' })
        res.end(JSON.stringify({ error: 'model not found' }))
        return
      }
      res.writeHead(200, { 'content-type': 'application/json' })
      res.end(JSON.stringify({ capabilities: caps, details: { parameter_size: '4.0B' } }))
    })
  })
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
  const baseUrl = `http://127.0.0.1:${server.address().port}`
  try {
    await handler({ baseUrl, shows: () => shows })
  } finally {
    server.close()
  }
}

test('capabilities do provedor viram visão, tools e thinking', () => {
  assert.deepEqual(parseCapabilities({ capabilities: ['vision', 'Tools'], details: { parameter_size: '8.2B' } }), {
    vision: true,
    tools: true,
    thinking: false,
    parameterSize: '8.2B',
  })
  const blind = parseCapabilities({ capabilities: ['completion', 'tools'] })
  assert.equal(blind.vision, false)
  assert.equal(parseCapabilities({}).vision, false)
  assert.equal(parseCapabilities(null).vision, false)
})

test('padrão do Meshloom é o OpenCode com um modelo grátis, que não pede login', () => {
  assert.equal(DEFAULTS.provider, 'opencode')
  assert.ok(isFreeModel(DEFAULTS.model))
  assert.equal(DEFAULTS.vision, true)
  assert.equal(DEFAULTS.think, false)
})

test('modelo local gravado sem o aviso volta ao padrão; confirmado, fica', () => {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'mesh-cfg-'))
  const env = { ...process.env, USERPROFILE: home, HOME: home }
  for (const key of Object.keys(env)) if (/^MESHLOOM_/.test(key)) delete env[key]
  const run = (code) =>
    JSON.parse(execFileSync(process.execPath, ['-e', `const c=require('./electron/config.cjs');${code}`], { cwd: path.join(__dirname, '..'), env }))
  const file = path.join(home, '.meshloom', 'config.json')
  fs.mkdirSync(path.dirname(file), { recursive: true })
  const old = { provider: 'ollama', model: 'qwen3-vl:4b-instruct', temperature: 0.4 }
  fs.writeFileSync(file, JSON.stringify(old))
  const show = 'const x=c.loadConfig();console.log(JSON.stringify([x.provider,x.model,x.temperature]))'
  assert.deepEqual(run(show), ['opencode', DEFAULTS.model, 0.4])
  // Mexer em outra coisa não reativa o local por baixo.
  run('console.log(JSON.stringify(c.saveConfig({temperature:0.2}).ok))')
  assert.deepEqual(run(show), ['opencode', DEFAULTS.model, 0.2])
  run("console.log(JSON.stringify(c.saveConfig({provider:'ollama',model:'m:1'}).ok))")
  assert.deepEqual(run(show), ['ollama', 'm:1', 0.2])
  fs.rmSync(home, { recursive: true, force: true })
})

test('modelCapabilities lê /api/show do Ollama e marca o que é cego', async () => {
  await withShowServer(async ({ baseUrl }) => {
    const seer = await modelCapabilities({ provider: 'ollama', baseUrl, model: 'seer:4b' })
    assert.equal(seer.ok, true)
    assert.equal(seer.known, true)
    assert.equal(seer.vision, true)
    assert.equal(seer.tools, true)
    assert.equal(seer.thinking, false)

    const blind = await modelCapabilities({ provider: 'ollama', baseUrl, model: 'blind:3b' })
    assert.equal(blind.known, true)
    assert.equal(blind.vision, false)

    const missing = await modelCapabilities({ provider: 'ollama', baseUrl, model: 'nao:existe' })
    assert.equal(missing.ok, false)
    assert.equal(missing.known, false)
    assert.match(missing.error, /HTTP 404/)

    const offline = await modelCapabilities({ provider: 'ollama', baseUrl: 'http://127.0.0.1:1', model: 'seer:4b' })
    assert.equal(offline.ok, false)
    assert.equal(offline.known, false)
  })
})

test('provedor OpenAI não tem como medir capacidade e não bloqueia visão', async () => {
  const openai = await modelCapabilities({
    provider: 'openai',
    baseUrl: 'http://127.0.0.1:9/v1',
    model: 'qualquer-modelo',
  })
  assert.equal(openai.ok, true)
  assert.equal(openai.known, false)
  assert.equal(openai.vision, null)
})

test('agente mede a capacidade uma vez por modelo e avisa quando o modelo não vê', async () => {
  await withShowServer(async ({ baseUrl, shows }) => {
    const events = []
    const agent = new Agent({
      bridge: { connected: false },
      emit: (event) => events.push(event),
      getConfig: () => ({ provider: 'ollama', baseUrl, model: 'blind:3b', vision: true, visionModel: 'seer:4b' }),
      session: { id: 'ses_test' },
    })
    const config = agent.getConfig()
    assert.equal(await agent.visionCapable('blind:3b', config), false)
    assert.equal(await agent.visionCapable('blind:3b', config), false)
    assert.equal(shows(), 1)
    assert.equal(await agent.visionCapable('seer:4b', config), true)
    assert.equal(shows(), 2)

    const caps = events.find((event) => event.type === 'model.caps')
    assert.equal(caps.data.model, 'blind:3b')
    assert.equal(caps.data.vision, false)
    const warning = events.find((event) => event.type === 'error' && event.data.scope === 'model')
    assert.match(warning.data.message, /não tem visão/)
  })
})

test('revisão visual usa o modelo de visão e cai para o do loop se ele for cego', async () => {
  const agent = new Agent({
    bridge: { connected: false },
    emit: () => {},
    getConfig: () => ({}),
    session: { id: 'ses_test' },
  })
  const loop = { model: 'seer:4b', visionModel: 'inspetor:8b', numCtx: 32768 }
  assert.equal(agent.visionConfigFor(loop).model, 'inspetor:8b')
  assert.equal(agent.visionConfigFor({ model: 'seer:4b', visionModel: '' }).model, 'seer:4b')
  assert.equal(agent.visionConfigFor({ model: 'seer:4b', visionModel: 'seer:4b' }).model, 'seer:4b')
  assert.equal(agent.visionConfigFor(loop).visionModel, 'inspetor:8b')
})

test('modelo de visão próprio revisa em contexto pequeno e fixo', () => {
  const agent = new Agent({ bridge: { connected: false }, emit: () => {}, getConfig: () => ({}), session: { id: 's' } })
  const loop = { model: 'seer:4b', visionModel: 'inspetor:8b', numCtx: 32768 }
  const review = agent.visionConfigFor(loop)
  assert.equal(review.numCtx, 8192)
  assert.equal(loop.numCtx, 32768)
  // trocar num_ctx no MESMO modelo invalida o KV do Ollama e obriga re-prefill:
  // sem modelo de visão separado o contexto do loop tem que passar intacto.
  assert.equal(agent.visionConfigFor({ model: 'seer:4b', visionModel: 'seer:4b', numCtx: 32768 }).numCtx, 32768)
  assert.equal(agent.visionConfigFor({ model: 'seer:4b', visionModel: '', numCtx: 32768 }).numCtx, 32768)
})

test('aquecimento prepara o loop com o prompt de sistema real sem carregar o revisor', async () => {
  const calls = []
  const live = http.createServer((req, res) => {
    let body = ''
    req.on('data', (chunk) => {
      body += chunk
    })
    req.on('end', () => {
      calls.push({ url: req.url, payload: JSON.parse(body || '{}') })
      res.writeHead(200, { 'content-type': 'application/x-ndjson' })
      res.end(JSON.stringify({ message: { role: 'assistant', content: '' }, done: true }) + '\n')
    })
  })
  await new Promise((resolve) => live.listen(0, '127.0.0.1', resolve))
  const agent = new Agent({
    bridge: {
      connected: true,
      call: async () => ({
        ok: true,
        sceneRev: 1,
        data: { rev: 1, object_count: 0, objects: [], frame: 1, frame_range: [1, 1], fps: 24, materials: [], material_details: [] },
      }),
    },
    emit: () => {},
    getConfig: () => ({
      provider: 'ollama',
      baseUrl: `http://127.0.0.1:${live.address().port}`,
      model: 'seer:4b',
      visionModel: 'inspetor:8b',
      vision: true,
      temperature: 0.1,
      numCtx: 32768,
    }),
    session: { id: 's' },
  })
  agent.visionCapable = async () => true
  const result = await agent.warm()
  live.close()

  assert.equal(result.ok, true)
  const loopCall = calls.find((call) => call.url === '/api/chat')
  assert.equal(loopCall.payload.model, 'seer:4b')
  assert.equal(loopCall.payload.options.num_ctx, 32768)
  assert.equal(loopCall.payload.options.num_predict, 1)
  assert.ok(loopCall.payload.tools.length > 0)
  assert.match(loopCall.payload.messages[0].content, /Meshloom/)
  // o revisor residente divide a placa e derruba o loop: só a capacidade é medida.
  assert.equal(calls.filter((call) => call.url === '/api/generate').length, 0)
  assert.deepEqual(
    calls.map((call) => call.payload.model),
    ['seer:4b']
  )
})

test('sem Blender conectado o aquecimento ainda carrega o modelo do loop', async () => {
  const calls = []
  const live = http.createServer((req, res) => {
    let body = ''
    req.on('data', (chunk) => {
      body += chunk
    })
    req.on('end', () => {
      calls.push({ url: req.url, payload: JSON.parse(body || '{}') })
      res.writeHead(200, { 'content-type': 'application/json' })
      res.end(JSON.stringify({ response: '', done: true }))
    })
  })
  await new Promise((resolve) => live.listen(0, '127.0.0.1', resolve))
  const agent = new Agent({
    bridge: { connected: false },
    emit: () => {},
    getConfig: () => ({
      provider: 'ollama',
      baseUrl: `http://127.0.0.1:${live.address().port}`,
      model: 'seer:4b',
      visionModel: '',
      vision: true,
      numCtx: 32768,
    }),
    session: { id: 's' },
  })
  agent.visionCapable = async () => true
  const result = await agent.warm()
  live.close()
  assert.equal(result.ok, true)
  assert.equal(calls.length, 1)
  assert.equal(calls[0].url, '/api/generate')
  assert.equal(calls[0].payload.model, 'seer:4b')
})

test('prompt admite a verdade quando a visão está desligada', () => {
  // O prompt estático não recebe mais nem o texto do pedido nem a contagem de
  // anexos: qualquer um dos dois mudaria o prefixo entre turnos (#77).
  const base = { config: {}, tools: [] }
  const off = buildSystemPrompt({ ...base, visionOn: false })
  assert.match(off, /você NÃO recebe a imagem/)
  assert.doesNotMatch(off, /capture_viewport é seu olho/)
  assert.doesNotMatch(off, /A captura vem com uma "Revisão visual automática"/)
  assert.match(off, /Sem revisão visual nesta configuração/)
  assert.match(off, /você recebe só o brief em texto/)
  assert.doesNotMatch(off, /Use a imagem e o brief/)

  const on = buildSystemPrompt({ ...base, visionOn: true })
  assert.match(on, /Use a imagem e o brief para modelar/)
  assert.match(on, /a revisão visual compara a captura com a referência/)
})

test('chamadas de visão devolvem a VRAM com keep_alive curto', async () => {
  const bodies = []
  const live = http.createServer((req, res) => {
    let body = ''
    req.on('data', (chunk) => {
      body += chunk
    })
    req.on('end', () => {
      bodies.push(JSON.parse(body || '{}'))
      res.writeHead(200, { 'content-type': 'application/x-ndjson' })
      res.end(JSON.stringify({ message: { role: 'assistant', content: 'ok' }, done: true }) + '\n')
    })
  })
  await new Promise((resolve) => live.listen(0, '127.0.0.1', resolve))
  const config = { provider: 'ollama', baseUrl: `http://127.0.0.1:${live.address().port}`, model: 'inspetor:8b', numCtx: 8192 }
  await streamChat({
    config,
    messages: [{ role: 'user', content: 'revise' }],
    signal: new AbortController().signal,
    maxTokens: 220,
    keepAlive: VISION_KEEP_ALIVE,
    onDelta: () => {},
  })
  await streamChat({
    config,
    messages: [{ role: 'user', content: 'gire' }],
    tools: [],
    signal: new AbortController().signal,
    onDelta: () => {},
  })
  live.close()
  assert.equal(bodies[0].keep_alive, '10s')
  assert.equal(bodies[0].options.num_ctx, 8192)
  assert.equal(bodies[1].keep_alive, '30m')
})

test('a revisão devolve o veredito com o custo da chamada', async () => {
  const live = http.createServer((req, res) => {
    let body = ''
    req.on('data', (chunk) => {
      body += chunk
    })
    req.on('end', () => {
      res.writeHead(200, { 'content-type': 'application/x-ndjson' })
      res.end(
        JSON.stringify({
          message: { role: 'assistant', content: 'DEFEITO: SN_Torso está flutuando' },
          done: true,
          prompt_eval_count: 1890,
          prompt_eval_duration: 2400000000,
          eval_count: 220,
          eval_duration: 5200000000,
          load_duration: 33474000000,
          total_duration: 47167000000,
        }) + '\n'
      )
    })
  })
  await new Promise((resolve) => live.listen(0, '127.0.0.1', resolve))
  const events = []
  const agent = new Agent({
    bridge: { connected: false },
    emit: (event) => events.push(event),
    getConfig: () => ({}),
    session: { id: 'ses_test' },
  })
  try {
    const outcome = await agent.reviewCapture(
      { base64: 'AAAA', artifactId: 'art_1', label: 'frente' },
      digestFixture(),
      {
        provider: 'ollama',
        baseUrl: `http://127.0.0.1:${live.address().port}`,
        model: 'inspetor:8b',
        numCtx: 8192,
      }
    )
    assert.equal(outcome.text, 'DEFEITO: SN_Torso está flutuando')
    assert.equal(outcome.loadMs, 33474)
    assert.ok(Number.isFinite(outcome.ms), 'a espera do usuário é finita')
  } finally {
    live.close()
  }
  const review = events.find((event) => event.type === 'vision.review')
  assert.equal(review.data.artifactId, 'art_1')
  assert.equal(review.data.metrics.promptEvalMs, 2400)
  assert.equal(review.data.metrics.loadMs, 33474)
})
