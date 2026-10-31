const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { spawn } = require('node:child_process')

const MAX_TEXT = 600
const MAX_RATE = 10
const MAX_BYTES = 40 * 1024 * 1024
const DEFAULT_TIMEOUT_MS = 60000

class VoiceError extends Error {
  constructor(code, message, hint = '') {
    super(message)
    this.code = code
    this.hint = hint
  }
}

function defaultAudioDir() {
  return path.join(
    process.env.MESHLOOM_STATE_DIR || path.join(os.homedir(), '.meshloom'),
    'audio'
  )
}

const SCRIPT = [
  'param([string]$TextPath,[string]$OutPath,[string]$VoiceName,[int]$Rate)',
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
  '$synth.Volume = 100',
  '$synth.SetOutputToWaveFile($OutPath)',
  '$synth.Speak($text)',
  '$synth.Dispose()',
  '[Console]::Out.WriteLine($selected)',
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

function runPowerShell(args, timeoutMs) {
  return new Promise((resolve, reject) => {
    let child
    try {
      child = spawn(
        'powershell.exe',
        ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', ...args],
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
          `A síntese de voz excedeu ${Math.round(timeoutMs / 1000)} s.`,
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
          'generate_voice usa o SAPI do Windows; verifique se powershell.exe existe.'
        )
      )
    })
    child.on('close', (code) => {
      clearTimeout(timer)
      resolve({ code, stdout: stdout.trim(), stderr: stderr.trim() })
    })
  })
}

async function generateVoice(options = {}) {
  if (process.platform !== 'win32') {
    throw new VoiceError(
      'UNSUPPORTED',
      'generate_voice usa o SAPI do Windows e só funciona no Windows.',
      'Gere o áudio por fora e adicione com add_audio usando um WAV existente.'
    )
  }
  const text = String(options.text || '').trim()
  if (!text || text.length > MAX_TEXT) {
    throw new VoiceError(
      'INVALID_PARAM',
      `text precisa ter de 1 a ${MAX_TEXT} caracteres.`,
      'Ex.: {"text": "Olá, eu sou o personagem desta cena.", "rate": 0}.'
    )
  }
  const rate = options.rate === undefined ? 0 : Number(options.rate)
  if (!Number.isInteger(rate) || Math.abs(rate) > MAX_RATE) {
    throw new VoiceError(
      'INVALID_PARAM',
      `rate precisa ser inteiro entre -${MAX_RATE} e ${MAX_RATE}.`,
      '0 é a velocidade normal; -3 fala mais devagar, 3 mais rápido.'
    )
  }
  const voice = options.voice ? String(options.voice).trim() : ''
  if (voice.length > 80 || /[\u0000-\u001f]/.test(voice)) {
    throw new VoiceError(
      'INVALID_PARAM',
      'voice inválido.',
      'Omita voice para usar a voz pt-BR instalada; ou informe o nome exato listado pelo Windows.'
    )
  }
  const dir = options.dir || defaultAudioDir()
  fs.mkdirSync(dir, { recursive: true })
  const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-voice-'))
  const scriptPath = path.join(tempDir, 'speak.ps1')
  const textPath = path.join(tempDir, 'texto.txt')
  const outPath = path.join(dir, `voz_${Date.now()}.wav`)
  fs.writeFileSync(scriptPath, SCRIPT, 'utf8')
  fs.writeFileSync(textPath, '\ufeff' + text, 'utf8')
  const started = Date.now()
  try {
    const result = await runPowerShell(
      [scriptPath, textPath, outPath, voice, String(rate)],
      options.timeoutMs || DEFAULT_TIMEOUT_MS
    )
    if (result.code === 3 || result.stderr.includes('VOICE_NOT_FOUND')) {
      const list = result.stderr.includes('VOICE_NOT_FOUND:')
        ? result.stderr.split('VOICE_NOT_FOUND:')[1].trim()
        : ''
      throw new VoiceError(
        'VOICE_NOT_FOUND',
        `A voz "${voice}" não está instalada.`,
        list
          ? `Vozes instaladas: ${list}. Use uma delas em voice ou omita voice para a pt-BR.`
          : 'Omita voice para usar a voz pt-BR padrão do Windows.'
      )
    }
    if (result.code === 2 || result.stderr.includes('EMPTY_TEXT')) {
      throw new VoiceError('INVALID_PARAM', 'O texto da voz ficou vazio.')
    }
    if (result.code !== 0) {
      throw new VoiceError(
        'VOICE_FAILED',
        `A síntese falhou (código ${result.code}): ${result.stderr || 'sem detalhes'}.`,
        'Tente um texto mais curto ou omita voice.'
      )
    }
    const buffer = fs.readFileSync(outPath)
    const info = readWavInfo(buffer)
    if (!info) {
      throw new VoiceError(
        'VOICE_FAILED',
        'O SAPI não gerou um WAV válido.',
        'Tente de novo com outro texto ou sem voice.'
      )
    }
    if (buffer.length > MAX_BYTES) {
      throw new VoiceError('INVALID_PARAM', 'O áudio gerado passou de 40 MB.')
    }
    return {
      path: outPath,
      bytes: buffer.length,
      duration_s: info.duration_s,
      sample_rate: info.sample_rate,
      channels: info.channels,
      voice: result.stdout || voice || 'padrão do Windows',
      rate,
      ms: Date.now() - started,
    }
  } finally {
    try {
      fs.rmSync(tempDir, { recursive: true, force: true })
    } catch {}
  }
}

async function runVoiceTool(name, args, options = {}) {
  const params = args || {}
  try {
    if (name !== 'generate_voice') {
      throw new VoiceError('UNSUPPORTED', `Tool de voz desconhecida: ${name}.`)
    }
    const result = await generateVoice({
      text: params.text,
      rate: params.rate,
      voice: params.voice,
      dir: options.dir,
      timeoutMs: options.timeoutMs,
    })
    return {
      ok: true,
      summary:
        `Voz gerada (${result.duration_s.toFixed(2)} s, ${Math.round(result.bytes / 1024)} KB, ` +
        `voz ${result.voice}) em ${result.path}. Adicione à cena com ` +
        `add_audio {"path": ${JSON.stringify(result.path)}}.`,
      data: result,
    }
  } catch (error) {
    return {
      ok: false,
      error: {
        code: (error && error.code) || 'VOICE_ERROR',
        message: String((error && error.message) || error),
        hint: (error && error.hint) || '',
      },
    }
  }
}

module.exports = {
  VoiceError,
  readWavInfo,
  generateVoice,
  runVoiceTool,
  defaultAudioDir,
}
