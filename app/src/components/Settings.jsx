import { useCallback, useEffect, useRef, useState } from 'react'
import Icon from './Icons.jsx'
import LocalWarning from './LocalWarning.jsx'
import SetupBox from './SetupBox.jsx'
import { clip, fmtBytes, fmtInt, meshWeightsProgress } from '../lib/format.js'

function emptyDraft(config) {
  return {
    provider: config?.provider || 'opencode',
    service: config?.service || '',
    baseUrl: config?.baseUrl || 'http://127.0.0.1:11434',
    model: config?.model || '',
    visionModel: config?.visionModel || '',
    temperature: config?.temperature ?? 0.1,
    vision: config?.vision !== false,
    blenderPath: config?.blenderPath || '',
    comfyUrl: config?.comfyUrl || 'http://127.0.0.1:8000',
    advanced: Boolean(config?.advanced),
    apiKey: '',
  }
}

const isHosted = (provider) => provider === 'openai' || provider === 'anthropic'
const LISTED = 80

const PROVIDER_LABELS = {
  opencode: 'OpenCode (padrão)',
  api: 'API com chave',
  ollama: 'neste computador',
}

const PROVIDER_DEFAULTS = {
  ollama: {
    baseUrl: 'http://127.0.0.1:11434',
    model: 'qwen3-vl:4b-instruct',
    visionModel: 'qwen3-vl:8b-instruct',
  },
  opencode: { model: 'opencode/deepseek-v4.1-flash-free', visionModel: '' },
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
  const [forget, setForget] = useState(false)
  const listing = useRef(0)
  const [warning, setWarning] = useState(false)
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
    setWarning(false)
    setForget(false)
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

  const keepOpencode = useCallback(() => setWarning(false), [])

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

  // Escrever filtra a lista; com um modelo já escolhido, ela aparece inteira.
  const wanted = draft.model.trim().toLowerCase()
  const exact = (models || []).some((name) => name.toLowerCase() === wanted)
  const matches = (models || []).filter((name) => !wanted || exact || wanted.split(/\s+/).every((part) => name.toLowerCase().includes(part)))
  const shownModels = matches.slice(0, LISTED)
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

  const check = async (values = draft) => {
    // Trocar de serviço no meio da consulta: só a última resposta vale.
    const ticket = (listing.current += 1)
    setChecking(true)
    setCheckError('')
    try {
      const result = await window.meshloom.listModels(values)
      if (ticket !== listing.current) return
      if (result.ok) {
        setModels(result.models || [])
        setModelInfo(result.info || null)
      } else {
        setModels(null)
        setModelInfo(null)
        setCheckError(result.error || 'Falha ao consultar o provedor.')
      }
    } catch (error) {
      if (ticket === listing.current) setCheckError(String(error.message || error))
    } finally {
      if (ticket === listing.current) setChecking(false)
    }
  }

  const services = config?.services || []
  const blenderFound = !setup || setup.items?.some((item) => item.id === 'blender' && item.state === 'ok')
  const hosted = isHosted(draft.provider)
  const service = services.find((entry) => entry.id === draft.service)
  const hasSavedKey = !forget && Boolean(config?.savedKeys?.includes(draft.service))

  const chooseService = (id) => {
    const next = services.find((entry) => entry.id === id)
    const same = config?.service === id
    const values = {
      ...draft,
      provider: id === 'anthropic' ? 'anthropic' : 'openai',
      service: id,
      baseUrl: same ? config.baseUrl : next?.baseUrl || '',
      model: same ? config.model : next?.model || '',
      visionModel: same ? config.visionModel : '',
      vision: true,
      apiKey: '',
    }
    setDraft(values)
    setForget(false)
    setModels(null)
    setModelInfo(null)
    setCheckError('')
    if (config?.savedKeys?.includes(id) || id === 'openrouter') void check(values)
    else listing.current += 1
  }

  const pickModel = (name, caps) => patch({ model: name, ...(hosted && caps && caps.vision !== null ? { vision: caps.vision } : {}) })

  const save = async () => {
    setSaving(true)
    setErrors([])
    try {
      const result = await window.meshloom.saveSettings({ ...draft, forgetKey: forget })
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
    <>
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
            <h2>Ajustes</h2>
          </div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Fechar">
            <Icon name="close" size={13} />
          </button>
        </header>

        <div className="modal-body">
          <SetupBox setup={setup} step={setupStep} />

          <section className="field-group">
            <span className="field-label">quem modela</span>
            <div className="segmented">
              {['opencode', 'api', 'ollama'].map((provider) => (
                <button
                  key={provider}
                  type="button"
                  className={(hosted ? 'api' : draft.provider) === provider ? 'is-active' : ''}
                  onClick={() => {
                    if (provider === (hosted ? 'api' : draft.provider)) return
                    if (provider === 'api') return chooseService(isHosted(config?.provider) ? config.service : 'openrouter')
                    if (provider === 'ollama') setWarning(true)
                    else switchProvider(provider)
                  }}
                >
                  {PROVIDER_LABELS[provider]}
                </button>
              ))}
            </div>
          </section>

          {draft.provider === 'opencode' ? (
            <div className="field-note">
              A conversa acontece no terminal do OpenCode, dentro do app. Os modelos marcados como grátis não
              pedem login e têm um limite de uso; os pagos usam a sua conta do OpenCode. O pedido e as imagens da
              cena vão para o servidor do modelo, e alguns gratuitos usam esses dados para treino.
            </div>
          ) : draft.provider === 'ollama' ? (
            <div className="field-error">
              A IA vai usar a placa de vídeo e a memória deste computador. Se ele ficar lento ou travar, volte ao OpenCode.
            </div>
          ) : (
            <>
              <label className="field">
                <span className="field-label">serviço</span>
                <select value={draft.service} onChange={(event) => chooseService(event.target.value)}>
                  {services.map((entry) => (
                    <option key={entry.id} value={entry.id}>
                      {entry.label}
                    </option>
                  ))}
                </select>
              </label>
              <div className="field-row">
                <label className="field grow">
                  <span className="field-label">chave {hasSavedKey ? '· salva nesta máquina' : ''}</span>
                  <input
                    type="password"
                    value={draft.apiKey}
                    placeholder={hasSavedKey ? 'manter a chave salva' : 'cole a chave aqui'}
                    autoComplete="off"
                    spellCheck={false}
                    onChange={(event) => patch({ apiKey: event.target.value })}
                    onBlur={() => draft.apiKey.trim() && check()}
                  />
                </label>
                {hasSavedKey ? (
                  <button type="button" className="btn-ghost self-end" onClick={() => setForget(true)}>
                    Esquecer chave
                  </button>
                ) : (
                  service?.keyUrl && (
                    <button type="button" className="btn-ghost self-end" onClick={() => window.meshloom.openKeyPage(service.id)}>
                      Pegar uma chave
                    </button>
                  )
                )}
              </div>
              <div className="field-note">
                A conversa acontece no chat do Meshloom. O uso é cobrado pelo serviço, na sua conta. A chave fica cifrada
                neste computador e só vai para esse serviço, junto com o pedido e as imagens da cena.
              </div>
            </>
          )}
          {((draft.provider === 'ollama' && draft.advanced) || draft.service === 'custom') && draft.provider !== 'opencode' && (
            <label className="field">
              <span className="field-label">endereço</span>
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
                placeholder={hosted ? 'escolha na lista ou escreva para filtrar' : ''}
                onChange={(event) => patch({ model: event.target.value })}
              />
            </label>
            <button type="button" className="btn-ghost self-end" onClick={() => check()} disabled={checking}>
              {checking ? <i className="mini-spinner" /> : <Icon name="refresh" size={11} />}
              listar
            </button>
          </div>

          {checkError && <div className="field-error">{checkError}</div>}
          {models && models.length > 0 && (
            <div className="model-list">
              {shownModels.map((name) => {
                const caps = (modelInfo || []).find((entry) => entry.name === name)
                return (
                  <button
                    key={name}
                    type="button"
                    className={draft.model === name ? 'is-active' : ''}
                    onClick={() => pickModel(name, caps)}
                    title={name}
                  >
                    {clip(name, 34)}
                    {caps?.free && <em className="model-tag is-ok">grátis</em>}
                    {caps && caps.vision !== null && (
                      <em className={caps.vision ? 'model-tag is-ok' : 'model-tag is-off'}>
                        {caps.vision ? 'vê imagens' : 'não vê imagens'}
                      </em>
                    )}
                  </button>
                )
              })}
            </div>
          )}

          {models && matches.length > LISTED && (
            <div className="field-note">Mostrando {LISTED} de {matches.length}. Escreva parte do nome para filtrar.</div>
          )}
          {models && models.length > 0 && matches.length === 0 && (
            <div className="field-note">Nenhum modelo da lista tem esse nome.</div>
          )}

          {draft.advanced && (draft.provider === 'ollama' || draft.service === 'custom') && draft.provider !== 'opencode' && (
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
              {draft.model} não vê imagens: ele modela sem olhar o resultado e não aceita foto.
            </div>
          )}
          {models && models.length === 0 && !checkError && (
            <div className="field-note">O provedor respondeu sem modelos.</div>
          )}

          {draft.advanced && <div className="field-row">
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
          </div>}

          {(draft.advanced || !blenderFound) && <label className="field">
            <span className="field-label">onde está o Blender</span>
            <input
              type="text"
              value={draft.blenderPath}
              spellCheck={false}
              placeholder="C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
              onChange={(event) => patch({ blenderPath: event.target.value })}
            />
          </label>}

          {(draft.advanced || motor?.online) && <>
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
          </>}

          <label className="check-row advanced-row">
            <input type="checkbox" checked={draft.advanced} onChange={(event) => patch({ advanced: event.target.checked })} />
            <span>
              <b>Modo avançado</b>
              Mostra medições, nomes internos, o JSON de cada ação e mais opções nestes Ajustes.
            </span>
          </label>

          {errors.length > 0 && (
            <div className="field-error">
              {errors.map((error) => (
                <span key={error}>{error}</span>
              ))}
            </div>
          )}
        </div>

        <footer className="modal-foot">
          <span className="modal-note" />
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
    {warning && (
      <LocalWarning
        onCancel={keepOpencode}
        onConfirm={() => {
          setWarning(false)
          switchProvider('ollama')
        }}
      />
    )}
    </>
  )
}
