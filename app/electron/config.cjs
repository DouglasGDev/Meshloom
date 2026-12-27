const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { listOpencodeModels } = require('./opencode.cjs')
const { programPath } = require('./programs.cjs')

const DIR = path.join(os.homedir(), '.meshloom')
const CONFIG_PATH = path.join(DIR, 'config.json')

const DEFAULTS = {
  provider: 'ollama',
  baseUrl: 'http://127.0.0.1:11434',
  model: 'qwen3-vl:4b-instruct',
  visionModel: 'qwen3-vl:8b-instruct',
  vision: true,
  visionReview: true,
  think: false,
  temperature: 0.1,
  numCtx: 32768,
  blenderPath: '',
  comfyUrl: 'http://127.0.0.1:8000',
}

const PANEL_TOKEN_LIMIT = 12000

// Revisão e brief recebem uma imagem e respondem ~220 tokens. Herdar o num_ctx do
// loop (32k) faz o Ollama alocar KV que a placa de 8 GB não tem. 8192 é o dobro do
// maior prompt de revisão medido (1 890 tokens). Precisa ser fixo: mudar num_ctx
// entre chamadas do mesmo modelo invalida o cache de KV e obriga re-prefill.
const VISION_NUM_CTX = 8192

// O revisor não pode segurar a VRAM depois de responder. Medido numa RTX 4060 de
// 8 GB: com os dois residentes o loop decodifica a 3,3-4,8 tok/s contra ~38 tok/s
// das iterações antes da primeira revisão. O keep_alive curto resolve a residência
// e não resolveu a decodificação (re-medido 2026-10-31: 2,7-6,1 tok/s depois da
// primeira revisão com o revisor já fora do /api/ps) - ver docs/07-latency.md.
// Pagar o load do revisor a cada captura (33 474 ms e 31 678 ms nas duas revisões
// do mesmo turno) continua mais barato que tê-lo por perto.
const VISION_KEEP_ALIVE = '10s'

function findBlender() {
  const root = path.join(process.env.ProgramFiles || 'C:\\Program Files', 'Blender Foundation')
  let versions = []
  try {
    versions = fs.readdirSync(root).filter((name) => /^Blender [5-9]\.\d+$/.test(name))
  } catch {
    // Sem Blender em Arquivos de Programas: resta o que o Meshloom baixou.
  }
  // 5.2 é a versão testada; depois dela, a mais nova que houver.
  versions.sort((a, b) => b.endsWith(' 5.2') - a.endsWith(' 5.2') || b.localeCompare(a, 'en', { numeric: true }))
  const installed = versions.map((name) => path.join(root, name, 'blender.exe'))
  return [...installed, programPath('blender', 'blender.exe')].find((exe) => fs.existsSync(exe)) || ''
}

function readFile() {
  try {
    return JSON.parse(fs.readFileSync(CONFIG_PATH, 'utf8'))
  } catch {
    return {}
  }
}

function decryptKey(saved) {
  if (!saved.apiKeyEnc) return saved.apiKey || ''
  try {
    const { safeStorage } = require('electron')
    return safeStorage.decryptString(Buffer.from(saved.apiKeyEnc, 'base64'))
  } catch {
    return ''
  }
}

function loadConfig() {
  const saved = readFile()
  const config = { ...DEFAULTS, ...saved }
  delete config.apiKeyEnc
  delete config.apiKey
  config.apiKey = process.env.MESHLOOM_API_KEY || decryptKey(saved)
  if (process.env.MESHLOOM_PROVIDER) config.provider = process.env.MESHLOOM_PROVIDER
  if (process.env.MESHLOOM_BASE_URL) config.baseUrl = process.env.MESHLOOM_BASE_URL
  if (process.env.MESHLOOM_MODEL) config.model = process.env.MESHLOOM_MODEL
  if (process.env.MESHLOOM_VISION_MODEL) config.visionModel = process.env.MESHLOOM_VISION_MODEL
  if (process.env.MESHLOOM_VISION_REVIEW) {
    config.visionReview = !/^(0|false|off|no)$/i.test(process.env.MESHLOOM_VISION_REVIEW)
  }
  if (process.env.MESHLOOM_NUM_CTX) {
    const numCtx = Number(process.env.MESHLOOM_NUM_CTX)
    if (Number.isFinite(numCtx)) config.numCtx = Math.min(131072, Math.max(2048, numCtx))
  }
  if (!config.blenderPath || !fs.existsSync(config.blenderPath)) config.blenderPath = findBlender()
  if (process.env.MESHLOOM_BLENDER) config.blenderPath = process.env.MESHLOOM_BLENDER
  if (process.env.MESHLOOM_COMFY_URL) config.comfyUrl = process.env.MESHLOOM_COMFY_URL
  return config
}

function publicConfig(config) {
  return {
    provider: config.provider,
    baseUrl: config.baseUrl,
    model: config.model,
    visionModel: config.visionModel,
    vision: config.vision,
    think: config.think,
    temperature: config.temperature,
    numCtx: config.numCtx,
    blenderPath: config.blenderPath,
    comfyUrl: config.comfyUrl,
    hasApiKey: Boolean(config.apiKey),
    contextTokenBudget: PANEL_TOKEN_LIMIT,
  }
}

function validateDraft(draft) {
  const errors = []
  if (!['ollama', 'openai', 'opencode'].includes(draft.provider)) errors.push('Provedor inválido.')
  let url
  try {
    url = new URL(draft.baseUrl)
    if (!['http:', 'https:'].includes(url.protocol)) throw new Error('protocol')
  } catch {
    errors.push('URL do provedor inválida.')
  }
  if (typeof draft.model !== 'string' || !draft.model.trim() || draft.model.length > 120) {
    errors.push('Modelo inválido.')
  }
  if (
    draft.visionModel !== undefined &&
    (typeof draft.visionModel !== 'string' || draft.visionModel.length > 120)
  ) {
    errors.push('Modelo de visão inválido.')
  }
  if (typeof draft.temperature !== 'number' || draft.temperature < 0 || draft.temperature > 1) {
    errors.push('Temperatura fora de 0–1.')
  }
  if (
    draft.numCtx !== undefined &&
    (!Number.isInteger(draft.numCtx) || draft.numCtx < 2048 || draft.numCtx > 131072)
  ) {
    errors.push('Contexto num_ctx fora de 2048–131072.')
  }
  if (draft.comfyUrl !== undefined) {
    try {
      const comfy = new URL(draft.comfyUrl)
      if (!['http:', 'https:'].includes(comfy.protocol)) throw new Error('protocol')
    } catch {
      errors.push('URL do ComfyUI inválida.')
    }
  }
  return errors
}

function saveConfig(draft) {
  const current = loadConfig()
  const next = { ...current }
  if (draft.provider !== undefined) next.provider = draft.provider
  if (draft.baseUrl !== undefined) next.baseUrl = draft.baseUrl.trim()
  if (draft.model !== undefined) next.model = draft.model.trim()
  if (draft.visionModel !== undefined) next.visionModel = draft.visionModel.trim()
  if (draft.vision !== undefined) next.vision = Boolean(draft.vision)
  if (draft.think !== undefined) next.think = Boolean(draft.think)
  if (draft.temperature !== undefined) next.temperature = Number(draft.temperature)
  if (draft.numCtx !== undefined) next.numCtx = Number(draft.numCtx)
  if (draft.blenderPath !== undefined) next.blenderPath = draft.blenderPath.trim()
  if (draft.comfyUrl !== undefined) next.comfyUrl = draft.comfyUrl.trim() || DEFAULTS.comfyUrl
  const errors = validateDraft(next)
  if (errors.length) return { ok: false, errors }

  const toWrite = {
    provider: next.provider,
    baseUrl: next.baseUrl,
    model: next.model,
    visionModel: next.visionModel,
    vision: next.vision,
    think: next.think,
    temperature: next.temperature,
    numCtx: next.numCtx,
    blenderPath: next.blenderPath,
    comfyUrl: next.comfyUrl,
  }
  const saved = readFile()
  if (draft.apiKey !== undefined && draft.apiKey !== '') {
    try {
      const { safeStorage } = require('electron')
      if (safeStorage.isEncryptionAvailable()) {
        toWrite.apiKeyEnc = safeStorage.encryptString(draft.apiKey).toString('base64')
      }
    } catch {
      // No encryption available; keep the key only in memory for this run.
    }
  } else if (draft.apiKey === '' && saved.apiKeyEnc) {
    toWrite.apiKeyEnc = saved.apiKeyEnc
  } else if (draft.apiKey === '' && saved.apiKey) {
    toWrite.apiKey = saved.apiKey
  }
  fs.mkdirSync(DIR, { recursive: true })
  const tmp = CONFIG_PATH + '.tmp'
  fs.writeFileSync(tmp, JSON.stringify(toWrite, null, 2), 'utf8')
  fs.renameSync(tmp, CONFIG_PATH)
  if (draft.apiKey !== undefined) {
    process.env.MESHLOOM_API_KEY = draft.apiKey
  }
  return { ok: true, config: loadConfig() }
}

function parseCapabilities(data) {
  const caps = Array.isArray(data && data.capabilities)
    ? data.capabilities.map((cap) => String(cap).toLowerCase())
    : []
  return {
    vision: caps.includes('vision'),
    tools: caps.includes('tools'),
    thinking: caps.includes('thinking'),
    parameterSize: String((data && data.details && data.details.parameter_size) || ''),
  }
}

async function modelCapabilities(draft) {
  const config = { ...loadConfig(), ...draft }
  const model = String((draft && draft.model) || config.model || '').trim()
  if (!model) return { ok: false, known: false, model: '', error: 'sem modelo' }
  if (config.provider !== 'ollama') {
    return { ok: true, known: false, model, vision: null, tools: null, thinking: null, parameterSize: '' }
  }
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 6000)
  try {
    const res = await fetch(config.baseUrl.replace(/\/+$/, '') + '/api/show', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ model }),
      signal: controller.signal,
    })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const data = await res.json()
    return { ok: true, known: true, model, ...parseCapabilities(data) }
  } catch (error) {
    return {
      ok: false,
      known: false,
      model,
      error: error.name === 'AbortError' ? 'timeout' : String(error.message || error),
    }
  } finally {
    clearTimeout(timer)
  }
}

function normalizeOpenAIBase(baseUrl) {
  const base = baseUrl.replace(/\/+$/, '')
  return base.endsWith('/v1') ? base : base + '/v1'
}

async function listModels(draft) {
  const config = { ...loadConfig(), ...draft }
  if (config.provider === 'opencode') return listOpencodeModels()
  const key = draft.apiKey || config.apiKey
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 6000)
  try {
    if (config.provider === 'ollama') {
      const res = await fetch(config.baseUrl.replace(/\/+$/, '') + '/api/tags', {
        signal: controller.signal,
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()
      const names = (data.models || []).map((m) => m.name)
      clearTimeout(timer)
      const listed = names.slice(0, 12)
      const info = await Promise.all(
        listed.map(async (name) => {
          const caps = await modelCapabilities({ ...config, model: name })
          return {
            name,
            vision: caps.known ? caps.vision : null,
            tools: caps.known ? caps.tools : null,
            thinking: caps.known ? caps.thinking : null,
            parameterSize: caps.known ? caps.parameterSize : '',
          }
        })
      )
      return { ok: true, models: names, info }
    }
    const headers = {}
    if (key) headers.authorization = 'Bearer ' + key
    const res = await fetch(normalizeOpenAIBase(config.baseUrl) + '/models', {
      headers,
      signal: controller.signal,
    })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const data = await res.json()
    return { ok: true, models: (data.data || []).map((m) => m.id) }
  } catch (error) {
    return { ok: false, error: error.name === 'AbortError' ? 'timeout' : String(error.message || error) }
  } finally {
    clearTimeout(timer)
  }
}

module.exports = {
  CONFIG_PATH,
  DEFAULTS,
  VISION_NUM_CTX,
  VISION_KEEP_ALIVE,
  loadConfig,
  publicConfig,
  saveConfig,
  findBlender,
  listModels,
  modelCapabilities,
  parseCapabilities,
  normalizeOpenAIBase,
}
