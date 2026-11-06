const test = require('node:test')
const assert = require('node:assert')
const {
  completionNudge,
  promisesAction,
  requestWantsRender,
  recentRequest,
  missingSteps,
  requestedPauseFrame,
  unknownToolHint,
  prematureAfterCapture,
  normalizePlanArgs,
  reviewFixJustified,
  requestWantsPhysics,
  physicsPolicyError,
  loopBreakerHit,
  FAILED_STREAK_LIMIT,
  isSceneQuestion,
  sceneFactsText,
  sceneMutation,
  requestWantsWeb,
  appToolKind,
} = require('../electron/agent.cjs')
const { buildVisionReviewPrompt } = require('../electron/prompt.cjs')

test('promessa no fim do turno é detectada mesmo depois de tools', () => {
  assert.equal(promisesAction('Vou criar as duas últimas pernas, seguindo o padrão.'), true)
  assert.equal(
    promisesAction('Agora que o assento está no lugar, vou criar o encosto.'),
    true
  )
  assert.equal(promisesAction('O modelo está completo. Vou agora aplicar materiais.'), true)
  assert.equal(promisesAction('Agora, reproduzirei a animação para você ver.'), true)
  assert.equal(promisesAction('Em seguida, capturarei o quadro final.'), true)
  assert.equal(promisesAction('Alterei a posição da esfera e conferi o apoio.'), false)
  assert.equal(promisesAction('A cadeira está pronta e conferida.'), false)
  assert.equal(
    promisesAction(
      'Agora, renderizo a cena pela câmera ativa e, em seguida, capturo o viewport para confirmar o resultado.'
    ),
    true
  )
  assert.equal(promisesAction('Configuro a cena e adiciono a luz agora.'), true)
  assert.equal(
    promisesAction('O cubo SN_Caixa está apoiado no chão e o fundo é #2E3138.'),
    false
  )
  assert.equal(promisesAction(''), true)
})

test('pedido de render é reconhecido no texto do usuário', () => {
  assert.equal(
    requestWantsRender('Renderize pela câmera e capture o viewport para conferir.'),
    true
  )
  assert.equal(
    requestWantsRender('Crie a câmera com lente 85 mm e renderize a cena.'),
    true
  )
  assert.equal(requestWantsRender('Crie uma cadeira de jantar simples.'), false)
  assert.equal(requestWantsRender(''), false)
})

test('narração com promessa depois de uma captura ainda pede a tool call', () => {
  const nudge = completionNudge({
    content: 'Agora vou criar o assento de 0,45 m sobre as pernas.',
    didMutate: true,
    openTitles: [],
    reviewed: false,
    request: 'Construa uma cadeira com pernas, assento e encosto.',
  })
  assert.equal(nudge.kind, 'promise')
  assert.match(nudge.text, /assento/)
})

test('plano aberto exige continuação mesmo sem promessa no texto', () => {
  const nudge = completionNudge({
    content: 'Criei a primeira perna.',
    didMutate: true,
    openTitles: ['criar assento', 'criar encosto'],
    reviewed: true,
    request: 'cadeira',
  })
  assert.equal(nudge.kind, 'plan')
  assert.match(nudge.text, /criar assento/)
})

test('resumo limpo depois de mutação passa por uma revisão do pedido', () => {
  const nudge = completionNudge({
    content: 'Criei a perna e o assento.',
    didMutate: true,
    openTitles: [],
    reviewed: false,
    request: 'Construa uma cadeira com pernas, assento e encosto.',
  })
  assert.equal(nudge.kind, 'review')
  assert.match(nudge.text, /encosto/)
})

test('promessa com orçamento esgotado não trava o plano nem a revisão', () => {
  const plan = completionNudge({
    content: 'Vou renomear a ação agora.',
    didMutate: true,
    openTitles: ['criar animação'],
    reviewed: false,
    request: 'anime a bola',
    promiseCount: 4,
  })
  assert.equal(plan.kind, 'plan')
  const review = completionNudge({
    content: 'Vou renomear a ação agora.',
    didMutate: true,
    openTitles: [],
    reviewed: false,
    request: 'anime a bola',
    promiseCount: 4,
    planCount: 4,
  })
  assert.equal(review.kind, 'review')
})

test('depois da revisão o turno pode encerrar', () => {
  const nudge = completionNudge({
    content: 'completo',
    didMutate: true,
    openTitles: [],
    reviewed: true,
    request: 'cadeira',
  })
  assert.equal(nudge, null)
})

test('resposta conversacional sem mutação não é interrompida', () => {
  const nudge = completionNudge({
    content: 'O viewport mostra cinco objetos.',
    didMutate: false,
    openTitles: [],
    reviewed: false,
    request: 'o que tem na cena?',
  })
  assert.equal(nudge, null)
})

test('lacunas do pedido cobram animação, replay e pausa no frame inicial', () => {
  const request =
    'Anime a bola quicando entre os frames 1 e 48, capture um frame, toque a animação para eu ver e pause no frame 1.'
  const gaps = missingSteps({
    request,
    digest: {
      data: {
        actions: [],
        frame: 20,
        physics: { bodies: [], baked: false },
      },
    },
    turn: { captures: 0, played: true, playbackActive: true },
  })
  assert.ok(gaps.some((gap) => /keyframe_object/.test(gap)))
  assert.ok(gaps.some((gap) => /control_playback action "pause"/.test(gap)))
  assert.ok(gaps.some((gap) => /frame 1/.test(gap)))
  assert.ok(gaps.some((gap) => /capture_viewport/.test(gap)))
})

test('pedido de captura no ar e no chão exige duas capturas', () => {
  const request =
    'Anime a bola, capture um frame no ar e um frame no chão, toque a animação e pause no frame 1.'
  const digest = {
    data: {
      actions: ['SN_Bola'],
      objects: [{ name: 'SN_Bola', action: 'SN_Bola', action_range: [1, 48] }],
      frame: 1,
      physics: { bodies: [], baked: false },
    },
  }
  const one = missingSteps({
    request,
    digest,
    turn: { captures: 1, played: true, playbackActive: false },
  })
  assert.ok(one.some((gap) => /duas vezes/.test(gap)))
  const two = missingSteps({
    request,
    digest,
    turn: { captures: 2, played: true, playbackActive: false },
  })
  assert.deepEqual(two, [])
})

test('pedido cumprido não gera lacunas', () => {
  const request =
    'Anime a bola, capture um frame, toque a animação para eu ver e pause no frame 1.'
  const gaps = missingSteps({
    request,
    digest: {
      data: {
        actions: ['SN_BolaQuique'],
        frame: 1,
        physics: { bodies: [], baked: false },
      },
    },
    turn: { captures: 2, played: true, playbackActive: false },
  })
  assert.deepEqual(gaps, [])
})

test('pedido de física cobra corpos e bake; pedido de animação não', () => {
  const physics = missingSteps({
    request: 'Derrube a caixa com física e grave a simulação.',
    digest: { data: { actions: [], frame: 1, physics: { bodies: [], baked: false } } },
    turn: { captures: 0, played: false, playbackActive: false },
  })
  assert.ok(physics.some((gap) => /add_rigid_body/.test(gap)))
  assert.ok(physics.some((gap) => /bake_physics/.test(gap)))
  const animation = missingSteps({
    request: 'Anime a bola quicando três vezes.',
    digest: { data: { actions: [], frame: 1, physics: { bodies: [], baked: false } } },
    turn: { captures: 0, played: false, playbackActive: false },
  })
  assert.deepEqual(animation, ['criar a animação com keyframe_object'])
})

test('torre com caixas no mesmo z gera lacuna de empilhamento', () => {
  const gaps = missingSteps({
    request: 'Monte uma torre de 3 caixas empilhadas, derrube com física e asse.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: { bodies: ['SN_Bola', 'SN_Caixa1', 'SN_Piso'], baked: true },
        objects: [
          { name: 'SN_Caixa1', location_m: [0, 0, 0.2], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa2', location_m: [0, 0, 0.2], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa3', location_m: [0, 0, 0.2], dimensions_m: [0.4, 0.4, 0.4] },
        ],
      },
    },
    turn: { captures: 0, played: false, playbackActive: false },
  })
  assert.ok(gaps.some((gap) => /empilhar/.test(gap)))
})

test('torre com caixas apoiadas uma na outra não gera lacuna', () => {
  const gaps = missingSteps({
    request: 'Monte uma torre de 3 caixas empilhadas, derrube com física e asse.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: {
          bodies: ['SN_Bola', 'SN_Caixa1', 'SN_Caixa2', 'SN_Caixa3', 'SN_Piso'],
          baked: true,
        },
        objects: [
          { name: 'SN_Caixa1', location_m: [0, 0, 0.2], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa2', location_m: [0, 0, 0.6], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa3', location_m: [0, 0, 1], dimensions_m: [0.4, 0.4, 0.4] },
        ],
      },
    },
    turn: { captures: 0, played: false, playbackActive: false },
  })
  assert.deepEqual(gaps, [])
})

test('física exige corpo no piso, na esfera e em todas as caixas citadas', () => {
  const gaps = missingSteps({
    request:
      'O piso é PASSIVE e as 3 caixas e a esfera são ACTIVE. Asse a simulação entre os frames 1 e 72. Toque a animação, pause no frame 1 e capture o antes e o depois.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: {
          bodies: ['SN_Caixa1', 'SN_Caixa2', 'SN_Caixa3'],
          baked: true,
        },
        objects: [
          { name: 'SN_PisoBase', location_m: [2, 2, 0.05], dimensions_m: [4, 4, 0.1] },
          { name: 'SN_Caixa1', location_m: [2, 2, 0.3], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa2', location_m: [2, 2, 0.7], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa3', location_m: [2, 2, 1.1], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_EsferaImpacto', location_m: [2, 2, 2], dimensions_m: [0.5, 0.5, 0.5] },
        ],
      },
    },
    turn: { captures: 2, played: true, playbackActive: false },
  })
  assert.ok(gaps.some((gap) => /PASSIVE no piso/.test(gap)))
  assert.ok(gaps.some((gap) => /ACTIVE na esfera/.test(gap)))
  assert.ok(!gaps.some((gap) => /todas as caixas/.test(gap)))
})

test('caixa citada como ACTIVE sem corpo rígido gera lacuna', () => {
  const gaps = missingSteps({
    request: 'Derrube as 3 caixas com física.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: { bodies: ['SN_Caixa1', 'SN_PisoBase'], baked: true },
        objects: [
          { name: 'SN_PisoBase', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1] },
          { name: 'SN_Caixa1', location_m: [0, 0, 0.3], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa2', location_m: [0, 0, 0.7], dimensions_m: [0.4, 0.4, 0.4] },
        ],
      },
    },
    turn: { captures: 0, played: false, playbackActive: false },
  })
  assert.ok(gaps.some((gap) => /todas as caixas/.test(gap)))
})

test('física completa não gera lacunas de corpos', () => {
  const gaps = missingSteps({
    request:
      'Derrube a torre com uma esfera usando física. O piso é PASSIVE e as caixas e a esfera são ACTIVE. Asse até o frame 72.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: {
          bodies: ['SN_Caixa1', 'SN_Caixa2', 'SN_EsferaImpacto', 'SN_PisoBase'],
          baked: true,
        },
        objects: [
          { name: 'SN_PisoBase', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1] },
          { name: 'SN_Caixa1', location_m: [0, 0, 0.3], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa2', location_m: [0, 0, 0.7], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_EsferaImpacto', location_m: [0, 0, 2], dimensions_m: [0.5, 0.5, 0.5] },
        ],
      },
    },
    turn: { captures: 0, played: false, playbackActive: false },
  })
  assert.deepEqual(gaps, [])
})

test('captura do depois no meio da queda gera lacuna de estado assentado', () => {
  const gaps = missingSteps({
    request:
      'Derrube a torre com uma esfera usando física. O piso é PASSIVE e as caixas e a esfera são ACTIVE. Asse até o frame 72 e capture o antes e o depois.',
    digest: {
      data: {
        actions: [],
        frame: 10,
        physics: {
          bodies: ['SN_Caixa1', 'SN_Caixa2', 'SN_EsferaImpacto', 'SN_PisoBase'],
          baked: true,
          frame_start: 1,
          frame_end: 72,
        },
        objects: [
          { name: 'SN_PisoBase', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1] },
          { name: 'SN_Caixa1', location_m: [0, 0, 0.3], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa2', location_m: [0, 0, 0.7], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_EsferaImpacto', location_m: [0, 0, 2], dimensions_m: [0.5, 0.5, 0.5] },
        ],
      },
    },
    turn: {
      captures: 2,
      captureFrames: [1, 10],
      played: true,
      playbackActive: false,
    },
  })
  assert.ok(gaps.some((gap) => /frame final da simulação \(72\)/.test(gap)))
})

test('capturas no frame inicial e no frame final não geram lacuna', () => {
  const gaps = missingSteps({
    request:
      'Derrube a torre com uma esfera usando física. O piso é PASSIVE e as caixas e a esfera são ACTIVE. Asse até o frame 72 e capture o antes e o depois.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: {
          bodies: ['SN_Caixa1', 'SN_Caixa2', 'SN_EsferaImpacto', 'SN_PisoBase'],
          baked: true,
          frame_start: 1,
          frame_end: 72,
        },
        objects: [
          { name: 'SN_PisoBase', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1] },
          { name: 'SN_Caixa1', location_m: [0, 0, 0.3], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa2', location_m: [0, 0, 0.7], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_EsferaImpacto', location_m: [0, 0, 2], dimensions_m: [0.5, 0.5, 0.5] },
        ],
      },
    },
    turn: {
      captures: 2,
      captureFrames: [1, 72],
      played: true,
      playbackActive: false,
    },
  })
  assert.deepEqual(gaps, [])
})

test('sem captura no frame inicial há lacuna do antes', () => {
  const gaps = missingSteps({
    request:
      'Derrube a torre com uma esfera usando física. O piso é PASSIVE e as caixas e a esfera são ACTIVE. Asse até o frame 72 e capture o antes e o depois.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: {
          bodies: ['SN_Caixa1', 'SN_Caixa2', 'SN_EsferaImpacto', 'SN_PisoBase'],
          baked: true,
          frame_start: 1,
          frame_end: 72,
        },
        objects: [
          { name: 'SN_PisoBase', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1] },
          { name: 'SN_Caixa1', location_m: [0, 0, 0.3], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa2', location_m: [0, 0, 0.7], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_EsferaImpacto', location_m: [0, 0, 2], dimensions_m: [0.5, 0.5, 0.5] },
        ],
      },
    },
    turn: {
      captures: 2,
      captureFrames: [30, 72],
      played: true,
      playbackActive: false,
    },
  })
  assert.ok(gaps.some((gap) => /frame inicial \(1\)/.test(gap)))
})

test('torre derrubada pela física não cobra empilhamento no estado assentado', () => {
  const gaps = missingSteps({
    request: 'Monte uma torre de 3 caixas, derrube com física e asse até o frame 72.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: {
          bodies: ['SN_Bola', 'SN_Caixa1', 'SN_Caixa2', 'SN_Caixa3', 'SN_Piso'],
          baked: true,
          frame_start: 1,
          frame_end: 72,
        },
        objects: [
          { name: 'SN_Bola', location_m: [0.87, 0.84, 0.35], dimensions_m: [0.5, 0.5, 0.5] },
          { name: 'SN_Caixa1', location_m: [-0.36, -0.05, 0.3], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa2', location_m: [0.26, -0.58, 0.3], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa3', location_m: [0.39, 0.14, 0.3], dimensions_m: [0.4, 0.4, 0.4] },
        ],
      },
    },
    turn: { captures: 0, played: false, playbackActive: false },
  })
  assert.ok(!gaps.some((gap) => /empilhar/.test(gap)))
})

test('esfera que toca mas não derruba a torre gera lacuna de massa', () => {
  const gaps = missingSteps({
    request: 'Monte uma torre e derrube com uma esfera usando física. Asse até o frame 72.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: {
          bodies: ['SN_Caixa1', 'SN_EsferaImpacto', 'SN_PisoBase'],
          baked: true,
          frame_start: 1,
          frame_end: 72,
        },
        objects: [
          { name: 'SN_PisoBase', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1] },
          { name: 'SN_Caixa1', location_m: [0, 0, 0.3], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa2', location_m: [0, 0, 0.7], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa3', location_m: [0, 0, 1.1], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_EsferaImpacto', location_m: [0.3, 0, 2], dimensions_m: [0.5, 0.5, 0.5] },
        ],
      },
    },
    turn: {
      captures: 0,
      bakeMoves: [
        { object: 'SN_EsferaImpacto', moved_m: 2.5 },
        { object: 'SN_Caixa1', moved_m: 0.001 },
        { object: 'SN_Caixa2', moved_m: 0.002 },
        { object: 'SN_Caixa3', moved_m: 0.005 },
      ],
      bakeImpacts: [
        { sphere: 'SN_EsferaImpacto', object: 'SN_Caixa3', penetration_m: 0.004, frame: 13 },
      ],
      played: false,
      playbackActive: false,
    },
  })
  const toppleGap = gaps.find((gap) => /não desabou/.test(gap))
  assert.ok(toppleGap)
  assert.match(toppleGap, /set_transform/)
  assert.match(toppleGap, /add_rigid_body/)
  assert.match(toppleGap, /"mass": 5/)
  assert.match(toppleGap, /alinh|desloque só SN_Caixa3/)
  assert.match(toppleGap, /SN_Caixa1/)
})

test('tool inexistente de massa é corrigido para add_rigid_body com nomes reais', () => {
  const hint = unknownToolHint('add_mass_to_object', ['SN_PisoBase', 'SN_Caixa1', 'SN_EsferaImpacto'])
  assert.match(hint, /add_rigid_body/)
  assert.match(hint, /"mass": 5/)
  assert.match(hint, /SN_Caixa1/)
  assert.match(hint, /SN_EsferaImpacto/)
  assert.match(hint, /nunca delete_object|sem apagar|MESMO objeto/i)
})

test('tool inexistente de velocidade aponta set_transform e a queda pela altura', () => {
  const hint = unknownToolHint('set_velocity', ['SN_EsferaImpacto'])
  assert.match(hint, /set_transform/)
  assert.match(hint, /não tem velocidade inicial/)
  assert.match(hint, /SN_EsferaImpacto/)
})

test('tool inexistente desconhecida ainda lista as tools válidas', () => {
  const hint = unknownToolHint('google_search', [])
  assert.match(hint, /Tools válidas:/)
  assert.match(hint, /add_primitive/)
  assert.match(hint, /bake_physics/)
})

test('torre que perde só a caixa do topo ainda gera lacuna', () => {
  const gaps = missingSteps({
    request: 'Monte uma torre e derrube com uma esfera usando física. Asse até o frame 72.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: {
          bodies: ['SN_Caixa1', 'SN_Caixa2', 'SN_Caixa3', 'SN_EsferaImpacto', 'SN_PisoBase'],
          baked: true,
          frame_start: 1,
          frame_end: 72,
        },
        objects: [
          { name: 'SN_PisoBase', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1] },
          { name: 'SN_Caixa1', location_m: [0, 0, 0.3], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa2', location_m: [0, 0, 0.7], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa3', location_m: [2, 0, 0.3], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_EsferaImpacto', location_m: [0.3, 0, 2], dimensions_m: [0.5, 0.5, 0.5] },
        ],
      },
    },
    turn: {
      captures: 0,
      bakeMoves: [
        { object: 'SN_EsferaImpacto', moved_m: 2.165 },
        { object: 'SN_Caixa1', moved_m: 0.017 },
        { object: 'SN_Caixa2', moved_m: 0.126 },
        { object: 'SN_Caixa3', moved_m: 2.029 },
      ],
      bakeImpacts: [
        { sphere: 'SN_EsferaImpacto', object: 'SN_Caixa3', penetration_m: -0.001, frame: 11 },
      ],
      played: false,
      playbackActive: false,
    },
  })
  const toppleGap = gaps.find((gap) => /não desabou/.test(gap))
  assert.ok(toppleGap)
  assert.match(toppleGap, /set_transform/)
  assert.match(toppleGap, /add_rigid_body/)
  assert.match(toppleGap, /"mass": 5/)
  assert.match(toppleGap, /alinh|desloque só SN_Caixa3/)
  assert.match(toppleGap, /SN_Caixa1/)
})

test('duas de três caixas deslocadas acima de 0,3 m bastam para a torre cair', () => {
  const gaps = missingSteps({
    request: 'Monte uma torre e derrube com uma esfera usando física. Asse até o frame 72.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: {
          bodies: ['SN_Caixa1', 'SN_Caixa2', 'SN_Caixa3', 'SN_EsferaImpacto', 'SN_PisoBase'],
          baked: true,
          frame_start: 1,
          frame_end: 72,
        },
        objects: [
          { name: 'SN_PisoBase', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1] },
          { name: 'SN_Caixa1', location_m: [0, 0, 0.3], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa2', location_m: [0, 0, 0.7], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa3', location_m: [0, 0, 1.1], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_EsferaImpacto', location_m: [0.35, 0, 2], dimensions_m: [0.5, 0.5, 0.5] },
        ],
      },
    },
    turn: {
      captures: 0,
      bakeMoves: [
        { object: 'SN_EsferaImpacto', moved_m: 2.1 },
        { object: 'SN_Caixa1', moved_m: 1.225 },
        { object: 'SN_Caixa2', moved_m: 0.485 },
        { object: 'SN_Caixa3', moved_m: 0.021 },
      ],
      bakeImpacts: [
        { sphere: 'SN_EsferaImpacto', object: 'SN_Caixa3', penetration_m: 0.02, frame: 11 },
      ],
      played: false,
      playbackActive: false,
    },
  })
  assert.equal(gaps.find((gap) => /não desabou/.test(gap)), undefined)
  assert.equal(gaps.find((gap) => /não tocou a torre/.test(gap)), undefined)
})

test('caixas embutidas no piso geram lacuna para elevar antes do bake', () => {
  const gaps = missingSteps({
    request: 'Monte uma torre e derrube com uma esfera usando física. Asse até o frame 72.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        objects: [
          { name: 'SN_PisoBase', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1] },
          { name: 'SN_Caixa1', location_m: [0, 0, 0.2], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa2', location_m: [0, 0, 0.6], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa3', location_m: [0, 0, 1], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_EsferaImpacto', location_m: [0.35, 0, 2], dimensions_m: [0.5, 0.5, 0.5] },
        ],
      },
    },
    turn: { captures: 0, bakeMoves: [], bakeImpacts: [], played: false },
  })
  const sunkGap = gaps.find((gap) => /embutidas no piso/.test(gap))
  assert.ok(sunkGap)
  assert.match(sunkGap, /set_transform/)
  assert.match(sunkGap, /SN_Caixa1 em \(0, 0, 0\.30\)/)
  assert.match(sunkGap, /SN_Caixa3 em \(0\.08, 0, 1\.10\)/)
  assert.equal(gaps.find((gap) => /empilhar as caixas de verdade/.test(gap)), undefined)
})

test('bake que arremessa caixas dezenas de metros é tratado como explosão', () => {
  const gaps = missingSteps({
    request: 'Monte uma torre e derrube com uma esfera usando física. Asse até o frame 72.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: {
          bodies: ['SN_Caixa1', 'SN_Caixa2', 'SN_Caixa3', 'SN_EsferaImpacto', 'SN_PisoBase'],
          baked: true,
          frame_start: 1,
          frame_end: 72,
        },
        objects: [
          { name: 'SN_PisoBase', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1] },
          { name: 'SN_Caixa1', location_m: [0, 0, 0.3], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa2', location_m: [0, 0, 0.7], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa3', location_m: [0, 0, 1.1], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_EsferaImpacto', location_m: [0.35, 0, 2], dimensions_m: [0.5, 0.5, 0.5] },
        ],
      },
    },
    turn: {
      captures: 0,
      bakeMoves: [
        { object: 'SN_EsferaImpacto', moved_m: 14.035 },
        { object: 'SN_Caixa1', moved_m: 43.036 },
        { object: 'SN_Caixa2', moved_m: 43.023 },
        { object: 'SN_Caixa3', moved_m: 43.012 },
      ],
      bakeImpacts: [
        { sphere: 'SN_EsferaImpacto', object: 'SN_Caixa1', penetration_m: -1.357, frame: 1 },
        { sphere: 'SN_EsferaImpacto', object: 'SN_Caixa2', penetration_m: -0.959, frame: 1 },
        { sphere: 'SN_EsferaImpacto', object: 'SN_Caixa3', penetration_m: -0.564, frame: 1 },
      ],
      played: false,
      playbackActive: false,
    },
  })
  const explosionGap = gaps.find((gap) => /explodiu/.test(gap))
  assert.ok(explosionGap)
  assert.match(explosionGap, /43\.0/)
  assert.match(explosionGap, /set_transform/)
  assert.match(explosionGap, /SN_Caixa1 em \(0, 0, 0\.30\)/)
  assert.equal(gaps.find((gap) => /não desabou/.test(gap)), undefined)
})

test('esfera que nasce dentro da torre no frame 1 é o diagnóstico da explosão', () => {
  const gaps = missingSteps({
    request: 'Derrube a torre com uma esfera que cai de 2 m de altura usando física. Asse até o frame 72.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: {
          bodies: ['SN_Caixa1', 'SN_Caixa2', 'SN_Caixa3', 'SN_EsferaImpacto', 'SN_PisoBase'],
          baked: true,
          frame_start: 1,
          frame_end: 72,
        },
        objects: [
          { name: 'SN_PisoBase', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1] },
          { name: 'SN_Caixa1', location_m: [0, 0, 0.3], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa2', location_m: [0, 0, 0.7], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa3', location_m: [0.08, 0, 1.1], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_EsferaImpacto', location_m: [0, 0, 0.95], dimensions_m: [0.5, 0.5, 0.5] },
        ],
      },
    },
    turn: {
      captures: 0,
      bakeMoves: [
        { object: 'SN_EsferaImpacto', moved_m: 12.2 },
        { object: 'SN_Caixa1', moved_m: 39.0 },
        { object: 'SN_Caixa2', moved_m: 38.4 },
        { object: 'SN_Caixa3', moved_m: 37.9 },
      ],
      bakeImpacts: [
        { sphere: 'SN_EsferaImpacto', object: 'SN_Caixa2', penetration_m: 0.25, frame: 1 },
      ],
      played: false,
      playbackActive: false,
    },
  })
  const overlapGap = gaps.find((gap) => /já começa sobreposta/.test(gap))
  assert.ok(overlapGap)
  assert.match(overlapGap, /SN_EsferaImpacto/)
  assert.match(overlapGap, /SN_Caixa2/)
  assert.match(overlapGap, /explodiu \(39\.0 m\)/)
  assert.match(overlapGap, /set_transform/)
  assert.match(overlapGap, /"location_m": \[0\.35, 0, 2\]/)
  assert.equal(gaps.find((gap) => /caixa embutida no piso/.test(gap)), undefined)
})

test('cubo com colisão SPHERE é substituído por esfera real', () => {
  const gaps = missingSteps({
    request:
      'Derrube a torre com uma esfera de 0,5 m que cai de 2 m de altura usando física de corpos rígidos: o piso é PASSIVE e as 3 caixas e a esfera são ACTIVE.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: {
          bodies: ['SN_PisoBase', 'SN_Caixa1', 'SN_Caixa2', 'SN_Caixa3', 'SN_Cube'],
          baked: false,
        },
        objects: [
          { name: 'SN_PisoBase', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1], tris: 12 },
          { name: 'SN_Caixa1', location_m: [0, 0, 0.3], dimensions_m: [0.4, 0.4, 0.4], tris: 12 },
          { name: 'SN_Caixa2', location_m: [0, 0, 0.7], dimensions_m: [0.4, 0.4, 0.4], tris: 12 },
          { name: 'SN_Caixa3', location_m: [0, 0, 1.1], dimensions_m: [0.4, 0.4, 0.4], tris: 12 },
          {
            name: 'SN_Cube',
            location_m: [0, 0, 0.25],
            dimensions_m: [0.5, 0.5, 0.5],
            tris: 12,
            collision_shape: 'SPHERE',
          },
        ],
      },
    },
    turn: { captures: 0, bakeMoves: [], bakeImpacts: [], played: false, playbackActive: false },
  })
  const fakeGap = gaps.find((gap) => /substituir SN_Cube/.test(gap))
  assert.ok(fakeGap)
  assert.match(fakeGap, /delete_object/)
  assert.match(fakeGap, /add_primitive \{"type": "sphere", "name": "SN_Esfera"/)
  assert.match(fakeGap, /\[0\.5, 0\.5, 0\.5\]/)
  assert.match(fakeGap, /"location_m": \[0\.35, 0, 2\]/)
  assert.match(fakeGap, /bake_physics/)
  assert.equal(gaps.find((gap) => /todas as caixas/.test(gap)), undefined)
  assert.equal(gaps.find((gap) => /ACTIVE na esfera/.test(gap)), undefined)
})

test('pedido de esfera sem nenhuma esfera na cena cobra a criação real', () => {
  const gaps = missingSteps({
    request:
      'Monte um piso e uma torre de 3 caixas. Derrube a torre com uma esfera de 0,5 m que cai de 2 m de altura usando física.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: {
          bodies: ['SN_PisoBase', 'SN_Caixa1', 'SN_Caixa2', 'SN_Caixa3'],
          baked: false,
        },
        objects: [
          { name: 'SN_PisoBase', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1], tris: 12 },
          { name: 'SN_Caixa1', location_m: [0, 0, 0.3], dimensions_m: [0.4, 0.4, 0.4], tris: 12 },
          { name: 'SN_Caixa2', location_m: [0, 0, 0.7], dimensions_m: [0.4, 0.4, 0.4], tris: 12 },
          { name: 'SN_Caixa3', location_m: [0.08, 0, 1.1], dimensions_m: [0.4, 0.4, 0.4], tris: 12 },
        ],
      },
    },
    turn: { captures: 0, bakeMoves: [], bakeImpacts: [], played: false, playbackActive: false },
  })
  const ballGap = gaps.find((gap) => /criar a esfera de verdade/.test(gap))
  assert.ok(ballGap)
  assert.match(ballGap, /"type": "sphere"/)
  assert.match(ballGap, /\[0\.5, 0\.5, 0\.5\]/)
  assert.match(ballGap, /"location_m": \[0\.35, 0, 2\]/)
  assert.match(ballGap, /add_rigid_body/)
})

test('altura de queda do pedido entra na correção da esfera', () => {
  const gaps = missingSteps({
    request: 'Derrube a torre com uma esfera de 0,6 m que cai de 3,5 m de altura usando física.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: {
          bodies: ['SN_PisoBase', 'SN_Caixa1'],
          baked: false,
        },
        objects: [
          { name: 'SN_PisoBase', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1], tris: 12 },
          { name: 'SN_Caixa1', location_m: [0, 0, 0.3], dimensions_m: [0.4, 0.4, 0.4], tris: 12 },
        ],
      },
    },
    turn: { captures: 0, bakeMoves: [], bakeImpacts: [], played: false, playbackActive: false },
  })
  const ballGap = gaps.find((gap) => /criar a esfera de verdade/.test(gap))
  assert.ok(ballGap)
  assert.match(ballGap, /\[0\.6, 0\.6, 0\.6\]/)
  assert.match(ballGap, /"location_m": \[0\.35, 0, 3\.5\]/)
})

test('tool inexistente de posição é corrigida para set_transform', () => {
  const hint = unknownToolHint('set_location', ['SN_Caixa1'])
  assert.match(hint, /Use set_transform/)
  assert.match(hint, /delta_m/)
  assert.match(hint, /SN_Caixa1/)
})

test('torre em pé depois do bake gera lacuna de correção do impacto', () => {
  const gaps = missingSteps({
    request: 'Monte uma torre e derrube com uma esfera usando física. Asse até o frame 72.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: {
          bodies: ['SN_Caixa1', 'SN_Caixa2', 'SN_EsferaImpacto', 'SN_PisoBase'],
          baked: true,
          frame_start: 1,
          frame_end: 72,
        },
        objects: [
          { name: 'SN_PisoBase', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1] },
          { name: 'SN_Caixa1', location_m: [0, 0, 0.3], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa2', location_m: [0, 0, 0.7], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_EsferaImpacto', location_m: [0.5, 0.5, 2], dimensions_m: [0.5, 0.5, 0.5] },
        ],
      },
    },
    turn: {
      captures: 0,
      bakeMoves: [
        { object: 'SN_EsferaImpacto', moved_m: 1.65 },
        { object: 'SN_Caixa1', moved_m: 0.0002 },
        { object: 'SN_Caixa2', moved_m: 0.0003 },
      ],
      played: false,
      playbackActive: false,
    },
  })
  assert.ok(gaps.some((gap) => /torre continua em pé/.test(gap)))
})

test('torre derrubada no bake não gera lacuna de impacto', () => {
  const gaps = missingSteps({
    request: 'Monte uma torre e derrube com uma esfera usando física. Asse até o frame 72.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: {
          bodies: ['SN_Caixa1', 'SN_Caixa2', 'SN_EsferaImpacto', 'SN_PisoBase'],
          baked: true,
          frame_start: 1,
          frame_end: 72,
        },
        objects: [
          { name: 'SN_PisoBase', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1] },
          { name: 'SN_Caixa1', location_m: [0, 0, 0.3], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_Caixa2', location_m: [0, 0, 0.7], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_EsferaImpacto', location_m: [0.5, 0.5, 2], dimensions_m: [0.5, 0.5, 0.5] },
        ],
      },
    },
    turn: {
      captures: 0,
      bakeMoves: [
        { object: 'SN_EsferaImpacto', moved_m: 1.65 },
        { object: 'SN_Caixa1', moved_m: 0.42 },
        { object: 'SN_Caixa2', moved_m: 0.61 },
      ],
      played: false,
      playbackActive: false,
    },
  })
  assert.ok(!gaps.some((gap) => /torre continua em pé/.test(gap)))
})

test('esfera que não toca a torre gera lacuna de correção do impacto', () => {
  const gaps = missingSteps({
    request: 'Monte uma torre e derrube com uma esfera usando física. Asse até o frame 72.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: {
          bodies: ['SN_Caixa1', 'SN_EsferaImpacto', 'SN_PisoBase'],
          baked: true,
          frame_start: 1,
          frame_end: 72,
        },
        objects: [
          { name: 'SN_PisoBase', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1] },
          { name: 'SN_Caixa1', location_m: [0, 0, 0.3], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_EsferaImpacto', location_m: [0.5, 0, 2], dimensions_m: [0.5, 0.5, 0.5] },
        ],
      },
    },
    turn: {
      captures: 0,
      bakeMoves: [
        { object: 'SN_EsferaImpacto', moved_m: 1.75 },
        { object: 'SN_Caixa1', moved_m: 0.4 },
      ],
      bakeImpacts: [
        { sphere: 'SN_EsferaImpacto', object: 'SN_Caixa1', penetration_m: -0.12, frame: 20 },
      ],
      played: false,
      playbackActive: false,
    },
  })
  const missGap = gaps.find((gap) => /não tocou a torre/.test(gap))
  assert.ok(missGap)
  assert.match(missGap, /set_transform/)
  assert.match(missGap, /SN_EsferaImpacto/)
  assert.match(missGap, /refaça bake_physics/)
})

test('esfera que toca a torre no bake não gera lacuna de impacto', () => {
  const gaps = missingSteps({
    request: 'Monte uma torre e derrube com uma esfera usando física. Asse até o frame 72.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: {
          bodies: ['SN_Caixa1', 'SN_EsferaImpacto', 'SN_PisoBase'],
          baked: true,
          frame_start: 1,
          frame_end: 72,
        },
        objects: [
          { name: 'SN_PisoBase', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1] },
          { name: 'SN_Caixa1', location_m: [0, 0, 0.3], dimensions_m: [0.4, 0.4, 0.4] },
          { name: 'SN_EsferaImpacto', location_m: [0.3, 0, 2], dimensions_m: [0.5, 0.5, 0.5] },
        ],
      },
    },
    turn: {
      captures: 0,
      bakeMoves: [
        { object: 'SN_EsferaImpacto', moved_m: 1.7 },
        { object: 'SN_Caixa1', moved_m: 0.4 },
      ],
      bakeImpacts: [
        { sphere: 'SN_EsferaImpacto', object: 'SN_Caixa1', penetration_m: 0.07, frame: 34 },
      ],
      played: false,
      playbackActive: false,
    },
  })
  assert.ok(!gaps.some((gap) => /não tocou a torre/.test(gap)))
})

test('pedido de física com "toque a animação" não exige keyframes', () => {
  const gaps = missingSteps({
    request:
      'Derrube a torre com física, asse a simulação e toque a animação para eu ver. Pause no frame 1.',
    digest: {
      data: {
        actions: [],
        frame: 1,
        physics: { bodies: ['SN_Bola', 'SN_Piso'], baked: true },
      },
    },
    turn: { captures: 0, played: true, playbackActive: false },
  })
  assert.deepEqual(gaps, [])
})

test('animação fora da faixa pedida gera lacuna de correção', () => {
  const gaps = missingSteps({
    request: 'Anime a bola quicando três vezes entre os frames 1 e 48.',
    digest: {
      data: {
        actions: ['SN_Quique_3'],
        objects: [{ name: 'SN_Bola', action: 'SN_Quique_3', action_range: [31, 45] }],
        frame: 1,
        physics: { bodies: [], baked: false },
      },
    },
    turn: { captures: 0, played: false, playbackActive: false },
  })
  assert.ok(gaps.some((gap) => /1–48/.test(gap)))
})

test('requestedPauseFrame lê o frame do pedido de pausa', () => {
  assert.equal(requestedPauseFrame('Pause no frame 1 antes de encerrar.'), 1)
  assert.equal(requestedPauseFrame('Termine no frame 24.'), 24)
  assert.equal(requestedPauseFrame('Anime entre os frames 1 e 48.'), null)
})

test('recentRequest ignora nudges e mantém o pedido real anterior', () => {
  const request = recentRequest([
    { role: 'user', content: 'Construa uma cadeira com pernas, assento e encosto.' },
    { role: 'assistant', content: 'Criei a perna.' },
    { role: 'user', nudge: true, content: 'Sua mensagem anuncia uma ação...' },
    { role: 'user', content: 'pode continuar' },
  ])
  assert.match(request, /cadeira/)
  assert.match(request, /pode continuar/)
  assert.doesNotMatch(request, /anuncia uma ação/)
})

test('captura rotulada Depois no início da simulação é recusada antes do frame final', () => {
  const request =
    'Monte uma torre. Derrube com uma esfera usando física. Toque a animação, pause no frame 72 e capture o antes e o depois.'
  const digest = {
    data: {
      frame: 1,
      frame_range: [1, 72],
      actions: [],
      physics: { bodies: ['SN_PisoBase'], baked: true, frame_start: 1, frame_end: 72 },
    },
  }
  const turn = { bakeMoves: [{ object: 'SN_Caixa3', moved_m: 1.9 }], played: true }
  const end = prematureAfterCapture(
    { name: 'capture_viewport', arguments: { label: 'Depois', view: 'iso' } },
    request,
    digest,
    turn
  )
  assert.equal(end, 72)
})

test('captura Depois no frame final passa', () => {
  const request = 'Derrube a torre com física e capture o antes e o depois.'
  const digest = {
    data: {
      frame: 72,
      frame_range: [1, 72],
      actions: [],
      physics: { baked: true, frame_start: 1, frame_end: 72 },
    },
  }
  assert.equal(
    prematureAfterCapture(
      { name: 'capture_viewport', arguments: { label: 'Depois (Frame 72)' } },
      request,
      digest,
      { bakeMoves: [], played: false }
    ),
    null
  )
})

test('plano parcial com ids inventados é fundido no plano atual', () => {
  const plan = [
    { id: 'piso', title: 'Criar piso de 4x4x0.1m', status: 'pending', stage: 'blockout' },
    { id: 'torre', title: 'Construir torre de 3 caixas', status: 'pending', stage: 'blockout' },
    { id: 'fisica', title: 'Configurar física', status: 'pending', stage: 'refine' },
    { id: 'simulacao', title: 'Simular queda', status: 'pending', stage: 'animation' },
    { id: 'visualizacao', title: 'Visualizar antes e depois', status: 'pending', stage: 'validate' },
  ]
  const result = normalizePlanArgs(
    {
      items: [
        { id: 'id_1', title: 'Criar o piso', status: 'done' },
        { id: '2', status: 'in_progress' },
      ],
    },
    plan
  )
  assert.equal(result.items.length, 5)
  assert.equal(result.items[0].id, 'piso')
  assert.equal(result.items[0].title, 'Criar o piso')
  assert.equal(result.items[0].status, 'done')
  assert.equal(result.items[1].id, 'torre')
  assert.equal(result.items[1].title, 'Construir torre de 3 caixas')
  assert.equal(result.items[1].status, 'in_progress')
  assert.equal(result.items[2].status, 'pending')
})

test('plano sem in_progress promove a próxima etapa pendente', () => {
  const plan = [
    { id: 'piso', title: 'Criar piso', status: 'done', stage: 'validate' },
    { id: 'torre', title: 'Construir torre', status: 'pending', stage: 'blockout' },
  ]
  const result = normalizePlanArgs({ items: [{ id: 'piso', status: 'done' }] }, plan)
  assert.equal(result.items.find((item) => item.id === 'torre').status, 'in_progress')
})

test('plano todo done fecha sem promover ninguém', () => {
  const plan = [
    { id: 'piso', title: 'Criar piso', status: 'done', stage: 'validate' },
    { id: 'torre', title: 'Construir torre', status: 'in_progress', stage: 'refine' },
  ]
  const result = normalizePlanArgs(
    { items: [{ id: 'piso', status: 'done' }, { id: 'torre', status: 'done' }] },
    plan
  )
  assert.ok(result.items.every((item) => item.status === 'done'))
})

test('plano novo sem plano atual passa intacto', () => {
  const args = { items: [{ id: 'a', title: 'Etapa', status: 'in_progress', stage: 'prep' }] }
  assert.deepEqual(normalizePlanArgs(args, []), args)
})

test('captura antes e pedido de modelagem não são afetados', () => {
  const digest = { data: { frame: 1, frame_range: [1, 96], actions: [] } }
  assert.equal(
    prematureAfterCapture(
      { name: 'capture_viewport', arguments: { label: 'Antes' } },
      'Capture o antes e o depois.',
      digest,
      {}
    ),
    null
  )
  assert.equal(
    prematureAfterCapture(
      { name: 'capture_viewport', arguments: { label: 'Depois' } },
      'Construa uma cadeira e capture o antes e o depois.',
      digest,
      {}
    ),
    null
  )
})

const chairRequest = 'Construa uma cadeira de jantar simples com assento, pernas e encosto.'
const chairTurn = { captures: 1, played: false, playbackActive: false }
const chairObjects = (overrides = {}) => {
  const objects = [
    { name: 'SN_Perna1', location_m: [-0.19, -0.19, 0.22], dimensions_m: [0.04, 0.04, 0.44] },
    { name: 'SN_Perna2', location_m: [0.19, -0.19, 0.22], dimensions_m: [0.04, 0.04, 0.44] },
    { name: 'SN_Perna3', location_m: [-0.19, 0.19, 0.22], dimensions_m: [0.04, 0.04, 0.44] },
    { name: 'SN_Perna4', location_m: [0.19, 0.19, 0.22], dimensions_m: [0.04, 0.04, 0.44] },
    { name: 'SN_Assento', location_m: [0, 0, 0.465], dimensions_m: [0.45, 0.45, 0.05] },
    { name: 'SN_Encosto', location_m: [0, 0.2, 0.74], dimensions_m: [0.45, 0.05, 0.5] },
  ]
  return [
    ...objects.filter((obj) => !(overrides.remove || []).includes(obj.name)),
    ...(overrides.add || []),
  ]
}

test('cadeira com pernas agrupadas e sem assento gera as correções exatas', () => {
  const gaps = missingSteps({
    request: chairRequest,
    digest: {
      data: {
        actions: [],
        objects: [
          { name: 'SN_Perna1', location_m: [0.19, 0.19, 0.22], dimensions_m: [0.04, 0.04, 0.44] },
          { name: 'SN_Perna2', location_m: [0.33, 0.19, 0.22], dimensions_m: [0.04, 0.04, 0.44] },
          { name: 'SN_Perna3', location_m: [0.19, 0.33, 0.22], dimensions_m: [0.04, 0.04, 0.44] },
          { name: 'SN_Perna4', location_m: [0.33, 0.33, 0.22], dimensions_m: [0.04, 0.04, 0.44] },
          { name: 'SN_Encosto', location_m: [0, 0.2, 0.74], dimensions_m: [0.45, 0.05, 0.5] },
        ],
      },
    },
    turn: chairTurn,
  })
  const legGap = gaps.find((gap) => /pernas fora dos cantos/.test(gap))
  assert.ok(legGap)
  assert.match(legGap, /set_transform/)
  assert.match(legGap, /SN_Perna2/)
  assert.match(legGap, /-0\.19/)
  assert.match(legGap, /0\.19/)
  assert.match(legGap, /z=0\.00/)
  const seatGap = gaps.find((gap) => /criar o assento/.test(gap))
  assert.ok(seatGap)
  assert.match(seatGap, /add_primitive/)
  assert.match(seatGap, /0\.45, 0\.45, 0\.05/)
})

test('cadeira montada corretamente mas solta pede a união num só objeto', () => {
  const gaps = missingSteps({
    request: chairRequest,
    digest: { data: { actions: [], objects: chairObjects() } },
    turn: chairTurn,
  })
  assert.equal(gaps.length, 1)
  assert.match(gaps[0], /solta em 6 peças/)
  assert.match(gaps[0], /group_objects/)
  assert.match(gaps[0], /"mode": "join"/)
  assert.match(gaps[0], /"name": "SN_Cadeira"/)
  for (const name of ['SN_Perna1', 'SN_Perna2', 'SN_Perna3', 'SN_Perna4', 'SN_Assento', 'SN_Encosto']) {
    assert.match(gaps[0], new RegExp(name))
  }
})

test('cadeira já unida num objeto passa sem lacuna de montagem', () => {
  const gaps = missingSteps({
    request: chairRequest,
    digest: {
      data: {
        actions: [],
        objects: [
          { name: 'SN_Cadeira', location_m: [0, 0, 0.495], dimensions_m: [0.45, 0.45, 0.99] },
        ],
      },
    },
    turn: chairTurn,
  })
  assert.deepEqual(gaps, [])
})

test('cadeira unida com nome da peça principal também é aceita', () => {
  const gaps = missingSteps({
    request: chairRequest,
    digest: {
      data: {
        actions: [],
        objects: [
          { name: 'SN_Assento', location_m: [0, 0, 0.495], dimensions_m: [0.45, 0.47, 0.99] },
        ],
      },
    },
    turn: chairTurn,
  })
  assert.deepEqual(gaps, [])
})

test('cadeira unida com origem fora do centro ainda conta como montada', () => {
  const gaps = missingSteps({
    request: chairRequest,
    digest: {
      data: {
        actions: [],
        objects: [
          // origem herdada do encosto: z 0.74, mas a malha toca o chão
          {
            name: 'SN_Cadeira',
            location_m: [0, 0.2, 0.74],
            dimensions_m: [0.45, 0.45, 0.99],
            bounds_m: [
              [-0.225, -0.225, 0],
              [0.225, 0.225, 0.99],
            ],
          },
        ],
      },
    },
    turn: chairTurn,
  })
  assert.deepEqual(gaps, [])
})

test('cadeira com gaveta articulada não é obrigada a unir as peças', () => {
  const gaps = missingSteps({
    request: 'Construa uma cadeira de jantar com gaveta e anime a gaveta.',
    digest: { data: { actions: [], objects: chairObjects() } },
    turn: chairTurn,
  })
  assert.ok(!gaps.some((gap) => /group_objects/.test(gap)))
})

test('física só é aceita quando o pedido menciona física, queda ou colisão', () => {
  assert.equal(requestWantsPhysics(chairRequest), false)
  assert.equal(requestWantsPhysics('Construa uma cadeira e aplique física nas pernas.'), true)
  assert.equal(requestWantsPhysics('Derrube a torre com uma esfera.'), true)
  assert.equal(requestWantsPhysics('Faça a caixa cair de 2 m.'), true)

  assert.equal(physicsPolicyError('add_rigid_body', chairRequest).code, 'POLICY_DENIED')
  assert.match(physicsPolicyError('bake_physics', chairRequest).hint, /group_objects/)
  assert.equal(physicsPolicyError('add_rigid_body', 'Derrube a torre.'), null)
  assert.equal(physicsPolicyError('bake_physics', 'Simule a queda da esfera.'), null)
  assert.equal(physicsPolicyError('set_transform', chairRequest), null)
})

test('sequência longa de erros encerra o turno em vez de girar até o limite', () => {
  assert.equal(FAILED_STREAK_LIMIT, 12)
  assert.equal(loopBreakerHit(1), false)
  assert.equal(loopBreakerHit(FAILED_STREAK_LIMIT - 1), false)
  assert.equal(loopBreakerHit(FAILED_STREAK_LIMIT), true)
  assert.equal(loopBreakerHit(41), true)
})

test('pergunta sobre a cena exige nomes do digest, não de memória', () => {
  assert.equal(isSceneQuestion('certo, quais modelos vc enxerga agora'), true)
  assert.equal(isSceneQuestion('Quais objetos estão na cena?'), true)
  assert.equal(isSceneQuestion('O que tem na cena agora?'), true)
  assert.equal(isSceneQuestion('Quantos objetos existem?'), true)
  assert.equal(isSceneQuestion('Construa uma cadeira com pernas e assento.'), false)
  assert.equal(isSceneQuestion('Aplique material de madeira na cadeira.'), false)
  const facts = sceneFactsText({
    sceneRev: 342,
    data: {
      objects: [{ name: 'SN_Assento' }, { name: 'SN_Perna_1' }],
    },
  })
  assert.equal(facts, 'Cena rev 342: 2 objeto(s) — SN_Assento, SN_Perna_1.')
  assert.match(
    sceneFactsText({ sceneRev: 7, data: { objects: [] } }),
    /nenhum objeto/
  )
})

test('pedido de pesquisa na internet aciona a autonomia online', () => {
  assert.equal(requestWantsWeb('pesquise a altura padrão de uma cadeira de jantar'), true)
  assert.equal(requestWantsWeb('busque uma textura de madeira escura'), true)
  assert.equal(requestWantsWeb('procure referências de cadeira escandinava'), true)
  assert.equal(requestWantsWeb('olhe na internet qual o tamanho real'), true)
  assert.equal(requestWantsWeb('quais objetos você vê agora'), false)
  assert.equal(requestWantsWeb('construa uma cadeira com pernas e assento'), false)
  assert.equal(requestWantsWeb(''), false)
})

test('roteamento separa tools de textura, modelo e web', () => {
  assert.equal(appToolKind('find_texture'), 'texture')
  assert.equal(appToolKind('download_texture'), 'texture')
  assert.equal(appToolKind('find_model'), 'model')
  assert.equal(appToolKind('download_model'), 'model')
  assert.equal(appToolKind('web_search'), 'web')
  assert.equal(appToolKind('web_fetch'), 'web')
  assert.equal(appToolKind('create_material'), null)
  assert.equal(appToolKind('import_model'), null)
})

test('pedido de cubo ao lado da cadeira não aciona a trava da cadeira', () => {
  const gaps = missingSteps({
    request: 'Crie um cubo de 0,5 m ao lado da cadeira e diga o volume.',
    digest: {
      data: {
        actions: [],
        objects: chairObjects({
          add: [{ name: 'SN_CuboExtra', location_m: [1, 0, 0.25], dimensions_m: [0.5, 0.5, 0.5] }],
        }),
      },
    },
    turn: { captures: 0, played: false, playbackActive: false },
  })
  assert.deepEqual(gaps, [])
})

test('pedido de construir cadeira com a cena vazia ainda pede a receita completa', () => {
  const gaps = missingSteps({
    request: chairRequest,
    digest: { data: { actions: [], objects: [] } },
    turn: chairTurn,
  })
  const gap = gaps.find((item) => /não tem pernas, assento nem encosto/.test(item))
  assert.ok(gap)
  assert.match(gap, /SN_Perna1/)
  assert.match(gap, /SN_Assento/)
  assert.match(gap, /SN_Encosto/)
})

test('três pernas assimétricas com assento na origem não deslocam o alvo', () => {
  const gaps = missingSteps({
    request: chairRequest,
    digest: {
      data: {
        actions: [],
        objects: [
          { name: 'SN_Perna1', location_m: [0.19, 0.19, 0.22], dimensions_m: [0.04, 0.04, 0.44] },
          { name: 'SN_Perna2', location_m: [-0.19, -0.19, 0.22], dimensions_m: [0.04, 0.04, 0.44] },
          { name: 'SN_Perna3', location_m: [0.19, -0.19, 0.22], dimensions_m: [0.04, 0.04, 0.44] },
          { name: 'SN_Assento', location_m: [0, 0, 0.465], dimensions_m: [0.45, 0.45, 0.05] },
          { name: 'SN_Encosto', location_m: [0, 0.2, 0.74], dimensions_m: [0.45, 0.05, 0.5] },
        ],
      },
    },
    turn: chairTurn,
  })
  const gap = gaps.find((item) => /pernas fora dos cantos/.test(item))
  assert.ok(gap)
  assert.match(gap, /add_primitive/)
  assert.match(gap, /SN_Perna4/)
  assert.match(gap, /-0\.19, 0\.19, 0\.22/)
  assert.doesNotMatch(gap, /set_transform/)
})

test('assento flutuando acima das pernas é reposicionado no topo delas', () => {
  const gaps = missingSteps({
    request: chairRequest,
    digest: {
      data: {
        actions: [],
        objects: chairObjects({
          remove: ['SN_Assento'],
          add: [{ name: 'SN_Assento', location_m: [0, 0, 0.6], dimensions_m: [0.45, 0.45, 0.05] }],
        }),
      },
    },
    turn: chairTurn,
  })
  const gap = gaps.find((item) => /assento flutua/.test(item))
  assert.ok(gap)
  assert.match(gap, /SN_Assento/)
  assert.match(gap, /set_transform/)
})

test('encosto ausente é cobrado com posição sobre o assento', () => {
  const gaps = missingSteps({
    request: chairRequest,
    digest: {
      data: { actions: [], objects: chairObjects({ remove: ['SN_Encosto'] }) },
    },
    turn: chairTurn,
  })
  const gap = gaps.find((item) => /criar o encosto/.test(item))
  assert.ok(gap)
  assert.match(gap, /add_primitive/)
  assert.match(gap, /0\.2/)
})

test('revisão visual recebe pedido, peças reais e vocabulário de defeito', () => {
  const prompt = buildVisionReviewPrompt({
    request: 'Construa uma cadeira.',
    digest: { data: { objects: chairObjects() } },
  })
  assert.match(prompt, /Construa uma cadeira/)
  assert.match(prompt, /SN_Perna1/)
  assert.match(prompt, /SN_Assento/)
  assert.match(prompt, /DEFEITO/)
  assert.match(prompt, /OK/)
  assert.match(prompt, /SN_Perna1 toca o chão/)
  assert.match(prompt, /SN_Assento apoia em SN_Perna1/)
  assert.match(prompt, /SN_Encosto apoia em SN_Assento/)
  assert.match(prompt, /mesma linha da borda traseira do assento/)
  assert.match(prompt, /sob cantos distintos do assento/)
  assert.match(prompt, /defeito GRAVE/)
})

test('revisão visual que contradiz as medidas não autoriza correção', () => {
  const falsePositive =
    'DEFEITO: SN_Encosto está muito recuado, não está alinhado com a borda traseira do assento.'
  assert.equal(reviewFixJustified(falsePositive, chairObjects(), null, chairRequest), false)
  assert.equal(
    reviewFixJustified('DEFEITO: SN_Perna1 e SN_Perna2 não tocam o chão.', chairObjects(), null, chairRequest),
    false
  )
  assert.equal(reviewFixJustified('OK', chairObjects(), null, chairRequest), false)
  assert.equal(
    reviewFixJustified('DEFEITO: uma peça está solta no ar.', chairObjects(), null, chairRequest),
    false
  )
})

test('revisão visual de defeito real e medido autoriza correção', () => {
  const broken = [
    { name: 'SN_Perna1', location_m: [0.19, 0.19, 0.22], dimensions_m: [0.04, 0.04, 0.44] },
    { name: 'SN_Perna2', location_m: [0.33, 0.19, 0.22], dimensions_m: [0.04, 0.04, 0.44] },
    { name: 'SN_Perna3', location_m: [0.19, 0.33, 0.22], dimensions_m: [0.04, 0.04, 0.44] },
    { name: 'SN_Assento', location_m: [0.26, 0, 0.6], dimensions_m: [0.45, 0.45, 0.05] },
    { name: 'SN_Encosto', location_m: [0, 0.2, 0.74], dimensions_m: [0.45, 0.05, 0.5] },
  ]
  assert.equal(
    reviewFixJustified(
      'DEFEITO: SN_Assento está solto no ar, longe das pernas.',
      broken,
      null,
      chairRequest
    ),
    true
  )
})

test('"para eu ver" sem animação não exige playback', () => {
  const gaps = missingSteps({
    request: 'Crie uma caixa com textura e capture o viewport para eu ver.',
    digest: { data: { actions: [], objects: [] } },
    turn: { captures: 0, played: false, playbackActive: false },
  })
  assert.ok(gaps.some((gap) => /capturar o viewport/.test(gap)))
  assert.ok(!gaps.some((gap) => /reproduzir/.test(gap)))
})

test('"toque a animação" continua exigindo playback', () => {
  const gaps = missingSteps({
    request: 'Anime a bola quicando e toque a animação para eu ver.',
    digest: { data: { actions: [{ name: 'SN_Anim' }], objects: [] } },
    turn: { captures: 1, played: false, playbackActive: false },
  })
  assert.ok(gaps.some((gap) => /reproduzir/.test(gap)))
})

test('play ligado pelo usuário na timeline do app não vira gap', () => {
  const gaps = missingSteps({
    request: 'Anime a bola quicando e toque a animação para eu ver.',
    digest: { data: { actions: [{ name: 'SN_Anim' }], objects: [], playing: true } },
    turn: { captures: 1, played: false, playbackActive: false },
  })
  assert.ok(!gaps.some((gap) => /reproduzir/.test(gap)))
  assert.ok(!gaps.some((gap) => /pausar/.test(gap)), 'não manda pausar o play do usuário')
})

test('revisão não manda mover peça que está na coordenada pedida', () => {
  const floor = { name: 'SN_Piso', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1] }
  const objects = [
    floor,
    { name: 'SN_Assento', location_m: [0, 0, 0.44], dimensions_m: [0.45, 0.45, 0.05] },
    { name: 'SN_CaixaNova', location_m: [0, 0, 0.25], dimensions_m: [0.5, 0.5, 0.5] },
  ]
  const request =
    'Crie uma caixa de 0,5 m em (0, 0, 0.25) com textura real de madeira clara e capture o viewport para eu ver.'
  const review =
    'DEFEITO: SN_CaixaNova está ligeiramente desalinhada em relação ao SN_Assento, com um pequeno vão visível entre eles.'
  assert.equal(reviewFixJustified(review, objects, floor, request), false)
  const moved = objects.map((obj) =>
    obj.name === 'SN_CaixaNova' ? { ...obj, location_m: [0.35, 0, 0.25] } : obj
  )
  assert.equal(reviewFixJustified(review, moved, floor, request), true)
})

test('revisão de contato é descartada quando a medida prova o apoio', () => {
  const floor = { name: 'SN_Piso', location_m: [0, 0, 0.05], dimensions_m: [4, 4, 0.1] }
  const box = { name: 'SN_CaixaBase', location_m: [0, 0, 0.3], dimensions_m: [0.4, 0.4, 0.4] }
  const request = 'Monte um piso e uma caixa apoiada nele.'
  assert.equal(
    reviewFixJustified('DEFEITO: SN_CaixaBase não toca o chão.', [floor, box], floor, request),
    false
  )
  assert.equal(
    reviewFixJustified('DEFEITO: SN_CaixaBase está inclinada.', [floor, box], floor, request),
    true
  )
})

test('título acima de 80 caracteres não derruba o update_plan', () => {
  const current = [
    { id: 'chair', title: 'Modelagem da Cadeira', status: 'in_progress', stage: 'blockout' },
  ]
  const next = normalizePlanArgs(
    { items: [{ id: 'chair', title: 'x'.repeat(120), status: 'done', stage: 'refine' }] },
    current
  )
  assert.equal(next.items[0].title, 'Modelagem da Cadeira')
  assert.equal(next.items[0].status, 'done')
})

const physicsPlan = () => [
  { id: 'piso', title: 'Criar o piso de 4x4x0.1m', status: 'in_progress', stage: 'blockout' },
  { id: 'torre', title: 'Empilhar 3 caixas de 0.4m no centro', status: 'pending', stage: 'blockout' },
  { id: 'fisica', title: 'Configurar corpos rígidos', status: 'pending', stage: 'refine' },
  { id: 'simulacao', title: 'Executar e assar a simulação', status: 'pending', stage: 'refine' },
  { id: 'visualizacao', title: 'Capturar antes e depois', status: 'pending', stage: 'validate' },
]

test('plano reduzido todo concluído fecha os itens restantes', () => {
  const next = normalizePlanArgs(
    {
      items: [
        { id: '1', note: 'Piso criado.', stage: 'blockout', status: 'done', title: 'Criar o piso' },
        { id: '2', note: 'Torre pronta.', stage: 'construction', status: 'completed', title: 'Construir a torre' },
        { id: '3', status: 'concluído', title: 'Simular a queda' },
      ],
    },
    physicsPlan()
  )
  assert.equal(next.items.length, 5)
  assert.ok(next.items.every((item) => item.status === 'done'))
  assert.ok(next.items.every((item) => item.title && item.stage))
  assert.equal(next.items[2].stage, 'refine')
})

test('item novo sem title é descartado sem derrubar o plano', () => {
  const next = normalizePlanArgs(
    {
      items: [
        { id: 'piso', status: 'done', stage: 'blockout', title: 'Criar o piso' },
        { id: 'novo', status: 'pending' },
      ],
    },
    physicsPlan()
  )
  assert.equal(next.items.length, 5)
  assert.equal(next.items.some((item) => item.id === 'novo'), false)
})

test('um item concluído não fecha o plano inteiro', () => {
  const next = normalizePlanArgs(
    {
      items: [
        { id: 'piso', status: 'done', stage: 'blockout', title: 'Criar o piso' },
      ],
    },
    physicsPlan()
  )
  assert.equal(next.items.length, 5)
  assert.equal(next.items[0].status, 'done')
  assert.equal(next.items.filter((item) => item.status === 'in_progress').length, 1)
  assert.ok(next.items.some((item) => item.status !== 'done'))
})

test('plano inicial sem stage recebe stage padrão', () => {
  const next = normalizePlanArgs(
    { items: [{ id: 'passo1', title: 'Primeiro passo', status: 'in_progress' }] },
    []
  )
  assert.equal(next.items[0].stage, 'refine')
  const done = normalizePlanArgs(
    { items: [{ id: 'passo1', title: 'Primeiro passo', status: 'done' }] },
    []
  )
  assert.equal(done.items[0].stage, 'validate')
})

test('mutação de cena vem do diff do addon, não de lista de nomes', () => {
  const diff = (added = [], modified = [], removed = []) => ({ added, modified, removed })
  const ok = (changed) => ({ ok: true, changed })
  assert.equal(
    sceneMutation(
      'add_face',
      ok(diff(['SN_Face', 'SN_Face_Sclera_L', 'SN_Face_Pupil_R'], [], []))
    ),
    true
  )
  assert.equal(sceneMutation('set_face_pose', ok(diff([], ['SN_Face'], []))), true)
  assert.equal(sceneMutation('lip_sync_face', ok(diff([], ['SN_Face'], []))), true)
  assert.equal(sceneMutation('lip_sync', ok(diff([], ['SN_Face'], []))), true)
  assert.equal(sceneMutation('import_model', ok(diff(['SN_Modelo'], [], []))), true)
  assert.equal(sceneMutation('uv_unwrap', ok(diff([], ['SN_Cadeira_Sento'], []))), true)
  assert.equal(sceneMutation('delete_object', ok(diff([], [], ['SN_Cadeira_Perna4']))), true)
  assert.equal(sceneMutation('set_shading', ok(diff([], [], []))), true)
  assert.equal(sceneMutation('capture_viewport', ok(diff([], [], []))), false)
  assert.equal(sceneMutation('render_camera', ok(diff([], [], []))), false)
  assert.equal(sceneMutation('configure_scene', ok(diff([], [], []))), false)
  assert.equal(sceneMutation('add_audio', ok(diff([], [], []))), false)
  assert.equal(sceneMutation('create_material', ok(diff([], [], []))), false)
  assert.equal(sceneMutation('generate_voice', ok(diff([], [], []))), false)
  assert.equal(sceneMutation('add_face', { ok: true, changed: null }), false)
  assert.equal(sceneMutation('add_face', { ok: true }), false)
  assert.equal(sceneMutation('add_face', { ok: false, changed: diff(['SN_Face']) }), false)
  assert.equal(sceneMutation('add_face', null), false)
})

test('marcadores de discurso não pedem duas capturas', () => {
  // o prompt ao vivo do rosto falante, dito com "Depois gere…" e "antes de encerrar"
  const request =
    'Crie um rosto humano realista com add_face. Depois gere uma voz pt-BR dizendo ' +
    '"Olá! Eu sou o Meshloom e esta é a minha boca falando." com generate_voice, ' +
    'sincronize os lábios com lip_sync no fps da cena, coloque o áudio na timeline com ' +
    'add_audio, crie uma câmera de retrato focando o rosto e renderize um frame em que a ' +
    'boca esteja aberta. Confira com inspect_face antes de encerrar.'
  const digest = {
    data: {
      objects: [{ name: 'SN_Face', shape_keys: 10, shape_key_action: 'SN_Fala_Meshloom' }],
      audio: [{ name: 'SN_Voz_Meshloom' }],
      actions: ['SN_Fala_Meshloom'],
      frame: 9,
      physics: { bodies: [], baked: false },
    },
  }
  const turn = {
    captures: 1,
    played: false,
    playbackActive: false,
    inspectedFace: true,
    faceLipSynced: true,
    faceSuggestedFrame: 9,
    renderedFrames: [9],
    renderDark: false,
  }
  const gaps = missingSteps({ request, digest, turn })
  assert.ok(!gaps.some((gap) => /duas vezes/.test(gap)), gaps)
  const pedido = missingSteps({
    request: 'Rode a física e me mostre o antes e depois do tombo.',
    digest,
    turn: { captures: 1 },
  })
  assert.ok(pedido.some((gap) => /duas vezes/.test(gap)), pedido)
})
