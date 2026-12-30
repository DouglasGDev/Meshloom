// Projetos: uma pasta para cada, com a cena, a capa e o nome. A conversa fica no event log,
// e o projeto guarda qual é a dele.
const crypto = require('node:crypto')
const fs = require('node:fs')
const path = require('node:path')

const ID = /^prj_[a-f0-9]{12}$/
const MAX_NAME = 60

function cleanName(value) {
  return String(value ?? '')
    .replace(/[\u0000-\u001f\u007f]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, MAX_NAME)
    .trim()
}

function readJson(file) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'))
  } catch {
    return null
  }
}

function writeJson(file, data) {
  fs.mkdirSync(path.dirname(file), { recursive: true })
  const tmp = file + '.tmp'
  fs.writeFileSync(tmp, JSON.stringify(data, null, 2), 'utf8')
  fs.renameSync(tmp, file)
}

function modified(file) {
  try {
    return fs.statSync(file).mtimeMs
  } catch {
    return 0
  }
}

class Projects {
  constructor(root) {
    this.root = root
    this.activeId = ''
  }

  dir(id) {
    if (!ID.test(String(id))) throw new Error('Projeto inválido.')
    return path.join(this.root, id)
  }

  scenePath(id = this.activeId) {
    return path.join(this.dir(id), 'cena.blend')
  }

  coverPath(id = this.activeId) {
    return path.join(this.dir(id), 'capa.jpg')
  }

  get(id = this.activeId) {
    if (!ID.test(String(id))) return null
    // Ficha ilegível não pode esconder uma cena que existe.
    const data = readJson(path.join(this.dir(id), 'projeto.json')) || (modified(this.scenePath(id)) ? {} : null)
    if (!data) return null
    const createdAt = Number(data.createdAt) || 0
    return {
      id,
      name: cleanName(data.name) || 'Sem nome',
      sessionId: typeof data.sessionId === 'string' ? data.sessionId : '',
      createdAt,
      updatedAt: Math.max(createdAt, modified(this.scenePath(id))),
    }
  }

  list() {
    let entries = []
    try {
      entries = fs.readdirSync(this.root, { withFileTypes: true })
    } catch {
      // Primeira vez: a pasta ainda não existe.
    }
    return entries
      .filter((entry) => entry.isDirectory())
      .map((entry) => this.get(entry.name))
      .filter(Boolean)
      .sort((a, b) => b.updatedAt - a.updatedAt || a.id.localeCompare(b.id))
  }

  create(name, { sessionId = '' } = {}) {
    const id = 'prj_' + crypto.randomBytes(6).toString('hex')
    this.write({ id, name: cleanName(name) || this.nextName(), sessionId, createdAt: Date.now() })
    return this.get(id)
  }

  nextName() {
    const used = new Set(this.list().map((project) => project.name.toLowerCase()))
    let number = 1
    while (used.has(`projeto ${number}`)) number += 1
    return `Projeto ${number}`
  }

  write({ id, name, sessionId, createdAt }) {
    writeJson(path.join(this.dir(id), 'projeto.json'), { name, sessionId, createdAt })
  }

  update(id, patch) {
    const project = this.get(id)
    if (!project) throw new Error('Este projeto não existe mais.')
    this.write({ ...project, ...patch })
    return this.get(id)
  }

  rename(id, name) {
    const clean = cleanName(name)
    if (!clean) throw new Error('Dê um nome ao projeto.')
    return this.update(id, { name: clean })
  }

  activate(id) {
    if (!this.get(id)) throw new Error('Este projeto não existe mais.')
    writeJson(path.join(this.root, 'ativo.json'), { id })
    this.activeId = id
  }

  // Quem já usava o app tinha uma cena só. Ela vira o primeiro projeto, com a conversa; o
  // arquivo antigo é copiado, não movido, e fica de reserva.
  boot({ legacyScene, sessionId = '' }) {
    const saved = readJson(path.join(this.root, 'ativo.json'))
    let project = (saved && this.get(saved.id)) || this.list()[0]
    if (!project) {
      const old = Boolean(legacyScene && fs.existsSync(legacyScene))
      project = this.create(old ? 'Meu projeto' : '', { sessionId })
      if (old) {
        try {
          fs.copyFileSync(legacyScene, this.scenePath(project.id))
        } catch (error) {
          fs.rmSync(this.dir(project.id), { recursive: true, force: true })
          throw error
        }
      }
    }
    this.activate(project.id)
    return project
  }
}

module.exports = { Projects, cleanName }
