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

export function fmtMeters(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  return Number(value)
    .toFixed(3)
    .replace(/\.?0+$/, '')
    .replace('.', ',')
}

export function fmtVec(values, unit = '') {
  if (!Array.isArray(values)) return '—'
  const text = values.map(fmtMeters).join(', ')
  return unit ? `(${text}) ${unit}` : `(${text})`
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
      const parts = [args.object || '?', '← ' + (args.material || '?')]
      if (args.faces) parts.push(args.faces.normal ? 'faces por normal' : 'faces por bbox')
      return parts.join(' · ')
    }
    case 'uv_unwrap':
      return [args.object || '?', args.mode || 'smart'].join(' · ')
    case 'set_shading':
      return args.mode || 'material'
    case 'capture_viewport': {
      const parts = [args.view || 'current']
      if (args.width_px) parts.push(`${args.width_px} px`)
      if (args.label) parts.push(args.label)
      return parts.join(' · ')
    }
    case 'update_plan':
      return `${Array.isArray(args.items) ? args.items.length : 0} itens`
    case 'scene_digest':
      return args.include ? args.include.join(', ') : 'objetos, materiais, seleção'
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
