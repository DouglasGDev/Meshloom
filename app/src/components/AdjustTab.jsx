import { useCallback, useEffect, useRef, useState } from 'react'
import Icon from './Icons.jsx'
import { useAdvanced } from '../lib/advanced.js'
import { plainName } from '../lib/plain.js'
import { sceneView } from '../state.js'

const AXES = ['X', 'Y', 'Z']
const NAMES = {
  location_m: 'Posição (m)',
  rotation_deg: 'Giro (°)',
  scale: 'Escala',
}
const STEP = { location_m: 0.05, rotation_deg: 1, scale: 0.01 }

const names = (advanced, value) => (advanced ? value : plainName(value))
const pretty = (value) => String(value).replace(/_/g, ' ')

// Número com barra: arrasta para ver e solta para aplicar; digitar aplica no Enter ou ao sair.
function NumberField({ field, busy, onCommit }) {
  const [draft, setDraft] = useState(field.value)
  useEffect(() => setDraft(field.value), [field.value])
  const commit = () => {
    let next = Number(String(draft).replace(',', '.'))
    if (!Number.isFinite(next)) {
      setDraft(field.value)
      return
    }
    if (field.type === 'integer') next = Math.round(next)
    if (next !== field.value) onCommit(next)
  }
  return (
    <div className="adj-number">
      <input
        type="range"
        min={field.min}
        max={field.max}
        step={field.step}
        value={Number(draft) || 0}
        disabled={busy}
        onChange={(event) => setDraft(Number(event.target.value))}
        onPointerUp={commit}
        onKeyUp={commit}
        aria-label={field.label}
      />
      <input
        className="adj-value"
        type="text"
        inputMode="decimal"
        value={draft}
        disabled={busy}
        onChange={(event) => setDraft(event.target.value)}
        onBlur={commit}
        onKeyDown={(event) => event.key === 'Enter' && event.currentTarget.blur()}
        aria-label={`${field.label}, valor`}
      />
      <span className="adj-unit">{field.unit || ''}</span>
    </div>
  )
}

// Texto livre (letreiro, placa): aplica no Enter ou ao sair.
function TextField({ field, busy, onCommit }) {
  const [draft, setDraft] = useState(field.value)
  useEffect(() => setDraft(field.value), [field.value])
  return (
    <input
      type="text"
      value={draft}
      maxLength={24}
      disabled={busy}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={() => draft !== field.value && onCommit(draft)}
      onKeyDown={(event) => event.key === 'Enter' && event.currentTarget.blur()}
      aria-label={field.label}
    />
  )
}

function ColorField({ field, busy, onCommit }) {
  const [draft, setDraft] = useState(field.value)
  const timer = useRef(0)
  useEffect(() => setDraft(field.value), [field.value])
  useEffect(() => () => clearTimeout(timer.current), [])
  return (
    <label className="adj-color">
      <input
        type="color"
        value={/^#[0-9a-f]{6}$/i.test(draft) ? draft : '#808080'}
        disabled={busy}
        onChange={(event) => {
          const next = event.target.value.toUpperCase()
          setDraft(next)
          clearTimeout(timer.current)
          timer.current = setTimeout(() => onCommit(next), 450)
        }}
        aria-label={field.label}
      />
      <code>{draft}</code>
    </label>
  )
}

function Field({ field, busy, onCommit }) {
  if (field.type === 'multi') {
    const on = new Set(field.value)
    return (
      <div className="adj-field is-wide">
        <span className="adj-label">{field.label}</span>
        <div className="adj-chips">
          {field.options.map((option) => (
            <button
              key={option}
              type="button"
              className={on.has(option) ? 'is-on' : ''}
              disabled={busy}
              title={field.hints?.[option]}
              aria-pressed={on.has(option)}
              onClick={() =>
                onCommit(on.has(option) ? field.value.filter((v) => v !== option) : [...field.value, option])
              }
            >
              {pretty(option)}
            </button>
          ))}
        </div>
      </div>
    )
  }
  return (
    <div className="adj-field">
      <span className="adj-label">{field.label}</span>
      {field.type === 'enum' ? (
        <select value={field.value} disabled={busy} onChange={(event) => onCommit(event.target.value)} aria-label={field.label}>
          {!field.options.includes(field.value) && <option value={field.value}>automático</option>}
          {field.options.map((option) => (
            <option key={option} value={option}>
              {pretty(option)}
            </option>
          ))}
        </select>
      ) : field.type === 'bool' ? (
        <input
          className="adj-check"
          type="checkbox"
          checked={field.value}
          disabled={busy}
          onChange={(event) => onCommit(event.target.checked)}
          aria-label={field.label}
        />
      ) : field.type === 'text' ? (
        <TextField field={field} busy={busy} onCommit={onCommit} />
      ) : field.type === 'color' ? (
        <ColorField field={field} busy={busy} onCommit={onCommit} />
      ) : (
        <NumberField field={field} busy={busy} onCommit={onCommit} />
      )}
    </div>
  )
}

function Vector({ name, value, busy, onCommit }) {
  const [draft, setDraft] = useState(value)
  useEffect(() => setDraft(value), [value])
  const commit = () => {
    const next = draft.map((v) => Number(String(v).replace(',', '.')))
    if (next.some((v) => !Number.isFinite(v))) setDraft(value)
    else if (next.some((v, i) => v !== value[i])) onCommit(next)
  }
  return (
    <div className="adj-field">
      <span className="adj-label">{NAMES[name]}</span>
      <div className="adj-vector">
        {AXES.map((axis, i) => (
          <label key={axis}>
            <i>{axis}</i>
            <input
              type="number"
              step={STEP[name]}
              value={draft[i]}
              disabled={busy}
              onChange={(event) => setDraft(draft.map((v, k) => (k === i ? event.target.value : v)))}
              onBlur={commit}
              onKeyDown={(event) => event.key === 'Enter' && event.currentTarget.blur()}
              aria-label={`${NAMES[name]} ${axis}`}
            />
          </label>
        ))}
      </div>
    </div>
  )
}

// "open.portas" vira { open: { portas: 40 } }, que é como as tools recebem.
export function toArgs(key, value) {
  const [head, tail] = key.split('.')
  return tail ? { [head]: { [tail]: value } } : { [head]: value }
}

export default function AdjustTab({ state }) {
  const advanced = useAdvanced()
  const scene = sceneView(state)
  const name = scene?.selection?.[scene.selection.length - 1] || ''
  const [form, setForm] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const latest = useRef('')

  const load = useCallback((target) => {
    latest.current = target
    if (!target) {
      setForm(null)
      return Promise.resolve()
    }
    return window.meshloom.sceneForm(target).then((result) => {
      if (latest.current !== target) return
      setForm(result?.ok ? result.data : null)
    })
  }, [])

  useEffect(() => {
    if (!busy) load(name).catch(() => setForm(null))
  }, [name, scene?.rev, busy, load])

  const apply = async (tool, args) => {
    setBusy(true)
    setError('')
    try {
      const result = await window.meshloom.sceneEdit(tool, args)
      if (!result?.ok) setError([result?.message || result?.error, result?.hint].filter(Boolean).join(' ') || 'O ajuste não foi aplicado.')
    } catch (problem) {
      setError(String(problem?.message || problem))
    } finally {
      setBusy(false)
    }
  }

  if (!form) {
    return (
      <div className="ins-empty">
        <Icon name="move" size={18} />
        <span>Clique numa peça na vista ou na lista da aba Cena para ajustar medida, cor, estilo e posição.</span>
      </div>
    )
  }

  const reset = () => apply(form.tool, { object: form.target, reset: true })
  return (
    <div className="adj" aria-busy={busy}>
      <header className="adj-head">
        <b title={form.object}>{names(advanced, form.object)}</b>
        <span>{pretty(form.title)}</span>
        {busy && <em>aplicando…</em>}
      </header>
      {form.whole && (
        <button type="button" className="btn-ghost adj-whole" onClick={() => window.meshloom.scenePick({ object: form.whole })}>
          Ajustar o conjunto {names(advanced, form.whole)}
        </button>
      )}
      {error && (
        <div className="adj-error">
          <span>{error}</span>
          {/reset true/.test(error) && (
            <button type="button" onClick={reset}>
              Refazer do molde
            </button>
          )}
        </div>
      )}

      {form.fields.length > 0 && (
        <section>
          {form.target !== form.object && <p className="adj-note">Estes ajustes valem para {names(advanced, form.target)}.</p>}
          {form.fields.map((field) => (
            <Field
              key={form.target + field.key}
              field={field}
              busy={busy}
              onCommit={(value) => apply(form.tool, { object: form.target, ...toArgs(field.key, value) })}
            />
          ))}
        </section>
      )}

      <section>
        <h4>Só esta peça</h4>
        {Object.keys(NAMES).map((key) => (
          <Vector
            key={form.object + key}
            name={key}
            value={form.transform[key]}
            busy={busy}
            onCommit={(value) => apply('set_transform', { object: form.moves, [key]: value })}
          />
        ))}
        <div className="adj-actions">
          {form.can_copy && (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                apply('duplicate_object', { object: form.object, mode: 'linear', count: 2, offset_m: [form.copy_step_m, 0, 0] })
              }
            >
              <Icon name="plus" size={11} /> Duplicar
            </button>
          )}
          <button type="button" className="is-danger" disabled={busy} onClick={() => apply('delete_object', { object: form.object })}>
            <Icon name="trash" size={11} /> Apagar
          </button>
        </div>
      </section>

      {form.sounds.length > 0 && (
        <section>
          <h4>Sons da cena</h4>
          {form.sounds.map((track) => (
            <div key={track.name} className="adj-sound">
              <button
                type="button"
                disabled={busy}
                className={track.mute ? '' : 'is-on'}
                onClick={() => apply('edit_sound', { name: track.name, mute: !track.mute })}
                title={track.mute ? 'Ligar' : 'Silenciar'}
                aria-pressed={!track.mute}
              >
                {track.name.replace(/^SN_Som_/, '')}
              </button>
              <NumberField
                field={{ label: `Volume de ${track.name}`, type: 'number', value: track.volume, min: 0, max: 2, step: 0.05, unit: '×' }}
                busy={busy}
                onCommit={(volume) => apply('edit_sound', { name: track.name, volume })}
              />
            </div>
          ))}
        </section>
      )}
    </div>
  )
}
