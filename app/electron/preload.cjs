const { contextBridge, ipcRenderer } = require('electron')

let frameHandler = null
let pendingFrame = null
let mirrorPort = null

function deliverFrame(frame) {
  if (frameHandler) {
    frameHandler(frame)
  } else {
    pendingFrame = frame
  }
}

ipcRenderer.on('mirror-port', (event) => {
  const port = event.ports && event.ports[0]
  if (!port) return
  mirrorPort = port
  port.onmessage = (message) => {
    const data = message.data || {}
    if (data.type !== 'frame' || !data.frame) return
    try {
      deliverFrame({
        width: data.width,
        height: data.height,
        seq: data.seq,
        buffer: new Uint8ClampedArray(data.frame),
      })
    } finally {
      try {
        port.postMessage({ type: 'frame-ack' })
      } catch {
        // Port already closed; the next connection re-syncs.
      }
    }
  }
  port.start()
})

contextBridge.exposeInMainWorld('meshloom', {
  init: () => ipcRenderer.invoke('app:init'),
  send: (text, images) => ipcRenderer.invoke('agent:send', text, images),
  stop: () => ipcRenderer.invoke('agent:stop'),
  listProjects: () => ipcRenderer.invoke('projects:list'),
  createProject: (name) => ipcRenderer.invoke('projects:create', name),
  openProject: (id) => ipcRenderer.invoke('projects:open', id),
  renameProject: (id, name) => ipcRenderer.invoke('projects:rename', id, name),
  removeProject: (id) => ipcRenderer.invoke('projects:remove', id),
  newSession: () => ipcRenderer.invoke('session:new'),
  readArtifact: (filePath) => ipcRenderer.invoke('artifact:read', filePath),
  getSettings: () => ipcRenderer.invoke('settings:get'),
  saveSettings: (settings) => ipcRenderer.invoke('settings:save', settings),
  openUpdate: () => ipcRenderer.invoke('update:open'),
  openKeyPage: (service) => ipcRenderer.invoke('service:key-page', service),
  listModels: (draft) => ipcRenderer.invoke('models:list', draft),
  meshStatus: (force) => ipcRenderer.invoke('mesh:status', force),
  meshWeightsDownload: () => ipcRenderer.invoke('mesh:weights:download'),
  meshWeightsCancel: () => ipcRenderer.invoke('mesh:weights:cancel'),
  retryBlender: () => ipcRenderer.invoke('blender:retry'),
  launchBlender: (options) => ipcRenderer.invoke('blender:launch', options),
  openOpencode: (size) => ipcRenderer.invoke('opencode:open', size),
  terminalAttach: (images) => ipcRenderer.invoke('terminal:attach', images),
  terminalInput: (data) => ipcRenderer.send('terminal:input', data),
  terminalResize: (size) => ipcRenderer.send('terminal:resize', size),
  onTerminal: ({ data, exit }) => {
    const onData = (_event, payload) => data(payload)
    const onExit = (_event, code) => exit(code)
    ipcRenderer.on('terminal:data', onData)
    ipcRenderer.on('terminal:exit', onExit)
    return () => {
      ipcRenderer.removeListener('terminal:data', onData)
      ipcRenderer.removeListener('terminal:exit', onExit)
    }
  },
  setupCheck: () => ipcRenderer.invoke('setup:check'),
  setupInstall: (basicsOnly) => ipcRenderer.invoke('setup:install', basicsOnly),
  sceneOrbit: (args) => ipcRenderer.invoke('scene:orbit', args),
  scenePick: (args) => ipcRenderer.invoke('scene:pick', args),
  sceneDragBegin: (args) => ipcRenderer.invoke('scene:drag-begin', args),
  sceneDragMove: (args) => ipcRenderer.invoke('scene:drag-move', args),
  sceneDragEnd: (args) => ipcRenderer.invoke('scene:drag-end', args),
  sceneForm: (name) => ipcRenderer.invoke('scene:form', name),
  sceneEdit: (tool, args) => ipcRenderer.invoke('scene:edit', { tool, args }),
  sceneHistory: (direction) => ipcRenderer.invoke('scene:history', direction),
  sceneExport: (format) => ipcRenderer.invoke('scene:export', format),
  sceneSound: (known) => ipcRenderer.invoke('scene:sound', known),
  playbackControl: (args) => ipcRenderer.invoke('playback:control', args),
  playbackSeek: (frame) => ipcRenderer.invoke('playback:seek', frame),
  onEvent: (callback) => {
    const handler = (_event, payload) => callback(payload)
    ipcRenderer.on('runtime:event', handler)
    return () => ipcRenderer.removeListener('runtime:event', handler)
  },
  onFrame: (callback) => {
    frameHandler = callback
    if (pendingFrame) {
      callback(pendingFrame)
      pendingFrame = null
    }
    return () => {
      frameHandler = null
    }
  },
})
