const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const crypto = require('node:crypto')

const CATALOG_URL = 'https://api.polyhaven.com/assets?t=textures'
const FILES_URL = 'https://api.polyhaven.com/files/'
const ALLOWED_HOSTS = ['dl.polyhaven.org', 'cdn.polyhaven.com', 'api.polyhaven.com']
const MAX_BYTES = 20 * 1024 * 1024
const MIN_BYTES = 1024
const CATALOG_TTL_MS = 10 * 60 * 1000
const SIZES = new Set(['1k', '2k'])

const PT_EN = {
  madeira: 'wood',
  carvalho: 'oak',
  nogueira: 'walnut',
  pinho: 'pine',
  tecido: 'fabric',
  linho: 'linen',
  algodao: 'cotton',
  couro: 'leather',
  pedra: 'stone',
  marmore: 'marble',
  granito: 'granite',
  concreto: 'concrete',
  cimento: 'concrete',
  tijolo: 'brick',
  telha: 'roof',
  azulejo: 'tile',
  piso: 'floor',
  chao: 'floor',
  metal: 'metal',
  ferro: 'iron',
  aco: 'steel',
  cobre: 'copper',
  ouro: 'gold',
  grama: 'grass',
  terra: 'dirt',
  areia: 'sand',
  neve: 'snow',
  rocha: 'rock',
  pedregulho: 'gravel',
  asfalto: 'asphalt',
  tapete: 'carpet',
  plastico: 'plastic',
  pintado: 'painted',
  escuro: 'dark',
  escura: 'dark',
  claro: 'light',
  clara: 'light',
  velho: 'old',
  velha: 'old',
  gasto: 'worn',
  gasta: 'worn',
  rustico: 'rustic',
  rustica: 'rustic',
  cadeira: 'chair',
  cadeirao: 'armchair',
  poltrona: 'armchair',
  sofa: 'sofa',
  mesa: 'table',
  mesinha: 'table',
  escrivaninha: 'desk',
  bancada: 'bench',
  banco: 'stool',
  carro: 'car',
  veiculo: 'vehicle',
  roda: 'wheel',
  luminaria: 'lamp',
  abajur: 'lamp',
  vaso: 'vase',
  planta: 'plant',
  estante: 'shelf',
  prateleira: 'shelf',
  armario: 'cabinet',
  gaveta: 'drawer',
  cama: 'bed',
  espelho: 'mirror',
  quadro: 'painting',
  relogio: 'clock',
  garrafa: 'bottle',
  caneca: 'mug',
  xicara: 'cup',
  prato: 'plate',
  tigela: 'bowl',
  panela: 'pot',
  caixa: 'box',
  cesta: 'basket',
  ferramenta: 'tool',
  martelo: 'hammer',
  chave: 'wrench',
  faca: 'knife',
  colher: 'spoon',
  escultura: 'sculpture',
  estatua: 'statue',
  tronco: 'log',
  pele: 'skin',
  cabelo: 'hair',
  rosto: 'face',
  cabeca: 'head',
  olho: 'eye',
  olhos: 'eyes',
  boca: 'mouth',
  nariz: 'nose',
  mao: 'hand',
  maos: 'hands',
  dedo: 'finger',
  perna: 'leg',
  braco: 'arm',
  ombro: 'shoulder',
  coluna: 'spine',
  osso: 'bone',
  musculo: 'muscle',
  dente: 'tooth',
  leao: 'lion',
  cavalo: 'horse',
  cachorro: 'dog',
  gato: 'cat',
  passaro: 'bird',
  peixe: 'fish',
  urso: 'bear',
  porco: 'pig',
  ovelha: 'sheep',
  vaca: 'cow',
}

// Termos que só fazem sentido para um assunto humano. O catálogo Poly Haven tem
// 521 modelos e zero deles humano, então uma busca por um desses termos não deve
// devolver "um asset parecido": devolve nada, com o caminho procedural.
const HUMAN_TERMS = new Set([
  'pele',
  'skin',
  'cabelo',
  'hair',
  'humano',
  'humana',
  'human',
  'humanoid',
  'pessoa',
  'person',
  'personagem',
  'character',
  'rosto',
  'face',
  'facial',
  'mulher',
  'homem',
  'woman',
  'women',
  'male',
  'female',
  'menina',
  'menino',
  'crianca',
  'child',
  'bebe',
  'baby',
  'anatomia',
  'anatomy',
])

const STOPWORDS = new Set([
  'de',
  'da',
  'do',
  'das',
  'dos',
  'the',
  'a',
  'o',
  'e',
  'com',
  'para',
  'um',
  'uma',
  'textura',
  'texture',
  'material',
  'real',
  'foto',
  'photo',
  'pbr',
  'seamless',
])

class TextureError extends Error {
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

function tokenizeQuery(query) {
  const tokens = normalizeText(query)
    .split(/[^a-z0-9]+/)
    .filter((token) => token.length >= 2 && !STOPWORDS.has(token))
    .map((token) => PT_EN[token] || token)
  return [...new Set(tokens)].slice(0, 8)
}

function humanTerms(tokens) {
  return (tokens || []).filter((token) => HUMAN_TERMS.has(token))
}

function wordsOf(value) {
  return normalizeText(
    String(value || '')
      // O catálogo mistura snake_case e CamelCase: "WoodenChair_01" são duas
      // palavras, e sem cortar aqui a busca perderia metade dos ids.
      .replace(/([a-z])([A-Z])/g, '$1 $2')
      .replace(/([A-Za-z])(\d)/g, '$1 $2')
      .replace(/_/g, ' ')
  )
    .split(/[^a-z0-9]+/)
    .filter(Boolean)
}

function stem(word) {
  return word.length > 3 && word.endsWith('s') ? word.slice(0, -1) : word
}

// Casa por palavra, nunca por substring: "pele" não entra em "sapele" (madeira) e
// "hair" não entra em "chair" (poltrona). 2 = mesma palavra, 1 = começo de palavra.
function matchesToken(token, word) {
  const t = stem(token)
  const w = stem(word)
  if (!t || !w) return 0
  if (t === w) return 2
  if (w.startsWith(t) && t.length >= 4) return 1
  if (t.startsWith(w) && w.length >= 4) return 1
  return 0
}

function bestLevel(token, words) {
  let best = 0
  for (const word of words) {
    const level = matchesToken(token, word)
    if (level > best) best = level
    if (best === 2) break
  }
  return best
}

function scoreAsset(tokens, id, asset) {
  const idWords = wordsOf(id)
  const nameWords = wordsOf((asset && asset.name) || '')
  const categoryWords = ((asset && asset.categories) || []).flatMap(wordsOf)
  const tagWords = ((asset && asset.tags) || []).flatMap(wordsOf)
  let score = 0
  for (const token of tokens) {
    const idLevel = bestLevel(token, idWords)
    if (idLevel === 2) score += 4
    else if (idLevel === 1) score += 2
    const nameLevel = bestLevel(token, nameWords)
    if (nameLevel === 2) score += 3
    else if (nameLevel === 1) score += 1
    if (bestLevel(token, categoryWords) === 2) score += 2
    if (bestLevel(token, tagWords) >= 1) score += 1
  }
  return score
}

function rankTextures(assets, query, limit = 5) {
  const tokens = tokenizeQuery(query)
  if (humanTerms(tokens).length) return []
  const scored = []
  for (const [id, asset] of Object.entries(assets || {})) {
    const name = String((asset && asset.name) || id)
    const score = scoreAsset(tokens, id, asset)
    const effective = tokens.length ? score : 1
    if (effective <= 0) continue
    scored.push({
      score: effective,
      downloads: Number(asset.download_count) || 0,
      id,
      name,
      categories: (asset && asset.categories) || [],
      tags: ((asset && asset.tags) || []).slice(0, 8),
      thumbnail_url: (asset && asset.thumbnail_url) || '',
    })
  }
  scored.sort((a, b) => b.score - a.score || b.downloads - a.downloads)
  return scored.slice(0, limit).map(({ score, downloads, ...rest }) => ({
    ...rest,
    downloads,
  }))
}

function pickDiffuse(files, size = '1k') {
  const group = files && files.Diffuse && files.Diffuse[size]
  if (!group) {
    throw new TextureError(
      'TEXTURE_NOT_FOUND',
      `A textura não tem mapa difuso em ${size}.`,
      'Tente outra textura de find_texture ou size "1k".'
    )
  }
  const entry = group.jpg || group.png
  if (!entry || typeof entry.url !== 'string') {
    throw new TextureError(
      'TEXTURE_NOT_FOUND',
      `A textura não tem difuso JPG/PNG em ${size}.`,
      'Tente outra textura de find_texture.'
    )
  }
  let host = ''
  try {
    host = new URL(entry.url).hostname
  } catch (error) {
    throw new TextureError('TEXTURE_NOT_FOUND', 'URL de textura inválida no catálogo.')
  }
  if (!ALLOWED_HOSTS.includes(host)) {
    throw new TextureError(
      'TEXTURE_NOT_FOUND',
      `Host de textura não permitido: ${host}.`,
      'Use apenas texturas do catálogo Poly Haven.'
    )
  }
  return {
    url: entry.url,
    md5: typeof entry.md5 === 'string' ? entry.md5 : '',
    expectedBytes: Number(entry.size) || 0,
    format: group.jpg ? 'jpg' : 'png',
  }
}

function isSupportedImage(buffer) {
  if (!buffer || buffer.length < 8) return ''
  if (buffer[0] === 0xff && buffer[1] === 0xd8 && buffer[2] === 0xff) return 'jpg'
  if (
    buffer[0] === 0x89 &&
    buffer[1] === 0x50 &&
    buffer[2] === 0x4e &&
    buffer[3] === 0x47 &&
    buffer[4] === 0x0d &&
    buffer[5] === 0x0a &&
    buffer[6] === 0x1a &&
    buffer[7] === 0x0a
  ) {
    return 'png'
  }
  return ''
}

function defaultTextureDir() {
  return path.join(
    process.env.MESHLOOM_STATE_DIR || path.join(os.homedir(), '.meshloom'),
    'textures'
  )
}

let catalogCache = null

async function loadCatalog(fetchImpl, timeoutMs = 20000) {
  if (catalogCache && Date.now() - catalogCache.at < CATALOG_TTL_MS) {
    return catalogCache.data
  }
  let response
  try {
    response = await fetchImpl(CATALOG_URL, { signal: AbortSignal.timeout(timeoutMs) })
  } catch (error) {
    throw new TextureError(
      'TEXTURE_SEARCH_FAILED',
      'Não foi possível consultar o catálogo de texturas (rede).',
      'Sem rede, use textura procedural: create_material com texture "wave", "noise" ou "voronoi" e diga em uma frase que a textura é procedural.'
    )
  }
  if (!response.ok) {
    throw new TextureError(
      'TEXTURE_SEARCH_FAILED',
      `Catálogo de texturas respondeu HTTP ${response.status}.`,
      'Tente de novo ou use textura procedural.'
    )
  }
  const data = await response.json()
  catalogCache = { at: Date.now(), data }
  return data
}

async function searchTextures(query, options = {}) {
  const limit = Math.min(8, Math.max(1, Number(options.limit) || 5))
  const catalog = options.catalog || (await loadCatalog(options.fetchImpl || fetch))
  const results = rankTextures(catalog, query, limit)
  return results
}

async function downloadTexture(options = {}) {
  const {
    id,
    size = '1k',
    dir = defaultTextureDir(),
    fetchImpl = fetch,
    timeoutMs = 45000,
  } = options
  if (!/^[a-z0-9_]{2,80}$/.test(String(id || ''))) {
    throw new TextureError(
      'INVALID_PARAM',
      'id de textura inválido.',
      'Use o id exato devolvido por find_texture, ex.: {"id": "american_walnut_veneer"}.'
    )
  }
  if (!SIZES.has(size)) {
    throw new TextureError('INVALID_PARAM', `size inválido: ${size}.`, 'Use "1k" ou "2k".')
  }
  let filesResponse
  try {
    filesResponse = await fetchImpl(FILES_URL + encodeURIComponent(id), {
      signal: AbortSignal.timeout(timeoutMs),
    })
  } catch (error) {
    throw new TextureError(
      'TEXTURE_DOWNLOAD_FAILED',
      `Falha de rede ao consultar os arquivos de ${id}.`,
      'Tente de novo ou use textura procedural.'
    )
  }
  if (filesResponse.status === 404) {
    throw new TextureError(
      'TEXTURE_NOT_FOUND',
      `Textura ${id} não existe no catálogo.`,
      'Chame find_texture de novo e use um id da lista.'
    )
  }
  if (!filesResponse.ok) {
    throw new TextureError(
      'TEXTURE_DOWNLOAD_FAILED',
      `Catálogo respondeu HTTP ${filesResponse.status} para ${id}.`,
      'Tente de novo ou use textura procedural.'
    )
  }
  const files = await filesResponse.json()
  const picked = pickDiffuse(files, size)
  let imageResponse
  try {
    imageResponse = await fetchImpl(picked.url, { signal: AbortSignal.timeout(timeoutMs) })
  } catch (error) {
    throw new TextureError(
      'TEXTURE_DOWNLOAD_FAILED',
      `Falha de rede ao baixar ${id}.`,
      'Tente de novo ou use textura procedural.'
    )
  }
  if (!imageResponse.ok) {
    throw new TextureError(
      'TEXTURE_DOWNLOAD_FAILED',
      `Download de ${id} respondeu HTTP ${imageResponse.status}.`,
      'Tente de novo ou use textura procedural.'
    )
  }
  const lengthHeader = Number(imageResponse.headers && imageResponse.headers.get
    ? imageResponse.headers.get('content-length')
    : 0)
  if (Number.isFinite(lengthHeader) && lengthHeader > MAX_BYTES) {
    throw new TextureError(
      'TEXTURE_DOWNLOAD_FAILED',
      `Imagem de ${id} grande demais (${Math.round(lengthHeader / 1048576)} MB).`,
      'Use size "1k".'
    )
  }
  const buffer = Buffer.from(await imageResponse.arrayBuffer())
  if (buffer.length < MIN_BYTES) {
    throw new TextureError(
      'TEXTURE_DOWNLOAD_FAILED',
      `Imagem de ${id} chegou vazia ou truncada (${buffer.length} bytes).`,
      'Tente de novo ou use textura procedural.'
    )
  }
  if (buffer.length > MAX_BYTES) {
    throw new TextureError(
      'TEXTURE_DOWNLOAD_FAILED',
      `Imagem de ${id} grande demais (${Math.round(buffer.length / 1048576)} MB).`,
      'Use size "1k".'
    )
  }
  const format = isSupportedImage(buffer)
  if (!format) {
    throw new TextureError(
      'TEXTURE_DOWNLOAD_FAILED',
      `O arquivo baixado de ${id} não é JPEG/PNG.`,
      'Tente outra textura de find_texture.'
    )
  }
  const md5 = crypto.createHash('md5').update(buffer).digest('hex')
  if (picked.md5 && picked.md5 !== md5) {
    throw new TextureError(
      'TEXTURE_DOWNLOAD_FAILED',
      `Arquivo de ${id} corrompido (md5 não confere).`,
      'Tente de novo ou use outra textura.'
    )
  }
  fs.mkdirSync(dir, { recursive: true })
  const finalPath = path.join(dir, `${id}_diff_${size}.${format}`)
  const tmpPath = finalPath + '.tmp'
  fs.writeFileSync(tmpPath, buffer)
  fs.renameSync(tmpPath, finalPath)
  return {
    id,
    size,
    format,
    bytes: buffer.length,
    md5_ok: Boolean(picked.md5),
    path: finalPath,
    url: picked.url,
  }
}

async function runTextureTool(name, args, options = {}) {
  const params = args || {}
  try {
    if (name === 'find_texture') {
      const query = String(params.query || '').trim()
      if (!query || query.length > 80) {
        throw new TextureError(
          'INVALID_PARAM',
          'query precisa ter de 1 a 80 caracteres.',
          'Ex.: {"query": "madeira escura"}.'
        )
      }
      const human = humanTerms(tokenizeQuery(query))
      if (human.length) {
        throw new TextureError(
          'CATALOG_HAS_NO_HUMAN_ASSET',
          `O catálogo (Poly Haven) não tem asset humano para "${query}" (termo: ${human.join(', ')}).`,
          'Não baixe madeira, couro ou pedra para parecer pele: para pele use create_material {"preset":"skin","base_color":"#E0B8A8"}, para cabelo use add_hair (a casca já monta o material anisotrópico), e monte o corpo com as tools de malha. Nada de download_texture aqui.'
        )
      }
      const results = await searchTextures(query, {
        limit: params.limit,
        fetchImpl: options.fetchImpl,
        catalog: options.catalog,
      })
      if (!results.length) {
        throw new TextureError(
          'TEXTURE_NOT_FOUND',
          `Nenhuma textura encontrada para "${query}".`,
          'Tente um termo mais amplo ou em inglês (wood, fabric, stone) e chame find_texture de novo; sem resultado, use textura procedural (wave/noise/voronoi).'
        )
      }
      const names = results.map((item) => item.id).join(', ')
      return {
        ok: true,
        summary: `${results.length} textura(s) para "${query}": ${names}. Baixe com download_texture {"id": "<id>"} e aplique com create_material texture "image" usando o image_path devolvido.`,
        data: { query, results },
      }
    }
    if (name === 'download_texture') {
      const id = String(params.id || '').trim()
      if (!/^[a-z0-9_]{2,80}$/.test(id)) {
        throw new TextureError(
          'INVALID_PARAM',
          'id inválido.',
          'Use o id exato devolvido por find_texture, ex.: {"id": "american_walnut_veneer"}.'
        )
      }
      const size = params.size ? String(params.size) : '1k'
      if (!SIZES.has(size)) {
        throw new TextureError('INVALID_PARAM', `size inválido: ${size}.`, 'Use "1k" ou "2k".')
      }
      const result = await downloadTexture({
        id,
        size,
        dir: options.dir,
        fetchImpl: options.fetchImpl,
      })
      return {
        ok: true,
        summary: `Textura ${result.id} (${size}, ${Math.round(result.bytes / 1024)} KB) salva em ${result.path}. Agora: create_material {"texture": "image", "image_path": ${JSON.stringify(result.path)}, "preset": "..."} → uv_unwrap → assign_material → set_shading "material" → capture_viewport.`,
        data: result,
      }
    }
    throw new TextureError('UNSUPPORTED', `Tool de textura desconhecida: ${name}.`)
  } catch (error) {
    return {
      ok: false,
      error: {
        code: (error && error.code) || 'TEXTURE_ERROR',
        message: String((error && error.message) || error),
        hint: (error && error.hint) || '',
      },
    }
  }
}

module.exports = {
  TextureError,
  tokenizeQuery,
  humanTerms,
  matchesToken,
  scoreAsset,
  wordsOf,
  HUMAN_TERMS,
  rankTextures,
  pickDiffuse,
  isSupportedImage,
  searchTextures,
  downloadTexture,
  runTextureTool,
  defaultTextureDir,
  __resetCatalogCache: () => {
    catalogCache = null
  },
}
