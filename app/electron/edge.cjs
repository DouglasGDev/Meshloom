const crypto = require('node:crypto')
const WebSocket = require('ws')

const TRUSTED_CLIENT_TOKEN = '6A5AA1D4EAFF4E9FB37E23D68491D6F4'
// O Read Aloud v2 valida o token sobre este prefixo fixo; sem ele a conexão recebe 403.
const TOKEN_PREFIX = 'Copyright (C) Microsoft Corporation. All rights reserved.'
const GEC_VERSION = '2-143.0.3650.96'
const READALOUD = 'speech.platform.bing.com/consumer/speech/synthesize/readaloud'
const VOICES_URL = `https://${READALOUD}/voices/list?trustedclienttoken=${TRUSTED_CLIENT_TOKEN}`
const WSS_URL = `wss://${READALOUD}/edge/v1`
const OUTPUT_FORMAT = 'audio-24khz-48kbitrate-mono-mp3'
const ORIGIN = 'chrome-extension://jdiccldimpdaibmpdkjnbmckianbfold'
const USER_AGENT =
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36 Edg/143.0.0.0'
const MAX_AUDIO_BYTES = 40 * 1024 * 1024
const DEFAULT_TIMEOUT_MS = 45000
const HANDSHAKE_TIMEOUT_MS = 15000

const SWAP_FIRST = { swappedWord: 0xef0569fb, swappedSum: 0x76f50f34, swappedProduct: 0xc3efea97 }
const SWAP_SECOND = { swappedWord: 0xc31713db, swappedSum: 0x1881ce3c, swappedProduct: 0x35bd1ec9 }
const MIX_FIRST = [0xcf98b111, 0x87085b9f, 0x12ceb96d, 0x257e1d83]
const MIX_SECOND = [0xa27416f5, 0xd38396ff, 0x7c932b89, 0xbfa49f69]

const rol16 = (value) => ((value << 16) | (value >>> 16)) >>> 0

function swapTerm(word, key, multipliers) {
  const sum = (Math.imul(word, key) + Math.imul(rol16(word), multipliers.swappedWord)) | 0
  const product = Math.imul(rol16(sum), multipliers.swappedSum) >>> 0
  return (Math.imul(rol16(product), multipliers.swappedProduct) + product) >>> 0
}

function swapAndMultiply(value, multipliers) {
  let out = value >>> 0
  for (const multiplier of multipliers) out = Math.imul(rol16(out), multiplier) >>> 0
  return out
}

function cs64(message, digest) {
  const firstKey = (digest.readUInt32LE(0) | 1) >>> 0
  const secondKey = (digest.readUInt32LE(4) | 1) >>> 0
  const padded = Buffer.alloc(Math.ceil(message.length / 8) * 8)
  message.copy(padded)
  let swapSum = 0
  let lastSwap = 0
  let mix = 0
  let mixSum = 0
  for (let offset = 0; offset < padded.length; offset += 8) {
    const firstWord = padded.readUInt32LE(offset)
    const secondWord = padded.readUInt32LE(offset + 4)
    lastSwap = swapTerm(secondWord, secondKey, SWAP_SECOND)
    swapSum = (swapSum + swapTerm(firstWord, firstKey, SWAP_FIRST) + lastSwap) >>> 0
    mix = swapAndMultiply(Math.imul((mix + firstWord) | 0, firstKey), MIX_FIRST)
    mixSum = (mixSum + mix) >>> 0
    mix = swapAndMultiply(Math.imul((mix + secondWord) | 0, secondKey), MIX_SECOND)
    mixSum = (mixSum + mix) >>> 0
  }
  const checksum = Buffer.alloc(8)
  checksum.writeUInt32LE((lastSwap ^ mix) >>> 0, 0)
  checksum.writeUInt32LE((swapSum ^ mixSum) >>> 0, 4)
  return checksum
}

function v2Token(ticksAndToken) {
  const message = Buffer.from(`${TOKEN_PREFIX}${ticksAndToken}`, 'utf8')
  const digest = crypto.createHash('sha256').update(message).digest()
  return `${cs64(message, digest).toString('hex').toUpperCase()}-${digest.toString('hex').toUpperCase()}`
}

function secMsGec(nowMs = Date.now()) {
  const seconds = BigInt(Math.floor(nowMs / 1000) + 11644473600)
  let ticks = seconds * 10000000n
  ticks -= ticks % 3000000000n
  return v2Token(`${ticks}${TRUSTED_CLIENT_TOKEN}`)
}

function normalizeGender(value) {
  const text = String(value || '').trim().toLowerCase()
  if (!text || text.startsWith('not')) return 'neutral'
  if (text.startsWith('f')) return 'female'
  if (text.startsWith('m')) return 'male'
  return 'neutral'
}

function mapVoice(raw) {
  const name = String((raw && (raw.ShortName || raw.Name)) || '').trim()
  if (!/^[a-zA-Z]{2,3}-[A-Za-z]{2,4}-[A-Za-z0-9]{2,40}$/.test(name)) return null
  if (String(raw.Status || '').toLowerCase() === 'deprecated') return null
  const tag = raw.VoiceTag || {}
  return {
    name,
    locale: String(raw.Locale || name.split('-').slice(0, 2).join('-')).trim(),
    gender: normalizeGender(raw.Gender),
    display: String(raw.FriendlyName || name).trim(),
    multilingual: /multilingual/i.test(name),
    personalities: Array.isArray(tag.VoicePersonalities)
      ? tag.VoicePersonalities.map(String).slice(0, 4)
      : [],
    provider: 'edge',
  }
}

async function fetchEdgeVoices({ timeoutMs = 15000, fetchImpl = fetch } = {}) {
  const response = await fetchImpl(VOICES_URL, {
    headers: { 'User-Agent': USER_AGENT, Accept: 'application/json' },
    signal: AbortSignal.timeout(timeoutMs),
  })
  if (!response.ok) {
    throw Object.assign(new Error(`O catálogo Edge respondeu HTTP ${response.status}.`), {
      code: 'VOICE_CATALOG_FAILED',
    })
  }
  const payload = await response.json()
  const list = Array.isArray(payload) ? payload : Array.isArray(payload && payload.voices) ? payload.voices : []
  const seen = new Set()
  const voices = []
  for (const raw of list) {
    const voice = mapVoice(raw)
    if (!voice || seen.has(voice.name)) continue
    seen.add(voice.name)
    voices.push(voice)
  }
  voices.sort((a, b) => a.locale.localeCompare(b.locale) || a.name.localeCompare(b.name))
  return voices
}

const MP3_BITRATES_V1 = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0]
const MP3_BITRATES_V2 = [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0]
const MP3_RATES = [
  [44100, 22050, 11025],
  [48000, 24000, 12000],
  [32000, 16000, 8000],
  null,
]
const MP3_VERSION_SLOT = { 3: 0, 2: 1, 0: 2 }

function parseMp3Frame(buffer, offset) {
  if (offset + 4 > buffer.length) return null
  if (buffer[offset] !== 0xff || (buffer[offset + 1] & 0xe0) !== 0xe0) return null
  const versionBits = (buffer[offset + 1] >> 3) & 3
  const layerBits = (buffer[offset + 1] >> 1) & 3
  if (versionBits === 1 || layerBits !== 1) return null
  const bitrateIndex = (buffer[offset + 2] >> 4) & 0xf
  const rateIndex = (buffer[offset + 2] >> 2) & 3
  const padding = (buffer[offset + 2] >> 1) & 1
  const bitrates = versionBits === 3 ? MP3_BITRATES_V1 : MP3_BITRATES_V2
  const bitrate = bitrates[bitrateIndex]
  const slot = MP3_VERSION_SLOT[versionBits]
  const rates = MP3_RATES[rateIndex]
  if (!bitrate || slot === undefined || !rates) return null
  const sampleRate = rates[slot]
  if (!sampleRate) return null
  const length =
    versionBits === 3
      ? Math.floor((144000 * bitrate) / sampleRate) + padding
      : Math.floor((72000 * bitrate) / sampleRate) + padding
  if (!length) return null
  const channelMode = (buffer[offset + 3] >> 6) & 3
  return {
    length,
    sample_rate: sampleRate,
    channels: channelMode === 3 ? 1 : 2,
    bitrate_kbps: bitrate,
    samples: versionBits === 3 ? 1152 : 576,
  }
}

function readMp3Info(buffer) {
  if (!Buffer.isBuffer(buffer) || buffer.length < 4) return null
  let offset = 0
  if (buffer.toString('ascii', 0, 3) === 'ID3' && buffer.length >= 10) {
    const size =
      ((buffer[6] & 0x7f) << 21) |
      ((buffer[7] & 0x7f) << 14) |
      ((buffer[8] & 0x7f) << 7) |
      (buffer[9] & 0x7f)
    offset = 10 + size + (buffer[5] & 0x10 ? 10 : 0)
  }
  while (
    offset + 4 <= buffer.length &&
    !(buffer[offset] === 0xff && (buffer[offset + 1] & 0xe0) === 0xe0)
  ) {
    offset += 1
  }
  const first = parseMp3Frame(buffer, offset)
  if (!first) return null
  let cursor = offset
  let frames = 0
  let samples = 0
  while (cursor + 4 <= buffer.length) {
    const frame = parseMp3Frame(buffer, cursor)
    if (!frame || frame.sample_rate !== first.sample_rate) break
    if (cursor + frame.length > buffer.length) break
    frames += 1
    samples += frame.samples
    cursor += frame.length
  }
  const duration = frames
    ? samples / first.sample_rate
    : ((buffer.length - offset) * 8) / (first.bitrate_kbps * 1000)
  return {
    duration_s: Math.round(duration * 100) / 100,
    sample_rate: first.sample_rate,
    channels: first.channels,
    bitrate_kbps: first.bitrate_kbps,
    frames,
  }
}

function escapeXml(text) {
  return String(text).replace(/[&<>"']/g, (char) => {
    if (char === '&') return '&amp;'
    if (char === '<') return '&lt;'
    if (char === '>') return '&gt;'
    if (char === '"') return '&quot;'
    return '&apos;'
  })
}

function voiceLocale(voice) {
  const match = String(voice).match(/^([a-z]{2,3}-[A-Za-z]{2,4})-/)
  return match ? match[1] : 'pt-BR'
}

function signed(value) {
  return `${value >= 0 ? '+' : ''}${value}`
}

function buildSsml({ text, voice, rate = 0, pitch = 0, volume = 100 }) {
  const lang = voiceLocale(voice)
  const ssml =
    `<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang='${lang}'>` +
    `<voice name='${voice}'><prosody pitch='${signed(pitch * 4)}Hz' rate='${signed(rate * 10)}%' ` +
    `volume='${signed(volume - 100)}%'>${escapeXml(text)}</prosody></voice></speak>`
  return ssml
}

let clockOffsetMs = 0

function synthUrl(offsetMs) {
  const connectionId = crypto.randomBytes(16).toString('hex')
  return (
    `${WSS_URL}?TrustedClientToken=${TRUSTED_CLIENT_TOKEN}` +
    `&Sec-MS-GEC=${secMsGec(Date.now() + offsetMs)}` +
    `&Sec-MS-GEC-Version=${GEC_VERSION}&ConnectionId=${connectionId}`
  )
}

function synthesizeAttempt(options, offsetMs) {
  const timeoutMs = options.timeoutMs || DEFAULT_TIMEOUT_MS
  return new Promise((resolve, reject) => {
    const started = Date.now()
    const ws = new WebSocket(synthUrl(offsetMs), {
      headers: { 'User-Agent': USER_AGENT, Origin: ORIGIN },
      handshakeTimeout: HANDSHAKE_TIMEOUT_MS,
      perMessageDeflate: false,
      maxPayload: MAX_AUDIO_BYTES,
    })
    const chunks = []
    const requestId = crypto.randomBytes(16).toString('hex')
    let settled = false
    let timer = null
    const finish = (error) => {
      if (settled) return
      settled = true
      if (timer) clearTimeout(timer)
      try {
        ws.terminate()
      } catch {}
      if (error) {
        error.ms = Date.now() - started
        reject(error)
        return
      }
      if (!chunks.length) {
        reject(
          Object.assign(new Error('O Edge encerrou a fala sem devolver áudio.'), {
            code: 'VOICE_FAILED',
            hint: 'Tente de novo com um texto mais curto ou use provider "sapi".',
          })
        )
        return
      }
      resolve({
        buffer: Buffer.concat(chunks),
        request_id: requestId,
        ms: Date.now() - started,
      })
    }
    timer = setTimeout(() => {
      finish(
        Object.assign(new Error(`A síntese Edge excedeu ${Math.round(timeoutMs / 1000)} s.`), {
          code: 'TIMEOUT',
          hint: 'Gere um texto mais curto ou tente de novo.',
        })
      )
    }, timeoutMs + HANDSHAKE_TIMEOUT_MS)
    ws.on('open', () => {
      const timestamp = new Date().toISOString()
      const config =
        `X-Timestamp:${timestamp}\r\n` +
        'Content-Type:application/json; charset=utf-8\r\n' +
        'Path:speech.config\r\n\r\n' +
        JSON.stringify({
          context: {
            synthesis: {
              audio: {
                metadataoptions: { sentenceBoundaryEnabled: 'false', wordBoundaryEnabled: 'false' },
                outputFormat: OUTPUT_FORMAT,
              },
            },
          },
        })
      const ssml =
        `X-RequestId:${requestId}\r\n` +
        'Content-Type:application/ssml+xml\r\n' +
        `X-Timestamp:${timestamp}Z\r\n` +
        'Path:ssml\r\n\r\n' +
        buildSsml(options)
      ws.send(config)
      ws.send(ssml)
    })
    ws.on('message', (data, isBinary) => {
      if (!isBinary) {
        const path = (String(data).match(/Path:([^\r\n]+)/) || [])[1] || ''
        if (/turn\.end/i.test(path)) finish(null)
        return
      }
      if (data.length < 2) return
      const headerLength = data.readUInt16BE(0)
      if (data.length < 2 + headerLength) return
      const header = data.toString('utf8', 2, 2 + headerLength)
      if (/Path:audio/i.test(header)) chunks.push(data.subarray(2 + headerLength))
    })
    ws.on('unexpected-response', (request, response) => {
      const serverDate = response.headers && response.headers.date
      try {
        request.destroy()
        response.destroy()
      } catch {}
      finish(
        Object.assign(new Error(`O Edge recusou a conexão (HTTP ${response.statusCode}).`), {
          code: 'VOICE_HTTP',
          statusCode: response.statusCode,
          serverDate,
          hint: 'Verifique a conexão com a internet e a hora do Windows; ou use provider "sapi".',
        })
      )
    })
    ws.on('error', (error) => {
      finish(
        Object.assign(new Error(`Falha na conexão com o Edge: ${error.message}`), {
          code: 'VOICE_FAILED',
          hint: 'Verifique a conexão com a internet ou use provider "sapi".',
        })
      )
    })
    ws.on('close', (code) => {
      if (!settled) {
        finish(
          Object.assign(new Error(`A conexão Edge fechou antes do áudio (código ${code}).`), {
            code: 'VOICE_FAILED',
            hint: 'Tente de novo ou use provider "sapi".',
          })
        )
      }
    })
  })
}

async function synthesizeEdge(options) {
  try {
    return await synthesizeAttempt(options, clockOffsetMs)
  } catch (error) {
    if (error && error.statusCode === 403 && error.serverDate) {
      const serverTime = Date.parse(error.serverDate)
      if (Number.isFinite(serverTime)) {
        const skew = serverTime - Date.now()
        if (Math.abs(skew) > 1500) {
          clockOffsetMs = skew
          return synthesizeAttempt(options, clockOffsetMs)
        }
      }
    }
    throw error
  }
}

module.exports = {
  TRUSTED_CLIENT_TOKEN,
  fetchEdgeVoices,
  readMp3Info,
  synthesizeEdge,
  secMsGec,
  v2Token,
  normalizeGender,
  buildSsml,
  voiceLocale,
}
