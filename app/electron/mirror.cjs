const fs = require('node:fs')
const net = require('node:net')
const os = require('node:os')
const path = require('node:path')
const { EventEmitter } = require('node:events')

const DISCOVERY =
  process.env.MESHLOOM_DISCOVERY || path.join(os.homedir(), '.meshloom', 'discovery.json')
const RETRY_MS = 750
const HEADER = 16
const MAGIC = 'MSHR'

function pidAlive(pid) {
  if (!Number.isInteger(pid) || pid <= 0) return false
  try {
    process.kill(pid, 0)
    return true
  } catch (error) {
    return error.code === 'EPERM'
  }
}

class MirrorClient extends EventEmitter {
  constructor(options = {}) {
    super()
    this.discoveryPath = options.discoveryPath || DISCOVERY
    this.socket = null
    this.connected = false
    this.connecting = false
    this.stopped = true
    this.buffer = Buffer.alloc(0)
    this.headerDone = false
    this.frameLength = 0
    this.frameMeta = null
    this.retryTimer = null
    this.status = {
      connected: false,
      width: 640,
      height: 360,
      fps: 0,
      lastError: '',
    }
  }

  start() {
    this.stopped = false
    this.schedule(0)
  }

  stop() {
    this.stopped = true
    clearTimeout(this.retryTimer)
    this.destroy('parado')
  }

  schedule(delay = RETRY_MS) {
    if (this.stopped) return
    clearTimeout(this.retryTimer)
    this.retryTimer = setTimeout(() => this.connect(), delay)
  }

  connect() {
    if (this.stopped || this.connected || this.connecting) return
    this.connecting = true
    let discovery
    try {
      discovery = JSON.parse(fs.readFileSync(this.discoveryPath, 'utf8'))
    } catch {
      this.setStatus({ connected: false, lastError: 'Sem discovery do Blender.' })
      this.connecting = false
      this.schedule()
      return
    }
    if (!pidAlive(discovery.pid)) {
      this.setStatus({ connected: false, lastError: 'Blender não está em execução.' })
      this.connecting = false
      this.schedule()
      return
    }
    const socket = net.createConnection(
      { host: '127.0.0.1', port: discovery.visual_port },
      () => {
        socket.setNoDelay(true)
        socket.write(
          JSON.stringify({ type: 'hello', token: discovery.token, client: 'mirror' }) + '\n'
        )
      }
    )
    let handshake = Buffer.alloc(0)
    let ready = false
    const onData = (chunk) => {
      if (!ready) {
        handshake = Buffer.concat([handshake, chunk])
        const index = handshake.indexOf(0x0a)
        if (index < 0) return
        const line = handshake.subarray(0, index).toString('utf8')
        const rest = handshake.subarray(index + 1)
        handshake = Buffer.alloc(0)
        let message
        try {
          message = JSON.parse(line)
        } catch {
          socket.destroy()
          return
        }
        if (message.type !== 'mirror.ready') {
          socket.destroy()
          return
        }
        ready = true
        this.socket = socket
        this.connected = true
        this.connecting = false
        this.setStatus({
          connected: true,
          width: message.width,
          height: message.height,
          lastError: '',
        })
        if (this.paused) socket.write('P')
        this.emit('ready', message)
        socket.removeListener('data', onData)
        socket.on('data', (data) => this.onBinary(data))
        if (rest.length) this.onBinary(rest)
        return
      }
    }
    socket.on('data', onData)
    socket.on('error', (error) => {
      if (!ready) this.status.lastError = error.code || String(error)
    })
    socket.on('close', () => {
      this.connecting = false
      if (this.socket === socket) {
        this.socket = null
        this.connected = false
        this.setStatus({ connected: false, lastError: 'Espelho desconectado.' })
        this.schedule()
      } else {
        this.setStatus({ connected: false })
        this.schedule()
      }
    })
    setTimeout(() => {
      if (!ready) socket.destroy()
    }, 5000)
  }

  onBinary(data) {
    this.buffer = this.buffer.length ? Buffer.concat([this.buffer, data]) : data
    while (true) {
      if (!this.headerDone) {
        if (this.buffer.length < HEADER) return
        const magic = this.buffer.toString('ascii', 0, 4)
        if (magic !== MAGIC) {
          this.destroy('quadro inválido')
          return
        }
        const width = this.buffer.readUInt16LE(4)
        const height = this.buffer.readUInt16LE(6)
        const seq = this.buffer.readUInt32LE(8)
        const length = this.buffer.readUInt32LE(12)
        if (width <= 0 || height <= 0 || length !== width * height * 4) {
          this.destroy('quadro inconsistente')
          return
        }
        this.frameMeta = { width, height, seq, length }
        this.buffer = this.buffer.subarray(HEADER)
        this.headerDone = true
      }
      if (this.buffer.length < this.frameMeta.length) return
      const frame = this.buffer.subarray(0, this.frameMeta.length)
      this.buffer = this.buffer.subarray(this.frameMeta.length)
      this.headerDone = false
      this.emit('frame', {
        width: this.frameMeta.width,
        height: this.frameMeta.height,
        seq: this.frameMeta.seq,
        buffer: frame,
      })
    }
  }

  // Janela minimizada ninguém vê: o Blender para de desenhar até ela voltar.
  setPaused(paused) {
    this.paused = paused
    if (this.connected && this.socket) this.socket.write(paused ? 'P' : 'R')
  }

  setStatus(patch) {
    this.status = { ...this.status, ...patch }
    this.emit('status', { ...this.status })
  }

  destroy(reason) {
    this.connected = false
    if (this.socket) {
      try {
        this.socket.destroy()
      } catch {
        // Already closed.
      }
      this.socket = null
    }
    this.buffer = Buffer.alloc(0)
    this.headerDone = false
    this.setStatus({ connected: false, lastError: reason })
    this.schedule(0)
  }
}

module.exports = { MirrorClient }
