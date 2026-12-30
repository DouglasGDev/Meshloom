const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { Projects, cleanName } = require('../electron/projects.cjs')

function setup(t) {
  const state = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-projetos-'))
  t.after(() => fs.rmSync(state, { recursive: true, force: true }))
  return { root: path.join(state, 'projetos'), legacyScene: path.join(state, 'session.blend') }
}

test('a cena de antes vira o primeiro projeto, com a conversa, e o arquivo antigo fica', (t) => {
  const { root, legacyScene } = setup(t)
  fs.writeFileSync(legacyScene, 'cena antiga')
  const projects = new Projects(root)
  const first = projects.boot({ legacyScene, sessionId: 'ses_antiga' })
  assert.equal(first.name, 'Meu projeto')
  assert.equal(projects.get().sessionId, 'ses_antiga')
  assert.equal(fs.readFileSync(projects.scenePath(), 'utf8'), 'cena antiga')
  assert.equal(fs.readFileSync(legacyScene, 'utf8'), 'cena antiga')

  fs.writeFileSync(projects.scenePath(), 'trabalho novo')
  const again = new Projects(root)
  assert.equal(again.boot({ legacyScene, sessionId: 'outra' }).id, first.id)
  assert.equal(fs.readFileSync(again.scenePath(), 'utf8'), 'trabalho novo')
  assert.equal(again.list().length, 1)
})

test('se a cópia da cena antiga falha, não sobra projeto vazio no lugar dela', (t) => {
  const { root, legacyScene } = setup(t)
  fs.mkdirSync(legacyScene) // pasta não se copia como arquivo
  assert.throws(() => new Projects(root).boot({ legacyScene }))
  assert.deepEqual(new Projects(root).list(), [])
})

test('quem chega agora começa num projeto vazio; o ativo sobrevive a reabrir', (t) => {
  const { root, legacyScene } = setup(t)
  const projects = new Projects(root)
  assert.equal(projects.boot({ legacyScene }).name, 'Projeto 1')
  const second = projects.create('')
  assert.equal(second.name, 'Projeto 2')
  projects.activate(second.id)
  const again = new Projects(root)
  assert.equal(again.boot({ legacyScene }).id, second.id)
  fs.rmSync(again.dir(second.id), { recursive: true })
  assert.equal(new Projects(root).boot({ legacyScene }).name, 'Projeto 1')
})

test('lista do mais recente para o mais antigo e ignora pasta estranha', (t) => {
  const { root } = setup(t)
  const projects = new Projects(root)
  const [a, b] = [projects.create('A'), projects.create('B')]
  fs.mkdirSync(path.join(root, 'outra-coisa'))
  fs.mkdirSync(path.join(root, 'prj_000000000000'))
  for (const [id, year] of [[a.id, 2041], [b.id, 2040]]) {
    fs.writeFileSync(projects.scenePath(id), 'x')
    fs.utimesSync(projects.scenePath(id), new Date(year, 1), new Date(year, 1))
  }
  assert.deepEqual(projects.list().map((project) => project.name), ['A', 'B'])
})

test('nome é limpo, renomear não perde a conversa e id de fora é recusado', (t) => {
  const { root } = setup(t)
  const projects = new Projects(root)
  const { id } = projects.create('  Casa \n da   praia ', { sessionId: 'ses_1' })
  assert.equal(projects.get(id).name, 'Casa da praia')
  assert.equal(projects.rename(id, 'Sítio').sessionId, 'ses_1')
  assert.throws(() => projects.rename(id, '   '), /nome/)
  assert.equal(cleanName('x'.repeat(200)).length, 60)
  for (const bad of ['../fora', '', null, 'prj_xyz', 'prj_000000000000/..']) {
    assert.equal(projects.get(bad), null)
    assert.throws(() => projects.dir(bad))
  }
  fs.writeFileSync(projects.scenePath(id), 'cena')
  fs.writeFileSync(path.join(projects.dir(id), 'projeto.json'), 'lixo')
  assert.equal(projects.list()[0].name, 'Sem nome')
})

test('a tela diz quando o projeto mudou e guarda o nome novo', async () => {
  const { fmtWhen } = await import('../src/lib/format.js')
  const now = new Date(2026, 11, 30, 9, 0).getTime()
  assert.match(fmtWhen(new Date(2026, 11, 30, 8, 5).getTime(), now), /^Hoje, 08:05/)
  assert.equal(fmtWhen(new Date(2026, 11, 29, 23, 59).getTime(), now), 'Ontem')
  assert.equal(fmtWhen(new Date(2026, 10, 2).getTime(), now), '02/11/2026')
  const { applyEvent, restoreState } = await import('../src/state.js')
  const state = restoreState({ project: { id: 'a', name: 'Casa' } })
  assert.equal(applyEvent(state, { type: 'project.updated', ts: 1, data: { id: 'a', name: 'Sítio' } }).project.name, 'Sítio')
})
