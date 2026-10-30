import { useEffect, useRef } from 'react'
import Icon from './Icons.jsx'
import ToolCard from './ToolCard.jsx'
import PlanCard from './PlanCard.jsx'
import Composer from './Composer.jsx'
import { fmtInt, shortId } from '../lib/format.js'
import { sceneView } from '../state.js'

const SUGGESTIONS = [
  'Faça um cubo de 0,5 m, uma esfera de 0,3 m e um cilindro de 0,4 m; coloque a esfera sobre o cubo.',
  'Mova o cubo 10 cm para a direita.',
  'Construa uma cadeira de jantar simples com assento, pernas e encosto.',
]

function EmptyThread({ onSuggestion }) {
  return (
    <div className="thread-empty">
      <div className="empty-mark">
        <Icon name="mark" size={22} />
      </div>
      <div className="empty-copy">
        <span className="eyebrow">sessão pronta</span>
        <p>Peça uma peça. O agente modela no Blender enquanto você acompanha.</p>
      </div>
      <div className="empty-suggest">
        <span className="empty-suggest-label">roteiro</span>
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
  return (
    <div className={`agent-msg ${item.synthetic ? 'is-synthetic' : ''}`}>
      <span className="avatar agent-avatar">ML</span>
      <div className="narration">
        {item.text}
        {item.streaming && <span className="caret" />}
      </div>
    </div>
  )
}

function UserBubble({ item }) {
  return (
    <div className="user-msg">
      <div className="user-bubble">
        <p>{item.text}</p>
      </div>
      <span className="avatar user-avatar">EU</span>
    </div>
  )
}

function Observation({ item }) {
  return (
    <div className="observation">
      <Icon name="eye" size={11} />
      <span>{item.text}</span>
    </div>
  )
}

function ErrorCard({ item, onOpenSettings }) {
  const settingsScopes = ['llm', 'settings', 'provider']
  return (
    <article className="card error-card">
      <header>
        <span className="error-tag">
          <Icon name="alert" size={11} />
          {item.scope}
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
          <h2>{state.session ? `Sessão ${shortId(state.session.id)}` : 'Nova sessão'}</h2>
        </div>
        <div className="thread-meta">
          <span className="badge">rev {fmtInt(rev)}</span>
          <span className="badge">{fmtInt(objects)} obj</span>
          <button
            type="button"
            className="mini-btn"
            title="Nova sessão"
            aria-label="Nova sessão"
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
          if (item.kind === 'user') return <UserBubble key={item.id} item={item} />
          if (item.kind === 'assistant') return <AssistantBubble key={item.id} item={item} />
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
