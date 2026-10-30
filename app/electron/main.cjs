const { app, BrowserWindow, ipcMain, MessageChannelMain, session: electronSession } = require('electron')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { spawn } = require('node:child_process')
const { Bridge } = require('./bridge.cjs')
const { MirrorClient } = require('./mirror.cjs')
const { EventLog } = require('./eventlog.cjs')
const { Agent } = require('./agent.cjs')
const { loadConfig, publicConfig, saveConfig, listModels } = require('./config.cjs')

app.setName('Meshloom')
if (process.env.MESHLOOM_USERDATA) {
  app.setPath('userData', process.env.MESHLOOM_USERDATA)
}
if (process.env.MESHLOOM_DEBUG_PORT) {
  app.commandLine.appendSwitch('remote-debugging-port', process.env.MESHLOOM_DEBUG_PORT)
}
const single = app.requestSingleInstanceLock()
if (!single) app.quit()

const PERSISTED = new Set([
  'user.message',
  'assistant.message',
  'tool.start',
  'tool.result',
  'plan.updated',
  'turn.end',
  'error',
  'artifact',
  'context.snapshot',
  'observation.message',
  'vision.review',
  'llm.metrics',
  'latency.first_pixel',
  'agent.nudge',
  'session.info',
])

let win = null
let bridge = null
let mirror = null
let eventLog = null
let agent = null
let config = null
let sessionInfo = null
let sceneSync = null
let lastSyncedRev = 0
let lastSyncAt = 0
let syncTimer = null
let framePort = null
let outstandingFrames = 0
let lastAckAt = 0
let quitting = false
let mirrorStatus = { connected: false, width: 640, height: 360, fps: 0 }

const CAPTURES_DIR = path.join(
  process.env.MESHLOOM_STATE_DIR || path.join(os.homedir(), '.meshloom'),
  'captures'
)
const DISCOVERY_PATH = path.join(os.homedir(), '.meshloom', 'discovery.json')

function now() {
  return Date.now()
}

function persistEvent(event) {
  if (!eventLog || !eventLog.available || !sessionInfo) return
  if (!PERSISTED.has(event.type)) return
  let payload = event
  if (event.type === 'artifact' && event.data) {
    const { dataUrl, ...rest } = event.data
    payload = { ...event, data: rest }
  }
  eventLog.append(sessionInfo.id, payload)
}

function emit(event) {
  const enriched = { ts: event.ts || now(), ...event }
  persistEvent(enriched)
  if (win && !win.isDestroyed()) {
    win.webContents.send('runtime:event', enriched)
  }
  const data = enriched.data || {}
  if (enriched.type === 'tool.result' && data.ok && data.changed) {
    const changed =
      (data.changed.added || []).length +
      (data.changed.modified || []).length +
      (data.changed.removed || []).length
    if (changed > 0) scheduleSceneSync()
  }
  if (enriched.type === 'turn.end') scheduleSceneSync(120)
  if (enriched.type === 'scene.stats') {
    if (data.rev !== undefined && data.rev !== lastSyncedRev && now() - lastSyncAt > 1500) {
      scheduleSceneSync(0)
    }
  }
}

function syncScene() {
  if (!bridge || !bridge.connected) return
  if (syncTimer) {
    clearTimeout(syncTimer)
    syncTimer = null
  }
  bridge
    .call('scene_digest', {}, 10000)
    .then((envelope) => {
      if (!envelope.ok) return
      const data = envelope.data
      sceneSync = {
        rev: data.rev,
        objectCount: data.object_count,
        tris: data.total_tris,
        scene: data.scene,
        units: data.units,
        frame: data.frame,
        objects: data.objects || [],
        materials: data.materials || [],
        selection: data.selection || [],
        blender: bridge.info.blender,
        at: now(),
      }
      lastSyncedRev = data.rev
      lastSyncAt = now()
      emit({ type: 'scene.sync', data: sceneSync })
    })
    .catch(() => {})
}

function scheduleSceneSync(delay = 320) {
  if (syncTimer) clearTimeout(syncTimer)
  syncTimer = setTimeout(() => {
    syncTimer = null
    syncScene()
  }, delay)
}

function createWindow() {
  win = new BrowserWindow({
    width: 1480,
    height: 960,
    minWidth: 1120,
    minHeight: 700,
    backgroundColor: '#090b0c',
    autoHideMenuBar: true,
    show: false,
    title: 'Meshloom',
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      spellcheck: false,
    },
  })
  win.once('ready-to-show', () => win.show())
  const devUrl = process.env.MESHLOOM_DEV_URL
  if (devUrl) {
    win.loadURL(devUrl)
  } else {
    win.loadFile(path.join(__dirname, '..', 'dist', 'index.html'))
  }
  win.webContents.on('did-finish-load', () => {
    setupFrameChannel()
  })
  win.on('closed', () => {
    if (framePort) {
      try {
        framePort.close()
      } catch {
        // Port already closed.
      }
      framePort = null
    }
    win = null
  })
}

function setupFrameChannel() {
  if (!win || win.isDestroyed() || !mirror) return
  const { port1, port2 } = new MessageChannelMain()
  win.webContents.postMessage('mirror-port', null, [port2])
  if (framePort) {
    try {
      framePort.close()
    } catch {
      // Port already closed.
    }
  }
  framePort = port1
  outstandingFrames = 0
  port1.on('message', (event) => {
    const message = (event && event.data) || event || {}
    if (message.type === 'frame-ack') {
      outstandingFrames = Math.max(0, outstandingFrames - 1)
      lastAckAt = Date.now()
    }
  })
  port1.start()
}

function wireMirror() {
  mirror.on('status', (status) => {
    mirrorStatus = status
    emit({ type: 'mirror.status', data: status })
  })
  mirror.on('frame', (frame) => {
    if (!framePort) return
    if (outstandingFrames > 2) {
      if (Date.now() - lastAckAt < 1500) return
      outstandingFrames = 0
    }
    const copy = new Uint8Array(frame.buffer.length)
    copy.set(frame.buffer)
    outstandingFrames += 1
    lastAckAt = Date.now()
    try {
      framePort.postMessage({
        type: 'frame',
        width: frame.width,
        height: frame.height,
        seq: frame.seq,
        frame: copy.buffer,
      })
    } catch (error) {
      outstandingFrames = Math.max(0, outstandingFrames - 1)
      emit({
        type: 'error',
        data: { scope: 'mirror', message: 'Falha ao enviar quadro: ' + String(error.message || error) },
      })
    }
  })
  mirror.start()
}

function wireBridge() {
  let wasConnected = false
  bridge.on('status', (status) => {
    emit({ type: 'blender.status', data: status })
    if (status.connected && !wasConnected) syncScene()
    wasConnected = status.connected
  })
  bridge.on('stats', (data) => {
    emit({ type: 'scene.stats', data })
  })
  bridge.start()
}

function resetSession() {
  const info = eventLog
    ? eventLog.startSession({ provider: config.provider, model: config.model })
    : { id: 'mem_' + now(), startedAt: now() }
  sessionInfo = info
  agent.reset(info)
  emit({ type: 'session.info', data: { id: info.id, startedAt: info.startedAt, model: config.model } })
  return info
}

function setupIpc() {
  ipcMain.handle('app:init', () => {
    return {
      ok: true,
      session: sessionInfo
        ? { id: sessionInfo.id, startedAt: sessionInfo.startedAt, model: config.model }
        : null,
      events: sessionInfo && eventLog ? eventLog.events(sessionInfo.id) : [],
      config: publicConfig(config),
      blender: bridge ? bridge.status() : { connected: false },
      mirror: mirrorStatus,
      sceneSync,
      logAvailable: Boolean(eventLog && eventLog.available),
      logError: eventLog ? eventLog.error || '' : '',
      blenderCommand: blenderLaunchCommand(),
    }
  })

  ipcMain.handle('agent:send', async (_event, text) => {
    if (!agent) return { ok: false, error: 'Runtime não iniciado.' }
    return agent.send(text)
  })

  ipcMain.handle('agent:stop', async () => {
    if (!agent) return { ok: false }
    return agent.stop()
  })

  ipcMain.handle('session:new', async () => {
    if (!agent) return { ok: false }
    if (agent.running) {
      const stopped = await agent.stopAndWait()
      if (!stopped) return { ok: false, error: 'Aguarde a tool atual terminar.' }
    }
    const info = resetSession()
    return { ok: true, session: { id: info.id, startedAt: info.startedAt, model: config.model } }
  })

  ipcMain.handle('artifact:read', (_event, filePath) => {
    if (typeof filePath !== 'string') return null
    const resolved = path.resolve(filePath)
    if (!resolved.startsWith(path.resolve(CAPTURES_DIR) + path.sep)) return null
    try {
      const stat = fs.statSync(resolved)
      if (stat.size > 4 * 1024 * 1024) return null
      return 'data:image/png;base64,' + fs.readFileSync(resolved).toString('base64')
    } catch {
      return null
    }
  })

  ipcMain.handle('settings:get', () => publicConfig(loadConfig()))

  ipcMain.handle('settings:save', (_event, draft) => {
    if (!draft || typeof draft !== 'object') return { ok: false, errors: ['Configuração inválida.'] }
    const result = saveConfig(draft)
    if (result.ok) {
      config = result.config
      emit({ type: 'settings.updated', data: publicConfig(config) })
      return { ok: true, config: publicConfig(config) }
    }
    return { ok: false, errors: result.errors || [] }
  })

  ipcMain.handle('models:list', async (_event, draft) => {
    return listModels(draft && typeof draft === 'object' ? draft : {})
  })

  ipcMain.handle('provider:check', async () => {
    const result = await listModels({})
    const status = {
      ok: Boolean(result.ok),
      models: result.models || [],
      error: result.error || '',
      provider: config.provider,
      model: config.model,
    }
    emit({ type: 'provider.status', data: status })
    return status
  })

  ipcMain.handle('blender:retry', () => {
    if (bridge) bridge.retryNow()
    if (mirror) mirror.destroy('reconectando')
    return { ok: true }
  })

  ipcMain.handle('scene:orbit', async (_event, args) => {
    if (!bridge || !bridge.connected) return { ok: false, error: 'Blender desconectado.' }
    try {
      return await bridge.call('orbit_view', args || {}, 6000)
    } catch (error) {
      return { ok: false, error: String((error && error.message) || error) }
    }
  })

  ipcMain.handle('scene:pick', async (_event, args) => {
    if (!bridge || !bridge.connected) return { ok: false, error: 'Blender desconectado.' }
    try {
      return await bridge.call('pick_object', args || {}, 6000)
    } catch (error) {
      return { ok: false, error: String((error && error.message) || error) }
    }
  })

  ipcMain.handle('scene:drag-begin', async (_event, args) => {
    if (!bridge || !bridge.connected) return { ok: false, error: 'Blender desconectado.' }
    try {
      const result = await bridge.call('drag_begin', args || {}, 6000)
      if (result && result.ok) scheduleSceneSync(60)
      return result
    } catch (error) {
      return { ok: false, error: String((error && error.message) || error) }
    }
  })

  ipcMain.handle('scene:drag-move', async (_event, args) => {
    if (!bridge || !bridge.connected) return { ok: false, error: 'Blender desconectado.' }
    try {
      const result = await bridge.call('drag_move', args || {}, 6000)
      if (result && result.ok) scheduleSceneSync(180)
      return result
    } catch (error) {
      return { ok: false, error: String((error && error.message) || error) }
    }
  })

  ipcMain.handle('scene:drag-end', async (_event, args) => {
    if (!bridge || !bridge.connected) return { ok: false, error: 'Blender desconectado.' }
    try {
      const result = await bridge.call('drag_end', args || {}, 6000)
      if (result && result.ok) scheduleSceneSync(0)
      return result
    } catch (error) {
      return { ok: false, error: String((error && error.message) || error) }
    }
  })

  ipcMain.handle('blender:launch', () => {
    const command = blenderLaunchCommand()
    if (!command.ok) return command
    try {
      const child = spawn(command.exe, command.args, {
        cwd: command.cwd,
        env: { ...process.env, MESHLOOM_FRESH: '1' },
        detached: true,
        stdio: 'ignore',
        windowsHide: false,
      })
      child.unref()
      return { ok: true, pid: child.pid }
    } catch (error) {
      return { ok: false, error: String(error.message || error) }
    }
  })
}

function blenderLaunchCommand() {
  const exe = (config && config.blenderPath) || ''
  const root = path.resolve(__dirname, '..', '..')
  const bootstrap = path.join(root, 'blender', 'bootstrap.py')
  if (!exe || !fs.existsSync(exe)) {
    return { ok: false, error: 'blenderPath não configurado.', exe, args: [], cwd: root }
  }
  if (!fs.existsSync(bootstrap)) {
    return { ok: false, error: 'bootstrap.py não encontrado.', exe, args: [], cwd: root }
  }
  return {
    ok: true,
    exe,
    args: ['--factory-startup', '--python', bootstrap],
    cwd: root,
    command: `"${exe}" --factory-startup --python "${bootstrap}"`,
  }
}

app.on('second-instance', () => {
  if (win) {
    if (win.isMinimized()) win.restore()
    win.focus()
  }
})

app.whenReady().then(() => {
  electronSession.defaultSession.setPermissionRequestHandler((_wc, _permission, callback) => callback(false))
  config = loadConfig()
  eventLog = new EventLog(path.join(app.getPath('userData'), 'meshloom.db'))
  const latest = eventLog.latestSession()
  if (latest) {
    sessionInfo = latest
    sessionInfo.model = config.model
  } else {
    sessionInfo = eventLog.startSession({ provider: config.provider, model: config.model }) || {
      id: 'mem_' + now(),
      startedAt: now(),
    }
  }
  bridge = new Bridge()
  mirror = new MirrorClient()
  agent = new Agent({
    bridge,
    emit,
    getConfig: () => config,
    session: sessionInfo,
  })
  if (eventLog.available) {
    agent.restore(eventLog.events(sessionInfo.id))
    if (eventLog.error) {
      emit({
        type: 'error',
        data: { scope: 'log', message: 'SQLite: ' + eventLog.error },
      })
    }
  } else {
    setTimeout(() => {
      emit({
        type: 'error',
        data: {
          scope: 'log',
          message: 'SQLite indisponível: ' + (eventLog.error || 'erro desconhecido'),
          hint: 'A sessão não será persistida.',
        },
      })
    }, 1500)
  }
  setupIpc()
  createWindow()
  wireBridge()
  wireMirror()
  if (!win) return
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow()
  })
})

app.on('window-all-closed', () => {
  app.quit()
})

app.on('before-quit', async (event) => {
  if (quitting) return
  event.preventDefault()
  quitting = true
  try {
    if (agent) await agent.stopAndWait(1500)
    if (bridge) bridge.stop()
    if (mirror) mirror.stop()
    if (eventLog) {
      eventLog.endSession(sessionInfo.id, config.model)
      eventLog.close()
    }
  } finally {
    app.exit(0)
  }
})
