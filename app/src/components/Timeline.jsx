import { useCallback, useEffect, useRef, useState } from 'react'
import Icon from './Icons.jsx'
import { useAdvanced } from '../lib/advanced.js'
import { fmtDuration, fmtInt } from '../lib/format.js'
import { playbackView } from '../state.js'
import { useSceneSound } from '../lib/sceneSound.js'

const SEEK_MS = 55

export default function Timeline({ state, onError }) {
  const view = playbackView(state)
  const advanced = useAdvanced()
  const [requested, setRequested] = useState(null)
  const [loop, setLoop] = useState(true)
  const [muted, setMuted] = useState(false)
  useSceneSound(state.playback, muted)
  const [scrub, setScrub] = useState(null)
  const seek = useRef({ frame: null, timer: 0 })

  const playing = requested === null ? Boolean(view?.playing) : requested

  useEffect(() => {
    if (!view) {
      if (requested !== null) setRequested(null)
      if (scrub !== null) setScrub(null)
      return undefined
    }
    if (requested !== null && view.playing === requested) setRequested(null)
    if (scrub !== null && view.frame === scrub) setScrub(null)
    return undefined
  }, [view, requested, scrub])

  useEffect(
    () => () => {
      if (seek.current.timer) clearTimeout(seek.current.timer)
    },
    []
  )

  const report = useCallback(
    (message) => {
      if (onError) onError('linha do tempo', message, 'Reproduza pela própria linha do tempo do Blender.')
    },
    [onError]
  )

  const control = useCallback(
    (args, expect) => {
      setRequested(expect)
      window.meshloom
        .playbackControl(args)
        .then((result) => {
          if (result && result.ok) return
          setRequested(null)
          report((result && (result.message || result.error)) || 'Falha ao controlar a reprodução.')
        })
        .catch((error) => {
          setRequested(null)
          report(String((error && error.message) || error))
        })
    },
    [report]
  )

  const flush = useCallback(() => {
    const current = seek.current
    if (current.timer) {
      clearTimeout(current.timer)
      current.timer = 0
    }
    if (current.frame === null) return
    const frame = current.frame
    current.frame = null
    window.meshloom.playbackSeek(frame).catch(() => {})
  }, [])

  const queueSeek = useCallback(
    (frame) => {
      seek.current.frame = frame
      if (!seek.current.timer) seek.current.timer = setTimeout(flush, SEEK_MS)
    },
    [flush]
  )

  const pause = useCallback(() => {
    if (!playing) return
    control({ action: 'pause', loop }, false)
  }, [control, loop, playing])

  if (!view) return null

  const frame = scrub === null ? view.frame : Math.min(Math.max(scrub, view.frameStart), view.frameEnd)
  const span = view.frameEnd - view.frameStart
  const pct = span > 0 ? ((frame - view.frameStart) / span) * 100 : 0

  const toggle = () => {
    const args = { action: playing ? 'pause' : 'play', loop }
    if (!playing && frame >= view.frameEnd) args.from_frame = view.frameStart
    control(args, !playing)
  }

  const toggleLoop = () => {
    const next = !loop
    setLoop(next)
    if (!playing) return
    window.meshloom.playbackControl({ action: 'play', loop: next }).catch(() => {})
  }

  return (
    <div className="vp-timeline">
      <button
        type="button"
        className={`tl-key tl-play${playing ? ' is-on' : ''}`}
        onClick={toggle}
        title={playing ? 'Pausar' : 'Reproduzir'}
        aria-label={playing ? 'Pausar' : 'Reproduzir'}
        aria-pressed={playing}
      >
        <Icon name={playing ? 'pause' : 'play'} size={13} />
      </button>
      <b className="tl-num">{advanced ? fmtInt(frame) : fmtDuration((frame - view.frameStart) / view.fps)}</b>
      <input
        className="tl-range"
        type="range"
        min={view.frameStart}
        max={view.frameEnd}
        step={1}
        value={frame}
        style={{ '--tl-pct': `${pct.toFixed(2)}%` }}
        onChange={(event) => {
          const next = Number(event.target.value)
          if (!Number.isFinite(next)) return
          setScrub(next)
          queueSeek(next)
        }}
        onPointerDown={pause}
        onPointerUp={flush}
        onBlur={flush}
        title={`${fmtDuration(view.at)} de ${fmtDuration(view.seconds)}`}
        aria-label={advanced ? 'Quadro' : 'Momento da animação'}
      />
      <span className="tl-num tl-total">{advanced ? fmtInt(view.frameEnd) : fmtDuration(view.seconds)}</span>
      {advanced && (
        <>
          <span className="tl-chip">{fmtDuration(view.seconds)}</span>
          <span className="tl-chip">{view.fps} fps</span>
        </>
      )}
      <button
        type="button"
        className={`tl-key tl-loop${loop ? ' is-on' : ''}`}
        onClick={toggleLoop}
        title="Repetir ao chegar no fim"
        aria-label="Repetir"
        aria-pressed={loop}
      >
        <Icon name="repeat" size={12} />
      </button>
      <button
        type="button"
        className={`tl-key tl-loop${muted ? '' : ' is-on'}`}
        onClick={() => setMuted(!muted)}
        title={muted ? 'Ligar o som' : 'Silenciar'}
        aria-label={muted ? 'Ligar o som' : 'Silenciar'}
        aria-pressed={!muted}
      >
        <Icon name={muted ? 'mute' : 'sound'} size={12} />
      </button>
    </div>
  )
}
