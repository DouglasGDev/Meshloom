const test = require('node:test')
const assert = require('node:assert/strict')
const { TOOLS } = require('../electron/toolschemas.cjs')
const { buildSystemPrompt } = require('../electron/prompt.cjs')
const { Agent, unknownToolHint } = require('../electron/agent.cjs')
const {
  PACKS,
  PACK_OF,
  dormantPacks,
  packsForScene,
  packsForText,
  slimTool,
  toolActive,
} = require('../electron/toolpacks.cjs')

const names = TOOLS.map((tool) => tool.function.name)
const MODELING = ['add_shape', 'boolean_op', 'edit_faces', 'duplicate_object', 'export_model']

function promptFor(packs) {
  const active = new Set(packs)
  const tools = names.filter((name) => toolActive(name, active))
  return {
    tools,
    system: buildSystemPrompt({ config: {}, tools, dormant: dormantPacks(active, names) }),
  }
}

test('as tools de modelagem estão no catálogo uma vez e sempre ativas', () => {
  assert.equal(new Set(names).size, names.length)
  for (const name of MODELING) {
    assert.ok(names.includes(name), name)
    assert.ok(!PACK_OF.has(name), `${name} não pode dormir`)
  }
})

test('os pedidos reais do histórico acordam só o que precisam', () => {
  assert.deepEqual(packsForText('Construa uma cadeira de jantar simples com assento, pernas e encosto.'), ['modular'])
  for (const text of ['faz uma casa com 2 quartos', 'monta uma cidade', 'um castelo medieval', 'engrenagens girando', 'uma fase de jogo'])
    assert.ok(packsForText(text).includes('modular'), text)
  for (const text of ['uma caneca azul', 'mova o cubo', 'faz uma maçã', 'um robô simpático']) assert.ok(!packsForText(text).includes('modular'), text)
  assert.deepEqual(packsForText('faca uma lixeira disso aquelas latas de lixo metalicas'), [])
  assert.deepEqual(packsForText('Mova o cubo 10 cm para a direita'), [])
  assert.deepEqual(packsForText('faz um rosto entao, é possivel?'), ['people'])
  assert.deepEqual(packsForText('PODE REPORDUZIR FISICA NISSO SO PRA GENTE VER'), ['motion'])
  assert.deepEqual(packsForText('PODE SIMULAR DENOVO?'), ['motion'])
  assert.deepEqual(packsForText('Modele a partir da imagem de referência.'), ['photo'])
  assert.ok(packsForText('faça o personagem falar bom dia').includes('voice'))
})

test('a cena acorda o pacote que o texto não cita', () => {
  assert.deepEqual([...packsForScene({ armatures: [{ name: 'SN_Rig' }], objects: [] })], ['people'])
  assert.deepEqual([...packsForScene({ objects: [{ name: 'SN_Bola', action: 'SN_Quique' }] })], ['motion'])
  assert.deepEqual([...packsForScene({ objects: [{ name: 'SN_Cadeira' }] })], [])
  assert.equal(packsForScene(null).size, 0)
})

test('o prompt do núcleo ensina modelagem e não mente sobre o que dorme', () => {
  const { tools, system } = promptFor([])
  assert.match(system, /MODELAGEM — FORMA DE VERDADE/)
  assert.match(system, /- add_shape: kind, name/)
  assert.match(system, /CAPACIDADES SOB DEMANDA[\s\S]*add_face/)
  assert.ok(!/não anunciou keyframe_object/.test(system), 'dormir não é faltar no addon')
  assert.ok(!tools.includes('add_face'))
  const full = promptFor(Object.keys(PACKS))
  assert.equal(full.tools.length, names.length)
  assert.ok(!/CAPACIDADES SOB DEMANDA/.test(full.system))
  const size = (p) =>
    p.system.length + JSON.stringify(TOOLS.filter((t) => p.tools.includes(t.function.name))).length
  assert.ok(size({ tools, system }) < size(full) * 0.6, `${size({ tools, system })} de ${size(full)}`)
})

test('gente e bicho acordam as ferramentas certas', () => {
  assert.deepEqual(packsForText('uma onça andando na floresta').includes('animals'), true)
  assert.deepEqual(packsForText('modele um tubarão').includes('animals'), true)
  assert.deepEqual(packsForText('uma cadeira de balanço com caneca'), ['modular'])
  const people = promptFor(['people'])
  assert.ok(people.tools.includes('add_human') && people.tools.includes('edit_human'))
  assert.match(people.system, /realista: add_human/)
})

test('veículo, som, natureza e low poly acordam as ferramentas certas', () => {
  const wakes = (text, pack) => assert.ok(packsForText(text).includes(pack), `${text}: ${packsForText(text)}`)
  for (const text of ['um carro esportivo vermelho', 'faz uma moto', 'um caminhão de lixo', 'uma viatura']) wakes(text, 'vehicles')
  for (const text of ['põe som de chuva', 'quero o barulho do motor', 'sonoriza os passos']) wakes(text, 'sound')
  for (const text of ['uma floresta de pinheiros', 'montanha com neve', 'um jardim florido']) wakes(text, 'modular')
  for (const text of ['deixa low poly', 'exporta um vídeo', 'personagem para jogo']) wakes(text, 'output')
  for (const text of ['um dragão vermelho', 'faz um zumbi', 'uma criatura bizarra', 'um slime verde']) wakes(text, 'monsters')
  for (const text of ['um hospital grande', 'prédio com fachada de vidro', 'separa em componentes', 'uma igreja']) wakes(text, 'buildings')
  for (const text of ['põe um chapéu nela', 'um cavaleiro de armadura', 'troca a roupa']) wakes(text, 'wear')
  for (const text of ['um semáforo', 'folhas caídas', 'trepadeira na parede', 'placa de rua']) wakes(text, 'modular')
  for (const text of ['uma caneca azul', 'mova o cubo']) assert.deepEqual(packsForText(text), [], text)
  assert.ok(packsForScene({ objects: [{ name: 'SN_Carro', module: 'veiculo' }] }).has('vehicles'))
  const { tools, system } = promptFor(['vehicles', 'sound'])
  assert.ok(tools.includes('add_vehicle') && tools.includes('add_motion_sound') && tools.includes('set_environment'))
  assert.match(system, /VEÍCULOS/)
  assert.match(system, /SONS/)
  // Uma cena cheia tem de caber folgada na janela de 32 mil tokens do modelo local (2,6 caracteres por token).
  const active = new Set(packsForText('Faz um carro preto na rua com duas arvores. Ele arranca. Bota som e luz de fim de tarde.'))
  const list = TOOLS.filter((t) => toolActive(t.function.name, active)).map(slimTool)
  const short = buildSystemPrompt({ compact: true, config: {}, tools: list.map((t) => t.function.name), dormant: dormantPacks(active, names) })
  assert.ok(!/PARÂMETROS DAS TOOLS/.test(short) && /HABILIDADES/.test(short) && /CENA, CÂMERA/.test(short))
  const size = short.length + JSON.stringify(list).length
  assert.ok(size < 64000, `${size} caracteres`)
  const catalog = slimTool(TOOLS.find((t) => t.function.name === 'add_module')).function.description
  assert.match(catalog, /semaforo \(coluna\/braco/)
  assert.match(catalog, /passarela/)
  assert.doesNotMatch(catalog, /monstro_/)
  assert.deepEqual(slimTool(TOOLS[0]).function.parameters.required, TOOLS[0].function.parameters.required)
})

test('reset devolve a sessão ao núcleo', () => {
  const agent = new Agent({ bridge: { info: { tools: names } }, emit() {}, getConfig: () => ({}), session: {} })
  agent.wakePacks(['people'])
  assert.ok(agent.activeTools().some((tool) => tool.function.name === 'add_face'))
  agent.reset({})
  assert.ok(!agent.activeTools().some((tool) => tool.function.name === 'add_face'))
  assert.ok(agent.getTools().some((tool) => tool.function.name === 'add_face'))
})

test('nome inventado de modelagem aponta para a tool certa', () => {
  assert.match(unknownToolHint('extrude_faces'), /Use edit_faces/)
  assert.match(unknownToolHint('create_lathe'), /Use add_shape/)
  assert.match(unknownToolHint('mirror_object'), /Use duplicate_object/)
  assert.match(unknownToolHint('boolean_cut'), /Use boolean_op/)
  assert.match(unknownToolHint('export_glb'), /Use export_model/)
})
