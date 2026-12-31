import { useEffect, useRef, useState } from 'react'
import Icon from './Icons.jsx'
import { useAdvanced } from '../lib/advanced.js'
import { plainText } from '../lib/plain.js'
import { EXPORTS, historyKey, sceneActions } from '../lib/sceneActions.js'

// O aviso aparece aqui, e não na conversa: no modo padrão ela fica atrás do terminal.
export default function SceneActions({ state }) {
  const rootRef = useRef(null)
  const advanced = useAdvanced()
  const say = (text) => (advanced ? text : plainText(text))
  const [menu, setMenu] = useState(false)
  const [working, setWorking] = useState('')
  const [said, setSaid] = useState(null)
  const [answer, setAnswer] = useState(null)
  const can = sceneActions(state, answer && answer.stats === state.stats ? answer.steps : null)

  const run = async (kind, call, done) => {
    if (working) return
    setMenu(false)
    setSaid(null)
    setWorking(kind)
    try {
      const result = await call()
      if (result?.ok) done(result)
      else setSaid({ error: true, text: result?.error?.message || result?.error || 'Não deu certo. Tente de novo.' })
    } catch (error) {
      setSaid({ error: true, text: String(error?.message || error) })
    } finally {
      setWorking('')
    }
  }

  const step = (direction) =>
    run(direction, () => window.meshloom.sceneHistory(direction), (result) => {
      setAnswer({ stats: state.stats, steps: result.data })
      setSaid({ text: result.summary })
    })

  const exportAs = (format) =>
    run('export', () => window.meshloom.sceneExport(format), (result) =>
      setSaid({ text: `Pronto: ${String(result.data?.path || '').split(/[\\/]/).pop()}. A pasta do arquivo foi aberta.` })
    )

  const live = useRef(null)
  live.current = { can, step }
  useEffect(() => {
    const onKey = (event) => {
      if (event.key === 'Escape') setMenu(false)
      const direction = historyKey(event)
      if (!direction || document.querySelector('.modal-backdrop')) return
      event.preventDefault()
      if (live.current.can[direction]) live.current.step(direction)
    }
    const onDown = (event) => {
      if (!rootRef.current?.contains(event.target)) setMenu(false)
    }
    window.addEventListener('keydown', onKey)
    window.addEventListener('pointerdown', onDown)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('pointerdown', onDown)
    }
  }, [])

  useEffect(() => {
    if (!said) return undefined
    const timer = setTimeout(() => setSaid(null), said.error ? 9000 : 5000)
    return () => clearTimeout(timer)
  }, [said])

  return (
    <div className="vp-actions" ref={rootRef}>
      {['undo', 'redo'].map((direction) => (
        <button
          key={direction}
          type="button"
          className="icon-btn"
          onClick={() => step(direction)}
          disabled={!can[direction] || Boolean(working)}
          title={say(can[direction + 'Title'])}
          aria-label={direction === 'undo' ? 'Desfazer' : 'Refazer'}
        >
          {working === direction ? <i className="mini-spinner" /> : <Icon name={direction} size={14} />}
        </button>
      ))}
      <button
        type="button"
        className="vp-export"
        onClick={() => {
          setSaid(null)
          setMenu(!menu)
        }}
        disabled={!can.export || Boolean(working)}
        aria-haspopup="menu"
        aria-expanded={menu}
        title={can.export ? 'Salvar a cena num arquivo' : 'Ainda não há peça para exportar'}
      >
        {working === 'export' ? <i className="mini-spinner" /> : <Icon name="download" size={13} />}
        {working === 'export' ? 'Exportando' : 'Exportar'}
      </button>
      {menu && (
        <div className="vp-menu" role="menu">
          {EXPORTS.map(({ format, label, use }) => (
            <button key={format} type="button" role="menuitem" onClick={() => exportAs(format)}>
              <b>{label}</b>
              <span>{use}</span>
            </button>
          ))}
        </div>
      )}
      {said && !menu && (
        <div className={`vp-said ${said.error ? 'is-error' : ''}`} role="status">
          {say(said.text)}
        </div>
      )}
    </div>
  )
}
