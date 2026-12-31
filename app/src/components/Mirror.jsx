import { useCallback, useEffect, useRef, useState } from 'react'
import Icon from './Icons.jsx'
import SceneActions from './SceneActions.jsx'
import Timeline from './Timeline.jsx'
import { activeTool, sceneView } from '../state.js'
import { useAdvanced } from '../lib/advanced.js'
import { plainName, toolLabel, toolTarget } from '../lib/plain.js'
import { describeCall, fmtInt, fmtMs } from '../lib/format.js'

export default function Mirror({ state, onRetry, onLaunch, onOpenSettings, onError }) {
  const canvasRef = useRef(null)
  const hasFrameRef = useRef(false)
  const orbit = useRef({ az: 0, el: 0, zoom: 1, panX: 0, panY: 0, timer: 0 })
  const drag = useRef(null)
  const [fps, setFps] = useState(0)
  const [hasFrame, setHasFrame] = useState(false)
  const { mirror, blender, stats, blenderCommand } = state
  const scene = sceneView(state)
  const tool = activeTool(state)
  const connected = Boolean(blender?.connected)
  const advanced = useAdvanced()
  const selected = scene?.selection && scene.selection.length ? scene.selection[0] : ''

  const flushOrbit = useCallback(() => {
    const pending = orbit.current
    pending.timer = 0
    const args = {}
    if (pending.az) args.azimuth_deg = pending.az
    if (pending.el) args.elevation_deg = pending.el
    if (pending.zoom !== 1) args.zoom = pending.zoom
    if (pending.panX || pending.panY) args.pan_px = [pending.panX, pending.panY]
    pending.az = 0
    pending.el = 0
    pending.zoom = 1
    pending.panX = 0
    pending.panY = 0
    if (!Object.keys(args).length) return
    window.meshloom.sceneOrbit(args).catch(() => {})
  }, [])

  const queueOrbit = useCallback(
    (patch) => {
      const pending = orbit.current
      if (patch.az) pending.az += patch.az
      if (patch.el) pending.el += patch.el
      if (patch.zoom) pending.zoom *= patch.zoom
      if (patch.panX) pending.panX += patch.panX
      if (patch.panY) pending.panY += patch.panY
      if (!pending.timer) pending.timer = setTimeout(flushOrbit, 70)
    },
    [flushOrbit]
  )

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return undefined
    const onWheel = (event) => {
      event.preventDefault()
      queueOrbit({ zoom: Math.exp(-event.deltaY * 0.0015) })
    }
    canvas.addEventListener('wheel', onWheel, { passive: false })
    return () => canvas.removeEventListener('wheel', onWheel)
  }, [queueOrbit])

  const flushDrag = useCallback(() => {
    const current = drag.current
    if (!current || current.mode !== 'object') return Promise.resolve()
    if (current.timer) {
      clearTimeout(current.timer)
      current.timer = 0
    }
    const dx = current.dx
    const dy = current.dy
    current.dx = 0
    current.dy = 0
    if (!dx && !dy) return Promise.resolve()
    return window.meshloom.sceneDragMove({ dx_px: dx, dy_px: dy }).catch(() => {})
  }, [])

  const finishDrag = useCallback(
    async (current) => {
      await flushDrag()
      if (drag.current !== current) return
      drag.current = null
      if (canvasRef.current) canvasRef.current.style.cursor = ''
      window.meshloom.sceneDragEnd({}).catch(() => {})
    },
    [flushDrag]
  )

  const pickCoords = (event) => {
    const rect = event.currentTarget.getBoundingClientRect()
    const canvas = canvasRef.current
    if (!rect.width || !rect.height || !canvas) return null
    const scale = Math.min(rect.width / canvas.width, rect.height / canvas.height)
    const drawnW = canvas.width * scale
    const drawnH = canvas.height * scale
    const left = rect.left + (rect.width - drawnW) / 2
    const top = rect.top + (rect.height - drawnH) / 2
    const u = (event.clientX - left) / drawnW
    const v = (event.clientY - top) / drawnH
    if (u < 0 || u > 1 || v < 0 || v > 1) return null
    return { u, v }
  }

  const onPointerDown = (event) => {
    if (!mirror?.connected) return
    event.currentTarget.setPointerCapture(event.pointerId)
    const pan = event.shiftKey || event.button === 1 || event.button === 2
    const current = {
      id: event.pointerId,
      x: event.clientX,
      y: event.clientY,
      moved: 0,
      pan,
      mode: pan ? 'orbit' : 'pending',
      dx: 0,
      dy: 0,
      timer: 0,
      released: false,
    }
    drag.current = current
    if (event.button === 2) event.preventDefault()
    if (pan) return
    const coords = pickCoords(event)
    if (!coords) {
      current.mode = 'orbit'
      return
    }
    window.meshloom
      .sceneDragBegin(coords)
      .then((result) => {
        if (drag.current !== current) return
        const name = result && result.ok && result.data ? result.data.dragging : null
        if (name) {
          current.mode = 'object'
          current.object = name
          if (canvasRef.current) canvasRef.current.style.cursor = 'grabbing'
          if (current.dx || current.dy) {
            current.timer = setTimeout(() => {
              current.timer = 0
              flushDrag()
            }, 0)
          }
          if (current.released) finishDrag(current)
          return
        }
        current.mode = 'orbit'
        if (current.dx || current.dy) {
          queueOrbit({ az: current.dx * 0.35, el: current.dy * 0.3 })
          current.dx = 0
          current.dy = 0
        }
        if (current.released) drag.current = null
      })
      .catch(() => {
        if (drag.current !== current) return
        current.mode = 'orbit'
        if (current.released) drag.current = null
      })
  }

  const onPointerMove = (event) => {
    const current = drag.current
    if (!current || current.id !== event.pointerId) return
    const dx = event.clientX - current.x
    const dy = event.clientY - current.y
    current.x = event.clientX
    current.y = event.clientY
    current.moved += Math.abs(dx) + Math.abs(dy)
    if (!dx && !dy) return
    if (current.mode === 'orbit') {
      if (current.pan) queueOrbit({ panX: dx, panY: dy })
      else queueOrbit({ az: dx * 0.35, el: dy * 0.3 })
      return
    }
    current.dx += dx
    current.dy += dy
    if (current.mode === 'object' && !current.timer) {
      current.timer = setTimeout(() => {
        current.timer = 0
        flushDrag()
      }, 45)
    }
  }

  const onPointerUp = (event) => {
    const current = drag.current
    if (!current || current.id !== event.pointerId) return
    if (current.mode === 'object') {
      finishDrag(current)
    } else if (current.mode === 'pending') {
      current.released = true
    } else {
      drag.current = null
    }
  }

  const onPointerCancel = () => {
    const current = drag.current
    if (!current) return
    if (current.mode === 'object') finishDrag(current)
    else if (current.mode === 'pending') current.released = true
    else drag.current = null
  }

  useEffect(() => {
    // Um pintor por quadro que chega: sem quadro novo a tela não acorda a placa.
    let raf = 0
    let pending = null
    let frames = 0
    let windowStart = performance.now()
    const unsubscribe = window.meshloom.onFrame((frame) => {
      pending = frame
      frames += 1
      if (!raf) raf = requestAnimationFrame(paint)
    })
    const paint = () => {
      raf = 0
      if (pending) {
        const frame = pending
        pending = null
        const canvas = canvasRef.current
        if (canvas) {
          if (canvas.width !== frame.width || canvas.height !== frame.height) {
            canvas.width = frame.width
            canvas.height = frame.height
          }
          const context = canvas.getContext('2d', { alpha: false })
          try {
            context.putImageData(
              new ImageData(new Uint8ClampedArray(frame.buffer), frame.width, frame.height),
              0,
              0
            )
            if (!hasFrameRef.current) {
              hasFrameRef.current = true
              setHasFrame(true)
            }
          } catch {
            // A malformed frame is dropped; the next one replaces it.
          }
        }
      }
    }
    const meter = setInterval(() => {
      const now = performance.now()
      setFps(Math.round((frames * 10000) / (now - windowStart)) / 10)
      frames = 0
      windowStart = now
    }, 1000)
    return () => {
      clearInterval(meter)
      cancelAnimationFrame(raf)
      unsubscribe()
    }
  }, [])

  const preparing = state.setupStep?.phase === 'instalando' ? state.setupStep : null

  const launch = () => {
    if (blenderCommand && blenderCommand.ok === false) {
      onOpenSettings()
      return
    }
    onLaunch()
  }

  return (
    <div className={`viewport ${connected ? 'is-live' : 'is-offline'}`}>
      <canvas
        ref={canvasRef}
        className="mirror-canvas"
        width={640}
        height={360}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerCancel}
        onContextMenu={(event) => event.preventDefault()}
      />
      <span className="vp-vignette" />

      <div className="vp-head">
        <div className="vp-title">
          <span className={`live-dot ${mirror?.connected && hasFrame ? 'on' : ''}`} />
          <div className="vp-title-copy">
            <span className="eyebrow">{advanced ? 'viewport' : 'sua cena'}</span>
            <span className="vp-scene">
              {advanced
                ? `${scene?.scene || 'Blender'}${mirror?.connected ? ' · ao vivo' : ' · espelho off'}`
                : mirror?.connected
                  ? 'Ao vivo'
                  : 'Sem imagem'}
            </span>
          </div>
        </div>
        <div className="vp-badges">
          {selected && <span className="vp-chip is-sel">{advanced ? selected : plainName(selected)}</span>}
          {advanced && (
            <>
              <span className="vp-chip">
                {mirror?.width || 640}×{mirror?.height || 360}
              </span>
              <span
                className={`vp-chip ${!fps || fps >= 8 ? 'good' : ''}`}
                title="Com a cena parada o Blender não redesenha, para não gastar a placa de vídeo."
              >
                {fps ? `${String(fps).replace('.', ',')} fps` : 'parado'}
              </span>
            </>
          )}
          {advanced && stats?.capture_ms !== undefined && (
            <span className="vp-chip">{fmtMs(stats.capture_ms)}</span>
          )}
        </div>
        {connected && <SceneActions state={state} />}
      </div>

      {tool && (
        <div className="vp-op">
          <i className="op-pulse" />
          <b>{advanced ? tool.tool : toolLabel(tool.tool)}</b>
          <span>{advanced ? describeCall(tool.tool, tool.args) : toolTarget(tool.args)}</span>
        </div>
      )}

      {!connected && (
        <div className="vp-offline">
          <div className="vp-offline-card">
            <span className="vp-offline-icon">
              <Icon name="display" size={19} />
            </span>
            <div className="vp-offline-copy">
              <b>{preparing ? 'Preparando o Meshloom, só na primeira vez' : 'Motor do Blender desligado'}</b>
              <span>
                {preparing
                  ? `${(state.setup?.items || []).find((item) => item.id === preparing.id)?.label || preparing.id}: ${preparing.detail || 'baixando'}`
                  : blender?.lastError || 'O Blender ainda está ligando.'}
              </span>
            </div>
            <div className="vp-offline-actions">
              <button type="button" className="btn-ghost" onClick={onRetry}>
                <Icon name="refresh" size={11} />
                Reconectar
              </button>
              <button type="button" className="btn-solid" onClick={launch}>
                <Icon name="play" size={11} />
                Ligar o motor
              </button>
            </div>
            {blenderCommand && blenderCommand.ok === false && (
              <span className="vp-offline-hint">{blenderCommand.error}</span>
            )}
          </div>
        </div>
      )}

      {connected && !hasFrame && (
        <div className="vp-wait">
          <i className="mini-spinner" />
          preparando a vista; na primeira vez leva alguns segundos
        </div>
      )}

      <Timeline state={state} onError={onError} />

      <div className="vp-foot">
        <div className="vp-foot-left">
          {advanced && <span className="vp-chip">Blender {blender?.blender || '—'}</span>}
          {advanced && scene && <span className="vp-chip">{scene.units ? scene.units.toLowerCase() : 'metros'} · z-up</span>}
        </div>
        <div className="vp-foot-right">
          {advanced && scene && <span className="vp-chip">rev {fmtInt(scene.rev)}</span>}
          {scene && (
            <span className="vp-chip">
              {fmtInt(scene.objectCount)} {advanced ? 'objetos' : scene.objectCount === 1 ? 'peça' : 'peças'}
            </span>
          )}
          {advanced && scene && <span className="vp-chip">{fmtInt(scene.tris)} tris</span>}
        </div>
      </div>
    </div>
  )
}
