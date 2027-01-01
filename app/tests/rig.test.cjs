const test = require('node:test')
const assert = require('node:assert')
const { TOOLS } = require('../electron/toolschemas.cjs')
const { missingSteps, unknownToolHint } = require('../electron/agent.cjs')
const { buildStatePrompt, buildSystemPrompt } = require('../electron/prompt.cjs')

const byName = new Map(TOOLS.map((tool) => [tool.function.name, tool.function]))

const RIG_TOOLS = ['add_armature', 'bind_armature', 'pose_bone']
const BASE_TOOLS = [
  'scene_digest',
  'group_objects',
  'keyframe_object',
  'set_frame',
  'add_rigid_body',
  'bake_physics',
  'control_playback',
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

test('schemas expõem as tools de rig com parâmetros exigidos', () => {
  for (const name of RIG_TOOLS) {
    assert.ok(byName.has(name), `schema ausente: ${name}`)
  }
  const add = byName.get('add_armature')
  assert.deepEqual(add.parameters.properties.type.enum, ['humanoid', 'custom'])
  const bone = add.parameters.properties.bones.items
  assert.deepEqual(bone.required, ['name', 'head_m', 'tail_m'])
  assert.equal(bone.properties.head_m.minItems, 3)
  const bind = byName.get('bind_armature')
  assert.deepEqual(bind.parameters.required, ['armature', 'objects'])
  assert.deepEqual(bind.parameters.properties.mode.enum, ['auto', 'rigid', 'envelope', 'empty'])
  const pose = byName.get('pose_bone')
  assert.deepEqual(pose.parameters.required, ['armature'])
  const item = pose.parameters.properties.poses.items
  assert.deepEqual(item.required, ['bone'])
  assert.ok(item.properties.rotation_deg)
  assert.ok(pose.parameters.properties.action_name)
  assert.ok(pose.parameters.properties.clear)
})

test('prompt de personagem articulado mostra ossos, pose e armadura no digest', () => {
  const digest = digestWith({
    object_count: 2,
    objects: [
      {
        name: 'SN_Personagem',
        type: 'MESH',
        location_m: [0, 0, 0.85],
        dimensions_m: [0.6, 0.3, 1.7],
        materials: [],
        uv_layers: [],
        armature: 'SN_Personagem_Rig',
        vertex_groups: 20,
      },
      {
        name: 'SN_Personagem_Rig',
        type: 'ARMATURE',
        location_m: [0, 0, 0],
        dimensions_m: [0.6, 0.3, 1.7],
        materials: [],
        uv_layers: [],
      },
    ],
    armatures: [
      {
        name: 'SN_Personagem_Rig',
        bone_count: 20,
        bones: [{ name: 'root' }, { name: 'thigh.L' }, { name: 'head' }],
        pose: [{ bone: 'thigh.L', rotation_deg: [25.0, 0.0, 0.0] }],
        action: 'SN_Andar',
        action_range: [1.0, 24.0],
      },
    ],
  })
  const state = buildStatePrompt({
    digest,
    plan: [],
    config: { model: 'teste' },
    tools: [...BASE_TOOLS, ...RIG_TOOLS],
  })
  assert.match(state, /ARMADURAS/)
  assert.match(state, /SN_Personagem_Rig: 20 ossos/)
  assert.match(state, /pose atual: thigh\.L 25\.0\/0\.0\/0\.0°/)
  assert.match(state, /ação SN_Andar \[1–24\]/)
  assert.match(state, /armadura SN_Personagem_Rig \(20 grupos\)/)
  assert.doesNotMatch(state, /- SN_Personagem_Rig \(ARMATURE\)/)
  const system = buildSystemPrompt({
    config: { model: 'teste' },
    tools: [...BASE_TOOLS, ...RIG_TOOLS],
  })
  assert.match(system, /PERSONAGEM ARTICULADO \(OSSOS\)/)
  assert.match(system, /add_armature/)
  assert.match(system, /bind_armature/)
  assert.match(system, /pose_bone/)
  assert.match(system, /- add_armature: type/)
  assert.match(system, /- bind_armature: armature/)
  assert.match(system, /- pose_bone: armature/)
})

test('sem as tools de rig o prompt não ensina ossos', () => {
  const system = buildSystemPrompt({
    config: { model: 'teste' },
    tools: BASE_TOOLS,
  })
  assert.doesNotMatch(system, /PERSONAGEM ARTICULADO/)
  assert.doesNotMatch(system, /- add_armature:/)
  assert.match(system, /- keyframe_object: object/)
})

test('pedido com ossos exige armature, bind e pose em vez de keyframe', () => {
  const available = [...BASE_TOOLS, ...RIG_TOOLS]
  const gaps = missingSteps({
    request: 'Crie o esqueleto do personagem e anime o caminhando com ossos.',
    digest: digestWith(),
    turn: emptyTurn,
    available,
  })
  assert.ok(gaps.some((gap) => /add_armature/.test(gap)), gaps)
  assert.ok(!gaps.some((gap) => /keyframe_object/.test(gap)), gaps)
})

test('rig criado sem vínculo cobra bind e pose', () => {
  const available = [...BASE_TOOLS, ...RIG_TOOLS]
  const gaps = missingSteps({
    request: 'Anime o personagem com ossos.',
    digest: digestWith({
      objects: [{ name: 'SN_Personagem', type: 'MESH' }],
      armatures: [{ name: 'SN_Personagem_Rig', bone_count: 20, bones: [], pose: [] }],
    }),
    turn: emptyTurn,
    available,
  })
  assert.ok(gaps.some((gap) => /bind_armature/.test(gap)), gaps)
  assert.ok(gaps.some((gap) => /pose_bone/.test(gap)), gaps)
  assert.ok(!gaps.some((gap) => /keyframe_object/.test(gap)), gaps)
})

test('rig ligado e animado não gera lacuna', () => {
  const available = [...BASE_TOOLS, ...RIG_TOOLS]
  const gaps = missingSteps({
    request: 'Anime o personagem com ossos.',
    digest: digestWith({
      actions: ['SN_Andar'],
      objects: [
        { name: 'SN_Personagem', type: 'MESH', armature: 'SN_Personagem_Rig' },
        {
          name: 'SN_Personagem_Rig',
          type: 'ARMATURE',
          action: 'SN_Andar',
          action_range: [1, 24],
        },
      ],
      armatures: [
        {
          name: 'SN_Personagem_Rig',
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

test('sem addon de rig não cobra ossos', () => {
  const gaps = missingSteps({
    request: 'Crie o esqueleto do personagem e anime com ossos.',
    digest: digestWith(),
    turn: emptyTurn,
    available: BASE_TOOLS,
  })
  assert.ok(!gaps.some((gap) => /add_armature/.test(gap)), gaps)
})

test('tool inventada de osso aponta pose_bone', () => {
  const hint = unknownToolHint('animate_bones', ['SN_Personagem'])
  assert.match(hint, /pose_bone/)
  assert.match(hint, /SN_Personagem/)
})
