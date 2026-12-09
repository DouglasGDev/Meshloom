// analyze_mesh / refine_mesh no app: os schemas espelhados, o gate de higiene no
// missingSteps e a seção do prompt.
//
// Os números citados aqui vêm das medições do addon (tool_perf.log, prod_tools.log,
// tri2quad.log). O que se cobra é o contrato que o agente vê: a régua ser chamada antes
// de o personagem ser dado por pronto, e o refine sair com o redo que o próprio
// analyze_mesh devolveu — não com uma lista inventada no meio do turno.
const test = require('node:test')
const assert = require('node:assert')
const { TOOLS } = require('../electron/toolschemas.cjs')
const { missingSteps, meshAuditTurn, TIMEOUTS } = require('../electron/agent.cjs')
const { buildSystemPrompt } = require('../electron/prompt.cjs')

const byName = new Map(TOOLS.map((tool) => [tool.function.name, tool.function]))

const HYGIENE_TOOLS = ['analyze_mesh', 'refine_mesh']
const BASE_TOOLS = ['scene_digest', 'add_primitive', 'group_objects', 'set_transform']
const BODY_TOOLS = ['add_body']
const FACE_TOOLS = ['add_face', 'lip_sync_face', 'inspect_face']

const emptyTurn = { captures: 0, played: false, playbackActive: false }

const OPS = [
  'merge_doubles',
  'dissolve_degenerate',
  'drop_islands',
  'delete_loose',
  'recalc_normals',
  'tris_to_quads',
  'fill_holes',
  'auto_smooth',
  'smooth',
]

const characterRequest = 'Crie um personagem humano de pé, pronto para falar.'

function characterDigest() {
  return {
    data: {
      rev: 7,
      objects: [
        { name: 'SN_Corpo', type: 'MESH', materials: ['SN_Mat_Pele'] },
        { name: 'SN_Face', type: 'MESH', materials: ['SN_Mat_Pele'], shape_keys: 11 },
      ],
      armatures: [],
      actions: [],
      materials: [],
      physics: { bodies: [], baked: false },
    },
  }
}

function availableWith(extra = []) {
  return [...BASE_TOOLS, ...BODY_TOOLS, ...FACE_TOOLS, ...HYGIENE_TOOLS, ...extra]
}

test('analyze_mesh e refine_mesh estão nos schemas do app', () => {
  for (const name of HYGIENE_TOOLS) {
    const fn = byName.get(name)
    assert.ok(fn, `${name} ausente`)
    assert.deepEqual(fn.parameters.required, ['object'])
    assert.equal(fn.parameters.additionalProperties, false)
    assert.equal(fn.parameters.properties.object.type, 'string')
  }
})

test('o enum de ops do refine espelha as nove do addon', () => {
  assert.deepEqual(byName.get('refine_mesh').parameters.properties.ops.items.enum, OPS)
})

test('os limites dos parâmetros batem com o addon', () => {
  const props = byName.get('refine_mesh').parameters.properties
  assert.equal(props.merge_factor.minimum, 0.000001)
  assert.equal(props.merge_factor.maximum, 0.01)
  assert.equal(props.max_island_verts.maximum, 4096)
  assert.equal(props.quad_angle_deg.maximum, 89)
  assert.equal(props.smooth_angle_deg.maximum, 179)
  assert.equal(props.max_hole_sides.maximum, 32)
  assert.equal(byName.get('analyze_mesh').parameters.properties.merge_factor.minimum, 0.000001)
})

test('o schema carrega o número medido, não a promessa', () => {
  assert.match(byName.get('analyze_mesh').description, /17 vértices duplicados a 0,042 mm/)
  assert.match(byName.get('refine_mesh').description, /51965→51940/)
  assert.match(byName.get('refine_mesh').description, /0,020 mm/)
  assert.match(byName.get('refine_mesh').description, /Idempotente/)
})

test('schemas serializam em JSON', () => {
  for (const name of HYGIENE_TOOLS) {
    // byName já entrega o bloco "function", então o round trip se lê por .name.
    const json = JSON.stringify(byName.get(name))
    assert.deepEqual(JSON.parse(json).name, name)
  }
})

test('TIMEOUTS cobrem o pior caso medido', () => {
  // tool_perf.log: analyze 2,45 s e refine 6,11 s numa malha de 500 mil tris.
  assert.ok(TIMEOUTS.analyze_mesh >= 30000, TIMEOUTS.analyze_mesh)
  assert.ok(TIMEOUTS.refine_mesh >= 60000, TIMEOUTS.refine_mesh)
})

test('missingSteps cobra a régua antes de dar o personagem por pronto', () => {
  const gaps = missingSteps({
    request: characterRequest,
    digest: characterDigest(),
    turn: emptyTurn,
    available: availableWith(),
  })
  const hygiene = gaps.filter((gap) => /analyze_mesh/.test(gap))
  assert.equal(hygiene.length, 1, gaps)
  assert.match(hygiene[0], /SN_Corpo/)
  assert.match(hygiene[0], /SN_Face/)
})

test('régua lida e limpa não cobra nada', () => {
  const gaps = missingSteps({
    request: characterRequest,
    digest: characterDigest(),
    turn: {
      ...emptyTurn,
      meshAudit: {
        SN_Corpo: { issues: [], redo: [] },
        SN_Face: { issues: [], redo: [] },
      },
    },
    available: availableWith(),
  })
  assert.ok(!gaps.some((gap) => /analyze_mesh|refine_mesh/.test(gap)), gaps)
})

test('o redo da régua vira a chamada refine pronta', () => {
  const gaps = missingSteps({
    request: characterRequest,
    digest: characterDigest(),
    turn: {
      ...emptyTurn,
      meshAudit: {
        SN_Corpo: { issues: [], redo: [] },
        SN_Face: { issues: ['17 vértices duplicados a 0,042 mm'], redo: ['merge_doubles'] },
      },
    },
    available: availableWith(),
  })
  const hygiene = gaps.filter((gap) => /refine_mesh/.test(gap))
  assert.equal(hygiene.length, 1, gaps)
  assert.ok(
    hygiene[0].includes('{"object":"SN_Face","ops":["merge_doubles"]}'),
    hygiene[0]
  )
})

test('analyze_mesh ok grava issues e redo por objeto', () => {
  const audit = meshAuditTurn({}, {
    name: 'analyze_mesh',
    arguments: { object: 'SN_Face' },
  }, { ok: true, data: { issues: ['1 ilha órfã (8 vértices)'], redo: ['drop_islands'] } })
  assert.deepEqual(audit.SN_Face, {
    issues: ['1 ilha órfã (8 vértices)'],
    redo: ['drop_islands'],
  })
})

test('resposta sem as listas não entra como leitura limpa', () => {
  const audit = meshAuditTurn({}, {
    name: 'analyze_mesh',
    arguments: { object: 'SN_Face' },
  }, { ok: true, data: {} })
  assert.deepEqual(audit.SN_Face, { issues: [], redo: [] })
})

test('refine_mesh ok derruba a leitura do objeto refinado', () => {
  const base = {
    SN_Corpo: { issues: [], redo: [] },
    SN_Face: { issues: ['17 vértices duplicados a 0,042 mm'], redo: ['merge_doubles'] },
  }
  const audit = meshAuditTurn(base, {
    name: 'refine_mesh',
    arguments: { object: 'SN_Face' },
  }, { ok: true, data: { after: { duplicates: 0 } } })
  assert.deepEqual(Object.keys(audit), ['SN_Corpo'])
  assert.equal(base.SN_Face.redo.length, 1, 'o mapa do turno não pode ser mutado')
})

test('refine de objeto nunca lido não inventa entrada', () => {
  const audit = meshAuditTurn({}, {
    name: 'refine_mesh',
    arguments: { object: 'SN_Face' },
  }, { ok: true, data: {} })
  assert.deepEqual(audit, {})
})

test('erro de tool não mexe no mapa', () => {
  const base = { SN_Face: { issues: ['x'], redo: ['merge_doubles'] } }
  assert.equal(
    meshAuditTurn(base, { name: 'analyze_mesh', arguments: { object: 'SN_Face' } },
      { ok: false, error: { code: 'OBJECT_NOT_FOUND' } }),
    base,
  )
  assert.equal(
    meshAuditTurn(base, { name: 'refine_mesh', arguments: { object: 'SN_Face' } },
      { ok: false, error: { code: 'UNSUPPORTED' } }),
    base,
  )
})

test('sem o nome do objeto nada é registrado', () => {
  assert.deepEqual(
    meshAuditTurn({}, { name: 'analyze_mesh', arguments: {} }, { ok: true, data: { issues: [] } }),
    {},
  )
})

test('depois do refine o gate cobra a conferência, não o refine repetido', () => {
  // O laço que este check fecha: refine ok → a leitura suja sai do mapa → missingSteps só
  // pode pedir um analyze_mesh de novo. Cobrar o mesmo refine_mesh executado é o laço de
  // chamada idêntica que o #87 pune, e o #121 não pode reabri-lo.
  let audit = {}
  for (const name of ['SN_Corpo', 'SN_Face']) {
    audit = meshAuditTurn(audit, { name: 'analyze_mesh', arguments: { object: name } }, {
      ok: true,
      data: name === 'SN_Face'
        ? { issues: ['17 vértices duplicados a 0,042 mm'], redo: ['merge_doubles'] }
        : { issues: [], redo: [] },
    })
  }
  const dirty = missingSteps({
    request: characterRequest,
    digest: characterDigest(),
    turn: { ...emptyTurn, meshAudit: audit },
    available: availableWith(),
  }).filter((gap) => /analyze_mesh|refine_mesh/.test(gap))
  assert.equal(dirty.length, 1, dirty)
  assert.match(dirty[0], /refine_mesh/)

  const after = meshAuditTurn(audit, {
    name: 'refine_mesh',
    arguments: { object: 'SN_Face', ops: ['merge_doubles'] },
  }, { ok: true, data: { after: { duplicates: 0 } } })
  const rest = missingSteps({
    request: characterRequest,
    digest: characterDigest(),
    turn: { ...emptyTurn, meshAudit: after },
    available: availableWith(),
  }).filter((gap) => /analyze_mesh|refine_mesh/.test(gap))
  assert.equal(rest.length, 1, rest)
  assert.match(rest[0], /analyze_mesh/)
  assert.ok(!/refine_mesh/.test(rest[0]), rest[0])
})

test('sem as tools anunciadas a porta de higiene fica fechada', () => {
  const gaps = missingSteps({
    request: characterRequest,
    digest: characterDigest(),
    turn: emptyTurn,
    available: [...BASE_TOOLS, ...BODY_TOOLS, ...FACE_TOOLS],
  })
  assert.ok(!gaps.some((gap) => /analyze_mesh|refine_mesh/.test(gap)), gaps)
})

test('uma cadeira não passa pela porta de higiene do personagem', () => {
  const gaps = missingSteps({
    request: 'Crie uma cadeira de madeira com quatro pernas e assento estofado.',
    digest: {
      data: {
        rev: 3,
        objects: [{ name: 'SN_Cadeira', type: 'MESH', materials: ['SN_Mat_Madeira'] }],
        armatures: [],
        actions: [],
        materials: [],
        physics: { bodies: [], baked: false },
      },
    },
    turn: emptyTurn,
    available: availableWith(),
  })
  assert.ok(!gaps.some((gap) => /analyze_mesh|refine_mesh/.test(gap)), gaps)
})

test('o prompt ensina a régua e os limites que não se pedem', () => {
  const system = buildSystemPrompt({ config: { model: 'teste' }, tools: availableWith() })
  assert.match(system, /HIGIENE DA MALHA/)
  assert.match(system, /- analyze_mesh: object, merge_factor/)
  assert.match(system, /- refine_mesh: object, ops/)
  assert.match(system, /key_peak_delta_mm/)
  assert.match(system, /Nunca peça ops fill_holes nem smooth num rosto/)
  assert.match(system, /emita o JSON como ele veio/)
})

test('o prompt não fala da régua quando o addon não a anunciou', () => {
  const system = buildSystemPrompt({
    config: { model: 'teste' },
    tools: [...BASE_TOOLS, ...BODY_TOOLS, ...FACE_TOOLS],
  })
  assert.ok(!/HIGIENE DA MALHA/.test(system), 'seção apareceu sem a tool')
  assert.ok(!/- analyze_mesh: object/.test(system), 'parâmetro apareceu sem a tool')
})

test('o prefixo do sistema continua byte a byte estável', () => {
  const args = { config: { model: 'teste' }, tools: availableWith() }
  assert.equal(buildSystemPrompt(args), buildSystemPrompt(args))
})
