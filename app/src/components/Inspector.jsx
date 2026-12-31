import { useState } from 'react'
import Icon from './Icons.jsx'
import AdjustTab from './AdjustTab.jsx'
import { useAdvanced } from '../lib/advanced.js'
import { plainName } from '../lib/plain.js'
import { clip, decodeRate, fmtInt, fmtMs, fmtRate, fmtSize, fmtTime, fmtVec, prettyJson, shortId } from '../lib/format.js'
import { sceneView } from '../state.js'

const TABS = [
  { id: 'scene', label: 'Cena' },
  { id: 'adjust', label: 'Ajustar' },
  { id: 'context', label: 'Contexto', advanced: true },
  { id: 'events', label: 'Eventos', advanced: true },
]

const ROLE_LABEL = {
  user: 'usuário',
  assistant: 'modelo',
  tool: 'tool',
  system: 'sistema',
}

function SceneTab({ state }) {
  const advanced = useAdvanced()
  const label = (name) => (advanced ? name : plainName(name))
  const scene = sceneView(state)
  if (!scene || !scene.objects?.length) {
    return (
      <div className="ins-empty">
        <Icon name="cube" size={18} />
        <span>{advanced ? 'Nenhum objeto na coleção Meshloom.' : 'As peças que a IA criar aparecem aqui.'}</span>
      </div>
    )
  }
  const selected = new Set(scene.selection || [])
  return (
    <>
      {advanced && <div className="ins-metrics">
        <div>
          <b>{fmtInt(scene.rev)}</b>
          <span>rev</span>
        </div>
        <div>
          <b>{fmtInt(scene.objectCount)}</b>
          <span>objetos</span>
        </div>
        <div>
          <b>{fmtInt(scene.tris)}</b>
          <span>tris</span>
        </div>
      </div>}

      {advanced && scene.materials?.length > 0 && (
        <div className="materials-strip">
          {scene.materials.map((material) => (
            <span key={material} className="material-chip has">
              <i />
              {material}
            </span>
          ))}
        </div>
      )}

      <ul className="obj-list">
        {scene.objects.map((object) => {
          const active = selected.has(object.name)
          return (
            <li
              key={object.name}
              className={`obj-row ${active ? 'is-selected' : ''}`}
              role="button"
              tabIndex={0}
              title="Escolher esta peça para ajustar"
              onClick={() => window.meshloom.scenePick({ object: object.name })}
              onKeyDown={(event) => event.key === 'Enter' && window.meshloom.scenePick({ object: object.name })}
            >
              <span className="obj-icon">
                <Icon name="cube" size={11} />
              </span>
              <span className="obj-main">
                <b title={object.name}>{label(object.name)}</b>
                <span>
                  {advanced ? (
                    <>
                      {object.type.toLowerCase()}
                      {object.parent ? ' · pai ' + object.parent : ''}
                      {object.materials?.length ? ' · ' + object.materials.join(', ') : ''}
                      {object.modifiers?.length ? ' · ' + object.modifiers.length + ' mod' : ''}
                    </>
                  ) : (
                    [...new Set((object.materials || []).map(plainName))].join(', ')
                  )}
                </span>
              </span>
              <span className="obj-measure">
                {advanced ? (
                  <>
                    <em>{fmtVec(object.dimensions_m)}</em>
                    <em>{fmtVec(object.location_m)}</em>
                  </>
                ) : (
                  <em title="Largura, profundidade e altura">{fmtSize(object.dimensions_m)}</em>
                )}
              </span>
            </li>
          )
        })}
      </ul>
      <p className="ins-footnote">
        {advanced
          ? `seleção: ${(scene.selection || []).join(', ') || 'nenhuma'}`
          : 'Clique numa peça e abra a aba Ajustar para mudar medida, cor e posição.'}
      </p>
    </>
  )
}

function ContextTab({ state }) {
  const context = state.context
  const metrics = state.metrics
  const m = (metrics && metrics.metrics) || {}
  if (!context) {
    return (
      <div className="ins-empty">
        <Icon name="scan" size={18} />
        <span>Ainda não há um turno do modelo nesta sessão.</span>
      </div>
    )
  }
  return (
    <>
      <div className="ctx-head">
        <div className="ctx-total">
          <b>{fmtInt(context.characters)}</b>
          <span>caracteres de contexto</span>
        </div>
        <span className="badge">
          turno {context.turn} · it. {context.iteration}
        </span>
      </div>

      <div className="ctx-facts">
        <div>
          <span>provedor</span>
          <b>{context.provider}</b>
        </div>
        <div>
          <span>modelo</span>
          <b>{context.model}</b>
        </div>
        <div>
          <span>mensagens</span>
          <b>{fmtInt(context.history.length)}</b>
        </div>
        <div>
          <span>ferramentas</span>
          <b>{fmtInt(context.tools.length)}</b>
        </div>
      </div>

      {metrics && (
        <div className="ctx-metrics">
          <span>1º token</span>
          <b>{fmtMs(metrics.firstDeltaMs)}</b>
          <span>total</span>
          <b>{fmtMs(metrics.totalMs)}</b>
          {Number.isFinite(m.promptEvalMs) || Number.isFinite(m.evalMs) ? (
            <>
              <span>prompt</span>
              <b>{fmtMs(m.promptEvalMs)}</b>
              <span>geração</span>
              <b>{fmtMs(m.evalMs)}</b>
              <span>tokens entrada</span>
              <b>{fmtInt(m.promptEvalCount)}</b>
              <span>tokens saída</span>
              <b>{fmtInt(m.evalCount)}</b>
              <span>decodificação</span>
              <b>{fmtRate(decodeRate(m))}</b>
              <span>carga</span>
              <b>{fmtMs(m.loadMs)}</b>
            </>
          ) : (
            <>
              <span>tokens entrada</span>
              <b>{fmtInt(m.promptTokens)}</b>
              <span>tokens saída</span>
              <b>{fmtInt(m.completionTokens)}</b>
            </>
          )}
        </div>
      )}

      <details className="ctx-details">
        <summary>system prompt</summary>
        <pre>{context.system}</pre>
      </details>
      <details className="ctx-details">
        <summary>digest da cena</summary>
        <pre>{prettyJson(context.digest)}</pre>
      </details>
      <details className="ctx-details">
        <summary>plano</summary>
        <pre>{prettyJson(context.plan)}</pre>
      </details>
      <details className="ctx-details">
        <summary>histórico ({context.history.length})</summary>
        <ul className="ctx-history">
          {context.history.map((message, index) => (
            <li key={index}>
              <span className={`role role-${message.role}`}>
                {ROLE_LABEL[message.role] || message.role}
              </span>
              <span className="preview">{clip(message.preview, 140) || '—'}</span>
              <span className="flags">
                {message.images ? `${message.images} img` : ''}
                {message.toolCalls ? ` ${message.toolCalls} calls` : ''}
              </span>
            </li>
          ))}
        </ul>
      </details>
      <details className="ctx-details">
        <summary>ferramentas expostas</summary>
        <div className="tool-chips">
          {context.tools.map((tool) => (
            <code key={tool.name}>{tool.name}</code>
          ))}
        </div>
      </details>
    </>
  )
}

const FILTERS = [
  { id: 'all', label: 'todos' },
  { id: 'tools', label: 'tools' },
  { id: 'llm', label: 'llm' },
  { id: 'scene', label: 'cena' },
  { id: 'system', label: 'sistema' },
]

function EventsTab({ state }) {
  const [filter, setFilter] = useState('all')
  const feed = state.feed.filter((entry) => filter === 'all' || entry.group === filter)
  return (
    <>
      <div className="feed-meta">
        <span>sessão {shortId(state.session?.id)}</span>
        <span>
          {state.logAvailable ? `${fmtInt(state.feed.length)} eventos` : 'sqlite off'}
        </span>
      </div>
      {!state.logAvailable && state.logError && (
        <div className="feed-error">{state.logError}</div>
      )}
      <div className="filter-row">
        {FILTERS.map((item) => (
          <button
            key={item.id}
            type="button"
            className={filter === item.id ? 'is-active' : ''}
            onClick={() => setFilter(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>
      <ul className="feed-scroll">
        {feed.map((entry) => (
          <li
            key={entry.id}
            className={`feed-row ${entry.group} ${entry.warn ? 'warn' : ''} ${
              entry.error ? 'error' : ''
            }`}
          >
            <span className="feed-time">{fmtTime(entry.ts)}</span>
            <span className="feed-tag">{entry.tag}</span>
            <span className="feed-text">{entry.text}</span>
          </li>
        ))}
      </ul>
    </>
  )
}

export default function Inspector({ state, onClose }) {
  const advanced = useAdvanced()
  const [chosen, setTab] = useState('scene')
  const tabs = TABS.filter((item) => advanced || !item.advanced)
  // Desligou o modo avançado com a aba Contexto aberta: volta para a Cena.
  const tab = tabs.some((item) => item.id === chosen) ? chosen : 'scene'
  const scene = sceneView(state)
  const counts = {
    scene: scene?.objectCount ?? 0,
    adjust: scene?.selection?.length ?? 0,
    context: state.context?.history?.length ?? 0,
    events: state.feed.length,
  }
  return (
    <section className="panel inspector-panel">
      <div className="inspector-tabs">
        {tabs.map((item) => (
          <button
            key={item.id}
            type="button"
            className={tab === item.id ? 'is-active' : ''}
            onClick={() => setTab(item.id)}
          >
            {item.label}
            <em>{fmtInt(counts[item.id])}</em>
          </button>
        ))}
        <button
          type="button"
          className="icon-btn inspector-close"
          onClick={onClose}
          title="Fechar painel"
          aria-label="Fechar painel"
        >
          <Icon name="close" size={12} />
        </button>
      </div>
      <div className={`panel-scroll ins-${tab}`}>
        {tab === 'scene' && <SceneTab state={state} />}
        {tab === 'adjust' && <AdjustTab state={state} />}
        {tab === 'context' && <ContextTab state={state} />}
        {tab === 'events' && <EventsTab state={state} />}
      </div>
    </section>
  )
}
