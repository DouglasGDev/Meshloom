const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const os = require('node:os')
const schemas = require('../electron/toolschemas.cjs')

const load = () => import('../src/lib/plain.js')

function everyTool() {
  const names = new Set()
  const walk = (value) => {
    if (Array.isArray(value)) value.forEach(walk)
    else if (value && value.type === 'function' && value.function && value.function.name) names.add(value.function.name)
  }
  Object.values(schemas).forEach(walk)
  return names
}

test('toda ação da IA tem nome em português comum', async () => {
  const { TOOL_LABELS } = await load()
  const tools = everyTool()
  assert.ok(tools.size > 60, `só ${tools.size}`)
  assert.deepEqual([...tools].filter((name) => !TOOL_LABELS[name]), [])
  for (const label of Object.values(TOOL_LABELS)) assert.doesNotMatch(label, /_|\b(tool|mesh|frame|viewport|rig|script)\b/i)
})

test('nome interno vira nome de gente, também no meio da frase', async () => {
  const { plainName, plainText } = await load()
  assert.equal(plainName('SN_CaixaDois'), 'Caixa Dois')
  assert.equal(plainName('SN_Mat_MadeiraClara'), 'Madeira Clara')
  assert.equal(plainName('SN_Pé_Mesa'), 'Pé Mesa')
  assert.equal(plainName('SN_Mat_Plastico_Preto_17181A'), 'Plastico Preto')
  assert.equal(plainName('SN_Mat_17181A'), '17181A')
  assert.equal(plainName('SN_Peca_ABCDEF'), 'Peca ABCDEF')
  assert.equal(plainName('Cubo'), 'Cubo')
  assert.equal(plainText('Apoiei `SN_Abajur` em SN_Mesa_Lateral.'), 'Apoiei Abajur em Mesa Lateral.')
})

test('o alvo da ação é só o nome, sem coordenada', async () => {
  const { toolTarget } = await load()
  assert.equal(toolTarget({ name: 'SN_CaixaUm', location_m: [1, 2, 3] }), 'Caixa Um')
  assert.equal(toolTarget({ objects: ['SN_A1', 'SN_B1', 'SN_C1', 'SN_D1'] }), 'A1, B1, C1 e mais 1')
  assert.equal(toolTarget({ query: 'madeira clara' }), 'madeira clara')
  assert.equal(toolTarget({ frame: 1 }), '')
  assert.equal(toolTarget(null), '')
})

test('só bastidor some do modo simples', async () => {
  const { TOOL_LABELS, isBackstage } = await load()
  assert.deepEqual(Object.keys(TOOL_LABELS).filter(isBackstage), ['scene_digest', 'update_plan'])
})

test('modelo aparece sem o caminho e diz quando é grátis', async () => {
  const { modelLabel } = await load()
  assert.equal(modelLabel('opencode/deepseek-v4.1-flash-free'), 'deepseek-v4.1-flash (grátis)')
  assert.equal(modelLabel('qwen/qwen3-coder:free'), 'qwen3-coder (grátis)')
  assert.equal(modelLabel('claude-opus-5-6'), 'claude-opus-5-6')
  assert.equal(modelLabel(''), '')
})

test('medida aparece com unidade', async () => {
  const { fmtSize } = await import('../src/lib/format.js')
  assert.equal(fmtSize([0.5, 1, 0.304]), '0,5 × 1 × 0,3 m')
  assert.equal(fmtSize(null), '—')
})

test('modo avançado começa desligado e fica salvo', (t) => {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-config-'))
  t.after(() => fs.rmSync(home, { recursive: true, force: true }))
  const { execFileSync } = require('node:child_process')
  const script = `const c=require(${JSON.stringify(path.resolve(__dirname, '../electron/config.cjs'))});
    const before=c.publicConfig(c.loadConfig()).advanced;const saved=c.saveConfig({advanced:true});
    c.saveConfig({temperature:0.2});console.log(JSON.stringify([before,saved.ok,c.publicConfig(c.loadConfig()).advanced]))`
  const out = execFileSync(process.execPath, ['-e', script], { env: { ...process.env, USERPROFILE: home, HOME: home }, encoding: 'utf8' })
  assert.deepEqual(JSON.parse(out), [false, true, true])
})
