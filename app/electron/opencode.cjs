// OpenCode como condutor: o cliente oficial roda o modelo (é a condição dos modelos grátis
// dele) e chama as tools do Meshloom por MCP, num servidor local com token.
const crypto = require('node:crypto')
const fs = require('node:fs')
const http = require('node:http')
const path = require('node:path')
const { spawn, execFile } = require('node:child_process')
const { programPath } = require('./programs.cjs')

// Grátis, sem login, enxerga imagem e, pela documentação deles, não guarda os dados.
const DIRECT_MODEL = 'opencode/deepseek-v4.1-flash-free'
const PREFIX = 'meshloom_'
const IDLE_MS = 180000
const MAX_BODY = 8 * 1024 * 1024

// O shim .cmd do npm exigiria shell e aspas; o .exe por trás dele não.
function findOpencode(env = process.env) {
  if (env.MESHLOOM_OPENCODE) return fs.existsSync(env.MESHLOOM_OPENCODE) ? env.MESHLOOM_OPENCODE : ''
  const name = process.platform === 'win32' ? 'opencode.exe' : 'opencode'
  // O que o Meshloom baixou é a versão testada; vem antes do que houver na máquina.
  const candidates = [programPath('opencode', name)]
  for (const dir of String(env.PATH || env.Path || '').split(path.delimiter)) {
    if (!dir) continue
    candidates.push(path.join(dir, 'node_modules', 'opencode-ai', 'bin', name))
    candidates.push(path.join(dir, name))
  }
  if (env.APPDATA) {
    candidates.push(path.join(env.APPDATA, 'npm', 'node_modules', 'opencode-ai', 'bin', name))
  }
  return candidates.find((file) => fs.existsSync(file)) || ''
}

// Modelo grátis do OpenCode dispensa conta. Com uma chave vencida salva no perfil do usuário
// ele manda a chave mesmo assim e leva 401; num perfil próprio, sem login, não há o que mandar.
function isFreeModel(model) {
  return /^opencode\/(.+-free|big-pickle)$/.test(String(model || ''))
}

function accountEnv(model, cwd) {
  return isFreeModel(model) ? { XDG_DATA_HOME: path.join(cwd, 'sem-conta'), OPENCODE_API_KEY: undefined } : {}
}

function childEnv(extra = {}) {
  const env = { ...process.env, OPENCODE_DISABLE_CLAUDE_CODE: '1', ...extra }
  // A chave de outro provedor não é assunto do OpenCode.
  delete env.MESHLOOM_API_KEY
  delete env.ELECTRON_RUN_AS_NODE
  for (const key of Object.keys(env)) if (env[key] === undefined) delete env[key]
  return env
}

// `opencode models --verbose` alterna uma linha com o id e um JSON identado.
function parseModels(text) {
  const models = []
  let id = ''
  let block = null
  for (const line of String(text || '').split(/\r?\n/)) {
    if (block) {
      block.push(line)
      if (line !== '}') continue
      try {
        const meta = JSON.parse(block.join('\n'))
        const cost = meta.cost || {}
        const caps = meta.capabilities || {}
        models.push({
          name: id,
          free: id.startsWith('opencode/') && !cost.input && !cost.output,
          vision: Boolean(caps.input && caps.input.image),
          tools: caps.toolcall !== false,
          thinking: Boolean(caps.reasoning),
          parameterSize: '',
        })
      } catch {
        // Bloco ilegível: o modelo fica fora da lista em vez de derrubar a consulta.
      }
      block = null
    } else if (line === '{' && id) {
      block = [line]
    } else if (/^[\w.-]+\/\S+$/.test(line.trim())) {
      id = line.trim()
    }
  }
  return models
    .filter((model) => model.tools)
    .sort((a, b) => b.free - a.free || b.vision - a.vision || a.name.localeCompare(b.name))
}

function listOpencodeModels() {
  const exe = findOpencode()
  if (!exe) {
    return Promise.resolve({ ok: false, error: 'OpenCode não está instalado. Instale pelo quadro "esta máquina", em Ajustes.' })
  }
  return new Promise((resolve) => {
    execFile(
      exe,
      ['models', '--verbose'],
      { env: childEnv(), timeout: 45000, windowsHide: true, maxBuffer: 64 * 1024 * 1024 },
      (error, stdout) => {
        const info = parseModels(stdout)
        if (!info.length) {
          resolve({ ok: false, error: error ? String(error.message).split('\n')[0] : 'O OpenCode não listou modelos.' })
          return
        }
        resolve({ ok: true, models: info.map((model) => model.name), info })
      }
    )
  })
}

// MCP "streamable HTTP" no mínimo que o OpenCode usa: POST com JSON-RPC, resposta em JSON.
class ToolServer {
  constructor({ tools, callTool, instructions = '' }) {
    this.tools = tools
    this.callTool = callTool
    this.instructions = instructions
    this.token = crypto.randomBytes(24).toString('hex')
    this.queue = Promise.resolve()
    this.active = 0
    this.pending = 0
    this.server = http.createServer((req, res) => this.handle(req, res))
    // Um render passa dos 5 min que o Node dá por padrão a uma requisição.
    this.server.requestTimeout = 0
  }

  listen() {
    return new Promise((resolve, reject) => {
      this.server.once('error', reject)
      this.server.listen(0, '127.0.0.1', () => {
        this.url = `http://127.0.0.1:${this.server.address().port}/mcp`
        resolve(this)
      })
    })
  }

  close() {
    this.server.closeAllConnections()
    this.server.close()
  }

  authorized(req) {
    const given = Buffer.from(String(req.headers.authorization || ''))
    const expected = Buffer.from('Bearer ' + this.token)
    return given.length === expected.length && crypto.timingSafeEqual(given, expected)
  }

  handle(req, res) {
    const end = (status, body) => {
      res.writeHead(status, { 'content-type': 'application/json' })
      res.end(body === undefined ? undefined : JSON.stringify(body))
    }
    if (!this.authorized(req)) return end(401)
    if (req.method !== 'POST') return end(405)
    const chunks = []
    let size = 0
    req.on('data', (chunk) => {
      size += chunk.length
      if (size > MAX_BODY) req.destroy()
      else chunks.push(chunk)
    })
    req.on('end', async () => {
      let message
      try {
        message = JSON.parse(Buffer.concat(chunks).toString('utf8'))
      } catch {
        return end(400, { jsonrpc: '2.0', id: null, error: { code: -32700, message: 'JSON inválido' } })
      }
      if (!message || message.id === undefined) return end(202)
      try {
        end(200, { jsonrpc: '2.0', id: message.id, result: await this.dispatch(message) })
      } catch (error) {
        const failure = { code: error.rpc || -32603, message: String(error.message || error) }
        end(200, { jsonrpc: '2.0', id: message.id, error: failure })
      }
    })
  }

  async dispatch({ method, params = {} }) {
    if (method === 'initialize') {
      return {
        protocolVersion: params.protocolVersion || '2025-06-18',
        capabilities: { tools: {} },
        serverInfo: { name: 'meshloom', version: '1' },
        ...(this.instructions ? { instructions: this.instructions } : {}),
      }
    }
    if (method === 'ping') return {}
    if (method === 'tools/list') {
      return {
        tools: this.tools.map(({ function: fn }) => ({
          name: fn.name,
          description: fn.description,
          inputSchema: fn.parameters || { type: 'object', properties: {} },
        })),
      }
    }
    if (method === 'tools/call') {
      // Uma por vez: o Blender é um só e a ordem das peças importa.
      this.pending += 1
      // Quem espera (o vídeo) solta a vez quando chega outra chamada.
      const hurry = () => this.pending > 1
      const run = this.queue.then(async () => {
        this.active += 1
        try {
          return await this.callTool(String(params.name || ''), params.arguments || {}, hurry)
        } finally {
          this.active -= 1
          this.pending -= 1
        }
      })
      this.queue = run.catch(() => {})
      return run
    }
    throw Object.assign(new Error('Método desconhecido: ' + method), { rpc: -32601 })
  }
}

function mcpEntry({ url, token }) {
  return {
    type: 'remote',
    url,
    headers: { Authorization: 'Bearer ' + token },
    oauth: false,
    enabled: true,
    timeout: 1800000,
  }
}

function runConfig({ url, token, prompt }) {
  // O modelo só alcança as tools do Meshloom: shell, arquivos e web do OpenCode negados.
  const permission = { '*': 'deny', [PREFIX + '*']: 'allow' }
  return {
    mcp: {
      meshloom: mcpEntry({ url, token }),
    },
    agent: { meshloom: { mode: 'primary', description: 'Modelador do Meshloom', prompt, permission } },
    share: 'disabled',
    autoupdate: false,
    snapshot: false,
  }
}

// O OpenCode do usuário, como ele é, com o Meshloom somado às ferramentas. Vai por variável
// de ambiente: a configuração salva dele não muda. Shell, edição e pasta de fora ficam negados:
// o modelo que tentava uma dessas deixava a peça parada esperando um clique.
function directConfig({ url, token }) {
  // doom_loop: a mesma chamada três vezes seguidas abria uma pergunta em inglês no meio da conversa.
  return { mcp: { meshloom: mcpEntry({ url, token }) }, permission: { bash: 'deny', edit: 'deny', external_directory: 'deny', doom_loop: 'deny' } }
}

// A janela de limite do OpenCode é uma animação de tela cheia, a uns 300 KB por segundo, e isso trava
// máquina fraca. Usa as preferências dele mesmo ("toggle animations" e "don't show again"), num
// estado só nosso: o limite continua escrito na conversa, o Meshloom avisa e cita a assinatura, e o
// que a pessoa mudar ali dentro continua valendo.
const QUIET = { animations_enabled: false, go_upsell_dont_show: true }

function quietState(base) {
  const home = path.join(base, 'estado')
  const file = path.join(home, 'opencode', 'kv.json')
  let saved = {}
  try {
    saved = JSON.parse(fs.readFileSync(file, 'utf8'))
  } catch {
    // Primeira vez, ou arquivo ilegível: começa do zero.
  }
  if (Object.keys(QUIET).some((key) => !(key in saved))) {
    fs.mkdirSync(path.dirname(file), { recursive: true })
    fs.writeFileSync(file, JSON.stringify({ ...QUIET, ...saved }), 'utf8')
  }
  return home
}

function directSpec({ base, model, server, instructions }) {
  const cwd = path.join(base, 'conversa')
  fs.mkdirSync(cwd, { recursive: true })
  fs.writeFileSync(path.join(cwd, 'AGENTS.md'), instructions, 'utf8')
  return {
    cwd,
    args: ['-m', model],
    env: childEnv({ XDG_STATE_HOME: quietState(base), ...accountEnv(model, base), OPENCODE_CONFIG_CONTENT: JSON.stringify(directConfig(server)) }),
  }
}

// Os grátis mudam com o tempo. Se o escolhido saiu do ar, vai outro grátis, de preferência com visão.
function pickFreeModel(wanted, listing) {
  if (!isFreeModel(wanted) || !listing || !listing.ok || listing.models.includes(wanted)) return wanted
  const free = listing.info.filter((model) => model.free)
  const pick = free.find((model) => model.vision) || free[0]
  return pick ? pick.name : wanted
}

// O OpenCode anexa a imagem quando o caminho dela chega como texto colado (medido no 1.19.6:
// aparece "[Image 1]"). Digitado, o mesmo caminho vira só texto.
function pasteFiles(paths) {
  return paths.map((file) => `\u001b[200~${file}\u001b[201~`)
}

function explainFailure(text) {
  const raw = String(text || '')
  if (/free usage limit|FreeUsageLimit/i.test(raw)) {
    return {
      code: 'FREE_LIMIT',
      message: 'O OpenCode recusou o modelo grátis para este pedido.',
      hint: 'Ele responde "limite grátis atingido", mas costuma atender o próprio OpenCode na mesma hora: os grátis são reservados ao uso direto dele. Use-o pelo botão OpenCode, no topo, ou escolha outro modelo em Ajustes.',
    }
  }
  if (/api key has expired|api_key_expired|authentication_error|invalid api key|\b401\b/i.test(raw)) {
    return {
      code: 'AUTH',
      message: 'A chave do OpenCode salva nesta máquina expirou ou não vale mais.',
      hint: 'Crie outra no console do OpenCode e rode "opencode auth login" num terminal; ou escolha um modelo grátis em Ajustes, que não usa conta.',
    }
  }
  if (/model not found|ProviderModelNotFound/i.test(raw)) {
    return {
      code: 'MODEL',
      message: 'O OpenCode não conhece esse modelo.',
      hint: 'Clique em "listar" nos Ajustes e escolha um da lista; os grátis mudam com o tempo.',
    }
  }
  const clean = raw.replace(/\u001b\[[0-9;]*m/g, '').trim()
  return { code: 'OPENCODE', message: 'O OpenCode falhou: ' + (clean.slice(0, 300) || 'saiu sem explicar.'), hint: '' }
}

// Roda uma mensagem e devolve {reason: 'done'|'stopped'|'error', sessionId, failure}.
function runOpencode({ exe, cwd, model, session, message, files = [], server, prompt, signal, onText, onStep, idleMs = IDLE_MS }) {
  return new Promise((resolve) => {
    fs.mkdirSync(cwd, { recursive: true })
    const args = ['run', '--pure', '--print-logs', '--log-level', 'ERROR', '--format', 'json']
    args.push('--title', 'Meshloom', '--agent', 'meshloom', '-m', model)
    if (session) args.push('-s', session)
    for (const file of files) args.push('-f', file)
    const child = spawn(exe, args, {
      cwd,
      env: childEnv({
        ...accountEnv(model, cwd),
        OPENCODE_CONFIG_CONTENT: JSON.stringify(runConfig({ url: server.url, token: server.token, prompt })),
      }),
      stdio: ['pipe', 'pipe', 'pipe'],
      windowsHide: true,
    })
    let sessionId = session || ''
    let failure = null
    let pending = ''
    let errors = ''
    let settled = false
    let lastEvent = Date.now()
    const finish = (reason) => {
      if (settled) return
      settled = true
      clearInterval(watch)
      if (signal) signal.removeEventListener('abort', onAbort)
      if (child.exitCode === null) child.kill()
      resolve({ reason, sessionId, failure })
    }
    const fail = (text) => {
      failure = failure || explainFailure(text)
      finish('error')
    }
    const onAbort = () => finish('stopped')
    const watch = setInterval(() => {
      if (server.active > 0) lastEvent = Date.now()
      if (Date.now() - lastEvent < idleMs) return
      failure = {
        code: 'TIMEOUT',
        message: `O modelo ficou ${Math.round(idleMs / 1000)} s sem responder pelo OpenCode.`,
        hint: 'Tente de novo ou escolha outro modelo em Ajustes.',
      }
      finish('error')
    }, 500)
    if (signal) {
      if (signal.aborted) return finish('stopped')
      signal.addEventListener('abort', onAbort)
    }
    child.on('error', (error) => fail(error.message))
    child.stdin.on('error', () => {})
    // Pelo stdin, não por argumento: sem limite de tamanho e sem aspas para escapar.
    child.stdin.end(message)
    child.stdout.setEncoding('utf8')
    child.stdout.on('data', (chunk) => {
      lastEvent = Date.now()
      pending += chunk
      let index
      while ((index = pending.indexOf('\n')) >= 0) {
        const line = pending.slice(0, index).trim()
        pending = pending.slice(index + 1)
        let event
        try {
          event = JSON.parse(line)
        } catch {
          continue
        }
        if (event.sessionID) sessionId = event.sessionID
        const part = event.part || {}
        if (event.type === 'text' && part.text && onText) onText(part.text)
        else if (event.type === 'step_finish' && onStep) onStep(part.tokens || {})
        else if (event.type === 'error') return fail(JSON.stringify(event.error || {}))
      }
    })
    child.stderr.setEncoding('utf8')
    child.stderr.on('data', (chunk) => {
      errors = (errors + chunk).slice(-8000)
      // O OpenCode re-tenta em silêncio quando o modelo grátis é recusado; esperar não resolve.
      if (/free usage limit reached/i.test(errors)) fail(errors)
    })
    child.on('exit', (code) => {
      // stdout pode ter sobra depois do exit; o close fecha a conta.
      child.once('close', () => (code === 0 ? finish('done') : fail(errors)))
    })
  })
}

module.exports = {
  DIRECT_MODEL,
  directConfig,
  directSpec,
  accountEnv,
  isFreeModel,
  PREFIX,
  ToolServer,
  explainFailure,
  findOpencode,
  listOpencodeModels,
  parseModels,
  pasteFiles,
  pickFreeModel,
  runConfig,
  runOpencode,
}
