const test = require('node:test')
const assert = require('node:assert')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')

const meshgen = require('../electron/meshgen.cjs')
const {
  CHECKPOINT,
  CORE_NODES,
  CUTOUT_NODES,
  QUALITY,
  labelDevice,
  normalizeDevices,
  pickDevice,
  octreeCeilFor,
  systemInfo,
  modelsRootFromArgv,
  desktopBasePath,
  candidateUrls,
  comboOptions,
  probeUrl,
  discover,
  missingNodes,
  clampQuality,
  statusBrief,
  buildWorkflow,
  phaseForNode,
  multipartBody,
  contentTypeFor,
  uploadImage,
  submitWorkflow,
  firstPromptError,
  watchJob,
  describeJobError,
  pickOutputFiles,
  downloadFile,
  glbBounds,
  humanBytes,
  generatedDir,
  safeName,
  ensureCheckpoint,
  resolveImageArg,
  seedFrom,
  locationFrom,
  generate,
  runMeshTool,
  summarize,
} = meshgen

// Nada deste arquivo toca na pasta real do usuário nem no config do ComfyUI Desktop dele.
const STATE_DIR = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-state-'))
process.env.MESHLOOM_STATE_DIR = STATE_DIR
delete process.env.MESHLOOM_COMFY_URL

test.after(() => {
  fs.rmSync(STATE_DIR, { recursive: true, force: true })
})

function tempDir(prefix) {
  return fs.mkdtempSync(path.join(os.tmpdir(), prefix))
}

function response(spec = {}) {
  const status = spec.status === undefined ? 200 : spec.status
  const headers = {}
  for (const [key, value] of Object.entries(spec.headers || {})) headers[String(key).toLowerCase()] = String(value)
  const body = spec.buffer || Buffer.alloc(0)
  return {
    status,
    ok: status >= 200 && status < 300,
    headers: {
      get: (name) => {
        const key = String(name).toLowerCase()
        return headers[key] === undefined ? null : headers[key]
      },
    },
    json: async () => {
      if (spec.throwOnJson) throw new Error('corpo não é JSON')
      return spec.json === undefined ? null : spec.json
    },
    arrayBuffer: async () => body.buffer.slice(body.byteOffset, body.byteOffset + body.byteLength),
    body: spec.body === undefined ? null : spec.body,
  }
}

function asyncBody(chunks, failAt = -1) {
  return {
    [Symbol.asyncIterator]() {
      let index = 0
      return {
        async next() {
          if (index >= chunks.length) return { done: true, value: undefined }
          if (index === failAt) throw new Error('a conexão caiu no meio')
          return { done: false, value: chunks[index++] }
        },
      }
    },
  }
}

const errorFrom = (promise) =>
  promise.then(
    () => null,
    (error) => error
  )

// O payload medido no /system_stats do ComfyUI Desktop: 16 304 MiB numa RX 9060 XT.
const VRAM_TOTAL = 16304 * 1024 * 1024
const VRAM_FREE = 15100 * 1024 * 1024

function deviceRow(name, type, vramTotal, vramFree) {
  return { name, type, vram_total: vramTotal, vram_free: vramFree }
}

function statsPayload(overrides = {}) {
  return {
    system: {
      comfyui_version: '0.22.0',
      pytorch_version: '2.9.1+rocm7.2.1',
      python_version: '3.12.9',
      os: 'nt',
      argv: ['--base-directory', 'E:\\confuy\\ComfyUI-Installs'],
      ...(overrides.system || {}),
    },
    devices: overrides.devices || [deviceRow('AMD Radeon RX 9060 XT', 'cuda', VRAM_TOTAL, VRAM_FREE)],
  }
}

function objectInfoPayload(overrides = {}) {
  const nodes = {}
  for (const name of CORE_NODES.concat(CUTOUT_NODES)) nodes[name] = { input: { required: {} } }
  nodes.ImageOnlyCheckpointLoader = {
    input: { required: { ckpt_name: [overrides.checkpoints || [CHECKPOINT.name], {}] } },
  }
  nodes.LoadBackgroundRemovalModel = {
    input: { required: { bg_removal_name: [overrides.bgModels === undefined ? ['birefnet'] : overrides.bgModels, {}] } },
  }
  if (overrides.drop) for (const name of overrides.drop) delete nodes[name]
  return nodes
}

function serverWith(stats, objectInfo) {
  return async (url) => {
    if (url.endsWith('/system_stats')) return response({ json: stats })
    if (url.endsWith('/object_info')) return response({ json: objectInfo })
    if (url.endsWith('/models/checkpoints')) return response({ json: [] })
    return response({ status: 404 })
  }
}

function statusBase(overrides = {}) {
  const device = Object.assign({ index: 0, label: 'AMD' }, deviceRow('AMD Radeon RX 9060 XT', 'cuda', VRAM_TOTAL, VRAM_FREE))
  return {
    ok: true,
    url: 'http://127.0.0.1:8000',
    version: '0.22.0',
    pytorch: '2.9.1+rocm7.2.1',
    python: '3.12.9',
    os: 'nt',
    argv: ['--base-directory', 'E:\\confuy\\ComfyUI-Installs'],
    devices: [device],
    device,
    nodes: objectInfoPayload(),
    checkpoints: [CHECKPOINT.name],
    checkpoint_present: true,
    bg_model: 'birefnet',
    models_dir: path.join('E:\\confuy\\ComfyUI-Installs', 'models', 'checkpoints'),
    tried: ['http://127.0.0.1:8000'],
    ...overrides,
  }
}

// GLB só no que o leitor olha: chunk JSON com accessor min/max por primitiva.
function glbWith(document, options = {}) {
  const json = Buffer.from(JSON.stringify(document), 'utf8')
  const padded = Math.ceil(json.length / 4) * 4
  const chunk = Buffer.alloc(padded, 0x20) // a spec pede espaço no padding do chunk JSON
  json.copy(chunk)
  const header = Buffer.alloc(20)
  header.write('glTF', 0, 'ascii')
  header.writeUInt32LE(2, 4)
  header.writeUInt32LE(20 + padded, 8)
  header.writeUInt32LE(padded, 12)
  header.writeUInt32LE(options.chunkType === undefined ? 0x4e4f534a : options.chunkType, 16)
  return Buffer.concat([header, chunk])
}

const GLB_DOC = {
  accessors: [
    { count: 3, type: 'VEC3', min: [-1, -1, -1], max: [1, 1, 1] },
    { count: 6, type: 'VEC3', min: [0, 0, 0], max: [0.5, 2, 1] },
    { count: 6, type: 'SCALAR' },
  ],
  meshes: [
    { primitives: [{ attributes: { POSITION: 0 } }] },
    { primitives: [{ attributes: { POSITION: 1 }, indices: 2 }] },
  ],
}

const GLB_FILE = glbWith(GLB_DOC)

function wsStub() {
  return class FakeSocket {
    constructor() {
      this.closed = false
    }
    close() {
      this.closed = true
    }
  }
}

function wsRecorder() {
  const sockets = []
  class FakeSocket {
    constructor(url) {
      this.url = url
      this.closed = false
      sockets.push(this)
    }
    close() {
      this.closed = true
    }
    emit(message) {
      if (this.onmessage) this.onmessage({ data: typeof message === 'string' ? message : JSON.stringify(message) })
    }
  }
  return { impl: FakeSocket, sockets }
}

function servidorDeGlb(url, init, extra = {}) {
  if (url.endsWith('/upload/image')) return response({ json: { name: 'referencia.jpg', subfolder: '', type: 'input' } })
  if (url.includes('/prompt')) return response({ json: { prompt_id: 'pid-1' } })
  if (url.includes('/history/'))
    return response({
      json: { 'pid-1': { status: { completed: true }, outputs: { 10: { '3d': [{ filename: extra.output || 'mesh/Meshloom_SN_Cadeira_0001.glb', subfolder: 'mesh', type: 'output' }] } } } },
    })
  if (url.includes('/view?')) return response({ buffer: extra.glb === undefined ? GLB_FILE : extra.glb })
  return response({ status: 404 })
}

// ---------------------------------------------------------------- descoberta

test('labelDevice reconhece AMD, NVIDIA, Intel e cai para GPU', () => {
  assert.equal(labelDevice('AMD Radeon RX 9060 XT'), 'AMD')
  assert.equal(labelDevice('AMD Ryzen Graphics'), 'AMD')
  assert.equal(labelDevice('NVIDIA GeForce RTX 4060 Laptop GPU'), 'NVIDIA')
  assert.equal(labelDevice('Intel(R) Arc(TM) A770 Graphics'), 'Intel')
  assert.equal(labelDevice('llama.cpp cpu'), 'CPU')
  assert.equal(labelDevice('Alguma Coxa Desconhecida'), 'GPU')
  assert.equal(labelDevice(''), 'GPU')
})

test('normalizeDevices descarta a CPU e põe a placa de mais VRAM na frente', () => {
  const devices = normalizeDevices({
    devices: [
      deviceRow('NVIDIA GeForce RTX 3050', 'cuda', 4 * 1024 ** 3, 3 * 1024 ** 3),
      deviceRow('AMD Radeon RX 9060 XT', 'cuda', VRAM_TOTAL, VRAM_FREE),
      deviceRow('cpu', 'cpu', 0, 0),
    ],
  })
  assert.equal(devices.length, 2)
  assert.equal(devices[0].name, 'AMD Radeon RX 9060 XT')
  assert.equal(devices[0].label, 'AMD')
  assert.equal(devices[0].index, 1)
  assert.deepEqual(pickDevice(devices), devices[0])
  assert.equal(pickDevice([]), null)
  assert.equal(pickDevice(null), null)
  assert.deepEqual(normalizeDevices(null), [])

  const semDados = normalizeDevices({ devices: [{}, { vram_total: 'não é número' }] })
  assert.deepEqual(semDados[0], { index: 0, name: '', type: '', vram_total: 0, vram_free: 0, label: 'GPU' })
  assert.equal(semDados[1].vram_total, 0)
})

test('octree sobe com a VRAM medida e a qualidade nunca passa do teto', () => {
  const xt = { vram_total: VRAM_TOTAL }
  assert.equal(octreeCeilFor(xt), 512)
  assert.equal(octreeCeilFor({ vram_total: Math.round(7.5 * 1024 ** 3) }), 384)
  assert.equal(octreeCeilFor({ vram_total: 6 * 1024 ** 3 }), 256)
  assert.equal(octreeCeilFor(null), 256)

  assert.deepEqual(clampQuality('high', xt), { steps: 40, cfg: 6, octree_resolution: 384, num_chunks: 12000, octree_clamped: false })
  assert.deepEqual(clampQuality('draft', xt), { steps: 20, cfg: 6, octree_resolution: 128, num_chunks: 4000, octree_clamped: false })

  const emPlacaPequena = clampQuality('high', { vram_total: 6 * 1024 ** 3 })
  assert.equal(emPlacaPequena.octree_resolution, 256)
  assert.equal(emPlacaPequena.octree_clamped, true)
  assert.equal(emPlacaPequena.num_chunks, 12000)
  assert.equal(emPlacaPequena.steps, 40)

  assert.equal(clampQuality('padrao-inexistente', xt).steps, QUALITY.standard.steps)
  assert.equal(clampQuality('draft', xt, '12').steps, 12)
  assert.equal(clampQuality('draft', xt, 0).steps, 0)
  assert.equal(clampQuality('draft', xt, undefined).steps, 20)
})

test('systemInfo e modelsRootFromArgv lêem onde o servidor disse que vive', () => {
  assert.deepEqual(systemInfo({ system: { comfyui_version: '0.22.0', pytorch_version: '2.9.1', argv: 'não é lista' } }), {
    version: '0.22.0',
    pytorch: '2.9.1',
    python: '',
    os: '',
    argv: [],
  })
  assert.deepEqual(systemInfo(null), { version: '', pytorch: '', python: '', os: '', argv: [] })

  assert.equal(modelsRootFromArgv(['--base-directory', 'D:\\ComfyUI']), path.join('D:\\ComfyUI', 'models', 'checkpoints'))
  assert.equal(modelsRootFromArgv(['--models-directory', 'D:\\modelos']), path.join('D:\\modelos', 'checkpoints'))
  assert.equal(modelsRootFromArgv(['--base-directory=D:\\ComfyUI']), path.join('D:\\ComfyUI', 'models', 'checkpoints'))
  assert.equal(modelsRootFromArgv(['--data-directory', 'D:\\dados']), path.join('D:\\dados', 'models', 'checkpoints'))
  assert.equal(
    modelsRootFromArgv(['--models-directory', 'D:\\modelos', '--base-directory', 'D:\\ComfyUI']),
    path.join('D:\\modelos', 'checkpoints')
  )
  assert.equal(modelsRootFromArgv(['--base-directory']), '')
  assert.equal(modelsRootFromArgv([]), '')
  assert.equal(modelsRootFromArgv(null), '')
})

test('desktopBasePath lê o config do ComfyUI Desktop sem depender do caminho real', () => {
  const dir = tempDir('meshloom-appdata-')
  fs.mkdirSync(path.join(dir, 'ComfyUI'), { recursive: true })
  const file = path.join(dir, 'ComfyUI', 'config.json')
  const previous = process.env.APPDATA
  process.env.APPDATA = dir
  try {
    fs.writeFileSync(file, JSON.stringify({ basePath: 'E:\\confuy' }))
    assert.equal(desktopBasePath(), path.join('E:\\confuy', 'models', 'checkpoints'))
    fs.writeFileSync(file, '{ isso não é json')
    assert.equal(desktopBasePath(), '')
    fs.writeFileSync(file, JSON.stringify({}))
    assert.equal(desktopBasePath(), '')
    fs.rmSync(file, { force: true })
    assert.equal(desktopBasePath(), '')
  } finally {
    if (previous === undefined) delete process.env.APPDATA
    else process.env.APPDATA = previous
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

test('candidateUrls põe o override na frente e não repete a porta já listada', () => {
  assert.deepEqual(candidateUrls({ comfyUrl: 'http://127.0.0.1:8000/' }), ['http://127.0.0.1:8000', 'http://127.0.0.1:8001', 'http://127.0.0.1:8188'])
  assert.deepEqual(candidateUrls(undefined), ['http://127.0.0.1:8000', 'http://127.0.0.1:8001', 'http://127.0.0.1:8188'])
  process.env.MESHLOOM_COMFY_URL = 'http://192.168.0.9:8188/'
  try {
    assert.deepEqual(candidateUrls({ comfyUrl: 'http://127.0.0.1:8000' }), [
      'http://192.168.0.9:8188',
      'http://127.0.0.1:8000',
      'http://127.0.0.1:8001',
      'http://127.0.0.1:8188',
    ])
  } finally {
    delete process.env.MESHLOOM_COMFY_URL
  }
})

test('comboOptions aceita as duas formas que o ComfyUI devolve', () => {
  assert.deepEqual(comboOptions({ input: { required: { ckpt_name: [['a', 'b'], {}] } } }, 'ckpt_name'), ['a', 'b'])
  assert.deepEqual(comboOptions({ input: { required: { ckpt_name: ['c', 4] } } }, 'ckpt_name'), ['c', '4'])
  assert.deepEqual(comboOptions({}, 'ckpt_name'), [])
  assert.deepEqual(comboOptions({ input: { required: { ckpt_name: 5 } } }, 'ckpt_name'), [])
  assert.deepEqual(comboOptions(null, 'ckpt_name'), [])
})

test('probeUrl monta o retrato do servidor a partir do que ele responde', async () => {
  const probe = await probeUrl('http://127.0.0.1:8000', serverWith(statsPayload(), objectInfoPayload()), 500)
  assert.equal(probe.ok, true)
  assert.equal(probe.url, 'http://127.0.0.1:8000')
  assert.equal(probe.version, '0.22.0')
  assert.equal(probe.pytorch, '2.9.1+rocm7.2.1')
  assert.equal(probe.device.name, 'AMD Radeon RX 9060 XT')
  assert.equal(probe.device.label, 'AMD')
  assert.equal(probe.checkpoint_present, true)
  assert.deepEqual(probe.checkpoints, [CHECKPOINT.name])
  assert.equal(probe.bg_model, 'birefnet')
  assert.equal(probe.models_dir, path.join('E:\\confuy\\ComfyUI-Installs', 'models', 'checkpoints'))

  const pedidos = []
  const fetchImpl = async (url) => {
    pedidos.push(url)
    if (url.endsWith('/system_stats')) return response({ json: statsPayload() })
    if (url.endsWith('/object_info')) return response({ json: { LoadImage: {} } })
    if (url.endsWith('/models/checkpoints')) return response({ json: [`sub/${CHECKPOINT.name}`] })
    return response({ status: 404 })
  }
  const semLista = await probeUrl('http://127.0.0.1:8000', fetchImpl, 500)
  assert.ok(pedidos.some((url) => url.endsWith('/models/checkpoints')))
  assert.deepEqual(semLista.checkpoints, [`sub/${CHECKPOINT.name}`])
  assert.equal(semLista.checkpoint_present, false)
  assert.equal(semLista.bg_model, '')
  assert.equal(semLista.device.label, 'AMD')

  assert.equal(await probeUrl('http://127.0.0.1:8000', serverWith({ system: null }, {}), 500), null)
  assert.equal(
    await probeUrl(
      'http://127.0.0.1:8000',
      async () => {
        throw new Error('ECONNREFUSED')
      },
      500
    ),
    null
  )
})

test('discover guarda 15 s, divide a sondagem em andamento e fura o cache quando forçado', async () => {
  const fetchImpl = serverWith(statsPayload(), objectInfoPayload())
  const port8001 = (url, init) =>
    url.startsWith('http://127.0.0.1:8001') ? fetchImpl(url.replace('http://127.0.0.1:8001', 'http://127.0.0.1:8000'), init) : response({ status: 404 })
  let sondas = 0
  const count = async (url, init) => {
    if (url.endsWith('/system_stats')) sondas += 1
    return port8001(url, init)
  }
  const options = { config: { comfyUrl: 'http://127.0.0.1:8000' }, fetchImpl: count, timeoutMs: 500 }

  meshgen.__resetDiscovery()
  const primeira = await discover(options)
  assert.equal(primeira.url, 'http://127.0.0.1:8001')
  assert.deepEqual(primeira.tried, ['http://127.0.0.1:8000', 'http://127.0.0.1:8001'])
  assert.equal(sondas, 2)

  assert.equal(await discover(options), primeira)
  assert.equal(sondas, 2)

  await discover({ ...options, force: true })
  assert.equal(sondas, 4)

  meshgen.__resetDiscovery()
  const a = discover(options)
  const b = discover(options)
  assert.equal(await a, await b)
  assert.equal(sondas, 6)

  meshgen.__resetDiscovery()
  const offline = await discover({ config: {}, fetchImpl: async () => response({ status: 404 }), timeoutMs: 200 })
  assert.equal(offline.ok, false)
  assert.deepEqual(offline.tried, ['http://127.0.0.1:8000', 'http://127.0.0.1:8001', 'http://127.0.0.1:8188'])
  assert.equal(offline.device, null)
  assert.deepEqual(offline.nodes, {})
  meshgen.__resetDiscovery()
})

test('missingNodes só cobra os nós de recorte quando o recorte foi pedido', () => {
  assert.deepEqual(missingNodes(statusBase(), false), [])
  assert.deepEqual(missingNodes(statusBase(), true), [])
  assert.deepEqual(missingNodes(statusBase({ nodes: objectInfoPayload({ drop: ['KSampler'] }) }), false), ['KSampler'])
  const soCore = {}
  for (const name of CORE_NODES) soCore[name] = {}
  assert.deepEqual(missingNodes(statusBase({ nodes: soCore }), true), CUTOUT_NODES)
  assert.deepEqual(missingNodes(null, false), CORE_NODES)
})

test('statusBrief devolve exatamente os campos que a UI lê', () => {
  const brief = statusBrief(statusBase())
  assert.deepEqual(Object.keys(brief).sort(), [
    'bg_model',
    'checkpoint_bytes',
    'checkpoint_name',
    'checkpoint_present',
    'device',
    'device_label',
    'missing_nodes',
    'models_dir',
    'octree_max',
    'online',
    'pytorch',
    'ready',
    'tried',
    'url',
    'version',
    'vram_free_mib',
    'vram_total_mib',
  ])
  assert.equal(brief.online, true)
  assert.equal(brief.ready, true)
  assert.equal(brief.version, '0.22.0')
  assert.equal(brief.pytorch, '2.9.1+rocm7.2.1')
  assert.equal(brief.device, 'AMD Radeon RX 9060 XT')
  assert.equal(brief.device_label, 'AMD')
  assert.equal(brief.vram_total_mib, 16304)
  assert.equal(brief.vram_free_mib, 15100)
  assert.equal(brief.octree_max, 512)
  assert.equal(brief.checkpoint_name, CHECKPOINT.name)
  assert.equal(brief.checkpoint_bytes, CHECKPOINT.bytes)
  assert.equal(brief.bg_model, 'birefnet')
  assert.deepEqual(brief.missing_nodes, [])
  assert.deepEqual(brief.tried, ['http://127.0.0.1:8000'])

  const semPeso = statusBrief(statusBase({ checkpoint_present: false }))
  assert.equal(semPeso.ready, false)
  assert.equal(semPeso.online, true)

  const semNo = statusBrief(statusBase({ nodes: objectInfoPayload({ drop: ['SaveGLB', 'VoxelToMesh'] }) }))
  assert.equal(semNo.ready, false)
  assert.deepEqual(semNo.missing_nodes, ['VoxelToMesh', 'SaveGLB'])

  const offline = statusBrief({ ok: false, tried: ['http://127.0.0.1:8000', 'http://127.0.0.1:8001'] })
  assert.equal(offline.online, false)
  assert.equal(offline.ready, false)
  assert.deepEqual(offline.missing_nodes, [])
  assert.equal(offline.device, '')
  assert.equal(offline.octree_max, 256)
  assert.equal(offline.vram_total_mib, 0)
  assert.equal(offline.url, '')
  assert.deepEqual(offline.tried, ['http://127.0.0.1:8000', 'http://127.0.0.1:8001'])
  assert.deepEqual(statusBrief(null).missing_nodes, [])
})

// ---------------------------------------------------------------- workflow

test('buildWorkflow liga os nós nativos do Hunyuan3D v2 sem custom node', () => {
  const graph = buildWorkflow({
    image: 'foto.png',
    filename_prefix: 'mesh/Meshloom_SN_Cadeira',
    cutout: false,
    bg_model: '',
    seed: 42,
    steps: 30,
    cfg: 6,
    octree_resolution: 256,
    num_chunks: 8000,
  })
  assert.deepEqual(Object.keys(graph).map(Number), [1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
  assert.deepEqual(graph[1], { class_type: 'LoadImage', inputs: { image: 'foto.png', type: 'input' } })
  assert.deepEqual(graph[2].inputs, { clip_vision: ['3', 1], image: ['1', 0], crop: 'center' })
  assert.equal(graph[3].inputs.ckpt_name, CHECKPOINT.name)
  assert.deepEqual(graph[4].inputs, { model: ['3', 0], shift: 1 })
  assert.deepEqual(graph[5].inputs, { resolution: 3072, batch_size: 1 })
  assert.deepEqual(graph[6].inputs, { clip_vision_output: ['2', 0] })
  assert.deepEqual(graph[7].inputs, {
    model: ['4', 0],
    positive: ['6', 0],
    negative: ['6', 1],
    latent_image: ['5', 0],
    seed: 42,
    steps: 30,
    cfg: 6,
    sampler_name: 'euler',
    scheduler: 'normal',
    denoise: 1,
  })
  assert.deepEqual(graph[8].inputs, { samples: ['7', 0], vae: ['3', 2], num_chunks: 8000, octree_resolution: 256 })
  assert.deepEqual(graph[9].inputs, { voxel: ['8', 0], algorithm: 'surface net', threshold: 0.6 })
  assert.deepEqual(graph[10].inputs, { mesh: ['9', 0], filename_prefix: 'mesh/Meshloom_SN_Cadeira' })

  const custom = buildWorkflow({ image: 'a.png', seed: 0, resolution: 4096, crop: 'fill', threshold: 0.4, checkpoint: 'outro.safetensors' })
  assert.equal(custom[5].inputs.resolution, 4096)
  assert.equal(custom[2].inputs.crop, 'fill')
  assert.equal(custom[7].inputs.seed, 0)
  assert.equal(custom[9].inputs.threshold, 0.4)
  assert.equal(custom[3].inputs.ckpt_name, 'outro.safetensors')
})

test('buildWorkflow com recorte faz o condicionador ver o recorte, não a foto crua', () => {
  const graph = buildWorkflow({ image: 'foto.jpg', filename_prefix: 'mesh/Meshloom_SN_Cadeira', cutout: true, bg_model: 'birefnet' })
  assert.deepEqual(Object.keys(graph).map(Number), [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15])
  assert.equal(graph[11].class_type, 'LoadBackgroundRemovalModel')
  assert.equal(graph[11].inputs.bg_removal_name, 'birefnet')
  assert.deepEqual(graph[12].inputs, { image: ['1', 0], bg_removal_model: ['11', 0] })
  assert.deepEqual(graph[13].inputs, { image: ['1', 0] })
  assert.deepEqual(graph[14].inputs, { width: ['13', 0], height: ['13', 1], batch_size: 1, color: 0xffffff })
  assert.deepEqual(graph[15].inputs, { destination: ['14', 0], source: ['1', 0], x: 0, y: 0, resize_source: false, mask: ['12', 0] })
  assert.deepEqual(graph[2].inputs.image, ['15', 0])
  assert.deepEqual(graph[1].inputs, { image: 'foto.jpg', type: 'input' })
})

test('fase do progresso sai do nó que o ComfyUI está executando', () => {
  const graph = buildWorkflow({ image: 'a.png', cutout: true, bg_model: 'birefnet' })
  assert.equal(phaseForNode(graph, '7'), 'amostra')
  assert.equal(phaseForNode(graph, '8'), 'decodificação')
  assert.equal(phaseForNode(graph, '9'), 'malha')
  assert.equal(phaseForNode(graph, '12'), 'recorte')
  assert.equal(phaseForNode(graph, '10'), 'glb')
  assert.equal(phaseForNode(graph, '3'), 'ImageOnlyCheckpointLoader')
  assert.equal(phaseForNode(graph, '99'), 'executando')
  assert.equal(phaseForNode(null, '1'), 'executando')
})

// ---------------------------------------------------------------- HTTP

test('multipartBody monta o corpo cru que o /upload/image espera', () => {
  const dir = tempDir('meshloom-upload-')
  const file = path.join(dir, 'foto.jpg')
  fs.writeFileSync(file, Buffer.from('BYTES-DA-FOTO'))
  try {
    const body = multipartBody(file, 'MESHLOOM123')
    const text = body.toString('latin1')
    assert.ok(text.startsWith('--MESHLOOM123\r\nContent-Disposition: form-data; name="image"; filename="foto.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'))
    assert.ok(text.includes('BYTES-DA-FOTO'))
    assert.ok(text.includes('name="overwrite"\r\n\r\ntrue'))
    assert.ok(text.includes('name="type"\r\n\r\ninput'))
    assert.ok(text.endsWith('input\r\n--MESHLOOM123--\r\n'))
    assert.equal(Buffer.compare(body, multipartBody(file, 'MESHLOOM123')), 0)
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
  assert.equal(contentTypeFor('a.PNG'), 'image/png')
  assert.equal(contentTypeFor('a.webp'), 'image/webp')
  assert.equal(contentTypeFor('a.jpeg'), 'image/jpeg')
  assert.equal(contentTypeFor('sem-extensao'), 'image/jpeg')
})

test('uploadImage devolve o nome que o servidor escolheu e traduz falhas', async () => {
  const dir = tempDir('meshloom-upload2-')
  const file = path.join(dir, 'foto.png')
  fs.writeFileSync(file, Buffer.from('PNG'))
  try {
    const pedidos = []
    const enviado = await uploadImage('http://127.0.0.1:8000', file, {
      fetchImpl: async (url, init) => {
        pedidos.push({ url, init })
        return response({ json: { name: 'referencia.png', subfolder: 'sub', type: 'input' } })
      },
    })
    assert.deepEqual(enviado, { name: 'referencia.png', subfolder: 'sub', type: 'input' })
    assert.equal(pedidos[0].url, 'http://127.0.0.1:8000/upload/image')
    assert.equal(pedidos[0].init.method, 'POST')
    assert.ok(pedidos[0].init.headers['content-type'].startsWith('multipart/form-data; boundary=meshloom'))
    assert.ok(Buffer.isBuffer(pedidos[0].init.body))

    const semNome = await uploadImage('http://127.0.0.1:8000', file, { fetchImpl: async () => response({ throwOnJson: true }) })
    assert.deepEqual(semNome, { name: 'foto.png', subfolder: '', type: 'input' })

    const recusado = await errorFrom(uploadImage('http://127.0.0.1:8000', file, { fetchImpl: async () => response({ status: 415 }) }))
    assert.equal(recusado.code, 'MESH_IMAGE_REJECTED')
    assert.match(recusado.message, /HTTP 415/)

    const semServidor = await errorFrom(
      uploadImage('http://127.0.0.1:8000', file, {
        fetchImpl: async () => {
          throw new Error('ECONNREFUSED')
        },
      })
    )
    assert.equal(semServidor.code, 'MESH_BACKEND_OFFLINE')
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

test('submitWorkflow exige o prompt_id e traz a recusa do nó', async () => {
  const graph = buildWorkflow({
    image: 'a.png',
    filename_prefix: 'mesh/Meshloom_SN_Cadeira',
    seed: 1,
    steps: 30,
    cfg: 6,
    octree_resolution: 256,
    num_chunks: 8000,
  })
  const pedidos = []
  const enviado = await submitWorkflow('http://127.0.0.1:8000', graph, {
    fetchImpl: async (url, init) => {
      pedidos.push({ url, init })
      return response({ json: { prompt_id: 'pid-1', number: 1 } })
    },
  })
  assert.equal(enviado.promptId, 'pid-1')
  assert.match(enviado.clientId, /^meshloom_/)
  assert.ok(pedidos[0].url.includes(`/prompt?clientId=${enviado.clientId}`))
  const corpo = JSON.parse(pedidos[0].init.body)
  assert.equal(corpo.client_id, enviado.clientId)
  assert.deepEqual(corpo.prompt, graph)

  const recusado = await errorFrom(
    submitWorkflow('http://127.0.0.1:8000', graph, {
      fetchImpl: async () =>
        response({
          status: 400,
          json: { error: { message: 'prompt inválido' }, node_errors: { '8': [{ type: 'value_not_in_list', message: 'octree_resolution fora da faixa' }] } },
        }),
    })
  )
  assert.equal(recusado.code, 'MESH_JOB_REJECTED')
  assert.match(recusado.message, /prompt inválido; octree_resolution fora da faixa/)

  const semCorpo = await errorFrom(submitWorkflow('http://127.0.0.1:8000', graph, { fetchImpl: async () => response({ status: 500, throwOnJson: true }) }))
  assert.equal(semCorpo.code, 'MESH_JOB_REJECTED')
  assert.match(semCorpo.message, /^O ComfyUI recusou o trabalho\.$/)

  const semId = await errorFrom(submitWorkflow('http://127.0.0.1:8000', graph, { fetchImpl: async () => response({ json: {} }) }))
  assert.equal(semId.code, 'MESH_JOB_REJECTED')
  assert.match(semId.message, /não devolveu o id/)

  const semServidor = await errorFrom(
    submitWorkflow('http://127.0.0.1:8000', graph, {
      fetchImpl: async () => {
        throw new Error('ECONNREFUSED')
      },
    })
  )
  assert.equal(semServidor.code, 'MESH_BACKEND_OFFLINE')
  assert.match(semServidor.hint, /ComfyUI Desktop/)

  assert.equal(firstPromptError(null), '')
  assert.equal(firstPromptError('texto'), '')
  assert.equal(firstPromptError({ node_errors: { '1': [{ message: 'x' }, 'ignorável'] } }), 'x')
  assert.equal(firstPromptError({ error: { message: 'a'.repeat(300) } }).length, 220)
})

test('watchJob espera o histórico, interrompe no cancelamento e no estouro de tempo', async () => {
  const graph = buildWorkflow({ image: 'a.png' })
  const entry = { status: { completed: true }, outputs: { 10: { '3d': [{ filename: 'mesh/Meshloom_x_0001.glb', subfolder: 'mesh', type: 'output' }] } } }

  const done = await watchJob('http://127.0.0.1:8000', 'pid-1', graph, {
    fetchImpl: async () => response({ json: { 'pid-1': entry } }),
    wsImpl: wsStub(),
    pollMs: 1,
  })
  assert.equal(done, entry)

  const soSaidas = await watchJob('http://127.0.0.1:8000', 'pid-1', graph, {
    fetchImpl: async () => response({ json: { 'pid-1': { status: {}, outputs: { 10: { '3d': [{ filename: 'a.glb' }] } } } } }),
    wsImpl: wsStub(),
    pollMs: 1,
  })
  assert.equal(soSaidas.outputs['10']['3d'][0].filename, 'a.glb')

  const falho = await errorFrom(
    watchJob('http://127.0.0.1:8000', 'pid-1', graph, {
      fetchImpl: async () =>
        response({
          json: {
            'pid-1': {
              status: { status_str: 'error', messages: [['execution_error', { node_id: '8', node_type: 'VAEDecodeHunyuan3D', exception_message: 'out of memory' }]] },
            },
          },
        }),
      wsImpl: wsStub(),
      pollMs: 1,
    })
  )
  assert.equal(falho.code, 'MESH_JOB_FAILED')
  assert.match(falho.message, /nó 8 \(VAEDecodeHunyuan3D\): out of memory/)
  assert.match(falho.hint, /quality "draft"/)

  const cancelador = new AbortController()
  cancelador.abort()
  const interrupts = []
  const cancelado = await errorFrom(
    watchJob('http://127.0.0.1:8000', 'pid-1', graph, {
      fetchImpl: async (url, init) => {
        if (url.endsWith('/interrupt')) interrupts.push(init)
        return response({ status: 404 })
      },
      wsImpl: wsStub(),
      signal: cancelador.signal,
      pollMs: 1,
    })
  )
  assert.equal(cancelado.code, 'CANCELLED')
  assert.equal(interrupts.length, 1)
  assert.deepEqual(JSON.parse(interrupts[0].body), { prompt_id: 'pid-1' })

  const inicio = Date.now()
  const estourado = await errorFrom(
    watchJob('http://127.0.0.1:8000', 'pid-1', graph, {
      fetchImpl: async () => response({ status: 404 }),
      wsImpl: wsStub(),
      pollMs: 20,
      timeoutMs: 1,
    })
  )
  assert.equal(estourado.code, 'MESH_TIMEOUT')
  assert.match(estourado.message, /passou de 1 min/)
  assert.ok(Date.now() - inicio < 5000)

  const socketQueFalha = wsRecorder()
  const semServidorDeProgresso = await watchJob('http://127.0.0.1:8000', 'pid-1', graph, {
    fetchImpl: async (url) => {
      if (url.includes('/history/')) {
        socketQueFalha.sockets[0].onerror()
        return response({ json: { 'pid-1': { status: { completed: true } } } })
      }
      return response({ status: 404 })
    },
    wsImpl: socketQueFalha.impl,
    onProgress: () => {},
    pollMs: 1,
  })
  assert.equal(semServidorDeProgresso.status.completed, true)
  assert.equal(socketQueFalha.sockets.length, 1)
})

test('watchJob só aceita progresso do trabalho dele e fecha o socket ao terminar', async () => {
  const graph = buildWorkflow({ image: 'a.png', cutout: true, bg_model: 'birefnet' })
  const { impl, sockets } = wsRecorder()
  const progresso = []
  let polls = 0
  const entry = await watchJob('http://127.0.0.1:8000', 'pid-1', graph, {
    fetchImpl: async (url) => {
      if (!url.includes('/history/')) return response({ status: 404 })
      polls += 1
      if (polls === 1) {
        const socket = sockets[0]
        socket.emit({ type: 'executing', data: { prompt_id: 'de-outro-cliente', node: 7 } })
        socket.emit({ type: 'progress', data: { value: 3, max: 30 } })
        socket.emit({ type: 'executing', data: { prompt_id: 'pid-1', node: 7 } })
        socket.emit({ type: 'executing', data: { prompt_id: 'pid-1', node: null } })
        socket.emit({ type: 'progress', data: { value: 5, max: 30 } })
        socket.emit('isso não é json')
        socket.emit({ type: 'executing', data: { prompt_id: 'pid-1', node: 8 } })
        socket.emit({ type: 'progress', data: { value: 1, max: 4 } })
        socket.emit({ type: 'executing', data: { prompt_id: 'pid-1', node: 12 } })
        socket.emit({ type: 'progress', data: {} })
      }
      return response({ json: { 'pid-1': { status: { completed: true }, outputs: {} } } })
    },
    wsImpl: impl,
    onProgress: (item) => progresso.push(item),
    pollMs: 1,
  })
  assert.equal(entry.status.completed, true)
  assert.ok(sockets[0].url.startsWith('ws://127.0.0.1:8000/ws?clientId=meshloom_'))
  assert.deepEqual(progresso, [
    { phase: 'executando', value: 3, max: 30 },
    { phase: 'amostra', value: 5, max: 30 },
    { phase: 'decodificação', value: 1, max: 4 },
    { phase: 'recorte', value: 0, max: 0 },
  ])
  assert.equal(sockets[0].closed, true)

  // sem onProgress não há socket: o histórico continua sendo a fonte da verdade
  const semProgresso = await watchJob('http://127.0.0.1:8000', 'pid-2', graph, {
    fetchImpl: async () => response({ json: { 'pid-2': { status: { completed: true } } } }),
    pollMs: 1,
  })
  assert.deepEqual(semProgresso, { status: { completed: true } })

  assert.equal(describeJobError({ messages: [['execution_info', {}]] }), 'O ComfyUI terminou o trabalho com erro.')
  assert.equal(describeJobError(null), 'O ComfyUI terminou o trabalho com erro.')
})

test('pickOutputFiles acha a lista do SaveGLB e downloadFile grava o GLB', async () => {
  assert.equal(pickOutputFiles({ 10: { '3d': [{ filename: 'a.glb', subfolder: 'mesh', type: 'output' }] } })[0].filename, 'a.glb')
  assert.deepEqual(pickOutputFiles({}), [])
  assert.deepEqual(pickOutputFiles(null), [])
  assert.deepEqual(pickOutputFiles({ 10: { '3d': [] } }), [])
  assert.deepEqual(pickOutputFiles({ 10: { '3d': [{ nomenclatura: 'a.glb' }] } }), [])

  const dir = tempDir('meshloom-view-')
  const dest = path.join(dir, 'saida', 'modelo.glb')
  const pedidos = []
  const saved = await downloadFile('http://127.0.0.1:8000', { filename: 'mesh/Meshloom_x_0001.glb', subfolder: 'mesh', type: 'output' }, dest, {
    fetchImpl: async (url) => {
      pedidos.push(url)
      return response({ buffer: GLB_FILE })
    },
  })
  assert.equal(saved.path, dest)
  assert.equal(saved.bytes, GLB_FILE.length)
  assert.equal(fs.readFileSync(dest).compare(GLB_FILE), 0)
  assert.ok(pedidos[0].includes('/view?filename=mesh%2FMeshloom_x_0001.glb'))
  assert.ok(pedidos[0].includes('subfolder=mesh'))
  assert.ok(pedidos[0].includes('type=output'))
  assert.equal(fs.existsSync(`${dest}.part`), false)

  const naoExiste = await errorFrom(
    downloadFile('http://127.0.0.1:8000', { filename: 'a.glb' }, path.join(dir, 'nada.glb'), { fetchImpl: async () => response({ status: 404 }) })
  )
  assert.equal(naoExiste.code, 'MESH_OUTPUT_MISSING')
  assert.match(naoExiste.message, /HTTP 404/)

  const naoEglb = await errorFrom(
    downloadFile('http://127.0.0.1:8000', { filename: 'a.glb' }, path.join(dir, 'ruim.glb'), {
      fetchImpl: async () => response({ buffer: Buffer.from('<html>erro do servidor</html>') }),
    })
  )
  assert.equal(naoEglb.code, 'MESH_OUTPUT_INVALID')
  assert.equal(fs.existsSync(path.join(dir, 'ruim.glb')), false)

  const semServidor = await errorFrom(
    downloadFile('http://127.0.0.1:8000', { filename: 'a.glb' }, path.join(dir, 'outro.glb'), {
      fetchImpl: async () => {
        throw new Error('ECONNRESET')
      },
    })
  )
  assert.equal(semServidor.code, 'MESH_OUTPUT_MISSING')
  fs.rmSync(dir, { recursive: true, force: true })
})

test('glbBounds mede o GLB pelo chunk JSON, como o importador do Blender vai montar', () => {
  const dir = tempDir('meshloom-glb-')
  const file = path.join(dir, 'modelo.glb')
  fs.writeFileSync(file, glbWith(GLB_DOC))
  const bounds = glbBounds(file)
  assert.deepEqual(bounds.min, [-1, -1, -1])
  assert.deepEqual(bounds.max, [1, 2, 1])
  assert.deepEqual(bounds.size, [2, 3, 2])
  assert.deepEqual(bounds.center, [0, 0.5, 0])
  assert.equal(bounds.max_extent, 3)
  assert.equal(bounds.parts, 2)
  assert.equal(bounds.triangles, 3)

  fs.writeFileSync(file, glbWith(GLB_DOC, { chunkType: 0x004e4942 }))
  assert.equal(glbBounds(file), null)
  fs.writeFileSync(file, Buffer.from('isso não é um glb mas tem mais de vinte bytes'))
  assert.equal(glbBounds(file), null)
  fs.writeFileSync(file, Buffer.from('curto'))
  assert.equal(glbBounds(file), null)
  fs.writeFileSync(file, glbWith({ accessors: [], meshes: [] }))
  assert.equal(glbBounds(file), null)
  fs.writeFileSync(file, glbWith({ meshes: [{ primitives: [{ attributes: { POSITION: 7 } }] }] }))
  assert.equal(glbBounds(file), null)
  fs.rmSync(dir, { recursive: true, force: true })
})

// ---------------------------------------------------------------- helpers

test('humanBytes, safeName e generatedDir', () => {
  assert.equal(humanBytes(CHECKPOINT.bytes), '4,59 GB')
  assert.equal(humanBytes(1024 ** 3), '1,00 GB')
  assert.equal(humanBytes(5 * 1024 * 1024), '5120 KB')
  assert.equal(humanBytes(0), '0 KB')
  assert.equal(humanBytes('abc'), '0 KB')

  assert.equal(safeName('SN_Cadeira'), 'SN_Cadeira')
  assert.equal(safeName('Cadeira de Praia!'), 'Cadeira_de_Praia_')
  assert.equal(safeName(''), 'Mesh')
  assert.equal(safeName('x'.repeat(90)).length, 60)
  assert.equal(generatedDir(), path.join(STATE_DIR, 'generated'))
})

test('resolveImageArg aceita a última foto anexada e devolve o caminho pedido', () => {
  const refs = [{ path: 'C:\\imgs\\a.png' }, { path: 'C:\\imgs\\b.jpg' }]
  for (const alias of ['', 'última', 'último', 'last', 'anexada', 'referencia', 'referência']) {
    assert.equal(resolveImageArg({ image: alias }, refs), 'C:\\imgs\\b.jpg')
  }
  assert.equal(resolveImageArg({}, refs), 'C:\\imgs\\b.jpg')
  assert.equal(resolveImageArg({ image: 'C:\\imgs\\a.png' }, refs), 'C:\\imgs\\a.png')
  assert.equal(resolveImageArg({ image: 'D:\\outra.png' }, refs), 'D:\\outra.png')
  assert.equal(resolveImageArg({ image: 'last' }, ['C:\\imgs\\so-caminho.png']), 'C:\\imgs\\so-caminho.png')
  for (const semFoto of [[], undefined, 'não é lista']) {
    assert.throws(() => resolveImageArg({ image: 'última' }, semFoto), (error) => error.code === 'MESH_IMAGE_REQUIRED' && /add_face/.test(error.hint))
  }
})

test('seedFrom e locationFrom barram parâmetro malformado', () => {
  assert.equal(seedFrom(42), 42)
  assert.equal(seedFrom('42'), 42)
  assert.equal(seedFrom(-7), 7)
  assert.equal(seedFrom(4.6), 5)
  assert.equal(seedFrom(2 ** 31 + 3), 3)
  for (const vazio of [undefined, null, '']) {
    const seed = seedFrom(vazio)
    assert.ok(Number.isInteger(seed) && seed >= 0 && seed < 2 ** 31)
  }
  assert.throws(() => seedFrom('abc'), (error) => error.code === 'INVALID_PARAM' && /seed inválido/.test(error.message))

  assert.deepEqual(locationFrom([1, 2, 3]), [1, 2, 3])
  assert.deepEqual(locationFrom(['1', '2', '3']), [1, 2, 3])
  for (const vazio of [undefined, null, '']) assert.deepEqual(locationFrom(vazio), [0, 0, 0])
  for (const ruim of [[1, 2], [1, 2, 3, 4], 'x', [1, 2, 'abc']]) {
    assert.throws(() => locationFrom(ruim), (error) => error.code === 'INVALID_PARAM')
  }
})

// ---------------------------------------------------------------- pesos

test('ensureCheckpoint confere o tamanho, cancela e renomeia o arquivo no fim', async () => {
  const MB = 1024 * 1024
  const bytes = 10 * MB
  const original = CHECKPOINT.bytes
  CHECKPOINT.bytes = bytes
  const esperado = humanBytes(bytes)
  try {
    const semPasta = await errorFrom(ensureCheckpoint({ dir: '', fetchImpl: async () => response({}) }))
    assert.equal(semPasta.code, 'MESH_MODELS_DIR_UNKNOWN')
    assert.match(semPasta.hint, /Abra o ComfyUI Desktop/)

    const dir = tempDir('meshloom-weights-')
    const alvo = path.join(dir, CHECKPOINT.name)
    fs.writeFileSync(alvo, Buffer.alloc(123)) // arquivo truncado: tem que recomeçar do zero
    const eventos = []
    let chamadas = 0
    const baixado = await ensureCheckpoint({
      dir,
      fetchImpl: async (url, init) => {
        chamadas += 1
        assert.equal(url, CHECKPOINT.url)
        assert.equal(init.headers['User-Agent'], 'Meshloom/0.1')
        return response({ headers: { 'content-length': String(bytes) }, body: asyncBody([Buffer.alloc(9 * MB, 7), Buffer.alloc(1 * MB, 9)]) })
      },
      onProgress: (item) => eventos.push(item),
    })
    assert.equal(baixado.downloaded, true)
    assert.equal(baixado.bytes, bytes)
    assert.equal(baixado.path, alvo)
    assert.equal(fs.statSync(alvo).size, bytes)
    assert.equal(fs.existsSync(`${alvo}.part`), false)
    assert.equal(chamadas, 1)
    assert.deepEqual(eventos, [
      { phase: 'peso', value: 9 * MB, max: bytes },
      { phase: 'peso', value: bytes, max: bytes },
    ])

    const jaTem = await ensureCheckpoint({
      dir,
      fetchImpl: async () => {
        throw new Error('não deveria baixar de novo')
      },
    })
    assert.deepEqual(jaTem, { path: alvo, bytes, downloaded: false })

    const mudou = await errorFrom(
      ensureCheckpoint({
        dir: tempDir('meshloom-weights2-'),
        fetchImpl: async () => response({ headers: { 'content-length': String(bytes + 1024) }, body: asyncBody([]) }),
      })
    )
    assert.equal(mudou.code, 'MESH_WEIGHT_SIZE_MISMATCH')
    assert.match(mudou.message, /mudou: 10241 KB contra 10240 KB esperados/)
    assert.match(mudou.hint, /CHECKPOINT\.bytes/)

    const semRede = await errorFrom(
      ensureCheckpoint({
        dir: tempDir('meshloom-weights3-'),
        fetchImpl: async () => {
          throw new Error('ECONNREFUSED')
        },
      })
    )
    assert.equal(semRede.code, 'MESH_WEIGHT_DOWNLOAD_FAILED')
    assert.ok(semRede.hint.includes(esperado))

    const cortado = new AbortController()
    cortado.abort()
    const canceladoNaRede = await errorFrom(
      ensureCheckpoint({
        dir: tempDir('meshloom-weights4-'),
        signal: cortado.signal,
        fetchImpl: async () => {
          throw new Error('abort')
        },
      })
    )
    assert.equal(canceladoNaRede.code, 'CANCELLED')

    const proibido = await errorFrom(ensureCheckpoint({ dir: tempDir('meshloom-weights5-'), fetchImpl: async () => response({ status: 403 }) }))
    assert.equal(proibido.code, 'MESH_WEIGHT_DOWNLOAD_FAILED')
    assert.match(proibido.message, /HTTP 403/)

    const parte = tempDir('meshloom-weights6-')
    const caiuNoMeio = await errorFrom(
      ensureCheckpoint({
        dir: parte,
        fetchImpl: async () => response({ headers: { 'content-length': String(bytes) }, body: asyncBody([Buffer.alloc(1024), Buffer.alloc(1024)], 1) }),
      })
    )
    assert.equal(caiuNoMeio.code, 'MESH_WEIGHT_DOWNLOAD_FAILED')
    assert.match(caiuNoMeio.message, /caiu no meio/)
    assert.equal(fs.existsSync(path.join(parte, `${CHECKPOINT.name}.part`)), false)

    const canceladoNoMeio = await errorFrom(
      ensureCheckpoint({
        dir: tempDir('meshloom-weights7-'),
        signal: cortado.signal,
        fetchImpl: async () => response({ headers: { 'content-length': String(bytes) }, body: asyncBody([Buffer.alloc(1024)], 0) }),
      })
    )
    assert.equal(canceladoNoMeio.code, 'CANCELLED')

    const incompleto = tempDir('meshloom-weights8-')
    const curto = await errorFrom(
      ensureCheckpoint({
        dir: incompleto,
        fetchImpl: async () => response({ headers: { 'content-length': String(bytes) }, body: asyncBody([Buffer.alloc(1024)]) }),
      })
    )
    assert.equal(curto.code, 'MESH_WEIGHT_DOWNLOAD_FAILED')
    assert.match(curto.message, /Download incompleto/)
    assert.equal(fs.existsSync(path.join(incompleto, `${CHECKPOINT.name}.part`)), false)
    assert.equal(fs.existsSync(path.join(incompleto, CHECKPOINT.name)), false)

    fs.rmSync(dir, { recursive: true, force: true })
  } finally {
    CHECKPOINT.bytes = original
  }
})

// ---------------------------------------------------------------- ferramenta

test('runMeshTool barra parâmetro fora do padrão antes de mexer no ComfyUI', async () => {
  const para = (args) => runMeshTool('generate_mesh', { image: 'E:\\fotos\\nao-existe.png', ...args }, { status: statusBase() })
  const passou = await para({ name: 'SN_Cadeira' })
  assert.equal(passou.error.code, 'MESH_IMAGE_NOT_FOUND')
  assert.match(passou.error.message, /nao-existe\.png/)

  assert.equal((await runMeshTool('gerar_malha', {})).error.code, 'UNSUPPORTED')
  for (const args of [{ name: 'Cadeira' }, { name: 'SN_' }, { name: '' }, { name: 'SN_Cadeira', quality: 'ultra' }]) {
    assert.equal((await para(args)).error.code, 'INVALID_PARAM')
  }
  assert.match((await para({ name: 'Cadeira' })).error.hint, /"name": "SN_Cadeira"/)
  assert.match((await para({ name: 'SN_Cadeira', quality: 'ultra' })).error.hint, /draft/)

  for (const size of [0, -1, 60, 'abc', NaN]) assert.equal((await para({ name: 'SN_Cadeira', size_m: size })).error.code, 'INVALID_PARAM')
  assert.equal((await para({ name: 'SN_Cadeira', size_m: null })).error.code, 'MESH_IMAGE_NOT_FOUND')
  assert.equal((await para({ name: 'SN_Cadeira', size_m: 1.8 })).error.code, 'MESH_IMAGE_NOT_FOUND')

  assert.equal((await para({ name: 'SN_Cadeira', location_m: [1, 2] })).error.code, 'INVALID_PARAM')
  assert.equal((await para({ name: 'SN_Cadeira', seed: 'abc' })).error.code, 'INVALID_PARAM')
  assert.equal((await para({ name: 'SN_Cadeira.de-Teste' })).error.code, 'MESH_IMAGE_NOT_FOUND')
})

test('runMeshTool diz exatamente o que falta no motor 3D', async () => {
  const offline = await runMeshTool(
    'generate_mesh',
    { name: 'SN_Cadeira', image: 'x.png' },
    { status: { ok: false, tried: ['http://127.0.0.1:8000', 'http://127.0.0.1:8001'] } }
  )
  assert.equal(offline.error.code, 'MESH_BACKEND_OFFLINE')
  assert.match(offline.error.message, /tentados: http:\/\/127\.0\.0\.1:8000, http:\/\/127\.0\.0\.1:8001/)
  assert.match(offline.error.hint, /ComfyUI Desktop/)

  const semRecorte = await runMeshTool('generate_mesh', { name: 'SN_Cadeira', image: 'x.png', remove_background: true }, { status: statusBase({ bg_model: '' }) })
  assert.equal(semRecorte.error.code, 'MESH_CUTOUT_UNAVAILABLE')
  assert.match(semRecorte.error.hint, /BiRefNet/)

  const noVelho = await runMeshTool('generate_mesh', { name: 'SN_Cadeira', image: 'x.png' }, { status: statusBase({ nodes: objectInfoPayload({ drop: ['VAEDecodeHunyuan3D'] }) }) })
  assert.equal(noVelho.error.code, 'MESH_BACKEND_UNSUPPORTED')
  assert.match(noVelho.error.message, /VAEDecodeHunyuan3D/)
  assert.match(noVelho.error.hint, /0\.22/)

  const semNoDeRecorte = await runMeshTool(
    'generate_mesh',
    { name: 'SN_Cadeira', image: 'x.png', remove_background: true },
    { status: statusBase({ nodes: objectInfoPayload({ drop: ['RemoveBackground'] }) }) }
  )
  assert.equal(semNoDeRecorte.error.code, 'MESH_BACKEND_UNSUPPORTED')
  assert.match(semNoDeRecorte.error.message, /RemoveBackground/)

  const semPeso = await runMeshTool('generate_mesh', { name: 'SN_Cadeira', image: 'x.png' }, { status: statusBase({ checkpoint_present: false }) })
  assert.equal(semPeso.error.code, 'MESH_WEIGHTS_MISSING')
  assert.match(semPeso.error.hint, /4,59 GB/)

  const semFoto = await runMeshTool('generate_mesh', { name: 'SN_Cadeira' }, { status: statusBase(), references: [] })
  assert.equal(semFoto.error.code, 'MESH_IMAGE_REQUIRED')
  assert.match(semFoto.error.hint, /add_body/)
})

test('generate envia, espera, baixa e mede o GLB na placa medida', async () => {
  const dir = tempDir('meshloom-gen-')
  const photo = path.join(dir, 'foto.jpg')
  fs.writeFileSync(photo, Buffer.from('BYTES-DA-FOTO'))
  const pedidos = []
  const progresso = []
  try {
    const result = await generate({
      image: photo,
      name: 'SN_Cadeira',
      quality: 'draft',
      cutout: true,
      seed: 7,
      steps: 18,
      config: {},
      status: statusBase(),
      fetchImpl: async (url, init) => {
        pedidos.push({ url, init })
        return servidorDeGlb(url, init)
      },
      wsImpl: wsStub(),
      onProgress: (item) => progresso.push(item),
      pollMs: 1,
    })

    assert.ok(result.path.startsWith(path.join(STATE_DIR, 'generated')))
    assert.equal(result.path.endsWith('.glb'), true)
    assert.ok(fs.readFileSync(result.path).compare(GLB_FILE) === 0)
    assert.equal(result.bytes, GLB_FILE.length)
    assert.equal(result.prompt_id, 'pid-1')
    assert.equal(result.output_name, 'mesh/Meshloom_SN_Cadeira_0001.glb')
    assert.equal(result.source_image, photo)
    assert.equal(result.checkpoint, CHECKPOINT.name)
    assert.equal(result.comfyui_version, '0.22.0')
    assert.equal(result.pytorch, '2.9.1+rocm7.2.1')
    assert.equal(result.device, 'AMD Radeon RX 9060 XT')
    assert.equal(result.device_label, 'AMD')
    assert.equal(result.vram_total_mib, 16304)
    assert.equal(result.vram_free_mib, 15100)
    assert.equal(result.quality, 'draft')
    assert.equal(result.octree_resolution, 128)
    assert.equal(result.octree_clamped, false)
    assert.equal(result.steps, 18)
    assert.equal(result.cfg, 6)
    assert.equal(result.seed, 7)
    assert.equal(result.cutout, true)
    assert.deepEqual(result.bounds.size, [2, 3, 2])
    assert.equal(result.bounds.triangles, 3)
    assert.ok(Number.isInteger(result.ms))

    assert.deepEqual(progresso[0], { phase: 'envio', value: 0, max: 1, device: 'AMD Radeon RX 9060 XT', vram_free_mib: 15100 })

    const submit = pedidos.find((p) => p.url.includes('/prompt'))
    const graph = JSON.parse(submit.init.body).prompt
    assert.equal(graph[1].inputs.image, 'referencia.jpg')
    assert.equal(graph[7].inputs.steps, 18)
    assert.equal(graph[7].inputs.seed, 7)
    assert.equal(graph[8].inputs.octree_resolution, 128)
    assert.equal(graph[10].inputs.filename_prefix, 'mesh/Meshloom_SN_Cadeira')
    assert.equal(graph[11].inputs.bg_removal_name, 'birefnet')
    assert.ok(pedidos.some((p) => p.url.endsWith('/upload/image')))
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
    fs.rmSync(generatedDir(), { recursive: true, force: true })
  }
})

test('generate reclama quando o ComfyUI termina sem devolver GLB', async () => {
  const dir = tempDir('meshloom-gen2-')
  const photo = path.join(dir, 'foto.jpg')
  fs.writeFileSync(photo, Buffer.from('BYTES'))
  try {
    await assert.rejects(
      generate({
        image: photo,
        name: 'SN_Cadeira',
        status: statusBase(),
        config: {},
        fetchImpl: (url) =>
          url.endsWith('/upload/image')
            ? response({ json: { name: 'referencia.jpg' } })
            : url.includes('/prompt')
              ? response({ json: { prompt_id: 'pid-1' } })
              : url.includes('/history/')
                ? response({ json: { 'pid-1': { status: { completed: true }, outputs: {} } } })
                : response({ status: 404 }),
        wsImpl: wsStub(),
        pollMs: 1,
      }),
      (error) => error.code === 'MESH_OUTPUT_MISSING' && /sem devolver um GLB/.test(error.message)
    )
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

test('generate_mesh escala, importa e conta o resultado para o agente', async () => {
  const dir = tempDir('meshloom-run-')
  const photo = path.join(dir, 'foto.jpg')
  fs.writeFileSync(photo, Buffer.from('BYTES-DA-FOTO'))
  const fetchImpl = async (url, init) => servidorDeGlb(url, init)
  const base = { status: statusBase(), fetchImpl, wsImpl: wsStub(), pollMs: 1, config: {} }
  try {
    const semBlender = await runMeshTool('generate_mesh', { name: 'SN_Cadeira', image: photo, size_m: 1.5 }, base)
    assert.equal(semBlender.ok, true)
    assert.equal(semBlender.data.imported, false)
    assert.equal(semBlender.data.scale_applied, 0.5)
    assert.equal(semBlender.data.size_m, 1.5)
    assert.equal(semBlender.data.name, 'SN_Cadeira')
    assert.equal(semBlender.data.quality, 'standard')
    assert.equal(semBlender.data.octree_resolution, 256)
    assert.equal(semBlender.data.cutout, false)
    assert.match(semBlender.summary, /sem Blender conectado para importar/)
    assert.match(semBlender.summary, /no AMD Radeon RX 9060 XT/)

    const chamadas = []
    const importado = await runMeshTool(
      'generate_mesh',
      { name: 'SN_Cadeira', image: photo, size_m: 1.5, location_m: [0, 0, 0.9], quality: 'high' },
      { ...base, callBlender: async (name, payload) => {
        chamadas.push({ name, payload })
        return { ok: true, changed: ['SN_Cadeira'], sceneRev: 9 }
      } }
    )
    assert.equal(importado.ok, true)
    assert.equal(importado.data.imported, true)
    assert.deepEqual(importado.changed, ['SN_Cadeira'])
    assert.equal(importado.sceneRev, 9)
    assert.equal(chamadas.length, 1)
    assert.equal(chamadas[0].name, 'import_model')
    assert.deepEqual(chamadas[0].payload, { path: importado.data.path, name: 'SN_Cadeira', location_m: [0, 0, 0.9], scale: 0.5 })
    assert.equal(importado.data.quality, 'high')
    assert.equal(importado.data.octree_resolution, 384)
    assert.match(importado.summary, /importado em/)
    assert.match(importado.summary, /1,00 × 1,50 × 1,00 m/)
    assert.match(importado.summary, /~3 tris/)
    assert.match(importado.summary, /na AMD Radeon RX 9060 XT,/)
    assert.ok(!/AMD AMD/.test(importado.summary))
    assert.match(importado.summary, /octree 384, fundo preservado/)

    const falho = await runMeshTool(
      'generate_mesh',
      { name: 'SN_Cadeira', image: photo, size_m: 1.5 },
      { ...base, callBlender: async () => ({ ok: false, error: { message: 'malha sem normals' } }) }
    )
    assert.equal(falho.ok, false)
    assert.equal(falho.error.code, 'MESH_IMPORT_FAILED')
    assert.equal(falho.data.imported, true)
    assert.match(falho.error.message, /malha sem normals/)
    assert.match(falho.error.hint, /import_model \{"path"/)
    assert.match(falho.error.hint, /"scale": 0\.5000/)
    assert.ok(falho.error.hint.includes(JSON.stringify(falho.data.path)))

    const semResposta = await runMeshTool('generate_mesh', { name: 'SN_Cadeira', image: photo }, { ...base, callBlender: async () => null })
    assert.equal(semResposta.error.code, 'MESH_IMPORT_FAILED')
    assert.match(semResposta.error.message, /sem resposta do Blender/)
    assert.match(semResposta.error.hint, /"scale": 0\.3333/)
    assert.match(semResposta.error.hint, /"location_m": \[0, 0, 0\]/)

    // 300k tris é o teto do viewport ao vivo: o hint tem de mandar baixar o octree,
    // não repetir um import_model que voltaria a bater no mesmo teto.
    const pesado = await runMeshTool(
      'generate_mesh',
      { name: 'SN_Cadeira', image: photo },
      {
        ...base,
        callBlender: async () => ({ ok: false, error: { code: 'MODEL_TOO_HEAVY', message: '412000 tris é pesado demais para o viewport ao vivo (limite 300000).' } }),
      }
    )
    assert.equal(pesado.error.code, 'MESH_IMPORT_FAILED')
    assert.match(pesado.error.hint, /reenvie generate_mesh com quality "draft"/)
    assert.match(pesado.error.hint, /3 tris/)
    assert.ok(!/Chame import_model/.test(pesado.error.hint))
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
    fs.rmSync(generatedDir(), { recursive: true, force: true })
  }
})

test('summarize traz as medidas em metros e não repete o nome da placa', () => {
  const data = {
    name: 'SN_Cadeira',
    path: 'C:\\meshloom\\generated\\SN_Cadeira_m1.glb',
    bytes: 5 * 1024 * 1024,
    scale_applied: 0.5,
    bounds: { size: [2, 3, 2], triangles: 1234 },
    ms: 84000,
    device: 'AMD Radeon RX 9060 XT',
    device_label: 'AMD',
    quality: 'standard',
    octree_resolution: 256,
    cutout: true,
  }
  const texto = summarize(data)
  assert.ok(texto.startsWith('Foto → 3D: SN_Cadeira importado em'))
  assert.match(texto, /5120 KB/)
  assert.match(texto, /1,00 × 1,50 × 1,00 m/)
  assert.match(texto, /~1234 tris/)
  assert.match(texto, /84 s na AMD Radeon RX 9060 XT/)
  assert.ok(!/AMD AMD/.test(texto))
  assert.match(texto, /quality standard, octree 256, fundo removido/)
  assert.match(texto, /capture_viewport/)

  const semMedida = summarize({ ...data, bounds: null, device: '', device_label: 'AMD' })
  assert.match(semMedida, /dimensões não lidas no GLB/)
  assert.match(semMedida, /tris não contados/)
  assert.match(semMedida, /na AMD,/)

  assert.match(summarize({ ...data, device: '', device_label: '', cutout: false }), /na GPU,/)
  assert.match(summarize({ ...data, cutout: false }), /fundo preservado/)
})
