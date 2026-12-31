// Confere o que o Meshloom precisa na máquina e instala o que faltar, a pedido do usuário.
const fs = require('node:fs')
const path = require('node:path')
const { spawn } = require('node:child_process')
const { findBlender } = require('./config.cjs')
const { findOpencode } = require('./opencode.cjs')
const { checkSpace, download, installArchive, programPath, programsDir, run } = require('./programs.cjs')
const { rhubarbAvailable } = require('./rhubarb.cjs')

const WINDOWS = process.platform === 'win32'
const BLENDER_MIN = [5, 0]
const OPENCODE = 'https://registry.npmjs.org/opencode-windows-x64'

// Versões testadas com o Meshloom, das fontes oficiais, com o hash do arquivo.
const SOURCES = {
  blender: {
    url: 'https://download.blender.org/release/Blender5.2/blender-5.2.2-windows-x64.zip',
    hash: '3849d17a682cba006075aaa3f3597ecb5c9c30ec31035b2e092c53e40679b535',
    root: 'blender-5.2.2-windows-x64',
    needGb: 2.5,
  },
  opencode: {
    url: OPENCODE + '/-/opencode-windows-x64-1.19.6.tgz',
    algo: 'sha512',
    hash: 'qCh34hNhX4yaNmOfXZXjxbai5Y/HXgTgWKaTk/5TfDEAs+0QWr9OFiebJU/J3tvZnCLktjsEMAXJsoYwKI2mxg==',
    root: 'package/bin',
    needGb: 0.5,
  },
  // Processador sem AVX2: o OpenCode comum morre ao abrir.
  opencodeBaseline: {
    url: OPENCODE + '-baseline/-/opencode-windows-x64-baseline-1.19.6.tgz',
    algo: 'sha512',
    hash: 'oUE9xI2iSucbdg4agPyQZeEpR3Ma06I2cchvWi6tUujSFAiLj4WjkYfMSxNRjIwOkVhDQ3Sh840bweMzRTExNg==',
    root: 'package/bin',
    needGb: 0.5,
  },
  rhubarb: {
    url: 'https://github.com/DanielSWolf/rhubarb-lip-sync/releases/download/v1.14.0/Rhubarb-Lip-Sync-1.14.0-Windows.zip',
    hash: '62fa416a8d5e382a3828ee4bef358ce520d0b4cabdeaea75a7ac266d098d1fe3',
    root: 'Rhubarb-Lip-Sync-1.14.0-Windows',
    needGb: 0.5,
  },
  // Pessoas (CC0) e animais (CC0 e CC BY), montados por blender/acervo. O arquivo-marca leva o
  // número da versão: acervo novo troca o nome e o app baixa de novo.
  acervo: {
    url: 'https://github.com/DouglasGDev/Meshloom/releases/download/acervo-1/acervo-1.zip',
    hash: '5be533ffb12e0ae5955ff4219722962e921b03b7367d7d41e9cb1c3bf0b3dc2e',
    root: 'acervo',
    needGb: 0.8,
  },
  // Kits KayKit (CC0), medidos e catalogados por blender/acervo/pecas.py.
  pecas: {
    url: 'https://github.com/DouglasGDev/Meshloom/releases/download/pecas-1/pecas-1.zip',
    hash: 'bd4a1b2f60bd632c7520fea41cf1c19eb7473c0444f0c708bd6d06817662a3ea',
    root: 'pecas',
    needGb: 0.2,
  },
  // Sons CC0 do FSD50K, cortados e nivelados por blender/acervo/sons.py.
  sons: {
    url: 'https://github.com/DouglasGDev/Meshloom/releases/download/sons-1/sons-1.zip',
    hash: 'eceac66b2d59d36780b2fcd990ca55853724bf38d1f7bcafad91f7423b92fa38',
    root: 'sons',
    needGb: 0.2,
  },
  ollama: {
    url: 'https://github.com/ollama/ollama/releases/download/v0.40.26/OllamaSetup.exe',
    hash: 'c9863bd8abebee1edc956b10513ee80e553e8a9e23c23b3b2ba342e9d4ffcd66',
    needGb: 7,
  },
}

// Com estes o app já modela, pelo modelo grátis do OpenCode. O resto é a IA local.
const BASICS = ['blender', 'opencode', 'rhubarb', 'acervo', 'pecas', 'sons']
const ACERVO_MARK = 'acervo-1.txt'
const PECAS_MARK = 'pecas-1.txt'
const SONS_MARK = 'sons-1.txt'

function blenderVersion(text) {
  const match = /Blender (\d+)\.(\d+)(?:\.(\d+))?/.exec(String(text || ''))
  return match ? match.slice(1).map((part) => Number(part || 0)) : null
}

function supportedBlender(version) {
  if (!version) return false
  return version[0] > BLENDER_MIN[0] || (version[0] === BLENDER_MIN[0] && version[1] >= BLENDER_MIN[1])
}

async function checkBlender(config) {
  const item = { id: 'blender', label: 'Blender', required: true, installable: WINDOWS }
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
  const base = { id: 'ollama', label: 'Ollama', required: true, installable: WINDOWS && isLocal(config.baseUrl) }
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
  const item = { id: 'opencode', label: 'OpenCode', required, installable: WINDOWS }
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
    installable: WINDOWS,
    state: ok ? 'ok' : 'missing',
    detail: ok ? 'instalado' : 'sem ele não há sincronia labial',
  }
}

function checkAcervo() {
  const ok = fs.existsSync(path.join(process.env.MESHLOOM_ACERVO_DIR || programPath('acervo'), ACERVO_MARK))
  return {
    id: 'acervo',
    label: 'Pessoas e animais',
    required: false,
    installable: WINDOWS,
    state: ok ? 'ok' : 'missing',
    detail: ok ? 'instalado' : 'sem ele não há gente nem bicho realista',
  }
}

function checkPecas() {
  const ok = fs.existsSync(path.join(process.env.MESHLOOM_PECAS_DIR || programPath('pecas'), PECAS_MARK))
  return {
    id: 'pecas',
    label: 'Kits de peças prontas',
    required: false,
    installable: WINDOWS,
    state: ok ? 'ok' : 'missing',
    detail: ok ? 'instalado' : 'sem eles faltam as 850 peças de jogo; as paramétricas funcionam',
  }
}

function checkSons() {
  const ok = fs.existsSync(path.join(process.env.MESHLOOM_SONS_DIR || programPath('sons'), SONS_MARK))
  return {
    id: 'sons',
    label: 'Biblioteca de sons',
    required: false,
    installable: WINDOWS,
    state: ok ? 'ok' : 'missing',
    detail: ok ? 'instalado' : 'sem ela a animação fica muda; um arquivo seu continua entrando',
  }
}

// Pronto = tem Blender e pelo menos um caminho até um modelo: o provedor escolhido ou o OpenCode.
function isReady(items) {
  const ok = (id) => items.some((item) => item.id === id && item.state === 'ok')
  return items.every((item) => !item.required || item.state === 'ok') || (ok('blender') && ok('opencode'))
}

async function checkMachine(config) {
  const items = (
    await Promise.all([
      checkBlender(config),
      checkOpencode(config.provider === 'opencode'),
      checkRhubarb(),
      checkAcervo(),
      checkPecas(),
      checkSons(),
      config.provider === 'ollama' ? checkOllama(config) : [],
    ])
  )
    .flat()
    .map((item) => ({ ...item, basic: BASICS.includes(item.id) }))
  return { items, ready: isReady(items) }
}

async function installBlender(onLine) {
  await installArchive('blender', SOURCES.blender, 'blender.exe', onLine)
}

async function installOllama(onLine) {
  fs.mkdirSync(programsDir(), { recursive: true })
  checkSpace(programsDir(), SOURCES.ollama.needGb)
  const work = fs.mkdtempSync(programPath('.baixando-'))
  try {
    const setup = path.join(work, 'OllamaSetup.exe')
    await download(SOURCES.ollama, setup, onLine)
    onLine('instalando')
    const result = await run(setup, ['/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART'], { timeoutMs: 1800000 })
    if (result.code !== 0) throw new Error(`O instalador do Ollama saiu com ${result.code}.`)
  } finally {
    fs.rmSync(work, { recursive: true, force: true, maxRetries: 5, retryDelay: 300 })
  }
}

async function startOllama(config, onLine) {
  if (!findOllama()) await installOllama(onLine)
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
  await installArchive('opencode', SOURCES.opencode, 'opencode.exe', onLine)
  if ((await checkOpencode()).state === 'ok') return
  await installArchive('opencode', SOURCES.opencodeBaseline, 'opencode.exe', onLine)
  if ((await checkOpencode()).state !== 'ok') throw new Error('O OpenCode foi baixado, mas não abriu nesta máquina.')
}

async function installRhubarb(onLine) {
  await installArchive('rhubarb', SOURCES.rhubarb, 'rhubarb.exe', onLine)
}

function installItem(id, config, onLine) {
  if (id === 'blender') return installBlender(onLine)
  if (id === 'ollama') return startOllama(config, onLine)
  if (id === 'opencode') return installOpencode(onLine)
  if (id === 'rhubarb') return installRhubarb(onLine)
  if (id === 'acervo') return installArchive('acervo', SOURCES.acervo, ACERVO_MARK, onLine)
  if (id === 'pecas') return installArchive('pecas', SOURCES.pecas, PECAS_MARK, onLine)
  if (id === 'sons') return installArchive('sons', SOURCES.sons, SONS_MARK, onLine)
  if (id.startsWith('model:') && wantedModels(config).includes(id.slice(6))) return pullModel(config, id.slice(6), onLine)
  throw new Error('Item desconhecido: ' + id)
}

// Instala em ordem e continua no próximo se um falhar. Reconfere a cada passo: ligar o
// Ollama é o que revela quais modelos faltam baixar.
async function installMissing({ getConfig, onProgress, onStatus = () => {}, basicsOnly = false }) {
  const tried = new Set()
  for (;;) {
    const status = await checkMachine(getConfig())
    onStatus(status)
    const next = status.items.find(
      (item) => item.state !== 'ok' && item.installable && !tried.has(item.id) && (item.basic || !basicsOnly)
    )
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

module.exports = { blenderVersion, checkMachine, installItem, installMissing, isReady, supportedBlender }
