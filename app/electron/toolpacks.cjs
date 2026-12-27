// Pacotes de tools por assunto. As 51 tools e as regras de todas elas somavam ~26 mil
// tokens fixos numa janela de 32 mil: um pedido de cadeira pagava o manual de lip-sync, e
// sobrava pouco espaço para o próprio trabalho. O núcleo de modelagem vai sempre; o resto
// entra quando o pedido, a referência ou a cena pede.
//
// Um pacote ativo nunca sai no meio da sessão: tirar mudaria o system prompt e jogaria fora
// o cache de prefixo (docs/07-latency.md §3.2). O custo de entrar é um re-prefill, uma vez.
const PACKS = {
  people: {
    label: 'personagem, rosto, cabelo e ossos',
    tools: [
      'add_human',
      'edit_human',
      'add_body',
      'add_face',
      'add_hair',
      'set_face_pose',
      'inspect_face',
      'lip_sync',
      'lip_sync_face',
      'add_armature',
      'bind_armature',
      'pose_bone',
      'analyze_mesh',
      'refine_mesh',
    ],
    test: /\b(personage\w*|pessoa\w*|humano\w*|humana\w*|homem|homens|mulher\w*|menin[oa]\w*|garot[oa]\w*|crian[çc]a\w*|corpo humano|rosto\w*|cabe[çc]a\w*|cabelo\w*|careca|face humana|busto|avatar|rob[ôo]s?|criatura\w*|anima(?:l|is)|bra[çc]os? e pernas?|esqueleto|armadura|ossos?|rig\w*|pose|posar|visemes?|l[áa]bios?|lip.?sync|piscar|express[ãa]o|character|person|human|face)\b/i,
  },
  animals: {
    label: 'animais realistas',
    tools: ['add_animal', 'animate_animal'],
    test: /(\banima(?:l|is)\b|\bbich(?:o|inho)s?\b|criatura|dinossauro|tiranossauro|t-?rex\b|pterod|cachorr|\bc[ãa](?:o|es)\b|\bgat[oa]s?\b|cavalo|[ée]gua\b|\bvacas?\b|\bbois?\b|coelh|beija-?flor|\baves?\b|p[áa]ssaro|gaivota|galinha|\bgalos?\b|\bpeixes?\b|lagart|joaninha|borboleta|camelo|dromed|caranguejo|\bveados?\b|\bcervos?\b|golfinho|tubar[ãa]o|tubar[õo]es|elefante|\bsapos?\b|girafa|\bcabras?\b|\bporcos?\b|coruja|\barara|papagaio|pinguim|pinguins|\bursos?\b|rinoceronte|ovelha|\bcobras?\b|aranha|estrela-?do-?mar|jabuti|tartaruga|\blobos?\b|\ble[ãa]o|\ble[õo]es|leoa|on[çc]a|raposa|\bratos?\b|crocodilo|jacar[ée]|baleia|\borcas?\b|arraia|\braia|[áa]gua-?viva|abelha|escorpi|pav[ãa]o|corvo|morcego|\bdogs?\b|\bcats?\b|\bhorse|\banimals?\b)/i,
  },
  modular: {
    label: 'peças modulares, casa, cidade e kits prontos',
    tools: ['add_module', 'snap_to', 'build_house', 'build_layout', 'find_part', 'add_part'],
    test: /(\bcas(?:a|as|inha|ar[ãa]o)\b|sobrado|pr[ée]dio|edif[íi]cio|apartamento|arquitetura|planta baixa|\bcidade|\bvilas?\b|bairro|quarteir|\bruas?\b|estrada|castelo|muralha|\btorres?\b|masmorra|labirinto|\bfases?\b|cen[áa]rio|\bmapas?\b|\bsala\b|quarto|cozinha|banheiro|escrit[óo]rio|\blojas?\b|restaurante|garagem|fazenda|halloween|cemit[ée]rio|m[óo]dul|\bpe[çc]as?\b|\bkits?\b|\bparedes?\b|telhado|escada|\bportas?\b|port[ãa]o|janela|colunas?\b|cerca|sacada|varanda|m[óo]ve(?:l|is)\b|cadeira|\bmesas?\b|sof[áa]|\bcamas?\b|estante|arm[áa]rio|bancada|c[ôo]moda|poltrona|engrenage|parafuso|\bporcas?\b|\btubo|\bcanos?\b|\bmolas?\b|corrente|esteira|f[áa]brica|ind[úu]stria|industrial|m[áa]quina|\bmotor|pist[ãa]o|treli[çc]a|andaime|cont[êe]iner|container|caixote|barril|palete|\bpainel|antena|h[ée]lice|\basas?\b|\brodas?\b|\btrilhos?\b|\btrem\b|tanque|\bsilo|sci-?fi|espacial|\bhouse\b|\bbuilding|\bcity\b|\bcastle|dungeon|furniture|\bgears?\b|modular)/i,
  },
  motion: {
    label: 'animação e física',
    tools: [
      'keyframe_object',
      'set_frame',
      'control_playback',
      'add_rigid_body',
      'bake_physics',
    ],
    test: /(anima[çcrdn]|animate|animation|keyframe|f[íi]sica|physics|simul|corpo\s*r[íi]gido|\bcair\b|\bcai[ar]?\b|\bcaindo\b|\bqueda\b|quica|derrub|desab|colis|gravidade|moviment[oe]|\bgirando\b|\babrindo\b|\bfechando\b|balan[çc]ando|\bframes?\b|linha do tempo|timeline|travelling|\bplay\b|reproduz|repordu)/i,
  },
  voice: {
    label: 'voz e áudio',
    tools: ['generate_voice', 'list_voices', 'add_audio', 'lip_sync', 'lip_sync_face'],
    test: /(\bvoz\b|\bvozes\b|\bfal(?:a|as|ar|ando|e|em)\b|narra[çcrd]|narrador|dubl|[áa]udio|\bsom\b|\bdiz(?:er|endo)?\b|sotaque|\bvoice\b|\bspeech\b|\btts\b)/i,
  },
  photo: {
    label: 'foto vira malha',
    tools: ['generate_mesh', 'analyze_mesh', 'refine_mesh'],
    test: /(\bfotos?\b|\bimage(?:m|ns)\b|refer[êe]ncia|hunyuan|comfyui|\b3d da\b|higiene|malha suja|limp\w* a malha|v[ée]rtices? duplicad)/i,
  },
}

const PACK_OF = new Map()
for (const [pack, { tools }] of Object.entries(PACKS)) {
  for (const tool of tools) PACK_OF.set(tool, [...(PACK_OF.get(tool) || []), pack])
}

// "não mexa no rosto" ativa o pacote do mesmo jeito: sobrar tool custa tokens, faltar custa
// o pedido.
function packsForText(text) {
  const value = String(text || '')
  return Object.keys(PACKS).filter((name) => PACKS[name].test.test(value))
}

// A cena também pede: reabrir uma sessão com personagem riggado não traz a palavra
// "personagem" no próximo pedido ("levanta mais o esquerdo").
function packsForScene(data) {
  const packs = new Set()
  if (!data) return packs
  if ((data.armatures || []).length) packs.add('people')
  for (const obj of data.objects || []) {
    if (obj.armature || obj.shape_keys || obj.shape_key_action) packs.add('people')
    if (obj.action || obj.rigid_body) packs.add('motion')
  }
  const audio = data.audio
  if (Array.isArray(audio) ? audio.length : audio && (audio.strips || []).length) packs.add('voice')
  return packs
}

function toolActive(name, active) {
  const packs = PACK_OF.get(name)
  return !packs || packs.some((pack) => active.has(pack))
}

function dormantPacks(active, availableNames) {
  const available = new Set(availableNames)
  return Object.keys(PACKS).filter(
    (name) => !active.has(name) && PACKS[name].tools.some((tool) => available.has(tool))
  )
}

module.exports = { PACKS, PACK_OF, packsForText, packsForScene, toolActive, dormantPacks }
