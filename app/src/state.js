import { decodeRate, fmtBytes, fmtCost, fmtInt, fmtMs, fmtRate } from './lib/format.js'

const MAX_THREAD = 500
const MAX_FEED = 300
const MAX_SEEN = 6000
export const TOOL_META = {
  scene_digest: { icon: 'scan', group: 'leitura' },
  use_skill: { icon: 'layers', group: 'habilidade' },
  add_primitive: { icon: 'cube', group: 'criação' },
  add_shape: { icon: 'cube', group: 'modelagem' },
  boolean_op: { icon: 'cube', group: 'modelagem' },
  edit_faces: { icon: 'cube', group: 'modelagem' },
  duplicate_object: { icon: 'layers', group: 'modelagem' },
  export_model: { icon: 'film', group: 'exportação' },
  set_transform: { icon: 'move', group: 'transformação' },
  delete_object: { icon: 'trash', group: 'edição' },
  create_material: { icon: 'layers', group: 'material' },
  assign_material: { icon: 'layers', group: 'material' },
  uv_unwrap: { icon: 'scan', group: 'acabamento' },
  set_shading: { icon: 'eye', group: 'visual' },
  capture_viewport: { icon: 'camera', group: 'leitura visual' },
  add_camera: { icon: 'camera', group: 'cena' },
  add_light: { icon: 'sun', group: 'cena' },
  configure_scene: { icon: 'film', group: 'cena' },
  render_camera: { icon: 'film', group: 'leitura visual' },
  add_audio: { icon: 'mic', group: 'áudio' },
  generate_voice: { icon: 'mic', group: 'áudio' },
  list_voices: { icon: 'mic', group: 'áudio' },
  generate_mesh: { icon: 'cube', group: 'foto → 3D' },
  update_plan: { icon: 'list', group: 'plano' },
  add_armature: { icon: 'move', group: 'rig' },
  bind_armature: { icon: 'move', group: 'rig' },
  pose_bone: { icon: 'move', group: 'rig' },
  keyframe_object: { icon: 'play', group: 'animação' },
  python_exec: { icon: 'terminal', group: 'escape' },
}

export const STAGE_LABELS = {
  prep: 'preparo',
  blockout: 'blockout',
  refine: 'refino',
  materials: 'materiais',
  animation: 'animação',
  validate: 'validação',
  export: 'exportação',
}

export function createInitialState() {
  return {
    booted: false,
    bootError: '',
    session: null,
    config: null,
    project: null,
    update: null,
    blender: { connected: false },
    mirror: { connected: false, width: 640, height: 360, fps: 0 },
    scene: null,
    stats: null,
    playback: null,
    thread: [],
    plan: [],
    status: { phase: 'idle', detail: '' },
    context: null,
    metrics: null,
    turn: null,
    firstPixel: null,
    provider: null,
    mesh: null,
    meshWeights: null,
    setup: null,
    setupStep: null,
    setupFailures: {},
    logAvailable: false,
    logError: '',
    blenderCommand: null,
    feed: [],
    seen: new Set(),
  }
}

function eventKey(event) {
  const data = event.data || {}
  const id = data.id || data.callId || data.toolCallId || ''
  return `${event.type}|${event.ts || 0}|${id}`
}

function pushThread(state, item) {
  const thread = [...state.thread, item]
  return thread.length > MAX_THREAD ? thread.slice(thread.length - MAX_THREAD) : thread
}

function updateTool(thread, callId, mutate) {
  let found = false
  const next = thread.map((item) => {
    if (item.kind === 'tool' && item.callId === callId) {
      found = true
      return mutate(item)
    }
    return item
  })
  return { found, thread: next }
}

function toolItemFromStart(data) {
  return {
    kind: 'tool',
    callId: data.callId,
    tool: data.tool,
    args: data.args || {},
    status: data.cancelled ? 'cancelled' : 'running',
    ts: data.ts,
    summary: '',
    changed: null,
    result: null,
    error: null,
    ms: 0,
    sceneRev: null,
    artifact: null,
  }
}

function sceneFromDigest(digest, blender) {
  if (!digest) return null
  return {
    rev: digest.rev,
    objectCount: digest.object_count,
    tris: digest.total_tris,
    scene: digest.scene,
    units: digest.units,
    frame: digest.frame,
    objects: digest.objects || [],
    materials: digest.materials || [],
    selection: digest.selection || [],
    blender,
    at: Date.now(),
  }
}

function feedEntry(event) {
  const data = event.data || {}
  switch (event.type) {
    case 'user.message':
      return { tag: 'user', group: 'thread', text: clip(data.text, 160) }
    case 'assistant.message':
      return {
        tag: data.synthetic ? 'narração' : 'llm',
        group: 'llm',
        text: clip(data.text, 160),
      }
    case 'assistant.delta':
      return null
    case 'tool.start':
      return {
        tag: 'tool',
        group: 'tools',
        text: `${data.tool} ${clip(JSON.stringify(data.args || {}), 120)}`,
      }
    case 'tool.result':
      return {
        tag: 'tool',
        group: 'tools',
        text: `${data.tool} ${data.ok ? 'ok' : data.cancelled ? 'cancelado' : 'erro'} · ${
          data.ms || 0
        } ms${data.summary ? ' · ' + clip(data.summary, 100) : ''}`,
        warn: !data.ok,
      }
    case 'plan.updated':
      return { tag: 'plano', group: 'tools', text: `${(data.items || []).length} itens` }
    case 'turn.end':
      return {
        tag: 'turno',
        group: 'llm',
        text: `${data.reason} · ${data.tools} tools · ${data.ms} ms${
          data.firstPixelMs !== null && data.firstPixelMs !== undefined
            ? ' · 1º pixel ' + data.firstPixelMs + ' ms'
            : ''
        }`,
      }
    case 'latency.first_pixel':
      return { tag: 'latência', group: 'llm', text: `${data.ms} ms via ${data.tool}` }
    case 'llm.metrics': {
      const m = data.metrics || {}
      return {
        tag: 'llm',
        group: 'llm',
        text: `${data.model} · 1º token ${data.firstDeltaMs ?? '—'} ms · ${fmtRate(decodeRate(m))} · prompt ${fmtInt(
          m.promptEvalCount
        )} t em ${fmtMs(m.promptEvalMs)} · total ${fmtMs(data.totalMs)}`,
      }
    }
    case 'context.snapshot':
      return {
        tag: 'contexto',
        group: 'system',
        text: `turno ${data.turn} · iteração ${data.iteration} · ${data.characters} chars · ${data.history.length} mensagens`,
      }
    case 'observation.message':
      return {
        tag: 'observação',
        group: 'llm',
        text: clip(data.text, Number.isFinite(data.ms) ? 116 : 130) + costSuffix(data),
      }
    case 'reference.brief':
      return {
        tag: 'referência',
        group: 'llm',
        text: data.error
          ? clip(data.error, 130)
          : clip(data.text, Number.isFinite(data.ms) ? 146 : 160) + costSuffix(data),
        warn: Boolean(data.error),
      }
    case 'artifact':
      return {
        tag: 'captura',
        group: 'tools',
        text: `${data.width}×${data.height}${data.label ? ' · ' + data.label : ''}`,
      }
    case 'scene.sync':
      return {
        tag: 'cena',
        group: 'scene',
        text: `rev ${data.rev} · ${data.objectCount} objetos · ${data.tris} tris`,
      }
    case 'scene.stats':
      return null
    case 'blender.status':
      return {
        tag: 'blender',
        group: 'system',
        text: data.connected
          ? `conectado · ${data.blender || ''} · rev ${data.rev ?? '—'}`
          : `desconectado${data.lastError ? ' · ' + data.lastError : ''}`,
        warn: !data.connected,
      }
    case 'mirror.status':
      return {
        tag: 'espelho',
        group: 'system',
        text: data.connected
          ? `${data.width}×${data.height}`
          : `off${data.lastError ? ' · ' + data.lastError : ''}`,
        warn: !data.connected,
      }
    case 'agent.status':
      return null
    case 'mesh.status':
      return {
        tag: 'motor 3D',
        group: 'system',
        text: data.ready
          ? `${data.device || 'GPU'} · octree até ${data.octree_max}${data.bg_model ? ' · recorte' : ''}`
          : data.online
            ? `em ${data.url} sem o peso instalado`
            : `offline (${(data.tried || []).join(', ')})`,
        warn: !data.ready,
      }
    case 'mesh.progress':
      return null
    case 'mesh.weights': {
      if (data.phase === 'erro') {
        return {
          tag: 'peso 3D',
          group: 'system',
          text: `${data.code || 'erro'} · ${clip(data.message, 90)}`,
          warn: true,
        }
      }
      if (data.phase === 'pronto') {
        return { tag: 'peso 3D', group: 'system', text: `peso instalado · ${fmtBytes(data.value || data.max)}` }
      }
      return {
        tag: 'peso 3D',
        group: 'system',
        text: `${data.phase} · ${fmtBytes(data.value)} de ${fmtBytes(data.max)}`,
      }
    }
    case 'error':
      return {
        tag: data.scope || 'erro',
        group: 'system',
        text: clip(data.message, 140),
        error: true,
      }
    case 'provider.status': {
      const seen = (data.info || []).filter((entry) => entry.vision).length
      return {
        tag: 'provedor',
        group: 'system',
        text: data.ok
          ? `${(data.models || []).length} modelos${data.info && data.info.length ? ` · ${seen} com visão` : ''}`
          : data.error || 'falha',
        warn: !data.ok,
      }
    }
    case 'settings.updated':
      return {
        tag: 'ajustes',
        group: 'system',
        text: `${data.provider} · ${data.model}`,
      }
    case 'session.info':
      return { tag: 'sessão', group: 'system', text: `início · ${data.id}` }
    default:
      return null
  }
}

function clip(text, max) {
  const value = String(text ?? '')
  return value.length > max ? value.slice(0, max) + '…' : value
}

function costSuffix(data) {
  const cost = fmtCost(data)
  return cost ? ' · ' + cost : ''
}

function nextFeed(state, event) {
  const entry = feedEntry(event)
  if (!entry) return state.feed
  const feed = [...state.feed, { ...entry, id: eventKey(event), ts: event.ts }]
  return feed.length > MAX_FEED ? feed.slice(feed.length - MAX_FEED) : feed
}

export function applyEvent(state, event, options = {}) {
  if (!event || typeof event.type !== 'string') return state
  if (!options.allowDuplicate) {
    const key = eventKey(event)
    if (state.seen.has(key)) return state
    const seen = new Set(state.seen)
    seen.add(key)
    if (seen.size > MAX_SEEN) seen.clear()
    state = { ...state, seen }
  }
  const data = event.data || {}
  const ts = event.ts || Date.now()
  const feed = nextFeed(state, event)
  let next = { ...state, feed }

  switch (event.type) {
    case 'session.info': {
      next = {
        ...next,
        session: {
          id: data.id,
          startedAt: data.startedAt,
          model: data.model,
        },
        thread: [],
        plan: [],
        context: null,
        turn: null,
        firstPixel: null,
        metrics: null,
        status: { phase: 'idle', detail: '' },
      }
      break
    }
    case 'user.message': {
      next = {
        ...next,
        thread: pushThread(next, {
          kind: 'user',
          id: data.id,
          text: data.text || '',
          images: Array.isArray(data.images) ? data.images : [],
          ts,
        }),
      }
      break
    }
    case 'assistant.delta': {
      const index = next.thread.findIndex(
        (item) => item.kind === 'assistant' && item.id === data.id
      )
      if (index < 0) {
        next = {
          ...next,
          thread: pushThread(next, {
            kind: 'assistant',
            id: data.id,
            text: data.text || '',
            ts,
            streaming: true,
          }),
        }
      } else {
        const thread = next.thread.slice()
        const item = thread[index]
        thread[index] = { ...item, text: item.text + (data.text || ''), streaming: true }
        next = { ...next, thread }
      }
      break
    }
    case 'assistant.message': {
      const index = next.thread.findIndex(
        (item) => item.kind === 'assistant' && item.id === data.id
      )
      if (index >= 0) {
        const thread = next.thread.slice()
        thread[index] = {
          ...thread[index],
          text: data.text || '',
          streaming: false,
          synthetic: Boolean(data.synthetic),
        }
        next = { ...next, thread }
      } else {
        next = {
          ...next,
          thread: pushThread(next, {
            kind: 'assistant',
            id: data.id,
            text: data.text || '',
            ts,
            streaming: false,
            synthetic: Boolean(data.synthetic),
            callId: data.callId || null,
          }),
        }
      }
      break
    }
    case 'tool.start': {
      const exists = next.thread.some(
        (item) => item.kind === 'tool' && item.callId === data.callId
      )
      if (!exists) {
        next = {
          ...next,
          thread: pushThread(next, toolItemFromStart({ ...data, ts })),
        }
      }
      break
    }
    case 'tool.result': {
      const result = {
        ok: Boolean(data.ok),
        summary: data.summary || '',
        changed: data.changed || null,
        data: data.data || null,
        error: data.error || null,
        sceneRev: data.sceneRev ?? null,
        ms: data.ms || 0,
      }
      const status = data.cancelled ? 'cancelled' : data.ok ? 'ok' : 'error'
      const updated = updateTool(next.thread, data.callId, (item) => ({
        ...item,
        status,
        summary: data.summary || '',
        changed: data.changed || null,
        result,
        error: data.error || null,
        ms: data.ms || 0,
        sceneRev: data.sceneRev ?? item.sceneRev,
      }))
      if (updated.found) {
        next = { ...next, thread: updated.thread }
      } else {
        next = {
          ...next,
          thread: pushThread(next, {
            kind: 'tool',
            callId: data.callId,
            tool: data.tool,
            args: {},
            status,
            ts,
            summary: data.summary || '',
            changed: data.changed || null,
            result,
            error: data.error || null,
            ms: data.ms || 0,
            sceneRev: data.sceneRev ?? null,
            artifact: null,
          }),
        }
      }
      break
    }
    case 'artifact': {
      const updated = updateTool(next.thread, data.callId, (item) => ({
        ...item,
        artifact: {
          path: data.path,
          width: data.width,
          height: data.height,
          label: data.label || '',
          dataUrl: data.dataUrl || '',
        },
      }))
      if (updated.found) next = { ...next, thread: updated.thread }
      break
    }
    case 'plan.updated': {
      const items = Array.isArray(data.items) ? data.items : []
      const withoutPlan = next.thread.filter((item) => item.kind !== 'plan')
      next = {
        ...next,
        plan: items,
        thread: pushThread(
          { ...next, thread: withoutPlan },
          { kind: 'plan', id: 'plan', items, ts }
        ),
      }
      break
    }
    case 'context.snapshot': {
      next = { ...next, context: { ...data, ts } }
      break
    }
    case 'llm.metrics': {
      next = { ...next, metrics: { ...data, ts } }
      break
    }
    case 'latency.first_pixel': {
      next = { ...next, firstPixel: { ms: data.ms, tool: data.tool, ts } }
      break
    }
    case 'turn.end': {
      next = { ...next, turn: { ...data, ts } }
      if (data.firstPixelMs !== null && data.firstPixelMs !== undefined && !next.firstPixel) {
        next.firstPixel = { ms: data.firstPixelMs, tool: 'turno', ts }
      }
      break
    }
    case 'agent.status': {
      next = { ...next, status: { phase: data.phase || 'idle', detail: data.detail || '' } }
      break
    }
    case 'blender.status': {
      next = { ...next, blender: data }
      break
    }
    case 'mirror.status': {
      next = { ...next, mirror: data }
      break
    }
    case 'scene.sync': {
      next = { ...next, scene: data }
      break
    }
    case 'update.available': {
      next = { ...next, update: data }
      break
    }
    case 'project.updated': {
      next = { ...next, project: data }
      break
    }
    case 'scene.stats': {
      next = { ...next, stats: data }
      break
    }
    case 'scene.playback': {
      next = { ...next, playback: data }
      break
    }
    case 'provider.status': {
      next = { ...next, provider: data }
      break
    }
    case 'settings.updated': {
      next = { ...next, config: { ...(next.config || {}), ...data } }
      break
    }
    case 'mesh.status': {
      next = { ...next, mesh: data }
      break
    }
    case 'mesh.weights': {
      next = { ...next, meshWeights: data }
      break
    }
    case 'setup.status': {
      next = { ...next, setup: data, setupStep: null }
      break
    }
    case 'setup.progress': {
      const { [data.id]: _past, ...others } = next.setupFailures || {}
      next = {
        ...next,
        setupStep: data,
        setupFailures: data.phase === 'erro' ? { ...others, [data.id]: data.detail } : others,
      }
      break
    }
    case 'mesh.progress': {
      const updated = updateTool(next.thread, data.callId, (item) => ({
        ...item,
        progress: {
          phase: data.phase || '',
          value: Number(data.value) || 0,
          max: Number(data.max) || 0,
        },
      }))
      if (updated.found) next = { ...next, thread: updated.thread }
      break
    }
    case 'observation.message': {
      next = {
        ...next,
        thread: pushThread(next, {
          kind: 'observation',
          id: `obs_${ts}_${next.thread.length}`,
          text: data.text || '',
          artifactId: data.artifactId || '',
          ms: data.ms,
          loadMs: data.loadMs,
          ts,
        }),
      }
      break
    }
    case 'reference.brief': {
      next = {
        ...next,
        thread: pushThread(next, {
          kind: 'reference',
          id: `ref_${ts}_${next.thread.length}`,
          text: data.text || '',
          images: Array.isArray(data.images) ? data.images : [],
          error: data.error || '',
          ms: data.ms,
          loadMs: data.metrics && data.metrics.loadMs,
          ts,
        }),
      }
      break
    }
    case 'error': {
      next = {
        ...next,
        thread: pushThread(next, {
          kind: 'error',
          id: `err_${ts}_${next.thread.length}`,
          scope: data.scope || 'runtime',
          message: data.message || 'Erro desconhecido.',
          hint: data.hint || '',
          ts,
        }),
      }
      break
    }
    default:
      break
  }
  return next
}

export function restoreState(init) {
  let state = createInitialState()
  state = {
    ...state,
    booted: true,
    session: init.session || null,
    config: init.config || null,
    project: init.project || null,
    update: init.update || null,
    blender: init.blender || { connected: false },
    mirror: init.mirror || state.mirror,
    scene: init.sceneSync || null,
    playback: init.playback || null,
    mesh: init.mesh || null,
    setup: init.setup || null,
    logAvailable: Boolean(init.logAvailable),
    logError: init.logError || '',
    blenderCommand: init.blenderCommand || null,
  }
  const events = Array.isArray(init.events) ? init.events : []
  for (const event of events) {
    state = applyEvent(state, event, { allowDuplicate: true })
  }
  if (!state.status || state.status.phase !== 'idle') {
    state = { ...state, status: { phase: 'idle', detail: '' } }
  }
  return state
}

export function sceneView(state) {
  const scene = state.scene
  if (!scene) return null
  const rev = Math.max(scene.rev || 0, state.stats?.rev || 0, state.blender?.rev || 0)
  const objectCount = state.stats?.objects ?? scene.objectCount ?? 0
  return { ...scene, rev, objectCount, tris: scene.tris || 0 }
}

export function playbackView(state) {
  const scene = state.scene
  if (!state.blender?.connected || !scene) return null
  const live = state.playback
  const range = Array.isArray(scene.frameRange) ? scene.frameRange : []
  const frameStart = Number.isFinite(live?.frame_start) ? live.frame_start : Number(range[0])
  const frameEnd = Number.isFinite(live?.frame_end) ? live.frame_end : Number(range[1])
  if (!Number.isFinite(frameStart) || !Number.isFinite(frameEnd) || frameEnd <= frameStart) {
    return null
  }
  const raw = Number.isFinite(live?.frame) ? live.frame : Number(scene.frame)
  const frame = Number.isFinite(raw) ? Math.min(Math.max(raw, frameStart), frameEnd) : frameStart
  const fps = Math.max(1, Number(live?.fps ?? scene.fps) || 24)
  const span = frameEnd - frameStart
  return {
    playing: live ? Boolean(live.playing) : Boolean(scene.playing),
    live: Boolean(live),
    frame,
    frameStart,
    frameEnd,
    frames: span + 1,
    fps,
    at: (frame - frameStart) / fps,
    seconds: span / fps,
  }
}

export function activeTool(state) {
  if (state.status.phase !== 'acting') return null
  for (let index = state.thread.length - 1; index >= 0; index -= 1) {
    const item = state.thread[index]
    if (item.kind === 'tool' && item.status === 'running') return item
  }
  return null
}

export function planProgress(plan) {
  if (!Array.isArray(plan) || !plan.length) return { done: 0, total: 0, pct: 0 }
  const done = plan.filter((item) => item.status === 'done').length
  return { done, total: plan.length, pct: Math.round((done / plan.length) * 100) }
}
