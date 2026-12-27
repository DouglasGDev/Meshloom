const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { spawn } = require('node:child_process')
const { MPEGDecoder } = require('mpg123-decoder')
const { programPath } = require('./programs.cjs')

// Clones antigos têm o Rhubarb dentro do app; o que se baixa hoje vai para a pasta de programas.
const OLD_DIR = path.join(__dirname, 'bin', 'rhubarb')
const BIN_DIR =
  process.env.MESHLOOM_RHUBARB_DIR ||
  (fs.existsSync(path.join(OLD_DIR, 'rhubarb.exe')) ? OLD_DIR : programPath('rhubarb'))
const RHUBARB_EXE = path.join(BIN_DIR, 'rhubarb.exe')
const MAX_BYTES = 40 * 1024 * 1024
const MAX_CUES = 2000
const DEFAULT_TIMEOUT_MS = 120000
const VISEMES = new Set(['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'X'])

class LipSyncError extends Error {
  constructor(code, message, hint = '') {
    super(message)
    this.code = code
    this.hint = hint
  }
}

function rhubarbAvailable() {
  return fs.existsSync(RHUBARB_EXE)
}

function pcm16Wav(channels, sampleRate) {
  const frames = channels[0] ? channels[0].length : 0
  const mono = new Float32Array(frames)
  for (let channel = 0; channel < channels.length; channel += 1) {
    const data = channels[channel]
    for (let index = 0; index < frames; index += 1) {
      mono[index] += data[index] / channels.length
    }
  }
  const dataSize = frames * 2
  const buffer = Buffer.alloc(44 + dataSize)
  buffer.write('RIFF', 0, 'ascii')
  buffer.writeUInt32LE(36 + dataSize, 4)
  buffer.write('WAVE', 8, 'ascii')
  buffer.write('fmt ', 12, 'ascii')
  buffer.writeUInt32LE(16, 16)
  buffer.writeUInt16LE(1, 20)
  buffer.writeUInt16LE(1, 22)
  buffer.writeUInt32LE(sampleRate, 24)
  buffer.writeUInt32LE(sampleRate * 2, 28)
  buffer.writeUInt16LE(2, 32)
  buffer.writeUInt16LE(16, 34)
  buffer.write('data', 36, 'ascii')
  buffer.writeUInt32LE(dataSize, 40)
  for (let index = 0; index < frames; index += 1) {
    const sample = Math.max(-1, Math.min(1, mono[index]))
    buffer.writeInt16LE(Math.round(sample * 32767), 44 + index * 2)
  }
  return buffer
}

async function mp3ToWav(mp3Path, wavPath) {
  const decoder = new MPEGDecoder()
  try {
    await decoder.ready
    const decoded = decoder.decode(fs.readFileSync(mp3Path))
    if (!decoded || !decoded.samplesDecoded || !decoded.channelData.length) {
      throw new LipSyncError(
        'LIP_SYNC_FAILED',
        'Não foi possível decodificar o áudio MP3 para análise.',
        'Gere a fala novamente com generate_voice e tente de novo.'
      )
    }
    fs.writeFileSync(wavPath, pcm16Wav(decoded.channelData, decoded.sampleRate))
    return { sampleRate: decoded.sampleRate, duration_s: decoded.samplesDecoded / decoded.sampleRate }
  } finally {
    try {
      decoder.free()
    } catch {}
  }
}

function runRhubarb(args, timeoutMs) {
  return new Promise((resolve, reject) => {
    let child
    try {
      child = spawn(RHUBARB_EXE, args, { windowsHide: true })
    } catch (error) {
      reject(
        new LipSyncError(
          'LIP_SYNC_UNAVAILABLE',
          `O Rhubarb não pôde ser iniciado: ${error.message}`,
          'Instale pelo quadro "esta máquina", em Ajustes.'
        )
      )
      return
    }
    let stderr = ''
    const timer = setTimeout(() => {
      try {
        child.kill()
      } catch {}
      reject(
        new LipSyncError(
          'TIMEOUT',
          `A análise labial excedeu ${Math.round(timeoutMs / 1000)} s.`,
          'Use uma fala mais curta (até 600 caracteres).'
        )
      )
    }, timeoutMs)
    child.stderr.on('data', (chunk) => {
      stderr += chunk
    })
    child.stdout.on('data', () => {})
    child.on('error', (error) => {
      clearTimeout(timer)
      reject(
        new LipSyncError(
          'LIP_SYNC_UNAVAILABLE',
          `O Rhubarb não pôde ser executado: ${error.message}`,
          'Instale pelo quadro "esta máquina", em Ajustes.'
        )
      )
    })
    child.on('close', (code) => {
      clearTimeout(timer)
      resolve({ code, stderr: stderr.trim() })
    })
  })
}

function parseMouthCues(payload, durationHint) {
  const raw = payload && Array.isArray(payload.mouthCues) ? payload.mouthCues : null
  if (!raw || raw.length < 1 || raw.length > MAX_CUES) {
    throw new LipSyncError(
      'LIP_SYNC_FAILED',
      'O Rhubarb não devolveu bocas válidas.',
      'Tente de novo com outra fala.'
    )
  }
  const cues = []
  let previousEnd = 0
  for (const item of raw) {
    const start = Number(item && item.start)
    const end = Number(item && item.end)
    const viseme = String((item && item.value) || '').trim().toUpperCase()
    if (!Number.isFinite(start) || !Number.isFinite(end) || end <= start || start < 0) {
      throw new LipSyncError(
        'LIP_SYNC_FAILED',
        `O Rhubarb devolveu uma boca com tempo inválido: ${JSON.stringify(item)}.`,
        'Tente de novo com outra fala.'
      )
    }
    if (!VISEMES.has(viseme)) {
      throw new LipSyncError(
        'LIP_SYNC_FAILED',
        `Viseme desconhecido do Rhubarb: ${viseme || 'vazio'}.`,
        'Use o Rhubarb 1.14 com as formas estendidas GHX.'
      )
    }
    if (start < previousEnd - 0.005) {
      throw new LipSyncError(
        'LIP_SYNC_FAILED',
        `Bocas fora de ordem em ${start.toFixed(3)} s.`,
        'Tente de novo com outra fala.'
      )
    }
    previousEnd = end
    cues.push({
      start_s: Math.round(start * 10000) / 10000,
      end_s: Math.round(end * 10000) / 10000,
      viseme,
    })
  }
  const duration =
    Number.isFinite(durationHint) && durationHint > 0
      ? Math.max(durationHint, cues[cues.length - 1].end_s)
      : cues[cues.length - 1].end_s
  return { cues, duration_s: Math.round(duration * 100) / 100 }
}

async function analyzeSpeech({ audioPath, timeoutMs } = {}) {
  const started = Date.now()
  const source = typeof audioPath === 'string' ? audioPath.trim() : ''
  if (!source) {
    throw new LipSyncError(
      'INVALID_PARAM',
      'audio precisa ser o caminho de um WAV ou MP3 gerado.',
      'Use o path devolvido por generate_voice.'
    )
  }
  const absolute = path.resolve(source)
  let stat
  try {
    stat = fs.statSync(absolute)
  } catch {
    throw new LipSyncError(
      'INVALID_PARAM',
      `O áudio ${source} não existe.`,
      'Use exatamente o path devolvido por generate_voice; não invente caminhos.'
    )
  }
  if (!stat.isFile()) {
    throw new LipSyncError('INVALID_PARAM', `${source} não é um arquivo de áudio.`)
  }
  if (stat.size > MAX_BYTES) {
    throw new LipSyncError('INVALID_PARAM', 'O áudio passa de 40 MB.')
  }
  if (!rhubarbAvailable()) {
    throw new LipSyncError(
      'LIP_SYNC_UNAVAILABLE',
      'O Rhubarb Lip Sync não está instalado neste app.',
      'Instale pelo quadro "esta máquina", em Ajustes.'
    )
  }
  const extension = path.extname(absolute).toLowerCase()
  if (extension !== '.wav' && extension !== '.mp3') {
    throw new LipSyncError(
      'INVALID_PARAM',
      `Formato ${extension || 'vazio'} não serve para sincronia labial.`,
      'Use o WAV ou MP3 devolvido por generate_voice.'
    )
  }
  const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-lip-'))
  try {
    let wavPath = absolute
    let decoded = null
    if (extension === '.mp3') {
      wavPath = path.join(tempDir, 'speech.wav')
      decoded = await mp3ToWav(absolute, wavPath)
    }
    const jsonPath = path.join(tempDir, 'cues.json')
    const result = await runRhubarb(
      ['-f', 'json', '-o', jsonPath, '-r', 'phonetic', '--extendedShapes', 'GHX', wavPath],
      timeoutMs || DEFAULT_TIMEOUT_MS
    )
    if (result.code !== 0) {
      throw new LipSyncError(
        'LIP_SYNC_FAILED',
        `O Rhubarb falhou (código ${result.code}): ${result.stderr || 'sem detalhes'}.`,
        'Confira se o áudio tem fala audível e tente de novo.'
      )
    }
    let payload
    try {
      payload = JSON.parse(fs.readFileSync(jsonPath, 'utf8'))
    } catch (error) {
      throw new LipSyncError(
        'LIP_SYNC_FAILED',
        `O Rhubarb devolveu um JSON inválido: ${error.message}.`,
        'Tente de novo com outra fala.'
      )
    }
    const parsed = parseMouthCues(payload, decoded && decoded.duration_s)
    return {
      ...parsed,
      cue_count: parsed.cues.length,
      source_format: extension.slice(1),
      rhythm_ms: Date.now() - started,
      ms: Date.now() - started,
    }
  } finally {
    try {
      fs.rmSync(tempDir, { recursive: true, force: true })
    } catch {}
  }
}

module.exports = {
  LipSyncError,
  analyzeSpeech,
  pcm16Wav,
  rhubarbAvailable,
  RHUBARB_EXE,
}
