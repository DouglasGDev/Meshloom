const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')

const { frameCues, runLipSyncTool, rhubarbAvailable } = require('../electron/lip.cjs')
const { analyzeSpeech, pcm16Wav, RHUBARB_EXE } = require('../electron/rhubarb.cjs')
const { TOOLS } = require('../electron/toolschemas.cjs')
const { Agent, missingSteps, appToolKind } = require('../electron/agent.cjs')
const { buildStatePrompt, buildSystemPrompt } = require('../electron/prompt.cjs')

const emptyTurn = { captures: 0, played: false, playbackActive: false }

function agentWith(tools) {
  return new Agent({
    bridge: { info: { tools } },
    emit: () => {},
    getConfig: () => ({ provider: 'ollama', model: 'gemma4:latest' }),
    session: { id: 'test' },
  })
}

test('frameCues converte segundos em frames inteiros e fecha bocas curtas', () => {
  const cues = frameCues(
    [
      { start_s: 0, end_s: 0.02, viseme: 'A' },
      { start_s: 0.02, end_s: 0.021, viseme: 'B' },
      { start_s: 0.021, end_s: 0.09, viseme: 'C' },
    ],
    24,
    0
  )
  assert.deepEqual(
    cues.map((cue) => [cue.start_s, cue.end_s]),
    [
      [0, 0.0417],
      [0.0417, 0.0833],
      [0.0833, 0.125],
    ]
  )
  assert.ok(cues.every((cue) => cue.end_s > cue.start_s))
  assert.ok(cues.every((cue) => cue.weight === 1))
  assert.deepEqual(
    cues.map((cue) => cue.viseme),
    ['A', 'B', 'C']
  )
})

test('frameCues não deixa cue de meio frame virar boca de duração zero', () => {
  const cues = frameCues([{ start_s: 1.004, end_s: 1.005, viseme: 'X' }], 30, 0)
  assert.ok(cues[0].end_s > cues[0].start_s)
  assert.equal(cues[0].start_s, 1)
  assert.equal(cues[0].end_s, 1.0333)
})

test('runLipSyncTool analisa o áudio e grava os visemes no Blender', async () => {
  const calls = []
  const result = await runLipSyncTool(
    {
      object: 'SN_Face',
      audio: 'C:/voz/fala.mp3',
      fps: 30,
      frame_start: 10,
      action_name: 'SN_Face_Fala',
    },
    {
      analyzer: async ({ audioPath }) => {
        assert.equal(audioPath, 'C:/voz/fala.mp3')
        return {
          cues: [
            { start_s: 0, end_s: 0.2, viseme: 'D' },
            { start_s: 0.2, end_s: 0.5, viseme: 'A' },
          ],
          duration_s: 0.5,
          source_format: 'mp3',
        }
      },
      callBlender: async (name, args) => {
        calls.push({ name, args })
        return {
          ok: true,
          sceneRev: 7,
          data: { action: 'SN_Face_Fala', action_range: [10, 25] },
          changed: { added: [], modified: ['SN_Face'], removed: [] },
        }
      },
    }
  )
  assert.equal(result.ok, true)
  assert.equal(result.sceneRev, 7)
  assert.equal(result.data.modified, undefined)
  assert.deepEqual(result.changed.modified, ['SN_Face'])
  assert.equal(calls.length, 1)
  assert.equal(calls[0].name, 'lip_sync_face')
  assert.equal(calls[0].args.object, 'SN_Face')
  assert.equal(calls[0].args.frame_start, 10)
  assert.equal(calls[0].args.fps, 30)
  assert.equal(calls[0].args.interpolation, 'LINEAR')
  assert.equal(calls[0].args.action_name, 'SN_Face_Fala')
  assert.deepEqual(
    calls[0].args.cues.map((cue) => [cue.start_s, cue.end_s]),
    [
      [0, 0.2],
      [0.2, 0.5],
    ]
  )
  assert.equal(result.data.cue_count, 2)
  assert.equal(result.data.duration_s, 0.5)
  assert.equal(result.data.action_range[0], 10)
  assert.match(result.summary, /2 bocas sincronizadas/)
  assert.match(result.summary, /frames 10–25/)
})

test('runLipSyncTool devolve o frame sugerido da boca aberta', async () => {
  const result = await runLipSyncTool(
    { object: 'SN_Face', audio: 'C:/voz/fala.mp3', fps: 30 },
    {
      analyzer: async () => ({
        cues: [{ start_s: 0.5, end_s: 0.9, viseme: 'D' }],
        duration_s: 4.94,
      }),
      callBlender: async () => ({
        ok: true,
        sceneRev: 4,
        data: {
          action: 'SN_Fala_Meshloom',
          action_range: [1, 149],
          suggested_frame: 118,
          suggested_viseme: 'SN_Mouth_D',
        },
      }),
    }
  )
  assert.equal(result.ok, true)
  assert.equal(result.data.suggested_frame, 118)
  assert.equal(result.data.suggested_viseme, 'SN_Mouth_D')
  assert.match(result.summary, /set_frame \{"frame":118\}/)
  const semSugestao = await runLipSyncTool(
    { object: 'SN_Face', audio: 'C:/voz/fala.mp3', fps: 30 },
    {
      analyzer: async () => ({ cues: [{ start_s: 0, end_s: 0.2, viseme: 'A' }], duration_s: 0.2 }),
      callBlender: async () => ({ ok: true, sceneRev: 2, data: { action_range: [1, 6] } }),
    }
  )
  assert.equal(semSugestao.data.suggested_frame, null)
  assert.match(semSugestao.summary, /Posicione a câmera, ilumine a cena com add_light/)
})

test('runLipSyncTool repassa blink e blink_every_s para o addon', async () => {
  let args = null
  const result = await runLipSyncTool(
    { object: 'SN_Face', audio: 'fala.wav', blink: false, blink_every_s: 1.5 },
    {
      analyzer: async () => ({
        cues: [{ start_s: 0, end_s: 0.2, viseme: 'D' }],
        duration_s: 0.2,
      }),
      callBlender: async (name, payload) => {
        args = payload
        return { ok: true, sceneRev: 3, data: { action_range: [1, 7] } }
      },
    }
  )
  assert.equal(args.blink, false)
  assert.equal(args.blink_every_s, 1.5)
  assert.equal(result.data.blink_frames.length, 0)
  const semBlink = await runLipSyncTool(
    { object: 'SN_Face', audio: 'fala.wav' },
    {
      analyzer: async () => ({
        cues: [{ start_s: 0, end_s: 0.2, viseme: 'D' }],
        duration_s: 0.2,
      }),
      callBlender: async (name, payload) => {
        args = payload
        return { ok: true, sceneRev: 3, data: { action_range: [1, 7] } }
      },
    }
  )
  assert.equal(args.blink, undefined, 'blink não enviado não deve chegar ao addon')
  assert.equal(args.blink_every_s, undefined)
  assert.equal(semBlink.ok, true)
})

test('runLipSyncTool conta as piscadas no resumo', async () => {
  async function comBlink(frames) {
    return runLipSyncTool(
      { object: 'SN_Face', audio: 'fala.wav' },
      {
        analyzer: async () => ({
          cues: [{ start_s: 0, end_s: 0.2, viseme: 'D' }],
          duration_s: 0.2,
        }),
        callBlender: async () => ({
          ok: true,
          sceneRev: 3,
          data: { action_range: [1, 7], blink_frames: frames },
        }),
      }
    )
  }
  assert.match((await comBlink([91])).summary, /1 piscada,/)
  assert.match((await comBlink([31, 61, 91])).summary, /3 piscadas,/)
  assert.doesNotMatch((await comBlink([])).summary, /piscada/)
})

test('runLipSyncTool recusa blink e blink_every_s inválidos', async () => {
  const analyzer = async () => ({
    cues: [{ start_s: 0, end_s: 0.2, viseme: 'D' }],
    duration_s: 0.2,
  })
  const callBlender = async () => ({ ok: true, sceneRev: 1, data: {} })
  for (const args of [
    { object: 'SN_Face', audio: 'fala.wav', blink: 'sim' },
    { object: 'SN_Face', audio: 'fala.wav', blink_every_s: 0.2 },
    { object: 'SN_Face', audio: 'fala.wav', blink_every_s: 40 },
  ]) {
    const result = await runLipSyncTool(args, { analyzer, callBlender })
    assert.equal(result.ok, false, JSON.stringify(args))
    assert.equal(result.error.code, 'INVALID_PARAM', JSON.stringify(args))
  }
})

test('runLipSyncTool usa frame_start 1 e fps 24 por padrão', async () => {
  let args = null
  const result = await runLipSyncTool(
    { object: 'SN_Face', audio: 'fala.wav' },
    {
      analyzer: async () => ({
        cues: [{ start_s: 0, end_s: 0.25, viseme: 'B' }],
        duration_s: 0.25,
      }),
      callBlender: async (name, payload) => {
        args = payload
        return { ok: true, sceneRev: 3, data: { action: 'SN_Face_Talk', action_range: [1, 7] } }
      },
    }
  )
  assert.equal(result.ok, true)
  assert.equal(args.frame_start, 1)
  assert.equal(args.fps, 24)
  assert.equal(args.action_name, undefined)
})

test('runLipSyncTool propaga falha do analisador de fala', async () => {
  const result = await runLipSyncTool(
    { object: 'SN_Face', audio: 'vazio.wav' },
    {
      analyzer: async () => {
        const error = new Error('Nenhuma boca foi detectada na fala.')
        error.code = 'LIP_SYNC_FAILED'
        error.hint = 'Confira se o áudio tem fala audível.'
        throw error
      },
      callBlender: async () => {
        throw new Error('não deveria chamar o Blender')
      },
    }
  )
  assert.equal(result.ok, false)
  assert.equal(result.error.code, 'LIP_SYNC_FAILED')
  assert.match(result.error.message, /Nenhuma boca/)
  assert.match(result.error.hint, /fala audível/)
})

test('runLipSyncTool devolve o erro do Blender sem mascarar', async () => {
  const result = await runLipSyncTool(
    { object: 'SN_Face', audio: 'fala.wav' },
    {
      analyzer: async () => ({
        cues: [{ start_s: 0, end_s: 0.2, viseme: 'D' }],
        duration_s: 0.2,
      }),
      callBlender: async () => ({
        ok: false,
        sceneRev: 4,
        error: {
          code: 'OBJECT_NOT_FOUND',
          message: 'SN_Face não existe na cena.',
          hint: 'Chame add_face antes.',
        },
      }),
    }
  )
  assert.equal(result.ok, false)
  assert.equal(result.error.code, 'OBJECT_NOT_FOUND')
  assert.match(result.error.message, /SN_Face não existe/)
  assert.match(result.error.hint, /add_face/)
})

test('runLipSyncTool valida object, audio, fps e frame_start', async () => {
  const analyzer = async () => ({
    cues: [{ start_s: 0, end_s: 0.2, viseme: 'A' }],
    duration_s: 0.2,
  })
  const callBlender = async () => ({ ok: true, sceneRev: 1, data: {} })
  for (const args of [
    { audio: 'fala.wav' },
    { object: 'SN_Face' },
    { object: 'SN_Face', audio: 'fala.wav', fps: 0 },
    { object: 'SN_Face', audio: 'fala.wav', frame_start: 0 },
    { object: 'SN_Face', audio: 'fala.wav', fps: 24.5 },
  ]) {
    const result = await runLipSyncTool(args, { analyzer, callBlender })
    assert.equal(result.ok, false, JSON.stringify(args))
    assert.equal(result.error.code, 'INVALID_PARAM', JSON.stringify(args))
  }
  const unavailable = await runLipSyncTool({ object: 'SN_Face', audio: 'fala.wav' }, { analyzer })
  assert.equal(unavailable.ok, false)
  assert.equal(unavailable.error.code, 'LIP_SYNC_UNAVAILABLE')
})

test('pcm16Wav gera WAV mono 16 bits a partir do MP3 decodificado', () => {
  const left = new Float32Array([0, 0.5, -0.5])
  const right = new Float32Array([0, 0.5, -0.5])
  const buffer = pcm16Wav([left, right], 24000)
  assert.equal(buffer.length, 44 + 3 * 2)
  assert.equal(buffer.toString('ascii', 0, 4), 'RIFF')
  assert.equal(buffer.toString('ascii', 8, 12), 'WAVE')
  assert.equal(buffer.readUInt16LE(20), 1)
  assert.equal(buffer.readUInt16LE(22), 1)
  assert.equal(buffer.readUInt32LE(24), 24000)
  assert.equal(buffer.readUInt16LE(34), 16)
  assert.equal(buffer.readInt16LE(44), 0)
  assert.equal(buffer.readInt16LE(46), 16384)
  assert.equal(buffer.readInt16LE(48), -16383)
})

test('catálogo anuncia rosto, poses, inspeção e lip_sync', () => {
  const names = TOOLS.map((tool) => tool.function.name)
  for (const name of ['add_face', 'set_face_pose', 'lip_sync_face', 'inspect_face', 'lip_sync']) {
    assert.ok(names.includes(name), `faltou ${name}`)
  }
  const face = TOOLS.find((tool) => tool.function.name === 'add_face').function
  assert.ok(face.description.includes('A–H'))
  assert.deepEqual(face.parameters.properties.eye_color.enum, [
    'brown',
    'hazel',
    'green',
    'blue',
    'gray',
  ])
  const pose = TOOLS.find((tool) => tool.function.name === 'set_face_pose').function
  assert.deepEqual(pose.parameters.required, ['object'])
  const cues = TOOLS.find((tool) => tool.function.name === 'lip_sync_face').function
  assert.deepEqual(cues.parameters.required, ['object', 'cues'])
  assert.deepEqual(cues.parameters.properties.cues.items.properties.viseme.enum, [
    'A',
    'B',
    'C',
    'D',
    'E',
    'F',
    'G',
    'H',
    'X',
  ])
  const lip = TOOLS.find((tool) => tool.function.name === 'lip_sync').function
  assert.deepEqual(lip.parameters.required, ['object', 'audio'])
  assert.equal(appToolKind('lip_sync'), null)
  assert.equal(appToolKind('add_face'), null)
})

test('lip_sync só aparece com rosto e Rhubarb disponíveis', (t) => {
  // O Rhubarb não vem no clone: o teste simula a máquina com e sem ele.
  let installed = true
  const realExists = fs.existsSync
  t.mock.method(fs, 'existsSync', (file) => (file === RHUBARB_EXE ? installed : realExists(file)))
  assert.equal(rhubarbAvailable(), true)
  const withFace = agentWith(['scene_digest', 'add_face', 'lip_sync_face'])
    .getTools()
    .map((tool) => tool.function.name)
  assert.ok(withFace.includes('lip_sync'))
  const withoutFace = agentWith(['scene_digest', 'add_face'])
    .getTools()
    .map((tool) => tool.function.name)
  assert.ok(!withoutFace.includes('lip_sync'))
  installed = false
  const withoutRhubarb = agentWith(['scene_digest', 'add_face', 'lip_sync_face'])
    .getTools()
    .map((tool) => tool.function.name)
  assert.ok(!withoutRhubarb.includes('lip_sync'))
})

test('prompt ensina o pipeline de rosto e fala quando as tools existem', () => {
  const tools = [
    'scene_digest',
    'add_face',
    'set_face_pose',
    'lip_sync_face',
    'inspect_face',
    'lip_sync',
    'generate_voice',
    'add_audio',
  ]
  const digest = { data: { rev: 1, object_count: 0, objects: [], audio: [], fps: 24 } }
  const system = buildSystemPrompt({
    config: { model: 'teste' },
    tools,
  })
  assert.match(system, /ROSTO HUMANO E FALA/)
  assert.match(system, /add_face/)
  assert.match(system, /lip_sync/)
  assert.match(system, /Rhubarb/)
  assert.match(system, /- lip_sync: object, audio, frame_start, fps, action_name, blink, blink_every_s\./)
  const without = buildSystemPrompt({
    config: { model: 'teste' },
    tools: ['scene_digest', 'keyframe_object'],
  })
  assert.doesNotMatch(without, /ROSTO HUMANO E FALA/)
})

test('pedido de rosto com fala cobra add_face, voz e sincronia', () => {
  const available = [
    'scene_digest',
    'add_face',
    'set_face_pose',
    'lip_sync_face',
    'inspect_face',
    'lip_sync',
    'generate_voice',
    'list_voices',
    'add_audio',
    'add_camera',
    'render_camera',
  ]
  const gaps = missingSteps({
    request: 'Crie um rosto humano com animação de fala.',
    digest: { data: { objects: [], audio: [] } },
    turn: emptyTurn,
    available,
  })
  assert.ok(gaps.some((gap) => /add_face/.test(gap)), gaps)
  assert.ok(gaps.some((gap) => /generate_voice/.test(gap)), gaps)
  assert.ok(!gaps.some((gap) => /keyframe_object/.test(gap)), gaps)
  const done = missingSteps({
    request: 'Crie um rosto humano com animação de fala.',
    digest: {
      data: {
        objects: [
          {
            name: 'SN_Face',
            shape_keys: 10,
            shape_key_action: 'SN_Face_Fala',
            shape_key_action_range: [1, 60],
          },
        ],
        actions: [{ name: 'SN_Face_Fala' }],
        audio: [{ name: 'SN_Voz_Fala' }],
      },
    },
    turn: emptyTurn,
    available,
  })
  assert.ok(!done.some((gap) => /add_face/.test(gap)), done)
  assert.ok(!done.some((gap) => /lip_sync/.test(gap)), done)
})

test('missingSteps cobra lip_sync quando o rosto existe sem ação de fala', () => {
  const available = ['scene_digest', 'add_face', 'lip_sync_face', 'lip_sync']
  const gaps = missingSteps({
    request: 'Sincronize a fala do rosto com o áudio gerado.',
    digest: {
      data: {
        objects: [{ name: 'SN_Face', shape_keys: 10 }],
        audio: [{ name: 'SN_Voz' }],
      },
    },
    turn: emptyTurn,
    available,
  })
  assert.ok(gaps.some((gap) => /lip_sync/.test(gap)), gaps)
})

test('missingSteps cobra inspect_face depois de sincronizar a fala', () => {
  const available = [
    'scene_digest',
    'add_face',
    'lip_sync_face',
    'inspect_face',
    'lip_sync',
    'render_camera',
  ]
  const digest = {
    data: {
      objects: [
        { name: 'SN_Face', shape_keys: 10, shape_key_action: 'SN_Fala_Meshloom' },
      ],
      audio: [{ name: 'SN_Voz_Meshloom' }],
    },
  }
  const request =
    'Crie um rosto humano e sincronize a fala, confira com inspect_face e renderize a boca aberta.'
  const semConferir = missingSteps({
    request,
    digest,
    turn: { ...emptyTurn, faceLipSynced: true, faceSuggestedFrame: 118, renderedFrames: [118] },
    available,
  })
  assert.ok(semConferir.some((gap) => /inspect_face/.test(gap)), semConferir)
  const conferido = missingSteps({
    request,
    digest,
    turn: {
      ...emptyTurn,
      faceLipSynced: true,
      inspectedFace: true,
      faceSuggestedFrame: 118,
      renderedFrames: [118],
    },
    available,
  })
  assert.ok(!conferido.some((gap) => /inspect_face/.test(gap)), conferido)
})

test('missingSteps cobra render no frame da boca aberta', () => {
  const available = ['scene_digest', 'add_face', 'lip_sync_face', 'lip_sync', 'render_camera']
  const digest = {
    data: {
      objects: [{ name: 'SN_Face', shape_keys: 10, shape_key_action: 'SN_Fala_Meshloom' }],
      audio: [{ name: 'SN_Voz_Meshloom' }],
    },
  }
  const request =
    'Crie um rosto humano, sincronize a fala e renderize um frame com a boca aberta.'
  const bocaFechada = missingSteps({
    request,
    digest,
    turn: {
      ...emptyTurn,
      faceLipSynced: true,
      inspectedFace: true,
      faceSuggestedFrame: 118,
      renderedFrames: [149],
    },
    available,
  })
  const gap = bocaFechada.find((item) => /boca aberta/.test(item))
  assert.ok(gap, bocaFechada)
  assert.match(gap, /set_frame \{"frame":118\}/)
  assert.match(gap, /149/)
  const noFrameAberto = missingSteps({
    request,
    digest,
    turn: {
      ...emptyTurn,
      faceLipSynced: true,
      inspectedFace: true,
      faceSuggestedFrame: 118,
      renderedFrames: [120],
    },
    available,
  })
  assert.ok(!noFrameAberto.some((item) => /boca aberta/.test(item)), noFrameAberto)
})

test('render escuro volta como gap de iluminação', () => {
  const available = ['scene_digest', 'add_camera', 'add_light', 'render_camera']
  const digest = { data: { objects: [], audio: [], actions: [] } }
  const turn = {
    ...emptyTurn,
    renderedFrames: [12],
    renderBrightness: 0.154,
    renderHighlight: 0.169,
    renderSubject: 'SN_Face',
    renderDark: true,
    renderLights: 0,
  }
  const escuro = missingSteps({
    request: 'Renderize o rosto com a boca aberta.',
    digest,
    turn,
    available,
  })
  const gap = escuro.find((item) => /saiu escuro/.test(item))
  assert.ok(gap, escuro)
  assert.match(gap, /realce do assunto SN_Face 0\.169/)
  assert.match(gap, /brilho médio 0\.154/)
  assert.match(gap, /0 luz\(es\) na cena/)
  assert.match(gap, /add_light/)
  const quadro = missingSteps({
    request: 'Renderize o rosto com a boca aberta.',
    digest,
    turn: { ...turn, renderSubject: null },
    available,
  })
  const gapQuadro = quadro.find((item) => /saiu escuro/.test(item))
  assert.ok(gapQuadro && !/do assunto/.test(gapQuadro), gapQuadro)
  assert.match(gapQuadro, /realce 0\.169/)
  const claro = missingSteps({
    request: 'Renderize o rosto com a boca aberta.',
    digest,
    turn: { ...turn, renderBrightness: 0.805, renderHighlight: 0.9, renderDark: false },
    available,
  })
  assert.ok(!claro.some((item) => /saiu escuro/.test(item)), claro)
  const semMedida = missingSteps({
    request: 'Renderize o rosto com a boca aberta.',
    digest,
    turn: { ...turn, renderBrightness: null, renderHighlight: null, renderDark: null, renderLights: null },
    available,
  })
  assert.ok(!semMedida.some((item) => /saiu escuro/.test(item)), semMedida)
  const preto = missingSteps({
    request: 'Renderize o rosto com a boca aberta.',
    digest,
    turn: { ...turn, renderBrightness: 0, renderHighlight: 0 },
    available,
  })
  assert.ok(preto.some((item) => /realce do assunto SN_Face 0,/.test(item)), preto)
  const pedidoEscuro = missingSteps({
    request: 'Faça um retrato noturno, cena escura e dramática.',
    digest,
    turn,
    available,
  })
  assert.ok(!pedidoEscuro.some((item) => /saiu escuro/.test(item)), pedidoEscuro)
})

// Os dois números vêm da mesma cena medida no par isolado em 2026-10-31 (retrato a 2,4 m
// sobre fundo cinza): a média do quadro inverte o veredito nas duas pontas.
test('o realce decide o quadro escuro, não a média do quadro', () => {
  const available = ['scene_digest', 'add_camera', 'add_light', 'render_camera']
  const digest = { data: { objects: [], audio: [], actions: [] } }
  const request = 'Renderize o rosto com a boca aberta.'
  const retratoNoEscuro = missingSteps({
    request,
    digest,
    turn: {
      ...emptyTurn,
      renderedFrames: [9],
      renderBrightness: 0.243,
      renderHighlight: 0.804,
      renderDark: false,
      renderLights: 1,
    },
    available,
  })
  assert.ok(
    !retratoNoEscuro.some((item) => /saiu escuro/.test(item)),
    'assunto aceso com fundo escuro não é um render escuro'
  )
  const lavado = missingSteps({
    request,
    digest,
    turn: {
      ...emptyTurn,
      renderedFrames: [9],
      renderBrightness: 0.342,
      renderHighlight: 0.369,
      renderDark: true,
      renderLights: 0,
    },
    available,
  })
  assert.ok(
    lavado.some((item) => /saiu escuro/.test(item)),
    'mundo forte sem luz lava o quadro e continua sem assunto aceso'
  )
})

// O turno ao vivo de 2026-11-05: add_camera {"location_m":[0,0,1,5],
// "look_at":"SN_Face"} pousou a câmera dentro do crânio e o agente gastou três
// passos dobrando a energy de uma luz que jamais alcançaria o avesso da malha
// (realce 0,041 nos três). render_camera devolve dark_cause "camera" nesse caso
// e o gap tem de mandar recuar a câmera — nunca iluminar.
test('câmera dentro do assunto: o gap manda recuar o enquadramento, não iluminar', () => {
  const available = ['scene_digest', 'add_camera', 'add_light', 'set_transform', 'render_camera']
  const digest = { data: { objects: [], audio: [], actions: [] } }
  const request = 'Renderize o rosto com a boca aberta.'
  const selada = missingSteps({
    request,
    digest,
    turn: {
      ...emptyTurn,
      renderedFrames: [9],
      renderBrightness: 0.04,
      renderHighlight: 0.041,
      renderDark: true,
      renderDarkCause: 'camera',
      renderSubject: 'SN_Face',
      renderLights: 1,
    },
    available,
  })
  assert.ok(
    selada.some((item) => /ENQUADRAMENTO/.test(item) && /recue/.test(item)),
    'o gap nomeia o enquadramento e o recuo'
  )
  assert.ok(
    !selada.some((item) => /add_light/.test(item)),
    'com a câmera dentro do assunto o gap não manda iluminar'
  )
  const semLuz = missingSteps({
    request,
    digest,
    turn: {
      ...emptyTurn,
      renderedFrames: [9],
      renderBrightness: 0.04,
      renderHighlight: 0.041,
      renderDark: true,
      renderDarkCause: 'lights',
      renderSubject: 'SN_Face',
      renderLights: 0,
    },
    available,
  })
  assert.ok(
    semLuz.some((item) => /iluminar e renderizar/.test(item)),
    'o mesmo quadro escuro com a câmera de fora continua pedindo luz'
  )
  assert.ok(
    !semLuz.some((item) => /ENQUADRAMENTO/.test(item)),
    'sem dark_cause camera o gap não desvia o agente para o enquadramento'
  )
})

test('sem suggested_frame o gate da boca aberta não inventa o frame 0', () => {
  const available = ['scene_digest', 'add_face', 'lip_sync_face', 'lip_sync', 'render_camera']
  const gaps = missingSteps({
    request: 'Crie um rosto humano, sincronize a fala e renderize.',
    digest: {
      data: {
        objects: [{ name: 'SN_Face', shape_keys: 10, shape_key_action: 'SN_Fala_Meshloom' }],
        audio: [{ name: 'SN_Voz_Meshloom' }],
      },
    },
    turn: {
      ...emptyTurn,
      faceLipSynced: true,
      inspectedFace: true,
      faceSuggestedFrame: null,
      renderedFrames: [1],
    },
    available,
  })
  assert.ok(!gaps.some((item) => /boca aberta/.test(item)), gaps)
})

test('a régua de nomes do app é a do addon e aceita acentos', () => {
  const { NAME_PATTERN, MAT_NAME_PATTERN } = require('../electron/toolschemas.cjs')
  assert.equal(NAME_PATTERN, '^SN_[A-Za-z]\\w{1,63}$')
  assert.equal(MAT_NAME_PATTERN, '^SN_Mat_\\w{2,48}$')
  const audio = TOOLS.find((tool) => tool.function.name === 'add_audio').function
  assert.equal(audio.parameters.properties.name.pattern, NAME_PATTERN)
  assert.doesNotMatch(JSON.stringify(TOOLS), /\[A-Za-z0-9_\]\{1,63\}/, 'sobrou regex ASCII nos schemas')
  const system = buildSystemPrompt({
    config: { model: 'teste' },
    tools: ['scene_digest', 'add_audio'],
  })
  assert.match(system, /acentos do português são válidos/)
  assert.doesNotMatch(system, /A-Za-z0-9_\]\{1,63\}/)
})

test('schemas espelham piscadas e a medição de brilho', () => {
  const cues = TOOLS.find((tool) => tool.function.name === 'lip_sync_face').function
  assert.equal(cues.parameters.properties.blink.type, 'boolean')
  assert.equal(cues.parameters.properties.blink_every_s.minimum, 1)
  assert.equal(cues.parameters.properties.blink_every_s.maximum, 10)
  const lip = TOOLS.find((tool) => tool.function.name === 'lip_sync').function
  assert.ok(lip.parameters.properties.blink, 'faltou blink em lip_sync')
  assert.ok(lip.parameters.properties.blink_every_s, 'faltou blink_every_s em lip_sync')
  assert.match(lip.description, /piscadas automáticas/)
  const render = TOOLS.find((tool) => tool.function.name === 'render_camera').function
  assert.match(render.description, /brilho/)
  assert.match(render.description, /add_light/)
  assert.match(render.description, /dentro da caixa do assunto/)
})

test('prompt ensina a reagir a um render escuro', () => {
  const digest = { data: { rev: 1, object_count: 0, objects: [], audio: [], fps: 24 } }
  const tools = ['scene_digest', 'add_camera', 'add_light', 'configure_scene', 'render_camera']
  const system = buildSystemPrompt({
    config: { model: 'teste' },
    tools,
  })
  assert.match(system, /realce — a média dos 10% pixels mais claros dentro da caixa do assunto/)
  assert.match(system, /lava o fundo, sobe o realce do quadro e deixa o assunto no escuro/)
  assert.match(system, /Não troque world_strength por luz/)
  assert.match(system, /add_light/)
  assert.match(system, /cena escura\/noite\/silhueta/)
  assert.match(system, /dark_cause "camera" é enquadramento/, 'o prompt não separa a causa do escuro')
  assert.match(system, /avesso da malha/)
  assert.match(system, /set_transform \{"object":"<câmera>","location_m":\[…\]\}/)
  assert.match(system, /dark_cause "camera" é enquadramento/, 'o prompt não separa luz de enquadramento')
  assert.match(system, /avesso da malha/)
  assert.match(system, /set_transform \{"object":"<câmera>","location_m":\[…\]\}/)
  assert.match(system, /inside_subject/)
  const semLuz = buildStatePrompt({
    digest: { data: { ...digest.data, lights: 0 } },
    config: { model: 'teste' },
    tools,
  })
  assert.match(semLuz, /nenhuma luz: render_camera sai escuro/)
  const iluminada = buildStatePrompt({
    digest: { data: { ...digest.data, lights: 3 } },
    config: { model: 'teste' },
    tools,
  })
  assert.match(iluminada, /3 luz\(es\)/)
  assert.doesNotMatch(iluminada, /nenhuma luz/)
  const addonSemContagem = buildStatePrompt({ digest, config: { model: 'teste' }, tools })
  assert.doesNotMatch(addonSemContagem, /nenhuma luz: render_camera/)
})

test('prompt ensina o rig de 3 pontos quando add_light está disponível', () => {
  const digest = { data: { rev: 1, object_count: 0, objects: [], audio: [], fps: 24 } }
  const tools = ['scene_digest', 'add_camera', 'add_light', 'set_light', 'configure_scene', 'render_camera']
  const system = buildSystemPrompt({
    config: { model: 'teste' },
    tools,
  })
  assert.match(system, /Luz em 3 pontos: crie SN_Key, SN_Fill e SN_Rim SEM location_m/)
  assert.match(system, /próximo slot do rig de três pontos/)
  assert.match(system, /empilha tudo no mesmo lugar/)
  assert.match(system, /size_m 1–2/)
  assert.match(system, /Toda luz com look_at no modelo/)
  // Em 2026-11-05 o aviso de quadro escuro mandava "suba a energy" e não existia tool para
  // fazê-lo: o agente tentava set_transform (6× INVALID_PARAM) e recriava a luz (13× OBJECT_EXISTS).
  assert.match(system, /set_transform não mexe na lâmpada/)
  assert.match(system, /para clarear um quadro escuro use set_light \{"object":"SN_Key","energy":600\}/)
  assert.match(system, /- set_light: object \(obrigatório\)/)
  const semSetLight = buildSystemPrompt({
    config: { model: 'teste' },
    tools: ['scene_digest', 'add_camera', 'add_light', 'configure_scene', 'render_camera'],
  })
  assert.doesNotMatch(semSetLight, /use set_light/, 'addon velho não anuncia set_light: o conselho não pode aparecer')
  const light = TOOLS.find((tool) => tool.function.name === 'add_light').function
  assert.match(light.description, /sem location_m/i)
  assert.match(light.description, /3-pontos/)
  assert.match(light.description, /SN_Key, SN_Fill, SN_Rim/)
  assert.match(light.description, /set_light/)
  const ajustar = TOOLS.find((tool) => tool.function.name === 'set_light').function
  assert.deepEqual(ajustar.parameters.required, ['object'])
  assert.equal(ajustar.parameters.additionalProperties, false)
  for (const arg of ['energy', 'color', 'size_m', 'angle_deg', 'spot_blend']) {
    assert.ok(ajustar.parameters.properties[arg], `faltou ${arg} em set_light`)
  }
  // O papel que o agente vê tem de ser um name aceito pelo validador: em 2026-11-05 ele
  // copiava "key" do nosso próprio texto e levava INVALID_PARAM.
  const namePattern = light.parameters.properties.name.pattern
  for (const role of ['SN_Key', 'SN_Fill', 'SN_Rim']) {
    assert.ok(new RegExp(namePattern).test(role), `${role} não casa ${namePattern}`)
  }
  assert.ok(!new RegExp(namePattern).test('key'), 'papel nu tem de continuar inválido')
})

test('o estado vivo devolve a lâmpada de cada luz, não só o ponto', () => {
  const digest = {
    data: {
      rev: 3,
      object_count: 3,
      objects: [
        {
          name: 'SN_Key',
          type: 'LIGHT',
          location_m: [2, -2, 3],
          dimensions_m: [0, 0, 0],
          materials: [],
          uv_layers: [],
          light: { kind: 'area', energy: 900, color: '#FFE0B2', size_m: 1.5 },
        },
        {
          name: 'SN_Sol',
          type: 'LIGHT',
          location_m: [3, 3, 5],
          dimensions_m: [0, 0, 0],
          materials: [],
          uv_layers: [],
          light: { kind: 'sun', energy: 4, color: '#FFFFFF', angle_deg: 2 },
        },
        {
          name: 'SN_Caixa',
          type: 'MESH',
          location_m: [0, 0, 0],
          dimensions_m: [1, 1, 1],
          materials: ['SN_Mat_Pele'],
          uv_layers: ['UVMap'],
        },
      ],
      audio: [],
      fps: 24,
    },
  }
  const state = buildStatePrompt({
    digest,
    plan: [],
    config: { model: 'teste' },
    tools: ['scene_digest', 'add_light', 'set_light', 'render_camera'],
  })
  const linha = (nome) => state.split('\n').find((item) => item.startsWith(`- ${nome} (`))
  assert.match(linha('SN_Key'), /luz area: 900 W, cor #FFE0B2, mancha 1\.5 m/)
  assert.match(linha('SN_Sol'), /luz sun: 4 W\/m², cor #FFFFFF, abertura 2°/)
  assert.ok(!/luz /.test(linha('SN_Caixa')), linha('SN_Caixa'))
})

test('add_camera anuncia portrait_of e o prompt ensina o retrato sem rotação manual', () => {
  const camera = TOOLS.find((tool) => tool.function.name === 'add_camera').function
  assert.ok(camera.parameters.properties.portrait_of, 'faltou portrait_of')
  assert.match(camera.description, /portrait_of/)
  const digest = { data: { rev: 1, object_count: 0, objects: [], audio: [], fps: 30 } }
  const system = buildSystemPrompt({
    config: { model: 'teste' },
    tools: [
      'scene_digest',
      'add_face',
      'lip_sync_face',
      'inspect_face',
      'lip_sync',
      'generate_voice',
      'add_audio',
      'add_camera',
      'set_frame',
      'render_camera',
    ],
  })
  assert.match(system, /add_camera \{"portrait_of":"SN_Face","lens_mm":100\}/)
  assert.match(system, /suggested_frame/)
  assert.match(system, /set_frame \{"frame":N\}/)
  assert.match(system, /rotation_deg \[0,0,0\]/)
  assert.match(camera.description, /inside_subject/)
  const render = TOOLS.find((tool) => tool.function.name === 'render_camera').function
  assert.match(render.description, /dark_cause/)
  assert.match(render.description, /set_transform/)
})

test(
  'Rhubarb real analisa a fala',
  {
    skip:
      process.env.MESHLOOM_LIP_LIVE !== '1' || !process.env.MESHLOOM_LIP_AUDIO,
  },
  async () => {
    const result = await analyzeSpeech({ audioPath: process.env.MESHLOOM_LIP_AUDIO })
    assert.ok(result.cues.length > 0)
    assert.ok(result.duration_s > 0)
    assert.ok(result.cues.every((cue) => cue.end_s > cue.start_s))
    assert.ok(result.source_format === 'mp3' || result.source_format === 'wav')
  }
)
