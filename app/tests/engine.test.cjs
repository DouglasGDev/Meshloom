const test = require('node:test')
const assert = require('node:assert/strict')
const os = require('node:os')
const { spawn } = require('node:child_process')
const { Engine } = require('../electron/engine.cjs')

test('o motor liga em prioridade normal e só cede a vez depois', (t) => {
  const child = spawn(process.execPath, ['-e', 'setTimeout(() => {}, 20000)'], { stdio: 'ignore', windowsHide: true })
  t.after(() => child.kill())
  const engine = new Engine({ getBlenderPath: () => '' })
  engine.easeOff() // nada ligado, ou Blender em janela, que é do usuário: não faz nada
  engine.child = child
  assert.equal(os.getPriority(child.pid), os.constants.priority.PRIORITY_NORMAL)
  engine.easeOff()
  assert.equal(os.getPriority(child.pid), os.constants.priority.PRIORITY_BELOW_NORMAL)
})
