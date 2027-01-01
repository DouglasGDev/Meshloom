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
    label: 'peças modulares, móveis, máquinas e natureza',
    tools: ['add_module', 'edit_module', 'snap_to'],
    test: /(sem[áa]foro|farol de tr[âa]nsito|\bplacas?\b|cal[çc]ada|rotat[óo]ria|\bpontes?\b|t[úu]ne(?:l|is)\b|passarela|\bcones?\b|\bpostes?\b|\bvasos?\b|\bfolhas?\b|folhagem|\bgalhos?\b|trepadeira|\bhera\b|\bhorta|cogumelo|\bcactos?\b|samambaia|bambu|\bcoral|\balgas?\b|letreiro|\bneon\b|elevador|\bforro|divis[óo]ria|biombo|pergolado|marquise|claraboia|calha\b|caixa.?d.?[áa]gua|ar.?condicionado|\brampas?\b|escada rolante|\bgrua|[áa]rvore|floresta|\bmatas?\b|bosque|jardim|jardins|arbusto|\bmoitas?\b|\bflor(?:es)?\b|girassol|tulipa|\bgrama|gramado|capim|\bplantas?\b|\bpedras?\b|\brochas?\b|montanha|\bmorros?\b|colina|\bdunas?\b|deserto|vulc[ãa]o|terreno|paisagem|\bpraias?\b|\blagos?\b|\blagoa|coqueiro|palmeira|pinheiro|natureza|\btree|forest|landscape|\bcas(?:a|as|inha|ar[ãa]o)\b|sobrado|pr[ée]dio|edif[íi]cio|apartamento|arquitetura|planta baixa|\bcidade|\bvilas?\b|bairro|quarteir|\bruas?\b|estrada|castelo|muralha|\btorres?\b|masmorra|labirinto|\bfases?\b|cen[áa]rio|\bmapas?\b|\bsala\b|quarto|cozinha|banheiro|escrit[óo]rio|\blojas?\b|restaurante|garagem|fazenda|halloween|cemit[ée]rio|m[óo]dul|\bpe[çc]as?\b|\bkits?\b|\bparedes?\b|telhado|escada|\bportas?\b|port[ãa]o|janela|colunas?\b|cerca|sacada|varanda|m[óo]ve(?:l|is)\b|cadeira|\bmesas?\b|sof[áa]|\bcamas?\b|estante|arm[áa]rio|bancada|c[ôo]moda|poltrona|engrenage|parafuso|\bporcas?\b|\btubo|\bcanos?\b|\bmolas?\b|corrente|esteira|f[áa]brica|ind[úu]stria|industrial|m[áa]quina|\bmotor|pist[ãa]o|treli[çc]a|andaime|cont[êe]iner|container|caixote|barril|palete|\bpainel|antena|h[ée]lice|\basas?\b|\brodas?\b|\btrilhos?\b|\btrem\b|tanque|\bsilo|sci-?fi|espacial|\bhouse\b|\bbuilding|\bcity\b|\bcastle|dungeon|furniture|\bgears?\b|modular)/i,
  },
  buildings: {
    label: 'prédio pronto, casa pela planta, cidade e cenário pelo mapa',
    tools: ['add_building', 'edit_building', 'build_house', 'edit_house', 'build_layout', 'make_version', 'add_module', 'edit_module', 'snap_to'],
    test: /(\bfachada|arranha-?c[ée]u|\bhot[ée](?:l|is)\b|hospital|\bescolas?\b|\bigreja|shopping|galp[ãa]o|galp[õo]es|celeiro|estufa|posto de gasolina|bombeiros|\bobras?\b|\blojas?\b|\bskyscraper|\btower\b|componentes?\b|picota|\bcas(?:a|as|inha|ar[ãa]o)\b|sobrado|pr[ée]dio|edif[íi]cio|apartamento|arquitetura|planta baixa|\bcidade|\bvilas?\b|bairro|quarteir|\bruas\b|estradas\b|castelo|muralha|masmorra|labirinto|\bfases?\b|cen[áa]rio|\bmapas?\b|\bquartos\b|fazenda|floresta|bosque|estacionamento|f[áa]brica|\bhouse\b|\bbuilding|\bcity\b|\bcastle|dungeon)/i,
  },
  monsters: {
    label: 'monstros de qualquer tipo',
    tools: ['add_monster', 'edit_monster', 'animate_monster', 'wear_item', 'add_module', 'edit_module', 'make_version'],
    test: /(monstr|criatura|\bdrag(?:[ãa]o|[õo]es)\b|drag[ãa]ozinho|serpe\b|wyvern|\bhidra|c[ée]rbero|\bgrifo|\bogros?\b|\btrolls?\b|goblin|duende|ciclope|minotauro|dem[ôo]nio|diab|capeta|g[áa]rgula|lobisomem|\byeti\b|p[ée]-?grande|zumbi|zombie|morto-?vivo|esqueleto|caveira|\bgolem|\bslimes?\b|gosma|fantasma|assombra|alien[ií]gena|\baliens?\b|extraterrestre|\bets?\b|kraken|tent[áa]culo|cthulhu|basilisco|\bnaga\b|quimera|abomina[çc]|aberra[çc]|muta(?:nte|[çc])|vampir|m[úu]mia|espantalho|planta carn[ií]vora|beholder|besta\b|\bfera\b|kaiju|godzilla|dinossauro|tiranossauro|aranha gigante|\bboss\b|chef[ãa]o|monster|dragon|demon|ghost|skeleton|creature)/i,
  },
  wear: {
    label: 'roupa, acessório e armadura',
    tools: ['wear_item', 'edit_human', 'add_module', 'edit_module'],
    test: /(\broupas?\b|\bvest(?:e|ir|ido|idos|indo|imenta)\b|camis(?:a|eta)|\bblusa|moletom|jaqueta|\bcal[çc]as?\b|\bsaias?\b|\bshorts?\b|sapato|\bt[êe]nis\b|\bbotas\b|\bbota (?:de|preta|marrom)\b|\bluvas?\b|\bmeias?\b|chap[ée]u|\bbon[ée]s?\b|\bgorro|cartola|capacete|\bcoroa|[óo]culos|m[áa]scara|cachecol|gravata|\bcolar\b|mochila|\bbolsas?\b|\bcintos?\b|\bcapas?\b|rel[óo]gio|armadura|\belmo\b|\bescudos?\b|\bespadas?\b|katana|machado|\bmartelo|\blan[çc]as?\b|cajado|varinha|\barco e flecha|cavaleiro|guerreir|samurai|viking|\bbrux[oa]s?\b|\bmagos?\b|uniforme|fantasiad|clothes|outfit|\bhat\b|helmet|armor|sword|shield|knight|wizard)/i,
  },
  kits: {
    label: 'peças prontas em desenho de jogo',
    tools: ['find_part', 'add_part'],
    test: /(\bkits?\b|desenho de jogo|para (?:um |o )?jogo|\bfases?\b|masmorra|calabou[çc]o|halloween|cemit[ée]rio|restaurante|hamb[úu]rguer|comida|tesouro|\bba[úu]\b|esqueleto|vila medieval|\bcidade|base espacial|dungeon|\bgames?\b)/i,
  },
  vehicles: {
    label: 'carros, caminhões, ônibus e motos',
    tools: ['add_vehicle', 'edit_vehicle', 'drive_vehicle'],
    test: /(\bcarr(?:o|os|inho|inhos|[ãa]o)\b|autom[óo]ve|ve[íi]culo|\bsed[ãa]\b|\bsedan\b|\bhatch\b|\bsuvs?\b|picape|pickup|caminhonete|caminh[ãa]o|caminh[õo]es|carreta|[ôo]nibus|\bvans?\b|furg[ãa]o|\bjipes?\b|\bjeep\b|\bt[áa]xis?\b|viatura|ambul[âa]ncia|\bmotos?\b|motoc|motoqueir|motociclet|scooter|lambreta|vespa\b|\bcars?\b|\btruck|\bbus\b|motorcycle|vehicle|estacionamento|garagem|tr[âa]nsito|\bcorrida de)/i,
  },
  sound: {
    label: 'sons da cena',
    tools: ['find_sound', 'add_sound', 'edit_sound', 'add_motion_sound'],
    test: /(\bsom\b|\bsons\b|sonor|sonoplast|barulho|ru[íi]do|[áa]udio|efeitos? sonoro|buzina|\bronco|\blatid|\bmiad|\bpassos\b|\btrovão|trov[õo]es|\bvolume\b|\bmudo\b|sound|\bsfx\b)/i,
  },
  internet: {
    label: 'texturas e modelos prontos da internet',
    tools: ['find_texture', 'download_texture', 'web_search', 'web_fetch', 'find_model', 'download_model', 'uv_unwrap'],
    test: /(internet|pesquis|\bbusque|\bbuscar|\bprocur|\bbaix(?:e|ar|a)\b|textura|poly ?haven|\bsites?\b|\blinks?\b|https?:|realista|realismo|fotorreal|\bmarca\b|texture|download|realistic)/i,
  },
  output: {
    label: 'low poly e vídeo',
    tools: ['make_low_poly', 'orbit_camera', 'export_video'],
    test: /(low.?poly|poucos? pol[íi]gonos?|facetad|c[âa]mera (?:em volta|girando|orbit|que gira)|[óo]rbita|orbitando|turntable|v[íi]deos?\b|\bmp4\b|\bfilme|\bclipe\b|\btrailer|para (?:um |o )?jogo|\bgames?\b|unity|unreal|godot|roblox)/i,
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
    test: /(\bvoz\b|\bvozes\b|\bfal(?:a|as|ar|ando|e|em)\b|narra[çcrd]|narrador|dubl|[áa]udio|\bdiz(?:er|endo)?\b|sotaque|\bvoice\b|\bspeech\b|\btts\b)/i,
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

// Manual curto para janela pequena: a primeira frase diz o que a tool faz, o resto o erro ensina.
const LONG_MANUALS = new Set(['add_module', 'add_vehicle', 'add_building', 'add_monster', 'wear_item', 'build_house', 'build_layout', 'add_shape'])

function clip(text, limit) {
  const value = String(text || '')
  if (value.length <= limit) return value
  const cut = value.slice(0, limit)
  const stop = Math.max(cut.lastIndexOf('. '), cut.lastIndexOf('; '), cut.lastIndexOf(': '))
  return stop > limit * 0.5 ? cut.slice(0, stop + 1) : cut.slice(0, cut.lastIndexOf(' '))
}

function slimSchema(node, limit) {
  if (Array.isArray(node)) return node.map((item) => slimSchema(item, limit))
  if (!node || typeof node !== 'object') return node
  const out = {}
  for (const [key, value] of Object.entries(node)) {
    if (key === 'enum' && limit <= 80 && value.length > 100) {
      out[key] = value.filter((item) => !String(item).startsWith('monstro_'))
      continue
    }
    out[key] = key === 'description' && typeof value === 'string' ? clip(value, limit) : slimSchema(value, limit)
  }
  return out
}

// O catálogo de peças passa de 140 linhas: na janela pequena fica o nome com os estilos; a medida
// padrão já vem certa, e as peças de monstro são do add_monster.
function slimCatalog(description) {
  const at = description.indexOf('padrão em m): ')
  if (at < 0) return description
  const items = description
    .slice(at + 14)
    .split(/\. (?=[a-z_]+ \()/)
    .filter((item) => !item.startsWith('monstro_'))
    .map((item) => item.replace(/ \((?:([^;()]*); )?[\d.×]+\): [\s\S]*$/, (_all, styles) => (styles ? ` (${styles})` : '')))
  // A regra de quando usar já está no prompt.
  const head = description.slice(0, at).replace(/Primeira escolha[^.]*\. /, '').replace('(estilos; L×P×A ', '(estilos; ')
  return head + 'padrão em m): ' + items.join(', ')
}

const slimmed = new WeakMap()
function slimTool(tool) {
  if (!slimmed.has(tool)) {
    const { name, description, parameters } = tool.function
    const long = LONG_MANUALS.has(name)
    slimmed.set(tool, {
      ...tool,
      function: { name, description: long ? slimCatalog(description) : clip(description, 230), parameters: slimSchema(parameters, name === 'add_module' ? 80 : long ? 400 : 80) },
    })
  }
  return slimmed.get(tool)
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
    if (obj.module === 'veiculo' || obj.module === 'peca_de_veiculo') packs.add('vehicles')
    else if (String(obj.module || '').startsWith('monstro_')) packs.add('monsters')
    else if (['fachada', 'estrutura'].includes(obj.module)) packs.add('buildings')
    else if (obj.module) packs.add('modular')
  }
  const audio = data.audio
  if (Array.isArray(audio) ? audio.length : audio && (audio.strips || []).length) packs.add('voice').add('sound')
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

module.exports = { PACKS, PACK_OF, slimTool, packsForText, packsForScene, toolActive, dormantPacks }
