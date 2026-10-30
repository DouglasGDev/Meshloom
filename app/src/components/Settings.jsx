import { useEffect, useRef, useState } from 'react'
import Icon from './Icons.jsx'
import { clip } from '../lib/format.js'

function emptyDraft(config) {
  return {
    provider: config?.provider || 'ollama',
    baseUrl: config?.baseUrl || 'http://127.0.0.1:11434',
    model: config?.model || 'gemma4:latest',
    temperature: config?.temperature ?? 0.1,
    vision: config?.vision !== false,
    blenderPath: config?.blenderPath || '',
    apiKey: '',
  }
}

export default function Settings({ open, config, onClose, onSaved }) {
  const [draft, setDraft] = useState(() => emptyDraft(config))
  const [models, setModels] = useState(null)
  const [checking, setChecking] = useState(false)
  const [checkError, setCheckError] = useState('')
  const [errors, setErrors] = useState([])
  const [saving, setSaving] = useState(false)
  const firstField = useRef(null)

  useEffect(() => {
    if (!open) return
    setDraft(emptyDraft(config))
    setModels(null)
    setCheckError('')
    setErrors([])
    setSaving(false)
    const timer = setTimeout(() => firstField.current?.focus(), 60)
    return () => clearTimeout(timer)
  }, [open, config])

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

  const check = async () => {
    setChecking(true)
    setCheckError('')
    try {
      const result = await window.meshloom.listModels(draft)
      if (result.ok) {
        setModels(result.models || [])
      } else {
        setModels([])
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
          <section className="field-group">
            <span className="field-label">provedor</span>
            <div className="segmented">
              {['ollama', 'openai'].map((provider) => (
                <button
                  key={provider}
                  type="button"
                  className={draft.provider === provider ? 'is-active' : ''}
                  onClick={() =>
                    patch({
                      provider,
                      baseUrl:
                        provider === 'ollama'
                          ? 'http://127.0.0.1:11434'
                          : draft.provider === 'ollama'
                            ? 'https://api.openai.com/v1'
                            : draft.baseUrl,
                    })
                  }
                >
                  {provider}
                </button>
              ))}
            </div>
          </section>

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
              {models.map((name) => (
                <button
                  key={name}
                  type="button"
                  className={draft.model === name ? 'is-active' : ''}
                  onClick={() => patch({ model: name })}
                  title={name}
                >
                  {clip(name, 34)}
                </button>
              ))}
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
