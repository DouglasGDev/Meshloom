// Confere o que o Meshloom precisa na máquina e instala o que faltar, a pedido do usuário.
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { spawn } = require('node:child_process')
const { findBlender } = require('./config.cjs')
const { findOpencode } = require('./opencode.cjs')
const { rhubarbAvailable } = require('./rhubarb.cjs')

const BLENDER_MIN = [5, 0]
// Versão em que o addon foi testado; a mais nova do winget pode mudar a API do bpy.
const BLENDER_PIN = '5.2'
const RHUBARB_URL =
  'https://github.com/DanielSWolf/rhubarb-lip-sync/releases/download/v1.14.0/Rhubarb-Lip-Sync-1.14.0-Windows.zip'
const RHUBARB_DIR = process.env.MESHLOOM_RHUBARB_DIR || path.join(__dirname, 'bin', 'rhubarb')

// Roda um programa e devolve {code, out}. Nunca rejeita: ausência é resposta, não exceção.
function run(exe, args, { timeoutMs = 20000, onLine, shell = false, cwd } = {}) {
  return new Promise((resolve) => {
    let out = ''
    let child
    try {
      child = spawn(exe, args, { windowsHide: true, shell, cwd, stdio: ['ignore', 'pipe', 'pipe'] })
    } catch (error) {
      resolve({ code: -1, out: String(error.message || error) })
      return
    }
    const timer = setTimeout(() => child.kill(), timeoutMs)
    const read = (chunk) => {
      const text = String(chunk)
      out = (out + text).slice(-20000)
      if (!onLine) return
      const last = text.split(/[\r\n]+/).map((line) => line.trim()).filter((line) => /\w/.test(line)).pop()
      if (last) onLine(last.slice(0, 160))
    }
    child.stdout.on('data', read)
    child.stderr.on('data', read)
    child.on('error', (error) => {
      clearTimeout(timer)
      resolve({ code: -1, out: String(error.message || error) })
    })
    child.on('close', (code) => {
      clearTimeout(timer)
      resolve({ code, out })
    })
  })
}

function blenderVersion(text) {
  const match = /Blender (\d+)\.(\d+)(?:\.(\d+))?/.exec(String(text || ''))
  return match ? match.slice(1).map((part) => Number(part || 0)) : null
}

function supportedBlender(version) {
  if (!version) return false
  return version[0] > BLENDER_MIN[0] || (version[0] === BLENDER_MIN[0] && version[1] >= BLENDER_MIN[1])
}

async function checkBlender(config) {
  const item = { id: 'blender', label: 'Blender', required: true, installable: true }
  const exe = config.blenderPath && fs.existsSync(config.blenderPath) ? config.blenderPath : findBlender()
  if (!exe) return { ...item, state: 'missing', detail: 'não encontrado' }
  const version = blenderVersion((await run(exe, ['--version'])).out)
  if (!version) return { ...item, state: 'broken', detail: 'não respondeu a --version', path: exe }
  if (!supportedBlender(version)) {
    return { ...item, state: 'broken', detail: `${version.join('.')} é antigo; precisa do 5.0 ou mais novo`, path: exe }
  }
  return { ...item, state: 'ok', detail: version.join('.'), path: exe }
}

async function ollamaTags(baseUrl) {
  try {
    const res = await fetch(baseUrl.replace(/\/+$/, '') + '/api/tags', { signal: AbortSignal.timeout(4000) })
    if (!res.ok) return null
    return ((await res.json()).models || []).map((model) => model.name)
  } catch {
    return null
  }
}

function findOllama() {
  const places = [path.join(process.env.LOCALAPPDATA || '', 'Programs', 'Ollama', 'ollama.exe')]
  for (const dir of String(process.env.PATH || process.env.Path || '').split(path.delimiter)) {
    if (dir) places.push(path.join(dir, process.platform === 'win32' ? 'ollama.exe' : 'ollama'))
  }
  return places.find((file) => fs.existsSync(file)) || ''
}

function isLocal(baseUrl) {
  try {
    return ['127.0.0.1', 'localhost', '[::1]'].includes(new URL(baseUrl).hostname)
  } catch {
    return false
  }
}

const hasModel = (names, model) => names.includes(model) || names.includes(model + ':latest')

function wantedModels(config) {
  return [...new Set([config.model, config.visionModel].map((name) => String(name || '').trim()).filter(Boolean))]
}

async function checkOllama(config) {
  const base = { id: 'ollama', label: 'Ollama', required: true, installable: isLocal(config.baseUrl) }
  const names = await ollamaTags(config.baseUrl)
  if (!names) {
    const installed = isLocal(config.baseUrl) && Boolean(findOllama())
    return [
      {
        ...base,
        state: installed ? 'broken' : 'missing',
        detail: installed ? 'instalado, mas desligado' : base.installable ? 'não encontrado' : `${config.baseUrl} não responde`,
      },
    ]
  }
  return [
    { ...base, state: 'ok', detail: 'respondendo' },
    ...wantedModels(config).map((model) => ({
      id: 'model:' + model,
      label: 'modelo ' + model,
      required: model === config.model,
      installable: true,
      state: hasModel(names, model) ? 'ok' : 'missing',
      detail: hasModel(names, model) ? 'baixado' : 'não baixado',
    })),
  ]
}

async function checkOpencode(required = true) {
  const item = { id: 'opencode', label: 'OpenCode', required, installable: true }
  const exe = findOpencode()
  if (!exe) return { ...item, state: 'missing', detail: 'não encontrado' }
  const result = await run(exe, ['--version'])
  const version = /\d+\.\d+\.\d+/.exec(result.out)
  if (result.code !== 0 || !version) return { ...item, state: 'broken', detail: 'instalado pela metade', path: exe }
  return { ...item, state: 'ok', detail: version[0], path: exe }
}

function checkRhubarb() {
  const ok = rhubarbAvailable()
  return {
    id: 'rhubarb',
    label: 'Rhubarb (fala)',
    required: false,
    installable: process.platform === 'win32',
    state: ok ? 'ok' : 'missing',
    detail: ok ? 'instalado' : 'sem ele não há sincronia labial',
  }
}

async function checkMachine(config) {
  const checks = [checkBlender(config), config.provider === 'ollama' ? checkOllama(config) : []]
  checks.push(checkOpencode(config.provider === 'opencode'), checkRhubarb())
  const items = (await Promise.all(checks)).flat()
  return { items, ready: items.every((item) => !item.required || item.state === 'ok') }
}

const WINGET = ['--exact', '--silent', '--accept-package-agreements', '--accept-source-agreements', '--disable-interactivity']

async function winget(id, onLine, version) {
  const args = ['install', '--id', id, ...WINGET, ...(version ? ['--version', version] : [])]
  const result = await run('winget', args, { timeoutMs: 1800000, onLine })
  if (result.code === -1) throw new Error('O winget não existe nesta máquina; instale o "Instalador de Aplicativo" da Microsoft Store.')
  if (result.code !== 0) throw new Error(result.out.trim().split(/\r?\n/).pop() || `winget saiu com ${result.code}`)
}

async function installBlender(onLine) {
  const listed = await run('winget', ['show', '--id', 'BlenderFoundation.Blender', '--exact', '--versions', '--disable-interactivity', '--accept-source-agreements'], { timeoutMs: 60000 })
  const pinned = listed.out.split(/\r?\n/).map((line) => line.trim()).find((line) => line.startsWith(BLENDER_PIN + '.'))
  await winget('BlenderFoundation.Blender', onLine, pinned)
  if (!findBlender()) throw new Error('O instalador terminou, mas o Blender não apareceu em Arquivos de Programas.')
}

async function startOllama(config, onLine) {
  if (!findOllama()) await winget('Ollama.Ollama', onLine)
  if (await ollamaTags(config.baseUrl)) return
  onLine('ligando o Ollama')
  const exe = findOllama()
  if (!exe) throw new Error('O instalador terminou, mas o Ollama não apareceu.')
  spawn(exe, ['serve'], { detached: true, stdio: 'ignore', windowsHide: true }).unref()
  for (let attempt = 0; attempt < 40; attempt += 1) {
    await new Promise((resolve) => setTimeout(resolve, 500))
    if (await ollamaTags(config.baseUrl)) return
  }
  throw new Error('O Ollama foi iniciado, mas não respondeu em 20 s.')
}

async function pullModel(config, model, onLine) {
  const res = await fetch(config.baseUrl.replace(/\/+$/, '') + '/api/pull', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ model, stream: true }),
  })
  if (!res.ok) throw new Error(`O Ollama recusou o download (HTTP ${res.status}).`)
  let buffer = ''
  let done = false
  const decoder = new TextDecoder()
  for await (const chunk of res.body) {
    buffer += decoder.decode(chunk, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop()
    for (const line of lines.filter(Boolean)) {
      const step = JSON.parse(line)
      if (step.error) throw new Error(step.error)
      if (step.status === 'success') done = true
      onLine(step.total ? `baixando ${Math.floor(((step.completed || 0) / step.total) * 100)}%` : step.status)
    }
  }
  if (!done) throw new Error('O download parou antes do fim.')
}

async function installOpencode(onLine) {
  const exe = findOpencode()
  const script = exe && path.join(path.dirname(path.dirname(exe)), 'postinstall.mjs')
  if (script && fs.existsSync(script)) {
    // Caso comum: o npm bloqueou o postinstall e o binário certo nunca foi ligado.
    onLine('completando a instalação')
    await run('node', [script], { timeoutMs: 120000, cwd: path.dirname(script), onLine })
    if ((await checkOpencode()).state === 'ok') return
  }
  if ((await run('npm', ['--version'], { shell: true })).code !== 0) {
    await winget('OpenJS.NodeJS.LTS', onLine)
    throw new Error('O Node.js foi instalado; feche e abra o Meshloom e clique de novo para concluir o OpenCode.')
  }
  const result = await run('npm', ['install', '-g', 'opencode-ai'], { shell: true, timeoutMs: 600000, onLine })
  if (result.code !== 0) throw new Error(result.out.trim().split(/\r?\n/).pop() || 'O npm falhou.')
  const after = await checkOpencode()
  if (after.state !== 'ok') throw new Error('O npm terminou, mas o OpenCode não respondeu: ' + after.detail)
}

async function installRhubarb(onLine) {
  const work = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-rhubarb-'))
  try {
    onLine('baixando 83 MB')
    const res = await fetch(RHUBARB_URL)
    if (!res.ok) throw new Error(`O GitHub respondeu HTTP ${res.status}.`)
    const zip = path.join(work, 'rhubarb.zip')
    fs.writeFileSync(zip, Buffer.from(await res.arrayBuffer()))
    onLine('extraindo')
    // O tar do Windows abre zip; o do Git, que pode vir antes no PATH, não.
    const tar = path.join(process.env.SystemRoot || 'C:\\Windows', 'System32', 'tar.exe')
    const result = await run(tar, ['-xf', zip, '-C', work], { timeoutMs: 120000 })
    if (result.code !== 0) throw new Error('Não consegui extrair o pacote: ' + result.out.trim().slice(0, 160))
    const folder = fs.readdirSync(work).find((name) => fs.existsSync(path.join(work, name, 'rhubarb.exe')))
    if (!folder) throw new Error('O pacote baixado não tem rhubarb.exe.')
    fs.mkdirSync(RHUBARB_DIR, { recursive: true })
    for (const name of ['rhubarb.exe', 'res', 'LICENSE.md']) {
      fs.cpSync(path.join(work, folder, name), path.join(RHUBARB_DIR, name), { recursive: true })
    }
  } finally {
    fs.rmSync(work, { recursive: true, force: true })
  }
}

function installItem(id, config, onLine) {
  if (id === 'blender') return installBlender(onLine)
  if (id === 'ollama') return startOllama(config, onLine)
  if (id === 'opencode') return installOpencode(onLine)
  if (id === 'rhubarb') return installRhubarb(onLine)
  if (id.startsWith('model:') && wantedModels(config).includes(id.slice(6))) return pullModel(config, id.slice(6), onLine)
  throw new Error('Item desconhecido: ' + id)
}

// Instala em ordem e continua no próximo se um falhar. Reconfere a cada passo: ligar o
// Ollama é o que revela quais modelos faltam baixar.
async function installMissing({ getConfig, onProgress }) {
  const tried = new Set()
  for (;;) {
    const status = await checkMachine(getConfig())
    const next = status.items.find((item) => item.state !== 'ok' && item.installable && !tried.has(item.id))
    if (!next) return status
    tried.add(next.id)
    onProgress({ id: next.id, phase: 'instalando', detail: '' })
    try {
      await installItem(next.id, getConfig(), (detail) => onProgress({ id: next.id, phase: 'instalando', detail }))
      onProgress({ id: next.id, phase: 'pronto', detail: '' })
    } catch (error) {
      onProgress({ id: next.id, phase: 'erro', detail: String((error && error.message) || error) })
    }
  }
}

module.exports = { blenderVersion, checkMachine, checkOpencode, installItem, installMissing, supportedBlender }
