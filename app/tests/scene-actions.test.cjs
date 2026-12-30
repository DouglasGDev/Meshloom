const test = require('node:test')
const assert = require('node:assert/strict')

const load = () => import('../src/lib/sceneActions.js')
const base = { blender: { connected: true }, status: { phase: 'idle' }, scene: { objectCount: 2 }, stats: { history: { undo: 'Cubo criado', redo: '' } } }

test('botões seguem o que o Blender diz que dá para desfazer', async () => {
  const { sceneActions } = await load()
  const can = sceneActions(base)
  assert.equal(can.undo, true)
  assert.equal(can.redo, false)
  assert.equal(can.export, true)
  assert.match(can.undoTitle, /Cubo criado/)
  const after = sceneActions(base, { undo: '', redo: 'Cubo criado' })
  assert.deepEqual([after.undo, after.redo], [false, true])
})

test('sem Blender, com a IA trabalhando ou sem peça os botões ficam desligados', async () => {
  const { sceneActions } = await load()
  for (const state of [
    { ...base, blender: { connected: false } },
    ...['thinking', 'streaming', 'acting', 'stopping'].map((phase) => ({ ...base, status: { phase } })),
  ]) {
    const can = sceneActions(state)
    assert.deepEqual([can.undo, can.redo, can.export], [false, false, false])
  }
  assert.equal(sceneActions({ ...base, scene: { objectCount: 0 } }).export, false)
  assert.equal(sceneActions({ ...base, stats: null }).undo, false)
})

test('Ctrl+Z no texto e no terminal não mexe na cena', async () => {
  const { historyKey } = await load()
  const press = (key, extra = {}) => historyKey({ key, ctrlKey: true, target: { tagName: 'BODY' }, ...extra })
  assert.equal(press('z'), 'undo')
  assert.equal(press('Z', { shiftKey: true }), 'redo')
  assert.equal(press('y'), 'redo')
  assert.equal(press('z', { ctrlKey: false }), '')
  assert.equal(press('z', { target: { tagName: 'TEXTAREA' } }), '')
  assert.equal(press('s'), '')
})
