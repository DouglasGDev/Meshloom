const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { pasteFiles } = require('../electron/opencode.cjs')
const { Agent } = require('../electron/agent.cjs')

test('a foto vai para o OpenCode como texto colado, uma por vez', () => {
  assert.deepEqual(pasteFiles(['C:\\Meus dados\\ref_1.jpg', 'C:\\b.png']), [
    '\u001b[200~C:\\Meus dados\\ref_1.jpg\u001b[201~',
    '\u001b[200~C:\\b.png\u001b[201~',
  ])
})

test('a foto anexada no terminal é a última para o generate_mesh, até a conversa recomeçar', async (t) => {
  const file = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-foto-')), 'ref.jpg')
  fs.writeFileSync(file, Buffer.from([0xff, 0xd8, 0xff, 0xe0]))
  t.after(() => fs.rmSync(path.dirname(file), { recursive: true, force: true }))
  const agent = new Agent({ bridge: { info: { tools: [] }, connected: false }, emit() {}, getConfig: () => ({ provider: 'opencode' }), session: null })
  agent.attachDirect([{ path: file }])
  assert.deepEqual(agent.turnImages.map((image) => image.path), [file])
  const { server } = await agent.serveOpencode()
  server.close()
  assert.deepEqual(agent.turnImages, [])
})

test('de um arrastar ou colar só passam fotos', async () => {
  const { photoFiles } = await import('../src/lib/photos.js')
  const files = [{ type: 'image/jpeg' }, { type: 'text/plain' }, { type: 'image/gif' }, { type: 'image/webp' }]
  assert.deepEqual(photoFiles({ files }).map((file) => file.type), ['image/jpeg', 'image/webp'])
  assert.deepEqual(photoFiles(null), [])
})
