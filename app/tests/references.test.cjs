const test = require('node:test')
const assert = require('node:assert')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const {
  parseDataUrl,
  magicMatches,
  saveReferenceImages,
  loadReferenceBase64,
  loadReferenceImages,
  MAX_IMAGES,
} = require('../electron/references.cjs')
const {
  buildSystemPrompt,
  buildVisionReviewPrompt,
  buildReferenceBriefPrompt,
} = require('../electron/prompt.cjs')

const PNG_1PX =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='

function pngDataUrl() {
  return 'data:image/png;base64,' + PNG_1PX
}

test('data URL de PNG real é aceita e HTML disfarçado é recusado', () => {
  const parsed = parseDataUrl(pngDataUrl())
  assert.ok(parsed)
  assert.equal(parsed.mime, 'image/png')
  assert.equal(parsed.buffer.length, 70)
  assert.equal(magicMatches(parsed.mime, parsed.buffer), true)
  const fake = parseDataUrl(
    'data:image/png;base64,' + Buffer.from('<html>404</html>').toString('base64')
  )
  assert.ok(fake)
  assert.equal(magicMatches(fake.mime, fake.buffer), false)
})

test('JPEG e WebP usam assinatura própria', () => {
  const jpeg = Buffer.from([0xff, 0xd8, 0xff, 0xe0, 0x00, 0x10, 0x4a, 0x46])
  assert.equal(magicMatches('image/jpeg', jpeg), true)
  const webp = Buffer.from('RIFF0000WEBPVP8 ', 'ascii')
  assert.equal(magicMatches('image/webp', webp), true)
  assert.equal(magicMatches('image/png', jpeg), false)
})

test('referências são gravadas com nome, bytes e recarregadas em base64', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-ref-'))
  try {
    const saved = saveReferenceImages(
      [
        { name: 'cadeira frontal.png', dataUrl: pngDataUrl() },
        { dataUrl: pngDataUrl() },
      ],
      dir
    )
    assert.equal(saved.ok, true)
    assert.equal(saved.images.length, 2)
    assert.equal(saved.images[0].name, 'cadeira frontal.png')
    assert.ok(saved.images[0].path.startsWith(dir))
    assert.equal(saved.images[0].bytes, 70)
    assert.ok(saved.images[1].name.endsWith('.png'))
    assert.ok(fs.existsSync(saved.images[0].path))
    const loaded = loadReferenceBase64(saved.images[0].path)
    assert.equal(loaded.mime, 'image/png')
    assert.equal(loaded.base64, PNG_1PX)
    const batch = loadReferenceImages(saved.images)
    assert.equal(batch.length, 2)
    assert.equal(batch[0].base64, PNG_1PX)
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

test('limites de imagens, formato e conteúdo inválido viram erro', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-ref-'))
  try {
    const tooMany = saveReferenceImages(
      Array.from({ length: MAX_IMAGES + 1 }, () => ({ dataUrl: pngDataUrl() })),
      dir
    )
    assert.equal(tooMany.ok, false)
    assert.match(tooMany.error.message, /Máximo de 4/)
    const html = saveReferenceImages(
      [
        {
          dataUrl:
            'data:image/png;base64,' + Buffer.from('<html>404</html>').toString('base64'),
        },
      ],
      dir
    )
    assert.equal(html.ok, false)
    assert.match(html.error.message, /inválida/)
    const gif = saveReferenceImages(
      [{ dataUrl: 'data:image/gif;base64,R0lGODlhAQABAAAAACw=' }],
      dir
    )
    assert.equal(gif.ok, false)
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

test('brief da referência pede partes, medidas, profundidade e materiais', () => {
  const prompt = buildReferenceBriefPrompt({ request: 'modele esta cadeira', count: 2 })
  assert.match(prompt, /2 imagem\(ns\)/)
  assert.match(prompt, /modele esta cadeira/)
  assert.match(prompt, /partes visíveis/)
  assert.match(prompt, /metros/)
  assert.match(prompt, /Profundidade e oclusão/)
  assert.match(prompt, /hex/)
  assert.match(prompt, /900 caracteres/)
  assert.match(prompt, /não escreva JSON/)
})

test('prompt de sistema e revisão citam a referência anexada', () => {
  const digest = {
    data: {
      rev: 3,
      object_count: 0,
      objects: [],
      frame: 1,
      frame_range: [1, 24],
      fps: 24,
      material_details: [],
      materials: [],
    },
  }
  const system = buildSystemPrompt({
    digest,
    plan: [],
    config: { model: 'teste' },
    tools: [],
    request: 'modele a referência',
    references: 2,
  })
  assert.match(system, /REFERÊNCIA VISUAL/)
  assert.match(system, /anexou 2 imagem\(ns\)/)
  assert.match(system, /find_texture/)
  const reviewNoRef = buildVisionReviewPrompt({ request: 'cadeira', digest })
  assert.doesNotMatch(reviewNoRef, /primeira imagem é a captura/)
  const review = buildVisionReviewPrompt({ request: 'cadeira', digest, references: 1 })
  assert.match(review, /A primeira imagem é a captura do viewport/)
  assert.match(review, /referência/)
  assert.match(review, /partes principais/)
})
