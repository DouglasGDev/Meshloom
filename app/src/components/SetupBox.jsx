import { useState } from 'react'
import Icon from './Icons.jsx'

export default function SetupBox({ setup, step }) {
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [failed, setFailed] = useState({})

  if (step?.phase === 'erro' && failed[step.id] !== step.detail) {
    setFailed({ ...failed, [step.id]: step.detail })
  }

  const act = async (kind) => {
    setBusy(kind)
    setError('')
    setFailed({})
    try {
      const result = await (kind === 'install'
        ? window.meshloom.setupInstall()
        : window.meshloom.setupCheck())
      if (kind === 'install' && !result?.ok) setError(result?.error || 'Falha ao instalar.')
    } catch (reason) {
      setError(String(reason?.message || reason))
    } finally {
      setBusy('')
    }
  }

  const items = setup?.items || []
  const missing = items.filter((item) => item.state !== 'ok')
  const fixable = missing.filter((item) => item.installable)
  const pill = !setup
    ? { label: 'conferindo…', tone: '' }
    : !setup.ready
      ? { label: 'falta instalar', tone: 'is-off' }
      : missing.length
        ? { label: 'falta um opcional', tone: 'is-warn' }
        : { label: 'tudo certo', tone: 'is-ok' }

  return (
    <section className="mesh-box">
      <header className="mesh-head">
        <span className="field-label">esta máquina</span>
        <span className={`mesh-pill ${pill.tone}`}>{pill.label}</span>
        <button
          type="button"
          className="icon-btn"
          onClick={() => act('check')}
          disabled={Boolean(busy)}
          title="Conferir de novo"
          aria-label="Conferir de novo"
        >
          {busy === 'check' ? <i className="mini-spinner" /> : <Icon name="refresh" size={11} />}
        </button>
      </header>

      <div className="mesh-grid">
        {items.map((item) => {
          const running = busy === 'install' && step?.id === item.id && step.phase === 'instalando'
          const value = running ? step.detail || 'instalando…' : item.detail
          return (
            <div key={item.id} className={`mesh-row${item.state === 'ok' ? '' : ' is-warn'}`}>
              <span>{item.label}</span>
              <b title={value}>{value}</b>
            </div>
          )
        })}
      </div>

      {Object.entries(failed).map(([id, detail]) => (
        <div key={id} className="field-error">
          {items.find((item) => item.id === id)?.label || id}: {detail}
        </div>
      ))}
      {error && <div className="field-error">{error}</div>}

      {fixable.length > 0 && (
        <>
          <button
            type="button"
            className="btn-solid"
            onClick={() => act('install')}
            disabled={Boolean(busy)}
          >
            {busy === 'install' ? <i className="mini-spinner" /> : <Icon name="play" size={11} />}
            Instalar o que falta
          </button>
          <div className="field-note">
            Baixa das fontes oficiais ({fixable.map((item) => item.label).join(', ')}) e aceita as
            licenças desses programas em seu nome. O Windows pode pedir permissão.
          </div>
        </>
      )}
    </section>
  )
}
