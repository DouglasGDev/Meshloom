const fs = require('node:fs')
const net = require('node:net')
const os = require('node:os')
const path = require('node:path')
const { EventEmitter } = require('node:events')

const DISCOVERY =
  process.env.MESHLOOM_DISCOVERY || path.join(os.homedir(), '.meshloom', 'discovery.json')
const RETRY_MS = 750
const PING_MS = 5000

function pidAlive(pid) {
  if (!Number.isInteger(pid) || pid <= 0) return false
  try {
    process.kill(pid, 0)
    return true
  } catch (error) {
    return error.code === 'EPERM'
  }
}

class Bridge extends EventEmitter {
  constructor(options = {}) {
    super()
    this.discoveryPath = options.discoveryPath || DISCOVERY
    this.socket = null
    this.connected = false
    this.connecting = false
    this.stopped = false
    this.buffer = ''
    this.pending = new Map()
    this.counter = 0
    this.retryTimer = null
    this.pingTimer = null
    this.lastPong = 0
    this.info = {
      connected: false,
      rev: null,
      scene: '',
      blender: '',
      card: '',
      tools: [],
      lastError: '',
      discoveryPath: this.discoveryPath,
    }
  }

  status() {
    return { ...this.info }
  }

  start() {
    this.stopped = false
    this.schedule(0)
    this.pingTimer = setInterval(() => this.ping(), PING_MS)
  }

  stop() {
    this.stopped = true
    clearTimeout(this.retryTimer)
    clearInterval(this.pingTimer)
    this.teardown('stopped')
  }

  schedule(delay = RETRY_MS) {
    if (this.stopped) return
    clearTimeout(this.retryTimer)
    this.retryTimer = setTimeout(() => this.connect(), delay)
  }

  async connect() {
    if (this.stopped || this.connected || this.connecting) return
    this.connecting = true
    this.buffer = ''
    let discovery
    try {
      discovery = JSON.parse(fs.readFileSync(this.discoveryPath, 'utf8'))
    } catch {
      this.info.lastError = 'Blender não publicado.'
      this.emit('status', this.status())
      this.connecting = false
      this.schedule()
      return
    }
    if (!pidAlive(discovery.pid)) {
      this.info.lastError = 'Blender não está em execução.'
      this.emit('status', this.status())
      this.connecting = false
      this.schedule()
      return
    }
    const socket = net.createConnection(
      { host: '127.0.0.1', port: discovery.control_port },
      () => {
        socket.setNoDelay(true)
        socket.write(
          JSON.stringify({
            type: 'hello',
            token: discovery.token,
            client: 'controller',
            protocol: 1,
          }) + '\n'
        )
      }
    )
    socket.setEncoding('utf8')
    let welcomed = false
    const onData = (chunk) => {
      this.buffer += chunk
      if (this.buffer.length > 8 * 1024 * 1024) this.buffer = ''
      let index
      while ((index = this.buffer.indexOf('\n')) >= 0) {
        const line = this.buffer.slice(0, index).trim()
        this.buffer = this.buffer.slice(index + 1)
        if (!line) continue
        let message
        try {
          message = JSON.parse(line)
        } catch {
          continue
        }
        if (!welcomed) {
          if (message.type === 'welcome') {
            welcomed = true
            this.attach(socket, discovery, message)
            this.connecting = false
          } else if (message.type === 'error') {
            this.info.lastError = `Addon recusou: ${message.message || message.code}`
            socket.destroy()
          }
          continue
        }
        this.handleMessage(message)
      }
    }
    socket.on('data', onData)
    socket.on('error', (error) => {
      if (!welcomed) this.info.lastError = error.code || String(error)
    })
    socket.on('close', () => {
      this.connecting = false
      if (this.socket === socket) {
        this.teardown('Blender desconectado.')
      } else if (!welcomed) {
        this.emit('status', this.status())
        this.schedule()
      }
    })
    setTimeout(() => {
      if (!welcomed) {
        this.info.lastError = 'Handshake sem resposta.'
        socket.destroy()
      }
    }, 5000)
  }

  attach(socket, discovery, welcome) {
    this.socket = socket
    this.connected = true
    this.lastPong = Date.now()
    this.info = {
      connected: true,
      rev: welcome.rev,
      scene: welcome.scene,
      blender: welcome.blender,
      card: welcome.card || '',
      tools: welcome.tools || [],
      protocol: welcome.protocol,
      pid: discovery.pid,
      lastError: '',
      discoveryPath: this.discoveryPath,
    }
    this.emit('status', this.status())
  }

  handleMessage(message) {
    if (message.type === 'result') {
      const pending = this.pending.get(message.id)
      if (!pending) return
      clearTimeout(pending.timer)
      this.pending.delete(message.id)
      pending.resolve(message)
      return
    }
    if (message.type === 'pong') {
      this.lastPong = Date.now()
      return
    }
    if (message.type === 'event') {
      if (message.event === 'stats') this.emit('stats', message.data)
      else if (message.event === 'plan.updated') this.emit('plan', message.data)
      else if (message.event === 'artifact.created') this.emit('artifact', message)
      else if (message.event === 'scene.diff') this.emit('sceneDiff', message.data)
      else if (message.event === 'playback') this.emit('playback', message.data)
    }
  }

  teardown(reason) {
    this.connected = false
    if (this.socket) {
      try {
        this.socket.destroy()
      } catch {
        // Already gone.
      }
      this.socket = null
    }
    for (const [, pending] of this.pending) {
      clearTimeout(pending.timer)
      pending.reject(new Error(reason))
    }
    this.pending.clear()
    this.info = { ...this.info, connected: false, lastError: reason }
    this.emit('status', this.status())
    this.schedule()
  }

  sendRaw(payload) {
    if (!this.socket) return false
    try {
      this.socket.write(JSON.stringify(payload) + '\n')
      return true
    } catch {
      return false
    }
  }

  ping() {
    if (!this.connected) return
    // Com uma tool rodando o addon não responde ao ping, e cada chamada já tem o próprio
    // prazo: só o silêncio com a fila vazia é sinal de queda.
    if (this.pending.size) this.lastPong = Date.now()
    if (Date.now() - this.lastPong > PING_MS * 3) {
      this.teardown('Blender não respondeu ao ping.')
      return
    }
    this.sendRaw({ type: 'ping' })
  }

  call(tool, args = {}, timeoutMs = 30000) {
    if (!this.connected) {
      return Promise.reject(new Error('Blender desconectado.'))
    }
    this.counter += 1
    const id = 'c' + this.counter
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id)
        reject(new Error(`Timeout de ${timeoutMs} ms em ${tool}.`))
      }, timeoutMs)
      this.pending.set(id, { resolve, reject, timer })
      const sent = this.sendRaw({ type: 'call', id, tool, args, timeoutMs })
      if (!sent) {
        clearTimeout(timer)
        this.pending.delete(id)
        reject(new Error('Falha ao enviar a chamada.'))
      }
    })
  }

  async waitForConnection(timeoutMs = 8000) {
    if (this.connected) return true
    const started = Date.now()
    while (Date.now() - started < timeoutMs) {
      await new Promise((resolve) => setTimeout(resolve, 200))
      if (this.connected) return true
      if (this.stopped) return false
    }
    return false
  }

  retryNow() {
    if (this.stopped) this.stopped = false
    this.teardown('Reconectando.')
  }
}

module.exports = { Bridge, DISCOVERY }
