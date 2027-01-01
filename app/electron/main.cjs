const { app, BrowserWindow, ipcMain, MessageChannelMain, nativeImage, session: electronSession, shell } = require('electron')
const fs = require('node:fs')
const path = require('node:path')
const { Bridge } = require('./bridge.cjs')
const { MirrorClient } = require('./mirror.cjs')
const { EventLog } = require('./eventlog.cjs')
const { Projects } = require('./projects.cjs')
const { Agent } = require('./agent.cjs')
const { loadConfig, publicConfig, saveConfig, listModels } = require('./config.cjs')
const { saveReferenceImages, mimeForPath } = require('./references.cjs')
const { createSeekQueue } = require('./playback.cjs')
const { Engine, launchSpec, stateDir } = require('./engine.cjs')
const { SERVICES } = require('./services.cjs')
const { DIRECT_MODEL, directSpec, findOpencode, listOpencodeModels, pasteFiles, pickFreeModel } = require('./opencode.cjs')
const { EVERY_MS, checkUpdate, releaseUrl, updatesEnabled } = require('./updates.cjs')
const { checkMachine, installMissing } = require('./setup.cjs')
const { discover, statusBrief, ensureCheckpoint, CHECKPOINT } = require('./meshgen.cjs')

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
  'reference.brief',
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
let lastFrame = null
let playbackLive = null
const PANEL_TOOLS = new Set([
  'edit_module',
  'edit_vehicle',
  'edit_building',
  'edit_house',
  'edit_monster',
  'edit_human',
  'edit_sound',
  'set_transform',
  'delete_object',
  'duplicate_object',
])
let lastSyncedRev = 0
let lastSyncAt = 0
let syncTimer = null
let framePort = null
let outstandingFrames = 0
let lastAckAt = 0
let quitting = false
let mirrorStatus = { connected: false, width: 640, height: 360, fps: 0 }
let meshWeights = null
let setupStatus = null
let directServer = null
let terminal = null
let terminalModel = ''
let updateInfo = null
let installing = false
let switching = false
let engineStartedAt = 0

const engine = new Engine({
  getBlenderPath: () => (config && config.blenderPath) || '',
  onExit: onEngineExit,
})

const STATE_DIR = stateDir()
const projects = new Projects(path.join(STATE_DIR, 'projetos'))
const CAPTURES_DIR = path.join(STATE_DIR, 'captures')
const REFERENCES_DIR = path.join(STATE_DIR, 'references')
const AUDIO_DIR = path.join(STATE_DIR, 'audio')
const EXPORTS_DIR = path.join(STATE_DIR, 'exports')
const EXPORT_FORMATS = new Set(['glb', 'stl', 'fbx', 'obj', 'blend'])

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
  if (!bridge || !bridge.connected) return Promise.resolve()
  if (syncTimer) {
    clearTimeout(syncTimer)
    syncTimer = null
  }
  return bridge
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
        frameRange: data.frame_range,
        fps: data.fps,
        playing: data.playing === true,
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
  for (const event of ['minimize', 'hide']) win.on(event, () => mirror && mirror.setPaused(true))
  for (const event of ['restore', 'show']) win.on(event, () => mirror && mirror.setPaused(false))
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
    lastFrame = frame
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
    if (!status.connected) playbackLive = null
    if (status.connected && !wasConnected) {
      engine.easeOff()
      syncScene()
      if (!warmedWithContext) warmModels()
    }
    wasConnected = status.connected
  })
  bridge.on('stats', (data) => {
    emit({ type: 'scene.stats', data })
  })
  bridge.on('playback', (data) => {
    const wasPlaying = Boolean(playbackLive && playbackLive.playing)
    playbackLive = data
    emit({ type: 'scene.playback', data })
    if (wasPlaying && !data.playing) scheduleSceneSync(80)
  })
  bridge.start()
}

function newSessionInfo() {
  const info = eventLog && eventLog.startSession({ provider: config.provider, model: config.model })
  return info || { id: 'mem_' + now(), startedAt: now() }
}

// A conversa do projeto aberto; o projeto que ainda não tem uma ganha a sua.
function projectSession() {
  const project = projects.get()
  const known = eventLog && project ? eventLog.openSession(project.sessionId) : null
  if (known) return { ...known, model: config.model }
  const info = newSessionInfo()
  if (project) projects.update(project.id, { sessionId: info.id })
  return info
}

function publicProject() {
  const project = projects.get()
  return project ? { id: project.id, name: project.name } : null
}

// A capa é o último quadro do espelho: não custa um render.
function saveCover() {
  if (!lastFrame || !projects.activeId || !(sceneSync && sceneSync.objectCount)) return
  try {
    const { width, height, buffer } = lastFrame
    const pixels = Buffer.from(buffer)
    // O espelho manda RGBA; a imagem do Electron é BGRA.
    for (let i = 0; i < pixels.length; i += 4) {
      const red = pixels[i]
      pixels[i] = pixels[i + 2]
      pixels[i + 2] = red
      pixels[i + 3] = 255
    }
    const image = nativeImage.createFromBitmap(pixels, { width, height }).resize({ width: 320 })
    fs.writeFileSync(projects.coverPath(), image.toJPEG(82))
  } catch {
    // Sem capa o cartão mostra o desenho padrão.
  }
}

function coverUrl(id) {
  try {
    return 'data:image/jpeg;base64,' + fs.readFileSync(projects.coverPath(id)).toString('base64')
  } catch {
    return ''
  }
}

// O Blender salva a cena aberta antes de trocar; se algo falhar, continua tudo onde estava.
async function openProject(id) {
  if (!projects.get(id)) return { ok: false, error: 'Este projeto não existe mais.' }
  if (id === projects.activeId) return { ok: true }
  if (switching) return { ok: false, error: 'Já estou trocando de projeto.' }
  if (aiBusy()) return { ok: false, error: 'Espere a IA terminar para trocar de projeto.' }
  if (engine.running && !bridge.connected) return { ok: false, error: 'O Blender ainda está ligando. Tente em alguns segundos.' }
  if (bridge.connected && !engine.running) return { ok: false, error: 'Feche a janela do Blender antes de trocar de projeto.' }
  switching = true
  agent.switching = true
  try {
    saveCover()
    if (bridge.connected) {
      const result = await bridge.call('open_project', { path: projects.scenePath(id) }, 120000)
      if (!result || !result.ok) return { ok: false, error: (result && result.error && result.error.message) || 'O projeto não abriu.' }
    }
    projects.activate(id)
    // A conversa do terminal falava da outra cena; a tela abre uma nova.
    closeTerminal()
    lastFrame = null
    playbackLive = null
    sceneSync = null
    sessionInfo = projectSession()
    agent.reset(sessionInfo)
    if (eventLog.available) agent.restore(eventLog.events(sessionInfo.id))
    await syncScene()
    emit({ type: 'project.opened', data: publicProject() })
    return { ok: true }
  } catch (error) {
    // Parou no meio e não dá para saber qual cena ficou aberta: religa o motor na do projeto ativo.
    await engine.stop()
    startEngine()
    return { ok: false, error: String((error && error.message) || error) }
  } finally {
    switching = false
    agent.switching = false
  }
}

// Com a IA no meio de uma ação, desfazer ou trocar de cena tiraria a peça da mão dela.
function aiBusy() {
  return Boolean((agent && agent.running) || (directServer && directServer.active && !agent.recording))
}

function resetSession() {
  const info = newSessionInfo()
  sessionInfo = info
  if (projects.get()) projects.update(projects.activeId, { sessionId: info.id })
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
      project: publicProject(),
      playback: playbackLive,
      mesh: agent ? agent.meshStatus : null,
      logAvailable: Boolean(eventLog && eventLog.available),
      logError: eventLog ? eventLog.error || '' : '',
      blenderCommand: blenderLaunchCommand(),
      setup: setupStatus,
      update: updateInfo,
    }
  })

  ipcMain.handle('agent:send', async (_event, text, images) => {
    if (!agent) return { ok: false, error: 'Runtime não iniciado.' }
    if (switching) return { ok: false, error: 'Espere o projeto abrir.' }
    const saved = saveReferenceImages(images, REFERENCES_DIR)
    if (!saved.ok) return { ok: false, error: saved.error.message }
    return agent.send(text, saved.images)
  })

  ipcMain.handle('agent:stop', async () => {
    if (!agent) return { ok: false }
    return agent.stop()
  })

  ipcMain.handle('session:new', async () => {
    if (!agent) return { ok: false }
    if (switching) return { ok: false, error: 'Espere o projeto abrir.' }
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
    const allowed = [CAPTURES_DIR, REFERENCES_DIR, AUDIO_DIR].some((dir) =>
      resolved.startsWith(path.resolve(dir) + path.sep)
    )
    if (!allowed) return null
    const mime = mimeForPath(resolved)
    if (!mime) return null
    try {
      const stat = fs.statSync(resolved)
      const limit = mime.startsWith('audio/') ? 12 * 1024 * 1024 : 6 * 1024 * 1024
      if (stat.size > limit) return null
      return `data:${mime};base64,` + fs.readFileSync(resolved).toString('base64')
    } catch {
      return null
    }
  })

  ipcMain.handle('settings:get', () => publicConfig(loadConfig()))

  ipcMain.handle('settings:save', (_event, draft) => {
    if (!draft || typeof draft !== 'object') return { ok: false, errors: ['Configuração inválida.'] }
    const result = saveConfig(draft)
    if (result.ok) {
      const provider = config.provider
      const switched = result.config.provider !== config.provider || result.config.service !== config.service || result.config.model !== config.model || result.config.visionModel !== config.visionModel
      config = result.config
      emit({ type: 'settings.updated', data: publicConfig(config) })
      if (switched) {
        warmedWithContext = false
        warmModels()
      }
      if (switched || provider !== config.provider) void prepareMachine()
      return { ok: true, config: publicConfig(config) }
    }
    return { ok: false, errors: result.errors || [] }
  })

  ipcMain.handle('update:open', () => {
    const url = updateInfo ? releaseUrl(updateInfo.version) : ''
    if (url) void shell.openExternal(url)
  })

  // Só as páginas da nossa lista abrem no navegador do usuário.
  ipcMain.handle('service:key-page', (_event, id) => {
    const service = Object.hasOwn(SERVICES, String(id)) ? SERVICES[id] : null
    if (service && service.keyUrl) void shell.openExternal(service.keyUrl)
  })

  ipcMain.handle('models:list', async (_event, draft) => {
    return listModels(draft && typeof draft === 'object' ? draft : {})
  })

  ipcMain.handle('provider:check', async () => {
    const result = await listModels({})
    const status = {
      ok: Boolean(result.ok),
      models: result.models || [],
      info: result.info || [],
      error: result.error || '',
      provider: config.provider,
      model: config.model,
    }
    emit({ type: 'provider.status', data: status })
    return status
  })

  ipcMain.handle('mesh:status', async (_event, force) => {
    if (agent) return agent.warmMeshStatus(config, { force: Boolean(force) })
    return statusBrief(await discover({ config, force: Boolean(force) }))
  })

  ipcMain.handle('mesh:weights:download', async () => {
    if (meshWeights) return { ok: false, error: 'O download do modelo já está rodando.' }
    const status = await discover({ config, force: true })
    const brief = statusBrief(status)
    if (!brief.online) {
      return { ok: false, error: 'Abra o ComfyUI Desktop primeiro: é ele que diz onde os pesos ficam.', status: brief }
    }
    if (!brief.models_dir) {
      return { ok: false, error: 'O ComfyUI não devolveu a pasta models. Rode o Desktop uma vez e tente de novo.', status: brief }
    }
    const controller = new AbortController()
    meshWeights = controller
    emit({ type: 'mesh.weights', data: { phase: 'peso', value: 0, max: CHECKPOINT.bytes, dir: brief.models_dir } })
    try {
      const result = await ensureCheckpoint({
        dir: brief.models_dir,
        signal: controller.signal,
        onProgress: (step) => emit({ type: 'mesh.weights', data: step }),
      })
      emit({ type: 'mesh.weights', data: { phase: 'pronto', value: result.bytes, max: CHECKPOINT.bytes, path: result.path } })
      const after = await (agent
        ? agent.warmMeshStatus(config, { force: true })
        : discover({ config, force: true }).then(statusBrief))
      return { ok: true, data: result, status: after }
    } catch (error) {
      const data = {
        phase: 'erro',
        code: (error && error.code) || 'MESH_ERROR',
        message: String((error && error.message) || error),
        hint: (error && error.hint) || '',
      }
      emit({ type: 'mesh.weights', data })
      return { ok: false, error: data.message, hint: data.hint, code: data.code, status: brief }
    } finally {
      meshWeights = null
    }
  })

  ipcMain.handle('mesh:weights:cancel', () => {
    if (!meshWeights) return { ok: false }
    meshWeights.abort()
    return { ok: true }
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

  // Painel Ajustar: a ficha da peça escolhida e a edição à mão, com as mesmas tools da IA.
  ipcMain.handle('scene:form', async (_event, name) => {
    if (!bridge || !bridge.connected) return { ok: false, error: 'Blender desconectado.' }
    try {
      return await bridge.call('object_form', { object: String(name || '') }, 8000)
    } catch (error) {
      return { ok: false, error: String((error && error.message) || error) }
    }
  })

  ipcMain.handle('scene:edit', async (_event, request) => {
    if (!bridge || !bridge.connected) return { ok: false, error: 'Blender desconectado.' }
    const { tool, args } = request && typeof request === 'object' ? request : {}
    if (!PANEL_TOOLS.has(tool)) return { ok: false, error: 'Ajuste não permitido pelo painel.' }
    try {
      const result = await bridge.call(tool, args || {}, 90000)
      if (result && result.ok) scheduleSceneSync(0)
      return result
    } catch (error) {
      return { ok: false, error: String((error && error.message) || error) }
    }
  })

  ipcMain.handle('projects:list', () => {
    saveCover()
    return {
      active: projects.activeId,
      projects: projects.list().map(({ id, name, updatedAt }) => ({ id, name, updatedAt, cover: coverUrl(id) })),
    }
  })

  ipcMain.handle('projects:create', async (_event, name) => {
    try {
      const project = projects.create(name)
      const result = await openProject(project.id)
      if (!result.ok) fs.rmSync(projects.dir(project.id), { recursive: true, force: true })
      return result
    } catch (error) {
      return { ok: false, error: String((error && error.message) || error) }
    }
  })

  ipcMain.handle('projects:open', (_event, id) => openProject(String(id)))

  ipcMain.handle('projects:rename', (_event, id, name) => {
    try {
      projects.rename(String(id), name)
      if (id === projects.activeId) emit({ type: 'project.updated', data: publicProject() })
      return { ok: true }
    } catch (error) {
      return { ok: false, error: String((error && error.message) || error) }
    }
  })

  // Vai para a Lixeira do Windows, de onde dá para restaurar.
  ipcMain.handle('projects:remove', async (_event, id) => {
    if (switching) return { ok: false, error: 'Espere o projeto abrir.' }
    if (id === projects.activeId) return { ok: false, error: 'Abra outro projeto antes de apagar este.' }
    if (!projects.get(String(id))) return { ok: false, error: 'Este projeto não existe mais.' }
    try {
      await shell.trashItem(projects.dir(String(id)))
      return { ok: true }
    } catch (error) {
      return { ok: false, error: 'Não foi para a Lixeira: ' + String((error && error.message) || error) }
    }
  })

  ipcMain.handle('scene:history', async (_event, direction) => {
    if (!bridge || !bridge.connected) return { ok: false, error: 'Blender desconectado.' }
    if (aiBusy()) return { ok: false, error: 'Espere a IA terminar esta ação.' }
    try {
      const result = await bridge.call(direction === 'redo' ? 'redo' : 'undo', {}, 30000)
      if (result && result.ok) scheduleSceneSync(0)
      return result
    } catch (error) {
      return { ok: false, error: String((error && error.message) || error) }
    }
  })

  ipcMain.handle('scene:export', async (_event, format) => {
    if (!bridge || !bridge.connected) return { ok: false, error: 'Blender desconectado.' }
    if (!EXPORT_FORMATS.has(format)) return { ok: false, error: 'Formato não suportado.' }
    if (aiBusy()) return { ok: false, error: 'Espere a IA terminar esta ação.' }
    try {
      const result = await bridge.call('export_model', { format }, 120000)
      const file = result && result.ok && result.data ? path.resolve(String(result.data.path || '')) : ''
      if (file.startsWith(path.resolve(EXPORTS_DIR) + path.sep)) shell.showItemInFolder(file)
      return result
    } catch (error) {
      return { ok: false, error: String((error && error.message) || error) }
    }
  })

  // Som da cena já mixado, para tocar junto com o espelho.
  ipcMain.handle('scene:sound', async (_event, known) => {
    if (!bridge || !bridge.connected) return null
    try {
      const result = await bridge.call('scene_sound', {}, 60000)
      const data = result && result.ok ? result.data : null
      if (!data || !data.path) return null
      const info = { id: data.id, fps: data.fps, frameStart: data.frame_start }
      if (data.id === known) return info
      const file = path.resolve(data.path)
      if (!file.startsWith(path.resolve(AUDIO_DIR) + path.sep)) return null
      return { ...info, bytes: fs.readFileSync(file) }
    } catch {
      return null
    }
  })

  ipcMain.handle('playback:control', async (_event, args) => {
    if (!bridge || !bridge.connected) return { ok: false, error: 'Blender desconectado.' }
    const payload = args && typeof args === 'object' ? args : {}
    const body = { action: payload.action === 'pause' ? 'pause' : 'play', loop: Boolean(payload.loop) }
    if (body.action === 'play' && Number.isFinite(Number(payload.from_frame))) {
      body.from_frame = Math.round(Number(payload.from_frame))
    }
    try {
      const result = await bridge.call('control_playback', body, 6000)
      if (result && result.ok && result.data) {
        playbackLive = { ...(playbackLive || {}), ...result.data }
        emit({ type: 'scene.playback', data: playbackLive })
        scheduleSceneSync(120)
      }
      return result
    } catch (error) {
      return { ok: false, error: String((error && error.message) || error) }
    }
  })

  const seeks = createSeekQueue(async (frame) => {
    if (!bridge || !bridge.connected) throw new Error('Blender desconectado.')
    const result = await bridge.call('set_frame', { frame }, 4000)
    if (result && result.ok && result.data) {
      playbackLive = {
        ...(playbackLive || {}),
        ...result.data,
        playing: Boolean(playbackLive && playbackLive.playing),
      }
      emit({ type: 'scene.playback', data: playbackLive })
    }
    return result
  })

  ipcMain.handle('playback:seek', (_event, frame) => {
    if (!bridge || !bridge.connected) return { ok: false, error: 'Blender desconectado.' }
    const value = Math.round(Number(frame))
    if (!Number.isFinite(value) || value < 1 || value > 100000) {
      return { ok: false, error: 'Frame inválido.' }
    }
    return seeks.seek(value)
  })

  // windowed: o usuário quer mexer com a mão. O motor salva a cena, sai, e o Blender com
  // janela reabre dela; ao fechar a janela, o motor volta sozinho (onEngineExit).
  ipcMain.handle('blender:launch', async (_event, options) => {
    const windowed = Boolean(options && options.windowed)
    if (switching) return { ok: false, error: 'Espere o projeto abrir.' }
    if (agent && agent.running) return { ok: false, error: 'Aguarde o turno terminar para trocar de modo.' }
    if (windowed && bridge && bridge.connected && !engine.running) {
      return { ok: false, error: 'O Blender já está aberto numa janela.' }
    }
    if (windowed) {
      switching = true
      try {
        await engine.stop()
      } finally {
        switching = false
      }
    }
    return startEngine({ headless: !windowed })
  })

  // O OpenCode de verdade num terminal embutido. Uma conversa por vez: abrir de novo encerra
  // a anterior e troca o servidor de tools e o token.
  ipcMain.handle('opencode:open', async (_event, size) => {
    const exe = findOpencode()
    if (!exe) return { ok: false, code: 'OPENCODE_MISSING', error: 'O OpenCode não está instalado.' }
    if (!bridge.connected || switching) return { ok: false, error: 'O motor do Blender ainda não está ligado.' }
    const { server, instructions } = await agent.serveOpencode()
    closeTerminal()
    directServer = server
    const wanted = config.provider === 'opencode' && config.model ? config.model : DIRECT_MODEL
    const patience = new Promise((resolve) => setTimeout(resolve, 8000, null))
    const model = pickFreeModel(wanted, await Promise.race([opencodeModels(), patience]))
    try {
      const { cwd, env, args } = directSpec({ base: path.join(STATE_DIR, 'opencode'), model, server, instructions })
      const { cols, rows } = terminalSize(size)
      const child = require('node-pty').spawn(exe, args, { name: 'xterm-256color', cwd, env, cols, rows })
      terminal = child
      terminalModel = model
      // Junta o que chega em 30 ms: menos idas à tela, sem atraso que se note.
      let pending = ''
      let timer = null
      child.onData((data) => {
        pending += data
        timer =
          timer ||
          setTimeout(() => {
            if (terminal === child) sendTerminal('terminal:data', pending)
            pending = ''
            timer = null
          }, 30)
      })
      child.onExit(({ exitCode }) => {
        if (terminal !== child) return
        terminal = null
        sendTerminal('terminal:exit', exitCode)
      })
      return { ok: true, model }
    } catch (error) {
      closeTerminal()
      return { ok: false, error: 'O terminal não abriu: ' + String((error && error.message) || error) }
    }
  })

  // Foto para a conversa do OpenCode. Quem escreve o pedido e envia é o usuário.
  ipcMain.handle('terminal:attach', async (_event, images) => {
    const child = terminal
    if (!child || switching) return { ok: false, error: 'Espere a conversa do OpenCode abrir.' }
    const saved = saveReferenceImages(images, REFERENCES_DIR)
    if (!saved.ok) return { ok: false, error: saved.error.message }
    if (!saved.images.length) return { ok: false, error: 'Nenhuma foto chegou.' }
    for (const paste of pasteFiles(saved.images.map((image) => image.path))) {
      if (terminal !== child) return { ok: false, error: 'A conversa foi encerrada antes de a foto chegar.' }
      child.write(paste)
      // Ele lê o arquivo antes de numerar; sem a pausa a ordem das fotos poderia trocar.
      await new Promise((resolve) => setTimeout(resolve, 250))
    }
    agent.attachDirect(saved.images)
    const listing = modelListing && (await Promise.race([modelListing, new Promise((resolve) => setTimeout(resolve, 500, null))]))
    const known = listing && listing.ok && listing.info.find((item) => item.name === terminalModel)
    return { ok: true, count: saved.images.length, blind: Boolean(known && !known.vision) }
  })

  ipcMain.on('terminal:input', (_event, data) => {
    if (terminal && typeof data === 'string') terminal.write(data)
  })

  ipcMain.on('terminal:resize', (_event, size) => {
    const { cols, rows } = terminalSize(size)
    if (terminal) terminal.resize(cols, rows)
  })

  ipcMain.handle('setup:check', () => refreshSetup())

  ipcMain.handle('setup:install', (_event, basicsOnly) => installNow(Boolean(basicsOnly)))
}

function sendTerminal(channel, payload) {
  if (win && !win.isDestroyed()) win.webContents.send(channel, payload)
}

function terminalSize(size) {
  const clamp = (value, low, high, fallback) =>
    Number.isInteger(value) ? Math.min(high, Math.max(low, value)) : fallback
  return { cols: clamp(size && size.cols, 20, 400, 80), rows: clamp(size && size.rows, 5, 200, 30) }
}

function closeTerminal() {
  const child = terminal
  terminal = null
  if (child) child.kill()
  if (directServer) directServer.close()
  directServer = null
}

// Uma consulta por abertura do app; se falhar, a próxima conversa tenta de novo.
let modelListing = null
function opencodeModels() {
  modelListing =
    modelListing ||
    listOpencodeModels().then((result) => {
      if (!result.ok) modelListing = null
      return result
    })
  return modelListing
}

async function lookForUpdate() {
  // A do package.json: rodando pelo código, app.getVersion() pode ser a do Electron.
  const found = await checkUpdate({ current: require('../package.json').version })
  if (!found || quitting) return
  updateInfo = found
  emit({ type: 'update.available', data: found })
}

// No caminho padrão ninguém precisa abrir os Ajustes: o que faltar é baixado ao abrir o app.
async function prepareMachine() {
  const status = await refreshSetup()
  if (config.provider === 'ollama') return
  if (findOpencode()) void opencodeModels()
  if (status.items.some((item) => item.basic && item.installable && item.state !== 'ok')) await installNow(true)
}

async function installNow(basicsOnly) {
  if (installing) return { ok: false, error: 'A instalação já está rodando.' }
  installing = true
  try {
    setupStatus = await installMissing({
      getConfig: () => {
        config = loadConfig()
        return config
      },
      basicsOnly,
      onStatus: (status) => emit({ type: 'setup.status', data: (setupStatus = status) }),
      onProgress: (step) => {
        emit({ type: 'setup.progress', data: step })
        // Blender chegou: o espelho liga já, sem esperar os downloads que faltam.
        if (step.id !== 'blender' || step.phase !== 'pronto') return
        config = loadConfig()
        emit({ type: 'settings.updated', data: publicConfig(config) })
        if (!bridge.connected) startEngine()
      },
    })
    emit({ type: 'setup.status', data: setupStatus })
    emit({ type: 'settings.updated', data: publicConfig(config) })
    if (!bridge.connected) startEngine()
    warmModels()
    return { ok: true, status: setupStatus }
  } catch (error) {
    return { ok: false, error: String((error && error.message) || error) }
  } finally {
    installing = false
  }
}

async function refreshSetup() {
  setupStatus = await checkMachine(config)
  emit({ type: 'setup.status', data: setupStatus })
  return setupStatus
}

function blenderLaunchCommand() {
  const { ok, error = '' } = launchSpec(config && config.blenderPath)
  return { ok, error }
}

function startEngine({ headless = true } = {}) {
  engineStartedAt = now()
  const result = engine.start({ headless, env: projects.activeId ? { MESHLOOM_SCENE: projects.scenePath() } : {} })
  if (bridge) bridge.retryNow()
  return result
}

function onEngineExit() {
  if (quitting || switching) return
  // Fechou a janela ou o motor caiu: sobe outro, que reabre a sessão salva. Se morreu
  // logo ao nascer, insistir só repetiria a falha.
  if (now() - engineStartedAt < 15000) {
    emit({
      type: 'error',
      data: { scope: 'blender', message: 'O Blender fechou logo ao abrir.', hint: 'Confira o caminho do Blender em Ajustes.' },
    })
    return
  }
  startEngine()
}

app.on('second-instance', () => {
  if (win) {
    if (win.isMinimized()) win.restore()
    win.focus()
  }
})

// O load frio custa 12-32 s por modelo e o prefill do prompt de sistema outros
// 37 s na RTX 4060. Pagar isso no arranque troca o custo pelo tempo que o usuário
// leva para escrever o primeiro pedido. O prompt de sistema só existe com o
// Blender conectado, então a segunda passada aquece o prefill de verdade.
let warmedWithContext = false
function warmModels() {
  if (!agent) return
  void agent.warm().then((result) => {
    if (result && result.ok && result.warmed && result.warmed.some((entry) => entry.primed)) {
      warmedWithContext = true
    }
    if (agent && !agent.running) {
      emit({ type: 'agent.status', ts: Date.now(), data: { phase: 'idle' } })
    }
  })
}

app.whenReady().then(() => {
  electronSession.defaultSession.setPermissionRequestHandler((_wc, _permission, callback) => callback(false))
  config = loadConfig()
  eventLog = new EventLog(path.join(app.getPath('userData'), 'meshloom.db'))
  const latest = eventLog.latestSession()
  let projectError = ''
  try {
    projects.boot({ legacyScene: path.join(STATE_DIR, 'session.blend'), sessionId: latest ? latest.id : '' })
    sessionInfo = projectSession()
  } catch (error) {
    // Sem projetos o app segue como antes: a cena única, em session.blend.
    projectError = String((error && error.message) || error)
    projects.activeId = ''
    sessionInfo = latest ? { ...latest, model: config.model } : newSessionInfo()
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
  if (projectError) {
    setTimeout(() => emit({ type: 'error', data: { scope: 'projetos', message: 'Os projetos não abriram: ' + projectError, hint: 'A cena de sempre continua aberta. Confira o espaço em disco.' } }), 1500)
  }
  setupIpc()
  createWindow()
  wireBridge()
  wireMirror()
  void warmModels()
  void prepareMachine()
  if (updatesEnabled()) {
    void lookForUpdate()
    setInterval(lookForUpdate, EVERY_MS).unref()
  }
  // Só sobe motor próprio se nenhum Blender já estiver atendendo.
  void bridge.waitForConnection(1500).then((ok) => {
    if (!ok && !quitting) startEngine()
  })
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
  if (win && !win.isDestroyed()) win.hide()
  try {
    saveCover()
    if (meshWeights) meshWeights.abort()
    if (agent) await agent.stopAndWait(1500)
    closeTerminal()
    if (bridge) bridge.stop()
    if (mirror) mirror.stop()
    await engine.stop()
    if (eventLog) {
      eventLog.endSession(sessionInfo.id, config.model)
      eventLog.close()
    }
  } finally {
    app.exit(0)
  }
})
