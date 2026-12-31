const test = require('node:test')
const assert = require('node:assert/strict')

const load = () => import('../scripts/blender-tests.js')

test('teste do Blender só passa com o veredito escrito', async () => {
  const { judge } = await load()
  const state = (out, extra = {}) => judge({ code: 0, out, ...extra }).state
  assert.equal(state('PASS a\r\nRESULT PASS []\r\n'), 'passou')
  assert.equal(state('12 ok, 0 falhas: []'), 'passou')
  assert.equal(state('12 ok, 10 falhas: [x]'), 'falhou')
  assert.equal(state('PASS a\nBlender quit'), 'falhou', 'morreu no meio e o Blender saiu com 0')
  assert.equal(state("RESULT FAIL ['a']"), 'falhou')
  assert.equal(state('FAIL a\nRESULT PASS []'), 'falhou')
  assert.equal(state('RESULT PASS []', { code: 1 }), 'falhou')
})

test('pulado aparece como pulado, e no GitHub conta como falha', async () => {
  const { judge } = await load()
  const skipped = 'SKIP sem o acervo'
  assert.equal(judge({ code: 0, out: skipped }).state, 'pulado')
  assert.equal(judge({ code: 0, out: skipped + '\nRESULT PASS []' }).state, 'passou em parte')
  assert.equal(judge({ code: 0, out: skipped + '\nTraceback (most recent call last):\nValueError' }).state, 'falhou')
  assert.equal(judge({ code: 0, out: skipped + '\nRESULT PASS []', strict: true }).state, 'falhou')
})

test('sem placa de vídeo aparece, mas não reprova no GitHub', async () => {
  const { judge } = await load()
  const out = 'SEM PLACA vídeo não conferido: x\nRESULT PASS []'
  assert.equal(judge({ code: 0, out, strict: true }).state, 'passou em parte')
  assert.equal(judge({ code: 0, out: out.replace('PASS', 'FAIL'), strict: true }).state, 'falhou')
})

test('a falha mostra o erro, mesmo com mais saída depois dele', async () => {
  const { explain } = await load()
  const out = ['PASS a', 'Traceback (most recent call last):', 'ValueError: motivo', ...Array(60).fill('PASS b')].join('\n')
  assert.match(explain(out).join('\n'), /motivo/)
  assert.equal(explain('a\nb').length, 2)
})

test('escolhe pelo nome e reclama de nome errado', async () => {
  const { pick } = await load()
  const files = ['test_rig.py', 'test_scene.py']
  assert.deepEqual(pick(files, []), files)
  assert.deepEqual(pick(files, ['scene']), ['test_scene.py'])
  assert.throws(() => pick(files, ['cena']), /rig, scene/)
})
