const { analyzeSpeech, rhubarbAvailable } = require('./rhubarb.cjs')

const DEFAULT_FPS = 24
const MAX_FPS = 120
const MAX_FRAMES = 100000
const MAX_CUES = 2000

class LipToolError extends Error {
  constructor(code, message, hint = '') {
    super(message)
    this.code = code
    this.hint = hint
  }
}

function optionalInt(value, name, min, max, fallback) {
  if (value === undefined || value === null || value === '') return fallback
  const number = Number(value)
  if (!Number.isInteger(number) || number < min || number > max) {
    throw new LipToolError(
      'INVALID_PARAM',
      `${name} precisa ser inteiro entre ${min} e ${max}.`
    )
  }
  return number
}

function requiredText(value, name, maxLength) {
  if (typeof value !== 'string' || !value.trim()) {
    throw new LipToolError('INVALID_PARAM', `${name} precisa ser um texto.`)
  }
  const text = value.trim()
  if (text.length > maxLength) {
    throw new LipToolError('INVALID_PARAM', `${name} passa de ${maxLength} caracteres.`)
  }
  return text
}

function optionalFlag(value, name) {
  if (value === undefined || value === null) return undefined
  if (typeof value !== 'boolean') {
    throw new LipToolError('INVALID_PARAM', `${name} precisa ser true ou false.`)
  }
  return value
}

function optionalNumber(value, name, min, max) {
  if (value === undefined || value === null || value === '') return undefined
  const number = Number(value)
  if (!Number.isFinite(number) || number < min || number > max) {
    throw new LipToolError('INVALID_PARAM', `${name} precisa estar entre ${min} e ${max}.`)
  }
  return number
}

function frameCues(cues, fps, frameStart) {
  let previousEnd = frameStart
  return cues.map((cue) => {
    let startFrame = frameStart + Math.round(cue.start_s * fps)
    let endFrame = frameStart + Math.round(cue.end_s * fps)
    if (startFrame < previousEnd) startFrame = previousEnd
    if (endFrame <= startFrame) endFrame = startFrame + 1
    previousEnd = endFrame
    return {
      start_s: Math.round((startFrame / fps) * 10000) / 10000,
      end_s: Math.round((endFrame / fps) * 10000) / 10000,
      viseme: cue.viseme,
      weight: 1,
    }
  })
}

async function runLipSyncTool(args, { analyzer = analyzeSpeech, callBlender } = {}) {
  const started = Date.now()
  try {
    const params = args || {}
    const object = requiredText(params.object, 'object', 64)
    const audio = requiredText(params.audio, 'audio', 500)
    const frameStart = optionalInt(params.frame_start, 'frame_start', 1, MAX_FRAMES, 1)
    const fps = optionalInt(params.fps, 'fps', 1, MAX_FPS, DEFAULT_FPS)
    const actionName =
      params.action_name === undefined || params.action_name === null
        ? undefined
        : requiredText(params.action_name, 'action_name', 64)
    const blink = optionalFlag(params.blink, 'blink')
    const blinkEveryS = optionalNumber(params.blink_every_s, 'blink_every_s', 1.0, 10.0)
    if (!analyzer) {
      throw new LipToolError(
        'LIP_SYNC_UNAVAILABLE',
        'O analisador de fala não está disponível.'
      )
    }
    if (typeof callBlender !== 'function') {
      throw new LipToolError(
        'LIP_SYNC_UNAVAILABLE',
        'O Blender não está conectado para aplicar a sincronia labial.',
        'Abra o Blender com o addon Meshloom e tente de novo.'
      )
    }
    const analysis = await analyzer({ audioPath: audio })
    if (!analysis || !Array.isArray(analysis.cues) || !analysis.cues.length) {
      throw new LipToolError(
        'LIP_SYNC_FAILED',
        'Nenhuma boca foi detectada na fala.',
        'Confira se o áudio tem fala audível e gere novamente.'
      )
    }
    if (analysis.cues.length > MAX_CUES) {
      throw new LipToolError('INVALID_PARAM', 'A fala tem bocas demais para animar.')
    }
    const cues = frameCues(analysis.cues, fps, 0)
    const envelope = await callBlender('lip_sync_face', {
      object,
      cues,
      frame_start: frameStart,
      fps,
      interpolation: 'LINEAR',
      ...(actionName ? { action_name: actionName } : {}),
      ...(blink === undefined ? {} : { blink }),
      ...(blinkEveryS === undefined ? {} : { blink_every_s: blinkEveryS }),
    })
    if (!envelope || !envelope.ok) {
      const error = (envelope && envelope.error) || {}
      return {
        ok: false,
        error: {
          code: error.code || 'LIP_SYNC_FAILED',
          message: error.message || 'O Blender recusou a sincronia labial.',
          hint: error.hint || '',
        },
      }
    }
    const data = envelope.data || {}
    const range = Array.isArray(data.action_range) ? data.action_range : []
    const seconds = Number(analysis.duration_s || 0)
    const suggestedFrame = Number.isInteger(data.suggested_frame)
      ? data.suggested_frame
      : null
    const blinkFrames = Array.isArray(data.blink_frames) ? data.blink_frames : []
    const summary =
      `Rosto ${object}: ${cues.length} bocas sincronizadas (${seconds.toFixed(2)} s, ${fps} fps)` +
      (blinkFrames.length
        ? ` e ${blinkFrames.length} piscada${blinkFrames.length === 1 ? '' : 's'}`
        : '') +
      `, ação ${data.action || actionName || 'SN_Face_Talk'} em frames ${range.join('–') || '?'}. ` +
      (suggestedFrame === null
        ? 'Posicione a câmera, ilumine a cena com add_light (sem luz o render sai escuro) e renderize um frame da fala.'
        : `Vá ao frame ${suggestedFrame} com set_frame {"frame":${suggestedFrame}} e renderize: é onde a boca abre mais.`)
    return {
      ok: true,
      summary,
      sceneRev: envelope.sceneRev || null,
      changed: envelope.changed || null,
      data: {
        object,
        audio,
        cue_count: cues.length,
        duration_s: seconds,
        fps,
        action: data.action || actionName || null,
        action_range: range,
        suggested_frame: suggestedFrame,
        suggested_viseme: data.suggested_viseme || null,
        blink_frames: blinkFrames,
        source_format: analysis.source_format || null,
        analysis_ms: analysis.rhythm_ms || analysis.ms || null,
        ms: Date.now() - started,
      },
    }
  } catch (error) {
    return {
      ok: false,
      error: {
        code: error.code || 'LIP_SYNC_FAILED',
        message: String((error && error.message) || error),
        hint: error.hint || '',
      },
    }
  }
}

module.exports = {
  LipToolError,
  frameCues,
  runLipSyncTool,
  rhubarbAvailable,
}
