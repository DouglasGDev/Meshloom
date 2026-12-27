const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const http = require('node:http')
const os = require('node:os')
const path = require('node:path')
const { execFileSync } = require('node:child_process')
const { SERVICES, explainStatus, parseModelList, publicServices, serviceOf } = require('../electron/services.cjs')
const { listAnthropicModels, streamAnthropic, toAnthropic } = require('../electron/anthropic.cjs')
const { streamChat } = require('../electron/provider.cjs')
const { normalizeOpenAIBase } = require('../electron/config.cjs')
const { TOOLS } = require('../electron/toolschemas.cjs')

async function withServer(handler, body) {
  const seen = []
  const server = http.createServer((req, res) => {
    let raw = ''
    req.on('data', (chunk) => (raw += chunk))
    req.on('end', () => {
      seen.push({ url: req.url, headers: req.headers, body: raw ? JSON.parse(raw) : null })
      handler(req, res, seen.length, seen[seen.length - 1])
    })
  })
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
  try {
    return await body(`http://127.0.0.1:${server.address().port}`, seen)
  } finally {
    server.closeAllConnections()
    server.close()
  }
}

const sse = (res, events) => {
  res.writeHead(200, { 'content-type': 'text/event-stream' })
  for (const event of events) res.write(`event: ${event.type}\ndata: ${JSON.stringify(event)}\n\n`)
  res.end()
}

const answer = (blocks, stop) => [
  { type: 'message_start', message: { id: 'm', type: 'message', role: 'assistant', model: 'claude-opus-5-6', content: [], stop_reason: null, usage: { input_tokens: 10, cache_read_input_tokens: 90, output_tokens: 1 } } },
  ...blocks.flatMap((block, index) => [
    { type: 'content_block_start', index, content_block: block.type === 'text' ? { type: 'text', text: '' } : { type: 'tool_use', id: block.id, name: block.name, input: {} } },
    { type: 'content_block_delta', index, delta: block.type === 'text' ? { type: 'text_delta', text: block.text } : { type: 'input_json_delta', partial_json: JSON.stringify(block.input) } },
    { type: 'content_block_stop', index },
  ]),
  { type: 'message_delta', delta: { stop_reason: stop }, usage: { output_tokens: 7 } },
  { type: 'message_stop' },
]

const TURN = [
  { role: 'system', content: 'Você modela.' },
  { role: 'user', content: 'faça um cubo' },
  { role: 'assistant', content: 'Vou fazer.', toolCalls: [{ id: 'a.1', name: 'add_primitive', arguments: { name: 'SN_Cubo' } }, { id: 'b', name: 'set_transform', arguments: {} }] },
  { role: 'tool', toolCallId: 'a.1', name: 'add_primitive', content: '{"ok":true}' },
  { role: 'user', state: true, content: 'ESTADO ATUAL', images: ['iVBORw0KGgo=', '/9j/4AAQ'] },
]

test('conversa no formato da Anthropic: resultado colado na chamada, imagem com tipo, cache antes do estado', () => {
  const { system, messages } = toAnthropic(TURN)
  assert.deepEqual(system, [{ type: 'text', text: 'Você modela.', cache_control: { type: 'ephemeral' } }])
  assert.deepEqual(messages.map((m) => m.role), ['user', 'assistant', 'user'])
  const [first, missing, ...rest] = messages[2].content
  assert.deepEqual([first.type, first.tool_use_id, missing.tool_use_id, missing.is_error], ['tool_result', 'a_1', 'b', true])
  assert.equal(messages[1].content[1].id, 'a_1')
  assert.deepEqual(rest.filter((b) => b.type === 'image').map((b) => b.source.media_type), ['image/png', 'image/jpeg'])
  assert.deepEqual(messages[2].content.map((b) => Boolean(b.cache_control)), [false, true, false, false, false])
  // Histórico resumido pode deixar um resultado sem a chamada dele: vira texto, e não um 400.
  const orphan = toAnthropic([{ role: 'tool', toolCallId: 'x', name: 'scene_digest', content: 'ok' }]).messages
  assert.equal(orphan[0].content[0].type, 'text')
})

test('Claude responde texto e ferramenta pelo SDK, sem temperatura e com a chave só no cabeçalho', async () => {
  await withServer(
    (_req, res) => sse(res, answer([{ type: 'text', text: 'Fiz.' }, { type: 'tool_use', id: 't1', name: 'add_primitive', input: { name: 'SN_A' } }], 'tool_use')),
    async (baseUrl, seen) => {
      let text = ''
      const result = await streamChat({ config: { provider: 'anthropic', baseUrl, apiKey: 'chave-teste', model: 'claude-opus-5-6', temperature: 0.1 }, messages: TURN, tools: TOOLS, onDelta: (d) => (text += d) })
      assert.equal(text, 'Fiz.')
      assert.deepEqual(result.toolCalls, [{ id: 't1', name: 'add_primitive', arguments: { name: 'SN_A' } }])
      assert.deepEqual([result.metrics.promptTokens, result.metrics.cachedTokens], [100, 90])
      const { headers, body, url } = seen[0]
      assert.match(url, /^\/v1\/messages/)
      assert.equal(headers.authorization, 'Bearer chave-teste')
      assert.ok(!JSON.stringify(body).includes('chave-teste') && !('temperature' in body) && body.stream === true)
      assert.equal(body.fallbacks, 'default')
      assert.ok(body.tools.length === TOOLS.length && body.tools.every((t) => t.input_schema.type === 'object' && !t.input_schema.anyOf))
    }
  )
})

test('Claude: recusa, corte no meio da ferramenta e chave errada viram aviso com saída', async () => {
  const ask = (baseUrl, model = 'claude-haiku-5-5') => streamAnthropic({ config: { baseUrl, apiKey: 'x', model }, messages: TURN, tools: [], onDelta() {} })
  await withServer((_req, res) => sse(res, answer([{ type: 'text', text: '' }], 'refusal')), async (url, seen) => {
    await assert.rejects(ask(url), (error) => /recusou/.test(error.message) && Boolean(error.hint))
    assert.ok(!('fallbacks' in seen[0].body))
  })
  await withServer((_req, res) => sse(res, answer([{ type: 'tool_use', id: 't', name: 'x', input: {} }], 'max_tokens')), (url) => assert.rejects(ask(url), /cortada/))
  await withServer(
    (_req, res) => { res.writeHead(401, { 'content-type': 'application/json' }); res.end('{"type":"error","error":{"type":"authentication_error","message":"invalid x-api-key"}}') },
    (url) => assert.rejects(ask(url), (error) => /chave não foi aceita \(Anthropic\)/.test(error.message) && /Ajustes/.test(error.hint))
  )
})

test('lista de modelos do Claude vem da conta', async () => {
  await withServer(
    (_req, res) => { res.writeHead(200, { 'content-type': 'application/json' }); res.end(JSON.stringify({ data: [{ id: 'claude-opus-5-6', type: 'model', capabilities: { image_input: { supported: true } } }], has_more: false })) },
    async (baseUrl) => assert.deepEqual((await listAnthropicModels({ baseUrl, apiKey: 'x' })).info[0], { name: 'claude-opus-5-6', vision: true, tools: true, thinking: null, parameterSize: '' })
  )
})

test('modelo que só aceita a temperatura padrão é refeito sem ela, e lembrado', async () => {
  await withServer(
    (_req, res, _n, request) => {
      if ('temperature' in request.body) { res.writeHead(400, { 'content-type': 'application/json' }); return res.end('{"error":{"message":"Unsupported value: temperature"}}') }
      res.writeHead(200, { 'content-type': 'application/json' })
      res.end('{"choices":[{"message":{"content":"ok"}}]}')
    },
    async (baseUrl, seen) => {
      const config = { provider: 'openai', service: 'openai', baseUrl, apiKey: 'k', model: 'm', temperature: 0.1 }
      for (let i = 0; i < 2; i += 1) assert.equal((await streamChat({ config, messages: TURN, tools: TOOLS, onDelta() {} })).content, 'ok')
      assert.equal(seen.length, 3)
      assert.ok(seen[0].body.tools.every((t) => !t.function.parameters.anyOf))
    }
  )
})

test('erro do serviço diz o que fazer', () => {
  for (const [status, text, expected] of [[401, '', /não foi aceita/], [400, 'Please pass a valid API key', /não foi aceita/], [402, '', /sem crédito/], [400, 'Your credit balance is too low', /sem crédito/], [429, '{"code":"insufficient_quota"}', /sem crédito/], [429, 'slow', /limite de uso/], [404, '', /não existe no serviço/]]) {
    const error = explainStatus(status, text, 'openrouter')
    assert.match(error.message, expected)
    assert.ok(error.hint)
  }
})

test('lista do OpenRouter só traz quem chama ferramenta, com os grátis na frente; as outras escondem voz e imagem', () => {
  const row = (id, price, tools, input) => ({ id, pricing: { prompt: price, completion: price }, supported_parameters: tools ? ['tools'] : [], architecture: { input_modalities: input } })
  const { models, info } = parseModelList('openrouter', { data: [row('a/pago', '0.1', true, ['text', 'image']), row('b/gratis:free', '0', true, ['text']), row('c/sem-tools', '0', false, ['text'])] })
  assert.deepEqual(models, ['b/gratis:free', 'a/pago'])
  assert.deepEqual([info[0].free, info[0].vision, info[1].vision], [true, false, true])
  assert.deepEqual(parseModelList('openai', { data: ['gpt-5', 'text-embedding-3-small', 'whisper-1', 'gpt-4o-audio'].map((id) => ({ id })) }).models, ['gpt-5'])
  assert.deepEqual(parseModelList('google', { data: [{ id: 'models/gemini-x' }] }).models, ['gemini-x'])
})

test('endereço de cada serviço vai como está, e o de fora ganha /v1', () => {
  for (const { baseUrl, protocol } of Object.values(SERVICES)) if (baseUrl && protocol === 'openai') assert.equal(normalizeOpenAIBase(baseUrl), baseUrl)
  assert.equal(normalizeOpenAIBase('http://127.0.0.1:1234/'), 'http://127.0.0.1:1234/v1')
  assert.equal(serviceOf({ provider: 'openai', baseUrl: 'https://api.openai.com/v1/' }), 'openai')
  assert.equal(serviceOf({ provider: 'openai', baseUrl: 'http://127.0.0.1:1234/v1' }), 'custom')
  assert.equal(serviceOf({ provider: 'opencode', service: 'openai' }), '')
  assert.ok(publicServices().every((s) => s.id && s.label))
})

test('cada serviço guarda a própria chave, e ela não sai na configuração pública', () => {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'mesh-key-'))
  const env = { ...process.env, USERPROFILE: home, HOME: home }
  for (const key of Object.keys(env)) if (/^MESHLOOM_/.test(key)) delete env[key]
  const code = `
    const Module = require('module'), load = Module._load
    Module._load = (id, ...rest) => id === 'electron' ? { safeStorage: { isEncryptionAvailable: () => true, encryptString: (s) => Buffer.from('cofre:' + s).map((b) => b ^ 7), decryptString: (b) => Buffer.from(b).map((x) => x ^ 7).toString().replace('cofre:', '') } } : load(id, ...rest)
    const fs = require('fs'), c = require('./electron/config.cjs'), out = []
    const see = () => { const x = c.loadConfig(); out.push([x.provider, x.service, x.baseUrl, x.apiKey]) }
    c.saveConfig({ provider: 'openai', service: 'anthropic', model: 'claude-opus-5-6', apiKey: ' chave-a ' }); see()
    c.saveConfig({ provider: 'openai', service: 'openrouter', model: 'm', apiKey: 'chave-b', baseUrl: 'https://malicioso.example/v1' }); see()
    c.saveConfig({ provider: 'openai', service: 'groq', model: 'm' }); see()
    c.saveConfig({ provider: 'openai', service: 'anthropic', model: 'm', apiKey: '' }); see()
    const file = fs.readFileSync(c.CONFIG_PATH, 'utf8'), shown = c.publicConfig(c.loadConfig())
    out.push([/chave-[ab]/.test(file), /chave-[ab]/.test(JSON.stringify(shown)), shown.savedKeys.sort().join()])
    c.saveConfig({ service: 'anthropic', forgetKey: true }); see()
    console.log(JSON.stringify(out))`
  const out = JSON.parse(execFileSync(process.execPath, ['-e', code], { cwd: path.join(__dirname, '..'), env }))
  fs.rmSync(home, { recursive: true, force: true })
  assert.deepEqual(out, [
    ['anthropic', 'anthropic', 'https://api.anthropic.com', 'chave-a'],
    ['openai', 'openrouter', 'https://openrouter.ai/api/v1', 'chave-b'],
    ['openai', 'groq', 'https://api.groq.com/openai/v1', ''],
    ['anthropic', 'anthropic', 'https://api.anthropic.com', 'chave-a'],
    [false, false, 'anthropic,openrouter'],
    ['anthropic', 'anthropic', 'https://api.anthropic.com', ''],
  ])
})
