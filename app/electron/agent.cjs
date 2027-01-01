const fs = require('node:fs')
const path = require('node:path')
const { streamChat, warmOllamaModel } = require('./provider.cjs')
const { modelCapabilities, VISION_NUM_CTX, VISION_KEEP_ALIVE } = require('./config.cjs')
const { TOOLS } = require('./toolschemas.cjs')
const { PACK_OF, dormantPacks, packsForScene, packsForText, slimTool, toolActive } = require('./toolpacks.cjs')
const { runTextureTool } = require('./textures.cjs')
const { runModelTool } = require('./models.cjs')
const { runMeshTool, discover, statusBrief } = require('./meshgen.cjs')
const { runWebTool } = require('./web.cjs')
const { runSkillTool, skillPacks, skillsForText } = require('./skills.cjs')
const { runVoiceTool, loadCast } = require('./voice.cjs')
const { runLipSyncTool, rhubarbAvailable } = require('./lip.cjs')
const { PREFIX, ToolServer, findOpencode, isFreeModel, runOpencode } = require('./opencode.cjs')
const { stateDir } = require('./engine.cjs')
const { exportVideo } = require('./video.cjs')
const { loadReferenceImages } = require('./references.cjs')
const {
  buildSystemPrompt,
  buildStatePrompt,
  buildVisionReviewPrompt,
  buildReferenceBriefPrompt,
} = require('./prompt.cjs')

const TEXTURE_TOOLS = new Set(['find_texture', 'download_texture'])
const MODEL_TOOLS = new Set(['find_model', 'download_model'])
const WEB_TOOLS = new Set(['web_search', 'web_fetch'])
const VOICE_TOOLS = new Set(['generate_voice', 'list_voices'])
const MESH_TOOLS = new Set(['generate_mesh'])
const LIP_TOOLS = new Set(['lip_sync'])
const SKILL_TOOLS = new Set(['use_skill'])
const APP_TOOLS = new Set([
  ...SKILL_TOOLS,
  ...TEXTURE_TOOLS,
  ...MODEL_TOOLS,
  ...WEB_TOOLS,
  ...VOICE_TOOLS,
  ...MESH_TOOLS,
])
// O Ollama não transmite nada durante o prefill nem enquanto monta uma tool call. Medido com a
// placa dividida com o ComfyUI: até 119 s de silêncio numa resposta boa. Com 75 s o turno morria.
const IDLE_TIMEOUT_MS = 180000
const PHYSICS_TOOLS = new Set(['add_rigid_body', 'bake_physics'])
const LOCAL_JOB_TOOLS = new Set([...VOICE_TOOLS, ...MESH_TOOLS])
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
  if (MESH_TOOLS.has(name)) return 'mesh'
  if (SKILL_TOOLS.has(name)) return 'skill'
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
  add_shape: 30000,
  boolean_op: 60000,
  edit_faces: 30000,
  duplicate_object: 20000,
  export_model: 120000,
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
  set_light: 10000,
  configure_scene: 20000,
  render_camera: 120000,
  add_audio: 15000,
  generate_voice: 90000,
  list_voices: 30000,
  set_frame: 5000,
  keyframe_object: 20000,
  add_body: 60000,
  add_armature: 20000,
  bind_armature: 60000,
  pose_bone: 30000,
  add_face: 120000,
  add_hair: 60000,
  set_face_pose: 15000,
  lip_sync_face: 30000,
  inspect_face: 10000,
  // Medido em tool_perf.log: analyze_mesh 0,38 s no rosto de 52 mil vértices e 2,45 s numa
  // malha importada de 500 mil tris; refine_mesh 1,10 s (default) e 6,11 s no pior caso. Os 30
  // e 60 s dão margem para uma malha foto→3D maior que a do proxy sem estourar o turno.
  analyze_mesh: 30000,
  refine_mesh: 60000,
  lip_sync: 150000,
  add_rigid_body: 10000,
  bake_physics: 180000,
  add_modifier: 30000,
  control_playback: 5000,
  update_plan: 10000,
  python_exec: 15000,
  find_model: 30000,
  download_model: 120000,
  // Orçamento do trabalho no ComfyUI (não é uma chamada de bridge): a decodificação
  // em octree 384 na RX 9060 XT ainda não foi medida, então o teto é o do watcher.
  generate_mesh: 600000,
  web_search: 30000,
  web_fetch: 30000,
  import_model: 90000,
  add_human: 90000,
  edit_human: 90000,
  add_animal: 90000,
  animate_animal: 30000,
  add_module: 60000,
  snap_to: 10000,
  build_house: 120000,
  build_layout: 120000,
  // A primeira busca abre os .zip que o usuário pôs na pasta kits.
  find_part: 60000,
  add_part: 60000,
  edit_module: 60000,
  add_building: 120000,
  edit_building: 120000,
  edit_house: 120000,
  make_version: 180000,
  add_monster: 120000,
  edit_monster: 120000,
  animate_monster: 60000,
  wear_item: 60000,
  add_vehicle: 60000,
  edit_vehicle: 60000,
  drive_vehicle: 180000,
  find_sound: 15000,
  add_sound: 60000,
  add_motion_sound: 180000,
  set_environment: 30000,
  make_low_poly: 120000,
  export_video: 60000,
  orbit_camera: 15000,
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

function requestWantsRender(text) {
  return /render|renderiza|imagem final|png final/i.test(String(text || ''))
}

// Fala na timeline: o pedido pode nomear a tool, falar em "voz"/"áudio" ou descrever a boca.
const SPEECH_INTENT =
  /\b(?:add_audio|generate_voice|lip_sync)\b|\bdubl\w*|\bvoz\b|\b[áa]udio\b|\bfala\w*|\bfalando\b|\bnarr\w*|\bdi[áa]logo\b|\btts\b|\bl[áa]bio/i

// "sem áudio", "sem voz", "sem narração" descrevem o que NÃO gravar. Só essa forma
// negativa: "muda a cor" é verbo, não vídeo mudo, e mataria o gate.
const SPEECH_AWAY = /\bsem\s+(?:voz|[áa]udio|fala\w*|narra\w*|dublagem|legendas)/i

function requestWantsSpeech(text) {
  const value = String(text || '')
  return SPEECH_INTENT.test(value) && !SPEECH_AWAY.test(value)
}

const PROMISE =
  /(^|[\s,.;:])(vou|vamos|irei|pretendo|deixe-me|[A-Za-z]+(?:arei|irei)|farei|refarei|direi|verei|terei|manterei|poderei|serei|estarei|removerei|moverei|escreverei)([\s,.;:]|$)/i
const PRESENT_ACTION =
  /(^|[\s,.;:!?])(renderizo|capturo|configuro|adiciono|crio|aplico|movo|ajusto|posiciono|coloco|executo|verifico|confiro|valido|exporto|monto|preparo|finalizo|continuo|começo|sigo|faço|ponho|dou|refaço|aumento|reduzo|escalo|giro|testo|salvo|organizo|agrupo|uno|pauso|toco|reproduzo)([\s,.;:!?]|$)/i

function promisesAction(text) {
  const value = String(text || '').trim()
  if (!value) return true
  return PROMISE.test(value) || PRESENT_ACTION.test(value)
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
  // Modelagem primeiro: "extrude_faces" fala de face de malha, não de rosto.
  {
    test: /(boolean|subtra|difference|cut_?|furar|furo|recort|cortar)/i,
    tool: 'boolean_op',
    args: '{"object": "SN_<Peca>", "cutter": "SN_<Cortador>", "operation": "difference"}',
  },
  {
    test: /(extru|inset|edit_?mesh|edit_?face|faces$)/i,
    tool: 'edit_faces',
    args: '{"object": "SN_<Peca>", "op": "extrude", "faces": {"normal": [0,0,1]}, "amount_m": 0.05}',
  },
  {
    test: /(lathe|torne|revol|sweep|tubo|pipe|curve|curva|loft|perfil|profile|shape)/i,
    tool: 'add_shape',
    args: '{"kind": "lathe", "name": "SN_<Peca>", "profile": [[0,0],[0.05,0],[0.04,0.2]]}',
  },
  {
    test: /(duplic|copy|copia|clone|mirror|espelh|repet)/i,
    tool: 'duplicate_object',
    args: '{"object": "SN_<Peca>", "mode": "mirror", "axis": "xy"}',
  },
  { test: /(export|salvar|save|baixar_modelo)/i, tool: 'export_model', args: '{"format": "glb"}' },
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
  {
    test: /(oss\w*|bone|esquelet|armadur|rig\b|articul|pose|membro)/i,
    tool: 'pose_bone',
    args: '{"armature": "SN_Rig", "poses": [{"bone": "thigh.L", "frame": 1, "rotation_deg": [25, 0, 0]}]}',
    note: 'personagem articulado se anima nos ossos com pose_bone; keyframe_object não move a malha ligada.',
  },
  {
    test: /(cabelo|mecha|madeixa|cachead|ondul|franja|coque|hair)/i,
    tool: 'add_hair',
    args: '{"target": "<corpo ou rosto>", "length_m": 0.45, "color": "#2A2118"}',
    note: 'cabelo é a casca que add_hair cria sobre o crânio medido do alvo; add_face e add_body não criam fio nenhum e uma esfera achatada na cabeça não é cabelo.',
  },
  {
    test: /(face|rosto|\bboca\b|l[íi]bio|viseme|bust\w*)/i,
    tool: 'add_face',
    args: '{"target": "<nome do corpo sem cabeça>"}',
    note: 'rosto humano é o busto CC0 de add_face encaixado no pescoço que o add_body head:false deixou; com target a base e a escala saem da malha do corpo, nunca de chute de altura.',
  },
  {
    test: /(human\w*|personagem|\bpessoa\b|\bgente\b|\bcorpo\b|b[íi]pede|character|avatar|homem|mulher|crian[cç]a)/i,
    tool: 'add_body',
    args: '{"height_m": 1.75, "head": false}',
    note: 'gente é uma malha contínua: add_body cria o bípede e add_face encaixa no pescoço dele com target; nunca empilhe primitivas para formar um corpo.',
  },
  {
    test: /(mesh|malha|glb|hunyuan|to_?3d|2_?3d|sculpt|triangul)/i,
    tool: 'generate_mesh',
    args: '{"name": "SN_<Nome>", "quality": "standard"}',
    note: 'foto de referência vira malha com generate_mesh: ele gera o .glb no ComfyUI local e já importa como SN_* — não chame import_model nem group_objects depois.',
  },
  {
    test: /(voz|vozes|fala|falar|narra|dubl|sotaque|\btts\b|neural|elenco)/i,
    tool: 'generate_voice',
    args: '{"text": "<fala>", "character": "<personagem>"}',
    note: 'liste as vozes com list_voices, mantenha a mesma character para o mesmo personagem e adicione o path com add_audio.',
  },
  { test: /(keyframe|key\b|anim|chave|action)/i, tool: 'keyframe_object' },
  { test: /(material|textur|cor\b|pintar)/i, tool: 'assign_material' },
  { test: /(uv|unwrap|desdobr)/i, tool: 'uv_unwrap' },
  { test: /(shade|shading|smooth|flat|suaviz)/i, tool: 'set_shading' },
  { test: /(modif|subdiv|bevel|array|solidif)/i, tool: 'add_modifier' },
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

// Mesma régua do addon: quem decide se o PNG está escuro é o render_camera, que mede
// o realce (média dos 10% pixels mais claros) dentro da caixa do assunto no arquivo
// salvo. O app não re-deriva a régua: um brilho médio baixo pode ser só um fundo escuro
// atrás de um assunto aceso, e um realce alto do quadro pode ser só um mundo lavado.
// Medir e não medir são coisas diferentes: Number(null) é 0 e transformaria
// "nenhum render medido" no pior valor possível.
function measured(value) {
  if (value === null || value === undefined || value === '') return null
  const number = Number(value)
  return Number.isFinite(number) ? number : null
}

function missingSteps({ request, digest, turn, available = null }) {
  const text = String(request || '')
  const data = (digest && digest.data) || {}
  const gaps = []
  const wantsPhysics = requestWantsPhysics(text)
  const wantsAnimation = /anim\w*|keyframe|quic|moviment|oscil|gir(?:ar|a\b)|rotac|balan[cç]/i.test(
    text
  )
  const availableSet = available ? new Set(available) : null
  const wantsPerson =
    /personagem|\bgente\b|humano|\bhomem\b|\bmulher\b|menino|menina|\bcrian[cç]a\b|\bcorpo\b|\bpessoa\b/i.test(
      text
    )
  const rigToolsAvailable = Boolean(
    availableSet &&
      availableSet.has('add_armature') &&
      availableSet.has('bind_armature') &&
      availableSet.has('pose_bone')
  )
  const wantsRig =
    /oss\w*|esquelet\w*|armadur\w*|\brig\b|articul\w*|b[íi]pede/i.test(text) ||
    (wantsPerson && wantsAnimation)
  const rigGate = wantsRig && rigToolsAvailable
  const rigs = data.armatures || []
  if (rigGate) {
    if (!rigs.length) {
      gaps.push('criar o esqueleto com add_armature type "humanoid" sobre a malha do personagem')
    } else if (wantsAnimation) {
      const bound = (data.objects || []).some((obj) => obj.armature)
      if (!bound) {
        gaps.push(`ligar a malha à armadura ${rigs[0].name} com bind_armature mode "auto"`)
      }
      if (!(data.actions || []).length) {
        gaps.push(`animar os ossos de ${rigs[0].name} com pose_bone e um action_name único`)
      }
    }
  }
  const wantsFace = /rosto|\bbusto\b|\bface\b|cabe[cç]a humana/i.test(text)
  const faceToolsAvailable = Boolean(
    availableSet && availableSet.has('add_face') && availableSet.has('lip_sync_face')
  )
  const faces = (data.objects || []).filter((obj) => Number(obj.shape_keys) >= 8)
  const bodyToolsAvailable = Boolean(availableSet && availableSet.has('add_body'))
  const bodies = (data.objects || []).filter(
    (obj) =>
      obj.type === 'MESH' &&
      (/^SN_Corpo/.test(String(obj.name)) ||
        (obj.materials || []).includes('SN_Mat_Pele'))
  )
  if (wantsFace && faceToolsAvailable && !faces.length) {
    gaps.push(
      bodies.length === 1
        ? `encaixar o rosto humano no pescoço de ${bodies[0].name} com add_face {"target":"${bodies[0].name}"} — a base e a escala saem da malha do corpo`
        : 'criar o rosto humano com add_face (busto CC0 com visemes e blink)'
    )
  }
  if (wantsPerson && bodyToolsAvailable && !bodies.length) {
    gaps.push(
      'criar o corpo com add_body (bípede contínuo e proporcional, head:false para receber add_face) — nunca empilhe cubos e esferas'
    )
  }
  const wantsHair = /cabelo|mecha|madeixa|cachead|franja|coque|\bhair\b/i.test(text)
  const hairToolsAvailable = Boolean(availableSet && availableSet.has('add_hair'))
  const hairs = (data.objects || []).filter(
    (obj) =>
      /^SN_Cabelo/.test(String(obj.name)) || (obj.materials || []).includes('SN_Mat_Cabelo')
  )
  const hairTarget = (data.objects || []).find(
    (obj) =>
      obj.type === 'MESH' &&
      (/^SN_Corpo/.test(String(obj.name)) ||
        /^SN_Face/.test(String(obj.name)) ||
        (obj.materials || []).includes('SN_Mat_Pele'))
  )
  if (wantsHair && hairToolsAvailable && !hairs.length && hairTarget) {
    gaps.push(
      `criar o cabelo com add_hair {"target":"${hairTarget.name}"} — casca anisotrópica sobre o crânio medido, não esfera achatada nem add_face de novo`
    )
  }
  const wantsLipSync =
    /sincron\w* (?:labial|a boca|os l[áa]bios)|anima\w* (?:de )?fala|fala\w* do (?:rosto|personagem)|lip.?sync/i.test(
      text
    )
  if (
    wantsFace &&
    wantsLipSync &&
    faceToolsAvailable &&
    availableSet.has('lip_sync') &&
    faces.length &&
    !faces[0].shape_key_action
  ) {
    gaps.push(`sincronizar a fala de ${faces[0].name} com lip_sync usando o áudio gerado`)
  }
  const animatedFace = faces.find((obj) => obj.shape_key_action) || faces[0]
  if (
    wantsFace &&
    faceToolsAvailable &&
    turn.faceLipSynced &&
    animatedFace &&
    !turn.inspectedFace
  ) {
    gaps.push(`conferir o rosto falante com inspect_face {"object":"${animatedFace.name}"}`)
  }
  // A porta de higiene só faz sentido nas malhas do personagem: é nelas que o add_face corta a
  // boca e deixa o respingo medido em defect_where.log (17 duplicados, ilha de 8, 6 faces
  // degeneradas). O gap pede primeiro a régua; depois é o redo que ELA devolve, não uma lista
  // que eu invento aqui.
  const hygieneAvailable = Boolean(
    availableSet && availableSet.has('analyze_mesh') && availableSet.has('refine_mesh')
  )
  const audit = turn.meshAudit || {}
  if (hygieneAvailable && (wantsPerson || wantsFace)) {
    const worn = (data.objects || []).filter(
      (obj) =>
        obj.type === 'MESH' &&
        (/^SN_Corpo/.test(String(obj.name)) ||
          /^SN_Face/.test(String(obj.name)) ||
          /^SN_Cabelo/.test(String(obj.name)) ||
          (obj.materials || []).includes('SN_Mat_Pele'))
    )
    const unread = worn.filter((obj) => !audit[obj.name])
    if (unread.length) {
      gaps.push(
        `ler a higiene de ${unread.map((obj) => obj.name).join(' e ')} com analyze_mesh antes de dar o personagem por pronto — vértice duplicado, face degenerada e ilha órfã não aparecem no render`
      )
    } else {
      const dirty = worn.find((obj) => (audit[obj.name].redo || []).length)
      if (dirty) {
        gaps.push(
          `refinar ${dirty.name} com refine_mesh ${JSON.stringify({
            object: dirty.name,
            ops: audit[dirty.name].redo,
          })} — o redo que a própria régua devolve; depois analyze_mesh de novo para conferir`
        )
      }
    }
  }
  const suggestedFrame = measured(turn.faceSuggestedFrame)
  const renderFrames = (turn.renderedFrames || []).filter((frame) => Number.isFinite(frame))
  if (
    suggestedFrame !== null &&
    renderFrames.length &&
    !renderFrames.some((frame) => Math.abs(frame - suggestedFrame) <= 2)
  ) {
    gaps.push(
      `mostrar a boca aberta no render: set_frame {"frame":${suggestedFrame}} e render_camera — os renders caíram nos frames ${renderFrames.join(', ')}, fora da fala`
    )
  }
  const wantsDark = /escuro|escurid|sombri|noite|apagad|silhueta|dram[áa]tic/i.test(text)
  if (!wantsDark && turn.renderDark === true && turn.renderDarkCause === 'camera') {
    gaps.push(
      `refazer o ENQUADRAMENTO e renderizar de novo: o último render saiu escuro (realce` +
        `${turn.renderSubject ? ` do assunto ${turn.renderSubject}` : ''} ` +
        `${measured(turn.renderHighlight)}, brilho médio ${measured(turn.renderBrightness)}) ` +
        'porque a câmera está dentro do assunto e vê o avesso da malha — luz não resolve; ' +
        'recue a câmera com o location_m pronto do resumo de render_camera e renderize outra vez'
    )
  } else if (!wantsDark && turn.renderDark === true) {
    const lightCount = measured(turn.renderLights)
    gaps.push(
      `iluminar e renderizar de novo: o último render saiu escuro (realce` +
        `${turn.renderSubject ? ` do assunto ${turn.renderSubject}` : ''} ` +
        `${measured(turn.renderHighlight)}, brilho médio ${measured(turn.renderBrightness)}` +
        `${lightCount !== null ? `, ${lightCount} luz(es) na cena` : ''}) — use o add_light ` +
        'sugerido pelo próprio resumo de render_camera e renderize outra vez'
    )
  }
  const wantsKeyframes =
    !rigGate &&
    !(wantsFace && faceToolsAvailable) &&
    wantsAnimation &&
    (!wantsPhysics || /keyframe|quic|anime|animar/i.test(text))
  if (wantsKeyframes && !(data.actions || []).length) {
    gaps.push('criar a animação com keyframe_object')
  }
  const voiceToolsAvailable = Boolean(
    availableSet && availableSet.has('generate_voice') && availableSet.has('add_audio')
  )
  if (requestWantsSpeech(text) && voiceToolsAvailable && !(data.audio || []).length) {
    gaps.push(
      'gerar a fala com generate_voice (character do personagem) e adicionar o path com add_audio'
    )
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
  // A timeline do app liga e desliga a reprodução sem passar pelo modelo;
  // quadro rolando no Blender já atende ao pedido de "reproduzir".
  const scenePlaying = Boolean(data.playing)
  if (wantsPlayback && !turn.played && !scenePlaying) {
    gaps.push('reproduzir com control_playback action "play"')
  }
  const pauseFrame = requestedPauseFrame(text)
  if (pauseFrame !== null && Number(data.frame) !== pauseFrame) {
    gaps.push(`voltar ao frame ${pauseFrame} com set_frame`)
  }
  if ((wantsPlayback && !scenePlaying || pauseFrame !== null) && turn.playbackActive) {
    gaps.push('pausar a reprodução com control_playback action "pause"')
  }
  const wantsAirAndGround = /frame no ar/i.test(text) && /frame no ch[ãa]o/i.test(text)
  // "antes" e "depois" soltos são conectores de narrativa — "Depois gere uma voz",
  // "confira antes de encerrar" — e não pedem quadro nenhum. Só a locução pede.
  const wantsBeforeAfter = /antes e (?:o )?depois/i.test(text)
  const wantsTwoCaptures = wantsAirAndGround || wantsBeforeAfter
  if (/capture|captura/i.test(text) && !turn.captures && !wantsTwoCaptures) {
    gaps.push('capturar o viewport com capture_viewport')
  }
  if (wantsTwoCaptures && turn.captures < 2) {
    gaps.push(
      wantsAirAndGround
        ? 'capturar o viewport duas vezes: um frame no ar e um frame no chão'
        : 'capturar o viewport duas vezes: um frame antes e um depois da mudança'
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
    case 'add_shape': {
      const how = { lathe: 'no torno', extrude: 'por extrusão', sweep: 'em curva', loft: 'por seções' }
      return `Modelando ${args.name || 'a peça'} ${how[args.kind] || ''}.`.replace(' .', '.')
    }
    case 'boolean_op': {
      const verb = { union: 'Unindo', intersect: 'Intersectando' }[args.operation] || 'Cortando'
      return `${verb} ${args.object || 'a peça'} com ${args.cutter || 'o cortador'}.`
    }
    case 'edit_faces':
      return `Editando faces de ${args.object || 'a peça'} (${args.op || 'extrude'}).`
    case 'duplicate_object':
      return `Repetindo ${Array.isArray(args.object) ? args.object.length + ' peças' : args.object || 'a peça'} (${args.mode || 'mirror'}).`
    case 'export_model':
      return `Exportando em ${String(args.format || 'glb').toUpperCase()}.`
    case 'set_transform':
      return `Ajustando ${args.object || 'o objeto'}.`
    case 'delete_object':
      return `Removendo ${args.object || 'o objeto'}.`
    case 'create_material':
      return `Criando o material ${args.name || 'SN_Mat_Novo'}${args.base_color ? ' em ' + args.base_color : ''}.`
    case 'assign_material':
      return `Aplicando ${args.material || 'o material'} em ${Array.isArray(args.object) ? args.object.length + ' peças' : args.object || 'o objeto'}.`
    case 'uv_unwrap':
      return `Gerando UV de ${Array.isArray(args.object) ? args.object.length + ' peças' : args.object || 'o objeto'}.`
    case 'set_shading':
      return `Mudando o viewport para ${args.mode || 'material'}.`
    case 'capture_viewport':
      return `Conferindo o viewport${args.view ? ' (' + args.view + ')' : ''}.`
    case 'add_camera':
      return `Criando a câmera ${args.name || 'SN_Camera'}${args.lens_mm ? ' (' + args.lens_mm + ' mm)' : ''}.`
    case 'add_light':
      return `Adicionando luz ${args.type || 'area'} ${args.name || 'SN_Luz'}.`
    case 'set_light':
      return `Ajustando a luz ${args.object || 'da cena'}.`
    case 'configure_scene':
      return 'Configurando cena, mundo e render.'
    case 'render_camera':
      return `Renderizando pela câmera${args.camera ? ' ' + args.camera : ' ativa'}.`
    case 'add_audio':
      return `Adicionando áudio ${args.name || 'SN_Voz'} na cena.`
    case 'list_voices':
      return 'Listando as vozes disponíveis.'
    case 'generate_voice':
      return 'Gerando a voz do personagem.'
    case 'set_frame':
      return `Posicionando o frame em ${args.frame}.`
    case 'keyframe_object':
      return `Animando ${args.object || 'o objeto'} (${(args.keys || []).length} chave(s)).`
    case 'add_armature': {
      const parts = [args.type || 'humanoid', args.object || args.name || 'SN_Rig']
      if (Array.isArray(args.bones)) parts.push(`${args.bones.length} osso(s)`)
      return `Criando armadura ${parts.join(' · ')}.`
    }
    case 'bind_armature': {
      const names = Array.isArray(args.objects) ? args.objects : []
      return `Ligando ${names.join(', ') || 'a malha'} à armadura ${args.armature || 'SN_Rig'}.`
    }
    case 'pose_bone': {
      const count = Array.isArray(args.poses) ? args.poses.length : 1
      if (args.clear) return `Zerando a pose de ${args.armature || 'SN_Rig'}.`
      return `Pousando ${count} osso(s) de ${args.armature || 'SN_Rig'}.`
    }
    case 'add_face':
      return `Criando o rosto ${args.name || 'SN_Face'}${
        args.target && args.target !== 'none' ? ` encaixado em ${args.target}` : ''
      } com visemes ${args.brows === false ? 'sem sobrancelhas' : 'e sobrancelhas'}.`
    case 'add_hair':
      return `Criando o cabelo ${args.name || 'SN_Cabelo'} em ${args.target || 'o personagem'}${
        args.length_m ? ` (${args.length_m} m)` : ''
      }.`
    case 'set_face_pose': {
      const faces = Object.keys(args.visemes || {})
      return args.reset
        ? `Zerando a expressão de ${args.object || 'o rosto'}.`
        : `Pousando ${args.object || 'o rosto'}${faces.length ? ' (' + faces.join('/') + ')' : ''}.`
    }
    case 'lip_sync_face':
      return `Sincronizando ${(args.cues || []).length} boca(s) em ${args.object || 'o rosto'}.`
    case 'inspect_face':
      return `Inspecionando o rosto ${args.object || ''}.`.trim()
    case 'analyze_mesh':
      return `Lendo a higiene de ${args.object || 'a malha'}.`
    case 'refine_mesh':
      return `Limpando ${args.object || 'a malha'}${
        Array.isArray(args.ops) ? ` (${args.ops.join('/')})` : ''
      }.`
    case 'lip_sync':
      return `Analisando a fala e sincronizando a boca de ${args.object || 'o rosto'}.`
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
    case 'use_skill':
      return `Abrindo a habilidade ${args.name || ''}.`
    default:
      return `Executando ${call.name}.`
  }
}

// O addon é a única fonte do que mudou na cena: ele devolve o diff de objetos em
// `changed`. set_shading fica de fora do diff porque só troca o modo do viewport,
// e mesmo assim a imagem muda — por isso é a exceção nomeada aqui.
function sceneMutation(callName, envelope) {
  if (!envelope || !envelope.ok) return false
  if (callName === 'set_shading') return true
  const changed = envelope.changed
  if (!changed) return false
  return ['added', 'modified', 'removed'].some(
    (key) => Array.isArray(changed[key]) && changed[key].length > 0
  )
}

function compactResult(envelope) {
  // A habilidade vai em texto puro: escapada em JSON, a receita chega cheia de \\" e o modelo copia errado.
  if (envelope.ok && envelope.data && envelope.data.guide) return envelope.summary + '\n\n' + envelope.data.guide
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

// O turno ao vivo de 2026-11-01 morreu no meio com "request (33015 tokens) exceeds
// the available context size (32768)": cada iteração empilha o JSON inteiro do
// tool.result no histórico e nada olhava o tamanho antes de chamar o Ollama, então
// o erro vinha do provedor e o turno parava sem entregar nada. Estimar antes de
// mandar e compactar é o que transforma o 400 em algo que nunca acontece.
const CONTEXT_OUTPUT_RESERVE = 2048
const CONTEXT_KEEP_TOOLS = 6
const CONTEXT_CHARS_PER_TOKEN = 3.2
const CONTEXT_IMAGE_TOKENS = 1200

function estimateTokens({ messages, tools }) {
  let chars = 0
  let images = 0
  for (const message of messages || []) {
    chars += String(message.content || '').length
    if (message.toolCalls) chars += JSON.stringify(message.toolCalls).length
    images += message.images ? message.images.length : 0
  }
  if (tools && tools.length) chars += JSON.stringify(tools).length
  return Math.round(chars / CONTEXT_CHARS_PER_TOKEN + images * CONTEXT_IMAGE_TOKENS)
}

function contextBudget(config) {
  // num_ctx é do modelo local. Serviço com chave tem janela larga, e resumir cedo perde contexto e cache.
  const hosted = Boolean(config && config.service && config.service !== 'custom')
  const numCtx = Math.max(hosted ? 100000 : 0, Number(config && config.numCtx) || 32768)
  return Math.max(1024, numCtx - CONTEXT_OUTPUT_RESERVE)
}

// O tool.result é o maior consumidor do histórico: traz `data` inteiro (lista de
// objetos, diff, digests). Depois de algumas iterações o que importa para o modelo
// é só "deu certo, rev N, resumo". toolCallId e name ficam intactos — a estrutura
// assistant(tool_calls) → tool precisa continuar de pé para o template aceitar.
function shrinkToolContent(content) {
  const text = String(content || '')
  if (!text) return text
  let payload
  try {
    payload = JSON.parse(text)
  } catch {
    return text.length > 240 ? text.slice(0, 240) + '…' : text
  }
  const kept = { ok: Boolean(payload.ok), sceneRev: payload.sceneRev }
  if (payload.error) {
    kept.error = {
      code: payload.error.code || 'ERROR',
      message: String(payload.error.message || '').slice(0, 160),
    }
  } else {
    kept.summary = String(payload.summary || '').slice(0, 180)
  }
  return JSON.stringify(kept)
}

// Um resumo antigo precisa de um ponto de corte onde não separamos um
// assistant com tool_calls das suas respostas.
function isSafeCutIndex(messages, index) {
  const previous = messages[index - 1]
  const current = messages[index]
  if (!previous || !current) return false
  if (Array.isArray(previous.toolCalls) && previous.toolCalls.length) return false
  return current.role !== 'tool'
}

function compactMessages({ messages, tools, budget, hard = false }) {
  const keepTools = hard ? 2 : CONTEXT_KEEP_TOOLS
  const tailKeep = hard ? 6 : 12
  const out = (messages || []).map((message) => ({ ...message }))
  const stats = { freed: 0, shrunkResults: 0, shrunkNarration: 0, droppedNudges: 0, summarized: 0 }
  const size = () => estimateTokens({ messages: out, tools })

  let before = size()
  let seen = 0
  for (let i = out.length - 1; i >= 0 && before > budget; i -= 1) {
    if (out[i].role !== 'tool') continue
    seen += 1
    if (seen <= keepTools) continue
    const replacement = shrinkToolContent(out[i].content)
    if (replacement === out[i].content) continue
    const freed = out[i].content.length - replacement.length
    out[i].content = replacement
    stats.freed += freed
    stats.shrunkResults += 1
    before = size()
  }

  before = size()
  for (let i = 0; i < out.length && before > budget; i += 1) {
    if (out[i].role !== 'assistant') continue
    const text = String(out[i].content || '')
    if (text.length <= 200) continue
    out[i].content = text.slice(0, 200) + '…'
    stats.freed += text.length - out[i].content.length
    stats.shrunkNarration += 1
    before = size()
  }

  before = size()
  for (let i = 0; i < out.length - 1 && before > budget; i += 1) {
    if (out[i].role !== 'user' || !out[i].nudge) continue
    stats.freed += String(out[i].content || '').length
    out.splice(i, 1)
    stats.droppedNudges += 1
    i -= 1
    before = size()
  }

  before = size()
  if (before > budget && out.length > tailKeep + 1) {
    for (let cut = out.length - tailKeep; cut >= 1; cut -= 1) {
      if (!isSafeCutIndex(out, cut)) continue
      const head = out.slice(1, cut)
      const tally = new Map()
      let covered = 0
      let fresh = 0
      for (const message of head) {
        // Re-compactar não pode apagar o resumo anterior: a soma dele entra na
        // nova nota. Sem isso, cada nova rodada de sumário esquecia o que já
        // tinha sido feito e o agente repetia o passo.
        if (message.contextSummary) {
          covered += message.covered || 0
          for (const [key, count] of Object.entries(message.tally || {})) {
            tally.set(key, (tally.get(key) || 0) + count)
          }
          continue
        }
        fresh += 1
        if (message.role !== 'tool') continue
        let payload = null
        try {
          payload = JSON.parse(message.content)
        } catch {
          payload = null
        }
        const key = `${message.name || 'tool'}${payload && payload.ok === false ? ' (erro)' : ''}`
        tally.set(key, (tally.get(key) || 0) + 1)
      }
      if (!tally.size) continue
      const done = [...tally].map(([key, count]) => (count > 1 ? `${key}×${count}` : key))
      const total = covered + fresh
      const note = {
        role: 'user',
        contextSummary: true,
        covered: total,
        tally: Object.fromEntries(tally),
        content:
          `Resumo das ${total} mensagens anteriores deste turno: já foram chamadas ` +
          `${done.join(', ')}. O estado real da cena está no bloco ESTADO ATUAL DO ` +
          'BLENDER da última mensagem desta conversa e ele é a verdade; não repita um passo que o resumo já lista como feito.',
      }
      out.splice(1, head.length, note)
      stats.summarized = total
      before = size()
      break
    }
  }

  return { messages: out, estimate: size(), budget, ...stats }
}

function isContextOverflow(error) {
  const text = String((error && error.message) || error || '')
  return /exceeds the available context size|context (?:length|window) too long|maximum context length|prompt is too long|context_length_exceeded/i.test(
    text
  )
}

// O laço que travou o turno não foi uma sequência de erros: foi sucesso, erro,
// delete, sucesso, erro, delete — o delete zerava a contagem de erros e o agente
// recriava o mesmo objeto três vezes. Quem repete o mesmo passo sem produzir nada
// novo tem de parar, mesmo com meio caminho de chamadas dando ok.
const CREATE_STEPS = 2
const CREATE_STOP = 3
const NARRATION_STOP = 3

// Só tools que põem um objeto novo na cena. delete_object também leva `name` e não
// pode contar como criação, senão o primeiro delete legitimo viraria "laço".
const OBJECT_CREATORS = new Set([
  'add_primitive',
  'add_shape',
  'add_human',
  'add_animal',
  'add_module',
  'add_vehicle',
  'add_building',
  'add_monster',
  'build_house',
  'build_layout',
  'add_part',
  'add_body',
  'add_face',
  'add_hair',
  'add_armature',
  'add_camera',
  'add_light',
  'add_audio',
  'import_model',
  'generate_mesh',
  'create_material',
])

function objectNameOf(call) {
  const args = call && call.arguments
  if (!args || typeof args !== 'object') return ''
  const name = args.name
  return typeof name === 'string' ? name : ''
}

function countsAsCreate(callName) {
  return OBJECT_CREATORS.has(callName)
}

// A régua de higiene vive num mapa por objeto: analyze_mesh grava {issues, redo} e
// refine_mesh derruba a leitura do objeto que acabou de limpar. O `after` do refine traz
// contagens brutas, não o redo que a régua calcula — reimplementar a regra no app seria
// manter duas fontes da verdade — e deixar a leitura suja no lugar faria o gate cobrar de
// novo o refine_mesh já executado, que é exatamente o laço de chamada idêntica do #87.
// Com a entrada fora, o passo cobrado volta a ser o analyze_mesh que confere.
function meshAuditTurn(audit, call, envelope) {
  const args = (call && call.arguments) || {}
  const target = typeof args.object === 'string' ? args.object : ''
  if (!target || !envelope || !envelope.ok) return audit
  if (call.name === 'refine_mesh') {
    if (!audit[target]) return audit
    return Object.fromEntries(Object.entries(audit).filter(([name]) => name !== target))
  }
  const data = envelope.data || {}
  return {
    ...audit,
    [target]: {
      issues: Array.isArray(data.issues) ? data.issues : [],
      redo: Array.isArray(data.redo) ? data.redo : [],
    },
  }
}

function repeatedNarration(lastText, text) {
  const current = String(text || '').trim()
  if (!current) return false
  return current === String(lastText || '').trim()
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
    this.contextCache = null
    this.plan = []
    this.queued = []
    this.pendingImage = null
    this.lastCapture = null
    this.turnImages = []
    this.turnReferenceMessage = null
    this.meshStatus = null
    this.running = false
    this.stopRequested = false
    this.abort = null
    this.recording = false
    this.turn = 0
    this.caps = new Map()
    this.maxIterations = 52
    this.packs = new Set()
    this.skillsSeen = new Set()
    this.opencodeSession = ''
    this.stats = { turns: 0, tools: 0, errors: 0, firstPixels: [] }
  }

  restore(events) {
    const raw = []
    let assistantBatch = null
    for (const event of events) {
      const data = event.data || {}
      if (event.type === 'user.message') {
        const message = { role: 'user', content: data.text || '' }
        const images = loadReferenceImages(data.images)
        if (images.length) message.images = images.map((image) => image.base64)
        raw.push(message)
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
    this.contextCache = null
  }

  reset(session) {
    this.session = session
    this.packs = new Set()
    this.skillsSeen = new Set()
    this.opencodeSession = ''
    this.history = []
    this.contextCache = null
    this.plan = []
    this.queued = []
    this.pendingImage = null
    this.lastCapture = null
    this.turnImages = []
    this.turnReferenceMessage = null
    this.meshStatus = null
    this.turn = 0
    this.stopRequested = false
  }

  status(phase, detail = '') {
    this.emit({ type: 'agent.status', ts: Date.now(), data: { phase, detail } })
  }

  async send(text, images = []) {
    const clean = String(text || '').trim()
    const refs = Array.isArray(images)
      ? images
          .filter((image) => image && typeof image.path === 'string')
          .map((image) => ({
            id: image.id || '',
            path: image.path,
            mime: image.mime || '',
            name: image.name || '',
            bytes: Number(image.bytes) || 0,
          }))
      : []
    if (!clean && !refs.length) return { ok: false, error: 'Mensagem vazia.' }
    if (clean.length > 4000) return { ok: false, error: 'Mensagem longa demais.' }
    const entry = {
      id: makeId('u'),
      text: clean || 'Modele a partir da imagem de referência.',
      images: refs,
    }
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
        this.turnImages = []
        this.turnReferenceMessage = null
        for (const entry of batch) {
          const message = { role: 'user', content: entry.text }
          const images = loadReferenceImages(entry.images)
          if (images.length) {
            message.images = images.map((image) => image.base64)
            if (!this.turnReferenceMessage) {
              this.turnImages = images
              this.turnReferenceMessage = message
            }
          }
          this.history.push(message)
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

  visionConfigFor(config) {
    const alt = String(config.visionModel || '').trim()
    if (!alt || alt === config.model) return config
    return { ...config, model: alt, numCtx: VISION_NUM_CTX }
  }

  // Paga o load frio e o prefill do prompt de sistema antes do primeiro pedido.
  // O system prompt é fixo e o estado vivo virou a última mensagem da rodada,
  // então o prefixo aquecido aqui é exatamente o prefixo que o loop reutiliza.
  // Sem bridge não há catálogo filtrado: o prefixo seria de outro prompt, e aí
  // se paga só o load do modelo.
  async warm() {
    const config = this.getConfig()
    if (config.provider !== 'ollama' || this.running) return { ok: false, skipped: 'ocupado' }
    const results = []
    const loopVision = await this.visionCapable(config.model, config)
    const connected = Boolean(this.bridge && this.bridge.connected)
    await this.warmMeshStatus(config)
    const compact = this.compactFor(config)
    const tools = compact ? this.activeTools().map(slimTool) : this.activeTools()
    const system = connected
      ? buildSystemPrompt({
          compact,
          config,
          tools: tools.map((tool) => tool.function.name),
          dormant: this.dormantPacks(),
          visionOn: Boolean(config.vision) && loopVision !== false,
        })
      : ''
    this.status('loading-model', config.model)
    const loopStarted = Date.now()
    try {
      if (system) {
        await streamChat({
          config,
          messages: [
            { role: 'system', content: system },
            { role: 'user', content: 'ok' },
          ],
          tools,
          signal: new AbortController().signal,
          maxTokens: 1,
          onDelta: () => {},
        })
      } else {
        await warmOllamaModel({ baseUrl: config.baseUrl, model: config.model, numCtx: config.numCtx || 32768 })
      }
      results.push({ model: config.model, ms: Date.now() - loopStarted, primed: Boolean(system) })
    } catch (error) {
      return { ok: false, error: String(error.message || error) }
    }
    const review = this.visionConfigFor(config)
    if (review.model !== config.model) {
      // Só mede a capacidade do revisor; segurar os dois na placa de 8 GB custa a
      // decodificação do loop (ver VISION_KEEP_ALIVE e docs/07-latency.md).
      await this.visionCapable(review.model, review)
    }
    return { ok: true, warmed: results }
  }

  async visionCapable(model, config) {
    if (!model) return null
    const key = `${config.baseUrl}|${model}`
    if (this.caps.has(key)) return this.caps.get(key)
    const result = await modelCapabilities({ ...config, model })
    const capable = result.known ? result.vision : null
    this.caps.set(key, capable)
    this.emit({
      type: 'model.caps',
      ts: Date.now(),
      data: {
        model,
        vision: capable,
        tools: result.known ? result.tools : null,
        thinking: result.known ? result.thinking : null,
        parameterSize: result.parameterSize || '',
        error: result.error || '',
      },
    })
    if (capable === false && config.vision) {
      this.emit({
        type: 'error',
        ts: Date.now(),
        data: {
          scope: 'model',
          message: `${model} não tem visão; o Meshloom não envia capturas para ele.`,
          hint: 'Escolha um modelo com capacidade de visão (ex.: qwen3-vl) ou desmarque "ver o viewport".',
        },
      })
    }
    return capable
  }

  async reviewCapture(pending, digest, config) {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 60000)
    const references = this.turnImages.slice(0, 2)
    try {
      const result = await streamChat({
        config,
        messages: [
          {
            role: 'user',
            content: buildVisionReviewPrompt({
              request: this.turnRequest,
              digest,
              references: references.length,
            }),
            images: [pending.base64, ...references.map((image) => image.base64)],
          },
        ],
        signal: controller.signal,
        maxTokens: 220,
        keepAlive: VISION_KEEP_ALIVE,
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
      return { text, ms: result.totalMs, loadMs: result.metrics && result.metrics.loadMs }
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

  async analyzeReference(images, config) {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 60000)
    try {
      const result = await streamChat({
        config,
        messages: [
          {
            role: 'user',
            content: buildReferenceBriefPrompt({
              request: this.turnRequest,
              count: images.length,
            }),
            images: images.map((image) => image.base64),
          },
        ],
        signal: controller.signal,
        maxTokens: 700,
        keepAlive: VISION_KEEP_ALIVE,
        onDelta: () => {},
      })
      const text = String(result.content || '').trim()
      this.emit({
        type: 'reference.brief',
        ts: Date.now(),
        data: {
          text,
          images: images.map((image) => ({ path: image.path, mime: image.mime })),
          ms: result.totalMs,
          metrics: result.metrics,
        },
      })
      return text || null
    } catch (error) {
      this.emit({
        type: 'reference.brief',
        ts: Date.now(),
        data: {
          text: '',
          images: images.map((image) => ({ path: image.path, mime: image.mime })),
          error: String((error && error.message) || error),
        },
      })
      return null
    } finally {
      clearTimeout(timer)
    }
  }

  async warmMeshStatus(config, options = {}) {
    const brief = statusBrief(await discover({ config: config || this.getConfig(), force: Boolean(options.force) }))
    this.meshStatus = brief
    this.emit({ type: 'mesh.status', ts: Date.now(), data: brief })
    return brief
  }

  runMeshCall(call) {
    const callId = call.id
    return runMeshTool(call.name, call.arguments, {
      config: this.getConfig(),
      references: this.turnImages,
      signal: this.abort ? this.abort.signal : undefined,
      timeoutMs: TIMEOUTS.generate_mesh,
      callBlender: (name, args) => this.bridge.call(name, args, TIMEOUTS[name] || 30000),
      onProgress: (step) => {
        this.emit({
          type: 'mesh.progress',
          ts: Date.now(),
          data: { callId, tool: call.name, ...step },
        })
      },
    })
  }

  // O histórico que vai para o modelo, não o this.history inteiro. A compactação
  // é colada: o array compactado de uma rodada é o prefixo da próxima e só as
  // mensagens novas se juntam a ele. Recompactar do zero a cada rodada reescrevia
  // o meio da conversa (resultados encolhidos, narração truncada) e o cache de
  // prefixo do Ollama corta no primeiro byte diferente: com o prompt real de
  // ~26 mil tokens, reescrever o meio é o prefill inteiro de novo — 14,1 s
  // medidos para uma mudança de 1 byte, contra 37 ms com o prefixo aproveitado
  // (docs/07-latency.md §3.2).
  contextHistory(toolsKey) {
    const cache = this.contextCache
    if (!cache || cache.toolsKey !== toolsKey || cache.historyLength > this.history.length) {
      return this.history
    }
    return cache.messages.concat(this.history.slice(cache.historyLength))
  }

  stashContext(messages, toolsKey) {
    // A compactação corta o texto das habilidades: o próximo turno pode abri-las de novo.
    this.skillsSeen.clear()
    this.contextCache = {
      messages: messages.slice(1).filter((message) => !message.state),
      historyLength: this.history.length,
      toolsKey,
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
    const canImport = advertised.includes('import_model')
    const canLipSync = advertised.includes('lip_sync_face') && rhubarbAvailable()
    return TOOLS.filter((tool) => {
      const name = tool.function.name
      if (advertised.includes(name)) return true
      if (TEXTURE_TOOLS.has(name)) return canMaterial
      if (VOICE_TOOLS.has(name)) return canAudio
      if (LIP_TOOLS.has(name)) return canLipSync
      // generate_mesh roda no app contra o ComfyUI local e só pede import_model no
      // addon para entrar na cena. Motor fora do ar não é motivo para esconder a
      // tool: a resposta MESH_BACKEND_OFFLINE diz ao usuário o que abrir.
      if (MESH_TOOLS.has(name)) return canImport
      return MODEL_TOOLS.has(name) || WEB_TOOLS.has(name) || SKILL_TOOLS.has(name)
    })
  }

  // O que o modelo recebe: o núcleo de modelagem mais os pacotes acordados (toolpacks.cjs).
  // getTools continua sendo a lista completa do que existe nesta instalação.
  activeTools() {
    return this.getTools().filter((tool) => toolActive(tool.function.name, this.packs))
  }

  // Modelo local com janela curta recebe o manual enxuto.
  compactFor(config) {
    return config.provider === 'ollama' && (Number(config.numCtx) || 32768) <= 40960
  }

  dormantPacks() {
    return dormantPacks(
      this.packs,
      this.getTools().map((tool) => tool.function.name)
    )
  }

  wakePacks(names) {
    for (const name of names) this.packs.add(name)
  }

  // Abrir uma habilidade acorda os pacotes de tools que a receita dela usa.
  openSkill(args) {
    const result = runSkillTool(args)
    if (!result.ok) return result
    this.skillsSeen.add(result.data.skill)
    this.wakePacks(skillPacks(result.data.skill))
    return result
  }

  // As habilidades que o pedido chama entram antes da primeira palavra do modelo: o pequeno
  // não lembra de procurar, e o grande economiza uma rodada.
  async openSkillsForTurn(names) {
    const picked = skillsForText(this.turnRequest).filter((skill) => !this.skillsSeen.has(skill.name))
    const guides = []
    for (const skill of picked) {
      const { call, reply } = await this.serveTool('use_skill', { name: skill.name }, { names })
      this.history.push({ role: 'assistant', content: '', toolCalls: [call] })
      this.history.push({ role: 'tool', toolCallId: call.id, name: 'use_skill', content: reply.content[0].text })
      guides.push(reply.content[0].text)
    }
    return guides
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

  // Executa uma tool já validada, onde quer que ela more: Blender, app ou serviço local.
  async dispatchTool(call, sceneRev, { hurry = () => false } = {}) {
    const started = Date.now()
    const kind = LIP_TOOLS.has(call.name) ? 'lip' : appToolKind(call.name)
    const callBlender = (name, args) => this.bridge.call(name, args, TIMEOUTS[name] || 30000)
    if (!kind) {
      try {
        if (call.name !== 'export_video') return await callBlender(call.name, call.arguments)
        const stopped = () => this.stopRequested || this.switching || hurry()
        // Só esperando a gravação: o usuário pode desfazer, mexer e trocar de projeto.
        this.recording = true
        try {
          const envelope = await exportVideo({ ask: (args) => callBlender('export_video', args), args: call.arguments || {}, hurry: stopped })
          return { ...envelope, ms: Date.now() - started }
        } finally {
          this.recording = false
        }
      } catch (error) {
        return {
          ok: false,
          sceneRev,
          ms: Date.now() - started,
          error: {
            code: 'BRIDGE',
            message: String((error && error.message) || error),
            hint: 'Verifique a conexão com o Blender.',
          },
        }
      }
    }
    const result =
      kind === 'lip'
        ? await runLipSyncTool(call.arguments, { callBlender })
        : kind === 'texture'
          ? await runTextureTool(call.name, call.arguments)
          : kind === 'model'
            ? await runModelTool(call.name, call.arguments)
            : kind === 'voice'
              ? await runVoiceTool(call.name, call.arguments)
              : kind === 'mesh'
                ? await this.runMeshCall(call)
                : kind === 'skill'
                  ? this.openSkill(call.arguments)
                  : await runWebTool(call.name, call.arguments)
    return {
      ok: Boolean(result.ok),
      sceneRev: result.sceneRev || sceneRev,
      ms: Date.now() - started,
      summary: result.summary || '',
      changed: result.changed || { added: [], modified: [], removed: [] },
      data: result.data || null,
      error: result.error || null,
    }
  }

  emitArtifact(call, envelope) {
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
    return base64
  }

  // Tool pedida de fora (OpenCode): executa, mostra o card na tela e devolve no formato MCP.
  async serveTool(name, args, { names, refusal = null, hurry }) {
    const call = { id: makeId('call'), name, arguments: args }
    if (name === 'update_plan') call.arguments = normalizePlanArgs(args, this.plan)
    const narration = syntheticNarration(call)
    const show = (type, data) => this.emit({ type, ts: Date.now(), data })
    show('assistant.message', { id: makeId('syn'), text: narration, synthetic: true, callId: call.id })
    show('tool.start', { callId: call.id, tool: name, args: call.arguments, narration })
    this.status('acting', name)
    const sceneRev = (this.bridge.info && this.bridge.info.rev) || null
    const error = names.includes(name)
      ? refusal
      : { code: 'UNSUPPORTED', message: `Tool desconhecida: ${name}.`, hint: 'Use só as tools anunciadas.' }
    const envelope = error ? { ok: false, sceneRev, ms: 0, error } : await this.dispatchTool(call, sceneRev, { hurry })
    this.stats.tools += 1
    if (!envelope.ok) this.stats.errors += 1
    const data = envelope.data || {}
    show('tool.result', {
      callId: call.id,
      tool: name,
      ok: Boolean(envelope.ok),
      ms: envelope.ms || 0,
      summary: envelope.summary || '',
      changed: envelope.changed || null,
      data: envelope.data || null,
      error: envelope.error || null,
      sceneRev: envelope.sceneRev || sceneRev,
    })
    const content = [{ type: 'text', text: compactResult(envelope) }]
    if (envelope.ok && ['capture_viewport', 'render_camera'].includes(name) && data.path) {
      const base64 = this.emitArtifact(call, envelope)
      if (base64 && this.getConfig().vision) content.push({ type: 'image', data: base64, mimeType: 'image/png' })
    }
    if (envelope.ok && name === 'update_plan' && data.items) {
      this.plan = data.items
      show('plan.updated', { items: this.plan })
    }
    return { call, envelope, reply: { content, isError: !envelope.ok } }
  }

  // O usuário conversa no OpenCode dele e o Meshloom é só a ferramenta. Aqui não há turno:
  // as tools ficam servidas enquanto o app estiver aberto.
  async serveOpencode() {
    // Conversa nova: a foto da anterior não é mais "a última anexada".
    this.turnImages = []
    const tools = this.getTools()
    const names = tools.map((tool) => tool.function.name)
    const instructions =
      buildSystemPrompt({ config: this.getConfig(), tools: names, dormant: [], visionOn: true }) +
      `\n\nAqui cada tool aparece com o prefixo ${PREFIX} (add_shape é ${PREFIX}add_shape). ` +
      `Comece por ${PREFIX}scene_digest: ele diz o que já existe na cena.`
    const callTool = async (name, args, hurry) => {
      const refusal = this.switching
        ? { code: 'BUSY', message: 'O usuário está trocando de projeto.', hint: 'Pare aqui: a cena vai mudar.' }
        : this.running
        ? { code: 'BUSY', message: 'O agente do Meshloom está no meio de um turno.', hint: 'Espere ele terminar.' }
        : !this.bridge.connected
          ? { code: 'BRIDGE', message: 'O motor do Blender está desligado.', hint: 'Ligue-o na tela do Meshloom.' }
          : null
      try {
        return (await this.serveTool(name, args, { names, refusal, hurry })).reply
      } finally {
        if (!this.running) this.status('idle')
      }
    }
    return { server: await new ToolServer({ tools, callTool }).listen(), instructions }
  }

  // Foto anexada no terminal: o OpenCode recebe a dele, e o generate_mesh acha a última aqui.
  attachDirect(images) {
    if (!this.running) this.turnImages = loadReferenceImages(images)
  }

  // Turno conduzido pelo OpenCode: ele roda o laço do modelo; aqui ficam as tools, os
  // eventos da tela e a conferência final.
  async runOpencodeTurn() {
    const turnStart = Date.now()
    const config = this.getConfig()
    const say = (text, extra = {}) =>
      this.emit({ type: 'assistant.message', ts: Date.now(), data: { id: makeId('a'), text, ...extra } })
    const report = (scope, message, hint = '') =>
      this.emit({ type: 'error', ts: Date.now(), data: { scope, message, hint } })
    let toolCount = 0
    let steps = 0
    let renders = 0
    let firstPixelMs = null
    let uncaptured = false
    let continues = 0
    this.turn += 1
    const end = (reason) =>
      this.emit({
        type: 'turn.end',
        ts: Date.now(),
        data: {
          reason,
          tools: toolCount,
          iteration: steps,
          ms: Date.now() - turnStart,
          firstPixelMs,
          continues,
          renders,
          gaps: [],
          openTitles: this.plan
            .filter((item) => ['pending', 'in_progress'].includes(item.status))
            .map((item) => item.title),
        },
      })

    const exe = findOpencode()
    if (!exe) {
      report('llm', 'O OpenCode não está instalado.', 'Abra Ajustes e instale pelo quadro "esta máquina".')
      return end('error')
    }
    if (!this.bridge.connected && !(await this.bridge.waitForConnection(20000))) {
      report('blender', 'Blender não está conectado.', 'Ligue o motor na tela do espelho e tente de novo.')
      return end('error')
    }
    const digest = await this.getDigest()
    if (!digest) {
      report('blender', 'scene_digest não respondeu.', 'Reconecte o Blender e tente de novo.')
      return end('error')
    }
    this.wakePacks([...packsForText(this.turnRequest), ...packsForScene(digest.data)])
    if (this.turnImages.length) this.wakePacks(['photo'])
    if (!this.opencodeSession || this.opencodeFree !== isFreeModel(config.model)) this.skillsSeen.clear()
    const guides = await this.openSkillsForTurn(['use_skill'])
    const tools = this.activeTools()
    const names = tools.map((tool) => tool.function.name)
    const system =
      buildSystemPrompt({ config, tools: names, dormant: [], visionOn: Boolean(config.vision) }) +
      `\n\nNeste ambiente cada tool aparece com o prefixo ${PREFIX} (add_shape é ${PREFIX}add_shape). ` +
      'As capturas voltam como imagem no próprio resultado: olhe antes de seguir.'
    const state = buildStatePrompt({
      digest,
      plan: this.plan,
      config,
      tools: names,
      voiceCast: loadCast(),
      mesh: this.meshStatus,
    })
    // Grátis e pago vivem em perfis separados: a sessão de um não existe no outro.
    if (this.opencodeFree !== isFreeModel(config.model)) this.opencodeSession = ''
    this.opencodeFree = isFreeModel(config.model)
    // Sessão nova no OpenCode com conversa já andada aqui (app reaberto, troca de provedor).
    const earlier = this.opencodeSession
      ? []
      : this.history.filter((entry) => entry.role === 'user' && !entry.nudge).slice(0, -1).slice(-6)
    const opening = [
      state,
      ...guides,
      earlier.length ? 'Pedidos anteriores desta conversa:\n' + earlier.map((e) => '- ' + e.content.slice(0, 400)).join('\n') : '',
      'Pedido do usuário:\n' + this.turnRequest,
    ]
      .filter(Boolean)
      .join('\n\n')
    this.emit({
      type: 'context.snapshot',
      ts: Date.now(),
      data: {
        turn: this.turn,
        iteration: 1,
        provider: config.provider,
        model: config.model,
        system,
        digest: digest.data,
        plan: this.plan,
        tools: tools.map((tool) => ({ name: tool.function.name, description: tool.function.description })),
        history: [{ role: 'user', preview: opening.slice(0, 240), images: this.turnImages.length, toolCalls: 0 }],
        characters: system.length + opening.length,
        contextTokens: estimateTokens({ messages: [{ role: 'system', content: system }, { role: 'user', content: opening }], tools }),
        contextBudget: null,
        contextCompacted: null,
      },
    })

    const callTool = async (name, args, hurry) => {
      const policy = physicsPolicyError(name, this.turnRequest)
      const refusal = this.stopRequested
        ? { code: 'CANCELLED', message: 'O usuário interrompeu o turno.', hint: 'Pare aqui.' }
        : policy
      const { call, envelope, reply } = await this.serveTool(name, args, { names, refusal, hurry })
      toolCount += 1
      this.history.push({ role: 'assistant', content: '', toolCalls: [call] })
      this.history.push({ role: 'tool', toolCallId: call.id, name, content: reply.content[0].text })
      if (envelope.ok && ['capture_viewport', 'render_camera'].includes(name)) {
        uncaptured = false
        if (name === 'render_camera') renders += 1
      } else if (sceneMutation(name, envelope)) {
        uncaptured = true
        if (firstPixelMs === null) {
          firstPixelMs = Date.now() - turnStart
          this.stats.firstPixels.push(firstPixelMs)
          this.emit({ type: 'latency.first_pixel', ts: Date.now(), data: { ms: firstPixelMs, tool: name, callId: call.id } })
        }
      }
      this.status('thinking', config.model)
      return reply
    }

    const server = await new ToolServer({ tools, callTool }).listen()
    this.abort = new AbortController()
    if (this.stopRequested) this.abort.abort()
    let reason = 'done'
    try {
      let message = opening
      let files = this.turnImages.map((image) => image.path).filter(Boolean)
      for (;;) {
        this.status('thinking', config.model)
        let stepStart = Date.now()
        const result = await runOpencode({
          exe,
          cwd: path.join(stateDir(), 'opencode'),
          model: config.model,
          session: this.opencodeSession,
          message,
          files,
          server,
          prompt: system,
          signal: this.abort.signal,
          onText: (text) => {
            say(text)
            this.history.push({ role: 'assistant', content: text })
          },
          onStep: (tokens) => {
            steps += 1
            this.emit({
              type: 'llm.metrics',
              ts: Date.now(),
              data: {
                turn: this.turn,
                iteration: steps,
                firstDeltaMs: null,
                totalMs: Date.now() - stepStart,
                metrics: { promptTokens: tokens.input, completionTokens: tokens.output },
                provider: config.provider,
                model: config.model,
              },
            })
            stepStart = Date.now()
          },
        })
        this.opencodeSession = result.sessionId
        reason = result.reason
        if (reason === 'error') report('llm', result.failure.message, result.failure.hint)
        if (reason !== 'done' || this.stopRequested || continues >= 2) break
        // O modelo se deu por satisfeito; as medidas dizem se falta alguma coisa.
        const now = toolCount ? await this.getDigest() : null
        const bare = now ? missingMaterialObjects(this.turnRequest, now) : []
        const missing = []
        if (bare.length) missing.push(`aplicar material em ${bare.join(', ')} com ${PREFIX}assign_material`)
        if (requestWantsRender(this.turnRequest) && !renders) missing.push(`renderizar com ${PREFIX}render_camera`)
        else if (uncaptured) missing.push(`conferir o resultado com ${PREFIX}capture_viewport, view "iso"`)
        if (!missing.length) break
        continues += 1
        this.emit({ type: 'agent.nudge', ts: Date.now(), data: { kind: 'gap', gaps: missing, continues } })
        message = `Ainda falta concluir o pedido: ${missing.join('; ')}. Faça agora e corrija o que a imagem mostrar errado.`
        files = []
      }
    } finally {
      server.close()
    }
    end(this.stopRequested ? 'stopped' : reason)
  }

  async runTurn() {
    if (this.getConfig().provider === 'opencode') return this.runOpencodeTurn()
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
    let renderNudges = 0
    let renders = 0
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
    const renderAvailable = this.getTools().some(
      (tool) => tool.function.name === 'render_camera'
    )
    const wantsRender = requestWantsRender(this.turnRequest)
    let liveFrame = null
    let bakeMoves = null
    let bakeImpacts = null
    let played = false
    let playbackActive = false
    let inspectedFace = false
    // name -> {issues, redo} do último analyze_mesh ok do turno: uma variável responde
    // "a régua rodou nesta malha?" e "o que ela achou?", que é o que o gate precisa.
    let meshAudit = {}
    let faceLipSynced = false
    let faceSuggestedFrame = null
    let renderedFrames = []
    let renderBrightness = null
    let renderHighlight = null
    let renderSubject = null
    let renderDark = null
    let renderDarkCause = null
    let renderLights = null
    let gapNudges = 0
    let gapNudgeTools = 0
    let timeoutRetries = 0
    let contextRetries = 0
    let narrationRepeats = 0
    let lastNarration = ''
    let createChurn = null
    let churnNudged = false
    const createdNames = new Map()
    let planFailures = 0
    let unknownCalls = 0
    let unknownNudges = 0
    let unknownNames = new Set()
    let failedStreak = 0
    let lastDigest = null
    const failedCalls = new Map()
    let endReason = 'done'
    this.turn += 1
    const turnConfig = this.getConfig()
    if (this.turnImages.length) {
      // Sonda o ComfyUI enquanto o modelo lê a referência: um generate_mesh não pode
      // pagar a descoberta inteira depois de minutos de GPU.
      this.warmMeshStatus(turnConfig).catch(() => null)
    }
    const loopVision = await this.visionCapable(turnConfig.model, turnConfig)
    let reviewConfig = this.visionConfigFor(turnConfig)
    let reviewVision =
      reviewConfig.model === turnConfig.model
        ? loopVision
        : await this.visionCapable(reviewConfig.model, reviewConfig)
    if (reviewVision === false && loopVision !== false) {
      reviewConfig = turnConfig
      reviewVision = loopVision
    }
    if (this.turnImages.length && this.turnReferenceMessage) {
      if (turnConfig.vision && reviewVision !== false) {
        this.status('thinking', 'Analisando a referência')
        const brief = await this.analyzeReference(this.turnImages, reviewConfig)
        if (brief) {
          this.turnReferenceMessage.content +=
            `\n\nBrief automático da(s) imagem(ns) de referência (visão do modelo; confirme as medidas no digest):\n${brief}`
        }
      }
    }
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
      liveFrame = Number(digest && digest.data && digest.data.frame)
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
      if (this.pendingImage && config.vision && loopVision !== false) {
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
      if (iteration === 1) {
        this.wakePacks(packsForText(this.turnRequest))
        if (this.turnImages.length) this.wakePacks(['photo'])
        await this.openSkillsForTurn(['use_skill'])
      }
      this.wakePacks(packsForScene(digest.data))
      const compact = this.compactFor(config)
      const tools = compact ? this.activeTools().map(slimTool) : this.activeTools()
      const toolNamesList = tools.map((tool) => tool.function.name)
      const toolsKey = toolNamesList.join(',')
      const toolNames = new Set(toolNamesList)
      const system = buildSystemPrompt({
        compact,
        config,
        tools: toolNamesList,
        dormant: this.dormantPacks(),
        visionOn: Boolean(config.vision) && loopVision !== false,
      })
      const stateMessage = {
        role: 'user',
        state: true,
        content: buildStatePrompt({
          digest,
          plan: this.plan,
          config,
          tools: toolNamesList,
          voiceCast: loadCast(),
          mesh: this.meshStatus,
        }),
      }
      const messages0 = [
        { role: 'system', content: system },
        ...this.contextHistory(toolsKey),
        stateMessage,
      ]
      const budget = contextBudget(config)
      const rawEstimate = estimateTokens({ messages: messages0, tools })
      let messages = messages0
      let compacted = null
      if (rawEstimate > budget || contextRetries > 0) {
        compacted = compactMessages({
          messages: messages0,
          tools,
          budget,
          hard: contextRetries > 0,
        })
        messages = compacted.messages
        this.stashContext(messages, toolNamesList.join(','))
      }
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
          characters: messages.reduce((sum, m) => sum + String(m.content || '').length, 0),
          contextTokens: rawEstimate,
          contextBudget: budget,
          contextCompacted: compacted
            ? {
                estimate: compacted.estimate,
                freed: compacted.freed,
                shrunkResults: compacted.shrunkResults,
                shrunkNarration: compacted.shrunkNarration,
                droppedNudges: compacted.droppedNudges,
                summarized: compacted.summarized,
              }
            : null,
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
        }, IDLE_TIMEOUT_MS)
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
              hint: 'Veja se outro programa está usando a placa de vídeo, divida o pedido ou troque de provedor em Ajustes.',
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
        if (isContextOverflow(error) && contextRetries < 2) {
          // O provedor recusou o prompt inteiro. Perder o turno por causa disso é
          // pior do que refazer a chamada com o histórico resumido, e a recusa
          // ainda diz o tamanho que faltava, então a próxima passada já compacta
          // no modo duro.
          contextRetries += 1
          this.emit({
            type: 'agent.nudge',
            ts: Date.now(),
            data: {
              kind: 'context',
              iteration,
              contextRetries,
              detail: String((error && error.message) || error),
            },
          })
          this.history.push({
            role: 'user',
            nudge: true,
            content:
              'O prompt anterior passou do contexto e foi compactado. Continue de onde parou: ' +
              'o digest desta rodada é a verdade sobre a cena, os resultados antigos viraram resumo. ' +
              'Não recrie objeto que o resumo já lista como feito.',
          })
          this.status('thinking', 'Compactando o contexto')
          continue
        }
        if (isContextOverflow(error)) {
          this.emit({
            type: 'error',
            ts: Date.now(),
            data: {
              scope: 'llm',
              message:
                'O prompt não cabe no contexto nem depois de compactado duas vezes.',
              hint:
                'Aumente num_ctx nos ajustes (a placa de vídeo precisa ter memória para isso) ou peça uma etapa menor: ' +
                'o teto atual é ' +
                contextBudget(config) +
                ' tokens e o sistema já ocupa a maior parte dele.',
            },
          })
          endReason = 'error'
          break
        }
        this.emit({
          type: 'error',
          ts: Date.now(),
          data: {
            scope: 'llm',
            message: String((error && error.message) || error),
            hint:
              (error && error.hint) || (config.provider === 'ollama'
                ? 'Confira se o Ollama está rodando e se o modelo existe.'
                : 'Confira a URL, a chave e o modelo do provedor.'),
          },
        })
        endReason = 'error'
        break
      } finally {
        clearTimeout(idleTimer)
        clearTimeout(hardTimer)
      }
      contextRetries = 0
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
      if (content && calls.length) {
        narrationRepeats = repeatedNarration(lastNarration, content) ? narrationRepeats + 1 : 1
        lastNarration = content
      }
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
            turn: {
              captures,
              captureFrames,
              bakeMoves,
              bakeImpacts,
              played,
              playbackActive,
              inspectedFace,
              meshAudit,
              faceLipSynced,
              faceSuggestedFrame,
              renderedFrames,
              renderBrightness,
              renderHighlight,
              renderSubject,
              renderDark,
              renderDarkCause,
              renderLights,
            },
            available: this.getTools().map((tool) => tool.function.name),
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
          reviewVision !== false &&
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
          const outcome = await this.reviewCapture(this.lastCapture, digest, reviewConfig)
          const review = (outcome && outcome.text) || ''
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
                ms: outcome.ms,
                loadMs: outcome.loadMs,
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
            content: `Objetos sem material: ${missingMaterial.join(', ')}. O pedido inclui material: chame assign_material com todas elas na lista object antes de encerrar; não recrie as peças.`,
          })
          this.status('thinking', 'Aplicando material faltante')
          continue
        }
        if (
          wantsRender &&
          renders === 0 &&
          renderAvailable &&
          renderNudges < 2 &&
          continues < 8 &&
          !this.stopRequested
        ) {
          renderNudges += 1
          continues += 1
          this.emit({
            type: 'agent.nudge',
            ts: Date.now(),
            data: { kind: 'render', renders, continues },
          })
          this.history.push({
            role: 'user',
            nudge: true,
            content:
              'O pedido inclui um render e nenhum render_camera ok aconteceu neste turno. ' +
              'Chame render_camera agora com a câmera SN_* existente (ou add_camera antes), ' +
              'informe camera, width_px e label, e só encerre depois de um resultado ok. ' +
              'Não peça confirmação e não responda que o render está pronto sem a tool.',
          })
          this.status('thinking', 'Renderizando a cena')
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
        // Tool que existe mas estava num pacote dormindo: chamar pelo nome acorda o pacote
        // e a chamada segue. Responder "desconhecida" ensinaria ao modelo uma mentira.
        if (
          !toolNames.has(call.name) &&
          PACK_OF.has(call.name) &&
          this.getTools().some((tool) => tool.function.name === call.name)
        ) {
          this.wakePacks(PACK_OF.get(call.name).slice(0, 1))
          for (const tool of this.activeTools()) toolNames.add(tool.function.name)
        }
        const callKey = call.name + '|' + JSON.stringify(call.arguments || {})
        const earlyAfterEnd = prematureAfterCapture(call, this.turnRequest, digest, {
          bakeMoves,
          played,
        })
        const policyError = physicsPolicyError(call.name, this.turnRequest)
        const previousFailure = failedCalls.get(callKey)
        // generate_mesh fica fora de propósito: repetir idêntico um job de GPU de
        // minutos faria o turno girar no mesmo erro sem gastar cena.
        const retryableRead =
          call.name === 'scene_digest' ||
          call.name === 'capture_viewport' ||
          (APP_TOOLS.has(call.name) && !MESH_TOOLS.has(call.name))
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
        } else {
          envelope = await this.dispatchTool(call, liveRev)
        }
        if (envelope.sceneRev) liveRev = envelope.sceneRev
        if (envelope.ok) {
          failedCalls.delete(callKey)
          failedStreak = 0
          const churnName = countsAsCreate(call.name) ? objectNameOf(call) : ''
          if (churnName) {
            const times = (createdNames.get(churnName) || 0) + 1
            createdNames.set(churnName, times)
            if (times >= CREATE_STEPS) createChurn = { name: churnName, times }
          }
          // Voz e foto→3D rodam contra serviços locais: não provam que o agente
          // pesquisou na internet, então não satisfazem o gate de web do turno.
          if (APP_TOOLS.has(call.name) && !LOCAL_JOB_TOOLS.has(call.name)) internetCalls += 1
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
        if (envelope.ok && call.name === 'render_camera') {
          renders += 1
          const renderedData = envelope.data || {}
          const rendered = Number(renderedData.frame)
          renderedFrames.push(
            Number.isFinite(rendered) ? rendered : Number.isFinite(liveFrame) ? liveFrame : null
          )
          const brightness = measured(renderedData.brightness)
          const lightCount = measured(renderedData.lights)
          renderBrightness = brightness
          renderHighlight = measured(renderedData.highlight)
          renderSubject =
            renderedData.highlight_scope === 'subject' && renderedData.subject
              ? String(renderedData.subject)
              : null
          renderDark = typeof renderedData.dark === 'boolean' ? renderedData.dark : null
          renderDarkCause =
            typeof renderedData.dark_cause === 'string' ? renderedData.dark_cause : null
          renderLights = lightCount
        }
        if (envelope.ok && call.name === 'inspect_face') inspectedFace = true
        if (['analyze_mesh', 'refine_mesh'].includes(call.name)) {
          meshAudit = meshAuditTurn(meshAudit, call, envelope)
        }
        if (envelope.ok && ['lip_sync', 'lip_sync_face'].includes(call.name)) {
          faceLipSynced = true
          const suggested = measured((envelope.data || {}).suggested_frame)
          if (suggested !== null) faceSuggestedFrame = suggested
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
        } else if (sceneMutation(call.name, envelope)) {
          mutatedSinceCapture = true
          mutatedThisTurn = true
        }
        if (firstPixelMs === null && sceneMutation(call.name, envelope)) {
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
          const base64 = this.emitArtifact(call, envelope)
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
      // O laço que morreu no 400 não foi sequência de erro: foi o mesmo objeto
      // criado três vezes com um delete no meio e a mesma frase de narração quatro
      // vezes. Os dois queimam contexto sem mudar a cena, e o contexto é o que
      // derruba o turno — por isso o corte é por progresso, não por erro.
      const churnHit = Boolean(createChurn) && createChurn.times >= CREATE_STOP
      const narrationHit = narrationRepeats >= NARRATION_STOP
      if ((churnHit || narrationHit) && !this.stopRequested) {
        endReason = 'loop'
        const detail = churnHit
          ? `${createChurn.name} foi criado ${createChurn.times} vezes neste turno, com delete entre as tentativas`
          : `a mesma frase do modelo se repetiu ${narrationRepeats} vezes`
        this.emit({
          type: 'error',
          ts: Date.now(),
          data: {
            scope: 'agent',
            message: `O agente entrou em laço: ${detail}. O turno foi encerrado antes de estourar o contexto.`,
            hint:
              'Retome pedindo só o passo que falta. Se a peça pedida não tem tool própria, o agente deve dizer ' +
              'que ela não existe em vez de apagar e recriar o rosto.',
          },
        })
        break
      }
      if (
        !churnNudged &&
        !this.stopRequested &&
        ((createChurn && createChurn.times >= CREATE_STEPS) || narrationRepeats >= CREATE_STEPS)
      ) {
        churnNudged = true
        const detail = createChurn
          ? `${createChurn.name} já foi criado ${createChurn.times} vezes neste turno`
          : `a mesma frase se repetiu ${narrationRepeats} vezes`
        this.emit({
          type: 'agent.nudge',
          ts: Date.now(),
          data: { kind: 'churn', iteration, detail },
        })
        this.history.push({
          role: 'user',
          nudge: true,
          content:
            `Você está repetindo o mesmo passo: ${detail}. Não apague e recrie o objeto outra vez. ` +
            'Ou avance para a próxima peça com uma tool diferente, ou pare e responda dizendo exatamente ' +
            'o que falta na cena e por qual tool.',
        })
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
            turn: {
              captures,
              captureFrames,
              bakeMoves,
              bakeImpacts,
              played,
              playbackActive,
              inspectedFace,
              meshAudit,
              faceLipSynced,
              faceSuggestedFrame,
              renderedFrames,
              renderBrightness,
              renderHighlight,
              renderSubject,
              renderDark,
              renderDarkCause,
              renderLights,
            },
            available: this.getTools().map((tool) => tool.function.name),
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
        renderNudges,
        renders,
        renderedFrames,
        renderBrightness,
        renderHighlight,
        renderSubject,
        renderDark,
        renderDarkCause,
        renderLights,
        inspectedFace,
        meshAudit,
        faceSuggestedFrame,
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
  TIMEOUTS,
  sceneMutation,
  missingMaterialObjects,
  requestedMaterial,
  requestWantsRender,
  requestWantsSpeech,
  requestWantsPhysics,
  physicsPolicyError,
  loopBreakerHit,
  FAILED_STREAK_LIMIT,
  estimateTokens,
  contextBudget,
  compactMessages,
  shrinkToolContent,
  isContextOverflow,
  repeatedNarration,
  objectNameOf,
  countsAsCreate,
  meshAuditTurn,
  CONTEXT_OUTPUT_RESERVE,
  CREATE_STEPS,
  CREATE_STOP,
  NARRATION_STOP,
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
