const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')

const MAX_IMAGES = 4
const MAX_BYTES = 6 * 1024 * 1024
const NAME_LIMIT = 120
const MIME_EXT = {
  'image/png': 'png',
  'image/jpeg': 'jpg',
  'image/webp': 'webp',
}
const EXT_MIME = {
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
  '.wav': 'audio/wav',
  '.mp3': 'audio/mpeg',
  '.ogg': 'audio/ogg',
  '.flac': 'audio/flac',
}

function defaultReferenceDir() {
  return path.join(
    process.env.MESHLOOM_STATE_DIR || path.join(os.homedir(), '.meshloom'),
    'references'
  )
}

function parseDataUrl(value) {
  if (typeof value !== 'string') return null
  const match = /^data:(image\/(?:png|jpeg|webp));base64,([A-Za-z0-9+/=]+)$/.exec(
    value.trim()
  )
  if (!match) return null
  let buffer = null
  try {
    buffer = Buffer.from(match[2], 'base64')
  } catch {
    return null
  }
  if (!buffer || !buffer.length || buffer.length > MAX_BYTES) return null
  return { mime: match[1], buffer }
}

function magicMatches(mime, buffer) {
  if (mime === 'image/png') {
    return (
      buffer.length > 8 &&
      buffer[0] === 0x89 &&
      buffer.toString('ascii', 1, 4) === 'PNG' &&
      buffer[4] === 0x0d &&
      buffer[5] === 0x0a &&
      buffer[6] === 0x1a &&
      buffer[7] === 0x0a
    )
  }
  if (mime === 'image/jpeg') {
    return buffer.length > 3 && buffer[0] === 0xff && buffer[1] === 0xd8 && buffer[2] === 0xff
  }
  if (mime === 'image/webp') {
    return (
      buffer.length > 12 &&
      buffer.toString('ascii', 0, 4) === 'RIFF' &&
      buffer.toString('ascii', 8, 12) === 'WEBP'
    )
  }
  return false
}

function cleanName(value, fallback) {
  const raw = String(value || '').replace(/[\u0000-\u001f]/g, '').trim()
  const name = raw || fallback
  return name.length > NAME_LIMIT ? name.slice(name.length - NAME_LIMIT) : name
}

function saveReferenceImages(images, dir = defaultReferenceDir()) {
  if (!Array.isArray(images) || !images.length) return { ok: true, images: [] }
  if (images.length > MAX_IMAGES) {
    return {
      ok: false,
      error: {
        code: 'INVALID_PARAM',
        message: `Máximo de ${MAX_IMAGES} imagens de referência por mensagem.`,
      },
    }
  }
  const parsed = []
  for (let index = 0; index < images.length; index += 1) {
    const source = images[index] || {}
    const data = parseDataUrl(source.dataUrl || source.data)
    if (!data || !magicMatches(data.mime, data.buffer)) {
      return {
        ok: false,
        error: {
          code: 'INVALID_PARAM',
          message: `Imagem ${index + 1} inválida: use PNG, JPEG ou WebP de até ${Math.round(
            MAX_BYTES / (1024 * 1024)
          )} MB.`,
        },
      }
    }
    parsed.push({
      mime: data.mime,
      buffer: data.buffer,
      name: cleanName(source.name, `referencia_${index + 1}.${MIME_EXT[data.mime]}`),
    })
  }
  fs.mkdirSync(dir, { recursive: true })
  const stamp = Date.now()
  const meta = []
  for (let index = 0; index < parsed.length; index += 1) {
    const item = parsed[index]
    const ext = MIME_EXT[item.mime]
    const filePath = path.join(dir, `ref_${stamp}_${index + 1}.${ext}`)
    fs.writeFileSync(filePath, item.buffer)
    meta.push({
      id: `ref_${stamp}_${index + 1}`,
      path: filePath,
      mime: item.mime,
      name: item.name,
      bytes: item.buffer.length,
    })
  }
  return { ok: true, images: meta }
}

function mimeForPath(filePath) {
  return EXT_MIME[path.extname(filePath).toLowerCase()] || ''
}

function loadReferenceBase64(filePath) {
  if (typeof filePath !== 'string' || !filePath) return null
  try {
    const stat = fs.statSync(filePath)
    if (!stat.isFile() || stat.size > MAX_BYTES) return null
    const mime = mimeForPath(filePath)
    if (!mime) return null
    return {
      mime,
      path: filePath,
      base64: fs.readFileSync(filePath).toString('base64'),
    }
  } catch {
    return null
  }
}

function loadReferenceImages(meta) {
  if (!Array.isArray(meta) || !meta.length) return []
  const images = []
  for (const item of meta.slice(0, MAX_IMAGES)) {
    const filePath = typeof item === 'string' ? item : item && item.path
    const loaded = loadReferenceBase64(filePath)
    if (loaded) images.push(loaded)
  }
  return images
}

module.exports = {
  MAX_IMAGES,
  MAX_BYTES,
  defaultReferenceDir,
  saveReferenceImages,
  loadReferenceBase64,
  loadReferenceImages,
  parseDataUrl,
  magicMatches,
  mimeForPath,
}
