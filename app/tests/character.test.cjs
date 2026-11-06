const test = require('node:test')
const assert = require('node:assert')
const { TOOLS } = require('../electron/toolschemas.cjs')
const { missingSteps, unknownToolHint } = require('../electron/agent.cjs')
const { buildSystemPrompt } = require('../electron/prompt.cjs')

const byName = new Map(TOOLS.map((tool) => [tool.function.name, tool.function]))

const BODY_TOOLS = ['add_body']
const RIG_TOOLS = ['add_armature', 'bind_armature', 'pose_bone']
const FACE_TOOLS = ['add_face', 'lip_sync_face', 'inspect_face', 'set_face_pose', 'lip_sync']
const HAIR_TOOLS = ['add_hair']
const BASE_TOOLS = [
  'scene_digest',
  'add_primitive',
  'create_material',
  'assign_material',
  'group_objects',
  'set_transform',
  'keyframe_object',
  'set_frame',
]

const emptyTurn = { captures: 0, played: false, playbackActive: false }

function digestWith(overrides = {}) {
  return {
    data: {
      rev: 5,
      object_count: 2,
      frame: 1,
      frame_range: [1, 24],
      fps: 24,
      actions: [],
      material_details: [],
      materials: [],
      objects: [],
      armatures: [],
      physics: { bodies: [], baked: false },
      ...overrides,
    },
  }
}

test('schema de add_body traz altura, cabeça e pele com o contrato do rosto', () => {
  assert.ok(byName.has('add_body'), 'schema ausente: add_body')
  const body = byName.get('add_body')
  const props = body.parameters.properties
  assert.equal(body.parameters.additionalProperties, false)
  assert.equal(props.height_m.minimum, 0.3)
  assert.equal(props.height_m.maximum, 2.6)
  assert.equal(props.subdivision.minimum, 0)
  assert.equal(props.subdivision.maximum, 2)
  assert.equal(props.head.type, 'boolean')
  assert.equal(props.skin_color.pattern, '^#[0-9A-Fa-f]{6}$')
  assert.equal(props.location_m.maxItems, 3)
  assert.equal(props.rotation_deg.maxItems, 3)
  assert.match(body.description, /landmarks_m/)
  assert.match(body.description, /face_base_m/)
  assert.match(body.description, /face_scale/)
  assert.match(body.description, /add_face/)
  assert.match(body.description, /add_armature/)
  assert.match(props.height_m.description, /topo da cabe[cç]a/i)
})

test('add_face encaixa no pescoço medido do corpo e recusa segunda cabeça', () => {
  const face = byName.get('add_face')
  const props = face.parameters.properties
  assert.equal(face.parameters.additionalProperties, false)
  assert.ok(props.target, 'schema de add_face sem target')
  assert.match(props.target.description, /add_body head:false/)
  assert.match(props.target.description, /"none"/)
  assert.match(props.location_m.description, /Só vale sem encaixe/)
  assert.match(props.scale.description, /Só vale sem encaixe/)
  assert.match(face.description, /0,37 m/)
  assert.doesNotMatch(face.description, /0,33 m/)
  assert.match(face.description, /gola/)
  assert.match(face.description, /mede o pescoço/)
  assert.match(face.description, /HEAD_EXISTS/)
})

test('corpo sem cabeça na cena faz a lacuna de rosto pedir add_face com target', () => {
  const gaps = missingSteps({
    request: 'Crie um personagem humano com rosto.',
    digest: digestWith({ objects: [{ name: 'SN_Corpo', type: 'MESH', materials: ['SN_Mat_Pele'] }] }),
    turn: emptyTurn,
    available: [...BASE_TOOLS, ...BODY_TOOLS, ...FACE_TOOLS],
  })
  assert.ok(gaps.some((gap) => /add_face \{"target":"SN_Corpo"\}/.test(gap)), gaps)
})

test('schema de add_hair exige o alvo e fecha as propriedades', () => {
  assert.ok(byName.has('add_hair'), 'schema ausente: add_hair')
  const hair = byName.get('add_hair')
  const props = hair.parameters.properties
  assert.deepEqual(hair.parameters.required, ['target'])
  assert.equal(hair.parameters.additionalProperties, false)
  assert.deepEqual(Object.keys(props).sort(), [
    'color',
    'coverage',
    'curl',
    'length_m',
    'name',
    'part',
    'strands',
    'target',
    'volume',
  ])
  assert.equal(props.length_m.minimum, 0)
  assert.equal(props.length_m.maximum, 1.6)
  assert.equal(props.coverage.minimum, 0.35)
  assert.equal(props.strands.maximum, 60)
  assert.deepEqual(props.part.enum, ['center', 'left', 'right'])
  assert.equal(props.color.pattern, '^#[0-9A-Fa-f]{6}$')
})

test('add_hair se apresenta como a única tool de cabelo e explica o comprimento', () => {
  const hair = byName.get('add_hair')
  assert.match(hair.description, /Única tool de cabelo/)
  assert.match(hair.description, /crânio MEDIDO/)
  assert.match(hair.description, /esfera achatada/)
  assert.match(hair.description, /delete_object/)
  assert.match(hair.parameters.properties.length_m.description, /topo da cabe[cç]a at[ée] a ponta/)
  assert.match(hair.parameters.properties.target.description, /add_body/)
  assert.match(hair.parameters.properties.target.description, /add_face/)
})

test('personagem com cabelo cobra add_hair no alvo que já tem cabeça', () => {
  const gaps = missingSteps({
    request: 'Crie um personagem humano com cabelo longo e ondulado.',
    digest: digestWith({ objects: [{ name: 'SN_Corpo', type: 'MESH', materials: ['SN_Mat_Pele'] }] }),
    turn: emptyTurn,
    available: [...BASE_TOOLS, ...BODY_TOOLS, ...FACE_TOOLS, ...HAIR_TOOLS],
  })
  assert.ok(gaps.some((gap) => /add_hair \{"target":"SN_Corpo"\}/.test(gap)), gaps)
  assert.ok(gaps.every((gap) => !/create_material/.test(gap)), gaps)
})

test('cabelo na cena fecha a lacuna; sem add_hair ou sem cabeça não se cobra cabelo', () => {
  const already = missingSteps({
    request: 'Ajuste o cabelo do personagem.',
    digest: digestWith({
      objects: [
        { name: 'SN_Corpo', type: 'MESH', materials: ['SN_Mat_Pele'] },
        { name: 'SN_Cabelo', type: 'MESH', materials: ['SN_Mat_Cabelo'] },
      ],
    }),
    turn: emptyTurn,
    available: [...BASE_TOOLS, ...BODY_TOOLS, ...HAIR_TOOLS],
  })
  assert.ok(!already.some((gap) => /add_hair/.test(gap)), already)

  const noTool = missingSteps({
    request: 'Crie um personagem humano com cabelo.',
    digest: digestWith({ objects: [{ name: 'SN_Corpo', type: 'MESH', materials: ['SN_Mat_Pele'] }] }),
    turn: emptyTurn,
    available: [...BASE_TOOLS, ...BODY_TOOLS],
  })
  assert.ok(!noTool.some((gap) => /add_hair/.test(gap)), noTool)

  const noHead = missingSteps({
    request: 'Pinte o cabelo do objeto.',
    digest: digestWith({ objects: [{ name: 'SN_Caixa', type: 'MESH', materials: [] }] }),
    turn: emptyTurn,
    available: [...BASE_TOOLS, ...HAIR_TOOLS],
  })
  assert.ok(!noHead.some((gap) => /add_hair/.test(gap)), noHead)
})

test('pedido de gente sem corpo cobra add_body, não primitivas', () => {
  const available = [...BASE_TOOLS, ...BODY_TOOLS]
  const gaps = missingSteps({
    request: 'Crie um personagem humano de pé na sala.',
    digest: digestWith(),
    turn: emptyTurn,
    available,
  })
  assert.ok(gaps.some((gap) => /add_body/.test(gap)), gaps)
  assert.ok(gaps.some((gap) => /nunca empilhe cubos/.test(gap)), gaps)
})

test('corpo existente ou pele humana já montada não gera lacuna', () => {
  const available = [...BASE_TOOLS, ...BODY_TOOLS]
  const cases = [
    [{ name: 'SN_Corpo_1', type: 'MESH', materials: [] }],
    [{ name: 'SN_Humano', type: 'MESH', materials: ['SN_Mat_Pele'] }],
  ]
  for (const objects of cases) {
    const gaps = missingSteps({
      request: 'Deixe o personagem pronto e pinte a pele.',
      digest: digestWith({ objects }),
      turn: emptyTurn,
      available,
    })
    assert.ok(!gaps.some((gap) => /add_body/.test(gap)), `${objects[0].name}: ${gaps}`)
  }
})

test('cubos e esferas soltos no lugar de gente ainda cobram add_body', () => {
  const gaps = missingSteps({
    request: 'Faça um boneco com cabeça, corpo e pernas.',
    digest: digestWith({
      objects: [
        { name: 'SN_Cabeça', type: 'MESH', materials: ['SN_Mat_Pele_Clar'] },
        { name: 'SN_TrONCO', type: 'MESH', materials: [] },
      ],
    }),
    turn: emptyTurn,
    available: [...BASE_TOOLS, ...BODY_TOOLS],
  })
  assert.ok(gaps.some((gap) => /add_body/.test(gap)), gaps)
})

test('sem add_body no addon não se cobra o corpo humano', () => {
  const gaps = missingSteps({
    request: 'Crie um personagem humano.',
    digest: digestWith(),
    turn: emptyTurn,
    available: BASE_TOOLS,
  })
  assert.ok(!gaps.some((gap) => /add_body/.test(gap)), gaps)
})

test('personagem animado pede ossos em vez de keyframe na malha', () => {
  const available = [...BASE_TOOLS, ...BODY_TOOLS, ...RIG_TOOLS]
  const gaps = missingSteps({
    request: 'Anime o personagem andando.',
    digest: digestWith(),
    turn: emptyTurn,
    available,
  })
  assert.ok(gaps.some((gap) => /add_armature/.test(gap)), gaps)
  assert.ok(gaps.some((gap) => /add_body/.test(gap)), gaps)
  assert.ok(!gaps.some((gap) => /keyframe_object/.test(gap)), gaps)
})

test('personagem com corpo, rig e ação não deixa lacuna', () => {
  const available = [...BASE_TOOLS, ...BODY_TOOLS, ...RIG_TOOLS]
  const gaps = missingSteps({
    request: 'Anime o personagem andando.',
    digest: digestWith({
      actions: ['SN_Andar'],
      objects: [
        { name: 'SN_Corpo_1', type: 'MESH', materials: ['SN_Mat_Pele'], armature: 'SN_Corpo_Rig' },
        { name: 'SN_Corpo_Rig', type: 'ARMATURE', action: 'SN_Andar', action_range: [1, 24] },
      ],
      armatures: [
        {
          name: 'SN_Corpo_Rig',
          bone_count: 20,
          bones: [],
          pose: [{ bone: 'thigh.L', rotation_deg: [25, 0, 0] }],
          action: 'SN_Andar',
          action_range: [1, 24],
        },
      ],
    }),
    turn: emptyTurn,
    available,
  })
  assert.deepEqual(gaps, [])
})

test('prompt com add_body ensina gente e o socket do rosto', () => {
  const system = buildSystemPrompt({
    digest: digestWith(),
    plan: [],
    config: { model: 'teste' },
    tools: [...BASE_TOOLS, ...BODY_TOOLS, ...FACE_TOOLS, ...RIG_TOOLS],
    request: 'Crie um personagem humano com rosto e cabelo.',
  })
  assert.match(system, /PERSONAGEM HUMANO/)
  assert.match(system, /- add_body: name, height_m/)
  assert.match(system, /face_base_m/)
  assert.match(system, /face_scale/)
  assert.match(system, /olhando para -Y/)
  assert.match(system, /duas cabeças/)
  assert.match(system, /0,37 m/)
  assert.doesNotMatch(system, /0,33 m/)
})

test('com add_hair o prompt ensina a casca no crânio e proíbe a esfera', () => {
  const system = buildSystemPrompt({
    digest: digestWith(),
    plan: [],
    config: { model: 'teste' },
    tools: [...BASE_TOOLS, ...BODY_TOOLS, ...FACE_TOOLS, ...RIG_TOOLS, ...HAIR_TOOLS],
    request: 'Crie um personagem humano com rosto e cabelo.',
  })
  assert.match(system, /CABELO\n- Cabelo é add_hair, e só add_hair/)
  assert.match(system, /mede o crânio na malha do alvo/)
  assert.match(system, /esfera achatada com material "hair" sobre o crânio não é cabelo/)
  assert.match(system, /cabelo é a casca de add_hair/)
  assert.match(system, /OBJECT_EXISTS no nome do cabelo NÃO é sinal para apagar o rosto/)
  assert.match(system, /- add_hair: target \(obrigatório\), name, length_m/)
  assert.doesNotMatch(system, /sphere achatado/)
})

test('sem add_hair o prompt admite que falta a tool em vez de mandar esferar a cabeça', () => {
  const system = buildSystemPrompt({
    digest: digestWith(),
    plan: [],
    config: { model: 'teste' },
    tools: [...BASE_TOOLS, ...BODY_TOOLS, ...FACE_TOOLS],
    request: 'Crie um personagem humano com cabelo.',
  })
  assert.doesNotMatch(system, /CABELO\n- Cabelo é add_hair/)
  assert.doesNotMatch(system, /- add_hair:/)
  assert.match(system, /Este addon não anunciou add_hair/)
})

test('sem add_body o prompt não ensina o caminho de gente', () => {
  const system = buildSystemPrompt({
    digest: digestWith(),
    plan: [],
    config: { model: 'teste' },
    tools: [...BASE_TOOLS, ...FACE_TOOLS],
    request: 'Crie um personagem humano.',
  })
  assert.doesNotMatch(system, /PERSONAGEM HUMANO/)
  assert.doesNotMatch(system, /- add_body:/)
})

test('tool inventada de gente aponta add_body, não add_primitive', () => {
  const hint = unknownToolHint('create_human', ['SN_Cubo'])
  assert.match(hint, /Use add_body/)
  assert.doesNotMatch(hint, /Use add_primitive/)
  assert.match(hint, /nunca empilhe primitivas/)
})

test('tool inventada de rosto aponta add_face encaixado no pescoço do corpo', () => {
  const hint = unknownToolHint('add_human_face', [])
  assert.match(hint, /Use add_face/)
  assert.match(hint, /"target"/)
  assert.match(hint, /pesco[cç]o/)
  assert.doesNotMatch(hint, /Use add_primitive/)
})

test('tool inventada de cabelo aponta add_hair, não add_face nem esfera', () => {
  const hint = unknownToolHint('create_hair_style', ['SN_Corpo'])
  assert.match(hint, /Use add_hair/)
  assert.match(hint, /crânio medido/)
  assert.doesNotMatch(hint, /Use add_face/)
  assert.doesNotMatch(hint, /Use add_primitive/)
})

test('osso continua sendo pose_bone mesmo no corpo humano', () => {
  const hint = unknownToolHint('rotate_human_bones', ['SN_Corpo_1'])
  assert.match(hint, /Use pose_bone/)
  assert.match(hint, /SN_Corpo_1/)
})
