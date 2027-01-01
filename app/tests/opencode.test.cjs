const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { ToolServer, accountEnv, directSpec, explainFailure, findOpencode, parseModels, pickFreeModel, runConfig } = require('../electron/opencode.cjs')
const { blenderVersion, supportedBlender } = require('../electron/setup.cjs')
const { launchSpec } = require('../electron/engine.cjs')

const TOOLS = [{ function: { name: 'add_shape', description: 'cria', parameters: { type: 'object', properties: {} } } }]

async function withServer(callTool, body) {
  const server = await new ToolServer({ tools: TOOLS, callTool }).listen()
  const rpc = async (message, token = server.token) => {
    const res = await fetch(server.url, {
      method: 'POST',
      headers: { authorization: 'Bearer ' + token },
      body: JSON.stringify({ jsonrpc: '2.0', ...message }),
    })
    const text = await res.text()
    return { status: res.status, body: text ? JSON.parse(text) : null }
  }
  try {
    await body(rpc, server)
  } finally {
    server.close()
  }
}

test('servidor de tools recusa quem não tem o token', async () => {
  await withServer(async () => assert.fail('não podia executar'), async (rpc) => {
    const res = await rpc({ id: 1, method: 'tools/call', params: { name: 'add_shape' } }, 'errado')
    assert.equal(res.status, 401)
  })
})

test('servidor fala MCP: initialize, lista, chamada, notificação e método desconhecido', async () => {
  const calls = []
  const callTool = async (name, args) => {
    calls.push([name, args])
    return { content: [{ type: 'text', text: 'ok' }], isError: false }
  }
  await withServer(callTool, async (rpc) => {
    const init = await rpc({ id: 1, method: 'initialize', params: { protocolVersion: '2025-11-25' } })
    assert.equal(init.body.result.protocolVersion, '2025-11-25')
    assert.equal((await rpc({ method: 'notifications/initialized' })).status, 202)
    const list = await rpc({ id: 2, method: 'tools/list' })
    assert.deepEqual(list.body.result.tools[0].inputSchema, { type: 'object', properties: {} })
    const done = await rpc({ id: 3, method: 'tools/call', params: { name: 'add_shape', arguments: { kind: 'lathe' } } })
    assert.equal(done.body.result.content[0].text, 'ok')
    assert.deepEqual(calls, [['add_shape', { kind: 'lathe' }]])
    assert.equal((await rpc({ id: 4, method: 'resources/list' })).body.error.code, -32601)
  })
})

test('chamadas simultâneas rodam uma por vez e a falha de uma não trava a fila', async () => {
  let running = 0
  let peak = 0
  const callTool = async (name) => {
    running += 1
    peak = Math.max(peak, running)
    await new Promise((resolve) => setTimeout(resolve, 15))
    running -= 1
    if (name === 'quebra') throw new Error('quebrou')
    return { content: [] }
  }
  await withServer(callTool, async (rpc) => {
    const call = (id, name) => rpc({ id, method: 'tools/call', params: { name } })
    const [bad, good] = await Promise.all([call(1, 'quebra'), call(2, 'add_shape'), call(3, 'add_shape')])
    assert.equal(peak, 1)
    assert.equal(bad.body.error.message, 'quebrou')
    assert.deepEqual(good.body.result, { content: [] })
  })
})

test('o agente do OpenCode só alcança as tools do Meshloom', () => {
  const config = runConfig({ url: 'http://127.0.0.1:1/mcp', token: 't', prompt: 'p' })
  assert.deepEqual(config.agent.meshloom.permission, { '*': 'deny', 'meshloom_*': 'allow' })
  assert.equal(config.share, 'disabled')
})

test('lista de modelos põe os grátis com visão na frente e descarta quem não chama tool', () => {
  const model = (id, cost, image, toolcall = true) =>
    `${id}\n${JSON.stringify({ cost: { input: cost, output: cost }, capabilities: { toolcall, input: { image } } }, null, 2)}`
  const out = [
    model('opencode/pago', 1, true),
    model('opencode/cego-free', 0, false),
    model('ollama/local', 0, true),
    model('opencode/ve-free', 0, true),
    model('opencode/sem-tool-free', 0, true, false),
  ].join('\n')
  const models = parseModels(out)
  assert.deepEqual(models.map((m) => m.name), ['opencode/ve-free', 'opencode/cego-free', 'ollama/local', 'opencode/pago'])
  assert.deepEqual(models.map((m) => m.free), [true, true, false, false])
})

test('limite grátis e chave vencida viram aviso com saída', () => {
  assert.equal(explainFailure('AI_APICallError: Free usage limit reached. Free models').code, 'FREE_LIMIT')
  assert.equal(explainFailure('{"code":"api_key_expired"}').code, 'AUTH')
  assert.equal(explainFailure('').code, 'OPENCODE')
})

test('modelo grátis roda sem a conta salva; pago e local usam o perfil do usuário', () => {
  for (const model of ['opencode/deepseek-v4.1-flash-free', 'opencode/big-pickle']) {
    const env = accountEnv(model, 'pasta')
    assert.equal(env.XDG_DATA_HOME, path.join('pasta', 'sem-conta'))
    assert.ok('OPENCODE_API_KEY' in env && env.OPENCODE_API_KEY === undefined)
  }
  assert.deepEqual(accountEnv('opencode/gpt-5.4', 'pasta'), {})
  assert.deepEqual(accountEnv('ollama/algo-free', 'pasta'), {})
})

test('grátis fora do ar é trocado por outro grátis; pago nunca é trocado', () => {
  const info = [
    { name: 'opencode/cego-free', free: true, vision: false },
    { name: 'opencode/olho-free', free: true, vision: true },
    { name: 'opencode/pago', free: false, vision: true },
  ]
  const listing = { ok: true, info, models: info.map((model) => model.name) }
  assert.equal(pickFreeModel('opencode/sumiu-free', listing), 'opencode/olho-free')
  assert.equal(pickFreeModel('opencode/cego-free', listing), 'opencode/cego-free')
  assert.equal(pickFreeModel('opencode/outro-pago', listing), 'opencode/outro-pago')
  assert.equal(pickFreeModel('opencode/sumiu-free', { ok: false }), 'opencode/sumiu-free')
  assert.equal(pickFreeModel('opencode/sumiu-free', null), 'opencode/sumiu-free')
})

test('o terminal embutido desliga as animações, e respeita quem ligar de novo', () => {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'mesh-oc-'))
  const spec = () => directSpec({ base, model: 'opencode/x-free', server: { url: 'http://127.0.0.1:1/mcp', token: 't' }, instructions: 'oi' })
  const file = path.join(spec().env.XDG_STATE_HOME, 'opencode', 'kv.json')
  assert.deepEqual(JSON.parse(fs.readFileSync(file, 'utf8')), { animations_enabled: false, go_upsell_dont_show: true })
  fs.writeFileSync(file, '{"animations_enabled":true,"go_upsell_dont_show":true,"theme":"x"}')
  spec()
  assert.deepEqual(JSON.parse(fs.readFileSync(file, 'utf8')), { animations_enabled: true, go_upsell_dont_show: true, theme: 'x' })
  fs.rmSync(base, { recursive: true, force: true })
})

test('conversa direta soma o Meshloom sem negar o resto e grava as instruções', () => {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-direto-'))
  try {
    const server = { url: 'http://127.0.0.1:1/mcp', token: 't' }
    const spec = directSpec({ base, model: 'opencode/x-free', server, instructions: 'regras' })
    const config = JSON.parse(spec.env.OPENCODE_CONFIG_CONTENT)
    assert.equal(config.mcp.meshloom.url, server.url)
    assert.deepEqual(config.permission, { bash: 'deny', edit: 'deny', external_directory: 'deny', doom_loop: 'deny' })
    assert.equal(config.agent, undefined)
    assert.equal(spec.env.XDG_DATA_HOME, path.join(base, 'sem-conta'))
    assert.equal(fs.readFileSync(path.join(spec.cwd, 'AGENTS.md'), 'utf8'), 'regras')
  } finally {
    fs.rmSync(base, { recursive: true, force: true })
  }
})

test('acha o executável real atrás do atalho do npm', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-oc-'))
  try {
    const bin = path.join(dir, 'node_modules', 'opencode-ai', 'bin')
    fs.mkdirSync(bin, { recursive: true })
    const exe = path.join(bin, process.platform === 'win32' ? 'opencode.exe' : 'opencode')
    fs.writeFileSync(exe, '')
    assert.equal(findOpencode({ PATH: dir }), exe)
    assert.equal(findOpencode({ PATH: '' }), '')
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

test('versão do Blender: 5.0 em diante serve, 4.x não', () => {
  assert.deepEqual(blenderVersion('Blender 5.2.2 LTS\n\tbuild date'), [5, 2, 2])
  assert.equal(supportedBlender([5, 0, 0]), true)
  assert.equal(supportedBlender([4, 5, 1]), false)
  assert.equal(supportedBlender(blenderVersion('erro')), false)
})

test('motor sobe em background por padrão e com janela quando pedido', () => {
  const exe = process.execPath
  assert.equal(launchSpec(exe).args[0], '--background')
  assert.equal(launchSpec(exe, { headless: false }).args.includes('--background'), false)
  assert.equal(launchSpec('').code, 'BLENDER_MISSING')
})
