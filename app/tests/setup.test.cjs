const test = require('node:test')
const assert = require('node:assert/strict')
const crypto = require('node:crypto')
const fs = require('node:fs')
const http = require('node:http')
const os = require('node:os')
const path = require('node:path')

const home = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-setup-'))
process.env.MESHLOOM_PROGRAMS_DIR = path.join(home, 'programas')
const { checkSpace, download, installArchive, programPath } = require('../electron/programs.cjs')
const { isReady } = require('../electron/setup.cjs')
const { findBlender } = require('../electron/config.cjs')
const { findOpencode } = require('../electron/opencode.cjs')
const { run } = require('../electron/programs.cjs')

test.after(() => fs.rmSync(home, { recursive: true, force: true }))

async function serve(body, status = 200) {
  const server = http.createServer((_req, res) => {
    res.writeHead(status, { 'content-length': body.length })
    res.end(body)
  })
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
  return { url: `http://127.0.0.1:${server.address().port}/pacote`, close: () => server.close() }
}

const sha256 = (body) => crypto.createHash('sha256').update(body).digest('hex')

test('download só aceita o arquivo com o hash esperado e mostra o andamento', async () => {
  const body = crypto.randomBytes(3_000_000)
  const site = await serve(body)
  const file = path.join(home, 'a.bin')
  const lines = []
  await download({ url: site.url, hash: sha256(body) }, file, (line) => lines.push(line))
  assert.deepEqual(fs.readFileSync(file), body)
  assert.ok(lines.includes('baixando 100%'))
  await assert.rejects(download({ url: site.url, hash: '0'.repeat(64) }, file), /diferente do esperado/)
  site.close()
})

test('download explica site fora do ar e falta de conexão', async () => {
  const site = await serve(Buffer.from('x'), 503)
  await assert.rejects(download({ url: site.url, hash: '' }, path.join(home, 'b.bin')), /HTTP 503/)
  site.close()
  await assert.rejects(download({ url: 'http://127.0.0.1:9/x', hash: '' }, path.join(home, 'c.bin')), /Sem conexão|bad port/)
})

test('falta de espaço é avisada antes de baixar', () => {
  assert.throws(() => checkSpace(home, 1e9), /Falta espaço em disco/)
})

test('pacote ruim não estraga o programa que já estava instalado', { skip: process.platform !== 'win32' }, async () => {
  const source = path.join(home, 'origem')
  fs.mkdirSync(path.join(source, 'pasta-1.0'), { recursive: true })
  fs.writeFileSync(path.join(source, 'pasta-1.0', 'blender.exe'), 'versão boa')
  const tar = path.join(process.env.SystemRoot, 'System32', 'tar.exe')
  const zip = path.join(home, 'bom.zip')
  assert.equal((await run(tar, ['-a', '-cf', zip, '-C', source, 'pasta-1.0'])).code, 0)
  const good = fs.readFileSync(zip)
  const site = await serve(good)
  const spec = { url: site.url, hash: sha256(good), root: 'pasta-1.0', needGb: 0.001 }
  await installArchive('blender', spec, 'blender.exe', () => {})
  assert.equal(fs.readFileSync(programPath('blender', 'blender.exe'), 'utf8'), 'versão boa')
  await assert.rejects(installArchive('blender', { ...spec, root: 'outra' }, 'blender.exe', () => {}), /não tem blender\.exe/)
  assert.ok(fs.existsSync(programPath('blender', 'blender.exe')))
  assert.deepEqual(fs.readdirSync(process.env.MESHLOOM_PROGRAMS_DIR), ['blender'])
  site.close()
  const programFiles = process.env.ProgramFiles
  process.env.ProgramFiles = path.join(home, 'vazio')
  assert.equal(findBlender(), programPath('blender', 'blender.exe'))
  process.env.ProgramFiles = programFiles
})

test('o OpenCode baixado pelo Meshloom vem antes do que houver na máquina', () => {
  const name = process.platform === 'win32' ? 'opencode.exe' : 'opencode'
  const other = path.join(home, 'outro')
  for (const dir of [other, programPath('opencode')]) {
    fs.mkdirSync(dir, { recursive: true })
    fs.writeFileSync(path.join(dir, name), '')
  }
  assert.equal(findOpencode({ PATH: other }), programPath('opencode', name))
})

test('dá para modelar com Blender e OpenCode, mesmo sem a IA local', () => {
  const item = (id, state, required) => ({ id, state, required })
  const noOllama = item('ollama', 'missing', true)
  assert.equal(isReady([item('blender', 'ok', true), item('opencode', 'ok', false), noOllama]), true)
  assert.equal(isReady([item('blender', 'ok', true), item('opencode', 'missing', false), noOllama]), false)
  assert.equal(isReady([item('blender', 'missing', true), item('opencode', 'ok', false), noOllama]), false)
})
