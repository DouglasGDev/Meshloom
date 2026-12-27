import { useEffect, useRef, useState } from 'react'
import Icon from './Icons.jsx'
import SetupBox from './SetupBox.jsx'
import { clip, fmtBytes, fmtInt, meshWeightsProgress } from '../lib/format.js'

function emptyDraft(config) {
  return {
    provider: config?.provider || 'ollama',
    baseUrl: config?.baseUrl || 'http://127.0.0.1:11434',
    model: config?.model || '',
    visionModel: config?.visionModel || '',
    temperature: config?.temperature ?? 0.1,
    vision: config?.vision !== false,
    blenderPath: config?.blenderPath || '',
    comfyUrl: config?.comfyUrl || 'http://127.0.0.1:8000',
    apiKey: '',
  }
}

const PROVIDER_DEFAULTS = {
  ollama: {
    baseUrl: 'http://127.0.0.1:11434',
    model: 'qwen3-vl:4b-instruct',
    visionModel: 'qwen3-vl:8b-instruct',
  },
  opencode: { model: '', visionModel: '' },
  openai: { baseUrl: 'https://api.openai.com/v1', model: '', visionModel: '' },
}

function motorState(mesh) {
  if (!mesh) return { label: 'lendo…', tone: '' }
  if (!mesh.online) return { label: 'offline', tone: 'is-off' }
  if (!mesh.checkpoint_present) return { label: 'sem peso', tone: 'is-warn' }
  if (mesh.missing_nodes && mesh.missing_nodes.length)
    return { label: 'nós faltando', tone: 'is-warn' }
  return { label: 'pronto', tone: 'is-ok' }
}

function motorRows(mesh) {
  if (!mesh) return []
  if (!mesh.online) {
    return [
      { label: 'servidor', value: 'offline', warn: true },
      { label: 'portas', value: (mesh.tried || []).join(' · ') || '—' },
    ]
  }
  const rows = [
    { label: 'servidor', value: mesh.url },
    {
      label: 'placa',
      value: mesh.device || mesh.device_label || 'sem GPU detectado',
      warn: !mesh.device && !mesh.device_label,
    },
    { label: 'vram livre', value: `${fmtInt(mesh.vram_free_mib)} / ${fmtInt(mesh.vram_total_mib)} MiB` },
    { label: 'octree máx', value: fmtInt(mesh.octree_max) },
    {
      label: 'peso',
      value: mesh.checkpoint_present
        ? `instalado · ${fmtBytes(mesh.checkpoint_bytes)}`
        : `faltando · ${fmtBytes(mesh.checkpoint_bytes)}`,
      warn: !mesh.checkpoint_present,
    },
    { label: 'recorte', value: mesh.bg_model || 'não instalado' },
  ]
  if (mesh.missing_nodes && mesh.missing_nodes.length) {
    rows.push({ label: 'nós faltando', value: mesh.missing_nodes.join(', '), warn: true })
  }
  rows.push({ label: 'versão', value: `${mesh.version || '—'} · torch ${mesh.pytorch || '—'}` })
  return rows
}

export default function Settings({ open, config, mesh, meshWeights, setup, setupStep, onClose, onSaved }) {
  const [draft, setDraft] = useState(() => emptyDraft(config))
  const [models, setModels] = useState(null)
  const [modelInfo, setModelInfo] = useState(null)
  const [checking, setChecking] = useState(false)
  const [checkError, setCheckError] = useState('')
  const [errors, setErrors] = useState([])
  const [saving, setSaving] = useState(false)
  const [motor, setMotor] = useState(mesh || null)
  const [probing, setProbing] = useState(false)
  const [downloadError, setDownloadError] = useState('')
  const firstField = useRef(null)

  useEffect(() => {
    if (!open) return
    setDraft(emptyDraft(config))
    setModels(null)
    setModelInfo(null)
    setCheckError('')
    setErrors([])
    setSaving(false)
    setDownloadError('')
    const timer = setTimeout(() => firstField.current?.focus(), 60)
    return () => clearTimeout(timer)
  }, [open, config])

  useEffect(() => {
    if (open && mesh) setMotor(mesh)
  }, [open, mesh])

  useEffect(() => {
    if (!open) return undefined
    let active = true
    window.meshloom
      .meshStatus(true)
      .then((status) => {
        if (active && status) setMotor(status)
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [open])

  useEffect(() => {
    if (!open) return undefined
    const onKey = (event) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  if (!open) return null

  const patch = (values) => setDraft((current) => ({ ...current, ...values }))

  const probeMotor = async () => {
    setProbing(true)
    try {
      const status = await window.meshloom.meshStatus(true)
      if (status) setMotor(status)
    } catch {
      setMotor((current) => current)
    } finally {
      setProbing(false)
    }
  }

  const downloadWeights = async () => {
    setDownloadError('')
    try {
      const result = await window.meshloom.meshWeightsDownload()
      if (!result?.ok) {
        setDownloadError(result?.hint ? `${result.error} ${result.hint}` : result?.error || 'Falha.')
      }
      if (result?.status) setMotor(result.status)
    } catch (error) {
      setDownloadError(String(error?.message || error))
    }
  }

  const cancelDownload = () => {
    window.meshloom.meshWeightsCancel().catch(() => {})
  }

  const selectedCaps =
    (modelInfo || []).find((entry) => entry.name === draft.model) || null

  const weightBar = meshWeightsProgress(meshWeights, motor && motor.checkpoint_bytes)
  const downloading = Boolean(weightBar && weightBar.phase === 'baixando')
  const motorView = motorState(motor)

  const switchProvider = (provider) => {
    setModels(null)
    setModelInfo(null)
    setCheckError('')
    if (config?.provider === provider) {
      patch({ provider, baseUrl: config.baseUrl, model: config.model, visionModel: config.visionModel })
    } else {
      patch({ provider, ...PROVIDER_DEFAULTS[provider] })
    }
  }

  const check = async () => {
    setChecking(true)
    setCheckError('')
    try {
      const result = await window.meshloom.listModels(draft)
      if (result.ok) {
        setModels(result.models || [])
        setModelInfo(result.info || null)
      } else {
        setModels([])
        setModelInfo(null)
        setCheckError(result.error || 'Falha ao consultar o provedor.')
      }
    } catch (error) {
      setCheckError(String(error.message || error))
    } finally {
      setChecking(false)
    }
  }

  const save = async () => {
    setSaving(true)
    setErrors([])
    try {
      const result = await window.meshloom.saveSettings(draft)
      if (result.ok) {
        onSaved(result.config)
        onClose()
      } else {
        setErrors(result.errors || ['Falha ao salvar.'])
      }
    } catch (error) {
      setErrors([String(error.message || error)])
    } finally {
      setSaving(false)
    }
  }

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <div className="modal" role="dialog" aria-modal="true" aria-label="Ajustes">
        <header className="modal-head">
          <div>
            <span className="eyebrow">runtime</span>
            <h2>Ajustes</h2>
          </div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Fechar">
            <Icon name="close" size={13} />
          </button>
        </header>

        <div className="modal-body">
          <SetupBox setup={setup} step={setupStep} />

          <section className="field-group">
            <span className="field-label">provedor</span>
            <div className="segmented">
              {['ollama', 'opencode', 'openai'].map((provider) => (
                <button
                  key={provider}
                  type="button"
                  className={draft.provider === provider ? 'is-active' : ''}
                  onClick={() =>
                    provider !== draft.provider && switchProvider(provider)
                  }
                >
                  {provider}
                </button>
              ))}
            </div>
          </section>

          {draft.provider === 'opencode' ? (
            <div className="field-note">
              O OpenCode conduz o modelo e o Meshloom entrega as ferramentas. O pedido, a cena e as
              capturas vão para os servidores do modelo escolhido; alguns gratuitos usam esses dados
              para treino. Os marcados como grátis não pedem login, mas em 26/12/2026 o OpenCode os
              recusava quando o pedido vinha daqui: use-os pelo botão OpenCode, no topo. Os pagos usam a sua conta do OpenCode.
            </div>
          ) : (
            <label className="field">
              <span className="field-label">base url</span>
              <input
                ref={firstField}
                type="text"
                value={draft.baseUrl}
                spellCheck={false}
                onChange={(event) => patch({ baseUrl: event.target.value })}
              />
            </label>
          )}

          <div className="field-row">
            <label className="field grow">
              <span className="field-label">modelo</span>
              <input
                type="text"
                value={draft.model}
                spellCheck={false}
                onChange={(event) => patch({ model: event.target.value })}
              />
            </label>
            <button type="button" className="btn-ghost self-end" onClick={check} disabled={checking}>
              {checking ? <i className="mini-spinner" /> : <Icon name="refresh" size={11} />}
              listar
            </button>
          </div>

          {checkError && <div className="field-error">{checkError}</div>}
          {models && models.length > 0 && (
            <div className="model-list">
              {models.map((name) => {
                const caps = (modelInfo || []).find((entry) => entry.name === name)
                return (
                  <button
                    key={name}
                    type="button"
                    className={draft.model === name ? 'is-active' : ''}
                    onClick={() => patch({ model: name })}
                    title={name}
                  >
                    {clip(name, 34)}
                    {caps?.free && <em className="model-tag is-ok">grátis</em>}
                    {caps && caps.vision !== null && (
                      <em className={caps.vision ? 'model-tag is-ok' : 'model-tag is-off'}>
                        {caps.vision ? 'visão' : 'cego'}
                      </em>
                    )}
                  </button>
                )
              })}
            </div>
          )}

          {draft.provider !== 'opencode' && (
          <label className="field">
            <span className="field-label">modelo de visão (revisão e referência)</span>
            <input
              type="text"
              value={draft.visionModel}
              spellCheck={false}
              placeholder={draft.model}
              onChange={(event) => patch({ visionModel: event.target.value })}
            />
          </label>
          )}
          {selectedCaps && selectedCaps.vision === false && (
            <div className="field-error">
              {draft.model} não tem visão: as capturas não são enviadas para ele.
            </div>
          )}
          {models && models.length === 0 && !checkError && (
            <div className="field-note">O provedor respondeu sem modelos.</div>
          )}

          {draft.provider === 'openai' && (
            <label className="field">
              <span className="field-label">
                api key {config?.hasApiKey ? '· chave salva' : '· não configurada'}
              </span>
              <input
                type="password"
                value={draft.apiKey}
                placeholder={config?.hasApiKey ? 'manter chave atual' : 'sk-…'}
                autoComplete="off"
                onChange={(event) => patch({ apiKey: event.target.value })}
              />
            </label>
          )}

          <div className="field-row">
            <label className="field grow">
              <span className="field-label">temperatura</span>
              <div className="range-row">
                <input
                  type="range"
                  min="0"
                  max="1"
                  step="0.05"
                  value={draft.temperature}
                  onChange={(event) => patch({ temperature: Number(event.target.value) })}
                />
                <b>{draft.temperature.toFixed(2)}</b>
              </div>
            </label>
            <label className="check-row">
              <input
                type="checkbox"
                checked={draft.vision}
                onChange={(event) => patch({ vision: event.target.checked })}
              />
              <span>ver o viewport</span>
            </label>
          </div>

          <label className="field">
            <span className="field-label">blender</span>
            <input
              type="text"
              value={draft.blenderPath}
              spellCheck={false}
              placeholder="C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
              onChange={(event) => patch({ blenderPath: event.target.value })}
            />
          </label>

          <label className="field">
            <span className="field-label">comfy url (foto → 3D)</span>
            <input
              type="text"
              value={draft.comfyUrl}
              spellCheck={false}
              placeholder="http://127.0.0.1:8000"
              onChange={(event) => patch({ comfyUrl: event.target.value })}
            />
          </label>

          <section className="mesh-box">
            <header className="mesh-head">
              <span className="field-label">motor 3D</span>
              <span className={`mesh-pill ${motorView.tone}`}>{motorView.label}</span>
              <button
                type="button"
                className="icon-btn"
                onClick={probeMotor}
                disabled={probing}
                title="Re-testar o ComfyUI"
                aria-label="Re-testar o ComfyUI"
              >
                {probing ? <i className="mini-spinner" /> : <Icon name="refresh" size={11} />}
              </button>
            </header>

            {motor && (
              <div className="mesh-grid">
                {motorRows(motor).map((row) => (
                  <div key={row.label} className={`mesh-row${row.warn ? ' is-warn' : ''}`}>
                    <span>{row.label}</span>
                    <b title={row.value}>{row.value}</b>
                  </div>
                ))}
              </div>
            )}
            {!motor && <div className="field-note">nenhuma leitura do motor ainda</div>}

            {weightBar && (
              <div className="mesh-weights">
                <div
                  className={`mesh-weights-row${
                    weightBar.phase === 'erro'
                      ? ' is-bad'
                      : weightBar.phase === 'cancelado'
                        ? ' is-warn'
                        : ''
                  }`}
                >
                  <span>{weightBar.phase}</span>
                  <b>{weightBar.detail}</b>
                </div>
                <div className="mesh-meter">
                  <span style={{ width: `${Math.round(weightBar.ratio * 100)}%` }} />
                </div>
              </div>
            )}

            {downloadError && <div className="field-error">{downloadError}</div>}

            <div className="mesh-actions">
              {motor && motor.checkpoint_present ? (
                <span className="field-note">{motor.checkpoint_name}</span>
              ) : (
                !downloading && (
                  <button
                    type="button"
                    className="btn-solid"
                    onClick={downloadWeights}
                    disabled={!motor || !motor.online || !motor.models_dir}
                    title={
                      motor && motor.online ? motor.checkpoint_name : 'ComfyUI Desktop fora do ar'
                    }
                  >
                    <Icon name="download" size={11} />
                    {motor
                      ? `baixar ${fmtBytes(motor.checkpoint_bytes)}`
                      : 'baixar o peso 3D'}
                  </button>
                )
              )}
              {downloading && (
                <button type="button" className="btn-ghost" onClick={cancelDownload}>
                  cancelar
                </button>
              )}
            </div>
          </section>

          {errors.length > 0 && (
            <div className="field-error">
              {errors.map((error) => (
                <span key={error}>{error}</span>
              ))}
            </div>
          )}
        </div>

        <footer className="modal-foot">
          <span className="modal-note">think desligado · tools nativas</span>
          <div className="modal-actions">
            <button type="button" className="btn-ghost" onClick={onClose}>
              Cancelar
            </button>
            <button type="button" className="btn-solid" onClick={save} disabled={saving}>
              {saving ? <i className="mini-spinner" /> : null}
              Salvar
            </button>
          </div>
        </footer>
      </div>
    </div>
  )
}
