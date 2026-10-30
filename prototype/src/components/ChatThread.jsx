import { useEffect, useRef, useState } from 'react'
import { clock, stamp } from '../engine.js'

const MATERIAL_MIX = ['bouclé', 'nogueira', 'couro']

function IconCheck() {
  return (
    <svg viewBox="0 0 12 12" width="10" height="10" aria-hidden="true">
      <path d="M2 6.4 4.6 9 10 3.2" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function ToolGlyph() {
  return (
    <svg viewBox="0 0 16 16" width="13" height="13" aria-hidden="true">
      <path d="M3 4.5h6M11 4.5h2M3 11.5h2M7 11.5h6" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" />
      <circle cx="9.6" cy="4.5" r="1.4" stroke="currentColor" strokeWidth="1.2" />
      <circle cx="5.6" cy="11.5" r="1.4" stroke="currentColor" strokeWidth="1.2" />
    </svg>
  )
}

function UserMessage({ item, onLightbox }) {
  return (
    <div className="msg user-msg">
      <div className="user-bubble">
        {item.image && (
          <button className="attachment" onClick={() => onLightbox({ img: item.image, label: item.attachmentLabel || 'referência' })}>
            <img src={item.image} alt="referência anexada" />
            <span>{item.attachmentLabel || 'referência'}</span>
          </button>
        )}
        <p>{item.text}</p>
      </div>
      <div className="avatar user-avatar">EU</div>
    </div>
  )
}

function Narration({ item }) {
  return (
    <div className="msg agent-msg">
      <div className="avatar agent-avatar">M</div>
      <div className="narration">{item.text}</div>
    </div>
  )
}

function BriefCard({ item, onLightbox }) {
  return (
    <div className="card brief-card">
      <div className="card-head">
        <span className="eyebrow">referência lida</span>
        <span className="soft-tag">extraído da foto</span>
      </div>
      <button className="brief-media" onClick={() => onLightbox({ img: item.image, label: 'referência · brief' })}>
        <img src={item.image} alt="poltrona de referência" />
        <span className="media-hint">ver</span>
      </button>
      <dl className="brief-grid">
        <div><dt>partes</dt><dd>{item.parts}</dd></div>
        <div><dt>materiais</dt><dd>{item.materials}</dd></div>
        <div><dt>proporções</dt><dd>{item.proportions}</dd></div>
        <div><dt>dimensões</dt><dd>{item.dims}</dd></div>
      </dl>
      <div className="brief-uncertain"><span>incerteza</span>{item.uncertainty}</div>
    </div>
  )
}

function PlanCard({ plan, now }) {
  const items = plan.items || []
  const done = items.filter((item) => item.status === 'done').length
  return (
    <div className="card plan-card">
      <div className="card-head">
        <span className="eyebrow">plano</span>
        <span className="plan-count">{done}/{items.length || 9}</span>
      </div>
      <div className="plan-progress"><span style={{ width: `${items.length ? (done / items.length) * 100 : 0}%` }} /></div>
      <ol className="plan-list">
        {items.map((item, index) => {
          const elapsed = item.status === 'active' && item.startedAt != null ? Math.max(0, now - item.startedAt) : null
          return (
            <li key={item.id} className={`plan-item ${item.status}`}>
              <span className="plan-marker">
                {item.status === 'done' ? <IconCheck /> : item.status === 'active' ? <i /> : String(index + 1).padStart(2, '0')}
              </span>
              <div className="plan-copy">
                <span className="plan-label">{item.label}</span>
                {item.note && <span className="plan-note">{item.note}</span>}
              </div>
              <span className="plan-time">
                {item.status === 'active' && elapsed != null ? clock(elapsed) : item.status === 'done' && item.duration ? clock(item.duration) : ''}
              </span>
            </li>
          )
        })}
      </ol>
    </div>
  )
}

function ToolCard({ item }) {
  const [open, setOpen] = useState(false)
  const running = item.status === 'running'
  const total = item.progressTotal || 0
  const progress = item.progress || 0
  return (
    <div className={`card tool-card ${running ? 'running' : 'done'}`}>
      <div className="card-head">
        <span className="tool-title"><ToolGlyph /><code>{item.name}</code></span>
        <span className={`tool-state ${running ? 'is-running' : 'is-done'}`}>
          {running ? <span className="mini-spinner" /> : <IconCheck />}
          {running ? 'executando' : 'concluída'}
        </span>
      </div>
      <div className="tool-target">alvo <b>{item.target}</b></div>
      {total > 0 && (
        <div className="tool-progress">
          <div className="bar"><span style={{ width: `${Math.round((progress / total) * 100)}%` }} /></div>
          <div className="tool-progress-meta"><span>{progress}/{total}</span><span>{item.lastPart || 'preparando peças'}</span></div>
        </div>
      )}
      <div className="tool-snippet"><code>{JSON.stringify(item.args)}</code></div>
      <div className="tool-foot">
        <span>{Number(item.ms || 0).toLocaleString('pt-BR')} ms</span>
        <span>rev {item.rev ?? '—'}</span>
        <button onClick={() => setOpen((value) => !value)}>{open ? 'ocultar' : 'ver args'}</button>
      </div>
      {open && <pre className="tool-json">{JSON.stringify(item.args, null, 2)}</pre>}
      {item.result && <div className={`tool-result ${running ? 'pending' : ''}`}>{running ? 'executando…' : item.result}</div>}
    </div>
  )
}

function CaptureCard({ item, onLightbox }) {
  return (
    <button className="card capture-card" onClick={() => onLightbox({ img: item.img, label: item.label })}>
      <img src={item.img} alt={`captura ${item.label}`} />
      <span className="capture-foot">
        <span><b>captura</b> {item.label}</span>
        <span>rev {item.rev}</span>
      </span>
    </button>
  )
}

function CheckpointCard({ item, engine, onLightbox }) {
  const beat = { at: item.at, label: item.label, rev: item.rev, preset: item.preset }
  return (
    <div className="card checkpoint-card">
      <button className="cp-media" onClick={() => onLightbox({ img: item.img, label: item.label })}>
        <img src={item.img} alt={`checkpoint ${item.label}`} />
        <span className="cp-tag">checkpoint · rev {item.rev}</span>
      </button>
      <div className="cp-body">
        <div className="cp-label"><b>{item.label}</b><span>{stamp(item.at)}</span></div>
        <div className="cp-actions">
          <button onClick={() => engine?.revertTo(beat)}>Reverter</button>
          <button onClick={() => engine?.branchFrom(beat)}>Ramificar</button>
        </div>
      </div>
    </div>
  )
}

function ValidationCard({ item }) {
  return (
    <div className={`card validation-card ${item.pass ? 'is-pass' : 'is-warn'}`}>
      <div className="card-head">
        <span className="eyebrow">validação {item.pass ? 'limpa' : 'com avisos'}</span>
        <span className="rev-tag">rev {item.rev}</span>
      </div>
      <div className="validation-summary">{item.summary}</div>
      <ul className="validation-list">
        {item.checks.map((check) => (
          <li key={check.label} className={check.state}>
            <span className="check-icon">{check.state === 'pass' ? <IconCheck /> : '!'}</span>
            <span className="check-label">{check.label}</span>
            <span className="check-detail">{check.detail}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function QueueCard({ item }) {
  const applied = item.status === 'applied'
  return (
    <div className={`queue-card ${applied ? 'is-applied' : 'is-waiting'}`}>
      <div className="queue-head">
        <span>orientação na fila</span>
        <span>{applied ? `aplicada · ${stamp(item.appliedAt ?? item.at)}` : 'aguardando limite de beat'}</span>
      </div>
      <p>{item.text}</p>
    </div>
  )
}

function FramesCard({ item, onLightbox }) {
  return (
    <div className="card frames-card">
      <div className="card-head">
        <span className="eyebrow">frames de conferência</span>
        <span className="soft-tag">30 fps</span>
      </div>
      <div className="frames-grid">
        {item.images.map((img, index) => (
          <button key={item.labels[index]} onClick={() => onLightbox({ img, label: item.labels[index] })}>
            <img src={img} alt={item.labels[index]} />
            <span>{item.labels[index]}</span>
          </button>
        ))}
      </div>
    </div>
  )
}

function FinalCard({ item, state, engine }) {
  return (
    <div className="card final-card">
      <div className="final-top">
        <span className="eyebrow">sessão concluída</span>
        <span className="rev-tag">rev {item.rev}</span>
      </div>
      <h3>Cadeira com gavetas</h3>
      <div className="final-grid">
        <div><b>{item.objects}</b><span>objetos</span></div>
        <div><b>{item.materials}</b><span>materiais</span></div>
        <div><b>96</b><span>frames</span></div>
      </div>
      <div className="final-meta">{item.dims} · {item.action}</div>
      <button className="export-btn" onClick={() => engine?.exportGLB()} disabled={state.exporting}>
        {state.exporting ? <span className="mini-spinner" /> : <svg viewBox="0 0 16 16" width="13" height="13" aria-hidden="true"><path d="M8 2v8M5 7l3 3 3-3M3 12.5h10" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" /></svg>}
        {state.exporting ? 'gerando GLB…' : 'baixar GLB real'}
      </button>
      {state.exportInfo && <div className="export-info">{state.exportInfo.name} · {state.exportInfo.size} · {state.exportInfo.at}</div>}
      <p className="final-note">Gerado agora a partir da cena Three.js visível, com a ação {item.action}. Sem arquivo pré-fabricado.</p>
    </div>
  )
}

function ChatItem({ item, state, engine, onLightbox }) {
  switch (item.type) {
    case 'user':
      return <UserMessage item={item} onLightbox={onLightbox} />
    case 'narration':
      return <Narration item={item} />
    case 'brief':
      return <BriefCard item={item} onLightbox={onLightbox} />
    case 'plan':
      return <PlanCard plan={state.plan} now={state.now} />
    case 'tool':
      return <ToolCard item={item} />
    case 'capture':
      return <CaptureCard item={item} onLightbox={onLightbox} />
    case 'checkpoint':
      return <CheckpointCard item={item} engine={engine} onLightbox={onLightbox} />
    case 'validation':
      return <ValidationCard item={item} />
    case 'queue':
      return <QueueCard item={item} />
    case 'frames':
      return <FramesCard item={item} onLightbox={onLightbox} />
    case 'final':
      return <FinalCard item={item} state={state} engine={engine} />
    case 'note':
      return <div className="sys-note">{item.text}</div>
    default:
      return null
  }
}

export default function ChatThread({ state, engine, onLightbox }) {
  const scrollRef = useRef(null)
  const stickRef = useRef(true)

  useEffect(() => {
    const element = scrollRef.current
    if (!element) return undefined
    const onScroll = () => {
      stickRef.current = element.scrollHeight - element.scrollTop - element.clientHeight < 90
    }
    element.addEventListener('scroll', onScroll, { passive: true })
    return () => element.removeEventListener('scroll', onScroll)
  }, [])

  useEffect(() => {
    const element = scrollRef.current
    if (element && stickRef.current) element.scrollTop = element.scrollHeight
  }, [state.chat.length, state.captures.length, state.checkpoints.length, state.frames])

  return (
    <div className="thread-scroll" ref={scrollRef}>
      {state.chat.length === 0 && (
        <div className="thread-empty">
          <span className="mini-spinner" />
          montando o palco e a referência…
        </div>
      )}
      {state.chat.map((item) => (
        <ChatItem key={item.id} item={item} state={state} engine={engine} onLightbox={onLightbox} />
      ))}
      {state.playing && state.status.code === 'THINKING' && (
        <div className="agent-working"><span className="typing-dots"><i /><i /><i /></span> {state.status.detail || 'elaborando o próximo passo'}</div>
      )}
      <div className="thread-tail" />
    </div>
  )
}

export { MATERIAL_MIX }
