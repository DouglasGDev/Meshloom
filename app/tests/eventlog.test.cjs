const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { EventLog } = require('../electron/eventlog.cjs')

test('conversa longa reabre com os eventos mais recentes, em ordem', (t) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-log-'))
  const log = new EventLog(path.join(dir, 'meshloom.db'))
  t.after(() => {
    log.close()
    fs.rmSync(dir, { recursive: true, force: true })
  })
  const other = log.startSession({ provider: 'x', model: 'y' })
  const session = log.startSession({ provider: 'x', model: 'y' })
  log.append(other.id, { type: 'user.message', ts: 1, data: { text: 'de outra conversa' } })
  log.db.exec('BEGIN')
  for (let i = 1; i <= 4500; i += 1) log.append(session.id, { type: 'user.message', ts: i, data: { text: String(i) } })
  log.db.exec('COMMIT')
  assert.equal(log.openSession(session.id).id, session.id)
  log.append(session.id, { type: 'user.message', ts: 4501, data: { text: '4501' } })
  assert.equal(log.maxSeq.get(session.id).max, 4501)
  assert.equal(log.openSession('ses_inexistente'), null)
  const texts = log.events(session.id).map((event) => Number(event.data.text))
  assert.equal(texts.length, 4000)
  assert.equal(texts[0], 502)
  assert.equal(texts.at(-1), 4501)
  assert.ok(texts.every((value, index) => !index || value === texts[index - 1] + 1))
})

function open(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'meshloom-log-'))
  const logs = []
  t.after(() => {
    for (const log of logs) log.close()
    fs.rmSync(dir, { recursive: true, force: true })
  })
  return () => {
    const log = new EventLog(path.join(dir, 'meshloom.db'))
    logs.push(log)
    return log
  }
}

const kinds = (log, id) => log.events(id).map((event) => event.data.n)

test('guarda só as 3 últimas cópias do contexto de cada conversa', (t) => {
  const log = open(t)()
  const [a, b] = [log.startSession({}), log.startSession({})]
  log.append(b.id, { type: 'context.snapshot', ts: 1, data: { n: 'b1' } })
  for (let i = 1; i <= 6; i += 1) {
    log.append(a.id, { type: 'user.message', ts: i, data: { n: 'u' + i } })
    log.append(a.id, { type: 'context.snapshot', ts: i, data: { n: 'c' + i } })
  }
  assert.deepEqual(kinds(log, a.id), ['u1', 'u2', 'u3', 'u4', 'c4', 'u5', 'c5', 'u6', 'c6'])
  assert.deepEqual(kinds(log, b.id), ['b1'])
  assert.equal(log.error, undefined)
})

test('banco antigo encolhe ao abrir, sem perder conversa', (t) => {
  const start = open(t)
  const old = start()
  const session = old.startSession({})
  old.append(session.id, { type: 'user.message', ts: 1, data: { n: 'pedido' } })
  // Como a versão anterior gravava: sem descartar nada.
  for (let i = 2; i <= 60; i += 1) {
    old.insertEvent.run(session.id, i, i, 'context.snapshot', JSON.stringify({ type: 'context.snapshot', ts: i, data: { n: i, system: 'x'.repeat(40000) } }))
  }
  old.db.exec('PRAGMA wal_checkpoint(TRUNCATE)')
  const before = fs.statSync(old.filePath).size
  old.close()
  const log = start()
  assert.deepEqual(kinds(log, session.id), ['pedido', 58, 59, 60])
  assert.ok(fs.statSync(log.filePath).size < before / 5, `${before} → ${fs.statSync(log.filePath).size}`)
  assert.equal(log.openSession(session.id).id, session.id)
  log.append(session.id, { type: 'user.message', ts: 61, data: { n: 'depois' } })
  assert.equal(kinds(log, session.id).at(-1), 'depois')
})
