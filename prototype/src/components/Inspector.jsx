import { useEffect, useRef, useState } from 'react'
import { MATERIAL_COLORS, stamp } from '../engine.js'

const TABS = [
  ['scene', 'Cena'],
  ['actions', 'Ações'],
  ['context', 'Contexto'],
  ['anim', 'Animação'],
]

const FILTERS = [
  ['all', 'tudo'],
  ['tools', 'tools'],
  ['scene', 'cena'],
  ['llm', 'llm'],
  ['errors', 'erros'],
]

function flatten(node, out = []) {
  if (!node) return out
  out.push(node)
  for (const child of node.children) flatten(child, out)
  return out
}

function NodeIcon({ type }) {
  if (type === 'collection') {
    return (
      <svg viewBox="0 0 14 14" width="11" height="11" aria-hidden="true">
        <path d="M1.8 4.2V3a.8.8 0 0 1 .8-.8h3l1 1.2h4.8a.8.8 0 0 1 .8.8v6a.8.8 0 0 1-.8.8H2.6a.8.8 0 0 1-.8-.8Z" fill="none" stroke="currentColor" strokeWidth="1.1" />
      </svg>
    )
  }
  if (type === 'empty') {
    return (
      <svg viewBox="0 0 14 14" width="11" height="11" aria-hidden="true">
        <path d="M7 2v10M2 7h10" stroke="currentColor" strokeWidth="1.1" strokeLinecap="round" />
        <circle cx="7" cy="7" r="2.4" fill="none" stroke="currentColor" strokeWidth="1.1" />
      </svg>
    )
  }
  return (
    <svg viewBox="0 0 14 14" width="11" height="11" aria-hidden="true">
      <path d="M7 1.8 12 4.6v5L7 12.4 2 9.6v-5Z" fill="none" stroke="currentColor" strokeWidth="1.1" strokeLinejoin="round" />
      <path d="M2 4.6 7 7.4l5-2.8M7 7.4v5" fill="none" stroke="currentColor" strokeWidth="1.1" strokeLinejoin="round" opacity=".55" />
    </svg>
  )
}

function SceneTree({ node, depth, state, engine }) {
  const [open, setOpen] = useState(true)
  const hasChildren = node.children.length > 0
  const selected = state.selected === node.id
  return (
    <div>
      <div
        className={`tree-row ${selected ? 'is-selected' : ''} ${node.type}`}
        style={{ paddingLeft: 8 + depth * 15 }}
        onClick={() => engine?.highlightObject(node.id)}
        title={`${node.name} · ${node.type} · rev ${node.rev}${node.modifiers.length ? ` · ${node.modifiers.join(', ')}` : ''}`}
      >
        <button
          className={`tree-caret ${hasChildren ? '' : 'empty'}`}
          onClick={(event) => { event.stopPropagation(); setOpen((value) => !value) }}
          tabIndex={-1}
          aria-label={open ? 'recolher' : 'expandir'}
        >
          {hasChildren ? (open ? '▾' : '▸') : ''}
        </button>
        <span className="node-icon"><NodeIcon type={node.type} /></span>
        <span className="node-name">{node.name}</span>
        <span className="node-tail">
          {node.modifiers.length > 0 && <span className="mod-chip" title={node.modifiers.join(' · ')}>{node.modifiers.length} mod</span>}
          {node.materials.map((material) => (
            <span key={material} className="mat-dot" title={material} style={{ background: MATERIAL_COLORS[material] || '#777' }} />
          ))}
          <span className="visible-dot" title="visível na cena" />
        </span>
      </div>
      {open && node.children.map((child) => (
        <SceneTree key={child.id} node={child} depth={depth + 1} state={state} engine={engine} />
      ))}
    </div>
  )
}

function ScenePanel({ state, engine }) {
  const nodes = flatten(state.tree)
  const meshes = nodes.filter((node) => node.type === 'mesh')
  const materials = [...new Set(meshes.flatMap((node) => node.materials))]
  const materialCount = (label) => meshes.filter((node) => node.materials.includes(label)).length

  return (
    <div className="panel-scroll">
      <div className="ins-metrics">
        <div><b>{meshes.length || '—'}</b><span>malhas</span></div>
        <div><b>{materials.length || '—'}</b><span>materiais</span></div>
        <div><b>{state.rev}</b><span>rev</span></div>
      </div>
      {state.tree ? (
        <>
          <div className="materials-strip">
            {['bouclé', 'nogueira', 'couro'].map((label) => (
              <span key={label} className={`material-chip ${materialCount(label) ? 'has' : ''}`}>
                <i style={{ background: MATERIAL_COLORS[label] }} />{label} <em>{materialCount(label)}</em>
              </span>
            ))}
          </div>
          <div className="tree">
            <SceneTree node={state.tree} depth={0} state={state} engine={engine} />
          </div>
          <p className="ins-hint">Clique num nó para destacar no espelho. A hierarquia mostra pais e filhos reais: a gaveta carrega a frente, e a frente carrega o puxador.</p>
        </>
      ) : (
        <div className="ins-empty">
          <span className="mini-spinner" />
          A coleção Meshloom nasce na etapa de preparação.
        </div>
      )}
    </div>
  )
}

function ActionsPanel({ state }) {
  const [filter, setFilter] = useState('all')
  const scrollRef = useRef(null)
  const stickRef = useRef(true)

  useEffect(() => {
    const element = scrollRef.current
    if (!element) return undefined
    const onScroll = () => {
      stickRef.current = element.scrollHeight - element.scrollTop - element.clientHeight < 60
    }
    element.addEventListener('scroll', onScroll, { passive: true })
    return () => element.removeEventListener('scroll', onScroll)
  }, [])

  useEffect(() => {
    const element = scrollRef.current
    if (element && stickRef.current) element.scrollTop = element.scrollHeight
  }, [state.feed.length])

  const list = state.feed.filter((item) => {
    if (filter === 'all') return true
    if (filter === 'errors') return item.tone === 'warn' || item.tone === 'error'
    return item.channel === filter
  })

  return (
    <div className="actions-panel">
      <div className="filter-row">
        {FILTERS.map(([key, label]) => (
          <button key={key} className={filter === key ? 'is-active' : ''} onClick={() => setFilter(key)}>{label}</button>
        ))}
      </div>
      <div className="feed-meta">{state.feed.length} eventos · append-only</div>
      <div className="feed-scroll" ref={scrollRef}>
        {list.length === 0 && <div className="ins-empty">Nenhum evento neste filtro.</div>}
        {list.map((item) => (
          <div key={item.id} className={`feed-row ${item.channel} ${item.tone || ''}`}>
            <span className="feed-time">{stamp(item.at)}</span>
            <span className="feed-tag">{item.tag}</span>
            <span className="feed-text">{item.text}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

function ContextPanel({ state }) {
  const context = state.context
  const total = context.total || 1
  const colors = { system: 'var(--blue)', tools: 'var(--violet)', digest: 'var(--accent)', history: 'var(--amber)' }

  return (
    <div className="panel-scroll">
      <div className="ctx-head">
        <div className="ctx-total"><b>{context.total.toLocaleString('pt-BR')}</b><span>tokens estimados</span></div>
        <span className="soft-tag">chars ÷ 4</span>
      </div>
      <div className="token-bar">
        {context.blocks.map((block) => (
          <span key={block.key} style={{ width: `${Math.max(2, (block.tokens / total) * 100)}%`, background: colors[block.key] }} title={`${block.label} · ${block.tokens} tokens`} />
        ))}
      </div>
      <div className="token-blocks">
        {context.blocks.map((block) => (
          <div key={block.key} className="token-block">
            <span className="token-dot" style={{ background: colors[block.key] }} />
            <span className="token-label">{block.label}</span>
            <span className="token-value">{block.tokens.toLocaleString('pt-BR')}</span>
            <span className="token-pct">{Math.round((block.tokens / total) * 100)}%</span>
          </div>
        ))}
      </div>

      <details className="ctx-details" open>
        <summary>Digest enviado</summary>
        <pre>{context.digest || '—'}</pre>
      </details>
      <details className="ctx-details">
        <summary>Prompt reconstruído</summary>
        <pre>{context.prompt || '—'}</pre>
      </details>
      <details className="ctx-details">
        <summary>Tools ativas ({context.tools.length})</summary>
        <div className="tool-chips">{context.tools.map((tool) => <code key={tool}>{tool}</code>)}</div>
      </details>
      <details className="ctx-details">
        <summary>Excerto do system prompt</summary>
        <pre>{`# Meshloom — Senior 3D Modeling & Animation Agent
You are Meshloom, a senior 3D artist and technical director operating Blender live on the user's machine…
Prime directive: legibility over speed. A silent step is a failed step.
Runtime: Blender 4.5.3 · Scene: SN_Chair · Answer in pt-BR. Pacing: 1×. Safe mode: on.`}</pre>
        <div className="ctx-source">trecho real de prompts/meshloom-agent.md · o prompt completo fica no repositório</div>
      </details>

      <div className="cache-row">
        <span>cache hit</span><b>—</b>
        <span>RTT</span><b>—</b>
      </div>
      <p className="ins-hint">Cache e RTT são reportados pelo gateway no runtime real. Neste replay, o painel mostra apenas o conteúdo e a estimativa de tokens do turno.</p>
    </div>
  )
}

function AnimationPanel({ state, engine }) {
  const ready = Boolean(state.frames)
  const frame = state.anim.frame
  const seconds = ((frame - 1) / 30).toFixed(2).replace('.', ',')
  const topKeys = [1, 24, 44, 64, 96]
  const bottomKeys = [1, 9, 32, 52, 72, 96]

  return (
    <div className="panel-scroll">
      <div className={`anim-display ${ready ? '' : 'is-locked'}`}>
        <div className="anim-frame">
          <span className="anim-frame-label">frame</span>
          <b>{String(frame).padStart(2, '0')}</b>
          <span className="anim-seconds">{seconds} s</span>
        </div>
        <button className="anim-transport" onClick={() => engine?.toggleAnim()} disabled={!ready} title={state.anim.playing ? 'pausar' : 'reproduzir'}>
          {state.anim.playing
            ? <svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true"><path d="M5 3.5v9M11 3.5v9" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" /></svg>
            : <svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true"><path d="M5 3.4 12.4 8 5 12.6Z" fill="currentColor" /></svg>}
        </button>
      </div>

      <div className="anim-ruler-wrap">
        <div className="anim-ruler">
          <span className="anim-playhead" style={{ left: `${((frame - 1) / 95) * 100}%` }} />
          {topKeys.map((key) => <i key={`t${key}`} className="key-tick top" style={{ left: `${((key - 1) / 95) * 100}%` }} title={`chave ${key}`} />)}
          {bottomKeys.map((key) => <i key={`b${key}`} className="key-tick bottom" style={{ left: `${((key - 1) / 95) * 100}%` }} title={`chave ${key}`} />)}
        </div>
        <input
          className="anim-range"
          type="range"
          min="1"
          max="96"
          step="1"
          value={frame}
          disabled={!ready}
          onChange={(event) => engine?.setAnimFrame(Number(event.target.value))}
          aria-label="Frame da animação"
        />
        <div className="anim-range-labels"><span>1</span><span>48</span><span>96</span></div>
      </div>

      <div className="anim-quick">
        {[1, 24, 52, 96].map((value) => (
          <button key={value} disabled={!ready} className={frame === value ? 'is-active' : ''} onClick={() => engine?.setAnimFrame(value)}>{value}</button>
        ))}
      </div>

      <div className="anim-action">
        <div className="anim-action-head"><b>SN_Act_Drawers</b><span className="soft-tag">2 canais</span></div>
        <div className="anim-channel"><span>SN_Drawer_Top</span><em>location.z · 5 chaves</em></div>
        <div className="anim-channel"><span>SN_Drawer_Bottom</span><em>location.z · 6 chaves</em></div>
        <div className="anim-action-meta">30 fps · frames 1–96 · loop</div>
      </div>

      {!ready ? (
        <div className="ins-empty">
          A animação entra em cena no fim do walkthrough, aos 35 s.
          <button className="inline-jump" onClick={() => engine?.seek(34.9)}>ir para a animação</button>
        </div>
      ) : (
        <p className="ins-hint">Scrubber e play controlam a cena local em tempo real. No produto, o mesmo estado é sincronizado com a timeline do Blender.</p>
      )}
    </div>
  )
}

export default function Inspector({ state, engine, tab, setTab }) {
  const meshCount = flatten(state.tree).filter((node) => node.type === 'mesh').length
  return (
    <aside className="panel inspector-panel">
      <div className="inspector-tabs" role="tablist">
        {TABS.map(([key, label]) => (
          <button
            key={key}
            role="tab"
            aria-selected={tab === key}
            className={tab === key ? 'is-active' : ''}
            onClick={() => setTab(key)}
          >
            {label}
            {key === 'scene' && meshCount > 0 && <em>{meshCount}</em>}
            {key === 'actions' && <em>{state.feed.length}</em>}
          </button>
        ))}
      </div>
      {tab === 'scene' && <ScenePanel state={state} engine={engine} />}
      {tab === 'actions' && <ActionsPanel state={state} />}
      {tab === 'context' && <ContextPanel state={state} />}
      {tab === 'anim' && <AnimationPanel state={state} engine={engine} />}
    </aside>
  )
}
