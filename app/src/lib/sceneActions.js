export const EXPORTS = [
  { format: 'glb', label: 'GLB', use: 'jogos, web e realidade aumentada' },
  { format: 'stl', label: 'STL', use: 'impressão 3D' },
  { format: 'fbx', label: 'FBX', use: 'Unity, Unreal, Maya' },
  { format: 'obj', label: 'OBJ', use: 'outros programas 3D' },
  { format: 'blend', label: 'BLEND', use: 'continuar no Blender' },
]

const BUSY = new Set(['thinking', 'streaming', 'acting', 'stopping'])

// `fresh` é a resposta do último clique: vale até o Blender mandar a próxima contagem.
export function sceneActions(state, fresh = null) {
  const free = Boolean(state.blender?.connected) && !BUSY.has(state.status?.phase)
  const steps = fresh || state.stats?.history || {}
  const objects = state.stats?.objects ?? state.scene?.objectCount ?? 0
  return {
    undo: free && Boolean(steps.undo),
    redo: free && Boolean(steps.redo),
    export: free && objects > 0,
    undoTitle: steps.undo ? `Desfazer: ${steps.undo} (Ctrl+Z)` : 'Nada para desfazer',
    redoTitle: steps.redo ? `Refazer: ${steps.redo} (Ctrl+Y)` : 'Nada para refazer',
  }
}

// Ctrl+Z dentro de um campo de texto (ou do terminal) é do texto, não da cena.
export function historyKey(event) {
  if (!(event.ctrlKey || event.metaKey) || event.altKey) return ''
  const target = event.target || {}
  if (/^(input|textarea|select)$/i.test(target.tagName || '') || target.isContentEditable) return ''
  const key = String(event.key || '').toLowerCase()
  if (key === 'y' || (key === 'z' && event.shiftKey)) return 'redo'
  return key === 'z' ? 'undo' : ''
}
