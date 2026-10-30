const test = require('node:test')
const assert = require('node:assert')
const { missingMaterialObjects } = require('../electron/agent.cjs')

function digest(objects) {
  return { ok: true, data: { objects } }
}

test('aponta objetos sem material quando o pedido menciona material', () => {
  const scene = digest([
    { name: 'SN_Perna_1', materials: ['SN_Mat_Madeira'] },
    { name: 'SN_Perna_4', materials: [] },
    { name: 'SN_Assento' },
  ])
  assert.deepEqual(
    missingMaterialObjects('cadeira de madeira com material em todas as peças', scene),
    ['SN_Perna_4', 'SN_Assento']
  )
})

test('não cobra material quando o pedido não menciona material', () => {
  const scene = digest([{ name: 'SN_Cubo', materials: [] }])
  assert.deepEqual(missingMaterialObjects('crie um cubo de 1 m', scene), [])
})

test('não aponta nada quando todas as peças têm material', () => {
  const scene = digest([
    { name: 'SN_Perna_1', materials: ['SN_Mat_Madeira'] },
    { name: 'SN_Assento', materials: ['SN_Mat_Madeira'] },
  ])
  assert.deepEqual(missingMaterialObjects('aplique textura de madeira', scene), [])
})

test('tolera digest sem objetos', () => {
  assert.deepEqual(missingMaterialObjects('material de metal', { ok: true, data: {} }), [])
  assert.deepEqual(missingMaterialObjects('material de metal', null), [])
})
