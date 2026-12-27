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
      const result = await (kind === 'check'
        ? window.meshloom.setupCheck()
        : window.meshloom.setupInstall(kind === 'basics'))
      if (kind !== 'check' && !result?.ok) setError(result?.error || 'Falha ao instalar.')
    } catch (reason) {
      setError(String(reason?.message || reason))
    } finally {
      setBusy('')
    }
  }

  const items = setup?.items || []
  const missing = items.filter((item) => item.state !== 'ok')
  const fixable = missing.filter((item) => item.installable)
  const basics = fixable.filter((item) => item.basic)
  // Só vale oferecer a escolha quando falta dos dois lados.
  const split = basics.some((item) => !['rhubarb', 'acervo', 'pecas', 'sons'].includes(item.id)) && basics.length < fixable.length
  const installing = busy === 'basics' || busy === 'install'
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
          const running = installing && step?.id === item.id && step.phase === 'instalando'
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

      {setup?.ready && !installing && items.some((item) => item.id === 'ollama' && item.state !== 'ok') && (
        <div className="field-note">
          Já dá para modelar: feche este quadro e clique em <b>OpenCode</b>, no topo. O modelo é grátis e não pede
          login.
        </div>
      )}

      {fixable.length > 0 && (
        <>
          <div className="setup-actions">
            {split && (
              <button type="button" className="btn-solid" onClick={() => act('basics')} disabled={Boolean(busy)}>
                {busy === 'basics' ? <i className="mini-spinner" /> : <Icon name="play" size={11} />}
                Instalar o básico
              </button>
            )}
            <button
              type="button"
              className={split ? 'btn-ghost' : 'btn-solid'}
              onClick={() => act('install')}
              disabled={Boolean(busy)}
            >
              {busy === 'install' ? <i className="mini-spinner" /> : !split && <Icon name="play" size={11} />}
              {split ? 'Instalar tudo, com IA local' : 'Instalar o que falta'}
            </button>
          </div>
          <div className="field-note">
            {split && 'O básico baixa menos de 1 GB e modela com um modelo grátis pela internet. A IA local baixa mais uns 12 GB e pede uma boa placa de vídeo. '}
            Tudo vem das fontes oficiais ({fixable.map((item) => item.label).join(', ')}); ao clicar, você aceita as
            licenças desses programas.
          </div>
        </>
      )}
    </section>
  )
}
