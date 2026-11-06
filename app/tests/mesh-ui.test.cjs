const test = require('node:test')
const assert = require('node:assert/strict')

const loadFormat = async () => await import('../src/lib/format.js')
const loadState = async () => await import('../src/state.js')

const CHECKPOINT_BYTES = 4928151562

const card = (progress, extra = {}) => ({
  kind: 'tool',
  callId: 'call_mesh',
  tool: 'generate_mesh',
  status: 'running',
  progress,
  ...extra,
})

const meshData = (extra = {}) => ({
  name: 'SN_Cadeira',
  path: 'C:/meshloom/generated/SN_Cadeira_lz3k.glb',
  bytes: 5242880,
  device: 'AMD Radeon RX 9060 XT',
  device_label: 'AMD',
  quality: 'standard',
  octree_resolution: 256,
  octree_clamped: false,
  cutout: true,
  ms: 84000,
  scale_applied: 0.25,
  bounds: { size: [2, 1.6, 0.8], max_extent: 2, triangles: 141504 },
  imported: true,
  ...extra,
})

const event = (type, ts, data) => ({ type, ts, data })

async function runState(events) {
  const { applyEvent, createInitialState } = await loadState()
  let state = createInitialState()
  for (const item of events) state = applyEvent(state, item)
  return state
}

const feedOf = (state, tag) => state.feed.filter((item) => item.tag === tag)

test('barra do card segue o passo do nó e diz em qual fase está', async () => {
  const { meshProgress } = await loadFormat()
  const step = meshProgress(card({ phase: 'amostra', value: 12, max: 30 }))
  assert.equal(step.phase, 'amostra')
  assert.equal(step.detail, '12/30')
  assert.equal(step.ratio, 0.4)
  assert.equal(step.indeterminate, false)
})

test('fase sem passos vira barra indeterminada, não 0%', async () => {
  const { meshProgress } = await loadFormat()
  const envio = meshProgress(card({ phase: 'envio', value: 0, max: 1 }))
  assert.equal(envio.indeterminate, true)
  assert.equal(envio.detail, '')
  assert.equal(meshProgress(card({ phase: 'executando', value: 5, max: 0 })).indeterminate, true)
})

test('card concluído ou sem progresso não mostra barra', async () => {
  const { meshProgress } = await loadFormat()
  assert.equal(meshProgress(card(null)), null)
  assert.equal(meshProgress(card({ phase: 'malha', value: 1, max: 4 }, { status: 'ok' })), null)
})

test('card da malha traz as medidas escaladas, os tris e a placa lida', async () => {
  const { meshFacts } = await loadFormat()
  const facts = meshFacts(card(null, { status: 'ok', result: { data: meshData() } }))
  const byLabel = Object.fromEntries(facts.map((fact) => [fact.label, fact.value]))
  assert.equal(byLabel.medidas, '0,5 × 0,4 × 0,2 m')
  assert.equal(byLabel.tris, '141.504')
  assert.equal(byLabel.glb, '5 MB')
  assert.equal(byLabel.gpu, '84,00 s')
  assert.equal(byLabel.placa, 'AMD Radeon RX 9060 XT')
  assert.equal(byLabel.qualidade, 'standard · octree 256')
  assert.equal(byLabel.fundo, 'removido')
  assert.equal(byLabel.cena, undefined)
})

test('octree limitado pela VRAM e malha fora da cena aparecem no card', async () => {
  const { meshFacts } = await loadFormat()
  const facts = meshFacts(
    card(null, {
      status: 'error',
      result: {
        data: meshData({ octree_clamped: true, imported: false, cutout: false, bounds: null }),
      },
    })
  )
  const byLabel = Object.fromEntries(facts.map((fact) => [fact.label, fact.value]))
  const cena = facts.find((fact) => fact.label === 'cena')
  assert.equal(byLabel.qualidade, 'standard · octree 256 (limitado)')
  assert.equal(byLabel.fundo, 'preservado')
  assert.equal(byLabel.medidas, undefined)
  assert.equal(cena.warn, true)
})

test('card de outra tool não vira ficha de malha', async () => {
  const { meshFacts } = await loadFormat()
  assert.deepEqual(meshFacts({ tool: 'add_primitive', result: { data: meshData() } }), [])
  assert.deepEqual(meshFacts(card(null, { status: 'running' })), [])
})

test('download dos pesos mostra o byte baixado contra o total', async () => {
  const { meshWeightsProgress } = await loadFormat()
  const bar = meshWeightsProgress({
    phase: 'peso',
    value: 1024 ** 3,
    max: CHECKPOINT_BYTES,
  })
  assert.equal(bar.phase, 'baixando')
  assert.equal(bar.detail, '1 GB / 4,59 GB')
  assert.equal(bar.ratio, 1024 ** 3 / CHECKPOINT_BYTES)
})

test('download pronto, cancelado e falho se distinguem', async () => {
  const { meshWeightsProgress } = await loadFormat()
  assert.equal(meshWeightsProgress({ phase: 'pronto', value: CHECKPOINT_BYTES }).phase, 'pronto')
  const cancelado = meshWeightsProgress({
    phase: 'erro',
    code: 'CANCELLED',
    message: 'Download do modelo cancelado.',
  })
  assert.equal(cancelado.phase, 'cancelado')
  assert.equal(cancelado.detail, 'Download do modelo cancelado.')
  assert.equal(
    meshWeightsProgress({ phase: 'erro', code: 'MESH_ERROR', message: 'rede caiu' }).phase,
    'erro'
  )
  assert.equal(meshWeightsProgress(null), null)
  assert.equal(meshWeightsProgress({ phase: 'peso', value: 1, max: 0 }).ratio, 0)
})

test('bytes viram a menor unidade legível em pt-BR', async () => {
  const { fmtBytes } = await loadFormat()
  assert.equal(fmtBytes(CHECKPOINT_BYTES), '4,59 GB')
  assert.equal(fmtBytes(100 * 1024 ** 3), '100 GB')
  assert.equal(fmtBytes(8 * 1024 ** 2), '8 MB')
  assert.equal(fmtBytes(8.5 * 1024 ** 2), '8,5 MB')
  assert.equal(fmtBytes(512 * 1024), '512 KB')
  assert.equal(fmtBytes(614400 * 1024 * 1024), '600 GB')
  assert.equal(fmtBytes(0), '—')
})

test('evento mesh.status preenche o estado e o feed do motor 3D', async () => {
  const status = {
    online: true,
    ready: true,
    url: 'http://127.0.0.1:8000',
    device: 'AMD Radeon RX 9060 XT',
    device_label: 'AMD',
    vram_free_mib: 14000,
    vram_total_mib: 15920,
    octree_max: 384,
    checkpoint_present: true,
    checkpoint_bytes: CHECKPOINT_BYTES,
    bg_model: 'BiRefNet-general-epoch_244.pth',
    missing_nodes: [],
    tried: [],
  }
  const state = await runState([event('mesh.status', 10, status)])
  assert.equal(state.mesh.octree_max, 384)
  const entry = feedOf(state, 'motor 3D')[0]
  assert.equal(entry.warn, false)
  assert.equal(entry.text, 'AMD Radeon RX 9060 XT · octree até 384 · recorte')
})

test('motor online sem peso e sem servidor aparecem no feed', async () => {
  const semPeso = await runState([
    event('mesh.status', 20, {
      online: true,
      ready: false,
      url: 'http://127.0.0.1:8000',
      checkpoint_present: false,
      tried: [],
    }),
  ])
  assert.equal(feedOf(semPeso, 'motor 3D')[0].text, 'em http://127.0.0.1:8000 sem o peso instalado')
  assert.equal(feedOf(semPeso, 'motor 3D')[0].warn, true)

  const offline = await runState([
    event('mesh.status', 30, {
      online: false,
      ready: false,
      tried: ['http://127.0.0.1:8000', 'http://127.0.0.1:8188'],
    }),
  ])
  assert.equal(
    feedOf(offline, 'motor 3D')[0].text,
    'offline (http://127.0.0.1:8000, http://127.0.0.1:8188)'
  )
})

test('progresso da geração entra só no card do próprio callId', async () => {
  const state = await runState([
    event('tool.start', 1, { callId: 'a', tool: 'generate_mesh', args: { name: 'SN_A' } }),
    event('tool.start', 2, { callId: 'b', tool: 'add_primitive', args: {} }),
    event('mesh.progress', 3, { callId: 'a', phase: 'amostra', value: 7, max: 30 }),
    event('mesh.progress', 4, { callId: 'c', phase: 'malha', value: 1, max: 4 }),
  ])
  const [primeiro, segundo] = state.thread
  assert.deepEqual(primeiro.progress, { phase: 'amostra', value: 7, max: 30 })
  assert.equal(segundo.progress, undefined)
  assert.equal(state.thread.length, 2)
  assert.equal(feedOf(state, 'mesh progress').length, 0)
})

test('peso baixando, instalado e falho entram no estado e no feed', async () => {
  const state = await runState([
    event('mesh.weights', 5, { phase: 'peso', value: 256 * 1024 * 1024, max: CHECKPOINT_BYTES }),
    event('mesh.weights', 6, { phase: 'pronto', value: CHECKPOINT_BYTES, max: CHECKPOINT_BYTES }),
    event('mesh.weights', 7, {
      phase: 'erro',
      code: 'MESH_WEIGHT_DOWNLOAD_FAILED',
      message: 'Sem rede para baixar o modelo de foto→3D.',
    }),
  ])
  assert.equal(state.meshWeights.phase, 'erro')
  const linhas = feedOf(state, 'peso 3D')
  assert.equal(linhas[0].text, 'peso · 256 MB de 4,59 GB')
  assert.equal(linhas[1].text, 'peso instalado · 4,59 GB')
  assert.equal(linhas[2].text, 'MESH_WEIGHT_DOWNLOAD_FAILED · Sem rede para baixar o modelo de foto→3D.')
  assert.equal(linhas[2].warn, true)
})

test('geração de malha tem grupo próprio na ficha da tool', async () => {
  const { TOOL_META } = await loadState()
  assert.equal(TOOL_META.generate_mesh.group, 'foto → 3D')
})

test('describeCall resume o pedido de malha em uma linha', async () => {
  const { describeCall } = await loadFormat()
  assert.equal(
    describeCall('generate_mesh', {
      name: 'SN_Cadeira',
      quality: 'high',
      size_m: 0.9,
      remove_background: true,
    }),
    'SN_Cadeira · high · 0,9 m · recorte'
  )
  assert.equal(describeCall('generate_mesh', { name: 'SN_Caneca' }), 'SN_Caneca')
})
