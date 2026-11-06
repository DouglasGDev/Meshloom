const crypto = require('node:crypto')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { spawn } = require('node:child_process')
const {
  fetchEdgeVoices,
  readMp3Info,
  synthesizeEdge,
  normalizeGender,
} = require('./edge.cjs')

const MAX_TEXT = 600
const MAX_RATE = 10
const MAX_PITCH = 10
const MAX_VOLUME = 100
const MAX_BYTES = 40 * 1024 * 1024
const DEFAULT_TIMEOUT_MS = 60000
const CATALOG_TTL_MS = 30 * 60 * 1000
const SAPI_TTL_MS = 10 * 60 * 1000

const FALLBACK_EDGE_VOICES = [
  {
    name: 'pt-BR-FranciscaNeural',
    locale: 'pt-BR',
    gender: 'female',
    display: 'Francisca',
    multilingual: false,
    personalities: [],
    provider: 'edge',
  },
  {
    name: 'pt-BR-AntonioNeural',
    locale: 'pt-BR',
    gender: 'male',
    display: 'Antonio',
    multilingual: false,
    personalities: [],
    provider: 'edge',
  },
  {
    name: 'pt-BR-ThalitaMultilingualNeural',
    locale: 'pt-BR',
    gender: 'female',
    display: 'Thalita',
    multilingual: true,
    personalities: [],
    provider: 'edge',
  },
]

class VoiceError extends Error {
  constructor(code, message, hint = '') {
    super(message)
    this.code = code
    this.hint = hint
  }
}

function stateDir() {
  return process.env.MESHLOOM_STATE_DIR || path.join(os.homedir(), '.meshloom')
}

function defaultAudioDir() {
  return path.join(stateDir(), 'audio')
}

function defaultCastFile() {
  return path.join(stateDir(), 'voice-cast.json')
}

const SCRIPT = [
  'param([string]$TextPath,[string]$OutPath,[string]$VoiceName,[int]$Rate,[int]$Volume)',
  'Add-Type -AssemblyName System.Speech',
  '$text = Get-Content -LiteralPath $TextPath -Raw -Encoding UTF8',
  'if (-not $text) { [Console]::Error.WriteLine("EMPTY_TEXT"); exit 2 }',
  '$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer',
  '$selected = ""',
  'if ($VoiceName) {',
  '  try { $synth.SelectVoice($VoiceName); $selected = $VoiceName }',
  '  catch {',
  '    $names = ($synth.GetInstalledVoices() | Where-Object { $_.Enabled } | ForEach-Object { $_.VoiceInfo.Name }) -join "; "',
  '    [Console]::Error.WriteLine("VOICE_NOT_FOUND:" + $names)',
  '    $synth.Dispose(); exit 3',
  '  }',
  '} else {',
  '  $pt = $synth.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -like "pt-BR*" } | Select-Object -First 1',
  '  if ($pt) { $synth.SelectVoice($pt.VoiceInfo.Name); $selected = $pt.VoiceInfo.Name }',
  '  else {',
  '    $first = $synth.GetInstalledVoices() | Where-Object { $_.Enabled } | Select-Object -First 1',
  '    if ($first) { $synth.SelectVoice($first.VoiceInfo.Name); $selected = $first.VoiceInfo.Name }',
  '  }',
  '}',
  '$synth.Rate = [Math]::Max(-10, [Math]::Min(10, $Rate))',
  '$synth.Volume = [Math]::Max(0, [Math]::Min(100, $Volume))',
  '$synth.SetOutputToWaveFile($OutPath)',
  '$synth.Speak($text)',
  '$synth.Dispose()',
  '[Console]::Out.WriteLine($selected)',
].join('\r\n')

const SAPI_LIST_SCRIPT = [
  'Add-Type -AssemblyName System.Speech',
  '$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer',
  '$synth.GetInstalledVoices() | Where-Object { $_.Enabled } | ForEach-Object { $_.VoiceInfo.Name + "|" + $_.VoiceInfo.Culture.Name + "|" + $_.VoiceInfo.Gender }',
  '$synth.Dispose()',
].join('\r\n')

function readWavInfo(buffer) {
  if (
    buffer.length < 44 ||
    buffer.toString('ascii', 0, 4) !== 'RIFF' ||
    buffer.toString('ascii', 8, 12) !== 'WAVE'
  ) {
    return null
  }
  let offset = 12
  let byteRate = 0
  let sampleRate = 0
  let channels = 0
  let dataSize = 0
  while (offset + 8 <= buffer.length) {
    const tag = buffer.toString('ascii', offset, offset + 4)
    const size = buffer.readUInt32LE(offset + 4)
    if (tag === 'fmt ' && offset + 16 <= buffer.length) {
      channels = buffer.readUInt16LE(offset + 10)
      sampleRate = buffer.readUInt32LE(offset + 12)
      byteRate = buffer.readUInt32LE(offset + 16)
    } else if (tag === 'data') {
      dataSize = Math.min(size, buffer.length - offset - 8)
      break
    }
    offset += 8 + size + (size % 2)
  }
  if (!byteRate || !dataSize) return null
  return {
    sample_rate: sampleRate,
    channels,
    duration_s: Math.round((dataSize / byteRate) * 100) / 100,
  }
}

function runPowerShell(args, timeoutMs, label = 'A síntese de voz') {
  return new Promise((resolve, reject) => {
    let child
    try {
      child = spawn(
        'powershell.exe',
        ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', ...args],
        { windowsHide: true }
      )
    } catch (error) {
      reject(new VoiceError('VOICE_FAILED', `PowerShell não pôde ser iniciado: ${error.message}`))
      return
    }
    let stdout = ''
    let stderr = ''
    const timer = setTimeout(() => {
      try {
        child.kill()
      } catch {}
      reject(
        new VoiceError(
          'TIMEOUT',
          `${label} excedeu ${Math.round(timeoutMs / 1000)} s.`,
          'Gere um texto mais curto (até 600 caracteres).'
        )
      )
    }, timeoutMs)
    child.stdout.on('data', (chunk) => {
      stdout += chunk
    })
    child.stderr.on('data', (chunk) => {
      stderr += chunk
    })
    child.on('error', (error) => {
      clearTimeout(timer)
      reject(
        new VoiceError(
          'VOICE_FAILED',
          `PowerShell não pôde ser iniciado: ${error.message}`,
          'Verifique se powershell.exe existe; ou use provider "edge" com internet.'
        )
      )
    })
    child.on('close', (code) => {
      clearTimeout(timer)
      resolve({ code, stdout: stdout.trim(), stderr: stderr.trim() })
    })
  })
}

function optionalInt(value, name, min, max, hint) {
  if (value === undefined || value === null || value === '') return undefined
  const number = Number(value)
  if (!Number.isInteger(number) || number < min || number > max) {
    throw new VoiceError('INVALID_PARAM', `${name} precisa ser inteiro entre ${min} e ${max}.`, hint)
  }
  return number
}

function normalizeCharacter(value) {
  if (value === undefined || value === null) return ''
  const name = String(value).replace(/\s+/g, ' ').trim().slice(0, 40)
  if (!name) return ''
  if (/[\u0000-\u001f<>]/.test(name)) {
    throw new VoiceError(
      'INVALID_PARAM',
      'character inválido.',
      'Use o nome do personagem, sem símbolos de controle ou tags.'
    )
  }
  return name
}

function normalizeGenderInput(value) {
  if (value === undefined || value === null || value === '') return ''
  const text = String(value).trim().toLowerCase()
  if (['female', 'feminino', 'f'].includes(text)) return 'female'
  if (['male', 'masculino', 'm'].includes(text)) return 'male'
  throw new VoiceError('INVALID_PARAM', 'gender inválido.', 'Use "female" ou "male".')
}

function normalizeLocale(value) {
  const text = String(value || '').trim()
  if (!text) return 'pt-BR'
  const match = text.match(/^([a-zA-Z]{2,3})(?:-([a-zA-Z]{2,4}))?$/)
  if (!match) {
    throw new VoiceError(
      'INVALID_PARAM',
      'locale inválido.',
      'Use um locale simples como pt-BR, en-US ou pt-PT.'
    )
  }
  return match[1].toLowerCase() + (match[2] ? '-' + match[2].toUpperCase() : '')
}

function loadCast(castFile) {
  try {
    const payload = JSON.parse(fs.readFileSync(castFile || defaultCastFile(), 'utf8'))
    const characters =
      payload && typeof payload.characters === 'object' && payload.characters
        ? payload.characters
        : {}
    return { characters }
  } catch {
    return { characters: {} }
  }
}

function saveCast(cast, castFile) {
  const file = castFile || defaultCastFile()
  fs.mkdirSync(path.dirname(file), { recursive: true })
  const temp = `${file}.${process.pid}.tmp`
  fs.writeFileSync(temp, JSON.stringify(cast, null, 2) + '\n', 'utf8')
  fs.renameSync(temp, file)
}

let edgeCache = { at: 0, voices: null, error: '' }
let sapiCache = { at: 0, voices: null }

async function edgeCatalog(options = {}) {
  if (!options.force && edgeCache.voices && Date.now() - edgeCache.at < CATALOG_TTL_MS) {
    return edgeCache
  }
  try {
    const voices = await fetchEdgeVoices({
      fetchImpl: options.fetchImpl,
      timeoutMs: options.timeoutMs,
    })
    edgeCache = { at: Date.now(), voices, error: '' }
  } catch (error) {
    edgeCache = {
      at: Date.now(),
      voices: edgeCache.voices && edgeCache.voices.length ? edgeCache.voices : FALLBACK_EDGE_VOICES,
      error: String((error && error.message) || error),
    }
  }
  return edgeCache
}

async function listSapiVoices(timeoutMs = 15000) {
  if (process.platform !== 'win32') return []
  const result = await runPowerShell(['-Command', SAPI_LIST_SCRIPT], timeoutMs, 'A listagem de vozes')
  if (result.code !== 0) {
    throw new VoiceError(
      'VOICE_FAILED',
      `O Windows não listou as vozes instaladas (código ${result.code}).`,
      result.stderr ? result.stderr.slice(0, 200) : 'Verifique o SAPI do Windows.'
    )
  }
  const voices = []
  for (const line of result.stdout.split(/\r?\n/)) {
    const [name, locale, gender] = line.split('|').map((part) => (part || '').trim())
    if (!name) continue
    voices.push({
      name,
      locale: locale || '',
      gender: normalizeGender(gender),
      display: name,
      multilingual: false,
      personalities: [],
      provider: 'sapi',
    })
  }
  return voices
}

async function sapiCatalog(options = {}) {
  if (!options.force && sapiCache.voices && Date.now() - sapiCache.at < SAPI_TTL_MS) {
    return sapiCache.voices
  }
  const voices = await listSapiVoices(options.timeoutMs)
  sapiCache = { at: Date.now(), voices }
  return voices
}

function filterByLocale(voices, locale) {
  const normalized = String(locale || '').toLowerCase()
  const exact = voices.filter((voice) => String(voice.locale || '').toLowerCase() === normalized)
  if (exact.length) return exact
  const language = normalized.split('-')[0]
  return voices.filter((voice) =>
    String(voice.locale || '').toLowerCase().startsWith(language + '-')
  )
}

function withGender(pool, gender) {
  if (!gender) return pool
  const gendered = pool.filter((voice) => voice.gender === gender)
  return gendered.length ? gendered : pool
}

function edgeVoicesFor(catalog, locale, gender) {
  const voices = catalog && catalog.voices && catalog.voices.length
    ? catalog.voices
    : FALLBACK_EDGE_VOICES
  return withGender(filterByLocale(voices, locale), gender)
}

function sapiVoicesFor(voices, locale, gender) {
  return withGender(filterByLocale(voices || [], locale), gender)
}

function castUsage(cast, excludeCharacter) {
  const used = []
  for (const [name, entry] of Object.entries((cast && cast.characters) || {})) {
    if (name === excludeCharacter) continue
    if (entry && entry.voice) used.push(entry.voice)
  }
  return used
}

function pickCastVoice(candidates, key, used) {
  const counts = new Map()
  for (const voice of used) counts.set(voice, (counts.get(voice) || 0) + 1)
  const lowest = Math.min(...candidates.map((voice) => counts.get(voice.name) || 0))
  const pool = candidates
    .filter((voice) => (counts.get(voice.name) || 0) === lowest)
    .sort((a, b) => a.name.localeCompare(b.name))
  const digest = crypto.createHash('sha1').update(String(key)).digest()
  return pool[digest.readUInt32BE(0) % pool.length]
}

function identifyVoice(voice, provider, catalog, sapi) {
  if (voice.length > 80 || /[\u0000-\u001f]/.test(voice)) {
    throw new VoiceError(
      'INVALID_PARAM',
      'voice inválido.',
      'Omita voice para usar o elenco; ou informe o nome exato devolvido por list_voices.'
    )
  }
  const edgeList = (catalog && catalog.voices) || FALLBACK_EDGE_VOICES
  const sapiList = sapi || []
  const edgeMatch = edgeList.find((item) => item.name.toLowerCase() === voice.toLowerCase()) || null
  const sapiMatch = sapiList.find((item) => item.name.toLowerCase() === voice.toLowerCase()) || null
  const looksNeural = /^[a-zA-Z]{2,3}-[A-Za-z]{2,4}-[A-Za-z0-9]{2,40}$/.test(voice)
  if (provider === 'edge') {
    if (edgeMatch) return { provider: 'edge', voice: edgeMatch.name }
    if (looksNeural) return { provider: 'edge', voice }
    throw new VoiceError(
      'VOICE_NOT_FOUND',
      `A voz "${voice}" não está no catálogo Edge.`,
      `Vozes Edge ${edgeList[0] ? edgeList[0].locale : 'pt-BR'}: ${edgeList.slice(0, 6).map((item) => item.name).join(', ')}.`
    )
  }
  if (provider === 'sapi') {
    if (sapiMatch) return { provider: 'sapi', voice: sapiMatch.name }
    throw new VoiceError(
      'VOICE_NOT_FOUND',
      `A voz "${voice}" não está instalada no Windows.`,
      sapiList.length
        ? `Vozes instaladas: ${sapiList.map((item) => item.name).join('; ')}.`
        : 'O Windows não expôs vozes SAPI; use provider "edge".'
    )
  }
  if (edgeMatch) return { provider: 'edge', voice: edgeMatch.name }
  if (sapiMatch) return { provider: 'sapi', voice: sapiMatch.name }
  if (looksNeural) return { provider: 'edge', voice }
  throw new VoiceError(
    'VOICE_NOT_FOUND',
    `A voz "${voice}" não foi encontrada.`,
    'Use list_voices para ver os nomes exatos das vozes Edge e SAPI.'
  )
}

async function resolveVoice(params, options = {}) {
  const character = params.character || ''
  const requested = String(params.provider || 'auto').toLowerCase()
  if (!['auto', 'edge', 'sapi'].includes(requested)) {
    throw new VoiceError('INVALID_PARAM', 'provider inválido.', 'Use "auto", "edge" ou "sapi".')
  }
  const locale = normalizeLocale(params.locale)
  const localeGiven = Boolean(params.localeGiven)
  const gender = params.gender || ''
  const explicitVoice = params.voice ? String(params.voice).trim() : ''
  const cast = loadCast(options.castFile)
  const stored = character && cast.characters[character] ? cast.characters[character] : null

  const catalog = requested === 'sapi' ? null : await edgeCatalog(options)
  const sapi = requested === 'edge' ? null : await sapiCatalog(options)

  let provider =
    requested === 'auto' ? (stored && stored.provider === 'sapi' ? 'sapi' : 'edge') : requested
  let voice = ''
  let source = 'cast'

  if (explicitVoice) {
    const match = identifyVoice(explicitVoice, requested === 'auto' ? 'auto' : provider, catalog, sapi)
    provider = match.provider
    voice = match.voice
    source = 'explicit'
  } else {
    const storedLocaleOk =
      !localeGiven ||
      !stored ||
      !stored.locale ||
      String(stored.locale).toLowerCase() === locale.toLowerCase()
    const storedGenderOk = !gender || !stored || !stored.gender || stored.gender === gender
    if (stored && stored.voice && stored.provider === provider && storedLocaleOk && storedGenderOk) {
      voice = stored.voice
      source = 'stored'
    } else {
      let candidates =
        provider === 'edge'
          ? edgeVoicesFor(catalog, locale, gender)
          : sapiVoicesFor(sapi, locale, gender)
      if (!candidates.length && requested === 'auto') {
        const alternative =
          provider === 'edge' ? sapiVoicesFor(sapi, locale, gender) : edgeVoicesFor(catalog, locale, gender)
        if (alternative.length) {
          provider = provider === 'edge' ? 'sapi' : 'edge'
          candidates = alternative
        }
      }
      if (!candidates.length) {
        throw new VoiceError(
          'VOICE_NOT_FOUND',
          `Nenhuma voz ${locale}${gender ? ' ' + gender : ''} disponível em ${provider}.`,
          'Use list_voices para escolher uma voz e informe voice explicitamente.'
        )
      }
      const preferred =
        !character && locale === 'pt-BR'
          ? candidates.find((voice) => voice.name === 'pt-BR-FranciscaNeural')
          : null
      voice =
        (preferred && preferred.name) ||
        pickCastVoice(candidates, character || 'narracao', castUsage(cast, character)).name
      source = 'cast'
    }
  }

  const storedRate = stored && Number.isFinite(Number(stored.rate)) ? Number(stored.rate) : 0
  const storedPitch = stored && Number.isFinite(Number(stored.pitch)) ? Number(stored.pitch) : 0
  const storedVolume = stored && Number.isFinite(Number(stored.volume)) ? Number(stored.volume) : 100
  let resolvedLocale = locale
  if (source === 'stored' && stored && stored.locale) {
    resolvedLocale = String(stored.locale)
  } else if (provider === 'edge') {
    const match = String(voice).match(/^([a-z]{2,3}-[A-Za-z]{2,4})-/)
    if (match) resolvedLocale = match[1]
  } else {
    const entry = (sapi || []).find(
      (item) => item.name.toLowerCase() === String(voice).toLowerCase()
    )
    if (entry && entry.locale) resolvedLocale = entry.locale
  }
  return {
    character,
    voice,
    provider,
    locale: resolvedLocale,
    gender: gender || (source === 'stored' && stored && stored.gender) || '',
    rate: params.rate !== undefined ? params.rate : storedRate,
    pitch: params.pitch !== undefined ? params.pitch : storedPitch,
    volume: params.volume !== undefined ? params.volume : storedVolume,
    source,
  }
}

function slugify(value) {
  const slug = String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^A-Za-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .slice(0, 24)
  return slug || 'voz'
}

function nextAudioFile(dir, character, extension) {
  const stamp = Date.now().toString(36) + crypto.randomBytes(2).toString('hex')
  return path.join(dir, `voz_${stamp}_${slugify(character)}.${extension}`)
}

async function synthesizeSapi({ text, voice, rate, volume, dir, timeoutMs, character }) {
  if (process.platform !== 'win32') {
    throw new VoiceError(
      'UNSUPPORTED',
      'O provider sapi usa o SAPI do Windows e só funciona no Windows.',
      'Use provider "edge" ou "auto" com internet.'
    )
  }
  const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-voice-'))
  const scriptPath = path.join(tempDir, 'speak.ps1')
  const textPath = path.join(tempDir, 'texto.txt')
  const outPath = nextAudioFile(dir, character, 'wav')
  fs.writeFileSync(scriptPath, SCRIPT, 'utf8')
  fs.writeFileSync(textPath, '\ufeff' + text, 'utf8')
  const started = Date.now()
  try {
    const result = await runPowerShell(
      [
        '-File',
        scriptPath,
        textPath,
        outPath,
        voice || '',
        String(rate === undefined ? 0 : rate),
        String(volume === undefined ? 100 : volume),
      ],
      timeoutMs || DEFAULT_TIMEOUT_MS
    )
    if (result.code === 3 || result.stderr.includes('VOICE_NOT_FOUND')) {
      const list = result.stderr.includes('VOICE_NOT_FOUND:')
        ? result.stderr.split('VOICE_NOT_FOUND:')[1].trim()
        : ''
      throw new VoiceError(
        'VOICE_NOT_FOUND',
        `A voz "${voice}" não está instalada.`,
        list
          ? `Vozes instaladas: ${list}. Use list_voices para ver os nomes exatos.`
          : 'Use list_voices para ver as vozes instaladas.'
      )
    }
    if (result.code === 2 || result.stderr.includes('EMPTY_TEXT')) {
      throw new VoiceError('INVALID_PARAM', 'O texto da voz ficou vazio.')
    }
    if (result.code !== 0) {
      throw new VoiceError(
        'VOICE_FAILED',
        `A síntese falhou (código ${result.code}): ${result.stderr || 'sem detalhes'}.`,
        'Tente um texto mais curto ou use provider "edge".'
      )
    }
    const buffer = fs.readFileSync(outPath)
    const info = readWavInfo(buffer)
    if (!info) {
      throw new VoiceError(
        'VOICE_FAILED',
        'O SAPI não gerou um WAV válido.',
        'Tente de novo com outro texto ou use provider "edge".'
      )
    }
    if (buffer.length > MAX_BYTES) {
      fs.rmSync(outPath, { force: true })
      throw new VoiceError('INVALID_PARAM', 'O áudio gerado passou de 40 MB.')
    }
    return {
      path: outPath,
      bytes: buffer.length,
      duration_s: info.duration_s,
      sample_rate: info.sample_rate,
      channels: info.channels,
      voice: result.stdout || voice || 'padrão do Windows',
      provider: 'sapi',
      rate: rate === undefined ? 0 : rate,
      volume: volume === undefined ? 100 : volume,
      pitch_applied: false,
      ms: Date.now() - started,
    }
  } finally {
    try {
      fs.rmSync(tempDir, { recursive: true, force: true })
    } catch {}
  }
}

async function synthesizeEdgeFile({ text, voice, rate, pitch, volume, dir, timeoutMs, character }) {
  const result = await synthesizeEdge({ text, voice, rate, pitch, volume, timeoutMs })
  if (result.buffer.length > MAX_BYTES) {
    throw new VoiceError('INVALID_PARAM', 'O áudio gerado passou de 40 MB.')
  }
  const info = readMp3Info(result.buffer)
  if (!info) {
    throw new VoiceError(
      'VOICE_FAILED',
      'O Edge devolveu um MP3 inválido.',
      'Tente de novo; se persistir, use provider "sapi".'
    )
  }
  const outPath = nextAudioFile(dir, character, 'mp3')
  fs.writeFileSync(outPath, result.buffer)
  return {
    path: outPath,
    bytes: result.buffer.length,
    duration_s: info.duration_s,
    sample_rate: info.sample_rate,
    channels: info.channels,
    bitrate_kbps: info.bitrate_kbps,
    voice,
    provider: 'edge',
    rate: rate === undefined ? 0 : rate,
    pitch: pitch === undefined ? 0 : pitch,
    volume: volume === undefined ? 100 : volume,
    pitch_applied: true,
    ms: result.ms,
  }
}

function asVoiceError(error) {
  if (error instanceof VoiceError) return error
  return new VoiceError(
    (error && error.code) || 'VOICE_FAILED',
    String((error && error.message) || error),
    (error && error.hint) || ''
  )
}

async function generateVoice(options = {}) {
  const text = String(options.text || '').trim()
  if (!text || text.length > MAX_TEXT) {
    throw new VoiceError(
      'INVALID_PARAM',
      `text precisa ter de 1 a ${MAX_TEXT} caracteres.`,
      'Ex.: {"text": "Olá, eu sou o personagem desta cena.", "character": "Sofia"}.'
    )
  }
  const rate = optionalInt(
    options.rate,
    'rate',
    -MAX_RATE,
    MAX_RATE,
    '0 é a velocidade normal; -3 fala mais devagar, 3 mais rápido.'
  )
  const pitch = optionalInt(
    options.pitch,
    'pitch',
    -MAX_PITCH,
    MAX_PITCH,
    '0 é o tom natural; valores negativos engrossam e positivos agudizam.'
  )
  const volume = optionalInt(options.volume, 'volume', 0, MAX_VOLUME, '100 é o volume normal.')
  const character = normalizeCharacter(options.character)
  const gender = normalizeGenderInput(options.gender)
  const localeGiven = options.locale !== undefined && String(options.locale).trim() !== ''
  const provider = options.provider === undefined ? 'auto' : String(options.provider).toLowerCase()
  if (!['auto', 'edge', 'sapi'].includes(provider)) {
    throw new VoiceError('INVALID_PARAM', 'provider inválido.', 'Use "auto", "edge" ou "sapi".')
  }
  const locale = normalizeLocale(localeGiven ? options.locale : '')
  const dir = options.dir || defaultAudioDir()
  fs.mkdirSync(dir, { recursive: true })

  const resolved = await resolveVoice(
    { character, voice: options.voice, provider, gender, locale, localeGiven, rate, pitch, volume },
    options
  )
  const started = Date.now()
  let result
  try {
    result =
      resolved.provider === 'edge'
        ? await synthesizeEdgeFile({
            text,
            voice: resolved.voice,
            rate: resolved.rate,
            pitch: resolved.pitch,
            volume: resolved.volume,
            dir,
            timeoutMs: options.timeoutMs,
            character,
          })
        : await synthesizeSapi({
            text,
            voice: resolved.voice,
            rate: resolved.rate,
            volume: resolved.volume,
            dir,
            timeoutMs: options.timeoutMs,
            character,
          })
  } catch (error) {
    if (resolved.provider !== 'edge' || provider !== 'auto') throw asVoiceError(error)
    const edgeError = asVoiceError(error)
    let fallbackVoice = ''
    try {
      const sapi = await sapiCatalog(options)
      fallbackVoice = (sapiVoicesFor(sapi, resolved.locale, resolved.gender)[0] || {}).name || ''
      result = await synthesizeSapi({
        text,
        voice: fallbackVoice,
        rate: resolved.rate,
        volume: resolved.volume,
        dir,
        timeoutMs: options.timeoutMs,
        character,
      })
      result.fallback_reason = `O Edge neural falhou (${edgeError.message}) e usei o SAPI do Windows.`
    } catch (sapiError) {
      const mapped = asVoiceError(sapiError)
      const hint = [edgeError.message, mapped.hint].filter(Boolean).join(' ')
      throw new VoiceError(mapped.code, mapped.message, hint)
    }
  }

  const cast = loadCast(options.castFile)
  if (character) {
    cast.characters[character] = {
      voice: resolved.voice || result.voice,
      provider: resolved.provider,
      locale: resolved.locale,
      gender: resolved.gender || '',
      rate: resolved.rate,
      pitch: resolved.pitch,
      volume: resolved.volume,
      updated_at: new Date().toISOString(),
    }
    saveCast(cast, options.castFile)
  }
  return {
    ...result,
    character,
    requested_provider: provider,
    assigned_provider: resolved.provider,
    assigned_voice: resolved.voice,
    locale: resolved.locale,
    gender: resolved.gender,
    rate: resolved.rate,
    pitch: resolved.pitch,
    volume: resolved.volume,
    cast_source: resolved.source,
    cast: character ? cast.characters[character] : null,
    ms: Date.now() - started,
  }
}

async function listVoices(options = {}) {
  const rawLocale = options.locale === undefined ? 'pt-BR' : String(options.locale).trim()
  const all = rawLocale === '' || rawLocale === '*' || rawLocale.toLowerCase() === 'all'
  const locale = all ? '' : normalizeLocale(rawLocale)
  const gender = normalizeGenderInput(options.gender)
  const limit = Math.max(1, Math.min(80, Number(options.limit) || 24))
  const catalog = await edgeCatalog(options)
  let sapiError = ''
  const sapi = await sapiCatalog(options).catch((error) => {
    sapiError = String((error && error.message) || error)
    return []
  })
  const match = (voice) =>
    (all || !locale || String(voice.locale || '').toLowerCase().startsWith(locale.toLowerCase())) &&
    (!gender || voice.gender === gender)
  const voices = [...catalog.voices.filter(match), ...sapi.filter(match)].slice(0, limit)
  return {
    locale: locale || '*',
    gender: gender || null,
    count: voices.length,
    voices,
    edge_total: catalog.voices.length,
    sapi_total: sapi.length,
    edge_error: catalog.error || '',
    sapi_error: sapiError,
    cast: loadCast(options.castFile).characters,
  }
}

function voiceLabel(voice) {
  if (!voice) return ''
  const gender = voice.gender === 'female' ? 'F' : voice.gender === 'male' ? 'M' : 'N'
  return `${voice.name} (${gender}, ${voice.provider})`
}

async function runVoiceTool(name, args, options = {}) {
  const params = args || {}
  try {
    if (name === 'list_voices') {
      const result = await listVoices({
        locale: params.locale,
        gender: params.gender,
        limit: params.limit,
        fetchImpl: options.fetchImpl,
        timeoutMs: options.timeoutMs,
        castFile: options.castFile,
        force: options.force,
      })
      const names = result.voices.map(voiceLabel).join(', ')
      const cast = Object.entries(result.cast || {}).map(
        ([character, entry]) => `${character} → ${entry.voice}`
      )
      const parts = [
        `${result.count} voz(es) para ${result.locale}${result.gender ? ' (' + result.gender + ')' : ''}: ${names}.`,
      ]
      if (cast.length) parts.push(`Elenco atual: ${cast.join('; ')}.`)
      if (result.edge_error) parts.push(`Catálogo Edge indisponível: ${result.edge_error}`)
      if (result.sapi_error) parts.push(`Vozes SAPI indisponíveis: ${result.sapi_error}`)
      return {
        ok: true,
        summary: parts.join(' '),
        data: result,
      }
    }
    if (name !== 'generate_voice') {
      throw new VoiceError('UNSUPPORTED', `Tool de voz desconhecida: ${name}.`)
    }
    const result = await generateVoice({
      text: params.text,
      character: params.character,
      voice: params.voice,
      provider: params.provider,
      gender: params.gender,
      locale: params.locale,
      rate: params.rate,
      pitch: params.pitch,
      volume: params.volume,
      dir: options.dir,
      timeoutMs: options.timeoutMs,
      castFile: options.castFile,
    })
    const seconds = Number(result.duration_s).toFixed(2)
    const kilobytes = Math.round(result.bytes / 1024)
    const who = result.character ? ` de ${result.character}` : ' de narração'
    const engine = result.provider === 'edge' ? 'Edge neural' : 'SAPI do Windows'
    const parts = [
      `Voz${who} com ${result.voice} (${engine}, ${seconds} s, ${kilobytes} KB) em ${result.path}.`,
      `Adicione à cena com add_audio {"path": ${JSON.stringify(result.path)}}.`,
    ]
    if (result.fallback_reason) parts.push(result.fallback_reason)
    return {
      ok: true,
      summary: parts.join(' '),
      data: result,
    }
  } catch (error) {
    const mapped = asVoiceError(error)
    return {
      ok: false,
      error: {
        code: mapped.code || 'VOICE_ERROR',
        message: String(mapped.message || mapped),
        hint: mapped.hint || '',
      },
    }
  }
}

module.exports = {
  VoiceError,
  readWavInfo,
  readMp3Info,
  generateVoice,
  runVoiceTool,
  listVoices,
  defaultAudioDir,
  defaultCastFile,
  loadCast,
  saveCast,
  pickCastVoice,
  normalizeLocale,
  edgeCatalog,
  sapiCatalog,
  FALLBACK_EDGE_VOICES,
}
