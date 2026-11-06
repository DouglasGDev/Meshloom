const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')

// Peso único que os nós nativos do ComfyUI lêem em models/checkpoints.
// Tamanho gravado da API do Hugging Face em 2026-11-04 e conferido no Content-Length do download.
const CHECKPOINT = {
  name: 'hunyuan3d-dit-v2_fp16.safetensors',
  url: 'https://huggingface.co/Comfy-Org/hunyuan3D_2.0_repackaged/resolve/main/split_files/hunyuan3d-dit-v2_fp16.safetensors',
  bytes: 4928151562,
}

const CORE_NODES = [
  'LoadImage',
  'CLIPVisionEncode',
  'ImageOnlyCheckpointLoader',
  'ModelSamplingAuraFlow',
  'EmptyLatentHunyuan3Dv2',
  'Hunyuan3Dv2Conditioning',
  'KSampler',
  'VAEDecodeHunyuan3D',
  'VoxelToMesh',
  'SaveGLB',
]
const CUTOUT_NODES = ['LoadBackgroundRemovalModel', 'RemoveBackground', 'GetImageSize', 'EmptyImage', 'ImageCompositeMasked']

const QUALITY = {
  draft: { steps: 20, cfg: 6, octree_resolution: 128, num_chunks: 4000 },
  standard: { steps: 30, cfg: 6, octree_resolution: 256, num_chunks: 8000 },
  high: { steps: 40, cfg: 6, octree_resolution: 384, num_chunks: 12000 },
}

// octree_resolution é o que come VRAM na decodificação do VAE: 384/512 pedidos numa
// placa de 8 GB viram execução interruptida, então a faixa sobe com a memória medida.
const OCTREE_BY_VRAM_GIB = [
  { min: 12, max: 512 },
  { min: 7, max: 384 },
  { min: 0, max: 256 },
]

const DISCOVERY_PORTS = [8000, 8001, 8188]
const DISCOVERY_TTL_MS = 15000
// 8 MB entre cada aviso de progresso: o checkpoint inteiro são ~590 eventos de IPC, não dezenas de milhares.
const PROGRESS_STEP_BYTES = 8 * 1024 * 1024
const NAME_PATTERN = /^SN_[\w.\-]+$/

class MeshError extends Error {
  constructor(code, message, hint = '') {
    super(message)
    this.code = code
    this.hint = hint
  }
}

function gib(bytes) {
  return Number(bytes) / (1024 * 1024 * 1024)
}

function mib(bytes) {
  return Math.round(Number(bytes) / (1024 * 1024))
}

function labelDevice(name) {
  const text = String(name || '')
  if (/radeon|ryzen\s*graphics|\bamd\b/i.test(text)) return 'AMD'
  if (/geforce|\brtx\b|\bgtx\b|quadro|\bnvidia\b/i.test(text)) return 'NVIDIA'
  if (/\barc\b|intel/i.test(text)) return 'Intel'
  if (/cpu/i.test(text)) return 'CPU'
  return 'GPU'
}

function normalizeDevices(payload) {
  const devices = Array.isArray(payload && payload.devices) ? payload.devices : []
  return devices
    .map((device, index) => ({
      index,
      name: String(device.name || ''),
      type: String(device.type || ''),
      vram_total: Number(device.vram_total) || 0,
      vram_free: Number(device.vram_free) || 0,
      label: labelDevice(device.name),
    }))
    .filter((device) => device.type !== 'cpu')
    .sort((a, b) => b.vram_total - a.vram_total)
}

function pickDevice(devices) {
  // A placa com mais VRAM é a que o ComfyUI escolhe; é ela que define as faixas de qualidade.
  return devices && devices.length ? devices[0] : null
}

function octreeCeilFor(device) {
  if (!device) return 256
  const row = OCTREE_BY_VRAM_GIB.find((entry) => gib(device.vram_total) >= entry.min)
  return row ? row.max : 256
}

function systemInfo(payload) {
  const system = (payload && payload.system) || {}
  return {
    version: String(system.comfyui_version || ''),
    pytorch: String(system.pytorch_version || ''),
    python: String(system.python_version || ''),
    os: String(system.os || ''),
    argv: Array.isArray(system.argv) ? system.argv : [],
  }
}

// O servidor diz onde vive no próprio argv (--base-directory / --models-directory):
// o caminho do checkpoint sai de lá, sem supor onde o Desktop foi instalado.
function modelsRootFromArgv(argv) {
  const list = Array.isArray(argv) ? argv : []
  const valueOf = (flag) => {
    const index = list.indexOf(flag)
    if (index >= 0 && index + 1 < list.length) return list[index + 1]
    const inline = list.find((item) => String(item).startsWith(`${flag}=`))
    return inline ? inline.slice(flag.length + 1) : ''
  }
  const models = valueOf('--models-directory')
  if (models) return path.join(models, 'checkpoints')
  const base = valueOf('--base-directory') || valueOf('--data-directory')
  if (base) return path.join(base, 'models', 'checkpoints')
  return ''
}

// Servidor parado: o ComfyUI Desktop grava o basePath no config dele.
function desktopBasePath() {
  try {
    const file = path.join(process.env.APPDATA || path.join(os.homedir(), 'AppData', 'Roaming'), 'ComfyUI', 'config.json')
    const data = JSON.parse(fs.readFileSync(file, 'utf8'))
    const base = typeof data.basePath === 'string' ? data.basePath : ''
    return base ? path.join(base, 'models', 'checkpoints') : ''
  } catch {
    return ''
  }
}

function candidateUrls(config) {
  const urls = []
  const push = (value) => {
    const url = String(value || '').replace(/\/+$/, '')
    if (url && !urls.includes(url)) urls.push(url)
  }
  push(process.env.MESHLOOM_COMFY_URL)
  push(config && config.comfyUrl)
  for (const port of DISCOVERY_PORTS) push(`http://127.0.0.1:${port}`)
  return urls
}

function comboOptions(nodeInfo, key) {
  const required = nodeInfo && nodeInfo.input && nodeInfo.input.required
  const raw = required && required[key]
  if (Array.isArray(raw) && Array.isArray(raw[0])) return raw[0].map(String)
  if (Array.isArray(raw)) return raw.map(String)
  return []
}

async function fetchJson(baseUrl, route, fetchImpl, timeoutMs) {
  try {
    const response = await fetchImpl(`${baseUrl}${route}`, { signal: AbortSignal.timeout(timeoutMs) })
    if (!response.ok) return null
    return await response.json()
  } catch {
    return null
  }
}

async function probeUrl(baseUrl, fetchImpl, timeoutMs) {
  const stats = await fetchJson(baseUrl, '/system_stats', fetchImpl, timeoutMs)
  if (!stats || !stats.system) return null
  const info = systemInfo(stats)
  const devices = normalizeDevices(stats)
  const index = (await fetchJson(baseUrl, '/object_info', fetchImpl, timeoutMs)) || {}
  const listed = comboOptions(index.ImageOnlyCheckpointLoader, 'ckpt_name')
  const checkpoints = listed.length ? listed : ((await fetchJson(baseUrl, '/models/checkpoints', fetchImpl, timeoutMs)) || [])
  return {
    ok: true,
    url: baseUrl,
    ...info,
    devices,
    device: pickDevice(devices),
    nodes: index,
    checkpoints: Array.isArray(checkpoints) ? checkpoints.map(String) : [],
    checkpoint_present: Array.isArray(checkpoints) && checkpoints.includes(CHECKPOINT.name),
    bg_model: comboOptions(index.LoadBackgroundRemovalModel, 'bg_removal_name')[0] || '',
    models_dir: modelsRootFromArgv(info.argv),
  }
}

let discoveryCache = null
let discoveryPending = null

async function probeAll(options, fetchImpl, timeoutMs) {
  const tried = []
  for (const url of candidateUrls(options.config)) {
    tried.push(url)
    const probe = await probeUrl(url, fetchImpl, timeoutMs)
    if (probe) return { ...probe, tried }
  }
  return {
    ok: false,
    url: '',
    version: '',
    devices: [],
    device: null,
    nodes: {},
    checkpoints: [],
    checkpoint_present: false,
    bg_model: '',
    models_dir: '',
    tried,
  }
}

async function discover(options = {}) {
  const fetchImpl = options.fetchImpl || fetch
  const timeoutMs = options.timeoutMs || 2500
  if (!options.force && discoveryCache && Date.now() - discoveryCache.at < DISCOVERY_TTL_MS) {
    return discoveryCache.value
  }
  // Duas sondagens simultâneas (o aquecimento do turno e a tool do agente) sairiam
  // pela mesma porta ao mesmo tempo; quem chega depois espera a que já está no ar.
  if (!options.force && discoveryPending) return discoveryPending
  const run = probeAll(options, fetchImpl, timeoutMs).then((value) => {
    if (discoveryPending === run) discoveryPending = null
    discoveryCache = { at: Date.now(), value }
    return value
  })
  if (options.force) return run
  discoveryPending = run
  return run
}

function missingNodes(status, needCutout) {
  const wanted = needCutout ? CORE_NODES.concat(CUTOUT_NODES) : CORE_NODES
  const nodes = (status && status.nodes) || {}
  return wanted.filter((name) => !nodes[name])
}

function clampQuality(quality, device, explicitSteps) {
  const preset = QUALITY[quality] || QUALITY.standard
  const ceil = octreeCeilFor(device)
  const octree = Math.min(preset.octree_resolution, ceil)
  return {
    steps: Number.isFinite(Number(explicitSteps)) ? Number(explicitSteps) : preset.steps,
    cfg: preset.cfg,
    octree_resolution: octree,
    num_chunks: preset.num_chunks,
    octree_clamped: octree !== preset.octree_resolution,
  }
}

function statusBrief(status) {
  const online = Boolean(status && status.ok)
  const missing = online ? missingNodes(status, false) : []
  const device = (status && status.device) || null
  return {
    online,
    ready: online && !missing.length && Boolean(status.checkpoint_present),
    url: (status && status.url) || '',
    version: (status && status.version) || '',
    pytorch: (status && status.pytorch) || '',
    device: device ? device.name : '',
    device_label: device ? device.label : '',
    vram_total_mib: device ? mib(device.vram_total) : 0,
    vram_free_mib: device ? mib(device.vram_free) : 0,
    octree_max: octreeCeilFor(device),
    checkpoint_present: Boolean(status && status.checkpoint_present),
    checkpoint_name: CHECKPOINT.name,
    checkpoint_bytes: CHECKPOINT.bytes,
    bg_model: (status && status.bg_model) || '',
    models_dir: (status && status.models_dir) || '',
    missing_nodes: missing,
    tried: (status && status.tried) || [],
  }
}

function buildWorkflow(params) {
  const cutout = Boolean(params.cutout)
  const graph = {
    1: { class_type: 'LoadImage', inputs: { image: String(params.image), type: 'input' } },
    2: { class_type: 'CLIPVisionEncode', inputs: { clip_vision: ['3', 1], image: ['1', 0], crop: params.crop || 'center' } },
    3: { class_type: 'ImageOnlyCheckpointLoader', inputs: { ckpt_name: String(params.checkpoint || CHECKPOINT.name) } },
    4: { class_type: 'ModelSamplingAuraFlow', inputs: { model: ['3', 0], shift: 1 } },
    5: { class_type: 'EmptyLatentHunyuan3Dv2', inputs: { resolution: Number(params.resolution || 3072), batch_size: 1 } },
    6: { class_type: 'Hunyuan3Dv2Conditioning', inputs: { clip_vision_output: ['2', 0] } },
    7: {
      class_type: 'KSampler',
      inputs: {
        model: ['4', 0],
        positive: ['6', 0],
        negative: ['6', 1],
        latent_image: ['5', 0],
        seed: Number(params.seed),
        steps: Number(params.steps),
        cfg: Number(params.cfg),
        sampler_name: 'euler',
        scheduler: 'normal',
        denoise: 1,
      },
    },
    8: {
      class_type: 'VAEDecodeHunyuan3D',
      inputs: { samples: ['7', 0], vae: ['3', 2], num_chunks: Number(params.num_chunks), octree_resolution: Number(params.octree_resolution) },
    },
    9: { class_type: 'VoxelToMesh', inputs: { voxel: ['8', 0], algorithm: 'surface net', threshold: Number(params.threshold ?? 0.6) } },
    10: { class_type: 'SaveGLB', inputs: { mesh: ['9', 0], filename_prefix: String(params.filename_prefix) } },
  }
  if (cutout) {
    // O condicionador vê só RGB: sem o recorte, o fundo da foto entra na forma gerada.
    graph[11] = { class_type: 'LoadBackgroundRemovalModel', inputs: { bg_removal_name: String(params.bg_model) } }
    graph[12] = { class_type: 'RemoveBackground', inputs: { image: ['1', 0], bg_removal_model: ['11', 0] } }
    graph[13] = { class_type: 'GetImageSize', inputs: { image: ['1', 0] } }
    graph[14] = { class_type: 'EmptyImage', inputs: { width: ['13', 0], height: ['13', 1], batch_size: 1, color: 0xffffff } }
    graph[15] = {
      class_type: 'ImageCompositeMasked',
      inputs: { destination: ['14', 0], source: ['1', 0], x: 0, y: 0, resize_source: false, mask: ['12', 0] },
    }
    graph[2].inputs.image = ['15', 0]
  }
  return graph
}

function phaseForNode(graph, nodeId) {
  const type = graph && graph[nodeId] && graph[nodeId].class_type
  if (type === 'KSampler') return 'amostra'
  if (type === 'VAEDecodeHunyuan3D') return 'decodificação'
  if (type === 'VoxelToMesh') return 'malha'
  if (type === 'RemoveBackground') return 'recorte'
  if (type === 'SaveGLB') return 'glb'
  return String(type || 'executando')
}

function multipartBody(filePath, boundaryValue) {
  const buffer = fs.readFileSync(filePath)
  const name = path.basename(filePath)
  const dash = `--${boundaryValue}\r\n`
  const head = Buffer.from(
    `${dash}Content-Disposition: form-data; name="image"; filename="${name}"\r\n` +
      `Content-Type: ${contentTypeFor(name)}\r\n\r\n`,
    'utf8'
  )
  const tail = Buffer.from(
    `\r\n${dash}Content-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n` +
      `${dash}Content-Disposition: form-data; name="type"\r\n\r\ninput\r\n--${boundaryValue}--\r\n`,
    'utf8'
  )
  return Buffer.concat([head, buffer, tail])
}

function contentTypeFor(name) {
  const ext = path.extname(String(name)).toLowerCase()
  if (ext === '.png') return 'image/png'
  if (ext === '.webp') return 'image/webp'
  return 'image/jpeg'
}

async function uploadImage(baseUrl, filePath, options = {}) {
  const fetchImpl = options.fetchImpl || fetch
  const boundaryValue = `meshloom${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`
  let response
  try {
    response = await fetchImpl(`${baseUrl}/upload/image`, {
      method: 'POST',
      headers: { 'content-type': `multipart/form-data; boundary=${boundaryValue}` },
      body: multipartBody(filePath, boundaryValue),
      signal: options.signal,
    })
  } catch {
    throw new MeshError('MESH_BACKEND_OFFLINE', 'O ComfyUI parou de responder durante o envio da imagem.', 'Abra o ComfyUI Desktop e tente de novo.')
  }
  if (!response.ok) {
    throw new MeshError('MESH_IMAGE_REJECTED', `A imagem de referência não foi aceita pelo ComfyUI (HTTP ${response.status}).`, 'Anexe outro arquivo (PNG, JPEG ou WebP de até 6 MB).')
  }
  const data = await response.json().catch(() => ({}))
  return {
    name: String(data.name || path.basename(filePath)),
    subfolder: String(data.subfolder || ''),
    type: String(data.type || 'input'),
  }
}

async function submitWorkflow(baseUrl, graph, options = {}) {
  const fetchImpl = options.fetchImpl || fetch
  const clientId = `meshloom_${Date.now().toString(36)}`
  let response
  try {
    response = await fetchImpl(`${baseUrl}/prompt?clientId=${clientId}`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ prompt: graph, client_id: clientId }),
      signal: options.signal,
    })
  } catch {
    throw new MeshError('MESH_BACKEND_OFFLINE', 'O ComfyUI parou de responder ao enviar o trabalho.', 'Abra o ComfyUI Desktop e tente de novo.')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = firstPromptError(data)
    throw new MeshError(
      'MESH_JOB_REJECTED',
      `O ComfyUI recusou o trabalho${detail ? `: ${detail}` : '.'}`,
      'Reenvie com quality "draft"; se a mensagem citar um nó, o ComfyUI precisa de atualização.'
    )
  }
  const promptId = String((data && data.prompt_id) || '')
  if (!promptId) throw new MeshError('MESH_JOB_REJECTED', 'O ComfyUI aceitou o trabalho mas não devolveu o id.', 'Abra o ComfyUI Desktop e tente de novo.')
  return { promptId, clientId }
}

function firstPromptError(data) {
  const parts = []
  if (data && typeof data === 'object') {
    if (data.error && data.error.message) parts.push(String(data.error.message))
    for (const items of Object.values(data.node_errors || {})) {
      for (const item of Array.isArray(items) ? items : []) {
        if (item && item.message) parts.push(String(item.message))
      }
    }
  }
  return parts.join('; ').slice(0, 220)
}

async function interruptJob(baseUrl, promptId, fetchImpl) {
  try {
    await fetchImpl(`${baseUrl}/interrupt`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ prompt_id: promptId }),
      signal: AbortSignal.timeout(5000),
    })
  } catch {
    // sem servidor respondendo não há o que interromper
  }
}

// O /ws só alimenta a barra de progresso: o histórico é a fonte da verdade sobre o fim,
// porque mensagens perdidas entre o submit e a conexão não mudam o resultado no disco.
function openProgressSocket(baseUrl, promptId, graph, onProgress, options = {}) {
  const Impl = options.wsImpl || globalThis.WebSocket
  if (!Impl || !onProgress) return null
  const socket = new Impl(`${baseUrl.replace(/^http/, 'ws')}/ws?clientId=meshloom_${Math.random().toString(36).slice(2, 8)}`)
  let node = ''
  socket.onmessage = (event) => {
    let message
    try {
      message = JSON.parse(String(event.data))
    } catch {
      return
    }
    const data = message.data || {}
    if (data.prompt_id && data.prompt_id !== promptId) return
    if (message.type === 'executing' && data.node != null) node = phaseForNode(graph, String(data.node))
    if (message.type === 'progress') {
      onProgress({ phase: node || 'executando', value: Number(data.value) || 0, max: Number(data.max) || 0 })
    }
  }
  socket.onerror = () => socket.close()
  return socket
}

async function watchJob(baseUrl, promptId, graph, options = {}) {
  const fetchImpl = options.fetchImpl || fetch
  const pollMs = options.pollMs || 2000
  const timeoutMs = options.timeoutMs || 600000
  const startedAt = Date.now()
  const socket = openProgressSocket(baseUrl, promptId, graph, options.onProgress, options)
  try {
    for (;;) {
      if (options.signal && options.signal.aborted) {
        await interruptJob(baseUrl, promptId, fetchImpl)
        throw new MeshError('CANCELLED', 'Geração cancelada pelo usuário.', '')
      }
      if (Date.now() - startedAt > timeoutMs) {
        await interruptJob(baseUrl, promptId, fetchImpl)
        throw new MeshError(
          'MESH_TIMEOUT',
          `A geração passou de ${Math.max(1, Math.round(timeoutMs / 60000))} min e foi interrompida.`,
          'Reenvie com quality "draft" e libere a GPU de outros programas.'
        )
      }
      const history = await fetchJson(baseUrl, `/history/${encodeURIComponent(promptId)}`, fetchImpl, 10000)
      const entry = history && history[promptId]
      if (entry) {
        const status = entry.status || {}
        if (status.status_str === 'error') {
          throw new MeshError('MESH_JOB_FAILED', describeJobError(status), 'Reenvie com quality "draft"; se persistir, o log do ComfyUI traz o nó que falhou.')
        }
        if (status.completed || (entry.outputs && Object.keys(entry.outputs).length)) return entry
      }
      await new Promise((resolve) => setTimeout(resolve, pollMs))
    }
  } finally {
    if (socket) {
      try {
        socket.close()
      } catch {
        // já encerrado
      }
    }
  }
}

function describeJobError(status) {
  for (const message of Array.isArray(status && status.messages) ? status.messages : []) {
    if (message && message[0] === 'execution_error') {
      const detail = message[1] || {}
      return `O ComfyUI falhou no nó ${detail.node_id || '?'} (${detail.node_type || '?'}): ${String(detail.exception_message || 'sem detalhe').slice(0, 200)}.`
    }
  }
  return 'O ComfyUI terminou o trabalho com erro.'
}

function pickOutputFiles(outputs) {
  // SaveGLB devolve {"3d": [{filename, subfolder, type}]}.
  for (const nodeOutput of Object.values(outputs || {})) {
    for (const value of Object.values(nodeOutput || {})) {
      if (Array.isArray(value) && value.length && value.every((item) => item && typeof item.filename === 'string')) {
        return value
      }
    }
  }
  return []
}

async function downloadFile(baseUrl, file, destPath, options = {}) {
  const fetchImpl = options.fetchImpl || fetch
  const query = new URLSearchParams({
    filename: file.filename,
    subfolder: file.subfolder || '',
    type: file.type || 'output',
  })
  let response
  try {
    response = await fetchImpl(`${baseUrl}/view?${query.toString()}`, { signal: options.signal })
  } catch {
    throw new MeshError('MESH_OUTPUT_MISSING', 'Não foi possível baixar o GLB gerado.', 'Abra o ComfyUI e tente de novo.')
  }
  if (!response.ok) {
    throw new MeshError('MESH_OUTPUT_MISSING', `O ComfyUI não encontrou a saída gerada (HTTP ${response.status}).`, 'Tente de novo.')
  }
  const buffer = Buffer.from(await response.arrayBuffer())
  if (buffer.length < 20 || buffer.toString('ascii', 0, 4) !== 'glTF') {
    throw new MeshError('MESH_OUTPUT_INVALID', 'O arquivo devolvido pelo ComfyUI não é um GLB.', 'Rode o workflow uma vez no ComfyUI para ver o erro.')
  }
  fs.mkdirSync(path.dirname(destPath), { recursive: true })
  const tmp = `${destPath}.part`
  fs.writeFileSync(tmp, buffer)
  fs.renameSync(tmp, destPath)
  return { path: destPath, bytes: buffer.length }
}

function glbBounds(filePath) {
  // min/max dos acessores de POSITION no chunk JSON: é o que o importador do Blender
  // vai montar, medido no arquivo, então a escala em metros sai certa na primeira tentativa.
  const buffer = fs.readFileSync(filePath)
  if (buffer.length < 20 || buffer.toString('ascii', 0, 4) !== 'glTF') return null
  if (buffer.readUInt32LE(16) !== 0x4e4f534a) return null
  let document
  try {
    document = JSON.parse(buffer.toString('utf8', 20, 20 + buffer.readUInt32LE(12)))
  } catch {
    return null
  }
  const accessors = Array.isArray(document.accessors) ? document.accessors : []
  const min = [Infinity, Infinity, Infinity]
  const max = [-Infinity, -Infinity, -Infinity]
  let parts = 0
  let triangles = 0
  for (const mesh of Array.isArray(document.meshes) ? document.meshes : []) {
    for (const primitive of Array.isArray(mesh.primitives) ? mesh.primitives : []) {
      const position = accessors[primitive && primitive.attributes ? primitive.attributes.POSITION : -1]
      if (!position || !Array.isArray(position.min) || !Array.isArray(position.max)) continue
      parts += 1
      const counted = primitive.indices !== undefined ? accessors[primitive.indices] : position
      if (counted && Number.isFinite(counted.count)) triangles += Math.round(counted.count / 3)
      for (let axis = 0; axis < 3; axis += 1) {
        min[axis] = Math.min(min[axis], position.min[axis])
        max[axis] = Math.max(max[axis], position.max[axis])
      }
    }
  }
  if (!parts) return null
  const size = max.map((value, axis) => value - min[axis])
  return {
    min,
    max,
    size,
    center: max.map((value, axis) => (value + min[axis]) / 2),
    max_extent: Math.max(...size),
    parts,
    triangles,
  }
}

function humanBytes(value) {
  const bytes = Number(value) || 0
  if (bytes >= 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024 * 1024)).toFixed(2).replace('.', ',')} GB`
  return `${Math.round(bytes / 1024)} KB`
}

function generatedDir() {
  return path.join(process.env.MESHLOOM_STATE_DIR || path.join(os.homedir(), '.meshloom'), 'generated')
}

function safeName(value) {
  return String(value || '').replace(/[^\w.\-]+/g, '_').slice(0, 60) || 'Mesh'
}

async function ensureCheckpoint(options = {}) {
  const fetchImpl = options.fetchImpl || fetch
  const onProgress = typeof options.onProgress === 'function' ? options.onProgress : null
  const dir = String(options.dir || '')
  if (!dir) {
    throw new MeshError(
      'MESH_MODELS_DIR_UNKNOWN',
      'Não foi possível descobrir a pasta models do ComfyUI.',
      'Abra o ComfyUI Desktop uma vez; o Meshloom lê o caminho dele.'
    )
  }
  const target = path.join(dir, CHECKPOINT.name)
  if (fs.existsSync(target)) {
    const stat = fs.statSync(target)
    if (stat.isFile() && stat.size === CHECKPOINT.bytes) return { path: target, bytes: stat.size, downloaded: false }
  }
  const aborted = () => Boolean(options.signal && options.signal.aborted)
  fs.mkdirSync(dir, { recursive: true })
  const tmp = `${target}.part`
  let response
  try {
    response = await fetchImpl(CHECKPOINT.url, { headers: { 'User-Agent': 'Meshloom/0.1' }, signal: options.signal })
  } catch {
    if (aborted()) throw new MeshError('CANCELLED', 'Download do modelo cancelado.', 'Retome nos Ajustes quando quiser.')
    throw new MeshError(
      'MESH_WEIGHT_DOWNLOAD_FAILED',
      'Sem rede para baixar o modelo de foto→3D.',
      `Conecte a internet: o download é de uma vez, ${humanBytes(CHECKPOINT.bytes)}.`
    )
  }
  if (!response.ok) {
    throw new MeshError('MESH_WEIGHT_DOWNLOAD_FAILED', `O Hugging Face respondeu HTTP ${response.status} para o modelo.`, 'Tente de novo mais tarde.')
  }
  const declared = Number(response.headers.get('content-length')) || 0
  if (declared && declared !== CHECKPOINT.bytes) {
    throw new MeshError(
      'MESH_WEIGHT_SIZE_MISMATCH',
      `O arquivo no Hugging Face mudou: ${humanBytes(declared)} contra ${humanBytes(CHECKPOINT.bytes)} esperados.`,
      'Atualize CHECKPOINT.bytes em app/electron/meshgen.cjs para o tamanho novo.'
    )
  }
  // Escrita assíncrona: o download roda no processo principal, que também carrega o
  // espelho do viewport. writeSync de vários gigabytes em pedacinhos travaria a janela inteira.
  const handle = await fs.promises.open(tmp, 'w')
  let received = 0
  let reported = 0
  try {
    for await (const chunk of response.body) {
      const buffer = Buffer.from(chunk)
      await handle.write(buffer)
      received += buffer.length
      if (onProgress && received - reported >= PROGRESS_STEP_BYTES) {
        reported = received
        onProgress({ phase: 'peso', value: received, max: CHECKPOINT.bytes })
      }
    }
  } catch {
    await handle.close()
    fs.rmSync(tmp, { force: true })
    if (aborted()) throw new MeshError('CANCELLED', 'Download do modelo cancelado.', 'Retome nos Ajustes quando quiser.')
    throw new MeshError('MESH_WEIGHT_DOWNLOAD_FAILED', 'O download do modelo caiu no meio.', 'Tente de novo: ele recomeça do zero.')
  }
  await handle.close()
  if (onProgress) onProgress({ phase: 'peso', value: received, max: CHECKPOINT.bytes })
  if (received !== CHECKPOINT.bytes) {
    fs.rmSync(tmp, { force: true })
    throw new MeshError('MESH_WEIGHT_DOWNLOAD_FAILED', `Download incompleto: ${humanBytes(received)} de ${humanBytes(CHECKPOINT.bytes)}.`, 'Tente de novo com a conexão estável.')
  }
  await fs.promises.rename(tmp, target)
  return { path: target, bytes: received, downloaded: true }
}

function resolveImageArg(args, references) {
  const list = Array.isArray(references) ? references : []
  const raw = String(args.image || '').trim()
  // O modelo escreve português com acento: "última" é o mesmo pedido que "ultima".
  const alias = raw.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
  if (!alias || /^(ultima|ultimo|last|anexada|referencia)$/.test(alias)) {
    const last = list.length ? list[list.length - 1] : null
    const lastPath = last ? (last.path || last) : ''
    if (!lastPath) {
      throw new MeshError(
        'MESH_IMAGE_REQUIRED',
        'Nenhuma foto anexada nesta conversa para gerar o modelo.',
        'Peça a imagem de referência ao usuário; sem foto, monte com add_body, add_face e add_hair.'
      )
    }
    return String(lastPath)
  }
  const match = list.find((item) => (item && item.path ? item.path : item) === raw)
  return String(match ? (match.path || match) : raw)
}

function seedFrom(value) {
  if (value === undefined || value === null || value === '') return Math.floor(Math.random() * 2 ** 31)
  const number = Number(value)
  if (!Number.isFinite(number)) {
    throw new MeshError('INVALID_PARAM', `seed inválido: ${value}.`, 'Use um inteiro entre 0 e 2147483647, ou omita seed.')
  }
  return Math.abs(Math.round(number)) % 2 ** 31
}

function locationFrom(value) {
  if (value === undefined || value === null || value === '') return [0, 0, 0]
  if (!Array.isArray(value) || value.length !== 3 || !value.every((item) => Number.isFinite(Number(item)))) {
    throw new MeshError('INVALID_PARAM', 'location_m precisa ser [x, y, z] em metros.', 'Ex.: [0, 0, 0] para o centro da cena.')
  }
  return value.map(Number)
}

async function generate(options = {}) {
  const fetchImpl = options.fetchImpl || fetch
  const status = options.status || (await discover({ config: options.config, fetchImpl }))
  if (!status || !status.ok) {
    throw new MeshError(
      'MESH_BACKEND_OFFLINE',
      `Nenhum ComfyUI respondendo (tentados: ${status && status.tried ? status.tried.join(', ') : 'localhost'}).`,
      'Abra o ComfyUI Desktop — é o motor de foto→3D. Sem ele, monte com add_body, add_face e add_hair.'
    )
  }
  const cutout = Boolean(options.cutout)
  if (cutout && !status.bg_model) {
    throw new MeshError(
      'MESH_CUTOUT_UNAVAILABLE',
      'O ComfyUI não tem modelo de remoção de fundo em models/background_removal.',
      'Reenvie sem remove_background (a foto precisa ter fundo claro) ou instale um BiRefNet no ComfyUI.'
    )
  }
  const missing = missingNodes(status, cutout)
  if (missing.length) {
    throw new MeshError(
      'MESH_BACKEND_UNSUPPORTED',
      `O ComfyUI ${status.version || '?'} não tem os nós de 3D necessários: ${missing.join(', ')}.`,
      'Atualize o ComfyUI Desktop (0.22 ou mais novo) e tente de novo.'
    )
  }
  if (!status.checkpoint_present) {
    throw new MeshError(
      'MESH_WEIGHTS_MISSING',
      `O checkpoint ${CHECKPOINT.name} não aparece em models/checkpoints do ComfyUI.`,
      `Baixe o modelo de foto→3D (${humanBytes(CHECKPOINT.bytes)}) nas configurações do Meshloom e tente de novo.`
    )
  }
  if (!fs.existsSync(options.image)) {
    throw new MeshError('MESH_IMAGE_NOT_FOUND', `A imagem de referência não existe: ${options.image}.`, 'Anexe a foto de novo e use o caminho que o Meshloom devolveu.')
  }

  const onProgress = typeof options.onProgress === 'function' ? options.onProgress : null
  const tuning = clampQuality(options.quality, status.device, options.steps)
  const startedAt = Date.now()
  if (onProgress) {
    onProgress({
      phase: 'envio',
      value: 0,
      max: 1,
      device: status.device ? status.device.name : '',
      vram_free_mib: status.device ? mib(status.device.vram_free) : 0,
    })
  }
  const uploaded = await uploadImage(status.url, options.image, { fetchImpl, signal: options.signal })
  const graph = buildWorkflow({
    image: uploaded.name,
    filename_prefix: `mesh/Meshloom_${safeName(options.name)}`,
    cutout,
    bg_model: status.bg_model,
    seed: options.seed,
    threshold: options.threshold,
    ...tuning,
  })
  const { promptId } = await submitWorkflow(status.url, graph, { fetchImpl, signal: options.signal })
  const entry = await watchJob(status.url, promptId, graph, {
    fetchImpl,
    wsImpl: options.wsImpl,
    onProgress,
    signal: options.signal,
    timeoutMs: options.timeoutMs,
    pollMs: options.pollMs,
  })
  const files = pickOutputFiles(entry.outputs)
  if (!files.length) {
    throw new MeshError('MESH_OUTPUT_MISSING', 'O ComfyUI terminou o trabalho sem devolver um GLB.', 'Rode o workflow uma vez no ComfyUI para ver o erro.')
  }
  const dest = path.join(generatedDir(), `${safeName(options.name)}_${Date.now().toString(36)}.glb`)
  const saved = await downloadFile(status.url, files[0], dest, { fetchImpl, signal: options.signal })
  return {
    path: saved.path,
    bytes: saved.bytes,
    prompt_id: promptId,
    output_name: files[0].filename,
    source_image: options.image,
    checkpoint: CHECKPOINT.name,
    comfyui_version: status.version,
    pytorch: status.pytorch,
    device: status.device ? status.device.name : '',
    device_label: status.device ? status.device.label : '',
    vram_total_mib: status.device ? mib(status.device.vram_total) : 0,
    vram_free_mib: status.device ? mib(status.device.vram_free) : 0,
    quality: QUALITY[options.quality] ? options.quality : 'standard',
    octree_resolution: tuning.octree_resolution,
    octree_clamped: tuning.octree_clamped,
    num_chunks: tuning.num_chunks,
    steps: tuning.steps,
    cfg: tuning.cfg,
    seed: Number(options.seed),
    cutout,
    bounds: glbBounds(saved.path),
    ms: Date.now() - startedAt,
  }
}

async function runMeshTool(name, args, options = {}) {
  const params = args || {}
  try {
    if (name !== 'generate_mesh') throw new MeshError('UNSUPPORTED', `Tool de 3D desconhecida: ${name}.`)
    const meshName = String(params.name || '').trim()
    if (!NAME_PATTERN.test(meshName)) {
      throw new MeshError('INVALID_PARAM', `name "${meshName}" fora do padrão SN_<Nome>.`, 'Ex.: {"name": "SN_Cadeira"}.')
    }
    const quality = params.quality ? String(params.quality) : 'standard'
    if (!QUALITY[quality]) {
      throw new MeshError('INVALID_PARAM', `quality inválida: ${quality}.`, 'Use "draft", "standard" ou "high".')
    }
    const sizeM = params.size_m === undefined || params.size_m === null ? 1 : Number(params.size_m)
    if (!Number.isFinite(sizeM) || sizeM <= 0 || sizeM > 50) {
      throw new MeshError('INVALID_PARAM', 'size_m fora de 0–50 metros.', 'Informe o maior lado desejado em metros, ex.: 1,8 para uma pessoa.')
    }
    const location = locationFrom(params.location_m)
    const result = await generate({
      image: resolveImageArg(params, options.references),
      name: meshName,
      quality,
      cutout: Boolean(params.remove_background),
      seed: seedFrom(params.seed),
      steps: params.steps,
      config: options.config,
      status: options.status,
      fetchImpl: options.fetchImpl,
      wsImpl: options.wsImpl,
      onProgress: options.onProgress,
      signal: options.signal,
      timeoutMs: options.timeoutMs,
      pollMs: options.pollMs,
    })

    const scale = result.bounds && result.bounds.max_extent > 0 ? sizeM / result.bounds.max_extent : 1
    if (typeof options.callBlender !== 'function') {
      return {
        ok: true,
        summary: `Modelo gerado em ${result.path} (${humanBytes(result.bytes)}, ${Math.round(result.ms / 1000)} s no ${result.device || 'ComfyUI'}), sem Blender conectado para importar.`,
        data: { ...result, name: meshName, size_m: sizeM, scale_applied: scale, imported: false },
      }
    }
    const imported = await options.callBlender('import_model', { path: result.path, name: meshName, location_m: location, scale })
    const data = { ...result, name: meshName, size_m: sizeM, scale_applied: scale, imported: true, import: imported }
    if (!imported || !imported.ok) {
      const failure = (imported && imported.error && imported.error.message) || 'sem resposta do Blender'
      const heavy = imported && imported.error && imported.error.code === 'MODEL_TOO_HEAVY'
      return {
        ok: false,
        error: {
          code: 'MESH_IMPORT_FAILED',
          message: `O GLB foi gerado (${result.path}) mas não entrou na cena: ${failure}`,
          hint: heavy
            ? `A malha tem ${result.bounds ? result.bounds.triangles : '?'} tris, acima do orçamento do viewport ao vivo; reenvie generate_mesh com quality "draft" (octree menor) em vez de repetir import_model.`
            : `Chame import_model {"path": ${JSON.stringify(result.path)}, "name": "${meshName}", "location_m": [${location.join(', ')}], "scale": ${scale.toFixed(4)}}.`,
        },
        data,
      }
    }
    return { ok: true, summary: summarize(data), data, changed: imported.changed, sceneRev: imported.sceneRev }
  } catch (error) {
    return {
      ok: false,
      error: {
        code: (error && error.code) || 'MESH_ERROR',
        message: String((error && error.message) || error),
        hint: (error && error.hint) || '',
      },
    }
  }
}

function meters(value) {
  return value.toFixed(2).replace('.', ',')
}

function summarize(data) {
  const bounds = data.bounds
  const dims = bounds ? `${bounds.size.map((value) => meters(value * data.scale_applied)).join(' × ')} m` : 'dimensões não lidas no GLB'
  const tris = bounds ? `~${bounds.triangles} tris` : 'tris não contados'
  return (
    `Foto → 3D: ${data.name} importado em ${data.path} ` +
    `(${humanBytes(data.bytes)}, ${dims}, ${tris}, ${Math.round(data.ms / 1000)} s na ${data.device || data.device_label || 'GPU'}, ` +
    `quality ${data.quality}, octree ${data.octree_resolution}, ${data.cutout ? 'fundo removido' : 'fundo preservado'}). ` +
    'Confira contra a referência com capture_viewport; ajuste posição com set_transform e cor com create_material.'
  )
}

module.exports = {
  CHECKPOINT,
  CORE_NODES,
  CUTOUT_NODES,
  QUALITY,
  OCTREE_BY_VRAM_GIB,
  MeshError,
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
  __resetDiscovery: () => {
    discoveryCache = null
    discoveryPending = null
  },
}
