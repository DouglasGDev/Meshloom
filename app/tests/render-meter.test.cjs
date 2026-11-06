const test = require('node:test')
const assert = require('node:assert/strict')

const load = async () => await import('../src/lib/format.js')

const render = (data, extra = {}) => ({
  tool: 'render_camera',
  status: 'ok',
  result: { data },
  ...extra,
})

test('medidor do render cita o assunto quando o escopo é o assunto', async () => {
  const { renderMeter } = await load()
  const meter = renderMeter(
    render({
      highlight: 0.858,
      dark: false,
      lights: 1,
      highlight_scope: 'subject',
      subject: 'SN_Face',
    })
  )
  assert.equal(meter.text, 'realce 0,858 · SN_Face')
  assert.equal(meter.dark, false)
})

test('medidor marca escuro e diz quando a cena não tem luz', async () => {
  const { renderMeter } = await load()
  const semLuz = renderMeter(
    render({
      highlight: 0.231,
      dark: true,
      lights: 0,
      highlight_scope: 'subject',
      subject: 'SN_Face',
    })
  )
  assert.equal(semLuz.text, 'realce 0,231 · SN_Face · sem luz')
  assert.equal(semLuz.dark, true)
  const comLuz = renderMeter(render({ highlight: 0.4, dark: true, lights: 2, highlight_scope: 'frame' }))
  assert.equal(comLuz.text, 'realce 0,4 · escuro')
})

test('medidor ignora o assunto quando o escopo é o quadro', async () => {
  const { renderMeter } = await load()
  const meter = renderMeter(
    render({
      highlight: 0.512,
      dark: false,
      lights: 1,
      highlight_scope: 'frame',
      subject: null,
    })
  )
  assert.equal(meter.text, 'realce 0,512')
})

test('medidor só aparece num render medido e concluído', async () => {
  const { renderMeter } = await load()
  assert.equal(renderMeter(render({ dark: false, lights: 1 })), null)
  assert.equal(renderMeter(render({ highlight: null, dark: false, lights: 1 })), null)
  assert.equal(renderMeter(render({ highlight: 0.5 }, { status: 'running' })), null)
  assert.equal(
    renderMeter({ tool: 'capture_viewport', status: 'ok', result: { data: { highlight: 0.5 } } }),
    null
  )
  assert.equal(renderMeter(null), null)
})

test('fmtRatio é a mesma régua decimal do resto da interface', async () => {
  const { fmtRatio, fmtMeters } = await load()
  assert.equal(fmtRatio(0.858), '0,858')
  assert.equal(fmtRatio(0.4), '0,4')
  assert.equal(fmtRatio(1), '1')
  assert.equal(fmtRatio(null), '—')
  assert.equal(fmtMeters(2.4), fmtRatio(2.4))
})
