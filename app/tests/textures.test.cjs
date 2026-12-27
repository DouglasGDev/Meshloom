const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const crypto = require('node:crypto')

const {
  tokenizeQuery,
  humanTerms,
  matchesToken,
  rankTextures,
  pickDiffuse,
  isSupportedImage,
  searchTextures,
  downloadTexture,
  runTextureTool,
} = require('../electron/textures.cjs')
const { Agent } = require('../electron/agent.cjs')

const catalog = {
  american_walnut_veneer: {
    name: 'American Walnut Veneer',
    categories: ['wood', 'veneer', 'man made'],
    tags: ['dark', 'furniture'],
    download_count: 5000,
    thumbnail_url: 'https://cdn.polyhaven.com/asset_img/thumbs/american_walnut_veneer.png',
  },
  oak_floor: {
    name: 'Oak Floor',
    categories: ['wood', 'floor'],
    tags: ['light', 'planks'],
    download_count: 900,
  },
  concrete_wall: {
    name: 'Concrete Wall',
    categories: ['concrete', 'wall'],
    tags: ['grey'],
    download_count: 8000,
  },
  linen_fabric: {
    name: 'Linen Fabric',
    categories: ['fabric'],
    tags: ['white'],
    download_count: 1200,
  },
}

test('tokeniza em português e traduz termos de material', () => {
  assert.deepEqual(tokenizeQuery('Madeira escura de nogueira'), ['wood', 'dark', 'walnut'])
  assert.deepEqual(tokenizeQuery('textura de tecido real'), ['fabric'])
  assert.deepEqual(tokenizeQuery('   '), [])
})

test('busca ranqueia por termo e downloads, com limite', () => {
  const porMadeira = rankTextures(catalog, 'madeira escura', 5)
  assert.equal(porMadeira[0].id, 'american_walnut_veneer')
  assert.ok(porMadeira.every((item) => item.id !== 'concrete_wall'))
  const todas = rankTextures(catalog, '', 2)
  assert.deepEqual(
    todas.map((item) => item.id),
    ['concrete_wall', 'american_walnut_veneer']
  )
  const ingles = rankTextures(catalog, 'linen', 5)
  assert.deepEqual(ingles.map((item) => item.id), ['linen_fabric'])
})

test('casa palavra inteira: "pele" não cai dentro de "sapele"', () => {
  const madeira = {
    sapele_veneer: {
      name: 'Sapele Veneer',
      categories: ['wood', 'raw wood'],
      tags: ['brown', 'veneer'],
      download_count: 4000,
    },
    linen_fabric: { name: 'Linen Fabric', categories: ['fabric'], tags: ['white'] },
  }
  assert.equal(matchesToken('skin', 'sapele'), 0)
  assert.equal(matchesToken('chair', 'armchair'), 0)
  assert.equal(matchesToken('wood', 'woods'), 2)
  assert.equal(matchesToken('wood', 'wooden'), 1)
  assert.deepEqual(rankTextures(madeira, 'pele humana quente', 5), [])
  assert.deepEqual(
    rankTextures(madeira, 'madeira', 5).map((item) => item.id),
    ['sapele_veneer']
  )
})

test('id em CamelCase continua casando', () => {
  const cadeiras = {
    WoodenChair_01: { name: 'Wooden Chair', categories: ['furniture', 'chair'], download_count: 9000 },
    metal_jug: { name: 'Metal Jug', categories: ['props'], download_count: 300 },
  }
  assert.deepEqual(
    rankTextures(cadeiras, 'cadeira', 5).map((item) => item.id),
    ['WoodenChair_01']
  )
})

test('termo humano barra a busca inteira e aponta o caminho procedural', () => {
  assert.deepEqual(humanTerms(tokenizeQuery('pele humana')), ['skin', 'humana'])
  assert.deepEqual(humanTerms(tokenizeQuery('cabelo cacheado')), ['hair'])
  assert.deepEqual(humanTerms(tokenizeQuery('cadeira de madeira')), [])
})

test('find_texture recusa assunto humano antes de tocar na rede', async () => {
  const chamado = []
  const fetchImpl = async (url) => {
    chamado.push(url)
    return { ok: true, json: async () => ({ sapele_veneer: { name: 'Sapele Veneer' } }) }
  }
  const out = await runTextureTool('find_texture', { query: 'pele humana quente #E0B8A8' }, { fetchImpl })
  assert.equal(out.ok, false)
  assert.equal(out.error.code, 'CATALOG_HAS_NO_HUMAN_ASSET')
  assert.match(out.error.message, /termo: skin, humana/)
  assert.match(out.error.hint, /"preset":"skin"/)
  assert.match(out.error.hint, /para cabelo use add_hair/)
  assert.deepEqual(chamado, [])
})

test('pickDiffuse escolhe JPG 1k e recusa host estranho', () => {
  const files = {
    Diffuse: {
      '1k': {
        jpg: { url: 'https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/x/x_diff_1k.jpg' },
        png: { url: 'https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/x/x_diff_1k.png' },
      },
    },
  }
  const picked = pickDiffuse(files, '1k')
  assert.equal(picked.format, 'jpg')
  assert.match(picked.url, /\.jpg$/)
  assert.throws(
    () => pickDiffuse({ Diffuse: { '1k': { jpg: { url: 'https://example.com/x.jpg' } } } }, '1k'),
    (error) => error.code === 'TEXTURE_NOT_FOUND'
  )
  assert.throws(
    () => pickDiffuse({ Rough: {} }, '1k'),
    (error) => error.code === 'TEXTURE_NOT_FOUND'
  )
})

test('reconhece JPEG/PNG pelos bytes mágicos', () => {
  const jpeg = Buffer.from([0xff, 0xd8, 0xff, 0xe0, 0x00, 0x10, 0x4a, 0x46])
  const png = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])
  assert.equal(isSupportedImage(jpeg), 'jpg')
  assert.equal(isSupportedImage(png), 'png')
  assert.equal(isSupportedImage(Buffer.from('<html>erro</html>')), '')
})

function jpegBuffer(size = 4096) {
  const buffer = Buffer.alloc(size)
  buffer[0] = 0xff
  buffer[1] = 0xd8
  buffer[2] = 0xff
  return buffer
}

function fetchFor(image, files, status = 200) {
  return async (url) => {
    if (url.startsWith('https://api.polyhaven.com/files/')) {
      return {
        ok: status === 200,
        status,
        json: async () => files,
      }
    }
    return {
      ok: true,
      status: 200,
      headers: { get: () => String(image.length) },
      arrayBuffer: async () => image,
    }
  }
}

test('download grava a imagem validada no disco', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-tex-'))
  const image = jpegBuffer()
  const md5 = crypto.createHash('md5').update(image).digest('hex')
  const files = {
    Diffuse: {
      '1k': {
        jpg: { url: 'https://dl.polyhaven.org/file/x_diff_1k.jpg', md5, size: image.length },
      },
    },
  }
  const out = await downloadTexture({
    id: 'american_walnut_veneer',
    dir,
    fetchImpl: fetchFor(image, files),
  })
  assert.equal(out.format, 'jpg')
  assert.equal(out.bytes, image.length)
  assert.equal(out.md5_ok, true)
  assert.ok(fs.existsSync(out.path))
  assert.equal(fs.readFileSync(out.path).length, image.length)
})

test('download recusa md5 errado, html e 404', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-tex-'))
  const image = jpegBuffer()
  const files = {
    Diffuse: {
      '1k': { jpg: { url: 'https://dl.polyhaven.org/file/x_diff_1k.jpg', md5: 'deadbeef' } },
    },
  }
  await assert.rejects(
    downloadTexture({ id: 'american_walnut_veneer', dir, fetchImpl: fetchFor(image, files) }),
    (error) => error.code === 'TEXTURE_DOWNLOAD_FAILED' && /md5/.test(error.message)
  )
  const html = Buffer.from('<html>' + 'x'.repeat(2048) + '</html>')
  const filesOk = {
    Diffuse: { '1k': { jpg: { url: 'https://dl.polyhaven.org/file/x_diff_1k.jpg' } } },
  }
  await assert.rejects(
    downloadTexture({ id: 'american_walnut_veneer', dir, fetchImpl: fetchFor(html, filesOk) }),
    (error) => error.code === 'TEXTURE_DOWNLOAD_FAILED' && /JPEG\/PNG/.test(error.message)
  )
  await assert.rejects(
    downloadTexture({ id: 'nao_existe', dir, fetchImpl: fetchFor(image, {}, 404) }),
    (error) => error.code === 'TEXTURE_NOT_FOUND'
  )
})

test('busca usa o catálogo injetado', async () => {
  const results = await searchTextures('concreto', { catalog, limit: 1 })
  assert.equal(results.length, 1)
  assert.equal(results[0].id, 'concrete_wall')
})

test('runTextureTool devolve ids e o caminho para create_material', async () => {
  const find = await runTextureTool('find_texture', { query: 'madeira' }, { catalog })
  assert.equal(find.ok, true)
  assert.match(find.summary, /american_walnut_veneer/)
  assert.match(find.summary, /download_texture/)
  assert.equal(find.data.results[0].id, 'american_walnut_veneer')

  const empty = await runTextureTool('find_texture', { query: 'xyzzy' }, { catalog })
  assert.equal(empty.ok, false)
  assert.equal(empty.error.code, 'TEXTURE_NOT_FOUND')
  assert.match(empty.error.hint, /procedural/)

  const invalid = await runTextureTool('find_texture', { query: '' }, { catalog })
  assert.equal(invalid.error.code, 'INVALID_PARAM')

  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-tex-'))
  const image = jpegBuffer()
  const files = {
    Diffuse: { '1k': { jpg: { url: 'https://dl.polyhaven.org/file/x_diff_1k.jpg' } } },
  }
  const download = await runTextureTool(
    'download_texture',
    { id: 'american_walnut_veneer' },
    { dir, fetchImpl: fetchFor(image, files) }
  )
  assert.equal(download.ok, true)
  assert.match(download.summary, /image_path/)
  assert.ok(fs.existsSync(download.data.path))

  const badId = await runTextureTool('download_texture', { id: 'A Mão' }, { dir })
  assert.equal(badId.error.code, 'INVALID_PARAM')
})

function agentWith(tools) {
  return new Agent({
    bridge: { info: { tools } },
    emit: () => {},
    getConfig: () => ({ provider: 'ollama', model: 'gemma4:latest' }),
    session: { id: 'test' },
  })
}

test('agente expõe texturas junto do addon que tem material', () => {
  const names = agentWith(['scene_digest', 'create_material', 'assign_material'])
    .getTools()
    .map((tool) => tool.function.name)
  assert.ok(names.includes('find_texture'))
  assert.ok(names.includes('download_texture'))
  assert.ok(!names.includes('add_primitive'))
})

test('sem create_material o agente não anuncia texturas, mas mantém web e modelos', () => {
  const names = agentWith(['scene_digest']).getTools().map((tool) => tool.function.name)
  assert.ok(!names.includes('find_texture'))
  assert.ok(!names.includes('download_texture'))
  assert.ok(!names.includes('import_model'))
  assert.deepEqual(names.sort(), [
    'download_model',
    'find_model',
    'scene_digest',
    'use_skill',
    'web_fetch',
    'web_search',
  ])
})

test('addon sem lista anuncia todas as tools, incluindo texturas', () => {
  const names = agentWith([]).getTools().map((tool) => tool.function.name)
  assert.ok(names.includes('find_texture'))
  assert.ok(names.includes('download_texture'))
})
