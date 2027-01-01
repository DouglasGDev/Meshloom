const numberFmt = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 0 })

export function fmtInt(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  return numberFmt.format(Number(value))
}

export function fmtMs(ms) {
  if (ms === null || ms === undefined || Number.isNaN(Number(ms))) return '—'
  if (ms < 1000) return `${Math.round(ms)} ms`
  return `${(ms / 1000).toFixed(2).replace('.', ',')} s`
}

export function fmtSeconds(ms) {
  if (ms === null || ms === undefined) return '—'
  return (ms / 1000).toFixed(2).replace('.', ',')
}

export function decodeRate(metrics) {
  const count = Number(metrics && metrics.evalCount)
  const ms = Number(metrics && metrics.evalMs)
  if (!Number.isFinite(count) || !Number.isFinite(ms) || count <= 0 || ms <= 0) return null
  return (count / ms) * 1000
}

export function fmtCost(item) {
  if (!item || !Number.isFinite(item.ms)) return ''
  const load = Number.isFinite(item.loadMs) && item.loadMs > 1000 ? ' · carga ' + fmtMs(item.loadMs) : ''
  return fmtMs(item.ms) + load
}

export function fmtRate(value) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—'
  return `${Number(value).toFixed(1).replace('.', ',')} tok/s`
}

export function fmtRatio(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  return Number(value)
    .toFixed(3)
    .replace(/\.?0+$/, '')
    .replace('.', ',')
}

export function fmtMeters(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  return fmtRatio(value)
}

export function fmtDuration(seconds) {
  if (!Number.isFinite(seconds)) return '—'
  const tenths = Math.max(0, Math.round(seconds * 10))
  if (tenths < 600) {
    const text = (tenths / 10).toFixed(1).replace(/\.0$/, '').replace('.', ',')
    return `${text} s`
  }
  const total = Math.floor(tenths / 10)
  const rest = String(total % 60).padStart(2, '0')
  return `${Math.floor(total / 60)}:${rest}`
}

export function fmtVec(values, unit = '') {
  if (!Array.isArray(values)) return '—'
  const text = values.map(fmtMeters).join(', ')
  return unit ? `(${text}) ${unit}` : `(${text})`
}

export function fmtSize(vector) {
  if (!Array.isArray(vector)) return '—'
  return vector.map((value) => (Number(value) || 0).toFixed(2).replace(/\.?0+$/, '').replace('.', ',')).join(' × ') + ' m'
}

export function fmtTime(ts) {
  if (!ts) return '—'
  const date = new Date(ts)
  return date.toLocaleTimeString('pt-BR', { hour12: false })
}

export function shortId(id) {
  if (!id) return '—'
  return id.length > 10 ? id.slice(-6) : id
}

export function clip(text, max = 160) {
  const value = String(text ?? '')
  return value.length > max ? value.slice(0, max) + '…' : value
}

export function describeCall(tool, args = {}) {
  switch (tool) {
    case 'add_primitive': {
      const parts = [args.type || 'cube', args.name || '?']
      if (args.dimensions_m) parts.push(fmtVec(args.dimensions_m, 'm'))
      return parts.join(' · ')
    }
    case 'add_shape': {
      const points = args.profile || args.outline || args.path || args.sections || []
      return [args.kind || '?', args.name || '?', `${points.length} pontos`, args.material]
        .filter(Boolean)
        .join(' · ')
    }
    case 'boolean_op':
      return [args.object || '?', args.operation || 'difference', args.cutter || '?'].join(' · ')
    case 'edit_faces':
      return [args.object || '?', args.op || '?', args.amount_m !== undefined ? `${args.amount_m} m` : '']
        .filter(Boolean)
        .join(' · ')
    case 'duplicate_object':
      return [[args.object || '?'].flat().join(', '), args.mode || '?', args.axis, args.count ? `${args.count}×` : '']
        .filter(Boolean)
        .join(' · ')
    case 'export_model':
      return [args.format || 'glb', args.filename].filter(Boolean).join(' · ')
    case 'set_transform': {
      const parts = [args.object || '?']
      if (args.location_m) parts.push('→ ' + fmtVec(args.location_m, 'm'))
      if (args.rotation_deg) parts.push('rot ' + fmtVec(args.rotation_deg, '°'))
      if (args.scale) parts.push('escala ' + fmtVec(args.scale))
      if (args.parent !== undefined) parts.push('pai ' + (args.parent || 'nenhum'))
      return parts.join(' · ')
    }
    case 'delete_object':
      return args.object || '?'
    case 'create_material': {
      const parts = [args.name || '?']
      if (args.base_color) parts.push(args.base_color)
      if (args.preset) parts.push(args.preset)
      if (args.texture && args.texture !== 'none') parts.push(args.texture)
      return parts.join(' · ')
    }
    case 'assign_material': {
      const parts = [[args.object || '?'].flat().join(', '), '← ' + (args.material || '?')]
      if (args.faces) parts.push(args.faces.normal ? 'faces por normal' : 'faces por bbox')
      return parts.join(' · ')
    }
    case 'uv_unwrap':
      return [[args.object || '?'].flat().join(', '), args.mode || 'smart'].join(' · ')
    case 'set_shading':
      return args.mode || 'material'
    case 'capture_viewport': {
      const parts = [args.view || 'current']
      if (args.width_px) parts.push(`${args.width_px} px`)
      if (args.label) parts.push(args.label)
      return parts.join(' · ')
    }
    case 'add_camera': {
      const parts = [args.name || 'SN_Camera']
      if (args.type === 'ortho') parts.push(`ortho ${args.ortho_scale_m || '?'} m`)
      else if (args.lens_mm) parts.push(`${args.lens_mm} mm`)
      if (args.look_at) {
        parts.push(
          'mira ' + (Array.isArray(args.look_at) ? fmtVec(args.look_at, 'm') : args.look_at)
        )
      }
      return parts.join(' · ')
    }
    case 'add_light': {
      const parts = [args.type || 'area', args.name || 'SN_Luz']
      if (args.energy) parts.push(`${args.energy} W`)
      if (args.color) parts.push(args.color)
      return parts.join(' · ')
    }
    case 'configure_scene': {
      const parts = []
      if (args.engine) parts.push(args.engine)
      if (args.resolution_px) parts.push(args.resolution_px.join('×'))
      if (args.world_color) parts.push('mundo ' + args.world_color)
      if (args.samples) parts.push(`${args.samples} samples`)
      return parts.length ? parts.join(' · ') : 'ajustes pontuais'
    }
    case 'render_camera': {
      const parts = [args.camera || 'câmera ativa']
      if (args.width_px) parts.push(`${args.width_px} px`)
      if (args.label) parts.push(args.label)
      return parts.join(' · ')
    }
    case 'add_audio': {
      const parts = [args.name || 'SN_Voz']
      if (args.frame_start) parts.push(`frame ${args.frame_start}`)
      return parts.join(' · ')
    }
    case 'generate_voice': {
      const text = String(args.text || '')
      const parts = [args.character || args.voice || args.gender || 'auto']
      parts.push(text.length > 40 ? text.slice(0, 40) + '…' : text)
      return parts.join(' · ')
    }
    case 'generate_mesh': {
      const parts = [args.name || '?']
      if (args.quality) parts.push(args.quality)
      if (Number.isFinite(Number(args.size_m))) parts.push(`${fmtMeters(args.size_m)} m`)
      if (args.remove_background) parts.push('recorte')
      return parts.join(' · ')
    }
    case 'list_voices': {
      const parts = [args.locale || 'pt-BR']
      if (args.gender) parts.push(args.gender)
      if (args.limit) parts.push(`${args.limit} vozes`)
      return parts.join(' · ')
    }
    case 'add_armature': {
      const parts = [args.type || 'humanoid']
      if (args.object) parts.push(args.object)
      else if (args.name) parts.push(args.name)
      if (Array.isArray(args.bones)) parts.push(`${args.bones.length} osso(s)`)
      else if (args.height_m) parts.push(args.height_m + ' m')
      return parts.join(' · ')
    }
    case 'bind_armature': {
      const names = Array.isArray(args.objects) ? args.objects.join(', ') : '?'
      return `${args.armature || '?'} ← ${names} · ${args.mode || 'auto'}`
    }
    case 'pose_bone': {
      const parts = [args.armature || '?']
      if (args.clear) parts.push('pose zerada')
      else if (Array.isArray(args.poses)) parts.push(`${args.poses.length} pose(s)`)
      else if (args.bone) parts.push(args.bone)
      if (args.action_name) parts.push(args.action_name)
      return parts.join(' · ')
    }
    case 'update_plan':
      return `${Array.isArray(args.items) ? args.items.length : 0} itens`
    case 'scene_digest':
      return args.include ? args.include.join(', ') : 'objetos, materiais, seleção'
    case 'use_skill':
      return args.name || ''
    case 'python_exec':
      return args.description || 'script restrito'
    default:
      return Object.keys(args).length ? JSON.stringify(args) : ''
  }
}

export function prettyJson(value) {
  try {
    const text = JSON.stringify(value, null, 2)
    if (!text) return ''
    return text.length > 6000 ? text.slice(0, 6000) + '\n…' : text
  } catch {
    return ''
  }
}

export function changedChips(changed) {
  if (!changed) return []
  const chips = []
  for (const name of changed.added || []) chips.push({ kind: 'add', name })
  for (const name of changed.modified || []) chips.push({ kind: 'mod', name })
  for (const name of changed.removed || []) chips.push({ kind: 'del', name })
  return chips
}

export function renderMeter(item) {
  if (!item || item.tool !== 'render_camera' || item.status !== 'ok') return null
  const data = item.result?.data
  if (!data || typeof data.highlight !== 'number') return null
  const parts = [`realce ${fmtRatio(data.highlight)}`]
  if (data.highlight_scope === 'subject' && data.subject) parts.push(data.subject)
  if (data.dark === true) {
    if (data.dark_cause === 'camera') parts.push('câmera dentro')
    else parts.push(data.lights === 0 ? 'sem luz' : 'escuro')
  }
  return { text: parts.join(' · '), dark: data.dark === true }
}

const AUDIO_EXT = /\.(wav|mp3|ogg|flac)$/i

export function voiceClip(item) {
  if (!item || item.tool !== 'generate_voice' || item.status !== 'ok') return null
  const data = item.result?.data
  if (!data || typeof data.path !== 'string' || !AUDIO_EXT.test(data.path)) return null
  return { path: data.path, seconds: Number.isFinite(data.duration_s) ? data.duration_s : null }
}

export function fmtBytes(bytes) {
  const value = Number(bytes)
  if (!Number.isFinite(value) || value <= 0) return '—'
  const trim = (text) =>
    (text.includes('.') ? text.replace(/0+$/, '').replace(/\.$/, '') : text).replace('.', ',')
  const gib = value / 1024 ** 3
  if (gib >= 1) return `${trim(gib.toFixed(2))} GB`
  const mib = value / 1024 ** 2
  if (mib >= 1) return `${trim(mib.toFixed(mib >= 100 ? 0 : 1))} MB`
  return `${Math.round(value / 1024)} KB`
}

export function meshProgress(item) {
  if (!item || item.status !== 'running' || !item.progress) return null
  const phase = String(item.progress.phase || '')
  if (!phase) return null
  const value = Number(item.progress.value) || 0
  const max = Number(item.progress.max) || 0
  if (max <= 1) return { phase, detail: '', ratio: 0, indeterminate: true }
  return {
    phase,
    detail: `${fmtInt(value)}/${fmtInt(max)}`,
    ratio: Math.max(0, Math.min(1, value / max)),
    indeterminate: false,
  }
}

export function meshFacts(item) {
  if (!item || item.tool !== 'generate_mesh') return []
  const data = item.result?.data
  if (!data) return []
  const facts = []
  const scale = Number(data.scale_applied) || 1
  if (data.bounds) {
    facts.push({
      label: 'medidas',
      value: `${data.bounds.size.map((axis) => fmtMeters(axis * scale)).join(' × ')} m`,
    })
    if (data.bounds.triangles) facts.push({ label: 'tris', value: fmtInt(data.bounds.triangles) })
  }
  if (Number.isFinite(data.bytes)) facts.push({ label: 'glb', value: fmtBytes(data.bytes) })
  if (Number.isFinite(data.ms)) facts.push({ label: 'gpu', value: fmtMs(data.ms) })
  if (data.device || data.device_label) {
    facts.push({ label: 'placa', value: data.device || data.device_label })
  }
  if (data.quality) {
    facts.push({
      label: 'qualidade',
      value: `${data.quality} · octree ${data.octree_resolution}${data.octree_clamped ? ' (limitado)' : ''}`,
    })
  }
  facts.push({ label: 'fundo', value: data.cutout ? 'removido' : 'preservado' })
  if (data.imported === false) facts.push({ label: 'cena', value: 'não importado', warn: true })
  return facts
}

export function meshWeightsProgress(weights, checkpointBytes) {
  if (!weights) return null
  const max = Number(weights.max) || Number(checkpointBytes) || 0
  const value = Number(weights.value) || 0
  if (weights.phase === 'peso') {
    return {
      phase: 'baixando',
      ratio: max > 0 ? Math.max(0, Math.min(1, value / max)) : 0,
      detail: `${fmtBytes(value)} / ${fmtBytes(max)}`,
    }
  }
  if (weights.phase === 'pronto') {
    return { phase: 'pronto', ratio: 1, detail: fmtBytes(value || max) }
  }
  if (weights.phase === 'erro') {
    const cancelled = weights.code === 'CANCELLED'
    return {
      phase: cancelled ? 'cancelado' : 'erro',
      ratio: 0,
      detail: weights.message || 'falha no download',
    }
  }
  return null
}


export function fmtWhen(ts, now = Date.now()) {
  if (!ts) return '—'
  const day = (value) => new Date(value).setHours(0, 0, 0, 0)
  const days = Math.round((day(now) - day(ts)) / 86400000)
  const date = new Date(ts)
  if (days === 0) return 'Hoje, ' + date.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
  if (days === 1) return 'Ontem'
  return date.toLocaleDateString('pt-BR')
}
