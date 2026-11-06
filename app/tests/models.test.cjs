const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const crypto = require('node:crypto')

const {
  rankModels,
  pickGltf,
  dimensionsMeters,
  downloadModel,
  runModelTool,
} = require('../electron/models.cjs')
const { Agent } = require('../electron/agent.cjs')

const catalog = {
  WoodenChair_01: {
    name: 'Wooden Chair',
    categories: ['furniture', 'chair'],
    tags: ['wood', 'old'],
    download_count: 9000,
    polycount: 12000,
    dimensions: [450, 500, 900],
    thumbnail_url: 'https://cdn.polyhaven.com/asset_img/thumbs/WoodenChair_01.png',
  },
  dining_chair_02: {
    name: 'Dining Chair',
    categories: ['furniture', 'chair'],
    tags: ['modern'],
    download_count: 2000,
    polycount: 8000,
    dimensions: [440, 480, 850],
  },
  wooden_table_01: {
    name: 'Wooden Table',
    categories: ['furniture', 'table'],
    tags: ['wood'],
    download_count: 7000,
    polycount: 9000,
    dimensions: [1600, 900, 750],
  },
  metal_jug: {
    name: 'Metal Jug',
    categories: ['props'],
    tags: ['metal'],
    download_count: 300,
    polycount: 3000,
    dimensions: [150, 150, 250],
  },
}

test('rankModels traduz consulta em português e ordena por termo e downloads', () => {
  const cadeiras = rankModels(catalog, 'cadeira', 5)
  assert.deepEqual(
    cadeiras.map((item) => item.id),
    ['WoodenChair_01', 'dining_chair_02']
  )
  const comMadeira = rankModels(catalog, 'cadeira de madeira', 5)
  assert.equal(comMadeira[0].id, 'WoodenChair_01')
  assert.equal(comMadeira[0].dimensions_m[2], 0.9)
  const todas = rankModels(catalog, '', 2)
  assert.deepEqual(
    todas.map((item) => item.id),
    ['WoodenChair_01', 'wooden_table_01']
  )
  assert.deepEqual(
    rankModels(catalog, 'xyzzy', 5),
    []
  )
})

test('find_model barra assunto humano e aponta as tools de personagem', async () => {
  const chamado = []
  const fetchImpl = async (url) => {
    chamado.push(url)
    return { ok: true, json: async () => ({ lion_head: { name: 'Lion Head' } }) }
  }
  assert.deepEqual(rankModels(catalog, 'cabeça humana realistic head', 5), [])
  const out = await runModelTool('find_model', { query: 'corpo humano feminino' }, { fetchImpl })
  assert.equal(out.ok, false)
  assert.equal(out.error.code, 'CATALOG_HAS_NO_HUMAN_ASSET')
  assert.match(out.error.hint, /add_face/)
  assert.match(out.error.hint, /add_body/)
  assert.match(out.error.hint, /add_hair/)
  assert.match(out.error.hint, /preset "skin"/)
  assert.deepEqual(chamado, [])
})

test('dimensionsMeters converte mm e recusa valores inválidos', () => {
  assert.deepEqual(dimensionsMeters([450, 500, 900]), [0.45, 0.5, 0.9])
  assert.equal(dimensionsMeters([450, 0, 900]), null)
  assert.equal(dimensionsMeters([450, 500]), null)
  assert.equal(dimensionsMeters(null), null)
})

function gltfManifest() {
  const main = {
    gltf: {
      url: 'https://dl.polyhaven.org/file/ph-assets/Models/gltf/1k/WoodenChair_01/WoodenChair_01_1k.gltf',
      md5: 'a'.repeat(32),
      size: 2048,
      include: {
        'WoodenChair_01_1k.bin': {
          url: 'https://dl.polyhaven.org/file/ph-assets/Models/gltf/1k/WoodenChair_01/WoodenChair_01_1k.bin',
          md5: 'b'.repeat(32),
          size: 4096,
        },
        'textures/WoodenChair_01_diff_1k.jpg': {
          url: 'https://dl.polyhaven.org/file/ph-assets/Models/gltf/1k/WoodenChair_01/textures/WoodenChair_01_diff_1k.jpg',
          md5: 'c'.repeat(32),
          size: 8192,
        },
      },
    },
  }
  return { gltf: { '1k': { gltf: main.gltf } } }
}

test('pickGltf aceita pacote Poly Haven e calcula o total', () => {
  const picked = pickGltf(gltfManifest(), '1k')
  assert.match(picked.url, /\.gltf$/)
  assert.equal(picked.includes.length, 2)
  assert.equal(picked.includes[1].rel, 'textures/WoodenChair_01_diff_1k.jpg')
  assert.equal(picked.totalBytes, 2048 + 4096 + 8192)
})

test('pickGltf recusa host estranho, caminho suspeito e tamanho grande', () => {
  assert.throws(
    () =>
      pickGltf({
        gltf: { '1k': { gltf: { url: 'https://example.com/model.gltf' } } },
      }),
    (error) => error.code === 'MODEL_DOWNLOAD_FAILED'
  )
  assert.throws(
    () =>
      pickGltf({
        gltf: {
          '1k': {
            gltf: {
              url: 'https://dl.polyhaven.org/a.gltf',
              include: { '../escape.bin': { url: 'https://dl.polyhaven.org/escape.bin' } },
            },
          },
        },
      }),
    (error) => error.code === 'MODEL_DOWNLOAD_FAILED' && /suspeito/.test(error.message)
  )
  assert.throws(
    () =>
      pickGltf({
        gltf: {
          '1k': {
            gltf: {
              url: 'https://dl.polyhaven.org/a.gltf',
              size: 90 * 1024 * 1024,
            },
          },
        },
      }),
    (error) => error.code === 'MODEL_DOWNLOAD_FAILED' && /grande demais/.test(error.message)
  )
  assert.throws(
    () => pickGltf({ gltf: { '2k': gltfManifest().gltf['1k'] } }, '1k'),
    (error) => error.code === 'MODEL_NOT_FOUND'
  )
})

function gltfJson(buffers = ['WoodenChair_01_1k.bin'], images = ['textures/WoodenChair_01_diff_1k.jpg']) {
  return JSON.stringify({
    asset: { version: '2.0', generator: 'Poly Haven' },
    buffers: buffers.map((uri) => ({ uri, byteLength: 1024 })),
    images: images.map((uri) => ({ uri })),
    meshes: [],
  })
}

function fetchForBlobs(blobs, files, status = 200) {
  return async (url) => {
    if (url.startsWith('https://api.polyhaven.com/files/')) {
      return { ok: status === 200, status, json: async () => files }
    }
    const name = decodeURIComponent(new URL(url).pathname).split('/').pop()
    const hit = blobs[name]
    if (!hit) return { ok: false, status: 404 }
    return { ok: true, status: 200, arrayBuffer: async () => hit }
  }
}

function blobSet(gltfText) {
  return {
    'WoodenChair_01_1k.gltf': Buffer.from(gltfText),
    'WoodenChair_01_1k.bin': Buffer.from('BIN'.repeat(64)),
    'WoodenChair_01_diff_1k.jpg': Buffer.from([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3, 4]),
  }
}

test('downloadModel grava glTF, bin e textura com md5 conferido', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-model-'))
  const blobs = blobSet(gltfJson())
  const md5 = (name) => crypto.createHash('md5').update(blobs[name]).digest('hex')
  const manifest = {
    gltf: {
      '1k': {
        gltf: {
          url: 'https://dl.polyhaven.org/file/ph-assets/Models/gltf/1k/WoodenChair_01/WoodenChair_01_1k.gltf',
          md5: md5('WoodenChair_01_1k.gltf'),
          size: blobs['WoodenChair_01_1k.gltf'].length,
          include: {
            'WoodenChair_01_1k.bin': {
              url: 'https://dl.polyhaven.org/file/ph-assets/Models/gltf/1k/WoodenChair_01/WoodenChair_01_1k.bin',
              md5: md5('WoodenChair_01_1k.bin'),
              size: blobs['WoodenChair_01_1k.bin'].length,
            },
            'textures/WoodenChair_01_diff_1k.jpg': {
              url: 'https://dl.polyhaven.org/file/ph-assets/Models/gltf/1k/WoodenChair_01/textures/WoodenChair_01_diff_1k.jpg',
              md5: md5('WoodenChair_01_diff_1k.jpg'),
              size: blobs['WoodenChair_01_diff_1k.jpg'].length,
            },
          },
        },
      },
    },
  }
  const out = await downloadModel({
    id: 'WoodenChair_01',
    dir,
    catalog,
    fetchImpl: fetchForBlobs(blobs, manifest),
  })
  assert.equal(out.id, 'WoodenChair_01')
  assert.match(out.path, /WoodenChair_01_1k\.gltf$/)
  assert.equal(out.files.length, 3)
  assert.equal(out.buffers[0], 'WoodenChair_01_1k.bin')
  assert.equal(out.dimensions_m[2], 0.9)
  assert.equal(out.polycount, 12000)
  assert.ok(fs.existsSync(path.join(out.dir, 'textures/WoodenChair_01_diff_1k.jpg')))
  assert.ok(!fs.readdirSync(dir).some((name) => name.startsWith('.tmp-')))
})

test('downloadModel recusa md5 errado, referência ausente e 404', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-model-'))
  const blobs = blobSet(gltfJson())
  const manifest = {
    gltf: {
      '1k': {
        gltf: {
          url: 'https://dl.polyhaven.org/file/ph-assets/Models/gltf/1k/WoodenChair_01/WoodenChair_01_1k.gltf',
          md5: 'deadbeef',
        },
      },
    },
  }
  await assert.rejects(
    downloadModel({ id: 'WoodenChair_01', dir, fetchImpl: fetchForBlobs(blobs, manifest) }),
    (error) => error.code === 'MODEL_DOWNLOAD_FAILED' && /md5/.test(error.message)
  )
  const missingRef = {
    gltf: {
      '1k': {
        gltf: {
          url: 'https://dl.polyhaven.org/file/ph-assets/Models/gltf/1k/WoodenChair_01/WoodenChair_01_1k.gltf',
        },
      },
    },
  }
  await assert.rejects(
    downloadModel({ id: 'WoodenChair_01', dir, fetchImpl: fetchForBlobs(blobs, missingRef) }),
    (error) => error.code === 'MODEL_INCOMPLETE' && /WoodenChair_01_1k\.bin/.test(error.message)
  )
  const external = {
    gltf: {
      '1k': {
        gltf: {
          url: 'https://dl.polyhaven.org/file/ph-assets/Models/gltf/1k/WoodenChair_01/WoodenChair_01_1k.gltf',
        },
      },
    },
  }
  const externalBlobs = blobSet(gltfJson(['https://example.com/x.bin'], []))
  await assert.rejects(
    downloadModel({ id: 'WoodenChair_01', dir, fetchImpl: fetchForBlobs(externalBlobs, external) }),
    (error) => error.code === 'MODEL_DOWNLOAD_FAILED' && /externos/.test(error.message)
  )
  await assert.rejects(
    downloadModel({ id: 'nao_existe', dir, fetchImpl: fetchForBlobs(blobs, {}, 404) }),
    (error) => error.code === 'MODEL_NOT_FOUND'
  )
  assert.ok(!fs.readdirSync(dir).some((name) => name.startsWith('.tmp-')))
})

test('runModelTool devolve ids e o próximo passo exato', async () => {
  const find = await runModelTool('find_model', { query: 'cadeira' }, { catalog })
  assert.equal(find.ok, true)
  assert.match(find.summary, /WoodenChair_01/)
  assert.match(find.summary, /download_model \{"id": "WoodenChair_01"/)
  assert.equal(find.data.results[0].id, 'WoodenChair_01')

  const empty = await runModelTool('find_model', { query: 'zzzz' }, { catalog })
  assert.equal(empty.ok, false)
  assert.equal(empty.error.code, 'MODEL_NOT_FOUND')
  assert.match(empty.error.hint, /primitivas/)

  const invalid = await runModelTool('find_model', { query: '' }, { catalog })
  assert.equal(invalid.error.code, 'INVALID_PARAM')

  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-model-'))
  const blobs = blobSet(gltfJson())
  const manifest = {
    gltf: {
      '1k': {
        gltf: {
          url: 'https://dl.polyhaven.org/file/ph-assets/Models/gltf/1k/WoodenChair_01/WoodenChair_01_1k.gltf',
          include: {
            'WoodenChair_01_1k.bin': {
              url: 'https://dl.polyhaven.org/file/ph-assets/Models/gltf/1k/WoodenChair_01/WoodenChair_01_1k.bin',
            },
            'textures/WoodenChair_01_diff_1k.jpg': {
              url: 'https://dl.polyhaven.org/file/ph-assets/Models/gltf/1k/WoodenChair_01/textures/WoodenChair_01_diff_1k.jpg',
            },
          },
        },
      },
    },
  }
  const download = await runModelTool(
    'download_model',
    { id: 'WoodenChair_01' },
    { dir, catalog, fetchImpl: fetchForBlobs(blobs, manifest) }
  )
  assert.equal(download.ok, true)
  assert.match(download.summary, /import_model \{"path":/)
  assert.ok(fs.existsSync(download.data.path))

  const badId = await runModelTool('download_model', { id: '../etc' }, { dir })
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

test('addon com import_model anuncia a cadeia find/download/import', () => {
  const names = agentWith(['scene_digest', 'create_material', 'import_model'])
    .getTools()
    .map((tool) => tool.function.name)
  assert.ok(names.includes('find_model'))
  assert.ok(names.includes('download_model'))
  assert.ok(names.includes('import_model'))
  assert.ok(names.includes('web_search'))
})

test('addon sem import_model não anuncia import_model', () => {
  const names = agentWith(['scene_digest', 'create_material'])
    .getTools()
    .map((tool) => tool.function.name)
  assert.ok(names.includes('find_model'))
  assert.ok(!names.includes('import_model'))
})
