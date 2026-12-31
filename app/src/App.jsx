import { useEffect, useReducer, useState } from 'react'
import Icon from './components/Icons.jsx'
import Thread from './components/Thread.jsx'
import Mirror from './components/Mirror.jsx'
import Telemetry from './components/Telemetry.jsx'
import Inspector from './components/Inspector.jsx'
import Projects from './components/Projects.jsx'
import Settings from './components/Settings.jsx'
import OpencodeTerminal from './components/OpencodeTerminal.jsx'
import { Advanced, useAdvanced } from './lib/advanced.js'
import { modelLabel, toolLabel } from './lib/plain.js'
import UpdateNotice from './components/UpdateNotice.jsx'
import { applyEvent, createInitialState, restoreState, sceneView } from './state.js'
import { fmtInt } from './lib/format.js'

const PHASE = {
  idle: { label: 'Em espera', tone: 'idle' },
  'loading-model': { label: 'Carregando modelo', tone: 'think' },
  thinking: { label: 'Pensando', tone: 'think' },
  streaming: { label: 'Escrevendo', tone: 'think' },
  acting: { label: 'Executando', tone: 'act' },
  stopping: { label: 'Interrompendo', tone: 'stop' },
}

function meshChip(mesh) {
  if (!mesh) return null
  if (!mesh.online) {
    return {
      label: '3D off',
      title: `ComfyUI fora do ar · ${(mesh.tried || []).join(' · ') || 'nenhuma porta'}`,
    }
  }
  if (mesh.missing_nodes && mesh.missing_nodes.length) {
    return { label: '3D sem nós', title: `faltam nós no ComfyUI: ${mesh.missing_nodes.join(', ')}` }
  }
  if (!mesh.checkpoint_present) {
    return { label: '3D sem peso', title: `${mesh.checkpoint_name} não está em models/checkpoints` }
  }
  return {
    label: 'foto→3D',
    title:
      `${mesh.device || mesh.device_label || 'GPU'} · ` +
      `${mesh.vram_free_mib}/${mesh.vram_total_mib} MiB livres · octree até ${mesh.octree_max}`,
  }
}

function reducer(state, action) {
  if (action.type === 'restore') return restoreState(action.init)
  if (action.type === 'event') return applyEvent(state, action.event)
  if (action.type === 'config')
    return { ...state, config: { ...(state.config || {}), ...action.config } }
  if (action.type === 'boot-error') return { ...state, booted: true, bootError: action.message }
  return state
}

function TopBar({ state, terminalOpen, onToggleTerminal, onOpenSettings, onOpenProjects, onLaunchBlender, onRetryBlender, inspectorOpen, onToggleInspector }) {
  const phase = PHASE[state.status.phase] || PHASE.idle
  const scene = sceneView(state)
  const rev = scene?.rev ?? state.blender?.rev
  const connected = Boolean(state.blender?.connected)
  const mesh = meshChip(state.mesh)
  const advanced = useAdvanced()
  const { detail } = state.status

  return (
    <header className="topbar">
      <div className="brand">
        <span className="brand-mark">
          <Icon name="mark" size={22} />
        </span>
        <span className="brand-copy">
          <span className="brand-name">Meshloom</span>
          <span className="brand-sub">IA no Blender</span>
        </span>
        {state.project && (
          <button type="button" className="project-btn" onClick={onOpenProjects} title={`Projeto: ${state.project.name}. Clique para trocar ou criar outro.`}>
            <Icon name="folder" size={13} />
            <span>{state.project.name}</span>
          </button>
        )}
      </div>

      <div className="top-center">
        <span className={`status-pill ${phase.tone}`}>
          <span className="status-dot" />
          <span className="status-label">{phase.label}</span>
          {detail && (
            <span className="status-detail">{advanced ? detail : state.status.phase === 'acting' ? toolLabel(detail) : modelLabel(detail)}</span>
          )}
        </span>
      </div>

      <div className="top-actions">
        {connected ? (
          <button
            type="button"
            className="chip chip-live"
            onClick={() => onLaunchBlender(true)}
            title={`O Blender roda sem janela${state.blender.card ? `, na placa ${state.blender.card}` : ''}. Clique para abrir esta cena na janela dele.`}
          >
            <i />
            {advanced ? `Blender ${state.blender.blender || 'on'}` : 'Blender ligado'}
          </button>
        ) : (
          <button
            type="button"
            className="chip chip-warn"
            onClick={state.blenderCommand?.ok === false ? onOpenSettings : () => onLaunchBlender()}
            title={state.blender?.lastError || 'Blender desconectado'}
          >
            <i />
            {advanced ? 'Blender off' : 'Blender desligado'}
          </button>
        )}
        {!connected && (
          <button
            type="button"
            className="icon-btn"
            onClick={onRetryBlender}
            title="Tentar reconectar"
            aria-label="Tentar reconectar"
          >
            <Icon name="refresh" size={12} />
          </button>
        )}
        <button
          type="button"
          className="chip chip-model"
          onClick={onOpenSettings}
          title={advanced ? `${state.config?.provider || ''} · ${state.config?.baseUrl || ''}` : 'A IA que está modelando. Clique para trocar.'}
        >
          {(advanced ? state.config?.model : modelLabel(state.config?.model)) || 'modelo'}
        </button>
        <button
          type="button"
          className={`chip ${terminalOpen ? 'chip-live' : ''}`}
          onClick={onToggleTerminal}
          aria-pressed={terminalOpen}
          title="Conversar pelo terminal do OpenCode com esta cena. O modelo grátis não pede login; pedido e capturas vão para o servidor dele."
        >
          OpenCode
        </button>
        {mesh && (advanced || state.mesh.ready) && (
          <button
            type="button"
            className={`chip ${state.mesh.ready ? 'chip-live' : 'chip-warn'}`}
            onClick={onOpenSettings}
            title={mesh.title}
          >
            <i />
            {mesh.label}
          </button>
        )}
        {advanced && <span className="chip chip-rev">rev {fmtInt(rev)}</span>}
        <button
          type="button"
          className={`icon-btn ${inspectorOpen ? 'is-on' : ''}`}
          onClick={onToggleInspector}
          title="Peças e ajustes"
          aria-label="Peças e ajustes"
          aria-pressed={inspectorOpen}
        >
          <Icon name="layers" size={14} />
        </button>
        <button
          type="button"
          className="icon-btn"
          onClick={onOpenSettings}
          title="Ajustes"
          aria-label="Ajustes"
        >
          <Icon name="gear" size={14} />
        </button>
      </div>
    </header>
  )
}

function Boot({ error }) {
  return (
    <div className="boot">
      <span className="brand-mark">
        <Icon name="mark" size={34} />
      </span>
      <b>Meshloom</b>
      {error ? <span className="boot-error">{error}</span> : <i className="mini-spinner" />}
    </div>
  )
}

export default function App() {
  const [state, dispatch] = useReducer(reducer, undefined, createInitialState)
  const [composer, setComposer] = useState('')
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [projectsOpen, setProjectsOpen] = useState(false)
  const [lightbox, setLightbox] = useState(null)
  // null segue o provedor: com o OpenCode, o app já abre na conversa dele.
  const [terminalChoice, setTerminalChoice] = useState(null)
  const provider = state.config?.provider
  const terminalOpen = terminalChoice ?? provider === 'opencode'
  const [inspectorOpen, setInspectorOpen] = useState(
    () => typeof window === 'undefined' || window.innerWidth > 1280
  )

  useEffect(() => {
    if (!window.meshloom) {
      dispatch({ type: 'boot-error', message: 'Ponte do runtime ausente.' })
      return undefined
    }
    const load = () =>
      window.meshloom
        .init()
        .then((init) => dispatch({ type: 'restore', init }))
        .catch((error) =>
          dispatch({ type: 'boot-error', message: String(error?.message || error) })
        )
    const unsubscribe = window.meshloom.onEvent((event) => {
      // Outro projeto é outra conversa e outra cena: relê tudo.
      if (event.type === 'project.opened') load()
      else dispatch({ type: 'event', event })
    })
    load()
    return unsubscribe
  }, [])

  useEffect(() => {
    if (!lightbox) return undefined
    const onKey = (event) => {
      if (event.key === 'Escape') setLightbox(null)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [lightbox])

  // O que falta é baixado sozinho; só a IA local, que é pesada, pede o clique nos Ajustes.
  const missingEssentials = state.setup ? !state.setup.ready && provider === 'ollama' : false
  useEffect(() => {
    if (missingEssentials) setSettingsOpen(true)
  }, [missingEssentials])

  const reportLocal = (scope, message, hint = '') => {
    dispatch({
      type: 'event',
      event: { type: 'error', ts: Date.now(), data: { scope, message, hint } },
    })
  }

  const send = async (text, images) => {
    setComposer('')
    try {
      const result = await window.meshloom.send(text, images)
      if (!result?.ok) reportLocal('agent', result?.error || 'Falha ao enviar.')
    } catch (error) {
      reportLocal('agent', String(error?.message || error))
    }
  }

  const stop = () => {
    window.meshloom.stop().catch(() => {})
  }

  const newSession = async () => {
    try {
      const result = await window.meshloom.newSession()
      if (!result?.ok) {
        reportLocal('sessão', result?.error || 'Não foi possível criar a sessão.', 'Aguarde a tool atual terminar.')
        return
      }
      setComposer('')
    } catch (error) {
      reportLocal('sessão', String(error?.message || error))
    }
  }

  const launchBlender = async (windowed = false) => {
    try {
      const result = await window.meshloom.launchBlender({ windowed })
      if (!result?.ok) {
        if (result?.code === 'BLENDER_MISSING') setSettingsOpen(true)
        reportLocal('blender', result?.error || 'Falha ao abrir o Blender.')
      }
    } catch (error) {
      setSettingsOpen(true)
      reportLocal('blender', String(error?.message || error))
    }
  }

  const retryBlender = () => {
    window.meshloom.retryBlender().catch(() => {})
  }

  if (!state.booted) return <Boot error={state.bootError} />

  const advanced = Boolean(state.config?.advanced)

  return (
    <Advanced.Provider value={advanced}>
    <div className={`app ${inspectorOpen ? 'inspector-open' : 'inspector-closed'} ${terminalOpen ? 'terminal-open' : ''} ${advanced ? '' : 'is-simple'}`}>
      <TopBar
        state={state}
        onOpenSettings={() => setSettingsOpen(true)}
        onOpenProjects={() => setProjectsOpen(true)}
        onLaunchBlender={launchBlender}
        terminalOpen={terminalOpen}
        onToggleTerminal={() => setTerminalChoice(!terminalOpen)}
        onRetryBlender={retryBlender}
        inspectorOpen={inspectorOpen}
        onToggleInspector={() => setInspectorOpen((open) => !open)}
      />

      <UpdateNotice update={state.update} />
      {state.bootError && <div className="boot-banner">{state.bootError}</div>}

      {inspectorOpen && (
        <div
          className="inspector-scrim"
          role="presentation"
          onClick={() => setInspectorOpen(false)}
        />
      )}

      <main className="workspace">
        <OpencodeTerminal
          open={terminalOpen}
          connected={Boolean(state.blender?.connected)}
          setup={state.setup}
          step={state.setupStep}
          failures={state.setupFailures}
          model={provider === 'opencode' ? state.config.model : ''}
          project={state.project?.id}
          onClose={() => setTerminalChoice(false)}
          onOpenSettings={() => setSettingsOpen(true)}
        />
        <Thread
          state={state}
          composer={composer}
          onComposerChange={setComposer}
          onSend={send}
          onStop={stop}
          onSuggestion={setComposer}
          onNewSession={newSession}
          onOpenSettings={() => setSettingsOpen(true)}
          onOpenArtifact={setLightbox}
        />
        <section className="stage">
          <Mirror
            state={state}
            onRetry={retryBlender}
            onLaunch={() => launchBlender()}
            onOpenSettings={() => setSettingsOpen(true)}
            onError={reportLocal}
          />
          {advanced && <Telemetry state={state} />}
        </section>
        <Inspector state={state} onClose={() => setInspectorOpen(false)} />
      </main>

      {projectsOpen && <Projects onClose={() => setProjectsOpen(false)} />}

      <Settings
        open={settingsOpen}
        config={state.config}
        mesh={state.mesh}
        meshWeights={state.meshWeights}
        setup={state.setup}
        setupStep={state.setupStep}
        onClose={() => setSettingsOpen(false)}
        onSaved={(config) => {
          if (config.provider !== provider) setTerminalChoice(null)
          dispatch({ type: 'config', config })
        }}
      />

      {lightbox && (
        <div
          className="lightbox"
          role="presentation"
          onClick={(event) => {
            if (event.target === event.currentTarget) setLightbox(null)
          }}
        >
          <figure>
            <img src={lightbox.src} alt={lightbox.label} />
            <figcaption>
              <span>
                {lightbox.label}
                {lightbox.caption ? ' · ' + lightbox.caption : ''}
              </span>
              <button type="button" onClick={() => setLightbox(null)}>
                Fechar
              </button>
            </figcaption>
          </figure>
        </div>
      )}
    </div>
    </Advanced.Provider>
  )
}
