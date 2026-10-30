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
  send: (text) => ipcRenderer.invoke('agent:send', text),
  stop: () => ipcRenderer.invoke('agent:stop'),
  newSession: () => ipcRenderer.invoke('session:new'),
  readArtifact: (filePath) => ipcRenderer.invoke('artifact:read', filePath),
  getSettings: () => ipcRenderer.invoke('settings:get'),
  saveSettings: (settings) => ipcRenderer.invoke('settings:save', settings),
  listModels: (draft) => ipcRenderer.invoke('models:list', draft),
  retryBlender: () => ipcRenderer.invoke('blender:retry'),
  launchBlender: () => ipcRenderer.invoke('blender:launch'),
  sceneOrbit: (args) => ipcRenderer.invoke('scene:orbit', args),
  scenePick: (args) => ipcRenderer.invoke('scene:pick', args),
  sceneDragBegin: (args) => ipcRenderer.invoke('scene:drag-begin', args),
  sceneDragMove: (args) => ipcRenderer.invoke('scene:drag-move', args),
  sceneDragEnd: (args) => ipcRenderer.invoke('scene:drag-end', args),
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
