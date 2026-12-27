const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const crypto = require('node:crypto')
const { tokenizeQuery, humanTerms, scoreAsset } = require('./textures.cjs')

const CATALOG_URL = 'https://api.polyhaven.com/assets?t=models'
const FILES_URL = 'https://api.polyhaven.com/files/'
const ALLOWED_HOSTS = ['dl.polyhaven.org', 'cdn.polyhaven.org', 'api.polyhaven.com']
const SIZES = new Set(['1k', '2k'])
const CATALOG_TTL_MS = 10 * 60 * 1000
const MAX_TOTAL_BYTES = 80 * 1024 * 1024
const MAX_FILE_BYTES = 40 * 1024 * 1024

class ModelError extends Error {
  constructor(code, message, hint = '') {
    super(message)
    this.code = code
    this.hint = hint
  }
}

function normalizeText(value) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
}

function dimensionsMeters(dimensions) {
  if (!Array.isArray(dimensions) || dimensions.length !== 3) return null
  const values = dimensions.map((value) => Number(value))
  if (!values.every((value) => Number.isFinite(value) && value > 0)) return null
  return values.map((value) => Math.round((value / 1000) * 1000) / 1000)
}

function rankModels(assets, query, limit = 5) {
  const tokens = tokenizeQuery(query)
  if (humanTerms(tokens).length) return []
  const scored = []
  for (const [id, asset] of Object.entries(assets || {})) {
    const name = String((asset && asset.name) || id)
    const score = tokens.length ? scoreAsset(tokens, id, asset) : 1
    if (score <= 0) continue
    scored.push({
      score,
      downloads: Number(asset.download_count) || 0,
      id,
      name,
      categories: (asset && asset.categories) || [],
      tags: ((asset && asset.tags) || []).slice(0, 8),
      polycount: Number(asset.polycount) || 0,
      dimensions_m: dimensionsMeters(asset.dimensions),
      thumbnail_url: (asset && asset.thumbnail_url) || '',
    })
  }
  scored.sort((a, b) => b.score - a.score || b.downloads - a.downloads)
  return scored.slice(0, limit).map(({ score, ...rest }) => rest)
}

function defaultModelDir() {
  return path.join(
    process.env.MESHLOOM_STATE_DIR || path.join(os.homedir(), '.meshloom'),
    'models'
  )
}

function assertAllowedUrl(url, label) {
  let parsed
  try {
    parsed = new URL(String(url || ''))
  } catch {
    throw new ModelError('MODEL_DOWNLOAD_FAILED', `URL inválida para ${label}.`, 'Tente outro modelo.')
  }
  if (!ALLOWED_HOSTS.includes(parsed.hostname)) {
    throw new ModelError(
      'MODEL_DOWNLOAD_FAILED',
      `Host não permitido para ${label}: ${parsed.hostname}.`,
      'Use apenas modelos CC0 do catálogo Poly Haven.'
    )
  }
  return parsed
}

function safeRelative(rel) {
  const clean = String(rel || '').replace(/\\/g, '/').trim()
  if (!clean || clean.startsWith('/') || /^[A-Za-z]:/.test(clean) || clean.includes('\0')) {
    throw new ModelError('MODEL_DOWNLOAD_FAILED', `Caminho inválido no pacote: ${rel}.`, 'O pacote do modelo veio malformado; tente outro.')
  }
  const parts = clean.split('/')
  if (parts.some((part) => !part || part === '.' || part === '..')) {
    throw new ModelError('MODEL_DOWNLOAD_FAILED', `Caminho suspeito no pacote: ${rel}.`, 'O pacote do modelo veio malformado; tente outro.')
  }
  return parts.join('/')
}

function pickGltf(files, size = '1k') {
  const group = files && files.gltf && files.gltf[size]
  if (!group) {
    throw new ModelError(
      'MODEL_NOT_FOUND',
      `O modelo não oferece glTF em ${size}.`,
      'Use size "1k" ou tente outro modelo de find_model.'
    )
  }
  const main = group.gltf
  if (!main || typeof main.url !== 'string') {
    throw new ModelError('MODEL_NOT_FOUND', 'O catálogo não listou o arquivo glTF.', 'Tente outro modelo.')
  }
  assertAllowedUrl(main.url, 'glTF')
  const includes = []
  const rawIncludes = main.include && typeof main.include === 'object' ? main.include : {}
  for (const [rel, entry] of Object.entries(rawIncludes)) {
    if (!entry || typeof entry.url !== 'string') {
      throw new ModelError('MODEL_DOWNLOAD_FAILED', `Arquivo auxiliar sem URL: ${rel}.`, 'Tente outro modelo.')
    }
    assertAllowedUrl(entry.url, rel)
    includes.push({
      rel: safeRelative(rel),
      url: entry.url,
      md5: typeof entry.md5 === 'string' ? entry.md5 : '',
      size: Number(entry.size) || 0,
    })
  }
  const totalBytes = (Number(main.size) || 0) + includes.reduce((sum, item) => sum + item.size, 0)
  if (totalBytes > MAX_TOTAL_BYTES) {
    throw new ModelError(
      'MODEL_DOWNLOAD_FAILED',
      `Modelo grande demais (${Math.round(totalBytes / 1048576)} MB).`,
      'Use size "1k" ou escolha um modelo mais leve.'
    )
  }
  return {
    url: main.url,
    md5: typeof main.md5 === 'string' ? main.md5 : '',
    size: Number(main.size) || 0,
    includes,
    totalBytes,
  }
}

function checkGltfReferences(gltfPath, allowFiles) {
  let document
  try {
    document = JSON.parse(fs.readFileSync(gltfPath, 'utf8'))
  } catch (error) {
    throw new ModelError(
      'MODEL_DOWNLOAD_FAILED',
      'O glTF baixado não é JSON válido.',
      'Tente baixar de novo; se persistir, escolha outro modelo.'
    )
  }
  const referenced = []
  for (const list of [document.buffers, document.images]) {
    for (const entry of Array.isArray(list) ? list : []) {
      const uri = entry && typeof entry.uri === 'string' ? entry.uri : ''
      if (!uri || uri.startsWith('data:')) continue
      if (/^[a-z]+:\/\//i.test(uri)) {
        throw new ModelError(
          'MODEL_DOWNLOAD_FAILED',
          'O glTF aponta para arquivos externos via URL.',
          'Tente outro modelo.'
        )
      }
      let decoded
      try {
        decoded = decodeURIComponent(uri.replace(/\\/g, '/'))
      } catch {
        decoded = uri
      }
      const rel = safeRelative(decoded)
      if (!allowFiles.has(rel)) {
        throw new ModelError(
          'MODEL_INCOMPLETE',
          `O glTF referencia ${rel}, que não veio no pacote.`,
          'Tente baixar de novo; se persistir, escolha outro modelo.'
        )
      }
      referenced.push(rel)
    }
  }
  return { buffers: referenced, generator: String((document.asset && document.asset.generator) || '') }
}

let catalogCache = null

async function loadCatalog(fetchImpl, timeoutMs = 20000) {
  if (catalogCache && Date.now() - catalogCache.at < CATALOG_TTL_MS) {
    return catalogCache.data
  }
  let response
  try {
    response = await fetchImpl(CATALOG_URL, {
      headers: { 'User-Agent': 'Meshloom/0.1' },
      signal: AbortSignal.timeout(timeoutMs),
    })
  } catch (error) {
    throw new ModelError(
      'MODEL_SEARCH_FAILED',
      'Não foi possível consultar o catálogo de modelos (rede).',
      'Sem rede, monte com primitivas; diga isso em uma frase.'
    )
  }
  if (!response.ok) {
    throw new ModelError(
      'MODEL_SEARCH_FAILED',
      `Catálogo de modelos respondeu HTTP ${response.status}.`,
      'Tente de novo ou monte com primitivas.'
    )
  }
  const data = await response.json()
  catalogCache = { at: Date.now(), data }
  return data
}

async function searchModels(query, options = {}) {
  const limit = Math.min(8, Math.max(1, Number(options.limit) || 5))
  const catalog = options.catalog || (await loadCatalog(options.fetchImpl || fetch))
  return rankModels(catalog, query, limit)
}

async function downloadModel(options = {}) {
  const {
    id,
    size = '1k',
    dir = defaultModelDir(),
    fetchImpl = fetch,
    timeoutMs = 60000,
    files,
    catalog,
  } = options
  if (!/^[A-Za-z0-9_-]{2,80}$/.test(String(id || ''))) {
    throw new ModelError(
      'INVALID_PARAM',
      'id de modelo inválido.',
      'Use o id exato devolvido por find_model, ex.: {"id": "WoodenChair_01"}.'
    )
  }
  if (!SIZES.has(size)) {
    throw new ModelError('INVALID_PARAM', `size inválido: ${size}.`, 'Use "1k" ou "2k".')
  }
  let manifest = files
  if (!manifest) {
    let response
    try {
      response = await fetchImpl(FILES_URL + encodeURIComponent(id), {
        signal: AbortSignal.timeout(timeoutMs),
      })
    } catch (error) {
      throw new ModelError(
        'MODEL_DOWNLOAD_FAILED',
        `Falha de rede ao consultar os arquivos de ${id}.`,
        'Tente de novo ou monte com primitivas.'
      )
    }
    if (response.status === 404) {
      throw new ModelError(
        'MODEL_NOT_FOUND',
        `Modelo ${id} não existe no catálogo.`,
        'Chame find_model de novo e use um id da lista.'
      )
    }
    if (!response.ok) {
      throw new ModelError(
        'MODEL_DOWNLOAD_FAILED',
        `Catálogo respondeu HTTP ${response.status} para ${id}.`,
        'Tente de novo ou monte com primitivas.'
      )
    }
    manifest = await response.json()
  }
  const picked = pickGltf(manifest, size)
  const mainName = safeRelative(path.posix.basename(new URL(picked.url).pathname))
  const entries = [
    { rel: mainName, url: picked.url, md5: picked.md5, size: picked.size },
    ...picked.includes,
  ]
  for (const entry of entries) {
    if (entry.size > MAX_FILE_BYTES) {
      throw new ModelError(
        'MODEL_DOWNLOAD_FAILED',
        `Arquivo ${entry.rel} grande demais (${Math.round(entry.size / 1048576)} MB).`,
        'Use size "1k" ou escolha outro modelo.'
      )
    }
  }
  fs.mkdirSync(dir, { recursive: true })
  const finalDir = path.join(dir, `${id}_${size}`)
  const tmpDir = path.join(dir, `.tmp-${id}-${crypto.randomBytes(4).toString('hex')}`)
  fs.mkdirSync(tmpDir, { recursive: true })
  const downloaded = []
  let totalBytes = 0
  try {
    for (const entry of entries) {
      let response
      try {
        response = await fetchImpl(entry.url, { signal: AbortSignal.timeout(timeoutMs) })
      } catch (error) {
        throw new ModelError(
          'MODEL_DOWNLOAD_FAILED',
          `Falha de rede ao baixar ${entry.rel}.`,
          'Tente de novo.'
        )
      }
      if (!response.ok) {
        throw new ModelError(
          'MODEL_DOWNLOAD_FAILED',
          `Download de ${entry.rel} respondeu HTTP ${response.status}.`,
          'Tente de novo.'
        )
      }
      const buffer = Buffer.from(await response.arrayBuffer())
      if (!buffer.length) {
        throw new ModelError('MODEL_DOWNLOAD_FAILED', `Arquivo vazio: ${entry.rel}.`, 'Tente de novo.')
      }
      if (buffer.length > MAX_FILE_BYTES) {
        throw new ModelError(
          'MODEL_DOWNLOAD_FAILED',
          `Arquivo ${entry.rel} grande demais (${Math.round(buffer.length / 1048576)} MB).`,
          'Use size "1k".'
        )
      }
      const md5 = crypto.createHash('md5').update(buffer).digest('hex')
      if (entry.md5 && entry.md5 !== md5) {
        throw new ModelError(
          'MODEL_DOWNLOAD_FAILED',
          `Arquivo corrompido (md5 não confere): ${entry.rel}.`,
          'Tente de novo.'
        )
      }
      const target = path.join(tmpDir, entry.rel)
      fs.mkdirSync(path.dirname(target), { recursive: true })
      fs.writeFileSync(target, buffer)
      totalBytes += buffer.length
      downloaded.push(entry.rel)
    }
    const gltfPath = path.join(tmpDir, mainName)
    const references = checkGltfReferences(gltfPath, new Set(entries.map((entry) => entry.rel)))
    fs.rmSync(finalDir, { recursive: true, force: true })
    fs.renameSync(tmpDir, finalDir)
    const finalPath = path.join(finalDir, mainName)
    if (!fs.existsSync(finalPath)) {
      throw new ModelError('MODEL_INCOMPLETE', 'O glTF não foi gravado no destino.', 'Tente de novo.')
    }
    let asset = options.asset || null
    if (!asset && catalog && catalog[id]) asset = catalog[id]
    return {
      id,
      size,
      path: finalPath,
      dir: finalDir,
      bytes: totalBytes,
      files: downloaded,
      buffers: references.buffers,
      name: (asset && asset.name) || id,
      polycount: Number((asset && asset.polycount) || 0),
      dimensions_m: dimensionsMeters(asset && asset.dimensions),
      license: 'CC0',
      source: 'Poly Haven',
    }
  } catch (error) {
    fs.rmSync(tmpDir, { recursive: true, force: true })
    throw error
  }
}

async function runModelTool(name, args, options = {}) {
  const params = args || {}
  try {
    if (name === 'find_model') {
      const query = String(params.query || '').trim()
      if (!query || query.length > 80) {
        throw new ModelError(
          'INVALID_PARAM',
          'query precisa ter de 1 a 80 caracteres.',
          'Ex.: {"query": "cadeira de madeira"}.'
        )
      }
      const human = humanTerms(tokenizeQuery(query))
      if (human.length) {
        throw new ModelError(
          'CATALOG_HAS_NO_HUMAN_ASSET',
          `Nenhum asset humano no catálogo (Poly Haven) para "${query}" (termo: ${human.join(', ')}).`,
          'Não importe animal, pedra ou móvel no lugar de gente: pessoa realista é add_human (já vem com rosto, cabelo, roupa e esqueleto); boneco estilizado é add_body com add_hair. Não monte pessoa com primitivas soltas.'
        )
      }
      const results = await searchModels(query, {
        limit: params.limit,
        fetchImpl: options.fetchImpl,
        catalog: options.catalog,
      })
      if (!results.length) {
        throw new ModelError(
          'MODEL_NOT_FOUND',
          `Nenhum modelo encontrado para "${query}".`,
          'Tente um termo mais amplo ou em inglês (chair, table, lamp) e chame find_model de novo; sem resultado, monte com primitivas.'
        )
      }
      const first = results[0]
      const dims = first.dimensions_m
        ? first.dimensions_m.map((value) => String(value).replace('.', ',')).join(' × ') + ' m'
        : 'dimensões não informadas'
      return {
        ok: true,
        summary:
          `${results.length} modelo(s) CC0 (Poly Haven) para "${query}": ` +
          results.map((item) => item.id).join(', ') +
          `. Ex.: ${first.id} — ${first.polycount} tris, ${dims}. ` +
          `Baixe com download_model {"id": "${first.id}", "size": "1k"} e importe com import_model.`,
        data: { query, results },
      }
    }
    if (name === 'download_model') {
      const id = String(params.id || '').trim()
      if (!/^[A-Za-z0-9_-]{2,80}$/.test(id)) {
        throw new ModelError(
          'INVALID_PARAM',
          'id inválido.',
          'Use o id exato devolvido por find_model, ex.: {"id": "WoodenChair_01"}.'
        )
      }
      const size = params.size ? String(params.size) : '1k'
      if (!SIZES.has(size)) {
        throw new ModelError('INVALID_PARAM', `size inválido: ${size}.`, 'Use "1k" ou "2k".')
      }
      let catalog = options.catalog || null
      if (!catalog) {
        try {
          catalog = await loadCatalog(options.fetchImpl || fetch)
        } catch {
          catalog = null
        }
      }
      const result = await downloadModel({
        id,
        size,
        dir: options.dir,
        fetchImpl: options.fetchImpl,
        catalog,
      })
      const dims = result.dimensions_m
        ? result.dimensions_m.map((value) => String(value).replace('.', ',')).join(' × ') + ' m'
        : 'dimensões não informadas'
      return {
        ok: true,
        summary:
          `${result.name} (${result.id}, CC0 Poly Haven) baixado: ${result.path} ` +
          `(${Math.round(result.bytes / 1024)} KB, ${result.files.length} arquivo(s), ${result.polycount} tris, ${dims}). ` +
          `Agora: import_model {"path": ${JSON.stringify(result.path)}, "name": "SN_<Nome>"}.`,
        data: result,
      }
    }
    throw new ModelError('UNSUPPORTED', `Tool de modelo desconhecida: ${name}.`)
  } catch (error) {
    return {
      ok: false,
      error: {
        code: (error && error.code) || 'MODEL_ERROR',
        message: String((error && error.message) || error),
        hint: (error && error.hint) || '',
      },
    }
  }
}

module.exports = {
  ModelError,
  rankModels,
  pickGltf,
  dimensionsMeters,
  searchModels,
  downloadModel,
  runModelTool,
  defaultModelDir,
  __resetCatalogCache: () => {
    catalogCache = null
  },
}
