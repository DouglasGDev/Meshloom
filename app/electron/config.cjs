const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')

const DIR = path.join(os.homedir(), '.meshloom')
const CONFIG_PATH = path.join(DIR, 'config.json')

const DEFAULTS = {
  provider: 'ollama',
  baseUrl: 'http://127.0.0.1:11434',
  model: 'gemma4:latest',
  vision: true,
  visionReview: true,
  think: false,
  temperature: 0.1,
  blenderPath: '',
}

const PANEL_TOKEN_LIMIT = 12000

function findBlender() {
  const roots = [
    'C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe',
    'C:\\Program Files\\Blender Foundation\\Blender 5.1\\blender.exe',
    'C:\\Program Files\\Blender Foundation\\Blender 5.0\\blender.exe',
  ]
  for (const candidate of roots) {
    if (fs.existsSync(candidate)) return candidate
  }
  return ''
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
  if (process.env.MESHLOOM_VISION_REVIEW) {
    config.visionReview = !/^(0|false|off|no)$/i.test(process.env.MESHLOOM_VISION_REVIEW)
  }
  if (!config.blenderPath) config.blenderPath = findBlender()
  if (process.env.MESHLOOM_BLENDER) config.blenderPath = process.env.MESHLOOM_BLENDER
  return config
}

function publicConfig(config) {
  return {
    provider: config.provider,
    baseUrl: config.baseUrl,
    model: config.model,
    vision: config.vision,
    think: config.think,
    temperature: config.temperature,
    blenderPath: config.blenderPath,
    hasApiKey: Boolean(config.apiKey),
    contextTokenBudget: PANEL_TOKEN_LIMIT,
  }
}

function validateDraft(draft) {
  const errors = []
  if (!['ollama', 'openai'].includes(draft.provider)) errors.push('Provedor inválido.')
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
  if (typeof draft.temperature !== 'number' || draft.temperature < 0 || draft.temperature > 1) {
    errors.push('Temperatura fora de 0–1.')
  }
  return errors
}

function saveConfig(draft) {
  const current = loadConfig()
  const next = { ...current }
  if (draft.provider !== undefined) next.provider = draft.provider
  if (draft.baseUrl !== undefined) next.baseUrl = draft.baseUrl.trim()
  if (draft.model !== undefined) next.model = draft.model.trim()
  if (draft.vision !== undefined) next.vision = Boolean(draft.vision)
  if (draft.think !== undefined) next.think = Boolean(draft.think)
  if (draft.temperature !== undefined) next.temperature = Number(draft.temperature)
  if (draft.blenderPath !== undefined) next.blenderPath = draft.blenderPath.trim()
  const errors = validateDraft(next)
  if (errors.length) return { ok: false, errors }

  const toWrite = {
    provider: next.provider,
    baseUrl: next.baseUrl,
    model: next.model,
    vision: next.vision,
    think: next.think,
    temperature: next.temperature,
    blenderPath: next.blenderPath,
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

function normalizeOpenAIBase(baseUrl) {
  const base = baseUrl.replace(/\/+$/, '')
  return base.endsWith('/v1') ? base : base + '/v1'
}

async function listModels(draft) {
  const config = { ...loadConfig(), ...draft }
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
      return { ok: true, models: (data.models || []).map((m) => m.name) }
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
  loadConfig,
  publicConfig,
  saveConfig,
  listModels,
  normalizeOpenAIBase,
}
