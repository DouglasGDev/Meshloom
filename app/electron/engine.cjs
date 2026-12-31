// Motor do Blender: sobe o Blender sem janela (padrão) ou com janela, e garante que só um
// atende por vez. Usado pelo app e pelo servidor MCP.
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { spawn } = require('node:child_process')

const ROOT = path.resolve(__dirname, '..', '..')
const BOOTSTRAP = path.join(ROOT, 'blender', 'bootstrap.py')

function stateDir() {
  return process.env.MESHLOOM_STATE_DIR || path.join(os.homedir(), '.meshloom')
}

function launchSpec(blenderPath, { headless = true } = {}) {
  if (!blenderPath || !fs.existsSync(blenderPath)) {
    return { ok: false, code: 'BLENDER_MISSING', error: 'Blender não encontrado nesta máquina.' }
  }
  if (!fs.existsSync(BOOTSTRAP)) return { ok: false, error: 'bootstrap.py não encontrado.' }
  return {
    ok: true,
    exe: blenderPath,
    args: [...(headless ? ['--background'] : []), '--factory-startup', '--python', BOOTSTRAP],
    cwd: ROOT,
  }
}

class Engine {
  constructor({ getBlenderPath, onExit = () => {} }) {
    this.getBlenderPath = getBlenderPath
    this.onExit = onExit
    this.child = null
  }

  get running() {
    return Boolean(this.child && this.child.exitCode === null && this.child.signalCode === null)
  }

  start({ headless = true, env = {} } = {}) {
    if (headless && this.running) return { ok: true, pid: this.child.pid, reused: true }
    const spec = launchSpec(this.getBlenderPath(), { headless })
    if (!spec.ok) return spec
    const childEnv = { ...process.env, MESHLOOM_SESSION: '1', ...env }
    delete childEnv.MESHLOOM_FRESH
    if (headless) childEnv.MESHLOOM_LIFELINE = '1'
    const child = spawn(spec.exe, spec.args, {
      cwd: spec.cwd,
      env: childEnv,
      // Com janela o Blender é do usuário e sobrevive ao app; sem janela, o stdin é a
      // linha de vida (server.py, _watch_lifeline).
      detached: !headless,
      stdio: headless ? ['pipe', 'ignore', 'ignore'] : 'ignore',
      windowsHide: headless,
    })
    if (headless) {
      this.child = child
      child.stdin.on('error', () => {})
    } else {
      child.unref()
    }
    child.on('exit', (code) => {
      if (this.child === child) this.child = null
      this.onExit(code)
    })
    child.on('error', () => {})
    return { ok: true, pid: child.pid }
  }

  // Depois de ligado, a vez é do resto da máquina: com a placa ou o processador ocupados, quem
  // espera é o motor. Na partida não: ali é o usuário quem espera. O ganho é pequeno (mediana de
  // 5,3 s contra 6,9 s em 12 partidas com o processador ocupado); os picos de 15 s vêm nos dois.
  easeOff() {
    if (!this.running) return
    try {
      os.setPriority(this.child.pid, os.constants.priority.PRIORITY_BELOW_NORMAL)
    } catch {
      // Sem permissão para mudar, ou acabou de sair: segue na prioridade normal.
    }
  }

  // Fecha a linha de vida e espera o Blender salvar a sessão; só então força.
  async stop(timeoutMs = 15000) {
    const child = this.child
    if (!child || !this.running) return
    const gone = new Promise((resolve) => child.once('exit', () => resolve(true)))
    child.stdin.end()
    const clean = await Promise.race([
      gone,
      new Promise((resolve) => setTimeout(() => resolve(false), timeoutMs)),
    ])
    if (!clean) child.kill()
  }
}

module.exports = { Engine, launchSpec, stateDir, BOOTSTRAP }
