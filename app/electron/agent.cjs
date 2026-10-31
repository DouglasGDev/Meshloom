const fs = require('node:fs')
const { streamChat } = require('./provider.cjs')
const { TOOLS } = require('./toolschemas.cjs')
const { runTextureTool } = require('./textures.cjs')
const { runModelTool } = require('./models.cjs')
const { runWebTool } = require('./web.cjs')
const { runVoiceTool } = require('./voice.cjs')
const { buildSystemPrompt, buildVisionReviewPrompt } = require('./prompt.cjs')

const TEXTURE_TOOLS = new Set(['find_texture', 'download_texture'])
const MODEL_TOOLS = new Set(['find_model', 'download_model'])
const WEB_TOOLS = new Set(['web_search', 'web_fetch'])
const VOICE_TOOLS = new Set(['generate_voice'])
const APP_TOOLS = new Set([...TEXTURE_TOOLS, ...MODEL_TOOLS, ...WEB_TOOLS, ...VOICE_TOOLS])
const PHYSICS_TOOLS = new Set(['add_rigid_body', 'bake_physics'])
const PHYSICS_INTENT =
  /f[íi]sica|corpo\s*r[íi]gido|gravidade|colis[ãa]o|derrub|queda livre|cair|caia|caindo|cai\b|tomb\w*|passive|simul\w*/i

function requestWantsPhysics(text) {
  return PHYSICS_INTENT.test(String(text || ''))
}

const WEB_INTENT =
  /pesquis\w*|\bbus(?:c|qu)\w*|\bprocur\w*|googl\w*|internet|\bweb\b|refer[eê]ncia/i

function requestWantsWeb(text) {
  return WEB_INTENT.test(String(text || ''))
}

function appToolKind(name) {
  if (TEXTURE_TOOLS.has(name)) return 'texture'
  if (MODEL_TOOLS.has(name)) return 'model'
  if (WEB_TOOLS.has(name)) return 'web'
  if (VOICE_TOOLS.has(name)) return 'voice'
  return null
}

function physicsPolicyError(name, request) {
  if (!PHYSICS_TOOLS.has(name) || requestWantsPhysics(request)) return null
  return {
    code: 'POLICY_DENIED',
    message: `${name} não foi pedido: o pedido não menciona física, queda nem colisão.`,
    hint:
      'Não adicione física por conta própria. Fixe as peças com group_objects, capture o resultado se o pedido pediu imagem e responda; ' +
      'add_rigid_body e bake_physics só quando o usuário pedir física, derrubada ou simulação.',
  }
}

const FAILED_STREAK_LIMIT = 12

function loopBreakerHit(failedStreak) {
  return Number(failedStreak) >= FAILED_STREAK_LIMIT
}

const SCENE_QUESTION =
  /quais\s+(objetos|modelos|coisas|pe[çc]as|itens)|o\s+que\s+(tem|h[áa]|existe)|lista(r)?\s+(os\s+|as\s+)?(objetos|modelos|pe[çc]as)|quantos\s+(objetos|modelos)|what('s| is)\s+in\s+the\s+scene|list\s+(the\s+)?objects/i

function isSceneQuestion(text) {
  return SCENE_QUESTION.test(String(text || ''))
}

function sceneFactsText(digest) {
  const data = (digest && digest.data) || {}
  const names = (data.objects || []).map((obj) => obj.name)
  const rev = digest && digest.sceneRev ? digest.sceneRev : data.rev
  if (!names.length) return `Cena rev ${rev}: nenhum objeto na coleção Meshloom.`
  return `Cena rev ${rev}: ${names.length} objeto(s) — ${names.join(', ')}.`
}

const TIMEOUTS = {
  scene_digest: 15000,
  add_primitive: 15000,
  set_transform: 15000,
  delete_object: 10000,
  create_material: 15000,
  assign_material: 15000,
  uv_unwrap: 20000,
  group_objects: 30000,
  set_shading: 5000,
  capture_viewport: 30000,
  add_camera: 15000,
  add_light: 15000,
  configure_scene: 20000,
  render_camera: 120000,
  add_audio: 15000,
  generate_voice: 60000,
  set_frame: 5000,
  keyframe_object: 20000,
  add_rigid_body: 10000,
  bake_physics: 180000,
  add_modifier: 30000,
  control_playback: 5000,
  update_plan: 10000,
  python_exec: 15000,
  find_model: 30000,
  download_model: 120000,
  web_search: 30000,
  web_fetch: 30000,
  import_model: 90000,
}

function makeId(prefix) {
  return prefix + '_' + Date.now().toString(36) + '_' + Math.random().toString(36).slice(2, 7)
}

function fmt(value) {
  return Number(value).toFixed(3).replace(/\.?0+$/, '')
}

function fmtVec(values) {
  if (!Array.isArray(values)) return '?'
  return values.map(fmt).join(', ')
}

function requestedMaterial(text) {
  return /material|textura|madeira|metal|vidro|couro|tecido|acabament|pintad/i.test(
    String(text || '')
  )
}

const PROMISE =
  /(^|[\s,.;:])(vou|vamos|irei|pretendo|deixe-me|[A-Za-z]+(?:arei|irei)|farei|refarei|direi|verei|terei|manterei|poderei|serei|estarei|removerei|moverei|escreverei)([\s,.;:]|$)/i

function promisesAction(text) {
  const value = String(text || '').trim()
  if (!value) return true
  return PROMISE.test(value)
}

function completionNudge({
  content,
  didMutate,
  openTitles,
  reviewed,
  request,
  promiseCount = 0,
  planCount = 0,
}) {
  if (promiseCount < 4 && promisesAction(content)) {
    const excerpt = String(content || '').trim().slice(0, 160)
    return {
      kind: 'promise',
      text:
        (excerpt
          ? `Sua mensagem anuncia uma ação e não veio tool call: "${excerpt}". `
          : 'Sua mensagem veio vazia e sem tool call. ') +
        'Emita agora as tool calls que executam o que você anunciou, no mesmo turno. Não encerre em narração e não deixe passos para depois.',
    }
  }
  if (planCount < 4 && openTitles.length) {
    return {
      kind: 'plan',
      text: `Itens abertos no plano: ${openTitles.join('; ')}. Emita agora a tool call que conclui o próximo item; só marque done com tool result ok.`,
    }
  }
  if (!reviewed && didMutate) {
    return {
      kind: 'review',
      text:
        'Antes de encerrar, confira o pedido original contra o digest acima: ' +
        `"${String(request || '').trim().slice(-400)}". ` +
        'Verifique no digest cada parte que o pedido cita (peças, posições, física, animação, materiais apenas se pedidos). ' +
        'Se faltar qualquer parte pedida, crie ou corrija agora com tools; não afirme que existe sem tool result ok. ' +
        'Não acrescente etapas que o pedido não pediu. Se tudo estiver completo, responda apenas "completo".',
    }
  }
  return null
}

function recentRequest(history) {
  const texts = history
    .filter((message) => message.role === 'user' && !message.nudge)
    .map((message) => String(message.content || '').trim())
    .filter(Boolean)
  return texts.slice(-3).join(' / ')
}

function requestedPauseFrame(text) {
  const match = String(text || '').match(
    /(?:paus\w*|volte|voltar|termine|terminar|pare)[^.]*?frame\s*(\d+)/i
  )
  return match ? Number(match[1]) : null
}

const TOOL_INTENTS = [
  {
    test: /(mass|massa|peso)/i,
    tool: 'add_rigid_body',
    args: '{"object": "<peça>", "type": "ACTIVE", "mass": 5}',
    note: 'add_rigid_body no MESMO objeto atualiza a massa sem apagar a peça; para derrubar uma torre use caixas de 5 kg e esfera de 30 kg.',
  },
  {
    test: /(veloc|velocity|impulso|arremess)/i,
    tool: 'set_transform',
    args: '{"object": "<peça>", "location_m": [0.3, 0, 2]}',
    note: 'corpo rígido não tem velocidade inicial: a queda vem da altura e do deslocamento lateral.',
  },
  {
    test: /(set_?location|localiza|posicion|position|mover|move|arrast|desloc)/i,
    tool: 'set_transform',
    args: '{"object": "<peça>", "location_m": [x, y, z]}',
    note: 'use delta_m para deslocamento relativo e rest_on para apoiar no topo de outra peça.',
  },
  { test: /(keyframe|key\b|anim|chave|action)/i, tool: 'keyframe_object' },
  { test: /(material|textur|cor\b|pintar)/i, tool: 'assign_material' },
  { test: /(uv|unwrap|desdobr)/i, tool: 'uv_unwrap' },
  { test: /(shade|shading|smooth|flat|suaviz)/i, tool: 'set_shading' },
  { test: /(modif|subdiv|bevel|array|solidif|espelh)/i, tool: 'add_modifier' },
  { test: /(play|pause|reprodu|toque|tocar)/i, tool: 'control_playback', args: '{"action": "play"}' },
  { test: /(\bframe\b)/i, tool: 'set_frame', args: '{"frame": 1}' },
  { test: /(captur|render|screenshot|foto|viewport)/i, tool: 'capture_viewport', args: '{"view": "iso"}' },
  { test: /(delet|exclu|remov)/i, tool: 'delete_object' },
  { test: /(mov|transform|posicion|girar|rotac)/i, tool: 'set_transform' },
  { test: /(bake|assar|simul)/i, tool: 'bake_physics', args: '{"frame_start": 1, "frame_end": 72}' },
  { test: /(cri|primitiv|cube|caixa|esfera|cilindro|cone|toro|piso)/i, tool: 'add_primitive' },
  { test: /(digest|cena|estado)/i, tool: 'scene_digest' },
  { test: /(plan|etapa)/i, tool: 'update_plan' },
  { test: /(python|script)/i, tool: 'python_exec' },
]

function unknownToolHint(name, objectNames = []) {
  const valid = TOOLS.map((tool) => tool.function.name)
  const intent = TOOL_INTENTS.find((item) => item.test.test(String(name || '')))
  const suggestion = intent
    ? `Use ${intent.tool}${intent.args ? ' ' + intent.args : ''}.${intent.note ? ' ' + intent.note : ''}`
    : ''
  const objects = objectNames.length
    ? `Objetos reais da cena (use estes nomes exatos): ${objectNames.join(', ')}.`
    : ''
  return [suggestion, `Tools válidas: ${valid.join(', ')}.`, objects]
    .filter(Boolean)
    .join(' ')
}

function objectBox(obj) {
  const bounds = obj && Array.isArray(obj.bounds_m) ? obj.bounds_m : null
  if (
    bounds &&
    bounds.length === 2 &&
    [...bounds[0], ...bounds[1]].every((value) => Number.isFinite(Number(value)))
  ) {
    const [min, max] = bounds.map((corner) => corner.map(Number))
    const w = max[0] - min[0]
    const d = max[1] - min[1]
    const h = max[2] - min[2]
    return {
      name: String(obj.name || ''),
      x: (min[0] + max[0]) / 2,
      y: (min[1] + max[1]) / 2,
      z: (min[2] + max[2]) / 2,
      w,
      d,
      h,
      bottom: min[2],
      top: max[2],
    }
  }
  const loc = obj && Array.isArray(obj.location_m) ? obj.location_m.map(Number) : null
  const dims = obj && Array.isArray(obj.dimensions_m) ? obj.dimensions_m.map(Number) : null
  if (!loc || !dims || loc.length < 3 || dims.length < 3) return null
  const [x, y, z] = loc
  const [w, d, h] = dims
  if (![x, y, z, w, d, h].every(Number.isFinite)) return null
  return {
    name: String(obj.name || ''),
    x,
    y,
    z,
    w,
    d,
    h,
    bottom: z - h / 2,
    top: z + h / 2,
  }
}

function fmtPoint(values) {
  return `[${values.map((value) => Number(value).toFixed(2)).join(', ')}]`
}

function setCall(name, location) {
  return `set_transform {"object": "${name}", "location_m": ${fmtPoint(location)}}`
}

function addCall(name, dims, location) {
  return `add_primitive {"type": "cube", "name": "${name}", "dimensions_m": ${fmtPoint(dims)}, "location_m": ${fmtPoint(location)}}`
}

function joinedChairBox(objectList) {
  const boxes = (objectList || [])
    .map(objectBox)
    .filter(Boolean)
    .filter((box) => !/piso|chao|ch[ãa]o|floor/i.test(box.name))
  const named = boxes.find((box) => /cadeira|chair/i.test(box.name))
  const parts = boxes.filter((box) =>
    /assento|seat|encosto|respaldo|perna|\bleg\b|\bp[ée]s/i.test(box.name)
  )
  const candidate = named || (parts.length === 1 ? parts[0] : null)
  if (!candidate) return null
  const chairShape =
    candidate.w >= 0.3 &&
    candidate.w <= 0.8 &&
    candidate.d >= 0.3 &&
    candidate.d <= 0.8 &&
    candidate.h >= 0.6 &&
    candidate.h <= 1.2 &&
    candidate.bottom >= -0.03 &&
    candidate.bottom <= 0.05
  return chairShape ? candidate : null
}

function chairAssemblyGaps(objectList, floorObj, wants, options = {}) {
  const boxes = objectList.map(objectBox).filter(Boolean)
  if (joinedChairBox(objectList)) return []
  const seat = boxes.find((box) => /assento|seat/i.test(box.name)) || null
  const back = boxes.find((box) => /encosto|respaldo/i.test(box.name)) || null
  const legs = boxes.filter(
    (box) => box !== seat && box !== back && /perna|\bleg\b|\bp[ée]s?\b/i.test(box.name)
  )
  const floor = objectBox(floorObj)
  const gaps = []

  if (!seat && !back && !legs.length) {
    const ground = floor && Math.abs(floor.x) <= floor.w / 2 && Math.abs(floor.y) <= floor.d / 2
      ? floor.top
      : 0
    const createLegs = [
      [-0.19, -0.19],
      [0.19, -0.19],
      [-0.19, 0.19],
      [0.19, 0.19],
    ].map(([x, y], index) =>
      addCall(`SN_Perna${index + 1}`, [0.04, 0.04, 0.44], [x, y, ground + 0.22])
    )
    gaps.push(
      `a cadeira não tem pernas, assento nem encosto na cena: crie ${createLegs.join(', ')}; ` +
        `assento ${addCall('SN_Assento', [0.45, 0.45, 0.05], [0, 0, ground + 0.465])}; ` +
        `encosto ${addCall('SN_Encosto', [0.45, 0.05, 0.5], [0, 0.2, ground + 0.74])}`
    )
    return gaps
  }

  const seatW = seat ? seat.w : 0.45
  const seatD = seat ? seat.d : 0.45
  const seatH = seat ? seat.h : 0.05
  const legW = legs.length ? legs[0].w : 0.04
  const legD = legs.length ? legs[0].d : 0.04
  const legH = legs.length ? legs[0].h : 0.44
  const legSpreadX =
    legs.length >= 2 ? Math.max(...legs.map((leg) => leg.x)) - Math.min(...legs.map((leg) => leg.x)) : 0
  const legSpreadY =
    legs.length >= 2 ? Math.max(...legs.map((leg) => leg.y)) - Math.min(...legs.map((leg) => leg.y)) : 0
  const validBase = legs.length >= 3 && legSpreadX >= seatW * 0.6 && legSpreadY >= seatD * 0.6
  const legMinX = legs.length ? Math.min(...legs.map((leg) => leg.x)) : 0
  const legMaxX = legs.length ? Math.max(...legs.map((leg) => leg.x)) : 0
  const legMinY = legs.length ? Math.min(...legs.map((leg) => leg.y)) : 0
  const legMaxY = legs.length ? Math.max(...legs.map((leg) => leg.y)) : 0
  const seatAboveLegs =
    Boolean(seat) &&
    legs.length >= 2 &&
    seat.x >= legMinX - 0.08 &&
    seat.x <= legMaxX + 0.08 &&
    seat.y >= legMinY - 0.08 &&
    seat.y <= legMaxY + 0.08
  // Com assento sobre as pernas, ele ancora o centro: o centroide das pernas muda a
  // cada perna corrigida e faria o alvo fugir.
  const centerX = validBase && !seatAboveLegs
    ? legs.reduce((sum, leg) => sum + leg.x, 0) / legs.length
    : seat
      ? seat.x
      : 0
  const centerY = validBase && !seatAboveLegs
    ? legs.reduce((sum, leg) => sum + leg.y, 0) / legs.length
    : seat
      ? seat.y
      : 0
  const onFloor =
    Boolean(floor) &&
    Math.abs(centerX - floor.x) <= floor.w / 2 + 0.01 &&
    Math.abs(centerY - floor.y) <= floor.d / 2 + 0.01
  const ground = onFloor ? floor.top : 0
  const legZ = ground + legH / 2
  const legTop = ground + legH
  const inset = 0.015
  const dx = Math.max(0.06, seatW / 2 - legW / 2 - inset)
  const dy = Math.max(0.06, seatD / 2 - legD / 2 - inset)
  const corners = [
    [centerX - dx, centerY - dy],
    [centerX + dx, centerY - dy],
    [centerX - dx, centerY + dy],
    [centerX + dx, centerY + dy],
  ]
  const unused = corners.map((_, index) => index)
  const moves = []
  for (const leg of legs) {
    let best = -1
    let bestDist = Infinity
    for (const index of unused) {
      const dist = Math.hypot(leg.x - corners[index][0], leg.y - corners[index][1])
      if (dist < bestDist) {
        bestDist = dist
        best = index
      }
    }
    if (best < 0) continue
    unused.splice(unused.indexOf(best), 1)
    const target = [corners[best][0], corners[best][1], legZ]
    const off = Math.hypot(leg.x - target[0], leg.y - target[1])
    if (off > 0.02 || Math.abs(leg.bottom - ground) > 0.02) {
      moves.push(setCall(leg.name, target))
    }
  }
  const existingNames = new Set(boxes.map((box) => box.name))
  const creations = []
  if (wants.legs) {
    for (const index of unused) {
      let suffix = 1
      while (existingNames.has(`SN_Perna${suffix}`)) suffix += 1
      const name = `SN_Perna${suffix}`
      existingNames.add(name)
      creations.push(
        addCall(name, [legW, legD, legH], [corners[index][0], corners[index][1], legZ])
      )
    }
  }
  if (moves.length || creations.length) {
    gaps.push(
      `pernas fora dos cantos do assento ou soltas do chão (alvo: centro do assento ±${dx.toFixed(2)} m em x e ±${dy.toFixed(2)} m em y, base em z=${ground.toFixed(2)}): ` +
        `${[...moves, ...creations].join(', ')}`
    )
  } else if (legs.length > 4) {
    gaps.push(`há ${legs.length} pernas na cena: uma cadeira simples usa 4; remova o excesso com delete_object`)
  }

  const expectedSeatZ = legTop + seatH / 2
  if (!seat) {
    if (wants.seat) {
      gaps.push(
        `criar o assento apoiado no topo das pernas: ${addCall('SN_Assento', [seatW, seatD, seatH], [centerX, centerY, expectedSeatZ])}`
      )
    }
  } else if (wants.seat) {
    const seatOff = Math.hypot(seat.x - centerX, seat.y - centerY)
    const seatGapZ = seat.bottom - legTop
    if (Math.abs(seatGapZ) > 0.02 || seatOff > 0.03) {
      const reason =
        Math.abs(seatGapZ) > 0.02
          ? `o assento ${seatGapZ > 0 ? `flutua ${seatGapZ.toFixed(2)} m acima` : `penetra ${Math.abs(seatGapZ).toFixed(2)} m no`} do topo das pernas`
          : 'o assento está deslocado em relação às pernas'
      gaps.push(`${reason}: ${setCall(seat.name, [centerX, centerY, expectedSeatZ])}`)
    }
  }

  const seatTopZ = expectedSeatZ + seatH / 2
  if (wants.back && !back) {
    gaps.push(
      `criar o encosto em pé sobre o assento, recuado até a borda: ${addCall('SN_Encosto', [seatW, 0.05, 0.5], [centerX, centerY + seatD / 2 - 0.025, seatTopZ + 0.25])}`
    )
  } else if (wants.back && back) {
    const backEdgeY =
      centerY + Math.sign(back.y - centerY || 1) * (seatD / 2 - back.d / 2)
    const expectedBackZ = seatTopZ + back.h / 2
    const off = Math.hypot(back.x - centerX, back.y - backEdgeY)
    if (Math.abs(back.bottom - seatTopZ) > 0.02 || off > 0.03) {
      gaps.push(
        `o encosto não está apoiado no assento (base em ${back.bottom.toFixed(2)} m, topo do assento em ${seatTopZ.toFixed(2)} m): ` +
          setCall(back.name, [centerX, backEdgeY, expectedBackZ])
      )
    }
  }
  const chairParts = boxes.filter(
    (box) => box === seat || box === back || /perna|\bleg\b|\bp[ée]s?\b/i.test(box.name)
  )
  if (options.requireJoin !== false && !gaps.length && chairParts.length >= 2) {
    const existingChair = boxes.find((box) => /cadeira|chair/i.test(box.name))
    const targets = chairParts.map((box) => box.name)
    if (existingChair && !targets.includes(existingChair.name)) targets.push(existingChair.name)
    const joinName = existingChair ? existingChair.name : 'SN_Cadeira'
    gaps.push(
      `a cadeira está montada mas solta em ${targets.length} peças: fixe tudo num único objeto com ` +
        `group_objects {"objects": [${targets.map((name) => `"${name}"`).join(', ')}], "mode": "join", "name": "${joinName}"}` +
        ' — só depois capture; física apenas se o pedido pedir'
    )
  }
  return gaps
}

function isChairBuild(text) {
  const t = String(text || '')
  const chairIndex = t.search(/cadeira|poltrona|\bbanco\b/i)
  if (chairIndex < 0) return false
  const before = t.slice(Math.max(0, chairIndex - 48), chairIndex)
  const verb = /(cri(?:e|a|ar)|constru\w*|mont\w*|model\w*|fa[çc]a|desenh\w*)\s+/i.exec(before)
  if (!verb) return false
  const between = before.slice(verb.index + verb[0].length)
  return !/cubo|caixa|esfera|cilindro|cone|piso|ch[ãa]o|torre|mesa|bola|objeto/i.test(between)
}

function chairWants(text) {
  return {
    seat: !/sem\s+assento/i.test(String(text || '')),
    legs: !/sem\s+pernas/i.test(String(text || '')),
    back: !/sem\s+encosto|sem\s+respaldo/i.test(String(text || '')),
  }
}

function escapeRegex(value) {
  return String(value).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

function mentionedObjects(review, objectList) {
  const text = String(review || '')
  return (objectList || [])
    .map((obj) => String((obj && obj.name) || ''))
    .filter((name) => {
      if (!name) return false
      return new RegExp(`(?<![A-Za-z0-9_])${escapeRegex(name)}(?![A-Za-z0-9_])`, 'i').test(text)
    })
}

function hasVerifiedContact(name, objectList, floorObj) {
  const boxes = (objectList || []).map(objectBox).filter(Boolean)
  const target = boxes.find((box) => box.name === name)
  if (!target) return false
  const floor = objectBox(floorObj)
  if (floor && Math.abs(target.bottom - floor.top) <= 0.02) return true
  if (!floor && Math.abs(target.bottom) <= 0.02) return true
  return boxes.some((lower) => {
    if (lower === target) return false
    const overlapX = Math.abs(target.x - lower.x) <= (target.w + lower.w) / 2 + 0.02
    const overlapY = Math.abs(target.y - lower.y) <= (target.d + lower.d) / 2 + 0.02
    return overlapX && overlapY && Math.abs(target.bottom - lower.top) <= 0.02
  })
}

const CONTACT_CLAIM =
  /flutu|solto|solt[ao]s?\b|desconect|n[ãa]o\s+(?:toca|encosta|apoi)|sem\s+contato|v[ãa]o|afastad|distante|longe|no\s+ar|separad/i
const CHAIR_PART = /assento|seat|encosto|respaldo|perna|\bleg\b|p[ée]s/i

function requestedPositions(request) {
  const positions = []
  const pattern =
    /[\(\[]\s*(-?\d+(?:[.,]\d+)?)\s*[,;]\s*(-?\d+(?:[.,]\d+)?)\s*[,;]\s*(-?\d+(?:[.,]\d+)?)\s*[\)\]]/g
  const text = String(request || '')
  let match
  while ((match = pattern.exec(text))) {
    positions.push(match.slice(1, 4).map((value) => Number(String(value).replace(',', '.'))))
  }
  return positions
}

function standsWhereRequested(name, objectList, request) {
  const box = objectBox((objectList || []).find((obj) => obj && obj.name === name))
  if (!box) return false
  return requestedPositions(request).some(
    (position) =>
      Math.hypot(box.x - position[0], box.y - position[1], box.z - position[2]) <= 0.03
  )
}

function reviewFixJustified(review, objectList, floorObj, request) {
  if (!/^\s*defeito/i.test(String(review || ''))) return false
  const mentioned = mentionedObjects(review, objectList)
  if (!mentioned.length) return false
  // Coordenada explícita no pedido vence a impressão da revisão: a peça está onde foi mandada.
  if (mentioned.some((name) => standsWhereRequested(name, objectList, request))) return false
  if (CONTACT_CLAIM.test(review) && mentioned.every((name) => hasVerifiedContact(name, objectList, floorObj))) {
    return false
  }
  if (
    isChairBuild(request) &&
    mentioned.every((name) => CHAIR_PART.test(name)) &&
    chairAssemblyGaps(objectList || [], floorObj, chairWants(request), { requireJoin: false }).length === 0
  ) {
    return false
  }
  return true
}

function missingSteps({ request, digest, turn }) {
  const text = String(request || '')
  const data = (digest && digest.data) || {}
  const gaps = []
  const wantsPhysics = requestWantsPhysics(text)
  const wantsAnimation = /anima|keyframe|quic|moviment|oscil|gir(?:ar|a\b)|rotac|balan[cç]/i.test(
    text
  )
  const wantsKeyframes =
    wantsAnimation && (!wantsPhysics || /keyframe|quic|anime|animar/i.test(text))
  if (wantsKeyframes && !(data.actions || []).length) {
    gaps.push('criar a animação com keyframe_object')
  }
  const rangeMatch = text.match(/frames?\s*(\d+)\s*(?:e|a|–|-|até)\s*(\d+)/i)
  if (wantsKeyframes && rangeMatch && (data.actions || []).length) {
    const from = Number(rangeMatch[1])
    const to = Number(rangeMatch[2])
    const animated = (data.objects || []).filter((obj) => obj.action)
    const covers = animated.some(
      (obj) =>
        Array.isArray(obj.action_range) &&
        obj.action_range[0] <= from &&
        obj.action_range[1] >= to
    )
    if (!covers) {
      gaps.push(
        `completar a animação na mesma ação até cobrir os frames ${from}–${to} (mesmo action_name, sem replace; pode dividir as chaves em chamadas de 4 a 6 chaves)`
      )
    }
  }
  // "para eu ver"/"quero ver" só pedem playback quando há animação ou física para assistir;
  // num pedido de modelagem eles se referem à captura.
  const wantsPlayback =
    (wantsAnimation || wantsPhysics) &&
    /toque|tocar|reproduz|reproduza|para eu ver|quero ver|mostre a anima|veja a anima/i.test(text)
  if (wantsPlayback && !turn.played) {
    gaps.push('reproduzir com control_playback action "play"')
  }
  const pauseFrame = requestedPauseFrame(text)
  if (pauseFrame !== null && Number(data.frame) !== pauseFrame) {
    gaps.push(`voltar ao frame ${pauseFrame} com set_frame`)
  }
  if ((wantsPlayback || pauseFrame !== null) && turn.playbackActive) {
    gaps.push('pausar a reprodução com control_playback action "pause"')
  }
  const wantsAirAndGround = /frame no ar/i.test(text) && /frame no ch[ãa]o/i.test(text)
  const wantsBeforeAfter = /antes/i.test(text) && /depois/i.test(text)
  const wantsTwoCaptures = wantsAirAndGround || wantsBeforeAfter
  if (/capture|captura/i.test(text) && !turn.captures && !wantsTwoCaptures) {
    gaps.push('capturar o viewport com capture_viewport')
  }
  if (wantsTwoCaptures && turn.captures < 2) {
    gaps.push(
      wantsAirAndGround
        ? 'capturar o viewport duas vezes: um frame no ar e um frame no chão'
        : 'capturar o viewport duas vezes: antes e depois da simulação'
    )
  }
  const wantsTower = /torre|empilh|pilha/i.test(text)
  const wantsImpact = /derrub|derrube|cai\b|queda|impacto|colid/i.test(text)
  const physicsBaked = Boolean((data.physics || {}).baked)
  const objectList = data.objects || []
  const dropMatch =
    text.match(/(\d+(?:[.,]\d+)?)\s*m\s*de\s*altura/i) ||
    text.match(/altura\s*(?:de\s*)?(\d+(?:[.,]\d+)?)\s*m/i)
  const dropHeight = dropMatch ? Number(dropMatch[1].replace(',', '.')) : 2
  const ballMatch = text.match(/(?:esfera|bola)\s*de\s*(\d+(?:[.,]\d+)?)\s*m/i)
  const ballSize = ballMatch ? Number(ballMatch[1].replace(',', '.')) : 0.5
  const fakeBalls = objectList.filter(
    (obj) =>
      (obj.collision_shape === 'SPHERE' || /esfera|bola/i.test(obj.name || '')) &&
      Number.isFinite(Number(obj.tris)) &&
      Number(obj.tris) <= 12
  )
  const fakeBallNames = new Set(fakeBalls.map((obj) => obj.name))
  const floorObj = objectList.find(
    (obj) =>
      /piso|chao|ch[ãa]o|floor/i.test(obj.name) &&
      Array.isArray(obj.location_m) &&
      Array.isArray(obj.dimensions_m)
  )
  const floorTop = floorObj ? floorObj.location_m[2] + floorObj.dimensions_m[2] / 2 : null
  const towerBoxList = objectList
    .filter(
      (obj) =>
        /caixa|cubo|bloco|torre|nivel|n[íi]vel/i.test(obj.name) &&
        !fakeBallNames.has(obj.name) &&
        Array.isArray(obj.location_m) &&
        Array.isArray(obj.dimensions_m)
    )
    .sort((a, b) => a.location_m[2] - b.location_m[2])
  let liftSteps = ''
  if (floorTop !== null && towerBoxList.length) {
    let cursor = floorTop
    liftSteps = towerBoxList
      .map((box, index) => {
        const z = cursor + box.dimensions_m[2] / 2
        cursor += box.dimensions_m[2]
        const top = index === towerBoxList.length - 1
        const x = wantsPhysics ? (top ? 0.08 : 0) : box.location_m[0]
        const y = wantsPhysics ? 0 : box.location_m[1]
        return `${box.name} em (${x}, ${y}, ${z.toFixed(2)})`
      })
      .join(', ')
  }
  if (wantsTower) {
    const boxes = (data.objects || []).filter(
      (obj) =>
        /caixa|cubo|bloco|box|torre|nivel|n[íi]vel/i.test(obj.name) &&
        Array.isArray(obj.dimensions_m) &&
        Array.isArray(obj.location_m)
    )
    const stacked =
      boxes.length >= 2 &&
      boxes.some((upper) =>
        boxes.some((lower) => {
          if (lower === upper) return false
          const overlapX =
            Math.abs(upper.location_m[0] - lower.location_m[0]) <=
            (upper.dimensions_m[0] + lower.dimensions_m[0]) / 2 + 0.02
          const overlapY =
            Math.abs(upper.location_m[1] - lower.location_m[1]) <=
            (upper.dimensions_m[1] + lower.dimensions_m[1]) / 2 + 0.02
          const gap =
            upper.location_m[2] -
            upper.dimensions_m[2] / 2 -
            (lower.location_m[2] + lower.dimensions_m[2] / 2)
          return overlapX && overlapY && Math.abs(gap) <= 0.02
        })
      )
    let spread = 0
    for (const a of boxes) {
      for (const b of boxes) {
        spread = Math.max(
          spread,
          Math.hypot(a.location_m[0] - b.location_m[0], a.location_m[1] - b.location_m[1])
        )
      }
    }
    const toppled = wantsPhysics && physicsBaked && spread > 0.3
    const lowestBox = towerBoxList[0]
    const lowestBottom = lowestBox
      ? lowestBox.location_m[2] - lowestBox.dimensions_m[2] / 2
      : null
    const sunk = floorTop !== null && lowestBottom !== null && lowestBottom < floorTop - 0.02
    if (sunk && !toppled) {
      gaps.push(
        `as caixas estão embutidas no piso (${lowestBox.name} com base em ${lowestBottom.toFixed(2)} m, topo do piso em ${floorTop.toFixed(2)} m): eleve com set_transform (${liftSteps}) e refaça bake_physics — corpos sobrepostos no frame 1 explodem a simulação`
      )
    }
    if (boxes.length >= 2 && !stacked && !toppled && !sunk) {
      gaps.push(
        'empilhar as caixas de verdade: cada caixa apoia no topo da anterior com rest_on (nunca repita o mesmo z)'
      )
    }
  }
  if (isChairBuild(text)) {
    const articulated =
      /anima|keyframe|gaveta|dobradi|abrir|fechar|desliz|girar|gire\b/i.test(text)
    gaps.push(
      ...chairAssemblyGaps(objectList, floorObj, chairWants(text), {
        requireJoin: !articulated,
      })
    )
  }
  const physics = data.physics || {}
  if (wantsPhysics && !(physics.bodies || []).length) {
    gaps.push('adicionar os corpos rígidos com add_rigid_body')
  }
  if (wantsPhysics) {
    const bodySet = new Set(physics.bodies || [])
    const objects = data.objects || []
    const floors = objects.filter((obj) => /piso|chao|ch[ãa]o|floor/i.test(obj.name))
    if (/piso|ch[ãa]o/i.test(text) && floors.length && !floors.some((obj) => bodySet.has(obj.name))) {
      gaps.push('aplicar add_rigid_body PASSIVE no piso')
    }
    const spheres = objects.filter((obj) => /esfera|bola/i.test(obj.name))
    if (!wantsKeyframes && spheres.length && !spheres.some((obj) => bodySet.has(obj.name))) {
      gaps.push('aplicar add_rigid_body ACTIVE na esfera')
    }
    const boxesActive =
      /(caixas?|cubos?)[^.]{0,48}(active|f[íi]sica|corpo\s*r[íi]gido)|(active|f[íi]sica|corpo\s*r[íi]gido)[^.]{0,48}(caixas?|cubos?)/i.test(
        text
      )
    const boxes = objects.filter(
      (obj) =>
        /caixa|cubo|bloco|torre|nivel|n[íi]vel/i.test(obj.name) &&
        !fakeBallNames.has(obj.name)
    )
    if (boxesActive && boxes.length && !boxes.every((obj) => bodySet.has(obj.name))) {
      gaps.push('aplicar add_rigid_body ACTIVE em todas as caixas')
    }
    const ballRequested = /esfera|bola/i.test(text) && !wantsKeyframes
    if (fakeBalls.length) {
      const fake = fakeBalls[0]
      gaps.push(
        `substituir ${fakeBalls.map((item) => item.name).join(', ')}: malha de cubo (${fake.tris} triângulos) com colisão esférica não é uma esfera e explode a simulação quando nasce dentro da torre. delete_object {"object": "${fake.name}"}, crie add_primitive {"type": "sphere", "name": "SN_Esfera", "dimensions_m": [${ballSize}, ${ballSize}, ${ballSize}], "location_m": [0.35, 0, ${dropHeight}]}, aplique add_rigid_body {"type": "ACTIVE", "mass": 30} e refaça bake_physics`
      )
    } else if (
      ballRequested &&
      !spheres.length &&
      !objects.some((obj) => obj.collision_shape === 'SPHERE')
    ) {
      gaps.push(
        `criar a esfera de verdade com add_primitive {"type": "sphere", "name": "SN_Esfera", "dimensions_m": [${ballSize}, ${ballSize}, ${ballSize}], "location_m": [0.35, 0, ${dropHeight}]} e add_rigid_body {"type": "ACTIVE", "mass": 30}`
      )
    }
  }
  if (wantsPhysics && !physics.baked) {
    gaps.push('assar a simulação com bake_physics')
  }
  const towerMoves = (turn.bakeMoves || []).filter(
    (item) =>
      /caixa|cubo|bloco|torre|nivel|n[íi]vel/i.test(String(item.object || '')) &&
      !fakeBallNames.has(String(item.object || ''))
  )
  const towerImpacts = (turn.bakeImpacts || []).filter(
    (item) =>
      /caixa|cubo|bloco|torre|nivel|n[íi]vel/i.test(String(item.object || '')) &&
      !fakeBallNames.has(String(item.object || ''))
  )
  const towerContact = towerImpacts.some((item) => Number(item.penetration_m) >= -0.01)
  const displaced = towerMoves.filter((item) => Number(item.moved_m) >= 0.3)
  const startFrame = Number(physics.frame_start ?? 1)
  const startOverlap = wantsImpact
    ? (turn.bakeImpacts || []).find(
        (item) =>
          Number(item.frame) <= startFrame + 1 && Number(item.penetration_m) >= -0.01
      )
    : undefined
  const startOverlapIsFake =
    Boolean(startOverlap) && fakeBallNames.has(String(startOverlap.sphere || ''))
  const sceneNames = ((data.objects || []).map((obj) => obj.name) || []).filter(Boolean)
  const towerBoxNames = sceneNames.filter(
    (name) => /caixa|cubo|bloco/i.test(name) && !fakeBallNames.has(name)
  )
  const sphereName = sceneNames.find((name) => /esfera|bola/i.test(name)) || 'a esfera'
  const massStep = towerBoxNames.length
    ? `${towerBoxNames.join(', ')} com add_rigid_body {"type": "ACTIVE", "mass": 5} e ${sphereName} com add_rigid_body {"type": "ACTIVE", "mass": 30}`
    : 'add_rigid_body {"type": "ACTIVE", "mass": 5} em cada caixa e {"type": "ACTIVE", "mass": 30} na esfera'
  const namedTop = towerBoxList
    .filter((box) => /\d/.test(box.name))
    .sort(
      (a, b) =>
        Number(b.name.match(/\d+/)[0]) - Number(a.name.match(/\d+/)[0])
    )[0]
  const towerTop = namedTop || (towerBoxList.length ? towerBoxList[towerBoxList.length - 1] : null)
  const staggerStep = towerTop
    ? `alinhe as caixas de baixo no centro e desloque só ${towerTop.name} 8 cm em x com set_transform {"object": "${towerTop.name}", "location_m": [0.08, 0, ${Number(towerTop.location_m[2]).toFixed(2)}]}`
    : 'alinhe as caixas de baixo no centro e desloque só a caixa de cima 8 cm em x com set_transform'
  const towerNeeded = Math.min(2, towerMoves.length)
  const maxBoxMove = Math.max(0, ...towerMoves.map((item) => Number(item.moved_m) || 0))
  if (wantsTower && physicsBaked && startOverlap && !startOverlapIsFake) {
    gaps.push(
      `a esfera ${startOverlap.sphere} já começa sobreposta a ${startOverlap.object} no frame ${startOverlap.frame} (penetração ${Number(startOverlap.penetration_m).toFixed(2)} m)${maxBoxMove > 5 ? ` e a simulação explodiu (${maxBoxMove.toFixed(1)} m)` : ''}: reposicione com set_transform {"object": "${startOverlap.sphere}", "location_m": [0.35, 0, ${dropHeight}]} e refaça bake_physics antes de capturar`
    )
  } else if (wantsTower && physicsBaked && maxBoxMove > 5 && !startOverlapIsFake) {
    gaps.push(
      `a simulação explodiu: uma caixa se deslocou ${maxBoxMove.toFixed(1)} m no bake em vez de assentar — corpos sobrepostos no frame 1 (caixa embutida no piso ou na caixa de baixo) são arremessados. ${liftSteps ? `Reposicione a pilha com set_transform (${liftSteps})` : 'Separe as caixas no frame inicial com set_transform'} e refaça bake_physics antes de capturar`
    )
  } else if (wantsTower && towerMoves.length >= 2 && displaced.length < towerNeeded) {
    gaps.push(
      towerContact
        ? `a esfera tocou a torre mas ela não desabou (${displaced.length} de ${towerMoves.length} caixas passaram de 0,3 m): desloque a esfera com set_transform {"object": "${sphereName}", "location_m": [0.35, 0, ${dropHeight}]}; ${staggerStep}; ajuste a massa nas MESMAS peças (${massStep}); nunca delete_object; refaça bake_physics antes de capturar`
        : `a torre continua em pé depois do bake: desloque a esfera com set_transform {"object": "${sphereName}", "location_m": [0.35, 0, ${dropHeight}]}, ${staggerStep}, ${massStep} e refaça bake_physics antes de capturar`
    )
  }
  if (
    wantsTower &&
    towerImpacts.length &&
    towerImpacts.every((item) => Number(item.penetration_m) < -0.01)
  ) {
    gaps.push(
      `a esfera não tocou a torre no bake: reposicione-a com set_transform {"object": "${sphereName}", "location_m": [0.35, 0, ${dropHeight}]} e refaça bake_physics`
    )
  }
  if (wantsPhysics && wantsBeforeAfter && (turn.captureFrames || []).length >= 2) {
    const frames = turn.captureFrames.filter((frame) => Number.isFinite(frame))
    const start = Number(physics.frame_start ?? 1)
    const end = Number(physics.frame_end ?? start)
    if (frames.length && !frames.some((frame) => frame <= start + 1)) {
      gaps.push(
        `capturar o antes no frame inicial (${start}) com set_frame antes de capture_viewport`
      )
    }
    if (frames.length && !frames.some((frame) => frame >= end - 1)) {
      gaps.push(
        `capturar o depois no frame final da simulação (${end}), com a cena assentada: pause, set_frame ${end} e capture_viewport`
      )
    }
  }
  return gaps
}

function missingMaterialObjects(request, digest) {
  if (!requestedMaterial(request)) return []
  const objects = (digest && digest.data && digest.data.objects) || []
  return objects.filter((obj) => !(obj.materials || []).length).map((obj) => obj.name)
}

const PLAN_STATUS_ALIASES = {
  completed: 'done',
  complete: 'done',
  finished: 'done',
  finish: 'done',
  feito: 'done',
  concluido: 'done',
  'concluído': 'done',
  terminado: 'done',
  'in progress': 'in_progress',
  'in-progress': 'in_progress',
  inprogress: 'in_progress',
  'em andamento': 'in_progress',
}

function canonicalPlanStatus(value) {
  if (value === undefined || value === null || value === '') return value
  const key = String(value).trim().toLowerCase()
  return PLAN_STATUS_ALIASES[key] || String(value).trim().toLowerCase()
}

function cleanPlanItem(raw) {
  if (!raw || typeof raw !== 'object') return null
  const id = raw.id === undefined || raw.id === null ? '' : String(raw.id).trim()
  const title = typeof raw.title === 'string' ? raw.title.trim().slice(0, 80) : ''
  if (!id || id.length > 24 || !title) return null
  const item = { ...raw, id, title }
  item.status = canonicalPlanStatus(raw.status || 'pending')
  const stage = typeof raw.stage === 'string' ? raw.stage.trim() : ''
  item.stage = stage || (item.status === 'done' ? 'validate' : 'refine')
  if (typeof raw.note === 'string' && raw.note.length > 120) item.note = raw.note.slice(0, 120)
  return item
}

function normalizePlanArgs(args, current) {
  const incoming = args && Array.isArray(args.items) ? args.items : null
  if (!incoming || !incoming.length) return args
  const existing = Array.isArray(current) ? current : []
  if (!existing.length) {
    const fresh = incoming.map(cleanPlanItem).filter(Boolean)
    return fresh.length ? { ...args, items: fresh } : args
  }
  const merged = existing.map((item) => ({
    ...item,
    status: canonicalPlanStatus(item.status),
  }))
  const indexById = new Map(merged.map((item, index) => [String(item.id), index]))
  const used = new Set()
  let accepted = 0
  let allIncomingDone = true
  for (let index = 0; index < incoming.length; index += 1) {
    const raw = incoming[index]
    if (!raw || typeof raw !== 'object') continue
    const rawId = raw.id === undefined || raw.id === null ? '' : String(raw.id)
    let targetIndex = rawId ? indexById.get(rawId) : undefined
    if (targetIndex === undefined) {
      const positional = existing[index]
      if (positional && !used.has(String(positional.id))) {
        targetIndex = indexById.get(String(positional.id))
      }
    }
    const status = canonicalPlanStatus(raw.status)
    if (status !== 'done') allIncomingDone = false
    if (targetIndex === undefined) {
      const item = cleanPlanItem(raw)
      if (!item) continue
      accepted += 1
      merged.push(item)
      if (rawId) indexById.set(rawId, merged.length - 1)
      continue
    }
    accepted += 1
    const target = merged[targetIndex]
    used.add(String(target.id))
    if (typeof raw.title === 'string' && raw.title.trim() && raw.title.trim().length <= 80) {
      target.title = raw.title.trim()
    }
    if (status) target.status = status
    if (typeof raw.stage === 'string' && raw.stage.trim()) target.stage = raw.stage.trim()
    if (typeof raw.note === 'string') {
      target.note = raw.note.length > 120 ? raw.note.slice(0, 120) : raw.note
    }
  }
  if (accepted >= 2 && allIncomingDone) {
    for (const item of merged) item.status = 'done'
  } else if (!merged.some((item) => item.status === 'in_progress') && !merged.every((item) => item.status === 'done')) {
    const next = merged.find((item) => item.status === 'pending' || !item.status)
    if (next) next.status = 'in_progress'
  }
  return { ...args, items: merged }
}

function prematureAfterCapture(call, request, digest, turn) {
  if (call.name !== 'capture_viewport') return null
  if (!/depois|after/i.test(String((call.arguments || {}).label || ''))) return null
  const text = String(request || '')
  if (!(/antes/i.test(text) && /depois/i.test(text))) return null
  const animated = /f[íi]sica|corpo\s*r[íi]gido|anima|keyframe|simula/i.test(text)
  const hasPlayback =
    Boolean(turn.played) ||
    (turn.bakeMoves || []).length > 0 ||
    Boolean(digest && digest.data && (digest.data.actions || []).length)
  if (!animated || !hasPlayback) return null
  const data = (digest && digest.data) || {}
  const physics = data.physics || {}
  const range = data.frame_range || []
  const start = Number(physics.frame_start ?? range[0] ?? 1)
  const end = Number(physics.frame_end ?? range[1])
  const frame = Number(data.frame)
  if (!Number.isFinite(end) || !Number.isFinite(frame) || end <= start + 1) return null
  if (frame >= end - 1) return null
  return end
}

function syntheticNarration(call) {
  const args = call.arguments || {}
  switch (call.name) {
    case 'add_primitive':
      return `Criando ${args.name || 'peça'} com ${fmtVec(args.dimensions_m)} m em (${fmtVec(args.location_m)}) m.`
    case 'set_transform':
      return `Ajustando ${args.object || 'o objeto'}.`
    case 'delete_object':
      return `Removendo ${args.object || 'o objeto'}.`
    case 'create_material':
      return `Criando o material ${args.name || 'SN_Mat_Novo'}${args.base_color ? ' em ' + args.base_color : ''}.`
    case 'assign_material':
      return `Aplicando ${args.material || 'o material'} em ${args.object || 'o objeto'}.`
    case 'uv_unwrap':
      return `Gerando UV de ${args.object || 'o objeto'}.`
    case 'set_shading':
      return `Mudando o viewport para ${args.mode || 'material'}.`
    case 'capture_viewport':
      return `Conferindo o viewport${args.view ? ' (' + args.view + ')' : ''}.`
    case 'add_camera':
      return `Criando a câmera ${args.name || 'SN_Camera'}${args.lens_mm ? ' (' + args.lens_mm + ' mm)' : ''}.`
    case 'add_light':
      return `Adicionando luz ${args.type || 'area'} ${args.name || 'SN_Luz'}.`
    case 'configure_scene':
      return 'Configurando cena, mundo e render.'
    case 'render_camera':
      return `Renderizando pela câmera${args.camera ? ' ' + args.camera : ' ativa'}.`
    case 'add_audio':
      return `Adicionando áudio ${args.name || 'SN_Voz'} na cena.`
    case 'generate_voice':
      return 'Gerando a voz do personagem.'
    case 'set_frame':
      return `Posicionando o frame em ${args.frame}.`
    case 'keyframe_object':
      return `Animando ${args.object || 'o objeto'} (${(args.keys || []).length} chave(s)).`
    case 'add_rigid_body':
      return `Adicionando corpo rígido ${args.type || 'ACTIVE'} em ${args.object || 'o objeto'}.`
    case 'bake_physics':
      return 'Assando a simulação de física.'
    case 'add_modifier':
      return `Adicionando modificador ${args.type || ''} em ${args.object || 'o objeto'}.`.replace('  ', ' ')
    case 'control_playback':
      return args.action === 'play' ? 'Reproduzindo a animação.' : 'Pausando a animação.'
    case 'find_texture':
    case 'find_model':
      return `Pesquisando ${args.query || 'referências'} no catálogo.`
    case 'download_texture':
    case 'download_model':
      return `Baixando ${args.id || 'o arquivo'} da internet.`
    case 'web_search':
      return `Pesquisando na internet: ${args.query || ''}.`
    case 'web_fetch':
      return `Lendo ${args.url || 'a página'}.`
    case 'import_model':
      return `Importando ${args.name || 'o modelo'} para a cena.`
    case 'group_objects':
      return `Fixando ${(args.objects || []).length} peça(s)${args.name ? ' em ' + args.name : ''}.`
    case 'scene_digest':
      return 'Lendo o estado da cena.'
    case 'update_plan':
      return 'Atualizando o plano.'
    case 'python_exec':
      return 'Executando um script no Blender.'
    default:
      return `Executando ${call.name}.`
  }
}

function compactResult(envelope) {
  const payload = envelope.ok
    ? {
        ok: true,
        summary: envelope.summary,
        changed: envelope.changed,
        data: envelope.data,
        sceneRev: envelope.sceneRev,
      }
    : { ok: false, error: envelope.error, sceneRev: envelope.sceneRev }
  let text = JSON.stringify(payload)
  if (text.length > 8000) text = text.slice(0, 8000) + '…'
  return text
}

function loadImageBase64(filePath) {
  try {
    const stat = fs.statSync(filePath)
    if (stat.size > 3 * 1024 * 1024) return null
    return fs.readFileSync(filePath).toString('base64')
  } catch {
    return null
  }
}

class Agent {
  constructor({ bridge, emit, getConfig, session }) {
    this.bridge = bridge
    this.emit = emit
    this.getConfig = getConfig
    this.session = session
    this.history = []
    this.plan = []
    this.queued = []
    this.pendingImage = null
    this.lastCapture = null
    this.running = false
    this.stopRequested = false
    this.abort = null
    this.turn = 0
    this.maxIterations = 52
    this.stats = { turns: 0, tools: 0, errors: 0, firstPixels: [] }
  }

  restore(events) {
    const raw = []
    let assistantBatch = null
    for (const event of events) {
      const data = event.data || {}
      if (event.type === 'user.message') {
        raw.push({ role: 'user', content: data.text || '' })
        assistantBatch = null
      } else if (event.type === 'assistant.message' && !data.synthetic) {
        assistantBatch = { role: 'assistant', content: data.text || '', toolCalls: [] }
        raw.push(assistantBatch)
      } else if (event.type === 'tool.start') {
        if (!assistantBatch) {
          assistantBatch = { role: 'assistant', content: '', toolCalls: [] }
          raw.push(assistantBatch)
        }
        assistantBatch.toolCalls.push({
          id: data.callId,
          name: data.tool,
          arguments: data.args || {},
        })
      } else if (event.type === 'tool.result') {
        const envelope = data.ok
          ? {
              ok: true,
              summary: data.summary,
              changed: data.changed,
              data: data.data,
              sceneRev: data.sceneRev,
            }
          : { ok: false, error: data.error, sceneRev: data.sceneRev }
        raw.push({
          role: 'tool',
          toolCallId: data.callId,
          name: data.tool,
          content: compactResult(envelope),
        })
      } else if (event.type === 'plan.updated') {
        this.plan = data.items || []
      } else if (event.type === 'observation.message') {
        raw.push({ role: 'user', content: data.text || '' })
        assistantBatch = null
      }
    }
    const answered = new Set(
      raw.filter((m) => m.role === 'tool').map((m) => m.toolCallId)
    )
    const keptCalls = new Set()
    for (const message of raw) {
      if (message.role !== 'assistant' || !message.toolCalls.length) continue
      message.toolCalls = message.toolCalls.filter((call) => answered.has(call.id))
      for (const call of message.toolCalls) keptCalls.add(call.id)
    }
    this.history = raw
      .filter((message) => {
        if (message.role === 'assistant') {
          return message.content || message.toolCalls.length > 0
        }
        if (message.role === 'tool') return keptCalls.has(message.toolCallId)
        return true
      })
      .slice(-40)
  }

  reset(session) {
    this.session = session
    this.history = []
    this.plan = []
    this.queued = []
    this.pendingImage = null
    this.lastCapture = null
    this.turn = 0
    this.stopRequested = false
  }

  status(phase, detail = '') {
    this.emit({ type: 'agent.status', ts: Date.now(), data: { phase, detail } })
  }

  async send(text) {
    const clean = String(text || '').trim()
    if (!clean) return { ok: false, error: 'Mensagem vazia.' }
    if (clean.length > 4000) return { ok: false, error: 'Mensagem longa demais.' }
    const entry = { id: makeId('u'), text: clean }
    this.emit({ type: 'user.message', ts: Date.now(), data: entry })
    this.queued.push(entry)
    if (this.running) {
      this.stopRequested = true
      if (this.abort) this.abort.abort()
      this.status('stopping', 'Interrompendo ao fim da tool atual')
      return { ok: true, queued: true }
    }
    this.run()
    return { ok: true }
  }

  async stop() {
    if (!this.running) return { ok: true }
    this.stopRequested = true
    if (this.abort) this.abort.abort()
    this.status('stopping', 'Interrompendo ao fim da tool atual')
    return { ok: true }
  }

  async stopAndWait(timeoutMs = 4000) {
    await this.stop()
    const started = Date.now()
    while (this.running && Date.now() - started < timeoutMs) {
      await new Promise((resolve) => setTimeout(resolve, 60))
    }
    return !this.running
  }

  async run() {
    this.running = true
    try {
      while (this.queued.length) {
        const batch = this.queued.splice(0)
        this.turnRequest = batch.map((entry) => entry.text).join('\n')
        for (const entry of batch) {
          this.history.push({ role: 'user', content: entry.text })
        }
        this.stopRequested = false
        this.stats.turns += 1
        await this.runTurn()
        if (this.stopRequested && !this.queued.length) break
      }
    } catch (error) {
      this.emit({
        type: 'error',
        ts: Date.now(),
        data: { scope: 'agent', message: String((error && error.message) || error) },
      })
    } finally {
      this.running = false
      this.status('idle')
    }
  }

  async getDigest() {
    for (const timeoutMs of [15000, 25000]) {
      try {
        const envelope = await this.bridge.call(
          'scene_digest',
          { include: ['objects', 'materials', 'actions', 'hierarchy', 'selection'] },
          timeoutMs
        )
        if (envelope.ok) return envelope
      } catch {
        if (!this.bridge.connected) return null
      }
    }
    return null
  }

  async reviewCapture(pending, digest, config) {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 60000)
    try {
      const result = await streamChat({
        config,
        messages: [
          {
            role: 'user',
            content: buildVisionReviewPrompt({ request: this.turnRequest, digest }),
            images: [pending.base64],
          },
        ],
        signal: controller.signal,
        maxTokens: 220,
        onDelta: () => {},
      })
      const text = String(result.content || '').trim()
      this.emit({
        type: 'vision.review',
        ts: Date.now(),
        data: {
          artifactId: pending.artifactId,
          label: pending.label,
          text,
          ms: result.totalMs,
          metrics: result.metrics,
        },
      })
      return text || null
    } catch (error) {
      this.emit({
        type: 'vision.review',
        ts: Date.now(),
        data: {
          artifactId: pending.artifactId,
          label: pending.label,
          text: '',
          error: String((error && error.message) || error),
        },
      })
      return null
    } finally {
      clearTimeout(timer)
    }
  }

  getTools() {
    const advertised =
      this.bridge && this.bridge.info && Array.isArray(this.bridge.info.tools)
        ? this.bridge.info.tools
        : null
    if (!advertised || advertised.length === 0) return TOOLS
    // find_texture/download_texture rodam no app: só fazem sentido com material no addon.
    const canMaterial = advertised.includes('create_material')
    const canAudio = advertised.includes('add_audio')
    return TOOLS.filter((tool) => {
      const name = tool.function.name
      if (advertised.includes(name)) return true
      if (TEXTURE_TOOLS.has(name)) return canMaterial
      if (VOICE_TOOLS.has(name)) return canAudio
      return MODEL_TOOLS.has(name) || WEB_TOOLS.has(name)
    })
  }

  cancelCalls(calls, from, sceneRev) {
    for (let index = from; index < calls.length; index += 1) {
      const call = calls[index]
      const error = {
        code: 'CANCELLED',
        message: 'Chamada cancelada antes de executar.',
        hint: 'Retome com scene_digest.',
      }
      this.emit({
        type: 'tool.start',
        ts: Date.now(),
        data: {
          callId: call.id,
          tool: call.name,
          args: call.arguments,
          narration: 'Chamada cancelada pelo usuário.',
          cancelled: true,
        },
      })
      this.emit({
        type: 'tool.result',
        ts: Date.now(),
        data: {
          callId: call.id,
          tool: call.name,
          ok: false,
          cancelled: true,
          summary: 'Cancelado pelo usuário.',
          error,
          sceneRev,
        },
      })
      this.history.push({
        role: 'tool',
        toolCallId: call.id,
        name: call.name,
        content: compactResult({ ok: false, error, sceneRev }),
      })
    }
  }

  async runTurn() {
    const turnStart = Date.now()
    let toolCount = 0
    let firstPixelMs = null
    let iteration = 0
    let continues = 0
    let reviewed = false
    let promiseNudges = 0
    let planNudges = 0
    let repairNudges = 0
    let captureNudges = 0
    let materialNudges = 0
    let sceneQuestionNudges = 0
    let webNudges = 0
    let internetCalls = 0
    let mutatedThisTurn = false
    let mutatedSinceCapture = false
    let lastToolFailed = false
    let captures = 0
    let captureFrames = []
    let visionReviews = 0
    let visionFixes = 0
    let reviewedCapture = ''
    const wantsSimulation = /f[íi]sica|corpo\s*r[íi]gido|bake|assar|simula|keyframe|anima/i.test(
      this.turnRequest
    )
    let liveFrame = null
    let bakeMoves = null
    let bakeImpacts = null
    let played = false
    let playbackActive = false
    let gapNudges = 0
    let gapNudgeTools = 0
    let timeoutRetries = 0
    let planFailures = 0
    let unknownCalls = 0
    let unknownNudges = 0
    let unknownNames = new Set()
    let failedStreak = 0
    let lastDigest = null
    const failedCalls = new Map()
    let endReason = 'done'
    this.turn += 1
    while (iteration < this.maxIterations) {
      iteration += 1
      if (this.stopRequested) {
        endReason = 'stopped'
        break
      }
      if (!this.bridge.connected) {
        const ok = await this.bridge.waitForConnection(6000)
        if (!ok) {
          this.emit({
            type: 'error',
            ts: Date.now(),
            data: {
              scope: 'blender',
              message: 'Blender não está conectado.',
              hint: 'Abra o Blender com o addon e tente novamente.',
            },
          })
          endReason = 'error'
          break
        }
      }
      const digest = await this.getDigest()
      lastDigest = digest
      liveFrame = Number(digest.data && digest.data.frame)
      if (!digest) {
        this.emit({
          type: 'error',
          ts: Date.now(),
          data: {
            scope: 'blender',
            message: 'scene_digest não respondeu.',
            hint: 'Verifique o viewport do Blender e reconecte.',
          },
        })
        endReason = 'error'
        break
      }
      const config = this.getConfig()
      let observation = null
      if (this.pendingImage && config.vision) {
        const content = `Captura do viewport (rev ${digest.sceneRev})${this.pendingImage.label ? ' — ' + this.pendingImage.label : ''}. Compare proporções, apoios e alinhamento antes de continuar.`
        observation = {
          role: 'user',
          content,
          images: [this.pendingImage.base64],
        }
        this.history.push(observation)
        this.emit({
          type: 'observation.message',
          ts: Date.now(),
          data: {
            text: content,
            artifactId: this.pendingImage.artifactId,
          },
        })
      }
      this.pendingImage = null
      const tools = this.getTools()
      const toolNames = new Set(tools.map((tool) => tool.function.name))
      const system = buildSystemPrompt({
        digest,
        plan: this.plan,
        config,
        tools: tools.map((tool) => tool.function.name),
        request: this.turnRequest,
      })
      const messages = [{ role: 'system', content: system }, ...this.history]
      this.emit({
        type: 'context.snapshot',
        ts: Date.now(),
        data: {
          turn: this.turn,
          iteration,
          provider: config.provider,
          model: config.model,
          system,
          digest: digest.data,
          plan: this.plan,
          tools: tools.map((tool) => ({
            name: tool.function.name,
            description: tool.function.description,
          })),
          history: messages.slice(1).map((message) => ({
            role: message.role,
            preview: String(message.content || '').slice(0, 240),
            images: message.images ? message.images.length : 0,
            toolCalls: message.toolCalls ? message.toolCalls.length : 0,
          })),
          characters:
            system.length +
            this.history.reduce((sum, m) => sum + String(m.content || '').length, 0),
        },
      })
      this.status('thinking', config.model)

      const messageId = makeId('a')
      let streamed = ''
      let firstDelta = false
      this.abort = new AbortController()
      let result
      let timedOut = false
      let idleTimer = null
      const armActivity = () => {
        clearTimeout(idleTimer)
        idleTimer = setTimeout(() => {
          timedOut = true
          this.abort.abort()
        }, 75000)
      }
      armActivity()
      const hardTimer = setTimeout(() => {
        timedOut = true
        this.abort.abort()
      }, 360000)
      try {
        result = await streamChat({
          config,
          messages,
          tools,
          signal: this.abort.signal,
          onActivity: armActivity,
          onDelta: (delta) => {
            if (!firstDelta) {
              firstDelta = true
              this.status('streaming', config.model)
            }
            streamed += delta
            this.emit({
              type: 'assistant.delta',
              ts: Date.now(),
              data: { id: messageId, text: delta },
            })
          },
        })
      } catch (error) {
        if (observation) observation.images = undefined
        if (this.abort.signal.aborted && !this.stopRequested && timedOut) {
          const text = streamed.trim()
          if (text) {
            this.emit({
              type: 'assistant.message',
              ts: Date.now(),
              data: { id: messageId, text },
            })
            this.history.push({ role: 'assistant', content: text })
          }
          timeoutRetries += 1
          if (timeoutRetries <= 1) {
            this.emit({
              type: 'agent.nudge',
              ts: Date.now(),
              data: {
                kind: 'timeout',
                iteration,
                timeoutRetries,
                detail: 'O modelo ficou sem avançar e a chamada foi abortada.',
              },
            })
            this.history.push({
              role: 'user',
              nudge: true,
              content:
                'A sua resposta anterior estourou o tempo limite. Responda curto: uma tool por vez, argumentos completos e no máximo 6 chaves por keyframe_object.',
            })
            this.status('thinking', 'Tentando novamente com resposta curta')
            continue
          }
          this.emit({
            type: 'error',
            ts: Date.now(),
            data: {
              scope: 'llm',
              message: 'O modelo excedeu o tempo limite duas vezes seguidas.',
              hint: 'Tente dividir o pedido em partes menores ou reduza o contexto.',
            },
          })
          endReason = 'error'
          break
        }
        if (this.abort.signal.aborted) {
          const text = streamed.trim()
          if (text) {
            this.emit({
              type: 'assistant.message',
              ts: Date.now(),
              data: { id: messageId, text },
            })
            this.history.push({ role: 'assistant', content: text })
          }
          endReason = 'stopped'
          break
        }
        this.emit({
          type: 'error',
          ts: Date.now(),
          data: {
            scope: 'llm',
            message: String((error && error.message) || error),
            hint:
              config.provider === 'ollama'
                ? 'Confira se o Ollama está rodando e se o modelo existe.'
                : 'Confira a URL, a chave e o modelo do provedor.',
          },
        })
        endReason = 'error'
        break
      } finally {
        clearTimeout(idleTimer)
        clearTimeout(hardTimer)
      }
      if (observation) observation.images = undefined
      this.emit({
        type: 'llm.metrics',
        ts: Date.now(),
        data: {
          turn: this.turn,
          iteration,
          firstDeltaMs: result.firstDeltaMs,
          totalMs: result.totalMs,
          metrics: result.metrics,
          provider: config.provider,
          model: config.model,
        },
      })

      const content = (result.content || '').trim()
      const calls = (result.toolCalls || []).map((call) => ({
        ...call,
        id: makeId('call'),
      }))
      if (content) {
        this.emit({
          type: 'assistant.message',
          ts: Date.now(),
          data: { id: messageId, text: content },
        })
      }
      if (!calls.length) {
        if (content) this.history.push({ role: 'assistant', content })
        if (isSceneQuestion(this.turnRequest) && toolCount === 0) {
          const facts = sceneFactsText(digest)
          this.emit({
            type: 'assistant.message',
            ts: Date.now(),
            data: {
              id: makeId('fact'),
              text: `O estado real da cena, lido agora do Blender: ${facts}`,
              synthetic: true,
              source: 'scene_digest',
            },
          })
          if (sceneQuestionNudges < 1 && continues < 8 && !this.stopRequested) {
            sceneQuestionNudges += 1
            continues += 1
            this.history.push({
              role: 'user',
              nudge: true,
              content:
                `Sua resposta sobre a cena não veio de uma leitura real. ${facts} ` +
                'Chame scene_digest e responda usando APENAS os nomes que o digest devolver; nunca invente objetos.',
            })
            this.status('thinking', 'Lendo a cena')
            continue
          }
          break
        }
        if (
          requestWantsWeb(this.turnRequest) &&
          internetCalls === 0 &&
          webNudges < 1 &&
          continues < 8 &&
          !this.stopRequested
        ) {
          webNudges += 1
          continues += 1
          this.emit({
            type: 'agent.nudge',
            ts: Date.now(),
            data: { kind: 'web', continues },
          })
          this.history.push({
            role: 'user',
            nudge: true,
            content:
              'Este pedido pede pesquisa na internet e nenhuma tool online foi chamada. ' +
              'Chame web_search (ou find_texture/find_model) agora, leia com web_fetch o resultado que importa e use o que voltou; ' +
              'não responda de memória nem invente fonte.',
          })
          this.status('thinking', 'Pesquisando na internet')
          continue
        }
        if (lastToolFailed && repairNudges < 3 && continues < 8 && !this.stopRequested) {
          repairNudges += 1
          continues += 1
          this.history.push({
            role: 'user',
            nudge: true,
            content:
              'A última tool falhou. Leia o código e o hint do erro, corrija exatamente o campo citado e reemita a chamada; não encerre sem um resultado ok.',
          })
          this.status('thinking', 'Corrigindo a tool')
          continue
        }
        let gaps = []
        if (toolCount > 0) {
          gaps = missingSteps({
            request: this.turnRequest,
            digest,
            turn: { captures, captureFrames, bakeMoves, bakeImpacts, played, playbackActive },
          })
          if (gaps.length && continues < 8 && !this.stopRequested) {
            if (toolCount > gapNudgeTools) {
              gapNudges = 0
              gapNudgeTools = toolCount
            }
            if (gapNudges < 3) {
              gapNudges += 1
              continues += 1
              this.remainingGaps = gaps
              this.emit({
                type: 'agent.nudge',
                ts: Date.now(),
                data: { kind: 'gap', gaps, playbackActive, played, captures, continues },
              })
              this.history.push({
                role: 'user',
                nudge: true,
                content: `Ainda falta concluir o pedido: ${gaps.join('; ')}. Execute agora as tool calls desses passos na mesma resposta; não encerre antes.`,
              })
              this.status('thinking', 'Completando o pedido')
              continue
            }
          }
        }
        if (
          !gaps.length &&
          toolCount > 0 &&
          mutatedThisTurn &&
          !mutatedSinceCapture &&
          this.lastCapture &&
          config.vision &&
          config.visionReview !== false &&
          !wantsSimulation &&
          visionReviews < 2 &&
          reviewedCapture !== this.lastCapture.id &&
          continues < 8 &&
          !this.stopRequested
        ) {
          visionReviews += 1
          reviewedCapture = this.lastCapture.id
          this.status('thinking', 'Conferindo a imagem')
          const review = await this.reviewCapture(this.lastCapture, digest, config)
          if (this.stopRequested) {
            endReason = 'stopped'
            break
          }
          const reviewObjects = (digest && digest.data && digest.data.objects) || []
          const reviewFloor = reviewObjects.find(
            (obj) =>
              /piso|chao|ch[ãa]o|floor/i.test(obj.name) &&
              Array.isArray(obj.location_m) &&
              Array.isArray(obj.dimensions_m)
          )
          const defectClaim = /^\s*defeito/i.test(review || '')
          const justified =
            defectClaim && reviewFixJustified(review, reviewObjects, reviewFloor, this.turnRequest)
          const advisory = defectClaim && !justified
          if (review) {
            this.emit({
              type: 'observation.message',
              ts: Date.now(),
              data: {
                text: advisory
                  ? `Revisão visual automática: ${review} (as medidas não confirmam esse defeito; nada foi alterado)`
                  : `Revisão visual automática: ${review}`,
                artifactId: this.lastCapture.artifactId,
                review,
                advisory,
              },
            })
          }
          if (justified && visionFixes < 1) {
            visionFixes += 1
            continues += 1
            this.emit({
              type: 'agent.nudge',
              ts: Date.now(),
              data: { kind: 'vision', review, continues },
            })
            this.history.push({
              role: 'user',
              nudge: true,
              content: `A revisão visual automática apontou: ${review} As medidas do digest são a verdade e vencem a imagem. Se a medida confirmar o defeito, corrija só a peça citada com set_transform/add_primitive e capture de novo; se não confirmar, responda apenas "completo" e não altere nada.`,
            })
            this.status('thinking', 'Corrigindo o que a imagem mostrou')
            continue
          }
        }
        if (mutatedSinceCapture && captureNudges < 2 && continues < 8 && !this.stopRequested) {
          captureNudges += 1
          continues += 1
          this.history.push({
            role: 'user',
            nudge: true,
            content:
              'A cena ou o visual mudou e não houve captura depois da última alteração. Chame capture_viewport com view "iso" agora, confira apoios e alinhamento e corrija se necessário; só então encerre.',
          })
          this.status('thinking', 'Conferindo o resultado')
          continue
        }
        const missingMaterial = missingMaterialObjects(this.turnRequest, digest)
        if (missingMaterial.length && materialNudges < 2 && continues < 8 && !this.stopRequested) {
          materialNudges += 1
          continues += 1
          this.history.push({
            role: 'user',
            nudge: true,
            content: `Objetos sem material: ${missingMaterial.join(', ')}. O pedido inclui material: chame assign_material em CADA peça listada antes de encerrar; não recrie as peças.`,
          })
          this.status('thinking', 'Aplicando material faltante')
          continue
        }
        const openTitles =
          planFailures >= 2
            ? []
            : this.plan
                .filter((item) => ['pending', 'in_progress'].includes(item.status))
                .map((item) => item.title)
        const nudge = completionNudge({
          content,
          didMutate: mutatedThisTurn,
          openTitles,
          reviewed,
          request: recentRequest(this.history),
          promiseCount: promiseNudges,
          planCount: planNudges,
        })
        if (nudge && continues < 8 && !this.stopRequested) {
          continues += 1
          if (nudge.kind === 'promise') promiseNudges += 1
          else if (nudge.kind === 'plan') planNudges += 1
          else reviewed = true
          this.emit({
            type: 'agent.nudge',
            ts: Date.now(),
            data: {
              kind: nudge.kind,
              openTitles,
              promiseNudges,
              planNudges,
              reviewed,
              continues,
            },
          })
          this.history.push({ role: 'user', nudge: true, content: nudge.text })
          this.status(
            'thinking',
            nudge.kind === 'promise'
              ? 'Executando o que foi anunciado'
              : nudge.kind === 'plan'
                ? 'Concluindo o plano'
                : 'Conferindo o pedido'
          )
          continue
        }
        break
      }
      this.history.push({ role: 'assistant', content, toolCalls: calls })

      let stopped = false
      let batchSucceeded = false
      let liveRev = digest.sceneRev
      const unknownStart = unknownCalls
      for (let index = 0; index < calls.length; index += 1) {
        if (this.stopRequested) {
          this.cancelCalls(calls, index, digest.sceneRev)
          stopped = true
          break
        }
        const call = calls[index]
        if (call.name === 'update_plan') {
          call.arguments = normalizePlanArgs(call.arguments, this.plan)
        }
        if (!content) {
          this.emit({
            type: 'assistant.message',
            ts: Date.now(),
            data: {
              id: makeId('syn'),
              text: syntheticNarration(call),
              synthetic: true,
              callId: call.id,
            },
          })
        }
        this.emit({
          type: 'tool.start',
          ts: Date.now(),
          data: {
            callId: call.id,
            tool: call.name,
            args: call.arguments,
            narration: content ? '' : syntheticNarration(call),
          },
        })
        this.status('acting', call.name)
        let envelope
        const callStart = Date.now()
        const callKey = call.name + '|' + JSON.stringify(call.arguments || {})
        const earlyAfterEnd = prematureAfterCapture(call, this.turnRequest, digest, {
          bakeMoves,
          played,
        })
        const policyError = physicsPolicyError(call.name, this.turnRequest)
        const previousFailure = failedCalls.get(callKey)
        const retryableRead =
          call.name === 'scene_digest' || call.name === 'capture_viewport' || APP_TOOLS.has(call.name)
        if (!toolNames.has(call.name)) {
          envelope = {
            ok: false,
            sceneRev: liveRev,
            ms: 0,
            error: {
              code: 'UNSUPPORTED',
              message: `Tool desconhecida: ${call.name}.`,
              hint: unknownToolHint(
                call.name,
                ((digest.data && digest.data.objects) || []).map((obj) => obj.name)
              ),
            },
          }
          unknownCalls += 1
          unknownNames.add(call.name)
        } else if (call.name === 'update_plan' && planFailures >= 2) {
          envelope = {
            ok: false,
            sceneRev: liveRev,
            ms: 0,
            error: {
              code: 'REPEATED_FAILURE',
              message: 'O plano já falhou 2x neste turno.',
              hint:
                'Pare de atualizar o plano: ele é auxiliar. Conclua o pedido com as tools restantes e responda; o plano aberto não bloqueia a entrega.',
            },
          }
        } else if (earlyAfterEnd !== null) {
          envelope = {
            ok: false,
            sceneRev: liveRev,
            ms: 0,
            error: {
              code: 'INVALID_PARAM',
              message: `capture_viewport "Depois" no frame ${liveFrame}, mas a simulação termina no frame ${earlyAfterEnd}.`,
              hint: `Capture o antes no frame inicial e o depois com a cena assentada no frame final: control_playback {"action":"pause"} e set_frame {"frame": ${earlyAfterEnd}} antes de capture_viewport.`,
            },
          }
        } else if (
          previousFailure &&
          previousFailure.count >= 1 &&
          !previousFailure.transient &&
          !retryableRead &&
          previousFailure.rev === liveRev
        ) {
          const previousDetail = [previousFailure.message, previousFailure.hint]
            .filter(Boolean)
            .join(' ')
          envelope = {
            ok: false,
            sceneRev: liveRev,
            ms: 0,
            error: {
              code: 'REPEATED_FAILURE',
              message: `Chamada idêntica já falhou ${previousFailure.count}x neste turno (${previousFailure.code}).`,
              hint:
                (previousDetail ? `Erro anterior: ${previousDetail} ` : '') +
                'Corrija exatamente o argumento citado e reemita com args diferentes; args idênticos estão bloqueados.',
            },
          }
        } else if (policyError) {
          envelope = {
            ok: false,
            sceneRev: liveRev,
            ms: 0,
            error: policyError,
          }
        } else if (APP_TOOLS.has(call.name)) {
          const appStart = Date.now()
          const kind = appToolKind(call.name)
          const result =
            kind === 'texture'
              ? await runTextureTool(call.name, call.arguments)
              : kind === 'model'
                ? await runModelTool(call.name, call.arguments)
                : kind === 'voice'
                  ? await runVoiceTool(call.name, call.arguments)
                  : await runWebTool(call.name, call.arguments)
          envelope = {
            ok: Boolean(result.ok),
            sceneRev: liveRev,
            ms: Date.now() - appStart,
            summary: result.summary || '',
            changed: { added: [], modified: [], removed: [] },
            data: result.data || null,
            error: result.error || null,
          }
        } else {
          try {
            envelope = await this.bridge.call(
              call.name,
              call.arguments,
              TIMEOUTS[call.name] || 30000
            )
          } catch (error) {
            envelope = {
              ok: false,
              sceneRev: digest.sceneRev,
              ms: Date.now() - callStart,
              error: {
                code: 'BRIDGE',
                message: String((error && error.message) || error),
                hint: 'Verifique a conexão com o Blender.',
              },
            }
          }
        }
        if (envelope.sceneRev) liveRev = envelope.sceneRev
        if (envelope.ok) {
          failedCalls.delete(callKey)
          failedStreak = 0
          if (APP_TOOLS.has(call.name) && !VOICE_TOOLS.has(call.name)) internetCalls += 1
        } else {
          failedStreak += 1
          if (call.name === 'update_plan') planFailures += 1
          const code = (envelope.error && envelope.error.code) || 'ERROR'
          failedCalls.set(callKey, {
            count: (previousFailure ? previousFailure.count : 0) + 1,
            code,
            rev: liveRev,
            message: (envelope.error && envelope.error.message) || '',
            hint: (envelope.error && envelope.error.hint) || '',
            transient: code === 'BRIDGE' || code === 'TIMEOUT',
          })
        }
        this.emit({
          type: 'tool.result',
          ts: Date.now(),
          data: {
            callId: call.id,
            tool: call.name,
            ok: Boolean(envelope.ok),
            ms: envelope.ms || 0,
            summary: envelope.summary || '',
            changed: envelope.changed || null,
            data: envelope.data || null,
            error: envelope.error || null,
            sceneRev: envelope.sceneRev || digest.sceneRev,
          },
        })
        this.history.push({
          role: 'tool',
          toolCallId: call.id,
          name: call.name,
          content: compactResult(envelope),
        })
        toolCount += 1
        this.stats.tools += 1
        lastToolFailed = !envelope.ok
        if (envelope.ok) batchSucceeded = true
        if (envelope.ok && ['capture_viewport', 'render_camera'].includes(call.name)) {
          captures += 1
          captureFrames.push(Number.isFinite(liveFrame) ? liveFrame : null)
        }
        if (envelope.ok && call.name === 'set_frame') {
          const frame = Number((envelope.data || {}).frame)
          if (Number.isFinite(frame)) liveFrame = frame
        }
        if (
          envelope.ok &&
          call.name === 'bake_physics' &&
          Array.isArray((envelope.data || {}).moves)
        ) {
          bakeMoves = envelope.data.moves
          bakeImpacts = Array.isArray((envelope.data || {}).impacts)
            ? envelope.data.impacts
            : null
        }
        if (envelope.ok && call.name === 'control_playback') {
          const action = String((call.arguments || {}).action || '').toLowerCase()
          if (action === 'play') {
            played = true
            playbackActive = true
          } else if (action === 'pause') {
            playbackActive = false
            const frame = Number((envelope.data || {}).frame)
            if (Number.isFinite(frame)) liveFrame = frame
          }
        }
        if (!envelope.ok) {
          this.stats.errors += 1
        } else if (['capture_viewport', 'render_camera'].includes(call.name)) {
          mutatedSinceCapture = false
        } else if (
          [
            'add_primitive',
            'set_transform',
            'delete_object',
            'assign_material',
            'uv_unwrap',
            'group_objects',
            'set_shading',
            'keyframe_object',
            'add_rigid_body',
            'add_modifier',
            'add_camera',
            'add_light',
            'configure_scene',
            'add_audio',
            'python_exec',
          ].includes(call.name) &&
          (call.name === 'set_shading' ||
            (envelope.changed &&
              (envelope.changed.added.length ||
                envelope.changed.modified.length ||
                envelope.changed.removed.length)))
        ) {
          mutatedSinceCapture = true
          mutatedThisTurn = true
        }
        if (
          envelope.ok &&
          firstPixelMs === null &&
          ['add_primitive', 'set_transform'].includes(call.name) &&
          envelope.changed &&
          (envelope.changed.added.length || envelope.changed.modified.length)
        ) {
          firstPixelMs = Date.now() - turnStart
          this.stats.firstPixels.push(firstPixelMs)
          this.emit({
            type: 'latency.first_pixel',
            ts: Date.now(),
            data: { ms: firstPixelMs, tool: call.name, callId: call.id },
          })
        }
        if (envelope.ok && call.name === 'update_plan' && envelope.data && envelope.data.items) {
          this.plan = envelope.data.items
          this.emit({ type: 'plan.updated', ts: Date.now(), data: { items: this.plan } })
        }
        if (
          envelope.ok &&
          ['capture_viewport', 'render_camera'].includes(call.name) &&
          envelope.data &&
          envelope.data.path
        ) {
          const base64 = loadImageBase64(envelope.data.path)
          this.emit({
            type: 'artifact',
            ts: Date.now(),
            data: {
              callId: call.id,
              path: envelope.data.path,
              width: envelope.data.width,
              height: envelope.data.height,
              label: envelope.data.label || '',
              dataUrl: base64 ? 'data:image/png;base64,' + base64 : '',
            },
          })
          if (base64) {
            this.pendingImage = {
              base64,
              artifactId: envelope.data.artifact_id,
              label: envelope.data.label || '',
            }
            this.lastCapture = {
              ...this.pendingImage,
              id: envelope.data.artifact_id || envelope.data.path,
            }
          }
        }
        if (this.stopRequested) {
          this.cancelCalls(calls, index + 1, envelope.sceneRev || digest.sceneRev)
          stopped = true
          break
        }
      }
      if (stopped) {
        endReason = 'stopped'
        break
      }
      if (unknownCalls > unknownStart && !this.stopRequested) {
        if (unknownNudges < 2 && continues < 8) {
          unknownNudges += 1
          continues += 1
          const names = [...unknownNames].join(', ')
          this.emit({
            type: 'agent.nudge',
            ts: Date.now(),
            data: { kind: 'unknown-tool', tools: [...unknownNames], continues },
          })
          this.history.push({
            role: 'user',
            nudge: true,
            content:
              `As tools ${names} não existem neste app e foram recusadas sem efeito. ` +
              unknownToolHint(
                [...unknownNames][0],
                ((digest.data && digest.data.objects) || []).map((obj) => obj.name)
              ) +
              ' Reemita agora a mesma etapa com uma tool válida.',
          })
          this.status('thinking', 'Corrigindo nome da tool')
          unknownNames = new Set()
          continue
        }
        endReason = 'error'
        this.emit({
          type: 'error',
          ts: Date.now(),
          data: {
            scope: 'agent',
            message: `O modelo insistiu em tools inexistentes (${[...unknownNames].join(', ')}) e o turno foi encerrado.`,
            hint: 'Peça novamente; o agente deve usar apenas as tools anunciadas.',
          },
        })
        break
      }
      if (loopBreakerHit(failedStreak) && !this.stopRequested) {
        endReason = 'loop'
        this.emit({
          type: 'error',
          ts: Date.now(),
          data: {
            scope: 'agent',
            message: `O agente repetiu ${failedStreak} chamadas com erro sem nenhum sucesso; o turno foi encerrado para não travar.`,
            hint: 'Peça novamente: descreva o modelo em uma etapa só ou corrija o argumento citado no último erro.',
          },
        })
        break
      }
      if (batchSucceeded) continues = 0
      this.status('thinking', 'Avaliando o resultado')
    }
    const pendingGaps =
      toolCount > 0 && lastDigest
        ? missingSteps({
            request: this.turnRequest,
            digest: lastDigest,
            turn: { captures, captureFrames, bakeMoves, bakeImpacts, played, playbackActive },
          })
        : []
    if (
      iteration >= this.maxIterations &&
      endReason === 'done' &&
      (pendingGaps.length || lastToolFailed)
    ) {
      this.emit({
        type: 'error',
        ts: Date.now(),
        data: {
          scope: 'loop',
          message: 'Limite de iterações do turno atingido.',
          hint: 'Divida o pedido em partes menores.',
        },
      })
      endReason = 'limit'
    }
    if (pendingGaps.length && endReason === 'done') {
      endReason = 'incomplete'
      this.emit({
        type: 'error',
        ts: Date.now(),
        data: {
          scope: 'agent',
          message: `Turno encerrado com passos pendentes: ${pendingGaps.join('; ')}.`,
          hint: 'O agente não conseguiu executar esses passos. Peça para continuar exatamente por eles.',
        },
      })
    }
    this.emit({
      type: 'turn.end',
      ts: Date.now(),
      data: {
        reason: endReason,
        tools: toolCount,
        iteration,
        ms: Date.now() - turnStart,
        firstPixelMs,
        continues,
        reviewed,
        promiseNudges,
        planNudges,
        repairNudges,
        captureNudges,
        materialNudges,
        gaps: pendingGaps,
        openTitles: this.plan
          .filter((item) => ['pending', 'in_progress'].includes(item.status))
          .map((item) => item.title),
      },
    })
  }
}

module.exports = {
  Agent,
  missingMaterialObjects,
  requestedMaterial,
  requestWantsPhysics,
  physicsPolicyError,
  loopBreakerHit,
  FAILED_STREAK_LIMIT,
  isSceneQuestion,
  sceneFactsText,
  requestWantsWeb,
  appToolKind,
  completionNudge,
  promisesAction,
  recentRequest,
  missingSteps,
  requestedPauseFrame,
  unknownToolHint,
  prematureAfterCapture,
  normalizePlanArgs,
  reviewFixJustified,
}
