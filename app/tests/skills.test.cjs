const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { Agent } = require('../electron/agent.cjs')
const { SKILLS_DIR, loadSkills, runSkillTool, skillIndex, skillsForText } = require('../electron/skills.cjs')
const { TOOLS } = require('../electron/toolschemas.cjs')

const picked = (text) => skillsForText(text).map((skill) => skill.name)

test('toda pasta de habilidade carrega, segue o formato aberto e cabe na conversa', () => {
  const folders = fs.readdirSync(SKILLS_DIR)
  assert.deepEqual(loadSkills().map((skill) => skill.name), folders.sort())
  for (const skill of loadSkills()) {
    assert.match(skill.name, /^[a-z0-9]+(-[a-z0-9]+)*$/)
    assert.ok(skill.description.length <= 1024 && skill.triggers.length, skill.name)
    assert.ok(skill.body.length < 8500, `${skill.name}: ${skill.body.length} caracteres`)
  }
})

test('as receitas só chamam tools que existem, com argumentos do schema', () => {
  const schemas = new Map(TOOLS.map((tool) => [tool.function.name, tool.function.parameters]))
  for (const skill of loadSkills()) {
    for (const [, block] of skill.body.matchAll(/```tools\n([\s\S]*?)```/g)) {
      for (const line of block.trim().split('\n')) {
        const [, name, args] = /^(\w+) (\{.*\})$/.exec(line) || []
        const schema = schemas.get(name)
        assert.ok(schema, `${skill.name}: ${line.slice(0, 60)}`)
        const parsed = JSON.parse(args)
        for (const key of Object.keys(parsed)) assert.ok(schema.properties[key], `${skill.name}: ${name}.${key}`)
        for (const key of schema.required || []) assert.ok(key in parsed, `${skill.name}: ${name} sem ${key}`)
      }
    }
  }
})

test('o pedido escolhe a habilidade certa', () => {
  assert.deepEqual(picked('Modele uma caneca vermelha de 10 cm com alça'), ['louca-e-vidro'])
  assert.deepEqual(picked('faz duas cadeiras e uma mesa'), ['moveis'])
  assert.deepEqual(picked('anime a porta do armário abrindo'), ['animar-dobradica', 'moveis'])
  assert.deepEqual(picked('crie uma mulher andando'), ['animar-caminhada', 'personagem'])
  assert.deepEqual(picked('Anime uma bola quicando'), ['animar-objeto'])
  assert.deepEqual(picked('Modele um robô e anime ele acenando'), ['animar-gesto', 'robo'])
  assert.deepEqual(picked('modele um dragão'), ['monstro'])
  assert.deepEqual(picked('modele um troféu'), ['modelar-forma'])
  assert.deepEqual(picked('crie um hospital com letreiro'), ['predio'])
  assert.deepEqual(picked('um cruzamento com semáforo'), ['rua'])
  assert.deepEqual(picked('vista um cavaleiro com elmo e escudo'), ['roupa-e-equipamento'])
  assert.deepEqual(picked('salve o arquivo'), [])
  assert.deepEqual(picked('ele tem uma bolacha'), [])
})

test('use_skill devolve a receita em texto puro e recusa nome desconhecido', () => {
  assert.match(runSkillTool({ name: 'animar-loop' }).data.guide, /keyframe_object \{"object"/)
  const bad = runSkillTool({ name: '../segredo' })
  assert.equal(bad.error.code, 'NOT_FOUND')
  assert.match(bad.error.hint, /moveis/)
  assert.match(skillIndex('meshloom_'), /meshloom_use_skill/)
})

test('a habilidade do pedido entra sozinha, uma vez, e acorda as tools da receita', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-skills-'))
  try {
    const events = []
    const agent = new Agent({
      bridge: { connected: true, info: { rev: 1 } },
      getConfig: () => ({ provider: 'ollama', model: 'x' }),
      emit: (event) => events.push(event),
      session: { id: 't', dir },
    })
    agent.turnRequest = 'faça o ventilador rodando'
    const guides = await agent.openSkillsForTurn(['use_skill'])
    assert.equal(guides.length, 1)
    assert.match(guides[0], /# Loop sem emenda/)
    assert.ok(agent.packs.has('motion'), 'keyframe_object precisa acordar')
    assert.equal(agent.history.length, 2)
    assert.ok(events.some((event) => event.type === 'tool.result' && event.data.tool === 'use_skill' && event.data.ok))
    assert.equal((await agent.openSkillsForTurn(['use_skill'])).length, 0)
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})
