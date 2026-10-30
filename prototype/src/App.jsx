import { useEffect, useReducer, useRef, useState } from 'react'
import { ChairScene } from './scene.js'
import { DemoEngine, stamp } from './engine.js'
import { CHAPTERS, CORRECTION_TEXT, DURATION } from './timeline.js'
import ChatThread from './components/ChatThread.jsx'
import Inspector from './components/Inspector.jsx'

const EMPTY = {
  now: 0,
  duration: DURATION,
  playing: false,
  started: false,
  ended: false,
  paused: false,
  pacing: 'normal',
  status: { code: 'READY', label: 'Preparando palco', detail: 'inicializando a cena', tone: 'idle' },
  rev: 18,
  chat: [],
  feed: [],
  plan: { visible: false, items: [] },
  tree: null,
  activeTools: [],
  queue: [],
  captures: [],
  checkpoints: [],
  validations: [],
  frames: null,
  final: null,
  anim: { playing: false, frame: 1 },
  stats: { fps: 0, tris: 0 },
  grid: true,
  selected: null,
  camera: 'intro',
  annotation: '',
  mirrorOp: null,
  flash: 0,
  context: { blocks: [], total: 0, digest: '', prompt: '', tools: [], lastUser: '' },
  toast: null,
  exportInfo: null,
  exporting: false,
  hasCorrectionMessage: false,
  branchAt: null,
  dims: { w: 0.74, d: 0.62, h: 0.84 },
  deep: false,
}

const PACING_OPTIONS = [
  ['instant', 'Inst.'],
  ['normal', '1×'],
  ['cinematic', 'Cine.'],
]

const CAMERA_OPTIONS = [
  ['wide', '3/4'],
  ['front', 'Frente'],
  ['drawers', 'Gavetas'],
]

function useEngineState(engine) {
  const [, force] = useReducer((value) => value + 1, 0)
  useEffect(() => {
    if (!engine) return undefined
    return engine.subscribe(force)
  }, [engine])
  return engine?.state
}

function countMeshes(node) {
  if (!node) return 0
  let count = node.type === 'mesh' ? 1 : 0
  for (const child of node.children) count += countMeshes(child)
  return count
}

function formatTris(value) {
  return new Intl.NumberFormat('pt-BR').format(value || 0)
}

function BrandMark() {
  return (
    <svg className="brand-mark" viewBox="0 0 32 32" width="30" height="30" aria-hidden="true">
      <rect x="2.5" y="2.5" width="27" height="27" rx="8" fill="none" stroke="currentColor" strokeOpacity=".28" />
      <path d="M9 22V10.5l7 6 7-6V22" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="23.5" cy="8.5" r="1.6" fill="currentColor" />
    </svg>
  )
}

function PlayIcon({ size = 14 }) {
  return <svg viewBox="0 0 16 16" width={size} height={size} aria-hidden="true"><path d="M5 3.4 12.4 8 5 12.6Z" fill="currentColor" /></svg>
}

function PauseIcon({ size = 14 }) {
  return <svg viewBox="0 0 16 16" width={size} height={size} aria-hidden="true"><path d="M5 3.5v9M11 3.5v9" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" /></svg>
}

function RestartIcon() {
  return (
    <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
      <path d="M3.2 7.2A5 5 0 1 1 4.6 11.4" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
      <path d="M3 3.4v4.1h4.1" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function SendIcon() {
  return (
    <svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true">
      <path d="M8 12.6V3.4M4.1 7.3 8 3.4l3.9 3.9" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function TopBar({ state, engine }) {
  const status = state.status
  const playLabel = state.ended ? 'Rever' : state.playing ? 'Pausar' : 'Retomar'
  return (
    <header className="topbar">
      <div className="brand">
        <BrandMark />
        <div className="brand-copy">
          <span className="brand-name">Meshloom</span>
          <span className="brand-sub">workspace de agentes 3D</span>
        </div>
      </div>

      <div className="top-center">
        <span className="proto-tag">protótipo · replay</span>
        <div className={`status-pill ${status.tone}`} title={status.detail}>
          <span className="status-dot" />
          <span className="status-label">{status.label}</span>
          {status.detail && <span className="status-detail">{status.detail}</span>}
        </div>
      </div>

      <div className="top-actions">
        <div className="pacing-switch" role="group" aria-label="Ritmo do replay">
          <span className="pacing-label">ritmo</span>
          {PACING_OPTIONS.map(([key, label]) => (
            <button
              key={key}
              className={state.pacing === key ? 'is-active' : ''}
              onClick={() => engine?.setPacing(key)}
              title={key === 'instant' ? 'Instantâneo · 0 ms' : key === 'normal' ? '1× · 500 ms' : 'Cinemático · 1.200 ms'}
            >
              {label}
            </button>
          ))}
        </div>
        <button className="icon-btn" onClick={() => engine?.restart()} title="Reiniciar replay">
          <RestartIcon />
        </button>
        <button className="primary-btn" onClick={() => engine?.togglePlay()}>
          {state.playing ? <PauseIcon /> : <PlayIcon />}
          <span>{playLabel}</span>
        </button>
      </div>
    </header>
  )
}

function Scrubber({ now, duration, onSeek }) {
  const [drag, setDrag] = useState(null)
  const value = drag ?? now
  const commit = () => {
    if (drag != null) {
      onSeek(drag)
      setDrag(null)
    }
  }
  return (
    <div className="scrub">
      <div className="scrub-track">
        <div className="scrub-fill" style={{ width: `${(value / duration) * 100}%` }} />
        {CHAPTERS.map((chapter) => (
          <span key={chapter.label} className="scrub-tick" style={{ left: `${(chapter.at / duration) * 100}%` }} />
        ))}
      </div>
      <input
        type="range"
        min="0"
        max={duration}
        step="0.02"
        value={value}
        aria-label="Linha do tempo do replay"
        onChange={(event) => setDrag(Number(event.target.value))}
        onPointerDown={(event) => setDrag(Number(event.currentTarget.value))}
        onPointerUp={commit}
        onTouchEnd={commit}
        onKeyUp={commit}
      />
    </div>
  )
}

function Timeline({ state, engine }) {
  const activeChapter = CHAPTERS.reduce((acc, chapter, index) => (chapter.at <= state.now + 0.01 ? index : acc), 0)
  const jump = (index) => {
    const target = index === CHAPTERS.length - 1 ? DURATION : Math.min(DURATION, CHAPTERS[index].at + 0.7)
    engine?.seek(target)
  }
  return (
    <div className="timeline">
      <div className="tl-main">
        <button className="tl-play" onClick={() => engine?.togglePlay()} title={state.playing ? 'Pausar' : 'Retomar'}>
          {state.playing ? <PauseIcon size={13} /> : <PlayIcon size={13} />}
        </button>
        <div className="tl-time"><b>{stamp(state.now)}</b><span>{stamp(state.duration)}</span></div>
        <Scrubber now={state.now} duration={state.duration} onSeek={(value) => engine?.seek(value)} />
        <div className={`tl-state ${state.playing ? 'is-live' : ''}`}>
          <span className="tl-dot" />
          {state.playing ? 'reproduzindo' : state.ended ? 'fim' : 'pausado'}
        </div>
      </div>
      <div className="chapters">
        {CHAPTERS.map((chapter, index) => (
          <button key={chapter.label} className={index === activeChapter ? 'is-active' : ''} onClick={() => jump(index)}>
            <span className="chapter-index">{String(index + 1).padStart(2, '0')}</span>
            <span>{chapter.label}</span>
          </button>
        ))}
      </div>
    </div>
  )
}

export default function App() {
  const mountRef = useRef(null)
  const sceneRef = useRef(null)
  const engineRef = useRef(null)
  const textareaRef = useRef(null)
  const [engine, setEngine] = useState(null)
  const state = useEngineState(engine)
  const [draft, setDraft] = useState('')
  const [lightbox, setLightbox] = useState(null)
  const [tab, setTab] = useState('scene')
  const S = state || EMPTY

  useEffect(() => {
    if (!mountRef.current) return undefined
    const scene = new ChairScene(mountRef.current, {
      onStats: (stats) => engineRef.current?.onStats(stats),
      onAnimFrame: (frame) => engineRef.current?.onAnimFrame(frame),
    })
    sceneRef.current = scene
    const demo = new DemoEngine(scene)
    engineRef.current = demo
    window.__meshloom = { engine: demo, scene }
    setEngine(demo)
    const hashTime = Number.parseFloat(new URLSearchParams(window.location.hash.slice(1)).get('t') || '')
    if (Number.isFinite(hashTime)) demo.seek(hashTime)
    else demo.start(0.75)
    return () => {
      engineRef.current = null
      sceneRef.current = null
      if (window.__meshloom?.engine === demo) delete window.__meshloom
      demo.dispose()
      scene.dispose()
    }
  }, [])

  useEffect(() => {
    const onKeyDown = (event) => {
      if (event.key === 'Escape') {
        setLightbox(null)
        return
      }
      const target = event.target
      const typing = target?.tagName === 'TEXTAREA' || target?.tagName === 'INPUT' || target?.isContentEditable
      if (event.code === 'Space' && !typing && !lightbox) {
        event.preventDefault()
        engineRef.current?.togglePlay()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [lightbox])

  const submit = () => {
    if (!draft.trim() || !engineRef.current || S.ended) return
    engineRef.current.sendMessage(draft)
    setDraft('')
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
      textareaRef.current.focus()
    }
  }

  const useSuggestion = () => {
    setDraft(CORRECTION_TEXT)
    requestAnimationFrame(() => textareaRef.current?.focus())
  }

  const showSuggestion = S.started && !S.ended && S.now < 16.2 && !S.hasCorrectionMessage
  const meshes = countMeshes(S.tree)

  return (
    <div className="app">
      <TopBar state={S} engine={engine} />

      <main className="workspace">
        <aside className="panel thread-panel">
          <div className="thread-head">
            <div>
              <span className="eyebrow">sessão · replay</span>
              <h2>Cadeira com gavetas</h2>
            </div>
            <div className="thread-meta">
              {S.branchAt && <span className="branch-badge" title={`ramo em ${S.branchAt.label}`}>ramo</span>}
              <span className="rev-badge">rev {S.rev}</span>
              <span className="obj-badge">{meshes || 0} obj</span>
            </div>
          </div>

          <ChatThread state={S} engine={engine} onLightbox={setLightbox} />

          <div className="composer">
            {showSuggestion && (
              <button className="suggest" onClick={useSuggestion} title="Preenche o campo com a correção usada no walkthrough">
                <span className="suggest-spark">✦</span> usar a correção do walkthrough
              </button>
            )}
            <div className="composer-box">
              <textarea
                ref={textareaRef}
                rows="1"
                value={draft}
                placeholder="Oriente o agente — a mensagem entra na fila e é aplicada no próximo beat…"
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && !event.shiftKey) {
                    event.preventDefault()
                    submit()
                  }
                }}
                disabled={!S.started}
              />
              <button className="send-btn" onClick={submit} disabled={!draft.trim() || !engine || S.ended} aria-label="Enviar orientação">
                <SendIcon />
              </button>
            </div>
            <div className="composer-foot">
              <span>Enter envia · Shift+Enter quebra linha</span>
              <span>{S.hasCorrectionMessage ? 'correção registrada no replay' : 'interromper é seguro · checkpoints por beat'}</span>
            </div>
          </div>
        </aside>

        <section className="stage">
          <div className="viewport">
            <div className="viewport-canvas" ref={mountRef} />
            <div className="vp-vignette" aria-hidden="true" />

            <div className="vp-head">
              <div className="vp-title">
                <span className={`live-dot ${S.playing ? 'on' : ''}`} />
                <span>Espelho</span>
                <span className="vp-sub">cena local Three.js</span>
              </div>
              <div className="vp-badges">
                <span className="vp-chip sim">Blender 4.5.3 · simulado</span>
                <span className="vp-chip">rev {S.rev}</span>
                <span className="vp-chip">{S.stats.fps || '—'} fps</span>
                <span className="vp-chip">{formatTris(S.stats.tris)} tris</span>
              </div>
            </div>

            {S.mirrorOp && (
              <div className="vp-op">
                <span className="op-pulse" />
                <b>{S.mirrorOp.name}</b>
                <span>→ {S.mirrorOp.target}</span>
              </div>
            )}
            {!S.mirrorOp && S.status.code === 'VERIFYING' && (
              <div className="vp-op is-verify"><span className="op-ring" />{S.status.detail || 'conferindo resultado'}</div>
            )}

            {S.annotation && <div className="vp-annotation"><span />{S.annotation}</div>}

            {S.paused && !S.playing && !S.ended && (
              <button className="vp-resume" onClick={() => engine?.play()}>
                <PlayIcon size={11} /> retomar replay
              </button>
            )}

            <div className="vp-controls">
              <div className="cam-group">
                {CAMERA_OPTIONS.map(([preset, label]) => (
                  <button key={preset} className={S.camera === preset ? 'is-active' : ''} onClick={() => engine?.setCameraPreset(preset)}>
                    {label}
                  </button>
                ))}
              </div>
              <button className={`vp-toggle ${S.grid ? 'is-on' : ''}`} onClick={() => engine?.toggleGrid()}>
                <span className="grid-glyph" /> grade
              </button>
            </div>

            <div className="vp-time">{stamp(S.now)} <em>/ {stamp(S.duration)}</em></div>
            {S.flash > 0 && <div key={S.flash} className="vp-flash" aria-hidden="true" />}
          </div>

          <Timeline state={S} engine={engine} />
        </section>

        <Inspector state={S} engine={engine} tab={tab} setTab={setTab} />
      </main>

      {S.toast && (
        <div key={S.toast.id} className={`toast ${S.toast.tone}`}>
          <span className="toast-dot" />
          {S.toast.text}
        </div>
      )}

      {lightbox && (
        <div className="lightbox" onClick={() => setLightbox(null)}>
          <figure onClick={(event) => event.stopPropagation()}>
            <img src={lightbox.img} alt={lightbox.label} />
            <figcaption>
              <span>{lightbox.label}</span>
              <button onClick={() => setLightbox(null)}>fechar</button>
            </figcaption>
          </figure>
        </div>
      )}
    </div>
  )
}
