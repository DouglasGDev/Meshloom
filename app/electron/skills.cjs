// Habilidades: app/skills/<nome>/SKILL.md no formato aberto de Agent Skills. Cada uma é método
// mais receita testada (blender/tests/test_skills.py executa todas). Criar uma pasta basta para
// ela existir; a que combina com o pedido entra sozinha e o modelo abre as outras com use_skill.
const fs = require('node:fs')
const path = require('node:path')
const { PACK_OF } = require('./toolpacks.cjs')

const SKILLS_DIR = path.join(__dirname, '..', 'skills')
const FALLBACK = 'modelar-forma'
const AUTO_LIMIT = 2

function plain(text) {
  return String(text || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
}

function parseSkill(text) {
  const match = /^---\r?\n([\s\S]*?)\r?\n---\r?\n([\s\S]*)$/.exec(String(text || ''))
  if (!match) return null
  const field = (name) => {
    const line = new RegExp(`^\\s*${name}:\\s*(.+?)\\s*$`, 'm').exec(match[1])
    return line ? line[1].replace(/^"(.*)"$/, '$1') : ''
  }
  const name = field('name')
  if (!name || !field('description')) return null
  const body = match[2].replace(/\r\n/g, '\n').trim()
  // O pacote de tools que a receita usa acorda junto (toolpacks.cjs).
  const packs = new Set()
  for (const [tool, owners] of PACK_OF) if (new RegExp(`\\b${tool}\\b`).test(body)) packs.add(owners[0])
  const triggers = field('gatilhos')
    .split(',')
    .map((item) => plain(item).trim())
    .filter(Boolean)
  return { name, description: field('description'), triggers, packs: [...packs], body }
}

let cache = null
function loadSkills(dir = SKILLS_DIR) {
  if (cache && dir === SKILLS_DIR) return cache
  let names = []
  try {
    names = fs.readdirSync(dir).sort()
  } catch {}
  const skills = []
  for (const name of names) {
    const file = path.join(dir, name, 'SKILL.md')
    if (!fs.existsSync(file)) continue
    const skill = parseSkill(fs.readFileSync(file, 'utf8'))
    if (skill && skill.name === name) skills.push(skill)
  }
  if (dir === SKILLS_DIR) cache = skills
  return skills
}

// Palavra inteira, com o plural do português: "vaso" pega "vasos", "bola" não pega "bolacha".
function hits(text, trigger) {
  const words = trigger.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return new RegExp(`(^|[^a-z0-9])${words}(s|es)?($|[^a-z0-9])`).test(text)
}

// Animar vem primeiro: "anime a porta" é dobradiça antes de ser modelagem. O método geral só
// entra quando nada mais específico serve.
function skillsForText(text, skills = loadSkills()) {
  const value = plain(text)
  const scored = skills
    .map((skill) => {
      const found = skill.triggers.filter((trigger) => hits(value, trigger))
      return { skill, score: found.length, first: Math.min(...found.map((trigger) => value.indexOf(trigger))) }
    })
    .filter((item) => item.score)
  const special = scored.filter((item) => item.skill.name !== FALLBACK)
  const motion = special.filter((item) => item.skill.name.startsWith('animar-'))
  // "anime uma pessoa andando": a caminhada já basta, o genérico só repetiria.
  const moves = motion.length > 1 ? motion.filter((item) => item.skill.name !== 'animar-objeto') : motion
  const rest = special.filter((item) => !item.skill.name.startsWith('animar-'))
  const order = (list) => list.sort((a, b) => b.score - a.score || a.first - b.first) // empate: o assunto vem primeiro na frase
  const picked = [...order(moves).slice(0, 1), ...order(rest), ...order(moves).slice(1)]
  return (picked.length ? picked : scored).slice(0, AUTO_LIMIT).map((item) => item.skill)
}

function skillIndex(prefix = '') {
  const skills = loadSkills()
  if (!skills.length) return ''
  return (
    `HABILIDADES\n- Cada habilidade traz medidas, método e uma receita já testada no Blender. ` +
    `Antes de modelar, iluminar ou animar, leia a que combina com o pedido com ${prefix}use_skill {"name":"..."} ` +
    'e siga a receita, trocando medidas, nomes e cores pelo que foi pedido. Pedido com modelo e movimento usa as duas. ' +
    'Não releia uma habilidade que já está na conversa. Bloco tools: cada linha é uma tool e seus argumentos. ' +
    'Bloco python: mande inteiro para python_exec, mudando só os nomes e números.\n' +
    skills.map((skill) => `- ${skill.name}: ${skill.description}`).join('\n')
  )
}

function shortSkillIndex() {
  const names = loadSkills().map((skill) => skill.name)
  return (
    'HABILIDADES\n- Receitas já testadas no Blender. Leia a que combina com use_skill {"name":"..."} e siga, trocando medidas, nomes e cores: ' +
    names.join(', ') +
    '. A que já está na conversa não se relê. Bloco tools: cada linha é uma tool com os argumentos.'
  )
}

function runSkillTool(args) {
  const name = String((args && args.name) || '').trim()
  const skill = loadSkills().find((item) => item.name === name)
  if (!skill) {
    return {
      ok: false,
      error: {
        code: 'NOT_FOUND',
        message: `Habilidade desconhecida: ${name || '(vazio)'}.`,
        hint: 'Use uma destas: ' + loadSkills().map((item) => item.name).join(', ') + '.',
      },
    }
  }
  return {
    ok: true,
    summary: `Habilidade ${skill.name} aberta. Siga o método. A receita ensina o jeito, não o desenho: mude silhueta, proporção, cores e detalhes conforme o pedido, e invente quando ele não disser; dois pedidos iguais não devem dar a mesma peça.`,
    data: { skill: skill.name, guide: skill.body },
  }
}

function skillPacks(name) {
  const skill = loadSkills().find((item) => item.name === name)
  return skill ? skill.packs : []
}

module.exports = { SKILLS_DIR, hits, loadSkills, parseSkill, runSkillTool, shortSkillIndex, skillIndex, skillPacks, skillsForText }
