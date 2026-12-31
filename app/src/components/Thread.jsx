import { useEffect, useRef, useState } from 'react'
import Icon from './Icons.jsx'
import ToolCard from './ToolCard.jsx'
import PlanCard from './PlanCard.jsx'
import Composer from './Composer.jsx'
import { useAdvanced } from '../lib/advanced.js'
import { isBackstage, plainText } from '../lib/plain.js'
import { fmtCost, fmtInt, shortId } from '../lib/format.js'
import { sceneView } from '../state.js'

const imageCache = new Map()

function useArtifactImage(path) {
  const [src, setSrc] = useState(path ? imageCache.get(path) || '' : '')
  useEffect(() => {
    if (!path || src) return undefined
    let active = true
    window.meshloom
      .readArtifact(path)
      .then((url) => {
        if (!active) return
        if (url) imageCache.set(path, url)
        setSrc(url || '')
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [path, src])
  return src
}

function ReferenceThumb({ image, onOpenArtifact }) {
  const src = useArtifactImage(image.path)
  return (
    <button
      type="button"
      className="ref-thumb"
      onClick={() =>
        src && onOpenArtifact({ src, label: image.name || 'referência', caption: 'imagem de referência' })
      }
      disabled={!src}
      title={image.name || 'referência'}
    >
      {src ? <img src={src} alt={image.name || 'referência'} /> : <i className="mini-spinner" />}
    </button>
  )
}

const SUGGESTIONS = [
  'Faça um robozinho de brinquedo acenando.',
  'Construa uma casa de dois quartos com varanda e jardim.',
  'Crie um abajur bonito em cima de uma mesinha de madeira.',
]

function EmptyThread({ onSuggestion }) {
  return (
    <div className="thread-empty">
      <div className="empty-mark">
        <Icon name="mark" size={22} />
      </div>
      <div className="empty-copy">
        <span className="eyebrow">tudo pronto</span>
        <p>Diga o que você quer criar. A IA monta no Blender enquanto você acompanha.</p>
      </div>
      <div className="empty-suggest">
        <span className="empty-suggest-label">experimente</span>
        {SUGGESTIONS.map((text) => (
          <button key={text} type="button" onClick={() => onSuggestion(text)}>
            <Icon name="arrow" size={10} />
            <span>{text}</span>
          </button>
        ))}
      </div>
    </div>
  )
}

function AssistantBubble({ item }) {
  const advanced = useAdvanced()
  // Sem texto da IA, o app narra pelo nome da ação; no modo simples o cartão já diz isso.
  if (!advanced && item.synthetic) return null
  return (
    <div className={`agent-msg ${item.synthetic ? 'is-synthetic' : ''}`}>
      <span className="avatar agent-avatar">ML</span>
      <div className="narration">
        {advanced ? item.text : plainText(item.text)}
        {item.streaming && <span className="caret" />}
      </div>
    </div>
  )
}

function UserBubble({ item, onOpenArtifact }) {
  return (
    <div className="user-msg">
      <div className="user-bubble">
        {item.images?.length > 0 && (
          <div className="ref-strip">
            {item.images.map((image) => (
              <ReferenceThumb
                key={image.path || image.name}
                image={image}
                onOpenArtifact={onOpenArtifact}
              />
            ))}
          </div>
        )}
        <p>{item.text}</p>
      </div>
      <span className="avatar user-avatar">EU</span>
    </div>
  )
}

function ReferenceCard({ item, onOpenArtifact }) {
  const [open, setOpen] = useState(false)
  const advanced = useAdvanced()
  const long = String(item.text || '').length > 420
  return (
    <article className="card reference-card">
      <header>
        <span className="ref-tag">
          <Icon name="image" size={11} />
          referência analisada
        </span>
        {advanced && fmtCost(item) && <span className="call-cost">{fmtCost(item)}</span>}
        {item.images?.length > 0 && (
          <div className="ref-strip">
            {item.images.map((image) => (
              <ReferenceThumb
                key={image.path || image.name}
                image={image}
                onOpenArtifact={onOpenArtifact}
              />
            ))}
          </div>
        )}
      </header>
      {item.error ? (
        <p className="ref-error">{item.error}</p>
      ) : (
        <p className={`ref-brief ${long && !open ? 'is-clamped' : ''}`}>{item.text}</p>
      )}
      {long && (
        <button type="button" className="mini-btn ref-more" onClick={() => setOpen(!open)}>
          {open ? 'menos' : 'ler tudo'}
        </button>
      )}
    </article>
  )
}

function Observation({ item }) {
  const advanced = useAdvanced()
  // Sem tempo medido é instrução do app para o modelo, não algo que ele observou.
  if (!advanced && !Number.isFinite(item.ms)) return null
  const cost = advanced ? fmtCost(item) : ''
  return (
    <div className="observation">
      <Icon name="eye" size={11} />
      <span>{advanced ? item.text : plainText(item.text)}</span>
      {cost && <em className="obs-cost">{cost}</em>}
    </div>
  )
}

function ErrorCard({ item, onOpenSettings }) {
  const advanced = useAdvanced()
  const settingsScopes = ['llm', 'settings', 'provider']
  return (
    <article className="card error-card">
      <header>
        <span className="error-tag">
          <Icon name="alert" size={11} />
          {advanced ? item.scope : 'algo não deu certo'}
        </span>
      </header>
      <p>{item.message}</p>
      {item.hint && <span className="error-hint">{item.hint}</span>}
      {settingsScopes.includes(item.scope) && (
        <button type="button" className="error-action" onClick={onOpenSettings}>
          Abrir ajustes
        </button>
      )}
    </article>
  )
}

function WorkingRow({ phase }) {
  const label = phase === 'thinking' ? 'pensando' : phase === 'stopping' ? 'interrompendo' : 'trabalhando'
  return (
    <div className="agent-working">
      <span className="typing-dots">
        <i />
        <i />
        <i />
      </span>
      {label}
    </div>
  )
}

export default function Thread({
  state,
  composer,
  onComposerChange,
  onSend,
  onStop,
  onSuggestion,
  onNewSession,
  onOpenSettings,
  onOpenArtifact,
}) {
  const scrollRef = useRef(null)
  const advanced = useAdvanced()
  const stickRef = useRef(true)
  const scene = sceneView(state)
  const rev = scene?.rev ?? state.blender?.rev ?? '—'
  const objects = scene?.objectCount ?? 0
  const { thread, status } = state
  const busy = ['thinking', 'streaming', 'acting', 'stopping'].includes(status.phase)
  const last = thread[thread.length - 1]
  const showWorking =
    busy && !(last && last.kind === 'assistant' && last.streaming) && status.phase !== 'acting'

  useEffect(() => {
    const element = scrollRef.current
    if (!element) return
    if (stickRef.current) element.scrollTop = element.scrollHeight
  }, [thread, status.phase])

  const onScroll = () => {
    const element = scrollRef.current
    if (!element) return
    stickRef.current = element.scrollHeight - element.scrollTop - element.clientHeight < 90
  }

  return (
    <section className="panel thread-panel">
      <header className="thread-head">
        <div className="thread-title">
          <span className="eyebrow">conversa</span>
          <h2>{!advanced ? 'O que vamos criar?' : state.session ? `Sessão ${shortId(state.session.id)}` : 'Nova sessão'}</h2>
        </div>
        <div className="thread-meta">
          {advanced && <span className="badge">rev {fmtInt(rev)}</span>}
          {advanced && <span className="badge">{fmtInt(objects)} obj</span>}
          <button
            type="button"
            className="mini-btn"
            title="Nova conversa; a cena continua a mesma"
            aria-label="Nova conversa"
            onClick={onNewSession}
            disabled={busy}
          >
            <Icon name="plus" size={12} />
          </button>
        </div>
      </header>

      <div className="thread-scroll" ref={scrollRef} onScroll={onScroll}>
        {thread.length === 0 && <EmptyThread onSuggestion={onSuggestion} />}
        {thread.map((item) => {
          if (item.kind === 'user')
            return <UserBubble key={item.id} item={item} onOpenArtifact={onOpenArtifact} />
          if (item.kind === 'assistant') return <AssistantBubble key={item.id} item={item} />
          if (item.kind === 'reference')
            return <ReferenceCard key={item.id} item={item} onOpenArtifact={onOpenArtifact} />
          if (item.kind === 'tool' && !advanced && isBackstage(item.tool)) return null
          if (item.kind === 'tool')
            return (
              <ToolCard key={item.callId} item={item} onOpenArtifact={onOpenArtifact} />
            )
          if (item.kind === 'plan') return <PlanCard key={'plan-' + item.ts} items={item.items} />
          if (item.kind === 'observation') return <Observation key={item.id} item={item} />
          if (item.kind === 'error')
            return (
              <ErrorCard key={item.id} item={item} onOpenSettings={onOpenSettings} />
            )
          return null
        })}
        {showWorking && <WorkingRow phase={status.phase} />}
        <div className="thread-tail" />
      </div>

      <Composer
        value={composer}
        busy={busy}
        status={status}
        model={state.config?.model || ''}
        session={state.session}
        onChange={onComposerChange}
        onSend={onSend}
        onStop={onStop}
      />
    </section>
  )
}
